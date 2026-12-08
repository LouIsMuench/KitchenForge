/** Shell navigation rules and Android back decisions (phase 11b, items 1, 6, 10). */

import assert from 'node:assert/strict';
import test from 'node:test';

import { decideBack, isMainPage, navSection, nextDepth, parentOf } from '../src/lib/back.ts';

test('main pages', () => {
	for (const p of ['/', '/vorrat', '/mealprep', '/einstellungen', '/vorrat/']) assert.equal(isMainPage(p), true, p);
	for (const p of ['/rezepte/1', '/rezepte/neu', '/kochen/3', '/zutaten', '/login'])
		assert.equal(isMainPage(p), false, p);
});

test('nav section by prefix (G2)', () => {
	assert.equal(navSection('/'), '/');
	assert.equal(navSection('/rezepte/4'), '/');
	assert.equal(navSection('/rezepte/4/bearbeiten'), '/');
	assert.equal(navSection('/rezepte/neu'), '/');
	assert.equal(navSection('/kochen/2'), '/');
	assert.equal(navSection('/zutaten'), '/einstellungen');
	assert.equal(navSection('/vorrat'), '/vorrat');
	assert.equal(navSection('/mealprep'), '/mealprep');
	assert.equal(navSection('/einstellungen'), '/einstellungen');
	assert.equal(navSection('/vorratskammer'), null, 'a prefix must end at a segment');
	assert.equal(navSection('/login'), null);
});

test('parent routes', () => {
	assert.equal(parentOf('/rezepte/4/bearbeiten'), '/rezepte/4');
	assert.equal(parentOf('/rezepte/4'), '/');
	assert.equal(parentOf('/rezepte/neu'), '/');
	assert.equal(parentOf('/kochen/9'), '/');
	assert.equal(parentOf('/zutaten'), '/einstellungen');
});

test('back closes the topmost overlay first, even on a main page', () => {
	assert.deepEqual(decideBack({ overlayOpen: true, path: '/', inAppDepth: 0 }), { kind: 'close-overlay' });
	assert.deepEqual(decideBack({ overlayOpen: true, path: '/rezepte/1', inAppDepth: 3 }), { kind: 'close-overlay' });
});

test('back on a main page leaves the app', () => {
	assert.deepEqual(decideBack({ overlayOpen: false, path: '/', inAppDepth: 0 }), { kind: 'exit' });
	assert.deepEqual(decideBack({ overlayOpen: false, path: '/vorrat', inAppDepth: 4 }), { kind: 'exit' });
});

test('back on a sub page goes through the history, else to the parent', () => {
	assert.deepEqual(decideBack({ overlayOpen: false, path: '/rezepte/1', inAppDepth: 1 }), { kind: 'history' });
	assert.deepEqual(decideBack({ overlayOpen: false, path: '/rezepte/1', inAppDepth: 0 }), {
		kind: 'navigate',
		to: '/'
	});
	assert.deepEqual(decideBack({ overlayOpen: false, path: '/zutaten', inAppDepth: 0 }), {
		kind: 'navigate',
		to: '/einstellungen'
	});
});

test('in-app depth follows navigation types', () => {
	assert.equal(nextDepth(5, { type: 'enter' }), 0);
	assert.equal(nextDepth(0, { type: 'link' }), 1);
	assert.equal(nextDepth(1, { type: 'goto' }), 2);
	assert.equal(nextDepth(2, { type: 'goto', replace: true }), 2);
	assert.equal(nextDepth(2, { type: 'popstate', delta: -1 }), 1);
	assert.equal(nextDepth(0, { type: 'popstate', delta: -1 }), 0);
	assert.equal(nextDepth(1, { type: 'popstate', delta: 1 }), 2);
});
