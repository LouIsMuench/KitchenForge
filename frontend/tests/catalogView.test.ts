/** Phase 11e view helpers: coverage badges, suitability, the Z1 recipe links. */

import assert from 'node:assert/strict';
import test from 'node:test';

import { blockingRecipes, coverageLook, shelfLine, suitabilityLook } from '../src/lib/catalogView.ts';

test('coverage badges use icon + words, never emoji', () => {
	assert.deepEqual(coverageLook({ level: 'green', coverage_percent: 100, missing: [] }).label, 'Sofort kochbar');
	assert.equal(coverageLook({ level: 'yellow', coverage_percent: 80, missing: [1] }).label, 'Es fehlt 1');
	assert.equal(coverageLook({ level: 'yellow', coverage_percent: 80, missing: [1, 2] }).label, 'Es fehlen 2');
	const grey = coverageLook({ level: 'grey', coverage_percent: 66.6, missing: [1, 2, 3] });
	assert.equal(grey.label, 'Inspiration 67 %');
	assert.equal(grey.icon, 'lightbulb');
});

test('suitability falls back to "keine Angabe"', () => {
	assert.equal(suitabilityLook('red').label, 'nicht einfrieren');
	assert.equal(suitabilityLook(null).label, 'keine Angabe');
	assert.equal(suitabilityLook('purple').icon, 'info');
});

test('blockingRecipes finds the quoted titles of the 409 message', () => {
	const message =
		'Zutat „Reis“ wird in 2 Rezept(en) verwendet und kann nicht gelöscht werden: „Hähnchen-Reis-Bowl“, „Chili con Carne“.';
	const recipes = [
		{ id: 1, title: 'Hähnchen-Reis-Bowl' },
		{ id: 2, title: 'Overnight Oats' },
		{ id: 3, title: 'Chili con Carne' },
		{ id: 4, title: 'Reis' } // the ingredient's own name is quoted before the colon
	];
	assert.deepEqual(
		blockingRecipes(message, recipes).map((r) => r.id),
		[1, 3]
	);
	assert.deepEqual(blockingRecipes('Zutat „X“ ist in 1 Kochvorgang erfasst.', recipes.slice(0, 3)), []);
});

test('shelfLine drops missing parts', () => {
	assert.equal(
		shelfLine({ piece_weight_g: 55, shelf_life_fridge_days: 1, shelf_life_freezer_months: 6 }),
		'Stück 55 g · Kühlschrank 1 Tag · TK 6 Monate'
	);
	assert.equal(shelfLine({ piece_weight_g: null, shelf_life_fridge_days: null, shelf_life_freezer_months: null }), '');
});
