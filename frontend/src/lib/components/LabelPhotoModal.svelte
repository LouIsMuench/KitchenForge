<script lang="ts">
	/**
	 * SPEC.md sections 6.7/9.8: "Nährwerttabelle fotografieren", ported from
	 * openMacro's LabelPhotoSheet. The table photo (and an optional front with
	 * the name) is sent once to the AI provider; the reading pre-fills the
	 * ingredient form. Photos live only in this component's memory.
	 */
	import { onDestroy } from 'svelte';
	import Icon from '$lib/components/ui/Icon.svelte';
	import { ApiError, readLabel } from '$lib/api';
	import { CameraDeniedError, takePhoto } from '$lib/native';
	import { isNativeApp } from '$lib/server';
	import type { LabelReading } from '$lib/types';

	interface Props {
		open: boolean;
		onresult: (reading: LabelReading) => void;
		/** "Von Hand ausfüllen": close and keep the empty form. */
		onmanual: () => void;
		onclose: () => void;
		/** Host of the AI provider, for the privacy line. */
		provider: string;
	}

	let { open, onresult, onmanual, onclose, provider }: Props = $props();

	type Photo = { file: File; url: string } | null;
	let table = $state<Photo>(null);
	let front = $state<Photo>(null);
	let reading = $state(false);
	let error = $state<string | null>(null);
	let noTable = $state(false);

	// Closing forgets the photos; a new open starts empty.
	$effect(() => {
		if (!open) forget();
	});
	onDestroy(forget);

	function forget() {
		if (table) URL.revokeObjectURL(table.url);
		if (front) URL.revokeObjectURL(front.url);
		table = null;
		front = null;
		error = null;
		noTable = false;
		reading = false;
	}

	/** The APK asks the system camera ("Kamera oder Galerie", as in openMacro). */
	const native = isNativeApp();

	function take(event: Event, which: 'table' | 'front') {
		const input = event.currentTarget as HTMLInputElement;
		const file = input.files?.[0];
		input.value = '';
		if (file) setPhoto(file, which);
	}

	async function shoot(which: 'table' | 'front') {
		if (!native) {
			document.getElementById(`label-photo-${which}`)?.click();
			return;
		}
		try {
			const file = await takePhoto();
			if (file) setPhoto(file, which);
		} catch (caught) {
			if (caught instanceof CameraDeniedError) {
				error = 'Die Kamera ist nicht erlaubt. Erlaube sie in den Systemeinstellungen oder fülle die Werte von Hand aus.';
			}
		}
	}

	function setPhoto(file: File, which: 'table' | 'front') {
		const photo = { file, url: URL.createObjectURL(file) };
		const old = which === 'table' ? table : front;
		if (old) URL.revokeObjectURL(old.url);
		if (which === 'table') table = photo;
		else front = photo;
		error = null;
		noTable = false;
	}

	async function read() {
		if (!table || reading) return;
		reading = true;
		error = null;
		noTable = false;
		try {
			const result = await readLabel([table.file, ...(front ? [front.file] : [])]);
			onresult(result);
			onclose();
		} catch (caught) {
			if (caught instanceof ApiError && caught.status === 422 && caught.message.includes('Nährwerttabelle gefunden')) {
				noTable = true;
			} else {
				error = caught instanceof ApiError ? caught.message : 'Auslesen fehlgeschlagen.';
			}
		} finally {
			reading = false;
		}
	}

	function byHand() {
		onmanual();
		onclose();
	}

	const buttonClass =
		'flex min-h-[44px] w-full items-center justify-center gap-2 rounded-lg border border-zinc-300 px-4 py-2.5 text-sm font-medium hover:bg-zinc-100 disabled:opacity-50 dark:border-zinc-700 dark:hover:bg-zinc-800';
</script>

{#snippet photoField(title: string, photo: Photo, which: 'table' | 'front')}
	<div class="flex min-h-14 items-center gap-3">
		{#if photo}
			<img src={photo.url} alt={title} class="size-20 shrink-0 rounded-lg object-cover" />
		{:else}
			<span class="grid size-20 shrink-0 place-items-center rounded-lg bg-zinc-100 text-zinc-400 dark:bg-zinc-800" aria-hidden="true">
				<Icon name="photo_camera" size={24} />
			</span>
		{/if}
		<div class="min-w-0 flex-1 space-y-2">
			<p class="text-sm font-medium">{title}</p>
			{#if native}
				<button type="button" class={buttonClass} disabled={reading} onclick={() => shoot(which)}>
					{photo ? 'Neu aufnehmen' : 'Foto aufnehmen'}
				</button>
			{:else}
				<label class="{buttonClass} cursor-pointer {reading ? 'pointer-events-none opacity-50' : ''}">
					{photo ? 'Neu aufnehmen' : 'Foto aufnehmen'}
					<input
						id="label-photo-{which}"
						type="file"
						accept="image/*"
						class="sr-only"
						disabled={reading}
						onchange={(event) => take(event, which)}
					/>
				</label>
			{/if}
		</div>
	</div>
{/snippet}

{#if open}
	<div
		class="fixed inset-0 z-80 flex items-end justify-center bg-black/50 sm:items-center sm:p-4"
		role="presentation"
		onclick={(event) => {
			if (event.target === event.currentTarget && !reading) onclose();
		}}
	>
		<div
			class="max-h-[92dvh] w-full max-w-lg overflow-y-auto rounded-t-2xl bg-white p-5 shadow-xl sm:rounded-2xl dark:bg-zinc-900"
			role="dialog"
			aria-modal="true"
			aria-labelledby="label-photo-title"
		>
			<div class="mb-4 flex items-center justify-between gap-2">
				<h2 id="label-photo-title" class="text-lg font-semibold">Etikett fotografieren</h2>
				<button
					type="button"
					class="flex size-11 items-center justify-center rounded-lg hover:bg-zinc-100 dark:hover:bg-zinc-800"
					aria-label="Dialog schließen"
					disabled={reading}
					onclick={onclose}
				>
					<Icon name="close" size={18} />
				</button>
			</div>

			<div class="space-y-3">
				{@render photoField('Nährwerttabelle', table, 'table')}
				{@render photoField('Vorderseite mit Name (optional)', front, 'front')}

				{#if noTable}
					<div class="rounded-lg bg-zinc-100 px-3 py-3 text-sm dark:bg-zinc-800" role="alert">
						<p>Im Foto wurde keine Nährwerttabelle gefunden.</p>
						<div class="mt-2 grid grid-cols-2 gap-2">
							<button type="button" class="{buttonClass} bg-white dark:bg-zinc-900" onclick={() => shoot('table')}>
								Neu aufnehmen
							</button>
							<button type="button" class="{buttonClass} bg-white dark:bg-zinc-900" onclick={byHand}>
								Von Hand ausfüllen
							</button>
						</div>
					</div>
				{:else if error}
					<div class="rounded-lg bg-red-50 px-3 py-3 text-sm text-red-700 dark:bg-red-950/50 dark:text-red-300" role="alert">
						<p>{error}</p>
						<div class="mt-2 grid grid-cols-2 gap-2">
							<button type="button" class="{buttonClass} bg-white text-zinc-900 dark:bg-zinc-900 dark:text-zinc-100" onclick={read}>
								Noch einmal
							</button>
							<button type="button" class="{buttonClass} bg-white text-zinc-900 dark:bg-zinc-900 dark:text-zinc-100" onclick={byHand}>
								Von Hand ausfüllen
							</button>
						</div>
					</div>
				{/if}

				<p class="text-xs text-zinc-500 dark:text-zinc-400">
					Die Fotos gehen einmal an {provider} und werden nicht gespeichert.
				</p>
				{#if !table}
					<p class="text-sm text-zinc-500 dark:text-zinc-400">Fotografiere zuerst die Nährwerttabelle.</p>
				{/if}
				<button
					type="button"
					class="flex min-h-[44px] w-full items-center justify-center gap-2 rounded-lg bg-amber-600 px-4 py-2.5 font-medium text-white disabled:opacity-50"
					disabled={!table || reading}
					onclick={read}
				>
					{reading ? 'Lese Etikett …' : 'Werte auslesen'}
				</button>
			</div>
		</div>
	</div>
{/if}
