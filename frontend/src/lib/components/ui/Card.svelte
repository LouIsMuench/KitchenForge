<script lang="ts">
	import type { Snippet } from 'svelte';

	// Phase 11a primitive: shadow in light mode, border instead in dark mode.
	let { children, class: className = '' }: { children: Snippet; class?: string } = $props();
</script>

<div class="rounded-card border border-transparent bg-surface p-4 shadow-1 dark:border-border {className}">
	{@render children()}
</div>
