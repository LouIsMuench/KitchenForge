<script lang="ts">
	import Icon from '$lib/components/ui/Icon.svelte';
	import MacroChips from '$lib/components/MacroChips.svelte';
	import RecipeImage from '$lib/components/RecipeImage.svelte';
	import type { RecipeSummary } from '$lib/types';

	// Phase 11c (U2, U5): on phones a list card (72 px image left, title on
	// up to two lines, kcal per portion in text colour, macro dots); from `sm`
	// a grid card with the 16:9 image on top and the first tags.
	interface Props {
		recipe: RecipeSummary;
	}

	let { recipe }: Props = $props();

	const kcal = $derived(recipe.macros.per_serving.kcal.toLocaleString('de-DE'));
</script>

<a
	href="/rezepte/{recipe.id}"
	class="flex min-h-[5.5rem] items-center gap-3 rounded-xl border border-transparent bg-surface p-2 shadow-1 transition duration-120
		ease-standard active:scale-[0.99] active:bg-surface-2 dark:border-border sm:flex-col sm:items-stretch sm:gap-0 sm:overflow-hidden
		sm:rounded-card sm:p-0"
>
	<div class="size-18 shrink-0 overflow-hidden rounded-lg sm:size-auto sm:rounded-none">
		<RecipeImage title={recipe.title} imageUrl={recipe.image_url} aspect="fill" class="sm:aspect-video" />
	</div>
	<div class="flex min-w-0 flex-1 flex-col gap-1 sm:p-4">
		<h2 data-clamp class="line-clamp-2 type-title-s text-text">{recipe.title}</h2>
		<p class="flex items-baseline gap-1 whitespace-nowrap">
			<span class="font-num type-label-l text-text">{kcal}</span>
			<span class="type-caption text-text-2">kcal/Portion</span>
		</p>
		<MacroChips macros={recipe.macros.per_serving} compact />
		<div class="mt-2 hidden items-center justify-between gap-2 sm:flex">
			<ul class="flex min-w-0 flex-wrap gap-1">
				{#each recipe.tags.slice(0, 3) as tag (tag.id)}
					<li class="rounded-lg bg-surface-2 px-2 py-0.5 type-caption text-text-2">{tag.name}</li>
				{/each}
				{#if recipe.tags.length > 3}
					<li class="px-1 py-0.5 type-caption text-text-2">+{recipe.tags.length - 3}</li>
				{/if}
			</ul>
			<span class="flex shrink-0 items-center gap-1 type-caption text-text-2">
				<Icon name="group" size={16} />
				<span class="font-num">{recipe.servings}</span>
				<span class="sr-only">Portionen</span>
			</span>
		</div>
	</div>
</a>
