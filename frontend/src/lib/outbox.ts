/**
 * Offline writes of the Android APK (SPEC.md section 2, stage B).
 *
 * A write the Pi cannot take right now becomes an op in an ordered outbox in
 * localStorage. Each op carries a client op-ID (`X-Op-Id`), which the backend
 * deduplicates, so sending it again after a lost answer is harmless. Entities
 * created offline get negative temp IDs; once the Pi answers with the real ID,
 * `idMap` translates every later path and body. Until then reads show the
 * cached server data with the pending ops laid over it (`overlay`).
 *
 * TODO(ANNahme): conflict rule is last write wins in the order the writes
 * reach the Pi, no versions: offline edits overwrite what changed on the Pi
 * meanwhile. Kept free of browser globals so Node tests can load it.
 */

import type { KeyValueStore } from './offlineCache.ts';

export type OpMethod = 'POST' | 'PUT' | 'PATCH' | 'DELETE';

export interface Op {
	/** Client op-ID, sent as `X-Op-Id`. */
	id: string;
	method: OpMethod;
	/** API path; may still contain temp IDs (negative numbers). */
	path: string;
	body?: unknown;
	/** The temp ID this op creates (a POST of a new entity). */
	tempId?: number;
	/** The entity as the app shows it until the Pi answers; null for deletes. */
	result: unknown;
	/** German description for the list of failed changes. */
	label: string;
	status: 'pending' | 'failed';
	error?: string;
}

export interface OutboxState {
	ops: Op[];
	/** Temp ID → real ID, kept so pages still holding a temp ID keep working. */
	idMap: Record<string, number>;
	/** Next temp ID; never reused, since `idMap` remembers the old ones. */
	nextTemp: number;
}

const KEY = 'kitchenforge.outbox';

export function emptyState(): OutboxState {
	return { ops: [], idMap: {}, nextTemp: -1 };
}

export function loadOutbox(store: KeyValueStore): OutboxState {
	try {
		const raw = JSON.parse(store.getItem(KEY) ?? 'null') as OutboxState | null;
		if (raw && Array.isArray(raw.ops) && typeof raw.nextTemp === 'number') return { ...emptyState(), ...raw };
	} catch {
		// A broken entry starts over; it can only come from a manual edit.
	}
	return emptyState();
}

export function saveOutbox(store: KeyValueStore, state: OutboxState): void {
	store.setItem(KEY, JSON.stringify(state));
}

export function newTempId(state: OutboxState): number {
	return state.nextTemp--;
}

export const pendingOps = (state: OutboxState) => state.ops.filter((op) => op.status === 'pending');
export const failedOps = (state: OutboxState) => state.ops.filter((op) => op.status === 'failed');

/* ------------------------------------------------------------- temp IDs */

const PATH_ID = /\/(-\d+)(?=\/|\?|$)/g;
const isIdKey = (key: string) => key === 'id' || key.endsWith('_id');

/** Replace mapped temp IDs in a path (`/api/recipes/-1` → `/api/recipes/42`). */
export function resolvePath(path: string, idMap: Record<string, number>): string {
	return path.replace(PATH_ID, (whole, id: string) => (id in idMap ? `/${idMap[id]}` : whole));
}

/** Replace mapped temp IDs in `id` / `*_id` fields, at any depth. */
export function resolveIds<T>(value: T, idMap: Record<string, number>): T {
	if (Array.isArray(value)) return value.map((item) => resolveIds(item, idMap)) as T;
	if (value === null || typeof value !== 'object') return value;
	const out: Record<string, unknown> = {};
	for (const [key, item] of Object.entries(value)) {
		out[key] =
			isIdKey(key) && typeof item === 'number' && item < 0 && String(item) in idMap
				? idMap[String(item)]
				: resolveIds(item, idMap);
	}
	return out as T;
}

/** Temp IDs an op still refers to (path and body; not its own result). */
export function tempIdsIn(op: Pick<Op, 'path' | 'body'>): number[] {
	const found = [...op.path.matchAll(PATH_ID)].map((match) => Number(match[1]));
	const walk = (value: unknown): void => {
		if (Array.isArray(value)) value.forEach(walk);
		else if (value !== null && typeof value === 'object') {
			for (const [key, item] of Object.entries(value)) {
				if (isIdKey(key) && typeof item === 'number' && item < 0) found.push(item);
				else walk(item);
			}
		}
	};
	walk(op.body);
	return found;
}

/* ----------------------------------------------------------------- sync */

/** What `send` reports: an answer of the Pi, or `null` when it is not reachable. */
export type SendResult = { status: number; body: unknown; detail: string } | null;

export const ORPHAN = 'Hängt an einer Änderung, die nicht übernommen wurde.';

/**
 * Send the pending ops in order. Stops at the first op the Pi does not answer
 * (no connection, timeout, 5xx), so the order holds; a 4xx marks that op
 * failed and goes on. A DELETE answered 404 is done (deleted elsewhere).
 * `persist` runs after every step, so a closed app loses nothing.
 * Returns how many ops went through and whether the queue is empty.
 */
export async function drain(
	state: OutboxState,
	send: (op: Op) => Promise<SendResult>,
	persist: () => void
): Promise<{ synced: number; failed: number; done: boolean }> {
	let synced = 0;
	let failed = 0;
	for (;;) {
		const op = state.ops.find((item) => item.status === 'pending');
		if (!op) return { synced, failed, done: true };
		op.path = resolvePath(op.path, state.idMap);
		op.body = resolveIds(op.body, state.idMap);
		if (tempIdsIn(op).length > 0) {
			// Its create failed or was discarded: the Pi never heard of that ID.
			Object.assign(op, { status: 'failed', error: ORPHAN });
			failed++;
			persist();
			continue;
		}
		const answer = await send(op);
		if (answer === null || answer.status >= 500) {
			persist();
			return { synced, failed, done: false };
		}
		// TODO(ANNahme): a DELETE answered 404 is done: it was deleted elsewhere.
		if (answer.status < 300 || (op.method === 'DELETE' && answer.status === 404)) {
			state.ops = state.ops.filter((item) => item !== op);
			const realId = (answer.body as { id?: unknown } | null)?.id;
			if (op.tempId !== undefined && typeof realId === 'number') {
				state.idMap[String(op.tempId)] = realId;
				for (const rest of state.ops) {
					rest.path = resolvePath(rest.path, state.idMap);
					rest.body = resolveIds(rest.body, state.idMap);
					rest.result = resolveIds(rest.result, state.idMap);
				}
			}
			synced++;
		} else {
			Object.assign(op, { status: 'failed', error: answer.detail });
			failed++;
		}
		persist();
	}
}

/* -------------------------------------------------------------- overlay */

// The reads an op can change; everything else (tags, coverage, overviews)
// stays at the last server state until the sync.
const ENTITY = /^\/api\/(ingredients|recipes|pantry|batches)(?:\/(-?\d+))?(?:\?(.*))?$/;

export const NOT_FOUND = Symbol('not found');

type Row = { id: number; ingredient_id?: number; name?: string; title?: string; consumed?: boolean };

/**
 * A read as the app should show it: the server (or cached) body with every
 * pending op laid over it. A detail an op deleted comes back as NOT_FOUND;
 * `base` undefined means the server has no copy (an entity created offline).
 */
export function overlay(path: string, base: unknown, ops: Op[]): unknown {
	const read = ENTITY.exec(path);
	if (!read) return base;
	const [, kind, readId, query = ''] = read;
	const params = new URLSearchParams(query);
	let body = base;
	for (const op of ops) {
		if (op.status !== 'pending') continue;
		const target = ENTITY.exec(op.path);
		if (!target) continue;
		const [, opKind, opId] = target;
		const result = op.result as Row | null;
		const id = opId !== undefined ? Number(opId) : result?.id;
		// An ingredient's pantry entry goes with it (backend: routers/ingredients.py).
		if (kind === 'pantry' && opKind === 'ingredients' && op.method === 'DELETE' && Array.isArray(body)) {
			body = (body as Row[]).filter((row) => row.ingredient_id !== id);
			continue;
		}
		if (opKind !== kind) continue;
		if (readId !== undefined) {
			if (Number(readId) !== id) continue;
			body = op.method === 'DELETE' ? NOT_FOUND : result;
			continue;
		}
		if (!Array.isArray(body)) continue;
		let rows = (body as Row[]).filter((row) => row.id !== id);
		const replaced = rows.length < body.length;
		if (op.method !== 'DELETE' && result) {
			// The pantry upserts on the ingredient (POST /api/pantry).
			rows = rows.filter((row) => kind !== 'pantry' || row.ingredient_id !== result.ingredient_id);
			const hidden = kind === 'batches' && result.consumed && params.get('include_consumed') !== 'true';
			if (!hidden && (replaced || matchesSearch(result, params.get('q')))) {
				const at = (body as Row[]).findIndex((row) => row.id === id);
				rows.splice(at < 0 ? rows.length : at, 0, result);
			}
		}
		body = rows;
	}
	return body;
}

// TODO(ANNahme) / shortcut: only the text search is applied to new rows; tag
// filters and the sort order show them at the end until the sync. Upgrade if
// that confuses.
function matchesSearch(row: Row, q: string | null): boolean {
	if (!q) return true;
	return (row.name ?? row.title ?? '').toLowerCase().includes(q.toLowerCase());
}
