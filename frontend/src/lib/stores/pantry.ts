/**
 * Pantry store (SPEC.md sections 6.6 and 9.7).
 *
 * A thin, cached mirror of `/api/pantry` and `/api/pantry/match` so the two tabs
 * of the Vorrat screen share one load. It is deliberately not a caching layer
 * with its own truth: the backend stays the authority (SPEC.md section 6.1), and
 * every mutation refetches the affected view rather than patching values locally
 * — the coverage of *every* recipe changes when one ingredient is stocked.
 */

import { writable, type Readable, type Writable } from 'svelte/store';
import {
	deletePantryItem as apiDelete,
	listPantry,
	matchRecipes,
	savePantryItem
} from '$lib/api';
import type { PantryItem, PantryItemWrite, RecipeCoverage } from '$lib/types';

export const pantryItems: Writable<PantryItem[]> = writable([]);
export const coverage: Writable<RecipeCoverage[]> = writable([]);

/** False while the pantry has never been loaded successfully. */
export const pantryLoaded: Writable<boolean> = writable(false);
export const pantryLoading: Writable<boolean> = writable(false);

/** SPEC.md section 9.7: only recipes from 60 % coverage are listed. */
export const MIN_VISIBLE_COVERAGE = 60;

/**
 * The recipes the "Was kann ich kochen?" tab shows: everything at ⚪ or better,
 * sorted the way section 6.6 asks (the backend already sorted them).
 */
export const visibleCoverage: Readable<RecipeCoverage[]> = {
	subscribe(run) {
		return coverage.subscribe((list) =>
			run(list.filter((entry) => entry.coverage_percent >= MIN_VISIBLE_COVERAGE))
		);
	}
};

/** Load the stocked ingredients and the coverage list together. */
export async function loadPantry(): Promise<void> {
	pantryLoading.set(true);
	try {
		const [items, matches] = await Promise.all([listPantry(), matchRecipes()]);
		pantryItems.set(items);
		coverage.set(matches);
		pantryLoaded.set(true);
	} finally {
		pantryLoading.set(false);
	}
}

/** Add an ingredient or update its amount/date, then refresh both views. */
export async function saveItem(payload: PantryItemWrite): Promise<PantryItem> {
	const saved = await savePantryItem(payload);
	await loadPantry();
	return saved;
}

/** Remove an ingredient from the pantry, then refresh both views. */
export async function removeItem(id: number): Promise<void> {
	await apiDelete(id);
	await loadPantry();
}

/** True when the given ingredient id is already in stock. */
export function isStocked(items: PantryItem[], ingredientId: number): boolean {
	return items.some((item) => item.ingredient_id === ingredientId);
}
