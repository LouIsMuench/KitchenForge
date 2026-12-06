<script lang="ts">
	/**
	 * SPEC.md section 9.1 recipe overview: live search, tag chips, protein source
	 * and carb base dropdowns, sort selector and the card grid.
	 *
	 * Filtering runs on the client over the full list returned by the API: a
	 * single household holds few recipes and this keeps the search field and the
	 * chips instant, which is what section 9.1 asks for.
	 */

	import { onMount } from 'svelte';
	import { ChefHat, Plus, Search, SlidersHorizontal, X } from 'lucide-svelte';
	import RecipeCard from '$lib/components/RecipeCard.svelte';
	import { ApiError, getRecipe, isOffline, listRecipes } from '$lib/api';
	import { isNativeApp } from '$lib/server';
	import { online, pushToast } from '$lib/stores/ui';
	import type { RecipeSort, RecipeSummary } from '$lib/types';

	let recipes = $state<RecipeSummary[]>([]);
	let loading = $state(true);
	let failed = $state(false);

	let query = $state('');
	let selectedTags = $state<string[]>([]);
	let proteinFilter = $state('');
	let carbFilter = $state('');
	let sort = $state<RecipeSort>('newest');

	const sortLabels: { value: RecipeSort; label: string }[] = [
		{ value: 'newest', label: 'Neueste' },
		{ value: 'name', label: 'Name' },
		{ value: 'kcal', label: 'kcal/Portion' }
	];

	// The APK caches only what it has read (offlineCache.ts), so fetch every
	// recipe once while the Pi is reachable: each stays readable offline.
	// shortcut: one request per recipe on every overview load; send a
	// last-modified marker if that ever weighs on the Pi.
	async function warmRecipeCache(list: RecipeSummary[]) {
		for (const recipe of list) {
			try {
				await getRecipe(recipe.id);
				if (!$online) return; // answered from the cache: the Pi is gone
			} catch {
				return; // offline again or gone: the next visit retries
			}
		}
	}

	onMount(async () => {
		try {
			recipes = await listRecipes();
			if (isNativeApp() && $online) void warmRecipeCache(recipes);
		} catch (error) {
			failed = true;
			if (isOffline(error)) {
				$online = false;
			} else if (error instanceof ApiError) {
				pushToast(error.message, 'error');
			}
		} finally {
			loading = false;
		}
	});

	/** All tags that occur on at least one recipe, alphabetically. */
	const allTags = $derived(
		[...new Map(recipes.flatMap((r) => r.tags).map((tag) => [tag.name, tag])).values()].sort(
			(a, b) => a.name.localeCompare(b.name, 'de')
		)
	);

	const proteinOptions = $derived(
		[...new Set(recipes.map((r) => r.auto_protein_source).filter((v): v is string => !!v))].sort(
			(a, b) => a.localeCompare(b, 'de')
		)
	);

	const carbOptions = $derived(
		[...new Set(recipes.map((r) => r.auto_carb_base).filter((v): v is string => !!v))].sort(
			(a, b) => a.localeCompare(b, 'de')
		)
	);

	const visible = $derived.by(() => {
		const needle = query.trim().toLowerCase();
		let result = recipes.filter((recipe) => {
			if (needle) {
				const haystack = [
					recipe.title,
					recipe.description ?? '',
					...recipe.tags.map((t) => t.name)
				]
					.join(' ')
					.toLowerCase();
				if (!haystack.includes(needle)) return false;
			}
			if (selectedTags.length > 0) {
				const names = recipe.tags.map((t) => t.name);
				if (!selectedTags.every((tag) => names.includes(tag))) return false;
			}
			if (proteinFilter && recipe.auto_protein_source !== proteinFilter) return false;
			if (carbFilter && recipe.auto_carb_base !== carbFilter) return false;
			return true;
		});

		result = [...result];
		if (sort === 'name') {
			result.sort((a, b) => a.title.localeCompare(b.title, 'de'));
		} else if (sort === 'kcal') {
			result.sort((a, b) => a.macros.per_serving.kcal - b.macros.per_serving.kcal);
		} else {
			result.sort((a, b) => Date.parse(b.created_at) - Date.parse(a.created_at));
		}
		return result;
	});

	const filtering = $derived(
		query.trim() !== '' ||
			selectedTags.length > 0 ||
			proteinFilter !== '' ||
			carbFilter !== '' ||
			sort !== 'newest'
	);

	function toggleTag(name: string) {
		selectedTags = selectedTags.includes(name)
			? selectedTags.filter((tag) => tag !== name)
			: [...selectedTags, name];
	}

	function resetFilters() {
		query = '';
		selectedTags = [];
		proteinFilter = '';
		carbFilter = '';
		sort = 'newest';
	}
</script>

<svelte:head>
	<title>Rezepte · KitchenForge</title>
	<meta name="description" content="Alle Rezepte mit Nährwerten pro Portion." />
</svelte:head>

<header class="mb-4">
	<h1 class="mb-3 text-2xl font-semibold tracking-tight">KitchenForge</h1>
	<div class="relative">
		<Search
			size={18}
			class="pointer-events-none absolute top-1/2 left-3 -translate-y-1/2 text-zinc-400"
			aria-hidden="true"
		/>
		<input
			type="search"
			bind:value={query}
			placeholder="Rezepte und Tags durchsuchen"
			aria-label="Rezepte durchsuchen"
			class="min-h-[44px] w-full rounded-xl border border-zinc-300 bg-white py-2.5 pr-10 pl-10 text-base dark:border-zinc-700 dark:bg-zinc-900"
		/>
		{#if query}
			<button
				type="button"
				class="absolute top-1/2 right-1 flex size-11 -translate-y-1/2 items-center justify-center rounded-lg text-zinc-500 hover:bg-zinc-100 dark:hover:bg-zinc-800"
				aria-label="Suche leeren"
				onclick={() => (query = '')}
			>
				<X size={16} aria-hidden="true" />
			</button>
		{/if}
	</div>
</header>

{#if loading}
	<!-- SPEC.md section 9.0: skeleton placeholders while loading. -->
	<div class="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
		{#each { length: 6 } as _, index (index)}
			<div
				class="animate-pulse overflow-hidden rounded-2xl border border-zinc-200 dark:border-zinc-800"
			>
				<div class="aspect-video bg-zinc-200 dark:bg-zinc-800"></div>
				<div class="space-y-2 p-3">
					<div class="h-4 w-3/4 rounded bg-zinc-200 dark:bg-zinc-800"></div>
					<div class="h-6 w-1/3 rounded bg-zinc-200 dark:bg-zinc-800"></div>
				</div>
			</div>
		{/each}
	</div>
{:else if failed && recipes.length === 0}
	<div
		class="rounded-xl border border-dashed border-zinc-300 px-6 py-12 text-center dark:border-zinc-700"
	>
		<p class="mb-1 font-medium">Rezepte konnten nicht geladen werden</p>
		<p class="mb-4 text-sm text-zinc-500 dark:text-zinc-400">
			Prüfe die Verbindung und lade die Seite neu.
		</p>
		<button
			type="button"
			class="rounded-lg bg-amber-600 px-4 py-2.5 font-medium text-white"
			onclick={() => location.reload()}
		>
			Neu laden
		</button>
	</div>
{:else if recipes.length === 0}
	<!-- SPEC.md section 9.1 empty state. -->
	<div
		class="flex flex-col items-center justify-center gap-4 rounded-xl border border-dashed border-zinc-300 px-6 py-16 text-center dark:border-zinc-700"
	>
		<ChefHat class="text-zinc-400" size={40} aria-hidden="true" />
		<p class="text-lg font-medium">Noch keine Rezepte</p>
		<a
			href="/rezepte/neu"
			class="flex min-h-[44px] items-center gap-2 rounded-lg bg-amber-600 px-4 py-2.5 font-medium text-white"
		>
			<Plus size={18} aria-hidden="true" />
			Erstes Rezept anlegen
		</a>
	</div>
{:else}
	<div class="mb-4 space-y-3">
		<!-- Tag chips, horizontally scrollable, multi-select (SPEC.md 9.1). -->
		{#if allTags.length > 0}
			<ul
				class="-mx-4 flex gap-2 overflow-x-auto px-4 pb-1 [scrollbar-width:none]"
				aria-label="Nach Tag filtern"
			>
				{#each allTags as tag (tag.name)}
					<li>
						<button
							type="button"
							aria-pressed={selectedTags.includes(tag.name)}
							class="min-h-[44px] rounded-full border px-3 py-2 text-sm font-medium whitespace-nowrap {selectedTags.includes(
								tag.name
							)
								? 'border-amber-600 bg-amber-600 text-white'
								: 'border-zinc-300 bg-white text-zinc-700 dark:border-zinc-700 dark:bg-zinc-900 dark:text-zinc-200'}"
							onclick={() => toggleTag(tag.name)}
						>
							{tag.name}
						</button>
					</li>
				{/each}
			</ul>
		{/if}

		<!-- Protein source / carb base dropdowns and the sort selector. Two columns
		     so no label is cut off at phone width; sort takes the full row unless
		     the reset button shares it. -->
		<div class="grid grid-cols-2 gap-2">
			{#if proteinOptions.length > 0}
				<label class="text-xs font-medium text-zinc-500 dark:text-zinc-400">
					<span class="sr-only">Proteinquelle</span>
					<select
						bind:value={proteinFilter}
						class="min-h-[44px] w-full truncate rounded-lg border border-zinc-300 bg-white px-3 py-2 text-sm text-zinc-900 dark:border-zinc-700 dark:bg-zinc-900 dark:text-zinc-100"
					>
						<option value="">Protein: alle</option>
						{#each proteinOptions as option (option)}
							<option value={option}>{option}</option>
						{/each}
					</select>
				</label>
			{/if}
			{#if carbOptions.length > 0}
				<label class="text-xs font-medium text-zinc-500 dark:text-zinc-400">
					<span class="sr-only">Carb-Basis</span>
					<select
						bind:value={carbFilter}
						class="min-h-[44px] w-full truncate rounded-lg border border-zinc-300 bg-white px-3 py-2 text-sm text-zinc-900 dark:border-zinc-700 dark:bg-zinc-900 dark:text-zinc-100"
					>
						<option value="">Carb-Basis: alle</option>
						{#each carbOptions as option (option)}
							<option value={option}>{option}</option>
						{/each}
					</select>
				</label>
			{/if}
			<label
				class="text-xs font-medium text-zinc-500 dark:text-zinc-400 {filtering
					? ''
					: 'col-span-2'}"
			>
				<span class="sr-only">Sortierung</span>
				<select
					bind:value={sort}
					class="min-h-[44px] w-full truncate rounded-lg border border-zinc-300 bg-white px-3 py-2 text-sm text-zinc-900 dark:border-zinc-700 dark:bg-zinc-900 dark:text-zinc-100"
				>
					{#each sortLabels as option (option.value)}
						<option value={option.value}>Sortieren: {option.label}</option>
					{/each}
				</select>
			</label>
			{#if filtering}
				<button
					type="button"
					class="flex min-h-[44px] items-center justify-center gap-1.5 rounded-lg border border-zinc-300 px-3 py-2 text-sm font-medium text-zinc-600 hover:bg-zinc-100 dark:border-zinc-700 dark:text-zinc-300 dark:hover:bg-zinc-800"
					onclick={resetFilters}
				>
					<SlidersHorizontal size={16} aria-hidden="true" />
					Zurücksetzen
				</button>
			{/if}
		</div>
	</div>

	{#if visible.length === 0}
		<div
			class="rounded-xl border border-dashed border-zinc-300 px-6 py-12 text-center dark:border-zinc-700"
		>
			<p class="mb-1 font-medium">Keine Treffer</p>
			<p class="mb-4 text-sm text-zinc-500 dark:text-zinc-400">
				Kein Rezept passt zu den gewählten Filtern.
			</p>
			<button
				type="button"
				class="rounded-lg border border-zinc-300 px-4 py-2.5 font-medium hover:bg-zinc-100 dark:border-zinc-700 dark:hover:bg-zinc-800"
				onclick={resetFilters}
			>
				Filter zurücksetzen
			</button>
		</div>
	{:else}
		<p class="mb-2 text-xs text-zinc-500 dark:text-zinc-400">
			{visible.length} von {recipes.length} Rezepten
		</p>
		<div class="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
			{#each visible as recipe (recipe.id)}
				<RecipeCard {recipe} />
			{/each}
		</div>
	{/if}
{/if}
