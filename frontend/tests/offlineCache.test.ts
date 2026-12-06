/**
 * The APK's read-only offline cache (SPEC.md section 9.0).
 */

import assert from 'node:assert/strict';
import test from 'node:test';

import { isCacheable, readCache, writeCache } from '../src/lib/offlineCache.ts';

function memoryStore(limit = Infinity) {
	const data = new Map<string, string>();
	return {
		data,
		getItem: (key: string) => data.get(key) ?? null,
		setItem: (key: string, value: string) => {
			if (value.length > limit) throw new Error('QuotaExceededError');
			data.set(key, value);
		}
	};
}

test('only data reads are cacheable', () => {
	for (const path of ['/api/recipes', '/api/recipes/3', '/api/recipes?sort=name', '/api/pantry/match',
		'/api/batches/overview?recipe=1', '/api/ingredients', '/api/container-profiles?kind=cookware']) {
		assert.ok(isCacheable(path), path);
	}
	for (const path of ['/api/health', '/api/auth/status', '/api/ai-settings',
		'/api/recipe-import/jobs/4', '/api/recipesx', '/images/a.webp']) {
		assert.ok(!isCacheable(path), path);
	}
});

test('a written body reads back, keyed by the full URL', () => {
	const store = memoryStore();
	writeCache(store, 'http://192.168.1.20:8000/api/recipes', [{ id: 1 }]);
	assert.deepEqual(readCache(store, 'http://192.168.1.20:8000/api/recipes'), [{ id: 1 }]);
	assert.equal(readCache(store, 'http://192.168.1.21:8000/api/recipes'), undefined);
});

test('a full store or a broken entry never throws', () => {
	const store = memoryStore(5);
	writeCache(store, 'u', 'far too long for the store');
	assert.equal(readCache(store, 'u'), undefined);
	store.data.set('kitchenforge.cache:v', '{broken');
	assert.equal(readCache(store, 'v'), undefined);
});
