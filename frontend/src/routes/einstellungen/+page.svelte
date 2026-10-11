<script lang="ts">
	/**
	 * SPEC.md section 9.9 settings screen.
	 *
	 * Implemented here: dark mode preference, link to the ingredient management
	 * and the info block (app version, database path, API ping).
	 *
	 * TODO(ANNahme): SPEC.md section 9.9 also lists the tare profile CRUD and the
	 * backup export/import. Tare profiles belong to phase 4 (section 12, mealprep)
	 * and the JSON backup endpoints to phase 5, so those sections state where the
	 * feature lives instead of shipping non-functional controls.
	 */

	import { onMount } from 'svelte';
	import { Check, Database, Download, Info, Monitor, Moon, Sun, Upload, UtensilsCrossed } from 'lucide-svelte';
	import { fetchHealth } from '$lib/api';
	import { applyTheme, loadTheme, storeTheme, type ThemePreference } from '$lib/stores/ui';

	let theme = $state<ThemePreference>('system');
	let health = $state<{ version: string; database: string; status: string } | null>(null);
	let pingFailed = $state(false);

	onMount(async () => {
		theme = loadTheme();
		try {
			const status = await fetchHealth();
			health = status;
		} catch {
			pingFailed = true;
		}
	});

	function setTheme(preference: ThemePreference) {
		theme = preference;
		storeTheme(preference);
		applyTheme(preference);
	}

	const THEME_OPTIONS: { value: ThemePreference; label: string; icon: typeof Sun }[] = [
		{ value: 'system', label: 'System', icon: Monitor },
		{ value: 'light', label: 'Hell', icon: Sun },
		{ value: 'dark', label: 'Dunkel', icon: Moon }
	];
</script>

<svelte:head>
	<title>Einstellungen · KitchenForge</title>
</svelte:head>

<h1 class="mb-4 text-2xl font-semibold tracking-tight">Einstellungen</h1>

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

	<!-- TODO(ANNahme): SPEC.md section 9.9 requires Export/Import buttons here;
	     the /api/export and /api/import endpoints are phase 5 (section 12). -->
	<div class="mt-3 grid grid-cols-2 gap-2">
		<button
			type="button"
			disabled
			class="flex min-h-[44px] items-center justify-center gap-2 rounded-lg border border-zinc-300 px-3 py-2.5 font-medium opacity-50 dark:border-zinc-700"
			title="Backup folgt in Phase 5"
		>
			<Download size={16} aria-hidden="true" />
			Export
		</button>
		<button
			type="button"
			disabled
			class="flex min-h-[44px] items-center justify-center gap-2 rounded-lg border border-zinc-300 px-3 py-2.5 font-medium opacity-50 dark:border-zinc-700"
			title="Backup folgt in Phase 5"
		>
			<Upload size={16} aria-hidden="true" />
			Import
		</button>
	</div>
	<p class="mt-2 text-xs text-zinc-500 dark:text-zinc-400">
		Export und Import (JSON) folgen in Phase 5.
	</p>
</section>

<section class="mb-4 rounded-2xl border border-zinc-200 bg-white p-4 dark:border-zinc-800 dark:bg-zinc-900">
	<h2 class="mb-3 font-semibold">Tara-Profile</h2>
	<!-- TODO(ANNahme): SPEC.md section 9.9 lists the tare profile list and CRUD.
	     Container profiles exist in the database (seeded per section 11) but the
	     CRUD endpoints and this UI belong to phase 4 (section 12, mealprep). -->
	<p class="text-sm text-zinc-500 dark:text-zinc-400">
		Die Verwaltung der Kochgeschirr- und Dosenprofile folgt mit dem Mealprep in Phase 4.
	</p>
</section>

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
