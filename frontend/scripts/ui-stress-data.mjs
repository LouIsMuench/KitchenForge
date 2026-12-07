// Phase 9 stress data: long German names, many tags, big numbers. Only ever
// run against a throw-away test instance (KITCHENFORGE_DB_PATH pointing at a
// scratch file), never against real data.
//
//   node scripts/ui-stress-data.mjs http://127.0.0.1:8765

const base = process.argv[2];
if (!base || !/^http:\/\/(127\.0\.0\.1|localhost):/.test(base)) {
	console.error('Usage: node scripts/ui-stress-data.mjs http://127.0.0.1:<port>  (local test server only)');
	process.exit(1);
}

async function api(method, path, body) {
	const res = await fetch(base + path, {
		method,
		headers: { 'Content-Type': 'application/json' },
		body: body ? JSON.stringify(body) : undefined
	});
	if (!res.ok) throw new Error(`${method} ${path} → ${res.status} ${await res.text()}`);
	return res.status === 204 ? null : res.json();
}

const longNames = [
	'Hähnchenbrustfilet ohne Haut, roh (Tiefkühlware)',
	'Rindfleischsuppeneinlagenmischungsverpackungsbeutel',
	'Bio-Vollkorn-Dinkel-Hafer-Roggen-Frühstücksflockenmischung mit Nüssen',
	'Laktosefreier griechischer Joghurt 10 % Fett (Skyr-Art, gesüßt)',
	'Donaudampfschifffahrtsgesellschaftskapitänsmütze'
];
const ingredients = [];
for (const [i, name] of longNames.entries()) {
	ingredients.push(
		await api('POST', '/api/ingredients', {
			name,
			kcal_per_100g: [12345, 905, 88, 640, 1][i],
			protein_per_100g: 99.9,
			carbs_per_100g: 100,
			fat_per_100g: 55.5,
			piece_weight_g: 1234.5,
			shelf_life_fridge_days: 365,
			shelf_life_freezer_months: 24,
			freezer_suitability: ['green', 'yellow', 'red', 'green', 'yellow'][i],
			is_staple: i % 2 === 0,
			is_carb_base: i === 2,
			barcode: `400000000000${i}`
		})
	);
}

const recipe = await api('POST', '/api/recipes', {
	title: 'Überbackene Hähnchenbrustfilet-Süßkartoffel-Spinat-Feta-Auflaufform nach Großmutters Originalrezept',
	description:
		'Eine Beschreibung mit Donaudampfschifffahrtsgesellschaftskapitänsmütze und sehr langen Wörtern, die auf schmalen Bildschirmen umbrechen müssen, ohne das Layout zu sprengen.',
	servings: 12,
	tags: [
		'Hochproteinhaltig',
		'Tiefkühlgeeignet',
		'Mealprep-Klassiker',
		'Sonntagsessen für die ganze Familie',
		'Ohne Zucker',
		'Glutenfrei',
		'Schnell',
		'Ofengericht',
		'Lieblingsrezept',
		'Herbstküche'
	],
	ingredients: ingredients.map((item, i) => ({ ingredient_id: item.id, amount_g: [9999, 500, 250, 1200, 3][i] })),
	steps: [
		{ text: 'Den Ofen auf 200 °C vorheizen und 25 Minuten backen, dann 10 Minuten ruhen lassen.' },
		{ text: 'Donaudampfschifffahrtsgesellschaftskapitänsmütze aufsetzen. '.repeat(4) },
		{ text: 'Abschmecken.' }
	]
});

for (const item of ingredients.slice(0, 4)) {
	await api('POST', '/api/pantry', { ingredient_id: item.id, quantity_g: 123456, expires_at: '2027-01-01' });
}

const profiles = await api('GET', '/api/container-profiles?kind=storage');
if (profiles.length) {
	await api('POST', '/api/recipe-batches', {
		recipe_id: recipe.id,
		cooked_weight_g: 12000,
		confirmed_freezer_warnings: true,
		batches: [
			{ container_profile_id: profiles[0].id, fill_weight_g: 4000, storage: 'fridge' },
			{ container_profile_id: profiles[0].id, fill_weight_g: 4000, storage: 'freezer' }
		]
	});
}
console.log(`Stress data: ${ingredients.length} ingredients, recipe ${recipe.id}.`);
