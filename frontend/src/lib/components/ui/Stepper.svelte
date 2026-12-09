<script lang="ts">
	import type { Snippet } from 'svelte';
	import IconButton from './IconButton.svelte';

	// Phase 11a primitive (for D5): − value +, value in DM Mono digits so it
	// does not jump, announced politely. `display` replaces the value with a
	// richer middle (11c detail: "6 Portionen / Rezept für 4 · ×1,5"); `full`
	// spreads the buttons to the edges so the whole control stays one row.
	type Props = {
		label: string;
		value: number;
		min?: number;
		max?: number;
		step?: number;
		unit?: string;
		full?: boolean;
		display?: Snippet;
	};
	let { label, value = $bindable(), min = 1, max = 99, step = 1, unit = '', full = false, display }: Props = $props();
	const set = (v: number) => (value = Math.min(max, Math.max(min, v)));
</script>

<div class="{full ? 'flex w-full' : 'inline-flex'} items-center gap-1" role="group" aria-label={label}>
	<IconButton icon="remove" label="{label} verringern" variant="tonal" disabled={value <= min} onclick={() => set(value - step)} />
	<output class="{full ? 'min-w-0 flex-1' : 'min-w-16'} text-center" aria-live="polite">
		{#if display}
			{@render display()}
		{:else}
			<span class="font-num type-title-m">{value}</span>{#if unit}<span class="ml-1 type-body-m text-text-2">{unit}</span>{/if}
		{/if}
	</output>
	<IconButton icon="add" label="{label} erhöhen" variant="tonal" disabled={value >= max} onclick={() => set(value + step)} />
</div>
