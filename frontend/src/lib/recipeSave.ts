/**
 * The editor's save sequence (SPEC.md section 9.3, phase 11c fix E1). Pure,
 * with the API calls injected, so `tests/recipeSave.test.ts` can prove the
 * fix: once `create` has succeeded, a failed image step never leads to a
 * second recipe; the caller keeps the returned id and saves again with it.
 */

export interface SavedRecipe {
	id: number;
	image_url: string | null;
}

export interface SaveApi<P, F, R extends SavedRecipe> {
	create(payload: P): Promise<R>;
	update(id: number, payload: P): Promise<R>;
	deleteImage(id: number): Promise<unknown>;
	uploadImage(id: number, file: F): Promise<unknown>;
}

export interface SaveInput<P, F> {
	/** null until the recipe exists on the server. */
	id: number | null;
	payload: P;
	/** A newly picked photo, if any. */
	file: F | null;
	/** The existing photo is to be removed. */
	removeImage: boolean;
}

export interface SaveResult<R> {
	recipe: R;
	/** The recipe is saved, but the photo step failed: retry it with `recipe.id`. */
	imageFailed: boolean;
	error?: unknown;
}

/**
 * Save the recipe, then the photo. An error while saving the recipe itself
 * is thrown (nothing new exists); an error in the photo step is returned,
 * because by then the recipe exists and the caller must switch to its id.
 */
export async function saveRecipe<P, F, R extends SavedRecipe>(
	api: SaveApi<P, F, R>,
	input: SaveInput<P, F>
): Promise<SaveResult<R>> {
	const recipe = input.id === null ? await api.create(input.payload) : await api.update(input.id, input.payload);
	try {
		await saveImage(api, recipe, input);
		return { recipe, imageFailed: false };
	} catch (error) {
		return { recipe, imageFailed: true, error };
	}
}

/** Only the photo step, for "Erneut versuchen" after `imageFailed`. */
export async function saveImage<P, F, R extends SavedRecipe>(
	api: SaveApi<P, F, R>,
	recipe: R,
	input: Pick<SaveInput<P, F>, 'file' | 'removeImage'>
): Promise<void> {
	if (input.removeImage && recipe.image_url) await api.deleteImage(recipe.id);
	if (input.file) await api.uploadImage(recipe.id, input.file);
}
