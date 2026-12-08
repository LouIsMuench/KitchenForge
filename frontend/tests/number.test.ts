/** Phase 11a NumberField parsing: comma decimals, empty stays empty. */

import assert from 'node:assert/strict';
import test from 'node:test';

import { formatDecimal, parseDecimal } from '../src/lib/number.ts';

test('reads comma and dot decimals', () => {
	assert.equal(parseDecimal('4,5'), 4.5);
	assert.equal(parseDecimal(' 12.25 '), 12.25);
	assert.equal(parseDecimal('3,'), 3);
	assert.equal(parseDecimal(',5'), 0.5);
	assert.equal(parseDecimal('-2'), -2);
});

test('empty or garbage is null, never 0', () => {
	for (const t of ['', '  ', 'abc', '1,2,3', '1e3', '--1']) assert.equal(parseDecimal(t), null, t);
});

test('formats back with a comma and round-trips', () => {
	assert.equal(formatDecimal(4.5), '4,5');
	assert.equal(formatDecimal(null), '');
	assert.equal(parseDecimal(formatDecimal(0.1)), 0.1);
});
