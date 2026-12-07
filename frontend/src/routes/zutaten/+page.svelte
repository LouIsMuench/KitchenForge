<script lang="ts">
	/**
	 * SPEC.md section 9.8 ingredient management: searchable list with all values,
	 * badges, create/edit dialog and guarded deletion. Reachable from the
	 * settings screen.
	 *
	 * The barcode scanner is a phase 5 feature (SPEC.md section 12); the button
	 * is therefore not rendered yet rather than being a dead control. Section
	 * 9.8 would additionally hide it on browsers without BarcodeDetector.
	 */

	import { onMount } from 'svelte';
	import { ChefHat, Pencil, Plus, ScanLine, Search, Trash2 } from 'lucide-svelte';
	import BarcodeScannerModal from '$lib/components/BarcodeScannerModal.svelte';
	import ConfirmDialog from '$lib/components/ConfirmDialog.svelte';
	import IngredientModal from '$lib/components/IngredientModal.svelte';
	import OffSearchResults from '$lib/components/OffSearchResults.svelte';
	import { ApiError, deleteIngredient, getAiSettings, listIngredients } from '$lib/api';
	import { scanBlocker } from '$lib/barcode';
	import { productDraft } from '$lib/foodSearch';
	import { isNativeApp } from '$lib/server';
	import { pushToast } from '$lib/stores/ui';
	import type { BarcodeProduct, Ingredient, IngredientWrite, LabelField } from '$lib/types';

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

	onMount(async () => {
		void getAiSettings()
			.then((settings) => (aiReady = settings.key_set && !!settings.model))
			.catch(() => undefined);
		await load();
	});

	async function load() {
		loading = true;
		try {
			ingredients = await listIngredients();
			failed = false;
		} catch (caught) {
			failed = true;
			pushToast(caught instanceof ApiError ? caught.message : 'Laden fehlgeschlagen.', 'error');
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
		if (!pendingDelete) return;
		deleting = true;
		try {
			await deleteIngredient(pendingDelete.id);
			ingredients = ingredients.filter((item) => item.id !== pendingDelete?.id);
			pushToast(`Zutat „${pendingDelete.name}“ gelöscht.`, 'success');
			pendingDelete = null;
		} catch (caught) {
			// A 409 lists the blocking recipes (SPEC.md section 9.8).
			pushToast(
				caught instanceof ApiError
					? caught.message
					: 'Die Zutat konnte nicht gelöscht werden.',
				'error'
			);
		} finally {
			deleting = false;
		}
	}

	const SUITABILITY_LABEL: Record<string, string> = {
		green: '🟢',
		yellow: '🟡',
		red: '🔴'
	};

	function fmt(value: number): string {
		return value.toLocaleString('de-DE', { maximumFractionDigits: 1 });
	}
</script>

<svelte:head>
	<title>Zutaten · KitchenForge</title>
</svelte:head>

<header class="mb-4 flex items-center justify-between gap-3">
	<h1 class="text-2xl font-semibold tracking-tight">Zutaten</h1>
	<div class="flex gap-2">
		<!-- CHANGES.md C2: the scanner button is always rendered. Where scanning
		     is impossible it is disabled and its tooltip names the reason
		     (missing Chrome, missing HTTPS/Tailscale or no camera). -->
		<button
			type="button"
			class="flex min-h-[44px] items-center gap-2 rounded-lg border border-zinc-300 px-3 py-2.5 font-medium hover:bg-zinc-100 disabled:cursor-not-allowed disabled:opacity-50 disabled:hover:bg-transparent dark:border-zinc-700 dark:hover:bg-zinc-800 dark:disabled:hover:bg-transparent"
			disabled={!scannerSupported}
			title={scanHint ?? 'Barcode mit der Kamera scannen'}
			onclick={() => (scannerOpen = true)}
		>
			<ScanLine size={18} aria-hidden="true" />
			<span class="hidden sm:inline">Scannen</span>
			<span class="sr-only">{scannerSupported ? 'Barcode scannen' : scanHint}</span>
		</button>
		<button
			type="button"
			class="flex min-h-[44px] items-center gap-2 rounded-lg bg-amber-600 px-3 py-2.5 font-medium text-white"
			onclick={() => openCreate()}
		>
			<Plus size={18} aria-hidden="true" />
			Neue Zutat
		</button>
	</div>
</header>

{#if scanHint}
	<!-- CHANGES.md C2: the hint stays visible instead of hiding the button. -->
	<div class="mb-4 flex items-start gap-2 rounded-xl bg-sky-500/10 px-3 py-2.5 text-sm text-sky-800 dark:text-sky-300">
		<p>{scanHint}</p>
	</div>
{/if}

<div class="relative mb-4">
	<Search
		size={18}
		class="pointer-events-none absolute top-1/2 left-3 -translate-y-1/2 text-zinc-400"
		aria-hidden="true"
	/>
	<input
		type="search"
		bind:value={query}
		placeholder="Zutaten durchsuchen"
		aria-label="Zutaten durchsuchen"
		class="min-h-[44px] w-full rounded-xl border border-zinc-300 bg-white py-2.5 pr-3 pl-10 text-base dark:border-zinc-700 dark:bg-zinc-900"
	/>
</div>

{#if loading}
	<ul class="space-y-2">
		{#each { length: 8 } as _, index (index)}
			<li class="h-20 animate-pulse rounded-xl bg-zinc-200 dark:bg-zinc-800"></li>
		{/each}
	</ul>
{:else if failed}
	<div class="rounded-xl border border-dashed border-zinc-300 px-6 py-12 text-center dark:border-zinc-700">
		<p class="mb-4 font-medium">Zutaten konnten nicht geladen werden.</p>
		<button
			type="button"
			class="rounded-lg bg-amber-600 px-4 py-2.5 font-medium text-white"
			onclick={load}
		>
			Erneut versuchen
		</button>
	</div>
{:else}
	<!-- More than 5 local hits would push the online block off screen, so it
	     moves above the list then (phase 10). TODO(ANNahme): chosen over
	     "cut to 5 + Alle anzeigen" as the smaller diff. -->
	{#if visible.length > 5 && query.trim().length >= 2}
		<div class="mb-4">
			<OffSearchResults {query} {ingredients} onpick={openFromProduct} onexisting={openEdit} />
		</div>
	{/if}
	<p class="mb-2 text-xs text-zinc-500 dark:text-zinc-400">
		{visible.length} von {ingredients.length} Zutaten
	</p>
	<ul class="space-y-2">
		{#each visible as ingredient (ingredient.id)}
			<li class="rounded-xl border border-zinc-200 bg-white p-3 dark:border-zinc-800 dark:bg-zinc-900">
				<div class="flex items-start justify-between gap-3">
					<div class="min-w-0 flex-1">
						<p class="font-medium">{ingredient.name}</p>
						<p class="mt-0.5 text-xs text-zinc-500 dark:text-zinc-400">
							{fmt(ingredient.kcal_per_100g)} kcal · P {fmt(ingredient.protein_per_100g)} ·
							K {fmt(ingredient.carbs_per_100g)} · F {fmt(ingredient.fat_per_100g)} (je 100 g)
						</p>
						<p class="mt-0.5 text-xs text-zinc-500 dark:text-zinc-400">
							{#if ingredient.piece_weight_g}
								Stück {fmt(ingredient.piece_weight_g)} g ·
							{/if}
							{#if ingredient.shelf_life_fridge_days !== null}
								Kühlschrank {ingredient.shelf_life_fridge_days} T ·
							{/if}
							{#if ingredient.shelf_life_freezer_months !== null}
								TK {ingredient.shelf_life_freezer_months} Mon ·
							{/if}
							{#if ingredient.freezer_suitability}
								Gefrieren {SUITABILITY_LABEL[ingredient.freezer_suitability]}
							{/if}
						</p>
						<ul class="mt-1.5 flex flex-wrap gap-1">
							{#if ingredient.is_staple}
								<li class="rounded-full bg-zinc-100 px-2 py-0.5 text-[11px] font-medium text-zinc-600 dark:bg-zinc-800 dark:text-zinc-300">
									Grundzutat
								</li>
							{/if}
							{#if ingredient.is_carb_base}
								<li class="rounded-full bg-amber-500/15 px-2 py-0.5 text-[11px] font-medium text-amber-700 dark:text-amber-300">
									Kohlenhydrat-Basis
								</li>
							{/if}
							{#if ingredient.source === 'seed'}
								<li class="rounded-full bg-sky-500/15 px-2 py-0.5 text-[11px] font-medium text-sky-700 dark:text-sky-300">
									Seed
								</li>
							{/if}
						</ul>
					</div>
					<div class="flex shrink-0 gap-1">
						<button
							type="button"
							class="flex size-11 items-center justify-center rounded-lg hover:bg-zinc-100 dark:hover:bg-zinc-800"
							aria-label="{ingredient.name} bearbeiten"
							onclick={() => openEdit(ingredient)}
						>
							<Pencil size={16} aria-hidden="true" />
						</button>
						<button
							type="button"
							class="flex size-11 items-center justify-center rounded-lg text-red-600 hover:bg-red-50 dark:hover:bg-red-950/40"
							aria-label="{ingredient.name} löschen"
							onclick={() => (pendingDelete = ingredient)}
						>
							<Trash2 size={16} aria-hidden="true" />
						</button>
					</div>
				</div>
			</li>
		{/each}
	</ul>

	{#if visible.length === 0}
		<div class="flex flex-col items-center gap-3 rounded-xl border border-dashed border-zinc-300 px-6 py-12 text-center dark:border-zinc-700">
			<ChefHat class="text-zinc-400" size={32} aria-hidden="true" />
			<p class="font-medium">Keine Treffer</p>
			<button
				type="button"
				class="rounded-lg bg-amber-600 px-4 py-2.5 font-medium text-white"
				onclick={() => openCreate(query.trim())}
			>
				<span class="block max-w-[16rem] truncate">
					{query.trim() ? `„${query.trim()}“ anlegen` : 'Neue Zutat anlegen'}
				</span>
			</button>
		</div>
	{/if}

	{#if visible.length <= 5 || query.trim().length < 2}
		<OffSearchResults {query} {ingredients} onpick={openFromProduct} onexisting={openEdit} />
	{/if}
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
	message="Zutaten, die in Rezepten verwendet werden, können nicht gelöscht werden – der Fehler nennt die betroffenen Rezepte."
	confirmLabel="Löschen"
	busy={deleting}
	onconfirm={confirmDelete}
	oncancel={() => (pendingDelete = null)}
/>
