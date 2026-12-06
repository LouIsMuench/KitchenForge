<script lang="ts">
	/**
	 * SPEC.md section 9.3 (phase 7): "Aus Bild oder Text importieren" card on
	 * `/rezepte/neu` plus its modal. Hands the draft to the editor; saves nothing.
	 * Phase 8: an optional screen recording turns the request into a server job;
	 * its id survives in localStorage, so the modal may be closed meanwhile and
	 * polls the status again when reopened.
	 */

	import { onDestroy, onMount } from 'svelte';
	import { Film, Sparkles, Trash2, Upload, X } from 'lucide-svelte';
	import { ApiError, getAiSettings, getImportJob, importRecipeDraft, startVideoImport } from '$lib/api';
	import type { AiSettings, ImportDraft } from '$lib/types';

	interface Props {
		onresult: (draft: ImportDraft) => void;
	}

	let { onresult }: Props = $props();

	const MAX_IMAGES = 6;
	const MAX_BYTES = 10 * 1024 * 1024;
	const MAX_TEXT = 20_000;
	const MAX_VIDEO_BYTES = 100 * 1024 * 1024;
	const JOB_KEY = 'kitchenforge.importJob';
	const POLL_MS = 3_000;
	const JOB_LABEL = { queued: 'Wartet auf einen freien Platz …', running: 'Video wird ausgewertet …' };

	let settings = $state<AiSettings | null>(null);
	let open = $state(false);
	let picked = $state<{ file: File; url: string }[]>([]);
	let text = $state('');
	let busy = $state(false);
	let error = $state<string | null>(null);
	let video = $state<File | null>(null);
	let jobId = $state<number | null>(null);
	let jobStatus = $state<'queued' | 'running' | null>(null);

	// TODO(ANNahme): SPEC 9.3 disables on `key_set = false`; an empty model
	// would only end in the backend's 409, so it disables the card too.
	const ready = $derived(settings !== null && settings.key_set && settings.model !== '');
	const host = $derived.by(() => {
		try {
			return settings ? new URL(settings.base_url).host : '';
		} catch {
			return settings?.base_url ?? '';
		}
	});
	const transcribeHost = $derived.by(() => {
		if (!settings?.transcribe_key_set || !settings.transcribe_model) return '';
		try {
			return new URL(settings.transcribe_base_url).host;
		} catch {
			return settings.transcribe_base_url;
		}
	});
	const working = $derived(busy || jobId !== null);
	const canSubmit = $derived(!working && (video !== null || picked.length > 0 || text.trim().length > 0));

	// Poll only while the modal is open (SPEC 9.3: status is fetched on reopen).
	$effect(() => {
		if (!open || jobId === null) return;
		const id = jobId;
		poll(id);
		const timer = setInterval(() => poll(id), POLL_MS);
		return () => clearInterval(timer);
	});

	async function poll(id: number) {
		try {
			const job = await getImportJob(id);
			if (jobId !== id) return;
			if (job.status === 'done' && job.draft) {
				forgetJob();
				onresult(job.draft);
				open = false;
			} else if (job.status === 'failed') {
				forgetJob();
				error = job.error ?? 'Import fehlgeschlagen.';
			} else {
				jobStatus = job.status === 'done' ? 'running' : job.status;
			}
		} catch (caught) {
			if (caught instanceof ApiError && caught.status === 404) {
				forgetJob();
				error = 'Import nicht mehr vorhanden, bitte erneut starten.';
			}
			// Otherwise (offline, timeout) the next tick tries again.
		}
	}

	function forgetJob() {
		jobId = null;
		jobStatus = null;
		localStorage.removeItem(JOB_KEY);
	}

	onMount(async () => {
		const stored = Number(localStorage.getItem(JOB_KEY));
		if (Number.isInteger(stored) && stored > 0) jobId = stored;
		try {
			settings = await getAiSettings();
		} catch {
			settings = null; // card stays disabled
		}
	});

	onDestroy(() => picked.forEach((item) => URL.revokeObjectURL(item.url)));

	function pick(event: Event) {
		const input = event.currentTarget as HTMLInputElement;
		const files = Array.from(input.files ?? []);
		input.value = '';
		error = null;
		for (const file of files) {
			if (picked.length >= MAX_IMAGES) {
				error = `Höchstens ${MAX_IMAGES} Bilder.`;
				break;
			}
			if (file.size > MAX_BYTES) {
				error = 'Ein Bild darf höchstens 10 MB groß sein.';
				continue;
			}
			picked = [...picked, { file, url: URL.createObjectURL(file) }];
		}
	}

	function pickVideo(event: Event) {
		const input = event.currentTarget as HTMLInputElement;
		const file = input.files?.[0] ?? null;
		input.value = '';
		error = null;
		if (file && file.size > MAX_VIDEO_BYTES) {
			error = 'Das Video darf höchstens 100 MB groß sein.';
			return;
		}
		video = file;
	}

	function unpick(index: number) {
		URL.revokeObjectURL(picked[index].url);
		picked = picked.filter((_, i) => i !== index);
	}

	async function submit() {
		if (!canSubmit) return;
		busy = true;
		error = null;
		try {
			if (video) {
				const { job_id } = await startVideoImport(video, picked.map((item) => item.file), text.trim());
				localStorage.setItem(JOB_KEY, String(job_id));
				video = null;
				jobStatus = 'queued';
				jobId = job_id;
				return;
			}
			const draft = await importRecipeDraft(
				picked.map((item) => item.file),
				text.trim()
			);
			onresult(draft);
			open = false;
		} catch (caught) {
			error = caught instanceof ApiError ? caught.message : 'Import fehlgeschlagen.';
		} finally {
			busy = false;
		}
	}
</script>

<section class="mb-5 rounded-2xl border border-zinc-200 bg-white p-4 dark:border-zinc-800 dark:bg-zinc-900">
	<button
		type="button"
		disabled={!ready}
		class="flex min-h-[44px] w-full items-center gap-3 text-left disabled:opacity-50"
		onclick={() => (open = true)}
	>
		<Sparkles size={20} class="shrink-0 text-amber-600" aria-hidden="true" />
		<span class="font-semibold">Aus Bild oder Text importieren</span>
	</button>
	{#if ready && jobId !== null}
		<p class="mt-1 text-xs text-amber-700 dark:text-amber-400" role="status">
			Video-Import läuft – öffnen, um den Status zu sehen.
		</p>
	{/if}
	{#if !ready}
		<p class="mt-1 text-xs text-zinc-500 dark:text-zinc-400">
			<a href="/einstellungen" class="inline-flex min-h-[44px] items-center underline">In den Einstellungen einrichten</a>
		</p>
	{/if}
</section>

{#if open}
	<div
		class="fixed inset-0 z-70 flex items-end justify-center bg-black/50 p-0 sm:items-center sm:p-4"
		role="presentation"
		onclick={(event) => {
			if (event.target === event.currentTarget && !busy) open = false;
		}}
	>
		<div
			class="max-h-[92dvh] w-full max-w-lg space-y-4 overflow-y-auto rounded-t-2xl bg-white p-5 shadow-xl sm:rounded-2xl dark:bg-zinc-900"
			role="dialog"
			aria-modal="true"
			aria-labelledby="import-modal-title"
		>
			<div class="flex items-center justify-between gap-2">
				<h2 id="import-modal-title" class="text-lg font-semibold">Rezept importieren</h2>
				<button
					type="button"
					disabled={busy}
					class="flex size-11 items-center justify-center rounded-lg hover:bg-zinc-100 dark:hover:bg-zinc-800"
					aria-label="Dialog schließen"
					onclick={() => (open = false)}
				>
					<X size={18} aria-hidden="true" />
				</button>
			</div>

			{#if picked.length > 0}
				<ul class="grid grid-cols-3 gap-2">
					{#each picked as item, index (item.url)}
						<li class="relative">
							<img src={item.url} alt="Ausgewähltes Bild {index + 1}" class="aspect-square w-full rounded-lg object-cover" />
							<button
								type="button"
								disabled={working}
								class="absolute top-1 right-1 flex size-11 items-center justify-center rounded-lg bg-black/60 text-white"
								aria-label="Bild {index + 1} entfernen"
								onclick={() => unpick(index)}
							>
								<Trash2 size={16} aria-hidden="true" />
							</button>
						</li>
					{/each}
				</ul>
			{/if}

			{#if picked.length < MAX_IMAGES}
				<!-- No `capture`: Android then offers both gallery and camera. -->
				<label
					class="flex min-h-[44px] cursor-pointer items-center justify-center gap-2 rounded-lg border border-dashed border-zinc-300 px-3 py-2 text-sm font-medium hover:bg-zinc-100 dark:border-zinc-700 dark:hover:bg-zinc-800"
				>
					<Upload size={16} aria-hidden="true" />
					Bilder wählen ({picked.length}/{MAX_IMAGES})
					<input
						type="file"
						accept="image/jpeg,image/png,image/webp"
						multiple
						class="sr-only"
						disabled={working}
						onchange={pick}
					/>
				</label>
			{/if}

			{#if video}
				<div class="flex min-h-[44px] items-center gap-2 rounded-lg border border-zinc-300 px-3 text-sm dark:border-zinc-700">
					<Film size={16} class="shrink-0" aria-hidden="true" />
					<span class="min-w-0 flex-1 truncate">{video.name}</span>
					<button
						type="button"
						disabled={working}
						class="flex size-11 items-center justify-center rounded-lg hover:bg-zinc-100 dark:hover:bg-zinc-800"
						aria-label="Video entfernen"
						onclick={() => (video = null)}
					>
						<Trash2 size={16} aria-hidden="true" />
					</button>
				</div>
			{:else}
				<label
					class="flex min-h-[44px] cursor-pointer items-center justify-center gap-2 rounded-lg border border-dashed border-zinc-300 px-3 py-2 text-sm font-medium hover:bg-zinc-100 dark:border-zinc-700 dark:hover:bg-zinc-800"
				>
					<Film size={16} aria-hidden="true" />
					Video (Bildschirmaufnahme, max. 3 min)
					<input
						type="file"
						accept="video/mp4,video/webm"
						class="sr-only"
						disabled={working}
						onchange={pickVideo}
					/>
				</label>
			{/if}

			<label class="block text-xs font-medium text-zinc-500 dark:text-zinc-400">
				Beschreibung / Rezepttext (optional)
				<textarea
					bind:value={text}
					rows="5"
					maxlength={MAX_TEXT}
					disabled={working}
					class="mt-1 w-full rounded-lg border border-zinc-300 bg-white px-3 py-2 text-base dark:border-zinc-700 dark:bg-zinc-900"
				></textarea>
			</label>

			<p class="text-xs text-zinc-500 dark:text-zinc-400">
				Bilder und Text werden an {host} gesendet.{#if video}{transcribeHost
						? ` Der Ton des Videos geht zur Transkription an ${transcribeHost}.`
						: ' Ohne Transkription (Einstellungen) wird der Ton nicht ausgewertet.'}{/if}
			</p>

			{#if jobStatus}
				<p class="rounded-lg bg-amber-50 px-3 py-2 text-sm font-medium text-amber-800 dark:bg-amber-950/50 dark:text-amber-300" role="status">
					{JOB_LABEL[jobStatus]} Du kannst den Dialog schließen.
				</p>
			{/if}

			{#if error}
				<p class="rounded-lg bg-red-50 px-3 py-2 text-sm font-medium text-red-700 dark:bg-red-950/50 dark:text-red-300">
					{error}
				</p>
			{/if}

			<button
				type="button"
				disabled={!canSubmit}
				class="min-h-[44px] w-full rounded-xl bg-amber-600 px-5 py-2.5 font-semibold text-white disabled:opacity-50"
				onclick={submit}
			>
				{busy ? (video ? 'Video wird hochgeladen …' : 'Entwurf wird erstellt …') : 'Entwurf erstellen'}
			</button>
		</div>
	</div>
{/if}
