/**
 * Phase 11e: pure view helpers for the pantry and the ingredient catalogue,
 * shared by /vorrat, /zutaten and /mealprep. No `$lib` imports, so
 * `tests/catalogView.test.ts` runs them under Node directly.
 *
 * Status is always icon + text, never colour or emoji alone (plan G7, V4, Z5).
 */

type Icon = 'check_circle' | 'warning' | 'block' | 'info' | 'shopping_basket' | 'lightbulb';
export type Look = { icon: Icon; tone: string; label: string };

/** Freezer suitability (SPEC.md 9.6/9.8): icon, token colour and words. */
export const SUITABILITY: Record<'green' | 'yellow' | 'red', Look> = {
	green: { icon: 'check_circle', tone: 'text-success', label: 'einfrierbar' },
	yellow: { icon: 'warning', tone: 'text-warning', label: 'bedingt einfrierbar' },
	red: { icon: 'block', tone: 'text-danger', label: 'nicht einfrieren' }
};
export const NO_SUITABILITY: Look = { icon: 'info', tone: 'text-text-2', label: 'keine Angabe' };

export function suitabilityLook(value: string | null | undefined): Look {
	return value && value in SUITABILITY ? SUITABILITY[value as keyof typeof SUITABILITY] : NO_SUITABILITY;
}

/**
 * Coverage badge of "Was kann ich kochen?" (SPEC.md 9.7, plan V4):
 * green "Sofort kochbar", yellow "Es fehlen n", otherwise "Inspiration x %".
 */
export function coverageLook(entry: { level: string; coverage_percent: number; missing: unknown[] }): Look {
	if (entry.level === 'green') return { icon: 'check_circle', tone: 'text-success', label: 'Sofort kochbar' };
	if (entry.level === 'yellow') {
		const n = entry.missing.length;
		return { icon: 'shopping_basket', tone: 'text-warning', label: n === 1 ? 'Es fehlt 1' : `Es fehlen ${n}` };
	}
	return { icon: 'lightbulb', tone: 'text-text-2', label: `Inspiration ${Math.round(entry.coverage_percent)} %` };
}

/**
 * Z1: the 409 of DELETE /api/ingredients/{id} names the blocking recipes only
 * as „Titel“ in a German sentence. The recipes whose quoted title occurs in it
 * become links in the dialog.
 * TODO(ANNahme): matched by title, so two recipes with the same title both
 * show; the backend message stays as it is, because the APK may talk to an
 * older Pi.
 */
export function blockingRecipes<T extends { title: string }>(message: string, recipes: T[]): T[] {
	// The list follows the colon; before it the ingredient's own name is quoted.
	// (A recipe title may contain a colon itself, so the first ': „' counts.)
	const start = message.indexOf(': „');
	if (start < 0) return [];
	const list = message.slice(start);
	return recipes.filter((recipe) => recipe.title.trim() !== '' && list.includes(`„${recipe.title}“`));
}

/** Short "Kühlschrank 3 T · TK 6 Mon" line for an ingredient row; empty parts drop out. */
export function shelfLine(item: {
	piece_weight_g: number | null;
	shelf_life_fridge_days: number | null;
	shelf_life_freezer_months: number | null;
}): string {
	const parts: string[] = [];
	if (item.piece_weight_g) parts.push(`Stück ${Math.round(item.piece_weight_g)} g`);
	if (item.shelf_life_fridge_days !== null) {
		const d = item.shelf_life_fridge_days;
		parts.push(`Kühlschrank ${d} ${d === 1 ? 'Tag' : 'Tage'}`);
	}
	if (item.shelf_life_freezer_months !== null) {
		const m = item.shelf_life_freezer_months;
		parts.push(`TK ${m} ${m === 1 ? 'Monat' : 'Monate'}`);
	}
	return parts.join(' · ');
}
