/**
 * Timer core tests (SPEC.md section 6.3, phase 2 DoD: two parallel timers must
 * survive a 30 s screen lock).
 *
 * Pure Node's built-in runner — no extra dependency — see `npm test`. The clock
 * is driven by hand so the arithmetic (and the sleep-resilience argument) is
 * pinned down without waiting for real time.
 */

import assert from 'node:assert/strict';
import test from 'node:test';

import {
	acknowledge,
	createTimer,
	extend,
	formatClock,
	isValidDuration,
	MAX_TIMER_SECONDS,
	nextTimer,
	pause,
	remainingMs,
	resume,
	sortTimers,
	tick,
	type TimerState
} from '../src/lib/timer.ts';

const T0 = 1_700_000_000_000; // arbitrary fixed epoch
let idCounter = 0;
const nextId = () => `timer-${++idCounter}`;

function start(label: string, seconds: number, now = T0): TimerState {
	return createTimer(label, seconds, now, nextId());
}

test('createTimer derives the target timestamp from now + seconds', () => {
	const timer = start('Schritt 1 – Test', 720);
	assert.equal(timer.status, 'running');
	assert.equal(timer.target_timestamp, T0 + 720_000);
	assert.equal(timer.remaining_ms, 720_000);
});

test('durations outside 0 < d <= 24 h are rejected (SPEC.md section 8)', () => {
	assert.equal(isValidDuration(60), true);
	assert.equal(isValidDuration(MAX_TIMER_SECONDS), true);
	assert.equal(isValidDuration(MAX_TIMER_SECONDS + 1), false);
	assert.equal(isValidDuration(0), false);
	assert.equal(isValidDuration(-5), false);
	assert.throws(() => createTimer('Zu lang', MAX_TIMER_SECONDS + 1, T0, 'x'), RangeError);
});

test('remaining time is derived from the wall clock, not accumulated ticks', () => {
	const timer = start('Hähnchen', 300);
	// Jump straight past a hypothetical 30 s screen lock: no ticks happened,
	// yet the remaining time is still correct because the target is absolute.
	assert.equal(remainingMs(timer, T0), 300_000);
	assert.equal(remainingMs(timer, T0 + 30_000), 270_000);
	assert.equal(remainingMs(timer, T0 + 299_999), 1);
	assert.equal(remainingMs(timer, T0 + 300_000), 0);
});

test('tick flips a due timer to expired and leaves the rest alone', () => {
	const running = start('A', 60);
	const same = tick(running, T0 + 10_000);
	assert.equal(same.status, 'running');
	assert.equal(same.target_timestamp, running.target_timestamp);

	const expired = tick(running, T0 + 60_000);
	assert.equal(expired.status, 'expired');
	assert.equal(expired.target_timestamp, null);
	assert.equal(remainingMs(expired, T0 + 999_999), 0);
});

test('two parallel timers keep independent countdowns across a 30 s lock', () => {
	let a = start('Schritt 1 – Rezept', 120);
	let b = start('Schritt 3 – Rezept', 45);
	const lockEnd = T0 + 30_000; // screen was off for 30 s
	const advanced = [a, b].map((timer) => tick(timer, lockEnd));
	a = advanced[0];
	b = advanced[1];
	assert.equal(remainingMs(a, lockEnd), 90_000);
	assert.equal(remainingMs(b, lockEnd), 15_000);
	assert.equal(a.status, 'running');
	assert.equal(b.status, 'running');
});

test('pause banks the remaining time and resume builds a new target', () => {
	const paused = pause(start('A', 120), T0 + 30_000);
	assert.equal(paused.status, 'paused');
	assert.equal(paused.target_timestamp, null);
	assert.equal(paused.remaining_ms, 90_000);
	// Time passing while paused must not eat into the banked remainder.
	assert.equal(remainingMs(paused, T0 + 600_000), 90_000);

	const resumed = resume(paused, T0 + 600_000);
	assert.equal(resumed.status, 'running');
	assert.equal(resumed.target_timestamp, T0 + 690_000);
	assert.equal(remainingMs(resumed, T0 + 600_000), 90_000);
});

test('pause and resume on a timer in the wrong state are no-ops', () => {
	const running = start('A', 60);
	// Pausing twice must not bank a second time.
	assert.equal(pause(pause(running, T0), T0).remaining_ms, running.remaining_ms);
	const paused = pause(running, T0);
	// Resuming twice must not push the target timestamp further out.
	const resumed = resume(paused, T0);
	assert.equal(resume(resumed, T0 + 5000).target_timestamp, resumed.target_timestamp);
});

test('+1 Min extends a running, a paused and an expired timer', () => {
	const extended = extend(start('A', 120), 60, T0 + 30_000);
	assert.equal(extended.duration_seconds, 180);
	assert.equal(remainingMs(extended, T0 + 30_000), 150_000);

	const pausedExtension = extend(pause(start('A', 120), T0 + 30_000), 60, T0 + 90_000);
	assert.equal(pausedExtension.status, 'running');
	assert.equal(remainingMs(pausedExtension, T0 + 90_000), 150_000);

	const expired = tick(start('A', 30), T0 + 30_000);
	const revived = extend(expired, 60, T0 + 31_000);
	assert.equal(revived.status, 'running');
	assert.equal(remainingMs(revived, T0 + 31_000), 60_000);
});

test('+1 Min never grows a timer past the 24 h ceiling', () => {
	const long = start('A', MAX_TIMER_SECONDS);
	const extended = extend(long, 60, T0 + 1000);
	assert.equal(extended, long);
});

test('acknowledging the alarm retires only expired timers', () => {
	const running = start('A', 60);
	assert.equal(acknowledge(running).status, 'running');
	const expired = tick(start('B', 30), T0 + 30_000);
	const done = acknowledge(expired);
	assert.equal(done.status, 'done');
	assert.equal(remainingMs(done, T0 + 31_000), 0);
});

test('sorting puts expired timers first, then the shortest remaining', () => {
	const expired = tick(start('expired', 10), T0 + 10_000);
	const short = start('short', 60);
	const long = start('long', 600);
	const ordered = sortTimers([long, short, expired]);
	assert.deepEqual(
		ordered.map((timer) => timer.label),
		['expired', 'short', 'long']
	);
	assert.equal(nextTimer([long, short])?.label, 'short');
	assert.equal(nextTimer([]), null);
});

test('formatClock renders mm:ss and h:mm:ss for the dock', () => {
	assert.equal(formatClock(0), '00:00');
	assert.equal(formatClock(1), '00:01');
	assert.equal(formatClock(59_400), '01:00');
	assert.equal(formatClock(720_000), '12:00');
	assert.equal(formatClock(3_600_000), '1:00:00');
	assert.equal(formatClock(-5), '00:00');
});
