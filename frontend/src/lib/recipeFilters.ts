/**
 * Overview filters in the URL (phase 11c, U1): `?q=&tag=&tag=&protein=&carb=&sort=`,
 * so they survive "open a recipe, go back" and a reload. Pure, so
 * `tests/recipeFilters.test.ts` covers parsing, the round trip and filtering.
 *
 * TODO(ANNahme): the plan names `q`, `tag` and `sort`; the protein source and
 * the carb base (SPEC §9.1 dropdowns, now in the filter sheet) travel as
 * `protein=` and `carb=` the same way.
 */

import type { RecipeSort, RecipeSummary } from './types';

export interface RecipeFilters {
	q: string;
	tags: string[];
	protein: string;
	carb: string;
	sort: RecipeSort;
}

export const SORTS: { value: RecipeSort; label: string }[] = [
	{ value: 'newest', label: 'Neueste' },
	{ value: 'name', label: 'Name' },
	{ value: 'kcal', label: 'kcal/\u200bPortion' }
];

export const NO_FILTERS: RecipeFilters = { q: '', tags: [], protein: '', carb: '', sort: 'newest' };

export function parseFilters(params: URLSearchParams): RecipeFilters {
	const sort = params.get('sort');
	return {
		q: params.get('q') ?? '',
		tags: [...new Set(params.getAll('tag').filter(Boolean))],
		protein: params.get('protein') ?? '',
		carb: params.get('carb') ?? '',
		sort: SORTS.some((s) => s.value === sort) ? (sort as RecipeSort) : 'newest'
	};
}

/** `?…` for the given filters, or '' when nothing is set (a clean `/`). */
export function filtersToSearch(f: RecipeFilters): string {
	const params = new URLSearchParams();
	if (f.q.trim()) params.set('q', f.q.trim());
	for (const tag of f.tags) params.append('tag', tag);
	if (f.protein) params.set('protein', f.protein);
	if (f.carb) params.set('carb', f.carb);
	if (f.sort !== 'newest') params.set('sort', f.sort);
	const s = params.toString();
	return s ? `?${s}` : '';
}

/** Filters chosen in the sheet (the search field and the sort are not counted). */
export function activeFilterCount(f: RecipeFilters): number {
	return f.tags.length + (f.protein ? 1 : 0) + (f.carb ? 1 : 0);
}

export function isFiltered(f: RecipeFilters): boolean {
	return f.q.trim() !== '' || activeFilterCount(f) > 0;
}

export function applyFilters(recipes: RecipeSummary[], f: RecipeFilters): RecipeSummary[] {
	const needle = f.q.trim().toLowerCase();
	const result = recipes.filter((recipe) => {
		if (needle) {
			const haystack = [recipe.title, recipe.description ?? '', ...recipe.tags.map((t) => t.name)].join(' ').toLowerCase();
			if (!haystack.includes(needle)) return false;
		}
		const names = recipe.tags.map((t) => t.name);
		if (!f.tags.every((tag) => names.includes(tag))) return false;
		if (f.protein && recipe.auto_protein_source !== f.protein) return false;
		if (f.carb && recipe.auto_carb_base !== f.carb) return false;
		return true;
	});
	if (f.sort === 'name') result.sort((a, b) => a.title.localeCompare(b.title, 'de'));
	else if (f.sort === 'kcal') result.sort((a, b) => a.macros.per_serving.kcal - b.macros.per_serving.kcal);
	else result.sort((a, b) => Date.parse(b.created_at) - Date.parse(a.created_at));
	return result;
}
