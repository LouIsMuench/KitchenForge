// Phase 9 UI check, run in the browser on any page (no dependency):
//
//   eval(await (await fetch('/ui-check.js')).text())   // copy it into build/ first
//
// The value of the last expression is the JSON report: a list of findings
// { kind, where, text, detail }. Kinds:
//   page-scroll   the page scrolls sideways
//   too-wide      a visible element sticks out of the viewport
//   clipped       text is cut off without an ellipsis (no `truncate`)
//   spill         text runs out of its box (a long word without `break-words`)
//   overlap       two siblings in a flex row cover each other
//   tap-target    a control smaller than 44 × 44 px
// Phase 11a adds:
//   contrast      text below 4.5:1 (3:1 from 24 px or 18.7 px bold) on its
//                 effective background; disabled controls and text over images
//                 are exempt (WCAG 1.4.3)
//   fixed-overlap two fixed/sticky elements cover each other (G3)
//   focus         no global :focus-visible ring, or a control switches it
//                 off with an outline-none class (WCAG 2.4.7)
//   icon-missing  a Material Symbols name has no glyph in the subset font,
//                 so the ligature text overflows its square box
// Phase 11b adds:
//   covered       scrolled to the end, page content still lies under the
//                 BottomStack (timer bar, action bar, nav): main's padding
//                 does not follow --bottom-stack (G3)
// Phase 11f adds:
//   truncated     ellipsis or line-clamp text that does not fit; intentional
//                 clamps (long recipe titles, „…“ query rows) carry `data-clamp`
(() => {
	const vw = document.documentElement.clientWidth;
	const findings = [];
	const seen = new Set();

	const where = (el) => {
		const parts = [];
		for (let e = el; e && e !== document.body && parts.length < 4; e = e.parentElement) {
			const cls = [...e.classList].filter((c) => !c.includes(':')).slice(0, 3).join('.');
			parts.unshift(e.tagName.toLowerCase() + (e.id ? `#${e.id}` : '') + (cls ? `.${cls}` : ''));
		}
		return parts.join(' > ');
	};
	const text = (el) =>
		[...el.querySelectorAll('.icon')]
			.reduce((t, i) => t.replace(i.textContent, ''), el.innerText || el.getAttribute('aria-label') || el.value || '')
			.trim()
			.replace(/\s+/g, ' ')
			.slice(0, 60);
	const add = (kind, el, detail) => {
		const key = kind + where(el) + text(el);
		if (seen.has(key)) return;
		seen.add(key);
		findings.push({ kind, where: where(el), text: text(el), detail });
	};
	const visible = (el) => {
		const s = getComputedStyle(el);
		if (s.display === 'none' || s.visibility === 'hidden' || Number(s.opacity) === 0) return false;
		const r = el.getBoundingClientRect();
		return r.width > 0 && r.height > 0;
	};
	const srOnly = (el) => {
		const r = el.getBoundingClientRect();
		return r.width <= 1 && r.height <= 1;
	};
	/** Inside a container that scrolls sideways on purpose (chip rows, tables). */
	const inScroller = (el) => {
		for (let e = el.parentElement; e; e = e.parentElement) {
			const o = getComputedStyle(e).overflowX;
			if ((o === 'auto' || o === 'scroll') && e.scrollWidth > e.clientWidth) return true;
		}
		return false;
	};

	if (document.documentElement.scrollWidth > vw + 1) {
		findings.push({ kind: 'page-scroll', where: 'html', text: '', detail: `${document.documentElement.scrollWidth} > ${vw}` });
	}

	for (const el of document.body.querySelectorAll('*')) {
		if (!visible(el) || srOnly(el) || el.closest('svg')) continue;
		const s = getComputedStyle(el);
		const r = el.getBoundingClientRect();

		if ((r.right > vw + 1 || r.left < -1) && s.position !== 'fixed' && !inScroller(el)) {
			add('too-wide', el, `left ${Math.round(r.left)}, right ${Math.round(r.right)}, viewport ${vw}`);
		}

		const ownText = [...el.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim());
		if (
			ownText &&
			!el.classList.contains('icon') &&
			el.scrollWidth > el.clientWidth + 1 &&
			(s.overflowX === 'hidden' || s.overflowX === 'clip') &&
			s.textOverflow !== 'ellipsis' &&
			!['INPUT', 'TEXTAREA', 'SELECT'].includes(el.tagName)
		) {
			add('clipped', el, `${el.scrollWidth} > ${el.clientWidth}`);
		} else if (
			ownText &&
			el.scrollWidth > el.clientWidth + 1 &&
			s.overflowX === 'visible' &&
			el.clientWidth > 0 &&
			!['INPUT', 'TEXTAREA', 'SELECT'].includes(el.tagName)
		) {
			// A long word runs out of its box (no `break-words`).
			add('spill', el, `${el.scrollWidth} > ${el.clientWidth}`);
		}

		if (s.display.includes('flex') && !s.flexDirection.startsWith('column')) {
			const kids = [...el.children].filter((k) => visible(k) && !srOnly(k) && !['absolute', 'fixed'].includes(getComputedStyle(k).position));
			for (let i = 1; i < kids.length; i++) {
				const a = kids[i - 1].getBoundingClientRect();
				const b = kids[i].getBoundingClientRect();
				const sameLine = a.top < b.bottom - 1 && b.top < a.bottom - 1;
				if (sameLine && a.right > b.left + 1 && b.right > a.left + 1) {
					add('overlap', kids[i], `overlaps previous by ${Math.round(a.right - b.left)} px`);
				}
			}
		}

		const control = el.matches('button, a[href], [role="button"], select, input:not([type="hidden"]):not([type="checkbox"]):not([type="radio"]):not([type="file"]), textarea');
		if (control && !el.disabled && (r.height < 43.5 || r.width < 43.5)) {
			add('tap-target', el, `${Math.round(r.width)} × ${Math.round(r.height)}`);
		}
	}
	// ------------------------------------------------------------ phase 11a
	// Any CSS colour (oklch, color-mix, …) → [r, g, b, a] through a canvas.
	const ctx = document.createElement('canvas').getContext('2d', { willReadFrequently: true });
	const rgba = (css) => {
		ctx.clearRect(0, 0, 1, 1);
		ctx.fillStyle = '#000';
		ctx.fillStyle = css;
		ctx.fillRect(0, 0, 1, 1);
		const [r, g, b, a] = ctx.getImageData(0, 0, 1, 1).data;
		return [r, g, b, a / 255];
	};
	const lum = ([r, g, b]) =>
		[r, g, b]
			.map((c) => ((c /= 255) <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4))
			.reduce((sum, c, i) => sum + c * [0.2126, 0.7152, 0.0722][i], 0);
	const over = (top, below) => top.slice(0, 3).map((c, i) => c * top[3] + below[i] * (1 - top[3]));
	/** Effective background behind `el`, or null over an image/gradient. */
	const backdrop = (el) => {
		const layers = [];
		for (let e = el; e; e = e.parentElement) {
			const s = getComputedStyle(e);
			if (s.backgroundImage !== 'none') return null;
			const c = rgba(s.backgroundColor);
			if (c[3] > 0) layers.push(c);
			if (c[3] >= 1) break;
		}
		return layers.reduceRight((below, top) => over(top, below), [255, 255, 255]);
	};
	for (const el of document.body.querySelectorAll('*')) {
		const ownText = [...el.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim());
		if (!ownText || !visible(el) || srOnly(el) || el.closest('.icon, [aria-hidden="true"], :disabled, [aria-disabled="true"]')) continue;
		const s = getComputedStyle(el);
		const bg = backdrop(el);
		if (!bg) continue;
		const fg = over(rgba(s.color), bg);
		const [hi, lo] = [lum(fg), lum(bg)].sort((a, b) => b - a);
		const ratio = (hi + 0.05) / (lo + 0.05);
		const size = parseFloat(s.fontSize);
		const large = size >= 24 || (size >= 18.66 && Number(s.fontWeight) >= 700);
		if (ratio < (large ? 3 : 4.5)) add('contrast', el, `${ratio.toFixed(2)}:1 at ${size}px`);
	}

	const pinned = [...document.body.querySelectorAll('*')].filter((el) => {
		const p = getComputedStyle(el).position;
		return (p === 'fixed' || p === 'sticky') && visible(el) && !el.closest('dialog, [popover]');
	});
	for (let i = 0; i < pinned.length; i++) {
		for (let j = i + 1; j < pinned.length; j++) {
			const [a, b] = [pinned[i], pinned[j]];
			if (a.contains(b) || b.contains(a)) continue;
			const ra = a.getBoundingClientRect();
			const rb = b.getBoundingClientRect();
			const w = Math.min(ra.right, rb.right) - Math.max(ra.left, rb.left);
			const h = Math.min(ra.bottom, rb.bottom) - Math.max(ra.top, rb.top);
			if (w > 2 && h > 2) add('fixed-overlap', b, `covers ${where(a)} by ${Math.round(w)} × ${Math.round(h)} px`);
		}
	}

	// G3: at the end of the page nothing may be left under the bottom stack.
	const stack = document.querySelector('[data-bottom-stack]');
	if (stack) {
		const y = scrollY;
		scrollTo(0, document.documentElement.scrollHeight);
		const tops = [...stack.children].filter(visible).map((el) => el.getBoundingClientRect());
		for (const el of document.querySelectorAll('main *')) {
			if (el.children.length > 0 || !visible(el) || srOnly(el) || el.closest('dialog, [popover]')) continue;
			const r = el.getBoundingClientRect();
			const hit = tops.find((t) => r.bottom > t.top + 1 && r.top < t.bottom && r.right > t.left && r.left < t.right);
			if (hit) add('covered', el, `${Math.round(r.bottom - hit.top)} px under the bottom stack`);
		}
		scrollTo(0, y);
	}

	// Programmatic focus never matches :focus-visible on buttons in Chrome, so
	// this is static: a global ring must exist, and no control may switch it off.
	const ringRule = [...document.styleSheets].some((sheet) => {
		try {
			const walk = (rules) =>
				[...rules].some((r) => (r.selectorText?.includes(':focus-visible') && /outline|box-shadow/.test(r.cssText)) || (r.cssRules && walk(r.cssRules)));
			return walk(sheet.cssRules);
		} catch {
			return false;
		}
	});
	if (!ringRule) findings.push({ kind: 'focus', where: 'html', text: '', detail: 'no :focus-visible rule with an outline or ring' });
	for (const el of document.body.querySelectorAll('button, a[href], [role="button"], [role="tab"], select, input, textarea, [tabindex]:not([tabindex="-1"])')) {
		const off = [...el.classList].some((c) => /^(focus(-visible)?:)?outline-(none|hidden)$/.test(c));
		const ring = [...el.classList].some((c) => /^focus(-visible)?:(ring|outline)-/.test(c) && !/outline-(none|hidden)$/.test(c));
		if (off && !ring && visible(el)) add('focus', el, 'focus ring switched off by class');
	}

	for (const el of document.body.querySelectorAll('*')) {
		if (el.closest('[data-clamp]') || !visible(el) || srOnly(el)) continue;
		const s = getComputedStyle(el);
		if (s.textOverflow === 'ellipsis' && el.scrollWidth > el.clientWidth + 1) add('truncated', el, `${el.scrollWidth} > ${el.clientWidth}`);
		else if (s.webkitLineClamp !== 'none' && el.scrollHeight > el.clientHeight + 1) add('truncated', el, `clamp ${s.webkitLineClamp}: ${el.scrollHeight} > ${el.clientHeight}`);
	}

	for (const el of document.body.querySelectorAll('.icon')) {
		if (visible(el) && el.scrollWidth > el.clientWidth + 1) add('icon-missing', el, `"${el.textContent.trim()}" ${el.scrollWidth} > ${el.clientWidth}`);
	}

	return { url: location.pathname + location.search, width: vw, findings };
})();
