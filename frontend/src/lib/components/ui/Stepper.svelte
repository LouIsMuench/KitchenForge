<script lang="ts">
	import IconButton from './IconButton.svelte';

	// Phase 11a primitive (for D5): − value +, value in DM Mono digits so it
	// does not jump, announced politely.
	type Props = { label: string; value: number; min?: number; max?: number; step?: number; unit?: string };
	let { label, value = $bindable(), min = 1, max = 99, step = 1, unit = '' }: Props = $props();
	const set = (v: number) => (value = Math.min(max, Math.max(min, v)));
</script>

<div class="inline-flex items-center gap-1" role="group" aria-label={label}>
	<IconButton icon="remove" label="{label} verringern" variant="tonal" disabled={value <= min} onclick={() => set(value - step)} />
	<output class="min-w-16 text-center" aria-live="polite">
		<span class="font-num type-title-m">{value}</span>{#if unit}<span class="ml-1 type-body-m text-text-2">{unit}</span>{/if}
	</output>
	<IconButton icon="add" label="{label} erhöhen" variant="tonal" disabled={value >= max} onclick={() => set(value + step)} />
</div>
