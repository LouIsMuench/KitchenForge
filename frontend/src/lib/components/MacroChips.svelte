<script lang="ts">
	import type { MacroValues } from '$lib/types';

	// SPEC.md section 9.0: protein sky-500, carbs amber-500, fat rose-400.
	interface Props {
		macros: MacroValues;
		/** Chips are smaller inside list cards. */
		compact?: boolean;
	}

	let { macros, compact = false }: Props = $props();

	function fmt(value: number, unit = 'g'): string {
		return `${value.toLocaleString('de-DE', {
			minimumFractionDigits: 1,
			maximumFractionDigits: 1
		})} ${unit}`;
	}

	const chips = $derived([
		{ label: 'P', title: 'Protein', value: fmt(macros.protein), class: 'bg-sky-500/15 text-sky-700 dark:text-sky-300' },
		{
			label: 'K',
			title: 'Kohlenhydrate',
			value: fmt(macros.carbs),
			class: 'bg-amber-500/15 text-amber-700 dark:text-amber-300'
		},
		{ label: 'F', title: 'Fett', value: fmt(macros.fat), class: 'bg-rose-400/15 text-rose-700 dark:text-rose-300' }
	]);
</script>

<ul class="flex flex-wrap gap-1.5" aria-label="Makronährstoffe">
	{#each chips as chip (chip.label)}
		<li
			class="inline-flex items-center gap-1 rounded-full px-2 py-0.5 font-medium {chip.class} {compact
				? 'text-[11px]'
				: 'text-xs'}"
			title={chip.title}
		>
			<span aria-hidden="true" class="font-semibold">{chip.label}</span>
			<span>{chip.value}</span>
		</li>
	{/each}
</ul>
