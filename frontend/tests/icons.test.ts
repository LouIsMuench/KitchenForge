/**
 * Phase 11a: the self-hosted icon font is subset to ICON_NAMES. If a name is
 * added without re-running scripts/fetch-fonts.mjs, the glyph is missing and
 * the icon would render as a blank box, so the lock file must match the list,
 * and every committed font file must match its recorded hash.
 */

import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';
import test from 'node:test';

import { ICON_NAMES } from '../src/lib/icons.ts';

const fonts = new URL('../static/fonts/', import.meta.url);
const lock = JSON.parse(readFileSync(new URL('fonts.lock.json', fonts), 'utf8'));

test('the icon font was fetched for exactly ICON_NAMES', () => {
	assert.deepEqual(lock.icons, [...ICON_NAMES].sort(), 'run node scripts/fetch-fonts.mjs');
	assert.deepEqual([...ICON_NAMES], [...ICON_NAMES].sort(), 'keep ICON_NAMES sorted');
});

test('committed font files match fonts.lock.json', () => {
	for (const [name, info] of Object.entries(lock.files) as [string, { sha256: string }][]) {
		// Only the binaries: core.autocrlf rewrites the licence .txt files on checkout.
		if (!name.endsWith('.woff2')) continue;
		const hash = createHash('sha256').update(readFileSync(new URL(name, fonts))).digest('hex');
		assert.equal(hash, info.sha256, name);
	}
});

test('app.css uses the unicode-range Google serves for each DM Sans subset', () => {
	const css = readFileSync(new URL('../src/app.css', import.meta.url), 'utf8').replace(/\s+/g, ' ');
	for (const name of ['dm-sans-latin.woff2', 'dm-sans-latin-ext.woff2']) {
		const range = lock.files[name].unicodeRange as string;
		assert.ok(css.includes(`${name}') format('woff2'); unicode-range: ${range};`), `${name}: ${range}`);
	}
});
