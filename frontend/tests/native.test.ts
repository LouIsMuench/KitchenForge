/**
 * APK camera and ML Kit scanner calls (lib/native.ts) with a stubbed bridge.
 */

import assert from 'node:assert/strict';
import test from 'node:test';

import { CameraDeniedError, scanBarcodeNative, takePhoto } from '../src/lib/native.ts';

type Handler = (plugin: string, method: string, options?: object) => Promise<unknown>;
const calls: string[] = [];
function bridge(handler: Handler) {
	calls.length = 0;
	(globalThis as { Capacitor?: unknown }).Capacitor = {
		nativePromise: (plugin: string, method: string, options?: object) => {
			calls.push(`${plugin}.${method}`);
			return handler(plugin, method, options);
		}
	};
}

test('a photo arrives as a File; cancel is null; a refused permission throws', async () => {
	bridge(async () => ({ dataUrl: 'data:image/jpeg;base64,' + btoa('abc') }));
	const file = await takePhoto();
	assert.equal(file?.type, 'image/jpeg');
	assert.equal(await file?.text(), 'abc');

	bridge(async () => {
		throw new Error('User cancelled photos app');
	});
	assert.equal(await takePhoto(), null);

	bridge(async () => {
		throw new Error('User denied access to camera');
	});
	await assert.rejects(takePhoto(), CameraDeniedError);
});

test('the scanner installs its module first; a cancelled scan is null', async () => {
	bridge(async (_p, method) => {
		if (method === 'isGoogleBarcodeScannerModuleAvailable') return { available: false };
		if (method === 'scan') return { barcodes: [{ rawValue: '4001234567890' }] };
		return undefined;
	});
	assert.equal(await scanBarcodeNative(), '4001234567890');
	assert.deepEqual(calls, [
		'BarcodeScanner.isGoogleBarcodeScannerModuleAvailable',
		'BarcodeScanner.installGoogleBarcodeScannerModule',
		'BarcodeScanner.scan'
	]);

	bridge(async (_p, method) => {
		if (method === 'scan') throw new Error('scan canceled.');
		return { available: true };
	});
	assert.equal(await scanBarcodeNative(), null);
});
