<script lang="ts">
	/**
	 * SPEC.md section 10: the optional passcode page.
	 *
	 * Only reachable when `KITCHENFORGE_PASSCODE` is set on the server. The root
	 * layout routes here when the API answers 401; the page posts the passcode and
	 * the backend sets the HttpOnly 30 day cookie. With no passcode configured the
	 * layout never shows this page at all. Phase 11e (L1): the same primitives
	 * as everywhere else, the error in place under the field.
	 */

	import { onMount } from 'svelte';
	import Button from '$lib/components/ui/Button.svelte';
	import Card from '$lib/components/ui/Card.svelte';
	import Field from '$lib/components/ui/Field.svelte';
	import Icon from '$lib/components/ui/Icon.svelte';
	import { ApiError, fetchAuthStatus, login } from '$lib/api';

	let passcode = $state('');
	let busy = $state(false);
	let error = $state<string | null>(null);

	onMount(async () => {
		try {
			const status = await fetchAuthStatus();
			// No passcode configured (or already signed in): nothing to do here.
			if (!status.required || status.authenticated) {
				window.location.replace('/');
			}
		} catch {
			// The status call itself being unavailable must not trap the user.
		}
	});

	async function submit(event: SubmitEvent) {
		event.preventDefault();
		if (!passcode || busy) return;
		busy = true;
		error = null;
		try {
			await login(passcode);
			// Full navigation so every store reloads behind the fresh cookie.
			window.location.replace('/');
		} catch (caught) {
			error = caught instanceof ApiError ? caught.message : 'Anmeldung fehlgeschlagen.';
			passcode = '';
		} finally {
			busy = false;
		}
	}
</script>

<svelte:head>
	<title>Anmelden · KitchenForge</title>
</svelte:head>

<div class="mx-auto flex min-h-[70dvh] max-w-sm flex-col justify-center">
	<Card class="p-6">
		<span class="mb-4 grid size-14 place-items-center rounded-full bg-primary-soft text-on-primary-soft">
			<Icon name="key" size={28} />
		</span>
		<h1 class="type-title-l text-text">Anmelden</h1>
		<p class="mt-1 mb-6 type-body-m text-text-2">Diese KitchenForge-Instanz ist mit einem Passcode geschützt.</p>

		<form onsubmit={submit} class="flex flex-col gap-4">
			<Field label="Passcode" type="password" autocomplete="current-password" bind:value={passcode} {error} />
			<Button type="submit" full disabled={!passcode} loading={busy}>Anmelden</Button>
		</form>
	</Card>
</div>
