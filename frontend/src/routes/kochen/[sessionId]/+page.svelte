<script lang="ts">
	/**
	 * SPEC.md section 9.4 cook mode.
	 *
	 * Live cooking run of one recipe: header with the LIVE badge and the
	 * "Beenden" action, the ingredient card of actual amounts (overrides stay in
	 * the session, SPEC.md section 6.4), the large step cards with the current
	 * step highlighted, and the completion card that derives the net weight from
	 * the cookware's tare and shows the per-100-g values plus the plate
	 * calculator.
	 */

	import { onMount } from 'svelte';
	import { page } from '$app/state';
	import { goto } from '$app/navigation';
	import Icon from '$lib/components/ui/Icon.svelte';
	import ConfirmDialog from '$lib/components/ui/ConfirmDialog.svelte';
	import IconButton from '$lib/components/ui/IconButton.svelte';
	import { canGoBack, goBack } from '$lib/stores/shell';
	import MacroChips from '$lib/components/MacroChips.svelte';
	import TimerChips from '$lib/components/TimerChips.svelte';
	import {
		ApiError,
		getCookSession,
		isOffline,
		listContainerProfiles,
		updateCookSession
	} from '$lib/api';
	import { cookedPer100g, netWeight, parseGrams, plateMacros, readCheckedSteps, writeCheckedSteps } from '$lib/cook';
	import { scaleMacros } from '$lib/macros';
	import { stepTimerLabel } from '$lib/stores/timer';
	import { online, pushToast } from '$lib/stores/ui';
	import type { ContainerProfile, CookSession, MacroValues } from '$lib/types';

	const sessionId = $derived(Number(page.params.sessionId));

	let session = $state<CookSession | null>(null);
	let cookware = $state<ContainerProfile[]>([]);
	let loading = $state(true);
	let error = $state<string | null>(null);

	/** Step positions ticked off; visual state in localStorage (SPEC.md 9.4). */
	let checkedSteps = $state<number[]>([]);
	/** Draft overrides keyed by session-line id, so typing is not clobbered. */
	let drafts = $state<Record<number, string>>({});
	let savingLine = $state<number | null>(null);

	/** Completion card state. */
	let profileId = $state<number | null>(null);
	let grossInput = $state('');
	let finishing = $state(false);
	/** Plate calculator input, in grams. */
	let plateInput = $state('250');
	let confirmCancel = $state(false);
	/** SPEC.md section 9.4: "Gericht ist fertig" activates the card early. */
	let forceFinish = $state(false);

	onMount(async () => {
		try {
			const [loadedSession, profiles] = await Promise.all([
				getCookSession(sessionId),
				listContainerProfiles('cookware')
			]);
			apply(loadedSession);
			cookware = profiles;
		} catch (caught) {
			if (isOffline(caught)) {
				$online = false;
				error = 'Offline – die Kochsession ist nicht im Cache.';
			} else if (caught instanceof ApiError) {
				error = caught.message;
			}
		} finally {
			loading = false;
		}
	});

	/** Store a freshly loaded session and restore its per-session UI state. */
	function apply(next: CookSession) {
		session = next;
		if (next.status !== 'active') {
			checkedSteps = next.steps.map((step) => step.position);
		} else if (checkedSteps.length === 0) {
			checkedSteps = readCheckedSteps(next.id);
		}
		if (next.cookware_profile_id) profileId = next.cookware_profile_id;
	}

	/** The step the cook is on: the first one not ticked off (SPEC.md 9.4). */
	const currentPosition = $derived(
		session ? (session.steps.find((step) => !checkedSteps.includes(step.position))?.position ?? null) : null
	);

	const allDone = $derived(session ? session.steps.length > 0 && currentPosition === null : false);

	/**
	 * SPEC.md section 9.4: the completion card is "aktiv nach letztem Schritt
	 * oder Button 'Gericht ist fertig'". A stepless recipe has nothing to tick
	 * off, so its card is active from the start.
	 */
	const canFinish = $derived(
		session ? allDone || forceFinish || session.steps.length === 0 : false
	);

	const selectedProfile = $derived(cookware.find((item) => item.id === profileId) ?? null);

	/** Live net weight from the typed gross value and the selected tare. */
	const previewNet = $derived(
		selectedProfile && parseGrams(grossInput) !== null
			? netWeight(parseGrams(grossInput)!, selectedProfile.tare_weight_g)
			: null
	);

	/** SPEC.md section 6.4: cooked values from the session's raw total. */
	const cookedValues = $derived.by((): MacroValues | null => {
		if (!session) return null;
		const net = session.cooked_weight_g ?? previewNet;
		if (!net || net <= 0) return null;
		return cookedPer100g(session.macros.total, net);
	});

	const plateAmount = $derived(parseGrams(plateInput));
	const plateValues = $derived(
		cookedValues && plateAmount ? plateMacros(cookedValues, plateAmount) : null
	);

	function formatMacro(value: number): string {
		return value.toLocaleString('de-DE', { minimumFractionDigits: 1, maximumFractionDigits: 1 });
	}

	/** CHANGES.md C5: the factor badge reads "×2" or "×1,5", never "×2,0". */
	function formatFactor(value: number): string {
		return value.toLocaleString('de-DE', { maximumFractionDigits: 2 });
	}

	function stepLabel(position: number): string {
		return stepTimerLabel(position + 1);
	}

	function toggleStep(position: number) {
		if (!session) return;
		checkedSteps = checkedSteps.includes(position)
			? checkedSteps.filter((value) => value !== position)
			: [...checkedSteps, position];
		writeCheckedSteps(session.id, checkedSteps);
	}

	/** Push all pending overrides in one request (SPEC.md 6.4). */
	async function saveOverrides() {
		if (!session) return;
		const payload = Object.entries(drafts)
			.map(([id, value]) => ({ id: Number(id), amount_g: parseGrams(value) }))
			.filter((entry): entry is { id: number; amount_g: number } => entry.amount_g !== null);
		if (payload.length === 0) {
			drafts = {};
			return;
		}
		savingLine = -1;
		try {
			apply(await updateCookSession(session.id, { ingredients: payload }));
			drafts = {};
			pushToast('Ist-Mengen übernommen.', 'success');
		} catch (caught) {
			pushToast(caught instanceof ApiError ? caught.message : 'Speichern fehlgeschlagen.', 'error');
		} finally {
			savingLine = null;
		}
	}

	/** Reset one line back to the recipe's original amount. */
	async function resetLine(lineId: number, original: number) {
		if (!session) return;
		savingLine = lineId;
		try {
			apply(await updateCookSession(session.id, { ingredients: [{ id: lineId, amount_g: original }] }));
			delete drafts[lineId];
			drafts = { ...drafts };
		} catch (caught) {
			pushToast(caught instanceof ApiError ? caught.message : 'Zurücksetzen fehlgeschlagen.', 'error');
		} finally {
			savingLine = null;
		}
	}

	async function finish() {
		if (!session || profileId === null) return;
		const gross = parseGrams(grossInput);
		if (gross === null) {
			pushToast('Bitte das Bruttogewicht eingeben.', 'error');
			return;
		}
		finishing = true;
		try {
			apply(
				await updateCookSession(session.id, {
					cookware_profile_id: profileId,
					gross_weight_g: gross,
					status: 'completed'
				})
			);
			pushToast('Session abgeschlossen.', 'success');
		} catch (caught) {
			pushToast(caught instanceof ApiError ? caught.message : 'Abschließen fehlgeschlagen.', 'error');
		} finally {
			finishing = false;
		}
	}

	async function cancelSession() {
		if (!session) return;
		try {
			apply(await updateCookSession(session.id, { status: 'cancelled' }));
			pushToast('Session abgebrochen.', 'info');
			await goto(`/rezepte/${session.recipe_id}`);
		} catch (caught) {
			pushToast(caught instanceof ApiError ? caught.message : 'Abbrechen fehlgeschlagen.', 'error');
			confirmCancel = false;
		}
	}
</script>

<svelte:head>
	<title>{session ? `Kochen: ${session.recipe_title} · KitchenForge` : 'Kochmodus · KitchenForge'}</title>
</svelte:head>

{#if loading}
	<div class="animate-pulse space-y-4">
		<div class="h-8 w-2/3 rounded bg-zinc-200 dark:bg-zinc-800"></div>
		<div class="h-40 rounded-2xl bg-zinc-200 dark:bg-zinc-800"></div>
		<div class="h-56 rounded-2xl bg-zinc-200 dark:bg-zinc-800"></div>
	</div>
{:else if !session}
	<div class="rounded-xl border border-dashed border-zinc-300 px-6 py-12 text-center dark:border-zinc-700">
		<p class="mb-4 font-medium">{error ?? 'Kochsession nicht gefunden.'}</p>
		<a href="/" class="inline-flex min-h-[44px] items-center rounded-lg bg-amber-600 px-4 py-2.5 font-medium text-white">
			Zur Übersicht
		</a>
	</div>
{:else}
	<!-- Header: title, LIVE badge (or the final status) and "Beenden" (9.4). -->
	<header class="mb-4 flex items-start gap-3">
		<!-- D1 (11b): back through the history, else to the recipe. The full
		     app bar of the cooking mode comes with 11d. -->
		<IconButton
			icon="arrow_back"
			label="Zurück"
			href="/rezepte/{session.recipe_id}"
			onclick={(event) => {
				if (!canGoBack()) return;
				event.preventDefault();
				goBack();
			}}
		/>
		<div class="min-w-0 flex-1">
			<h1 class="truncate text-xl font-semibold tracking-tight">{session.recipe_title}</h1>
			<p class="mt-1 flex items-center gap-2">
				{#if session.status === 'active'}
					<span class="inline-flex items-center gap-1 rounded-full bg-red-500/15 px-2 py-0.5 text-xs font-bold tracking-wide text-red-600 dark:text-red-400">
						<span class="size-2 animate-pulse rounded-full bg-red-500" aria-hidden="true"></span>
						LIVE
					</span>
				{:else if session.status === 'completed'}
					<span class="inline-flex items-center gap-1 rounded-full bg-green-500/15 px-2 py-0.5 text-xs font-semibold text-green-700 dark:text-green-400">
						<Icon name="check" size={13} />
						Abgeschlossen
					</span>
				{:else}
					<span class="rounded-full bg-zinc-200 px-2 py-0.5 text-xs font-semibold text-zinc-600 dark:bg-zinc-800 dark:text-zinc-300">
						Abgebrochen
					</span>
				{/if}
				<span class="text-xs text-text-3">
					{session.servings} {session.servings === 1 ? 'Portion' : 'Portionen'}
				</span>
				{#if session.scale_factor !== 1}
					<!-- CHANGES.md C5: the session started from a scaled detail page. -->
					<span
						class="inline-flex items-center rounded-full bg-amber-500/15 px-2 py-0.5 text-xs font-semibold text-amber-700 dark:text-amber-300"
						title="Aus der Detailseite skaliert übernommen – das Basisrezept bleibt unverändert."
					>
						skaliert ×{formatFactor(session.scale_factor)}
					</span>
				{/if}
			</p>
		</div>
		{#if session.status === 'active'}
			<button
				type="button"
				class="flex min-h-[44px] shrink-0 items-center gap-1.5 rounded-lg border border-zinc-300 px-3 py-2 text-sm font-medium text-zinc-700 hover:bg-zinc-100 dark:border-zinc-700 dark:text-zinc-200 dark:hover:bg-zinc-800"
				onclick={() => (confirmCancel = true)}
			>
				<!-- TODO(ANNahme): Lucide "Square" has no symbol in the plan (the button moves into the ⋮ menu in 11d); "cancel" until then. -->
				<Icon name="cancel" size={15} />
				Beenden
			</button>
		{/if}
	</header>

	<!-- Card "Zutaten (Ist-Mengen)" (SPEC.md section 9.4). -->
	<section class="mb-4 rounded-2xl border border-zinc-200 bg-white p-4 dark:border-zinc-800 dark:bg-zinc-900">
		<h2 class="mb-1 flex items-center gap-2 font-semibold">
			<Icon name="restaurant" size={18} />
			Zutaten (Ist-Mengen)
		</h2>
		<p class="mb-3 text-xs text-zinc-500 dark:text-zinc-400">
			Änderungen gelten nur für diese Session.
		</p>

		<ul class="divide-y divide-zinc-200 dark:divide-zinc-800">
			{#each session.ingredients as line (line.id)}
				{@const draft = drafts[line.id] ?? String(Math.round(line.amount_g))}
				{@const changed = line.amount_g !== line.original_amount_g}
				<li class="flex items-center gap-2 py-2">
					<div class="min-w-0 flex-1">
						<p class="truncate text-sm font-medium">{line.ingredient.name}</p>
						<p class="text-xs text-zinc-500 dark:text-zinc-400">
							{#if changed}
								<span class="line-through">{Math.round(line.original_amount_g)} g</span>
								<span class="mx-1">→</span>
							{/if}
							{Math.round(line.amount_g)} g
						</p>
					</div>
					<input
						type="number"
						inputmode="numeric"
						min="1"
						step="1"
						class="min-h-[44px] w-24 rounded-lg border border-zinc-300 bg-white px-3 py-2 text-right text-base dark:border-zinc-700 dark:bg-zinc-950"
						aria-label="Ist-Menge {line.ingredient.name} in Gramm"
						disabled={session.status !== 'active'}
						value={draft}
						oninput={(event) => (drafts = { ...drafts, [line.id]: event.currentTarget.value })}
					/>
					<button
						type="button"
						class="flex size-11 shrink-0 items-center justify-center rounded-lg border border-zinc-300 text-zinc-500 hover:bg-zinc-100 disabled:opacity-40 dark:border-zinc-700 dark:hover:bg-zinc-800"
						aria-label="{line.ingredient.name} auf Originalmenge zurücksetzen"
						title="Auf Originalmenge zurücksetzen"
						disabled={session.status !== 'active' || savingLine === line.id}
						onclick={() => resetLine(line.id, line.original_amount_g)}
					>
						<Icon name="restart_alt" size={16} />
					</button>
				</li>
			{/each}
		</ul>

		<div class="mt-3 flex items-center justify-between gap-3 border-t border-zinc-200 pt-3 dark:border-zinc-800">
			<p class="text-sm">
				<span class="text-zinc-500 dark:text-zinc-400">Roh gesamt:</span>
				<span class="font-semibold">{Math.round(session.raw_total_weight_g)} g</span>
				{#if Math.round(session.raw_total_weight_g) !== Math.round(session.recipe_total_weight_g)}
					<span class="ml-1 text-xs text-zinc-500 dark:text-zinc-400">
						(Rezept: {Math.round(session.recipe_total_weight_g)} g)
					</span>
				{/if}
			</p>
			<button
				type="button"
				class="min-h-[44px] rounded-lg bg-amber-600 px-4 py-2 text-sm font-semibold text-white disabled:opacity-50"
				disabled={session.status !== 'active' || Object.keys(drafts).length === 0 || savingLine === -1}
				onclick={saveOverrides}
			>
				Ist-Mengen speichern
			</button>
		</div>

		<p class="mt-3 text-xs text-zinc-500 dark:text-zinc-400">
			Roh-Nährwerte dieser Session: {session.macros.total.kcal} kcal · P {formatMacro(session.macros.total.protein)} g ·
			K {formatMacro(session.macros.total.carbs)} g · F {formatMacro(session.macros.total.fat)} g
		</p>
	</section>

	<!-- Card "Schritte" (SPEC.md section 9.4). -->
	{#if session.steps.length > 0}
		<section class="mb-4">
			<h2 class="mb-2 flex items-center gap-2 text-lg font-semibold">
				<Icon name="skillet" size={20} />
				Schritte
			</h2>
			<ol class="space-y-3">
				{#each session.steps as step (step.id)}
					{@const done = checkedSteps.includes(step.position)}
					{@const current = currentPosition === step.position}
					<li
						class="rounded-2xl border-2 p-4 transition {current
							? 'border-amber-500 bg-amber-50/60 dark:bg-amber-950/20'
							: 'border-zinc-200 bg-white dark:border-zinc-800 dark:bg-zinc-900'} {done ? 'opacity-60' : ''}"
					>
						<div class="flex gap-3">
							<button
								type="button"
								class="flex size-9 shrink-0 items-center justify-center rounded-full text-sm font-semibold {done
									? 'bg-green-500 text-white'
									: current
										? 'bg-amber-600 text-white'
										: 'bg-zinc-200 text-zinc-700 dark:bg-zinc-800 dark:text-zinc-200'}"
								aria-pressed={done}
								aria-label="Schritt {step.position + 1} {done ? 'wieder öffnen' : 'abhaken'}"
								onclick={() => toggleStep(step.position)}
							>
								{#if done}
									<Icon name="check" size={18} />
								{:else}
									{step.position + 1}
								{/if}
							</button>
							<p class="flex-1 text-base leading-relaxed {done ? 'line-through' : ''}">
								{step.text}
							</p>
						</div>
						{#if step.duration_seconds || step.text}
							<TimerChips
								text={step.text}
								label={stepLabel(step.position)}
								fallbackSeconds={step.duration_seconds}
								large
							/>
						{/if}
					</li>
				{/each}
			</ol>
		</section>
	{/if}

	<!-- Card "Fertigstellung" (SPEC.md section 9.4). -->
	<section
		class="mb-4 rounded-2xl border p-4 {canFinish || session.status !== 'active'
			? 'border-zinc-200 bg-white dark:border-zinc-800 dark:bg-zinc-900'
			: 'border-dashed border-zinc-300 dark:border-zinc-700'}"
	>
		<h2 class="mb-1 flex items-center gap-2 font-semibold">
			<Icon name="scale" size={18} />
			Fertigstellung
		</h2>

		{#if session.status === 'active' && !canFinish}
			<p class="mb-3 text-xs text-text-3">
				Aktiv nach dem letzten Schritt – oder jetzt schon starten.
			</p>
			<button
				type="button"
				class="mb-3 flex min-h-[44px] w-full items-center justify-center gap-2 rounded-lg border border-amber-600 px-4 py-2.5 font-semibold text-amber-700 dark:text-amber-400"
				onclick={() => (forceFinish = true)}
			>
				<Icon name="local_fire_department" size={18} />
				Gericht ist fertig
			</button>
		{/if}

		<div class={session.status === 'active' && !canFinish ? 'pointer-events-none opacity-50' : ''}>
			{#if session.status === 'active'}
				<!-- 1. Cookware select, showing the tare weight. -->
				<label class="mb-3 block">
					<span class="mb-1 block text-sm font-medium">Kochgeschirr (Tara)</span>
					<select
						class="min-h-[44px] w-full rounded-lg border border-zinc-300 bg-white px-3 py-2 text-base dark:border-zinc-700 dark:bg-zinc-950"
						bind:value={profileId}
					>
						<option value={null}>Bitte wählen …</option>
						{#each cookware as profile (profile.id)}
							<option value={profile.id}>
								{profile.name} · {Math.round(profile.tare_weight_g)} g
							</option>
						{/each}
					</select>
				</label>

				<!-- 2. Gross weight, with the live net weight underneath. -->
				<label class="mb-3 block">
					<span class="mb-1 block text-sm font-medium">Bruttogewicht inkl. Topf (g)</span>
					<input
						type="number"
						inputmode="numeric"
						min="1"
						step="1"
						bind:value={grossInput}
						placeholder="z. B. 1700"
						class="min-h-[44px] w-full rounded-lg border border-zinc-300 bg-white px-3 py-2 text-base dark:border-zinc-700 dark:bg-zinc-950"
					/>
				</label>
				<p class="mb-4 rounded-lg bg-zinc-100 px-3 py-2 text-sm dark:bg-zinc-800">
					Netto-Endgewicht:
					{#if previewNet !== null}
						<span class="font-semibold">{previewNet} g</span>
					{:else if selectedProfile && parseGrams(grossInput) !== null}
						<!-- Only an actual entry can be wrong; an empty form is not an error. -->
						<span class="text-red-600 dark:text-red-400">
							muss größer als 0 g sein (Tara {Math.round(selectedProfile.tare_weight_g)} g)
						</span>
					{:else}
						<span class="text-zinc-500 dark:text-zinc-400">
							{selectedProfile ? 'Bruttogewicht eingeben' : 'Kochgeschirr wählen'}
						</span>
					{/if}
				</p>

				<button
					type="button"
					class="mb-3 flex min-h-[44px] w-full items-center justify-center gap-2 rounded-lg bg-amber-600 px-4 py-2.5 font-semibold text-white disabled:opacity-50"
					disabled={finishing || profileId === null || previewNet === null}
					onclick={finish}
				>
					<!-- SPEC.md section 9.4 step 5 names this "Session abschließen"; the
					     unlock button above already says "Gericht ist fertig". -->
					<Icon name="local_fire_department" size={18} />
					{finishing ? 'Schließt ab …' : 'Session abschließen'}
				</button>
			{:else}
				<p class="mb-4 rounded-lg bg-zinc-100 px-3 py-2 text-sm dark:bg-zinc-800">
					Netto-Endgewicht: <span class="font-semibold">{Math.round(session.cooked_weight_g ?? 0)} g</span>
				</p>
			{/if}

			<!-- 3. Per-100-g values of the finished dish. -->
			{#if cookedValues}
				<div class="mb-4 rounded-xl bg-amber-500/10 p-3 dark:bg-amber-950/30">
					<p class="mb-2 text-sm font-semibold">Pro 100 g gekocht</p>
					<p class="mb-2 flex items-baseline gap-2">
						<span class="text-2xl font-bold text-amber-700 dark:text-amber-400">{cookedValues.kcal}</span>
						<span class="text-sm text-zinc-600 dark:text-zinc-300">kcal</span>
					</p>
					<MacroChips macros={cookedValues} />
				</div>

				<!-- 4. Plate calculator (SPEC.md section 6.4). -->
				<label class="block">
					<span class="mb-1 block text-sm font-medium">Teller-Rechner (g)</span>
					<input
						type="number"
						inputmode="numeric"
						min="1"
						step="1"
						bind:value={plateInput}
						class="min-h-[44px] w-full rounded-lg border border-zinc-300 bg-white px-3 py-2 text-base dark:border-zinc-700 dark:bg-zinc-950"
					/>
				</label>
				{#if plateValues && plateAmount}
					<p class="mt-3 rounded-lg bg-zinc-100 px-3 py-2 text-sm dark:bg-zinc-800">
						{plateAmount} g:
						<span class="font-semibold text-amber-700 dark:text-amber-400">{plateValues.kcal} kcal</span>
						· P {formatMacro(plateValues.protein)} g · K {formatMacro(plateValues.carbs)} g · F {formatMacro(
							plateValues.fat
						)} g
					</p>
				{/if}
			{:else}
				<p class="text-sm text-text-3">
					Die gekochten Werte erscheinen, sobald das Netto-Endgewicht bekannt ist.
				</p>
			{/if}
		</div>

		{#if session.status === 'completed'}
			<!-- 5. Mealprep (SPEC.md section 9.4 step 5): the completed dish can be
			     arranged straight into containers, pre-filled with this session. -->
			<a
				href="/mealprep?session={session.id}"
				class="mt-4 flex min-h-[44px] w-full items-center justify-center gap-2 rounded-xl border border-amber-600 bg-amber-50 px-4 py-3 font-semibold text-amber-800 hover:bg-amber-100 dark:bg-amber-950/40 dark:text-amber-300 dark:hover:bg-amber-950/60"
			>
				<Icon name="ac_unit" size={18} />
				Als Mealprep einräumen
			</a>
		{/if}
	</section>

	<!-- Original-werte hint: the session never changed the recipe (6.4). -->
	<p class="mb-2 text-center text-xs text-text-3">
		Das Basisrezept bleibt unverändert.
	</p>
{/if}

<ConfirmDialog
	open={confirmCancel}
	title="Session beenden?"
	message="Die Session wird abgebrochen. Die Ist-Mengen dieser Session gehen verloren, das Rezept bleibt unverändert."
	confirmLabel="Abbrechen & beenden"
	cancelLabel="Weiterkochen"
	onconfirm={cancelSession}
	oncancel={() => (confirmCancel = false)}
/>
