/**
 * Server address handling for the Android APK (SPEC.md section 2).
 *
 * The user types the Pi's home-network IP; it has to become a clean origin,
 * and backend paths must only be prefixed inside the APK.
 */

import assert from 'node:assert/strict';
import test from 'node:test';

import { apiUrl, isNativeApp, normalizeServer } from '../src/lib/server.ts';

test('a bare IP gets http and the default port 8000', () => {
	assert.equal(normalizeServer('192.168.1.20'), 'http://192.168.1.20:8000');
	assert.equal(normalizeServer('  192.168.1.20  '), 'http://192.168.1.20:8000');
});

test('an explicit port, scheme or trailing path is respected', () => {
	assert.equal(normalizeServer('192.168.1.20:8080'), 'http://192.168.1.20:8080');
	assert.equal(normalizeServer('http://pi.local:8000/'), 'http://pi.local:8000');
	assert.equal(normalizeServer('https://pi.local'), 'https://pi.local:8000');
	assert.equal(normalizeServer('http://pi.local:80'), 'http://pi.local');
	assert.equal(normalizeServer('192.168.1.20:8000/rezepte'), 'http://192.168.1.20:8000');
});

test('garbage is rejected', () => {
	assert.equal(normalizeServer(''), null);
	assert.equal(normalizeServer('   '), null);
	assert.equal(normalizeServer('ftp://192.168.1.20'), null);
	assert.equal(normalizeServer('http://user:pw@192.168.1.20'), null);
	assert.equal(normalizeServer('http://'), null);
});

test('apiUrl prefixes root-relative backend paths only', () => {
	const server = 'http://192.168.1.20:8000';
	assert.equal(apiUrl('/api/recipes', server), 'http://192.168.1.20:8000/api/recipes');
	assert.equal(apiUrl('/images/a.webp', server), 'http://192.168.1.20:8000/images/a.webp');
	assert.equal(apiUrl('blob:http://localhost/x', server), 'blob:http://localhost/x');
	assert.equal(apiUrl('/api/recipes', null), '/api/recipes');
});

test('outside the Capacitor shell the app is not native', () => {
	assert.equal(isNativeApp(), false);
	assert.equal(apiUrl('/api/health'), '/api/health');
});
