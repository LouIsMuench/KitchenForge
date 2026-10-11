// SPEC.md section 3: the app is a client-side SPA served by the backend, so the
// parameterised recipe pages cannot be prerendered — they are rendered from the
// API at runtime and covered by the adapter's `index.html` fallback. The static
// routes above (/, /zutaten, /einstellungen, /rezepte/neu) stay prerendered.
export const prerender = false;
