<script lang="ts">
	import type { Snippet } from 'svelte';
	import IconButton from './IconButton.svelte';
	import { pushOverlay } from '$lib/stores/shell';

	// Phase 11a primitive (fixes G4): the native <dialog> with showModal() gives
	// the focus trap, Esc, an inert background, the top layer and, in Chrome,
	// the Android back gesture (CloseWatcher). `sheet` docks it to the bottom
	// on phones, `fullscreen` fills the screen (scanner). Focus returns to the
	// opener on close. Every open dialog registers in the shell's overlay stack,
	// so the APK's back button closes the topmost one (phase 11b, item 10).
	type Props = {
		open: boolean;
		title: string;
		sheet?: boolean;
		fullscreen?: boolean;
		/** Extra classes on the <dialog>, e.g. `dark` for the camera scanner. */
		class?: string;
		/** Click on the backdrop closes (default); false for forms with input. */
		dismissable?: boolean;
		onclose?: () => void;
		children: Snippet;
		actions?: Snippet;
	};
	let { open = $bindable(false), title, sheet = false, fullscreen = false, class: className = '', dismissable = true, onclose, children, actions }: Props = $props();
	const id = $props.id();
	let dialog: HTMLDialogElement;
	let opener: Element | null = null;
	let unregister: (() => void) | null = null;

	$effect(() => {
		if (open && !dialog.open) {
			opener = document.activeElement;
			dialog.showModal();
			unregister = pushOverlay(() => dialog.close());
		} else if (!open && dialog.open) {
			dialog.close();
		}
	});

	// Unmounting while open (navigation) must not leave a stale entry behind.
	$effect(() => () => unregister?.());

	function closed() {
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
	onclose={closed}
	onclick={(e) => {
		if (dismissable && e.target === dialog) dialog.close();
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
			<IconButton icon="close" label="Schließen" onclick={() => dialog.close()} />
		</header>
		<div class="min-h-0 flex-1 overflow-y-auto px-6 pb-4">{@render children()}</div>
		{#if actions}
			<footer class="flex shrink-0 flex-wrap justify-end gap-2 border-t border-border px-6 py-3">{@render actions()}</footer>
		{/if}
	</div>
</dialog>
