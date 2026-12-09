/**
 * Mealprep inventory groups and order (phase 11d, M5), lib/mhd.ts.
 */

import assert from 'node:assert/strict';
import test from 'node:test';

import { expiryStatus, groupInventory, sortInventory } from '../src/lib/mhd.ts';

const today = new Date(2026, 11, 9);
const row = (id: number, storage: 'fridge' | 'freezer', expires_at: string | null) => ({ id, storage, expires_at });

test('rows land in exactly one group, in a fixed group order, empty groups left out', () => {
	const groups = groupInventory(
		[
			row(1, 'fridge', '2026-12-07'), // expired
			row(2, 'freezer', '2026-12-08'), // expired, freezer too
			row(3, 'fridge', '2026-12-11'), // within two days
			row(4, 'freezer', '2027-03-01'),
			row(5, 'fridge', '2026-12-20'),
			row(6, 'fridge', null) // unknown stays with its storage
		],
		today
	);
	assert.deepEqual(
		groups.map((g) => [g.key, g.title, g.items.map((i) => i.id)]),
		[
			['expired', 'Abgelaufen', [1, 2]],
			['soon', 'Bald fällig', [3]],
			['fridge', 'Kühlschrank', [5, 6]],
			['freezer', 'Tiefkühler', [4]]
		]
	);
	assert.deepEqual(groupInventory([row(9, 'freezer', '2027-01-01')], today).map((g) => g.key), ['freezer']);
	assert.deepEqual(groupInventory([], today), []);
});

test('sortInventory matches GET /api/batches: date ascending, unknown last, then id', () => {
	const sorted = sortInventory([
		row(3, 'fridge', null),
		row(2, 'fridge', '2026-12-12'),
		row(1, 'fridge', '2026-12-12'),
		row(4, 'freezer', '2026-12-10')
	]);
	assert.deepEqual(
		sorted.map((r) => r.id),
		[4, 1, 2, 3]
	);
});

test('every expiry level has an icon and a token colour', () => {
	assert.deepEqual(expiryStatus('red'), { icon: 'error', tone: 'text-danger' });
	assert.deepEqual(expiryStatus('amber'), { icon: 'warning', tone: 'text-warning' });
	assert.deepEqual(expiryStatus('green'), { icon: 'check_circle', tone: 'text-success' });
	assert.deepEqual(expiryStatus('unknown'), { icon: 'info', tone: 'text-text-2' });
});
