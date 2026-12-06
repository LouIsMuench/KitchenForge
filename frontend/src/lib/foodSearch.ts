/**
 * Pure parts of the Open Food Facts search and the label photo (SPEC.md
 * section 6.7), ported from openMacro. Free of Svelte and `api.ts`, so Node
 * tests can load it.
 */

import type { BarcodeProduct, IngredientWrite, LabelField, LabelReading } from './types';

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

const NUTRIENTS = ['kcal_per_100g', 'protein_per_100g', 'carbs_per_100g', 'fat_per_100g'] as const;

/**
 * The ingredient form's values for a search hit or a scanned product. A value
 * OFF lacks (or the backend dropped as implausible) becomes 0 and is listed in
 * `missing`, so the form flags it "Bitte prüfen" instead of saving 0 silently.
 */
export function productDraft(product: BarcodeProduct): {
	values: Partial<IngredientWrite>;
	missing: LabelField[];
} {
	const values: Partial<IngredientWrite> = {
		name: nameWithBrand(product.product_name, product.brand),
		barcode: product.barcode
	};
	const missing: LabelField[] = [];
	for (const field of NUTRIENTS) {
		const value = product[field];
		if (value === null || value === undefined) missing.push(field);
		values[field] = value ?? 0;
	}
	return { values, missing };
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
