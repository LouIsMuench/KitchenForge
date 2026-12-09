<script lang="ts">
	import { page } from '$app/state';
	import Icon from '$lib/components/ui/Icon.svelte';
	import { navSection, type Section } from '$lib/back';
	import type { IconName } from '$lib/icons';

	// SPEC.md section 9.0, phase 11b: five slots with the "new recipe" FAB in
	// the centre. `variant="bar"` is the phone bar (inside the BottomStack, main
	// pages only); `variant="sidebar"` the rail from md up, on every route. The
	// active entry follows the route prefix (G2, lib/back.ts) and shows a
	// filled icon. The phone label for settings is "Mehr" (G13, decision 9);
	// `tight` replaces the label only where its column is too narrow (360 px at 130 %).
	type NavItem = { href: Section; label: string; short?: string; tight?: string; icon: IconName };

	let { variant }: { variant: 'bar' | 'sidebar' } = $props();

	const leading: NavItem[] = [
		{ href: '/', label: 'Rezepte', icon: 'menu_book' },
		{ href: '/vorrat', label: 'Vorrat', icon: 'grocery' }
	];
	const trailing: NavItem[] = [
		// TODO(ANNahme): "Prep" as the narrow form of "Mealprep" (360 px at 130 %).
		{ href: '/mealprep', label: 'Mealprep', tight: 'Prep', icon: 'takeout_dining' },
		{ href: '/einstellungen', label: 'Einstellungen', short: 'Mehr', icon: 'more_horiz' }
	];

	const active = $derived(navSection(page.url.pathname));
</script>

{#snippet slot(item: NavItem)}
	{@const current = active === item.href}
	<a
		href={item.href}
		aria-current={current ? 'page' : undefined}
		title={item.short ? item.label : undefined}
		class="group @container flex min-h-16 flex-col items-center justify-center gap-1 type-caption font-semibold text-text-2 aria-[current=page]:text-text"
	>
		<span
			class="grid h-8 w-14 max-w-full place-items-center rounded-full transition duration-200 ease-standard group-active:scale-95 group-aria-[current=page]:bg-primary-soft group-aria-[current=page]:text-on-primary-soft"
		>
			<Icon name={item.icon} size={24} filled={current} />
		</span>
		{#if item.tight}
			<!-- "Mealprep" needs ~4.6em of caption text = 3.45rem; rem follows the text size. -->
			<span class="@max-[3.5rem]:hidden">{item.label}</span>
			<span class="hidden @max-[3.5rem]:inline">{item.tight}</span>
		{:else}
			<span>{item.short ?? item.label}</span>
		{/if}
	</a>
{/snippet}

{#if variant === 'sidebar'}
	<aside class="fixed top-0 left-0 z-sticky hidden h-dvh w-56 flex-col border-r border-border bg-surface p-4 md:flex">
		<span class="mb-6 px-2 type-title-s text-text">KitchenForge</span>
		<nav class="flex flex-col gap-1" aria-label="Hauptnavigation">
			<a
				href="/rezepte/neu"
				class="mb-3 flex min-h-12 items-center gap-3 rounded-full bg-primary px-4 type-label-l text-on-primary shadow-1 active:scale-[0.98]"
			>
				<Icon name="add" size={22} />
				Neues Rezept
			</a>
			{#each [...leading, ...trailing] as item (item.href)}
				{@const current = active === item.href}
				<a
					href={item.href}
					aria-current={current ? 'page' : undefined}
					class="flex min-h-12 items-center gap-3 rounded-full px-4 type-label-l text-text-2 hover:bg-surface-2 aria-[current=page]:bg-primary-soft aria-[current=page]:text-on-primary-soft"
				>
					<Icon name={item.icon === 'more_horiz' ? 'settings' : item.icon} size={22} filled={current} />
					{item.label}
				</a>
			{/each}
		</nav>
	</aside>
{:else}
	<nav
		class="pointer-events-auto grid grid-cols-5 items-center border-t border-border bg-surface pb-[env(safe-area-inset-bottom)] md:hidden"
		aria-label="Hauptnavigation"
	>
		{#each leading as item (item.href)}{@render slot(item)}{/each}
		<div class="grid place-items-center">
			<a
				href="/rezepte/neu"
				aria-label="Neues Rezept"
				class="grid size-14 place-items-center rounded-full bg-primary text-on-primary shadow-2 transition duration-120 ease-standard active:scale-95"
			>
				<Icon name="add" size={28} />
			</a>
		</div>
		{#each trailing as item (item.href)}{@render slot(item)}{/each}
	</nav>
{/if}
