<script lang="ts">
	/**
	 * Global timer bar (SPEC.md sections 6.3 and 9.5, phase 11b T1).
	 *
	 * A full-width bar at the top of the BottomStack while any timer is
	 * active: the next due timer, its remaining time and how many more run.
	 * Tapping it opens a sheet with every timer's controls. An expired timer
	 * turns the bar red with "Stopp" right in it (the single tap of §9.5); the
	 * ring pulses only without reduced motion. Renders from the store's own
	 * tick (`now`), no second interval.
	 */

	import Icon from '$lib/components/ui/Icon.svelte';
	import Button from '$lib/components/ui/Button.svelte';
	import IconButton from '$lib/components/ui/IconButton.svelte';
	import Sheet from '$lib/components/ui/Sheet.svelte';
	import {
		activeTimers,
		acknowledgeTimer,
		dismissTimer,
		extendTimer,
		now,
		pauseTimer,
		resumeTimer
	} from '$lib/stores/timer';
	import { formatClock, remainingMs, sortTimers } from '$lib/timer';

	/** Last in the BottomStack (no action bar, no nav): clear the gesture area. */
	let { last = false }: { last?: boolean } = $props();
	let sheetOpen = $state(false);

	const ordered = $derived(sortTimers($activeTimers));
	const expired = $derived(ordered.filter((timer) => timer.status === 'expired'));
	const next = $derived(expired[0] ?? ordered[0] ?? null);
	const more = $derived(ordered.length - 1);

	// The sheet has nothing left to show once the last timer is gone.
	$effect(() => {
		if (ordered.length === 0) sheetOpen = false;
	});
</script>

{#if next}
	<div
		class="pointer-events-auto px-3 {last ? 'pb-[calc(0.5rem+env(safe-area-inset-bottom))]' : 'pb-2'}"
		role="region"
		aria-label="Timer"
	>
		{#if expired.length > 0}
			<div class="kf-alarm flex min-h-14 items-center gap-2 rounded-full bg-danger py-1 pr-1 pl-4 text-on-danger shadow-2">
				<Icon name="notifications_active" size={22} />
				<button
					type="button"
					class="flex min-h-12 min-w-0 flex-1 flex-col items-start justify-center text-left"
					aria-haspopup="dialog"
					onclick={() => (sheetOpen = true)}
				>
					<span class="w-full truncate type-label-l">{next.label} ist fertig</span>
					{#if ordered.length > 1}<span class="type-caption">Alle {ordered.length} Timer anzeigen</span>{/if}
				</button>
				<button
					type="button"
					class="inline-flex min-h-12 shrink-0 items-center gap-1.5 rounded-full bg-on-danger px-5 type-label-l text-danger"
					onclick={() => acknowledgeTimer(next.id)}
				>
					<Icon name="alarm" size={20} />
					Stopp
				</button>
			</div>
		{:else}
			<button
				type="button"
				class="flex min-h-14 w-full items-center gap-3 rounded-full border border-transparent bg-surface px-4 text-left text-text
					shadow-2 transition duration-120 ease-standard active:scale-[0.99] dark:border-border"
				aria-haspopup="dialog"
				onclick={() => (sheetOpen = true)}
			>
				<Icon name="timer" size={22} class="text-primary" />
				<span class="min-w-0 flex-1 truncate type-label-l">{next.label}</span>
				<span class="font-num type-title-m whitespace-nowrap">
					{formatClock(remainingMs(next, $now))}
				</span>
				{#if next.status === 'paused'}<Icon name="pause" size={18} class="text-text-2" />{/if}
				{#if more > 0}
					<span class="rounded-full bg-surface-2 px-2 py-0.5 type-label-m text-text-2 whitespace-nowrap">+{more}</span>
				{/if}
				<Icon name="expand_less" size={22} class="text-text-2" />
			</button>
		{/if}
	</div>
{/if}

<Sheet bind:open={sheetOpen} title="Timer">
	<ul class="flex flex-col divide-y divide-border">
		{#each ordered as timer (timer.id)}
			{@const isExpired = timer.status === 'expired'}
			{@const paused = timer.status === 'paused'}
			<li class="flex flex-col gap-2 py-3">
				<div class="flex items-baseline gap-3">
					<p class="min-w-0 flex-1 truncate type-title-s" title={timer.label}>{timer.label}</p>
					<p class="font-num type-title-m whitespace-nowrap {isExpired ? 'text-danger' : 'text-text'}">
						{isExpired ? 'Fertig' : formatClock(remainingMs(timer, $now))}
					</p>
				</div>
				{#if paused}<p class="type-caption text-text-2">pausiert</p>{/if}
				<div class="flex flex-wrap items-center gap-2">
					{#if isExpired}
						<Button variant="danger" icon="alarm" onclick={() => acknowledgeTimer(timer.id)}>Stopp</Button>
					{:else if paused}
						<Button variant="tonal" icon="play_arrow" onclick={() => resumeTimer(timer.id)}>Fortsetzen</Button>
					{:else}
						<Button variant="tonal" icon="pause" onclick={() => pauseTimer(timer.id)}>Pause</Button>
					{/if}
					<Button variant="outlined" icon="more_time" onclick={() => extendTimer(timer.id)}>1 Min</Button>
					<IconButton icon="delete" label="{timer.label} entfernen" class="ml-auto" onclick={() => dismissTimer(timer.id)} />
				</div>
			</li>
		{/each}
	</ul>
</Sheet>
