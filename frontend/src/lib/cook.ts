/**
 * Cook mode maths (SPEC.md section 6.4).
 *
 * The backend is the authority on the stored values; these pure mirrors let the
 * completion card show the net weight, the per-100-g values and the plate
 * calculator live while the user types, and are unit-tested via `npm test`.
 */

import type { MacroValues } from './types';
// Explicit ".ts" extension: this module is loaded directly by Node's test
// runner (`npm test`), which — unlike Vite — does not resolve extensionless
// relative imports. `allowImportingTsExtensions` makes the type checker accept
// the form; the project is noEmit.
import { round1 } from './macros.ts';

/**
 * SPEC.md section 6.4: cooked_weight_g = brutto - tare_weight_g.
 *
 * Returns null when the result is not positive, so the caller can block
 * completion with a message instead of showing a nonsensical value
 * (SPEC.md section 8).
 */
export function netWeight(grossWeightG: number, tareWeightG: number): number | null {
	if (!Number.isFinite(grossWeightG) || !Number.isFinite(tareWeightG)) return null;
	const net = grossWeightG - tareWeightG;
	if (net <= 0) return null;
	// SPEC.md section 4: amounts are handled in whole grams.
	return Math.round(net);
}

/**
 * SPEC.md section 6.4: Naehrwert_gekocht_100g = Naehrwert_roh_gesamt / net * 100.
 *
 * `rawTotal` is the session's raw total (the backend's section 6.1 sum over the
 * actual amounts), not the recipe's original values.
 */
export function cookedPer100g(rawTotal: MacroValues, cookedWeightG: number): MacroValues {
	if (!Number.isFinite(cookedWeightG) || cookedWeightG <= 0) {
		return { kcal: 0, protein: 0, carbs: 0, fat: 0 };
	}
	const factor = 100 / cookedWeightG;
	return round1(
		{
			kcal: rawTotal.kcal * factor,
			protein: rawTotal.protein * factor,
			carbs: rawTotal.carbs * factor,
			fat: rawTotal.fat * factor
		},
		0
	);
}

/** SPEC.md section 6.4 plate calculator: per_100g * amount_g / 100. */
export function plateMacros(per100g: MacroValues, amountG: number): MacroValues {
	if (!Number.isFinite(amountG) || amountG < 0) {
		return { kcal: 0, protein: 0, carbs: 0, fat: 0 };
	}
	const factor = amountG / 100;
	return round1(
		{
			kcal: per100g.kcal * factor,
			protein: per100g.protein * factor,
			carbs: per100g.carbs * factor,
			fat: per100g.fat * factor
		},
		0
	);
}

/** SPEC.md sections 4 and 6.4: amounts are entered in 1 g steps. */
export function parseGrams(value: string | number | null | undefined): number | null {
	// `bind:value` on an <input type="number"> yields a number (or null when
	// cleared), not the string the state was initialised with — calling
	// `.trim()` on that crashed the cook-mode completion card.
	const normalised = String(value ?? '').trim().replace(',', '.');
	if (normalised === '') return null;
	const parsed = Number(normalised);
	if (!Number.isFinite(parsed) || parsed <= 0) return null;
	return Math.round(parsed);
}

/* ---------------------------------------------------- localStorage helpers */

/** SPEC.md section 9.4: the step tick-off state is keyed by the session id. */
export function stepCheckKey(sessionId: number): string {
	return `kitchenforge.cook.${sessionId}.steps`;
}

/**
 * Ticked step positions of a session.
 *
 * `startedAt` and `stepCount` bind the entry to this very session: ids are
 * reused after a backup import or a database reset, and the leftover entry of
 * the old session must not pre-tick a fresh cook — a skipped step is worse
 * than a re-tick.
 *
 * TODO(ANNahme): SPEC.md section 9.4 only says "Abhak-Status in localStorage
 * (Key: session-id)". The stored value carries the session's `started_at`
 * next to the positions, so an entry of an earlier session with the same id
 * is recognised; an entry of the old plain-array format is dropped for the
 * same reason, which re-ticks a cook that is running during an app update.
 */
export function readCheckedSteps(sessionId: number, startedAt?: string, stepCount?: number): number[] {
	if (typeof localStorage === 'undefined') return [];
	const stored = localStorage.getItem(stepCheckKey(sessionId));
	if (!stored) return [];
	try {
		const parsed = JSON.parse(stored) as unknown;
		const entry =
			Array.isArray(parsed) ? { at: undefined, positions: parsed } : (parsed as { at?: unknown; positions?: unknown });
		if (!Array.isArray(entry?.positions)) return [];
		if (startedAt !== undefined && entry.at !== startedAt) return [];
		return entry.positions.filter(
			(value): value is number =>
				Number.isInteger(value) && (stepCount === undefined || (value >= 0 && value < stepCount))
		);
	} catch {
		return [];
	}
}

/** Forget a session's ticks once it is finished or cancelled. */
export function clearCheckedSteps(sessionId: number): void {
	if (typeof localStorage === 'undefined') return;
	localStorage.removeItem(stepCheckKey(sessionId));
}

export function writeCheckedSteps(sessionId: number, positions: number[], startedAt?: string): void {
	if (typeof localStorage === 'undefined') return;
	localStorage.setItem(stepCheckKey(sessionId), JSON.stringify({ at: startedAt, positions }));
}
