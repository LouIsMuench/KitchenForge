/**
 * Where the API lives.
 *
 * In the browser the Pi serves app and API from one origin, so every request
 * stays a relative path. Inside the Android APK (apk/, SPEC.md section 2) the
 * app is bundled and runs at http://localhost; the Pi is reached at the
 * home-network address the user enters in the settings and keeps in
 * localStorage. Kept free of Svelte/browser-only imports so Node tests can
 * load it.
 */

const STORAGE_KEY = 'kitchenforge.server';
const DEFAULT_PORT = 8000;

/** True inside the Capacitor shell (the bridge injects `window.Capacitor`). */
export function isNativeApp(): boolean {
	const cap = (globalThis as { Capacitor?: { isNativePlatform?: () => boolean } }).Capacitor;
	return typeof cap?.isNativePlatform === 'function' && cap.isNativePlatform();
}

/**
 * Turn what the user typed into an origin: `192.168.1.20` →
 * `http://192.168.1.20:8000`. Accepts an optional scheme and port and ignores a
 * trailing path. Returns null for anything that is not a host.
 */
export function normalizeServer(input: string): string | null {
	const raw = input.trim();
	if (!raw) return null;
	const withScheme = /^[a-z][a-z0-9+.-]*:\/\//i.test(raw) ? raw : `http://${raw}`;
	let url: URL;
	try {
		url = new URL(withScheme);
	} catch {
		return null;
	}
	if (url.protocol !== 'http:' && url.protocol !== 'https:') return null;
	if (!url.hostname || url.username || url.password) return null;
	// `new URL` drops the port when it equals the scheme default, so only an
	// input without any port gets the KitchenForge default.
	const explicitPort = /^[a-z]+:\/\/(\[[^\]]+\]|[^/:?#]+):\d+/i.test(withScheme);
	const port = explicitPort ? url.port : String(DEFAULT_PORT);
	return `${url.protocol}//${url.hostname}${port ? `:${port}` : ''}`;
}

/** The configured server origin, or null (web build: always null). */
export function getServer(): string | null {
	if (!isNativeApp()) return null;
	try {
		return localStorage.getItem(STORAGE_KEY);
	} catch {
		return null;
	}
}

export function setServer(origin: string): void {
	localStorage.setItem(STORAGE_KEY, origin);
}

/** True when the APK still needs a server address before anything works. */
export function needsServerSetup(): boolean {
	return isNativeApp() && !getServer();
}

/**
 * Absolute URL for a backend path (`/api/...`, `/images/...`). Leaves anything
 * that is not a root-relative path alone (blob:, data:, absolute URLs).
 */
export function apiUrl(path: string, server: string | null = getServer()): string {
	if (!server || !path.startsWith('/')) return path;
	return `${server}${path}`;
}
