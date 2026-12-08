<script lang="ts">
	// Phase 11a primitive: a determinate progress bar (cooking steps, portions).
	let { value, max = 1, label }: { value: number; max?: number; label: string } = $props();
	const pct = $derived(max > 0 ? Math.min(100, Math.max(0, (value / max) * 100)) : 0);
</script>

<div
	role="progressbar"
	aria-label={label}
	aria-valuemin={0}
	aria-valuemax={max}
	aria-valuenow={value}
	class="h-1.5 w-full overflow-hidden rounded-full bg-surface-2"
>
	<div class="h-full rounded-full bg-primary transition-[width] duration-300 ease-standard" style:width="{pct}%"></div>
</div>
