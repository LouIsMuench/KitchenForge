/**
 * Where the API lives.
 *
 * In the browser the Pi serves app and API from one origin, so every request
 * stays a relative path. Inside the Android APK (apk/, SPEC.md section 2) the
 * app is bundled and runs at http://localhost; the Pi is reached at one of two
 * addresses the user enters in the settings (home network, Tailscale), kept in
 * localStorage. Kept free of Svelte/browser-only imports so Node tests can
 * load it.
 */

export type ServerSlot = 'home' | 'tailscale';

const STORAGE_KEYS: Record<ServerSlot, string> = {
	home: 'kitchenforge.server',
	tailscale: 'kitchenforge.server.tailscale'
};
const ACTIVE_KEY = 'kitchenforge.server.active';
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

/** The address stored in a slot, or null (web build: always null). */
export function getAddress(slot: ServerSlot): string | null {
	if (!isNativeApp()) return null;
	try {
		return localStorage.getItem(STORAGE_KEYS[slot]);
	} catch {
		return null;
	}
}

/** The slot in use; a slot without an address gives way to the other one. */
export function getActiveSlot(): ServerSlot {
	if (!getAddress('tailscale')) return 'home';
	if (!getAddress('home')) return 'tailscale';
	return localStorage.getItem(ACTIVE_KEY) === 'tailscale' ? 'tailscale' : 'home';
}

/** The server origin in use, or null (web build: always null). */
export function getServer(): string | null {
	return getAddress(getActiveSlot());
}

export function setAddress(slot: ServerSlot, origin: string | null): void {
	if (origin) localStorage.setItem(STORAGE_KEYS[slot], origin);
	else localStorage.removeItem(STORAGE_KEYS[slot]);
}

export function setActiveSlot(slot: ServerSlot): void {
	localStorage.setItem(ACTIVE_KEY, slot);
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
