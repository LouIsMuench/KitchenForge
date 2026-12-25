<script lang="ts">
	/**
	 * SPEC.md section 9.9 settings screen.
	 *
	 * Implemented here: dark mode preference, the tare-profile CRUD (SPEC.md
	 * section 12, phase 4), the backup export/import (phase 5), link to the
	 * ingredient management and the info block (app version, database path,
	 * API ping) and the AI import settings (phase 6, AiSettingsSection).
	 * Phase 11e (S1): a grouped list — Verbindung (APK) · Darstellung · Küche
	 * (Tara-Profile in a Sheet, Zutaten) · KI · Daten · Info.
	 */

	import { onMount, untrack } from 'svelte';
	import Icon from '$lib/components/ui/Icon.svelte';
	import AiSettingsSection from '$lib/components/AiSettingsSection.svelte';
	import Button from '$lib/components/ui/Button.svelte';
	import Card from '$lib/components/ui/Card.svelte';
	import ConfirmDialog from '$lib/components/ui/ConfirmDialog.svelte';
	import Field from '$lib/components/ui/Field.svelte';
	import ListItem from '$lib/components/ui/ListItem.svelte';
	import NumberField from '$lib/components/ui/NumberField.svelte';
	import Segmented from '$lib/components/ui/Segmented.svelte';
	import Select from '$lib/components/ui/Select.svelte';
	import type { IconName } from '$lib/icons';
	import Sheet from '$lib/components/ui/Sheet.svelte';
	import Skeleton from '$lib/components/ui/Skeleton.svelte';
	import StatusBadge from '$lib/components/ui/StatusBadge.svelte';
	import {
		ApiError,
		checkServer,
		exportUrl,
		createContainerProfile,
		deleteContainerProfile,
		discardOp,
		fetchHealth,
		importBackup,
		onFreshData,
		retryOp,
		switchServer,
		syncOutbox,
		listContainerProfiles,
		updateContainerProfile
	} from '$lib/api';
	import { activeServer, applyTheme, loadTheme, online, pushToast, storeTheme, type ThemePreference } from '$lib/stores/ui';
	import { failedList, pendingCount } from '$lib/stores/outbox';
	import type { ContainerKind, ContainerProfile } from '$lib/types';
	import { getAddress, getServer, isNativeApp, needsServerSetup, normalizeServer, setAddress, type ServerSlot } from '$lib/server';

	// --- Offline changes (APK only, stage B) ---------------------------------
	let syncing = $state(false);
	async function syncNow() {
		syncing = true;
		const result = await syncOutbox();
		syncing = false;
		if (result && !result.done) pushToast('Pi nicht erreichbar – die Änderungen warten weiter.', 'info');
	}

	// --- Server address (APK only, SPEC.md section 2) ----------------------
	const native = isNativeApp();
	const shown = (slot: ServerSlot) => getAddress(slot)?.replace(/^http:\/\//, '') ?? '';
	const serverInputs = $state({ home: shown('home'), tailscale: shown('tailscale') });
	const serverErrors = $state<Record<ServerSlot, string | null>>({ home: null, tailscale: null });
	let serverSaving = $state(false);
	const bothServers = getAddress('home') !== null && getAddress('tailscale') !== null;
	let slot = $state<ServerSlot>($activeServer);

	async function useSlot(next: ServerSlot) {
		const problem = await switchServer(next);
		pushToast(problem ?? 'Verbunden.', problem ? 'error' : 'success');
	}
	$effect(() => {
		if (slot !== untrack(() => $activeServer)) void useSlot(slot);
	});
	// The offline banner switches too.
	$effect(() => {
		slot = $activeServer;
	});

	/** Probe each changed address and keep it only if KitchenForge answers there. */
	async function saveServer(event: SubmitEvent) {
		event.preventDefault();
		const first = getServer() === null;
		if (!serverInputs.home.trim() && !serverInputs.tailscale.trim()) {
			serverErrors.home = 'Bitte mindestens eine IP angeben, z. B. 192.168.1.20.';
			return;
		}
		serverSaving = true;
		for (const key of ['home', 'tailscale'] as const) {
			const empty = !serverInputs[key].trim();
			const origin = normalizeServer(serverInputs[key]);
			serverErrors[key] = null;
			if (!empty && !origin) serverErrors[key] = 'Bitte eine IP angeben, z. B. 192.168.1.20 oder 192.168.1.20:8000.';
			else if (origin && origin !== getAddress(key)) serverErrors[key] = await checkServer(origin);
			if (!serverErrors[key]) setAddress(key, origin);
		}
		serverSaving = false;
		if (serverErrors.home || serverErrors.tailscale) return;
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
	let profilesLoading = $state(true);
	let profilesFailed = $state(false);
	/** The id being edited, or 'new' while the create sheet is open (11e: a Sheet). */
	let editingId = $state<number | 'new' | null>(null);
	let profileOpen = $state(false);
	let formName = $state('');
	let formTare = $state<number | null>(null);
	let formKind = $state<ContainerKind>('storage');
	let formError = $state<string | null>(null);
	let pristine = '';
	let profileSheet = $state<Sheet>();
	const profileSnapshot = () => JSON.stringify([formName, formTare, formKind]);
	const profileDirty = $derived(profileOpen && profileSnapshot() !== pristine);
	let saving = $state(false);
	let deleteTarget = $state<ContainerProfile | null>(null);
	let deleting = $state(false);

	onMount(async () => {
		theme = loadTheme();
		// APK before its first setup: there is nothing to load yet, and a failed
		// request would wrongly flag the app as offline.
		if (needsServerSetup()) {
			profilesLoading = false;
			return;
		}
		void loadProfiles(); // cached: must not wait for the ping
		await ping();
	});
	onMount(() => onFreshData(() => void loadProfiles()));
	// Reachable again, e.g. after switching the address.
	$effect(() => {
		if ($online && untrack(() => pingFailed)) void ping();
	});

	async function ping() {
		try {
			health = await fetchHealth();
			pingFailed = false;
		} catch {
			pingFailed = true;
		}
	}

	async function loadProfiles() {
		try {
			profiles = await listContainerProfiles();
			profilesFailed = false;
		} catch {
			// request() owns the online flag; the list shows the error in place.
			profilesFailed = true;
		} finally {
			profilesLoading = false;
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

	// TODO(ANNahme): SPEC §9.9 "System | Hell | Dunkel" as a radio list (S1 list style).
	const THEME_OPTIONS: { value: ThemePreference; label: string; icon: IconName }[] = [
		{ value: 'system', label: 'Wie das System', icon: 'brightness_auto' },
		{ value: 'light', label: 'Hell', icon: 'light_mode' },
		{ value: 'dark', label: 'Dunkel', icon: 'dark_mode' }
	];

	function openProfile(profile: ContainerProfile | null) {
		editingId = profile ? profile.id : 'new';
		formName = profile?.name ?? '';
		formTare = profile ? Math.round(profile.tare_weight_g) : null;
		formKind = profile?.kind ?? 'storage';
		formError = null;
		pristine = profileSnapshot();
		profileOpen = true;
	}

	async function submit(event: SubmitEvent) {
		event.preventDefault();
		const name = formName.trim();
		if (!name || formTare === null || formTare < 0) {
			formError = 'Bitte Name und ein Leergewicht ab 0 g angeben.';
			return;
		}
		saving = true;
		formError = null;
		try {
			const payload = { name, tare_weight_g: formTare, kind: formKind };
			if (editingId === 'new') {
				await createContainerProfile(payload);
				pushToast('Profil angelegt.', 'success');
			} else if (editingId !== null) {
				await updateContainerProfile(editingId, payload);
				pushToast('Profil gespeichert.', 'success');
			}
			pristine = profileSnapshot();
			profileOpen = false;
			editingId = null;
			await loadProfiles();
		} catch (error) {
			formError = error instanceof ApiError ? error.message : 'Speichern fehlgeschlagen.';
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
			// A 409 names the dose or cooking run that still uses the profile.
			pushToast(error instanceof ApiError ? error.message : 'Löschen fehlgeschlagen.', 'error');
			deleteTarget = null;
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

{#snippet group(title: string)}
	<h2 class="mt-6 mb-2 px-1 type-title-s text-text">{title}</h2>
{/snippet}

<h1 class="mb-2 type-title-l text-text">Einstellungen</h1>

{#if native}
	<!-- APK only: the Pi's home-network address (SPEC.md section 2). -->
	{@render group('Verbindung')}
	<Card>
		<form class="flex flex-col gap-3" onsubmit={saveServer}>
			<Field
				label="Server im Heimnetz"
				inputmode="url"
				autocomplete="off"
				autocapitalize="off"
				spellcheck="false"
				placeholder="192.168.1.20"
				bind:value={serverInputs.home}
				error={serverErrors.home}
				hint={getServer() ? 'IP-Adresse des Pi im WLAN. Ohne Port wird 8000 verwendet.' : 'Noch kein Server eingestellt – ohne ihn zeigt die App keine Daten.'}
			/>
			<Field
				label="Server über Tailscale"
				inputmode="url"
				autocomplete="off"
				autocapitalize="off"
				spellcheck="false"
				placeholder="100.64.0.20"
				bind:value={serverInputs.tailscale}
				error={serverErrors.tailscale}
				hint="Optional, für unterwegs. Zum Speichern muss Tailscale auf dem Handy an sein."
			/>
			<Button type="submit" variant="tonal" icon="home" loading={serverSaving}>Speichern</Button>
		</form>
		{#if bothServers}
			<div class="mt-4">
				<p class="mb-2 type-label-m text-text-2">Verbinden über</p>
				<Segmented
					label="Verbinden über"
					bind:value={slot}
					options={[
						{ value: 'home', label: 'Heimnetz' },
						{ value: 'tailscale', label: 'Tailscale' }
					]}
				/>
			</div>
		{/if}
	</Card>

	<!-- Stage B: what the outbox still holds; failed changes can be retried or dropped. -->
	<Card class="mt-3 flex flex-col gap-3">
		<h3 id="offline-aenderungen" class="type-title-s text-text">Offline-Änderungen</h3>
		{#if $pendingCount === 0 && $failedList.length === 0}
			<p class="type-body-m text-text-2">Alle Änderungen sind auf dem Pi.</p>
		{/if}
		{#if $pendingCount > 0}
			<p class="type-body-m text-text">
				{$pendingCount === 1 ? '1 Änderung wartet' : `${$pendingCount} Änderungen warten`} auf den Abgleich mit dem Pi.
			</p>
			<Button variant="tonal" icon="refresh" loading={syncing} onclick={syncNow}>Jetzt abgleichen</Button>
		{/if}
		{#if $failedList.length > 0}
			<ul class="flex flex-col gap-3" aria-label="Nicht übernommene Änderungen">
				{#each $failedList as op (op.id)}
					<li class="flex flex-col gap-2 rounded-xl border border-border p-3">
						<p class="type-body-l text-text">{op.label}</p>
						<p class="type-body-m text-danger">{op.error}</p>
						<div class="flex flex-wrap gap-2">
							<Button variant="tonal" icon="refresh" onclick={() => void retryOp(op.id)}>Erneut versuchen</Button>
							<Button variant="text" icon="delete" onclick={() => discardOp(op.id)}>Verwerfen</Button>
						</div>
					</li>
				{/each}
			</ul>
		{/if}
	</Card>
{/if}

{@render group('Darstellung')}
<!-- A radio list, not a Segmented: three labels with the check did not fit
     at 360 px and 130 % text (truncation probe). -->
<Card class="px-2 py-1">
	<div role="radiogroup" aria-label="Design">
		{#each THEME_OPTIONS as option (option.value)}
			<button
				type="button"
				role="radio"
				aria-checked={theme === option.value}
				class="flex min-h-14 w-full items-center gap-4 rounded-xl px-2 text-left active:bg-surface-2"
				onclick={() => setTheme(option.value)}
			>
				<Icon name={option.icon} class="text-text-2" />
				<span class="min-w-0 flex-1 type-body-l text-text">{option.label}</span>
				{#if theme === option.value}<Icon name="check" class="text-primary" />{/if}
			</button>
		{/each}
	</div>
</Card>

{@render group('Küche')}
<Card class="px-2 py-1">
	<p class="px-2 pt-2 type-label-m text-text-2" id="tara-title">Tara-Profile</p>
	{#if profilesLoading}
		<div class="flex flex-col gap-2 p-2" aria-busy="true">
			<Skeleton class="h-12 w-full" /><Skeleton class="h-12 w-full" />
		</div>
	{:else if profilesFailed}
		<div class="flex flex-wrap items-center gap-2 p-2">
			<p class="min-w-0 flex-1 type-body-m text-danger">Profile konnten nicht geladen werden.</p>
			<Button variant="text" icon="refresh" onclick={loadProfiles}>Erneut versuchen</Button>
		</div>
	{:else}
		<ul aria-labelledby="tara-title">
			{#each profiles as profile (profile.id)}
				<li>
					<ListItem
						icon={profile.kind === 'cookware' ? 'skillet' : 'takeout_dining'}
						headline={profile.name}
						supporting="{Math.round(profile.tare_weight_g)} g · {KIND_LABELS[profile.kind]}"
						onclick={() => openProfile(profile)}
						chevron
					/>
				</li>
			{/each}
		</ul>
		{#if profiles.length === 0}
			<p class="px-2 py-2 type-body-m text-text-2">Noch keine Profile. Leergewichte werden beim Wiegen und Einräumen abgezogen.</p>
		{/if}
		<button
			type="button"
			class="flex min-h-14 w-full items-center gap-4 rounded-xl px-2 text-left type-label-l text-primary active:bg-surface-2"
			onclick={() => openProfile(null)}
		>
			<Icon name="add" />Profil hinzufügen
		</button>
	{/if}
	<div class="border-t border-border"></div>
	<ListItem icon="grocery" headline="Zutaten" supporting="Nährwerte, Haltbarkeit, Barcode" href="/zutaten" />
</Card>

{@render group('KI')}
<div class="flex flex-col gap-3">
	{#if native}
		<AiSettingsSection device />
	{/if}
	<AiSettingsSection />
</div>

{@render group('Daten')}
<Card class="px-2 py-1">
	<!-- A navigation on purpose: the browser downloads, the APK's BackupDownloadPlugin catches it. -->
	<ListItem icon="download" headline="Export (JSON)" supporting="Vollständige Sicherung herunterladen" onclick={exportBackup} />
	<label
		class="flex min-h-14 cursor-pointer items-center gap-4 rounded-xl px-2 py-2 active:bg-surface-2 has-focus-visible:outline-2 has-focus-visible:outline-primary"
	>
		<Icon name="upload" class="text-text-2" />
		<span class="flex min-w-0 flex-1 flex-col">
			<span class="type-title-s text-text">Import</span>
			<span class="type-body-m text-text-2">Ersetzt alle Daten durch eine Sicherung</span>
		</span>
		<input type="file" accept="application/json,.json" class="sr-only" onchange={onImportFile} />
	</label>
</Card>

{@render group('Info')}
<Card>
	<dl class="flex flex-col gap-3 type-body-m">
		<div class="flex items-center justify-between gap-3">
			<dt class="text-text-2">App-Version</dt>
			<dd class="font-num text-text">{health?.version ?? '–'}</dd>
		</div>
		<div class="flex items-start justify-between gap-3">
			<dt class="shrink-0 text-text-2">Datenbank</dt>
			<dd class="min-w-0 text-right break-all text-text">{health?.database ?? '–'}</dd>
		</div>
		<div class="flex items-center justify-between gap-3">
			<dt class="text-text-2">Server</dt>
			<dd>
				{#if pingFailed}
					<StatusBadge status="bad" label="nicht erreichbar" />
				{:else if health}
					<StatusBadge status="ok" label="erreichbar" />
				{:else}
					<span class="text-text-2">prüfe …</span>
				{/if}
			</dd>
		</div>
	</dl>
</Card>

<Sheet
	bind:this={profileSheet}
	bind:open={profileOpen}
	title={editingId === 'new' ? 'Neues Tara-Profil' : 'Tara-Profil bearbeiten'}
	dismissable={false}
	dirty={profileDirty}
>
	<form id="profile-form" class="flex flex-col gap-4" onsubmit={submit} novalidate>
		<Field label="Name" bind:value={formName} required maxlength={100} autocomplete="off" placeholder="z. B. Glasbox 1 l" />
		<NumberField label="Leergewicht" unit="g" inputmode="numeric" min={0} bind:value={formTare} />
		<Select
			label="Typ"
			bind:value={formKind}
			options={[
				{ value: 'cookware', label: 'Kochgeschirr (Topf, Pfanne)' },
				{ value: 'storage', label: 'Vorratsdose' }
			]}
		/>
		{#if formError}
			<p class="flex items-start gap-2 type-body-m text-danger" role="alert">
				<Icon name="error" size={20} class="shrink-0" />{formError}
			</p>
		{/if}
		{#if editingId !== 'new' && editingId !== null}
			{@const current = profiles.find((p) => p.id === editingId)}
			<Button
				variant="text"
				icon="delete"
				write
				class="self-start px-3! text-danger!"
				onclick={() => {
					pristine = profileSnapshot();
					profileOpen = false;
					deleteTarget = current ?? null;
				}}>Profil löschen</Button
			>
		{/if}
	</form>
	{#snippet actions()}
		<Button variant="text" onclick={() => profileSheet?.requestClose()}>Abbrechen</Button>
		<Button type="submit" write form="profile-form" loading={saving}>{editingId === 'new' ? 'Anlegen' : 'Speichern'}</Button>
	{/snippet}
</Sheet>

<ConfirmDialog
	open={deleteTarget !== null}
	title="Profil löschen?"
	message={deleteTarget
		? `„${deleteTarget.name}“ wird gelöscht. Solange eine Dose oder ein Kochvorgang es verwendet, geht das nicht.`
		: ''}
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
