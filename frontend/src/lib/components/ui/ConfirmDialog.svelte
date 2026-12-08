<script lang="ts">
	import Button from './Button.svelte';
	import Dialog from './Dialog.svelte';

	// Phase 11a primitive: confirm a final action. Reversible ones get an undo
	// snackbar instead (plan, criterion 4).
	type Props = {
		open: boolean;
		title: string;
		message: string;
		confirmLabel?: string;
		danger?: boolean;
		busy?: boolean;
		onconfirm: () => void;
	};
	let { open = $bindable(false), title, message, confirmLabel = 'Bestätigen', danger = true, busy = false, onconfirm }: Props =
		$props();
</script>

<Dialog bind:open {title}>
	<p class="type-body-l text-text-2">{message}</p>
	{#snippet actions()}
		<Button variant="text" onclick={() => (open = false)}>Abbrechen</Button>
		<Button variant={danger ? 'danger' : 'filled'} loading={busy} onclick={onconfirm}>{confirmLabel}</Button>
	{/snippet}
</Dialog>
