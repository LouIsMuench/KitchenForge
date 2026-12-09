/**
 * The APK's offline outbox as a store (stage B; logic in `$lib/outbox.ts`).
 * One mutable state object: api.ts changes it, `commitOutbox` saves it and
 * tells the subscribers (banner, settings list).
 */

import { derived, writable } from 'svelte/store';
import { isNativeApp } from '$lib/server';
import { online } from './ui';
import { browser } from '$app/environment';
import { emptyState, failedOps, loadOutbox, pendingOps, saveOutbox } from '$lib/outbox';

export const outboxState = browser ? loadOutbox(localStorage) : emptyState();

export const outbox = writable(outboxState);

export function commitOutbox(): void {
	if (browser) saveOutbox(localStorage, outboxState);
	outbox.set(outboxState);
}

export const pendingCount = derived(outbox, (state) => pendingOps(state).length);
export const failedList = derived(outbox, (state) => failedOps(state));

/** Pantry, inventory, ingredients and recipes can be edited: online, or offline in the APK. */
export const editable = derived(online, ($online) => $online || isNativeApp());
