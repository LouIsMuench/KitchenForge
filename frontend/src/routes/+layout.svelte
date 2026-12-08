<script lang="ts">
	import { onMount } from 'svelte';
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import BottomNav from '$lib/components/BottomNav.svelte';
	import TimerDock from '$lib/components/TimerDock.svelte';
	import ToastHost from '$lib/components/ToastHost.svelte';
	import { fetchAuthStatus } from '$lib/api';
	import { needsServerSetup } from '$lib/server';
	import { applyTheme, loadTheme, online } from '$lib/stores/ui';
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
</script>

<!-- SPEC.md section 9.0: content is max-w-2xl and centred, padded clear of the
     bottom navigation on mobile and of the sidebar from md up. -->
<!-- APK edge-to-edge: content starts below the status bar, and an opaque strip
     keeps scrolled content from showing behind its icons (0 px in a browser). -->
<div class="fixed inset-x-0 top-0 z-40 h-[env(safe-area-inset-top)] bg-bg"></div>
<div class="pt-[env(safe-area-inset-top)] md:pl-56">
	{#if !$online}
		<!-- SPEC.md section 9.0: offline is read-only, so the banner says so. -->
		<div
			class="flex items-center justify-center gap-2 bg-amber-500 px-4 py-2 text-sm font-medium text-white"
			role="status"
		>
			<Icon name="cloud_off" size={16} />
			Offline – schreibgeschützt
		</div>
	{/if}
	<main class="mx-auto w-full max-w-2xl px-4 pt-4 pb-28 md:pb-8">
		{@render children()}
	</main>
	<BottomNav />
	<TimerDock />
	<ToastHost />
</div>
