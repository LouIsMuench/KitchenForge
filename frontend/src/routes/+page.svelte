<script lang="ts">
	/**
	 * SPEC.md section 9.1 recipe overview, phase 11c: search field, one chip
	 * row ("Filter" with a counter, the sort, the active filters as removable
	 * chips), a filter sheet, and list cards on phones / a grid from `sm`.
	 *
	 * U1: the filter state lives in the URL (lib/recipeFilters.ts), so
	 * "filter, open a recipe, back" keeps it, and so does a reload.
	 * Filtering runs on the client over the full list: a single household holds
	 * few recipes, and this keeps the search and the chips instant.
	 */

	import { onMount } from 'svelte';
	import { page } from '$app/state';
	import Button from '$lib/components/ui/Button.svelte';
	import Chip from '$lib/components/ui/Chip.svelte';
	import EmptyState from '$lib/components/ui/EmptyState.svelte';
	import Icon from '$lib/components/ui/Icon.svelte';
	import Segmented from '$lib/components/ui/Segmented.svelte';
	import Sheet from '$lib/components/ui/Sheet.svelte';
	import Skeleton from '$lib/components/ui/Skeleton.svelte';
	import RecipeCard from '$lib/components/RecipeCard.svelte';
	import {
		ApiError,
		isOffline,
		listBatches,
		listContainerProfiles,
		listCookSessions,
		listIngredients,
		listPantry,
		listRecipes,
		matchRecipes,
		onFreshData,
		refreshRecipe
	} from '$lib/api';
	import {
		activeFilterCount,
		applyFilters,
		filtersToSearch,
		isFiltered,
		NO_FILTERS,
		parseFilters,
		SORTS,
		type RecipeFilters
	} from '$lib/recipeFilters';
	import { isNativeApp } from '$lib/server';
	import { replaceTo } from '$lib/stores/shell';
	import { online } from '$lib/stores/ui';
	import type { RecipeSort, RecipeSummary } from '$lib/types';

	let recipes = $state<RecipeSummary[]>([]);
	let loading = $state(true);
	let failure = $state<string | null>(null);
	let sheetOpen = $state(false);

	/** The URL is the truth (U1); only the search text is held while typing. */
	const filters = $derived(parseFilters(page.url.searchParams));
	let query = $state(parseFilters(page.url.searchParams).q);
	let searchTimer: ReturnType<typeof setTimeout> | null = null;

	function setFilters(next: RecipeFilters) {
		// replaceState: filtering is not a page of its own in the history.
		void replaceTo(`${page.url.pathname}${filtersToSearch(next)}`, true);
	}

	function onSearch() {
		if (searchTimer) clearTimeout(searchTimer);
		searchTimer = setTimeout(() => setFilters({ ...filters, q: query }), 250);
	}

	// The APK caches only what it has read (offlineCache.ts), so fetch every
	// recipe and the other pages' lists while the Pi is reachable.
	// shortcut: one request per recipe on every overview load; send a
	// last-modified marker if that ever weighs on the Pi.
	let warmRun = 0;
	async function warmRecipeCache(list: RecipeSummary[]) {
		const run = ++warmRun; // a newer list takes over
		for (const recipe of list) {
			if (run !== warmRun) return;
			try {
				await refreshRecipe(recipe.id);
				if (!$online) return; // answered from the cache: the Pi is gone
			} catch {
				return; // offline again or gone: the next visit retries
			}
		}
		if (run !== warmRun) return;
		void Promise.allSettled([
			listPantry(),
			matchRecipes(),
			listIngredients(),
			listBatches(),
			listCookSessions(),
			listContainerProfiles(),
			listContainerProfiles('storage'),
			listContainerProfiles('cookware')
		]);
	}

	/** U4: "Erneut versuchen" reloads the data, not the page. */
	async function load() {
		loading = recipes.length === 0; // a refresh keeps the list on screen
		failure = null;
		try {
			recipes = await listRecipes();
			if (isNativeApp() && $online) void warmRecipeCache(recipes);
		} catch (error) {
			// request() owns the online flag; the banner explains offline.
			failure = isOffline(error)
				? 'Offline und noch nichts im Cache. Mit Verbindung erneut versuchen.'
				: error instanceof ApiError
					? error.message
					: 'Unbekannter Fehler.';
		} finally {
			loading = false;
		}
	}

	onMount(() => {
		void load();
		const stop = onFreshData(() => void load());
		return () => {
			stop();
			warmRun++;
			if (searchTimer) clearTimeout(searchTimer);
		};
	});

	const sorted = (values: (string | null)[]) =>
		[...new Set(values.filter((v): v is string => !!v))].sort((a, b) => a.localeCompare(b, 'de'));

	/** All tags that occur on at least one recipe, alphabetically. */
	const allTags = $derived(sorted(recipes.flatMap((r) => r.tags.map((t) => t.name))));
	const proteinOptions = $derived(sorted(recipes.map((r) => r.auto_protein_source)));
	const carbOptions = $derived(sorted(recipes.map((r) => r.auto_carb_base)));

	const visible = $derived(applyFilters(recipes, filters));
	const count = $derived(activeFilterCount(filters));
	const sortLabel = $derived(SORTS.find((s) => s.value === filters.sort)?.label ?? 'Neueste');

	function toggleTag(name: string) {
		const tags = filters.tags.includes(name) ? filters.tags.filter((t) => t !== name) : [...filters.tags, name];
		setFilters({ ...filters, tags });
	}

	function resetFilters() {
		query = '';
		setFilters({ ...NO_FILTERS, sort: filters.sort });
	}
</script>

<svelte:head>
	<title>Rezepte · KitchenForge</title>
	<meta name="description" content="Alle Rezepte mit Nährwerten pro Portion." />
</svelte:head>

<header class="mb-3 flex flex-col gap-3">
	<h1 class="type-title-l text-text">Rezepte</h1>
	<div class="relative flex items-center">
		<Icon name="search" class="pointer-events-none absolute left-4 text-text-2" />
		<input
			type="search"
			bind:value={query}
			oninput={onSearch}
			onkeydown={(event) => {
				if (event.key === 'Enter') {
					if (searchTimer) clearTimeout(searchTimer);
					setFilters({ ...filters, q: query });
				}
			}}
			placeholder="Rezept oder Tag suchen"
			aria-label="Rezepte durchsuchen"
			enterkeyhint="search"
			class="min-h-12 w-full min-w-0 rounded-full border border-outline bg-surface pr-12 pl-12 [&::-webkit-search-cancel-button]:hidden type-body-l text-text placeholder:text-text-3"
		/>
		{#if query}
			<button
				type="button"
				class="absolute right-0 grid size-12 place-items-center rounded-full text-text-2"
				aria-label="Suche leeren"
				onclick={() => {
					query = '';
					if (searchTimer) clearTimeout(searchTimer);
					setFilters({ ...filters, q: '' });
				}}
			>
				<Icon name="close" size={20} />
			</button>
		{/if}
	</div>
</header>

{#if loading}
	<!-- SPEC.md section 9.0: skeletons in the shape of the list cards. -->
	<div class="flex flex-col gap-3 sm:grid sm:grid-cols-2 lg:grid-cols-3" aria-busy="true" aria-label="Rezepte werden geladen">
		{#each { length: 6 } as _, index (index)}
			<div class="flex items-center gap-3 rounded-xl bg-surface p-2 sm:flex-col sm:items-stretch sm:p-0">
				<Skeleton class="size-18 shrink-0 sm:aspect-video sm:size-auto sm:w-full" />
				<div class="flex flex-1 flex-col gap-2 sm:p-4">
					<Skeleton class="h-4 w-3/4" />
					<Skeleton class="h-4 w-1/3" />
				</div>
			</div>
		{/each}
	</div>
{:else if failure && recipes.length === 0}
	<EmptyState icon="cloud_off" title="Rezepte konnten nicht geladen werden" text={failure}>
		{#snippet action()}<Button variant="tonal" icon="refresh" onclick={load}>Erneut versuchen</Button>{/snippet}
	</EmptyState>
{:else if recipes.length === 0}
	<!-- SPEC.md section 9.1 empty state. -->
	<EmptyState icon="skillet" title="Noch keine Rezepte" text="Lege dein erstes Rezept an oder importiere es aus einem Foto.">
		{#snippet action()}<Button icon="add" href="/rezepte/neu">Erstes Rezept anlegen</Button>{/snippet}
	</EmptyState>
{:else}
	<!-- U1: one chip row instead of tag chips plus three selects. -->
	<ul class="-mx-4 mb-3 flex gap-2 overflow-x-auto px-4 pb-1 [scrollbar-width:none]" aria-label="Filter und Sortierung">
		<li class="shrink-0">
			<Chip
				label={count > 0 ? `Filter (${count})` : 'Filter'}
				icon="filter_list"
				selected={count > 0}
				onclick={() => (sheetOpen = true)}
			/>
		</li>
		<li class="shrink-0">
			<Chip label={sortLabel} icon="sort" onclick={() => (sheetOpen = true)} />
		</li>
		{#each filters.tags as tag (tag)}
			<li class="shrink-0"><Chip kind="input" label={tag} onremove={() => toggleTag(tag)} /></li>
		{/each}
		{#if filters.protein}
			<li class="shrink-0">
				<Chip kind="input" icon="egg_alt" label={filters.protein} onremove={() => setFilters({ ...filters, protein: '' })} />
			</li>
		{/if}
		{#if filters.carb}
			<li class="shrink-0">
				<Chip kind="input" icon="grain" label={filters.carb} onremove={() => setFilters({ ...filters, carb: '' })} />
			</li>
		{/if}
	</ul>

	{#if visible.length === 0}
		<EmptyState icon="search" title="Keine Treffer" text="Kein Rezept passt zur Suche oder zu den gewählten Filtern.">
			{#snippet action()}<Button variant="tonal" onclick={resetFilters}>Filter zurücksetzen</Button>{/snippet}
		</EmptyState>
	{:else}
		<p class="mb-2 type-caption text-text-2" aria-live="polite">
			{#if isFiltered(filters)}
				<span class="font-num">{visible.length}</span> von <span class="font-num">{recipes.length}</span> Rezepten
			{:else}
				<span class="font-num">{recipes.length}</span> Rezepte
			{/if}
		</p>
		<ul class="flex flex-col gap-3 sm:grid sm:grid-cols-2 sm:gap-4 lg:grid-cols-3">
			{#each visible as recipe (recipe.id)}
				<li><RecipeCard {recipe} /></li>
			{/each}
		</ul>
	{/if}
{/if}

<!-- U1: the filter sheet; every change applies at once (and lands in the URL). -->
<Sheet bind:open={sheetOpen} title="Filter und Sortierung">
	<div class="flex flex-col gap-5">
		<section class="flex flex-col gap-2">
			<h3 class="type-label-m text-text-2">Sortieren nach</h3>
			<Segmented
				label="Sortieren nach"
				bind:value={() => filters.sort, (sort: RecipeSort) => setFilters({ ...filters, sort })}
				options={SORTS}
			/>
		</section>
		{#if allTags.length > 0}
			<section class="flex flex-col gap-2">
				<h3 class="type-label-m text-text-2">Tags <span class="font-normal">(alle gewählten müssen passen)</span></h3>
				<ul class="flex flex-wrap gap-2">
					{#each allTags as tag (tag)}
						<li><Chip kind="filter" label={tag} selected={filters.tags.includes(tag)} onclick={() => toggleTag(tag)} /></li>
					{/each}
				</ul>
			</section>
		{/if}
		{#if proteinOptions.length > 0}
			<section class="flex flex-col gap-2">
				<h3 class="type-label-m text-text-2">Proteinquelle</h3>
				<ul class="flex flex-wrap gap-2">
					{#each proteinOptions as option (option)}
						<li>
							<Chip
								kind="filter"
								label={option}
								selected={filters.protein === option}
								onclick={() => setFilters({ ...filters, protein: filters.protein === option ? '' : option })}
							/>
						</li>
					{/each}
				</ul>
			</section>
		{/if}
		{#if carbOptions.length > 0}
			<section class="flex flex-col gap-2">
				<h3 class="type-label-m text-text-2">Kohlenhydrat-Basis</h3>
				<ul class="flex flex-wrap gap-2">
					{#each carbOptions as option (option)}
						<li>
							<Chip
								kind="filter"
								label={option}
								selected={filters.carb === option}
								onclick={() => setFilters({ ...filters, carb: filters.carb === option ? '' : option })}
							/>
						</li>
					{/each}
				</ul>
			</section>
		{/if}
	</div>
	{#snippet actions()}
		<Button variant="text" disabled={count === 0} onclick={() => setFilters({ ...filters, tags: [], protein: '', carb: '' })}
			>Zurücksetzen</Button
		>
		<Button onclick={() => (sheetOpen = false)}>
			<span class="font-num">{visible.length}</span>&nbsp;anzeigen
			<span class="sr-only">{visible.length === 1 ? 'Rezept' : 'Rezepte'}</span>
		</Button>
	{/snippet}
</Sheet>
