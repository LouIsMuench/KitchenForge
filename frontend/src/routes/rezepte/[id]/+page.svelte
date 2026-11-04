<script lang="ts">
	/**
	 * SPEC.md section 9.2 recipe detail: full-bleed hero, servings stepper that
	 * scales every amount and macro live within the 0.5-10x limit, macro panel,
	 * ingredient list with visual checkboxes (localStorage) and numbered steps.
	 */

	import { onMount } from 'svelte';
	import { page } from '$app/state';
	import { goto } from '$app/navigation';
	import { ArrowLeft, Minus, MoreVertical, Pencil, Plus, Users } from 'lucide-svelte';
	import ConfirmDialog from '$lib/components/ConfirmDialog.svelte';
	import MacroChips from '$lib/components/MacroChips.svelte';
	import RecipeImage from '$lib/components/RecipeImage.svelte';
	import TimerChips from '$lib/components/TimerChips.svelte';
	import { ApiError, deleteRecipe, getRecipe, isOffline, startCookSession } from '$lib/api';
	import { MAX_SCALE, MIN_SCALE, scaleMacros } from '$lib/macros';
	import { stepTimerLabel } from '$lib/stores/timer';
	import { findDurations } from '$lib/time';
	import { online, pushToast } from '$lib/stores/ui';
	import type { RecipeDetail } from '$lib/types';

const recipeId = $derived(Number(page.params.id));

let recipe = $state<RecipeDetail | null>(null);
let loading = $state(true);
let error = $state<string | null>(null);

/** Servings currently displayed; drives the scaling factor (SPEC.md 9.2). */
let shownServings = $state(1);
let menuOpen = $state(false);
let confirmDelete = $state(false);
let deleting = $state(false);
/** True while the cook session is being created (SPEC.md section 9.2 CTA). */
let startingCook = $state(false);
/** Ingredient ids ticked off; visual only, persisted per recipe. */
let checked = $state<number[]>([]);

const STORAGE_PREFIX = 'kitchenforge.checked.';

/** First serving change that loads the value; also restores the checkboxes. */
onMount(async () => {
	try {
		const loaded = await getRecipe(recipeId);
		recipe = loaded;
		shownServings = loaded.servings;
		$online = true;
		const stored = localStorage.getItem(`${STORAGE_PREFIX}${recipeId}`);
		if (stored) {
			try {
				checked = JSON.parse(stored) as number[];
			} catch {
				checked = [];
			}
		}
	} catch (caught) {
		if (isOffline(caught)) {
			$online = false;
			error = 'Offline – dieses Rezept ist nicht im Cache.';
		} else if (caught instanceof ApiError) {
			error = caught.message;
		}
	} finally {
		loading = false;
	}
});

/** SPEC.md section 4: the factor stays within 0.5x-10x. */
const minServings = $derived(recipe ? Math.max(1, Math.ceil(recipe.servings * MIN_SCALE)) : 1);
const maxServings = $derived(recipe ? Math.max(1, Math.floor(recipe.servings * MAX_SCALE)) : 1);
const factor = $derived(recipe && recipe.servings > 0 ? shownServings / recipe.servings : 1);

const scaledMacros = $derived(
	recipe ? scaleMacros(recipe.macros.per_serving, factor) : { kcal: 0, protein: 0, carbs: 0, fat: 0 }
);
const scaledTotal = $derived(
	recipe ? scaleMacros(recipe.macros.total, factor) : { kcal: 0, protein: 0, carbs: 0, fat: 0 }
);

function stepServings(delta: number) {
	shownServings = Math.min(maxServings, Math.max(minServings, shownServings + delta));
}

function toggleChecked(id: number) {
	checked = checked.includes(id) ? checked.filter((value) => value !== id) : [...checked, id];
	if (recipe) {
		localStorage.setItem(`${STORAGE_PREFIX}${recipe.id}`, JSON.stringify(checked));
	}
}

/** SPEC.md section 4: amounts are shown in 1 g steps; piece weight optional. */
function scaledAmount(amountG: number): number {
	return Math.round(amountG * factor);
}

function pieces(amountG: number, pieceWeight: number): number {
	return Math.round((scaledAmount(amountG) / pieceWeight) * 10) / 10;
}

function formatMacro(value: number): string {
	return value.toLocaleString('de-DE', { minimumFractionDigits: 1, maximumFractionDigits: 1 });
}

async function confirmRemoval() {
	deleting = true;
	try {
		await deleteRecipe(recipeId);
		pushToast('Rezept gelöscht.', 'success');
		await goto('/');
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
		pushToast(
			caught instanceof ApiError ? caught.message : 'Kochmodus konnte nicht gestartet werden.',
			'error'
		);
	} finally {
		startingCook = false;
	}
}
</script>

<svelte:head>
	<title>{recipe ? `${recipe.title} · KitchenForge` : 'Rezept · KitchenForge'}</title>
</svelte:head>

{#if loading}
	<div class="animate-pulse space-y-4">
		<div class="aspect-video w-full rounded-2xl bg-zinc-200 dark:bg-zinc-800"></div>
		<div class="h-6 w-2/3 rounded bg-zinc-200 dark:bg-zinc-800"></div>
		<div class="h-24 rounded-2xl bg-zinc-200 dark:bg-zinc-800"></div>
	</div>
{:else if !recipe}
	<div class="rounded-xl border border-dashed border-zinc-300 px-6 py-12 text-center dark:border-zinc-700">
		<p class="mb-4 font-medium">{error ?? 'Rezept nicht gefunden.'}</p>
		<a
			href="/"
			class="inline-flex min-h-[44px] items-center rounded-lg bg-amber-600 px-4 py-2.5 font-medium text-white"
		>
			Zur Übersicht
		</a>
	</div>
{:else}
	<!-- Full-bleed hero with the overlay actions (SPEC.md section 9.2). -->
	<div class="relative -mx-4 -mt-4 mb-4 md:mx-0 md:mt-0 md:overflow-hidden md:rounded-2xl">
		<RecipeImage title={recipe.title} imageUrl={recipe.image_url} aspect="hero" />
		<div class="absolute inset-x-0 top-0 flex items-start justify-between p-3">
			<a
				href="/"
				class="flex size-11 items-center justify-center rounded-full bg-black/45 text-white backdrop-blur hover:bg-black/60"
				aria-label="Zurück zur Übersicht"
			>
				<ArrowLeft size={20} aria-hidden="true" />
			</a>
			<div class="flex items-center gap-2">
				<a
					href="/rezepte/{recipe.id}/bearbeiten"
					class="flex size-11 items-center justify-center rounded-full bg-black/45 text-white backdrop-blur hover:bg-black/60"
					aria-label="Rezept bearbeiten"
				>
					<Pencil size={18} aria-hidden="true" />
				</a>
				<div class="relative">
					<button
						type="button"
						class="flex size-11 items-center justify-center rounded-full bg-black/45 text-white backdrop-blur hover:bg-black/60"
						aria-label="Weitere Aktionen"
						aria-haspopup="menu"
						aria-expanded={menuOpen}
						onclick={() => (menuOpen = !menuOpen)}
					>
						<MoreVertical size={18} aria-hidden="true" />
					</button>
					{#if menuOpen}
						<div
							class="absolute right-0 z-30 mt-1 w-44 overflow-hidden rounded-xl border border-zinc-200 bg-white shadow-lg dark:border-zinc-700 dark:bg-zinc-900"
							role="menu"
						>
							<button
								type="button"
								class="flex w-full items-center gap-2 px-4 py-3 text-left text-sm font-medium text-red-600 hover:bg-red-50 dark:hover:bg-red-950/40"
								role="menuitem"
								onclick={() => {
									menuOpen = false;
									confirmDelete = true;
								}}
							>
								Rezept löschen
							</button>
						</div>
					{/if}
				</div>
			</div>
		</div>
	</div>

	<h1 class="mb-2 text-2xl font-semibold tracking-tight">{recipe.title}</h1>

	{#if recipe.description}
		<p class="mb-3 text-sm text-zinc-600 dark:text-zinc-300">{recipe.description}</p>
	{/if}

	<!-- Tag badges and the automatic taxonomy badges (SPEC.md 9.2). -->
	{#if recipe.tags.length > 0 || recipe.auto_protein_source || recipe.auto_carb_base}
		<ul class="mb-4 flex flex-wrap gap-1.5">
			{#if recipe.auto_protein_source}
				<li class="rounded-full bg-sky-500/15 px-2.5 py-1 text-xs font-medium text-sky-700 dark:text-sky-300">
					🥩 {recipe.auto_protein_source}
				</li>
			{/if}
			{#if recipe.auto_carb_base}
				<li class="rounded-full bg-amber-500/15 px-2.5 py-1 text-xs font-medium text-amber-700 dark:text-amber-300">
					🍚 {recipe.auto_carb_base}
				</li>
			{/if}
			{#each recipe.tags as tag (tag.id)}
				<li class="rounded-full bg-zinc-100 px-2.5 py-1 text-xs font-medium text-zinc-600 dark:bg-zinc-800 dark:text-zinc-300">
					{tag.name}
				</li>
			{/each}
		</ul>
	{/if}

	<!-- Servings stepper: scales every amount and macro live (SPEC.md 9.2). -->
	<div class="mb-4 flex items-center justify-between rounded-2xl border border-zinc-200 bg-white p-3 dark:border-zinc-800 dark:bg-zinc-900">
		<div class="flex items-center gap-2">
			<button
				type="button"
				class="flex size-11 items-center justify-center rounded-lg border border-zinc-300 disabled:opacity-40 dark:border-zinc-700"
				aria-label="Eine Portion weniger"
				disabled={shownServings <= minServings}
				onclick={() => stepServings(-1)}
			>
				<Minus size={18} aria-hidden="true" />
			</button>
			<p class="min-w-28 text-center" aria-live="polite">
				<span class="text-xl font-semibold">{shownServings}</span>
				<span class="text-sm text-zinc-500 dark:text-zinc-400">
					{shownServings === 1 ? 'Portion' : 'Portionen'}
				</span>
			</p>
			<button
				type="button"
				class="flex size-11 items-center justify-center rounded-lg border border-zinc-300 disabled:opacity-40 dark:border-zinc-700"
				aria-label="Eine Portion mehr"
				disabled={shownServings >= maxServings}
				onclick={() => stepServings(1)}
			>
				<Plus size={18} aria-hidden="true" />
			</button>
		</div>
		<div class="text-right text-xs text-zinc-500 dark:text-zinc-400">
			<p class="flex items-center justify-end gap-1">
				<Users size={14} aria-hidden="true" />
				Rezept für {recipe.servings}
			</p>
			<p>Faktor {factor.toLocaleString('de-DE', { maximumFractionDigits: 2 })}×</p>
		</div>
	</div>

	<!-- Macro panel: big kcal, P/C/F chips, totals underneath (SPEC.md 9.2). -->
	<section class="mb-4 rounded-2xl border border-zinc-200 bg-white p-4 dark:border-zinc-800 dark:bg-zinc-900">
		<p class="flex items-baseline gap-2">
			<span class="text-3xl font-bold text-amber-700 dark:text-amber-400">{scaledMacros.kcal}</span>
			<span class="text-sm text-zinc-500 dark:text-zinc-400">kcal pro Portion</span>
		</p>
		<div class="mt-3">
			<MacroChips macros={scaledMacros} />
		</div>
		<p class="mt-2 text-xs text-zinc-500 dark:text-zinc-400">
			gesamt: {scaledTotal.kcal} kcal · P {formatMacro(scaledTotal.protein)} g · K {formatMacro(
				scaledTotal.carbs
			)} g · F {formatMacro(scaledTotal.fat)} g
		</p>
	</section>

	<!-- Ingredient list (SPEC.md 9.2). -->
	<section class="mb-4">
		<h2 class="mb-2 text-lg font-semibold">Zutaten</h2>
		<ul class="divide-y divide-zinc-200 overflow-hidden rounded-2xl border border-zinc-200 bg-white dark:divide-zinc-800 dark:border-zinc-800 dark:bg-zinc-900">
			{#each recipe.ingredients as line (line.id)}
				<li class="flex items-center gap-3 px-3 py-2.5">
					<input
						type="checkbox"
						class="size-5 shrink-0 accent-amber-600"
						checked={checked.includes(line.id)}
						aria-label="{line.ingredient.name} abhaken"
						onchange={() => toggleChecked(line.id)}
					/>
					<div class="min-w-0 flex-1">
						<p class="text-sm {checked.includes(line.id)
							? 'text-zinc-400 line-through dark:text-zinc-500'
							: 'font-medium'}">
							{line.ingredient.name}
							{#if line.is_optional}
								<span class="ml-1 text-xs text-zinc-500 dark:text-zinc-400">(optional)</span>
							{/if}
						</p>
						<p class="text-xs text-zinc-500 dark:text-zinc-400">
							{scaledAmount(line.amount_g)} g
							{#if line.ingredient.piece_weight_g}
								· × {pieces(line.amount_g, line.ingredient.piece_weight_g)}
								({scaledAmount(line.amount_g)} g)
							{/if}
						</p>
					</div>
					<p class="shrink-0 text-right text-xs text-zinc-500 dark:text-zinc-400">
						<span class="font-medium text-amber-700 dark:text-amber-400">
							{scaleMacros(line.contribution, factor).kcal}
						</span>
						kcal
					</p>
				</li>
			{/each}
		</ul>
	</section>

	<!-- Steps (SPEC.md 9.2). Timer chips arrive with the timer dock in phase 2. -->
	{#if recipe.steps.length > 0}
		<section class="mb-4">
			<h2 class="mb-2 text-lg font-semibold">Zubereitung</h2>
			<ol class="space-y-2">
				{#each recipe.steps as step (step.id)}
					<li class="rounded-2xl border border-zinc-200 bg-white p-4 dark:border-zinc-800 dark:bg-zinc-900">
						<div class="flex gap-3">
							<span class="flex size-7 shrink-0 items-center justify-center rounded-full bg-amber-600 text-sm font-semibold text-white">
								{step.position + 1}
							</span>
							<p class="flex-1 text-sm leading-relaxed">{step.text}</p>
						</div>
						{#if step.duration_seconds || findDurations(step.text).length > 0}
							<!-- SPEC.md section 9.2: recognised times become timer chips
							     that start a dock timer labelled "Schritt n". -->
							<TimerChips
								text={step.text}
								label={stepTimerLabel(step.position + 1)}
								fallbackSeconds={step.duration_seconds}
							/>
						{/if}
					</li>
				{/each}
			</ol>
		</section>
	{/if}

	<!-- Sticky bottom CTA (SPEC.md section 9.2). -->
	<div
		class="bottom-above-nav sticky z-30 -mx-4 mt-6 flex gap-2 border-t border-zinc-200 bg-zinc-50/95 px-4 py-3 backdrop-blur md:bottom-0 dark:border-zinc-800 dark:bg-zinc-950/95"
	>
		<button
			type="button"
			class="flex-1 rounded-xl bg-amber-600 px-4 py-3 font-semibold text-white disabled:opacity-60"
			disabled={startingCook}
			onclick={startCooking}
		>
			{startingCook ? 'Startet …' : 'Kochmodus starten'}
		</button>
		<!-- SPEC.md section 9.2: the secondary CTA opens the mealprep screen for
		     this recipe ("Mealprep einräumen", ?recipe={id}). -->
		<a
			href="/mealprep?recipe={recipe.id}"
			class="flex min-h-[44px] items-center justify-center rounded-xl border border-zinc-300 bg-white px-4 py-3 font-medium text-zinc-700 hover:bg-zinc-100 dark:border-zinc-700 dark:bg-zinc-900 dark:text-zinc-200 dark:hover:bg-zinc-800"
		>
			Mealprep
		</a>
	</div>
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
