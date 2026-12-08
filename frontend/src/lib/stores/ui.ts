/**
 * Global UI stores (SPEC.md section 2: Svelte stores are the only state layer).
 */

import { writable } from 'svelte/store';

/* ----------------------------------------------------------------- toast */

export type ToastKind = 'success' | 'error' | 'info';

export interface Toast {
	id: number;
	kind: ToastKind;
	message: string;
}

export const toasts = writable<Toast[]>([]);

let toastId = 0;

/** Show a toast; it disappears on its own after `timeout` ms. */
export function pushToast(message: string, kind: ToastKind = 'success', timeout = 4000): void {
	const id = ++toastId;
	toasts.update((current) => [...current, { id, kind, message }]);
	setTimeout(() => dismissToast(id), timeout);
}

export function dismissToast(id: number): void {
	toasts.update((current) => current.filter((toast) => toast.id !== id));
}

/* ------------------------------------------------------------ connectivity */

/** False while the API is unreachable (SPEC.md section 9.0 offline banner). */
export const online = writable(true);

/* ------------------------------------------------------------------ theme */

export type ThemePreference = 'system' | 'light' | 'dark';

const THEME_KEY = 'kitchenforge.theme';

/** Read the stored preference; "system" when nothing was chosen yet. */
export function loadTheme(): ThemePreference {
	if (typeof localStorage === 'undefined') return 'system';
	const stored = localStorage.getItem(THEME_KEY);
	return stored === 'light' || stored === 'dark' ? stored : 'system';
}

export function storeTheme(preference: ThemePreference): void {
	if (typeof localStorage === 'undefined') return;
	localStorage.setItem(THEME_KEY, preference);
}

/** Apply the `dark` class on <html> (SPEC.md section 9.0, class strategy). */
export function applyTheme(preference: ThemePreference): void {
	if (typeof document === 'undefined') return;
	const prefersDark =
		typeof matchMedia === 'function' && matchMedia('(prefers-color-scheme: dark)').matches;
	const dark = preference === 'dark' || (preference === 'system' && prefersDark);
	document.documentElement.classList.toggle('dark', dark);
	// Browser chrome matches the surface token (app.css); the manifest keeps #d97706.
	document.querySelector('meta[name=theme-color]')?.setAttribute('content', dark ? '#1f1b18' : '#ffffff');
}
