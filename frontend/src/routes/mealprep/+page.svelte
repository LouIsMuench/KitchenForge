<script lang="ts">
	/**
	 * SPEC.md section 9.6 mealprep screen with the tabs "Einräumen" | "Inventar".
	 *
	 * Einräumen: pick a source (a cook session via `?session=`, preferred, or a
	 * recipe with a typed weight), see the MHD preview computed from the weakest
	 * ingredient, then split the dish across storage containers with a live
	 * remaining-weight footer. The MHD itself is only ever computed by the
	 * backend; `$lib/mhd.ts` mirrors it for the live preview.
	 *
	 * Inventar: every unconsumed container sorted by `expires_at` ascending with
	 * a colour countdown, plus the "Verbraucht" and "Löschen" row actions.
	 */

	import { onMount } from 'svelte';
	import { page } from '$app/state';
	import {
		AlertTriangle,
		Check,
		Package,
		Plus,
		Refrigerator,
		Snowflake,
		Trash2,
		Utensils
	} from 'lucide-svelte';
	import ConfirmDialog from '$lib/components/ConfirmDialog.svelte';
	import {
		ApiError,
		deleteBatch,
		getBatchOverview,
		isOffline,
		listBatches,
		listContainerProfiles,
		listCookSessions,
		listRecipes,
		saveManualBatches,
		saveSessionBatches,
		updateBatch
	} from '$lib/api';
	import {
		expiryClass,
		expiryLevel,
		formatCountdown,
		formatDate,
		needsFreezerConfirmation,
		parseIsoDate,
		remainingGrams,
		totalFillG
	} from '$lib/mhd';
	import { online, pushToast } from '$lib/stores/ui';
	import type {
		Batch,
		BatchOverview,
		ContainerProfile,
		CookSession,
		RecipeSummary,
		StorageLocation
	} from '$lib/types';

	type Tab = 'einraeumen' | 'inventar';
	type Source = 'session' | 'recipe';

	/** One split row: a storage container, its gross weight and its storage. */
	interface SplitLine {
		key: number;
		container_profile_id: number | null;
		gross_weight_g: string;
		storage: StorageLocation;
	}

	let tab = $state<Tab>('einraeumen');
	let loading = $state(true);
	let failed = $state(false);

	// --- Einräumen: source -------------------------------------------------
	let source = $state<Source>('session');
	let sessions = $state<CookSession[]>([]);
	let recipes = $state<RecipeSummary[]>([]);
	let selectedSessionId = $state<number | null>(null);
	let selectedRecipeId = $state<number | null>(null);
	/** The manually typed finished weight (recipe source, SPEC.md 9.6). */
	let manualWeight = $state('');

	// --- Einräumen: preview + split ---------------------------------------
	let overview = $state<BatchOverview | null>(null);
	let storageProfiles = $state<ContainerProfile[]>([]);
	let lines = $state<SplitLine[]>([]);
	let confirmedFreezer = $state(false);
	let saving = $state(false);
	let lineKey = 0;

	// --- Inventar ----------------------------------------------------------
	let inventory = $state<Batch[]>([]);
	let deleteTarget = $state<Batch | null>(null);
	let deleting = $state(false);
	let busyBatchId = $state<number | null>(null);

	const sessionParam = $derived(Number(page.url.searchParams.get('session')) || 0);
	const recipeParam = $derived(Number(page.url.searchParams.get('recipe')) || 0);

	onMount(async () => {
		try {
			const [sessionList, recipeList, profiles, batches] = await Promise.all([
				listCookSessions(),
				listRecipes(),
				listContainerProfiles('storage'),
				listBatches()
			]);
			sessions = sessionList.filter((item) => item.status !== 'cancelled');
			recipes = recipeList;
			storageProfiles = profiles;
			inventory = batches;
			$online = true;
			await initialiseSource();
		} catch (error) {
			failed = true;
			if (isOffline(error)) {
				$online = false;
			} else if (error instanceof ApiError) {
				pushToast(error.message, 'error');
			}
		} finally {
			loading = false;
		}
	});

	/** Apply `?session=` (preferred) or `?recipe=` (SPEC.md 9.6). */
	async function initialiseSource() {
		if (sessionParam && sessions.some((item) => item.id === sessionParam)) {
			source = 'session';
			selectedSessionId = sessionParam;
		} else if (recipeParam && recipes.some((item) => item.id === recipeParam)) {
			source = 'recipe';
			selectedRecipeId = recipeParam;
		} else {
			const first = sessions[0];
			if (first) {
				selectedSessionId = first.id;
			} else if (recipes[0]) {
				source = 'recipe';
				selectedRecipeId = recipes[0].id;
			}
		}
		await loadOverview();
	}

	/** Fetch the MHD preview for the current source. */
	async function loadOverview() {
		overview = null;
		if (source === 'session') {
			if (selectedSessionId === null) return;
			try {
				overview = await getBatchOverview({ sessionId: selectedSessionId });
				manualWeight = overview.cooked_weight_g ? String(Math.round(overview.cooked_weight_g)) : '';
			} catch (error) {
				reportError(error);
			}
		} else {
			if (selectedRecipeId === null) return;
			try {
				overview = await getBatchOverview({
					recipeId: selectedRecipeId,
					cookedWeightG: manualWeight ? Number(manualWeight) : undefined
				});
			} catch (error) {
				reportError(error);
			}
		}
		confirmedFreezer = false;
		seedLines();
	}

	/**
	 * Pre-fill the split: the session's stored containers when revisiting it,
	 * otherwise one row that holds the whole dish.
	 */
	function seedLines() {
		if (!overview) {
			lines = [];
			return;
		}
		const stored = overview.batches;
		if (stored.length > 0) {
			lines = stored.map((batch) => ({
				key: ++lineKey,
				container_profile_id: batch.container_profile_id,
				gross_weight_g: String(
					Math.round(batch.fill_weight_g + tareOf(batch.container_profile_id))
				),
				storage: batch.storage
			}));
			return;
		}
		const first = storageProfiles[0]?.id ?? null;
		const total = cookedWeight();
		lines = [
			{
				key: ++lineKey,
				container_profile_id: first,
				gross_weight_g: total !== null ? String(Math.round(total + tareOf(first))) : '',
				storage: 'fridge'
			}
		];
	}

	function tareOf(profileId: number | null): number {
		if (profileId === null) return 0;
		return storageProfiles.find((profile) => profile.id === profileId)?.tare_weight_g ?? 0;
	}

	/** The dish's finished weight: the session's end weight or the typed one. */
	function cookedWeight(): number | null {
		if (source === 'session') return overview?.cooked_weight_g ?? null;
		const typed = Number(manualWeight);
		return manualWeight && Number.isFinite(typed) && typed > 0 ? typed : null;
	}

	/** Net weight of a row: gross minus the container's tare (SPEC.md 6.4). */
	function netOf(line: SplitLine): number {
		const gross = Number(line.gross_weight_g);
		if (!line.gross_weight_g || !Number.isFinite(gross)) return 0;
		return Math.max(0, Math.round(gross - tareOf(line.container_profile_id)));
	}

	const total = $derived(totalFillG(lines.map((line) => ({ fill_weight_g: netOf(line) }))));
	const remaining = $derived(remainingGrams(total, cookedWeight()));
	const overrun = $derived(remaining !== null && total > (cookedWeight() ?? 0));
	const blockerNames = $derived(overview ? overview.freezer_blockers : []);
	const freezingSelected = $derived(lines.some((line) => line.storage === 'freezer'));
	const freezerWarning = $derived(
		blockerNames.length > 0 && freezingSelected && !confirmedFreezer
	);
	const canSave = $derived(
		lines.length > 0 &&
			!overrun &&
			lines.every((line) => line.container_profile_id !== null && netOf(line) > 0) &&
			!freezerWarning &&
			!saving
	);

	function addLine() {
		lines = [
			...lines,
			{
				key: ++lineKey,
				container_profile_id: storageProfiles[0]?.id ?? null,
				gross_weight_g: '',
				storage: 'fridge'
			}
		];
	}

	function removeLine(key: number) {
		lines = lines.filter((line) => line.key !== key);
	}

	function setStorage(key: number, storage: StorageLocation) {
		lines = lines.map((line) => (line.key === key ? { ...line, storage } : line));
	}

	function reportError(error: unknown) {
		if (isOffline(error)) {
			$online = false;
			pushToast('Offline – bitte später erneut versuchen.', 'error');
		} else if (error instanceof ApiError) {
			pushToast(error.message, 'error');
		}
	}

	async function save() {
		if (!overview || !canSave) return;
		saving = true;
		const batches = lines.map((line) => ({
			container_profile_id: line.container_profile_id as number,
			fill_weight_g: netOf(line),
			storage: line.storage
		}));
		try {
			if (source === 'session' && selectedSessionId !== null) {
				await saveSessionBatches(selectedSessionId, {
					batches,
					confirmed_freezer_warnings: confirmedFreezer
				});
			} else {
				await saveManualBatches({
					recipe_id: overview.recipe_id,
					cooked_weight_g: cookedWeight() ?? undefined,
					batches,
					confirmed_freezer_warnings: confirmedFreezer
				});
			}
			inventory = await listBatches();
			$online = true;
			pushToast(`${batches.length} Dose(n) eingeräumt.`, 'success');
			tab = 'inventar';
		} catch (error) {
			reportError(error);
		} finally {
			saving = false;
		}
	}

	async function consume(batch: Batch) {
		busyBatchId = batch.id;
		try {
			await updateBatch(batch.id, { consumed: true });
			inventory = await listBatches();
			pushToast('Als verbraucht markiert.', 'success');
		} catch (error) {
			reportError(error);
		} finally {
			busyBatchId = null;
		}
	}

	async function confirmDelete() {
		if (!deleteTarget) return;
		deleting = true;
		try {
			await deleteBatch(deleteTarget.id);
			inventory = await listBatches();
			pushToast('Dose gelöscht.', 'success');
			deleteTarget = null;
		} catch (error) {
			reportError(error);
		} finally {
			deleting = false;
		}
	}

	function expiryOf(value: string | null): Date | null {
		return parseIsoDate(value);
	}
</script>

<svelte:head>
	<title>Mealprep · KitchenForge</title>
	<meta name="description" content="Gerichte auf Dosen aufteilen und das MHD verfolgen." />
</svelte:head>

<h1 class="mb-4 text-2xl font-semibold tracking-tight">Mealprep</h1>

<!-- SPEC.md section 9.6: the two tabs. -->
<div class="mb-4 grid grid-cols-2 gap-2" role="tablist" aria-label="Mealprep">
	<button
		type="button"
		role="tab"
		aria-selected={tab === 'einraeumen'}
		class="min-h-[44px] rounded-lg border px-3 py-2.5 text-sm font-medium {tab === 'einraeumen'
			? 'border-amber-600 bg-amber-50 text-amber-800 dark:bg-amber-950/40 dark:text-amber-300'
			: 'border-zinc-300 hover:bg-zinc-100 dark:border-zinc-700 dark:hover:bg-zinc-800'}"
		onclick={() => (tab = 'einraeumen')}
	>
		Einräumen
	</button>
	<button
		type="button"
		role="tab"
		aria-selected={tab === 'inventar'}
		class="min-h-[44px] rounded-lg border px-3 py-2.5 text-sm font-medium {tab === 'inventar'
			? 'border-amber-600 bg-amber-50 text-amber-800 dark:bg-amber-950/40 dark:text-amber-300'
			: 'border-zinc-300 hover:bg-zinc-100 dark:border-zinc-700 dark:hover:bg-zinc-800'}"
		onclick={() => (tab = 'inventar')}
	>
		Inventar
		{#if inventory.length > 0}
			<span class="ml-1 text-xs text-zinc-500 dark:text-zinc-400">({inventory.length})</span>
		{/if}
	</button>
</div>

{#if loading}
	<div class="space-y-3">
		{#each { length: 3 } as _, index (index)}
			<div class="h-24 animate-pulse rounded-2xl bg-zinc-200 dark:bg-zinc-800"></div>
		{/each}
	</div>
{:else if failed}
	<div class="rounded-xl border border-dashed border-zinc-300 px-6 py-12 text-center dark:border-zinc-700">
		<p class="mb-1 font-medium">Mealprep konnte nicht geladen werden</p>
		<p class="mb-4 text-sm text-zinc-500 dark:text-zinc-400">
			Prüfe die Verbindung und lade die Seite neu.
		</p>
		<button
			type="button"
			class="rounded-lg bg-amber-600 px-4 py-2.5 font-medium text-white"
			onclick={() => location.reload()}
		>
			Neu laden
		</button>
	</div>
{:else if tab === 'einraeumen'}
	{#if sessions.length === 0 && recipes.length === 0}
		<div
			class="flex flex-col items-center justify-center gap-3 rounded-xl border border-dashed border-zinc-300 px-6 py-16 text-center dark:border-zinc-700"
		>
			<Package class="text-zinc-400" size={40} aria-hidden="true" />
			<p class="text-lg font-medium">Noch nichts einzuräumen</p>
			<p class="text-sm text-zinc-500 dark:text-zinc-400">
				Lege zuerst ein Rezept an oder schließe eine Kochsession ab.
			</p>
			<a
				href="/rezepte/neu"
				class="flex min-h-[44px] items-center gap-2 rounded-lg bg-amber-600 px-4 py-2.5 font-medium text-white"
			>
				<Plus size={18} aria-hidden="true" />
				Rezept anlegen
			</a>
		</div>
	{:else}
		<!-- 1. Source: a session (preferred) or a recipe + weight (SPEC.md 9.6). -->
		<section class="mb-4 rounded-2xl border border-zinc-200 bg-white p-4 dark:border-zinc-800 dark:bg-zinc-900">
			<h2 class="mb-3 font-semibold">Quelle</h2>
			<div class="mb-3 grid grid-cols-2 gap-2" role="radiogroup" aria-label="Quelle">
				<button
					type="button"
					role="radio"
					aria-checked={source === 'session'}
					disabled={sessions.length === 0}
					class="min-h-[44px] rounded-lg border px-3 py-2 text-sm font-medium disabled:opacity-40 {source ===
					'session'
						? 'border-amber-600 bg-amber-50 text-amber-800 dark:bg-amber-950/40 dark:text-amber-300'
						: 'border-zinc-300 hover:bg-zinc-100 dark:border-zinc-700 dark:hover:bg-zinc-800'}"
					onclick={async () => {
						source = 'session';
						await loadOverview();
					}}
				>
					Kochsession
				</button>
				<button
					type="button"
					role="radio"
					aria-checked={source === 'recipe'}
					class="min-h-[44px] rounded-lg border px-3 py-2 text-sm font-medium {source === 'recipe'
						? 'border-amber-600 bg-amber-50 text-amber-800 dark:bg-amber-950/40 dark:text-amber-300'
						: 'border-zinc-300 hover:bg-zinc-100 dark:border-zinc-700 dark:hover:bg-zinc-800'}"
					onclick={async () => {
						source = 'recipe';
						await loadOverview();
					}}
				>
					Manuell
				</button>
			</div>

			{#if source === 'session'}
				<label class="block">
					<span class="mb-1 block text-sm font-medium">Session</span>
					<select
						bind:value={selectedSessionId}
						onchange={loadOverview}
						class="min-h-[44px] w-full rounded-lg border border-zinc-300 bg-white px-3 py-2 text-sm dark:border-zinc-700 dark:bg-zinc-900"
					>
						{#each sessions as item (item.id)}
							<option value={item.id}>
								{item.recipe_title} · {item.status === 'completed' ? 'fertig' : 'läuft'} · {new Date(
									item.started_at
								).toLocaleDateString('de-DE')}
							</option>
						{/each}
					</select>
				</label>
			{:else}
				<div class="grid gap-3 sm:grid-cols-2">
					<label class="block">
						<span class="mb-1 block text-sm font-medium">Rezept</span>
						<select
							bind:value={selectedRecipeId}
							onchange={loadOverview}
							class="min-h-[44px] w-full rounded-lg border border-zinc-300 bg-white px-3 py-2 text-sm dark:border-zinc-700 dark:bg-zinc-900"
						>
							{#each recipes as item (item.id)}
								<option value={item.id}>{item.title}</option>
							{/each}
						</select>
					</label>
					<label class="block">
						<span class="mb-1 block text-sm font-medium">Gekochtes Gewicht (g)</span>
						<input
							type="number"
							inputmode="numeric"
							min="1"
							step="1"
							bind:value={manualWeight}
							onchange={loadOverview}
							class="min-h-[44px] w-full rounded-lg border border-zinc-300 bg-white px-3 py-2 text-base dark:border-zinc-700 dark:bg-zinc-950"
						/>
					</label>
				</div>
			{/if}
		</section>

		{#if overview}
			<!-- 2. MHD preview: both storages plus the ingredient 🟢🟡🔴 list. -->
			<section class="mb-4 rounded-2xl border border-zinc-200 bg-white p-4 dark:border-zinc-800 dark:bg-zinc-900">
				<h2 class="mb-3 font-semibold">MHD-Vorschau</h2>
				<div class="grid gap-2 sm:grid-cols-2">
					<div class="rounded-lg bg-zinc-100 px-3 py-2 dark:bg-zinc-800">
						<p class="flex items-center gap-1.5 text-xs text-zinc-500 dark:text-zinc-400">
							<Refrigerator size={14} aria-hidden="true" />
							Kühlschrank haltbar bis
						</p>
						<p class="font-semibold">
							{overview.fridge_expires_at ? formatDate(expiryOf(overview.fridge_expires_at)) : 'unbekannt'}
						</p>
						{#if overview.fridge_limiting_ingredient}
							<p class="text-xs text-zinc-500 dark:text-zinc-400">
								schwächstes Glied: {overview.fridge_limiting_ingredient}
							</p>
						{/if}
					</div>
					<div class="rounded-lg bg-zinc-100 px-3 py-2 dark:bg-zinc-800">
						<p class="flex items-center gap-1.5 text-xs text-zinc-500 dark:text-zinc-400">
							<Snowflake size={14} aria-hidden="true" />
							TK haltbar bis
						</p>
						<p class="font-semibold">
							{overview.freezer_expires_at ? formatDate(expiryOf(overview.freezer_expires_at)) : 'unbekannt'}
						</p>
						{#if overview.freezer_limiting_ingredient}
							<p class="text-xs text-zinc-500 dark:text-zinc-400">
								schwächstes Glied: {overview.freezer_limiting_ingredient}
							</p>
						{/if}
					</div>
				</div>

				{#if overview.ingredients.length > 0}
					<ul class="mt-3 space-y-1 text-sm">
						{#each overview.ingredients as ingredient (ingredient.id)}
							<li class="flex items-center gap-2">
								<span aria-hidden="true">
									{#if ingredient.freezer_suitability === 'green'}🟢
									{:else if ingredient.freezer_suitability === 'yellow'}🟡
									{:else if ingredient.freezer_suitability === 'red'}🔴
									{:else}⚪{/if}
								</span>
								<span class="flex-1">{ingredient.name}</span>
								<span class="text-xs text-zinc-500 dark:text-zinc-400">
									{#if ingredient.shelf_life_fridge_days !== null}
										KS {ingredient.shelf_life_fridge_days} T
									{/if}
									{#if ingredient.shelf_life_freezer_months !== null}
										· TK {ingredient.shelf_life_freezer_months} Mon.
									{/if}
								</span>
							</li>
						{/each}
					</ul>
				{/if}
			</section>

			<!-- 3. Split rows (SPEC.md 9.6). -->
			<section class="mb-4 rounded-2xl border border-zinc-200 bg-white p-4 dark:border-zinc-800 dark:bg-zinc-900">
				<h2 class="mb-3 font-semibold">Aufteilung</h2>

				{#if storageProfiles.length === 0}
					<p class="text-sm text-zinc-500 dark:text-zinc-400">
						Es gibt noch keine Vorratsdosen-Profile. Lege sie in den
						<a href="/einstellungen" class="font-medium text-amber-700 underline dark:text-amber-400">Einstellungen</a>
						an.
					</p>
				{:else}
					<ul class="space-y-3">
						{#each lines as line (line.key)}
							<li class="rounded-xl border border-zinc-200 p-3 dark:border-zinc-800">
								<div class="mb-2 flex items-center gap-2">
									<label class="flex-1">
										<span class="sr-only">Dosen-Profil</span>
										<select
											bind:value={line.container_profile_id}
											class="min-h-[44px] w-full rounded-lg border border-zinc-300 bg-white px-3 py-2 text-sm dark:border-zinc-700 dark:bg-zinc-900"
										>
											{#each storageProfiles as profile (profile.id)}
												<option value={profile.id}>
													{profile.name} ({profile.tare_weight_g} g Tara)
												</option>
											{/each}
										</select>
									</label>
									<button
										type="button"
										class="flex size-11 items-center justify-center rounded-lg text-red-600 hover:bg-red-50 dark:hover:bg-red-950/40"
										aria-label="Dose entfernen"
										onclick={() => removeLine(line.key)}
									>
										<Trash2 size={18} aria-hidden="true" />
									</button>
								</div>

								<div class="mb-2 grid grid-cols-2 gap-2">
									<label class="block">
										<span class="mb-1 block text-xs font-medium text-zinc-500 dark:text-zinc-400">
											Bruttogewicht (g)
										</span>
										<input
											type="number"
											inputmode="numeric"
											min="0"
											step="1"
											bind:value={line.gross_weight_g}
											class="min-h-[44px] w-full rounded-lg border border-zinc-300 bg-white px-3 py-2 text-base dark:border-zinc-700 dark:bg-zinc-950"
										/>
									</label>
									<div>
										<span class="mb-1 block text-xs font-medium text-zinc-500 dark:text-zinc-400">
											Netto
										</span>
										<p class="flex min-h-[44px] items-center font-semibold">
											{netOf(line)} g
										</p>
									</div>
								</div>

								<!-- Storage toggle: fridge / freezer (SPEC.md 9.6). -->
								<div class="grid grid-cols-2 gap-2" role="radiogroup" aria-label="Lagerung">
									<button
										type="button"
										role="radio"
										aria-checked={line.storage === 'fridge'}
										class="flex min-h-[44px] items-center justify-center gap-1.5 rounded-lg border px-3 py-2 text-sm font-medium {line.storage ===
										'fridge'
											? 'border-amber-600 bg-amber-50 text-amber-800 dark:bg-amber-950/40 dark:text-amber-300'
											: 'border-zinc-300 hover:bg-zinc-100 dark:border-zinc-700 dark:hover:bg-zinc-800'}"
										onclick={() => setStorage(line.key, 'fridge')}
									>
										<Refrigerator size={16} aria-hidden="true" />
										Kühlschrank
									</button>
									<button
										type="button"
										role="radio"
										aria-checked={line.storage === 'freezer'}
										class="flex min-h-[44px] items-center justify-center gap-1.5 rounded-lg border px-3 py-2 text-sm font-medium {line.storage ===
										'freezer'
											? 'border-amber-600 bg-amber-50 text-amber-800 dark:bg-amber-950/40 dark:text-amber-300'
											: 'border-zinc-300 hover:bg-zinc-100 dark:border-zinc-700 dark:hover:bg-zinc-800'}"
										onclick={() => setStorage(line.key, 'freezer')}
									>
										<Snowflake size={16} aria-hidden="true" />
										TK
									</button>
								</div>
							</li>
						{/each}
					</ul>

					<button
						type="button"
						class="mt-3 flex min-h-[44px] w-full items-center justify-center gap-2 rounded-lg border border-zinc-300 px-3 py-2.5 text-sm font-medium hover:bg-zinc-100 dark:border-zinc-700 dark:hover:bg-zinc-800"
						onclick={addLine}
					>
						<Plus size={16} aria-hidden="true" />
						Dose
					</button>
				{/if}
			</section>

			<!-- 🔴 warning (SPEC.md 6.5): the save stays blocked until confirmed. -->
			{#if freezerWarning}
				<div
					class="mb-4 rounded-2xl border border-red-300 bg-red-50 p-4 dark:border-red-900 dark:bg-red-950/40"
					role="alert"
				>
					<p class="mb-2 flex items-start gap-2 font-medium text-red-800 dark:text-red-300">
						<AlertTriangle size={18} class="mt-0.5 shrink-0" aria-hidden="true" />
						<span>
							⚠️ {blockerNames.join(', ')} {blockerNames.length === 1 ? 'ist' : 'sind'} nicht zum
							Einfrieren geeignet
						</span>
					</p>
					<label class="flex min-h-[44px] items-center gap-2 text-sm font-medium text-red-800 dark:text-red-300">
						<input
							type="checkbox"
							bind:checked={confirmedFreezer}
							class="size-5 accent-red-600"
						/>
						Trotzdem einfrieren
					</label>
				</div>
			{/if}
		{/if}
	{/if}
{:else}
	<!-- Inventar (SPEC.md 9.6). -->
	{#if inventory.length === 0}
		<div
			class="flex flex-col items-center justify-center gap-3 rounded-xl border border-dashed border-zinc-300 px-6 py-16 text-center dark:border-zinc-700"
		>
			<Package class="text-zinc-400" size={40} aria-hidden="true" />
			<p class="text-lg font-medium">Inventar ist leer</p>
			<p class="text-sm text-zinc-500 dark:text-zinc-400">
				Räume im Tab „Einräumen" ein Gericht auf Dosen auf.
			</p>
		</div>
	{:else}
		<p class="mb-2 text-xs text-zinc-500 dark:text-zinc-400">
			{inventory.length} Dose(n) · sortiert nach Haltbarkeit
		</p>
		<ul class="space-y-2">
			{#each inventory as batch (batch.id)}
				{@const level = expiryLevel(expiryOf(batch.expires_at))}
				<li class="rounded-2xl border border-zinc-200 bg-white p-4 dark:border-zinc-800 dark:bg-zinc-900">
					<div class="mb-2 flex items-start justify-between gap-2">
						<div class="min-w-0">
							<p class="flex items-center gap-1.5 font-medium">
								{#if batch.storage === 'freezer'}
									<span aria-label="Tiefkühl">❄️</span>
								{:else}
									<Refrigerator size={16} aria-hidden="true" class="text-sky-600 dark:text-sky-400" />
								{/if}
								<span class="truncate">{batch.recipe_title}</span>
							</p>
							<p class="text-sm text-zinc-500 dark:text-zinc-400">
								{batch.container_name} · {Math.round(batch.fill_weight_g)} g
							</p>
						</div>
						<p class="shrink-0 text-right text-sm {expiryClass(level)}">
							<span class="block text-xs text-zinc-500 dark:text-zinc-400">Haltbar bis</span>
							<span class="font-semibold">
								{batch.expires_at ? formatDate(expiryOf(batch.expires_at)) : 'unbekannt'}
							</span>
							<span class="block text-xs">{formatCountdown(expiryOf(batch.expires_at))}</span>
						</p>
					</div>
					<div class="flex gap-2">
						<button
							type="button"
							class="flex min-h-[44px] flex-1 items-center justify-center gap-1.5 rounded-lg bg-amber-600 px-3 py-2 text-sm font-medium text-white disabled:opacity-50"
							disabled={busyBatchId === batch.id}
							onclick={() => consume(batch)}
						>
							<Check size={16} aria-hidden="true" />
							Verbraucht
						</button>
						<button
							type="button"
							class="flex min-h-[44px] items-center justify-center gap-1.5 rounded-lg border border-zinc-300 px-3 py-2 text-sm font-medium text-red-600 hover:bg-red-50 dark:border-zinc-700 dark:hover:bg-red-950/40"
							onclick={() => (deleteTarget = batch)}
						>
							<Trash2 size={16} aria-hidden="true" />
							Löschen
						</button>
					</div>
				</li>
			{/each}
		</ul>
	{/if}
{/if}

<!-- Sticky save bar for the split (SPEC.md 9.6 footer). -->
{#if !loading && !failed && tab === 'einraeumen' && overview && storageProfiles.length > 0}
	<div
		class="bottom-above-nav sticky z-30 -mx-4 mt-4 border-t border-zinc-200 bg-zinc-50/95 px-4 py-3 backdrop-blur md:bottom-0 dark:border-zinc-800 dark:bg-zinc-950/95"
	>
		<div>
			<p class="mb-2 text-sm font-medium {overrun ? 'text-red-600 dark:text-red-400' : ''}">
				{#if remaining === null}
					Verteilt: {total} g
				{:else}
					Verteilt: {total} g von {Math.round(cookedWeight() ?? 0)} g
					{#if remaining > 0}· Rest {remaining} g{:else}· vollständig{/if}
				{/if}
			</p>
			{#if overrun}
				<p class="mb-2 text-xs text-red-600 dark:text-red-400">
					Die Aufteilung übersteigt das gekochte Gewicht – Speichern ist blockiert.
				</p>
			{/if}
			<button
				type="button"
				class="flex min-h-[44px] w-full items-center justify-center gap-2 rounded-lg bg-amber-600 px-4 py-2.5 font-semibold text-white disabled:opacity-50"
				disabled={!canSave}
				onclick={save}
			>
				<Utensils size={18} aria-hidden="true" />
				{saving ? 'Speichert …' : 'Einräumen'}
			</button>
		</div>
	</div>
{/if}

<ConfirmDialog
	open={deleteTarget !== null}
	title="Dose löschen?"
	message="Die Dose wird aus dem Inventar entfernt. Das kann nicht rückgängig gemacht werden."
	confirmLabel="Löschen"
	busy={deleting}
	onconfirm={confirmDelete}
	oncancel={() => (deleteTarget = null)}
/>
