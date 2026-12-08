<script lang="ts">
	import type { Snippet } from 'svelte';
	import IconButton from './IconButton.svelte';

	// Phase 11a primitive (for D1, Z4): sticky bar below the status bar with
	// back, title and actions. `back` is a URL, or a function for custom logic.
	type Props = { title: string; back?: string | (() => void); actions?: Snippet; subtitle?: string };
	let { title, back, actions, subtitle }: Props = $props();
</script>

<header
	class="sticky top-[env(safe-area-inset-top)] z-sticky -mx-4 flex min-h-16 items-center gap-1 bg-bg/95 px-2 backdrop-blur"
>
	{#if typeof back === 'string'}
		<IconButton icon="arrow_back" label="Zurück" href={back} />
	{:else if back}
		<IconButton icon="arrow_back" label="Zurück" onclick={back} />
	{/if}
	<div class="flex min-w-0 flex-1 flex-col {back ? '' : 'pl-2'}">
		<h1 class="truncate type-title-m text-text">{title}</h1>
		{#if subtitle}<p class="truncate type-caption text-text-2">{subtitle}</p>{/if}
	</div>
	{#if actions}{@render actions()}{/if}
</header>
