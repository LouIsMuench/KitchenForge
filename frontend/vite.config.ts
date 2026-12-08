import { sveltekit } from '@sveltejs/kit/vite';
import { SvelteKitPWA } from '@vite-pwa/sveltekit';
import tailwindcss from '@tailwindcss/vite';
import { defineConfig } from 'vite';

// SPEC.md section 9.0: the service worker caches the app shell plus GET API
// (NetworkFirst) and images (CacheFirst). Offline writes are explicitly out of
// scope, so the runtime caching rules are read-only.
// `vite build --mode native` (npm run build:native) is the bundle for the
// Android APK (apk/, SPEC.md section 2): same app, but no service worker and
// no manifest — the APK carries every file itself.
export default defineConfig(({ mode }) => ({
	plugins: [
		tailwindcss(),
		sveltekit(),
		mode !== 'native' &&
		SvelteKitPWA({
			registerType: 'autoUpdate',
			// The service worker is registered explicitly from client code
			// (src/routes/+layout.svelte). adapter-static rewrites index.html
			// after Vite's HTML transform, so automatic <script> injection never
			// reaches the served document — disabling it avoids a double
			// registration if that ever changes.
			injectRegister: null,
			// Absolute, not the plugin's default "./": the register call resolves
			// the script against the *current page*, so on a deep link such as
			// /rezepte/1 it fetched /rezepte/sw.js, got the SPA's index.html and
			// the registration failed ("unsupported MIME type 'text/html'").
			base: '/',
			scope: '/',
			manifest: {
				name: 'KitchenForge',
				short_name: 'KitchenForge',
				description: 'Rezepte, Nährwerte und Mealprep für den eigenen Haushalt.',
				lang: 'de',
				// CHANGES.md C1 names an explicit identity for the installed app.
				// Without it Chrome derives the id from start_url, so a later
				// change to start_url would install a second app alongside it.
				id: '/',
				start_url: '/',
				scope: '/',
				display: 'standalone',
				// SPEC.md section 9.0: primary colour is amber-600.
				theme_color: '#d97706',
				background_color: '#fafafa',
				icons: [
					{ src: '/icons/icon-192.png', sizes: '192x192', type: 'image/png' },
					{ src: '/icons/icon-512.png', sizes: '512x512', type: 'image/png' },
					{
						src: '/icons/icon-512-maskable.png',
						sizes: '512x512',
						type: 'image/png',
						purpose: 'maskable'
					}
				]
			},
			workbox: {
				globPatterns: ['**/*.{js,css,html,webmanifest,svg,png,ico,webp,woff2}'],
				navigateFallback: '/index.html',
				runtimeCaching: [
					{
						// GET API: network first, cached copy only as read-only fallback.
						urlPattern: ({ url, request }) =>
							url.pathname.startsWith('/api/') && request.method === 'GET',
						handler: 'NetworkFirst',
						options: {
							cacheName: 'api-cache',
							networkTimeoutSeconds: 5,
							expiration: { maxEntries: 200, maxAgeSeconds: 60 * 60 * 24 * 7 }
						}
					},
					{
						// Images: cache first (SPEC.md section 9.0).
						urlPattern: ({ request }) => request.destination === 'image',
						handler: 'CacheFirst',
						options: {
							cacheName: 'image-cache',
							expiration: { maxEntries: 100, maxAgeSeconds: 60 * 60 * 24 * 30 }
						}
					}
				]
			},
			devOptions: { enabled: false }
		})
	]
}));
