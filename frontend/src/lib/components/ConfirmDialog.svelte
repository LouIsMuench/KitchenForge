<script lang="ts">
	import Icon from '$lib/components/ui/Icon.svelte';

	// Small confirm dialog used for destructive actions (SPEC.md 9.2, 9.3, 9.8).
	interface Props {
		open: boolean;
		title: string;
		message: string;
		confirmLabel?: string;
		cancelLabel?: string;
		danger?: boolean;
		busy?: boolean;
		onconfirm: () => void;
		oncancel: () => void;
	}

	let {
		open,
		title,
		message,
		confirmLabel = 'Bestätigen',
		cancelLabel = 'Abbrechen',
		danger = true,
		busy = false,
		onconfirm,
		oncancel
	}: Props = $props();

	function onKeydown(event: KeyboardEvent) {
		if (event.key === 'Escape' && open) oncancel();
	}
</script>

<svelte:window on:keydown={onKeydown} />

{#if open}
	<div
		class="fixed inset-0 z-70 flex items-center justify-center bg-black/50 p-4"
		role="presentation"
		onclick={(event) => {
			if (event.target === event.currentTarget) oncancel();
		}}
	>
		<div
			class="w-full max-w-sm rounded-2xl bg-white p-5 shadow-xl dark:bg-zinc-900"
			role="alertdialog"
			aria-modal="true"
			aria-labelledby="confirm-title"
		>
			<div class="mb-3 flex items-start justify-between gap-2">
				<h2 id="confirm-title" class="text-lg font-semibold">{title}</h2>
				<button
					type="button"
					class="flex size-11 items-center justify-center rounded-lg hover:bg-zinc-100 dark:hover:bg-zinc-800"
					aria-label="Dialog schließen"
					onclick={oncancel}
				>
					<Icon name="close" size={18} />
				</button>
			</div>
			<p class="mb-5 text-sm text-zinc-600 dark:text-zinc-300">{message}</p>
			<div class="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
				<button
					type="button"
					class="rounded-lg border border-zinc-300 px-4 py-2.5 font-medium hover:bg-zinc-100 dark:border-zinc-700 dark:hover:bg-zinc-800"
					onclick={oncancel}
				>
					{cancelLabel}
				</button>
				<button
					type="button"
					class="rounded-lg px-4 py-2.5 font-medium text-white disabled:opacity-60 {danger
						? 'bg-red-600 hover:bg-red-700'
						: 'bg-amber-600 hover:bg-amber-700'}"
					disabled={busy}
					onclick={onconfirm}
				>
					{confirmLabel}
				</button>
			</div>
		</div>
	</div>
{/if}
