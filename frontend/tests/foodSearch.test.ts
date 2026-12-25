/**
 * Open Food Facts search retry and the form pre-fill (SPEC.md section 6.7).
 */

import assert from 'node:assert/strict';
import test from 'node:test';

import {
	bestHit,
	labelDraft,
	nameWithBrand,
	OffBusyError,
	productDraft,
	searchOff,
	similarIngredients,
	withRetry
} from '../src/lib/foodSearch.ts';

const busy = Object.assign(new Error('busy'), { status: 503 });
const retryable = (error: unknown) => (error as { status?: number }).status === 503;

test('a busy search is retried after 0.8 s and 3.2 s, then fails', async () => {
	const waits: number[] = [];
	const retries: number[] = [];
	let tries = 0;
	await assert.rejects(
		withRetry(async () => {
			tries++;
			throw busy;
		}, retryable, { wait: async (ms) => void waits.push(ms), onRetry: (n) => retries.push(n) }),
		busy
	);
	assert.equal(tries, 3);
	assert.deepEqual(waits, [800, 3200]);
	assert.deepEqual(retries, [1, 2]);
});

test('a second try that works wins; other errors are not retried', async () => {
	let tries = 0;
	const value = await withRetry(
		async () => {
			if (++tries === 1) throw busy;
			return 'ok';
		},
		retryable,
		{ wait: async () => undefined }
	);
	assert.equal(value, 'ok');

	tries = 0;
	const offline = Object.assign(new Error('offline'), { status: 0 });
	await assert.rejects(withRetry(async () => { tries++; throw offline; }, retryable), offline);
	assert.equal(tries, 1);
});

test('the brand goes into the name once', () => {
	assert.equal(nameWithBrand(' Skyr Natur ', 'Arla'), 'Skyr Natur (Arla)');
	assert.equal(nameWithBrand('Arla Skyr', 'arla'), 'Arla Skyr');
	assert.equal(nameWithBrand('Skyr', null), 'Skyr');
});

test('a search hit fills every nutrition field, missing ones with 0 and flagged', () => {
	assert.deepEqual(
		productDraft({ barcode: '4001', product_name: 'Skyr', brand: 'Arla', kcal_per_100g: 63,
			protein_per_100g: 11, carbs_per_100g: null, fat_per_100g: 0.2, source: 'off' }),
		{
			values: { name: 'Skyr (Arla)', kcal_per_100g: 63, protein_per_100g: 11, carbs_per_100g: 0,
				fat_per_100g: 0.2, barcode: '4001' },
			missing: ['carbs_per_100g']
		}
	);
});

test('a label reading only sets what was read', () => {
	assert.deepEqual(
		labelDraft({ name: null, brand: 'Arla', kcal_per_100g: 63, protein_per_100g: null,
			carbs_per_100g: 4, fat_per_100g: 0, per_100ml: false, uncertain: [], hints: [] }),
		{ kcal_per_100g: 63, carbs_per_100g: 4, fat_per_100g: 0 }
	);
});

test('openMacro search: direct search.pl call, German first, gaps stay null', async () => {
	let url = '';
	const body = {
		count: 30,
		products: [
			{ code: '1', product_name: 'Milk', nutriments: { 'energy-kcal_100g': 64, proteins_100g: 3.4 } },
			{ code: '2', product_name_de: 'Skyr', brands: 'Arla, Arla Foods', countries_tags: ['en:germany'],
				nutriments: { 'energy-kcal_100g': '2650', energy_100g: 266, proteins_100g: 11, carbohydrates_100g: 4, fat_100g: 0.2 } },
			{ code: '2', product_name: 'Duplikat', nutriments: { 'energy-kcal_100g': 1 } },
			{ code: 'abc', product_name: 'Kein Code', nutriments: { 'energy-kcal_100g': 1 } },
			{ code: '3', product_name: 'Ohne Energie', nutriments: {} }
		]
	};
	const result = await searchOff('Skyr', 1, (async (input: string) => {
		url = input;
		return new Response(JSON.stringify(body));
	}) as unknown as typeof fetch);
	assert.match(url, /^https:\/\/world\.openfoodfacts\.org\/cgi\/search\.pl\?search_terms=Skyr&search_simple=1/);
	assert.equal(result.more, true);
	assert.deepEqual(result.products.map((p) => p.barcode), ['2', '1']);
	// kcal field holding the kJ number falls back to kJ / 4.184
	assert.deepEqual(result.products[0], { barcode: '2', product_name: 'Skyr', brand: 'Arla', kcal_per_100g: 64,
		protein_per_100g: 11, carbs_per_100g: 4, fat_per_100g: 0.2, source: 'off' });
	assert.equal(result.products[1].carbs_per_100g, null);
});

test('a busy or unreachable search.pl is retryable', async () => {
	const busy503 = (async () => new Response('', { status: 503 })) as unknown as typeof fetch;
	await assert.rejects(searchOff('x', 1, busy503), OffBusyError);
	const cors = (async () => {
		throw new TypeError('Failed to fetch');
	}) as unknown as typeof fetch;
	await assert.rejects(searchOff('x', 1, cors), OffBusyError);
});

test('bestHit suggests the plainest complete product, or nothing', () => {
	const hit = (product_name: string, fat: number | null = 1) => ({
		barcode: product_name,
		product_name,
		kcal_per_100g: 60,
		protein_per_100g: 1,
		carbs_per_100g: 1,
		fat_per_100g: fat,
		source: 'off' as const
	});
	const skyr = [hit('Skyr Vanille'), hit('Bio-Skyr Natur'), hit('Skyr Natur', null), hit('Skyr natur')];
	assert.equal(bestHit('Skyr Natur', skyr)?.product_name, 'Skyr natur');
	assert.equal(bestHit('Zwiebel, gehackt', [hit('Zwiebelsuppe'), hit('Zwiebeln')])?.product_name, 'Zwiebeln');
	assert.equal(bestHit('Zwiebel', [hit('Zwiebelsuppe')]), null);
	assert.equal(bestHit('frisch', [hit('Frischkäse')]), null);
});

test('similarIngredients finds compounds and ignores preparation words', () => {
	const items = ['Reis, gekocht', 'Hähnchenbrust, roh', 'Frischkäse', 'Ei (M)'].map((name) => ({ name }));
	const names = (query: string) => similarIngredients(query, items).map((item) => item.name);
	assert.deepEqual(names('Hähnchenbrustfilet frisch'), ['Hähnchenbrust, roh']);
	assert.deepEqual(names('Linsen gekocht'), []);
	assert.deepEqual(names(''), []);
});
