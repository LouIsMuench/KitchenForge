<script lang="ts">
	import type { Snippet } from 'svelte';
	import Dialog from './Dialog.svelte';

	// Phase 11a primitive: a bottom sheet is a Dialog docked to the bottom on phones.
	type Props = { open: boolean; title: string; dismissable?: boolean; onclose?: () => void; children: Snippet; actions?: Snippet };
	let { open = $bindable(false), ...rest }: Props = $props();
</script>

<Dialog bind:open sheet {...rest} />
