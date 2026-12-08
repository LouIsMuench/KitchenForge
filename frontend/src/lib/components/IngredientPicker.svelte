<script lang="ts">
	import Icon from '$lib/components/ui/Icon.svelte';
	import OffSearchResults from '$lib/components/OffSearchResults.svelte';
	import type { BarcodeProduct, Ingredient } from '$lib/types';

	// SPEC.md section 9.3: autocomplete ingredient field. With `onproduct` the
	// end of the list searches Open Food Facts (by user request, replaces
	// "+ Neue Zutat anlegen"); otherwise it offers `oncreate`.
	interface Props {
		ingredients: Ingredient[];
		selected: Ingredient | null;
		onselect: (ingredient: Ingredient) => void;
		/** With the text typed so far (the new ingredient's name). */
		oncreate?: (typed: string) => void;
		/** An Open Food Facts hit that is not in the catalog yet. */
		onproduct?: (product: BarcodeProduct) => void;
		placeholder?: string;
		/** In a Sheet: the list flows in the page instead of floating, so the
		 * sheet's scroll area cannot clip it (11b; the full-screen picker is E3). */
		inline?: boolean;
	}

	let {
		ingredients,
		selected,
		onselect,
		oncreate,
		onproduct,
		placeholder = 'Zutat suchen …',
		inline = false
	}: Props = $props();

	let query = $state('');
	let open = $state(false);

	// When a line already has an ingredient, its name pre-fills the field.
	$effect(() => {
		if (selected) query = selected.name;
	});

	const matches = $derived.by(() => {
		const needle = query.trim().toLowerCase();
		const pool = needle
			? ingredients.filter((item) => item.name.toLowerCase().includes(needle))
			: ingredients;
		return pool.slice(0, 8);
	});

	function choose(ingredient: Ingredient) {
		onselect(ingredient);
		query = ingredient.name;
		open = false;
	}

	function onKeydown(event: KeyboardEvent) {
		if (event.key === 'Enter' && matches.length > 0 && query !== selected?.name) {
			event.preventDefault();
			choose(matches[0]);
		}
	}
</script>

<div class="relative">
	<div class="relative">
		<Icon name="search"
			size={16}
			class="pointer-events-none absolute top-1/2 left-3 -translate-y-1/2 text-zinc-400" />
		<input
			type="text"
			bind:value={query}
			onfocus={() => (open = true)}
			onblur={() => setTimeout(() => (open = false), 150)}
			onkeydown={onKeydown}
			{placeholder}
			aria-label="Zutat auswählen"
			class="min-h-[44px] w-full rounded-lg border border-zinc-300 bg-white py-2 pr-3 pl-9 text-base dark:border-zinc-700 dark:bg-zinc-900"
		/>
	</div>

	{#if open}
		<!-- mousedown keeps the focus in the field, so a tap does not close the list. -->
		<div role="presentation" onmousedown={(event) => event.preventDefault()}>
		<ul
			class="{inline ? 'relative' : 'absolute inset-x-0 top-full z-30'} mt-1 max-h-96 overflow-auto rounded-xl border border-zinc-200 bg-white shadow-lg dark:border-zinc-700 dark:bg-zinc-900"
		>
			{#each matches as ingredient (ingredient.id)}
				<li>
					<button
						type="button"
						class="flex min-h-[44px] w-full items-center justify-between gap-2 px-3 py-2 text-left text-sm hover:bg-amber-50 dark:hover:bg-amber-950/40"
						onmousedown={(event) => {
							event.preventDefault();
							choose(ingredient);
						}}
					>
						<span class="truncate font-medium">{ingredient.name}</span>
						<span class="shrink-0 text-xs text-zinc-500 dark:text-zinc-400">
							{ingredient.kcal_per_100g} kcal/100 g
						</span>
					</button>
				</li>
			{/each}
			{#if matches.length === 0}
				<li class="px-3 py-2 text-sm text-zinc-500 dark:text-zinc-400">Keine Treffer</li>
			{/if}
			{#if onproduct}
				<li class="border-t border-zinc-200 px-2 pb-2 dark:border-zinc-700">
					<OffSearchResults
						query={query === selected?.name ? '' : query}
						{ingredients}
						onpick={(product) => {
							open = false;
							onproduct(product);
						}}
						onexisting={choose}
					/>
				</li>
			{:else if oncreate}
			<li class="border-t border-zinc-200 dark:border-zinc-700">
				<button
					type="button"
					class="flex min-h-[44px] w-full items-center gap-2 px-3 py-2 text-left text-sm font-medium text-amber-700 hover:bg-amber-50 dark:text-amber-400 dark:hover:bg-amber-950/40"
					onmousedown={(event) => {
						event.preventDefault();
						open = false;
						oncreate(query === selected?.name ? '' : query.trim());
					}}
				>
					<Icon name="add" size={16} />
					Neue Zutat anlegen
				</button>
			</li>
			{/if}
		</ul>
		</div>
	{/if}
</div>
