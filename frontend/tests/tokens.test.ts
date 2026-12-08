/**
 * Phase 11a: every colour pair the design system allows meets WCAG 2.x
 * (text 4.5:1, graphics and field borders 3:1), light and dark. The hex values
 * are read from app.css itself, so a token edit cannot drift past this test.
 */

import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';

const css = readFileSync(new URL('../src/app.css', import.meta.url), 'utf8');

function block(selector: string): Record<string, string> {
	const body = css.match(new RegExp(`^${selector.replace('.', '\\.')} \\{([^}]*)\\}`, 'm'))?.[1];
	assert.ok(body, `${selector} block missing`);
	return Object.fromEntries([...body.matchAll(/--kf-([\w-]+):\s*(#[0-9a-f]{6});/g)].map((m) => [m[1], m[2]]));
}

function luminance(hex: string): number {
	const [r, g, b] = [1, 3, 5].map((i) => {
		const c = parseInt(hex.slice(i, i + 2), 16) / 255;
		return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
	});
	return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

export function contrast(a: string, b: string): number {
	const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
	return (hi + 0.05) / (lo + 0.05);
}

const backgrounds = ['bg', 'surface'];
const TEXT: [string, string[]][] = [
	['text', [...backgrounds, 'surface-2']],
	['text-2', [...backgrounds, 'surface-2']],
	['text-3', backgrounds],
	// Primary as text only on bg and surface (plan rule; 4.23:1 on surface-2).
	['primary', backgrounds],
	['on-primary', ['primary']],
	['on-primary-soft', ['primary-soft']],
	['success', backgrounds],
	['warning', backgrounds],
	['danger', backgrounds],
	['on-danger', ['danger']]
];
const GRAPHIC: [string, string[]][] = [
	['outline', [...backgrounds, 'surface-2']],
	['protein', backgrounds],
	['carbs', backgrounds],
	['fat', backgrounds],
	['primary', backgrounds]
];

for (const theme of [':root', '.dark']) {
	const tokens = block(theme);
	test(`${theme}: text pairs ≥ 4.5:1, graphic pairs ≥ 3:1`, () => {
		for (const [rules, min] of [
			[TEXT, 4.5],
			[GRAPHIC, 3]
		] as const) {
			for (const [fg, bgs] of rules) {
				for (const bg of bgs) {
					const ratio = contrast(tokens[fg], tokens[bg]);
					assert.ok(ratio >= min, `${theme} ${fg} on ${bg}: ${ratio.toFixed(2)} < ${min}`);
				}
			}
		}
	});
}

test('the contrast maths matches the plan’s measured value', () => {
	assert.equal(contrast('#ffffff', '#b45309').toFixed(2), '5.02');
});
