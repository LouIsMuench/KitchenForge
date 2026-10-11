/**
 * Typed API client for the phase 1 endpoints (SPEC.md section 7).
 *
 * The app is served from the same origin as the API (SPEC.md section 3), so
 * every request is a relative path. Errors are turned into `ApiError` carrying
 * the backend's German `detail` message, which the UI shows verbatim.
 */

import type {
	ContainerKind,
	ContainerProfile,
	CookSession,
	CookSessionPatch,
	HealthStatus,
	ImageUploadResult,
	Ingredient,
	IngredientWrite,
	RecipeDetail,
	RecipeSort,
	RecipeSummary,
	RecipeWrite,
	Tag
} from './types';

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

async function request<T>(path: string, init?: RequestInit): Promise<T> {
	let response: Response;
	try {
		response = await fetch(path, init);
	} catch {
		// fetch rejects with a TypeError when there is no connection at all.
		throw new ApiError(0, 'Keine Verbindung zum Server.');
	}

	if (!response.ok) {
		throw new ApiError(response.status, await readDetail(response));
	}
	if (response.status === 204) {
		return undefined as T;
	}
	return (await response.json()) as T;
}

async function readDetail(response: Response): Promise<string> {
	try {
		const payload = (await response.json()) as { detail?: unknown };
		const detail = payload?.detail;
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

/* ------------------------------------------------------------- ingredients */

export function listIngredients(query?: string): Promise<Ingredient[]> {
	const search = query && query.trim() ? `?q=${encodeURIComponent(query.trim())}` : '';
	return request<Ingredient[]>(`/api/ingredients${search}`);
}

export function getIngredient(id: number): Promise<Ingredient> {
	return request<Ingredient>(`/api/ingredients/${id}`);
}

export function createIngredient(payload: IngredientWrite): Promise<Ingredient> {
	return request<Ingredient>('/api/ingredients', {
		method: 'POST',
		...json(payload)
	});
}

export function updateIngredient(
	id: number,
	payload: Partial<IngredientWrite>
): Promise<Ingredient> {
	return request<Ingredient>(`/api/ingredients/${id}`, {
		method: 'PATCH',
		...json(payload)
	});
}

export function deleteIngredient(id: number): Promise<void> {
	return request<void>(`/api/ingredients/${id}`, { method: 'DELETE' });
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

export function createRecipe(payload: RecipeWrite): Promise<RecipeDetail> {
	return request<RecipeDetail>('/api/recipes', { method: 'POST', ...json(payload) });
}

export function updateRecipe(id: number, payload: RecipeWrite): Promise<RecipeDetail> {
	return request<RecipeDetail>(`/api/recipes/${id}`, { method: 'PUT', ...json(payload) });
}

export function deleteRecipe(id: number): Promise<void> {
	return request<void>(`/api/recipes/${id}`, { method: 'DELETE' });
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

		const xhr = new XMLHttpRequest();
		xhr.open('POST', `/api/recipes/${id}/image`);
		xhr.responseType = 'json';

		xhr.upload.onprogress = (event) => {
			if (event.lengthComputable) {
				onProgress(Math.round((event.loaded / event.total) * 100));
			}
		};
		xhr.onload = () => {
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

export function startCookSession(recipeId: number): Promise<CookSession> {
	return request<CookSession>(`/api/recipes/${recipeId}/cook-sessions`, {
		method: 'POST'
	});
}

export function getCookSession(sessionId: number): Promise<CookSession> {
	return request<CookSession>(`/api/cook-sessions/${sessionId}`);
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
