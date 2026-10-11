<script lang="ts">
	import { onMount } from 'svelte';
	import BottomNav from '$lib/components/BottomNav.svelte';

	let { children } = $props();

	onMount(() => {
		// SPEC.md section 9.0 requires a service worker caching the app shell.
		// The plugin generates sw.js during the build, but adapter-static writes
		// the final index.html after Vite's HTML transform, so its automatic
		// <script> injection never lands in the served document. Registering the
		// generated worker here is the reliable path for this static setup.
		void import('virtual:pwa-register').then(({ registerSW }) => {
			registerSW({ immediate: true });
		});
	});
</script>

<!-- SPEC.md section 9.0: content is max-w-2xl and centred, padded clear of the
     bottom navigation on mobile and of the sidebar from md up. -->
<div class="md:pl-56">
	<main class="mx-auto w-full max-w-2xl px-4 pt-4 pb-28 md:pb-8">
		{@render children()}
	</main>
	<BottomNav />
</div>
