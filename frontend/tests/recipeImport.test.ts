/** AI import draft rows (SPEC.md sections 6.8, 9.3, phase 7 DoD). */

import assert from 'node:assert/strict';
import test from 'node:test';

import { blocksSave, draftRow } from '../src/lib/recipeImport.ts';
import type { ImportIngredient, Ingredient } from '../src/lib/types';

const onion = { id: 1, name: 'Zwiebel', piece_weight_g: null } as Ingredient;

function line(patch: Partial<ImportIngredient>): ImportIngredient {
	return { name: 'Zwiebel', status: 'matched', ingredient: onion, amount_g: 150, estimated: false, is_optional: false, ...patch };
}

test('matched rows are prefilled and do not block', () => {
	const row = draftRow(line({}));
	assert.deepEqual([row.ingredient, row.amount_g, row.mark], [onion, 150, null]);
	assert.equal(blocksSave(row, 150), false);
});

test('uncertain keeps the suggestion but blocks until confirmed', () => {
	const row = draftRow(line({ name: 'zwiebeln', status: 'uncertain' }));
	assert.equal(row.ingredient, onion);
	assert.equal(blocksSave(row, 150), true);
	assert.equal(blocksSave({ ...row, mark: null }, 150), false);
});

test('unknown keeps the original name and blocks', () => {
	const row = draftRow(line({ name: 'Drachenfrucht', status: 'unknown', ingredient: null, estimated: true }));
	assert.deepEqual([row.ingredient, row.importName, row.estimated], [null, 'Drachenfrucht', true]);
	assert.equal(blocksSave(row, 150), true);
});

test('a missing amount blocks until one is entered', () => {
	const row = draftRow(line({ amount_g: null }));
	assert.equal(row.amount_g, 0);
	assert.equal(blocksSave(row, 0), true);
	assert.equal(blocksSave(row, 20), false);
	// A cleared or zero amount on an imported row blocks too.
	assert.equal(blocksSave(draftRow(line({ amount_g: 0 })), 0), true);
	// Manual rows keep the old behaviour.
	assert.equal(blocksSave({ mark: null, imported: false }, 0), false);
});
