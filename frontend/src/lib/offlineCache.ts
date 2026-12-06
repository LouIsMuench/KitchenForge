/**
 * Read-only offline cache for the Android APK (SPEC.md section 9.0).
 *
 * The browser build gets this from the service worker (NetworkFirst on GET
 * /api); the APK has no service worker, so `request()` keeps the last good
 * answer of each data read in localStorage and falls back to it when the Pi is
 * unreachable. Kept free of browser globals so Node tests can load it.
 */

/** The part of localStorage the cache needs (injected for tests). */
export interface KeyValueStore {
	getItem(key: string): string | null;
	setItem(key: string, value: string): void;
}

const PREFIX = 'kitchenforge.cache:';

// Data reads only: health, auth, AI settings and import jobs must never be
// answered from a stale copy (a cached "running" job would poll forever).
const CACHEABLE = /^\/api\/(recipes|ingredients|tags|pantry|batches|container-profiles|cook-sessions)(\/|\?|$)/;

export function isCacheable(path: string): boolean {
	return CACHEABLE.test(path);
}

/** The cached body for a full request URL, or undefined. */
export function readCache(store: KeyValueStore, url: string): unknown {
	const raw = store.getItem(PREFIX + url);
	if (raw === null) return undefined;
	try {
		return JSON.parse(raw);
	} catch {
		return undefined;
	}
}

export function writeCache(store: KeyValueStore, url: string, body: unknown): void {
	try {
		store.setItem(PREFIX + url, JSON.stringify(body));
	} catch {
		// shortcut: a full localStorage (~5 MB) just stops caching new reads;
		// move to IndexedDB if a household ever outgrows it.
	}
}
