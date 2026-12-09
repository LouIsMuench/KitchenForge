<script lang="ts">
	import type { Macros } from '$lib/types';

	// SPEC.md section 9.3, phase 11c (E5): sticky under the app bar, one row:
	// kcal per portion large, P/K/F compact. A tap switches to the whole
	// recipe and back (aria-pressed), so both values from §9.3 stay reachable.
	interface Props {
		macros: Macros;
		servings: number;
	}

	let { macros, servings }: Props = $props();
	let total = $state(false);
	const shown = $derived(total ? macros.total : macros.per_serving);

	function fmt(value: number): string {
		return value.toLocaleString('de-DE', { minimumFractionDigits: 1, maximumFractionDigits: 1 });
	}
</script>

<div
	class="sticky top-[calc(env(safe-area-inset-top)+4rem)] z-sticky -mx-4 mb-4 border-b border-border bg-bg/95 px-4 py-1 backdrop-blur"
>
	<button
		type="button"
		aria-pressed={total}
		class="flex min-h-12 w-full items-center gap-3 rounded-xl text-left active:bg-surface-2"
		onclick={() => (total = !total)}
	>
		<span class="flex shrink-0 items-baseline gap-1 whitespace-nowrap" aria-live="polite">
			<span class="font-num type-title-m text-text">{shown.kcal.toLocaleString('de-DE')}</span>
			<span class="type-caption text-text-2">{total ? 'kcal gesamt' : 'kcal/Portion'}</span>
		</span>
		<span class="flex min-w-0 flex-1 flex-wrap justify-end gap-x-2.5 type-caption text-text-2">
			<span class="whitespace-nowrap"><span class="mr-1 inline-block size-2 rounded-full bg-protein"></span>P <span class="font-num text-text">{fmt(shown.protein)}</span></span>
			<span class="whitespace-nowrap"><span class="mr-1 inline-block size-2 rounded-full bg-carbs"></span>K <span class="font-num text-text">{fmt(shown.carbs)}</span></span>
			<span class="whitespace-nowrap"><span class="mr-1 inline-block size-2 rounded-full bg-fat"></span>F <span class="font-num text-text">{fmt(shown.fat)}</span></span>
		</span>
		<span class="sr-only">{total ? `Werte für alle ${servings} Portionen, tippen für pro Portion` : 'Werte pro Portion, tippen für gesamt'}</span>
	</button>
</div>
