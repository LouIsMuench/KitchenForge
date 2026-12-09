<script lang="ts">
	/**
	 * Tappable duration chips for a recipe step (SPEC.md section 9.2).
	 *
	 * Every time expression the specification's regex recognises in the step text
	 * becomes a chip; tapping it starts a timer in the global dock (SPEC.md 6.3)
	 * carrying the label "Schritt n". When the step has no
	 * recognised text but an explicit duration was saved, that duration gets a
	 * chip too, so nothing from the editor form is lost.
	 */

	import { get } from 'svelte/store';
	import Icon from '$lib/components/ui/Icon.svelte';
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
		// C3: no success toast — the timer appearing in the dock is the feedback.
		startTimer(label, chip.seconds);
	}
</script>

{#if chips.length > 0}
	<ul class="mt-2 {large ? '' : 'ml-11'} flex flex-wrap gap-2">
		{#each chips as chip (chip.key)}
			<li>
				<!-- SPEC.md section 9.2: recognised times are timer chips. -->
				<button
					type="button"
					class="inline-flex items-center gap-1.5 rounded-full bg-primary-soft px-3 text-on-primary-soft transition duration-120
						ease-standard active:scale-[0.97] {large ? 'min-h-14 px-4 type-label-l' : 'min-h-11 type-label-m'}"
					title="Timer für {label} starten"
					aria-label="Timer {formatDuration(chip.seconds)} für {label} starten"
					onclick={() => start(chip)}
				>
					<Icon name="timer" size={large ? 20 : 18} />
					<span class="font-num">{formatDuration(chip.seconds)}</span>
				</button>
			</li>
		{/each}
	</ul>
{/if}
