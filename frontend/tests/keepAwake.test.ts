/**
 * "Bildschirm anlassen" (phase 11d, K5), lib/keepAwake.ts: the APK plugin
 * call, the browser's Screen Wake Lock with re-request on visibility, and a
 * quiet failure everywhere else.
 */

import assert from 'node:assert/strict';
import test from 'node:test';

import { createKeepAwake, keepAwakeSupported } from '../src/lib/keepAwake.ts';

const g = globalThis as Record<string, unknown>;

function reset() {
	delete g.Capacitor;
	Object.defineProperty(globalThis, 'navigator', { value: {}, configurable: true });
	delete g.document;
}

test('APK: the KeepAwake plugin is switched on and off', async () => {
	reset();
	const calls: string[] = [];
	g.Capacitor = {
		nativePromise: async (plugin: string, method: string) => {
			calls.push(`${plugin}.${method}`);
		}
	};
	assert.equal(keepAwakeSupported(), true);
	const ka = createKeepAwake();
	await ka.set(true);
	await ka.set(false);
	assert.deepEqual(calls, ['KeepAwake.keepOn', 'KeepAwake.allowSleep']);
});

test('APK without the plugin (older build) fails quietly', async () => {
	reset();
	g.Capacitor = { nativePromise: async () => Promise.reject(new Error('not implemented')) };
	await createKeepAwake().set(true); // does not throw
});

test('browser: wake lock requested, re-requested when visible again, released on off', async () => {
	reset();
	const log: string[] = [];
	Object.defineProperty(globalThis, 'navigator', {
		configurable: true,
		value: {
			wakeLock: {
				request: async () => {
					log.push('request');
					return { release: async () => void log.push('release') };
				}
			}
		}
	});
	const listeners: (() => void)[] = [];
	const doc = {
		visibilityState: 'visible',
		addEventListener: (_: string, fn: () => void) => listeners.push(fn),
		removeEventListener: (_: string, fn: () => void) => listeners.splice(listeners.indexOf(fn), 1)
	};
	g.document = doc;

	assert.equal(keepAwakeSupported(), true);
	const ka = createKeepAwake();
	await ka.set(true);
	assert.deepEqual(log, ['request']);

	doc.visibilityState = 'hidden'; // the browser drops the lock
	listeners.forEach((fn) => fn());
	doc.visibilityState = 'visible';
	listeners.forEach((fn) => fn());
	await new Promise((r) => setTimeout(r, 0));
	assert.deepEqual(log, ['request', 'request']);

	await ka.set(false);
	assert.deepEqual(log, ['request', 'request', 'release']);
	assert.equal(listeners.length, 0);
});

test('browser: a visibility change during a pending request takes no second lock', async () => {
	reset();
	let requests = 0;
	let resolve!: (lock: { release(): Promise<void> }) => void;
	Object.defineProperty(globalThis, 'navigator', {
		configurable: true,
		value: { wakeLock: { request: () => (requests++, new Promise((r) => (resolve = r))) } }
	});
	const listeners: (() => void)[] = [];
	g.document = { visibilityState: 'visible', addEventListener: (_: string, fn: () => void) => listeners.push(fn), removeEventListener() {} };

	const pending = createKeepAwake().set(true);
	listeners.forEach((fn) => fn()); // visible again while the first request is still open
	resolve({ release: async () => {} });
	await pending;
	assert.equal(requests, 1);
});

test('no API at all: unsupported, and set() does nothing', async () => {
	reset();
	assert.equal(keepAwakeSupported(), false);
	await createKeepAwake().set(true);
});
