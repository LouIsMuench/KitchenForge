// Hidden pages get intensive timer throttling (chained setTimeout once a
// minute), so wait on MessageChannel tasks instead.
window.sleep = (ms) => new Promise((r) => { const end = Date.now() + ms; const ch = new MessageChannel();
  ch.port1.onmessage = () => (Date.now() >= end ? r() : ch.port2.postMessage(0)); ch.port2.postMessage(0); });
window.within = (p, ms) => Promise.race([p, sleep(ms)]);
window.makeTimers = (n, expired = 0) => { const now = Date.now();
  return Array.from({ length: n }, (_, i) => ({ id: 't' + i, label: i === 0 ? 'Schritt 3 – Überbackene Hähnchenbrustfilet-Süßkartoffel-Auflaufform' : 'Schritt ' + (i + 1),
    duration_seconds: 600 + i * 60, status: i < expired ? 'expired' : 'running', target_timestamp: i < expired ? now - 1000 : now + (600 + i * 60) * 1000, remaining_ms: i < expired ? 0 : (600 + i * 60) * 1000, created_at: now })); };
window.runCheck = async (route, width, theme, scale = 100, timers = 0, expired = 0) => {
  localStorage.setItem('kitchenforge.theme', theme);
  if (timers) localStorage.setItem('kitchenforge.timers', JSON.stringify(makeTimers(timers, expired))); else localStorage.removeItem('kitchenforge.timers');
  document.body.innerHTML = ''; const f = document.createElement('iframe'); f.style.cssText = `width:${width}px;height:780px;border:0`;
  const loaded = new Promise((r) => (f.onload = r)); f.src = route; document.body.append(f);
  await within(loaded, 6000); const w = f.contentWindow;
  for (let i = 0; i < 60 && (w.document.styleSheets.length === 0 || !w.document.querySelector('main')); i++) await sleep(100);
  await within(w.document.fonts.ready, 3000); await sleep(1000);
  if (scale !== 100) { w.document.documentElement.style.fontSize = scale + '%'; await sleep(300); }
  // The pane renders no frames while hidden, so BottomStack's ResizeObserver
  // may not have run: do its one step (offsetHeight -> --bottom-stack).
  const st = w.document.querySelector('[data-bottom-stack]');
  if (st) w.document.documentElement.style.setProperty('--bottom-stack', st.offsetHeight + 'px');
  return w.eval(CHECK); };
window.ROUTES = ['/', '/rezepte/1', '/rezepte/4', '/rezepte/4/bearbeiten', '/rezepte/neu', '/kochen/1', '/kochen/2', '/vorrat', '/mealprep', '/mealprep?recipe=1', '/zutaten', '/einstellungen', '/gibtsnicht'];
window.ACC = {runs:0, contrast:0, other:[], byCombo:{}};
window.batch = async (routes, width, theme, scale, timers, expired) => {
  for (const r of routes) { const rep = await runCheck(r, width, theme, scale, timers, expired); ACC.runs++;
    const k = `${width}/t${timers}`; ACC.byCombo[k] = (ACC.byCombo[k] || 0);
    for (const f of rep.findings) { if (f.kind==='contrast') { ACC.contrast++; ACC.byCombo[k]++; } else ACC.other.push(`${width} ${theme} ${scale}% t${timers} ${r} | ${f.kind} | ${f.where.slice(-50)} | ${f.text.slice(0,30)} | ${f.detail}`); } }
  return ACC; };
window.job = async (combos) => { window.JOBDONE = false; for (const [w,t,s,n,e] of combos) await batch(ROUTES, w, t, s, n, e); window.JOBDONE = true; };
