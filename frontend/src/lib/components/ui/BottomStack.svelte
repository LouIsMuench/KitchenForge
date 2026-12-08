<script lang="ts">
	import type { Snippet } from 'svelte';

	// Phase 11a primitive (for G3, mounted in 11b): everything pinned to the
	// bottom lives in one column, top to bottom: timer bar → page action bar →
	// nav. Its height goes to --bottom-stack for main's padding and the snackbar.
	// It lets taps through where it is transparent; each child opts back in
	// with pointer-events-auto. From md up it starts right of the sidebar.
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

<div bind:this={stack} data-bottom-stack class="pointer-events-none fixed inset-x-0 bottom-0 z-bottom-stack flex flex-col md:left-56">
	{@render children()}
</div>
