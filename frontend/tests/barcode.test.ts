/**
 * Barcode helper tests (SPEC.md sections 6.7 and 9.8, phase 5).
 *
 * Pure Node's built-in runner — no extra dependency — see `npm test`. The
 * native `BarcodeDetector` needs a camera, so only the pure parts are covered.
 */

import assert from 'node:assert/strict';
import test from 'node:test';

import {
	createDetector,
	INSECURE_CONTEXT_HINT,
	isManualEntryValid,
	isScanSupported,
	NO_CAMERA_HINT,
	normaliseBarcode,
	SCAN_FORMATS,
	scanBlocker,
	UNSUPPORTED_HINT
} from '../src/lib/barcode.ts';

test('normaliseBarcode accepts EAN-8, EAN-13 and UPC-A', () => {
	assert.equal(normaliseBarcode('12345678'), '12345678');
	assert.equal(normaliseBarcode('4012345678901'), '4012345678901');
	assert.equal(normaliseBarcode('012345678905'), '012345678905');
});

test('normaliseBarcode trims surrounding whitespace', () => {
	assert.equal(normaliseBarcode('  4012345678901\n'), '4012345678901');
});

test('normaliseBarcode rejects non-digits and wrong lengths', () => {
	assert.equal(normaliseBarcode(''), null);
	assert.equal(normaliseBarcode('12345'), null); // too short
	assert.equal(normaliseBarcode('1'.repeat(21)), null); // too long
	assert.equal(normaliseBarcode('40123456789AB'), null);
	assert.equal(normaliseBarcode('4012 3456 78901'), null);
});

test('isManualEntryValid mirrors the backend range', () => {
	assert.equal(isManualEntryValid('4012345678901'), true);
	assert.equal(isManualEntryValid('abc'), false);
});

test('isScanSupported needs the detector, a camera and a secure context', () => {
	// CHANGES.md C2: all three requirements, otherwise the button is disabled.
	assert.equal(isScanSupported({}), false);
	assert.equal(
		isScanSupported({
			BarcodeDetector: function BarcodeDetector() {},
			isSecureContext: true,
			navigator: { mediaDevices: { getUserMedia: () => {} } }
		}),
		true
	);
	// A detector without a camera cannot scan anything.
	assert.equal(
		isScanSupported({
			BarcodeDetector: function BarcodeDetector() {},
			isSecureContext: true
		}),
		false
	);
	// CHANGES.md C2: over http://LAN-IP the browser refuses the camera, so the
	// button is disabled rather than dead.
	assert.equal(
		isScanSupported({
			BarcodeDetector: function BarcodeDetector() {},
			isSecureContext: false,
			navigator: { mediaDevices: { getUserMedia: () => {} } }
		}),
		false
	);
});

test('scanBlocker names the missing requirement (CHANGES.md C2)', () => {
	assert.equal(
		scanBlocker({
			BarcodeDetector: function BarcodeDetector() {},
			isSecureContext: true,
			navigator: { mediaDevices: { getUserMedia: () => {} } }
		}),
		null
	);
	assert.equal(scanBlocker({}), UNSUPPORTED_HINT);
	assert.equal(
		scanBlocker({
			BarcodeDetector: function BarcodeDetector() {},
			isSecureContext: false,
			navigator: { mediaDevices: { getUserMedia: () => {} } }
		}),
		INSECURE_CONTEXT_HINT
	);
	assert.equal(
		scanBlocker({ BarcodeDetector: function BarcodeDetector() {}, isSecureContext: true }),
		NO_CAMERA_HINT
	);
	// The HTTPS hint is the one the DoD asks for.
	assert.match(INSECURE_CONTEXT_HINT, /HTTPS \(Tailscale-URL\)/);
});

test('SCAN_FORMATS is exactly the list CHANGES.md C2 names', () => {
	// A superset makes Chromium reject the constructor, so this must not grow.
	assert.deepEqual(SCAN_FORMATS, ['ean_13', 'ean_8', 'upc_a', 'upc_e']);
});

test('createDetector returns null where the API is missing', () => {
	assert.equal(createDetector({}), null);
});

test('createDetector swallows a constructor that rejects the formats', () => {
	const scope = {
		BarcodeDetector: function BarcodeDetector() {
			throw new Error('unsupported format');
		} as unknown as new (options?: { formats?: string[] }) => {
			detect: (source: CanvasImageSource) => Promise<{ rawValue: string }[]>;
		}
	};
	assert.equal(createDetector(scope), null);
});
