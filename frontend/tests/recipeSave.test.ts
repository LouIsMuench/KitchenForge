/** Phase 11c, E1: a failed photo upload after save never creates a second recipe. */

import assert from 'node:assert/strict';
import test from 'node:test';

import { saveImage, saveRecipe, type SaveApi, type SavedRecipe } from '../src/lib/recipeSave.ts';

type Payload = { title: string };

function fakeApi(uploadFailures: number) {
	const calls: string[] = [];
	let failuresLeft = uploadFailures;
	let nextId = 41;
	const api: SaveApi<Payload, string, SavedRecipe> = {
		async create() {
			calls.push('create');
			return { id: ++nextId, image_url: null };
		},
		async update(id) {
			calls.push(`update ${id}`);
			return { id, image_url: null };
		},
		async deleteImage(id) {
			calls.push(`delete-image ${id}`);
		},
		async uploadImage(id) {
			calls.push(`upload ${id}`);
			if (failuresLeft-- > 0) throw new Error('upload failed');
		}
	};
	return { api, calls };
}

test('create succeeds, upload fails: the recipe id comes back with imageFailed', async () => {
	const { api, calls } = fakeApi(1);
	const result = await saveRecipe(api, { id: null, payload: { title: 'Bowl' }, file: 'photo', removeImage: false });
	assert.equal(result.imageFailed, true);
	assert.equal(result.recipe.id, 42);
	assert.deepEqual(calls, ['create', 'upload 42']);
});

test('saving again with the returned id updates instead of creating a second recipe', async () => {
	const { api, calls } = fakeApi(1);
	const first = await saveRecipe(api, { id: null, payload: { title: 'Bowl' }, file: 'photo', removeImage: false });
	const second = await saveRecipe(api, { id: first.recipe.id, payload: { title: 'Bowl' }, file: 'photo', removeImage: false });
	assert.equal(second.imageFailed, false);
	assert.equal(calls.filter((c) => c === 'create').length, 1);
	assert.deepEqual(calls, ['create', 'upload 42', 'update 42', 'upload 42']);
});

test('retrying only the photo touches neither create nor update', async () => {
	const { api, calls } = fakeApi(1);
	const first = await saveRecipe(api, { id: null, payload: { title: 'Bowl' }, file: 'photo', removeImage: false });
	await saveImage(api, first.recipe, { file: 'photo', removeImage: false });
	assert.deepEqual(calls, ['create', 'upload 42', 'upload 42']);
});

test('an error while saving the recipe itself is thrown, nothing is returned', async () => {
	const { api } = fakeApi(0);
	api.create = async () => {
		throw new Error('offline');
	};
	await assert.rejects(saveRecipe(api, { id: null, payload: { title: 'Bowl' }, file: null, removeImage: false }), /offline/);
});

test('removing the photo only calls the endpoint when the recipe has one', async () => {
	const { api, calls } = fakeApi(0);
	api.update = async (id) => {
		calls.push(`update ${id}`);
		return { id, image_url: '/images/x.webp' };
	};
	const result = await saveRecipe(api, { id: 7, payload: { title: 'Bowl' }, file: null, removeImage: true });
	assert.equal(result.imageFailed, false);
	assert.deepEqual(calls, ['update 7', 'delete-image 7']);
});
