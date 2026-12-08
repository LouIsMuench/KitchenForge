// Phase 11a: download the self-hosted fonts once from the Google Fonts CSS2
// API into static/fonts/ (committed). Nothing is fetched from Google at
// runtime (GDPR, and the PWA/APK must work offline). Re-run after changing
// src/lib/icons.ts:
//
//   node scripts/fetch-fonts.mjs
//
// Writes static/fonts/fonts.lock.json (URL, size, SHA-256, icon list), which
// tests/icons.test.ts compares against ICON_NAMES.

import { createHash } from 'node:crypto';
import { mkdir, writeFile } from 'node:fs/promises';
import { ICON_NAMES } from '../src/lib/icons.ts';

const OUT = new URL('../static/fonts/', import.meta.url);
// The CSS2 API serves woff2 only to browsers it recognises; a generic modern
// Chrome UA is enough.
const UA =
	'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36';

async function get(url) {
	const res = await fetch(url, { headers: { 'User-Agent': UA } });
	if (!res.ok) throw new Error(`${res.status} ${url}`);
	return res;
}

/** The CSS2 response as [{ subset, url }]; the subset is the comment above each @font-face. */
async function faces(cssUrl) {
	const css = await (await get(cssUrl)).text();
	const list = [];
	for (const m of css.matchAll(/(?:\/\*\s*([\w-]+)\s*\*\/\s*)?@font-face\s*{([^}]*)}/g)) {
		const url = m[2].match(/src:\s*url\(([^)]+)\)\s*format\('woff2'\)/)?.[1];
		if (url) list.push({ subset: m[1] ?? null, url, unicodeRange: m[2].match(/unicode-range:\s*([^;]+);/)?.[1] ?? null });
	}
	if (!list.length) throw new Error(`no woff2 in ${cssUrl}:\n${css}`);
	return list;
}

const pick = (list, subset) => {
	const hit = list.find((f) => f.subset === subset);
	if (!hit) throw new Error(`subset ${subset} missing: ${list.map((f) => f.subset)}`);
	return hit;
};

const icons = [...ICON_NAMES].sort(); // the API wants icon_names sorted
const sans = await faces('https://fonts.googleapis.com/css2?family=DM+Sans:opsz,wght@9..40,400..700&display=swap');
const mono = await faces('https://fonts.googleapis.com/css2?family=DM+Mono:wght@500&text=0123456789%3A&display=swap');
const symbols = await faces(
	'https://fonts.googleapis.com/css2?family=Material+Symbols+Rounded:opsz,wght,FILL,GRAD@24,400,0..1,0' +
		`&icon_names=${icons.join(',')}&display=block`
);

// app.css copies the unicode-range of the DM Sans subsets; tests/icons.test.ts
// checks they still match what Google serves (recorded below).
const faces2 = {
	'dm-sans-latin.woff2': pick(sans, 'latin'),
	'dm-sans-latin-ext.woff2': pick(sans, 'latin-ext'),
	'dm-mono-500-digits.woff2': mono[0],
	'material-symbols-rounded.woff2': symbols[0]
};
const files = {
	...Object.fromEntries(Object.entries(faces2).map(([name, face]) => [name, face.url])),
	'OFL.txt': 'https://raw.githubusercontent.com/google/fonts/main/ofl/dmsans/OFL.txt',
	'OFL-DMMono.txt': 'https://raw.githubusercontent.com/google/fonts/main/ofl/dmmono/OFL.txt',
	'LICENSE-Apache-2.0.txt': 'https://raw.githubusercontent.com/google/material-design-icons/master/LICENSE'
};

await mkdir(OUT, { recursive: true });
const lock = { fetched: new Date().toISOString().slice(0, 10), icons, files: {} };
for (const [name, url] of Object.entries(files)) {
	const bytes = Buffer.from(await (await get(url)).arrayBuffer());
	await writeFile(new URL(name, OUT), bytes);
	lock.files[name] = {
		url,
		bytes: bytes.length,
		sha256: createHash('sha256').update(bytes).digest('hex'),
		...(faces2[name]?.unicodeRange && { unicodeRange: faces2[name].unicodeRange })
	};
	console.log(`${name}  ${(bytes.length / 1024).toFixed(1)} KB`);
}
await writeFile(new URL('fonts.lock.json', OUT), JSON.stringify(lock, null, '\t') + '\n');
