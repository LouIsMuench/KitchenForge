<script lang="ts">
	/**
	 * SPEC.md section 9.8: the barcode scanner modal.
	 *
	 * Fullscreen camera view with a target frame; on detection a short vibration
	 * and an overlay "Gefunden: {Produktname}" with "Übernehmen" (fields
	 * pre-filled) and "Erneut scannen". No hit offers "Manuell anlegen".
	 *
	 * Section 2 fixes the mechanism: the *native* `BarcodeDetector`, no ZXing.
	 * Where the browser cannot scan (iOS, most desktops, or an http:// address)
	 * section 12 puts camera support out of scope, so those browsers get the
	 * manual-entry fallback instead of a dead camera — CHANGES.md C2's
	 * `scanBlocker` drives that and explains it in place.
	 *
	 * The lookup itself goes through `$lib/api.lookupBarcode`, which is a cache
	 * hit or an Open Food Facts call on the backend (SPEC.md section 6.7); a miss
	 * arrives as a 404 `ApiError` and becomes the "Manuell anlegen" offer.
	 */

	import { onDestroy } from 'svelte';
	import Button from '$lib/components/ui/Button.svelte';
	import Icon from '$lib/components/ui/Icon.svelte';
	import Dialog from '$lib/components/ui/Dialog.svelte';
	import { ApiError, lookupBarcode } from '$lib/api';
	import {
		createDetector,
		scanBlocker,
		normaliseBarcode,
		UNSUPPORTED_HINT
	} from '$lib/barcode';
	import { scanBarcodeNative } from '$lib/native';
	import { isNativeApp } from '$lib/server';
	import type { BarcodeProduct } from '$lib/types';

	interface Props {
		open: boolean;
		/** Called with the resolved product; the caller pre-fills the form. */
		onfound: (product: BarcodeProduct) => void;
		/**
		 * "Manuell anlegen" (`photo` false) or "Nährwerttabelle fotografieren"
		 * (`photo` true), with the barcode that found nothing, if any.
		 */
		onmanual: (code: string | null, photo: boolean) => void;
		/** AI is set up: a miss offers the label photo (SPEC.md 6.7/9.8). */
		labelPhoto?: boolean;
		onclose: () => void;
		/**
		 * CHANGES.md C2: why scanning is unavailable here. The ingredients
		 * screen computes it once for the button and passes the same sentence
		 * along, so button tooltip and modal never disagree.
		 */
		hint?: string | null;
	}

	let { open, onfound, onmanual, onclose, hint = null, labelPhoto = false }: Props = $props();

	// Derived, so a prop arriving after the first render still updates both the
	// notice text and the camera start.
	/** The APK uses Google's ML Kit scanner screen instead of the camera view. */
	const native = isNativeApp();
	const blocker = $derived(native ? null : (hint ?? scanBlocker()));
	const supported = $derived(blocker === null);

	let video = $state<HTMLVideoElement | null>(null);
	let stream: MediaStream | null = null;
	let detector: ReturnType<typeof createDetector> = null;
	let detectTimer: ReturnType<typeof setInterval> | null = null;

	let found = $state<BarcodeProduct | null>(null);
	let busy = $state(false);
	let notice = $state<string | null>(null);
	/** Guards against a second detection firing while a lookup is in flight. */
	let handling = false;

	let manualCode = $state('');
	/** The last code the lookup did not find; the form takes it over. */
	let missedCode = $state<string | null>(null);

	$effect(() => {
		if (open) {
			notice = null;
			found = null;
			manualCode = '';
			missedCode = null;
			if (supported) {
				startCamera();
			}
		} else {
			stopCamera();
		}
		return () => stopCamera();
	});

	onDestroy(stopCamera);

	async function startCamera() {
		stopCamera();
		if (native) return void scanNative();
		try {
			stream = await navigator.mediaDevices.getUserMedia({
				video: { facingMode: 'environment' }
			});
			if (video) {
				video.srcObject = stream;
				await video.play().catch(() => undefined);
			}
			detector = createDetector();
			if (!detector) {
				notice = blocker ?? UNSUPPORTED_HINT;
				return;
			}
			// A detection every 300 ms is responsive without burning the battery
			// of a phone held at a shelf.
			detectTimer = setInterval(scanFrame, 300);
		} catch {
			notice = 'Kein Kamerazugriff. Bitte die Berechtigung erteilen oder den Barcode eingeben.';
		}
	}

	function stopCamera() {
		if (detectTimer !== null) {
			clearInterval(detectTimer);
			detectTimer = null;
		}
		if (stream) {
			for (const track of stream.getTracks()) track.stop();
			stream = null;
		}
		if (video) video.srcObject = null;
	}

	/** openMacro's NativeScanner: open the scanner, look the code up. */
	async function scanNative() {
		try {
			const raw = await scanBarcodeNative();
			const code = raw ? normaliseBarcode(raw) : null;
			if (code) await handleCode(code);
		} catch {
			notice = 'Der Scanner konnte nicht starten. Bitte den Barcode eingeben.';
		}
	}

	async function scanFrame() {
		if (!detector || !video || handling || found) return;
		try {
			const results = await detector.detect(video);
			if (results.length > 0) {
				const code = normaliseBarcode(results[0].rawValue);
				if (code) await handleCode(code);
			}
		} catch {
			// A single failed frame (e.g. while the camera warms up) is normal.
		}
	}

	async function handleCode(code: string) {
		if (handling) return;
		handling = true;
		busy = true;
		notice = null;
		try {
			const product = await lookupBarcode(code);
			found = product;
			stopCamera();
			// SPEC.md section 9.8: short vibration on detection.
			if (typeof navigator !== 'undefined' && 'vibrate' in navigator) {
				navigator.vibrate(80);
			}
		} catch (caught) {
			// SPEC.md sections 6.7/9.8: not found or offline both offer the
			// manual route.
			missedCode = code;
			notice =
				caught instanceof ApiError
					? caught.message
					: 'Produkt nicht gefunden. Bitte manuell anlegen.';
		} finally {
			busy = false;
			handling = false;
		}
	}

	function submitManual(event: SubmitEvent) {
		event.preventDefault();
		const code = normaliseBarcode(manualCode);
		if (!code) {
			notice = 'Bitte einen gültigen Barcode (6–20 Ziffern) eingeben.';
			return;
		}
		handleCode(code);
	}

	function rescan() {
		found = null;
		notice = null;
		if (supported) startCamera();
	}

	function accept() {
		if (!found) return;
		onfound(found);
		onclose();
	}

	function manual(photo = false) {
		onmanual(missedCode, photo);
		onclose();
	}
</script>

<!-- 11b (G4): a full-screen Dialog (focus trap, Esc, back button). `dark`
     scopes the dark tokens to it: the camera view is always black. 11e: tokens
     and Button primitives. -->
<Dialog {open} title="Barcode scannen" fullscreen class="dark" {onclose}>
	{#if open}
		<div class="flex h-full flex-col text-text">
			{#if !supported}
				<div class="flex flex-1 flex-col items-center justify-center gap-4 px-6 text-center">
					<span class="grid size-16 place-items-center rounded-full bg-surface-2 text-text-2">
						<Icon name="photo_camera" size={32} />
					</span>
					<p class="max-w-sm type-body-l text-text-2">{blocker ?? UNSUPPORTED_HINT}</p>
				</div>
			{:else if found}
				<div class="flex flex-1 flex-col items-center justify-center gap-3 px-6 text-center" role="status">
					<Icon name="check_circle" size={40} filled class="text-success" />
					<p class="type-label-m text-text-2">Gefunden</p>
					<p class="type-title-m text-text">{found.product_name}</p>
					<p class="type-body-m text-text-2">
						<span class="font-num">{found.kcal_per_100g !== null ? `${Math.round(found.kcal_per_100g)} kcal` : 'keine Nährwerte'}</span>
						je 100 g{#if found.source === 'cache'} · aus dem Cache{/if}
					</p>
					<div class="mt-2 flex w-full max-w-xs flex-col gap-2">
						<Button full onclick={accept}>Übernehmen</Button>
						<Button variant="outlined" icon="refresh" full onclick={rescan}>Erneut scannen</Button>
					</div>
				</div>
			{:else if native}
				<div class="flex flex-1 flex-col items-center justify-center gap-4 px-6 text-center">
					<span class="grid size-16 place-items-center rounded-full bg-surface-2 text-text-2">
						<Icon name="barcode_scanner" size={32} />
					</span>
					<Button icon="barcode_scanner" loading={busy} onclick={scanNative}>
						{busy ? 'Suche Produkt …' : 'Barcode scannen'}
					</Button>
				</div>
			{:else}
				<!-- Camera feed with the SPEC.md section 9.8 target frame. -->
				<div class="relative flex-1 overflow-hidden bg-black">
					<video bind:this={video} playsinline muted autoplay class="h-full w-full object-cover"></video>
					<div class="pointer-events-none absolute inset-0 flex items-center justify-center">
						<div class="h-40 w-64 max-w-[80%] rounded-card border-4 border-primary"></div>
					</div>
					{#if busy}
						<p class="absolute inset-x-0 bottom-4 mx-auto w-fit rounded-full bg-surface px-4 py-2 type-body-m text-text" role="status">Suche Produkt …</p>
					{/if}
				</div>
			{/if}

			<div class="flex flex-col gap-3 border-t border-border p-4">
				{#if notice}
					<p class="flex items-start gap-2 rounded-xl bg-surface-2 px-3 py-2 type-body-m text-text" role="status">
						<Icon name="info" size={20} class="shrink-0 text-text-2" />{notice}
					</p>
				{/if}
				<form class="flex gap-2" onsubmit={submitManual}>
					<label class="sr-only" for="manual-barcode">Barcode</label>
					<input
						id="manual-barcode"
						type="text"
						inputmode="numeric"
						autocomplete="off"
						bind:value={manualCode}
						placeholder="Barcode eingeben"
						class="min-h-12 min-w-0 flex-1 rounded-xl border border-outline bg-surface-2 px-4 type-body-l text-text placeholder:text-text-3"
					/>
					<Button type="submit" variant="tonal" class="shrink-0 px-5!" disabled={busy}>Laden</Button>
				</form>
				{#if missedCode && labelPhoto}
					<Button icon="photo_camera" full onclick={() => manual(true)}>Nährwerttabelle fotografieren</Button>
				{/if}
				<Button variant="text" full onclick={() => manual()}>Manuell anlegen</Button>
			</div>
		</div>
	{/if}
</Dialog>
