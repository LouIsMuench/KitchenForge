<script lang="ts">
	import Snackbar from '$lib/components/ui/Snackbar.svelte';
	import { dismissToast, toasts } from '$lib/stores/ui';

	// Phase 11b (G9): replaces ToastHost. Shows the queue head; closing it
	// (timeout, ×, action) moves to the next one.
	const icons = { success: 'check_circle', error: 'error', info: 'info' } as const;
	const current = $derived($toasts[0] ?? null);
</script>

{#key current?.id}
	{#if current}
		<Snackbar
			open={true}
			message={current.message}
			icon={icons[current.kind]}
			actionLabel={current.actionLabel}
			onaction={current.onaction}
			timeout={current.timeout}
			onclose={() => dismissToast(current.id)}
		/>
	{/if}
{/key}
