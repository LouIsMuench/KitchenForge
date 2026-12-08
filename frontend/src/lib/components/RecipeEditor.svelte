<script lang="ts">
	/**
	 * SPEC.md section 9.3 recipe editor: a single-page form (no wizard) with the
	 * sticky macro bar, photo upload, base data, tag chips, ingredient rows with
	 * unit toggle and the numbered step list. Used by both `/rezepte/neu` and
	 * `/rezepte/[id]/bearbeiten`.
	 */

	import { onMount } from 'svelte';
	import { canGoBack, replaceTo } from '$lib/stores/shell';
	import Icon from '$lib/components/ui/Icon.svelte';
	import Button from '$lib/components/ui/Button.svelte';
	import TopAppBar from '$lib/components/ui/TopAppBar.svelte';
	import PageActions from '$lib/components/PageActions.svelte';
	import UnsavedGuard from '$lib/components/UnsavedGuard.svelte';
	import IngredientPicker from '$lib/components/IngredientPicker.svelte';
	import IngredientModal from '$lib/components/IngredientModal.svelte';
	import MacroBar from '$lib/components/MacroBar.svelte';
	import RecipeImage from '$lib/components/RecipeImage.svelte';
	import RecipeImportCard from '$lib/components/RecipeImportCard.svelte';
	import TagInput from '$lib/components/TagInput.svelte';
	import {
		ApiError,
		createIngredient,
		createRecipe,
		deleteRecipeImage,
		getRecipe,
		listIngredients,
		updateRecipe,
		uploadRecipeImageWithProgress
	} from '$lib/api';
	import { productDraft } from '$lib/foodSearch';
	import { computeMacros, type MacroLine } from '$lib/macros';
	import { pushToast } from '$lib/stores/ui';
	import { blocksSave, draftRow, type DraftRowFields } from '$lib/recipeImport';
	import { firstDuration, findDurations } from '$lib/time';
	import type {
		BarcodeProduct,
		ImportDraft,
		Ingredient,
		IngredientWrite,
		LabelField,
		RecipeDetail,
		RecipeIngredientWrite,
		RecipeStepWrite,
		RecipeWrite
	} from '$lib/types';

	interface Props {
		/** Absent for a new recipe, set when editing an existing one. */
		recipeId?: number;
	}

	let { recipeId }: Props = $props();

	interface IngredientRow extends DraftRowFields {
		key: number;
		/** "g" or "piece"; only switchable when the ingredient has a piece weight. */
		unit: 'g' | 'piece';
		pieces: number;
	}

	const NOT_IMPORTED = { mark: null, importName: '', estimated: false, imported: false } as const;

	interface StepRow {
		key: number;
		text: string;
		duration_seconds: number | null;
	}

	// Declared before any `$state` that calls newRow()/newStep() in its
	// initialiser: a `let` read before its declaration throws (temporal dead
	// zone), which left the whole editor blank.
	let keyCounter = 0;
	function nextKey(): number {
		return ++keyCounter;
	}

	let catalog = $state<Ingredient[]>([]);
	let loading = $state(true);
	let loadError = $state<string | null>(null);
	let saving = $state(false);

	let title = $state('');
	let description = $state('');
	let servings = $state(2);
	let tags = $state<string[]>([]);
	let rows = $state<IngredientRow[]>([newRow()]);
	let steps = $state<StepRow[]>([newStep()]);

	/** Existing image (URL) plus a freshly picked file, if any. */
	let imageUrl = $state<string | null>(null);
	let pendingFile = $state<File | null>(null);
	let pendingPreview = $state<string | null>(null);
	let uploadProgress = $state(0);
	let removeExistingImage = $state(false);

	let modalRowKey = $state<number | null>(null);
	/** Text typed into the row's picker, the new ingredient's starting name. */
	let modalName = $state('');
	/** An Open Food Facts hit with gaps: the form opens pre-filled and flagged. */
	let modalInitial = $state<Partial<IngredientWrite> | null>(null);
	let modalFlags = $state<LabelField[]>([]);
	/** Model notes from an AI import draft (SPEC.md section 6.8). */
	let importNotes = $state<string[]>([]);

	/**
	 * G12: what the form holds, as a string. The baseline is taken once the
	 * recipe (or the empty form) has loaded; any difference counts as unsaved.
	 */
	const snapshot = $derived(
		JSON.stringify([
			title,
			description,
			servings,
			tags,
			rows.map((row) => [row.ingredient?.id ?? null, row.amount_g, row.unit, row.pieces, row.is_optional]),
			steps.map((step) => [step.text, step.duration_seconds]),
			pendingFile !== null,
			removeExistingImage
		])
	);
	let baseline = $state<string | null>(null);
	const dirty = $derived(baseline !== null && snapshot !== baseline);

	function newRow(): IngredientRow {
		return { key: nextKey(), ingredient: null, amount_g: 100, unit: 'g', pieces: 1, is_optional: false, ...NOT_IMPORTED };
	}

	function newStep(): StepRow {
		return { key: nextKey(), text: '', duration_seconds: null };
	}

	onMount(async () => {
		try {
			catalog = await listIngredients();
			if (recipeId !== undefined) {
				const recipe = await getRecipe(recipeId);
				applyRecipe(recipe);
			}
		} catch (caught) {
			loadError = caught instanceof ApiError ? caught.message : 'Rezept konnte nicht geladen werden.';
		} finally {
			loading = false;
			baseline = snapshot;
		}
	});

	function applyRecipe(recipe: RecipeDetail) {
		title = recipe.title;
		description = recipe.description ?? '';
		servings = recipe.servings;
		tags = recipe.tags.map((tag) => tag.name);
		imageUrl = recipe.image_url;
		rows =
			recipe.ingredients.length > 0
				? recipe.ingredients.map((line) => ({
						key: nextKey(),
						ingredient: line.ingredient,
						amount_g: line.amount_g,
						unit: 'g' as const,
						pieces: line.ingredient.piece_weight_g
							? round1(line.amount_g / line.ingredient.piece_weight_g)
							: 1,
						is_optional: line.is_optional,
						...NOT_IMPORTED
					}))
				: [newRow()];
		steps =
			recipe.steps.length > 0
				? recipe.steps.map((step) => ({
						key: nextKey(),
						text: step.text,
						duration_seconds: step.duration_seconds
					}))
				: [newStep()];
	}

	/** Prefill the form from an AI import draft; nothing is saved (SPEC.md 9.3). */
	function applyDraft(draft: ImportDraft) {
		title = draft.title;
		description = draft.description ?? '';
		servings = draft.servings;
		importNotes = draft.notes;
		rows =
			draft.ingredients.length > 0
				? draft.ingredients.map((line) => {
						const fields = draftRow(line);
						const pieceWeight = fields.ingredient?.piece_weight_g;
						return {
							key: nextKey(),
							unit: 'g' as const,
							pieces: pieceWeight ? round1(fields.amount_g / pieceWeight) : 1,
							...fields
						};
					})
				: [newRow()];
		steps =
			draft.steps.length > 0
				? draft.steps.map((text) => ({ key: nextKey(), text, duration_seconds: null }))
				: [newStep()];
	}

	function round1(value: number): number {
		return Math.round(value * 10) / 10;
	}

	/* ------------------------------------------------- live macro bar (50 ms) */

	// Reading `rows` through a function keeps this initial value from looking
	// like a stale capture; the effect below keeps it in sync afterwards.
	function initialRows(): IngredientRow[] {
		return rows;
	}

	let debouncedRows = $state<IngredientRow[]>(initialRows());
	let debounceTimer: ReturnType<typeof setTimeout> | null = null;

	$effect(() => {
		const snapshot = rows;
		if (debounceTimer) clearTimeout(debounceTimer);
		// SPEC.md section 9.3: 50 ms debounce on every amount/ingredient change.
		debounceTimer = setTimeout(() => {
			debouncedRows = snapshot;
		}, 50);
		return () => {
			if (debounceTimer) clearTimeout(debounceTimer);
		};
	});

	const macroLines = $derived<MacroLine[]>(
		debouncedRows
			.filter((row): row is IngredientRow & { ingredient: Ingredient } => row.ingredient !== null)
			.map((row) => ({ amount_g: effectiveAmount(row), ingredient: row.ingredient }))
	);

	const macros = $derived(computeMacros(macroLines, servings));

	function effectiveAmount(row: IngredientRow): number {
		if (row.unit === 'piece' && row.ingredient?.piece_weight_g) {
			return row.pieces * row.ingredient.piece_weight_g;
		}
		return row.amount_g;
	}

	/* ------------------------------------------------------------ validation */

	const draftBlocked = $derived(rows.some((row) => blocksSave(row, effectiveAmount(row))));
	const valid = $derived(
		title.trim().length > 0 &&
			rows.some((row) => row.ingredient !== null && effectiveAmount(row) > 0) &&
			!draftBlocked
	);

	/* -------------------------------------------------------- ingredient rows */

	function addRow() {
		rows = [...rows, newRow()];
	}

	function removeRow(key: number) {
		rows = rows.filter((row) => row.key !== key);
		if (rows.length === 0) rows = [newRow()];
	}

	function moveRow(index: number, direction: -1 | 1) {
		const target = index + direction;
		if (target < 0 || target >= rows.length) return;
		const next = [...rows];
		[next[index], next[target]] = [next[target], next[index]];
		rows = next;
	}

	function selectIngredient(key: number, ingredient: Ingredient) {
		const pieceWeight = ingredient.piece_weight_g;
		rows = rows.map((row) =>
			row.key === key
				? {
						...row,
						ingredient,
						mark: null,
						unit: pieceWeight ? row.unit : 'g',
						pieces: pieceWeight ? round1(row.amount_g / pieceWeight) : 1
					}
				: row
		);
	}

	function setUnit(key: number, unit: 'g' | 'piece') {
		rows = rows.map((row) => {
			if (row.key !== key) return row;
			const pieceWeight = row.ingredient?.piece_weight_g;
			if (unit === 'piece' && pieceWeight) {
				return { ...row, unit, pieces: round1(row.amount_g / pieceWeight) };
			}
			if (unit === 'g') {
				return { ...row, unit: 'g', amount_g: Math.round(effectiveAmount(row)) };
			}
			return row;
		});
	}

	/**
	 * An Open Food Facts hit becomes an ingredient right away. Only one with a
	 * missing nutrient (or a failed save) opens the form, so 0 is never saved silently.
	 */
	async function addProduct(key: number, product: BarcodeProduct) {
		const { values, missing } = productDraft(product);
		const name = values.name ?? product.product_name;
		const same = catalog.find((item) => item.name.toLowerCase() === name.toLowerCase());
		if (same) return selectIngredient(key, same);
		if (missing.length === 0) {
			try {
				const created = await createIngredient({
					name,
					kcal_per_100g: 0,
					protein_per_100g: 0,
					carbs_per_100g: 0,
					fat_per_100g: 0,
					piece_weight_g: null,
					shelf_life_fridge_days: null,
					shelf_life_freezer_months: null,
					freezer_suitability: null,
					is_staple: false,
					is_carb_base: false,
					barcode: null,
					...values
				});
				catalog = [...catalog, created].sort((a, b) => a.name.localeCompare(b.name, 'de'));
				selectIngredient(key, created);
				pushToast(`Zutat „${created.name}“ angelegt.`, 'success');
				return;
			} catch {
				// e.g. offline: fall through to the form, which shows the error on save
			}
		}
		modalInitial = values;
		modalFlags = missing;
		modalRowKey = key;
	}

	function onIngredientCreated(ingredient: Ingredient) {
		catalog = [...catalog, ingredient].sort((a, b) => a.name.localeCompare(b.name, 'de'));
		if (modalRowKey !== null) selectIngredient(modalRowKey, ingredient);
	}

	/* ------------------------------------------------------------ step rows */

	function addStep() {
		steps = [...steps, newStep()];
	}

	function removeStep(key: number) {
		steps = steps.filter((step) => step.key !== key);
		if (steps.length === 0) steps = [newStep()];
	}

	function moveStep(index: number, direction: -1 | 1) {
		const target = index + direction;
		if (target < 0 || target >= steps.length) return;
		const next = [...steps];
		[next[index], next[target]] = [next[target], next[index]];
		steps = next;
	}

	function autoResize(event: Event) {
		const el = event.currentTarget as HTMLTextAreaElement;
		el.style.height = 'auto';
		el.style.height = `${el.scrollHeight}px`;
	}

	/* ----------------------------------------------------------------- photo */

	function pickFile(event: Event) {
		const input = event.currentTarget as HTMLInputElement;
		const file = input.files?.[0];
		if (!file) return;
		if (file.size > 10 * 1024 * 1024) {
			pushToast('Das Bild darf höchstens 10 MB groß sein.', 'error');
			input.value = '';
			return;
		}
		pendingFile = file;
		pendingPreview = URL.createObjectURL(file);
		removeExistingImage = false;
		imageUrl = null;
	}

	function dropImage() {
		pendingFile = null;
		if (pendingPreview) URL.revokeObjectURL(pendingPreview);
		pendingPreview = null;
		imageUrl = null;
		removeExistingImage = true;
	}

	/* ------------------------------------------------------------------ save */

	async function save() {
		if (!valid || saving) return;
		saving = true;
		try {
			const payload: RecipeWrite = {
				title: title.trim(),
				description: description.trim() ? description.trim() : null,
				servings: Math.max(1, Math.floor(servings)),
				tags,
				ingredients: rows
					.filter((row) => row.ingredient !== null && effectiveAmount(row) > 0)
					.map<RecipeIngredientWrite>((row) => ({
						ingredient_id: (row.ingredient as Ingredient).id,
						amount_g: Math.round(effectiveAmount(row)),
						is_optional: row.is_optional
					})),
				steps: steps
					.filter((step) => step.text.trim().length > 0)
					.map<RecipeStepWrite>((step) => ({
						text: step.text.trim(),
						duration_seconds: step.duration_seconds
					}))
			};

			const saved =
				recipeId === undefined
					? await createRecipe(payload)
					: await updateRecipe(recipeId, payload);

			let finalImageUrl = saved.image_url;
			if (removeExistingImage && saved.image_url) {
				const cleaned = await deleteRecipeImage(saved.id);
				finalImageUrl = cleaned.image_url;
			}
			if (pendingFile) {
				const uploaded = await uploadRecipeImageWithProgress(saved.id, pendingFile, (percent) => {
					uploadProgress = percent;
				});
				finalImageUrl = uploaded.image_url;
			}

			const detected = [
				saved.auto_protein_source ? `Proteinquelle ${saved.auto_protein_source}` : null,
				saved.auto_carb_base ? `Basis ${saved.auto_carb_base}` : null
			]
				.filter((value): value is string => value !== null)
				.join(', ');
			// SPEC.md section 9.3: toast after saving, naming what was detected.
			pushToast(
				detected ? `Gespeichert. Erkannt: ${detected}.` : 'Gespeichert.',
				'success'
			);
			void finalImageUrl;
			baseline = snapshot; // saved: leaving is no longer a loss (G12)
			// Replace the editor's history entry, so "Zurück" on the detail page
			// does not land in the editor again.
			// TODO(ANNahme): editing opened from the detail page goes back in the
			// history (the detail is the only link to /bearbeiten), so no duplicate
			// detail entry remains.
			if (recipeId !== undefined && canGoBack()) history.back();
			else await replaceTo(`/rezepte/${saved.id}`);
		} catch (caught) {
			pushToast(caught instanceof ApiError ? caught.message : 'Speichern fehlgeschlagen.', 'error');
		} finally {
			saving = false;
		}
	}
</script>

<!-- Phase 11b (E4): the editor is a full screen with "Schließen"; the
     UnsavedGuard asks only when something changed (G12). -->
<TopAppBar
	title={recipeId === undefined ? 'Neues Rezept' : 'Rezept bearbeiten'}
	back={recipeId === undefined ? '/' : `/rezepte/${recipeId}`}
	backIcon="close"
	backLabel="Schließen"
/>
<UnsavedGuard {dirty} />

{#if loading}
	<div class="animate-pulse space-y-3">
		<div class="h-12 rounded-2xl bg-zinc-200 dark:bg-zinc-800"></div>
		<div class="h-40 rounded-2xl bg-zinc-200 dark:bg-zinc-800"></div>
	</div>
{:else if loadError}
	<div class="rounded-xl border border-dashed border-zinc-300 px-6 py-12 text-center dark:border-zinc-700">
		<p class="font-medium">{loadError}</p>
	</div>
{:else}
	<form
		id="recipe-form"
		onsubmit={(event) => {
			event.preventDefault();
			void save();
		}}
	>
		<!-- SPEC.md section 9.3: the sticky macro bar sits right under the header. -->
		<MacroBar {macros} {servings} />

		{#if recipeId === undefined}
			<RecipeImportCard onresult={applyDraft} />
		{/if}

		{#if importNotes.length > 0}
			<section class="mb-5 rounded-2xl border border-amber-300 bg-amber-50 p-4 text-sm dark:border-amber-800 dark:bg-amber-950/40">
				<h2 class="mb-2 font-semibold">Hinweise des Modells</h2>
				<ul class="list-disc space-y-1 pl-5">
					{#each importNotes as note, index (index)}
						<li>{note}</li>
					{/each}
				</ul>
			</section>
		{/if}

		<!-- Section: photo (SPEC.md section 9.3). -->
		<section class="mb-5 rounded-2xl border border-zinc-200 bg-white p-4 dark:border-zinc-800 dark:bg-zinc-900">
			<h2 class="mb-3 font-semibold">Foto</h2>
			<div class="overflow-hidden rounded-xl">
				<RecipeImage title={title || 'Neues Rezept'} imageUrl={pendingPreview ?? imageUrl} />
			</div>
			<div class="mt-3 flex flex-wrap gap-2">
				<label
					class="flex min-h-[44px] cursor-pointer items-center gap-2 rounded-lg border border-zinc-300 px-3 py-2 text-sm font-medium hover:bg-zinc-100 dark:border-zinc-700 dark:hover:bg-zinc-800"
				>
					{#if pendingPreview || imageUrl}
						<Icon name="photo_camera" size={16} />
						Ersetzen
					{:else}
						<Icon name="upload" size={16} />
						Bild wählen
					{/if}
					<input
						type="file"
						accept="image/jpeg,image/png,image/webp"
						class="sr-only"
						onchange={pickFile}
					/>
				</label>
				{#if pendingPreview || imageUrl}
					<button
						type="button"
						class="flex min-h-[44px] items-center gap-2 rounded-lg border border-zinc-300 px-3 py-2 text-sm font-medium text-red-600 hover:bg-red-50 dark:border-zinc-700 dark:hover:bg-red-950/40"
						onclick={dropImage}
					>
						<Icon name="delete" size={16} />
						Entfernen
					</button>
				{/if}
			</div>
			{#if uploadProgress > 0 && uploadProgress < 100 && saving}
				<div class="mt-3">
					<div class="h-2 w-full overflow-hidden rounded-full bg-zinc-200 dark:bg-zinc-800">
						<div class="h-full bg-amber-600 transition-all" style="width: {uploadProgress}%"></div>
					</div>
					<p class="mt-1 text-xs text-zinc-500 dark:text-zinc-400">
						Wird als WebP optimiert … ({uploadProgress} %)
					</p>
				</div>
			{:else}
				<p class="mt-2 text-xs text-zinc-500 dark:text-zinc-400">
					Wird als WebP optimiert (max. 1200 px). JPEG, PNG oder WebP bis 10 MB.
				</p>
			{/if}
		</section>

		<!-- Section: base data (SPEC.md section 9.3). -->
		<section class="mb-5 space-y-3 rounded-2xl border border-zinc-200 bg-white p-4 dark:border-zinc-800 dark:bg-zinc-900">
			<h2 class="font-semibold">Basis</h2>
			<label class="block text-xs font-medium text-zinc-500 dark:text-zinc-400">
				Titel *
				<input
					type="text"
					bind:value={title}
					required
					maxlength="200"
					placeholder="z. B. Hähnchen-Reis-Bowl"
					class="mt-1 min-h-[44px] w-full rounded-lg border border-zinc-300 bg-white px-3 py-2 text-base dark:border-zinc-700 dark:bg-zinc-900"
				/>
			</label>
			<label class="block text-xs font-medium text-zinc-500 dark:text-zinc-400">
				Beschreibung
				<textarea
					bind:value={description}
					rows="2"
					placeholder="Kurze Beschreibung"
					class="mt-1 w-full rounded-lg border border-zinc-300 bg-white px-3 py-2 text-base dark:border-zinc-700 dark:bg-zinc-900"
				></textarea>
			</label>
			<label class="block text-xs font-medium text-zinc-500 dark:text-zinc-400">
				Portionen *
				<div class="mt-1 flex items-center gap-2">
					<button
						type="button"
						class="flex size-11 items-center justify-center rounded-lg border border-zinc-300 disabled:opacity-40 dark:border-zinc-700"
						aria-label="Eine Portion weniger"
						disabled={servings <= 1}
						onclick={() => (servings = Math.max(1, servings - 1))}
					>
						<Icon name="expand_more" size={18} />
					</button>
					<input
						type="number"
						min="1"
						max="100"
						bind:value={servings}
						class="min-h-[44px] w-20 rounded-lg border border-zinc-300 bg-white px-3 py-2 text-center text-base dark:border-zinc-700 dark:bg-zinc-900"
					/>
					<button
						type="button"
						class="flex size-11 items-center justify-center rounded-lg border border-zinc-300 dark:border-zinc-700"
						aria-label="Eine Portion mehr"
						onclick={() => (servings = Math.min(100, servings + 1))}
					>
						<Icon name="expand_less" size={18} />
					</button>
				</div>
			</label>
		</section>

		<!-- Section: tags (SPEC.md section 9.3). -->
		<section class="mb-5 rounded-2xl border border-zinc-200 bg-white p-4 dark:border-zinc-800 dark:bg-zinc-900">
			<h2 class="mb-3 font-semibold">Tags</h2>
			<TagInput value={tags} onchange={(next) => (tags = next)} />
		</section>

		<!-- Section: ingredients (SPEC.md section 9.3). -->
		<section class="mb-5 rounded-2xl border border-zinc-200 bg-white p-4 dark:border-zinc-800 dark:bg-zinc-900">
			<h2 class="mb-3 font-semibold">Zutaten *</h2>
			<ul class="space-y-3">
				{#each rows as row, index (row.key)}
					<li
						class="rounded-xl border p-3 {row.mark === 'unknown'
							? 'border-2 border-red-500'
							: row.mark === 'uncertain'
								? 'border-2 border-yellow-400'
								: 'border-zinc-200 dark:border-zinc-800'}"
					>
						{#if row.mark === 'unknown'}
							<div class="mb-2 flex flex-wrap items-center gap-2 text-sm">
								<span class="font-medium text-red-700 dark:text-red-400">Unbekannt: {row.importName}</span>
								<button
									type="button"
									class="min-h-[44px] rounded-lg border border-zinc-300 px-3 py-2 font-medium hover:bg-zinc-100 dark:border-zinc-700 dark:hover:bg-zinc-800"
									onclick={() => (modalRowKey = row.key)}
								>
									Neue Zutat anlegen
								</button>
							</div>
						{:else if row.mark === 'uncertain' && row.ingredient}
							<button
								type="button"
								class="mb-2 min-h-[44px] w-full rounded-lg bg-yellow-100 px-3 py-2 text-left text-sm font-medium text-yellow-900 dark:bg-yellow-900/40 dark:text-yellow-200"
								onclick={() => (row.mark = null)}
							>
								„{row.importName}“ – Meintest du {row.ingredient.name}? Tippen zum Bestätigen
							</button>
						{/if}
						<IngredientPicker
							ingredients={catalog}
							selected={row.ingredient}
							onselect={(ingredient) => selectIngredient(row.key, ingredient)}
							onproduct={(product) => addProduct(row.key, product)}
						/>

						<div class="mt-3 flex flex-wrap items-end gap-3">
							{#if row.unit === 'piece' && row.ingredient?.piece_weight_g}
								<label class="text-xs font-medium text-zinc-500 dark:text-zinc-400">
									Stück
									<input
										type="number"
										min="0.1"
										step="0.5"
										bind:value={row.pieces}
										class="mt-1 min-h-[44px] w-24 rounded-lg border border-zinc-300 bg-white px-3 py-2 text-base dark:border-zinc-700 dark:bg-zinc-900"
									/>
								</label>
							{:else}
								<label class="text-xs font-medium text-zinc-500 dark:text-zinc-400">
									Menge (g)
									<input
										type="number"
										min="1"
										step="1"
										bind:value={row.amount_g}
										oninput={() => (row.estimated = false)}
										class="mt-1 min-h-[44px] w-24 rounded-lg border border-zinc-300 bg-white px-3 py-2 text-base dark:border-zinc-700 dark:bg-zinc-900"
									/>
								</label>
							{/if}
							{#if row.estimated}
								<span class="mb-2 rounded-full bg-zinc-200 px-2.5 py-1 text-xs font-medium dark:bg-zinc-700">geschätzt</span>
							{/if}

							{#if row.ingredient?.piece_weight_g}
								<!-- SPEC.md section 9.3: unit toggle only with a piece weight. -->
								<div class="flex rounded-lg border border-zinc-300 dark:border-zinc-700">
									<button
										type="button"
										aria-pressed={row.unit === 'g'}
										class="min-h-[44px] rounded-l-lg px-3 py-2 text-sm font-medium {row.unit === 'g'
											? 'bg-amber-600 text-white'
											: 'hover:bg-zinc-100 dark:hover:bg-zinc-800'}"
										onclick={() => setUnit(row.key, 'g')}
									>
										g
									</button>
									<button
										type="button"
										aria-pressed={row.unit === 'piece'}
										class="min-h-[44px] rounded-r-lg px-3 py-2 text-sm font-medium {row.unit === 'piece'
											? 'bg-amber-600 text-white'
											: 'hover:bg-zinc-100 dark:hover:bg-zinc-800'}"
										onclick={() => setUnit(row.key, 'piece')}
									>
										Stück
									</button>
								</div>
								<span class="pb-2 text-xs text-zinc-500 dark:text-zinc-400">
									× {row.pieces} ({Math.round(effectiveAmount(row))} g)
								</span>
							{/if}

							<!-- SPEC.md section 9.3: optional switch. -->
							<label class="ml-auto flex min-h-[44px] items-center gap-2 text-sm font-medium">
								<input
									type="checkbox"
									class="size-5 accent-amber-600"
									checked={row.is_optional}
									onchange={(event) => {
										const checked = (event.currentTarget as HTMLInputElement).checked;
										rows = rows.map((item) =>
											item.key === row.key ? { ...item, is_optional: checked } : item
										);
									}}
								/>
								optional
							</label>
								<div class="flex shrink-0">
									<button
										type="button"
										class="flex size-11 items-center justify-center rounded-lg hover:bg-zinc-100 disabled:opacity-30 dark:hover:bg-zinc-800"
										aria-label="Zutat nach oben"
										disabled={index === 0}
										onclick={() => moveRow(index, -1)}
									>
										<Icon name="expand_less" size={16} />
									</button>
									<button
										type="button"
										class="flex size-11 items-center justify-center rounded-lg hover:bg-zinc-100 disabled:opacity-30 dark:hover:bg-zinc-800"
										aria-label="Zutat nach unten"
										disabled={index === rows.length - 1}
										onclick={() => moveRow(index, 1)}
									>
										<Icon name="expand_more" size={16} />
									</button>
									<button
										type="button"
										class="flex size-11 shrink-0 items-center justify-center rounded-lg text-red-600 hover:bg-red-50 dark:hover:bg-red-950/40"
										aria-label="Zutat entfernen"
										onclick={() => removeRow(row.key)}
									>
										<Icon name="delete" size={16} />
									</button>
								</div>
							</div>
						</li>
				{/each}
			</ul>
			<button
				type="button"
				class="mt-3 flex min-h-[44px] w-full items-center justify-center gap-2 rounded-lg border border-dashed border-zinc-300 px-3 py-2 font-medium text-amber-700 hover:bg-amber-50 dark:border-zinc-700 dark:text-amber-400 dark:hover:bg-amber-950/40"
				onclick={addRow}
			>
				<Icon name="add" size={16} />
				Zutat hinzufügen
			</button>
		</section>

		<!-- Section: steps (SPEC.md section 9.3). -->
		<section class="mb-5 rounded-2xl border border-zinc-200 bg-white p-4 dark:border-zinc-800 dark:bg-zinc-900">
			<h2 class="mb-3 font-semibold">Schritte</h2>
			<ul class="space-y-3">
				{#each steps as step, index (step.key)}
					<li class="rounded-xl border border-zinc-200 p-3 dark:border-zinc-800">
						<div class="flex items-start gap-2">
							<span class="mt-1 flex size-7 shrink-0 items-center justify-center rounded-full bg-amber-600 text-sm font-semibold text-white">
								{index + 1}
							</span>
							<textarea
								bind:value={step.text}
								oninput={autoResize}
								rows="2"
								placeholder="Schrittbeschreibung, z. B. „12 Minuten köcheln lassen“"
								class="min-h-[44px] w-full resize-none overflow-hidden rounded-lg border border-zinc-300 bg-white px-3 py-2 text-base dark:border-zinc-700 dark:bg-zinc-900"
							></textarea>
							<div class="flex shrink-0 flex-col">
								<button
									type="button"
									class="flex size-11 items-center justify-center rounded-lg hover:bg-zinc-100 disabled:opacity-30 dark:hover:bg-zinc-800"
									aria-label="Schritt nach oben"
									disabled={index === 0}
									onclick={() => moveStep(index, -1)}
								>
									<Icon name="expand_less" size={16} />
								</button>
								<button
									type="button"
									class="flex size-11 items-center justify-center rounded-lg hover:bg-zinc-100 disabled:opacity-30 dark:hover:bg-zinc-800"
									aria-label="Schritt nach unten"
									disabled={index === steps.length - 1}
									onclick={() => moveStep(index, 1)}
								>
									<Icon name="expand_more" size={16} />
								</button>
								<button
									type="button"
									class="flex size-11 items-center justify-center rounded-lg text-red-600 hover:bg-red-50 dark:hover:bg-red-950/40"
									aria-label="Schritt entfernen"
									onclick={() => removeStep(step.key)}
								>
									<Icon name="delete" size={16} />
								</button>
							</div>
						</div>

						<!-- Recognised durations preview (SPEC.md section 9.3). -->
						{#if findDurations(step.text).length > 0}
							<ul class="mt-2 ml-9 flex flex-wrap gap-1.5">
								{#each findDurations(step.text) as duration, durationIndex (duration.index + '-' + durationIndex)}
									<li class="inline-flex items-center gap-1 rounded-full bg-amber-500/15 px-2.5 py-1 text-xs font-medium text-amber-800 dark:text-amber-300">
										<Icon name="schedule" size={12} />
										⏱ {duration.label}
									</li>
								{/each}
							</ul>
						{/if}

						<label class="mt-2 ml-9 flex flex-wrap items-center gap-2 text-xs font-medium text-zinc-500 dark:text-zinc-400">
							Dauer (Minuten, optional)
							<input
								type="number"
								min="0.1"
								max="1440"
								step="0.5"
								value={step.duration_seconds === null ? '' : round1(step.duration_seconds / 60)}
								oninput={(event) => {
									const raw = (event.currentTarget as HTMLInputElement).value;
									const minutes = raw === '' ? null : Number(raw.replace(',', '.'));
									steps = steps.map((item) =>
										item.key === step.key
											? {
													...item,
													duration_seconds:
														minutes === null || !Number.isFinite(minutes) || minutes <= 0
															? null
															: Math.round(minutes * 60)
												}
											: item
									);
								}}
								class="min-h-[44px] w-24 rounded-lg border border-zinc-300 bg-white px-3 py-2 text-base dark:border-zinc-700 dark:bg-zinc-900"
							/>
							<button
								type="button"
								class="min-h-[44px] rounded-lg border border-zinc-300 px-3 py-2 font-medium hover:bg-zinc-100 dark:border-zinc-700 dark:hover:bg-zinc-800"
								onclick={() => {
									// Pre-fill from the first recognised time expression.
									const detected = firstDuration(step.text);
									if (!detected) return;
									steps = steps.map((item) =>
										item.key === step.key
											? { ...item, duration_seconds: detected.seconds }
											: item
									);
								}}
							>
								Aus Text übernehmen
							</button>
						</label>
					</li>
				{/each}
			</ul>
			<button
				type="button"
				class="mt-3 flex min-h-[44px] w-full items-center justify-center gap-2 rounded-lg border border-dashed border-zinc-300 px-3 py-2 font-medium text-amber-700 hover:bg-amber-50 dark:border-zinc-700 dark:text-amber-400 dark:hover:bg-amber-950/40"
				onclick={addStep}
			>
				<Icon name="add" size={16} />
				Schritt
			</button>
		</section>

		<!-- Footer (SPEC.md section 9.3), in the BottomStack since 11b: save is
		     disabled without a title and at least one ingredient (section 8).
		     The button sits outside the form, hence form="recipe-form". -->
		<PageActions>
			<p class="min-w-0 flex-1 self-center type-caption text-text-2">
				{#if !valid}
					{#if title.trim().length === 0}
						Titel fehlt.
					{:else if draftBlocked}
						Markierte Zutaten prüfen: bestätigen, zuordnen, Menge ergänzen oder entfernen.
					{:else}
						Mindestens eine Zutat mit Menge nötig.
					{/if}
				{:else}
					{rows.filter((row) => row.ingredient).length} Zutaten · {servings} Portionen
				{/if}
			</p>
			<Button type="submit" write form="recipe-form" disabled={!valid} loading={saving}>Speichern</Button>
		</PageActions>
	</form>
{/if}

<IngredientModal
	open={modalRowKey !== null}
	initialName={rows.find((row) => row.key === modalRowKey)?.importName || modalName}
	initial={modalInitial}
	initialFlags={modalFlags}
	ingredients={catalog}
	onexisting={(ingredient) => {
		if (modalRowKey !== null) selectIngredient(modalRowKey, ingredient);
		modalRowKey = null;
	}}
	onsaved={onIngredientCreated}
	onclose={() => {
		modalRowKey = null;
		modalName = '';
		modalInitial = null;
		modalFlags = [];
	}}
/>
