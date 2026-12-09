<script lang="ts">
	import type { Snippet } from 'svelte';
	import Field from '$lib/components/ui/Field.svelte';
	import Icon from '$lib/components/ui/Icon.svelte';
	import NumberField from '$lib/components/ui/NumberField.svelte';
	import Select from '$lib/components/ui/Select.svelte';
	import Switch from '$lib/components/ui/Switch.svelte';
	import type { FreezerSuitability, IngredientDraft, LabelField } from '$lib/types';

	// SPEC.md section 9.8 / 9.3: every Ingredient field is editable here.
	// Phase 11e (F1, F2): four sections (Basis, Nährwerte pro 100 g, Stück,
	// Haltbarkeit) with NumberField: a cleared value stays empty (null) instead
	// of snapping to 0, and the modal refuses to save an empty nutrient.
	interface Props {
		value: IngredientDraft;
		onchange: (value: IngredientDraft) => void;
		/**
		 * CHANGES.md C2: why the camera scanner is unavailable (no Chrome, no
		 * HTTPS/Tailscale, no camera). Shown under the barcode field so the
		 * form explains why the scanner button is disabled.
		 */
		barcodeHint?: string | null;
		/** Fields read from a label photo or missing online: "Bitte prüfen" (SPEC 6.7). */
		flags?: LabelField[];
		/** Save was tried: empty required fields show their error. */
		showErrors?: boolean;
		/** Rendered under the name field (the online search, SPEC 9.8). */
		afterName?: Snippet;
	}

	let { value, onchange, barcodeHint = null, flags = [], showErrors = false, afterName }: Props = $props();

	function patch(changes: Partial<IngredientDraft>) {
		onchange({ ...value, ...changes });
	}

	const NUTRIENTS: { key: Exclude<LabelField, 'name'>; label: string; unit: string }[] = [
		{ key: 'kcal_per_100g', label: 'Energie', unit: 'kcal' },
		{ key: 'protein_per_100g', label: 'Protein', unit: 'g' },
		{ key: 'carbs_per_100g', label: 'Kohlenhydrate', unit: 'g' },
		{ key: 'fat_per_100g', label: 'Fett', unit: 'g' }
	];

	const SUITABILITY_OPTIONS = [
		{ value: '', label: 'Keine Angabe' },
		{ value: 'green', label: 'Gut einfrierbar' },
		{ value: 'yellow', label: 'Bedingt einfrierbar' },
		{ value: 'red', label: 'Nicht einfrieren' }
	];
</script>

{#snippet flag(field: LabelField)}
	{#if flags.includes(field)}
		<p class="mt-1 flex items-center gap-1 type-caption text-warning">
			<Icon name="warning" size={16} filled class="shrink-0" />Bitte prüfen
		</p>
	{/if}
{/snippet}

{#snippet heading(text: string)}
	<h3 class="type-title-s text-text">{text}</h3>
{/snippet}

<div class="flex flex-col gap-6">
	<section class="flex flex-col gap-3" aria-label="Basis">
		{@render heading('Basis')}
		<div>
			<Field
				label="Name"
				required
				value={value.name}
				oninput={(event) => patch({ name: event.currentTarget.value })}
				placeholder="z. B. Hähnchenbrust, roh"
				autocomplete="off"
				error={showErrors && !value.name.trim() ? 'Bitte einen Namen eingeben.' : null}
			/>
			{@render flag('name')}
		</div>
		{@render afterName?.()}
	</section>

	<section class="flex flex-col gap-3" aria-label="Nährwerte pro 100 g">
		{@render heading('Nährwerte pro 100 g')}
		<div class="grid grid-cols-2 gap-3">
			{#each NUTRIENTS as nutrient (nutrient.key)}
				<div class="min-w-0">
					<NumberField
						label={nutrient.label}
						unit={nutrient.unit}
						min={0}
						error={showErrors && value[nutrient.key] === null ? 'Pflichtfeld' : null}
						bind:value={
							() => value[nutrient.key],
							(v) => patch({ [nutrient.key]: v })
						}
					/>
					{@render flag(nutrient.key)}
				</div>
			{/each}
		</div>
	</section>

	<section class="flex flex-col gap-3" aria-label="Stück">
		{@render heading('Stück')}
		<NumberField
			label="Stückgewicht"
			unit="g"
			inputmode="numeric"
			min={0}
			placeholder="z. B. 55 bei Ei (M)"
			hint="Optional. Erlaubt Mengen in Stück."
			bind:value={() => value.piece_weight_g ?? null, (v) => patch({ piece_weight_g: v })}
		/>
	</section>

	<section class="flex flex-col gap-3" aria-label="Haltbarkeit">
		{@render heading('Haltbarkeit')}
		<div class="grid grid-cols-2 gap-3">
			<NumberField
				label="Kühlschrank"
				unit="Tage"
				inputmode="numeric"
				min={0}
				bind:value={() => value.shelf_life_fridge_days ?? null, (v) => patch({ shelf_life_fridge_days: v })}
			/>
			<NumberField
				label="Tiefkühler"
				unit="Mon."
				inputmode="numeric"
				min={0}
				bind:value={() => value.shelf_life_freezer_months ?? null, (v) => patch({ shelf_life_freezer_months: v })}
			/>
		</div>
		<Select
			label="Gefrier-Eignung"
			options={SUITABILITY_OPTIONS}
			value={value.freezer_suitability ?? ''}
			onchange={(event) =>
				patch({ freezer_suitability: (event.currentTarget.value || null) as FreezerSuitability | null })}
		/>
	</section>

	<section class="flex flex-col gap-1" aria-label="Eigenschaften">
		{@render heading('Eigenschaften')}
		<Switch
			label="Grundzutat"
			hint="Salz, Öl, Mehl … zählen im Vorrat immer als vorhanden."
			checked={value.is_staple ?? false}
			onchange={(on) => patch({ is_staple: on })}
		/>
		<Switch
			label="Kohlenhydrat-Basis"
			hint="Reis, Pasta, Kartoffeln … benennen die Basis eines Rezepts."
			checked={value.is_carb_base ?? false}
			onchange={(on) => patch({ is_carb_base: on })}
		/>
		<Field
			class="mt-2"
			label="Barcode (optional)"
			inputmode="numeric"
			autocomplete="off"
			placeholder="z. B. 4001234567890"
			value={value.barcode ?? ''}
			oninput={(event) => patch({ barcode: event.currentTarget.value.trim() || null })}
			hint={barcodeHint ?? undefined}
		/>
	</section>
</div>
