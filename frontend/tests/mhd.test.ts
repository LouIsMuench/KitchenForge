/**
 * Shelf-life (MHD) tests (SPEC.md section 6.5, phase 4 DoD).
 *
 * Pure Node's built-in runner — no extra dependency — see `npm test`. These
 * mirror `backend/app/services/shelf_life.py` so the live preview of section
 * 9.6 cannot drift from the date the server stores.
 */

import assert from 'node:assert/strict';
import test from 'node:test';

import {
	daysUntil,
	expiresAt,
	expiryLevel,
	fitsWithin,
	formatCountdown,
	formatDate,
	freezerBlockers,
	limitingIngredient,
	needsFreezerConfirmation,
	remainingGrams,
	totalFillG
} from '../src/lib/mhd.ts';
import type { Ingredient } from '../src/lib/types.ts';

function ingredient(overrides: Partial<Ingredient> & { name: string }): Ingredient {
	return {
		id: 1,
		kcal_per_100g: 100,
		protein_per_100g: 10,
		carbs_per_100g: 10,
		fat_per_100g: 5,
		piece_weight_g: null,
		shelf_life_fridge_days: null,
		shelf_life_freezer_months: null,
		freezer_suitability: null,
		is_staple: false,
		is_carb_base: false,
		barcode: null,
		source: 'seed',
		...overrides
	};
}

const MINCE = ingredient({
	name: 'Hackfleisch gemischt',
	shelf_life_fridge_days: 1,
	shelf_life_freezer_months: 3,
	freezer_suitability: 'green'
});
const BEANS = ingredient({
	name: 'Kidneybohnen (Dose)',
	shelf_life_fridge_days: 3,
	shelf_life_freezer_months: 6,
	freezer_suitability: 'green'
});
const CUCUMBER = ingredient({
	name: 'Gurke',
	shelf_life_fridge_days: 7,
	shelf_life_freezer_months: null,
	freezer_suitability: 'red'
});
const SALT = ingredient({ name: 'Salz' });

const CHILI = [MINCE, BEANS];

test('the fridge date follows the weakest ingredient', () => {
	// SPEC.md section 6.5: produced_at + min(shelf_life_fridge_days).
	const produced = new Date(2026, 0, 10);
	const date = expiresAt(produced, CHILI, 'fridge');

	assert.equal(date?.getDate(), 11);
	assert.equal(date?.getMonth(), 0);
});

test('the freezer date uses calendar months, not 30-day blocks', () => {
	// SPEC.md section 6.5: produced_at + min(shelf_life_freezer_months) as a
	// relativedelta month. 31 January + 1 month is 28 February (2026 is not a
	// leap year), which a 30-day approximation would get wrong.
	const produced = new Date(2026, 0, 31);
	const date = expiresAt(produced, [MINCE], 'freezer');

	assert.equal(date?.getFullYear(), 2026);
	assert.equal(date?.getMonth(), 3, 'three months later');
	assert.equal(date?.getDate(), 30, 'April has 30 days');
});

test('a month rollover clamps instead of overflowing', () => {
	const date = expiresAt(new Date(2026, 0, 31), [ingredient({ name: 'X', shelf_life_freezer_months: 1 })], 'freezer');

	assert.equal(date?.getMonth(), 1, 'February');
	assert.equal(date?.getDate(), 28, 'clamped to the last day of February');
});

test('ingredients without a shelf-life value are ignored', () => {
	const { ingredient: weakest, value } = limitingIngredient([SALT, BEANS, MINCE], 'fridge');

	assert.equal(weakest?.name, 'Hackfleisch gemischt');
	assert.equal(value, 1);
});

test('a dish whose ingredients all lack a value stays unknown', () => {
	// SPEC.md section 6.5: no value anywhere → None, displayed as "unbekannt".
	assert.equal(expiresAt(new Date(2026, 0, 10), [SALT], 'fridge'), null);
	assert.equal(limitingIngredient([SALT], 'freezer').value, null);
});

test('the freezer blocker only lists ingredients that carry a value', () => {
	// Gurke is "red" but has no freezer months; section 6.5 only warns for
	// batches that would actually be stored.
	assert.deepEqual(freezerBlockers(CHILI), []);
	assert.deepEqual(freezerBlockers([...CHILI, CUCUMBER]), ['Gurke']);
	assert.deepEqual(freezerBlockers([ingredient({ name: 'Ohne Wert', freezer_suitability: 'red' })]), []);
});

test('a freezer row needs confirmation exactly when a blocker exists', () => {
	assert.equal(needsFreezerConfirmation([{ storage: 'freezer' }], [...CHILI, CUCUMBER]), true);
	assert.equal(needsFreezerConfirmation([{ storage: 'fridge' }], [...CHILI, CUCUMBER]), false);
	assert.equal(needsFreezerConfirmation([{ storage: 'freezer' }], CHILI), false);
});

test('the countdown colour turns amber within two days and red once expired', () => {
	// SPEC.md section 9.6: green > 2 days, amber ≤ 2 days, red expired.
	const today = new Date(2026, 5, 10);
	assert.equal(expiryLevel(new Date(2026, 5, 20), today), 'green');
	assert.equal(expiryLevel(new Date(2026, 5, 13), today), 'green');
	assert.equal(expiryLevel(new Date(2026, 5, 12), today), 'amber');
	assert.equal(expiryLevel(new Date(2026, 5, 10), today), 'amber');
	assert.equal(expiryLevel(new Date(2026, 5, 9), today), 'red');
	assert.equal(expiryLevel(null, today), 'unknown');
});

test('the countdown counts whole days and names the edges', () => {
	const today = new Date(2026, 5, 10);
	assert.equal(daysUntil(new Date(2026, 5, 13), today), 3);
	assert.equal(formatCountdown(new Date(2026, 5, 10), today), 'heute');
	assert.equal(formatCountdown(new Date(2026, 5, 11), today), 'noch 1 Tag');
	assert.equal(formatCountdown(new Date(2026, 5, 13), today), 'noch 3 Tage');
	assert.equal(formatCountdown(new Date(2026, 5, 9), today), 'abgelaufen');
	assert.equal(formatCountdown(null, today), 'unbekannt');
});

test('formatDate renders dd.MM.yyyy', () => {
	assert.equal(formatDate(new Date(2026, 0, 5)), '05.01.2026');
	assert.equal(formatDate(null), 'unbekannt');
});

test('the split sum may not exceed the cooked weight', () => {
	// SPEC.md section 6.5: the sum of fill_weight_g must not exceed the weight.
	assert.equal(fitsWithin(1400, 1400), true);
	assert.equal(fitsWithin(1400.4, 1400), false);
	assert.equal(fitsWithin(1400, null), true, 'no weight to exceed yet');
	assert.equal(remainingGrams(1000, 1400), 400);
	assert.equal(remainingGrams(1600, 1400), 0, 'never negative');
	assert.equal(remainingGrams(1000, null), null);
});

test('totalFillG sums the rows in whole grams', () => {
	assert.equal(totalFillG([{ fill_weight_g: 350 }, { fill_weight_g: 349.6 }]), 700);
	assert.equal(totalFillG([]), 0);
});
