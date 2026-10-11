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

export interface CookSessionIngredient {
	id: number;
	ingredient_id: number;
	amount_g: number;
	ingredient: Ingredient;
	/** The recipe's saved amount, so the UI can strike it through on a change. */
	original_amount_g: number;
	/** Only set once the session is completed (per 100 g of the line). */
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
	status: string;
	version: string;
	database: string;
}

export type RecipeSort = 'newest' | 'name' | 'kcal';
