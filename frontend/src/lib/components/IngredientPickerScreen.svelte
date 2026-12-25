<script lang="ts">
	/**
	 * Phase 11c (E3): choosing an ingredient in the recipe editor. On phones a
	 * full-screen Dialog (search field on top, catalogue hits, "Neue Zutat
	 * anlegen", the Open Food Facts block), so nothing floats out of view or
	 * under the keyboard; from `md` a centred dialog.
	 * TODO(ANNahme): the plan says "ab md als Popover"; a centred dialog keeps
	 * one component with the same focus trap, Esc and APK back handling.
	 * Since 11e also the pantry's "Zutat hinzufügen" (the old inline picker is gone).
	 */
	import { untrack } from 'svelte';
	import Dialog from '$lib/components/ui/Dialog.svelte';
	import Icon from '$lib/components/ui/Icon.svelte';
	import OffSearchResults from '$lib/components/OffSearchResults.svelte';
	import { similarIngredients } from '$lib/foodSearch';
	import type { BarcodeProduct, Ingredient } from '$lib/types';

	interface Props {
		open: boolean;
		ingredients: Ingredient[];
		selected?: Ingredient | null;
		onselect: (ingredient: Ingredient) => void;
		/** Prefills the search field on opening (the import row's name). */
		initialQuery?: string;
		/** Search Open Food Facts for the prefill at once (unresolved import rows only). */
		autoSearch?: boolean;
		/** "Neue Zutat anlegen" with the text typed so far. */
		oncreate?: (typed: string) => void;
		/** An Open Food Facts hit that is not in the catalogue yet. */
		onproduct?: (product: BarcodeProduct) => void;
		/** Runs whenever it closes (a choice, ✕, Esc, the APK's back button). */
		onclose?: () => void;
	}

	let {
		open = $bindable(false),
		ingredients,
		selected = null,
		initialQuery = '',
		autoSearch = false,
		onselect,
		oncreate,
		onproduct,
		onclose
	}: Props = $props();

	let query = $state('');
	let field = $state<HTMLInputElement>();
	/** Opened with `autoSearch` and not typed in since. */
	let prefilled = $state(false);

	// Each opening starts with the prefill (usually empty) and the cursor in the field.
	$effect(() => {
		if (!open) return;
		const seed = untrack(() => initialQuery);
		query = seed;
		prefilled = untrack(() => autoSearch);
		// select(), so typing replaces the prefill instead of backspacing it.
		queueMicrotask(() => {
			field?.focus();
			if (seed) field?.select();
		});
	});

	const matches = $derived.by(() => {
		const needle = query.trim().toLowerCase();
		const pool = needle ? ingredients.filter((item) => item.name.toLowerCase().includes(needle)) : ingredients;
		return pool.slice(0, 50);
	});

	/** Only without a real match; Enter never picks one of these. */
	const similar = $derived(matches.length === 0 ? similarIngredients(query, ingredients) : []);

	function choose(ingredient: Ingredient) {
		open = false;
		onselect(ingredient);
	}

	function onkeydown(event: KeyboardEvent) {
		if (event.key === 'Enter' && matches.length > 0) {
			event.preventDefault();
			choose(matches[0]);
		}
	}
</script>

<Dialog
	bind:open
	fullscreen
	title="Zutat wählen"
	{onclose}
	class="md:m-auto md:h-auto md:max-h-[85dvh] md:w-[min(100%-2rem,36rem)] md:rounded-card md:border md:border-transparent md:pt-0 md:pb-0 md:shadow-2 md:dark:border-border"
>
	<div class="sticky top-0 z-10 -mx-6 bg-surface px-6 pb-2">
		<div class="relative flex items-center">
			<Icon name="search" class="pointer-events-none absolute left-4 text-text-2" />
			<input
				bind:this={field}
				type="search"
				bind:value={query}
				{onkeydown}
				oninput={() => (prefilled = false)}
				placeholder="Zutat suchen"
				aria-label="Zutat suchen"
				enterkeyhint="search"
				autocomplete="off"
				class="min-h-12 w-full min-w-0 rounded-full border border-outline bg-surface-2 pr-4 pl-12 [&::-webkit-search-cancel-button]:hidden type-body-l text-text placeholder:text-text-3"
			/>
		</div>
	</div>

	{#if matches.length > 0}
		<ul aria-label="Treffer im Katalog">
			{#each matches as ingredient (ingredient.id)}{@render hit(ingredient)}{/each}
		</ul>
	{:else}
		<p class="px-2 py-4 type-body-m text-text-2">Keine Zutat im Katalog passt zu „{query.trim()}“.</p>
		{#if similar.length > 0}
			<h3 class="px-1 pb-1 type-label-m text-text-2">Ähnlich im Katalog</h3>
			<ul aria-label="Ähnlich im Katalog">
				{#each similar as ingredient (ingredient.id)}{@render hit(ingredient)}{/each}
			</ul>
		{/if}
	{/if}

	{#if oncreate}
		<div class="mt-1 border-t border-border pt-1"></div>
		<button
			type="button"
			class="flex min-h-14 w-full items-center gap-3 rounded-xl px-2 text-left type-label-l text-primary active:bg-surface-2"
			onclick={() => {
				const typed = query.trim();
				open = false;
				oncreate(typed);
			}}
		>
			<Icon name="add" />
			<span class="min-w-0">{query.trim() ? `„${query.trim()}“ neu anlegen` : 'Neue Zutat anlegen'}</span>
		</button>
	{/if}

	{#if onproduct}
		<OffSearchResults
			{query}
			{ingredients}
			auto={prefilled}
			onpick={(product) => {
				open = false;
				onproduct(product);
			}}
			onexisting={choose}
		/>
	{/if}
</Dialog>

{#snippet hit(ingredient: Ingredient)}
	<li>
		<button
			type="button"
			class="flex min-h-14 w-full items-center gap-3 rounded-xl px-2 text-left active:bg-surface-2"
			aria-current={selected?.id === ingredient.id ? 'true' : undefined}
			onclick={() => choose(ingredient)}
		>
			<span class="flex min-w-0 flex-1 flex-col">
				<span class="type-body-l text-text">{ingredient.name}</span>
				<span class="font-num type-caption text-text-2">{ingredient.kcal_per_100g.toLocaleString('de-DE')} kcal/100 g</span>
			</span>
			{#if selected?.id === ingredient.id}<Icon name="check" class="text-primary" />{/if}
		</button>
	</li>
{/snippet}
