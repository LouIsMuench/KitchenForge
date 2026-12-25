<script lang="ts">
	/**
	 * SPEC.md section 9.3 recipe editor: a single-page form (no wizard) with the
	 * sticky macro bar, photo, base data, tag chips, ingredient rows and the
	 * numbered steps. Used by both `/rezepte/neu` and `/rezepte/[id]/bearbeiten`.
	 *
	 * Phase 11c: full screen with "Schließen" (11b), a one-row macro bar (E5),
	 * compact ingredient rows with a row menu (E2), the full-screen picker
	 * (E3), NumberField amounts that may be empty (F1), step cards with one
	 * duration chip (E7), and the partial-save fix (E1): once the recipe
	 * exists, its id is kept, so a failed photo upload never leads to a second
	 * recipe; the photo is retried on its own.
	 */

	import { onDestroy, onMount, untrack } from 'svelte';
	import { replaceState } from '$app/navigation';
	import { page } from '$app/state';
	import { canGoBack, replaceTo } from '$lib/stores/shell';
	import Icon from '$lib/components/ui/Icon.svelte';
	import Button from '$lib/components/ui/Button.svelte';
	import Card from '$lib/components/ui/Card.svelte';
	import EmptyState from '$lib/components/ui/EmptyState.svelte';
	import Field from '$lib/components/ui/Field.svelte';
	import LinearProgress from '$lib/components/ui/LinearProgress.svelte';
	import Menu from '$lib/components/ui/Menu.svelte';
	import NumberField from '$lib/components/ui/NumberField.svelte';
	import Skeleton from '$lib/components/ui/Skeleton.svelte';
	import StatusBadge from '$lib/components/ui/StatusBadge.svelte';
	import Stepper from '$lib/components/ui/Stepper.svelte';
	import TopAppBar from '$lib/components/ui/TopAppBar.svelte';
	import PageActions from '$lib/components/PageActions.svelte';
	import UnsavedGuard from '$lib/components/UnsavedGuard.svelte';
	import IngredientPickerScreen from '$lib/components/IngredientPickerScreen.svelte';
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
		onFreshData,
		updateRecipe,
		uploadRecipeImageWithProgress
	} from '$lib/api';
	import { bestHit, nameWithBrand, OffBusyError, productDraft, searchOff, withRetry } from '$lib/foodSearch';
	import { computeMacros, contribution, type MacroLine } from '$lib/macros';
	import { online, pushToast } from '$lib/stores/ui';
	import { blocksSave, draftRow, type DraftRowFields } from '$lib/recipeImport';
	import { saveImage, saveRecipe, type SaveApi } from '$lib/recipeSave';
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

	/** F1: amounts may be empty (null) while typing; empty never means 0. */
	type IngredientRow = Omit<DraftRowFields, 'amount_g'> & {
		key: number;
		amount_g: number | null;
		/** "g" or "piece"; only switchable when the ingredient has a piece weight. */
		unit: 'g' | 'piece';
		pieces: number | null;
	};

	const NOT_IMPORTED = { mark: null, importName: '', estimated: false, imported: false } as const;

	interface StepRow {
		key: number;
		text: string;
		/** Minutes as typed (E7); seconds only on save, so "1,25" never snaps. */
		minutes: number | null;
	}

	// Declared before any `$state` that calls newRow()/newStep() in its
	// initialiser: a `let` read before its declaration throws (temporal dead
	// zone), which left the whole editor blank.
	let keyCounter = 0;
	function nextKey(): number {
		return ++keyCounter;
	}

	/** E1: the recipe's id once it exists on the server (set right after create). */
	let currentId = $state<number | null>(untrack(() => recipeId ?? null));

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
	/** E1: the recipe is saved but the photo step failed; retry on its own. */
	let imageError = $state<string | null>(null);
	let savedRecipe: RecipeDetail | null = null;

	/** Row whose ingredient is being chosen in the full-screen picker (E3). */
	let pickerRowKey = $state<number | null>(null);
	let modalRowKey = $state<number | null>(null);
	/** Text typed into the picker, the new ingredient's starting name. */
	let modalName = $state('');
	/** An Open Food Facts hit with gaps: the form opens pre-filled and flagged. */
	let modalInitial = $state<Partial<IngredientWrite> | null>(null);
	let modalFlags = $state<LabelField[]>([]);
	/** Model notes from an AI import draft (SPEC.md section 6.8). */
	let importNotes = $state<string[]>([]);
	/** Open Food Facts product suggested for an unknown import row, by row key. */
	let suggestions = $state<Record<number, BarcodeProduct>>({});
	/** Row a suggestion is being searched for right now. */
	let suggestingKey = $state<number | null>(null);
	/** Row whose suggestion is being created. */
	let addingKey = $state<number | null>(null);
	/** Bumped per import and on leaving; an older search run then stops. */
	let suggestRun = 0;
	onDestroy(() => suggestRun++);
	/** Rows whose amount field was edited: only then "Menge fehlt" shows. */
	let touched = $state<number[]>([]);

	/**
	 * G12: what the form holds, as a string. The baseline is taken once the
	 * recipe (or the empty form) has loaded; any difference counts as unsaved.
	 * `withImage = false` leaves the photo out (E1: data saved, photo not).
	 */
	function takeSnapshot(withImage: boolean): string {
		return JSON.stringify([
			title,
			description,
			servings,
			tags,
			rows.map((row) => [row.ingredient?.id ?? null, row.amount_g, row.unit, row.pieces, row.is_optional]),
			steps.map((step) => [step.text, step.minutes]),
			withImage && pendingFile !== null,
			withImage && removeExistingImage
		]);
	}
	const snapshot = $derived(takeSnapshot(true));
	let baseline = $state<string | null>(null);
	const dirty = $derived(baseline !== null && snapshot !== baseline);

	function newRow(): IngredientRow {
		return { key: nextKey(), ingredient: null, amount_g: null, unit: 'g', pieces: null, is_optional: false, ...NOT_IMPORTED };
	}

	function newStep(): StepRow {
		return { key: nextKey(), text: '', minutes: null };
	}

	async function load() {
		loading = true;
		loadError = null;
		try {
			catalog = await listIngredients();
			if (recipeId !== undefined) applyRecipe(await getRecipe(recipeId));
		} catch (caught) {
			loadError = caught instanceof ApiError ? caught.message : 'Rezept konnte nicht geladen werden.';
		} finally {
			loading = false;
			baseline = snapshot;
		}
	}

	/** Newer data than the cache showed: never over something already typed. */
	async function refresh() {
		try {
			catalog = await listIngredients();
			if (recipeId === undefined) return;
			const fresh = await getRecipe(recipeId);
			if (dirty || saving || loading || pickerRowKey !== null || modalRowKey !== null) return;
			applyRecipe(fresh);
			baseline = snapshot;
		} catch {
			// The form keeps what it has.
		}
	}

	onMount(() => {
		void load();
		return onFreshData(() => void refresh());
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
						pieces: line.ingredient.piece_weight_g ? round1(line.amount_g / line.ingredient.piece_weight_g) : null,
						is_optional: line.is_optional,
						...NOT_IMPORTED
					}))
				: [newRow()];
		steps =
			recipe.steps.length > 0
				? recipe.steps.map((step) => ({
						key: nextKey(),
						text: step.text,
						minutes: step.duration_seconds === null ? null : round1(step.duration_seconds / 60)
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
							...fields,
							// An imported amount of 0 means "unknown": an empty field, flagged.
							amount_g: fields.amount_g > 0 ? fields.amount_g : null,
							pieces: pieceWeight && fields.amount_g > 0 ? round1(fields.amount_g / pieceWeight) : null
						};
					})
				: [newRow()];
		steps =
			draft.steps.length > 0 ? draft.steps.map((text) => ({ key: nextKey(), text, minutes: null })) : [newStep()];
		void suggestProducts();
	}

	/**
	 * Suggest an Open Food Facts product for each unknown row, one after the
	 * other. Nothing is taken over without "Übernehmen".
	 * shortcut: 5 rows with one retry each, so at most OFF's ~10 searches per
	 * minute; later rows use "Zutat suchen". Raise it with a real rate limiter.
	 */
	async function suggestProducts() {
		const run = ++suggestRun;
		suggestions = {};
		suggestingKey = null;
		const unknown = rows.filter((row) => row.mark === 'unknown').slice(0, 5);
		for (const { key, importName } of unknown) {
			if (!$online) break;
			if (rows.find((row) => row.key === key)?.mark !== 'unknown') continue; // resolved meanwhile
			suggestingKey = key;
			try {
				const { products } = await withRetry(() => searchOff(importName), (e) => e instanceof OffBusyError, {
					delays: [3200]
				});
				if (run !== suggestRun) return;
				const hit = bestHit(importName, products);
				if (hit) suggestions[key] = hit;
			} catch {
				// OFF is busy (often for one request only): "Zutat suchen" on the row still works.
				if (run !== suggestRun) return;
			}
		}
		suggestingKey = null;
	}

	async function acceptSuggestion(key: number) {
		addingKey = key;
		await addProduct(key, suggestions[key]);
		addingKey = null;
	}

	function round1(value: number): number {
		return Math.round(value * 10) / 10;
	}

	function fmt(value: number): string {
		return value.toLocaleString('de-DE', { maximumFractionDigits: 1 });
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
		const current = rows;
		if (debounceTimer) clearTimeout(debounceTimer);
		// SPEC.md section 9.3: 50 ms debounce on every amount/ingredient change.
		debounceTimer = setTimeout(() => {
			debouncedRows = current;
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
			return (row.pieces ?? 0) * row.ingredient.piece_weight_g;
		}
		return row.amount_g ?? 0;
	}

	/* ------------------------------------------------------------ validation */

	const draftBlocked = $derived(rows.some((row) => blocksSave(row, effectiveAmount(row))));
	/** A chosen ingredient without an amount would be dropped on save: block instead. */
	const missingAmount = $derived(rows.filter((row) => row.ingredient !== null && !(effectiveAmount(row) > 0)).length);
	const badDuration = $derived(steps.some((step) => step.minutes !== null && !(step.minutes > 0 && step.minutes <= 1440)));
	const valid = $derived(
		title.trim().length > 0 &&
			rows.some((row) => row.ingredient !== null && effectiveAmount(row) > 0) &&
			!draftBlocked &&
			missingAmount === 0 &&
			!badDuration
	);
	const blockReason = $derived(
		title.trim().length === 0
			? 'Titel fehlt.'
			: draftBlocked
				? 'Markierte Zutaten prüfen: bestätigen, zuordnen oder Menge ergänzen.'
				: missingAmount > 0
					? `Menge fehlt bei ${missingAmount === 1 ? 'einer Zutat' : `${missingAmount} Zutaten`}.`
					: badDuration
						? 'Eine Schrittdauer liegt nicht zwischen 0 und 1440 Minuten.'
						: 'Mindestens eine Zutat mit Menge nötig.'
	);

	/* -------------------------------------------------------- ingredient rows */

	function updateRow(key: number, patch: Partial<IngredientRow>) {
		rows = rows.map((row) => (row.key === key ? { ...row, ...patch } : row));
	}

	function addRow() {
		const row = newRow();
		rows = [...rows, row];
		pickerRowKey = row.key; // a new row starts with choosing its ingredient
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
		rows = rows.map((row) => {
			if (row.key !== key) return row;
			const grams = effectiveAmount(row);
			return {
				...row,
				ingredient,
				mark: null,
				unit: pieceWeight ? row.unit : 'g',
				amount_g: grams > 0 ? Math.round(grams) : row.amount_g,
				pieces: pieceWeight && grams > 0 ? round1(grams / pieceWeight) : null
			};
		});
	}

	function setUnit(key: number, unit: 'g' | 'piece') {
		rows = rows.map((row) => {
			if (row.key !== key) return row;
			const pieceWeight = row.ingredient?.piece_weight_g;
			const grams = effectiveAmount(row);
			if (unit === 'piece' && pieceWeight) return { ...row, unit, pieces: grams > 0 ? round1(grams / pieceWeight) : null };
			if (unit === 'g') return { ...row, unit: 'g', amount_g: grams > 0 ? Math.round(grams) : null };
			return row;
		});
	}

	function rowMenu(row: IngredientRow, index: number) {
		const items: { label: string; icon?: 'scale' | 'check_circle' | 'expand_less' | 'expand_more' | 'delete'; danger?: boolean; onclick: () => void }[] = [];
		if (row.ingredient?.piece_weight_g) {
			items.push(
				row.unit === 'g'
					? { label: 'In Stück angeben', icon: 'scale', onclick: () => setUnit(row.key, 'piece') }
					: { label: 'In Gramm angeben', icon: 'scale', onclick: () => setUnit(row.key, 'g') }
			);
		}
		items.push({
			label: row.is_optional ? 'Nicht mehr optional' : 'Als optional markieren',
			icon: 'check_circle',
			onclick: () => updateRow(row.key, { is_optional: !row.is_optional })
		});
		if (index > 0) items.push({ label: 'Nach oben', icon: 'expand_less', onclick: () => moveRow(index, -1) });
		if (index < rows.length - 1) items.push({ label: 'Nach unten', icon: 'expand_more', onclick: () => moveRow(index, 1) });
		items.push({ label: 'Zutat entfernen', icon: 'delete', danger: true, onclick: () => removeRow(row.key) });
		return items;
	}

	/** The row's second line: optional, grams for a piece amount, kcal. */
	function rowSupporting(row: IngredientRow): string {
		const parts: string[] = [];
		if (row.is_optional) parts.push('optional');
		const grams = effectiveAmount(row);
		if (row.ingredient && grams > 0) {
			if (row.unit === 'piece') parts.push(`${fmt(Math.round(grams))} g`);
			parts.push(`${Math.round(contribution(grams, row.ingredient).kcal).toLocaleString('de-DE')} kcal`);
		}
		return parts.join(' · ');
	}

	/**
	 * An Open Food Facts hit becomes an ingredient right away. Only one with a
	 * missing nutrient (or a failed save) opens the form, so 0 is never saved silently.
	 */
	async function addProduct(key: number, product: BarcodeProduct) {
		const { values, missing } = productDraft(product);
		const name = values.name ?? product.product_name;
		const same = catalog.find(
			(item) => item.barcode === product.barcode || item.name.toLowerCase() === name.toLowerCase()
		);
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

	function stepMenu(step: StepRow, index: number) {
		const items: { label: string; icon?: 'expand_less' | 'expand_more' | 'delete'; danger?: boolean; onclick: () => void }[] = [];
		if (index > 0) items.push({ label: 'Nach oben', icon: 'expand_less', onclick: () => moveStep(index, -1) });
		if (index < steps.length - 1) items.push({ label: 'Nach unten', icon: 'expand_more', onclick: () => moveStep(index, 1) });
		items.push({ label: 'Schritt entfernen', icon: 'delete', danger: true, onclick: () => removeStep(step.key) });
		return items;
	}

	function autoResize(el: HTMLTextAreaElement) {
		const fit = () => {
			el.style.height = 'auto';
			el.style.height = `${el.scrollHeight}px`;
		};
		fit();
		el.addEventListener('input', fit);
		return () => el.removeEventListener('input', fit);
	}

	/* ----------------------------------------------------------------- photo */

	function pickFile(event: Event) {
		const input = event.currentTarget as HTMLInputElement;
		const file = input.files?.[0];
		input.value = '';
		if (!file) return;
		if (file.size > 10 * 1024 * 1024) {
			pushToast('Das Bild darf höchstens 10 MB groß sein.', 'error');
			return;
		}
		if (pendingPreview) URL.revokeObjectURL(pendingPreview);
		pendingFile = file;
		pendingPreview = URL.createObjectURL(file);
		removeExistingImage = imageUrl !== null || removeExistingImage;
		imageUrl = null;
		imageError = null;
	}

	function dropImage() {
		pendingFile = null;
		if (pendingPreview) URL.revokeObjectURL(pendingPreview);
		pendingPreview = null;
		imageUrl = null;
		removeExistingImage = true;
		imageError = null;
	}

	/* ------------------------------------------------------------------ save */

	const api: SaveApi<RecipeWrite, File, RecipeDetail> = {
		create: createRecipe,
		update: updateRecipe,
		deleteImage: deleteRecipeImage,
		uploadImage: (id, file) =>
			uploadRecipeImageWithProgress(id, file, (percent) => {
				uploadProgress = percent;
			})
	};

	function payload(): RecipeWrite {
		return {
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
					duration_seconds: step.minutes !== null && step.minutes > 0 ? Math.round(step.minutes * 60) : null
				}))
		};
	}

	async function save() {
		if (!valid || saving) return;
		saving = true;
		uploadProgress = 0;
		imageError = null;
		try {
			const created = currentId === null;
			const result = await saveRecipe(api, {
				id: currentId,
				payload: payload(),
				file: pendingFile,
				removeImage: removeExistingImage
			});
			// E1: from here on every save updates this recipe.
			currentId = result.recipe.id;
			savedRecipe = result.recipe;
			if (created) replaceState(`/rezepte/${currentId}/bearbeiten`, page.state);
			if (result.imageFailed) return imageFailed(result.error);
			await finish(result.recipe);
		} catch (caught) {
			pushToast(caught instanceof ApiError ? caught.message : 'Speichern fehlgeschlagen.', 'error');
		} finally {
			saving = false;
		}
	}

	/** E1: only the photo step, after the recipe itself was saved. */
	async function retryImage() {
		if (!savedRecipe || saving) return;
		saving = true;
		uploadProgress = 0;
		imageError = null;
		try {
			await saveImage(api, savedRecipe, { file: pendingFile, removeImage: removeExistingImage });
			await finish(savedRecipe);
		} catch (caught) {
			imageFailed(caught);
		} finally {
			saving = false;
		}
	}

	function imageFailed(error: unknown) {
		// The recipe data is saved; only the photo counts as unsaved now.
		baseline = takeSnapshot(false);
		imageError = error instanceof ApiError ? error.message : 'Keine Verbindung zum Server.';
		// The retry sits in place in the photo card (G9); the snackbar only tells.
		pushToast('Rezept gespeichert, Bild nicht hochgeladen.', 'error');
	}

	async function finish(saved: RecipeDetail) {
		const detected = [
			saved.auto_protein_source ? `Proteinquelle ${saved.auto_protein_source}` : null,
			saved.auto_carb_base ? `Basis ${saved.auto_carb_base}` : null
		]
			.filter((value): value is string => value !== null)
			.join(', ');
		// SPEC.md section 9.3: toast after saving, naming what was detected.
		pushToast(detected ? `Gespeichert. Erkannt: ${detected}.` : 'Gespeichert.', 'success');
		pendingFile = null;
		removeExistingImage = false;
		baseline = snapshot; // saved: leaving is no longer a loss (G12)
		// Replace the editor's history entry, so "Zurück" on the detail page
		// does not land in the editor again.
		// TODO(ANNahme): editing opened from the detail page goes back in the
		// history (the detail is the only link to /bearbeiten), so no duplicate
		// detail entry remains.
		if (recipeId !== undefined && canGoBack()) history.back();
		else await replaceTo(`/rezepte/${saved.id}`);
	}
</script>

<!-- Phase 11b (E4): the editor is a full screen with "Schließen"; the
     UnsavedGuard asks only when something changed (G12). -->
<TopAppBar
	title={currentId === null ? 'Neues Rezept' : 'Rezept bearbeiten'}
	back={currentId === null ? '/' : `/rezepte/${currentId}`}
	backIcon="close"
	backLabel="Schließen"
/>
<UnsavedGuard {dirty} />

{#if loading}
	<div class="flex flex-col gap-3" aria-busy="true">
		<Skeleton class="h-12 w-full" />
		<Skeleton class="h-40 w-full rounded-card" />
		<Skeleton class="h-56 w-full rounded-card" />
	</div>
{:else if loadError}
	<EmptyState icon="error" title="Rezept konnte nicht geladen werden" text={loadError}>
		{#snippet action()}<Button variant="tonal" icon="refresh" onclick={load}>Erneut versuchen</Button>{/snippet}
	</EmptyState>
{:else}
	<form
		id="recipe-form"
		class="flex flex-col gap-4"
		onsubmit={(event) => {
			event.preventDefault();
			void save();
		}}
	>
		<!-- SPEC.md section 9.3: the sticky macro bar sits right under the header. -->
		<MacroBar {macros} {servings} />

		{#if recipeId === undefined && currentId === null}
			<RecipeImportCard onresult={applyDraft} />
		{/if}

		{#if importNotes.length > 0}
			<section class="flex gap-3 rounded-card bg-surface-2 p-4" aria-labelledby="notes-title">
				<Icon name="info" class="text-text-2" />
				<div class="min-w-0 flex-1">
					<h2 id="notes-title" class="mb-1 type-title-s text-text">Hinweise zum Import</h2>
					<ul class="list-disc space-y-1 pl-5 type-body-m text-text">
						{#each importNotes as note, index (index)}
							<li>{note}</li>
						{/each}
					</ul>
				</div>
			</section>
		{/if}

		<!-- Section: photo (SPEC.md section 9.3). -->
		<Card>
			<h2 class="mb-3 type-title-s text-text">Foto</h2>
			<div class="overflow-hidden rounded-xl">
				<RecipeImage title={title || 'Neues Rezept'} imageUrl={pendingPreview ?? imageUrl} />
			</div>
			<div class="mt-3 flex flex-wrap gap-2">
				<label
					class="inline-flex min-h-12 cursor-pointer items-center gap-2 rounded-full border border-outline px-5 type-label-l text-primary
						active:bg-surface-2 has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-primary"
				>
					<Icon name={pendingPreview || imageUrl ? 'photo_camera' : 'upload'} size={20} />
					{pendingPreview || imageUrl ? 'Ersetzen' : 'Bild wählen'}
					<input type="file" accept="image/jpeg,image/png,image/webp" class="sr-only" onchange={pickFile} />
				</label>
				{#if pendingPreview || imageUrl}
					<button
						type="button"
						class="inline-flex min-h-12 items-center gap-2 rounded-full px-4 type-label-l text-danger active:bg-surface-2"
						onclick={dropImage}
					>
						<Icon name="delete" size={20} />
						Entfernen
					</button>
				{/if}
			</div>
			{#if imageError}
				<div class="mt-3 flex flex-wrap items-center gap-x-3 gap-y-2 rounded-xl bg-surface-2 p-3" role="alert">
					<p class="flex min-w-0 flex-[1_1_12rem] items-start gap-2 type-body-m text-text">
						<Icon name="error" size={20} class="text-danger" />
						<span>Rezept gespeichert, Bild nicht hochgeladen. {imageError}</span>
					</p>
					<Button variant="tonal" icon="refresh" write loading={saving} onclick={retryImage}>Erneut versuchen</Button>
				</div>
			{:else if saving && pendingFile}
				<div class="mt-3 flex flex-col gap-1">
					<LinearProgress value={uploadProgress} max={100} label="Bild wird hochgeladen" />
					<p class="type-caption text-text-2">Wird als WebP optimiert … <span class="font-num">{uploadProgress}</span> %</p>
				</div>
			{:else}
				<p class="mt-2 type-caption text-text-2">Wird als WebP optimiert (max. 1200 px). JPEG, PNG oder WebP bis 10 MB.</p>
			{/if}
		</Card>

		<!-- Section: base data (SPEC.md section 9.3). -->
		<Card class="flex flex-col gap-4">
			<h2 class="type-title-s text-text">Basis</h2>
			<Field label="Titel" bind:value={title} required maxlength={200} placeholder="z. B. Hähnchen-Reis-Bowl" />
			<label class="flex flex-col gap-1.5">
				<span class="type-label-m text-text-2">Beschreibung</span>
				<textarea
					bind:value={description}
					rows="2"
					placeholder="Kurze Beschreibung"
					class="w-full rounded-xl border border-outline bg-surface px-4 py-3 type-body-l text-text placeholder:text-text-3"
				></textarea>
			</label>
			<div class="flex flex-wrap items-center justify-between gap-2">
				<span class="type-label-m text-text-2">Portionen</span>
				<Stepper label="Portionen" bind:value={servings} min={1} max={100} />
			</div>
		</Card>

		<!-- Section: tags (SPEC.md section 9.3). -->
		<Card>
			<h2 class="mb-3 type-title-s text-text">Tags</h2>
			<TagInput value={tags} onchange={(next) => (tags = next)} />
		</Card>

		<!-- Section: ingredients (SPEC.md section 9.3, compact rows E2). -->
		<Card class="px-2">
			<h2 class="mb-2 px-2 type-title-s text-text">Zutaten</h2>
			<ul class="flex flex-col divide-y divide-border">
				{#each rows as row, index (row.key)}
					{@const name = row.ingredient?.name ?? 'Zutat wählen'}
					{@const missing = row.ingredient !== null && !(effectiveAmount(row) > 0)}
					<li
						class="flex flex-col gap-2 py-2 {row.mark === 'unknown'
							? 'rounded-xl border-l-4 border-danger pl-1'
							: row.mark === 'uncertain'
								? 'rounded-xl border-l-4 border-warning pl-1'
								: ''}"
					>
						{#if row.mark === 'unknown'}
							{@const suggestion = suggestions[row.key]}
							<div class="flex flex-wrap items-center gap-2 px-2">
								<StatusBadge status="bad" label="Unbekannt" />
								<span class="min-w-0 flex-[1_1_8rem] type-body-m text-text">„{row.importName}“</span>
								{#if suggestion}
									<p class="w-full type-body-m text-text">
										Vorschlag: {nameWithBrand(suggestion.product_name, suggestion.brand)}
										<span class="block type-caption text-text-2">{suggestion.kcal_per_100g} kcal/100 g · Open Food Facts</span>
									</p>
									<Button
										variant="tonal"
										icon="check"
										loading={addingKey === row.key}
										disabled={addingKey !== null}
										onclick={() => acceptSuggestion(row.key)}>Übernehmen</Button
									>
									<Button variant="outlined" icon="search" onclick={() => (pickerRowKey = row.key)}>Anderes</Button>
								{:else}
									{#if suggestingKey === row.key}
										<p role="status" class="w-full type-caption text-text-2">Suche Vorschlag bei Open Food Facts …</p>
									{/if}
									<Button variant="tonal" icon="search" onclick={() => (pickerRowKey = row.key)}>Zutat suchen</Button>
									<Button
										variant="outlined"
										icon="add"
										onclick={() => {
											modalName = row.importName;
											modalRowKey = row.key;
										}}>Neue Zutat anlegen</Button
									>
								{/if}
							</div>
						{:else if row.mark === 'uncertain' && row.ingredient}
							<div class="flex flex-wrap items-center gap-2 px-2">
								<StatusBadge status="warn" label="Prüfen" />
								<span class="min-w-0 flex-[1_1_10rem] type-body-m text-text"
									>„{row.importName}“ – meintest du {row.ingredient.name}?</span
								>
								<Button variant="tonal" icon="check" onclick={() => updateRow(row.key, { mark: null })}>Ja</Button>
							</div>
						{/if}
						<div class="flex flex-wrap items-center gap-x-2 gap-y-1">
							<button
								type="button"
								class="flex min-h-14 min-w-0 flex-[1_1_8rem] flex-col justify-center rounded-xl px-2 text-left active:bg-surface-2"
								aria-label="Zutat {index + 1}: {name}, ändern"
								onclick={() => (pickerRowKey = row.key)}
							>
								<span class="flex items-center gap-1 type-body-l {row.ingredient ? 'text-text' : 'text-text-2'}">
									{#if !row.ingredient}<Icon name="search" size={20} />{/if}
									<span class="min-w-0">{name}</span>
								</span>
								{#if row.estimated || rowSupporting(row)}
									<span class="flex flex-wrap items-center gap-x-1 type-caption text-text-2">
										{#if row.estimated}<Icon name="info" size={16} /><span class="text-text">Menge geschätzt</span>{#if rowSupporting(row)}·{/if}{/if}
										{rowSupporting(row)}
									</span>
								{/if}
							</button>
							<div class="ml-auto flex shrink-0 items-center gap-1">
								{#if row.unit === 'piece' && row.ingredient?.piece_weight_g}
									<NumberField
										hideLabel
										label="Menge {name} in Stück"
										bind:value={row.pieces}
										unit="Stk"
										oninput={() => (touched = [...touched, row.key])}
										error={missing && touched.includes(row.key) ? 'Menge fehlt' : null}
										class="w-24"
									/>
								{:else}
									<NumberField
										hideLabel
										label="Menge {name} in Gramm"
										bind:value={row.amount_g}
										unit="g"
										inputmode="numeric"
										oninput={() => {
											row.estimated = false;
											touched = [...touched, row.key];
										}}
										error={missing && touched.includes(row.key) ? 'Menge fehlt' : null}
										class="w-24"
									/>
								{/if}
								<Menu label="Aktionen für {name}" items={rowMenu(row, index)} />
							</div>
						</div>
					</li>
				{/each}
			</ul>
			<Button variant="text" icon="add" class="mt-1 ml-1" onclick={addRow}>Zutat hinzufügen</Button>
		</Card>

		<!-- Section: steps (SPEC.md section 9.3). -->
		<Card class="flex flex-col gap-3">
			<h2 class="type-title-s text-text">Schritte</h2>
			<ol class="flex flex-col gap-3">
				{#each steps as step, index (step.key)}
					{@const detected = findDurations(step.text)}
					<li class="flex flex-col gap-2 rounded-xl border border-border p-3">
						<div class="flex items-start gap-2">
							<span
								class="mt-2 grid size-8 shrink-0 place-items-center rounded-full bg-primary-soft font-num type-label-m text-on-primary-soft"
								aria-hidden="true">{index + 1}</span
							>
							<textarea
								bind:value={step.text}
								{@attach autoResize}
								rows="2"
								aria-label="Schritt {index + 1}"
								placeholder="z. B. „12 Minuten köcheln lassen“"
								class="min-h-12 w-full min-w-0 resize-none overflow-hidden rounded-xl border border-outline bg-surface px-3 py-2.5 type-body-l text-text placeholder:text-text-3"
							></textarea>
							<Menu label="Aktionen für Schritt {index + 1}" items={stepMenu(step, index)} />
						</div>
						<div class="flex flex-wrap items-end gap-2 pl-10">
							<NumberField
								label="Dauer (optional)"
								bind:value={step.minutes}
								unit="Min"
								max={1440}
								class="w-32"
							/>
							{#if detected.length > 0}
								<!-- E7: one chip per recognised time; a tap takes the first as the duration. -->
								{#each detected as duration, i (duration.index + '-' + i)}
									<button
										type="button"
										class="inline-flex min-h-12 items-center gap-1.5 rounded-full bg-surface-2 px-3 type-label-m text-text active:scale-[0.97]"
										aria-label="{duration.label} als Dauer übernehmen"
										onclick={() => (step.minutes = round1(duration.seconds / 60))}
									>
										<Icon name="timer" size={18} />
										<span class="font-num">{duration.label}</span>
									</button>
								{/each}
							{/if}
						</div>
					</li>
				{/each}
			</ol>
			<Button variant="text" icon="add" class="self-start" onclick={addStep}>Schritt hinzufügen</Button>
		</Card>

		<!-- Footer (SPEC.md section 9.3), in the BottomStack since 11b: save is
		     disabled without a title and at least one ingredient (section 8).
		     The button sits outside the form, hence form="recipe-form". -->
		<PageActions>
			<p class="min-w-0 flex-1 self-center type-caption text-text-2">
				{#if valid}
					{@const n = rows.filter((row) => row.ingredient).length}
					<span class="font-num">{n}</span> {n === 1 ? 'Zutat' : 'Zutaten'} ·
					<span class="font-num">{servings}</span> {servings === 1 ? 'Portion' : 'Portionen'}
				{:else}
					{blockReason}
				{/if}
			</p>
			<Button type="submit" write offline form="recipe-form" disabled={!valid} loading={saving}>Speichern</Button>
		</PageActions>
	</form>
{/if}

<IngredientPickerScreen
	open={pickerRowKey !== null}
	ingredients={catalog}
	selected={rows.find((row) => row.key === pickerRowKey)?.ingredient ?? null}
	initialQuery={rows.find((row) => row.key === pickerRowKey)?.importName ?? ''}
	autoSearch={(rows.find((row) => row.key === pickerRowKey)?.mark ?? null) !== null}
	onselect={(ingredient) => {
		if (pickerRowKey !== null) selectIngredient(pickerRowKey, ingredient);
		pickerRowKey = null;
	}}
	oncreate={(typed) => {
		modalName = typed;
		modalRowKey = pickerRowKey;
		pickerRowKey = null;
	}}
	onproduct={(product) => {
		const key = pickerRowKey;
		pickerRowKey = null;
		if (key !== null) void addProduct(key, product);
	}}
	onclose={() => (pickerRowKey = null)}
/>

<IngredientModal
	open={modalRowKey !== null}
	initialName={modalName || rows.find((row) => row.key === modalRowKey)?.importName || ''}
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
