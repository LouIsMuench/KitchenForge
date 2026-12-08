<script lang="ts">
	import Icon from '$lib/components/ui/Icon.svelte';
	import { apiUrl } from '$lib/server';

	// SPEC.md section 8: without an image the UI shows a generated SVG tile
	// with the recipe's initials instead of a broken image.
	interface Props {
		title: string;
		imageUrl?: string | null;
		class?: string;
		/** Hero tiles are 16:9; the detail hero is full-bleed. */
		aspect?: '16:9' | 'hero';
	}

	let { title, imageUrl = null, class: className = '', aspect = '16:9' }: Props = $props();

	const initials = $derived(
		title
			.split(/\s+/)
			.filter(Boolean)
			.slice(0, 2)
			.map((word) => word[0]?.toUpperCase() ?? '')
			.join('') || '?'
	);

	// The APK has no image cache: offline, show the initials tile, not a broken image.
	let broken = $state(false);
	$effect(() => {
		void imageUrl;
		broken = false; // a new image gets a new try
	});

	const aspectClass = $derived(aspect === 'hero' ? 'aspect-[16/9] md:aspect-[21/9]' : 'aspect-video');
</script>

{#if imageUrl && !broken}
	<img
		onerror={() => (broken = true)}
		src={apiUrl(imageUrl)}
		alt={title}
		loading="lazy"
		decoding="async"
		class="{aspectClass} w-full object-cover {className}"
	/>
{:else}
	<div
		class="{aspectClass} flex w-full items-center justify-center bg-gradient-to-br from-amber-100 to-amber-200 dark:from-zinc-800 dark:to-zinc-700 {className}"
		role="img"
		aria-label="Kein Bild vorhanden"
	>
		{#if aspect === 'hero'}
			<span class="text-5xl font-semibold text-amber-700/70 dark:text-amber-300/60">{initials}</span>
		{:else}
			<div class="flex flex-col items-center gap-1 text-amber-700/70 dark:text-amber-300/60">
				<Icon name="restaurant" size={22} />
				<span class="text-lg font-semibold">{initials}</span>
			</div>
		{/if}
	</div>
{/if}
