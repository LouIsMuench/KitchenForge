import { dev } from '$app/environment';
import { error } from '@sveltejs/kit';

// Phase 11a: the primitive gallery exists only in `vite dev`; the build serves a 404.
export function load() {
	if (!dev) error(404, 'Nicht gefunden');
}
