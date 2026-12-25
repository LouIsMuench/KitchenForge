/**
 * The APK's offline outbox (SPEC.md section 2, stage B): order, temp IDs,
 * failure classes and the read overlay.
 */

import assert from 'node:assert/strict';
import test from 'node:test';

import {
	NOT_FOUND,
	ORPHAN,
	drain,
	emptyState,
	loadOutbox,
	newTempId,
	overlay,
	resolveIds,
	resolvePath,
	saveOutbox,
	tempIdsIn,
	type Op,
	type SendResult
} from '../src/lib/outbox.ts';
import { batchResult, recipeResult } from '../src/lib/offlineWrites.ts';
import type { Batch, Ingredient } from '../src/lib/types.ts';

const op = (fields: Partial<Op> & Pick<Op, 'method' | 'path'>): Op => ({
	id: `op-${Math.random().toString(36).slice(2, 10)}`,
	result: null,
	label: 'x',
	status: 'pending',
	...fields
});

const ok = (body: unknown = null, status = 200): SendResult => ({ status, body, detail: '' });
const fail = (status: number, detail: string): SendResult => ({ status, body: null, detail });

test('temp IDs resolve in paths and *_id fields only', () => {
	const map = { '-1': 42, '-2': 7 };
	assert.equal(resolvePath('/api/recipes/-1', map), '/api/recipes/42');
	assert.equal(resolvePath('/api/recipes/-1/image', map), '/api/recipes/42/image');
	assert.equal(resolvePath('/api/recipes/-9', map), '/api/recipes/-9');
	assert.deepEqual(resolveIds({ ingredient_id: -2, ingredients: [{ ingredient_id: -1, amount_g: -1 }] }, map), {
		ingredient_id: 7,
		ingredients: [{ ingredient_id: 42, amount_g: -1 }]
	});
	assert.deepEqual(tempIdsIn({ path: '/api/pantry/-3', body: { ingredient_id: -4, quantity_g: 5 } }), [-3, -4]);
});

test('state survives a reload and temp IDs never repeat', () => {
	const data = new Map<string, string>();
	const store = { getItem: (k: string) => data.get(k) ?? null, setItem: (k: string, v: string) => void data.set(k, v), removeItem: (k: string) => void data.delete(k) };
	const state = emptyState();
	assert.equal(newTempId(state), -1);
	assert.equal(newTempId(state), -2);
	saveOutbox(store, state);
	assert.equal(newTempId(loadOutbox(store)), -3);
	data.set('kitchenforge.outbox', '{broken');
	assert.deepEqual(loadOutbox(store), emptyState());
});

test('drain sends in order and maps a created temp ID into later ops', async () => {
	const state = emptyState();
	state.ops = [
		op({ method: 'POST', path: '/api/ingredients', tempId: -1, body: { name: 'Neu' } }),
		op({ method: 'POST', path: '/api/pantry', body: { ingredient_id: -1 }, result: { id: -2, ingredient_id: -1 } })
	];
	const sent: string[] = [];
	const result = await drain(
		state,
		async (o) => {
			sent.push(`${o.method} ${o.path} ${JSON.stringify(o.body)}`);
			return o.path === '/api/ingredients' ? ok({ id: 42 }, 201) : ok({ id: 9 });
		},
		() => {}
	);
	assert.deepEqual(result, { synced: 2, failed: 0, done: true });
	assert.deepEqual(sent, ['POST /api/ingredients {"name":"Neu"}', 'POST /api/pantry {"ingredient_id":42}']);
	assert.deepEqual(state.idMap, { '-1': 42 });
	assert.equal(state.ops.length, 0);
});

test('no answer or a 5xx stops the queue and keeps the op', async () => {
	for (const answer of [null, fail(503, 'busy')]) {
		const state = emptyState();
		state.ops = [op({ method: 'DELETE', path: '/api/pantry/1' }), op({ method: 'DELETE', path: '/api/pantry/2' })];
		let calls = 0;
		const result = await drain(state, async () => (calls++, answer), () => {});
		assert.deepEqual(result, { synced: 0, failed: 0, done: false });
		assert.equal(calls, 1);
		assert.equal(state.ops.length, 2);
	}
});

test('a 4xx fails that op, its dependents fail with it, the rest goes on', async () => {
	const state = emptyState();
	state.ops = [
		op({ method: 'POST', path: '/api/ingredients', tempId: -1 }),
		op({ method: 'POST', path: '/api/pantry', body: { ingredient_id: -1 } }),
		op({ method: 'DELETE', path: '/api/batches/5' }),
		op({ method: 'DELETE', path: '/api/pantry/8' })
	];
	const result = await drain(
		state,
		async (o) => (o.path === '/api/ingredients' ? fail(409, 'Gibt es schon') : o.path === '/api/batches/5' ? fail(404, 'weg') : ok()),
		() => {}
	);
	assert.deepEqual(result, { synced: 2, failed: 2, done: true });
	assert.deepEqual(
		state.ops.map((o) => [o.path, o.error]),
		[
			['/api/ingredients', 'Gibt es schon'],
			['/api/pantry', ORPHAN]
		]
	);
});

test('reads show pending ops over the server copy', () => {
	const pantry = [
		{ id: 1, ingredient_id: 10, quantity_g: 100 },
		{ id: 2, ingredient_id: 11, quantity_g: 200 }
	];
	const ops = [
		op({ method: 'POST', path: '/api/pantry', result: { id: 1, ingredient_id: 10, quantity_g: 50 } }),
		op({ method: 'POST', path: '/api/pantry', result: { id: -1, ingredient_id: 12, quantity_g: 5 } }),
		op({ method: 'DELETE', path: '/api/ingredients/11' }),
		op({ method: 'DELETE', path: '/api/pantry/99', status: 'failed' })
	];
	assert.deepEqual(overlay('/api/pantry', pantry, ops), [
		{ id: 1, ingredient_id: 10, quantity_g: 50 },
		{ id: -1, ingredient_id: 12, quantity_g: 5 }
	]);
	// Details: an offline-created entity has no server copy; a deleted one is gone.
	const created = op({ method: 'POST', path: '/api/recipes', result: { id: -3, title: 'Neu' } });
	assert.deepEqual(overlay('/api/recipes/-3', undefined, [created]), { id: -3, title: 'Neu' });
	assert.equal(overlay('/api/recipes/4', { id: 4 }, [op({ method: 'DELETE', path: '/api/recipes/4' })]), NOT_FOUND);
	// Unrelated reads are untouched.
	assert.deepEqual(overlay('/api/tags', [{ id: 1 }], [created]), [{ id: 1 }]);
});

test('consumed and taken back offline, a batch shows its whole row again', () => {
	const row = { id: 3, consumed: false, recipe_title: 'Bowl', expires_at: '2026-12-12' };
	const ops = [
		op({ method: 'PATCH', path: '/api/batches/3', result: { ...row, consumed: true } }),
		op({ method: 'PATCH', path: '/api/batches/3', result: { ...row, consumed: false } })
	];
	assert.deepEqual(overlay('/api/batches', [row], ops), [row]);
});

test('list overlay honours the text search and hides consumed batches', () => {
	const created = op({ method: 'POST', path: '/api/ingredients', result: { id: -1, name: 'Kokosmilch' } });
	assert.deepEqual(overlay('/api/ingredients?q=reis', [], [created]), []);
	assert.deepEqual(overlay('/api/ingredients?q=kokos', [], [created]), [{ id: -1, name: 'Kokosmilch' }]);
	const consumed = op({ method: 'PATCH', path: '/api/batches/3', result: { id: 3, consumed: true } });
	assert.deepEqual(overlay('/api/batches', [{ id: 3, consumed: false }], [consumed]), []);
	assert.deepEqual(overlay('/api/batches?include_consumed=true', [{ id: 3, consumed: false }], [consumed]), [
		{ id: 3, consumed: true }
	]);
});

const ingredient = (id: number, fields: Partial<Ingredient> = {}): Ingredient => ({
	id,
	name: `Z${id}`,
	kcal_per_100g: 100,
	protein_per_100g: 10,
	carbs_per_100g: 20,
	fat_per_100g: 5,
	piece_weight_g: null,
	shelf_life_fridge_days: 3,
	shelf_life_freezer_months: 2,
	freezer_suitability: null,
	is_staple: false,
	is_carb_base: false,
	barcode: null,
	source: 'manual',
	...fields
});

test('an offline recipe computes its macros with the frontend mirror', () => {
	const recipe = recipeResult(
		-5,
		{
			title: ' Bowl ',
			description: null,
			servings: 2,
			tags: ['Mealprep', 'Neu'],
			ingredients: [{ ingredient_id: 1, amount_g: 200, is_optional: false }],
			steps: [{ text: 'Kochen', duration_seconds: 60 }]
		},
		[ingredient(1)],
		[{ id: 3, name: 'mealprep' }],
		new Date('2026-12-09T10:00:00Z')
	);
	assert.equal(recipe.title, 'Bowl');
	assert.deepEqual(recipe.macros.total, { kcal: 200, protein: 20, carbs: 40, fat: 10 });
	assert.deepEqual(recipe.macros.per_serving, { kcal: 100, protein: 10, carbs: 20, fat: 5 });
	assert.deepEqual(recipe.tags, [{ id: 3, name: 'mealprep' }, { id: 1_000_000_001, name: 'Neu' }]);
	// Nothing negative but the recipe's own temp ID, or the remap would hit it.
	assert.deepEqual(tempIdsIn({ path: '/api/recipes', body: recipe }), [-5]);
});

test('a storage switch recomputes the MHD when the dish is known', () => {
	const batch = { id: 1, storage: 'fridge', produced_at: '2026-01-31T12:00:00', expires_at: '2026-02-03', consumed: false } as Batch;
	assert.equal(batchResult(batch, { storage: 'freezer' }, [ingredient(1)]).expires_at, '2026-03-31');
	assert.equal(batchResult(batch, { storage: 'freezer' }, null).expires_at, null);
	assert.equal(batchResult(batch, { consumed: true }, null).expires_at, '2026-02-03');
});
