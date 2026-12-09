/**
 * App shell state (phase 11b): the open-overlay stack for Android's back
 * button, the page's action bar for the BottomStack, and the in-app history
 * depth behind "Zurück".
 */

import type { Snippet } from 'svelte';
import { writable } from 'svelte/store';
import { goto } from '$app/navigation';
import { page } from '$app/state';
import { decideBack, nextDepth, parentOf } from '$lib/back';
import { exitApp } from '$lib/native';

/* ----------------------------------------------------------- overlays */

/**
 * Close functions of the open Dialogs, Sheets and Menus, in opening order.
 * DOM order is not opening order (a dialog opened from inside another), so
 * every overlay registers itself when it opens.
 */
const overlays: (() => void)[] = [];

/** Register an open overlay; the returned function unregisters it. */
export function pushOverlay(close: () => void): () => void {
	overlays.push(close);
	return () => {
		const i = overlays.lastIndexOf(close);
		if (i >= 0) overlays.splice(i, 1);
	};
}

export function overlayOpen(): boolean {
	return overlays.length > 0;
}

/** Close the topmost overlay; false when none is open. */
export function closeTopOverlay(): boolean {
	const close = overlays.at(-1);
	if (!close) return false;
	close();
	return true;
}

/* --------------------------------------------------------- action bar */

/** The current page's action bar, rendered by the layout inside the BottomStack. */
export const actionBar = writable<Snippet | null>(null);

/* ------------------------------------------------------------ history */

let depth = 0;
let replacing = false;

/** Called from the layout's afterNavigate. */
export function trackNavigation(nav: { type: string; delta?: number }): void {
	depth = nextDepth(depth, { ...nav, replace: replacing });
	replacing = false;
}

/**
 * goto() that replaces the current history entry (and keeps the depth).
 * `quiet` keeps focus and scroll: for state kept in the URL (11c filters).
 */
export function replaceTo(url: string, quiet = false): Promise<void> {
	replacing = true;
	// A cancelled navigation (UnsavedGuard) never reaches afterNavigate.
	return goto(url, { replaceState: true, keepFocus: quiet, noScroll: quiet }).finally(() => {
		replacing = false;
	});
}

/**
 * "Zurück" (D1): back through the history when the app itself got here, so
 * scroll position and filters survive; after a deep link or reload to
 * `fallback` (default: the route's parent) instead.
 */
export function goBack(fallback?: string): void {
	if (depth > 0) history.back();
	else void replaceTo(fallback ?? parentOf(page.url.pathname));
}

export function canGoBack(): boolean {
	return depth > 0;
}

/** Android's back button in the APK (item 10), see lib/back.ts. */
export function handleNativeBack(): void {
	const action = decideBack({
		overlayOpen: overlayOpen(),
		path: page.url.pathname,
		inAppDepth: depth
	});
	if (action.kind === 'close-overlay') closeTopOverlay();
	else if (action.kind === 'history') history.back();
	else if (action.kind === 'navigate') void replaceTo(action.to);
	else void exitApp();
}
