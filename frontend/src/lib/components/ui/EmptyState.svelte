<script lang="ts">
	import type { Snippet } from 'svelte';
	import type { IconName } from '$lib/icons';
	import Icon from './Icon.svelte';

	// Phase 11a primitive: an empty list always says why and offers one action.
	type Props = { icon: IconName; title: string; text?: string; action?: Snippet };
	let { icon, title, text, action }: Props = $props();
</script>

<div class="flex flex-col items-center gap-3 px-6 py-10 text-center">
	<span class="grid size-16 place-items-center rounded-full bg-surface-2 text-text-2"><Icon name={icon} size={32} /></span>
	<h2 class="type-title-s text-text">{title}</h2>
	{#if text}<p class="max-w-xs type-body-m text-text-2">{text}</p>{/if}
	{#if action}<div class="mt-2">{@render action()}</div>{/if}
</div>
