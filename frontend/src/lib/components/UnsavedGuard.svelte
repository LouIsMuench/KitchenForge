<script lang="ts">
	import { beforeNavigate } from '$app/navigation';
	import { replaceTo } from '$lib/stores/shell';
	import ConfirmDialog from '$lib/components/ui/ConfirmDialog.svelte';

	// Phase 11b (G12): while `dirty`, leaving the page asks first: links, the
	// nav, "Zurück", the browser's back and the APK's back button get our
	// dialog; closing or reloading the tab gets the browser's own prompt.
	// The owner clears `dirty` before its own post-save navigation.
	let { dirty }: { dirty: boolean } = $props();

	let open = $state(false);
	let proceed: (() => void) | null = null;
	let bypass = false;

	beforeNavigate((nav) => {
		if (bypass || !dirty) return;
		nav.cancel(); // for 'leave' this raises the browser's beforeunload prompt
		if (nav.type === 'leave' || !nav.to) return;
		const target = nav.to.url;
		const delta = nav.delta;
		// A discarded form leaves no history entry behind: otherwise "Zurück"
		// on the next page would land in the editor again.
		proceed =
			nav.type === 'popstate'
				? () => history.go(delta ?? -1)
				: () => void replaceTo(`${target.pathname}${target.search}${target.hash}`).finally(() => (bypass = false));
		open = true;
	});

	$effect(() => {
		if (!dirty) return;
		const onBeforeUnload = (event: BeforeUnloadEvent) => event.preventDefault();
		addEventListener('beforeunload', onBeforeUnload);
		return () => removeEventListener('beforeunload', onBeforeUnload);
	});
</script>

<ConfirmDialog
	{open}
	title="Änderungen verwerfen?"
	message="Nicht gespeicherte Änderungen gehen verloren."
	confirmLabel="Verwerfen"
	cancelLabel="Weiter bearbeiten"
	onconfirm={() => {
		bypass = true;
		open = false;
		proceed?.();
	}}
	oncancel={() => (open = false)}
/>
