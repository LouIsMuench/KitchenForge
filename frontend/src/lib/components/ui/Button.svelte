<script lang="ts">
	import type { Snippet } from 'svelte';
	import type { HTMLButtonAttributes } from 'svelte/elements';
	import type { IconName } from '$lib/icons';
	import Icon from './Icon.svelte';
	import { online } from '$lib/stores/ui';
	import { isNativeApp } from '$lib/server';

	// Phase 11a primitive: 48 px, pill shape, five variants. With `href` it
	// renders a link that looks the same (navigation stays a link).
	type Props = HTMLButtonAttributes & {
		variant?: 'filled' | 'tonal' | 'outlined' | 'text' | 'danger';
		icon?: IconName;
		loading?: boolean;
		href?: string;
		full?: boolean;
		/** A write action: disabled while offline (11b, plan item 8); the
		 * layout's offline banner (#offline-reason) gives the reason.
		 * TODO(ANNahme): 11b sets it on the action bars and sheets it touched;
		 * the other write buttons get it as 11c–11e rebuild each screen. */
		write?: boolean;
		/** With `write`: also works offline in the APK, where the outbox keeps it (stage B). */
		offline?: boolean;
		children: Snippet;
	};
	let {
		variant = 'filled',
		icon,
		loading = false,
		href,
		full = false,
		write = false,
		offline = false,
		disabled = false,
		type = 'button',
		class: className = '',
		children,
		...rest
	}: Props = $props();

	const look = {
		filled: 'bg-primary text-on-primary shadow-1 hover:brightness-110',
		tonal: 'bg-primary-soft text-on-primary-soft hover:brightness-97 dark:hover:brightness-125',
		outlined: 'border border-outline text-primary hover:bg-primary-soft/50',
		text: 'px-3 text-primary hover:bg-primary-soft/50',
		danger: 'bg-danger text-on-danger hover:brightness-110'
	};
	const cls = $derived(
		`inline-flex min-h-12 items-center justify-center gap-2 rounded-full px-6 type-label-l select-none
		transition duration-120 ease-standard active:scale-[0.97] active:brightness-95
		disabled:pointer-events-none disabled:opacity-40 ${look[variant]} ${full ? 'w-full' : ''} ${className}`
	);
</script>

{#snippet inner()}
	{#if loading}
		<span class="size-5 animate-spin rounded-full border-2 border-current border-t-transparent" aria-hidden="true"
		></span>
	{:else if icon}
		<Icon name={icon} size={20} />
	{/if}
	{@render children()}
{/snippet}

{#if href && !disabled}
	<a {href} class={cls} aria-label={rest['aria-label']}>{@render inner()}</a>
{:else}
	{@const blocked = write && !$online && !(offline && isNativeApp())}
	<button
		{type}
		class={cls}
		disabled={disabled || loading || blocked}
		aria-busy={loading || undefined}
		aria-describedby={blocked ? 'offline-reason' : undefined}
		{...rest}
	>
		{@render inner()}
	</button>
{/if}
