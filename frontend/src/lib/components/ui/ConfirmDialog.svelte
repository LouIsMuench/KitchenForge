<script lang="ts">
	import Button from './Button.svelte';
	import Dialog from './Dialog.svelte';

	// Phase 11a primitive: confirm a final action. Reversible ones get an undo
	// snackbar instead (plan, criterion 4). Since 11b it replaces the old
	// components/ConfirmDialog too: `oncancel` runs whenever the dialog closes
	// (button, Esc, backdrop, the APK's back button, or the parent closing it
	// after a confirm), so a parent's `open={target !== null}` always resets.
	type Props = {
		open: boolean;
		title: string;
		message: string;
		confirmLabel?: string;
		cancelLabel?: string;
		danger?: boolean;
		busy?: boolean;
		onconfirm: () => void;
		oncancel?: () => void;
	};
	let {
		open = $bindable(false),
		title,
		message,
		confirmLabel = 'Bestätigen',
		cancelLabel = 'Abbrechen',
		danger = true,
		busy = false,
		onconfirm,
		oncancel
	}: Props = $props();
</script>

<Dialog
	bind:open
	{title}
	onclose={() => oncancel?.()}
>
	<p class="type-body-l text-text-2">{message}</p>
	{#snippet actions()}
		<Button variant="text" onclick={() => (open = false)}>{cancelLabel}</Button>
		<Button
			variant={danger ? 'danger' : 'filled'}
			loading={busy}
			onclick={onconfirm}>{confirmLabel}</Button
		>
	{/snippet}
</Dialog>
