/**
 * Open Food Facts search retry and the form pre-fill (SPEC.md section 6.7).
 */

import assert from 'node:assert/strict';
import test from 'node:test';

import { labelDraft, nameWithBrand, productDraft, withRetry } from '../src/lib/foodSearch.ts';

const busy = Object.assign(new Error('busy'), { status: 503 });
const retryable = (error: unknown) => (error as { status?: number }).status === 503;

test('a busy search is retried after 0.8 s and 3.2 s, then fails', async () => {
	const waits: number[] = [];
	const retries: number[] = [];
	let tries = 0;
	await assert.rejects(
		withRetry(async () => {
			tries++;
			throw busy;
		}, retryable, { wait: async (ms) => void waits.push(ms), onRetry: (n) => retries.push(n) }),
		busy
	);
	assert.equal(tries, 3);
	assert.deepEqual(waits, [800, 3200]);
	assert.deepEqual(retries, [1, 2]);
});

test('a second try that works wins; other errors are not retried', async () => {
	let tries = 0;
	const value = await withRetry(
		async () => {
			if (++tries === 1) throw busy;
			return 'ok';
		},
		retryable,
		{ wait: async () => undefined }
	);
	assert.equal(value, 'ok');

	tries = 0;
	const offline = Object.assign(new Error('offline'), { status: 0 });
	await assert.rejects(withRetry(async () => { tries++; throw offline; }, retryable), offline);
	assert.equal(tries, 1);
});

test('the brand goes into the name once', () => {
	assert.equal(nameWithBrand(' Skyr Natur ', 'Arla'), 'Skyr Natur (Arla)');
	assert.equal(nameWithBrand('Arla Skyr', 'arla'), 'Arla Skyr');
	assert.equal(nameWithBrand('Skyr', null), 'Skyr');
});

test('a search hit fills every nutrition field, missing ones with 0 and flagged', () => {
	assert.deepEqual(
		productDraft({ barcode: '4001', product_name: 'Skyr', brand: 'Arla', kcal_per_100g: 63,
			protein_per_100g: 11, carbs_per_100g: null, fat_per_100g: 0.2, source: 'off' }),
		{
			values: { name: 'Skyr (Arla)', kcal_per_100g: 63, protein_per_100g: 11, carbs_per_100g: 0,
				fat_per_100g: 0.2, barcode: '4001' },
			missing: ['carbs_per_100g']
		}
	);
});

test('a label reading only sets what was read', () => {
	assert.deepEqual(
		labelDraft({ name: null, brand: 'Arla', kcal_per_100g: 63, protein_per_100g: null,
			carbs_per_100g: 4, fat_per_100g: 0, per_100ml: false, uncertain: [], hints: [] }),
		{ kcal_per_100g: 63, carbs_per_100g: 4, fat_per_100g: 0 }
	);
});
