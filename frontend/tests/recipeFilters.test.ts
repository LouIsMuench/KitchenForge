/** Phase 11c, U1: overview filters live in the URL. */

import assert from 'node:assert/strict';
import test from 'node:test';

import {
	activeFilterCount,
	applyFilters,
	filtersToSearch,
	isFiltered,
	NO_FILTERS,
	parseFilters
} from '../src/lib/recipeFilters.ts';
import type { RecipeSummary } from '../src/lib/types';

function recipe(id: number, title: string, kcal: number, tags: string[], protein: string | null, created: string): RecipeSummary {
	const m = { kcal, protein: 0, carbs: 0, fat: 0 };
	return {
		id,
		title,
		description: null,
		servings: 2,
		image_path: null,
		image_url: null,
		auto_protein_source: protein,
		auto_carb_base: null,
		created_at: created,
		updated_at: created,
		tags: tags.map((name, i) => ({ id: i, name })),
		macros: { total: m, per_serving: m }
	};
}

const recipes = [
	recipe(1, 'Hähnchen-Bowl', 600, ['schnell', 'mealprep'], 'Hähnchen', '2026-12-01T10:00:00Z'),
	recipe(2, 'Apfelkuchen', 300, ['süß'], null, '2026-12-03T10:00:00Z'),
	recipe(3, 'Chili', 450, ['mealprep'], 'Rind', '2026-12-02T10:00:00Z')
];

test('an empty query string is no filter', () => {
	assert.deepEqual(parseFilters(new URLSearchParams('')), NO_FILTERS);
	assert.equal(filtersToSearch(NO_FILTERS), '');
});

test('round trip keeps every field, repeated tags and umlauts', () => {
	const f = { q: 'bowl', tags: ['mealprep', 'süß'], protein: 'Hähnchen', carb: 'Reis', sort: 'kcal' as const };
	const search = filtersToSearch(f);
	assert.equal(search, '?q=bowl&tag=mealprep&tag=s%C3%BC%C3%9F&protein=H%C3%A4hnchen&carb=Reis&sort=kcal');
	assert.deepEqual(parseFilters(new URLSearchParams(search)), f);
});

test('an unknown sort falls back to newest, duplicate tags collapse', () => {
	const f = parseFilters(new URLSearchParams('sort=evil&tag=a&tag=a&tag='));
	assert.equal(f.sort, 'newest');
	assert.deepEqual(f.tags, ['a']);
});

test('the counter covers the sheet filters, not search or sort', () => {
	const f = { ...NO_FILTERS, q: 'x', sort: 'name' as const, tags: ['a', 'b'], carb: 'Reis' };
	assert.equal(activeFilterCount(f), 3);
	assert.equal(isFiltered({ ...NO_FILTERS, sort: 'name' }), false);
	assert.equal(isFiltered({ ...NO_FILTERS, q: ' x ' }), true);
});

test('tags combine with AND, search covers title and tags, sorting applies', () => {
	assert.deepEqual(applyFilters(recipes, NO_FILTERS).map((r) => r.id), [2, 3, 1]);
	assert.deepEqual(applyFilters(recipes, { ...NO_FILTERS, tags: ['mealprep'] }).map((r) => r.id), [3, 1]);
	assert.deepEqual(applyFilters(recipes, { ...NO_FILTERS, tags: ['mealprep', 'schnell'] }).map((r) => r.id), [1]);
	assert.deepEqual(applyFilters(recipes, { ...NO_FILTERS, q: 'SÜSS'.toLowerCase().replace('ss', 'ß') }).map((r) => r.id), [2]);
	assert.deepEqual(applyFilters(recipes, { ...NO_FILTERS, protein: 'Rind' }).map((r) => r.id), [3]);
	assert.deepEqual(applyFilters(recipes, { ...NO_FILTERS, sort: 'kcal' }).map((r) => r.id), [2, 3, 1]);
	assert.deepEqual(applyFilters(recipes, { ...NO_FILTERS, sort: 'name' }).map((r) => r.id), [2, 3, 1]);
});

test('filtering never mutates the input list', () => {
	const before = recipes.map((r) => r.id);
	applyFilters(recipes, { ...NO_FILTERS, sort: 'kcal' });
	assert.deepEqual(recipes.map((r) => r.id), before);
});
