<script lang="ts">
	import { page } from '$app/state';
	import Button from '$lib/components/ui/Button.svelte';
	import EmptyState from '$lib/components/ui/EmptyState.svelte';

	// SPEC.md section 8: errors must be friendly, never a crash. Phase 11e (L1):
	// the EmptyState primitive with "Zur Übersicht"; other errors also offer
	// "Erneut versuchen" (a reload, since the failed load may have been transient).
	const isNotFound = $derived(page.status === 404);
</script>

<svelte:head>
	<title>{isNotFound ? 'Nicht gefunden' : 'Fehler'} · KitchenForge</title>
</svelte:head>

<div class="flex min-h-[60dvh] flex-col justify-center">
	<EmptyState
		icon={isNotFound ? 'search' : 'error'}
		title={isNotFound ? 'Seite nicht gefunden' : 'Etwas ist schiefgelaufen'}
		text={isNotFound ? 'Diese Adresse gibt es nicht (mehr).' : 'Die Seite konnte nicht geladen werden.'}
	>
		{#snippet action()}
			<div class="flex flex-col items-center gap-2">
				{#if !isNotFound}
					<Button icon="refresh" onclick={() => location.reload()}>Erneut versuchen</Button>
				{/if}
				<Button variant={isNotFound ? 'filled' : 'text'} icon={isNotFound ? 'menu_book' : undefined} href="/">Zur Rezeptübersicht</Button>
			</div>
		{/snippet}
	</EmptyState>
</div>
