/**
 * Typed API client for the phase 1 endpoints (SPEC.md section 7).
 *
 * The app is served from the same origin as the API (SPEC.md section 3), so
 * every request is a relative path. Errors are turned into `ApiError` carrying
 * the backend's German `detail` message, which the UI shows verbatim.
 */

import type {
	AiModelList,
	AiSettings,
	AiSettingsWrite,
	AuthStatus,
	BarcodeProduct,
	Batch,
	BatchOverview,
	BatchPatch,
	BatchWrite,
	ContainerKind,
	ContainerProfile,
	ContainerProfileWrite,
	CookSession,
	CookSessionPatch,
	CookSessionStatus,
	HealthStatus,
	ImageUploadResult,
	ImportDraft,
	ImportJob,
	ImportResult,
	Ingredient,
	IngredientWrite,
	LabelReading,
	PantryItem,
	PantryItemWrite,
	RecipeCoverage,
	RecipeDetail,
	RecipeSort,
	RecipeSummary,
	RecipeWrite,
	Tag
} from './types';
import { cachedFirst, dropCache, fetchOrCached, isCacheable, readCache, writeCache } from './offlineCache';
import {
	NOT_FOUND,
	drain,
	newTempId,
	overlay,
	pendingOps,
	resolveIds,
	resolvePath,
	tempIdsIn,
	type Op,
	type OpMethod,
	type SendResult
} from './outbox';
import { batchResult, ingredientResult, pantryResult, recipeResult } from './offlineWrites';
import { commitOutbox, outboxState } from './stores/outbox';
import { get } from 'svelte/store';
import {
	DeviceAiError,
	deviceChat,
	getDeviceAiSettings,
	toJpegDataUrl
} from './deviceAi';
import { apiUrl, getAddress, getServer, isNativeApp, needsServerSetup, setActiveSlot, type ServerSlot } from './server';
import { activeServer, online } from './stores/ui';

export class ApiError extends Error {
	readonly status: number;

	constructor(status: number, message: string) {
		super(message);
		this.name = 'ApiError';
		this.status = status;
	}
}

/** True when the request never reached the server (offline, SPEC.md 9.0). */
export function isOffline(error: unknown): boolean {
	return error instanceof TypeError || (error instanceof ApiError && error.status === 0);
}

/** ApiError status of a request the APK made before any server was set up. */
export const NO_SERVER = -1;

/** Default request timeout; a home-network IP that is not there never answers. */
const TIMEOUT_MS = 10_000;
/** Same as the service worker's networkTimeoutSeconds (vite.config.ts). */
const CACHED_TIMEOUT_MS = 5_000;

/** Resolve a backend path, failing early in the APK without a configured server. */
function resolveUrl(path: string): string {
	if (needsServerSetup()) {
		// Not status 0: an unconfigured APK is not "offline" (isOffline stays false).
		throw new ApiError(NO_SERVER, 'Kein Server eingestellt – bitte in den Einstellungen die IP angeben.');
	}
	// An entity created offline keeps its temp ID in pages; the Pi knows the real one.
	return apiUrl(isNativeApp() ? resolvePath(path, outboxState.idMap) : path);
}

const NOT_FOUND_MESSAGE = 'Nicht gefunden.';

/** A read as the APK shows it: server or cached body plus the pending offline writes. */
function withOverlay<T>(path: string, body: unknown): T {
	const shown = overlay(path, body, outboxState.ops);
	if (shown === NOT_FOUND || shown === undefined) throw new ApiError(404, NOT_FOUND_MESSAGE);
	return shown as T;
}

/** Both addresses lead to the same Pi, so the cache key never names the active one. */
const cacheUrl = (path: string) => apiUrl(path, getAddress('home'));

/** Reads answered since the last write; null before the first write. */
let confirmed: Set<string> | null = null;

/** After a write every cached copy may be outdated: the next read asks the Pi first. */
function invalidateReads(): void {
	confirmed = new Set();
}

/** Late answers of the address used before a switch must not set the banner. */
function onlineSetter(): (value: boolean) => void {
	const server = getServer();
	return (value) => {
		if (server === getServer()) online.set(value);
	};
}

const freshListeners = new Set<() => void>();
let freshTimer: ReturnType<typeof setTimeout> | undefined;

/** Run `reload` when the Pi had newer data than the cache showed; returns the unsubscribe. */
export function onFreshData(reload: () => void): () => void {
	freshListeners.add(reload);
	return () => freshListeners.delete(reload);
}

function announceFresh(): void {
	clearTimeout(freshTimer); // a page reads several lists: one reload for all
	freshTimer = setTimeout(() => freshListeners.forEach((reload) => reload()), 100);
}

async function request<T>(
	path: string,
	init?: RequestInit,
	timeoutMs = TIMEOUT_MS,
	networkFirst = false
): Promise<T> {
	const url = resolveUrl(path);
	const nativeRead = isNativeApp() && (init?.method ?? 'GET') === 'GET';
	const resolved = nativeRead ? resolvePath(path, outboxState.idMap) : path;
	// Created offline and not synced yet: only the outbox knows it.
	if (nativeRead && tempIdsIn({ path: resolved }).length > 0) return withOverlay<T>(resolved, undefined);
	// The APK has no service worker, so it caches data reads itself (offlineCache.ts).
	const cacheKey = nativeRead && isCacheable(path) ? cacheUrl(resolved) : null;
	// Local copy first, then the Pi (SPEC.md section 2).
	if (cacheKey && !networkFirst && (!confirmed || confirmed.has(cacheKey) || !get(online))) {
		const cached = cachedFirst(localStorage, cacheKey, () => request(path, init, timeoutMs, true), announceFresh);
		if (cached !== undefined) return withOverlay<T>(resolved, cached);
	}
	const readsBefore = confirmed;
	const result = await fetchOrCached({
		send: (wait) => fetch(url, { ...init, signal: AbortSignal.timeout(wait) }),
		store: localStorage,
		cacheKey,
		timeoutMs,
		cachedTimeoutMs: CACHED_TIMEOUT_MS,
		setOnline: onlineSetter()
	});
	if ((init?.method ?? 'GET') !== 'GET') invalidateReads();
	if (result === null) throw new ApiError(0, 'Keine Verbindung zum Server.');
	if ('cached' in result) return withOverlay<T>(resolved, result.cached);
	const { response } = result;

	if (!response.ok) {
		if (cacheKey && response.status === 404) dropCache(localStorage, cacheKey);
		throw new ApiError(response.status, await readDetail(response));
	}
	if (response.status === 204) {
		return undefined as T;
	}
	const body = (await response.json()) as T;
	// A write finished meanwhile: this answer may predate it.
	if (cacheKey && readsBefore === confirmed) {
		writeCache(localStorage, cacheKey, body);
		confirmed?.add(cacheKey);
	}
	return nativeRead ? withOverlay<T>(resolved, body) : body;
}

/* ------------------------------------------------- offline writes (stage B) */

/** The APK's view of a cacheable read, from the cache only (no network). */
function cachedRead<T>(path: string): T | undefined {
	const resolved = resolvePath(path, outboxState.idMap);
	const shown = overlay(resolved, readCache(localStorage, cacheUrl(resolved)), outboxState.ops);
	return shown === NOT_FOUND ? undefined : (shown as T | undefined);
}

/**
 * A write of an offline-capable screen (SPEC.md section 2, stage B). In the
 * browser a plain request. In the APK it goes straight to the Pi while online
 * with an empty outbox; when the Pi is not reachable (or older writes still wait)
 * it joins the outbox and the page gets `optimistic()` as the answer.
 */
async function write<T>(
	method: OpMethod,
	rawPath: string,
	rawBody: unknown,
	label: string,
	optimistic: () => { result: T; tempId?: number }
): Promise<T> {
	if (!isNativeApp()) return request<T>(rawPath, { method, ...(rawBody === undefined ? {} : json(rawBody)) });
	const path = resolvePath(rawPath, outboxState.idMap);
	const body = resolveIds(rawBody, outboxState.idMap);
	const id = crypto.randomUUID();
	if (get(online) && pendingOps(outboxState).length === 0 && tempIdsIn({ path, body }).length === 0) {
		const init = body === undefined ? {} : json(body);
		try {
			return await request<T>(
				path,
				{ ...init, method, headers: { ...init.headers, 'X-Op-Id': id } },
				CACHED_TIMEOUT_MS
			);
		} catch (error) {
			// Same op-ID in the outbox: if the Pi did apply it, the retry is a replay.
			if (!isOffline(error)) throw error;
		}
	}
	const { result, tempId } = optimistic();
	outboxState.ops.push({ id, method, path, body, tempId, result, label, status: 'pending' });
	commitOutbox();
	void syncOutbox(); // also while offline: the Pi may be back
	return result;
}

/** Aborted on an address switch: a sync still waiting for the old address would block the new one. */
let syncAbort = new AbortController();

async function sendOp(op: Op): Promise<SendResult> {
	const setOnline = onlineSetter();
	let response: Response;
	try {
		response = await fetch(apiUrl(op.path), {
			method: op.method,
			headers: { 'Content-Type': 'application/json', 'X-Op-Id': op.id },
			body: op.body === undefined ? undefined : JSON.stringify(op.body),
			// Safe to cut off: the Pi knows the op-ID when it comes again.
			signal: AbortSignal.any([AbortSignal.timeout(TIMEOUT_MS), syncAbort.signal])
		});
	} catch {
		setOnline(false);
		return null;
	} finally {
		invalidateReads();
	}
	setOnline(true);
	if (!response.ok) return { status: response.status, body: null, detail: await readDetail(response) };
	const body = response.status === 204 ? null : await response.json().catch(() => null);
	return { status: response.status, body, detail: '' };
}

let syncing: Promise<{ synced: number; failed: number; done: boolean }> | null = null;

/** Send the outbox to the Pi (APK only); one run at a time. */
export function syncOutbox(): Promise<{ synced: number; failed: number; done: boolean } | null> {
	if (!isNativeApp() || needsServerSetup() || pendingOps(outboxState).length === 0) return Promise.resolve(null);
	syncing ??= drain(outboxState, sendOp, commitOutbox)
		.then((result) => {
			if (result.synced > 0) announceFresh();
			return result;
		})
		.finally(() => (syncing = null));
	return syncing;
}

/** Put a failed change back into the queue (settings screen). */
export function retryOp(id: string): Promise<unknown> {
	for (const op of outboxState.ops) if (op.id === id) Object.assign(op, { status: 'pending', error: undefined });
	commitOutbox();
	return syncOutbox();
}

export function discardOp(id: string): void {
	outboxState.ops = outboxState.ops.filter((op) => op.id !== id);
	commitOutbox();
}

/** The temp ID → real ID map, for the layout's URL fix after a sync. */
export function resolveTempPath(path: string): string {
	return resolvePath(path, outboxState.idMap);
}

async function readDetail(response: Response): Promise<string> {
	try {
		const payload = (await response.json()) as { detail?: unknown };
		const detail = payload?.detail;
		// FastAPI's English defaults only come from routes the Pi does not have yet.
		if (detail === 'Not Found' || detail === 'Method Not Allowed') return PI_OUTDATED;
		if (typeof detail === 'string') return detail;
		if (Array.isArray(detail)) {
			// FastAPI validation errors: surface the messages, not the raw list.
			const messages = detail
				.map((item) => {
					if (item && typeof item === 'object' && 'msg' in item) {
						return String((item as { msg: unknown }).msg);
					}
					return String(item);
				})
				.filter(Boolean);
			if (messages.length > 0) return messages.join(' ');
		}
	} catch {
		// Fall through to the status text below.
	}
	return `Fehler ${response.status}`;
}

function json(body: unknown): RequestInit {
	return {
		headers: { 'Content-Type': 'application/json' },
		body: JSON.stringify(body)
	};
}

/* ------------------------------------------------------------------ health */

export function fetchHealth(): Promise<HealthStatus> {
	return request<HealthStatus>('/api/health');
}

/**
 * Probe a candidate server before the APK stores it. On a foreign Wi-Fi the
 * same IP can belong to any device, so the answer must identify itself as
 * KitchenForge (`app` in /api/health). Resolves to an error message or null.
 */
export async function checkServer(origin: string): Promise<string | null> {
	let response: Response;
	try {
		response = await fetch(`${origin}/api/health`, { signal: AbortSignal.timeout(5_000) });
	} catch {
		return 'Keine Antwort. Stimmt die IP, und ist das Handy im Heimnetz bzw. Tailscale an?';
	}
	try {
		const payload = (await response.json()) as Partial<HealthStatus>;
		if (response.ok && payload.app === 'kitchenforge') return null;
	} catch {
		// Not JSON: some other device answered.
	}
	return 'Unter dieser Adresse antwortet kein KitchenForge-Server.';
}

/**
 * Use the other address (APK). It stays chosen even when nothing answers; the
 * page keeps showing the shared cache. Resolves to an error message or null.
 */
export async function switchServer(slot: ServerSlot): Promise<string | null> {
	setActiveSlot(slot);
	activeServer.set(slot);
	syncAbort.abort();
	syncAbort = new AbortController();
	const setOnline = onlineSetter();
	const problem = await checkServer(getServer() ?? '');
	setOnline(problem === null);
	if (problem === null) announceFresh();
	return problem;
}

/* ------------------------------------------------------------- ingredients */

export function listIngredients(query?: string): Promise<Ingredient[]> {
	const search = query && query.trim() ? `?q=${encodeURIComponent(query.trim())}` : '';
	return request<Ingredient[]>(`/api/ingredients${search}`);
}

export function getIngredient(id: number): Promise<Ingredient> {
	return request<Ingredient>(`/api/ingredients/${id}`);
}

export function createIngredient(payload: IngredientWrite): Promise<Ingredient> {
	return write('POST', '/api/ingredients', payload, `Zutat „${payload.name.trim()}“ anlegen`, () => {
		const tempId = newTempId(outboxState);
		return { tempId, result: ingredientResult(tempId, payload) };
	});
}

/** An ingredient as the APK currently shows it (detail or list cache). */
function cachedIngredient(id: number): Ingredient | undefined {
	return (
		cachedRead<Ingredient>(`/api/ingredients/${id}`) ??
		cachedRead<Ingredient[]>('/api/ingredients')?.find((item) => item.id === id)
	);
}

export function updateIngredient(
	id: number,
	payload: Partial<IngredientWrite>
): Promise<Ingredient> {
	const previous = cachedIngredient(id);
	return write('PATCH', `/api/ingredients/${id}`, payload, `Zutat „${payload.name ?? previous?.name ?? id}“ ändern`, () => ({
		result: ingredientResult(id, payload, previous)
	}));
}

export function deleteIngredient(id: number): Promise<void> {
	const name = cachedIngredient(id)?.name ?? id;
	return write('DELETE', `/api/ingredients/${id}`, undefined, `Zutat „${name}“ löschen`, () => ({ result: undefined }));
}

/* -------------------------------------------------------------------- tags */

export function listTags(): Promise<Tag[]> {
	return request<Tag[]>('/api/tags');
}

export function createTag(name: string): Promise<Tag> {
	return request<Tag>('/api/tags', { method: 'POST', ...json({ name }) });
}

/* ----------------------------------------------------------------- recipes */

export interface RecipeQuery {
	q?: string;
	tags?: string[];
	sort?: RecipeSort;
}

export function listRecipes(query: RecipeQuery = {}): Promise<RecipeSummary[]> {
	const params = new URLSearchParams();
	if (query.q && query.q.trim()) params.set('q', query.q.trim());
	for (const tag of query.tags ?? []) params.append('tag', tag);
	if (query.sort) params.set('sort', query.sort);
	const search = params.toString();
	return request<RecipeSummary[]>(`/api/recipes${search ? `?${search}` : ''}`);
}

export function getRecipe(id: number): Promise<RecipeDetail> {
	return request<RecipeDetail>(`/api/recipes/${id}`);
}

/** Refresh the APK's copy of a recipe: asks the Pi and waits for it. */
export function refreshRecipe(id: number): Promise<RecipeDetail> {
	return request<RecipeDetail>(`/api/recipes/${id}`, undefined, TIMEOUT_MS, true);
}

/** A recipe as the APK shows it offline, built from the cached catalogue. */
function offlineRecipe(id: number, payload: RecipeWrite, previous?: RecipeDetail): RecipeDetail {
	const catalogue = cachedRead<Ingredient[]>('/api/ingredients') ?? [];
	return recipeResult(id, payload, catalogue, cachedRead<Tag[]>('/api/tags') ?? [], new Date(), previous);
}

export function createRecipe(payload: RecipeWrite): Promise<RecipeDetail> {
	return write('POST', '/api/recipes', payload, `Rezept „${payload.title.trim()}“ anlegen`, () => {
		const tempId = newTempId(outboxState);
		return { tempId, result: offlineRecipe(tempId, payload) };
	});
}

export function updateRecipe(id: number, payload: RecipeWrite): Promise<RecipeDetail> {
	return write('PUT', `/api/recipes/${id}`, payload, `Rezept „${payload.title.trim()}“ ändern`, () => ({
		result: offlineRecipe(id, payload, cachedRead<RecipeDetail>(`/api/recipes/${id}`))
	}));
}

export function deleteRecipe(id: number): Promise<void> {
	const title = cachedRead<RecipeDetail>(`/api/recipes/${id}`)?.title ?? id;
	return write('DELETE', `/api/recipes/${id}`, undefined, `Rezept „${title}“ löschen`, () => ({ result: undefined }));
}

export function uploadRecipeImage(id: number, file: File): Promise<ImageUploadResult> {
	const body = new FormData();
	body.append('file', file);
	// No Content-Type header: the browser must set the multipart boundary.
	return request<ImageUploadResult>(`/api/recipes/${id}/image`, {
		method: 'POST',
		body
	});
}

/**
 * Upload a recipe photo while reporting progress (SPEC.md section 9.3 asks for
 * a progress bar). `fetch` cannot report upload progress, so this one call uses
 * XMLHttpRequest; everything else goes through `request`.
 */
export function uploadRecipeImageWithProgress(
	id: number,
	file: File,
	onProgress: (percent: number) => void
): Promise<ImageUploadResult> {
	return new Promise((resolve, reject) => {
		const body = new FormData();
		body.append('file', file);

		let url: string;
		try {
			url = resolveUrl(`/api/recipes/${id}/image`);
		} catch (error) {
			reject(error);
			return;
		}
		const xhr = new XMLHttpRequest();
		xhr.open('POST', url);
		xhr.responseType = 'json';

		xhr.upload.onprogress = (event) => {
			if (event.lengthComputable) {
				onProgress(Math.round((event.loaded / event.total) * 100));
			}
		};
		xhr.onload = () => {
			invalidateReads();
			const payload = (xhr.response ?? null) as ImageUploadResult | { detail?: unknown } | null;
			if (xhr.status >= 200 && xhr.status < 300 && payload) {
				onProgress(100);
				resolve(payload as ImageUploadResult);
				return;
			}
			const detail = payload && typeof payload === 'object' && 'detail' in payload ? payload.detail : null;
			const message =
				typeof detail === 'string'
					? detail
					: `Bild-Upload fehlgeschlagen (${xhr.status}).`;
			reject(new ApiError(xhr.status, message));
		};
		xhr.onerror = () => reject(new ApiError(0, 'Keine Verbindung zum Server.'));
		xhr.send(body);
	});
}

export function deleteRecipeImage(id: number): Promise<RecipeDetail> {
	return request<RecipeDetail>(`/api/recipes/${id}/image`, { method: 'DELETE' });
}

/* ------------------------------------------------------------ cook mode */

export function startCookSession(recipeId: number, scaleFactor = 1.0): Promise<CookSession> {
	// CHANGES.md C5: the servings factor the detail page is showing travels
	// along, so the snapshot starts with the scaled amounts.
	return request<CookSession>(`/api/recipes/${recipeId}/cook-sessions`, {
		method: 'POST',
		...(scaleFactor === 1.0 ? {} : json({ scale_factor: scaleFactor }))
	});
}

export function getCookSession(sessionId: number): Promise<CookSession> {
	return request<CookSession>(`/api/cook-sessions/${sessionId}`);
}

/** Cook sessions, newest first — the mealprep source picker (SPEC.md 9.6). */
export function listCookSessions(status?: CookSessionStatus): Promise<CookSession[]> {
	const search = status ? `?status_filter=${status}` : '';
	return request<CookSession[]>(`/api/cook-sessions${search}`);
}

export function updateCookSession(
	sessionId: number,
	payload: CookSessionPatch
): Promise<CookSession> {
	return request<CookSession>(`/api/cook-sessions/${sessionId}`, {
		method: 'PATCH',
		...json(payload)
	});
}

export function listContainerProfiles(kind?: ContainerKind): Promise<ContainerProfile[]> {
	const search = kind ? `?kind=${kind}` : '';
	return request<ContainerProfile[]>(`/api/container-profiles${search}`);
}

/* -------------------------------------------------------- tare profiles */

export function createContainerProfile(
	payload: ContainerProfileWrite
): Promise<ContainerProfile> {
	return request<ContainerProfile>('/api/container-profiles', {
		method: 'POST',
		...json(payload)
	});
}

export function updateContainerProfile(
	id: number,
	payload: Partial<ContainerProfileWrite>
): Promise<ContainerProfile> {
	return request<ContainerProfile>(`/api/container-profiles/${id}`, {
		method: 'PATCH',
		...json(payload)
	});
}

export function deleteContainerProfile(id: number): Promise<void> {
	return request<void>(`/api/container-profiles/${id}`, { method: 'DELETE' });
}

/* -------------------------------------------------------------- mealprep */

/**
 * The MHD preview of a dish (SPEC.md section 9.6). A cook session is preferred
 * over a recipe because it carries the actual dish's ingredients and its end
 * weight; the manual arrangement passes a recipe and a typed weight instead.
 */
export function getBatchOverview(params: {
	sessionId?: number;
	recipeId?: number;
	cookedWeightG?: number;
}): Promise<BatchOverview> {
	const search = new URLSearchParams();
	if (params.sessionId !== undefined) search.set('session_id', String(params.sessionId));
	if (params.recipeId !== undefined) search.set('recipe_id', String(params.recipeId));
	if (params.cookedWeightG !== undefined) {
		search.set('cooked_weight_g', String(params.cookedWeightG));
	}
	return request<BatchOverview>(`/api/batches/overview?${search.toString()}`);
}

// TODO(ANNahme): "Einräumen" (the two saves below) stays online-only in the
// APK; stage B covers the inventory's "verbraucht"/delete only.

/** Save a cook session's container split; replaces the previous one. */
export function saveSessionBatches(
	sessionId: number,
	payload: BatchWrite
): Promise<Batch[]> {
	return request<Batch[]>(`/api/cook-sessions/${sessionId}/batches`, {
		method: 'POST',
		...json(payload)
	});
}

/** Arrange mealprep manually: recipe + weight, no session (SPEC.md section 9.6). */
export function saveManualBatches(payload: BatchWrite): Promise<Batch[]> {
	return request<Batch[]>('/api/recipe-batches', { method: 'POST', ...json(payload) });
}

/** The inventory, sorted by `expires_at` ascending (SPEC.md section 7). */
export function listBatches(includeConsumed = false): Promise<Batch[]> {
	const search = includeConsumed ? '?include_consumed=true' : '';
	return request<Batch[]>(`/api/batches${search}`);
}

function cachedBatch(id: number): Batch | undefined {
	const find = (path: string) => cachedRead<Batch[]>(path)?.find((batch) => batch.id === id);
	// A batch consumed offline is hidden by the overlay: its pending op still has
	// the whole row (the undo of "verbraucht" needs it), else the server copy.
	const pending = outboxState.ops.findLast(
		(op) => op.status === 'pending' && op.path === `/api/batches/${id}` && op.result
	)?.result as Batch | undefined;
	const server = (readCache(localStorage, cacheUrl('/api/batches')) as Batch[] | undefined)?.find((batch) => batch.id === id);
	return find('/api/batches') ?? find('/api/batches?include_consumed=true') ?? pending ?? server;
}

export function updateBatch(id: number, payload: BatchPatch): Promise<Batch> {
	const previous = cachedBatch(id);
	const what = payload.consumed === false ? 'zurücklegen' : payload.consumed ? 'als verbraucht markieren' : 'umlagern';
	return write('PATCH', `/api/batches/${id}`, payload, `„${previous?.recipe_title ?? id}“ ${what}`, () => {
		// Without a cached copy the page only needs the changed fields back.
		if (!previous) return { result: { id, ...payload } as Batch };
		const dish = cachedRead<RecipeDetail>(`/api/recipes/${previous.recipe_id}`);
		return { result: batchResult(previous, payload, dish ? dish.ingredients.map((line) => line.ingredient) : null) };
	});
}

export function deleteBatch(id: number): Promise<void> {
	const title = cachedBatch(id)?.recipe_title ?? id;
	return write('DELETE', `/api/batches/${id}`, undefined, `„${title}“ aus dem Inventar löschen`, () => ({ result: undefined }));
}

/* ----------------------------------------------------------------- pantry */

/** The stocked ingredients, soonest expiry first (SPEC.md sections 7, 9.7). */
export function listPantry(): Promise<PantryItem[]> {
	return request<PantryItem[]>('/api/pantry');
}

/**
 * Put an ingredient in the pantry or update it (SPEC.md sections 7, 9.7).
 * The backend upserts on `ingredient_id`, so this serves create and edit.
 */
export function savePantryItem(payload: PantryItemWrite): Promise<PantryItem> {
	const existing = cachedRead<PantryItem[]>('/api/pantry')?.find((item) => item.ingredient_id === payload.ingredient_id);
	const ingredient = cachedIngredient(payload.ingredient_id) ?? existing?.ingredient;
	return write('POST', '/api/pantry', payload, `Vorrat „${ingredient?.name ?? payload.ingredient_id}“ speichern`, () => {
		// The POST upserts on the ingredient: an entry already there keeps its ID.
		const tempId = existing ? undefined : newTempId(outboxState);
		const result = pantryResult(
			existing?.id ?? (tempId as number),
			payload,
			ingredient ?? ingredientResult(payload.ingredient_id, { name: 'Zutat' }),
			new Date()
		);
		return { tempId, result };
	});
}

export function deletePantryItem(id: number): Promise<void> {
	const name = cachedRead<PantryItem[]>('/api/pantry')?.find((item) => item.id === id)?.ingredient.name ?? id;
	return write('DELETE', `/api/pantry/${id}`, undefined, `Vorrat „${name}“ löschen`, () => ({ result: undefined }));
}

/** All recipes ranked by pantry coverage (SPEC.md section 6.6). */
export function matchRecipes(): Promise<RecipeCoverage[]> {
	return request<RecipeCoverage[]>('/api/pantry/match');
}

/* ---------------------------------------------------------------- barcode */

/**
 * Look up a scanned barcode (SPEC.md sections 6.7, 9.8). A miss — unknown
 * product or an unreachable Open Food Facts — comes back as a 404 `ApiError`,
 * which the scanner UI turns into its "Manuell anlegen" offer.
 */
export function lookupBarcode(code: string): Promise<BarcodeProduct> {
	return request<BarcodeProduct>(`/api/barcode/${encodeURIComponent(code)}`);
}

/** Read nutrition values from a label photo (table first, optional front). */
export function readLabel(photos: Blob[]): Promise<LabelReading> {
	if (isNativeApp()) {
		// Same framing text as services/label_import.read_label.
		const text =
			photos.length > 1
				? 'Foto 1 zeigt die Nährwerttabelle, Foto 2 die Vorderseite. Lies das Etikett.'
				: 'Das Foto zeigt die Nährwerttabelle. Lies das Etikett.';
		return askOnDevice('label', [{ type: 'text', text }], photos, '/api/label-import/answer');
	}
	const body = new FormData();
	photos.forEach((photo, index) => body.append('images', photo, `label-${index}.jpg`));
	// The model may take up to 90 s; longer here, or the banner would say offline.
	return request<LabelReading>('/api/label-import', { method: 'POST', body }, 120_000);
}

/* ----------------------------------------------------------------- backup */

/**
 * The download URL of the full JSON dump (SPEC.md sections 7, 9.9). In the
 * APK it points at the configured server; apk/'s BackupDownloadPlugin catches
 * that navigation and saves the file via Android's DownloadManager.
 */
export function exportUrl(): string {
	return resolveUrl('/api/export');
}

/** Replace all data with an uploaded dump (SPEC.md sections 7, 9.9). */
export async function importBackup(file: File): Promise<ImportResult> {
	const body = new FormData();
	body.append('file', file);
	// A whole-database import can take a while on the Pi.
	return request<ImportResult>('/api/import', { method: 'POST', body }, 120_000);
}

/* ------------------------------------------------------------------- auth */

export function fetchAuthStatus(): Promise<AuthStatus> {
	return request<AuthStatus>('/api/auth/status');
}

export function login(passcode: string): Promise<AuthStatus> {
	return request<AuthStatus>('/api/auth/login', {
		method: 'POST',
		...json({ passcode })
	});
}

export function logout(): Promise<AuthStatus> {
	return request<AuthStatus>('/api/auth/logout', { method: 'POST' });
}

/* ------------------------------------------------------- AI import settings */

/** The Pi's own settings (browser AI, and the video import in the APK). */
export function getPiAiSettings(): Promise<AiSettings> {
	return request<AiSettings>('/api/ai-settings');
}

/**
 * The settings that gate the AI features. In the APK the phone calls the
 * model itself (lib/deviceAi.ts), so the key comes from the phone; only the
 * transcription fields (video import, on the Pi) come from the Pi.
 */
export async function getAiSettings(): Promise<AiSettings> {
	if (!isNativeApp()) return getPiAiSettings();
	return viaDevice(async () => {
		const device = await getDeviceAiSettings();
		const pi = await getPiAiSettings().catch(() => null);
		return {
			transcribe_base_url: pi?.transcribe_base_url ?? '',
			transcribe_model: pi?.transcribe_model ?? '',
			transcribe_key_set: pi?.transcribe_key_set ?? false,
			transcribe_key_hint: pi?.transcribe_key_hint ?? null,
			...device
		};
	});
}

const PI_OUTDATED = 'Der Pi kennt diese Funktion noch nicht – bitte KitchenForge auf dem Pi aktualisieren.';

/** Device errors and a Pi without the answer endpoints become `ApiError`s. */
async function viaDevice<T>(work: () => Promise<T>): Promise<T> {
	try {
		return await work();
	} catch (e) {
		if (e instanceof DeviceAiError) throw new ApiError(e.status, e.message);
		if (e instanceof ApiError && e.status === 404) throw new ApiError(404, PI_OUTDATED);
		throw e;
	}
}

interface AiPrompt {
	prompt: string;
	response_format: object;
	max_tokens: number;
}

/** APK: prompt from the Pi, model call from the phone, parsing on the Pi. */
async function askOnDevice<T>(
	kind: 'label' | 'recipe',
	parts: object[],
	photos: Blob[],
	answerPath: string
): Promise<T> {
	return viaDevice(async () => {
		const prompts = await request<Record<'label' | 'recipe', AiPrompt>>('/api/ai-settings/prompts');
		const spec = prompts[kind];
		const images = await Promise.all(
			photos.map(async (photo) => {
				try {
					return { type: 'image_url', image_url: { url: await toJpegDataUrl(photo) } };
				} catch {
					throw new DeviceAiError(422, 'Ein Bild konnte nicht gelesen werden.');
				}
			})
		);
		const content = [{ type: 'text', text: spec.prompt }, ...parts, ...images];
		const answer = await deviceChat(content, spec.max_tokens, spec.response_format);
		return request<T>(answerPath, { method: 'POST', ...json({ answer }) });
	});
}

export function saveAiSettings(payload: AiSettingsWrite): Promise<AiSettings> {
	return request<AiSettings>('/api/ai-settings', { method: 'PUT', ...json(payload) });
}

export function deleteAiSettings(): Promise<void> {
	return request<void>('/api/ai-settings', { method: 'DELETE' });
}

/** Search the provider's model list (SPEC.md section 6.8). */
export function searchAiModels(query: string): Promise<AiModelList> {
	const search = query.trim() ? `?q=${encodeURIComponent(query.trim())}` : '';
	return request<AiModelList>(`/api/ai-settings/models${search}`, undefined, 30_000);
}

/** The backend waits up to 90 s for the provider, so this one waits longer. */
export function testAiSettings(): Promise<{ ok: boolean; message: string }> {
	return request('/api/ai-settings/test', { method: 'POST' }, 100_000);
}

/**
 * AI recipe import (SPEC.md section 6.8): images and/or text → editor draft.
 * Writes nothing. The provider may take up to 90 s, hence the 120 s timeout.
 */
export function importRecipeDraft(images: File[], text: string): Promise<ImportDraft> {
	if (isNativeApp()) {
		if (text.length > 20_000) {
			return Promise.reject(new ApiError(422, 'Der Text darf höchstens 20 000 Zeichen lang sein.'));
		}
		// Same framing text as services/recipe_import.request_draft.
		const parts = text ? [{ type: 'text', text: `Rezepttext / Beschreibung:
${text}` }] : [];
		return askOnDevice('recipe', parts, images, '/api/recipe-import/answer');
	}
	const body = new FormData();
	for (const image of images) body.append('images', image);
	body.append('text', text);
	return request<ImportDraft>('/api/recipe-import', { method: 'POST', body }, 120_000);
}

/** Phase 8: upload a screen recording (≤ 100 MB) and start an import job. */
export function startVideoImport(video: File, images: File[], text: string): Promise<{ job_id: number }> {
	const body = new FormData();
	body.append('video', video);
	for (const image of images) body.append('images', image);
	body.append('text', text);
	// 100 MB through a home network can take minutes.
	return request('/api/recipe-import/video', { method: 'POST', body }, 300_000);
}

export function getImportJob(id: number): Promise<ImportJob> {
	return request<ImportJob>(`/api/recipe-import/jobs/${id}`);
}
