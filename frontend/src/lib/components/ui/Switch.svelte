<script lang="ts">
	// Phase 11a primitive: an on/off setting, the whole row is the target.
	type Props = { label: string; checked?: boolean; hint?: string; disabled?: boolean; onchange?: (on: boolean) => void };
	let { label, checked = $bindable(false), hint, disabled = false, onchange }: Props = $props();
	const id = $props.id();
</script>

<button
	type="button"
	role="switch"
	aria-checked={checked}
	aria-describedby={hint ? `${id}-note` : undefined}
	{disabled}
	onclick={() => {
		checked = !checked;
		onchange?.(checked);
	}}
	class="flex min-h-14 w-full items-center gap-4 rounded-xl px-1 text-left disabled:opacity-40"
>
	<span class="flex min-w-0 flex-1 flex-col">
		<span class="type-body-l text-text">{label}</span>
		{#if hint}<span id="{id}-note" class="type-caption text-text-3">{hint}</span>{/if}
	</span>
	<span
		class="relative h-8 w-13 shrink-0 rounded-full border-2 transition-colors duration-200 ease-standard
			{checked ? 'border-primary bg-primary' : 'border-outline bg-surface-2'}"
		aria-hidden="true"
	>
		<span
			class="absolute top-1/2 size-5 -translate-y-1/2 rounded-full transition-all duration-200 ease-standard
				{checked ? 'left-[1.375rem] bg-on-primary' : 'left-1 bg-outline'}"
		></span>
	</span>
</button>
