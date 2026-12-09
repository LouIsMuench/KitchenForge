/**
 * Camera and barcode in the APK, copied from openMacro (platform/camera.ts,
 * platform/index.ts `scanBarcodeNative`). The plugins live in `apk/` only;
 * they are called through the bridge's `Capacitor.nativePromise`, so the
 * web build bundles none of their JS.
 */

type Bridge = { nativePromise?: (plugin: string, method: string, options?: object) => Promise<unknown> };

function call<T>(plugin: string, method: string, options: object = {}): Promise<T> {
	const cap = (globalThis as { Capacitor?: Bridge }).Capacitor;
	if (!cap?.nativePromise) return Promise.reject(new Error('no-native'));
	return cap.nativePromise(plugin, method, options) as Promise<T>;
}

export class CameraDeniedError extends Error {
	constructor() {
		super('camera-denied');
		this.name = 'CameraDeniedError';
	}
}

/**
 * One photo from `@capacitor/camera`: the system asks "camera or gallery".
 * `null` = cancelled; throws `CameraDeniedError` when the permission was refused.
 */
export async function takePhoto(): Promise<File | null> {
	try {
		const photo = await call<{ dataUrl?: string }>('Camera', 'getPhoto', {
			resultType: 'dataUrl',
			source: 'PROMPT',
			quality: 85
		});
		if (!photo.dataUrl) return null;
		const [head, b64] = photo.dataUrl.split(',');
		const bytes = Uint8Array.from(atob(b64), (ch) => ch.charCodeAt(0));
		const type = head.match(/data:([^;]+)/)?.[1] ?? 'image/jpeg';
		return new File([bytes], `label.${type.split('/')[1] ?? 'jpg'}`, { type });
	} catch (e) {
		const msg = String((e as Error)?.message ?? e);
		if (/denied|permission/i.test(msg)) throw new CameraDeniedError();
		return null; // cancelled by the user
	}
}

/**
 * Google's ML Kit code scanner: its own camera screen, no camera permission.
 * `null` when cancelled; throws when the scanner is unavailable.
 */
export async function scanBarcodeNative(): Promise<string | null> {
	const { available } = await call<{ available: boolean }>(
		'BarcodeScanner',
		'isGoogleBarcodeScannerModuleAvailable'
	);
	if (!available) await call('BarcodeScanner', 'installGoogleBarcodeScannerModule');
	try {
		const { barcodes } = await call<{ barcodes: { rawValue: string }[] }>('BarcodeScanner', 'scan', {
			formats: ['EAN_13', 'EAN_8', 'UPC_A', 'UPC_E']
		});
		return barcodes[0]?.rawValue ?? null;
	} catch (e) {
		if (String((e as Error)?.message ?? e).toLowerCase().includes('cancel')) return null;
		throw e;
	}
}

/**
 * Leave the app from a main page (phase 11b, item 10): BackButtonPlugin in
 * apk/ moves the task to the background. Outside the APK this does nothing.
 */
export async function exitApp(): Promise<void> {
	try {
		await call('BackButton', 'exitApp');
	} catch {
		// no native bridge (browser): nothing to leave
	}
}

/** True inside the APK, where the Capacitor bridge answers native calls. */
export function hasNativeBridge(): boolean {
	return typeof (globalThis as { Capacitor?: Bridge }).Capacitor?.nativePromise === 'function';
}

/**
 * Phase 11d (K5): keep the display on while cooking. The APK's WebView has no
 * `navigator.wakeLock`, so KeepAwakePlugin in apk/ sets FLAG_KEEP_SCREEN_ON on
 * the activity window. Rejects outside the APK.
 */
export function setKeepScreenOn(on: boolean): Promise<void> {
	return call('KeepAwake', on ? 'keepOn' : 'allowSleep');
}
