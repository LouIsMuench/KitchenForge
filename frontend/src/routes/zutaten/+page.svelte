<script lang="ts">
	/**
	 * SPEC.md section 9.8 ingredient management, rebuilt in phase 11e: app bar
	 * with "Zurück" and the scanner (Z3, Z4), a search field, one list card with
	 * values, badges and the freezer score as icon + text (Z2, Z5), a row tap
	 * edits, deleting sits in the row menu with a confirm, and a refused delete
	 * opens a dialog with links to the blocking recipes (Z1). "Neue Zutat" is
	 * the primary action at the bottom.
	 */

	import { onMount } from 'svelte';
	import Icon from '$lib/components/ui/Icon.svelte';
	import BarcodeScannerModal from '$lib/components/BarcodeScannerModal.svelte';
	import ConfirmDialog from '$lib/components/ui/ConfirmDialog.svelte';
	import Dialog from '$lib/components/ui/Dialog.svelte';
	import Button from '$lib/components/ui/Button.svelte';
	import Card from '$lib/components/ui/Card.svelte';
	import EmptyState from '$lib/components/ui/EmptyState.svelte';
	import Menu from '$lib/components/ui/Menu.svelte';
	import PageActions from '$lib/components/PageActions.svelte';
	import Skeleton from '$lib/components/ui/Skeleton.svelte';
	import IconButton from '$lib/components/ui/IconButton.svelte';
	import TopAppBar from '$lib/components/ui/TopAppBar.svelte';
	import IngredientModal from '$lib/components/IngredientModal.svelte';
	import OffSearchResults from '$lib/components/OffSearchResults.svelte';
	import { ApiError, deleteIngredient, getAiSettings, listIngredients, listRecipes, onFreshData } from '$lib/api';
	import { blockingRecipes, shelfLine, suitabilityLook } from '$lib/catalogView';
	import { scanBlocker } from '$lib/barcode';
	import { productDraft } from '$lib/foodSearch';
	import { isNativeApp } from '$lib/server';
	import { pushToast } from '$lib/stores/ui';
	import { editable } from '$lib/stores/outbox';
	import type { BarcodeProduct, Ingredient, IngredientWrite, LabelField, RecipeSummary } from '$lib/types';

	let ingredients = $state<Ingredient[]>([]);
	let loading = $state(true);
	let failed = $state(false);
	let query = $state('');

	let editorOpen = $state(false);
	let editing = $state<Ingredient | null>(null);
	/** Pre-fill for a create opened from a barcode scan (SPEC.md section 9.8). */
	let draft = $state<Partial<IngredientWrite> | null>(null);
	/** Nutrition values the hit or scan lacked: flagged "Bitte prüfen". */
	let draftFlags = $state<LabelField[]>([]);
	let pendingDelete = $state<Ingredient | null>(null);
	let deleting = $state(false);
	/** Z1: a refused delete, with the recipes that block it as links. */
	let blocked = $state<{ message: string; recipes: RecipeSummary[] } | null>(null);
	let loadError = $state<string | null>(null);

	// CHANGES.md C2: the button is always visible; this names what is missing
	// (no Chrome, no HTTPS or no camera) and drives the disabled state. The
	// modal takes the same text, so it explains itself too.
	// The APK scans with Google's ML Kit scanner (lib/native.ts), not BarcodeDetector.
	const scanHint = isNativeApp() ? null : scanBlocker();
	const scannerSupported = scanHint === null;
	let scannerOpen = $state(false);
	/** AI is set up: a scanner miss offers "Nährwerttabelle fotografieren". */
	let aiReady = $state(false);
	/** Open the label photo together with the form (scanner miss). */
	let startWithPhoto = $state(false);

	onMount(() => {
		void getAiSettings()
			.then((settings) => (aiReady = settings.key_set && !!settings.model))
			.catch(() => undefined);
		void load();
		return onFreshData(() => void load());
	});

	async function load() {
		loading = ingredients.length === 0; // a refresh keeps the list on screen
		try {
			ingredients = await listIngredients();
			failed = false;
		} catch (caught) {
			failed = true;
			// In place with "Erneut versuchen" (criterion 3), not as a toast.
			loadError = caught instanceof ApiError ? caught.message : 'Bitte die Verbindung prüfen.';
		} finally {
			loading = false;
		}
	}

	const visible = $derived.by(() => {
		const needle = query.trim().toLowerCase();
		if (!needle) return ingredients;
		return ingredients.filter((item) => item.name.toLowerCase().includes(needle));
	});

	function openCreate(name = '') {
		editing = null;
		draftFlags = [];
		draft = name ? { name } : null;
		startWithPhoto = false;
		editorOpen = true;
	}

	/** An online hit (SPEC.md section 9.8) pre-fills a new ingredient. */
	function openFromProduct(product: BarcodeProduct) {
		editing = null;
		({ values: draft, missing: draftFlags } = productDraft(product));
		startWithPhoto = false;
		editorOpen = true;
	}

	function openEdit(ingredient: Ingredient) {
		editing = ingredient;
		draftFlags = [];
		draft = null;
		startWithPhoto = false;
		editorOpen = true;
	}

	/** SPEC.md section 9.8: the scan pre-fills a new ingredient's fields. */
	function onScanFound(product: BarcodeProduct) {
		openFromProduct(product);
	}

	/**
	 * SPEC.md section 9.8: "No hit → Manuell anlegen" opens the form with the
	 * missed barcode; "Nährwerttabelle fotografieren" also opens the photo.
	 */
	function onScanManual(code: string | null, photo: boolean) {
		editing = null;
		draftFlags = [];
		draft = code ? { barcode: code } : null;
		startWithPhoto = photo;
		editorOpen = true;
	}

	function onSaved(saved: Ingredient) {
		const index = ingredients.findIndex((item) => item.id === saved.id);
		if (index === -1) {
			ingredients = [...ingredients, saved].sort((a, b) => a.name.localeCompare(b.name, 'de'));
		} else {
			ingredients = ingredients.map((item) => (item.id === saved.id ? saved : item));
		}
	}

	async function confirmDelete() {
		const target = pendingDelete;
		if (!target) return;
		deleting = true;
		try {
			await deleteIngredient(target.id);
			ingredients = ingredients.filter((item) => item.id !== target.id);
			// Final: a deleted ingredient cannot come back with its id, so no undo.
			pushToast(`Zutat „${target.name}“ gelöscht.`, 'success');
			pendingDelete = null;
		} catch (caught) {
			pendingDelete = null;
			if (caught instanceof ApiError && caught.status === 409) {
				// Z1: SPEC.md 9.8 "Fehlermeldung mit Rezeptliste", as a dialog with links.
				const recipes = await listRecipes().catch(() => [] as RecipeSummary[]);
				blocked = { message: caught.message, recipes: blockingRecipes(caught.message, recipes) };
			} else {
				pushToast(caught instanceof ApiError ? caught.message : 'Die Zutat konnte nicht gelöscht werden.', 'error');
			}
		} finally {
			deleting = false;
		}
	}

	function fmt(value: number): string {
		return value.toLocaleString('de-DE', { maximumFractionDigits: 1 });
	}
</script>

<svelte:head>
	<title>Zutaten · KitchenForge</title>
</svelte:head>

<!-- Z4 (11b): a sub page of the settings, with an app bar and "Zurück". -->
<TopAppBar title="Zutaten" back="/einstellungen">
	{#snippet actions()}
		<!-- CHANGES.md C2 / SPEC 9.8: always rendered; where scanning is impossible
		     it is disabled and the reason stands right under the search (Z3).
		     TODO(ANNahme): a caption under the search, since a title tooltip never shows on touch. -->
		<IconButton
			icon="barcode_scanner"
			label="Barcode scannen"
			disabled={!scannerSupported}
			aria-describedby={scannerSupported ? undefined : 'scan-hint'}
			onclick={() => (scannerOpen = true)}
		/>
	{/snippet}
</TopAppBar>

<div class="relative mb-2 flex items-center">
	<Icon name="search" class="pointer-events-none absolute left-4 text-text-2" />
	<input
		type="search"
		bind:value={query}
		placeholder="Zutaten durchsuchen"
		aria-label="Zutaten durchsuchen"
		enterkeyhint="search"
		autocomplete="off"
		class="min-h-12 w-full min-w-0 rounded-full border border-outline bg-surface pr-4 pl-12 type-body-l text-text placeholder:text-text-3"
	/>
</div>
{#if scanHint}
	<p id="scan-hint" class="mb-2 flex items-start gap-1.5 px-1 type-caption text-text-2">
		<Icon name="barcode_scanner" size={16} class="shrink-0" />{scanHint}
	</p>
{/if}

{#if loading}
	<div class="mt-4 flex flex-col gap-2" aria-busy="true">
		<Skeleton class="h-4 w-1/3" />
		{#each { length: 6 } as _, index (index)}
			<Skeleton class="h-16 w-full" />
		{/each}
	</div>
{:else if failed}
	<EmptyState icon="error" title="Zutaten nicht verfügbar" text={loadError ?? undefined}>
		{#snippet action()}
			<Button variant="tonal" icon="refresh" onclick={load}>Erneut versuchen</Button>
		{/snippet}
	</EmptyState>
{:else}
	<!-- More than 5 local hits would push the online block off screen, so it
	     moves above the list then (phase 10). TODO(ANNahme): chosen over
	     "cut to 5 + Alle anzeigen" as the smaller diff. -->
	{#if visible.length > 5 && query.trim().length >= 2}
		<div class="mb-4">
			<OffSearchResults {query} {ingredients} onpick={openFromProduct} onexisting={openEdit} />
		</div>
	{/if}

	{#if visible.length > 0}
		<p class="mt-2 mb-2 px-1 type-caption text-text-2">
			<span class="font-num">{visible.length}</span> von <span class="font-num">{ingredients.length}</span> Zutaten
		</p>
		<Card class="px-2 py-1">
			<ul class="divide-y divide-border">
				{#each visible as ingredient (ingredient.id)}
					{@const suit = ingredient.freezer_suitability ? suitabilityLook(ingredient.freezer_suitability) : null}
					{@const shelf = shelfLine(ingredient)}
					<li class="flex items-center gap-1">
						<button
							type="button"
							class="flex min-h-14 min-w-0 flex-1 flex-col gap-0.5 rounded-xl px-2 py-2.5 text-left active:bg-surface-2"
							onclick={() => openEdit(ingredient)}
						>
							<span class="type-title-s text-text">{ingredient.name}</span>
							<span class="type-body-m text-text-2">
								<span class="font-num whitespace-nowrap">{Math.round(ingredient.kcal_per_100g)} kcal</span> ·
								<span class="whitespace-nowrap">P <span class="font-num">{fmt(ingredient.protein_per_100g)}</span></span> ·
								<span class="whitespace-nowrap">K <span class="font-num">{fmt(ingredient.carbs_per_100g)}</span></span> ·
								<span class="whitespace-nowrap">F <span class="font-num">{fmt(ingredient.fat_per_100g)}</span></span>
								<span class="type-caption">je 100 g</span>
							</span>
							{#if shelf}<span class="type-caption text-text-2">{shelf}</span>{/if}
							{#if suit || ingredient.is_staple || ingredient.is_carb_base}
								<span class="mt-1 flex flex-wrap gap-1">
									{#if ingredient.is_staple}
										<span class="rounded-lg bg-surface-2 px-2 py-0.5 type-caption text-text-2">Grundzutat</span>
									{/if}
									{#if ingredient.is_carb_base}
										<span class="rounded-lg bg-surface-2 px-2 py-0.5 type-caption text-text-2">Kohlenhydrat-Basis</span>
									{/if}
									{#if suit}
										<!-- Z5: the freezer score as icon + words. -->
										<span class="inline-flex items-center gap-1 rounded-lg border border-border px-2 py-0.5 type-caption {suit.tone}">
											<Icon name={suit.icon} size={16} filled />{suit.label}
										</span>
									{/if}
								</span>
							{/if}
						</button>
						<Menu
							label="Aktionen für {ingredient.name}"
							items={[
								{ label: 'Bearbeiten', icon: 'edit', onclick: () => openEdit(ingredient) },
								{
									label: 'Löschen',
									icon: 'delete',
									danger: true,
									// A menu item cannot be disabled; offline it explains instead (as in mealprep).
									onclick: () =>
										$editable ? (pendingDelete = ingredient) : pushToast('Offline – Löschen geht wieder mit Verbindung.', 'info')
								}
							]}
						/>
					</li>
				{/each}
			</ul>
		</Card>
	{:else}
		<EmptyState
			icon={ingredients.length === 0 ? 'grocery' : 'search'}
			title={ingredients.length === 0 ? 'Noch keine Zutaten' : 'Keine Treffer'}
			text={ingredients.length === 0
				? 'Lege die erste Zutat an oder suche sie online.'
				: `Keine Zutat im Katalog passt zu „${query.trim()}“. Leg sie an oder such online.`}
		/>
	{/if}

	{#if visible.length <= 5 || query.trim().length < 2}
		<div class="mt-2">
			<OffSearchResults {query} {ingredients} onpick={openFromProduct} onexisting={openEdit} />
		</div>
	{/if}

	<PageActions>
		<Button icon="add" full write offline onclick={() => openCreate(visible.length === 0 ? query.trim() : '')}>
			<span data-clamp={visible.length === 0 && query.trim() ? '' : undefined} class="min-w-0 truncate">
				{visible.length === 0 && query.trim() ? `„${query.trim()}“ anlegen` : 'Neue Zutat'}
			</span>
		</Button>
	</PageActions>
{/if}

<IngredientModal
	open={editorOpen}
	ingredient={editing}
	initial={draft}
	initialFlags={draftFlags}
	barcodeHint={scanHint}
	{ingredients}
	onexisting={openEdit}
	{startWithPhoto}
	onsaved={onSaved}
	onclose={() => {
		editorOpen = false;
		editing = null;
		draft = null;
	}}
/>

<BarcodeScannerModal
	open={scannerOpen}
	hint={scanHint}
	labelPhoto={aiReady}
	onfound={onScanFound}
	onmanual={onScanManual}
	onclose={() => (scannerOpen = false)}
/>

<ConfirmDialog
	open={pendingDelete !== null}
	title="Zutat löschen?"
	message={pendingDelete ? `„${pendingDelete.name}“ wird endgültig gelöscht.` : ''}
	confirmLabel="Löschen"
	busy={deleting}
	onconfirm={confirmDelete}
	oncancel={() => (pendingDelete = null)}
/>

<!-- Z1: the delete protection as a dialog with links to the recipes.
     TODO(ANNahme): the links open the editor, where the ingredient is removed. -->
<Dialog
	open={blocked !== null}
	title={blocked && blocked.recipes.length > 0
		? `Wird in ${blocked.recipes.length} ${blocked.recipes.length === 1 ? 'Rezept' : 'Rezepten'} verwendet`
		: 'Kann nicht gelöscht werden'}
	onclose={() => (blocked = null)}
>
	{#if blocked}
		{#if blocked.recipes.length > 0}
			<p class="type-body-l text-text-2">Entferne die Zutat zuerst aus diesen Rezepten:</p>
			<ul class="mt-2 -mx-2">
				{#each blocked.recipes as recipe (recipe.id)}
					<li>
						<a
							href="/rezepte/{recipe.id}/bearbeiten"
							class="flex min-h-12 items-center gap-3 rounded-xl px-2 type-body-l text-primary active:bg-surface-2"
							onclick={() => (blocked = null)}
						>
							<Icon name="menu_book" class="shrink-0" />
							<span class="min-w-0 flex-1">{recipe.title}</span>
							<Icon name="chevron_right" class="shrink-0 text-text-3" />
						</a>
					</li>
				{/each}
			</ul>
		{:else}
			<p class="type-body-l text-text-2">{blocked.message}</p>
		{/if}
	{/if}
	{#snippet actions()}
		<Button variant="text" onclick={() => (blocked = null)}>Schließen</Button>
	{/snippet}
</Dialog>
