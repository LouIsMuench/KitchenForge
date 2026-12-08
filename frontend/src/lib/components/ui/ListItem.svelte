<script lang="ts">
	import type { Snippet } from 'svelte';
	import type { IconName } from '$lib/icons';
	import Icon from './Icon.svelte';

	// Phase 11a primitive: one row. With `href` the row is a link, with
	// `onclick` a button; trailing controls stay separate targets.
	type Props = {
		headline: string;
		supporting?: string;
		icon?: IconName;
		leading?: Snippet;
		trailing?: Snippet;
		href?: string;
		onclick?: () => void;
		chevron?: boolean;
	};
	let { headline, supporting, icon, leading, trailing, href, onclick, chevron = !!href }: Props = $props();
	const cls = 'flex min-h-14 min-w-0 flex-1 items-center gap-4 rounded-xl px-2 py-2 text-left active:bg-surface-2';
</script>

{#snippet body()}
	{#if leading}{@render leading()}{:else if icon}<Icon name={icon} class="text-text-2" />{/if}
	<span class="flex min-w-0 flex-1 flex-col">
		<span class="type-title-s text-text">{headline}</span>
		{#if supporting}<span class="type-body-m text-text-2">{supporting}</span>{/if}
	</span>
	{#if chevron}<Icon name="chevron_right" class="text-text-3" />{/if}
{/snippet}

<div class="flex items-center gap-1">
	{#if href}
		<a {href} class={cls}>{@render body()}</a>
	{:else if onclick}
		<button type="button" class={cls} {onclick}>{@render body()}</button>
	{:else}
		<div class={cls}>{@render body()}</div>
	{/if}
	{#if trailing}{@render trailing()}{/if}
</div>
