<script lang="ts">
	import Icon from '$lib/components/ui/Icon.svelte';
	import Button from '$lib/components/ui/Button.svelte';
	import Sheet from '$lib/components/ui/Sheet.svelte';
	import IngredientForm from '$lib/components/IngredientForm.svelte';
	import LabelPhotoModal from '$lib/components/LabelPhotoModal.svelte';
	import OffSearchResults from '$lib/components/OffSearchResults.svelte';
	import { ApiError, createIngredient, getAiSettings, updateIngredient } from '$lib/api';
	import { labelDraft, productDraft } from '$lib/foodSearch';
	import { pushToast } from '$lib/stores/ui';
	import type { BarcodeProduct, Ingredient, IngredientWrite, LabelField, LabelReading } from '$lib/types';

	// Shared create/edit dialog for the ingredients screen (SPEC.md section 9.8)
	// and the editor's "+ Neue Zutat anlegen" option (SPEC.md section 9.3).
	// Pass `ingredient` to edit; leave it null to create. Since 11b a Sheet
	// (F3): focus trap, Esc, back button, and the save bar fixed at its foot.
	interface Props {
		open: boolean;
		ingredient?: Ingredient | null;
		/** Pre-fills the name field on create (e.g. a barcode result, phase 5). */
		initialName?: string;
		/** Pre-fills further fields on create, e.g. the nutrition of a scan. */
		initial?: Partial<IngredientWrite> | null;
		/** Fields of `initial` to flag "Bitte prüfen" (values OFF lacked). */
		initialFlags?: LabelField[];
		/** CHANGES.md C2: why the scanner is disabled, shown in the form. */
		barcodeHint?: string | null;
		/** The catalog: online hits already in it open the existing ingredient. */
		ingredients?: Ingredient[];
		/** An online hit is already in the catalog (SPEC.md section 9.8). */
		onexisting?: (ingredient: Ingredient) => void;
		/** Open "Nährwerttabelle fotografieren" right away (scanner miss). */
		startWithPhoto?: boolean;
		onsaved: (ingredient: Ingredient) => void;
		onclose: () => void;
	}

	let {
		open,
		ingredient = null,
		initialName = '',
		initial = null,
		initialFlags = [],
		barcodeHint = null,
		ingredients = [],
		onexisting,
		startWithPhoto = false,
		onsaved,
		onclose
	}: Props = $props();

	/** Host of the configured AI provider; empty while AI is not set up. */
	let aiHost = $state('');
	let labelOpen = $state(false);
	let flags = $state<LabelField[]>([]);
	/** Set after a label photo: the "compare before saving" notice and its hints. */
	let photoHints = $state<string[] | null>(null);
	/** The values came from an online hit: no point offering the search again. */
	let fromOnline = $state(false);

	let form = $state<IngredientWrite>(blank());
	let saving = $state(false);
	let error = $state<string | null>(null);

	function blank(name = ''): IngredientWrite {
		return {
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
			barcode: null
		};
	}

	// Reset on each open so a previous draft never leaks into the next edit.
	$effect(() => {
		if (!open) return;
		form = ingredient
			? {
					name: ingredient.name,
					kcal_per_100g: ingredient.kcal_per_100g,
					protein_per_100g: ingredient.protein_per_100g,
					carbs_per_100g: ingredient.carbs_per_100g,
					fat_per_100g: ingredient.fat_per_100g,
					piece_weight_g: ingredient.piece_weight_g,
					shelf_life_fridge_days: ingredient.shelf_life_fridge_days,
					shelf_life_freezer_months: ingredient.shelf_life_freezer_months,
					freezer_suitability: ingredient.freezer_suitability,
					is_staple: ingredient.is_staple,
					is_carb_base: ingredient.is_carb_base,
					barcode: ingredient.barcode
				}
			: { ...blank(initialName), ...(initial ?? {}) };
		error = null;
		flags = ingredient ? [] : [...initialFlags];
		photoHints = null;
		// A hit or a scan brings name *and* barcode; a scanner miss only the code.
		fromOnline = !ingredient && !!(initial?.name && initial?.barcode);
		labelOpen = false;
		if (!ingredient) void loadAi();
	});

	async function loadAi() {
		try {
			const settings = await getAiSettings();
			aiHost = settings.key_set && settings.model ? new URL(settings.base_url).host : '';
		} catch {
			aiHost = ''; // no AI: the photo button stays hidden
		}
		if (aiHost && startWithPhoto && open) labelOpen = true;
	}

	function fromProduct(product: BarcodeProduct) {
		const { values, missing } = productDraft(product);
		form = { ...form, ...values };
		flags = missing;
		photoHints = null;
		fromOnline = true;
	}

	function fromLabel(reading: LabelReading) {
		const draft = labelDraft(reading);
		form = { ...form, ...draft };
		// A field OFF lacked stays flagged unless the photo read it.
		const stillMissing = flags.filter((field) => !(field in draft));
		flags = [...new Set([...stillMissing, ...reading.uncertain])];
		photoHints = reading.hints;
	}

	/** The parent switches to that ingredient (edit it or select it). */
	function existing(found: Ingredient) {
		onexisting?.(found);
	}

	const valid = $derived(form.name.trim().length > 0);
	const editing = $derived(ingredient !== null);

	const formId = $props.id();

	async function submit(event: SubmitEvent) {
		event.preventDefault();
		if (!valid || saving) return;
		saving = true;
		error = null;
		try {
			const cleaned: IngredientWrite = { ...form, name: form.name.trim() };
			const saved = ingredient
				? await updateIngredient(ingredient.id, cleaned)
				: await createIngredient(cleaned);
			pushToast(`Zutat „${saved.name}“ ${editing ? 'aktualisiert' : 'angelegt'}.`, 'success');
			onsaved(saved);
			onclose();
		} catch (caught) {
			// A 409 means the name is already taken (case-insensitive).
			error = caught instanceof ApiError ? caught.message : 'Speichern fehlgeschlagen.';
		} finally {
			saving = false;
		}
	}
</script>

<Sheet open={open} title={editing ? 'Zutat bearbeiten' : 'Neue Zutat'} dismissable={false} {onclose}>
	{#if open}
	<form id="{formId}" onsubmit={submit} class="space-y-4">
		{#if !editing && aiHost}
			<button
				type="button"
				class="flex min-h-[44px] w-full items-center justify-center gap-2 rounded-lg border border-zinc-300 px-4 py-2.5 text-sm font-medium hover:bg-zinc-100 dark:border-zinc-700 dark:hover:bg-zinc-800"
				onclick={() => (labelOpen = true)}
			>
				<Icon name="photo_camera" size={18} />
				Nährwerttabelle fotografieren
			</button>
		{/if}
		{#if photoHints}
			<div class="space-y-1 rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-900 dark:bg-amber-950/50 dark:text-amber-200" role="status">
				<p>Aus deinem Foto gelesen. Vergleiche mit dem Etikett, bevor du speicherst.</p>
				{#each photoHints as hint (hint)}<p>{hint}</p>{/each}
			</div>
		{/if}
		<IngredientForm value={form} onchange={(next) => (form = next)} {barcodeHint} {flags}>
			{#snippet afterName()}
				{#if !editing && !fromOnline}
					<OffSearchResults query={form.name} {ingredients} onpick={fromProduct} onexisting={existing} />
				{/if}
			{/snippet}
		</IngredientForm>

		{#if error}
			<p class="rounded-lg bg-red-50 px-3 py-2 text-sm font-medium text-red-700 dark:bg-red-950/50 dark:text-red-300">
				{error}
			</p>
		{/if}
		</form>
	{/if}
	{#snippet actions()}
		<Button variant="text" onclick={onclose}>Abbrechen</Button>
		<Button type="submit" write form={formId} disabled={!valid} loading={saving}>{editing ? 'Speichern' : 'Zutat anlegen'}</Button>
	{/snippet}
</Sheet>

<LabelPhotoModal
	open={labelOpen}
	provider={aiHost}
	onresult={fromLabel}
	onmanual={() => undefined}
	onclose={() => (labelOpen = false)}
/>
