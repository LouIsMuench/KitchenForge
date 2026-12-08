<script lang="ts">
	import type { Macros } from '$lib/types';

	// SPEC.md section 9.3: sticky macro bar right under the header showing
	// kcal total | kcal per portion | P/C/F.
	interface Props {
		macros: Macros;
		servings: number;
	}

	let { macros }: Props = $props();

	function fmt(value: number): string {
		return value.toLocaleString('de-DE', { minimumFractionDigits: 1, maximumFractionDigits: 1 });
	}
</script>

<div
	class="sticky top-[calc(env(safe-area-inset-top)+4rem)] z-sticky -mx-4 mb-4 border-b border-zinc-200 bg-white/95 px-4 py-2.5 backdrop-blur dark:border-zinc-800 dark:bg-zinc-950/95"
	aria-live="polite"
>
	<div class="flex items-center justify-between gap-3">
		<div>
			<p class="text-xs text-zinc-500 dark:text-zinc-400">kcal gesamt</p>
			<p class="text-lg font-bold whitespace-nowrap text-amber-700 dark:text-amber-400">{macros.total.kcal}</p>
		</div>
		<div>
			<p class="text-xs text-zinc-500 dark:text-zinc-400">kcal / Portion</p>
			<p class="text-lg font-bold whitespace-nowrap">{macros.per_serving.kcal}</p>
		</div>
		<ul class="flex flex-wrap gap-1.5">
			<li class="rounded-full bg-sky-500/15 px-2 py-1 whitespace-nowrap text-xs font-medium text-sky-700 dark:text-sky-300">
				P {fmt(macros.total.protein)} g
			</li>
			<li class="rounded-full bg-amber-500/15 px-2 py-1 whitespace-nowrap text-xs font-medium text-amber-700 dark:text-amber-300">
				K {fmt(macros.total.carbs)} g
			</li>
			<li class="rounded-full bg-rose-400/15 px-2 py-1 whitespace-nowrap text-xs font-medium text-rose-700 dark:text-rose-300">
				F {fmt(macros.total.fat)} g
			</li>
		</ul>
	</div>
</div>
