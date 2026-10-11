<script lang="ts">
	/**
	 * SPEC.md section 10: the optional passcode page.
	 *
	 * Only reachable when `KITCHENFORGE_PASSCODE` is set on the server. The root
	 * layout routes here when the API answers 401; the page posts the passcode and
	 * the backend sets the HttpOnly 30 day cookie. With no passcode configured the
	 * layout never shows this page at all.
	 */

	import { onMount } from 'svelte';
	import { KeyRound } from 'lucide-svelte';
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
	<div class="rounded-2xl border border-zinc-200 bg-white p-6 dark:border-zinc-800 dark:bg-zinc-900">
		<div class="mb-4 flex items-center gap-2">
			<KeyRound size={20} aria-hidden="true" />
			<h1 class="text-xl font-semibold tracking-tight">Anmelden</h1>
		</div>
		<p class="mb-4 text-sm text-zinc-500 dark:text-zinc-400">
			Diese Instanz ist mit einem Passcode geschützt.
		</p>

		<form onsubmit={submit} class="space-y-3">
			<label class="block">
				<span class="mb-1 block text-sm font-medium">Passcode</span>
				<input
					type="password"
					bind:value={passcode}
					autocomplete="current-password"
					class="min-h-[44px] w-full rounded-xl border border-zinc-300 bg-white px-3 py-2.5 text-base dark:border-zinc-700 dark:bg-zinc-900"
				/>
			</label>

			{#if error}
				<p class="rounded-lg bg-red-50 px-3 py-2 text-sm font-medium text-red-700 dark:bg-red-950/50 dark:text-red-300">
					{error}
				</p>
			{/if}

			<button
				type="submit"
				disabled={!passcode || busy}
				class="flex min-h-[44px] w-full items-center justify-center rounded-lg bg-amber-600 px-4 py-2.5 font-medium text-white disabled:opacity-60"
			>
				{busy ? 'Prüft …' : 'Anmelden'}
			</button>
		</form>
	</div>
</div>
