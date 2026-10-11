<script lang="ts">
	/**
	 * Global timer dock (SPEC.md sections 6.3 and 9.5).
	 *
	 * Fixed above the bottom navigation, right aligned, z-50, visible only while
	 * at least one timer is active. Minimised it is a pill with the count and the
	 * shortest remaining time; tapping it expands the per-timer controls
	 * (Pause/Fortsetzen, +1 Min, ×). An expired timer pulses red and keeps the
	 * alarm going until it is acknowledged by tapping.
	 */

	import { AlarmClock, Bell, ChevronDown, ChevronUp, Pause, Play, Plus, Timer, X } from 'lucide-svelte';
	import { activeTimers, acknowledgeTimer, dismissTimer, extendTimer, pauseTimer, resumeTimer } from '$lib/stores/timer';
	import { formatClock, remainingMs, sortTimers } from '$lib/timer';

	/** `now` comes from the store's 4 Hz tick, so this stays a pure derivation. */
	let now = $state(Date.now());
	let expanded = $state(false);

	// The store ticks at 250 ms; mirroring it keeps the display in step with the
	// same source of truth instead of adding a second interval.
	$effect(() => {
		const id = setInterval(() => (now = Date.now()), 250);
		return () => clearInterval(id);
	});

	const ordered = $derived(sortTimers($activeTimers));
	const anyExpired = $derived(ordered.some((timer) => timer.status === 'expired'));
	const next = $derived(ordered[0] ?? null);
	const alarmCount = $derived(ordered.filter((timer) => timer.status === 'expired').length);

	const containerClass = $derived(
		anyExpired
			? 'border-red-500 bg-red-50 ring-2 ring-red-500/60 animate-pulse dark:bg-red-950/70'
			: 'border-zinc-200 bg-white dark:border-zinc-700 dark:bg-zinc-900'
	);
</script>

{#if ordered.length > 0}
	<div
		class="fixed right-3 bottom-24 z-50 w-[min(20rem,calc(100vw-1.5rem))] md:bottom-6"
		role="region"
		aria-label="Timer"
	>
		<div class="overflow-hidden rounded-2xl border shadow-lg {containerClass}">
			<!-- Minimised pill: "⏱ n" plus the shortest remaining time (9.5). -->
			<button
				type="button"
				class="flex w-full items-center gap-2 px-3 py-2.5 text-left"
				aria-expanded={expanded}
				onclick={() => (expanded = !expanded)}
			>
				<Timer size={18} class={anyExpired ? 'text-red-600 dark:text-red-400' : 'text-amber-600'} aria-hidden="true" />
				<span class="font-semibold">{ordered.length}</span>
				{#if next}
					<span class="font-mono text-sm {anyExpired ? 'text-red-700 dark:text-red-300' : 'text-zinc-600 dark:text-zinc-300'}">
						{formatClock(remainingMs(next, now))}
					</span>
				{/if}
				{#if anyExpired}
					<span class="ml-auto flex items-center gap-1 text-xs font-semibold text-red-700 dark:text-red-300">
						<Bell size={14} aria-hidden="true" />
						{alarmCount === 1 ? 'Fertig!' : `${alarmCount}× Fertig!`}
					</span>
				{:else}
					<span class="ml-auto text-xs text-zinc-500 dark:text-zinc-400">
						{expanded ? 'Einklappen' : 'Öffnen'}
					</span>
				{/if}
				{#if expanded}
					<ChevronDown size={18} class="shrink-0 text-zinc-500" aria-hidden="true" />
				{:else}
					<ChevronUp size={18} class="shrink-0 text-zinc-500" aria-hidden="true" />
				{/if}
			</button>

			{#if expanded}
				<ul class="divide-y divide-zinc-200 border-t border-zinc-200 dark:divide-zinc-800 dark:border-zinc-800">
					{#each ordered as timer (timer.id)}
						{@const left = remainingMs(timer, now)}
						{@const expired = timer.status === 'expired'}
						{@const paused = timer.status === 'paused'}
						<li class="px-3 py-2.5">
							<p class="truncate text-sm font-medium" title={timer.label}>{timer.label}</p>
							<p
								class="font-mono text-lg {expired
									? 'font-bold text-red-600 dark:text-red-400'
									: 'text-zinc-800 dark:text-zinc-100'}"
								aria-live="off"
							>
								{expired ? 'Fertig' : formatClock(left)}
								{#if paused}
									<span class="ml-2 text-xs font-normal text-zinc-500 dark:text-zinc-400">pausiert</span>
								{/if}
							</p>
							<div class="mt-1.5 flex items-center gap-1">
								{#if expired}
									<!-- Acknowledging is the single tap SPEC.md 9.5 asks for. -->
									<button
										type="button"
										class="flex min-h-[44px] flex-1 items-center justify-center gap-1.5 rounded-lg bg-red-600 px-3 font-semibold text-white"
										onclick={() => acknowledgeTimer(timer.id)}
									>
										<AlarmClock size={16} aria-hidden="true" />
										Stopp
									</button>
								{:else if paused}
									<button
										type="button"
										class="flex min-h-[44px] items-center justify-center gap-1.5 rounded-lg border border-zinc-300 px-3 text-sm font-medium dark:border-zinc-700"
										onclick={() => resumeTimer(timer.id)}
									>
										<Play size={16} aria-hidden="true" />
										Fortsetzen
									</button>
								{:else}
									<button
										type="button"
										class="flex min-h-[44px] items-center justify-center gap-1.5 rounded-lg border border-zinc-300 px-3 text-sm font-medium dark:border-zinc-700"
										onclick={() => pauseTimer(timer.id)}
									>
										<Pause size={16} aria-hidden="true" />
										Pause
									</button>
								{/if}
								<button
									type="button"
									class="flex min-h-[44px] items-center justify-center gap-1.5 rounded-lg border border-zinc-300 px-3 text-sm font-medium dark:border-zinc-700"
									onclick={() => extendTimer(timer.id)}
								>
									<Plus size={16} aria-hidden="true" />
									1 Min
								</button>
								<button
									type="button"
									class="flex size-11 shrink-0 items-center justify-center rounded-lg text-red-600 hover:bg-red-50 dark:hover:bg-red-950/40"
									aria-label="{timer.label} entfernen"
									onclick={() => dismissTimer(timer.id)}
								>
									<X size={18} aria-hidden="true" />
								</button>
							</div>
						</li>
					{/each}
				</ul>
			{/if}
		</div>
	</div>
{/if}
