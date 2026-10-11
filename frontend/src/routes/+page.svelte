<script lang="ts">
	import { ChefHat, Plus } from 'lucide-svelte';
</script>

<svelte:head>
	<title>KitchenForge</title>
	<meta name="description" content="Rezepte, Nährwerte und Mealprep für den eigenen Haushalt." />
</svelte:head>

<header class="mb-6">
	<h1 class="text-2xl font-semibold tracking-tight">Rezepte</h1>
</header>

<!-- TODO(ANNahme): SPEC.md section 9.1 requires a search field, filter chips
     and a card grid. Those depend on the recipe API from phase 1, so phase 0
     ships the specified empty state only. No placeholder data is invented. -->
<div class="flex flex-col items-center justify-center gap-4 rounded-xl border border-dashed border-zinc-300 px-6 py-16 text-center dark:border-zinc-700">
	<ChefHat class="text-zinc-400" size={40} aria-hidden="true" />
	<p class="text-lg font-medium">Noch keine Rezepte</p>
	<a
		href="/rezepte/neu"
		class="flex items-center gap-2 rounded-lg bg-amber-600 px-4 py-2.5 font-medium text-white"
	>
		<Plus size={18} aria-hidden="true" />
		Erstes Rezept anlegen
	</a>
</div>
