<script lang="ts">
	import { CheckCircle2, Info, X, XCircle } from 'lucide-svelte';
	import { dismissToast, toasts, type ToastKind } from '$lib/stores/ui';

	// SPEC.md section 9.0: toasts for success and error feedback.
	const styles: Record<ToastKind, string> = {
		success:
			'border-green-500/40 bg-green-50 text-green-900 dark:bg-green-950/60 dark:text-green-100',
		error: 'border-red-500/40 bg-red-50 text-red-900 dark:bg-red-950/60 dark:text-red-100',
		info: 'border-zinc-300 bg-white text-zinc-900 dark:border-zinc-700 dark:bg-zinc-900 dark:text-zinc-100'
	};

	const icons = {
		success: CheckCircle2,
		error: XCircle,
		info: Info
	} as const;
</script>

<!-- Fixed above the bottom navigation / timer dock (z-60 keeps it on top). -->
<div
	class="pointer-events-none fixed inset-x-0 bottom-24 z-60 flex flex-col items-center gap-2 px-4 md:bottom-6"
	aria-live="polite"
	aria-atomic="true"
>
	{#each $toasts as toast (toast.id)}
		<div
			class="pointer-events-auto flex w-full max-w-md items-start gap-3 rounded-xl border px-4 py-3 shadow-lg {styles[
				toast.kind
			]}"
			role="status"
		>
			<svelte:component this={icons[toast.kind]} size={20} class="mt-0.5 shrink-0" aria-hidden="true" />
			<p class="flex-1 text-sm font-medium">{toast.message}</p>
			<button
				type="button"
				class="flex size-11 shrink-0 items-center justify-center rounded-lg hover:bg-black/5 dark:hover:bg-white/10"
				aria-label="Meldung schließen"
				onclick={() => dismissToast(toast.id)}
			>
				<X size={16} aria-hidden="true" />
			</button>
		</div>
	{/each}
</div>
