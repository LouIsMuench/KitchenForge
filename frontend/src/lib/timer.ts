/**
 * Timer core (SPEC.md section 6.3).
 *
 * Pure functions and types only — no DOM and no Svelte here, so the whole
 * state machine is unit-testable with Node's built-in test runner.
 *
 * Sleep resilience is the reason the model stores a *target timestamp* rather
 * than a counter: a phone that locks its screen stops firing intervals, so
 * remaining time is always derived from the wall clock — either
 * `target_timestamp` while running or `remaining_ms` while paused — and never
 * accumulated tick by tick. `TimerBar.svelte` (via the store) recomputes on `visibilitychange`
 * and `focus`; the tests here pin the arithmetic down.
 */

/** SPEC.md section 6.3: a duration beyond 24 h is rejected (section 8). */
export const MAX_TIMER_SECONDS = 24 * 60 * 60;

/** SPEC.md section 9.5: "+1 Min" extends a running or paused timer. */
export const EXTEND_SECONDS = 60;

export type TimerStatus =
	/** Counting down; `target_timestamp` is authoritative. */
	| 'running'
	/** Stopped with `remaining_ms` banked; no target timestamp until resumed. */
	| 'paused'
	/** Went past zero and is alarming until acknowledged (SPEC.md 9.5). */
	| 'expired'
	/** Acknowledged; the dock no longer shows it. */
	| 'done';

export interface TimerState {
	/** Stable id, also the localStorage key and the acknowledge handle. */
	id: string;
	/** Label shown in the dock, e.g. "Schritt 1 – Hähnchen-Reis-Bowl". */
	label: string;
	/** Total duration in seconds, kept for display and for the +1 min reset. */
	duration_seconds: number;
	status: TimerStatus;
	/** Epoch ms the timer is due at; null while paused. */
	target_timestamp: number | null;
	/** Banked milliseconds left while paused. */
	remaining_ms: number;
	created_at: number;
}

/** Clock and id generation are injected so tests can drive time exactly. */
export interface TimerClock {
	now(): number;
	newId(): string;
}

/** True when a duration is a usable timer length (0 < d <= 24 h). */
export function isValidDuration(seconds: number): boolean {
	return Number.isFinite(seconds) && seconds > 0 && seconds <= MAX_TIMER_SECONDS;
}

/** SPEC.md section 6.3: the countdown is `now + seconds * 1000`. */
export function createTimer(
	label: string,
	durationSeconds: number,
	now: number,
	id: string
): TimerState {
	if (!isValidDuration(durationSeconds)) {
		throw new RangeError(`Ungültige Timer-Dauer: ${durationSeconds} s (max. 24 h).`);
	}
	return {
		id,
		label,
		duration_seconds: durationSeconds,
		status: 'running',
		target_timestamp: now + durationSeconds * 1000,
		remaining_ms: durationSeconds * 1000,
		created_at: now
	};
}

/**
 * Milliseconds left at `now`. Derived from the wall clock while running, so a
 * locked screen changes nothing about the result (SPEC.md section 6.3).
 */
export function remainingMs(timer: TimerState, now: number): number {
	if (timer.status === 'running' && timer.target_timestamp !== null) {
		return Math.max(0, timer.target_timestamp - now);
	}
	if (timer.status === 'expired' || timer.status === 'done') return 0;
	return Math.max(0, timer.remaining_ms);
}

/**
 * Advance a timer to `now`, flipping `running` to `expired` once it is due.
 * Everything else is returned unchanged, so callers can map over the list.
 */
export function tick(timer: TimerState, now: number): TimerState {
	if (timer.status !== 'running') return timer;
	if (remainingMs(timer, now) > 0) return timer;
	return { ...timer, status: 'expired', target_timestamp: null, remaining_ms: 0 };
}

/** SPEC.md section 6.3: pausing banks the remaining time and drops the target. */
export function pause(timer: TimerState, now: number): TimerState {
	if (timer.status !== 'running') return timer;
	return { ...timer, status: 'paused', target_timestamp: null, remaining_ms: remainingMs(timer, now) };
}

/** SPEC.md section 6.3: resuming builds a fresh target timestamp. */
export function resume(timer: TimerState, now: number): TimerState {
	if (timer.status !== 'paused') return timer;
	const left = Math.max(1, timer.remaining_ms);
	return { ...timer, status: 'running', target_timestamp: now + left, remaining_ms: left };
}

/** Add a minute and keep counting; also restarts an already expired timer. */
export function extend(timer: TimerState, seconds: number, now: number): TimerState {
	if (!isValidDuration(seconds)) return timer;
	// Guard against growing a timer past the 24 h ceiling.
	const next = Math.min(MAX_TIMER_SECONDS, timer.duration_seconds + seconds);
	const added = (next - timer.duration_seconds) * 1000;
	if (added <= 0) return timer;
	return {
		...timer,
		duration_seconds: next,
		status: 'running',
		target_timestamp: now + remainingMs(timer, now) + added,
		remaining_ms: remainingMs(timer, now) + added
	};
}

/** SPEC.md section 9.5: silencing the alarm by tapping. */
export function acknowledge(timer: TimerState): TimerState {
	if (timer.status !== 'expired') return timer;
	return { ...timer, status: 'done', target_timestamp: null, remaining_ms: 0 };
}

/** Expired timers first, then shortest remaining time (SPEC.md section 9.5). */
export function sortTimers(timers: TimerState[]): TimerState[] {
	return [...timers].sort((a, b) => {
		if (a.status !== b.status) {
			if (a.status === 'expired') return -1;
			if (b.status === 'expired') return 1;
		}
		const left = (timer: TimerState) => (timer.status === 'expired' ? 0 : timer.remaining_ms);
		const delta = left(a) - left(b);
		return delta !== 0 ? delta : a.created_at - b.created_at;
	});
}

/** The next timer to fire, or null. Drives the minimised pill (SPEC.md 9.5). */
export function nextTimer(timers: TimerState[]): TimerState | null {
	return sortTimers(timers)[0] ?? null;
}

/** Recognised durations as chips, exactly as the specification regex finds them. */
export interface ChipTimerSpec {
	label: string;
	duration_seconds: number;
}

/**
 * Whether a persisted timer is too old to restore (SPEC.md section 6.3: nothing
 * about a countdown may exceed 24 h). The due moment is `created_at + duration`,
 * which is the target timestamp for every state, so a timer whose due moment
 * lies more than 24 h in the past is dropped when the store rehydrates.
 */
export function isStale(timer: TimerState, now: number): boolean {
	const due = timer.created_at + timer.duration_seconds * 1000;
	return now - due > MAX_TIMER_SECONDS * 1000;
}

/** Drop stale timers; used when the store loads its persisted list back. */
export function pruneStale(timers: TimerState[], now: number): TimerState[] {
	return timers.filter((timer) => !isStale(timer, now));
}

/** `mm:ss`, or `h:mm:ss` beyond an hour — the dock format from SPEC.md 9.5. */
export function formatClock(ms: number): string {
	const total = Math.max(0, Math.ceil(ms / 1000));
	const hours = Math.floor(total / 3600);
	const minutes = Math.floor((total % 3600) / 60);
	const seconds = total % 60;
	const pad = (value: number) => String(value).padStart(2, '0');
	return hours > 0 ? `${hours}:${pad(minutes)}:${pad(seconds)}` : `${pad(minutes)}:${pad(seconds)}`;
}
