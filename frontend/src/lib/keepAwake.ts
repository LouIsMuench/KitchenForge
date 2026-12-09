/**
 * "Bildschirm anlassen" in the cooking mode (phase 11d, K5).
 *
 * APK first: the Android WebView has no `navigator.wakeLock`, so the native
 * KeepAwakePlugin sets FLAG_KEEP_SCREEN_ON on the window. In a browser the
 * Screen Wake Lock API is used; the browser drops that lock whenever the page
 * is hidden, so it is requested again on `visibilitychange`. Both sides fail
 * quietly: a display that still goes dark is no reason for an error.
 */

// Explicit ".ts": loaded directly by Node's test runner (tests/keepAwake.test.ts).
import { hasNativeBridge, setKeepScreenOn } from './native.ts';

type Sentinel = { release(): Promise<void> };
type WakeLockApi = { request(type: 'screen'): Promise<Sentinel> };

/** The user's choice, remembered across sessions. */
export const KEEP_AWAKE_KEY = 'kitchenforge.keepAwake';

function wakeLockApi(): WakeLockApi | null {
	const nav = (globalThis as { navigator?: { wakeLock?: WakeLockApi } }).navigator;
	return nav?.wakeLock ?? null;
}

/** Whether this device can keep the display on at all. */
export function keepAwakeSupported(): boolean {
	return hasNativeBridge() || wakeLockApi() !== null;
}

/**
 * The stored preference; on by default while cooking.
 * TODO(ANNahme): "Bildschirm anlassen" starts switched on (decision 5 asks
 * for a wake lock with a switch, not for its default).
 */
export function readKeepAwake(): boolean {
	try {
		return globalThis.localStorage?.getItem(KEEP_AWAKE_KEY) !== 'off';
	} catch {
		return true;
	}
}

export function writeKeepAwake(on: boolean): void {
	try {
		globalThis.localStorage?.setItem(KEEP_AWAKE_KEY, on ? 'on' : 'off');
	} catch {
		// private mode: the choice just is not remembered
	}
}

/**
 * One controller per page. `set(true)` holds the display on until
 * `set(false)`; call `set(false)` when leaving the page, or the APK window
 * keeps its flag for every other screen too.
 */
export function createKeepAwake() {
	let wanted = false;
	let sentinel: Sentinel | null = null;
	let listening = false;
	/** A request in flight: a second one (visibilitychange during set) would leak a lock. */
	let requesting = false;

	async function requestLock() {
		const api = wakeLockApi();
		if (!api || sentinel || requesting || !wanted) return;
		requesting = true;
		try {
			const lock = await api.request('screen');
			if (wanted && !sentinel) sentinel = lock;
			else void lock.release().catch(() => {});
		} catch {
			// denied (hidden page, battery saver): nothing to do
		} finally {
			requesting = false;
		}
	}

	function onVisibility() {
		if (globalThis.document?.visibilityState !== 'visible') {
			sentinel = null; // the browser released it
			return;
		}
		void requestLock();
	}

	async function set(on: boolean): Promise<void> {
		wanted = on;
		if (hasNativeBridge()) {
			try {
				await setKeepScreenOn(on);
			} catch {
				// an APK built before 11d has no KeepAwake plugin
			}
			return;
		}
		const doc = globalThis.document;
		if (on) {
			if (doc && !listening) {
				doc.addEventListener('visibilitychange', onVisibility);
				listening = true;
			}
			await requestLock();
		} else {
			if (doc && listening) {
				doc.removeEventListener('visibilitychange', onVisibility);
				listening = false;
			}
			const lock = sentinel;
			sentinel = null;
			await lock?.release().catch(() => {});
		}
	}

	return { set, isOn: () => wanted };
}
