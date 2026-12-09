<script lang="ts">
	import type { MacroValues } from '$lib/types';

	// Phase 11c (U5, G10): macros as dot + letter + number. The macro colour is
	// only the dot (graphic, ≥ 3:1); letter and number stay in text colours.
	interface Props {
		macros: MacroValues;
		/** Inside list cards: no unit, tighter gaps. */
		compact?: boolean;
	}

	let { macros, compact = false }: Props = $props();

	function fmt(value: number): string {
		return value.toLocaleString('de-DE', { minimumFractionDigits: 1, maximumFractionDigits: 1 });
	}

	const items = $derived([
		{ letter: 'P', title: 'Protein', value: macros.protein, dot: 'bg-protein' },
		{ letter: 'K', title: 'Kohlenhydrate', value: macros.carbs, dot: 'bg-carbs' },
		{ letter: 'F', title: 'Fett', value: macros.fat, dot: 'bg-fat' }
	]);
</script>

<ul class="flex flex-wrap {compact ? 'gap-x-3 gap-y-0.5' : 'gap-x-4 gap-y-1'}" aria-label="Makronährstoffe">
	{#each items as item (item.letter)}
		<li class="inline-flex items-center gap-1.5 whitespace-nowrap {compact ? 'type-caption' : 'type-label-m'} text-text-2">
			<span class="size-2 shrink-0 rounded-full {item.dot}" aria-hidden="true"></span>
			<abbr title={item.title} class="no-underline">{item.letter}</abbr>
			<span class="font-num text-text">{fmt(item.value)}{compact ? '' : ' g'}</span>
		</li>
	{/each}
</ul>
