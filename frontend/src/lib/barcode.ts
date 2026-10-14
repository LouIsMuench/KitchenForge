/**
 * Barcode scanning helpers (SPEC.md sections 6.7 and 9.8).
 *
 * Section 2 fixes the mechanism: the *native* `BarcodeDetector` API, no ZXing.
 * The API only exists on some browsers — Chrome on Android has it, iOS Safari
 * and most desktop browsers do not — and section 12 explicitly puts iOS support
 * out of scope. CHANGES.md C2 revised the consequence: the scanner button is no
 * longer hidden on such browsers, it stays visible but disabled with a tooltip
 * saying what is missing (`scanBlocker`).
 *
 * The pure parts (support check, code normalisation, the hint texts) live here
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

/**
 * SPEC.md section 6.7 / CHANGES.md C2: the formats a grocery barcode can carry.
 *
 * The list is exactly the one C2 names; a superset would make Chromium reject
 * `new BarcodeDetector({formats})` outright, which would leave the scanner dead.
 */
export const SCAN_FORMATS = ['ean_13', 'ean_8', 'upc_a', 'upc_e'];

/** SPEC.md section 9.8: shown where the browser has no `BarcodeDetector`. */
export const UNSUPPORTED_HINT =
	'Scanner benötigt Chrome – dieser Browser kann Barcodes nicht lesen. Bitte die Zutat manuell anlegen oder den Barcode eintippen.';

/** CHANGES.md C2: the scanner needs HTTPS, i.e. the Tailscale URL. */
export const INSECURE_CONTEXT_HINT =
	'Scanner benötigt HTTPS (Tailscale-URL) und Chrome. Über eine unverschlüsselte Adresse erlaubt der Browser keinen Kamerazugriff – bitte die Tailscale-Adresse öffnen oder den Barcode eintippen.';

/** A browser that has the detector but grants no camera at all. */
export const NO_CAMERA_HINT =
	'Keine Kamera verfügbar. Bitte den Barcode manuell eintippen oder die Zutat anlegen.';

/**
 * Whether the native scanner is usable here (SPEC.md sections 2 and 9.8).
 *
 * CHANGES.md C2: three things must hold, and all three are checked —
 *  * `BarcodeDetector` exists (Chrome/Android; section 12 puts iOS out of scope),
 *  * a camera is reachable, because a detector without one cannot scan,
 *  * the page is a *secure context*, because `getUserMedia` only works over
 *    HTTPS. On the plain http://LAN-IP address the button therefore stays
 *    visible but disabled rather than disappearing.
 */
export function isScanSupported(scope: {
	BarcodeDetector?: unknown;
	isSecureContext?: boolean;
	navigator?: { mediaDevices?: { getUserMedia?: unknown } };
} = globalThis as unknown as {
	BarcodeDetector?: unknown;
	isSecureContext?: boolean;
	navigator?: { mediaDevices?: { getUserMedia?: unknown } };
}): boolean {
	// Delegates so the boolean and the reason can never drift apart.
	return scanBlocker(scope) === null;
}

/**
 * Which of the three requirements is missing (CHANGES.md C2).
 *
 * Returns `null` when scanning works; otherwise a German sentence naming what
 * to fix, so the disabled button and the modal can explain themselves.
 */
export function scanBlocker(scope: {
	BarcodeDetector?: unknown;
	isSecureContext?: boolean;
	navigator?: { mediaDevices?: { getUserMedia?: unknown } };
} = globalThis as unknown as {
	BarcodeDetector?: unknown;
	isSecureContext?: boolean;
	navigator?: { mediaDevices?: { getUserMedia?: unknown } };
}): string | null {
	if (typeof scope.BarcodeDetector !== 'function') return UNSUPPORTED_HINT;
	if (scope.isSecureContext !== true) return INSECURE_CONTEXT_HINT;
	if (typeof scope.navigator?.mediaDevices?.getUserMedia !== 'function') {
		return NO_CAMERA_HINT;
	}
	return null;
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
