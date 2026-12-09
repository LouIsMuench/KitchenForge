<script lang="ts">
	import type { Snippet } from 'svelte';
	import type { IconName } from '$lib/icons';
	import { goBack } from '$lib/stores/shell';
	import IconButton from './IconButton.svelte';

	// Phase 11a primitive, wired in 11b (D1, Z4): sticky bar below the status
	// bar with back, title and actions. `back` is the fallback URL: "Zurück"
	// goes through the history when the app itself got here (scroll and
	// filters survive), else to that URL. A function replaces the logic.
	// `backIcon="close"` with `backLabel="Schließen"` is the editor's variant.
	type Props = {
		title: string;
		back?: string | (() => void);
		backIcon?: IconName;
		backLabel?: string;
		actions?: Snippet;
		subtitle?: string;
		/** 11d (K6): a static red dot before the subtitle ("Live · 3 Portionen"). */
		live?: boolean;
		/** The title is user text (a recipe title) that may be cut on purpose (ui-check `data-clamp`). */
		clampTitle?: boolean;
	};
	let { title, back, backIcon = 'arrow_back', backLabel = 'Zurück', actions, subtitle, live = false, clampTitle = false }: Props = $props();

	function onBack(event: MouseEvent) {
		if (typeof back === 'function') return back();
		// Still a link, so Ctrl/middle click opens the fallback in a new tab.
		if (event.ctrlKey || event.metaKey || event.shiftKey || event.button !== 0) return;
		event.preventDefault();
		// After a deep link this replaces the entry, so "Zurück" on the parent
		// does not return here (goBack → replaceTo).
		goBack(back);
	}
</script>

<header
	class="sticky top-[env(safe-area-inset-top)] z-sticky -mx-4 -mt-4 mb-2 flex min-h-16 items-center gap-1 bg-bg/95 px-2 backdrop-blur"
>
	{#if typeof back === 'string'}
		<IconButton icon={backIcon} label={backLabel} href={back} onclick={onBack} />
	{:else if back}
		<IconButton icon={backIcon} label={backLabel} onclick={onBack} />
	{/if}
	<div class="flex min-w-0 flex-1 flex-col {back ? '' : 'pl-2'}">
		<h1 data-clamp={clampTitle ? '' : undefined} class="truncate type-title-m text-text">{title}</h1>
		{#if subtitle}
			<p class="flex min-w-0 items-center gap-1.5 type-caption text-text-2">
				{#if live}<span class="size-2 shrink-0 rounded-full bg-danger" aria-hidden="true"></span>{/if}
				<span class="truncate">{subtitle}</span>
			</p>
		{/if}
	</div>
	{#if actions}{@render actions()}{/if}
</header>
