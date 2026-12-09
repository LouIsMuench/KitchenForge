/**
 * API payload types, mirroring backend/app/schemas.py.
 * Field names stay snake_case so the transport shape is never rewritten.
 */

export type FreezerSuitability = 'green' | 'yellow' | 'red';

export type IngredientSource = 'seed' | 'manual' | 'off';

export interface Ingredient {
	id: number;
	name: string;
	kcal_per_100g: number;
	protein_per_100g: number;
	carbs_per_100g: number;
	fat_per_100g: number;
	piece_weight_g: number | null;
	shelf_life_fridge_days: number | null;
	shelf_life_freezer_months: number | null;
	freezer_suitability: FreezerSuitability | null;
	is_staple: boolean;
	is_carb_base: boolean;
	barcode: string | null;
	source: IngredientSource;
}

/** Writable ingredient fields (SPEC.md section 9.8 form). */
export interface IngredientWrite {
	name: string;
	kcal_per_100g: number;
	protein_per_100g: number;
	carbs_per_100g: number;
	fat_per_100g: number;
	piece_weight_g?: number | null;
	shelf_life_fridge_days?: number | null;
	shelf_life_freezer_months?: number | null;
	freezer_suitability?: FreezerSuitability | null;
	is_staple?: boolean;
	is_carb_base?: boolean;
	barcode?: string | null;
}

/**
 * The ingredient form's state (phase 11e, F1): like IngredientWrite, but a
 * nutrient may be empty while typing; saving refuses an empty one.
 */
export type IngredientDraft = Omit<
	IngredientWrite,
	'kcal_per_100g' | 'protein_per_100g' | 'carbs_per_100g' | 'fat_per_100g'
> & {
	kcal_per_100g: number | null;
	protein_per_100g: number | null;
	carbs_per_100g: number | null;
	fat_per_100g: number | null;
};

export interface Tag {
	id: number;
	name: string;
}

/** Rounded macro values: kcal whole, P/C/F one decimal (SPEC.md section 4). */
export interface MacroValues {
	kcal: number;
	protein: number;
	carbs: number;
	fat: number;
}

export interface Macros {
	total: MacroValues;
	per_serving: MacroValues;
}

export interface RecipeIngredient {
	id: number;
	ingredient_id: number;
	amount_g: number;
	is_optional: boolean;
	position: number;
	ingredient: Ingredient;
	contribution: MacroValues;
}

export interface RecipeStep {
	id: number;
	position: number;
	text: string;
	duration_seconds: number | null;
}

export interface RecipeSummary {
	id: number;
	title: string;
	description: string | null;
	servings: number;
	image_path: string | null;
	image_url: string | null;
	auto_protein_source: string | null;
	auto_carb_base: string | null;
	created_at: string;
	updated_at: string;
	tags: Tag[];
	macros: Macros;
}

export interface RecipeDetail extends RecipeSummary {
	ingredients: RecipeIngredient[];
	steps: RecipeStep[];
}

export interface RecipeIngredientWrite {
	ingredient_id: number;
	amount_g: number;
	is_optional: boolean;
}

export interface RecipeStepWrite {
	text: string;
	duration_seconds: number | null;
}

export interface RecipeWrite {
	title: string;
	description: string | null;
	servings: number;
	tags: string[];
	ingredients: RecipeIngredientWrite[];
	steps: RecipeStepWrite[];
}

export interface ImageUploadResult {
	image_path: string;
	image_url: string;
	bytes: number;
}

/* ------------------------------------------------------ cook mode (phase 3) */

export type CookSessionStatus = 'active' | 'completed' | 'cancelled';

export type ContainerKind = 'cookware' | 'storage';

export interface ContainerProfile {
	id: number;
	name: string;
	tare_weight_g: number;
	kind: ContainerKind;
}

/** Writable tare-profile fields (SPEC.md section 9.9 settings form). */
export interface ContainerProfileWrite {
	name: string;
	tare_weight_g: number;
	kind: ContainerKind;
}

export interface CookSessionIngredient {
	id: number;
	ingredient_id: number;
	amount_g: number;
	ingredient: Ingredient;
	/** The snapshot baseline, so the UI can strike it through on a change. */
	original_amount_g: number;	/** Only set once the session is completed (per 100 g of the line). */
	contribution_per_100g: MacroValues | null;
}

export interface CookSession {
	id: number;
	recipe_id: number;
	recipe_title: string;
	status: CookSessionStatus;
	cookware_profile_id: number | null;
	raw_total_weight_g: number;
	cooked_weight_g: number | null;
	started_at: string;
	finished_at: string | null;
	ingredients: CookSessionIngredient[];
	macros: Macros;
	cooked_macros_per_100g: MacroValues | null;
	servings: number;
	recipe_total_weight_g: number;
	/** CHANGES.md C5: the factor the session was started with; 1.0 by default. */
	scale_factor: number;
	/** The recipe's steps; read-only instructions carried with the session. */
	steps: RecipeStep[];
}

/** One override in PATCH /api/cook-sessions/{id} (SPEC.md section 6.4). */
export interface CookSessionIngredientPatch {
	id: number;
	amount_g: number;
}

/** Body of PATCH /api/cook-sessions/{id}; every field is optional. */
export interface CookSessionPatch {
	status?: CookSessionStatus;
	cookware_profile_id?: number;
	ingredients?: CookSessionIngredientPatch[];
	/** Gross weight incl. the cookware; the net weight is derived server-side. */
	gross_weight_g?: number;
}

export interface HealthStatus {
	/** Always "kitchenforge"; lets the APK tell the Pi from another device. */
	app: string;
	status: string;
	version: string;
	database: string;
}

export type RecipeSort = 'newest' | 'name' | 'kcal';

/* ------------------------------------------------------ mealprep (phase 4) */

/** Storage location of a container (SPEC.md section 5). */
export type StorageLocation = 'fridge' | 'freezer';

/** One filled storage container (SPEC.md section 5). */
export interface Batch {
	id: number;
	cook_session_id: number | null;
	container_profile_id: number;
	container_name: string;
	fill_weight_g: number;
	storage: StorageLocation;
	produced_at: string;
	/** `null` when no ingredient of the dish has a shelf-life value (SPEC 6.5). */
	expires_at: string | null;
	consumed: boolean;
	recipe_id: number;
	recipe_title: string;
}

/** One row of the container split (SPEC.md section 9.6). */
export interface BatchLineWrite {
	container_profile_id: number;
	fill_weight_g: number;
	storage: StorageLocation;
}

/** Body of the batch-split save endpoints (SPEC.md sections 7 and 9.6). */
export interface BatchWrite {
	batches: BatchLineWrite[];
	/** Required for the manual arrangement (`/api/recipe-batches`). */
	recipe_id?: number;
	/** Required for the manual arrangement; the dish's cooked weight. */
	cooked_weight_g?: number;
	/** Set after the user confirmed the 🔴 freezer warning (SPEC.md section 6.5). */
	confirmed_freezer_warnings?: boolean;
}

/** Body of PATCH /api/batches/{id} (SPEC.md section 9.6). */
export interface BatchPatch {
	consumed?: boolean;
	storage?: StorageLocation;
}

/** The MHD preview of a dish before its split is saved (SPEC.md section 9.6). */
export interface BatchOverview {
	recipe_id: number;
	recipe_title: string;
	recipe_servings: number;
	cook_session_id: number | null;
	cooked_weight_g: number | null;
	fridge_expires_at: string | null;
	freezer_expires_at: string | null;
	fridge_limiting_ingredient: string | null;
	freezer_limiting_ingredient: string | null;
	freezer_blockers: string[];
	ingredients: Ingredient[];
	batches: Batch[];
}

/* ------------------------------------------------- pantry + barcode (phase 5) */

/** One ingredient currently in stock (SPEC.md section 5). */
export interface PantryItem {
	id: number;
	ingredient_id: number;
	/** Optional: "Salz ist da" is complete without an amount (SPEC §9.7). */
	quantity_g: number | null;
	/** Optional MHD (SPEC.md section 9.7). */
	expires_at: string | null;
	updated_at: string;
	ingredient: Ingredient;
}

/** Body of POST /api/pantry (SPEC.md sections 7 and 9.7). */
export interface PantryItemWrite {
	ingredient_id: number;
	quantity_g?: number | null;
	expires_at?: string | null;
}

/** One relevant ingredient a recipe is missing (SPEC.md section 6.6). */
export interface MissingIngredient {
	id: number;
	name: string;
}

/** SPEC.md section 6.6 traffic light: 🟢 green | 🟡 yellow | ⚪ white | hidden. */
export type CoverageLevel = 'green' | 'yellow' | 'white' | 'hidden';

/** The pantry coverage of one recipe (SPEC.md section 6.6). */
export interface RecipeCoverage {
	recipe_id: number;
	title: string;
	image_url: string | null;
	servings: number;
	coverage_percent: number;
	total_relevant: number;
	matched: number;
	missing: MissingIngredient[];
	level: CoverageLevel;
	/** The stocked ingredient to use up first, for the "verbraucht …" badge. */
	priority_ingredient: string | null;
}

/** An Open Food Facts lookup result (SPEC.md sections 6.7 and 9.8). */
export interface BarcodeProduct {
	barcode: string;
	product_name: string;
	kcal_per_100g: number | null;
	protein_per_100g: number | null;
	carbs_per_100g: number | null;
	fat_per_100g: number | null;
	/** "cache" when SQLite answered, "off" when Open Food Facts did. */
	source: 'cache' | 'off';
	/** Search hits only (SPEC.md section 6.7). */
	brand?: string | null;
}

/** One page of the Open Food Facts search (SPEC.md section 6.7). */
export interface FoodSearchResult {
	products: BarcodeProduct[];
	more: boolean;
}

/** IngredientWrite fields a label reading can mark "Bitte prüfen". */
export type LabelField = 'name' | 'kcal_per_100g' | 'protein_per_100g' | 'carbs_per_100g' | 'fat_per_100g';

/** Values read from a label photo (SPEC.md section 6.7); nothing is stored. */
export interface LabelReading {
	name: string | null;
	brand: string | null;
	kcal_per_100g: number | null;
	protein_per_100g: number | null;
	carbs_per_100g: number | null;
	fat_per_100g: number | null;
	per_100ml: boolean;
	uncertain: LabelField[];
	hints: string[];
}

/** Row counts reported by an export/import (SPEC.md sections 7 and 9.9). */
export interface BackupSummary {
	ingredients: number;
	recipes: number;
	tags: number;
	container_profiles: number;
	cook_sessions: number;
	batches: number;
	pantry_items: number;
	barcode_cache: number;
}

/** Answer of POST /api/import (SPEC.md sections 7 and 9.9). */
export interface ImportResult {
	summary: BackupSummary;
	missing_images: string[];
}

/** Whether a passcode protects this instance (SPEC.md section 10). */
export interface AuthStatus {
	required: boolean;
	authenticated: boolean;
}

/* AI import settings (SPEC.md section 6.8, phase 6) */

export interface AiSettings {
	base_url: string;
	model: string;
	key_set: boolean;
	key_hint: string | null;
	transcribe_base_url: string;
	transcribe_model: string;
	transcribe_key_set: boolean;
	transcribe_key_hint: string | null;
}

/** PUT body; empty or omitted fields keep the stored value. */
export interface AiSettingsWrite {
	base_url?: string;
	model?: string;
	api_key?: string;
	transcribe_base_url?: string;
	transcribe_model?: string;
	transcribe_api_key?: string;
}

export interface AiModel {
	id: string;
	name: string;
	vision: boolean | null;
}

export interface AiModelList {
	models: AiModel[];
	hint: string | null;
}

/* AI recipe import (SPEC.md section 6.8, phase 7) */

export type ImportStatus = 'matched' | 'uncertain' | 'unknown';

export interface ImportIngredient {
	name: string;
	status: ImportStatus;
	ingredient: Ingredient | null;
	amount_g: number | null;
	estimated: boolean;
	is_optional: boolean;
}

/** A draft for the editor; nothing is stored until "Speichern". */
export interface ImportDraft {
	title: string;
	description: string | null;
	servings: number;
	ingredients: ImportIngredient[];
	steps: string[];
	notes: string[];
}

/* Video import job (SPEC.md section 6.8, phase 8) */

export interface ImportJob {
	id: number;
	status: 'queued' | 'running' | 'done' | 'failed';
	error: string | null;
	draft: ImportDraft | null;
}
