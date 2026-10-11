/**
 * Barcode scanning helpers (SPEC.md sections 6.7 and 9.8).
 *
 * Section 2 fixes the mechanism: the *native* `BarcodeDetector` API, no ZXing.
 * The API only exists on some browsers — Chrome on Android has it, iOS Safari
 * and most desktop browsers do not — and section 12 explicitly puts iOS support
 * out of scope: where it is missing the scanner button is hidden and a hint is
 * shown instead.
 *
 * The pure parts (support check, code normalisation, the warning text) live here
 * so `npm test` can cover them without a camera.
 */

/** Minimal shape of the parts of `BarcodeDetector` this app uses. */
export interface DetectedBarcode {
	rawValue: string;
}

interface BarcodeDetectorLike {
	detect: (source: CanvasImageSource) => Promise<DetectedBarcode[]>;
}

interface BarcodeDetectorConstructor {
	new (options?: { formats?: string[] }): BarcodeDetectorLike;
	getSupportedFormats?: () => Promise<string[]>;
}

/** SPEC.md section 6.7: the barcode formats a grocery product can carry. */
export const SCAN_FORMATS = ['ean_13', 'ean_8', 'upc_a', 'upc_e', 'code_128'];

/** SPEC.md section 9.8: shown where the browser cannot scan at all. */
export const UNSUPPORTED_HINT =
	'Scannen ist in diesem Browser nicht verfügbar. Bitte die Zutat manuell anlegen oder einen Barcode eingeben.';

/**
 * Whether the native scanner is available (SPEC.md sections 2 and 9.8).
 *
 * Requires both `BarcodeDetector` and `navigator.mediaDevices.getUserMedia`,
 * because a detector without a camera cannot scan anything.
 */
export function isScanSupported(scope: {
	BarcodeDetector?: unknown;
	navigator?: { mediaDevices?: { getUserMedia?: unknown } };
} = globalThis as unknown as {
	BarcodeDetector?: unknown;
	navigator?: { mediaDevices?: { getUserMedia?: unknown } };
}): boolean {
	const hasDetector = typeof scope.BarcodeDetector === 'function';
	const hasCamera = typeof scope.navigator?.mediaDevices?.getUserMedia === 'function';
	return hasDetector && hasCamera;
}

/** A `BarcodeDetector` instance, or `null` where the browser lacks the API. */
export function createDetector(
	scope: { BarcodeDetector?: BarcodeDetectorConstructor } = globalThis as unknown as {
		BarcodeDetector?: BarcodeDetectorConstructor;
	}
): BarcodeDetectorLike | null {
	if (typeof scope.BarcodeDetector !== 'function') return null;
	try {
		return new scope.BarcodeDetector({ formats: SCAN_FORMATS });
	} catch {
		// A browser may expose the constructor yet reject our format list.
		return null;
	}
}

/**
 * Normalise a scanned or typed code (SPEC.md section 6.7).
 *
 * The backend accepts 6–20 digits; doing the same here means a bad type-in is
 * caught before a pointless request. Returns `null` for anything invalid.
 */
export function normaliseBarcode(raw: string): string | null {
	const cleaned = raw.trim();
	if (!/^\d{6,20}$/.test(cleaned)) return null;
	return cleaned;
}

/** The most common scan result of all: the code the user typed by hand. */
export function isManualEntryValid(raw: string): boolean {
	return normaliseBarcode(raw) !== null;
}
