/**
 * Step-text duration detection tests (SPEC.md section 6.3).
 *
 * Pure Node's built-in runner — no extra dependency — see `npm test`. The
 * regression these pin down: the literal alternation of section 6.3 put the
 * one-letter unit `s` before `Stunden?`, so `s` matched the first letter of
 * every S-word and "2 Stunden" was read as 2 seconds.
 */

import assert from 'node:assert/strict';
import test from 'node:test';

import { findDurations, firstDuration, formatDuration } from '../src/lib/time.ts';

test('recognises the unit spellings of section 6.3', () => {
	assert.equal(firstDuration('12 Minuten köcheln')?.seconds, 720);
	assert.equal(firstDuration('2 Minuten')?.seconds, 120);
	assert.equal(firstDuration('45 Sekunden')?.seconds, 45);
	assert.equal(firstDuration('45 sek')?.seconds, 45);
	assert.equal(firstDuration('30 s')?.seconds, 30);
	assert.equal(firstDuration('2 Stunden')?.seconds, 7200);
	assert.equal(firstDuration('1,5 h')?.seconds, 5400);
});

test('reads "Stunden" as hours, not as a bare "s"', () => {
	// Regression: "2 Stunden köcheln" was detected as 2 seconds.
	const found = findDurations('2 Stunden köcheln lassen');
	assert.equal(found.length, 1);
	assert.equal(found[0].seconds, 7200);
	assert.equal(found[0].label, '2 Std');
});

test('does not invent timers from words that merely start with s', () => {
	// "Scheiben", "Stück" and "sautieren" are not durations.
	assert.deepEqual(findDurations('2 Scheiben Brot toasten'), []);
	assert.deepEqual(findDurations('2 Stück Zwiebeln schneiden'), []);
	assert.deepEqual(findDurations('Schritt 2 sautieren'), []);
});

test('finds every duration in a step and keeps their order', () => {
	const found = findDurations('5 Minuten anbraten, 2 Stunden schmoren, 30 s ziehen lassen');
	assert.deepEqual(
		found.map((duration) => duration.seconds),
		[300, 7200, 30]
	);
	assert.deepEqual(
		found.map((duration) => duration.index).sort((a, b) => a - b),
		found.map((duration) => duration.index)
	);
});

test('rejects durations beyond 24 h (section 8)', () => {
	assert.deepEqual(findDurations('30 Stunden marinieren'), []);
	assert.equal(firstDuration('24 h ziehen lassen')?.seconds, 86400);
});

test('formats a chip label compactly in German', () => {
	assert.equal(formatDuration(45), '45 Sek');
	assert.equal(formatDuration(720), '12 Min');
	assert.equal(formatDuration(5400), '1.5 Std');
});
