<script lang="ts">
	import { page } from '$app/state';
	import { TriangleAlert } from 'lucide-svelte';

	// SPEC.md section 8: errors must be friendly, never a crash.
	const isNotFound = $derived(page.status === 404);
</script>

<svelte:head>
	<title>{isNotFound ? 'Nicht gefunden' : 'Fehler'} · KitchenForge</title>
</svelte:head>

<div class="flex flex-col items-center justify-center gap-4 py-16 text-center">
	<TriangleAlert class="text-amber-600" size={40} aria-hidden="true" />
	<h1 class="text-xl font-semibold">
		{isNotFound ? 'Seite nicht gefunden' : 'Etwas ist schiefgelaufen'}
	</h1>
	<p class="max-w-sm text-sm text-zinc-500 dark:text-zinc-400">
		{#if isNotFound}
			Diese Adresse existiert nicht (mehr).
		{:else}
			Die Seite konnte nicht geladen werden. Bitte erneut versuchen.
		{/if}
	</p>
	<a
		href="/"
		class="flex min-h-[44px] items-center rounded-lg bg-amber-600 px-4 py-2.5 font-medium text-white"
	>
		Zur Rezeptübersicht
	</a>
</div>
