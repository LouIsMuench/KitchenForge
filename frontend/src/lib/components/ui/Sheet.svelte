<script lang="ts">
	import type { Snippet } from 'svelte';
	import Dialog from './Dialog.svelte';

	// Phase 11a primitive: a bottom sheet is a Dialog docked to the bottom on phones.
	type Props = {
		open: boolean;
		title: string;
		dismissable?: boolean;
		dirty?: boolean;
		onclose?: () => void;
		children: Snippet;
		actions?: Snippet;
	};
	let { open = $bindable(false), ...rest }: Props = $props();
	let dialog: Dialog;

	/** "Abbrechen" in a form: asks first while `dirty` (11e). */
	export function requestClose() {
		dialog.requestClose();
	}
</script>

<Dialog bind:this={dialog} bind:open sheet {...rest} />
