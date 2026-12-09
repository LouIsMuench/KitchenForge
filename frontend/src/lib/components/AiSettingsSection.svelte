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
	import Button from '$lib/components/ui/Button.svelte';
	import Card from '$lib/components/ui/Card.svelte';
	import ConfirmDialog from '$lib/components/ui/ConfirmDialog.svelte';
	import Field from '$lib/components/ui/Field.svelte';
	import Select from '$lib/components/ui/Select.svelte';
	import UnsavedGuard from '$lib/components/UnsavedGuard.svelte';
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

	/** The preset the address belongs to; any other address is "Eigene". */
	const preset = $derived(PRESETS.find((p) => p.url && p.url === baseUrl)?.label ?? 'Eigene');
	function setPreset(label: string) {
		const url = PRESETS.find((p) => p.label === label)?.url ?? '';
		if (url || preset !== 'Eigene') baseUrl = url;
	}

	// G12: typed but not saved; the key fields count once something is typed.
	const dirty = $derived(
		stored !== null &&
			(baseUrl !== stored.base_url ||
				model !== stored.model ||
				apiKey !== '' ||
				(!device && (tUrl !== stored.transcribe_base_url || tModel !== stored.transcribe_model || tKey !== '')))
	);
</script>

<UnsavedGuard {dirty} />

<Card>
	<h3 class="flex items-center gap-2 type-title-s text-text">
		<Icon name="auto_awesome" class="text-text-2" />
		{device ? 'KI auf diesem Handy' : native ? 'Video-Import (über den Pi)' : 'KI-Import'}
	</h3>
	<p class="mt-1 mb-4 type-body-m text-text-2">
		{#if device}
			Etikett-Foto und Rezept-Import aus Bildern oder Text gehen direkt vom Handy an diesen Anbieter.
			Der Key bleibt verschlüsselt auf dem Handy.
		{:else if native}
			Nur nötig für den Video-Import: Den verarbeitet der Pi, er braucht dafür einen eigenen Key.
		{:else}
			Optional. Rezepte aus Bildern oder Text werden an diesen Anbieter geschickt.
		{/if}
	</p>

	<form class="flex flex-col gap-4" onsubmit={save}>
		<div class="flex flex-col gap-2">
			<!-- TODO(ANNahme): SPEC §9.9 "Schnellauswahl" as a native select, because
			     "OpenRouter" does not fit a 3-way segment at 360 px. -->
			<Select
				label="Anbieter"
				bind:value={() => preset, setPreset}
				options={PRESETS.map((p) => ({ value: p.label, label: p.label === 'Eigene' ? 'Eigene Adresse' : p.label }))}
			/>
			<Field
				label="API-Adresse"
				type="url"
				inputmode="url"
				autocomplete="off"
				autocapitalize="off"
				spellcheck="false"
				placeholder="https://…/v1"
				bind:value={baseUrl}
			/>
		</div>

		<Field
			label="API-Key"
			type="password"
			autocomplete="new-password"
			spellcheck="false"
			placeholder={stored?.key_set ? 'leer lassen = unverändert' : 'sk-…'}
			bind:value={apiKey}
			hint={[
				stored?.key_set ? `gespeichert${stored.key_hint ? ` …${stored.key_hint}` : ''}` : '',
				native && !device ? 'Der Key wird im Heimnetz unverschlüsselt (HTTP) zum Pi übertragen.' : ''
			]
				.filter(Boolean)
				.join(' · ') || undefined}
		/>

		<div class="flex flex-col gap-1">
			<Field
				label="Modell"
				autocomplete="off"
				autocapitalize="off"
				spellcheck="false"
				placeholder="Suchen oder Modell-ID eintippen"
				bind:value={model}
				oninput={onModelInput}
				onfocus={onModelInput}
				hint="Die Liste kommt von der gespeicherten Adresse."
			/>
			{#if showResults && (models.length > 0 || modelHint)}
				<ul class="max-h-64 overflow-y-auto rounded-xl border border-border" aria-label="Gefundene Modelle">
					{#each models as item (item.id)}
						<li>
							<button
								type="button"
								class="flex min-h-12 w-full items-center gap-2 px-3 py-1.5 text-left active:bg-surface-2"
								onclick={() => pick(item.id)}
							>
								<span class="min-w-0 flex-1">
									<span class="block truncate type-body-m text-text">{item.name}</span>
									{#if item.name !== item.id}
										<span class="block truncate type-caption text-text-2">{item.id}</span>
									{/if}
								</span>
								{#if item.vision}
									<span class="shrink-0 rounded-lg bg-surface-2 px-2 py-0.5 type-caption text-text-2">Bild</span>
								{/if}
							</button>
						</li>
					{/each}
					{#if modelHint}
						<li class="px-3 py-2 type-body-m text-text-2">{modelHint}</li>
					{/if}
				</ul>
			{/if}
		</div>

		{#if !device}
			<fieldset class="flex flex-col gap-3 rounded-xl border border-border p-3">
				<legend class="px-1 type-label-m text-text-2">Transkription (für Video-Import, optional)</legend>
				<p class="type-caption text-text-2">
					Der Ton eines Videos geht an diese Adresse (…/audio/transcriptions), z.&nbsp;B. OpenRouter mit
					<code>openai/whisper-1</code>. Ohne Eintrag wertet der Import nur Bild und Text aus.
				</p>
				<Field
					label="API-Adresse"
					type="url"
					inputmode="url"
					autocomplete="off"
					autocapitalize="off"
					spellcheck="false"
					placeholder="https://…/v1"
					bind:value={tUrl}
				/>
				<Field
					label="API-Key"
					type="password"
					autocomplete="new-password"
					spellcheck="false"
					placeholder={stored?.transcribe_key_set ? 'leer lassen = unverändert' : 'sk-…'}
					bind:value={tKey}
					hint={stored?.transcribe_key_set
						? `gespeichert${stored.transcribe_key_hint ? ` …${stored.transcribe_key_hint}` : ''}`
						: undefined}
				/>
				<Field
					label="Modell"
					autocomplete="off"
					autocapitalize="off"
					spellcheck="false"
					placeholder="openai/whisper-1"
					bind:value={tModel}
				/>
			</fieldset>
		{/if}

		{#if testResult}
			<p class="flex items-start gap-2 type-body-m {testResult.ok ? 'text-success' : 'text-danger'}" role="status">
				<Icon name={testResult.ok ? 'check_circle' : 'error'} size={20} filled class="shrink-0" />{testResult.message}
			</p>
		{/if}
		<div class="flex flex-wrap gap-2">
			<Button type="submit" write={!device} loading={busy === 'save'} disabled={busy !== null && busy !== 'save'}>Speichern</Button>
			<Button
				variant="outlined"
				loading={busy === 'test'}
				disabled={(busy !== null && busy !== 'test') || !stored?.key_set || !stored?.model}
				onclick={test}>Verbindung testen</Button
			>
			{#if stored?.key_set || stored?.model}
				<Button
					variant="text"
					icon="delete"
					write={!device}
					class="px-3! text-danger!"
					disabled={busy !== null}
					onclick={() => (confirmRemove = true)}>{device ? 'Vom Handy entfernen' : 'KI-Import entfernen'}</Button
				>
			{/if}
		</div>
	</form>
</Card>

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
