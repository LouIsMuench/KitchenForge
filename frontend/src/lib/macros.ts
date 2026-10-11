/**
 * Macro maths for live recalculation (SPEC.md sections 6.1 and 4).
 *
 * The backend stays the authority on saved values; this mirror exists so the
 * editor's sticky bar and the detail page can update without a round trip. It
 * is deliberately the same formula: amount_g / 100 * value_per_100g, summed.
 */

import type { Ingredient, MacroValues, Macros, RecipeIngredient } from './types';

/** SPEC.md section 4: factor limits for the detail page scaling stepper. */
export const MIN_SCALE = 0.5;
export const MAX_SCALE = 10;

export const EMPTY_MACROS: MacroValues = { kcal: 0, protein: 0, carbs: 0, fat: 0 };

function add(a: MacroValues, b: MacroValues): MacroValues {
	return {
		kcal: a.kcal + b.kcal,
		protein: a.protein + b.protein,
		carbs: a.carbs + b.carbs,
		fat: a.fat + b.fat
	};
}

/** Contribution of one ingredient line. */
export function contribution(amountG: number, ingredient: Ingredient): MacroValues {
	const factor = amountG / 100;
	return {
		kcal: ingredient.kcal_per_100g * factor,
		protein: ingredient.protein_per_100g * factor,
		carbs: ingredient.carbs_per_100g * factor,
		fat: ingredient.fat_per_100g * factor
	};
}

export interface MacroLine {
	amount_g: number;
	ingredient: Ingredient;
}

/** Sum all lines, then split into total and per serving (SPEC.md 6.1). */
export function computeMacros(lines: MacroLine[], servings: number): Macros {
	let total: MacroValues = { kcal: 0, protein: 0, carbs: 0, fat: 0 };
	for (const line of lines) {
		total = add(total, contribution(line.amount_g, line.ingredient));
	}
	// servings >= 1 is enforced by the API; guard anyway so the UI cannot
	// divide by zero while the user is mid-edit (SPEC.md section 8).
	const divisor = servings >= 1 ? servings : 1;
	return {
		total: round1(total, 0),
		per_serving: round1(
			{
				kcal: total.kcal / divisor,
				protein: total.protein / divisor,
				carbs: total.carbs / divisor,
				fat: total.fat / divisor
			},
			0
		)
	};
}

/** SPEC.md section 4: kcal on whole numbers, P/C/F on 0.1 g. */
export function round1(values: MacroValues, kcalDecimals = 0): MacroValues {
	return {
		kcal: round(values.kcal, kcalDecimals),
		protein: round(values.protein, 1),
		carbs: round(values.carbs, 1),
		fat: round(values.fat, 1)
	};
}

function round(value: number, decimals: number): number {
	const factor = 10 ** decimals;
	return Math.round(value * factor) / factor;
}

/** Scale every macro value by a factor (detail page stepper). */
export function scaleMacros(values: MacroValues, factor: number): MacroValues {
	return round1(
		{
			kcal: values.kcal * factor,
			protein: values.protein * factor,
			carbs: values.carbs * factor,
			fat: values.fat * factor
		},
		0
	);
}

/** Convert a stored recipe line into the shape `computeMacros` expects. */
export function toLines(ingredients: RecipeIngredient[]): MacroLine[] {
	return ingredients.map((line) => ({
		amount_g: line.amount_g,
		ingredient: line.ingredient
	}));
}

/** SPEC.md section 4: scale steps follow the 0.5-10 range and are clamped. */
export function clampScale(factor: number): number {
	return Math.min(MAX_SCALE, Math.max(MIN_SCALE, factor));
}
