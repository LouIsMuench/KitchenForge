/**
 * APK only: the phone calls the AI provider itself, as openMacro does
 * (platform/ai/openaiCompatible.ts, platform/secrets.ts). The key lives in the
 * Android Keystore (apk/ SecureKeyPlugin) and never reaches the Pi; base URL
 * and model sit in localStorage. Prompts, parsing and ingredient matching stay
 * on the Pi (`/api/ai-settings/prompts`, `…/answer`), so both paths share them.
 *
 * Mirrors the Pi's rules (services/keystore.py, services/llm.py): https or
 * http to private addresses only, no redirects (the Bearer key must not follow
 * a 3xx), a changed address needs a new key, fixed German error texts.
 */

import type { AiModel, AiModelList } from './types';

export const DEFAULT_BASE_URL = 'https://openrouter.ai/api/v1';
const SETTINGS_KEY = 'kitchenforge.deviceAi';
const CHAT_TIMEOUT_MS = 90_000;
const MODELS_TIMEOUT_MS = 15_000;
const MAX_KEY_LENGTH = 500;
/** openMacro's `fitWithin`: the longer edge of a photo sent to the model. */
const MAX_IMAGE_EDGE = 1568;

export class DeviceAiError extends Error {
	readonly status: number;
	constructor(status: number, message: string) {
		super(message);
		this.status = status;
	}
}

export interface DeviceAiSettings {
	base_url: string;
	model: string;
	key_set: boolean;
	key_hint: string | null;
}

type Store = Pick<Storage, 'getItem' | 'setItem' | 'removeItem'>;
type Bridge = { nativePromise?: (plugin: string, method: string, options?: object) => Promise<unknown> };

/* -------------------------------------------------------------- the key */

function secureKey<T>(method: 'get' | 'set' | 'remove', options: object = {}): Promise<T> {
	const cap = (globalThis as { Capacitor?: Bridge }).Capacitor;
	if (!cap?.nativePromise) return Promise.reject(new DeviceAiError(500, 'Nur in der App verfügbar.'));
	return cap.nativePromise('SecureKey', method, options) as Promise<T>;
}

async function readKey(): Promise<string> {
	try {
		const { value } = await secureKey<{ value?: string | null }>('get');
		return value ?? '';
	} catch {
		throw new DeviceAiError(500, 'Der API-Key konnte auf diesem Handy nicht gelesen werden. Bitte neu eingeben.');
	}
}

/* --------------------------------------------------------- pure helpers */

/** keystore.normalise_base_url, ported. */
export function normaliseBaseUrl(value: string): string {
	const raw = value.trim().replace(/\/+$/, '');
	let url: URL;
	try {
		url = new URL(raw);
	} catch {
		throw new DeviceAiError(422, 'Bitte eine Adresse mit https:// angeben.');
	}
	if ((url.protocol !== 'https:' && url.protocol !== 'http:') || !url.hostname) {
		throw new DeviceAiError(422, 'Bitte eine Adresse mit https:// angeben.');
	}
	if (url.search || url.hash || url.username || url.password) {
		throw new DeviceAiError(422, 'Die Adresse darf keine Zugangsdaten, ? oder # enthalten.');
	}
	if (url.protocol === 'http:' && !isLocal(url.hostname)) {
		throw new DeviceAiError(422, 'http:// ist nur für lokale Adressen erlaubt, sonst https://.');
	}
	return raw;
}

function isLocal(host: string): boolean {
	if (host === 'localhost' || host === '[::1]') return true;
	const m = host.match(/^(\d+)\.(\d+)\.(\d+)\.(\d+)$/);
	if (!m) return false;
	const [a, b] = [Number(m[1]), Number(m[2])];
	return a === 10 || a === 127 || (a === 172 && b >= 16 && b <= 31) || (a === 192 && b === 168);
}

const hint = (key: string) => (key.length >= 8 ? key.slice(-4) : null);

/** llm.parse_models + filter_models: vision models first. */
export function parseModels(payload: unknown, q: string): AiModel[] {
	const data = (payload as { data?: unknown[] })?.data;
	const models: AiModel[] = [];
	for (const entry of Array.isArray(data) ? data : []) {
		const e = entry as { id?: unknown; name?: unknown; architecture?: { input_modalities?: unknown } };
		if (typeof e?.id !== 'string') continue;
		const mods = e.architecture?.input_modalities;
		models.push({
			id: e.id,
			name: typeof e.name === 'string' ? e.name : e.id,
			vision: Array.isArray(mods) ? mods.includes('image') : null
		});
	}
	const needle = q.trim().toLowerCase();
	const hits = models.filter((m) => m.id.toLowerCase().includes(needle) || m.name.toLowerCase().includes(needle));
	return hits.sort((a, b) => Number(b.vision === true) - Number(a.vision === true));
}

/** llm._call's status → German text (our 401 means the passcode, hence 502). */
export function upstreamError(status: number): DeviceAiError {
	if (status === 401 || status === 403) return new DeviceAiError(502, 'API-Key ungültig.');
	if (status === 429) return new DeviceAiError(429, 'Limit erreicht, später erneut versuchen.');
	return new DeviceAiError(502, `Anbieter antwortete mit Fehler ${status}.`);
}

/* ------------------------------------------------------------- settings */

function stored(store: Store): { base_url: string; model: string } {
	try {
		const parsed = JSON.parse(store.getItem(SETTINGS_KEY) ?? '{}');
		return {
			base_url: typeof parsed.base_url === 'string' ? parsed.base_url : DEFAULT_BASE_URL,
			model: typeof parsed.model === 'string' ? parsed.model : ''
		};
	} catch {
		return { base_url: DEFAULT_BASE_URL, model: '' };
	}
}

export async function getDeviceAiSettings(store: Store = localStorage): Promise<DeviceAiSettings> {
	const key = await readKey();
	return { ...stored(store), key_set: !!key, key_hint: hint(key) };
}

export async function saveDeviceAiSettings(
	input: { base_url?: string; model?: string; api_key?: string },
	store: Store = localStorage
): Promise<DeviceAiSettings> {
	const current = stored(store);
	const newKey = (input.api_key ?? '').trim();
	if (newKey.length > MAX_KEY_LENGTH || /\s/.test(newKey)) {
		throw new DeviceAiError(422, 'API-Key ist ungültig formatiert.');
	}
	const base = input.base_url !== undefined ? normaliseBaseUrl(input.base_url) : current.base_url;
	const oldKey = await readKey();
	if (base !== current.base_url && oldKey && !newKey) {
		// A stored key must never go to a new provider.
		throw new DeviceAiError(422, 'Bitte API-Key für den neuen Anbieter neu eingeben.');
	}
	if (newKey) {
		try {
			await secureKey('set', { value: newKey });
		} catch {
			throw new DeviceAiError(500, 'Der API-Key konnte auf diesem Handy nicht gespeichert werden.');
		}
	}
	store.setItem(SETTINGS_KEY, JSON.stringify({ base_url: base, model: (input.model ?? current.model).trim() }));
	return getDeviceAiSettings(store);
}

export async function deleteDeviceAiSettings(store: Store = localStorage): Promise<void> {
	store.removeItem(SETTINGS_KEY);
	await secureKey('remove').catch(() => undefined);
}

/* --------------------------------------------------------- the provider */

async function call(path: string, init: RequestInit, timeoutMs: number, fetchImpl: typeof fetch): Promise<unknown> {
	const { base_url } = stored(localStorage);
	const key = await readKey();
	if (!key) throw new DeviceAiError(409, 'KI-Import nicht eingerichtet.');
	let res: Response;
	try {
		res = await fetchImpl(base_url + path, {
			...init,
			redirect: 'error',
			headers: { ...(init.headers as object), Authorization: `Bearer ${key}`, Accept: 'application/json' },
			signal: AbortSignal.timeout(timeoutMs)
		});
	} catch {
		throw new DeviceAiError(504, 'Anbieter nicht erreichbar.');
	}
	let body: unknown = null;
	try {
		body = await res.json();
	} catch {
		body = null;
	}
	if (!res.ok) throw Object.assign(upstreamError(res.status), { upstream: res.status });
	if (!body || typeof body !== 'object') throw new DeviceAiError(502, 'Antwort des Modells nicht lesbar.');
	return body;
}

export async function listDeviceModels(q: string, fetchImpl: typeof fetch = fetch): Promise<AiModelList> {
	const payload = await call('/models', {}, MODELS_TIMEOUT_MS, fetchImpl);
	return { models: parseModels(payload, q), hint: null };
}

/**
 * llm.chat: one completion; with `response_format`, a provider that answers
 * 400 gets exactly one retry without it (the prompt asks for JSON anyway).
 */
export async function deviceChat(
	content: object[] | string,
	maxTokens: number,
	responseFormat?: object,
	fetchImpl: typeof fetch = fetch
): Promise<string> {
	const { model } = stored(localStorage);
	if (!model) throw new DeviceAiError(409, 'KI-Import nicht eingerichtet.');
	const body = { model, messages: [{ role: 'user', content }], max_tokens: maxTokens };
	const post = (b: object) =>
		call('/chat/completions', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(b) }, CHAT_TIMEOUT_MS, fetchImpl);
	let payload: unknown;
	try {
		payload = await post(responseFormat ? { ...body, response_format: responseFormat } : body);
	} catch (e) {
		if (!responseFormat || (e as { upstream?: number }).upstream !== 400) throw e;
		payload = await post(body);
	}
	const text = (payload as { choices?: { message?: { content?: unknown } }[] }).choices?.[0]?.message?.content;
	if (text === undefined) throw new DeviceAiError(502, 'Antwort des Modells nicht lesbar.');
	return typeof text === 'string' ? text : '';
}

export async function testDeviceAi(): Promise<{ ok: boolean; message: string }> {
	try {
		await deviceChat('Antworte nur mit OK', 5);
		return { ok: true, message: 'Verbindung funktioniert.' };
	} catch (e) {
		return { ok: false, message: e instanceof Error ? e.message : 'Verbindung fehlgeschlagen.' };
	}
}

/** A photo as a JPEG data URL, longer edge ≤ 1568 px (openMacro's toJpegBase64). */
export async function toJpegDataUrl(blob: Blob): Promise<string> {
	const bitmap = await createImageBitmap(blob);
	try {
		const scale = Math.min(1, MAX_IMAGE_EDGE / Math.max(bitmap.width, bitmap.height));
		const canvas = document.createElement('canvas');
		canvas.width = Math.round(bitmap.width * scale);
		canvas.height = Math.round(bitmap.height * scale);
		const ctx = canvas.getContext('2d');
		if (!ctx) throw new DeviceAiError(422, 'Das Bild konnte nicht gelesen werden.');
		ctx.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
		return canvas.toDataURL('image/jpeg', 0.8);
	} finally {
		bitmap.close();
	}
}
