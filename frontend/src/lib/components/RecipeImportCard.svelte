<script lang="ts">
	/**
	 * SPEC.md section 9.3 (phase 7): "Aus Bild oder Text importieren" card on
	 * `/rezepte/neu` plus its modal. Hands the draft to the editor; saves nothing.
	 * Phase 8: an optional screen recording turns the request into a server job;
	 * its id survives in localStorage, so the modal may be closed meanwhile and
	 * polls the status again when reopened.
	 */

	import { onDestroy, onMount } from 'svelte';
	import Icon from '$lib/components/ui/Icon.svelte';
	import Sheet from '$lib/components/ui/Sheet.svelte';
	import Button from '$lib/components/ui/Button.svelte';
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

<!-- Phase 11c: a tonal list row on tokens; disabled, it says where to set it up. -->
<section class="mb-4 rounded-card border border-transparent bg-surface p-2 shadow-1 dark:border-border">
	<button
		type="button"
		disabled={!ready}
		class="flex min-h-14 w-full items-center gap-3 rounded-xl px-2 text-left active:bg-surface-2 disabled:opacity-40"
		onclick={() => (open = true)}
	>
		<span class="grid size-10 shrink-0 place-items-center rounded-full bg-primary-soft text-on-primary-soft">
			<Icon name="auto_awesome" size={20} />
		</span>
		<span class="min-w-0 flex-1 type-title-s text-text">Aus Bild oder Text importieren</span>
		<Icon name="chevron_right" class="text-text-3" />
	</button>
	{#if ready && jobId !== null}
		<p class="px-2 pb-2 type-caption text-text-2" role="status">
			Video-Import läuft – öffnen, um den Status zu sehen.
		</p>
	{/if}
	{#if !ready}
		<a href="/einstellungen" class="flex min-h-11 items-center px-2 type-label-m text-primary underline">In den Einstellungen einrichten</a>
	{/if}
</section>

<!-- 11b (G4): the Sheet primitive. Closing it keeps a running video job
     (polled again when reopened). -->
<Sheet bind:open title="Rezept importieren" dismissable={false}>
	{#if open}
	<div class="space-y-4">
	{#if picked.length > 0}
		<ul class="grid grid-cols-3 gap-2">
			{#each picked as item, index (item.url)}
				<li class="relative">
					<img src={item.url} alt="Ausgewähltes Bild {index + 1}" class="aspect-square w-full rounded-lg object-cover" />
					<button
						type="button"
						disabled={working}
						class="absolute top-1 right-1 flex size-11 items-center justify-center rounded-full bg-black/60 text-white"
						aria-label="Bild {index + 1} entfernen"
						onclick={() => unpick(index)}
					>
						<Icon name="delete" size={16} />
					</button>
				</li>
			{/each}
		</ul>
	{/if}

	{#if picked.length < MAX_IMAGES}
		<!-- No `capture`: Android then offers both gallery and camera. -->
		<label
			class="flex min-h-12 cursor-pointer items-center justify-center gap-2 rounded-xl border border-dashed border-outline px-3 type-label-l text-primary active:bg-surface-2 has-focus-visible:outline-2 has-focus-visible:outline-primary"
		>
			<Icon name="upload" size={16} />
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
		<div class="flex min-h-12 items-center gap-2 rounded-xl border border-outline pl-3 type-body-m text-text">
			<Icon name="movie" size={16} class="shrink-0" />
			<span class="min-w-0 flex-1 truncate">{video.name}</span>
			<button
				type="button"
				disabled={working}
				class="flex size-11 items-center justify-center rounded-full text-text-2 active:bg-surface-2"
				aria-label="Video entfernen"
				onclick={() => (video = null)}
			>
				<Icon name="delete" size={16} />
			</button>
		</div>
	{:else}
		<label
			class="flex min-h-12 cursor-pointer items-center justify-center gap-2 rounded-xl border border-dashed border-outline px-3 type-label-l text-primary active:bg-surface-2 has-focus-visible:outline-2 has-focus-visible:outline-primary"
		>
			<Icon name="movie" size={16} />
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

	<label class="flex flex-col gap-1.5 type-label-m text-text-2">
		Beschreibung / Rezepttext (optional)
		<textarea
			bind:value={text}
			rows="5"
			maxlength={MAX_TEXT}
			disabled={working}
			class="w-full rounded-xl border border-outline bg-surface px-4 py-3 type-body-l text-text"
		></textarea>
	</label>

	<p class="type-caption text-text-2">
		Bilder und Text werden an {host} gesendet.{#if video}{transcribeHost
				? ` Der Ton des Videos geht zur Transkription an ${transcribeHost}.`
				: ' Ohne Transkription (Einstellungen) wird der Ton nicht ausgewertet.'}{/if}
	</p>

	{#if jobStatus}
		<p class="rounded-xl bg-surface-2 px-3 py-2 type-body-m text-text" role="status">
			{JOB_LABEL[jobStatus]} Du kannst den Dialog schließen.
		</p>
	{/if}

	{#if error}
		<p class="flex items-start gap-2 rounded-xl bg-surface-2 px-3 py-2 type-body-m text-danger"><Icon name="error" size={20} />
			{error}
		</p>
	{/if}

	<Button write full disabled={!canSubmit} loading={busy} onclick={submit}>
			{busy ? (video ? 'Video wird hochgeladen …' : 'Entwurf wird erstellt …') : 'Entwurf erstellen'}
		</Button>
	</div>
	{/if}
</Sheet>
