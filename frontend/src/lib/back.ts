/**
 * Shell navigation rules (phase 11b): which nav entry a route belongs to,
 * which routes are main pages, where "Zurück" leads, and what Android's back
 * button does. Pure, so `tests/back.test.ts` covers it; no `$app` imports.
 */

/** The four main pages: on a phone only these show the bottom nav (decision 7). */
export const MAIN_PAGES = ['/', '/vorrat', '/mealprep', '/einstellungen'] as const;
export type Section = (typeof MAIN_PAGES)[number];

function trim(path: string): string {
	return path.length > 1 ? path.replace(/\/+$/, '') : path;
}

export function isMainPage(path: string): boolean {
	return (MAIN_PAGES as readonly string[]).includes(trim(path));
}

/**
 * The nav entry a route lights up (G2): recipes and cooking belong to
 * "Rezepte", the ingredient catalogue to "Einstellungen" (it is reached from
 * there). Null for routes outside the nav (login, dev gallery).
 */
export function navSection(path: string): Section | null {
	const p = trim(path);
	if (p === '/' || p.startsWith('/rezepte') || p.startsWith('/kochen')) return '/';
	if (p.startsWith('/zutaten')) return '/einstellungen';
	for (const main of MAIN_PAGES) if (main !== '/' && (p === main || p.startsWith(`${main}/`))) return main;
	return null;
}

/**
 * Where "Zurück" goes when there is no in-app history to return to (a deep
 * link, a reload): the logical parent of the route.
 */
export function parentOf(path: string): string {
	const p = trim(path);
	const edit = p.match(/^\/rezepte\/([^/]+)\/bearbeiten$/);
	if (edit) return `/rezepte/${edit[1]}`;
	if (p.startsWith('/zutaten')) return '/einstellungen';
	return '/';
}

export type BackAction =
	{ kind: 'close-overlay' } | { kind: 'history' } | { kind: 'navigate'; to: string } | { kind: 'exit' };

/**
 * Android back (item 10): the topmost overlay first; otherwise one page back
 * (through the history when the app itself got here, else to the parent);
 * on a main page the app is left.
 */
export function decideBack(state: { overlayOpen: boolean; path: string; inAppDepth: number }): BackAction {
	if (state.overlayOpen) return { kind: 'close-overlay' };
	if (isMainPage(state.path)) return { kind: 'exit' };
	if (state.inAppDepth > 0) return { kind: 'history' };
	return { kind: 'navigate', to: parentOf(state.path) };
}

/**
 * In-app history depth after a navigation, from SvelteKit's navigation type:
 * a fresh load starts at 0, a link or goto adds one (a replaceState one does
 * not), a popstate moves by its delta. Never negative.
 */
export function nextDepth(depth: number, nav: { type: string; delta?: number; replace?: boolean }): number {
	if (nav.type === 'enter') return 0;
	if (nav.type === 'popstate') return Math.max(0, depth + (nav.delta ?? -1));
	if (nav.replace) return depth;
	return depth + 1;
}
