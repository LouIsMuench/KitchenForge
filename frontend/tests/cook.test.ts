/**
 * Cook maths tests (SPEC.md section 6.4).
 *
 * Pure Node's built-in runner — no extra dependency — see `npm test`. These
 * mirror the backend formulas so the completion card's live preview cannot
 * drift from the values the server stores.
 */

import assert from 'node:assert/strict';
import test from 'node:test';

import {
	clearCheckedSteps,
	cookedPer100g,
	netWeight,
	parseGrams,
	plateMacros,
	readCheckedSteps,
	stepCheckKey,
	writeCheckedSteps
} from '../src/lib/cook.ts';
import type { MacroValues } from '../src/lib/types.ts';

const RAW: MacroValues = { kcal: 1018, protein: 111.6, carbs: 155.2, fat: 12.4 };

test('netWeight subtracts the tare and rounds to whole grams', () => {
	// SPEC.md section 6.4: cooked_weight_g = brutto - tare_weight_g.
	assert.equal(netWeight(1700, 1200), 500);
	assert.equal(netWeight(1700.6, 1200), 501);
});

test('netWeight rejects a non-positive result instead of showing it', () => {
	// SPEC.md section 8: cooked_weight_g <= 0 is a message, not a value.
	assert.equal(netWeight(1200, 1200), null);
	assert.equal(netWeight(1000, 1200), null);
	assert.equal(netWeight(Number.NaN, 1200), null);
});

test('cookedPer100g scales the raw total by 100 / net weight', () => {
	// SPEC.md section 6.4: Naehrwert_roh_gesamt / cooked_weight_g * 100.
	const per100g = cookedPer100g(RAW, 500);

	assert.equal(per100g.kcal, round(RAW.kcal / 5));
	assert.equal(per100g.protein, round1(RAW.protein / 5));
	assert.equal(per100g.carbs, round1(RAW.carbs / 5));
	assert.equal(per100g.fat, round1(RAW.fat / 5));
});

test('cookedPer100g returns zeros for a non-positive weight', () => {
	assert.deepEqual(cookedPer100g(RAW, 0), { kcal: 0, protein: 0, carbs: 0, fat: 0 });
	assert.deepEqual(cookedPer100g(RAW, -5), { kcal: 0, protein: 0, carbs: 0, fat: 0 });
});

test('evaporating water concentrates the per-100g values', () => {
	// The phase 3 DoD: a lighter finished dish is denser in every macro. The
	// raw dish weighs 1018 g here, so that case is the "no water lost" baseline.
	const baseline = cookedPer100g(RAW, 1018);
	const concentrated = cookedPer100g(RAW, 400);

	assert.ok(concentrated.kcal > baseline.kcal);
	assert.ok(concentrated.protein > baseline.protein);
});

test('plateMacros multiplies the per-100g values by grams / 100', () => {
	// SPEC.md section 6.4 plate calculator.
	const per100g: MacroValues = { kcal: 204, protein: 22.3, carbs: 31, fat: 2.5 };

	const plate = plateMacros(per100g, 250);

	assert.equal(plate.kcal, 510);
	assert.equal(plate.protein, 55.8);
	assert.equal(plate.carbs, 77.5);
	assert.equal(plate.fat, 6.3);
});

test('parseGrams accepts German decimal commas and rejects junk', () => {
	// SPEC.md section 4: amounts are entered in 1 g steps.
	assert.equal(parseGrams('250'), 250);
	assert.equal(parseGrams(' 250,4 '), 250);
	assert.equal(parseGrams('0'), null);
	assert.equal(parseGrams('-3'), null);
	assert.equal(parseGrams(''), null);
	assert.equal(parseGrams('abc'), null);
});

test('parseGrams accepts what a number input actually binds', () => {
	// Svelte's bind:value on <input type="number"> yields a number, or null
	// when the field is cleared — never the initial string.
	assert.equal(parseGrams(1700), 1700);
	assert.equal(parseGrams(249.6), 250);
	assert.equal(parseGrams(null), null);
	assert.equal(parseGrams(undefined), null);
	assert.equal(parseGrams(0), null);
});

test('step tick-off state round-trips through localStorage', () => {
	// SPEC.md section 9.4: the check state is persisted per session id.
	const store = new Map<string, string>();
	(globalThis as { localStorage?: unknown }).localStorage = {
		getItem: (key: string) => store.get(key) ?? null,
		setItem: (key: string, value: string) => void store.set(key, value),
		removeItem: (key: string) => void store.delete(key)
	};

	writeCheckedSteps(7, [0, 2, 3]);
	assert.deepEqual(readCheckedSteps(7), [0, 2, 3]);
	assert.equal(stepCheckKey(7), 'kitchenforge.cook.7.steps');
	// A different session must not see the other's ticks.
	assert.deepEqual(readCheckedSteps(8), []);

	// Corrupt data must not throw.
	store.set(stepCheckKey(7), '{"nope":true}');
	assert.deepEqual(readCheckedSteps(7), []);

	// Session ids are reused after a backup import: the leftover entry of the
	// old session must not pre-tick a cook that merely got the same id.
	writeCheckedSteps(9, [0, 1, 2, 3, 4], '2026-12-01T10:00:00Z');
	assert.deepEqual(readCheckedSteps(9, '2026-12-01T10:00:00Z'), [0, 1, 2, 3, 4]);
	assert.deepEqual(readCheckedSteps(9, '2026-12-24T08:00:00Z'), []);
	// Positions the session does not have are dropped either way.
	assert.deepEqual(readCheckedSteps(9, '2026-12-01T10:00:00Z', 3), [0, 1, 2]);

	// An entry of the old plain-array format carries no stamp, so a session
	// that asks for one does not get it (the id may have been reused).
	store.set(stepCheckKey(9), '[0, 2]');
	assert.deepEqual(readCheckedSteps(9, '2026-12-24T08:00:00Z'), []);
	assert.deepEqual(readCheckedSteps(9), [0, 2]);

	// A finished session forgets its ticks.
	clearCheckedSteps(9);
	assert.deepEqual(readCheckedSteps(9, '2026-12-01T10:00:00Z', 3), []);

	delete (globalThis as { localStorage?: unknown }).localStorage;
});

/** SPEC.md section 4: kcal whole, P/C/F 0.1 g. */
function round(value: number): number {
	return Math.round(value);
}

function round1(value: number): number {
	return Math.round(value * 10) / 10;
}
