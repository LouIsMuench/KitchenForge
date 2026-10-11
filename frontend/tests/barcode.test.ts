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
	isManualEntryValid,
	isScanSupported,
	normaliseBarcode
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

test('isScanSupported needs both the detector and a camera', () => {
	// SPEC.md section 9.8: without the API the scanner button stays hidden.
	assert.equal(isScanSupported({}), false);
	assert.equal(
		isScanSupported({
			BarcodeDetector: function BarcodeDetector() {},
			navigator: { mediaDevices: { getUserMedia: () => {} } }
		}),
		true
	);
	// A detector without a camera cannot scan anything.
	assert.equal(
		isScanSupported({ BarcodeDetector: function BarcodeDetector() {} }),
		false
	);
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
