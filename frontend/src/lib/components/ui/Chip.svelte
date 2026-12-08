<script lang="ts">
	import type { IconName } from '$lib/icons';
	import Icon from './Icon.svelte';

	// Phase 11a primitive. filter: toggles (aria-pressed); action: a button;
	// input: a chosen value with its own remove button. Visual 32 px, target 44 px.
	type Props = {
		label: string;
		kind?: 'filter' | 'action' | 'input';
		selected?: boolean;
		icon?: IconName;
		onclick?: () => void;
		onremove?: () => void;
	};
	let { label, kind = 'action', selected = $bindable(false), icon, onclick, onremove }: Props = $props();
	const base = 'inline-flex min-h-11 items-center gap-1.5 rounded-lg px-3 type-label-m transition-colors duration-120';
</script>

{#if kind === 'input'}
	<span class="{base} border border-border bg-surface-2 pr-0 text-text">
		{#if icon}<Icon name={icon} size={18} />{/if}{label}
		<button type="button" class="grid size-11 place-items-center rounded-lg" aria-label="{label} entfernen" onclick={onremove}>
			<Icon name="close" size={18} />
		</button>
	</span>
{:else}
	<button
		type="button"
		aria-pressed={kind === 'filter' ? selected : undefined}
		onclick={() => {
			if (kind === 'filter') selected = !selected;
			onclick?.();
		}}
		class="{base} border {selected
			? 'border-transparent bg-primary-soft text-on-primary-soft'
			: 'border-outline text-text-2 active:bg-surface-2'}"
	>
		{#if kind === 'filter' && selected}<Icon name="check" size={18} />{:else if icon}<Icon name={icon} size={18} />{/if}
		{label}
	</button>
{/if}
