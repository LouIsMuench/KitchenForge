<script lang="ts">
	import type { IconName } from '$lib/icons';
	import Icon from './Icon.svelte';
	import IconButton from './IconButton.svelte';
	import { pushOverlay } from '$lib/stores/shell';

	// Phase 11a primitive (fixes D2): the Popover API gives the top layer, Esc
	// and light dismiss; only the position next to the button is set here.
	// `checked` (11d) makes the item a menuitemcheckbox with a trailing tick.
	type Item = { label: string; icon?: IconName; danger?: boolean; checked?: boolean; onclick: () => void };
	type Props = { label?: string; items: Item[]; icon?: IconName; variant?: 'standard' | 'scrim' };
	let { label = 'Weitere Aktionen', items, icon = 'more_vert', variant = 'standard' }: Props = $props();
	const id = $props.id();
	const ITEMS = '[role=menuitem], [role=menuitemcheckbox]';
	let anchor = $state<HTMLElement>();
	let menu: HTMLElement;

	let unregister: (() => void) | null = null;
	$effect(() => () => unregister?.());

	function place(event: ToggleEvent) {
		// Open menus count as overlays for the APK's back button (phase 11b).
		unregister?.();
		unregister = event.newState === 'open' ? pushOverlay(() => menu.hidePopover()) : null;
		if (event.newState !== 'open' || !anchor) return;
		const r = anchor.querySelector('button')!.getBoundingClientRect(); // the span is display: contents
		menu.style.top = `${Math.min(r.bottom + 4, innerHeight - menu.offsetHeight - 8)}px`;
		menu.style.right = `${Math.max(8, innerWidth - r.right)}px`;
		queueMicrotask(() => menu.querySelector<HTMLElement>(ITEMS)?.focus());
	}

	function onkeydown(event: KeyboardEvent) {
		const all = [...menu.querySelectorAll<HTMLElement>(ITEMS)];
		const i = all.indexOf(document.activeElement as HTMLElement);
		const next = { ArrowDown: i + 1, ArrowUp: i - 1, Home: 0, End: all.length - 1 }[event.key];
		if (next === undefined) return;
		event.preventDefault();
		all[(next + all.length) % all.length]?.focus();
	}
</script>

<span bind:this={anchor} class="contents">
	<IconButton {icon} {label} {variant} popovertarget={id} aria-haspopup="menu" />
</span>
<div
	bind:this={menu}
	{id}
	popover="auto"
	role="menu"
	tabindex="-1"
	ontoggle={place}
	{onkeydown}
	class="fixed inset-auto m-0 min-w-48 rounded-xl border border-transparent bg-surface py-2 text-text shadow-2 dark:border-border"
>
	{#each items as item (item.label)}
		<button
			type="button"
			role={item.checked === undefined ? 'menuitem' : 'menuitemcheckbox'}
			aria-checked={item.checked}
			class="flex min-h-12 w-full items-center gap-3 px-4 text-left type-body-l active:bg-surface-2 focus-visible:bg-surface-2
				{item.danger ? 'text-danger' : ''}"
			onclick={() => {
				menu.hidePopover();
				item.onclick();
			}}
		>
			{#if item.icon}<Icon name={item.icon} class={item.danger ? '' : 'text-text-2'} />{/if}
			<span class="min-w-0 flex-1">{item.label}</span>
			{#if item.checked}<Icon name="check" class="text-primary" />{/if}
		</button>
	{/each}
</div>
