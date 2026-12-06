<script lang="ts">
	/**
	 * SPEC.md sections 6.7/9.8: the "Online · Open Food Facts" block, ported from
	 * openMacro's CatalogSearch. Searches only on an explicit tap (OFF allows
	 * ~10 searches per minute); a busy OFF (503) is retried after 0.8 s and
	 * 3.2 s. A hit whose barcode is already in the catalog opens that ingredient.
	 */
	import { Check, Plus, Search } from 'lucide-svelte';
	import { ApiError, searchFoodProducts } from '$lib/api';
	import { fmt1, withRetry } from '$lib/foodSearch';
	import { online } from '$lib/stores/ui';
	import type { BarcodeProduct, Ingredient } from '$lib/types';

	interface Props {
		/** The text typed into the search field or the name field. */
		query: string;
		/** The local catalog, to spot products that are already there. */
		ingredients: Ingredient[];
		onpick: (product: BarcodeProduct) => void;
		onexisting: (ingredient: Ingredient) => void;
	}

	let { query, ingredients, onpick, onexisting }: Props = $props();

	type State =
		| { phase: 'idle' }
		| { phase: 'loading'; retrying: boolean }
		| { phase: 'error' }
		| { phase: 'done'; products: BarcodeProduct[]; more: boolean; page: number };

	let view = $state<State>({ phase: 'idle' });
	let searchedFor = $state('');
	let loadingMore = $state(false);
	let moreFailed = $state(false);
	/** Bumped per request; an answer for an older one is dropped. */
	let ticket = 0;

	const term = $derived(query.trim());

	// A new text invalidates old results; the user searches again explicitly.
	$effect(() => {
		if (term !== searchedFor && view.phase !== 'idle') {
			ticket++;
			view = { phase: 'idle' };
			moreFailed = false;
			loadingMore = false;
		}
	});

	const busy = (error: unknown) => error instanceof ApiError && error.status === 503;

	function byBarcode(code: string): Ingredient | undefined {
		return ingredients.find((item) => item.barcode === code);
	}

	async function search() {
		if (term.length < 2 || !$online || view.phase === 'loading') return;
		const mine = ++ticket;
		searchedFor = term;
		view = { phase: 'loading', retrying: false };
		try {
			const result = await withRetry(() => searchFoodProducts(term), busy, {
				onRetry: () => {
					if (mine === ticket) view = { phase: 'loading', retrying: true };
				}
			});
			if (mine === ticket) view = { phase: 'done', ...result, page: 1 };
		} catch {
			if (mine === ticket) view = { phase: 'error' };
		}
	}

	async function loadMore() {
		if (view.phase !== 'done' || loadingMore) return;
		const prev = view;
		const mine = ticket;
		loadingMore = true;
		moreFailed = false;
		try {
			const next = await withRetry(() => searchFoodProducts(searchedFor, prev.page + 1), busy);
			if (mine !== ticket) return;
			const seen = new Set(prev.products.map((p) => p.barcode));
			view = {
				phase: 'done',
				page: prev.page + 1,
				more: next.more,
				products: [...prev.products, ...next.products.filter((p) => !seen.has(p.barcode))]
			};
		} catch {
			if (mine === ticket) moreFailed = true;
		} finally {
			if (mine === ticket) loadingMore = false;
		}
	}

	function pick(product: BarcodeProduct) {
		const known = byBarcode(product.barcode);
		if (known) onexisting(known);
		else onpick(product);
	}

	const buttonClass =
		'mt-1 flex min-h-[44px] w-full items-center justify-center gap-2 rounded-lg border border-zinc-300 px-4 py-2.5 text-sm font-medium hover:bg-zinc-100 disabled:opacity-50 dark:border-zinc-700 dark:hover:bg-zinc-800';
</script>

{#if term.length >= 2}
	<section class="pt-2" aria-label="Online-Suche">
		<h3 class="px-1 pb-1 text-xs font-medium tracking-wide text-zinc-500 uppercase dark:text-zinc-400">
			Online · Open Food Facts
		</h3>

		{#if view.phase === 'done'}
			{#if view.products.length > 0}
				<ul class="divide-y divide-zinc-100 dark:divide-zinc-800">
					{#each view.products as product (product.barcode)}
						{@const known = byBarcode(product.barcode)}
						<li>
							<button
								type="button"
								class="flex min-h-14 w-full items-center gap-3 rounded-lg px-1 py-1.5 text-left hover:bg-amber-50 active:bg-amber-50 dark:hover:bg-amber-950/40"
								onclick={() => pick(product)}
							>
								<span class="min-w-0 flex-1">
									<span class="block truncate text-sm font-medium">
										{product.product_name}
										{#if known}<span class="ml-1 text-xs font-normal text-zinc-500 dark:text-zinc-400">im Katalog</span>{/if}
									</span>
									<span class="block truncate text-xs text-zinc-500 tabular-nums dark:text-zinc-400">
										{product.brand ? `${product.brand} · ` : ''}{Math.round(product.kcal_per_100g ?? 0)} kcal · P {fmt1(product.protein_per_100g)} · K {fmt1(product.carbs_per_100g)} · F {fmt1(product.fat_per_100g)} g / 100 g
									</span>
								</span>
								<span
									aria-hidden="true"
									class="grid size-11 shrink-0 place-items-center rounded-full {known
										? 'border-[1.5px] border-amber-600 text-amber-700 dark:text-amber-400'
										: 'bg-zinc-100 dark:bg-zinc-800'}"
								>
									{#if known}<Check size={20} />{:else}<Plus size={20} />{/if}
								</span>
							</button>
						</li>
					{/each}
				</ul>
			{:else}
				<p class="px-1 py-3 text-sm text-zinc-500 dark:text-zinc-400">
					Keine Produkte mit Nährwerten für „{searchedFor}“ gefunden.
				</p>
			{/if}

			{#if view.more}
				{#if loadingMore}
					{@render skeleton(false)}
				{:else if moreFailed}
					{@render failed(loadMore)}
				{:else}
					<button type="button" class={buttonClass} onclick={loadMore} disabled={!$online}>
						{$online ? 'Mehr laden' : 'Offline – nur dein Katalog'}
					</button>
				{/if}
			{/if}
		{:else if view.phase === 'loading'}
			{@render skeleton(view.retrying)}
		{:else if view.phase === 'error' && $online}
			{@render failed(search)}
		{:else}
			<button type="button" class={buttonClass} onclick={search} disabled={!$online}>
				{#if $online}
					<Search size={16} aria-hidden="true" />
					<span class="min-w-0 truncate">„{term}“ online suchen</span>
				{:else}
					Offline – nur dein Katalog
				{/if}
			</button>
		{/if}
	</section>
{/if}

{#snippet skeleton(retrying: boolean)}
	<div class="space-y-2 py-2">
		<p role="status" class={retrying ? 'px-1 text-sm text-zinc-500 dark:text-zinc-400' : 'sr-only'}>
			{retrying ? 'Open Food Facts ist ausgelastet – neuer Versuch …' : 'Suche läuft …'}
		</p>
		{#each [0, 1, 2] as i (i)}
			<div aria-hidden="true" class="h-12 animate-pulse rounded-lg bg-zinc-100 dark:bg-zinc-800"></div>
		{/each}
	</div>
{/snippet}

{#snippet failed(retry: () => void)}
	<div class="mt-1 rounded-lg bg-zinc-100 px-3 py-3 text-sm dark:bg-zinc-800">
		<p>Die Online-Suche hat nicht geantwortet. Versuch es noch einmal.</p>
		<button type="button" class="{buttonClass} mt-2 bg-white dark:bg-zinc-900" onclick={retry}>Noch einmal</button>
	</div>
{/snippet}
