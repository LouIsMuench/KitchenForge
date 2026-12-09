<script lang="ts">
	import type { HTMLButtonAttributes } from 'svelte/elements';
	import type { IconName } from '$lib/icons';
	import Icon from './Icon.svelte';
	import { online } from '$lib/stores/ui';
	import { isNativeApp } from '$lib/server';

	// Phase 11a primitive: 48 px round icon button; `label` is mandatory
	// because the icon itself is aria-hidden.
	type Props = HTMLButtonAttributes & {
		icon: IconName;
		label: string;
		variant?: 'standard' | 'tonal' | 'filled' | 'scrim';
		href?: string;
		filled?: boolean;
		/** A write action (11e, like Button): disabled offline, described by the banner. */
		write?: boolean;
		/** With `write`: also works offline in the APK, where the outbox keeps it (stage B). */
		offline?: boolean;
	};
	let {
		icon,
		label,
		variant = 'standard',
		href,
		filled = false,
		write = false,
		offline = false,
		disabled = false,
		type = 'button',
		class: className = '',
		...rest
	}: Props = $props();

	const look = {
		standard: 'text-text-2 hover:bg-surface-2',
		tonal: 'bg-surface-2 text-text',
		filled: 'bg-primary text-on-primary shadow-1',
		// On photos: a dark translucent disc keeps the icon readable.
		scrim: 'bg-black/45 text-white backdrop-blur-sm'
	};
	const cls = $derived(
		`inline-grid size-12 shrink-0 place-items-center rounded-full transition duration-120 ease-standard
		active:scale-[0.94] disabled:pointer-events-none disabled:opacity-40 ${look[variant]} ${className}`
	);
</script>

{#if href}
	<a {href} class={cls} aria-label={label} title={label} onclick={rest.onclick as ((e: MouseEvent) => void) | undefined | null}
		><Icon name={icon} {filled} /></a
	>
{:else}
	{@const blocked = write && !$online && !(offline && isNativeApp())}
	<button
		{type}
		class={cls}
		aria-label={label}
		title={label}
		disabled={disabled || blocked}
		aria-describedby={blocked ? 'offline-reason' : undefined}
		{...rest}><Icon name={icon} {filled} /></button
	>
{/if}
