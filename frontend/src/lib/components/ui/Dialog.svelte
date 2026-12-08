<script lang="ts">
	import type { Snippet } from 'svelte';
	import IconButton from './IconButton.svelte';

	// Phase 11a primitive (fixes G4): the native <dialog> with showModal() gives
	// the focus trap, Esc, an inert background, the top layer and, in Chrome,
	// the Android back gesture (CloseWatcher). `sheet` docks it to the bottom
	// on phones. Focus returns to the opener on close.
	type Props = {
		open: boolean;
		title: string;
		sheet?: boolean;
		/** Click on the backdrop closes (default); false for forms with input. */
		dismissable?: boolean;
		onclose?: () => void;
		children: Snippet;
		actions?: Snippet;
	};
	let { open = $bindable(false), title, sheet = false, dismissable = true, onclose, children, actions }: Props = $props();
	const id = $props.id();
	let dialog: HTMLDialogElement;
	let opener: Element | null = null;

	$effect(() => {
		if (open && !dialog.open) {
			opener = document.activeElement;
			dialog.showModal();
		} else if (!open && dialog.open) {
			dialog.close();
		}
	});

	function closed() {
		open = false;
		onclose?.();
		if (opener instanceof HTMLElement) opener.focus();
	}
</script>

<dialog
	bind:this={dialog}
	aria-labelledby="{id}-title"
	onclose={closed}
	onclick={(e) => {
		if (dismissable && e.target === dialog) dialog.close();
	}}
	class="kf-dialog m-auto w-[min(100%-2rem,32rem)] rounded-card border border-transparent bg-surface p-0 text-text
		shadow-2 backdrop:bg-black/50 dark:border-border {sheet
		? 'kf-sheet mb-0 max-h-[90dvh] w-full max-w-none rounded-b-none pb-[env(safe-area-inset-bottom)] sm:mb-auto sm:w-[min(100%-2rem,36rem)] sm:rounded-b-card'
		: 'max-h-[85dvh]'}"
>
	<div class="flex max-h-[inherit] flex-col">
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
