<script lang="ts">
	/**
	 * SPEC.md section 9.6 mealprep with the tabs "Einräumen" | "Inventar",
	 * rebuilt in phase 11d.
	 *
	 * Inventar is the default (M1) unless a `?session=` or `?recipe=` link asks
	 * for "Einräumen". Rows are grouped "Abgelaufen", "Bald fällig",
	 * "Kühlschrank", "Tiefkühler"; "Verbraucht" is one icon button with an
	 * optimistic update and "Rückgängig", deleting sits in the row menu (M5).
	 *
	 * Einräumen: the source is a `Segmented` choice (M3); only a finished cook
	 * is preselected, a running one says "Erst Kochen abschließen" (M2); the MHD
	 * preview shows icon + text per ingredient (M4); compact container rows and
	 * "Verteilt x von y g" as a bar in the action bar. The MHD itself is only
	 * ever computed by the backend; `$lib/mhd.ts` mirrors it for the preview.
	 */

	import { onMount } from 'svelte';
	import { page } from '$app/state';
	import Button from '$lib/components/ui/Button.svelte';
	import Card from '$lib/components/ui/Card.svelte';
	import ConfirmDialog from '$lib/components/ui/ConfirmDialog.svelte';
	import EmptyState from '$lib/components/ui/EmptyState.svelte';
	import Icon from '$lib/components/ui/Icon.svelte';
	import IconButton from '$lib/components/ui/IconButton.svelte';
	import LinearProgress from '$lib/components/ui/LinearProgress.svelte';
	import Menu from '$lib/components/ui/Menu.svelte';
	import NumberField from '$lib/components/ui/NumberField.svelte';
	import Segmented from '$lib/components/ui/Segmented.svelte';
	import Select from '$lib/components/ui/Select.svelte';
	import Skeleton from '$lib/components/ui/Skeleton.svelte';
	import Switch from '$lib/components/ui/Switch.svelte';
	import Tabs from '$lib/components/ui/Tabs.svelte';
	import PageActions from '$lib/components/PageActions.svelte';
	import UnsavedGuard from '$lib/components/UnsavedGuard.svelte';
	import {
		ApiError,
		deleteBatch,
		getBatchOverview,
		isOffline,
		listBatches,
		listContainerProfiles,
		listCookSessions,
		listRecipes,
		onFreshData,
		saveManualBatches,
		saveSessionBatches,
		updateBatch
	} from '$lib/api';
	import { suitabilityLook } from '$lib/catalogView';
	import {
		expiryLevel,
		expiryStatus,
		formatCountdown,
		formatDate,
		groupInventory,
		parseIsoDate,
		remainingGrams,
		sortInventory,
		totalFillG
	} from '$lib/mhd';
	import { pushToast } from '$lib/stores/ui';
	import { editable } from '$lib/stores/outbox';
	import type { Batch, BatchOverview, ContainerProfile, CookSession, RecipeSummary, StorageLocation } from '$lib/types';

	type Tab = 'einraeumen' | 'inventar';
	type Source = 'session' | 'recipe';

	/** One split row: a storage container, its gross weight and its storage. */
	interface SplitLine {
		key: number;
		container_profile_id: number | '';
		gross_weight_g: number | null;
		storage: StorageLocation;
		/** Pre-filled with the whole dish and not typed into yet. */
		auto: boolean;
	}

	const sessionParam = Number(page.url.searchParams.get('session')) || 0;
	const recipeParam = Number(page.url.searchParams.get('recipe')) || 0;

	// M1: the inventory is the default; a link from cooking or a recipe asks for "Einräumen".
	// TODO(ANNahme): the tabs read "Inventar" | "Einräumen" (default first).
	let tab = $state<Tab>(sessionParam || recipeParam ? 'einraeumen' : 'inventar');
	let loading = $state(true);
	let loadError = $state<string | null>(null);

	// --- Einräumen: source -------------------------------------------------
	let source = $state<Source>('session');
	let sessions = $state<CookSession[]>([]);
	let recipes = $state<RecipeSummary[]>([]);
	let selectedSessionId = $state<number | ''>('');
	let selectedRecipeId = $state<number | ''>('');
	/** The typed finished weight (manual source, SPEC.md 9.6). */
	let manualWeight = $state<number | null>(null);

	// --- Einräumen: preview + split ---------------------------------------
	let overview = $state<BatchOverview | null>(null);
	let overviewLoading = $state(false);
	let storageProfiles = $state<ContainerProfile[]>([]);
	let lines = $state<SplitLine[]>([]);
	let confirmedFreezer = $state(false);
	let saving = $state(false);
	/** True once the split was edited by hand; guards against losing it. */
	let touched = $state(false);
	let lineKey = 0;
	let overviewRequest = 0;

	// --- Inventar ----------------------------------------------------------
	let inventory = $state<Batch[]>([]);
	let deleteTarget = $state<Batch | null>(null);
	let deleting = $state(false);

	let loaded = false;

	async function load() {
		loading = !loaded; // a refresh keeps the page on screen
		loadError = null;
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
			// Not awaited: the inventory must not wait for the MHD preview.
			if (!loaded || (selectedSessionId === '' && selectedRecipeId === '')) void initialiseSource();
			else if (!touched && manualWeight === null) void loadOverview();
			loaded = true;
		} catch (error) {
			// request() owns the online flag (offlineCache), so only the text is set here.
			loadError = isOffline(error)
				? 'Offline – Mealprep ist nicht im Cache.'
				: error instanceof ApiError
					? error.message
					: 'Mealprep konnte nicht geladen werden.';
		} finally {
			loading = false;
		}
	}

	onMount(() => {
		void load();
		return onFreshData(() => {
			if (!saving) void load();
		});
	});

	/**
	 * `?session=` (preferred) or `?recipe=` (SPEC.md 9.6). Without them only a
	 * finished cook is preselected (M2): a running one has no weight yet.
	 * TODO(ANNahme): with no finished cook the manual source opens with no
	 * recipe chosen, instead of silently picking the first recipe.
	 */
	async function initialiseSource() {
		const completed = sessions.filter((item) => item.status === 'completed');
		if (sessionParam && sessions.some((item) => item.id === sessionParam)) {
			source = 'session';
			selectedSessionId = sessionParam;
		} else if (recipeParam && recipes.some((item) => item.id === recipeParam)) {
			source = 'recipe';
			selectedRecipeId = recipeParam;
		} else if (completed[0]) {
			source = 'session';
			selectedSessionId = completed[0].id;
		} else {
			source = 'recipe';
		}
		await loadOverview();
	}

	const selectedSession = $derived(sessions.find((item) => item.id === selectedSessionId) ?? null);
	/** M2: a running cook has no end weight yet; it is finished first. */
	const stillCooking = $derived(source === 'session' && selectedSession?.status === 'active');

	/** Fetch the MHD preview for the current source; the newest request wins. */
	async function loadOverview() {
		const request = ++overviewRequest;
		overview = null;
		const params =
			source === 'session'
				? selectedSessionId === ''
					? null
					: { sessionId: selectedSessionId }
				: selectedRecipeId === ''
					? null
					: { recipeId: selectedRecipeId };
		if (!params) {
			lines = [];
			return;
		}
		overviewLoading = true;
		try {
			const loaded = await getBatchOverview(params);
			if (request !== overviewRequest) return;
			overview = loaded;
			confirmedFreezer = false;
			touched = false;
			seedLines();
		} catch (error) {
			if (request === overviewRequest) reportError(error);
		} finally {
			if (request === overviewRequest) overviewLoading = false;
		}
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
		if (overview.batches.length > 0) {
			lines = overview.batches.map((batch) => ({
				key: ++lineKey,
				container_profile_id: batch.container_profile_id,
				gross_weight_g: Math.round(batch.fill_weight_g + tareOf(batch.container_profile_id)),
				storage: batch.storage,
				auto: false
			}));
			return;
		}
		const first = storageProfiles[0]?.id ?? '';
		const total = cookedWeight();
		lines = [
			{
				key: ++lineKey,
				container_profile_id: first,
				gross_weight_g: total !== null ? Math.round(total + tareOf(first)) : null,
				storage: 'fridge',
				auto: true
			}
		];
	}

	function tareOf(profileId: number | ''): number {
		if (profileId === '') return 0;
		return storageProfiles.find((profile) => profile.id === profileId)?.tare_weight_g ?? 0;
	}

	/** The dish's finished weight: the cook's end weight or the typed one. */
	function cookedWeight(): number | null {
		if (source === 'session') return overview?.cooked_weight_g ?? null;
		return manualWeight != null && manualWeight > 0 ? manualWeight : null;
	}

	/** Net weight of a row: gross minus the container's tare (SPEC.md 6.4). */
	function netOf(line: SplitLine): number {
		if (line.gross_weight_g == null) return 0;
		return Math.max(0, Math.round(line.gross_weight_g - tareOf(line.container_profile_id)));
	}

	const cooked = $derived(source === 'session' ? (overview?.cooked_weight_g ?? null) : cookedWeight());
	const total = $derived(totalFillG(lines.map((line) => ({ fill_weight_g: netOf(line) }))));
	const remaining = $derived(remainingGrams(total, cooked));
	const overrun = $derived(cooked !== null && total > cooked);
	const blockerNames = $derived(overview ? overview.freezer_blockers : []);
	const freezingSelected = $derived(lines.some((line) => line.storage === 'freezer'));
	const showFreezerWarning = $derived(blockerNames.length > 0 && freezingSelected);
	const canSave = $derived(
		!!overview &&
			!stillCooking &&
			lines.length > 0 &&
			!overrun &&
			lines.every((line) => line.container_profile_id !== '' && netOf(line) > 0) &&
			(!showFreezerWarning || confirmedFreezer) &&
			!saving
	);

	function updateLine(key: number, patch: Partial<SplitLine>) {
		touched = true;
		lines = lines.map((line) => (line.key === key ? { ...line, ...patch } : line));
	}

	function addLine() {
		touched = true;
		lines = [
			...lines,
			{
				key: ++lineKey,
				container_profile_id: storageProfiles[0]?.id ?? '',
				gross_weight_g: null,
				storage: 'fridge',
				auto: false
			}
		];
	}

	function removeLine(key: number) {
		touched = true;
		lines = lines.filter((line) => line.key !== key);
	}

	/** A typed weight refills the one untouched pre-filled row. */
	function manualWeightChanged() {
		if (lines.length !== 1 || !lines[0].auto) return;
		const total = cookedWeight();
		const line = lines[0];
		lines = [
			{ ...line, gross_weight_g: total !== null ? Math.round(total + tareOf(line.container_profile_id)) : null }
		];
	}

	function reportError(error: unknown) {
		pushToast(
			isOffline(error)
				? 'Offline – bitte später erneut versuchen.'
				: error instanceof ApiError
					? error.message
					: 'Das hat nicht geklappt.',
			'error'
		);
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
			if (source === 'session' && selectedSessionId !== '') {
				await saveSessionBatches(selectedSessionId, { batches, confirmed_freezer_warnings: confirmedFreezer });
			} else {
				await saveManualBatches({
					recipe_id: overview.recipe_id,
					cooked_weight_g: cookedWeight() ?? undefined,
					batches,
					confirmed_freezer_warnings: confirmedFreezer
				});
			}
			touched = false;
			inventory = await listBatches();
			pushToast(batches.length === 1 ? '1 Dose eingeräumt.' : `${batches.length} Dosen eingeräumt.`, 'success');
			tab = 'inventar';
			scrollTo({ top: 0 });
		} catch (error) {
			reportError(error);
		} finally {
			saving = false;
		}
	}

	/* ------------------------------------------------------- inventory */

	/** 11d item 4: the row leaves at once and comes back if the PATCH fails. */
	async function consume(batch: Batch) {
		inventory = inventory.filter((item) => item.id !== batch.id);
		try {
			await updateBatch(batch.id, { consumed: true });
			inventory = inventory.filter((item) => item.id !== batch.id); // a refresh may have brought it back
			// G9 (11b): PATCH consumed=false really reverses it, so undo.
			pushToast('Als verbraucht markiert.', 'success', {
				actionLabel: 'Rückgängig',
				onaction: () => void unconsume(batch)
			});
		} catch (error) {
			inventory = sortInventory([...inventory, batch]);
			reportError(error);
		}
	}

	async function unconsume(batch: Batch) {
		inventory = sortInventory([...inventory.filter((item) => item.id !== batch.id), batch]);
		try {
			await updateBatch(batch.id, { consumed: false });
		} catch (error) {
			inventory = inventory.filter((item) => item.id !== batch.id);
			reportError(error);
		}
	}

	async function confirmDelete() {
		if (!deleteTarget) return;
		const target = deleteTarget;
		deleting = true;
		try {
			await deleteBatch(target.id);
			inventory = inventory.filter((item) => item.id !== target.id);
			pushToast('Dose gelöscht.', 'success');
			deleteTarget = null;
		} catch (error) {
			reportError(error);
		} finally {
			deleting = false;
		}
	}

	const groups = $derived(groupInventory(inventory));
	const fmt0 = (v: number) => Math.round(v).toLocaleString('de-DE');

	/** "einfrierbar · Kühlschrank 2 Tage · TK 9 Monate" (M4: words, no emoji). */
	function shelfText(
		label: string,
		item: { shelf_life_fridge_days: number | null; shelf_life_freezer_months: number | null }
	): string {
		const parts = [label];
		const days = item.shelf_life_fridge_days;
		const months = item.shelf_life_freezer_months;
		if (days !== null) parts.push(`Kühlschrank ${days} ${days === 1 ? 'Tag' : 'Tage'}`);
		if (months !== null) parts.push(`TK ${months} ${months === 1 ? 'Monat' : 'Monate'}`);
		return parts.join(' · ');
	}
</script>

<svelte:head>
	<title>Mealprep · KitchenForge</title>
	<meta name="description" content="Gerichte auf Dosen aufteilen und das MHD verfolgen." />
</svelte:head>

<h1 class="mb-2 type-title-l text-text">Mealprep</h1>

<Tabs
	label="Mealprep"
	bind:value={tab}
	tabs={[
		{ value: 'inventar', label: 'Inventar', count: loading || loadError ? undefined : inventory.length },
		{ value: 'einraeumen', label: 'Einräumen' }
	]}
>
	<div class="pt-4">
		{#if loading}
			<div class="flex flex-col gap-3" aria-busy="true">
				<Skeleton class="h-5 w-1/3" />
				<Skeleton class="h-20 w-full rounded-card" />
				<Skeleton class="h-20 w-full rounded-card" />
			</div>
		{:else if loadError}
			<EmptyState icon="error" title="Mealprep nicht verfügbar" text={loadError}>
				{#snippet action()}
					<Button variant="tonal" icon="refresh" onclick={load}>Erneut versuchen</Button>
				{/snippet}
			</EmptyState>
		{:else if tab === 'inventar'}
			{#if inventory.length === 0}
				<EmptyState icon="inventory_2" title="Noch keine Dosen" text="Teile ein gekochtes Gericht auf Dosen auf, dann steht es hier.">
					{#snippet action()}
						<Button variant="tonal" icon="takeout_dining" onclick={() => (tab = 'einraeumen')}>Gericht einräumen</Button>
					{/snippet}
				</EmptyState>
			{:else}
				<div class="flex flex-col gap-5">
					{#each groups as group (group.key)}
						<section aria-labelledby="group-{group.key}">
							<h2 id="group-{group.key}" class="mb-2 type-title-s text-text">
								{group.title} <span class="font-num type-label-m text-text-2">({group.items.length})</span>
							</h2>
							<Card class="px-2 py-1">
								<ul class="divide-y divide-border">
									{#each group.items as batch (batch.id)}
										{@const expiry = parseIsoDate(batch.expires_at)}
										{@const status = expiryStatus(expiryLevel(expiry))}
										<li class="flex items-center gap-1 py-2 pl-2">
											<div class="min-w-0 flex-1">
												<p data-clamp class="line-clamp-2 type-body-l text-text">{batch.recipe_title}</p>
												<p class="flex items-center gap-1 type-body-m text-text-2">
													<Icon name={batch.storage === 'freezer' ? 'ac_unit' : 'kitchen'} size={16} class="shrink-0" />
													<span class="min-w-0">
														<span class="sr-only">{batch.storage === 'freezer' ? 'Tiefkühler' : 'Kühlschrank'}, </span>{batch.container_name}
														· <span class="font-num whitespace-nowrap">{fmt0(batch.fill_weight_g)} g</span>
													</span>
												</p>
												<p class="flex items-center gap-1 type-caption {status.tone}">
													<Icon name={status.icon} size={16} filled class="shrink-0" />
													<span class="min-w-0">
														{#if expiry}
															bis <span class="font-num whitespace-nowrap">{formatDate(expiry)}</span> · {formatCountdown(expiry)}
														{:else}
															Haltbarkeit unbekannt
														{/if}
													</span>
												</p>
											</div>
											<IconButton
												icon="check"
												label="„{batch.recipe_title}“ als verbraucht markieren"
												disabled={!$editable}
												aria-describedby={$editable ? undefined : 'offline-reason'}
												onclick={() => consume(batch)}
											/>
											<Menu
												label="Weitere Aktionen für „{batch.recipe_title}“"
												items={[
													{
														label: 'Löschen',
														icon: 'delete',
														danger: true,
														// A Menu item cannot be disabled; offline it says why (SPEC 9.0).
														onclick: () =>
															$editable
																? (deleteTarget = batch)
																: pushToast('Offline – das geht wieder mit Verbindung.', 'error')
													}
												]}
											/>
										</li>
									{/each}
								</ul>
							</Card>
						</section>
					{/each}
				</div>
			{/if}
		{:else if sessions.length === 0 && recipes.length === 0}
			<EmptyState icon="takeout_dining" title="Noch nichts einzuräumen" text="Lege zuerst ein Rezept an und koche es.">
				{#snippet action()}
					<Button variant="tonal" icon="add" href="/rezepte/neu">Rezept anlegen</Button>
				{/snippet}
			</EmptyState>
		{:else}
			<div class="flex flex-col gap-4">
				<!-- 1. Source (M3: a Segmented choice, not a second tab row). -->
				<Card class="flex flex-col gap-4">
					<Segmented
						label="Quelle"
						bind:value={
							() => source,
							(v) => {
								source = v;
								void loadOverview();
							}
						}
						options={[
							// TODO(ANNahme): "Gekocht" instead of "Kochsession" (no jargon, K1 rubric).
							{ value: 'session', label: 'Gekocht', icon: 'skillet' },
							{ value: 'recipe', label: 'Manuell', icon: 'edit' }
						]}
					/>
					{#if source === 'session'}
						{#if sessions.length === 0}
							<p class="type-body-m text-text-2">
								Noch kein Gericht fertig gekocht. Starte den Kochmodus in einem Rezept oder wähle „Manuell“.
							</p>
						{:else}
							<Select
								label="Gericht"
								bind:value={
									() => selectedSessionId,
									(v) => {
										selectedSessionId = v === '' ? '' : Number(v);
										void loadOverview();
									}
								}
								options={[
									...(selectedSessionId === '' ? [{ value: '', label: 'Bitte wählen …' }] : []),
									...sessions.map((item) => ({
										value: item.id,
										label: `${item.recipe_title} · ${
											item.status === 'active'
												? 'wird gekocht'
												: new Date(item.finished_at ?? item.started_at).toLocaleDateString('de-DE', { day: 'numeric', month: 'numeric' })
										}`
									}))
								]}
							/>
						{/if}
					{:else}
						<Select
							label="Rezept"
							bind:value={
								() => selectedRecipeId,
								(v) => {
									selectedRecipeId = v === '' ? '' : Number(v);
									void loadOverview();
								}
							}
							options={[
								...(selectedRecipeId === '' ? [{ value: '', label: 'Bitte wählen …' }] : []),
								...recipes.map((item) => ({ value: item.id, label: item.title }))
							]}
						/>
						<NumberField
							label="Gekochtes Gewicht"
							unit="g"
							inputmode="numeric"
							min={1}
							bind:value={manualWeight}
							oninput={manualWeightChanged}
							hint="Ohne Gewicht wird nur die Summe der Dosen gezählt."
						/>
					{/if}
				</Card>

				{#if stillCooking && selectedSession}
					<!-- M2: a running cook has no end weight yet. -->
					<Card class="flex flex-col items-start gap-3">
						<p class="flex items-start gap-2 type-body-l text-text">
							<Icon name="skillet" class="mt-0.5 shrink-0 text-text-2" />
							<span>„{selectedSession.recipe_title}“ wird noch gekocht. Erst Kochen abschließen und wiegen, dann einräumen.</span>
						</p>
						<Button variant="tonal" icon="skillet" href="/kochen/{selectedSession.id}">Zum Kochmodus</Button>
					</Card>
				{:else if overviewLoading && !overview}
					<Skeleton class="h-32 w-full rounded-card" />
				{:else if overview}
					<!-- 2. MHD preview: both storages plus every ingredient's freezer score (M4). -->
					<section aria-labelledby="mhd-title">
						<h2 id="mhd-title" class="mb-2 type-title-s text-text">Haltbarkeit</h2>
						<Card class="flex flex-col gap-3">
							<div class="grid gap-2 min-[22rem]:grid-cols-2">
								{#each [{ icon: 'kitchen', title: 'Kühlschrank', date: overview.fridge_expires_at, limit: overview.fridge_limiting_ingredient }, { icon: 'ac_unit', title: 'Tiefkühler', date: overview.freezer_expires_at, limit: overview.freezer_limiting_ingredient }] as tile (tile.title)}
									<div class="rounded-xl bg-surface-2 px-3 py-2">
										<p class="flex items-center gap-1.5 type-label-m text-text-2">
											<Icon name={tile.icon as 'kitchen' | 'ac_unit'} size={18} />{tile.title}
										</p>
										<p class="type-body-l font-semibold text-text">
											{#if tile.date}bis <span class="font-num">{formatDate(parseIsoDate(tile.date))}</span>{:else}unbekannt{/if}
										</p>
										{#if tile.limit}<p class="type-caption text-text-2">schwächstes Glied: {tile.limit}</p>{/if}
									</div>
								{/each}
							</div>
							{#if overview.ingredients.length > 0}
								<ul class="flex flex-col">
									{#each overview.ingredients as ingredient (ingredient.id)}
										{@const score = suitabilityLook(ingredient.freezer_suitability)}
										<li class="flex items-start gap-2 py-1">
											<Icon name={score.icon} size={18} filled class="mt-0.5 shrink-0 {score.tone}" />
											<span class="min-w-0 flex-1">
												<span class="type-body-m text-text">{ingredient.name}</span>
												<span class="block type-caption text-text-2">{shelfText(score.label, ingredient)}</span>
											</span>
										</li>
									{/each}
								</ul>
							{/if}
						</Card>
					</section>

					<!-- 3. Split rows (SPEC.md 9.6), compact. -->
					<section aria-labelledby="split-title">
						<h2 id="split-title" class="mb-2 type-title-s text-text">Aufteilen</h2>
						{#if storageProfiles.length === 0}
							<Card>
								<p class="type-body-m text-text-2">
									Es gibt noch keine Dosen mit Leergewicht. Lege sie in den
									<a href="/einstellungen" class="font-semibold text-primary underline">Einstellungen</a> an.
								</p>
							</Card>
						{:else}
							<ul class="flex flex-col gap-3">
								{#each lines as line, index (line.key)}
									<li>
										<Card class="flex flex-col gap-3">
											<div class="flex items-end gap-1">
												<Select
													class="min-w-0 flex-1"
													label="Dose {index + 1}"
													bind:value={
														() => line.container_profile_id,
														(v) => updateLine(line.key, { container_profile_id: v === '' ? '' : Number(v) })
													}
													options={storageProfiles.map((profile) => ({
														value: profile.id,
														label: `${profile.name} · ${fmt0(profile.tare_weight_g)} g leer`
													}))}
												/>
												<IconButton icon="delete" label="Dose {index + 1} entfernen" onclick={() => removeLine(line.key)} />
											</div>
											<div class="flex items-end gap-3">
												<NumberField
													class="min-w-0 flex-1"
													label="Gewicht mit Dose {index + 1}"
													unit="g"
													inputmode="numeric"
													min={1}
													bind:value={
														() => line.gross_weight_g,
														(v) => updateLine(line.key, { gross_weight_g: v, auto: false })
													}
												/>
												<p class="flex min-h-12 shrink-0 flex-col justify-center text-right">
													<span class="type-caption text-text-2">netto</span>
													<span class="font-num type-label-l whitespace-nowrap text-text">{fmt0(netOf(line))} g</span>
												</p>
											</div>
											<Segmented
												label="Lagerung Dose {index + 1}"
												bind:value={() => line.storage, (v) => updateLine(line.key, { storage: v })}
												options={[
													{ value: 'fridge', label: 'Kühl\u00adschrank', icon: 'kitchen' },
													{ value: 'freezer', label: 'Tief\u00adkühler', icon: 'ac_unit' }
												]}
											/>
										</Card>
									</li>
								{/each}
							</ul>
							<Button variant="outlined" icon="add" class="mt-3" onclick={addLine}>Dose</Button>
						{/if}
					</section>

					<!-- SPEC.md 6.5: freezing a red ingredient needs an explicit yes. -->
					{#if showFreezerWarning}
						<div class="rounded-card border-2 border-danger bg-surface p-4" role="alert">
							<p class="mb-2 flex items-start gap-2 type-body-l text-text">
								<Icon name="block" class="mt-0.5 shrink-0 text-danger" />
								<span>
									{blockerNames.join(', ')}
									{blockerNames.length === 1 ? 'ist' : 'sind'} nicht zum Einfrieren geeignet.
								</span>
							</p>
							<Switch label="Trotzdem einfrieren" bind:checked={confirmedFreezer} />
						</div>
					{/if}
				{/if}
			</div>
		{/if}
	</div>
</Tabs>

<!-- Save bar with "Verteilt x von y g" (SPEC.md 9.6 footer), in the BottomStack. -->
{#if !loading && !loadError && tab === 'einraeumen' && overview && !stillCooking && storageProfiles.length > 0}
	<PageActions>
		<div class="flex w-full flex-col gap-2">
			<div class="flex flex-col gap-1.5" aria-live="polite">
				<p class="flex justify-between gap-2 type-label-m {overrun ? 'text-danger' : 'text-text-2'}">
					<span>
						Verteilt <span class="font-num">{fmt0(total)}</span>
						{#if cooked !== null}von <span class="font-num">{fmt0(cooked)}</span>{/if} g
					</span>
					{#if cooked !== null}
						<span>
							{#if overrun}<span class="font-num">{fmt0(total - cooked)}</span> g zu viel{:else if remaining}Rest
								<span class="font-num">{fmt0(remaining)}</span> g{:else}vollständig{/if}
						</span>
					{/if}
				</p>
				{#if cooked !== null}
					<LinearProgress value={Math.min(total, cooked)} max={cooked} label="Verteilt" />
				{/if}
			</div>
			<Button full write icon="takeout_dining" disabled={!canSave} loading={saving} onclick={save}>Einräumen</Button>
		</div>
	</PageActions>
{/if}

<UnsavedGuard dirty={touched && !saving} />

<ConfirmDialog
	open={deleteTarget !== null}
	title="Dose löschen?"
	message="Die Dose wird aus dem Inventar entfernt. Das kann nicht rückgängig gemacht werden."
	confirmLabel="Löschen"
	busy={deleting}
	onconfirm={confirmDelete}
	oncancel={() => (deleteTarget = null)}
/>
