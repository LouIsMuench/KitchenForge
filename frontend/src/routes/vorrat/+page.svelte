<script lang="ts">
	/**
	 * SPEC.md section 9.7: the Vorrat screen, two tabs. Rebuilt in phase 11e.
	 *
	 * "Vorrat": one list card (ingredient, amount, MHD with status icon + text);
	 * a row tap edits, the trailing button removes with "Rückgängig" (11b, G9).
	 * "Zutat hinzufügen" (bottom action bar, or the empty state's single CTA,
	 * V5) opens the full-screen picker; a missing ingredient is created right
	 * there with the shared ingredient sheet and taken over (V1), then a small
	 * sheet asks for amount and MHD (V2). An ingredient already in stock opens
	 * its entry instead, because the POST would overwrite it silently.
	 *
	 * "Was kann ich kochen?": recipes ranked by coverage (SPEC.md 6.6) with the
	 * recipe image and an icon + text badge (V3, V4); below 60 % hidden.
	 */
	import { onMount } from 'svelte';
	import Button from '$lib/components/ui/Button.svelte';
	import Card from '$lib/components/ui/Card.svelte';
	import EmptyState from '$lib/components/ui/EmptyState.svelte';
	import Field from '$lib/components/ui/Field.svelte';
	import Icon from '$lib/components/ui/Icon.svelte';
	import IconButton from '$lib/components/ui/IconButton.svelte';
	import NumberField from '$lib/components/ui/NumberField.svelte';
	import Sheet from '$lib/components/ui/Sheet.svelte';
	import Skeleton from '$lib/components/ui/Skeleton.svelte';
	import Tabs from '$lib/components/ui/Tabs.svelte';
	import PageActions from '$lib/components/PageActions.svelte';
	import RecipeImage from '$lib/components/RecipeImage.svelte';
	import IngredientModal from '$lib/components/IngredientModal.svelte';
	import IngredientPickerScreen from '$lib/components/IngredientPickerScreen.svelte';
	import { ApiError, createIngredient, listIngredients, onFreshData } from '$lib/api';
	import { coverageLook } from '$lib/catalogView';
	import { productDraft } from '$lib/foodSearch';
	import { expiryLevel, expiryStatus, formatCountdown, formatDate, parseIsoDate } from '$lib/mhd';
	import { loadPantry, pantryItems, pantryLoaded, removeItem, saveItem, visibleCoverage } from '$lib/stores/pantry';
	import { pushToast } from '$lib/stores/ui';
	import type { BarcodeProduct, Ingredient, IngredientWrite, LabelField, PantryItem } from '$lib/types';

	let tab = $state<'vorrat' | 'kochen'>('vorrat');
	let ingredients = $state<Ingredient[]>([]);
	let loading = $state(true);
	let loadError = $state<string | null>(null);

	// --- add / edit -------------------------------------------------------
	let pickerOpen = $state(false);
	let modalOpen = $state(false);
	let modalName = $state('');
	let modalInitial = $state<Partial<IngredientWrite> | null>(null);
	let modalFlags = $state<LabelField[]>([]);

	let formOpen = $state(false);
	/** The entry being edited, or null while adding a new one. */
	let editing = $state<PantryItem | null>(null);
	let picked = $state<Ingredient | null>(null);
	let formQuantity = $state<number | null>(null);
	let formExpiry = $state('');
	let pristine = $state('');
	let saving = $state(false);
	let formError = $state<string | null>(null);
	let sheet = $state<Sheet>();

	onMount(() => {
		void loadAll();
		return onFreshData(() => void loadAll());
	});

	function loadAll() {
		void listIngredients()
			.then((list) => (ingredients = list))
			.catch(() => undefined); // the pantry load below reports the problem
		return load();
	}

	async function load() {
		loading = !$pantryLoaded;
		loadError = null;
		try {
			await loadPantry();
		} catch (caught) {
			loadError = caught instanceof ApiError ? caught.message : 'Bitte die Verbindung prüfen.';
		} finally {
			loading = false;
		}
	}

	function openAdd() {
		pickerOpen = true;
	}

	/**
	 * Picker choice: a stocked ingredient edits its entry, a new one asks for amount and MHD.
	 * TODO(ANNahme): SPEC §9.7 does not say what adding a stocked ingredient does; the
	 * upsert would overwrite amount and MHD silently, so its entry opens instead.
	 */
	function choose(ingredient: Ingredient) {
		const existing = $pantryItems.find((item) => item.ingredient_id === ingredient.id);
		if (existing) return openEdit(existing);
		editing = null;
		picked = ingredient;
		formQuantity = null;
		formExpiry = '';
		openForm();
	}

	function openEdit(item: PantryItem) {
		editing = item;
		picked = item.ingredient;
		formQuantity = item.quantity_g;
		formExpiry = item.expires_at ?? '';
		openForm();
	}

	function openForm() {
		formError = null;
		pristine = snapshot();
		formOpen = true;
	}

	const snapshot = () => JSON.stringify([formQuantity, formExpiry]);
	// TODO(ANNahme): only typed amount/MHD counts as unsaved; the choice is one tap to redo.
	const dirty = $derived(formOpen && snapshot() !== pristine);

	function created(ingredient: Ingredient) {
		ingredients = [...ingredients, ingredient].sort((a, b) => a.name.localeCompare(b.name, 'de'));
		// The ingredient sheet closes itself after onsaved; then ask for the amount.
		queueMicrotask(() => choose(ingredient));
	}

	/** An Open Food Facts hit: complete ones are created at once, others open the form flagged. */
	async function addProduct(product: BarcodeProduct) {
		const { values, missing } = productDraft(product);
		const name = values.name ?? product.product_name;
		const same = ingredients.find((item) => item.name.toLowerCase() === name.toLowerCase());
		if (same) return choose(same);
		if (missing.length === 0) {
			try {
				const made = await createIngredient({
					kcal_per_100g: 0,
					protein_per_100g: 0,
					carbs_per_100g: 0,
					fat_per_100g: 0,
					...values,
					name
				});
				pushToast(`Zutat „${made.name}“ angelegt.`, 'success');
				ingredients = [...ingredients, made].sort((a, b) => a.name.localeCompare(b.name, 'de'));
				return choose(made);
			} catch {
				// e.g. offline: the form shows the error on save
			}
		}
		modalName = '';
		modalInitial = values;
		modalFlags = missing;
		modalOpen = true;
	}

	async function submit(event: SubmitEvent) {
		event.preventDefault();
		if (!picked || saving) return;
		if (formQuantity !== null && !(formQuantity > 0)) {
			formError = 'Die Menge muss größer als 0 g sein.';
			return;
		}
		saving = true;
		formError = null;
		try {
			await saveItem({
				ingredient_id: picked.id,
				quantity_g: formQuantity === null ? null : Math.round(formQuantity),
				expires_at: formExpiry.trim() === '' ? null : formExpiry.trim()
			});
			pushToast(editing ? 'Vorrat aktualisiert.' : `„${picked.name}“ hinzugefügt.`, 'success');
			pristine = snapshot();
			editing = picked = null;
			formOpen = false;
		} catch (caught) {
			formError = caught instanceof ApiError ? caught.message : 'Speichern fehlgeschlagen.';
		} finally {
			saving = false;
		}
	}

	/**
	 * G9 (11b): leaving the pantry is reversible (POST upserts the same entry
	 * again), so it gets "Rückgängig" instead of a confirm dialog.
	 * TODO(ANNahme): plan 11b item 4 names "Vorrat neu anlegen" as undoable, so
	 * removing an entry is no longer "Löschen" with a confirmation.
	 */
	async function remove(item: PantryItem) {
		try {
			await removeItem(item.id);
			pushToast(`„${item.ingredient.name}“ aus dem Vorrat entfernt.`, 'success', {
				actionLabel: 'Rückgängig',
				onaction: () => void restore(item)
			});
		} catch (caught) {
			pushToast(caught instanceof ApiError ? caught.message : 'Entfernen fehlgeschlagen.', 'error');
		}
	}

	async function restore(item: PantryItem) {
		try {
			await saveItem({ ingredient_id: item.ingredient_id, quantity_g: item.quantity_g, expires_at: item.expires_at });
		} catch (caught) {
			pushToast(caught instanceof ApiError ? caught.message : 'Wiederherstellen fehlgeschlagen.', 'error');
		}
	}

	const fmt0 = (v: number) => Math.round(v).toLocaleString('de-DE');
</script>

<svelte:head>
	<title>Vorrat · KitchenForge</title>
</svelte:head>

<h1 class="mb-2 type-title-l text-text">Vorrat</h1>

<Tabs
	label="Vorrat"
	bind:value={tab}
	tabs={[
		{ value: 'vorrat', label: 'Vorrat', count: loading || loadError ? undefined : $pantryItems.length },
		{ value: 'kochen', label: 'Was kann ich kochen?', count: loading || loadError ? undefined : $visibleCoverage.length }
	]}
>
	<div class="pt-4">
		{#if loading}
			<div class="flex flex-col gap-3" aria-busy="true">
				<Skeleton class="h-5 w-2/3" />
				<Skeleton class="h-16 w-full rounded-card" />
				<Skeleton class="h-16 w-full rounded-card" />
				<Skeleton class="h-16 w-full rounded-card" />
			</div>
		{:else if loadError}
			<EmptyState icon="error" title="Vorrat nicht verfügbar" text={loadError}>
				{#snippet action()}
					<Button variant="tonal" icon="refresh" onclick={load}>Erneut versuchen</Button>
				{/snippet}
			</EmptyState>
		{:else if tab === 'vorrat'}
			{#if $pantryItems.length === 0}
				<EmptyState
					icon="kitchen"
					title="Der Vorrat ist leer"
					text="Trag ein, was du da hast. Grundzutaten wie Salz und Öl zählen immer als vorhanden."
				>
					{#snippet action()}
						<Button icon="add" write offline onclick={openAdd}>Zutat hinzufügen</Button>
					{/snippet}
				</EmptyState>
			{:else}
				<p class="mb-3 flex items-start gap-2 px-1 type-body-m text-text-2">
					<Icon name="info" size={20} class="shrink-0" />Grundzutaten (Salz, Öl, …) gelten immer als vorhanden.
				</p>
				<Card class="px-2 py-1">
					<ul class="divide-y divide-border">
						{#each $pantryItems as item (item.id)}
							{@const expiry = parseIsoDate(item.expires_at)}
							{@const status = expiryStatus(expiryLevel(expiry))}
							<li class="flex items-center gap-1">
								<button
									type="button"
									class="flex min-h-14 min-w-0 flex-1 flex-col gap-0.5 rounded-xl px-2 py-2 text-left active:bg-surface-2"
									onclick={() => openEdit(item)}
									aria-label="{item.ingredient.name} bearbeiten"
								>
									<span class="type-body-l text-text">{item.ingredient.name}</span>
									<span class="type-body-m text-text-2">
										{#if item.quantity_g !== null}<span class="font-num">{fmt0(item.quantity_g)} g</span>{:else}Menge offen{/if}
									</span>
									{#if expiry}
										<!-- SPEC.md 9.7: the MHD in the inventory's colours, icon + text. -->
										<span class="flex items-center gap-1 type-caption {status.tone}">
											<Icon name={status.icon} size={16} filled class="shrink-0" />
											<span>MHD <span class="font-num whitespace-nowrap">{formatDate(expiry)}</span> · {formatCountdown(expiry)}</span>
										</span>
									{/if}
								</button>
								<IconButton
									icon="delete"
									label="{item.ingredient.name} aus dem Vorrat entfernen"
									write offline
									onclick={() => remove(item)}
								/>
							</li>
						{/each}
					</ul>
				</Card>
			{/if}
		{:else if $visibleCoverage.length === 0}
			<EmptyState
				icon="skillet"
				title={$pantryItems.length === 0 ? 'Noch nichts im Vorrat' : 'Kein Rezept passt genug'}
				text={$pantryItems.length === 0
					? 'Fülle zuerst den Tab „Vorrat“, dann erscheinen hier passende Rezepte.'
					: 'Rezepte erscheinen ab 60 % der Zutaten im Vorrat.'}
			>
				{#snippet action()}
					<Button variant="tonal" icon="kitchen" onclick={() => (tab = 'vorrat')}>Zum Vorrat</Button>
				{/snippet}
			</EmptyState>
		{:else}
			<ul class="flex flex-col gap-2">
				{#each $visibleCoverage as entry (entry.recipe_id)}
					{@const look = coverageLook(entry)}
					<li>
						<a
							href="/rezepte/{entry.recipe_id}"
							class="flex min-h-[5.5rem] items-center gap-3 rounded-xl border border-transparent bg-surface p-2 shadow-1 transition duration-120
								ease-standard active:scale-[0.99] active:bg-surface-2 dark:border-border"
						>
							<div class="size-18 shrink-0 overflow-hidden rounded-lg">
								<RecipeImage title={entry.title} imageUrl={entry.image_url} aspect="fill" />
							</div>
							<div class="flex min-w-0 flex-1 flex-col gap-1">
								<h2 data-clamp class="line-clamp-2 type-title-s text-text">{entry.title}</h2>
								<p class="flex items-center gap-1 type-label-m {look.tone}">
									<Icon name={look.icon} size={16} filled class="shrink-0" />{look.label}
								</p>
								{#if entry.level === 'yellow' && entry.missing.length > 0}
									<p class="type-caption text-text-2">
										<span class="sr-only">Es fehlen: </span>{entry.missing.map((m) => m.name).join(' · ')}
									</p>
								{/if}
								{#if entry.priority_ingredient}
									<p class="flex items-center gap-1 type-caption text-text-2">
										<Icon name="schedule" size={16} class="shrink-0" />verbraucht {entry.priority_ingredient}
									</p>
								{/if}
							</div>
						</a>
					</li>
				{/each}
			</ul>
		{/if}
	</div>
</Tabs>

{#if !loading && !loadError && tab === 'vorrat' && $pantryItems.length > 0}
	<PageActions>
		<Button icon="add" full write offline onclick={openAdd}>Zutat hinzufügen</Button>
	</PageActions>
{/if}

<IngredientPickerScreen
	bind:open={pickerOpen}
	{ingredients}
	onselect={choose}
	oncreate={(typed) => {
		modalName = typed;
		modalInitial = null;
		modalFlags = [];
		modalOpen = true;
	}}
	onproduct={(product) => void addProduct(product)}
/>

<IngredientModal
	open={modalOpen}
	initialName={modalName}
	initial={modalInitial}
	initialFlags={modalFlags}
	{ingredients}
	onexisting={(ingredient) => {
		modalOpen = false;
		choose(ingredient);
	}}
	onsaved={created}
	onclose={() => (modalOpen = false)}
/>

<!-- Amount and MHD (SPEC.md section 9.7), the Sheet primitive (V2). -->
<Sheet
	bind:this={sheet}
	bind:open={formOpen}
	title={editing ? 'Vorrat bearbeiten' : 'Zutat hinzufügen'}
	dismissable={false}
	{dirty}
>
	<form id="pantry-form" onsubmit={submit} class="flex flex-col gap-4">
		{#if picked}
			<div class="flex min-h-14 items-center gap-3 rounded-xl bg-surface-2 py-1 pr-1 pl-4">
				<span class="min-w-0 flex-1 type-title-s text-text">{picked.name}</span>
				{#if !editing}
					<Button variant="text" class="shrink-0" onclick={() => (pickerOpen = true)}>Ändern</Button>
				{/if}
			</div>
		{/if}
		<NumberField label="Menge (optional)" unit="g" inputmode="numeric" min={1} bind:value={formQuantity} />
		<Field label="MHD (optional)" type="date" bind:value={formExpiry} />
		{#if formError}
			<p class="flex items-start gap-2 type-body-m text-danger" role="alert">
				<Icon name="error" size={20} class="shrink-0" />{formError}
			</p>
		{/if}
	</form>
	{#snippet actions()}
		<Button variant="text" onclick={() => sheet?.requestClose()}>Abbrechen</Button>
		<Button type="submit" write offline form="pantry-form" disabled={!picked} loading={saving}>Speichern</Button>
	{/snippet}
</Sheet>
