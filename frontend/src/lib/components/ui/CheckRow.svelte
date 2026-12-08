<script lang="ts">
	import type { Snippet } from 'svelte';
	import Icon from './Icon.svelte';

	// Phase 11a primitive (fixes D3): a native checkbox whose whole row is the
	// tap target; the visible mark is an icon, the input stays for a11y.
	type Props = { checked?: boolean; label: string; supporting?: string; trailing?: Snippet; disabled?: boolean };
	let { checked = $bindable(false), label, supporting, trailing, disabled = false }: Props = $props();
</script>

<label
	class="flex min-h-14 cursor-pointer items-center gap-3 rounded-xl px-2 py-2 has-focus-visible:outline-2
		has-focus-visible:outline-primary has-disabled:opacity-40 active:bg-surface-2"
>
	<input type="checkbox" class="sr-only" bind:checked {disabled} />
	<Icon
		name={checked ? 'check_circle' : 'radio_button_unchecked'}
		filled={checked}
		class={checked ? 'text-primary' : 'text-outline'}
	/>
	<span class="flex min-w-0 flex-1 flex-col">
		<span class="type-body-l {checked ? 'text-text-3 line-through' : 'text-text'}">{label}</span>
		{#if supporting}<span class="type-body-m text-text-2">{supporting}</span>{/if}
	</span>
	{#if trailing}{@render trailing()}{/if}
</label>
