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

export interface HealthStatus {
	status: string;
	version: string;
	database: string;
}

export type RecipeSort = 'newest' | 'name' | 'kcal';
