<script lang="ts">
	import { onMount, type Snippet } from 'svelte';
	import { actionBar } from '$lib/stores/shell';

	// Phase 11b (G3): a page's action bar. Placed anywhere in the page, it is
	// rendered by the layout inside the BottomStack (timer bar above it, nav
	// below), so nothing fixed covers it and main pads by the stack's height.
	let { children }: { children: Snippet } = $props();

	onMount(() => {
		actionBar.set(children);
		// The next page may already have set its own bar; only clear ours.
		return () => actionBar.update((current) => (current === children ? null : current));
	});
</script>
