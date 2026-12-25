/**
 * Pure parts of the Open Food Facts search and the label photo (SPEC.md
 * section 6.7), ported from openMacro. Free of Svelte and `api.ts`, so Node
 * tests can load it.
 */

import type { BarcodeProduct, FoodSearchResult, IngredientWrite, LabelField, LabelReading } from './types';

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

/** Preparation words say nothing about which food it is. */
const PREPARATION = /^(frisch|gekocht|getrocknet|gemischt|gehackt|gerieben|gewürfelt|geschnitten|tiefgekühlt|roh)(e|er|es|en)?$/;

function foodWords(text: string): string[] {
	const words = text.toLowerCase().match(/[\p{L}\p{N}]+/gu) ?? [];
	return words.filter((word) => !PREPARATION.test(word));
}

/** Same word, give or take a German plural ending: "Zwiebel"/"Zwiebeln", not "Zwiebelsuppe". */
function sameWord(a: string, b: string): boolean {
	const [short, long] = a.length <= b.length ? [a, b] : [b, a];
	return short === long || (short.length >= 3 && long.length - short.length <= 2 && long.startsWith(short));
}

/**
 * The hit to suggest for an imported name: complete nutrients, every word of
 * the name in the product name, and as few other words as possible. Null
 * rather than a poor guess.
 */
export function bestHit(name: string, products: BarcodeProduct[]): BarcodeProduct | null {
	const wanted = foodWords(name);
	if (wanted.length === 0) return null;
	let best: BarcodeProduct | null = null;
	let fewest = Infinity;
	for (const product of products) {
		const words = foodWords(product.product_name);
		if (words.length >= fewest || productDraft(product).missing.length > 0) continue;
		if (!wanted.every((word) => words.some((other) => sameWord(word, other)))) continue;
		best = product;
		fewest = words.length;
	}
	return best;
}

/**
 * Catalogue entries sharing a word (or a part of a compound) with the query,
 * longest overlap first: "Hähnchenbrustfilet frisch" finds "Hähnchenbrust, roh".
 */
export function similarIngredients<T extends { name: string }>(query: string, items: T[]): T[] {
	const long = (text: string) => foodWords(text).filter((word) => word.length >= 4);
	const wanted = long(query);
	return items
		.map((item) => {
			const overlaps = long(item.name).flatMap((word) =>
				wanted.filter((w) => w.includes(word) || word.includes(w)).map((w) => Math.min(w.length, word.length))
			);
			return { item, score: Math.max(0, ...overlaps) };
		})
		.filter(({ score }) => score > 0)
		.sort((a, b) => b.score - a.score)
		.slice(0, 5)
		.map(({ item }) => item);
}

/** Format one decimal the German way (search rows). */
export function fmt1(value: number | null | undefined): string {
	return (value ?? 0).toLocaleString('de-DE', { maximumFractionDigits: 1 });
}

/* ------------------------------------------------------------ OFF search
 * Copied from openMacro (lib/openFoodFacts.ts `searchOnce`): the phone asks
 * world.openfoodfacts.org/cgi/search.pl itself (CORS), not the Pi. */

export const OFF_SEARCH_URL = 'https://world.openfoodfacts.org/cgi/search.pl';
const OFF_FIELDS = 'code,product_name,product_name_de,product_name_en,generic_name,brands,nutriments,countries_tags';
export const OFF_TIMEOUT_MS = 8000;
const PAGE_SIZE = 24;
const KJ_PER_KCAL = 4.184;
const MAX_KCAL_100G = 905;

/** OFF is overloaded or slow (503/429, time-out, CORS-less error page): retry. */
export class OffBusyError extends Error {}

type OffProduct = {
	code?: string;
	product_name?: string;
	product_name_de?: string;
	product_name_en?: string;
	generic_name?: string;
	brands?: string;
	nutriments?: Record<string, unknown>;
	countries_tags?: string[];
};

const num = (v: unknown): number | null => {
	const n = typeof v === 'string' ? Number(v) : v;
	return typeof n === 'number' && Number.isFinite(n) ? n : null;
};
/** (100, 101] is rounding noise and capped; below 0 or above 101 is missing. */
const grams100 = (v: unknown): number | null => {
	const g = num(v);
	if (g === null || g < 0 || g > 101) return null;
	return Math.round(Math.min(g, 100) * 10) / 10;
};
const kcalInRange = (v: number | null): v is number => v !== null && v >= 0 && v <= MAX_KCAL_100G;

/** Sold in Germany and a German name first (search.pl cannot filter by country). */
export function germanRank(p: OffProduct): number {
	return (
		Number(!!p.product_name_de?.trim()) +
		Number(!!p.countries_tags?.some((c) => c === 'en:germany' || c === 'en:deutschland'))
	);
}

/** A search hit, or null without a digit code or plausible energy. Missing macros stay null. */
export function parseOffProduct(p: OffProduct): BarcodeProduct | null {
	const code = (p.code ?? '').trim();
	const n = p.nutriments ?? {};
	// A kcal field out of range is often the kJ number in the wrong field.
	const kcalField = num(n['energy-kcal_100g']);
	const kj = num(n.energy_100g);
	const fromKj = kj !== null ? kj / KJ_PER_KCAL : null;
	const kcal = kcalInRange(kcalField) ? kcalField : kcalInRange(fromKj) ? fromKj : null;
	if (!/^\d+$/.test(code) || kcal === null) return null;
	const name =
		(p.product_name_de || p.product_name || p.product_name_en || p.generic_name || '').trim() ||
		`Produkt ${code}`;
	return {
		barcode: code,
		product_name: name,
		brand: p.brands?.split(',')[0]?.trim() || null,
		kcal_per_100g: Math.round(kcal),
		protein_per_100g: grams100(n.proteins_100g),
		carbs_per_100g: grams100(n.carbohydrates_100g),
		fat_per_100g: grams100(n.fat_100g),
		source: 'off'
	};
}

/** One page of hits. Throws `OffBusyError` when worth retrying (see `withRetry`). */
export async function searchOff(
	query: string,
	page = 1,
	fetchImpl: typeof fetch = fetch
): Promise<FoodSearchResult> {
	// Adding cc/lc makes search.pl answer 503 (openMacro, Nov 2026): keep it plain.
	const params = new URLSearchParams({
		search_terms: query.trim(),
		search_simple: '1',
		action: 'process',
		json: '1',
		page_size: String(PAGE_SIZE),
		page: String(page),
		fields: OFF_FIELDS
	});
	const ctrl = new AbortController();
	const timer = setTimeout(() => ctrl.abort(), OFF_TIMEOUT_MS);
	let body: { products?: OffProduct[]; count?: number | string };
	try {
		const res = await fetchImpl(`${OFF_SEARCH_URL}?${params}`, {
			headers: { Accept: 'application/json' },
			signal: ctrl.signal
		});
		if (res.status === 503 || res.status === 429) throw new OffBusyError('busy');
		if (!res.ok) throw new Error(`Open Food Facts: HTTP ${res.status}`);
		body = await res.json();
	} catch (e) {
		// A time-out or OFF's CORS-less 503 page (a bare TypeError) is "busy".
		if (e instanceof OffBusyError || e instanceof TypeError || ctrl.signal.aborted) {
			throw new OffBusyError('busy');
		}
		throw e;
	} finally {
		clearTimeout(timer);
	}
	const seen = new Set<string>();
	const products = (body.products ?? []).filter((p) => {
		const code = p?.code ?? '';
		if (!code || seen.has(code)) return false;
		seen.add(code);
		return true;
	});
	products.sort((a, b) => germanRank(b) - germanRank(a));
	return {
		products: products.flatMap((p) => parseOffProduct(p) ?? []),
		more: page * PAGE_SIZE < Number(body.count ?? 0)
	};
}
