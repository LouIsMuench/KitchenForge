<script lang="ts">
	import Icon from './Icon.svelte';

	// Phase 11a primitive (for G9): a manual popover, so it sits in the top
	// layer above dialogs, placed above the bottom stack (--bottom-stack).
	// The action is offered only where an endpoint can really undo.
	type Props = {
		open: boolean;
		message: string;
		actionLabel?: string;
		onaction?: () => void;
		timeout?: number;
	};
	let { open = $bindable(false), message, actionLabel, onaction, timeout = 5000 }: Props = $props();
	let bar: HTMLElement;

	$effect(() => {
		if (!open) return bar.hidePopover?.();
		bar.showPopover?.();
		const timer = setTimeout(() => (open = false), timeout);
		return () => clearTimeout(timer);
	});
</script>

<div
	bind:this={bar}
	popover="manual"
	role="status"
	aria-live="polite"
	class="fixed inset-auto bottom-[calc(var(--bottom-stack,0px)+1rem)] left-1/2 m-0 [&:popover-open]:flex w-[min(100%-2rem,36rem)]
		-translate-x-1/2 items-center gap-2 rounded-xl bg-text py-1 pr-1 pl-4 text-bg shadow-2"
>
	<p class="min-w-0 flex-1 py-2 type-body-m">{message}</p>
	{#if actionLabel && onaction}
		<button
			type="button"
			class="min-h-11 shrink-0 rounded-full px-3 type-label-l text-primary-soft"
			onclick={() => {
				onaction();
				open = false;
			}}>{actionLabel}</button
		>
	{/if}
	<button type="button" class="grid size-11 shrink-0 place-items-center rounded-full" aria-label="Meldung schließen" onclick={() => (open = false)}>
		<Icon name="close" size={20} />
	</button>
</div>
