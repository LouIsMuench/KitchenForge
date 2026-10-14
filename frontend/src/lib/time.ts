/**
 * Time expressions in step text (SPEC.md section 6.3).
 *
 * The recognised pattern is exactly the one the specification fixes:
 *   (\d+(?:[.,]\d+)?)\s*(Minuten?|min|Sekunden?|sek|s|Stunden?|h)
 *
 * The editor (SPEC.md section 9.3) uses this to show a duration chip preview
 * under a step field. The timer store and dock that consume the same detection
 * are phase 2 (SPEC.md section 12).
 */

export interface DetectedDuration {
	/** The raw matched text, e.g. "12 Min". */
	text: string;
	/** Position of the match inside the source string. */
	index: number;
	seconds: number;
	/** Human label for the chip, e.g. "12 Min". */
	label: string;
}

// The unit set of SPEC.md section 6.3 — `Minuten?|min|Sekunden?|sek|s|Stunden?|h`
// — with two corrections the specification's literal alternation gets wrong:
// longer spellings come first, and the one-letter units `s`/`h` must sit on a
// word boundary. Without that, `s` matched the first letter of every word
// starting with S and the earlier alternatives could never win, so
// "2 Stunden köcheln" became 2 seconds and "2 Scheiben", "2 Stück" or
// "Schritt 2 sautieren" produced phantom timers.
const TIME_PATTERN = /(\d+(?:[.,]\d+)?)\s*(Minuten?|min|Sekunden?|sek|Stunden?|h\b|s\b)/gi;

function unitSeconds(unit: string): number {
	const normalised = unit.toLowerCase();
	if (normalised.startsWith('min')) return 60;
	if (normalised.startsWith('h') || normalised.startsWith('stund')) return 3600;
	return 1; // seconds: "Sekunden", "sek", "s"
}

/** SPEC.md section 8: a duration beyond 24 h is not allowed. */
export const MAX_DURATION_SECONDS = 24 * 60 * 60;

/** Return every recognised time expression in the text, in order. */
export function findDurations(text: string): DetectedDuration[] {
	const found: DetectedDuration[] = [];
	// A fresh regex per call keeps `lastIndex` from leaking across calls.
	const pattern = new RegExp(TIME_PATTERN.source, TIME_PATTERN.flags);
	let match: RegExpExecArray | null;
	while ((match = pattern.exec(text)) !== null) {
		const amount = Number.parseFloat(match[1].replace(',', '.'));
		if (!Number.isFinite(amount)) continue;
		const seconds = Math.round(amount * unitSeconds(match[2]));
		if (seconds <= 0 || seconds > MAX_DURATION_SECONDS) continue;
		found.push({
			text: match[0],
			index: match.index,
			seconds,
			label: formatDuration(seconds)
		});
	}
	return found;
}

/** The first recognised duration, which pre-fills the explicit duration field. */
export function firstDuration(text: string): DetectedDuration | null {
	return findDurations(text)[0] ?? null;
}

/** Render seconds as a compact German label, e.g. "12 Min" or "45 Sek". */
export function formatDuration(seconds: number): string {
	if (seconds >= 3600) {
		const hours = seconds / 3600;
		return `${round(hours)} Std`;
	}
	if (seconds >= 60) {
		return `${round(seconds / 60)} Min`;
	}
	return `${Math.round(seconds)} Sek`;
}

function round(value: number): number {
	return Number.isInteger(value) ? value : Math.round(value * 10) / 10;
}
