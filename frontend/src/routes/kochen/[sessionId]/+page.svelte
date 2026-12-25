<script lang="ts">
	/**
	 * SPEC.md section 9.4 cook mode, rebuilt in phase 11d.
	 *
	 * App bar with "Live · n Portionen" and the ⋮ menu ("Bildschirm anlassen",
	 * "Gericht ist fertig", "Kochen abbrechen"; K1, K5, K6); progress
	 * "Schritt n von m"; the actual amounts collapsed under "Mengen anpassen"
	 * with autosave (K2, K3); done steps compact, the current one large with a
	 * primary frame, every step card one tap target (K4); one primary button in
	 * the BottomStack that follows the progress: "Schritt n abhaken" →
	 * "Fertig – Gericht wiegen" → "Kochen abschließen" → "Als Mealprep
	 * einräumen" (K1, K7). Weighing is a guided card: pot → gross weight → net
	 * and per 100 g → plate calculator (SPEC.md section 6.4).
	 */

	import { onDestroy, onMount } from 'svelte';
	import { page } from '$app/state';
	import { beforeNavigate } from '$app/navigation';
	import Button from '$lib/components/ui/Button.svelte';
	import Card from '$lib/components/ui/Card.svelte';
	import ConfirmDialog from '$lib/components/ui/ConfirmDialog.svelte';
	import EmptyState from '$lib/components/ui/EmptyState.svelte';
	import Icon from '$lib/components/ui/Icon.svelte';
	import IconButton from '$lib/components/ui/IconButton.svelte';
	import LinearProgress from '$lib/components/ui/LinearProgress.svelte';
	import Menu from '$lib/components/ui/Menu.svelte';
	import NumberField from '$lib/components/ui/NumberField.svelte';
	import Select from '$lib/components/ui/Select.svelte';
	import Skeleton from '$lib/components/ui/Skeleton.svelte';
	import TopAppBar from '$lib/components/ui/TopAppBar.svelte';
	import PageActions from '$lib/components/PageActions.svelte';
	import TimerChips from '$lib/components/TimerChips.svelte';
	import UnsavedGuard from '$lib/components/UnsavedGuard.svelte';
	import { ApiError, getCookSession, isOffline, listContainerProfiles, onFreshData, updateCookSession } from '$lib/api';
	import { clearCheckedSteps, cookedPer100g, netWeight, plateMacros, readCheckedSteps, writeCheckedSteps } from '$lib/cook';
	import { createKeepAwake, keepAwakeSupported, readKeepAwake, writeKeepAwake } from '$lib/keepAwake';
	import { replaceTo } from '$lib/stores/shell';
	import { stepTimerLabel } from '$lib/stores/timer';
	import { online, pushToast } from '$lib/stores/ui';
	import { findDurations } from '$lib/time';
	import type { ContainerProfile, CookSession, MacroValues } from '$lib/types';

	const sessionId = $derived(Number(page.params.sessionId));
	const OFFLINE_WRITE = 'Offline – das geht wieder mit Verbindung.';

	let session = $state<CookSession | null>(null);
	let cookware = $state<ContainerProfile[]>([]);
	let loading = $state(true);
	let error = $state<string | null>(null);

	/** Step positions ticked off; kept in localStorage per cook (SPEC.md 9.4). */
	let checkedSteps = $state<number[]>([]);

	/* ------------------------------------------------ amounts + autosave */

	let amountsOpen = $state(false);
	/** What the fields show, keyed by line id; never overwritten by a save. */
	let amounts = $state<Record<number, number | null>>({});
	/** Lines typed into since the last successful save. */
	const dirtyIds = new Set<number>();
	let saveState = $state<'idle' | 'pending' | 'saving' | 'saved' | 'error'>('idle');
	let saveError = $state('');
	let saveTimer: ReturnType<typeof setTimeout> | undefined;
	let inflight: Promise<void> | null = null;

	/* ---------------------------------------------------------- weighing */

	/**
	 * True once "Fertig – Gericht wiegen" (or the menu's "Gericht ist fertig") was tapped.
	 * TODO(ANNahme): the weighing card stays hidden until then (SPEC 9.4 had it
	 * always visible but inactive), so the steps fill the screen.
	 */
	let weighing = $state(false);
	let profileChoice = $state<number | ''>('');
	let grossWeight = $state<number | null>(null);
	let plateWeight = $state<number | null>(250);
	let finishing = $state(false);
	let confirmCancel = $state(false);
	let cancelling = $state(false);
	let weighCard = $state<HTMLElement>();

	/* ------------------------------------------------------ keep awake */

	const keepAwake = createKeepAwake();
	let keepAwakeOn = $state(readKeepAwake());
	let canKeepAwake = $state(false);

	async function load() {
		loading = session === null; // a refresh keeps the cook on screen
		error = null;
		try {
			const [loaded, profiles] = await Promise.all([getCookSession(sessionId), listContainerProfiles('cookware')]);
			cookware = profiles;
			session = loaded;
			amounts = Object.fromEntries(loaded.ingredients.map((line) => [line.id, line.amount_g]));
			if (loaded.status === 'active') {
				checkedSteps = readCheckedSteps(loaded.id, loaded.started_at, loaded.steps.length);
			} else {
				// Done or cancelled: show everything ticked and drop the stored entry,
				// so a later session that reuses this id starts clean.
				checkedSteps = loaded.steps.map((s) => s.position);
				clearCheckedSteps(loaded.id);
			}
			// TODO(ANNahme): a pot is preselected only when there is exactly one.
			profileChoice = loaded.cookware_profile_id ?? (profiles.length === 1 ? profiles[0].id : '');
		} catch (caught) {
			// request() owns the online flag (offlineCache), so only the text is set here.
			error = isOffline(caught)
				? 'Offline – dieser Kochvorgang ist nicht im Cache.'
				: caught instanceof ApiError
					? caught.message
					: 'Der Kochvorgang konnte nicht geladen werden.';
		} finally {
			loading = false;
		}
	}

	onMount(() => {
		canKeepAwake = keepAwakeSupported();
		void load();
		return onFreshData(() => {
			// Never over typed amounts, a running save or the weighing form.
			if (dirtyIds.size === 0 && !inflight && !weighing && !cancelling) void load();
		});
	});

	// K5: hold the display on only while this cook is live; the APK window
	// flag is cleared again when the page closes (onDestroy).
	$effect(() => {
		void keepAwake.set(session?.status === 'active' && keepAwakeOn && canKeepAwake);
	});

	onDestroy(() => {
		void keepAwake.set(false);
		clearTimeout(saveTimer);
		void flush();
	});

	// K3: a pending amount still goes out when the cook leaves the page.
	beforeNavigate(() => void flush());

	const active = $derived(session?.status === 'active');
	const steps = $derived(session?.steps ?? []);
	const doneCount = $derived(steps.filter((s) => checkedSteps.includes(s.position)).length);
	/** The step the cook is on: the first one not ticked off (SPEC.md 9.4). */
	const current = $derived(steps.find((s) => !checkedSteps.includes(s.position)) ?? null);
	const allDone = $derived(current === null);

	const selectedProfile = $derived(cookware.find((p) => p.id === profileChoice) ?? null);
	const previewNet = $derived(
		selectedProfile && grossWeight != null ? netWeight(grossWeight, selectedProfile.tare_weight_g) : null
	);
	const grossError = $derived(
		selectedProfile && grossWeight != null && grossWeight > 0 && previewNet === null
			? `Muss schwerer sein als der leere Topf (${Math.round(selectedProfile.tare_weight_g)} g).`
			: null
	);

	/** SPEC.md section 6.4: cooked values from the session's raw total. */
	const cookedValues = $derived.by((): MacroValues | null => {
		if (!session) return null;
		const net = session.status === 'completed' ? session.cooked_weight_g : previewNet;
		return net && net > 0 ? cookedPer100g(session.macros.total, net) : null;
	});
	const plateValues = $derived(
		cookedValues && plateWeight && plateWeight > 0 ? plateMacros(cookedValues, plateWeight) : null
	);

	const changedCount = $derived(
		session ? session.ingredients.filter((l) => l.amount_g !== l.original_amount_g).length : 0
	);

	const fmt0 = (v: number) => Math.round(v).toLocaleString('de-DE');
	const fmt1 = (v: number) => v.toLocaleString('de-DE', { minimumFractionDigits: 1, maximumFractionDigits: 1 });
	const fmtFactor = (v: number) => v.toLocaleString('de-DE', { maximumFractionDigits: 2 });

	const subtitle = $derived.by(() => {
		if (!session) return '';
		const servings = `${session.servings} ${session.servings === 1 ? 'Portion' : 'Portionen'}`;
		const scaled = session.scale_factor !== 1 ? ` (×${fmtFactor(session.scale_factor)})` : '';
		const status = { active: 'Live', completed: 'Abgeschlossen', cancelled: 'Abgebrochen' }[session.status];
		return `${status} · ${servings}${scaled}`;
	});

	/* -------------------------------------------------------- steps */

	function setStep(position: number, done: boolean) {
		if (!session || !active) return;
		checkedSteps = done
			? [...new Set([...checkedSteps, position])]
			: checkedSteps.filter((value) => value !== position);
		// Ticking is local only (SPEC.md 9.4: localStorage), so it is instant and
		// works offline. TODO(ANNahme): 11d item 4 "optimistisch mit Rücknahme"
		// has nothing to roll back here, there is no endpoint behind it.
		writeCheckedSteps(session.id, checkedSteps, session.started_at);
	}

	/** Primary button: tick the current step and bring the next one into view. */
	function tickCurrent() {
		if (!current) return;
		const next = steps.find((s) => s.position > current!.position && !checkedSteps.includes(s.position));
		setStep(current.position, true);
		if (next) {
			requestAnimationFrame(() =>
				document.getElementById(`step-${next.id}`)?.scrollIntoView({ block: 'center', behavior: motion() })
			);
		}
	}

	function motion(): ScrollBehavior {
		return matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth';
	}

	function startWeighing() {
		weighing = true;
		requestAnimationFrame(() => {
			weighCard?.scrollIntoView({ block: 'start', behavior: motion() });
			weighCard?.querySelector<HTMLElement>('select')?.focus({ preventScroll: true });
		});
	}

	/* ----------------------------------------------- amounts autosave */

	function amountChanged(lineId: number) {
		dirtyIds.add(lineId);
		saveState = 'pending';
		clearTimeout(saveTimer);
		saveTimer = setTimeout(() => void flush(), 800);
	}

	function resetLine(lineId: number, original: number) {
		amounts = { ...amounts, [lineId]: original };
		dirtyIds.add(lineId);
		void flush();
	}

	const validAmount = (v: number | null | undefined): v is number => v != null && v > 0 && v <= 100_000;

	/**
	 * Push typed amounts (K3): one request at a time, later edits wait for it
	 * and go in the next one. Only lines typed into are sent, so an untouched
	 * scaled amount keeps its decimal place.
	 */
	async function flush(): Promise<void> {
		clearTimeout(saveTimer);
		while (inflight) await inflight;
		if (!session || session.status !== 'active' || dirtyIds.size === 0) return;
		const payload = [...dirtyIds]
			.filter((id) => validAmount(amounts[id]))
			.map((id) => ({ id, amount_g: amounts[id] as number }));
		if (payload.length === 0) {
			saveState = 'pending'; // only unreadable values left; the field shows why
			return;
		}
		for (const { id } of payload) dirtyIds.delete(id);
		saveState = 'saving';
		const id = session.id;
		inflight = (async () => {
			try {
				session = await updateCookSession(id, { ingredients: payload });
				saveState = dirtyIds.size > 0 ? 'pending' : 'saved';
			} catch (caught) {
				for (const line of payload) dirtyIds.add(line.id);
				saveState = 'error';
				saveError = isOffline(caught)
					? 'Offline – nicht gespeichert.'
					: caught instanceof ApiError
						? caught.message
						: 'Nicht gespeichert.';
			} finally {
				inflight = null;
			}
		})();
		await inflight;
	}

	/* --------------------------------------------------- finish / cancel */

	async function finish() {
		if (!session || selectedProfile === null || grossWeight == null || previewNet === null) return;
		finishing = true;
		try {
			await flush();
			// Completing with unsaved amounts would lose them (K3): show them instead.
			if (saveState === 'error' || [...dirtyIds].some((id) => validAmount(amounts[id]))) {
				amountsOpen = true;
				pushToast('Die angepassten Mengen sind noch nicht gespeichert.', 'error');
				return;
			}
			session = await updateCookSession(session.id, {
				cookware_profile_id: selectedProfile.id,
				gross_weight_g: Math.round(grossWeight),
				status: 'completed'
			});
			checkedSteps = session.steps.map((s) => s.position);
			pushToast('Kochen abgeschlossen.', 'success');
		} catch (caught) {
			pushToast(caught instanceof ApiError ? caught.message : 'Abschließen fehlgeschlagen.', 'error');
		} finally {
			finishing = false;
		}
	}

	async function cancelCooking() {
		if (!session) return;
		cancelling = true;
		try {
			clearTimeout(saveTimer);
			dirtyIds.clear(); // the amounts of a cancelled cook are discarded anyway
			session = await updateCookSession(session.id, { status: 'cancelled' });
			confirmCancel = false;
			pushToast('Kochen abgebrochen.', 'info');
			await replaceTo(`/rezepte/${session.recipe_id}`);
		} catch (caught) {
			pushToast(caught instanceof ApiError ? caught.message : 'Abbrechen fehlgeschlagen.', 'error');
			confirmCancel = false;
		} finally {
			cancelling = false;
		}
	}

	const menuItems = $derived([
		...(canKeepAwake
			? [
					{
						label: 'Bildschirm anlassen',
						icon: 'light_mode' as const,
						checked: keepAwakeOn,
						onclick: () => {
							keepAwakeOn = !keepAwakeOn;
							writeKeepAwake(keepAwakeOn);
						}
					}
				]
			: []),
		...(weighing ? [] : [{ label: 'Gericht ist fertig', icon: 'scale' as const, onclick: startWeighing }]),
		{
			label: 'Kochen abbrechen',
			icon: 'cancel' as const,
			danger: true,
			// A Menu item cannot be disabled; offline it says why instead (SPEC 9.0).
			onclick: () => ($online ? (confirmCancel = true) : pushToast(OFFLINE_WRITE, 'error'))
		}
	]);
</script>

<svelte:head>
	<title>{session ? `Kochen: ${session.recipe_title} · KitchenForge` : 'Kochmodus · KitchenForge'}</title>
</svelte:head>

{#snippet macroLine(values: MacroValues)}
	<span class="inline-flex flex-wrap items-center gap-x-3 gap-y-1 type-label-m text-text">
		<span class="inline-flex items-center gap-1"
			><span class="size-2 rounded-full bg-protein" aria-hidden="true"></span>P
			<span class="font-num">{fmt1(values.protein)}</span> g</span
		>
		<span class="inline-flex items-center gap-1"
			><span class="size-2 rounded-full bg-carbs" aria-hidden="true"></span>K
			<span class="font-num">{fmt1(values.carbs)}</span> g</span
		>
		<span class="inline-flex items-center gap-1"
			><span class="size-2 rounded-full bg-fat" aria-hidden="true"></span>F
			<span class="font-num">{fmt1(values.fat)}</span> g</span
		>
	</span>
{/snippet}

{#if loading}
	<TopAppBar title="Kochmodus" back="/" />
	<div class="flex flex-col gap-3" aria-busy="true">
		<Skeleton class="h-4 w-1/2" />
		<Skeleton class="h-14 w-full rounded-xl" />
		<Skeleton class="h-40 w-full rounded-card" />
		<Skeleton class="h-24 w-full rounded-card" />
	</div>
{:else if !session}
	<TopAppBar title="Kochmodus" back="/" />
	<EmptyState icon="error" title="Kochvorgang nicht verfügbar" text={error ?? 'Kochvorgang nicht gefunden.'}>
		{#snippet action()}
			<div class="flex flex-wrap justify-center gap-2">
				{#if error}<Button variant="tonal" icon="refresh" onclick={load}>Erneut versuchen</Button>{/if}
				<Button variant="text" href="/">Zur Übersicht</Button>
			</div>
		{/snippet}
	</EmptyState>
{:else}
	<TopAppBar title={session.recipe_title} clampTitle back="/rezepte/{session.recipe_id}" {subtitle} live={active}>
		{#snippet actions()}
			{#if active}<Menu items={menuItems} />{/if}
		{/snippet}
	</TopAppBar>

	<div class="flex flex-col gap-3">
		{#if steps.length > 0}
			<!-- Progress "Schritt n von m" (11d item 1). -->
			<div class="flex flex-col gap-2">
				<p class="flex justify-between gap-3 type-label-m text-text-2">
					<span>
						{#if allDone}Alle Schritte erledigt{:else}Schritt
							<span class="font-num">{steps.indexOf(current!) + 1}</span> von
							<span class="font-num">{steps.length}</span>{/if}
					</span>
					<span><span class="font-num">{doneCount}</span> erledigt</span>
				</p>
				<LinearProgress value={doneCount} max={steps.length} label="Fortschritt" />
			</div>
		{/if}

		<!-- K2: actual amounts collapsed above the steps, saved automatically (K3). -->
		<section
			class="rounded-xl border border-border bg-surface"
			aria-label="Mengen"
			onfocusout={() => void flush()}
		>
			<button
				type="button"
				class="flex min-h-15 w-full items-center gap-3 rounded-xl py-2.5 pr-3 pl-4 text-left active:bg-surface-2"
				aria-expanded={amountsOpen}
				aria-controls="amounts-panel"
				onclick={() => (amountsOpen = !amountsOpen)}
			>
				<Icon name="scale" class="text-text-2" />
				<span class="flex min-w-0 flex-1 flex-col">
					<span class="type-label-l text-text">{active ? 'Mengen anpassen' : 'Mengen'}</span>
					<span class="type-caption text-text-2" aria-live="polite">
						{#if saveState === 'saving'}Speichert …
						{:else if saveState === 'error'}<span class="text-danger">{saveError}</span>
						{:else if saveState === 'saved'}Gespeichert · das Rezept bleibt unverändert
						{:else if changedCount > 0}<span class="font-num">{changedCount}</span>
							{changedCount === 1 ? 'Änderung' : 'Änderungen'} · das Rezept bleibt unverändert
						{:else}Roh gesamt <span class="font-num">{fmt0(session.raw_total_weight_g)}</span> g{/if}
					</span>
				</span>
				<Icon name={amountsOpen ? 'expand_less' : 'expand_more'} class="text-text-2" />
			</button>

			{#if amountsOpen}
				<div id="amounts-panel" class="border-t border-border px-4 pt-1 pb-4">
					<ul class="divide-y divide-border">
						{#each session.ingredients as line (line.id)}
							{@const changed = line.amount_g !== line.original_amount_g}
							<li class="flex items-center gap-2 py-2">
								<div class="min-w-0 flex-1">
									<p class="type-body-m text-text">{line.ingredient.name}</p>
									<p class="type-caption text-text-2">
										{#if changed}
											Rezept <span class="font-num line-through">{fmt0(line.original_amount_g)}</span> g
										{:else}
											wie im Rezept
										{/if}
									</p>
								</div>
								<!-- TODO(ANNahme): amounts are locked offline, like every write. -->
								<NumberField
									class="w-28 shrink-0"
									label="Menge {line.ingredient.name}"
									hideLabel
									unit="g"
									inputmode="numeric"
									min={1}
									max={100000}
									disabled={!active || !$online}
									bind:value={() => amounts[line.id] ?? null, (v) => (amounts = { ...amounts, [line.id]: v })}
									oninput={() => amountChanged(line.id)}
								/>
								<IconButton
									icon="restart_alt"
									label="{line.ingredient.name} auf die Rezeptmenge zurücksetzen"
									disabled={!active || !$online || !changed}
									aria-describedby={$online ? undefined : 'offline-reason'}
									onclick={() => resetLine(line.id, line.original_amount_g)}
								/>
							</li>
						{/each}
					</ul>
					{#if saveState === 'error'}
						<Button variant="tonal" icon="refresh" class="mt-2" onclick={() => void flush()}>Erneut speichern</Button>
					{/if}
					<p class="mt-3 type-caption text-text-2">
						Roh gesamt <span class="font-num">{fmt0(session.raw_total_weight_g)}</span> g
						{#if Math.round(session.raw_total_weight_g) !== Math.round(session.recipe_total_weight_g)}
							(Rezept <span class="font-num">{fmt0(session.recipe_total_weight_g)}</span> g)
						{/if}
						· <span class="font-num">{fmt0(session.macros.total.kcal)}</span> kcal roh. Änderungen gelten nur für
						diesen Kochvorgang.
					</p>
				</div>
			{/if}
		</section>

		<!-- Steps: done compact, current large with a primary frame, the rest
		     plain. The number-and-text area is the tap target (K4); timer chips
		     sit beside it, since a button cannot hold buttons. -->
		{#if steps.length > 0}
			<ol class="flex flex-col gap-3" aria-label="Schritte">
				{#each steps as step (step.id)}
					{@const done = checkedSteps.includes(step.position)}
					{@const isCurrent = current?.id === step.id}
					{@const hasTimer = !!step.duration_seconds || findDurations(step.text).length > 0}
					<li id="step-{step.id}" class="scroll-mt-20 scroll-mb-40">
						{#if done}
							<button
								type="button"
								aria-pressed="true"
								disabled={!active}
								class="flex min-h-14 w-full items-center gap-3 rounded-xl border border-border bg-surface px-4 py-2 text-left text-text-2 active:bg-surface-2"
								onclick={() => setStep(step.position, false)}
							>
								<Icon name="check_circle" filled class="text-success" />
								<span class="min-w-0 flex-1 truncate type-body-m">
									<span class="sr-only">Erledigt: </span><span class="font-num">{step.position + 1}</span>. {step.text}
								</span>
							</button>
						{:else if isCurrent}
							<div class="rounded-card border-2 border-primary bg-surface shadow-1">
								<button
									type="button"
									aria-pressed="false"
									disabled={!active}
									class="flex w-full flex-col gap-2 rounded-[18px] px-4 pt-4 pb-3 text-left text-text active:bg-surface-2"
									onclick={() => setStep(step.position, true)}
								>
									<span class="flex w-full items-center justify-between">
										<span class="inline-flex items-center gap-2 type-label-m text-primary">
											<span
												class="grid size-7 place-items-center rounded-full bg-primary font-num type-label-l text-on-primary"
												>{step.position + 1}</span
											>Jetzt
										</span>
										<Icon name="radio_button_unchecked" class="text-text-2" />
									</span>
									<span class="type-body-xl">
										<span class="sr-only">Schritt {step.position + 1}: </span>{step.text}
									</span>
								</button>
								{#if hasTimer}
									<div class="px-4 pb-4">
										<TimerChips
											text={step.text}
											label={stepTimerLabel(step.position + 1)}
											fallbackSeconds={step.duration_seconds}
											large
										/>
									</div>
								{/if}
							</div>
						{:else}
							<div class="rounded-card border border-border bg-surface">
								<button
									type="button"
									aria-pressed="false"
									disabled={!active}
									class="flex w-full gap-3 rounded-[19px] px-4 py-3.5 text-left active:bg-surface-2"
									onclick={() => setStep(step.position, true)}
								>
									<span
										class="grid size-7 shrink-0 place-items-center rounded-full border-[1.5px] border-outline font-num type-label-l text-text-2"
										aria-hidden="true">{step.position + 1}</span
									>
									<span class="min-w-0 flex-1 type-body-l text-text-2">
										<span class="sr-only">Schritt {step.position + 1}: </span>{step.text}
									</span>
								</button>
								{#if hasTimer}
									<div class="pr-4 pb-3.5 pl-14">
										<TimerChips
											text={step.text}
											label={stepTimerLabel(step.position + 1)}
											fallbackSeconds={step.duration_seconds}
											large
										/>
									</div>
								{/if}
							</div>
						{/if}
					</li>
				{/each}
			</ol>
		{/if}

		{#if active && weighing}
			<!-- 11d item 2: guided weighing, pot → gross → net and per 100 g → plate. -->
			<section bind:this={weighCard} class="scroll-mt-20" aria-labelledby="weigh-title">
				<Card class="flex flex-col gap-4">
					<h2 id="weigh-title" class="flex items-center gap-2 type-title-m text-text">
						<Icon name="scale" class="text-text-2" />Gericht wiegen
					</h2>
					{#if cookware.length === 0}
						<p class="type-body-m text-text-2">
							Es gibt noch kein Kochgeschirr mit Leergewicht. Lege es in den
							<a href="/einstellungen" class="font-semibold text-primary underline">Einstellungen</a> an.
						</p>
					{:else}
						<Select
							label="1. Topf oder Pfanne"
							bind:value={profileChoice}
							options={[
								{ value: '', label: 'Bitte wählen …' },
								...cookware.map((p) => ({ value: p.id, label: `${p.name} · ${fmt0(p.tare_weight_g)} g leer` }))
							]}
						/>
						<NumberField
							label="2. Gewicht mit Topf"
							unit="g"
							inputmode="numeric"
							min={1}
							disabled={!selectedProfile}
							bind:value={grossWeight}
							hint={selectedProfile ? `Der Topf wiegt leer ${fmt0(selectedProfile.tare_weight_g)} g.` : 'Erst den Topf wählen.'}
							error={grossError}
						/>
						<div class="rounded-xl bg-surface-2 px-4 py-3" aria-live="polite">
							<p class="type-label-m text-text-2">3. Gekochtes Gericht</p>
							{#if previewNet !== null && cookedValues}
								<p class="mt-1 flex flex-wrap items-baseline gap-x-2">
									<span class="font-num type-title-l text-text">{fmt0(previewNet)} g</span>
									<span class="type-body-m text-text-2">netto</span>
								</p>
								<p class="mt-2 type-body-m text-text">
									pro 100 g: <span class="font-num font-semibold">{fmt0(cookedValues.kcal)}</span> kcal
								</p>
								<div class="mt-1">{@render macroLine(cookedValues)}</div>
							{:else}
								<p class="mt-1 type-body-m text-text-2">Erscheint nach dem Wiegen.</p>
							{/if}
						</div>
						{#if cookedValues}
							<NumberField label="4. Teller-Rechner" unit="g" inputmode="numeric" min={1} bind:value={plateWeight} />
							{#if plateValues && plateWeight}
								<p class="-mt-2 type-body-m text-text">
									<span class="font-num">{fmt0(plateWeight)}</span> g:
									<span class="font-num font-semibold">{fmt0(plateValues.kcal)}</span> kcal
								</p>
								<div class="-mt-3">{@render macroLine(plateValues)}</div>
							{/if}
						{/if}
					{/if}
				</Card>
			</section>
		{:else if session.status === 'completed'}
			<section aria-labelledby="result-title">
				<Card class="flex flex-col gap-4">
					<h2 id="result-title" class="flex items-center gap-2 type-title-m text-text">
						<Icon name="check_circle" filled class="text-success" />Fertig gekocht
					</h2>
					<div class="rounded-xl bg-surface-2 px-4 py-3">
						<p class="flex flex-wrap items-baseline gap-x-2">
							<span class="font-num type-title-l text-text">{fmt0(session.cooked_weight_g ?? 0)} g</span>
							<span class="type-body-m text-text-2">netto</span>
						</p>
						{#if cookedValues}
							<p class="mt-2 type-body-m text-text">
								pro 100 g: <span class="font-num font-semibold">{fmt0(cookedValues.kcal)}</span> kcal
							</p>
							<div class="mt-1">{@render macroLine(cookedValues)}</div>
						{/if}
					</div>
					{#if cookedValues}
						<NumberField label="Teller-Rechner" unit="g" inputmode="numeric" min={1} bind:value={plateWeight} />
						{#if plateValues && plateWeight}
							<p class="-mt-2 type-body-m text-text">
								<span class="font-num">{fmt0(plateWeight)}</span> g:
								<span class="font-num font-semibold">{fmt0(plateValues.kcal)}</span> kcal
							</p>
							<div class="-mt-3">{@render macroLine(plateValues)}</div>
						{/if}
					{/if}
				</Card>
			</section>
		{:else if session.status === 'cancelled'}
			<p class="flex items-center gap-2 rounded-xl bg-surface-2 px-4 py-3 type-body-m text-text-2">
				<Icon name="info" />Dieser Kochvorgang wurde abgebrochen. Das Rezept ist unverändert.
			</p>
		{/if}
	</div>

	<!-- K1: one primary action that follows the progress.
	     TODO(ANNahme): "Kochen abschließen" lives here, not inside the card
	     (plan 11d item 2), so there is only ever one primary button. -->
	{#if active}
		<PageActions>
			{#if weighing}
				<Button
					full
					write
					icon="check"
					class="whitespace-nowrap"
					disabled={previewNet === null}
					loading={finishing}
					onclick={finish}>Kochen abschließen</Button
				>
			{:else if !allDone}
				<Button full icon="check" class="whitespace-nowrap" onclick={tickCurrent}
					>Schritt {steps.indexOf(current!) + 1} abhaken</Button
				>
			{:else}
				<Button full icon="scale" class="whitespace-nowrap" onclick={startWeighing}>Fertig – Gericht wiegen</Button>
			{/if}
		</PageActions>
	{:else if session.status === 'completed'}
		<PageActions>
			<Button full icon="takeout_dining" class="whitespace-nowrap" href="/mealprep?session={session.id}"
				>Als Mealprep einräumen</Button
			>
		</PageActions>
	{/if}

	<!-- A typed gross weight is the only input autosave does not cover. -->
	<UnsavedGuard dirty={active && weighing && grossWeight != null && !finishing} />
{/if}

<ConfirmDialog
	open={confirmCancel}
	title="Kochen abbrechen?"
	message="Die angepassten Mengen dieses Kochvorgangs gehen verloren. Das Rezept bleibt unverändert."
	confirmLabel="Kochen abbrechen"
	cancelLabel="Weiterkochen"
	busy={cancelling}
	onconfirm={cancelCooking}
	oncancel={() => (confirmCancel = false)}
/>
