<script lang="ts">
	// Phase 11a primitive: a loading placeholder in the shape of the content.
	let { class: className = 'h-4 w-full' }: { class?: string } = $props();
</script>

<div class="animate-pulse rounded-xl bg-surface-2 {className}" aria-hidden="true"></div>
