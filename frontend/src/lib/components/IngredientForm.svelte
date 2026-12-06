<script lang="ts">
	import type { Snippet } from 'svelte';
	import { Info, Snowflake, Thermometer } from 'lucide-svelte';
	import type { FreezerSuitability, IngredientWrite, LabelField } from '$lib/types';

	// SPEC.md section 9.8 / 9.3 modal: every Ingredient field is editable here.
	// Shared by the ingredients screen and the editor's "new ingredient" modal so
	// the two never drift apart.
	interface Props {
		value: IngredientWrite;
		onchange: (value: IngredientWrite) => void;
		/** Hides the barcode hint row when the form is embedded in a modal. */
		compact?: boolean;
		/**
		 * CHANGES.md C2: why the camera scanner is unavailable (no Chrome, no
		 * HTTPS/Tailscale, no camera). Shown under the barcode field so the
		 * modal explains why the button on this screen is disabled.
		 */
		barcodeHint?: string | null;
		/** Fields read from a label photo that need a second look (SPEC 6.7). */
		flags?: LabelField[];
		/** Rendered under the name field (the online search, SPEC 9.8). */
		afterName?: Snippet;
	}

	let { value, onchange, compact = false, barcodeHint = null, flags = [], afterName }: Props = $props();

	function patch(changes: Partial<IngredientWrite>) {
		onchange({ ...value, ...changes });
	}

	/** number inputs hand back strings; empty means "not set". */
	function numberOrNull(raw: string): number | null {
		if (raw === '') return null;
		const parsed = Number(raw.replace(',', '.'));
		return Number.isFinite(parsed) ? parsed : null;
	}

	const suitabilityOptions: { value: FreezerSuitability; label: string }[] = [
		{ value: 'green', label: 'grün – gut geeignet' },
		{ value: 'yellow', label: 'gelb – bedingt geeignet' },
		{ value: 'red', label: 'rot – nicht geeignet' }
	];

	const inputClass =
		'min-h-[44px] w-full rounded-lg border border-zinc-300 bg-white px-3 py-2 text-base dark:border-zinc-700 dark:bg-zinc-900';
	const labelClass = 'block text-xs font-medium text-zinc-500 dark:text-zinc-400';
</script>

{#snippet flag(field: LabelField)}
	{#if flags.includes(field)}
		<span class="mt-1 flex items-center gap-1 text-xs font-medium text-amber-800 dark:text-amber-300">
			<Info size={14} class="shrink-0" aria-hidden="true" />
			Bitte prüfen
		</span>
	{/if}
{/snippet}

<div class="space-y-4">
	<label class={labelClass}>
		Name *
		<input
			type="text"
			class="{inputClass} mt-1"
			required
			bind:value={value.name}
			oninput={(event) => patch({ name: (event.currentTarget as HTMLInputElement).value })}
			placeholder="z. B. Hähnchenbrust, roh"
		/>
		{@render flag('name')}
	</label>
	{@render afterName?.()}

	<fieldset>
		<legend class="mb-2 text-xs font-medium text-zinc-500 dark:text-zinc-400">
			Nährwerte pro 100 g *
		</legend>
		<div class="grid grid-cols-2 gap-3">
			<label class={labelClass}>
				kcal
				<input
					type="number"
					step="1"
					min="0"
					class="{inputClass} mt-1"
					value={value.kcal_per_100g}
					oninput={(event) => patch({ kcal_per_100g: numberOrNull((event.currentTarget as HTMLInputElement).value) ?? 0 })}
				/>
				{@render flag('kcal_per_100g')}
			</label>
			<label class={labelClass}>
				Protein (g)
				<input
					type="number"
					step="0.1"
					min="0"
					class="{inputClass} mt-1"
					value={value.protein_per_100g}
					oninput={(event) => patch({ protein_per_100g: numberOrNull((event.currentTarget as HTMLInputElement).value) ?? 0 })}
				/>
				{@render flag('protein_per_100g')}
			</label>
			<label class={labelClass}>
				Kohlenhydrate (g)
				<input
					type="number"
					step="0.1"
					min="0"
					class="{inputClass} mt-1"
					value={value.carbs_per_100g}
					oninput={(event) => patch({ carbs_per_100g: numberOrNull((event.currentTarget as HTMLInputElement).value) ?? 0 })}
				/>
				{@render flag('carbs_per_100g')}
			</label>
			<label class={labelClass}>
				Fett (g)
				<input
					type="number"
					step="0.1"
					min="0"
					class="{inputClass} mt-1"
					value={value.fat_per_100g}
					oninput={(event) => patch({ fat_per_100g: numberOrNull((event.currentTarget as HTMLInputElement).value) ?? 0 })}
				/>
				{@render flag('fat_per_100g')}
			</label>
		</div>
	</fieldset>

	<label class={labelClass}>
		Stückgewicht (g) – optional, erlaubt die Eingabe in Stück
		<input
			type="number"
			step="1"
			min="0"
			class="{inputClass} mt-1"
			value={value.piece_weight_g ?? ''}
			oninput={(event) => patch({ piece_weight_g: numberOrNull((event.currentTarget as HTMLInputElement).value) })}
			placeholder="z. B. 55 bei Ei (M)"
		/>
	</label>

	<div class="grid grid-cols-2 gap-3">
		<label class={labelClass}>
			<span class="inline-flex items-center gap-1">
				<Thermometer size={12} aria-hidden="true" />
				Haltbar Kühlschrank (Tage)
			</span>
			<input
				type="number"
				step="1"
				min="0"
				class="{inputClass} mt-1"
				value={value.shelf_life_fridge_days ?? ''}
				oninput={(event) => patch({ shelf_life_fridge_days: numberOrNull((event.currentTarget as HTMLInputElement).value) })}
			/>
		</label>
		<label class={labelClass}>
			<span class="inline-flex items-center gap-1">
				<Snowflake size={12} aria-hidden="true" />
				Haltbar TK (Monate)
			</span>
			<input
				type="number"
				step="1"
				min="0"
				class="{inputClass} mt-1"
				value={value.shelf_life_freezer_months ?? ''}
				oninput={(event) => patch({ shelf_life_freezer_months: numberOrNull((event.currentTarget as HTMLInputElement).value) })}
			/>
		</label>
	</div>

	<label class={labelClass}>
		Gefrier-Eignung
		<select
			class="{inputClass} mt-1"
			value={value.freezer_suitability ?? ''}
			onchange={(event) =>
				patch({
					freezer_suitability: ((event.currentTarget as HTMLSelectElement).value ||
						null) as FreezerSuitability | null
				})}
		>
			<option value="">nicht angegeben</option>
			{#each suitabilityOptions as option (option.value)}
				<option value={option.value}>{option.label}</option>
			{/each}
		</select>
	</label>

	{#if !compact}
		<label class={labelClass}>
			Barcode (optional)
			<input
				type="text"
				class="{inputClass} mt-1"
				bind:value={value.barcode}
				oninput={(event) => patch({ barcode: (event.currentTarget as HTMLInputElement).value })}
				placeholder="z. B. 4001234567890"
			/>
		</label>
		{#if barcodeHint}
			<!-- CHANGES.md C2: the disabled scanner explains itself here too. -->
			<p class="rounded-lg bg-sky-500/10 px-3 py-2 text-xs text-sky-800 dark:text-sky-300">
				{barcodeHint}
			</p>
		{/if}
	{/if}

	<div class="flex flex-wrap gap-4">
		<label class="flex min-h-[44px] items-center gap-2 text-sm font-medium">
			<input
				type="checkbox"
				class="size-5 accent-amber-600"
				checked={value.is_staple ?? false}
				onchange={(event) => patch({ is_staple: (event.currentTarget as HTMLInputElement).checked })}
			/>
			Grundzutat (Salz, Öl, Mehl, ...)
		</label>
		<label class="flex min-h-[44px] items-center gap-2 text-sm font-medium">
			<input
				type="checkbox"
				class="size-5 accent-amber-600"
				checked={value.is_carb_base ?? false}
				onchange={(event) => patch({ is_carb_base: (event.currentTarget as HTMLInputElement).checked })}
			/>
			Kohlenhydrat-Basis
		</label>
	</div>
</div>
