<script lang="ts">
	/**
	 * SPEC.md section 9.9 settings screen.
	 *
	 * Implemented here: dark mode preference, the tare-profile CRUD (SPEC.md
	 * section 12, phase 4), the backup export/import (phase 5), link to the
	 * ingredient management and the info block (app version, database path,
	 * API ping) and the AI import settings (phase 6, AiSettingsSection).
	 */

	import { onMount } from 'svelte';
	import {
		Check,
		Database,
		Download,
		House,
		Info,
		Monitor,
		Moon,
		Pencil,
		Plus,
		Sun,
		Trash2,
		Upload,
		UtensilsCrossed,
		X
	} from 'lucide-svelte';
	import AiSettingsSection from '$lib/components/AiSettingsSection.svelte';
	import ConfirmDialog from '$lib/components/ConfirmDialog.svelte';
	import {
		ApiError,
		checkServer,
		exportUrl,
		createContainerProfile,
		deleteContainerProfile,
		fetchHealth,
		importBackup,
		isOffline,
		listContainerProfiles,
		updateContainerProfile
	} from '$lib/api';
	import { applyTheme, loadTheme, online, pushToast, storeTheme, type ThemePreference } from '$lib/stores/ui';
	import type { ContainerKind, ContainerProfile } from '$lib/types';
	import { getServer, isNativeApp, needsServerSetup, normalizeServer, setServer } from '$lib/server';

	// --- Server address (APK only, SPEC.md section 2) ----------------------
	const native = isNativeApp();
	let serverInput = $state(getServer()?.replace(/^http:\/\//, '') ?? '');
	let serverSaving = $state(false);
	let serverError = $state<string | null>(null);

	/** Probe the typed address and keep it only if KitchenForge answers there. */
	async function saveServer(event: SubmitEvent) {
		event.preventDefault();
		const origin = normalizeServer(serverInput);
		if (!origin) {
			serverError = 'Bitte eine IP angeben, z. B. 192.168.1.20 oder 192.168.1.20:8000.';
			return;
		}
		serverSaving = true;
		serverError = await checkServer(origin);
		serverSaving = false;
		if (serverError) return;
		const first = getServer() === null;
		setServer(origin);
		pushToast('Server gespeichert.', 'success');
		// Everything on screen came from the old (or no) server: start fresh.
		if (first) window.location.href = '/';
		else window.location.reload();
	}

	let theme = $state<ThemePreference>('system');
	let health = $state<{ version: string; database: string; status: string } | null>(null);
	let pingFailed = $state(false);

	// --- Backup (SPEC.md section 9.9) --------------------------------------
	/** The file chosen for import, held until the "Ersetzt alle Daten" confirm. */
	let pendingImport = $state<File | null>(null);
	let importing = $state(false);

	// --- Tare profiles (SPEC.md section 9.9) -------------------------------
	let profiles = $state<ContainerProfile[]>([]);
	let profilesFailed = $state(false);
	/** The id being edited, or 'new' while the create form is open. */
	let editingId = $state<number | 'new' | null>(null);
	let formName = $state('');
	let formTare = $state('');
	let formKind = $state<ContainerKind>('storage');
	let saving = $state(false);
	let deleteTarget = $state<ContainerProfile | null>(null);
	let deleting = $state(false);

	onMount(async () => {
		theme = loadTheme();
		// APK before its first setup: there is nothing to load yet, and a failed
		// request would wrongly flag the app as offline.
		if (needsServerSetup()) return;
		try {
			const status = await fetchHealth();
			health = status;
		} catch {
			pingFailed = true;
		}
		await loadProfiles();
	});

	async function loadProfiles() {
		try {
			profiles = await listContainerProfiles();
			profilesFailed = false;
		} catch (error) {
			profilesFailed = true;
			if (isOffline(error)) {
				$online = false;
			} else if (error instanceof ApiError) {
				pushToast(error.message, 'error');
			}
		}
	}

	function setTheme(preference: ThemePreference) {
		theme = preference;
		storeTheme(preference);
		applyTheme(preference);
	}

	/** SPEC.md section 9.9: "Export (JSON)" — a plain download of the dump. */
	function exportBackup() {
		// A full-page navigation to the export endpoint triggers the browser's
		// download handling; the backend sets Content-Disposition (SPEC §9.9).
		try {
			window.location.href = exportUrl();
		} catch (error) {
			if (error instanceof ApiError) pushToast(error.message, 'error');
		}
	}

	/** SPEC.md section 9.9: choosing a file opens the "Ersetzt alle Daten" dialog. */
	function onImportFile(event: Event) {
		const input = event.currentTarget as HTMLInputElement;
		const file = input.files?.[0] ?? null;
		// Reset so choosing the same file again still fires `change`.
		input.value = '';
		if (file) pendingImport = file;
	}

	async function confirmImport() {
		if (!pendingImport) return;
		importing = true;
		try {
			const result = await importBackup(pendingImport);
			const { recipes } = result.summary;
			pushToast(`Import abgeschlossen: ${recipes} Rezepte wiederhergestellt.`, 'success');
			if (result.missing_images.length > 0) {
				pushToast(
					`${result.missing_images.length} Rezeptbild(er) fehlen auf diesem Server.`,
					'info'
				);
			}
			pendingImport = null;
			// Everything on screen is now different; reload from the server.
			window.location.reload();
		} catch (error) {
			pushToast(
				error instanceof ApiError ? error.message : 'Import fehlgeschlagen.',
				'error'
			);
		} finally {
			importing = false;
		}
	}

	const THEME_OPTIONS: { value: ThemePreference; label: string; icon: typeof Sun }[] = [
		{ value: 'system', label: 'System', icon: Monitor },
		{ value: 'light', label: 'Hell', icon: Sun },
		{ value: 'dark', label: 'Dunkel', icon: Moon }
	];

	function startCreate() {
		editingId = 'new';
		formName = '';
		formTare = '';
		formKind = 'storage';
	}

	function startEdit(profile: ContainerProfile) {
		editingId = profile.id;
		formName = profile.name;
		formTare = String(Math.round(profile.tare_weight_g));
		formKind = profile.kind;
	}

	function cancelEdit() {
		editingId = null;
	}

	async function submit() {
		const name = formName.trim();
		const tare = Number(formTare);
		if (!name || !Number.isFinite(tare) || tare < 0) {
			pushToast('Bitte Name und ein Leergewicht ab 0 g angeben.', 'error');
			return;
		}
		saving = true;
		try {
			const payload = { name, tare_weight_g: tare, kind: formKind };
			if (editingId === 'new') {
				await createContainerProfile(payload);
				pushToast('Profil angelegt.', 'success');
			} else if (editingId !== null) {
				await updateContainerProfile(editingId, payload);
				pushToast('Profil gespeichert.', 'success');
			}
			editingId = null;
			await loadProfiles();
		} catch (error) {
			if (isOffline(error)) $online = false;
			if (error instanceof ApiError) pushToast(error.message, 'error');
		} finally {
			saving = false;
		}
	}

	async function confirmDelete() {
		if (!deleteTarget) return;
		deleting = true;
		try {
			await deleteContainerProfile(deleteTarget.id);
			pushToast('Profil gelöscht.', 'success');
			deleteTarget = null;
			await loadProfiles();
		} catch (error) {
			if (isOffline(error)) $online = false;
			if (error instanceof ApiError) pushToast(error.message, 'error');
		} finally {
			deleting = false;
		}
	}

	const KIND_LABELS: Record<ContainerKind, string> = {
		cookware: 'Kochgeschirr',
		storage: 'Vorratsdose'
	};
</script>

<svelte:head>
	<title>Einstellungen · KitchenForge</title>
</svelte:head>

<h1 class="mb-4 text-2xl font-semibold tracking-tight">Einstellungen</h1>

{#if native}
	<!-- APK only: the Pi's home-network address (SPEC.md section 2). -->
	<section class="mb-4 rounded-2xl border border-zinc-200 bg-white p-4 dark:border-zinc-800 dark:bg-zinc-900">
		<h2 class="mb-1 flex items-center gap-2 font-semibold">
			<House size={18} aria-hidden="true" />
			Server im Heimnetz
		</h2>
		<p class="mb-3 text-sm text-zinc-500 dark:text-zinc-400">
			IP-Adresse des Pi im WLAN. Ohne Port wird 8000 verwendet.
		</p>
		<form class="flex gap-2" onsubmit={saveServer}>
			<input
				type="text"
				inputmode="url"
				autocomplete="off"
				autocapitalize="off"
				spellcheck="false"
				placeholder="192.168.1.20"
				aria-label="Server-IP"
				class="min-h-[44px] min-w-0 flex-1 rounded-lg border border-zinc-300 bg-white px-3 dark:border-zinc-700 dark:bg-zinc-950"
				bind:value={serverInput}
			/>
			<button
				type="submit"
				class="flex min-h-[44px] shrink-0 items-center justify-center gap-2 rounded-lg bg-amber-600 px-4 font-medium text-white hover:bg-amber-700 disabled:opacity-60"
				disabled={serverSaving}
			>
				{serverSaving ? 'Prüfe …' : 'Verbinden'}
			</button>
		</form>
		{#if serverError}
			<p class="mt-2 text-sm text-red-600 dark:text-red-400" role="alert">{serverError}</p>
		{:else if !getServer()}
			<p class="mt-2 text-sm text-amber-700 dark:text-amber-400">
				Noch kein Server eingestellt – ohne ihn zeigt die App keine Daten.
			</p>
		{/if}
	</section>
{/if}

<section class="mb-4 rounded-2xl border border-zinc-200 bg-white p-4 dark:border-zinc-800 dark:bg-zinc-900">
	<h2 class="mb-3 font-semibold">Darstellung</h2>
	<div class="grid grid-cols-3 gap-2" role="radiogroup" aria-label="Design">
		{#each THEME_OPTIONS as option (option.value)}
			<button
				type="button"
				role="radio"
				aria-checked={theme === option.value}
				class="flex min-h-[44px] flex-col items-center justify-center gap-1 rounded-lg border px-3 py-2.5 text-sm font-medium {theme ===
				option.value
					? 'border-amber-600 bg-amber-50 text-amber-800 dark:bg-amber-950/40 dark:text-amber-300'
					: 'border-zinc-300 hover:bg-zinc-100 dark:border-zinc-700 dark:hover:bg-zinc-800'}"
				onclick={() => setTheme(option.value)}
			>
				<option.icon size={18} aria-hidden="true" />
				{option.label}
			</button>
		{/each}
	</div>
</section>

<section class="mb-4 rounded-2xl border border-zinc-200 bg-white p-4 dark:border-zinc-800 dark:bg-zinc-900">
	<h2 class="mb-3 font-semibold">Daten</h2>
	<a
		href="/zutaten"
		class="flex min-h-[44px] items-center justify-between gap-2 rounded-lg border border-zinc-300 px-3 py-2.5 font-medium hover:bg-zinc-100 dark:border-zinc-700 dark:hover:bg-zinc-800"
	>
		<span class="flex items-center gap-2">
			<UtensilsCrossed size={18} aria-hidden="true" />
			Zutatenverwaltung
		</span>
		<span aria-hidden="true">›</span>
	</a>

	<!-- SPEC.md section 9.9: backup export/import. -->
	<div class="mt-3 grid grid-cols-2 gap-2">
		<button
			type="button"
			class="flex min-h-[44px] items-center justify-center gap-2 rounded-lg border border-zinc-300 px-3 py-2.5 font-medium hover:bg-zinc-100 dark:border-zinc-700 dark:hover:bg-zinc-800"
			onclick={exportBackup}
		>
			<Download size={16} aria-hidden="true" />
			Export (JSON)
		</button>
		<label
			class="flex min-h-[44px] cursor-pointer items-center justify-center gap-2 rounded-lg border border-zinc-300 px-3 py-2.5 font-medium hover:bg-zinc-100 dark:border-zinc-700 dark:hover:bg-zinc-800"
		>
			<Upload size={16} aria-hidden="true" />
			Import
			<input
				type="file"
				accept="application/json,.json"
				class="sr-only"
				onchange={onImportFile}
			/>
		</label>
	</div>
	<p class="mt-2 text-xs text-zinc-500 dark:text-zinc-400">
		Der Export lädt einen vollständigen JSON-Dump. Der Import ersetzt alle Daten.
	</p>
</section>

<section class="mb-4 rounded-2xl border border-zinc-200 bg-white p-4 dark:border-zinc-800 dark:bg-zinc-900">
	<h2 class="mb-3 font-semibold">Tara-Profile</h2>
	<p class="mb-3 text-sm text-zinc-500 dark:text-zinc-400">
		Leergewicht von Kochgeschirr und Vorratsdosen. Es wird beim Einräumen und beim
		Netto-Gewicht abgezogen.
	</p>

	{#if profilesFailed}
		<p class="text-sm text-red-600 dark:text-red-400">
			Profile konnten nicht geladen werden.
		</p>
	{:else if profiles.length === 0 && editingId === null}
		<p class="mb-3 text-sm text-zinc-500 dark:text-zinc-400">Noch keine Profile angelegt.</p>
	{/if}

	{#if profiles.length > 0}
		<ul class="mb-3 space-y-2">
			{#each profiles as profile (profile.id)}
				<li
					class="flex items-center justify-between gap-2 rounded-lg border border-zinc-200 px-3 py-2 dark:border-zinc-800"
				>
					<div class="min-w-0">
						<p class="truncate font-medium">{profile.name}</p>
						<p class="text-xs text-zinc-500 dark:text-zinc-400">
							{Math.round(profile.tare_weight_g)} g · {KIND_LABELS[profile.kind]}
						</p>
					</div>
					<div class="flex shrink-0 items-center gap-1">
						<button
							type="button"
							class="flex size-11 items-center justify-center rounded-lg hover:bg-zinc-100 dark:hover:bg-zinc-800"
							aria-label="{profile.name} bearbeiten"
							onclick={() => startEdit(profile)}
						>
							<Pencil size={16} aria-hidden="true" />
						</button>
						<button
							type="button"
							class="flex size-11 items-center justify-center rounded-lg text-red-600 hover:bg-red-50 dark:hover:bg-red-950/40"
							aria-label="{profile.name} löschen"
							onclick={() => (deleteTarget = profile)}
						>
							<Trash2 size={16} aria-hidden="true" />
						</button>
					</div>
				</li>
			{/each}
		</ul>
	{/if}

	<!-- Create / edit form (SPEC.md section 9.9). -->
	{#if editingId !== null}
		<form
			class="space-y-3 rounded-lg border border-amber-300 bg-amber-50/50 p-3 dark:border-amber-900 dark:bg-amber-950/20"
			onsubmit={(event) => {
				event.preventDefault();
				submit();
			}}
		>
			<label class="block">
				<span class="mb-1 block text-sm font-medium">Name</span>
				<input
					type="text"
					bind:value={formName}
					required
					maxlength="100"
					class="min-h-[44px] w-full rounded-lg border border-zinc-300 bg-white px-3 py-2 text-base dark:border-zinc-700 dark:bg-zinc-950"
				/>
			</label>
			<div class="grid grid-cols-2 gap-3">
				<label class="block">
					<span class="mb-1 block text-sm font-medium">Leergewicht (g)</span>
					<input
						type="number"
						inputmode="numeric"
						min="0"
						step="1"
						bind:value={formTare}
						required
						class="min-h-[44px] w-full rounded-lg border border-zinc-300 bg-white px-3 py-2 text-base dark:border-zinc-700 dark:bg-zinc-950"
					/>
				</label>
				<label class="block">
					<span class="mb-1 block text-sm font-medium">Typ</span>
					<select
						bind:value={formKind}
						class="min-h-[44px] w-full rounded-lg border border-zinc-300 bg-white px-3 py-2 text-base dark:border-zinc-700 dark:bg-zinc-950"
					>
						<option value="cookware">Kochgeschirr</option>
						<option value="storage">Vorratsdose</option>
					</select>
				</label>
			</div>
			<div class="flex gap-2">
				<button
					type="submit"
					disabled={saving}
					class="flex min-h-[44px] flex-1 items-center justify-center gap-2 rounded-lg bg-amber-600 px-4 py-2.5 font-medium text-white disabled:opacity-60"
				>
					<Check size={16} aria-hidden="true" />
					{saving ? 'Speichert …' : editingId === 'new' ? 'Anlegen' : 'Speichern'}
				</button>
				<button
					type="button"
					class="flex min-h-[44px] items-center justify-center gap-2 rounded-lg border border-zinc-300 px-4 py-2.5 font-medium hover:bg-zinc-100 dark:border-zinc-700 dark:hover:bg-zinc-800"
					onclick={cancelEdit}
				>
					<X size={16} aria-hidden="true" />
					Abbrechen
				</button>
			</div>
		</form>
	{:else}
		<button
			type="button"
			class="flex min-h-[44px] w-full items-center justify-center gap-2 rounded-lg border border-zinc-300 px-3 py-2.5 text-sm font-medium hover:bg-zinc-100 dark:border-zinc-700 dark:hover:bg-zinc-800"
			onclick={startCreate}
		>
			<Plus size={16} aria-hidden="true" />
			Profil hinzufügen
		</button>
	{/if}
</section>

{#if isNativeApp()}
	<AiSettingsSection device />
{/if}
<AiSettingsSection />

<section class="rounded-2xl border border-zinc-200 bg-white p-4 dark:border-zinc-800 dark:bg-zinc-900">
	<h2 class="mb-3 flex items-center gap-2 font-semibold">
		<Info size={18} aria-hidden="true" />
		Info
	</h2>
	<dl class="space-y-2 text-sm">
		<div class="flex items-center justify-between gap-3">
			<dt class="text-zinc-500 dark:text-zinc-400">App-Version</dt>
			<dd class="font-medium">{health?.version ?? '–'}</dd>
		</div>
		<div class="flex items-start justify-between gap-3">
			<dt class="shrink-0 text-zinc-500 dark:text-zinc-400">DB-Pfad</dt>
			<dd class="break-all text-right font-medium">
				{health?.database ?? '–'}
			</dd>
		</div>
		<div class="flex items-center justify-between gap-3">
			<dt class="text-zinc-500 dark:text-zinc-400">API-Status</dt>
			<dd class="inline-flex items-center gap-1.5 font-medium {pingFailed
				? 'text-red-600 dark:text-red-400'
				: 'text-green-600 dark:text-green-400'}">
				{#if pingFailed}
					nicht erreichbar
				{:else}
					<Check size={14} aria-hidden="true" />
					{health?.status ?? 'prüfe …'}
				{/if}
			</dd>
		</div>
	</dl>
	<p class="mt-3 flex items-center gap-1.5 text-xs text-zinc-500 dark:text-zinc-400">
		<Database size={12} aria-hidden="true" />
		SQLite im WAL-Modus
	</p>
</section>

<ConfirmDialog
	open={deleteTarget !== null}
	title="Profil löschen?"
	message="Das Profil wird entfernt. Es kann nicht gelöscht werden, solange eine Dose oder Kochsession es noch verwendet."
	confirmLabel="Löschen"
	busy={deleting}
	onconfirm={confirmDelete}
	oncancel={() => (deleteTarget = null)}
/>

<!-- SPEC.md section 9.9: the import confirm dialog, "Ersetzt alle Daten". -->
<ConfirmDialog
	open={pendingImport !== null}
	title="Backup einspielen?"
	message="Alle vorhandenen Daten werden ersetzt. Rezepte, Zutaten, Vorrat und Inventar stammen danach ausschließlich aus der gewählten Datei."
	confirmLabel="Ersetzt alle Daten"
	danger={true}
	busy={importing}
	onconfirm={confirmImport}
	oncancel={() => (pendingImport = null)}
/>
