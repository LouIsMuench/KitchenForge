<script lang="ts">
	import Icon from '$lib/components/ui/Icon.svelte';
	import { apiUrl } from '$lib/server';

	// SPEC.md section 8: without an image the UI shows a placeholder instead of
	// a broken image. Phase 11c (U3): a neutral surface with a dish icon (the
	// yellow gradient read like an error); large tiles add the initials.
	interface Props {
		title: string;
		imageUrl?: string | null;
		class?: string;
		/** 16:9 tile, the detail hero, or `fill` for a box sized by the parent. */
		aspect?: '16:9' | 'hero' | 'fill';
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

	// The APK has no image cache: offline, show the placeholder, not a broken image.
	let broken = $state(false);
	$effect(() => {
		void imageUrl;
		broken = false; // a new image gets a new try
	});

	const aspectClass = $derived(
		aspect === 'hero' ? 'aspect-[16/9] md:aspect-[21/9]' : aspect === 'fill' ? 'h-full' : 'aspect-video'
	);
</script>

{#if imageUrl && !broken}
	<img
		onerror={() => (broken = true)}
		src={apiUrl(imageUrl)}
		alt={aspect === 'fill' ? '' : title}
		loading="lazy"
		decoding="async"
		class="{aspectClass} w-full object-cover {className}"
	/>
{:else}
	<div
		class="{aspectClass} flex w-full items-center justify-center bg-surface-2 text-text-3 {className}"
		role={aspect === 'fill' ? undefined : 'img'}
		aria-label={aspect === 'fill' ? undefined : 'Kein Bild vorhanden'}
		aria-hidden={aspect === 'fill' ? 'true' : undefined}
	>
		{#if aspect === 'fill'}
			<Icon name="restaurant" size={28} />
		{:else}
			<div class="flex flex-col items-center gap-1">
				<Icon name="restaurant" size={aspect === 'hero' ? 48 : 32} />
				<span class="{aspect === 'hero' ? 'type-title-m' : 'type-title-s'} text-text-2">{initials}</span>
			</div>
		{/if}
	</div>
{/if}
