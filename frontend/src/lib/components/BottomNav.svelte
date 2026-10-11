<script lang="ts">
	import { page } from '$app/state';
	import { BookOpen, Package, Plus, Settings, Snowflake } from 'lucide-svelte';

	// SPEC.md section 9.0: five fixed slots, the centre one being the raised
	// "new recipe" FAB. Below md it is a bottom bar, from md a sidebar.
	type NavItem = {
		href: string;
		label: string;
		icon: typeof BookOpen;
		/** False while the route belongs to a later phase (SPEC.md section 12). */
		ready?: boolean;
	};

	// TODO(ANNahme): SPEC.md section 12 stages the routes across phases 1-5.
	// Phase 1 ships "/" (recipes) and "/einstellungen"; "/vorrat" is phase 5 and
	// "/mealprep" phase 4. The not-yet-built slots render as visibly inactive
	// instead of linking to routes that would 404, and become live in the phase
	// that implements them.

	const items: NavItem[] = [
		{ href: '/', label: 'Rezepte', icon: BookOpen },
		{ href: '/vorrat', label: 'Vorrat', icon: Package, ready: false }
	];

	const trailing: NavItem[] = [
		{ href: '/mealprep', label: 'Mealprep', icon: Snowflake, ready: false },
		{ href: '/einstellungen', label: 'Einstellungen', icon: Settings }
	];

	const current = $derived(page.url.pathname);
</script>

<!-- Sidebar from md up (SPEC.md section 9.0). -->
<aside
	class="fixed top-0 left-0 z-40 hidden h-dvh w-56 flex-col border-r border-zinc-200 bg-white p-4 md:flex dark:border-zinc-800 dark:bg-zinc-900"
>
	<span class="mb-6 px-2 text-lg font-semibold">KitchenForge</span>
	<nav class="flex flex-col gap-1">
		{#each [...items, ...trailing] as item (item.href)}
			{#if item.ready === false}
				<span
					class="flex min-h-[44px] cursor-not-allowed items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium text-zinc-400 dark:text-zinc-600"
					title="{item.label} folgt in einer späteren Phase"
					aria-disabled="true"
				>
					<item.icon size={20} aria-hidden="true" />
					{item.label}
				</span>
			{:else}
				<a
					href={item.href}
					aria-current={current === item.href ? 'page' : undefined}
					class="flex min-h-[44px] items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium text-zinc-600 hover:bg-zinc-100 aria-[current=page]:bg-amber-50 aria-[current=page]:text-amber-700 dark:text-zinc-300 dark:hover:bg-zinc-800 dark:aria-[current=page]:bg-amber-950/40 dark:aria-[current=page]:text-amber-400"
				>
					<item.icon size={20} aria-hidden="true" />
					{item.label}
				</a>
			{/if}
		{/each}
	</nav>
</aside>

<!-- Bottom bar on mobile (SPEC.md section 9.0). -->
<nav
	class="fixed inset-x-0 bottom-0 z-40 grid grid-cols-5 items-end border-t border-zinc-200 bg-white/95 pb-[env(safe-area-inset-bottom)] backdrop-blur md:hidden dark:border-zinc-800 dark:bg-zinc-900/95"
>
	{#each items as item (item.href)}
		{#if item.ready === false}
			<span
				class="flex min-h-[56px] cursor-not-allowed flex-col items-center justify-center gap-1 text-[11px] font-medium text-zinc-300 dark:text-zinc-700"
				title="{item.label} folgt in einer späteren Phase"
				aria-disabled="true"
			>
				<item.icon size={22} aria-hidden="true" />
				{item.label}
			</span>
		{:else}
			<a
				href={item.href}
				aria-current={current === item.href ? 'page' : undefined}
				class="flex min-h-[56px] flex-col items-center justify-center gap-1 text-[11px] font-medium text-zinc-500 aria-[current=page]:text-amber-600 dark:text-zinc-400"
			>
				<item.icon size={22} aria-hidden="true" />
				{item.label}
			</a>
		{/if}
	{/each}

	<!-- FAB: new recipe, raised above the bar. -->
	<a
		href="/rezepte/neu"
		aria-label="Neues Rezept"
		class="-mt-6 flex flex-col items-center justify-center gap-1 text-[11px] font-medium text-amber-700 dark:text-amber-400"
	>
		<span
			class="flex h-14 w-14 items-center justify-center rounded-full bg-amber-600 text-white shadow-lg shadow-amber-600/30"
		>
			<Plus size={28} aria-hidden="true" />
		</span>
	</a>

	{#each trailing as item (item.href)}
		{#if item.ready === false}
			<span
				class="flex min-h-[56px] cursor-not-allowed flex-col items-center justify-center gap-1 text-[11px] font-medium text-zinc-300 dark:text-zinc-700"
				title="{item.label} folgt in einer späteren Phase"
				aria-disabled="true"
			>
				<item.icon size={22} aria-hidden="true" />
				{item.label}
			</span>
		{:else}
			<a
				href={item.href}
				aria-current={current === item.href ? 'page' : undefined}
				class="flex min-h-[56px] flex-col items-center justify-center gap-1 text-[11px] font-medium text-zinc-500 aria-[current=page]:text-amber-600 dark:text-zinc-400"
			>
				<item.icon size={22} aria-hidden="true" />
				{item.label}
			</a>
		{/if}
	{/each}
</nav>
