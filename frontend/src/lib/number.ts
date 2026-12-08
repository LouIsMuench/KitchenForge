/**
 * Decimal input with a German comma (phase 11a NumberField). Empty or
 * unreadable text is `null`, never 0: a cleared field must not snap to 0 (F1).
 */
export function parseDecimal(text: string): number | null {
	const t = text.trim().replace(',', '.');
	if (t === '' || !/^-?\d*\.?\d+$|^-?\d+\.$/.test(t)) return null;
	return Number(t);
}

export function formatDecimal(value: number | null | undefined): string {
	return value == null || !Number.isFinite(value) ? '' : String(value).replace('.', ',');
}
