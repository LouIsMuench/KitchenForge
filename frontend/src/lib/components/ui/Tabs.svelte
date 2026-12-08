<script lang="ts" generics="T extends string">
	import type { Snippet } from 'svelte';

	// Phase 11a primitive: ARIA tabs with roving focus (arrow keys, Home, End).
	// The active panel is the children snippet; it gets the tabpanel role.
	type Props = { label: string; value: T; tabs: { value: T; label: string; count?: number }[]; children: Snippet };
	let { label, value = $bindable(), tabs, children }: Props = $props();
	const id = $props.id();
	let list: HTMLElement;

	function onkeydown(event: KeyboardEvent) {
		const i = tabs.findIndex((t) => t.value === value);
		const next = { ArrowRight: i + 1, ArrowLeft: i - 1, Home: 0, End: tabs.length - 1 }[event.key];
		if (next === undefined) return;
		event.preventDefault();
		value = tabs[(next + tabs.length) % tabs.length].value;
		queueMicrotask(() => list.querySelector<HTMLElement>('[aria-selected="true"]')?.focus());
	}
</script>

<div bind:this={list} role="tablist" aria-label={label} tabindex="-1" class="flex border-b border-border" {onkeydown}>
	{#each tabs as tab (tab.value)}
		<button
			type="button"
			role="tab"
			id="{id}-{tab.value}"
			aria-selected={value === tab.value}
			aria-controls="{id}-panel"
			tabindex={value === tab.value ? 0 : -1}
			onclick={() => (value = tab.value)}
			class="relative min-h-12 min-w-0 flex-1 px-3 type-label-l text-text-2 aria-selected:text-primary"
		>
			{tab.label}{#if tab.count != null}<span class="ml-1 font-num type-caption">({tab.count})</span>{/if}
			{#if value === tab.value}<span class="absolute inset-x-3 bottom-0 h-[3px] rounded-t-full bg-primary"></span>{/if}
		</button>
	{/each}
</div>
<div role="tabpanel" id="{id}-panel" aria-labelledby="{id}-{value}" tabindex="-1" class="outline-none">
	{@render children()}
</div>
