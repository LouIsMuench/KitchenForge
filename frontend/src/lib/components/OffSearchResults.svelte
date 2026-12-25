<script lang="ts">
	/**
	 * SPEC.md sections 6.7/9.8: the "Online · Open Food Facts" block, ported from
	 * openMacro's CatalogSearch. Searches on an explicit tap, or once by itself
	 * with `auto` (OFF allows ~10 searches per minute); a busy OFF (503) is retried after 0.8 s and
	 * 3.2 s. A hit whose barcode is already in the catalog opens that ingredient.
	 */
	import Icon from '$lib/components/ui/Icon.svelte';
	import { fmt1, OffBusyError, searchOff, withRetry } from '$lib/foodSearch';
	import { online } from '$lib/stores/ui';
	import type { BarcodeProduct, Ingredient } from '$lib/types';

	interface Props {
		/** The text typed into the search field or the name field. */
		query: string;
		/** The local catalog, to spot products that are already there. */
		ingredients: Ingredient[];
		/** Search once without a tap (the picker opened for an unresolved import row). */
		auto?: boolean;
		onpick: (product: BarcodeProduct) => void;
		onexisting: (ingredient: Ingredient) => void;
	}

	let { query, ingredients, auto = false, onpick, onexisting }: Props = $props();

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

	// The picker prefilled the field: search straight away, no tap.
	$effect(() => {
		if (auto && term.length >= 2 && view.phase === 'idle' && searchedFor !== term) void search();
	});

	const busy = (error: unknown) => error instanceof OffBusyError;

	function byBarcode(code: string): Ingredient | undefined {
		return ingredients.find((item) => item.barcode === code);
	}

	async function search() {
		if (term.length < 2 || !$online || view.phase === 'loading') return;
		const mine = ++ticket;
		searchedFor = term;
		view = { phase: 'loading', retrying: false };
		try {
			const result = await withRetry(() => searchOff(term), busy, {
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
			const next = await withRetry(() => searchOff(searchedFor, prev.page + 1), busy);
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
		'mt-1 flex min-h-12 w-full items-center justify-center gap-2 rounded-full border border-outline px-4 type-label-l text-primary active:bg-surface-2 disabled:opacity-40';
</script>

{#if term.length >= 2}
	<section class="pt-2" aria-label="Online-Suche">
		<h3 class="px-1 pb-1 type-label-m text-text-2">
			Online · Open Food Facts
		</h3>

		{#if view.phase === 'done'}
			{#if view.products.length > 0}
				<ul class="divide-y divide-border">
					{#each view.products as product (product.barcode)}
						{@const known = byBarcode(product.barcode)}
						<li>
							<button
								type="button"
								class="flex min-h-14 w-full items-center gap-3 rounded-xl px-1 py-1.5 text-left active:bg-surface-2"
								onclick={() => pick(product)}
							>
								<span class="min-w-0 flex-1">
									<span class="block truncate type-body-l text-text">
										{product.product_name}
										{#if known}<span class="ml-1 type-caption text-text-2">im Katalog</span>{/if}
									</span>
									<span class="block truncate type-caption text-text-2 tabular-nums">
										{product.brand ? `${product.brand} · ` : ''}{Math.round(product.kcal_per_100g ?? 0)} kcal · P {fmt1(product.protein_per_100g)} · K {fmt1(product.carbs_per_100g)} · F {fmt1(product.fat_per_100g)} g / 100 g
									</span>
								</span>
								<span
									aria-hidden="true"
									class="grid size-11 shrink-0 place-items-center rounded-full {known
										? 'border-[1.5px] border-primary text-primary'
										: 'bg-surface-2 text-text'}"
								>
									{#if known}<Icon name="check" size={20} />{:else}<Icon name="add" size={20} />{/if}
								</span>
							</button>
						</li>
					{/each}
				</ul>
			{:else}
				<p class="px-1 py-3 type-body-m text-text-2">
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
					<Icon name="search" size={16} />
					<span data-clamp class="min-w-0 truncate">„{term}“ online suchen</span>
				{:else}
					Offline – nur dein Katalog
				{/if}
			</button>
		{/if}
	</section>
{/if}

{#snippet skeleton(retrying: boolean)}
	<div class="space-y-2 py-2">
		<p role="status" class={retrying ? 'px-1 type-body-m text-text-2' : 'sr-only'}>
			{retrying ? 'Open Food Facts ist ausgelastet – neuer Versuch …' : 'Suche läuft …'}
		</p>
		{#each [0, 1, 2] as i (i)}
			<div aria-hidden="true" class="h-12 animate-pulse rounded-xl bg-surface-2"></div>
		{/each}
	</div>
{/snippet}

{#snippet failed(retry: () => void)}
	<div class="mt-1 rounded-xl bg-surface-2 px-3 py-3 type-body-m text-text">
		<p>Die Online-Suche hat nicht geantwortet. Versuch es noch einmal.</p>
		<button type="button" class="{buttonClass} mt-2 bg-surface" onclick={retry}>Noch einmal</button>
	</div>
{/snippet}
