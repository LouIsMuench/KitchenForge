<script lang="ts">
	/**
	 * SPEC.md section 9.2 recipe detail: full-bleed hero, servings stepper that
	 * scales every amount and macro live within the 0.5-10x limit, macro panel,
	 * ingredient checklist (localStorage) and numbered steps with timer chips.
	 *
	 * Phase 11c: tokens only; auto chips with icons (D6); one-row servings
	 * stepper "6 Portionen · ×1,5" (D5); kcal large with P/K/F bars; whole
	 * ingredient rows as checkboxes (D3) with "2 Stück · 110 g" (D4); action
	 * bar "Einräumen" | "Kochmodus starten".
	 */

	import { onMount } from 'svelte';
	import { page } from '$app/state';
	import { goto } from '$app/navigation';
	import Button from '$lib/components/ui/Button.svelte';
	import Card from '$lib/components/ui/Card.svelte';
	import CheckRow from '$lib/components/ui/CheckRow.svelte';
	import ConfirmDialog from '$lib/components/ui/ConfirmDialog.svelte';
	import EmptyState from '$lib/components/ui/EmptyState.svelte';
	import Icon from '$lib/components/ui/Icon.svelte';
	import IconButton from '$lib/components/ui/IconButton.svelte';
	import Menu from '$lib/components/ui/Menu.svelte';
	import Skeleton from '$lib/components/ui/Skeleton.svelte';
	import Stepper from '$lib/components/ui/Stepper.svelte';
	import PageActions from '$lib/components/PageActions.svelte';
	import RecipeImage from '$lib/components/RecipeImage.svelte';
	import TimerChips from '$lib/components/TimerChips.svelte';
	import { canGoBack, goBack, replaceTo } from '$lib/stores/shell';
	import { ApiError, deleteRecipe, getRecipe, isOffline, onFreshData, startCookSession } from '$lib/api';
	import { MAX_SCALE, MIN_SCALE, scaleMacros } from '$lib/macros';
	import { stepTimerLabel } from '$lib/stores/timer';
	import { findDurations } from '$lib/time';
	import { pushToast } from '$lib/stores/ui';
	import type { RecipeDetail } from '$lib/types';

	const recipeId = $derived(Number(page.params.id));

	let recipe = $state<RecipeDetail | null>(null);
	let loading = $state(true);
	let error = $state<string | null>(null);

	/** Servings currently displayed; drives the scaling factor (SPEC.md 9.2). */
	let shownServings = $state(1);
	let confirmDelete = $state(false);
	let deleting = $state(false);
	/** True while the cook session is being created (SPEC.md section 9.2 CTA). */
	let startingCook = $state(false);
	/** Ingredient ids ticked off; visual only, persisted per recipe. */
	let checked = $state<number[]>([]);

	const STORAGE_PREFIX = 'kitchenforge.checked.';

	/** U4-style retry: reloads the data only, not the page. */
	async function load() {
		loading = recipe === null; // a refresh keeps the recipe on screen
		error = null;
		try {
			const loaded = await getRecipe(recipeId);
			// Servings the user already changed survive a refresh.
			if (!recipe || shownServings === recipe.servings) shownServings = loaded.servings;
			recipe = loaded;
			try {
				const stored = JSON.parse(localStorage.getItem(`${STORAGE_PREFIX}${recipeId}`) ?? '[]');
				checked = Array.isArray(stored) ? stored.filter((v): v is number => typeof v === 'number') : [];
			} catch {
				checked = [];
			}
		} catch (caught) {
			if (caught instanceof ApiError && caught.status === 404) recipe = null; // deleted elsewhere
			// request() owns the online flag (offlineCache), so only the text is set here.
			error = isOffline(caught)
				? 'Offline – dieses Rezept ist nicht im Cache.'
				: caught instanceof ApiError
					? caught.message
					: 'Rezept konnte nicht geladen werden.';
		} finally {
			loading = false;
		}
	}

	onMount(() => {
		void load();
		return onFreshData(() => {
			if (!deleting) void load();
		});
	});

	/** SPEC.md section 4: the factor stays within 0.5x-10x. */
	const minServings = $derived(recipe ? Math.max(1, Math.ceil(recipe.servings * MIN_SCALE)) : 1);
	const maxServings = $derived(recipe ? Math.max(1, Math.floor(recipe.servings * MAX_SCALE)) : 1);
	const factor = $derived(recipe && recipe.servings > 0 ? shownServings / recipe.servings : 1);

	const scaledMacros = $derived(
		recipe ? scaleMacros(recipe.macros.per_serving, factor) : { kcal: 0, protein: 0, carbs: 0, fat: 0 }
	);
	const scaledTotal = $derived(recipe ? scaleMacros(recipe.macros.total, factor) : { kcal: 0, protein: 0, carbs: 0, fat: 0 });

	/** Share of the energy per macro (4/4/9 kcal per g), for the bars. */
	const bars = $derived.by(() => {
		const m = scaledMacros;
		const energy = m.protein * 4 + m.carbs * 4 + m.fat * 9;
		const pct = (kcal: number) => (energy > 0 ? Math.round((kcal / energy) * 100) : 0);
		return [
			{ label: 'Protein', value: m.protein, pct: pct(m.protein * 4), color: 'bg-protein' },
			{ label: 'Kohlenhydrate', value: m.carbs, pct: pct(m.carbs * 4), color: 'bg-carbs' },
			{ label: 'Fett', value: m.fat, pct: pct(m.fat * 9), color: 'bg-fat' }
		];
	});

	function setChecked(id: number, on: boolean) {
		checked = on ? [...new Set([...checked, id])] : checked.filter((value) => value !== id);
		localStorage.setItem(`${STORAGE_PREFIX}${recipeId}`, JSON.stringify(checked));
	}

	/** SPEC.md section 4: amounts are shown in 1 g steps; piece weight optional. */
	function scaledAmount(amountG: number): number {
		return Math.round(amountG * factor);
	}

	/** D4: "2 Stück · 110 g", or just "110 g" without a piece weight. */
	function amountText(amountG: number, pieceWeight: number | null, optional: boolean): string {
		const grams = `${scaledAmount(amountG).toLocaleString('de-DE')} g`;
		const pieces = pieceWeight ? Math.round((scaledAmount(amountG) / pieceWeight) * 10) / 10 : null;
		const amount = pieces ? `${pieces.toLocaleString('de-DE')} Stück · ${grams}` : grams;
		return optional ? `${amount} · optional` : amount;
	}

	function fmt1(value: number): string {
		return value.toLocaleString('de-DE', { minimumFractionDigits: 1, maximumFractionDigits: 1 });
	}

	async function confirmRemoval() {
		deleting = true;
		try {
			await deleteRecipe(recipeId);
			pushToast('Rezept gelöscht.', 'success');
			await replaceTo('/');
		} catch (caught) {
			pushToast(caught instanceof ApiError ? caught.message : 'Löschen fehlgeschlagen.', 'error');
			confirmDelete = false;
		} finally {
			deleting = false;
		}
	}

	/**
	 * SPEC.md section 9.2: start cooking with the portions currently shown.
	 *
	 * CHANGES.md C5: the stepper factor travels along, so "8 instead of 4 portions"
	 * starts the cook mode with doubled amounts while the recipe stays untouched.
	 */
	async function startCooking() {
		startingCook = true;
		try {
			const session = await startCookSession(recipeId, factor);
			await goto(`/kochen/${session.id}`);
		} catch (caught) {
			pushToast(caught instanceof ApiError ? caught.message : 'Kochmodus konnte nicht gestartet werden.', 'error');
		} finally {
			startingCook = false;
		}
	}
</script>

<svelte:head>
	<title>{recipe ? `${recipe.title} · KitchenForge` : 'Rezept · KitchenForge'}</title>
</svelte:head>

{#if loading}
	<div class="-mx-4 -mt-4 mb-4 md:mx-0 md:mt-0" aria-busy="true">
		<Skeleton class="aspect-[16/9] w-full rounded-none md:rounded-card" />
	</div>
	<div class="flex flex-col gap-4">
		<Skeleton class="h-8 w-2/3" />
		<Skeleton class="h-16 w-full rounded-card" />
		<Skeleton class="h-40 w-full rounded-card" />
	</div>
{:else if !recipe}
	<div class="-mx-4 -mt-4 mb-2 flex min-h-16 items-center px-2">
		<IconButton icon="arrow_back" label="Zurück" href="/" onclick={(event) => {
			if (!canGoBack()) return;
			event.preventDefault();
			goBack('/');
		}} />
	</div>
	<EmptyState icon="error" title="Rezept nicht verfügbar" text={error ?? 'Rezept nicht gefunden.'}>
		{#snippet action()}
			<div class="flex flex-wrap justify-center gap-2">
				{#if error}<Button variant="tonal" icon="refresh" onclick={load}>Erneut versuchen</Button>{/if}
				<Button variant="text" href="/">Zur Übersicht</Button>
			</div>
		{/snippet}
	</EmptyState>
{:else}
	<!-- Full-bleed hero with the overlay actions (SPEC.md section 9.2). -->
	<div class="relative -mx-4 -mt-4 mb-4 md:mx-0 md:mt-0 md:overflow-hidden md:rounded-card">
		<RecipeImage title={recipe.title} imageUrl={recipe.image_url} aspect="hero" />
		<div class="absolute inset-x-0 top-0 flex items-start justify-between p-2">
			<!-- D1: back through the history when the app got here, else "/". -->
			<IconButton
				icon="arrow_back"
				label="Zurück"
				variant="scrim"
				href="/"
				onclick={(event) => {
					if (!canGoBack()) return;
					event.preventDefault();
					goBack('/');
				}}
			/>
			<div class="flex items-center gap-2">
				<IconButton icon="edit" label="Rezept bearbeiten" variant="scrim" href="/rezepte/{recipe.id}/bearbeiten" />
				<!-- D2: the Menu primitive (Esc, light dismiss, focus, back button). -->
				<Menu
					variant="scrim"
					items={[{ label: 'Rezept löschen', icon: 'delete', danger: true, onclick: () => (confirmDelete = true) }]}
				/>
			</div>
		</div>
	</div>

	<div class="flex flex-col gap-4">
		<header class="flex flex-col gap-2">
			<h1 class="type-title-l text-text">{recipe.title}</h1>
			{#if recipe.description}<p class="type-body-l text-text-2">{recipe.description}</p>{/if}
			<!-- D6: auto badges as chips with an icon and a label, tags after them. -->
			{#if recipe.tags.length > 0 || recipe.auto_protein_source || recipe.auto_carb_base}
				<ul class="flex flex-wrap gap-2" aria-label="Merkmale und Tags">
					{#if recipe.auto_protein_source}
						<li class="inline-flex items-center gap-1.5 rounded-lg bg-surface-2 px-2.5 py-1.5 type-label-m text-text">
							<Icon name="egg_alt" size={18} class="text-text-2" />Protein: {recipe.auto_protein_source}
						</li>
					{/if}
					{#if recipe.auto_carb_base}
						<li class="inline-flex items-center gap-1.5 rounded-lg bg-surface-2 px-2.5 py-1.5 type-label-m text-text">
							<Icon name="grain" size={18} class="text-text-2" />Basis: {recipe.auto_carb_base}
						</li>
					{/if}
					{#each recipe.tags as tag (tag.id)}
						<li class="rounded-lg border border-border px-2.5 py-1.5 type-label-m text-text-2">{tag.name}</li>
					{/each}
				</ul>
			{/if}
		</header>

		<!-- D5: one row "− 6 Portionen + / ×1,5 · Rezept für 4" (fits 360 px at 130 %). -->
		<Card class="px-2 py-2">
			<Stepper label="Portionen" bind:value={shownServings} min={minServings} max={maxServings} full>
				{#snippet display()}
					<span class="flex flex-col items-center px-1">
						<span class="type-title-s text-text">
							<span class="font-num">{shownServings}</span>
							{shownServings === 1 ? 'Portion' : 'Portionen'}
						</span>
						<span class="type-caption text-text-2">
							{#if factor === 1}
								wie im Rezept
							{:else}
								<span class="font-num">×{factor.toLocaleString('de-DE', { maximumFractionDigits: 2 })}</span> · Rezept für
								<span class="font-num">{recipe!.servings}</span>
							{/if}
						</span>
					</span>
				{/snippet}
			</Stepper>
		</Card>

		<!-- Macro panel: big kcal, P/K/F bars (share of energy), totals (SPEC.md 9.2). -->
		<Card>
			<p class="flex flex-wrap items-baseline gap-x-2">
				<span class="font-num type-display text-text">{scaledMacros.kcal.toLocaleString('de-DE')}</span>
				<span class="type-body-m text-text-2">kcal pro Portion</span>
			</p>
			<dl class="mt-4 flex flex-col gap-3">
				{#each bars as bar (bar.label)}
					<div class="grid grid-cols-[minmax(0,7.5rem)_minmax(2rem,1fr)_auto] items-center gap-3">
						<dt class="flex items-center gap-1.5 type-label-m text-text-2">
							<span class="size-2 shrink-0 rounded-full {bar.color}" aria-hidden="true"></span>{bar.label}
						</dt>
						<dd class="h-2 overflow-hidden rounded-full bg-surface-2" aria-hidden="true">
							<div class="h-full rounded-full {bar.color}" style:width="{bar.pct}%"></div>
						</dd>
						<dd class="text-right font-num type-label-m whitespace-nowrap text-text">{fmt1(bar.value)} g</dd>
					</div>
				{/each}
			</dl>
			<p class="mt-3 type-caption text-text-2">
				gesamt: <span class="font-num">{scaledTotal.kcal.toLocaleString('de-DE')}</span> kcal · P
				<span class="font-num">{fmt1(scaledTotal.protein)}</span> g · K <span class="font-num">{fmt1(scaledTotal.carbs)}</span> g ·
				F <span class="font-num">{fmt1(scaledTotal.fat)}</span> g
			</p>
		</Card>

		<!-- Ingredient checklist (D3): the whole row ticks off, ticked = struck through. -->
		<section aria-labelledby="ingredients-title">
			<h2 id="ingredients-title" class="mb-2 type-title-s text-text">Zutaten</h2>
			<Card class="px-2 py-1">
				<ul class="divide-y divide-border">
					{#each recipe.ingredients as line (line.id)}
						<li>
							<CheckRow
								bind:checked={() => checked.includes(line.id), (on) => setChecked(line.id, on)}
								label={line.ingredient.name}
								supporting={amountText(line.amount_g, line.ingredient.piece_weight_g, line.is_optional)}
							>
								{#snippet trailing()}
									<span class="shrink-0 pl-2 text-right type-caption whitespace-nowrap text-text-2">
										<span class="font-num">{scaleMacros(line.contribution, factor).kcal.toLocaleString('de-DE')}</span> kcal
									</span>
								{/snippet}
							</CheckRow>
						</li>
					{/each}
				</ul>
			</Card>
		</section>

		<!-- Steps (SPEC.md 9.2) with timer chips that start a timer "Schritt n". -->
		{#if recipe.steps.length > 0}
			<section aria-labelledby="steps-title">
				<h2 id="steps-title" class="mb-2 type-title-s text-text">Zubereitung</h2>
				<ol class="flex flex-col gap-2">
					{#each recipe.steps as step (step.id)}
						<li class="rounded-card border border-transparent bg-surface p-4 shadow-1 dark:border-border">
							<div class="flex gap-3">
								<span
									class="grid size-8 shrink-0 place-items-center rounded-full bg-primary-soft font-num type-label-m text-on-primary-soft"
									aria-hidden="true">{step.position + 1}</span
								>
								<p class="min-w-0 flex-1 pt-1 type-body-l text-text">
									<span class="sr-only">Schritt {step.position + 1}: </span>{step.text}
								</p>
							</div>
							{#if step.duration_seconds || findDurations(step.text).length > 0}
								<TimerChips text={step.text} label={stepTimerLabel(step.position + 1)} fallbackSeconds={step.duration_seconds} />
							{/if}
						</li>
					{/each}
				</ol>
			</section>
		{/if}
	</div>

	<!-- Action bar in the BottomStack: "Einräumen" (tonal) | "Kochmodus starten"
	     (primary). Where both labels do not fit (360 px at 130 %), the secondary
	     keeps its icon and accessible name and drops the visible text; the
	     container query is in rem, so it follows the text size (both labels
	     need 319 px at 100 %, measured).
	     TODO(ANNahme): an icon-only "Einräumen" there, instead of wrapping. -->
	<PageActions>
		<div class="@container flex w-full">
			<div class="flex w-full gap-2">
				<Button
					variant="tonal"
					icon="takeout_dining"
					class="shrink-0 whitespace-nowrap px-4! @max-[20.25rem]:px-3!"
					href="/mealprep?recipe={recipe.id}"
					aria-label="Mealprep einräumen"
				>
					<span class="@max-[20.25rem]:sr-only">Einräumen</span>
				</Button>
				<Button write class="min-w-0 flex-1 whitespace-nowrap px-4!" loading={startingCook} onclick={startCooking}>Kochmodus starten</Button>
			</div>
		</div>
	</PageActions>
{/if}

<ConfirmDialog
	open={confirmDelete}
	title="Rezept löschen?"
	message="Das Rezept wird mit allen Zutaten, Schritten und Tags entfernt. Das kann nicht rückgängig gemacht werden."
	confirmLabel="Löschen"
	busy={deleting}
	onconfirm={confirmRemoval}
	oncancel={() => (confirmDelete = false)}
/>
