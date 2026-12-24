<script lang="ts">
	import type { IconName } from '$lib/icons';
	import Icon from './Icon.svelte';

	// Phase 11a primitive (G9, mounted through SnackbarHost in 11b): a manual
	// popover, so it sits in the top layer above the page, placed above the
	// bottom stack (--bottom-stack). The action is offered only where an
	// endpoint can really undo. A dialog opened later lies above it (top-layer
	// order), so undo snackbars are raised after their overlay has closed.
	type Props = {
		open: boolean;
		message: string;
		icon?: IconName;
		actionLabel?: string;
		onaction?: () => void;
		timeout?: number;
		onclose?: () => void;
	};
	let { open = $bindable(false), message, icon, actionLabel, onaction, timeout = 5000, onclose }: Props = $props();
	let bar: HTMLElement;

	function close() {
		open = false;
		onclose?.();
	}

	$effect(() => {
		if (!open) return bar.hidePopover?.();
		bar.showPopover?.();
		const timer = setTimeout(close, timeout);
		return () => clearTimeout(timer);
	});
</script>

<div
	bind:this={bar}
	popover="manual"
	role="status"
	aria-live="polite"
	class="fixed inset-auto bottom-[calc(var(--bottom-stack,0px)+1rem)] left-1/2 m-0 [&:popover-open]:flex flex-wrap w-[min(100%-2rem,36rem)]
		-translate-x-1/2 items-center gap-2 rounded-xl bg-text py-1 pr-1 pl-4 text-bg shadow-2 md:ml-28"
>
	{#if icon}<Icon name={icon} size={20} class="shrink-0" />{/if}
	<!-- 11c: with a long action the text keeps ≥ 10 rem and the action wraps below. -->
	<p class="min-w-0 flex-[1_1_10rem] py-2 type-body-m">{message}</p>
	<!-- The action and × stay one group, so a narrow phone wraps them together
	     to a right-aligned second row instead of dropping × alone to the left. -->
	<div class="ml-auto flex shrink-0 items-center gap-2">
		{#if actionLabel && onaction}
			<button
				type="button"
				class="min-h-11 shrink-0 rounded-full px-3 type-label-l text-primary-soft"
				onclick={() => {
					onaction();
					close();
				}}>{actionLabel}</button
			>
		{/if}
		<button type="button" class="grid size-11 shrink-0 place-items-center rounded-full" aria-label="Meldung schließen" onclick={close}>
			<Icon name="close" size={20} />
		</button>
	</div>
</div>
