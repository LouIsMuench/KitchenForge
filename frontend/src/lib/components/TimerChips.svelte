<script lang="ts">
	/**
	 * Tappable duration chips for a recipe step (SPEC.md section 9.2).
	 *
	 * Every time expression the specification's regex recognises in the step text
	 * becomes a chip; tapping it starts a timer in the global dock (SPEC.md 6.3)
	 * carrying the label "Schritt n – {Rezepttitel}". When the step has no
	 * recognised text but an explicit duration was saved, that duration gets a
	 * chip too, so nothing from the editor form is lost.
	 */

	import { get } from 'svelte/store';
	import { Timer } from 'lucide-svelte';
	import { pushToast } from '$lib/stores/ui';
	import { startTimer, timers } from '$lib/stores/timer';
	import { formatDuration, findDurations } from '$lib/time';
	import { isValidDuration } from '$lib/timer';

	interface Props {
		/** The step text the durations are recognised in. */
		text: string;
		/** Dock label, built with `stepTimerLabel(n, recipeTitle)`. */
		label: string;
		/** Optional explicit duration saved in the editor. */
		fallbackSeconds?: number | null;
		/** SPEC.md section 9.4: cook mode wants 56 px chips. */
		large?: boolean;
	}

	let { text, label, fallbackSeconds = null, large = false }: Props = $props();

	interface Chip {
		key: string;
		seconds: number;
	}

	const chips = $derived.by((): Chip[] => {
		const detected = findDurations(text).map((duration, index) => ({
			key: `detected-${duration.index}-${index}`,
			seconds: duration.seconds
		}));
		if (detected.length > 0) return detected;
		if (fallbackSeconds !== null && isValidDuration(fallbackSeconds)) {
			return [{ key: 'explicit', seconds: fallbackSeconds }];
		}
		return [];
	});

	function start(chip: Chip) {
		// Starting the same step timer twice is almost always a double tap, not
		// an intentional second countdown.
		const running = get(timers).some(
			(timer) =>
				timer.status !== 'done' &&
				timer.label === label &&
				timer.duration_seconds === chip.seconds
		);
		if (running) {
			pushToast('Dieser Timer läuft bereits.', 'info');
			return;
		}
		startTimer(label, chip.seconds);
		pushToast(`Timer gestartet: ${label} (${formatDuration(chip.seconds)})`, 'success');
	}
</script>

{#if chips.length > 0}
	<ul class="mt-2 {large ? '' : 'ml-10'} flex flex-wrap gap-1.5">
		{#each chips as chip (chip.key)}
			<li>
				<!-- SPEC.md section 9.2: recognised times are timer chips. -->
				<button
					type="button"
					class="inline-flex items-center gap-1.5 rounded-full bg-amber-500/15 px-3 text-xs font-semibold text-amber-800 hover:bg-amber-500/25 dark:text-amber-300 {large
						? 'min-h-[56px] px-4 text-sm'
						: 'py-2'}"
					title="Timer für {label} starten"
					onclick={() => start(chip)}
				>
					<Timer size={large ? 18 : 14} aria-hidden="true" />
					{formatDuration(chip.seconds)}
				</button>
			</li>
		{/each}
	</ul>
{/if}
