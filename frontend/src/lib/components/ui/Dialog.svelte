<script lang="ts">
	import type { Snippet } from 'svelte';
	import Button from './Button.svelte';
	import IconButton from './IconButton.svelte';
	import { pushOverlay } from '$lib/stores/shell';

	// Phase 11a primitive (fixes G4): the native <dialog> with showModal() gives
	// the focus trap, Esc, an inert background, the top layer and, in Chrome,
	// the Android back gesture (CloseWatcher). `sheet` docks it to the bottom
	// on phones, `fullscreen` fills the screen (scanner). Focus returns to the
	// opener on close. Every open dialog registers in the shell's overlay stack,
	// so the APK's back button closes the topmost one (phase 11b, item 10).
	// 11e: `dirty` makes ✕, Esc, the backdrop and the back button ask
	// "Änderungen verwerfen?" first (criterion 4); `requestClose()` does the
	// same for a form's own "Abbrechen". The parent setting `open = false`
	// (after a save) still closes at once.
	type Props = {
		open: boolean;
		title: string;
		sheet?: boolean;
		fullscreen?: boolean;
		/** Extra classes on the <dialog>, e.g. `dark` for the camera scanner. */
		class?: string;
		/** Click on the backdrop closes (default); false for forms with input. */
		dismissable?: boolean;
		/** Unsaved input: closing asks first (11e). */
		dirty?: boolean;
		onclose?: () => void;
		children: Snippet;
		actions?: Snippet;
	};
	let {
		open = $bindable(false),
		title,
		sheet = false,
		fullscreen = false,
		class: className = '',
		dismissable = true,
		dirty = false,
		onclose,
		children,
		actions
	}: Props = $props();
	const id = $props.id();
	let dialog: HTMLDialogElement;
	let confirm = $state<HTMLDialogElement>();
	let opener: Element | null = null;
	let unregister: (() => void) | null = null;
	let unregisterConfirm: (() => void) | null = null;

	$effect(() => {
		if (open && !dialog.open) {
			opener = document.activeElement;
			finished = false;
			dialog.showModal();
			unregister = pushOverlay(requestClose);
		} else if (!open && dialog.open) {
			dialog.close();
			closed();
		}
	});

	// Unmounting while open (navigation) must not leave a stale entry behind.
	$effect(() => () => {
		unregister?.();
		unregisterConfirm?.();
	});

	/** Close, unless there is unsaved input: then ask first. */
	export function requestClose() {
		if (!dialog.open) return;
		if (!dirty) return closeNow();
		if (confirm && !confirm.open) {
			confirm.showModal();
			unregisterConfirm = pushOverlay(keepEditing);
		}
	}

	// Unregister at once: the `close` event only fires a task later, and a
	// quick second back press must reach the sheet, not the closed confirm.
	function confirmClosed() {
		unregisterConfirm?.();
		unregisterConfirm = null;
	}

	function keepEditing() {
		confirm?.close();
		confirmClosed();
	}

	function discard() {
		keepEditing();
		closeNow();
	}

	/**
	 * TODO(ANNahme): closing finishes synchronously (11e) instead of waiting
	 * for the `close` event, which can come late (it did in an
	 * unfocused frame), and until `open` is false the parent cannot reopen.
	 */
	function closeNow() {
		dialog.close();
		closed();
	}

	let finished = true;
	/** Runs once per opening: from closeNow() or the `close` event, whichever is first. */
	function closed() {
		if (finished) return;
		finished = true;
		unregister?.();
		unregister = null;
		open = false;
		onclose?.();
		// Opened from a menu item: that item is hidden now, so focus its menu button.
		const menu = opener instanceof HTMLElement ? opener.closest<HTMLElement>('[popover]') : null;
		const target = menu && !menu.matches(':popover-open') ? document.querySelector(`[popovertarget="${menu.id}"]`) : opener;
		if (target instanceof HTMLElement) target.focus();
	}
</script>

<dialog
	bind:this={dialog}
	aria-labelledby="{id}-title"
	onclose={() => {
		// A late event after a quick reopen must not close the new opening.
		if (!dialog.open) closed();
	}}
	oncancel={(e) => {
		// Esc / the browser's back gesture: same rule as ✕.
		if (!dirty) return;
		e.preventDefault();
		requestClose();
	}}
	onclick={(e) => {
		if (dismissable && e.target === dialog) requestClose();
	}}
	class="kf-dialog bg-surface p-0 text-text backdrop:bg-black/50 {className} {fullscreen
		? 'm-0 h-dvh max-h-none w-full max-w-none pt-[env(safe-area-inset-top)] pb-[env(safe-area-inset-bottom)]'
		: sheet
			? 'kf-sheet mx-auto mt-auto mb-0 max-h-[90dvh] w-full max-w-none rounded-t-card border border-transparent pb-[env(safe-area-inset-bottom)] shadow-2 dark:border-border sm:mb-auto sm:w-[min(100%-2rem,36rem)] sm:rounded-b-card'
			: 'm-auto max-h-[85dvh] w-[min(100%-2rem,32rem)] rounded-card border border-transparent shadow-2 dark:border-border'}"
>
	<div class="flex max-h-[inherit] flex-col {fullscreen ? 'h-full' : ''}">
		{#if sheet}<div class="mx-auto mt-2 h-1 w-8 shrink-0 rounded-full bg-outline sm:hidden" aria-hidden="true"></div>{/if}
		<header class="flex shrink-0 items-center gap-2 py-2 pr-2 pl-6">
			<h2 id="{id}-title" class="min-w-0 flex-1 type-title-m">{title}</h2>
			<IconButton icon="close" label="Schließen" onclick={requestClose} />
		</header>
		<div class="min-h-0 flex-1 overflow-y-auto px-6 pb-4">{@render children()}</div>
		{#if actions}
			<footer class="flex shrink-0 flex-wrap justify-end gap-2 border-t border-border px-6 py-3">{@render actions()}</footer>
		{/if}
	</div>

	{#if dirty}
		<!-- A nested native dialog, so it needs no component import cycle. -->
		<dialog
			bind:this={confirm}
			aria-labelledby="{id}-discard"
			onclose={confirmClosed}
			class="kf-dialog m-auto w-[min(100%-2rem,24rem)] rounded-card border border-transparent bg-surface p-0 text-text shadow-2 backdrop:bg-black/50 dark:border-border"
		>
			<div class="px-6 pt-5 pb-2">
				<h2 id="{id}-discard" class="type-title-m">Änderungen verwerfen?</h2>
				<p class="mt-2 type-body-l text-text-2">Nicht gespeicherte Eingaben gehen verloren.</p>
			</div>
			<div class="flex flex-wrap justify-end gap-2 px-6 py-3">
				<Button variant="text" onclick={keepEditing}>Weiter bearbeiten</Button>
				<Button variant="danger" onclick={discard}>Verwerfen</Button>
			</div>
		</dialog>
	{/if}
</dialog>
