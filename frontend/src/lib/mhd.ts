/**
 * Mealprep shelf life (SPEC.md section 6.5, "schwächstes Glied").
 *
 * The frontend mirrors `backend/app/services/shelf_life.py` so the live MHD
 * preview of section 9.6 cannot drift from the date the server stores. The
 * backend stays the authority: the client never sends `expires_at`.
 *
 * - Fridge: `produced_at + min(shelf_life_fridge_days)` days
 * - Freezer: `produced_at + min(shelf_life_freezer_months)` calendar months
 *
 * Ingredients without the relevant value are ignored; if none of them has one
 * the date stays unknown, which section 6.5 renders as "unbekannt".
 */

import type { Ingredient, StorageLocation } from './types';

/** SPEC.md section 6.5: the freezer score that blocks a freezer batch. */
export const SUITABILITY_RED = 'red';

/** SPEC.md section 9.6: amber from two days before expiry, red once expired. */
export const AMBER_THRESHOLD_DAYS = 2;

export type ExpiryLevel = 'green' | 'amber' | 'red' | 'unknown';

/** The value an ingredient carries for the chosen storage, or `null`. */
export function shelfLifeValue(
	ingredient: Ingredient,
	storage: StorageLocation
): number | null {
	if (storage === 'freezer') return ingredient.shelf_life_freezer_months;
	return ingredient.shelf_life_fridge_days;
}

/**
 * The ingredient with the shortest shelf life and its value.
 *
 * Ingredients without a value are ignored (SPEC.md section 6.5). Ties keep the
 * first one seen so the result is deterministic for a given input order.
 */
export function limitingIngredient(
	ingredients: Ingredient[],
	storage: StorageLocation
): { ingredient: Ingredient | null; value: number | null } {
	let weakest: Ingredient | null = null;
	let weakestValue: number | null = null;
	for (const ingredient of ingredients) {
		const value = shelfLifeValue(ingredient, storage);
		if (value === null || value === undefined) continue;
		if (weakestValue === null || value < weakestValue) {
			weakest = ingredient;
			weakestValue = value;
		}
	}
	return { ingredient: weakest, value: weakestValue };
}

/**
 * Compute a container's expiry date (SPEC.md section 6.5).
 *
 * `producedAt` is the moment the dish was cooked; only its date part matters,
 * matching the backend's `produced_at.date()`. Calendar months are clamped to
 * the last day of the target month, the way `dateutil.relativedelta` does it
 * server-side: 31 January + 1 month is 28/29 February, not 3 March. Plain
 * `Date.setMonth` would overflow here, so the day is clamped by hand.
 */
export function expiresAt(
	producedAt: Date,
	ingredients: Ingredient[],
	storage: StorageLocation
): Date | null {
	const { value } = limitingIngredient(ingredients, storage);
	if (value === null) return null;
	const year = producedAt.getFullYear();
	const month = producedAt.getMonth();
	const day = producedAt.getDate();
	if (storage === 'freezer') return addMonths(year, month, day, value);
	return new Date(year, month, day + value);
}

/** `addMonths` with relativedelta semantics: the day clamps to the month end. */
function addMonths(year: number, month: number, day: number, months: number): Date {
	const target = new Date(year, month + months, 1);
	const lastDay = new Date(target.getFullYear(), target.getMonth() + 1, 0).getDate();
	return new Date(target.getFullYear(), target.getMonth(), Math.min(day, lastDay));
}

/** Names of ingredients that must not be frozen (SPEC.md section 6.5). */
export function freezerBlockers(ingredients: Ingredient[]): string[] {
	return ingredients
		.filter(
			(ingredient) =>
				ingredient.freezer_suitability === SUITABILITY_RED &&
				(ingredient.shelf_life_fridge_days !== null ||
					ingredient.shelf_life_freezer_months !== null)
		)
		.map((ingredient) => ingredient.name);
}

/** Whole days between today and the expiry date; negative once expired. */
export function daysUntil(expiresAt: Date, today: Date = new Date()): number {
	const from = new Date(today.getFullYear(), today.getMonth(), today.getDate());
	const to = new Date(expiresAt.getFullYear(), expiresAt.getMonth(), expiresAt.getDate());
	return Math.round((to.getTime() - from.getTime()) / 86_400_000);
}

/**
 * Colour of the countdown (SPEC.md section 9.6): green above two days, amber
 * within two days, red once expired. `null` means "unbekannt" — the UI shows a
 * neutral grey rather than pretending a date exists.
 */
export function expiryLevel(expiresAt: Date | null, today: Date = new Date()): ExpiryLevel {
	if (expiresAt === null) return 'unknown';
	const days = daysUntil(expiresAt, today);
	if (days < 0) return 'red';
	if (days <= AMBER_THRESHOLD_DAYS) return 'amber';
	return 'green';
}

/** Tailwind classes per level, matching the design tokens of SPEC.md 9.0. */
export function expiryClass(level: ExpiryLevel): string {
	switch (level) {
		case 'green':
			return 'text-green-600 dark:text-green-400';
		case 'amber':
			return 'text-amber-600 dark:text-amber-400';
		case 'red':
			return 'text-red-600 dark:text-red-400';
		default:
			return 'text-neutral-500 dark:text-neutral-400';
	}
}

/** A short German countdown for the inventory row (SPEC.md section 9.6). */
export function formatCountdown(expiresAt: Date | null, today: Date = new Date()): string {
	if (expiresAt === null) return 'unbekannt';
	const days = daysUntil(expiresAt, today);
	if (days < 0) return 'abgelaufen';
	if (days === 0) return 'heute';
	if (days === 1) return 'noch 1 Tag';
	return `noch ${days} Tage`;
}

/** `dd.MM.yyyy` — the format the spec's screens use for a date. */
export function formatDate(date: Date | null): string {
	if (date === null) return 'unbekannt';
	const day = String(date.getDate()).padStart(2, '0');
	const month = String(date.getMonth() + 1).padStart(2, '0');
	return `${day}.${month}.${date.getFullYear()}`;
}

/**
 * Parse a `yyyy-mm-dd` date from the API into a local date.
 *
 * `new Date('2026-01-11')` would parse as UTC midnight and can render as the
 * previous day west of Greenwich, so the parts are read explicitly.
 */
export function parseIsoDate(value: string | null): Date | null {
	if (!value) return null;
	const [year, month, day] = value.split('-').map(Number);
	if (!year || !month || !day) return null;
	return new Date(year, month - 1, day);
}

/**
 * SPEC.md section 6.5: the split sum must not exceed the dish's cooked weight.
 *
 * With no cooked weight (the manual arrangement of section 9.6 before a weight
 * was typed) there is nothing to exceed.
 */
export function fitsWithin(totalFillG: number, cookedWeightG: number | null): boolean {
	if (cookedWeightG === null) return true;
	return totalFillG <= cookedWeightG;
}

/** The dish's remaining grams, floored at zero, for the "Verteilt" footer. */
export function remainingGrams(
	totalFillG: number,
	cookedWeightG: number | null
): number | null {
	if (cookedWeightG === null) return null;
	return Math.max(0, Math.round(cookedWeightG - totalFillG));
}

/** Sum of the split rows, in whole grams (amounts are rounded to 1 g). */
export function totalFillG(lines: { fill_weight_g: number }[]): number {
	return Math.round(lines.reduce((sum, line) => sum + (line.fill_weight_g || 0), 0));
}

/** True when any row is set to freeze but the dish must not be frozen. */
export function needsFreezerConfirmation(
	lines: { storage: StorageLocation }[],
	ingredients: Ingredient[]
): boolean {
	if (!lines.some((line) => line.storage === 'freezer')) return false;
	return freezerBlockers(ingredients).length > 0;
}
