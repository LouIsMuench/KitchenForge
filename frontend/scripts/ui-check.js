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
	const text = (el) => (el.innerText || el.getAttribute('aria-label') || el.value || '').trim().replace(/\s+/g, ' ').slice(0, 60);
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
	return { url: location.pathname + location.search, width: vw, findings };
})();
