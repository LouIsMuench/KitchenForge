<script lang="ts">
	import { onMount } from 'svelte';
	import { afterNavigate, goto, replaceState } from '$app/navigation';
	import { page } from '$app/state';
	import BottomNav from '$lib/components/BottomNav.svelte';
	import SnackbarHost from '$lib/components/SnackbarHost.svelte';
	import TimerBar from '$lib/components/TimerBar.svelte';
	import BottomStack from '$lib/components/ui/BottomStack.svelte';
	import { fetchAuthStatus, fetchHealth, resolveTempPath, switchServer, syncOutbox } from '$lib/api';
	import { pendingCount } from '$lib/stores/outbox';
	import Button from '$lib/components/ui/Button.svelte';
	import { isMainPage } from '$lib/back';
	import { getAddress, isNativeApp, needsServerSetup } from '$lib/server';
	import { actionBar, handleNativeBack, trackNavigation } from '$lib/stores/shell';
	import { activeTimers } from '$lib/stores/timer';
	import { activeServer, applyTheme, loadTheme, online, pushToast } from '$lib/stores/ui';
	import { initTimerStore } from '$lib/stores/timer';
	import Icon from '$lib/components/ui/Icon.svelte';

	let { children } = $props();

	// SPEC.md section 10: when a passcode is configured and we are not past it,
	// every route redirects to the login screen. With no passcode the check is a
	// no-op (the API reports `required: false`).
	onMount(async () => {
		// The APK cannot do anything before it knows the Pi's address.
		if (needsServerSetup()) {
			if (page.url.pathname !== '/einstellungen') await goto('/einstellungen');
			return;
		}
		try {
			const status = await fetchAuthStatus();
			if (status.required && !status.authenticated && page.url.pathname !== '/login') {
				await goto('/login');
			}
		} catch {
			// An unreachable API must not block the offline-readable shell.
		}
	});

	// SPEC.md section 9.0: dark mode is the class strategy, follows the system
	// unless the settings screen (phase 4) overrides it.
	onMount(() => {
		applyTheme(loadTheme());
		// "System" follows a later OS switch too, not just the one at start.
		const scheme = matchMedia('(prefers-color-scheme: dark)');
		const onScheme = () => applyTheme(loadTheme());
		scheme.addEventListener('change', onScheme);
		// The native build (apk/) ships without the PWA plugin: the APK already
		// carries every file, and a service worker inside the WebView would only
		// pin stale bundles. The constant folds away, dropping the import there.
		if (import.meta.env.MODE !== 'native') {
			void import('virtual:pwa-register').then(({ registerSW }) => {
				registerSW({ immediate: true });
			});
		}
		return () => scheme.removeEventListener('change', onScheme);
	});

	// SPEC.md sections 6.3 and 9.5: the timer store rehydrates persisted timers
	// and owns the wall-clock ticking, so the dock survives navigation and a
	// locked screen. Torn down when the layout unmounts.
	onMount(() => initTimerStore());

	// Phase 11b: the in-app history depth behind "Zurück" and the APK's back
	// button, which BackButtonPlugin (apk/) turns into this window event.
	afterNavigate((nav) => trackNavigation({ type: nav.type, delta: nav.delta }));
	onMount(() => {
		if (!isNativeApp()) return;
		addEventListener('kitchenforge:back', handleNativeBack);
		return () => removeEventListener('kitchenforge:back', handleNativeBack);
	});

	// Stage B (SPEC.md section 2): the APK's offline changes go to the Pi when
	// the app starts or returns to the front, when a request gets through
	// again, and every 30 s while some are waiting (`online` only flips back on
	// a request that reaches the Pi).
	// The callers overlap (a sync flips `online`, which asks for one again):
	// only the first one reports.
	let reporting = false;
	async function sync() {
		if (reporting) return;
		reporting = true;
		const result = await syncOutbox().finally(() => (reporting = false));
		if (!result) return;
		// A page opened on an entity created offline moves to its real ID.
		const path = resolveTempPath(page.url.pathname);
		if (path !== page.url.pathname) replaceState(path + page.url.search, page.state);
		if (result.failed > 0) {
			pushToast(
				result.failed === 1 ? 'Eine Änderung wurde nicht übernommen.' : `${result.failed} Änderungen wurden nicht übernommen.`,
				'error',
				{ actionLabel: 'Ansehen', onaction: () => void goto('/einstellungen#offline-aenderungen') }
			);
		}
	}
	onMount(() => {
		if (!isNativeApp()) return;
		void sync();
		const onVisible = () => document.visibilityState === 'visible' && void sync();
		document.addEventListener('visibilitychange', onVisible);
		const timer = setInterval(() => $pendingCount > 0 && void sync(), 30_000);
		const stop = online.subscribe((value) => value && void sync());
		return () => {
			document.removeEventListener('visibilitychange', onVisible);
			clearInterval(timer);
			stop();
		};
	});

	// The APK's quick way to the Pi's other address, right in the offline banner.
	const otherSlot = $derived($activeServer === 'home' ? 'tailscale' : 'home');
	let switching = $state(false);
	async function switchOver() {
		switching = true;
		const problem = await switchServer(otherSlot);
		switching = false;
		pushToast(problem ?? 'Verbunden.', problem ? 'error' : 'success');
	}

	// Decision 7: on a phone the bottom nav shows on the main pages only.
	const showNav = $derived(isMainPage(page.url.pathname));
	const timerLast = $derived(!showNav && !$actionBar && $activeTimers.length > 0);
</script>

<!-- SPEC.md section 9.0: content is max-w-2xl and centred, beside the sidebar
     from md up; main pads by the BottomStack's measured height (G3). -->
<!-- APK edge-to-edge: content starts below the status bar, and an opaque strip
     keeps scrolled content from showing behind its icons (0 px in a browser). -->
<div class="fixed inset-x-0 top-0 z-bottom-stack h-[env(safe-area-inset-top)] bg-bg"></div>
<BottomNav variant="sidebar" />
<div class="pt-[env(safe-area-inset-top)] md:pl-56">
	{#if !$online}
		<!-- Neutral (G1): offline is a state, not an alarm; writes are read-only. -->
		<div class="flex flex-wrap items-center justify-end gap-2 bg-surface-2 py-1 pr-1 pl-4 text-text" role="status">
			<Icon name="cloud_off" size={20} class="shrink-0" />
			<p id="offline-reason" class="min-w-48 flex-1 pr-3 type-label-m">
				{#if isNativeApp()}
					<!-- Stage B: the APK keeps pantry, inventory, ingredient and recipe edits. -->
					Offline – Änderungen werden abgeglichen, sobald der Pi erreichbar ist.{#if $pendingCount > 0}
						{' '}{$pendingCount === 1 ? '1 wartet.' : `${$pendingCount} warten.`}{/if}
					Anderes geht erst wieder mit Verbindung.
				{:else}
					Offline – nur Lesen. Speichern geht wieder mit Verbindung.
				{/if}
			</p>
			<!-- `online` only flips back on a request that gets through. Tonal, since
			     primary text on surface-2 stays below 4.5:1. -->
			<Button variant="tonal" onclick={() => void fetchHealth().catch(() => undefined)}>Erneut prüfen</Button>
			{#if getAddress(otherSlot)}
				<Button variant="tonal" loading={switching} onclick={switchOver}>
					{otherSlot === 'tailscale' ? 'Tailscale nutzen' : 'Heimnetz nutzen'}
				</Button>
			{/if}
		</div>
	{/if}
	<main class="mx-auto w-full max-w-2xl px-4 pt-4 pb-[calc(var(--bottom-stack,0px)+1.5rem)]">
		{@render children()}
	</main>
</div>

<!-- Phase 11b (G3): everything pinned to the bottom, top to bottom: timer bar,
     the page's action bar, the nav. The snackbar sits above it. -->
<BottomStack>
	<TimerBar last={timerLast} />
	{#if $actionBar}
		<div
			class="pointer-events-auto border-t border-border bg-bg/95 px-4 pt-3 backdrop-blur {showNav
				? 'pb-3'
				: 'pb-[calc(0.75rem+env(safe-area-inset-bottom))]'}"
		>
			<div class="mx-auto flex max-w-2xl gap-2">{@render $actionBar()}</div>
		</div>
	{/if}
	{#if showNav}<BottomNav variant="bar" />{/if}
</BottomStack>
<SnackbarHost />
