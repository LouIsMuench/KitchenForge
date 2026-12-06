/**
 * Pure parts of the Open Food Facts search and the label photo (SPEC.md
 * section 6.7), ported from openMacro. Free of Svelte and `api.ts`, so Node
 * tests can load it.
 */

import type { BarcodeProduct, IngredientWrite, LabelReading } from './types';

/**
 * openMacro's pauses before retry 1 and 2 (0.8 s, then 3.2 s); stays far below
 * OFF's ~10 searches per minute.
 */
export const RETRY_DELAYS_MS = [800, 3200];

const sleep = (ms: number) => new Promise<void>((resolve) => setTimeout(resolve, ms));

/**
 * Run `attempt`, retrying while `retryable(error)` holds. `onRetry(n)` fires
 * before retry `n` waits; the last error is thrown.
 */
export async function withRetry<T>(
	attempt: () => Promise<T>,
	retryable: (error: unknown) => boolean,
	{
		onRetry,
		wait = sleep,
		delays = RETRY_DELAYS_MS
	}: { onRetry?: (n: number) => void; wait?: (ms: number) => Promise<void>; delays?: number[] } = {}
): Promise<T> {
	for (let n = 0; ; n++) {
		try {
			return await attempt();
		} catch (error) {
			if (n >= delays.length || !retryable(error)) throw error;
			onRetry?.(n + 1);
			await wait(delays[n]);
		}
	}
}

/**
 * "Skyr Natur (Arla)". TODO(ANNahme): names are unique and there is no brand
 * column, so the brand goes into the name (openMacro keeps a brand field).
 */
export function nameWithBrand(name: string, brand?: string | null): string {
	const clean = name.trim();
	const b = brand?.trim();
	if (!b || clean.toLowerCase().includes(b.toLowerCase())) return clean;
	return `${clean} (${b})`;
}

/** The ingredient form's values for a search hit or a scanned product. */
export function productDraft(product: BarcodeProduct): Partial<IngredientWrite> {
	return {
		name: nameWithBrand(product.product_name, product.brand),
		kcal_per_100g: product.kcal_per_100g ?? 0,
		protein_per_100g: product.protein_per_100g ?? 0,
		carbs_per_100g: product.carbs_per_100g ?? 0,
		fat_per_100g: product.fat_per_100g ?? 0,
		barcode: product.barcode
	};
}

/**
 * The form's values from a label reading. Only what was read is set, so a
 * name the user already typed survives a photo without a name on it.
 */
export function labelDraft(reading: LabelReading): Partial<IngredientWrite> {
	const draft: Partial<IngredientWrite> = {};
	if (reading.name) draft.name = nameWithBrand(reading.name, reading.brand);
	if (reading.kcal_per_100g !== null) draft.kcal_per_100g = reading.kcal_per_100g;
	if (reading.protein_per_100g !== null) draft.protein_per_100g = reading.protein_per_100g;
	if (reading.carbs_per_100g !== null) draft.carbs_per_100g = reading.carbs_per_100g;
	if (reading.fat_per_100g !== null) draft.fat_per_100g = reading.fat_per_100g;
	return draft;
}

/** Format one decimal the German way (search rows). */
export function fmt1(value: number | null | undefined): string {
	return (value ?? 0).toLocaleString('de-DE', { maximumFractionDigits: 1 });
}
