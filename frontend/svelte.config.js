import adapter from '@sveltejs/adapter-static';
import { vitePreprocess } from '@sveltejs/vite-plugin-svelte';

// `vite build --mode native` (npm run build:native) writes the APK bundle to its
// own folder so it never overwrites the web build the Pi serves.
// Read from npm's lifecycle variable, not argv: the prerender step runs in a
// child process that inherits the environment but not the CLI arguments.
const native = process.env.npm_lifecycle_event === 'build:native';
const out = native ? 'build-native' : 'build';

/** @type {import('@sveltejs/kit').Config} */
const config = {
	preprocess: vitePreprocess(),
	kit: {
		// SPEC.md section 3: the backend serves the built frontend as static
		// files, so the app is built as a static bundle (SPA fallback).
		adapter: adapter({
			pages: out,
			assets: out,
			fallback: 'index.html',
			precompress: false,
			strict: true
		}),
		prerender: {
			// app.html links the PWA manifest; the native build has none (the APK
			// is the installed app), so that one dangling link is expected there.
			handleHttpError: ({ path, message }) => {
				if (native && path === '/manifest.webmanifest') return;
				throw new Error(message);
			}
		}
	}
};

export default config;
