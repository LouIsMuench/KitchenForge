/**
 * Global timer store (SPEC.md sections 6.3 and 9.5).
 *
 * One store drives the single global `TimerBar.svelte`. It owns the ticking
 * interval, the localStorage persistence and the expiry alarm. The countdown
 * itself lives in `$lib/timer.ts`, which always derives remaining time from the
 * wall clock — that is what makes a screen lock harmless.
 */

import { derived, get, writable, type Readable, type Writable } from 'svelte/store';
import { ALARM_REPEAT_MS, attachAudioUnlock, fireAlarm, unlockAudio } from '$lib/alarm';
import {
	acknowledge,
	createTimer,
	EXTEND_SECONDS,
	extend,
	isValidDuration,
	nextTimer,
	pause,
	pruneStale,
	remainingMs,
	resume,
	sortTimers,
	tick,
	type TimerState
} from '$lib/timer';

const STORAGE_KEY = 'kitchenforge.timers';

/** SPEC.md 9.5 shows a live countdown, so the dock refreshes four times a second. */
const TICK_MS = 250;

/** Every timer, including acknowledged ones. The dock filters those out. */
export const timers: Writable<TimerState[]> = writable([]);

/** Timers the dock shows: everything except acknowledged/retired ones. */
export const activeTimers: Readable<TimerState[]> = derived(timers, ($timers) =>
	$timers.filter((timer) => timer.status !== 'done')
);

/** Timers that are due and still waiting to be acknowledged (SPEC.md 9.5). */
export const expiredTimers: Readable<TimerState[]> = derived(timers, ($timers) =>
	$timers.filter((timer) => timer.status === 'expired')
);

/** The store's wall-clock tick: the timer bar renders from this, no second interval (T1). */
export const now: Writable<number> = writable(Date.now());

let intervalId: ReturnType<typeof setInterval> | null = null;
/** Repeated alarm while any timer stays unacknowledged. */
let repeatId: ReturnType<typeof setInterval> | null = null;
let detachUnlock: (() => void) | null = null;
let persisted: TimerState[] | null = null;
let idCounter = 0;

function newId(): string {
	if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
		return crypto.randomUUID();
	}
	idCounter += 1;
	return `timer-${Date.now().toString(36)}-${idCounter}`;
}

/* ------------------------------------------------------------- persistence */

function persist(list: TimerState[]): void {
	persisted = list;
	if (typeof localStorage === 'undefined') return;
	try {
		localStorage.setItem(STORAGE_KEY, JSON.stringify(list));
	} catch {
		// A full or disabled localStorage must never break cooking.
	}
}

function readPersisted(): TimerState[] {
	if (typeof localStorage === 'undefined') return [];
	try {
		const raw = localStorage.getItem(STORAGE_KEY);
		if (!raw) return [];
		const parsed: unknown = JSON.parse(raw);
		if (!Array.isArray(parsed)) return [];
		return pruneStale(parsed.filter(isTimerState), Date.now());
	} catch {
		return [];
	}
}

/** Defensive shape check: localStorage is user-writable and may be stale. */
function isTimerState(value: unknown): value is TimerState {
	if (typeof value !== 'object' || value === null) return false;
	const candidate = value as Partial<TimerState>;
	return (
		typeof candidate.id === 'string' &&
		typeof candidate.label === 'string' &&
		typeof candidate.duration_seconds === 'number' &&
		isValidDuration(candidate.duration_seconds) &&
		typeof candidate.created_at === 'number' &&
		typeof candidate.remaining_ms === 'number' &&
		['running', 'paused', 'expired', 'done'].includes(candidate.status ?? '')
	);
}

/* --------------------------------------------------------------- ticking */

function commit(next: TimerState[]): void {
	timers.set(next);
	persist(next);
}

/**
 * Recompute every timer against the wall clock. Called by the interval *and*
 * from `visibilitychange`/`focus`, so returning from a locked screen shows the
 * right remaining time immediately instead of after the next tick.
 */
export function syncNow(): void {
	const at = Date.now();
	now.set(at);
	let changed = false;
	const next = get(timers).map((timer) => {
		const advanced = tick(timer, at);
		if (advanced !== timer) changed = true;
		return advanced;
	});
	if (changed) commit(next);
	maybeAlarm();
}

function ensureTicking(): void {
	if (typeof window === 'undefined') return;
	if (intervalId === null) intervalId = setInterval(syncNow, TICK_MS);
	if (detachUnlock === null) detachUnlock = attachAudioUnlock(window);
	window.addEventListener('visibilitychange', onVisibility);
	window.addEventListener('focus', syncNow);
}

function stopTicking(): void {
	if (intervalId !== null) {
		clearInterval(intervalId);
		intervalId = null;
	}
	if (detachUnlock) {
		detachUnlock();
		detachUnlock = null;
	}
	if (typeof window !== 'undefined') {
		window.removeEventListener('visibilitychange', onVisibility);
		window.removeEventListener('focus', syncNow);
	}
}

/** SPEC.md 6.3: recompute on visibilitychange and focus, never accumulate. */
function onVisibility(): void {
	if (document.visibilityState === 'visible') syncNow();
}

/* ----------------------------------------------------------------- alarm */

function maybeAlarm(): void {
	const due = get(timers).some((timer) => timer.status === 'expired');
	if (!due) {
		if (repeatId !== null) {
			clearInterval(repeatId);
			repeatId = null;
		}
		return;
	}
	// Fire once on transition, then keep reminding until acknowledged.
	if (repeatId === null) {
		announce();
		repeatId = setInterval(announce, ALARM_REPEAT_MS);
	}
}

function announce(): void {
	const count = get(timers).filter((timer) => timer.status === 'expired').length;
	if (count === 0) return;
	// One alarm regardless of how many timers are due: overlapping beep trains
	// from several timers would only turn into noise.
	fireAlarm();
}

/* ------------------------------------------------------------------- API */

/** Start a countdown. Returns the new timer's id. Rejects invalid durations. */
export function startTimer(label: string, durationSeconds: number): string {
	if (!isValidDuration(durationSeconds)) {
		throw new RangeError(`Ungültige Timer-Dauer: ${durationSeconds} s (max. 24 h).`);
	}
	const timer = createTimer(label, durationSeconds, Date.now(), newId());
	// Starting a timer is a user gesture, so it may also unlock audio.
	unlockAudio();
	commit([...get(timers), timer]);
	ensureTicking();
	syncNow();
	return timer.id;
}

export function pauseTimer(id: string): void {
	const now = Date.now();
	commit(get(timers).map((timer) => (timer.id === id ? pause(timer, now) : timer)));
}

export function resumeTimer(id: string): void {
	const now = Date.now();
	const next = get(timers).map((timer) => (timer.id === id ? resume(timer, now) : timer));
	commit(next);
	ensureTicking();
}

/** SPEC.md 9.5: "+1 Min" also works on an already expired timer. */
export function extendTimer(id: string, seconds = EXTEND_SECONDS): void {
	const now = Date.now();
	const next = get(timers).map((timer) => (timer.id === id ? extend(timer, seconds, now) : timer));
	commit(next);
	ensureTicking();
	syncNow();
}

/** Silence the alarm and drop the timer from the dock (SPEC.md 9.5). */
export function acknowledgeTimer(id: string): void {
	const next = get(timers).map((timer) => (timer.id === id ? acknowledge(timer) : timer));
	commit(next);
	maybeAlarm();
}

/** Remove a timer outright, whether it is running, paused or expired. */
export function dismissTimer(id: string): void {
	commit(get(timers).filter((timer) => timer.id !== id));
	maybeAlarm();
}

export function clearAllTimers(): void {
	commit([]);
	maybeAlarm();
}

/** Milliseconds left for one timer, at this instant (used by the UI). */
export function remainingFor(timer: TimerState): number {
	return remainingMs(timer, Date.now());
}

/** Sorted view for the dock: expired first, then the shortest countdown. */
export function orderedTimers(list: TimerState[]): TimerState[] {
	return sortTimers(list);
}

/** The timer the minimised pill should describe (SPEC.md 9.5). */
export function nextActiveTimer(list: TimerState[]): TimerState | null {
	return nextTimer(list);
}

/**
 * The label SPEC.md 9.2 fixes for a step chip: just "Schritt n".
 *
 * CHANGES.md C4: the recipe title was dropped so the dock stays readable with
 * the narrow pill on a phone; the step number is enough to identify a timer.
 */
export function stepTimerLabel(stepNumber: number): string {
	return `Schritt ${stepNumber}`;
}

/**
 * Mount the store: rehydrate persisted timers and start ticking. Called once
 * from the root layout; returns a disposer for teardown.
 */
export function initTimerStore(): () => void {
	// An already stored list is kept: SvelteKit may re-run the layout on
	// navigation without a reload, and rehydrating would drop live sessions.
	if (persisted === null) commit(readPersisted());
	ensureTicking();
	syncNow();
	return () => {
		stopTicking();
		if (repeatId !== null) {
			clearInterval(repeatId);
			repeatId = null;
		}
	};
}
