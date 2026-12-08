<script lang="ts">
	import type { Snippet } from 'svelte';

	// Phase 11a primitive (for G3, mounted in 11b): everything pinned to the
	// bottom lives in one column, top to bottom: timer bar → page action bar →
	// nav. Its height goes to --bottom-stack for main's padding and the snackbar.
	let { children }: { children: Snippet } = $props();
	let stack: HTMLElement;

	$effect(() => {
		const root = document.documentElement;
		const observer = new ResizeObserver(() => root.style.setProperty('--bottom-stack', `${stack.offsetHeight}px`));
		observer.observe(stack);
		return () => {
			observer.disconnect();
			root.style.removeProperty('--bottom-stack');
		};
	});
</script>

<div bind:this={stack} class="fixed inset-x-0 bottom-0 z-bottom-stack flex flex-col">
	{@render children()}
</div>
