/**
 * The APK's read-only offline cache (SPEC.md section 9.0).
 */

import assert from 'node:assert/strict';
import test from 'node:test';

import { cachedFirst, dropCache, fetchOrCached, isCacheable, readCache, writeCache } from '../src/lib/offlineCache.ts';

function memoryStore(limit = Infinity) {
	const data = new Map<string, string>();
	return {
		data,
		getItem: (key: string) => data.get(key) ?? null,
		setItem: (key: string, value: string) => {
			if (value.length > limit) throw new Error('QuotaExceededError');
			data.set(key, value);
		},
		removeItem: (key: string) => void data.delete(key)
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

const URL_ = 'http://192.168.1.5:8000/api/recipes';
const down = async (): Promise<string> => {
	throw new TypeError('Failed to fetch');
};

function run(send: (ms: number) => Promise<string>, store = memoryStore(), cacheKey: string | null = URL_) {
	const online: boolean[] = [];
	const waits: number[] = [];
	const result = fetchOrCached({
		send: (ms) => (waits.push(ms), send(ms)),
		store,
		cacheKey,
		timeoutMs: 10_000,
		cachedTimeoutMs: 5_000,
		setOnline: (value) => online.push(value)
	});
	return { result, online, waits };
}

test('a reachable server answers and sets online, with the long timeout when nothing is cached', async () => {
	const { result, online, waits } = run(async () => 'fresh');
	assert.deepEqual(await result, { response: 'fresh' });
	assert.deepEqual(online, [true]);
	assert.deepEqual(waits, [10_000]);
});

test('offline with a cached copy returns it, clears online and waited only briefly', async () => {
	const store = memoryStore();
	writeCache(store, URL_, [{ id: 1 }]);
	const { result, online, waits } = run(down, store);
	assert.deepEqual(await result, { cached: [{ id: 1 }] });
	assert.deepEqual(online, [false]);
	assert.deepEqual(waits, [5_000]);
});

test('offline without a copy, or for an uncached request, is null', async () => {
	assert.equal(await run(down).result, null);
	const store = memoryStore();
	writeCache(store, URL_, [{ id: 1 }]);
	const { result, online, waits } = run(down, store, null);
	assert.equal(await result, null);
	assert.deepEqual(online, [false]);
	assert.deepEqual(waits, [10_000]);
});

test('cachedFirst answers before the Pi does and reports only a changed copy', async () => {
	const store = memoryStore();
	let changes = 0;
	const read = (refresh: () => Promise<unknown>) => cachedFirst(store, URL_, refresh, () => changes++);
	const settle = () => new Promise((resolve) => setTimeout(resolve));

	assert.equal(read(() => assert.fail('nothing cached: the caller asks the Pi itself')), undefined);

	writeCache(store, URL_, [1]);
	assert.deepEqual(read(() => new Promise(() => {})), [1]); // a Pi that never answers
	read(down);
	read(async () => writeCache(store, URL_, [1]));
	await settle();
	assert.equal(changes, 0);

	assert.deepEqual(read(async () => writeCache(store, URL_, [2])), [1]);
	await settle();
	assert.equal(changes, 1);
	assert.deepEqual(readCache(store, URL_), [2]);

	read(async () => dropCache(store, URL_)); // deleted on the Pi
	await settle();
	assert.equal(changes, 2);
});

test('a body that no longer fits drops the old copy instead of pinning it', () => {
	const store = memoryStore(5);
	writeCache(store, 'u', 1);
	writeCache(store, 'u', 'far too long for the store');
	assert.equal(readCache(store, 'u'), undefined);
});
