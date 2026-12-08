<script lang="ts">
	import Icon from '$lib/components/ui/Icon.svelte';
	import MacroChips from '$lib/components/MacroChips.svelte';
	import RecipeImage from '$lib/components/RecipeImage.svelte';
	import type { RecipeSummary } from '$lib/types';

	// SPEC.md section 9.1: hero image 16:9, title, large kcal per portion,
	// three coloured macro chips, tag badges and a servings indicator.
	interface Props {
		recipe: RecipeSummary;
	}

	let { recipe }: Props = $props();

	const kcal = $derived(recipe.macros.per_serving.kcal.toLocaleString('de-DE'));
</script>

<a
	href="/rezepte/{recipe.id}"
	class="group flex flex-col overflow-hidden rounded-2xl border border-zinc-200 bg-white transition hover:border-amber-400 hover:shadow-md dark:border-zinc-800 dark:bg-zinc-900 dark:hover:border-amber-500"
>
	<RecipeImage title={recipe.title} imageUrl={recipe.image_url} />
	<div class="flex flex-1 flex-col gap-2 p-3">
		<h2 class="line-clamp-2 font-semibold leading-tight group-hover:text-amber-700 dark:group-hover:text-amber-400">
			{recipe.title}
		</h2>
		<p class="flex items-baseline gap-1">
			<span class="text-2xl font-bold text-amber-700 dark:text-amber-400">{kcal}</span>
			<span class="text-xs text-zinc-500 dark:text-zinc-400">kcal / Portion</span>
		</p>
		<MacroChips macros={recipe.macros.per_serving} compact />
		<div class="mt-auto flex items-center justify-between gap-2 pt-1">
			<ul class="flex flex-wrap gap-1">
				{#each recipe.tags.slice(0, 3) as tag (tag.id)}
					<li class="rounded-full bg-zinc-100 px-2 py-0.5 text-[11px] font-medium text-zinc-600 dark:bg-zinc-800 dark:text-zinc-300">
						{tag.name}
					</li>
				{/each}
				{#if recipe.tags.length > 3}
					<li class="text-[11px] text-zinc-500">+{recipe.tags.length - 3}</li>
				{/if}
			</ul>
			<span class="flex shrink-0 items-center gap-1 text-xs text-zinc-500 dark:text-zinc-400">
				<Icon name="group" size={14} />
				{recipe.servings}
			</span>
		</div>
	</div>
</a>
