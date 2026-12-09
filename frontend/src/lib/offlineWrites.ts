/**
 * What an offline write shows until the Pi answers (SPEC.md section 2,
 * stage B): the entity the backend would return, built from the cached
 * catalogue. Derived values use the frontend mirrors (`macros.ts`, `mhd.ts`);
 * the backend recomputes all of them when the op reaches it.
 */

import type {
	Batch,
	Ingredient,
	IngredientWrite,
	PantryItem,
	PantryItemWrite,
	RecipeDetail,
	RecipeWrite,
	StorageLocation,
	Tag
} from './types.ts';
import { computeMacros, contribution, round1 } from './macros.ts';
import { expiresAt } from './mhd.ts';

export function ingredientResult(id: number, payload: Partial<IngredientWrite>, previous?: Ingredient): Ingredient {
	return {
		piece_weight_g: null,
		shelf_life_fridge_days: null,
		shelf_life_freezer_months: null,
		freezer_suitability: null,
		is_staple: false,
		is_carb_base: false,
		barcode: null,
		source: 'manual',
		kcal_per_100g: 0,
		protein_per_100g: 0,
		carbs_per_100g: 0,
		fat_per_100g: 0,
		...previous,
		...payload,
		name: (payload.name ?? previous?.name ?? '').trim(),
		id
	};
}

export function pantryResult(id: number, payload: PantryItemWrite, ingredient: Ingredient, now: Date): PantryItem {
	return {
		id,
		ingredient_id: payload.ingredient_id,
		quantity_g: payload.quantity_g ?? null,
		expires_at: payload.expires_at ?? null,
		updated_at: now.toISOString(),
		ingredient
	};
}

/** Local calendar date as `YYYY-MM-DD`, the backend's `date` format. */
function isoDate(date: Date): string {
	const pad = (n: number) => String(n).padStart(2, '0');
	return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
}

/**
 * A batch after `consumed`/`storage` changed. A storage switch recomputes the
 * MHD from the dish's ingredients when the recipe is cached, else it is shown
 * as unknown until the sync.
 */
export function batchResult(
	previous: Batch,
	patch: { consumed?: boolean; storage?: StorageLocation },
	dishIngredients: Ingredient[] | null
): Batch {
	const next = { ...previous, ...patch };
	if (patch.storage && patch.storage !== previous.storage) {
		const date = dishIngredients ? expiresAt(new Date(previous.produced_at), dishIngredients, patch.storage) : null;
		next.expires_at = date ? isoDate(date) : null;
	}
	return next;
}

const PLACEHOLDER = 1_000_000_000;

/**
 * A recipe as the detail page shows it. Lines, steps and new tags get
 * placeholder IDs: unique (pages key lists by them) and never negative
 * (negative numbers are temp IDs). The auto taxonomy keeps its previous value.
 * TODO(ANNahme): the auto protein/carb tags of a recipe created offline stay
 * empty until the sync; the backend computes them (SPEC.md 6.2).
 */
export function recipeResult(
	id: number,
	payload: RecipeWrite,
	catalogue: Ingredient[],
	tags: Tag[],
	now: Date,
	previous?: RecipeDetail
): RecipeDetail {
	const byId = new Map(catalogue.map((ingredient) => [ingredient.id, ingredient]));
	const lines = payload.ingredients.flatMap((line, position) => {
		const ingredient = byId.get(line.ingredient_id);
		if (!ingredient) return [];
		return [
			{
				id: PLACEHOLDER + position,
				ingredient_id: line.ingredient_id,
				amount_g: line.amount_g,
				is_optional: line.is_optional,
				position,
				ingredient,
				contribution: round1(contribution(line.amount_g, ingredient))
			}
		];
	});
	return {
		id,
		title: payload.title.trim(),
		description: payload.description,
		servings: payload.servings,
		image_path: previous?.image_path ?? null,
		image_url: previous?.image_url ?? null,
		auto_protein_source: previous?.auto_protein_source ?? null,
		auto_carb_base: previous?.auto_carb_base ?? null,
		created_at: previous?.created_at ?? now.toISOString(),
		updated_at: now.toISOString(),
		tags: payload.tags.map(
			(name, index) =>
				tags.find((tag) => tag.name.toLowerCase() === name.toLowerCase()) ?? { id: PLACEHOLDER + index, name }
		),
		macros: computeMacros(lines, payload.servings),
		ingredients: lines,
		steps: payload.steps.map((step, position) => ({ id: PLACEHOLDER + position, position, ...step }))
	};
}
