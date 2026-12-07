/**
 * APK: the phone calls the AI itself (lib/deviceAi.ts), with the Pi's rules.
 */

import assert from 'node:assert/strict';
import test from 'node:test';

import {
	DeviceAiError,
	deviceChat,
	normaliseBaseUrl,
	parseModels,
	saveDeviceAiSettings
} from '../src/lib/deviceAi.ts';

const data = new Map<string, string>();
(globalThis as { localStorage?: unknown }).localStorage = {
	getItem: (k: string) => data.get(k) ?? null,
	setItem: (k: string, v: string) => void data.set(k, v),
	removeItem: (k: string) => void data.delete(k)
};
let secret: string | null = null;
(globalThis as { Capacitor?: unknown }).Capacitor = {
	nativePromise: async (_plugin: string, method: string, options?: { value?: string }) => {
		if (method === 'get') return { value: secret };
		if (method === 'set') secret = options?.value ?? null;
		if (method === 'remove') secret = null;
		return {};
	}
};

test('the provider address follows the Pi rules', () => {
	assert.equal(normaliseBaseUrl(' https://openrouter.ai/api/v1/ '), 'https://openrouter.ai/api/v1');
	assert.equal(normaliseBaseUrl('http://192.168.1.20:11434/v1'), 'http://192.168.1.20:11434/v1');
	assert.throws(() => normaliseBaseUrl('http://example.com/v1'), DeviceAiError);
	assert.throws(() => normaliseBaseUrl('https://user:pw@example.com'), DeviceAiError);
});

test('models: tolerant parse, filter, vision first', () => {
	const models = parseModels(
		{ data: [{ id: 'a/text', name: 'Gemini Text' }, { id: 'b/vision', architecture: { input_modalities: ['text', 'image'] } }, { id: 7 }] },
		'GEM'
	);
	assert.deepEqual(models, [{ id: 'a/text', name: 'Gemini Text', vision: null }]);
	assert.deepEqual(parseModels({ data: [{ id: 'x' }, { id: 'y', architecture: { input_modalities: ['image'] } }] }, '').map((m) => m.id), ['y', 'x']);
});

test('a stored key never goes to a new address without a new key', async () => {
	data.clear();
	secret = null;
	await saveDeviceAiSettings({ base_url: 'https://openrouter.ai/api/v1', model: 'm', api_key: 'sk-12345678' });
	assert.equal(secret, 'sk-12345678');
	assert.equal(JSON.parse(data.get('kitchenforge.deviceAi')!).model, 'm');
	assert.ok(!data.get('kitchenforge.deviceAi')!.includes('sk-'));
	await assert.rejects(saveDeviceAiSettings({ base_url: 'https://api.openai.com/v1' }), /neu eingeben/);
});

test('chat: Bearer key, no redirects, one retry without response_format on 400', async () => {
	data.clear();
	secret = 'sk-12345678';
	data.set('kitchenforge.deviceAi', JSON.stringify({ base_url: 'https://openrouter.ai/api/v1', model: 'm' }));
	const sent: { url: string; init: RequestInit }[] = [];
	const fetchImpl = (async (url: string, init: RequestInit) => {
		sent.push({ url, init });
		if (sent.length === 1) return new Response('{"error":{}}', { status: 400 });
		return new Response(JSON.stringify({ choices: [{ message: { content: '{"ok":1}' } }] }));
	}) as unknown as typeof fetch;
	assert.equal(await deviceChat([{ type: 'text', text: 'x' }], 10, { type: 'json_object' }, fetchImpl), '{"ok":1}');
	assert.equal(sent.length, 2);
	assert.equal(sent[0].url, 'https://openrouter.ai/api/v1/chat/completions');
	assert.equal(sent[0].init.redirect, 'error');
	assert.equal((sent[0].init.headers as Record<string, string>).Authorization, 'Bearer sk-12345678');
	assert.ok('response_format' in JSON.parse(sent[0].init.body as string));
	assert.ok(!('response_format' in JSON.parse(sent[1].init.body as string)));

	const denied = (async () => new Response('{}', { status: 401 })) as unknown as typeof fetch;
	await assert.rejects(deviceChat('x', 5, undefined, denied), (e: DeviceAiError) => e.status === 502 && e.message === 'API-Key ungültig.');
});
