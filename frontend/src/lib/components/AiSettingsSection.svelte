<script lang="ts">
	/**
	 * SPEC.md section 9.9, "KI-Import" block (phase 6): provider address, the
	 * write-only API key, model search with free input, test and remove.
	 *
	 * `device` (APK only): the same form for the phone's own settings
	 * (lib/deviceAi.ts) – the key stays on the phone. Without it in the APK the
	 * block only serves the video import, which still runs on the Pi.
	 */

	import { onMount } from 'svelte';
	import Icon from '$lib/components/ui/Icon.svelte';
	import ConfirmDialog from '$lib/components/ui/ConfirmDialog.svelte';
	import {
		ApiError,
		deleteAiSettings,
		getPiAiSettings,
		saveAiSettings,
		searchAiModels,
		testAiSettings
	} from '$lib/api';
	import { pushToast } from '$lib/stores/ui';
	import type { AiModel, AiSettings, AiSettingsWrite } from '$lib/types';
	import { isNativeApp, needsServerSetup } from '$lib/server';
	import {
		DeviceAiError,
		deleteDeviceAiSettings,
		getDeviceAiSettings,
		listDeviceModels,
		saveDeviceAiSettings,
		testDeviceAi
	} from '$lib/deviceAi';

	let { device = false }: { device?: boolean } = $props();
	const native = isNativeApp();
	const id = $derived(device ? 'dev-ai' : 'ai');

	const NO_TRANSCRIBE = {
		transcribe_base_url: '',
		transcribe_model: '',
		transcribe_key_set: false,
		transcribe_key_hint: null
	};
	// Phone or Pi: the same five operations.
	const ops = $derived(device
		? {
				get: async (): Promise<AiSettings> => ({ ...NO_TRANSCRIBE, ...(await getDeviceAiSettings()) }),
				save: async (w: AiSettingsWrite): Promise<AiSettings> => ({ ...NO_TRANSCRIBE, ...(await saveDeviceAiSettings(w)) }),
				search: listDeviceModels,
				test: testDeviceAi,
				remove: deleteDeviceAiSettings
			}
		: {
				get: getPiAiSettings,
				save: saveAiSettings,
				search: searchAiModels,
				test: testAiSettings,
				remove: deleteAiSettings
			});

	const PRESETS = [
		{ label: 'OpenRouter', url: 'https://openrouter.ai/api/v1' },
		{ label: 'OpenAI', url: 'https://api.openai.com/v1' },
		{ label: 'Eigene', url: '' }
	];
	// TODO(ANNahme): SPEC names no limit; 30 rows stay scrollable on a phone.
	const MAX_RESULTS = 30;

	let stored = $state<AiSettings | null>(null);
	let baseUrl = $state('');
	let apiKey = $state('');
	let model = $state('');
	let tUrl = $state('');
	let tModel = $state('');
	let tKey = $state('');
	let models = $state<AiModel[]>([]);
	let modelHint = $state<string | null>(null);
	let showResults = $state(false);
	let busy = $state<'save' | 'test' | 'delete' | null>(null);
	let testResult = $state<{ ok: boolean; message: string } | null>(null);
	let confirmRemove = $state(false);
	let searchTimer: ReturnType<typeof setTimeout> | undefined;

	onMount(async () => {
		if (needsServerSetup() && !device) return;
		try {
			apply(await ops.get());
		} catch {
			// The rest of the page already reports offline / errors.
		}
	});

	function apply(settings: AiSettings) {
		stored = settings;
		baseUrl = settings.base_url;
		model = settings.model;
		apiKey = '';
		tUrl = settings.transcribe_base_url;
		tModel = settings.transcribe_model;
		tKey = '';
	}

	function errorText(error: unknown, fallback: string): string {
		return error instanceof ApiError || error instanceof DeviceAiError ? error.message : fallback;
	}

	function onModelInput() {
		showResults = true;
		clearTimeout(searchTimer);
		searchTimer = setTimeout(search, 300);
	}

	async function search() {
		try {
			const result = await ops.search(model);
			models = result.models.slice(0, MAX_RESULTS);
			modelHint = result.hint;
		} catch (error) {
			models = [];
			modelHint = errorText(error, 'Modellliste nicht verfügbar.');
		}
	}

	function pick(id: string) {
		model = id;
		showResults = false;
	}

	async function save(event: SubmitEvent) {
		event.preventDefault();
		busy = 'save';
		testResult = null;
		try {
			apply(
				await ops.save({
					base_url: baseUrl,
					model,
					api_key: apiKey || undefined,
					transcribe_base_url: tUrl,
					transcribe_model: tModel,
					transcribe_api_key: tKey || undefined
				})
			);
			pushToast('KI-Einstellungen gespeichert.', 'success');
		} catch (error) {
			pushToast(errorText(error, 'Speichern fehlgeschlagen.'), 'error');
		} finally {
			busy = null;
		}
	}

	async function test() {
		busy = 'test';
		try {
			testResult = await ops.test();
		} catch (error) {
			testResult = { ok: false, message: errorText(error, 'Test fehlgeschlagen.') };
		} finally {
			busy = null;
		}
	}

	async function remove() {
		busy = 'delete';
		try {
			await ops.remove();
			apply(await ops.get());
			testResult = null;
			confirmRemove = false;
			pushToast('KI-Import entfernt.', 'success');
		} catch (error) {
			pushToast(errorText(error, 'Entfernen fehlgeschlagen.'), 'error');
		} finally {
			busy = null;
		}
	}

	const field =
		'min-h-[44px] w-full rounded-lg border border-zinc-300 bg-white px-3 dark:border-zinc-700 dark:bg-zinc-950';
	const secondary =
		'flex min-h-[44px] items-center justify-center rounded-lg border border-zinc-300 px-3 py-2.5 font-medium hover:bg-zinc-100 disabled:opacity-60 dark:border-zinc-700 dark:hover:bg-zinc-800';
</script>

<section class="mb-4 rounded-2xl border border-zinc-200 bg-white p-4 dark:border-zinc-800 dark:bg-zinc-900">
	<h2 class="mb-1 flex items-center gap-2 font-semibold">
		<Icon name="auto_awesome" size={18} />
		{device ? 'KI auf diesem Handy' : native ? 'Video-Import (über den Pi)' : 'KI-Import'}
	</h2>
	<p class="mb-3 text-sm text-zinc-500 dark:text-zinc-400">
		{#if device}
			Etikett-Foto und Rezept-Import aus Bildern oder Text gehen direkt vom Handy an diesen Anbieter.
			Der Key bleibt verschlüsselt auf dem Handy.
		{:else if native}
			Nur nötig für den Video-Import: Den verarbeitet der Pi, er braucht dafür einen eigenen Key.
		{:else}
			Optional. Rezepte aus Bildern oder Text werden an diesen Anbieter geschickt.
		{/if}
	</p>

	<form class="space-y-3" onsubmit={save}>
		<div>
			<label for="{id}-base-url" class="mb-1 block text-sm font-medium">API-Adresse</label>
			<div class="mb-2 grid grid-cols-3 gap-2">
				{#each PRESETS as preset (preset.label)}
					<button
						type="button"
						class="{secondary} text-sm {baseUrl === preset.url ||
						(preset.url === '' && !PRESETS.some((p) => p.url && p.url === baseUrl))
							? 'border-amber-600 bg-amber-50 text-amber-800 dark:bg-amber-950/40 dark:text-amber-300'
							: ''}"
						onclick={() => (baseUrl = preset.url)}
					>
						{preset.label}
					</button>
				{/each}
			</div>
			<input
				id="{id}-base-url"
				type="url"
				inputmode="url"
				autocomplete="off"
				autocapitalize="off"
				spellcheck="false"
				placeholder="https://…/v1"
				class={field}
				bind:value={baseUrl}
			/>
		</div>

		<div>
			<label for="{id}-key" class="mb-1 block text-sm font-medium">API-Key</label>
			<input
				id="{id}-key"
				type="password"
				autocomplete="new-password"
				spellcheck="false"
				placeholder={stored?.key_set ? 'leer lassen = unverändert' : 'sk-…'}
				class={field}
				bind:value={apiKey}
			/>
			{#if stored?.key_set}
				<p class="mt-1 text-xs text-zinc-500 dark:text-zinc-400">
					gespeichert{stored.key_hint ? ` …${stored.key_hint}` : ''}
				</p>
			{/if}
			{#if native && !device}
				<p class="mt-1 text-xs text-amber-700 dark:text-amber-400">
					Der Key wird im Heimnetz unverschlüsselt (HTTP) zum Pi übertragen.
				</p>
			{/if}
		</div>

		<div class="relative">
			<label for="{id}-model" class="mb-1 block text-sm font-medium">Modell</label>
			<input
				id="{id}-model"
				type="text"
				autocomplete="off"
				autocapitalize="off"
				spellcheck="false"
				placeholder="Suchen oder Modell-ID eintippen"
				class={field}
				bind:value={model}
				oninput={onModelInput}
				onfocus={onModelInput}
			/>
			<p class="mt-1 text-xs text-zinc-500 dark:text-zinc-400">
				Die Liste kommt von der gespeicherten Adresse.
			</p>
			{#if showResults && (models.length > 0 || modelHint)}
				<ul
					class="mt-1 max-h-64 overflow-y-auto rounded-lg border border-zinc-300 dark:border-zinc-700"
					aria-label="Gefundene Modelle"
				>
					{#each models as item (item.id)}
						<li>
							<button
								type="button"
								class="flex w-full items-center justify-between gap-2 px-3 py-2 text-left text-sm hover:bg-zinc-100 dark:hover:bg-zinc-800"
								onclick={() => pick(item.id)}
							>
								<span class="min-w-0">
									<span class="block truncate font-medium">{item.name}</span>
									{#if item.name !== item.id}
										<span class="block truncate text-xs text-zinc-500">{item.id}</span>
									{/if}
								</span>
								{#if item.vision}
									<span
										class="shrink-0 rounded-full bg-amber-100 px-2 py-0.5 text-xs font-medium text-amber-800 dark:bg-amber-950/60 dark:text-amber-300"
									>
										Bild
									</span>
								{/if}
							</button>
						</li>
					{/each}
					{#if modelHint}
						<li class="px-3 py-2 text-sm text-zinc-500 dark:text-zinc-400">{modelHint}</li>
					{/if}
				</ul>
			{/if}
		</div>

		{#if !device}
		<fieldset class="space-y-3 rounded-lg border border-zinc-200 p-3 dark:border-zinc-800">
			<legend class="px-1 text-sm font-medium">Transkription (für Video-Import, optional)</legend>
			<p class="text-xs text-zinc-500 dark:text-zinc-400">
				Der Ton eines Videos geht an diese Adresse (…/audio/transcriptions), z.&nbsp;B. OpenRouter mit
				<code>openai/whisper-1</code>. Ohne Eintrag wertet der Import nur Bild und Text aus.
			</p>
			<div>
				<label for="{id}-t-url" class="mb-1 block text-sm font-medium">API-Adresse</label>
				<input
					id="{id}-t-url"
					type="url"
					inputmode="url"
					autocomplete="off"
					autocapitalize="off"
					spellcheck="false"
					placeholder="https://…/v1"
					class={field}
					bind:value={tUrl}
				/>
			</div>
			<div>
				<label for="{id}-t-key" class="mb-1 block text-sm font-medium">API-Key</label>
				<input
					id="{id}-t-key"
					type="password"
					autocomplete="new-password"
					spellcheck="false"
					placeholder={stored?.transcribe_key_set ? 'leer lassen = unverändert' : 'sk-…'}
					class={field}
					bind:value={tKey}
				/>
				{#if stored?.transcribe_key_set}
					<p class="mt-1 text-xs text-zinc-500 dark:text-zinc-400">
						gespeichert{stored.transcribe_key_hint ? ` …${stored.transcribe_key_hint}` : ''}
					</p>
				{/if}
			</div>
			<div>
				<label for="{id}-t-model" class="mb-1 block text-sm font-medium">Modell</label>
				<input
					id="{id}-t-model"
					type="text"
					autocomplete="off"
					autocapitalize="off"
					spellcheck="false"
					placeholder="openai/whisper-1"
					class={field}
					bind:value={tModel}
				/>
			</div>
		</fieldset>
		{/if}

		<div class="grid grid-cols-2 gap-2">
			<button
				type="submit"
				class="flex min-h-[44px] items-center justify-center rounded-lg bg-amber-600 px-4 font-medium text-white hover:bg-amber-700 disabled:opacity-60"
				disabled={busy !== null}
			>
				{busy === 'save' ? 'Speichere …' : 'Speichern'}
			</button>
			<button
				type="button"
				class={secondary}
				disabled={busy !== null || !stored?.key_set || !stored?.model}
				onclick={test}
			>
				{busy === 'test' ? 'Teste …' : 'Verbindung testen'}
			</button>
		</div>
		{#if testResult}
			<p
				class="text-sm {testResult.ok
					? 'text-green-600 dark:text-green-400'
					: 'text-red-600 dark:text-red-400'}"
				role="status"
			>
				{testResult.message}
			</p>
		{/if}
		{#if stored?.key_set || stored?.model}
			<button
				type="button"
				class="{secondary} w-full text-red-600 dark:text-red-400"
				disabled={busy !== null}
				onclick={() => (confirmRemove = true)}
			>
				{device ? 'Vom Handy entfernen' : 'KI-Import entfernen'}
			</button>
		{/if}
	</form>
</section>

<ConfirmDialog
	open={confirmRemove}
	title="KI-Import entfernen?"
	message={device
		? 'Adresse, Modell und API-Key werden von diesem Handy gelöscht.'
		: 'Adressen, Modelle und API-Keys (auch der Transkription) werden vom Server gelöscht.'}
	confirmLabel="Entfernen"
	danger={true}
	busy={busy === 'delete'}
	onconfirm={remove}
	oncancel={() => (confirmRemove = false)}
/>
