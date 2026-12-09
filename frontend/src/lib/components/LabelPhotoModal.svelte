<script lang="ts">
	/**
	 * SPEC.md sections 6.7/9.8: "Nährwerttabelle fotografieren", ported from
	 * openMacro's LabelPhotoSheet. The table photo (and an optional front with
	 * the name) is sent once to the AI provider; the reading pre-fills the
	 * ingredient form. Photos live only in this component's memory.
	 */
	import { onDestroy } from 'svelte';
	import Button from '$lib/components/ui/Button.svelte';
	import Icon from '$lib/components/ui/Icon.svelte';
	import Sheet from '$lib/components/ui/Sheet.svelte';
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

	const pickClass =
		'inline-flex min-h-12 w-full cursor-pointer items-center justify-center gap-2 rounded-full border border-outline px-4 type-label-l text-primary active:bg-surface-2';
</script>

{#snippet photoField(title: string, photo: Photo, which: 'table' | 'front')}
	<div class="flex items-center gap-3">
		{#if photo}
			<img src={photo.url} alt={title} class="size-20 shrink-0 rounded-xl object-cover" />
		{:else}
			<span class="grid size-20 shrink-0 place-items-center rounded-xl bg-surface-2 text-text-2" aria-hidden="true">
				<Icon name="photo_camera" size={28} />
			</span>
		{/if}
		<div class="flex min-w-0 flex-1 flex-col gap-2">
			<p class="type-label-l text-text">{title}</p>
			{#if native}
				<Button variant="outlined" full disabled={reading} onclick={() => shoot(which)}>
					{photo ? 'Neu aufnehmen' : 'Foto aufnehmen'}
				</Button>
			{:else}
				<label class="{pickClass} {reading ? 'pointer-events-none opacity-40' : ''}">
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

<!-- 11b (G4): the Sheet primitive, opened above the ingredient sheet; 11e: tokens. -->
<Sheet {open} title="Etikett fotografieren" dismissable={false} {onclose}>
	{#if open}
		<div class="flex flex-col gap-4">
			{@render photoField('Nährwerttabelle', table, 'table')}
			{@render photoField('Vorderseite mit Name (optional)', front, 'front')}

			{#if noTable || error}
				<div class="flex flex-col gap-3 rounded-xl bg-surface-2 px-3 py-3" role="alert">
					<p class="flex items-start gap-2 type-body-m {noTable ? 'text-text' : 'text-danger'}">
						<Icon name={noTable ? 'info' : 'error'} size={20} class="shrink-0" />
						{noTable ? 'Im Foto wurde keine Nährwerttabelle gefunden.' : error}
					</p>
					<div class="grid grid-cols-2 gap-2">
						<Button variant="tonal" onclick={() => (noTable ? shoot('table') : read())}>
							{noTable ? 'Neu aufnehmen' : 'Noch einmal'}
						</Button>
						<Button variant="tonal" onclick={byHand}>Von Hand</Button>
					</div>
				</div>
			{/if}

			{#if !table}
				<p class="type-body-m text-text-2">Fotografiere zuerst die Nährwerttabelle.</p>
			{/if}
			<p class="type-caption text-text-2">
				Die Fotos gehen einmal an {provider} und werden nicht gespeichert.
			</p>
		</div>
	{/if}
	{#snippet actions()}
		<Button variant="text" onclick={onclose}>Abbrechen</Button>
		<Button icon="auto_awesome" disabled={!table} loading={reading} onclick={read}>Werte auslesen</Button>
	{/snippet}
</Sheet>
