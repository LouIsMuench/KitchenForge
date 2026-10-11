/**
 * Timer alarm (SPEC.md section 6.3).
 *
 * Expiry is signalled with the Web Audio API (three beeps) plus
 * `navigator.vibrate([200, 100, 200])`; the dock keeps pulsing until the user
 * acknowledges. Browsers only let audio start from a user gesture, so the
 * AudioContext is unlocked on the first tap or key press and every sound
 * afterwards reuses that one context.
 */

/** SPEC.md section 6.3: exactly three beeps. */
const BEEP_COUNT = 3;
const BEEP_FREQUENCY_HZ = 880;
/** Gap between beeps, and the length of one beep. */
const BEEP_SPACING_S = 0.4;
const BEEP_LENGTH_S = 0.3;

/** While a timer stays unacknowledged the alarm repeats at this interval. */
export const ALARM_REPEAT_MS = 4000;

/** SPEC.md section 6.3: the vibration pattern is verbatim. */
export const VIBRATION_PATTERN = [200, 100, 200];

type AudioContextCtor = typeof AudioContext;

let context: AudioContext | null = null;

function getContext(): AudioContext | null {
	if (typeof window === 'undefined') return null;
	const ctor: AudioContextCtor | undefined =
		window.AudioContext ??
		(window as Window & { webkitAudioContext?: AudioContextCtor }).webkitAudioContext;
	if (!ctor) return null;
	context ??= new ctor();
	return context;
}

/**
 * Called from a real user gesture: creating/resuming the context there is what
 * makes later playback legal. Safe to call repeatedly.
 */
export function unlockAudio(): void {
	const ctx = getContext();
	if (!ctx) return;
	if (ctx.state === 'suspended') void ctx.resume();
}

/**
 * Wire the one-off unlock to the first tap or key press. Returns a disposer so
 * the layout can tear the listeners down.
 */
export function attachAudioUnlock(target: Window | Document = window): () => void {
	const once = () => {
		unlockAudio();
		detach();
	};
	const options: AddEventListenerOptions = { once: false, passive: true };
	const detach = () => {
		target.removeEventListener('pointerdown', once);
		target.removeEventListener('keydown', once);
		target.removeEventListener('touchstart', once);
	};
	target.addEventListener('pointerdown', once, options);
	target.addEventListener('keydown', once, options);
	target.addEventListener('touchstart', once, options);
	return detach;
}

/** Three short beeps on a single shared AudioContext (SPEC.md section 6.3). */
export function playAlarmBeeps(): void {
	const ctx = getContext();
	if (!ctx) return;
	if (ctx.state === 'suspended') void ctx.resume();
	const start = ctx.currentTime;
	for (let index = 0; index < BEEP_COUNT; index += 1) {
		const at = start + index * BEEP_SPACING_S;
		const oscillator = ctx.createOscillator();
		const gain = ctx.createGain();
		oscillator.type = 'sine';
		oscillator.frequency.value = BEEP_FREQUENCY_HZ;
		// Ramp instead of switching the gain, otherwise the beep clicks.
		gain.gain.setValueAtTime(0.0001, at);
		gain.gain.exponentialRampToValueAtTime(0.3, at + 0.02);
		gain.gain.exponentialRampToValueAtTime(0.0001, at + BEEP_LENGTH_S);
		oscillator.connect(gain);
		gain.connect(ctx.destination);
		oscillator.start(at);
		oscillator.stop(at + BEEP_LENGTH_S);
	}
}

/** `navigator.vibrate` is Android/Chrome only and optional (SPEC.md 6.3). */
export function vibrateAlarm(pattern: number[] = VIBRATION_PATTERN): void {
	if (typeof navigator === 'undefined' || typeof navigator.vibrate !== 'function') return;
	navigator.vibrate(pattern);
}

/** Sound and vibration together — what the dock calls once a timer is due. */
export function fireAlarm(): void {
	playAlarmBeeps();
	vibrateAlarm();
}
