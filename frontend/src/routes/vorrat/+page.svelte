<script lang="ts">
/**
 * SPEC.md section 9.7: the Vorrat screen, two tabs.
 *
 * "Vorrat" — what is in stock: ingredient, optional amount, optional MHD with
 * the inventory's colour code, edit/delete, "+ Hinzufügen" with autocomplete,
 * and the note that staples always count as present.
 *
 * "Was kann ich kochen?" — the recipes ranked by pantry coverage (SPEC.md
 * section 6.6): 🟢 "Sofort kochbar", 🟡 "Es fehlen: …", ⚪ "Inspiration (x %)";
 * below 60 % the entry is hidden altogether. A "verbraucht {Zutat}" badge marks
 * the recipes that would use up the stock expiring soonest.
 */

import { onMount } from 'svelte';
import { ChefHat, Info, PackagePlus, Pencil, Plus, Trash2, X } from 'lucide-svelte';
import ConfirmDialog from '$lib/components/ConfirmDialog.svelte';
import IngredientPicker from '$lib/components/IngredientPicker.svelte';
import { ApiError, listIngredients } from '$lib/api';
import { apiUrl } from '$lib/server';
import { expiryClass, expiryLevel, formatCountdown, parseIsoDate } from '$lib/mhd';
import {
	coverage,
	loadPantry,
	pantryItems,
	pantryLoading,
	removeItem,
	saveItem,
	visibleCoverage
} from '$lib/stores/pantry';
import { pushToast } from '$lib/stores/ui';
import type { Ingredient, PantryItem, RecipeCoverage } from '$lib/types';

let tab = $state('vorrat');
let ingredients = $state<Ingredient[]>([]);
let failed = $state(false);

// --- "Add" / "edit" form (SPEC.md section 9.7) ------------------------------
let formOpen = $state(false);
/** The entry being edited, or null while adding a new one. */
let editing = $state<PantryItem | null>(null);
let picked = $state<Ingredient | null>(null);
let formQuantity = $state('');
let formExpiry = $state('');
let saving = $state(false);
let formError = $state<string | null>(null);

let deleteTarget = $state<PantryItem | null>(null);
let deleting = $state(false);

onMount(async () => {
	try {
		ingredients = await listIngredients();
	} catch (caught) {
		pushToast(caught instanceof ApiError ? caught.message : 'Laden fehlgeschlagen.', 'error');
	}
	try {
		await loadPantry();
		failed = false;
	} catch {
		failed = true;
	}
});

function openAdd() {
	editing = null;
	picked = null;
	formQuantity = '';
	formExpiry = '';
	formError = null;
	formOpen = true;
}

function openEdit(item: PantryItem) {
	editing = item;
	picked = item.ingredient;
	formQuantity = item.quantity_g === null ? '' : String(item.quantity_g);
	formExpiry = item.expires_at ?? '';
	formError = null;
	formOpen = true;
}

async function submit(event: SubmitEvent) {
	event.preventDefault();
	if (!picked || saving) return;
	// A number input binds a number (or null), not a string.
	const rawQuantity = String(formQuantity ?? '').trim();
	const quantity = rawQuantity === '' ? null : Number(rawQuantity.replace(',', '.'));
	if (quantity !== null && (!Number.isFinite(quantity) || quantity <= 0)) {
		formError = 'Die Menge muss eine positive Zahl in Gramm sein.';
		return;
	}
	saving = true;
	formError = null;
	try {
		await saveItem({
			ingredient_id: picked.id,
			quantity_g: quantity,
			expires_at: formExpiry.trim() === '' ? null : formExpiry.trim()
		});
		pushToast(editing ? `Vorrat aktualisiert.` : `„${picked.name}“ hinzugefügt.`, 'success');
		formOpen = false;
		editing = null;
	} catch (caught) {
		formError = caught instanceof ApiError ? caught.message : 'Speichern fehlgeschlagen.';
	} finally {
		saving = false;
	}
}

async function confirmDelete() {
	if (!deleteTarget) return;
	deleting = true;
	try {
		await removeItem(deleteTarget.id);
		pushToast(`„${deleteTarget.ingredient.name}“ aus dem Vorrat entfernt.`, 'success');
		deleteTarget = null;
	} catch (caught) {
		pushToast(caught instanceof ApiError ? caught.message : 'Löschen fehlgeschlagen.', 'error');
	} finally {
		deleting = false;
	}
}

function levelLabel(entry: RecipeCoverage): string {
	if (entry.level === 'green') return '🟢 Sofort kochbar';
	if (entry.level === 'yellow') return '🟡 Es fehlen:';
	return `⚪ Inspiration (${Math.round(entry.coverage_percent)} %)`;
}

function levelClass(entry: RecipeCoverage): string {
	if (entry.level === 'green')
		return 'bg-green-500/15 text-green-700 dark:text-green-300';
	if (entry.level === 'yellow')
		return 'bg-amber-500/15 text-amber-700 dark:text-amber-300';
	return 'bg-zinc-100 text-zinc-600 dark:bg-zinc-800 dark:text-zinc-300';
}
</script>

<svelte:head>
	<title>Vorrat · KitchenForge</title>
</svelte:head>

<h1 class="mb-4 text-2xl font-semibold tracking-tight">Vorrat</h1>

<!-- SPEC.md section 9.7: the two tabs. -->
<div class="mb-4 grid grid-cols-2 gap-2" role="tablist" aria-label="Vorrat">
	<button
		type="button"
		role="tab"
		aria-selected={tab === 'vorrat'}
		class="min-h-[44px] rounded-lg border px-3 py-2.5 text-sm font-medium {tab === 'vorrat'
			? 'border-amber-600 bg-amber-50 text-amber-800 dark:bg-amber-950/40 dark:text-amber-300'
			: 'border-zinc-300 hover:bg-zinc-100 dark:border-zinc-700 dark:hover:bg-zinc-800'}"
		onclick={() => (tab = 'vorrat')}
	>
		Vorrat
		{#if $pantryItems.length > 0}
			<span class="ml-1 text-xs text-zinc-500 dark:text-zinc-400">({$pantryItems.length})</span>
		{/if}
	</button>
	<button
		type="button"
		role="tab"
		aria-selected={tab === 'kochen'}
		class="min-h-[44px] rounded-lg border px-3 py-2.5 text-sm font-medium {tab === 'kochen'
			? 'border-amber-600 bg-amber-50 text-amber-800 dark:bg-amber-950/40 dark:text-amber-300'
			: 'border-zinc-300 hover:bg-zinc-100 dark:border-zinc-700 dark:hover:bg-zinc-800'}"
		onclick={() => (tab = 'kochen')}
	>
		Was kann ich kochen?
		{#if $visibleCoverage.length > 0}
			<span class="ml-1 text-xs text-zinc-500 dark:text-zinc-400">({$visibleCoverage.length})</span>
		{/if}
	</button>
</div>

{#if failed}
	<div class="rounded-xl border border-dashed border-zinc-300 px-6 py-12 text-center dark:border-zinc-700">
		<p class="mb-4 font-medium">Vorrat konnte nicht geladen werden.</p>
		<button
			type="button"
			class="rounded-lg bg-amber-600 px-4 py-2.5 font-medium text-white"
			onclick={() => loadPantry().catch(() => (failed = true))}
		>
			Erneut versuchen
		</button>
	</div>
{:else if tab === 'vorrat'}
	<div class="mb-4 flex items-start gap-2 rounded-xl bg-sky-500/10 px-3 py-2.5 text-sm text-sky-800 dark:text-sky-300">
		<Info size={16} class="mt-0.5 shrink-0" aria-hidden="true" />
		<p>Grundzutaten (Salz, Öl, …) gelten immer als vorhanden.</p>
	</div>

	<button
		type="button"
		class="mb-4 flex min-h-[44px] w-full items-center justify-center gap-2 rounded-lg bg-amber-600 px-3 py-2.5 font-medium text-white"
		onclick={openAdd}
	>
		<Plus size={18} aria-hidden="true" />
		Hinzufügen
	</button>

	{#if $pantryLoading && $pantryItems.length === 0}
		<ul class="space-y-2">
			{#each { length: 5 } as _, index (index)}
				<li class="h-16 animate-pulse rounded-xl bg-zinc-200 dark:bg-zinc-800"></li>
			{/each}
		</ul>
	{:else if $pantryItems.length === 0}
		<div class="flex flex-col items-center gap-3 rounded-xl border border-dashed border-zinc-300 px-6 py-12 text-center dark:border-zinc-700">
			<PackagePlus class="text-zinc-400" size={32} aria-hidden="true" />
			<p class="font-medium">Der Vorrat ist leer.</p>
			<button
				type="button"
				class="rounded-lg bg-amber-600 px-4 py-2.5 font-medium text-white"
				onclick={openAdd}
			>
				Zutat hinzufügen
			</button>
		</div>
	{:else}
		<ul class="space-y-2">
			{#each $pantryItems as item (item.id)}
				<li class="rounded-xl border border-zinc-200 bg-white p-3 dark:border-zinc-800 dark:bg-zinc-900">
					<div class="flex items-start justify-between gap-3">
						<div class="min-w-0 flex-1">
							<p class="font-medium">{item.ingredient.name}</p>
							<p class="mt-0.5 text-xs text-zinc-500 dark:text-zinc-400">
								{#if item.quantity_g !== null}
									{item.quantity_g.toLocaleString('de-DE', { maximumFractionDigits: 0 })} g
								{:else}
									Menge nicht angegeben
								{/if}
							</p>
							{#if item.expires_at}
								<span class="mt-1 inline-block rounded-full px-2 py-0.5 text-[11px] font-medium {expiryClass(
									// SPEC.md section 9.7: the MHD uses the inventory's colours.
									expiryLevel(parseIsoDate(item.expires_at))
								)}">
									MHD {formatCountdown(parseIsoDate(item.expires_at))}
								</span>
							{/if}
						</div>
						<div class="flex shrink-0 gap-1">
							<button
								type="button"
								class="flex size-11 items-center justify-center rounded-lg hover:bg-zinc-100 dark:hover:bg-zinc-800"
								aria-label="{item.ingredient.name} bearbeiten"
								onclick={() => openEdit(item)}
							>
								<Pencil size={16} aria-hidden="true" />
							</button>
							<button
								type="button"
								class="flex size-11 items-center justify-center rounded-lg text-red-600 hover:bg-red-50 dark:hover:bg-red-950/40"
								aria-label="{item.ingredient.name} entfernen"
								onclick={() => (deleteTarget = item)}
							>
								<Trash2 size={16} aria-hidden="true" />
							</button>
						</div>
					</div>
				</li>
			{/each}
		</ul>
	{/if}
{:else}
	<!-- "Was kann ich kochen?" (SPEC.md section 9.7) -->
	{#if $pantryItems.length === 0}
		<div class="mb-4 flex items-start gap-2 rounded-xl bg-sky-500/10 px-3 py-2.5 text-sm text-sky-800 dark:text-sky-300">
			<Info size={16} class="mt-0.5 shrink-0" aria-hidden="true" />
			<p>Noch nichts im Vorrat. Fülle erst den Tab „Vorrat“, dann erscheinen hier passende Rezepte.</p>
		</div>
	{/if}

	{#if $visibleCoverage.length === 0}
		<div class="flex flex-col items-center gap-3 rounded-xl border border-dashed border-zinc-300 px-6 py-12 text-center dark:border-zinc-700">
			<ChefHat class="text-zinc-400" size={32} aria-hidden="true" />
			<p class="font-medium">Kein Rezept erreicht 60 %.</p>
			<p class="text-sm text-zinc-500 dark:text-zinc-400">
				Unter 60 % Deckung werden Rezepte ausgeblendet. Weitere Zutaten in den Vorrat legen.
			</p>
		</div>
	{:else}
		<ul class="space-y-2">
			{#each $visibleCoverage as entry (entry.recipe_id)}
				<li>
					<a
						href="/rezepte/{entry.recipe_id}"
						class="flex touch-target gap-3 rounded-xl border border-zinc-200 bg-white p-3 hover:bg-zinc-50 dark:border-zinc-800 dark:bg-zinc-900 dark:hover:bg-zinc-800/60"
					>
						{#if entry.image_url}
							<img
								src={apiUrl(entry.image_url)}
								alt=""
								class="h-16 w-16 shrink-0 rounded-lg object-cover"
								loading="lazy"
							/>
						{:else}
							<span class="flex h-16 w-16 shrink-0 items-center justify-center rounded-lg bg-zinc-100 text-zinc-400 dark:bg-zinc-800">
								<ChefHat size={24} aria-hidden="true" />
							</span>
						{/if}
						<div class="min-w-0 flex-1">
							<p class="font-medium">{entry.title}</p>
							<span class="mt-1 inline-block rounded-full px-2 py-0.5 text-[11px] font-medium {levelClass(entry)}">
								{levelLabel(entry)}
								{#if entry.level === 'yellow'}
									{entry.missing.map((missing) => missing.name).join(', ')}
								{/if}
							</span>
							<div class="mt-1.5 flex flex-wrap gap-1">
								{#if entry.priority_ingredient}
									<span class="rounded-full bg-rose-400/20 px-2 py-0.5 text-[11px] font-medium text-rose-700 dark:text-rose-300">
										verbraucht {entry.priority_ingredient}
									</span>
								{/if}
							</div>
						</div>
					</a>
				</li>
			{/each}
		</ul>
	{/if}
{/if}

<!-- Add / edit sheet (SPEC.md section 9.7). -->
{#if formOpen}
	<div class="fixed inset-0 z-[70] flex items-end justify-center bg-black/40 p-0 sm:items-center sm:p-4">
		<div class="w-full max-w-lg rounded-t-2xl bg-white p-4 shadow-xl sm:rounded-2xl dark:bg-zinc-900">
			<div class="mb-3 flex items-center justify-between">
				<h2 class="font-semibold">{editing ? 'Vorrat bearbeiten' : 'Zutat hinzufügen'}</h2>
				<button
					type="button"
					class="flex size-11 items-center justify-center rounded-lg hover:bg-zinc-100 dark:hover:bg-zinc-800"
					aria-label="Schließen"
					onclick={() => (formOpen = false)}
				>
					<X size={18} aria-hidden="true" />
				</button>
			</div>

			<form onsubmit={submit} class="space-y-3">
				{#if editing}
					<p class="font-medium">{editing.ingredient.name}</p>
				{:else}
					<IngredientPicker
						{ingredients}
						selected={picked}
						onselect={(ingredient) => (picked = ingredient)}
						oncreate={() => pushToast('Bitte die Zutat zuerst in der Zutatenverwaltung anlegen.', 'info')}
						placeholder="Zutat suchen …"
					/>
				{/if}

				<label class="block">
					<span class="mb-1 block text-sm font-medium">Menge in g (optional)</span>
					<input
						type="number"
						min="1"
						step="1"
						inputmode="numeric"
						bind:value={formQuantity}
						class="min-h-[44px] w-full rounded-xl border border-zinc-300 bg-white px-3 py-2.5 dark:border-zinc-700 dark:bg-zinc-900"
					/>
				</label>

				<label class="block">
					<span class="mb-1 block text-sm font-medium">MHD (optional)</span>
					<input
						type="date"
						bind:value={formExpiry}
						class="min-h-[44px] w-full rounded-xl border border-zinc-300 bg-white px-3 py-2.5 dark:border-zinc-700 dark:bg-zinc-900"
					/>
				</label>

				{#if formError}
					<p class="text-sm text-red-600 dark:text-red-400">{formError}</p>
				{/if}

				<div class="flex gap-2 pt-1">
					<button
						type="button"
						class="flex min-h-[44px] flex-1 items-center justify-center rounded-lg border border-zinc-300 px-4 py-2.5 font-medium dark:border-zinc-700"
						onclick={() => (formOpen = false)}
					>
						Abbrechen
					</button>
					<button
						type="submit"
						disabled={saving || !picked}
						class="flex min-h-[44px] flex-1 items-center justify-center rounded-lg bg-amber-600 px-4 py-2.5 font-medium text-white disabled:opacity-60"
					>
						Speichern
					</button>
				</div>
			</form>
		</div>
	</div>
{/if}

<ConfirmDialog
	open={deleteTarget !== null}
	title="Aus dem Vorrat entfernen?"
	message={deleteTarget
		? `„${deleteTarget.ingredient.name}“ wird aus dem Vorrat entfernt. Rezepte und Zutaten bleiben unverändert.`
		: ''}
	confirmLabel="Entfernen"
	busy={deleting}
	onconfirm={confirmDelete}
	oncancel={() => (deleteTarget = null)}
/>
