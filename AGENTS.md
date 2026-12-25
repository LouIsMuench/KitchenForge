# KitchenForge — Agent Memory

Self-hosted, mobile-first PWA for precise recipe nutrition calculation, live
scaling, an active cooking mode with raw-vs-cooked math, mealprep/freezer
inventory, and pantry matching. Single household, single tenant.

## Project

- **Status: Phase 11d (cooking & mealprep) implemented; 11e (pantry, ingredients, settings) is next**
  (plan: `docs/PHASE_11_UX_UI_REVAMP.md`, sub-phases 11a–11f, stop after each).
  Phase 10 (review fixes) implemented; phone check (PWA + APK) open (phase 9 UI checkup done in the browser, phone check open), plus the APK read-only
  offline cache and the OFF food search + label photo (see Architecture). Phase 1 (recipe core: data
  model, seed, ingredient management, recipe editor, overview/detail, auto
  taxonomy, scaling), phase 2 (regex time detection, timer chips, global timer
  dock, sleep resilience, sound + vibration), phase 3 (cook sessions with
  snapshot isolation, overrides, completion with tare + shrinkage, plate
  calculator), phase 4 (tare-profile CRUD, MHD from the weakest ingredient,
  container split, freezer inventory with countdowns, 🔴 freezer warning) and
  phase 5 (pantry CRUD, coverage matcher, Open Food Facts lookup with a 90 day
  cache, native barcode scanner, JSON backup export/import, optional passcode)
  and phase 6 (AI settings: keystore file, model search, connection test)
  and phase 7 (image/text import into an editor draft) and phase 8 (video
  import as a background job) exist and are tested. All phases 0–8 of SPEC.md
  section 12 are done; APK stage B is the next agreed work. Note `/api/import` is the *backup* restore; the AI import is
  `/api/recipe-import`.
- `SPEC.md` is the **single source of truth** ("verbindlich"). Build nothing
  that is not in it. On ambiguity: assume, mark the code `// TODO(ANNahme): …`
  (keep that exact spelling so assumptions stay greppable), and list it in the
  phase report.
- Stack is **fixed** (SPEC §2): FastAPI + Pydantic v2 + SQLModel + Uvicorn,
  SQLite in WAL mode at `/app/data/kitchenforge.db`, SvelteKit + Tailwind +
  self-hosted DM Sans / Material Symbols Rounded (phase 11a replaced
  `lucide-svelte`), `@vite-pwa/sveltekit`, Pillow→WebP, native `BarcodeDetector`
  (no ZXing), Open Food Facts v2 for barcode lookup only. No extra dependencies
  without justification; no other ORM, no Redis, no Celery, no state library.
- Target hardware: Raspberry Pi 4 (ARM64) via Docker Compose, HTTPS through
  Tailscale Serve. Clients are Android phones; since phase 11 the **APK is the
  primary client** (Capacitor, Android System WebView), the PWA in Chrome
  second, desktop third. Solve WebView differences (back button, no wake
  lock, no service worker) for the APK first.

## Commands

Windows dev machine with **Git Bash** and a working WSL2 + Docker Desktop.
**The shell PATH resets between tool calls**, so prepend node and call the venv
python explicitly.

- Backend tests: `Set-Location backend; & ..\.venv\Scripts\python.exe -m pytest -q`
- Backend dev server: `Set-Location backend; & ..\.venv\Scripts\python.exe -m uvicorn app.main:app --reload`
- Frontend check: `$env:PATH = "C:\Program Files\nodejs;" + $env:PATH; Set-Location frontend; & npm.cmd run check`
- Frontend build: same prefix, `& npm.cmd run build`
- Frontend logic tests: same prefix, `& npm.cmd test` (Node's built-in runner)
- Full stack: `docker compose up --build` (container listens on port 8000)
- Validate compose without a daemon: `docker compose config`

Use `npm.cmd`, not `npm`: the `.ps1` shims are blocked by the PowerShell
execution policy. Required after every phase (SPEC §13.2): `pytest` plus
`npm run check` **and** `npm run build` (plus `npm test` since phase 2).

**Git Bash mangles container paths**: `docker compose exec … ls /app/data`
becomes `C:/Program Files/Git/app/data` and silently inspects the wrong thing.
Prefix such commands with `MSYS_NO_PATHCONV=1`. This produced a *false*
"journal_mode = delete" reading once — always confirm the path that was
actually touched before trusting a negative result.

## Architecture

Layout fixed by SPEC §3. What exists today:

- `backend/app/main.py` — FastAPI app, `/api/health`, StaticFiles mount of the
  built frontend at `KITCHENFORGE_STATIC_DIR`. CORS is off except for the APK origin (see the APK note below).
  Lifespan creates the DB directory.
- `backend/app/db.py` — engine with a connect listener applying
  `PRAGMA journal_mode=WAL` and `foreign_keys=ON`; `get_session` dependency.
  `ensure_db_dir()` is deliberately **not** called at import time.
- `backend/tests/` — pytest smoke tests; `pythonpath = .` via `pytest.ini`.
- `frontend/` — SvelteKit 2.x with `adapter-static` (`fallback: index.html`,
  `prerender`/`ssr` off in `+layout.ts`), Tailwind v4 through
  `@tailwindcss/vite` (no `tailwind.config.js` — tokens live in `app.css`),
  `@vite-pwa/sveltekit` for the manifest + Workbox service worker.
- `frontend/src/lib/components/BottomNav.svelte` — the 5-slot nav (FAB in the
  centre); `src/routes/+page.svelte` — the §9.1 overview.
- `Dockerfile` — multi-stage: `node:22-slim` builds the frontend,
  `python:3.12-slim` is the runtime; runs as non-root uid 10001.
- **Phase 1 added (backend):** `models.py` (Ingredient, Tag, RecipeTag, Recipe,
  RecipeIngredient, RecipeStep, ContainerProfile), `schemas.py`, `services/`
  (`macros.py`, `taxonomy.py`, `images.py`), `routers/` (`ingredients.py`,
  `recipes.py`, `tags.py`), `seed.py` (idempotent; 77 ingredients, 3 recipes,
  4 profiles). `main.py` gained `SpaStaticFiles`, a `StaticFiles` subclass that
  serves `index.html` for unknown non-API paths so deep links survive a hard
  reload and the PWA install.
- **Phase 1 added (frontend):** `lib/{types,api,macros,time}.ts`, `lib/stores/ui.ts`,
  components (`ToastHost` (replaced by `SnackbarHost` in 11b), `MacroChips`, `MacroBar`, `RecipeImage`,
  `RecipeCard`, `ConfirmDialog`, `TagInput`, `IngredientPicker`, `IngredientForm`,
  `IngredientModal`, `RecipeEditor`), routes `/` (overview), `/rezepte/neu`,
  `/rezepte/[id]`, `/rezepte/[id]/bearbeiten`, `/zutaten`, `/einstellungen`,
  `+error.svelte`.
- **Phase 2 added (frontend):** `lib/timer.ts` (pure state machine: target
  timestamps, pause/resume/+1 Min/acknowledge, sorting, `mm:ss` formatting),
  `lib/alarm.ts` (3× Web-Audio beep + `navigator.vibrate([200,100,200])`,
  AudioContext unlocked on the first gesture), `lib/stores/timer.ts` (single
  250 ms tick derived from the wall clock, localStorage persistence with shape
  validation and 24 h staleness pruning, alarm repeated every 4 s until
  acknowledged), components `TimerDock.svelte` (replaced by `TimerBar.svelte` in 11b)
  and `TimerChips.svelte` (wired into the `/rezepte/[id]` steps), and
  `frontend/tests/timer.test.ts` run by `npm test` (Node's built-in runner).
  No backend work in phase 2 — timers are purely client-side (SPEC §6.3).
- **Phase 3 added (backend):** `models.py` gained `CookSession` +
  `CookSessionIngredient` (status constants `SESSION_ACTIVE` /
  `SESSION_COMPLETED` / `SESSION_CANCELLED`); `schemas.py` the cook-mode patch /
  read models; `services/macros.py` the §6.4 `cooked_weight_g`, `cooked_per_100g`
  and `plate` helpers; new routers `container_profiles.py` (read-only listing
  with a `?kind=` filter — CRUD belongs to phase 4/§9.9) and `cook_sessions.py`
  (start, get, patch: ingredient overrides, cancel, finish via
  `cookware_profile_id` + `gross_weight_g`). `recipes.py` serves
  `POST /api/recipes/{id}/cook-sessions`, snapshots the current amounts, and
  blocks recipe deletion with **409** while active sessions exist
  (`delete_sessions_for_recipe` cascades finished/cancelled ones).
- **Phase 3 added (frontend):** `lib/cook.ts` (pure §6.4 maths: `netWeight` in
  whole grams, `cookedPer100g`, `plateMacros`, `parseGrams`, per-session
  localStorage step state — imported by `cook.test.ts`, hence the explicit
  `.ts` extension in its own import of `./macros.ts`), the `large` variant on
  `TimerChips`, and the route `/kochen/[sessionId]` (§9.4: LIVE header +
  "Beenden", Ist-Mengen card with overrides/reset, step cards with the current
  step highlighted, completion card with tare select, live net weight, per-100 g
  values and plate calculator). The `/rezepte/[id]` CTA now starts a session.
- **Phase 4 added (backend):** `models.py` gained `BatchContainer` (nullable
  `cook_session_id` **and** `recipe_id` so the §9.6 manual arrangement without a
  session keeps its recipe name; `expires_at: date | None`) plus the
  `KIND_COOKWARE`/`KIND_STORAGE`/`KINDS`/`STORAGES` constants; new
  `services/shelf_life.py` (pure §6.5 maths: `limiting_ingredient`,
  `expires_at` with `relativedelta` months, `freezer_blockers`, `fits_within`);
  new `routers/batches.py` (`GET /api/batches` sorted `expires_at` asc with
  `?include_consumed=`, `GET /api/batches/overview` returning *both* MHD dates
  plus the ingredient 🟢🟡🔴 list, `POST /api/cook-sessions/{id}/batches` with
  replacement semantics, `POST /api/recipe-batches` for the manual case,
  `PATCH /api/batches/{id}` for `consumed`/`storage` — switching storage
  recomputes the date — and `DELETE /api/batches/{id}`). `container_profiles.py`
  grew the full CRUD with case-insensitive name uniqueness and a **409** while a
  batch or session still uses the profile. `python-dateutil` is now a hard
  dependency (§6.5 names `dateutil-relativedelta`; a calendar month is not a
  `timedelta`).
- **Phase 4 added (frontend):** `lib/mhd.ts` (mirrors the backend §6.5 maths so
  the live preview cannot drift; `expiresAt` clamps the day to the target
  month's end because JS `Date.setMonth` overflows where `relativedelta`
  clamps — a bug `tests/mhd.test.ts` caught), the `/mealprep` route with the
  "Einräumen" | "Inventar" tabs, and the tare-profile CRUD in
  `/einstellungen`. The `/mealprep` nav slot is live; `/rezepte/[id]`
  (`?recipe=`) and a completed `/kochen/[sessionId]` (`?session=`) link into it.
- **Phase 5 added (backend):** `models.py` gained `PantryItem` (ingredient_id
  unique — the pantry is a set, not a log) and `BarcodeCache` (barcode as the
  primary key, `raw_json` kept verbatim); new `services/coverage.py` (pure §6.6
  maths — staples/optionals leave both numerator *and* denominator, 🟢 100 % /
  🟡 1–2 missing / ⚪ ≥ 60 %, hidden below) and `services/off.py` (OFF v2
  `?fields=product_name,nutriments`, 5 s timeout, 1 req/s throttle,
  `KitchenForge/1.0 (self-hosted, private use)` User-Agent, 90 day cache TTL with
  the stale row as the §8 offline fallback); new routers `pantry.py` (list /
  upsert (POST, TODO(ANNahme) — §7 lists no PATCH) / delete / `/pantry/match`),
  `barcode.py` (cache → OFF, else the §6.7 "nicht gefunden / offline" 404),
  `backup.py` (`/export` download + `/import` replacing the whole DB in one
  transaction, reporting `missing_images`) and `auth.py` (`/auth/status|login|
  logout` plus `PasscodeMiddleware` guarding `/api` **and** `/images`; the
  cookie is an HMAC of the passcode, never the passcode).
- **Phase 5 added (frontend):** `lib/barcode.ts` (native `BarcodeDetector`
  support check + code normalisation — no ZXing), `lib/stores/pantry.ts`,
  `components/BarcodeScannerModal.svelte` (§9.8 fullscreen camera, vibration,
  "Gefunden"/"Übernehmen"/"Erneut scannen"/"Manuell anlegen"), the `/vorrat`
  route with the "Vorrat" | "Was kann ich kochen?" tabs, the scanner button in
  `/zutaten` (hidden with a hint where `BarcodeDetector` is unavailable), the
  real Export/Import in `/einstellungen` and the `/login` screen with the
  layout's auth guard. The `/vorrat` nav slot is now live.
- **Phase 6 added:** `services/keystore.py` (`/app/data/keystore.json`, 0600,
  temp + `os.replace`; not in SQLite, so never in `/export`), `services/llm.py`
  (urllib, **redirects refused** so the Bearer key cannot follow a 3xx to
  another host; one `_open` seam that tests monkeypatch; fixed German error
  texts — upstream 401/403 → our **502** "API-Key ungültig", because our 401
  means the passcode), `routers/ai_settings.py` (key write-only, `key_hint` =
  last 4; every PUT field optional and the key checked in the router so a 422
  never echoes it), `components/AiSettingsSection.svelte` in `/einstellungen`.
- **Phase 7 added:** `llm.chat(..., response_format=)` retries exactly once
  without it when the provider answers 400 (`LlmError.upstream` carries the
  provider status). `services/recipe_import.py` holds the hand-written
  `json_schema` (not Pydantic's — strict providers reject it), the prompt, and
  the pure `match_ingredient` (exact → difflib 0.75 on lowercased names) and
  `to_grams`; `schemas.ImportDraft` coerces (servings → ≥ 1, off-list unit →
  null) instead of rejecting. `routers/recipe_import.py` (`POST
  /api/recipe-import`, multipart field `images`, writes nothing) runs Pillow and
  the urllib call in `run_in_threadpool` so a 90 s LLM call never blocks the
  event loop. The `calls` LLM mock fixture now lives in `conftest.py` (a list
  reply is consumed per call). Frontend: `components/RecipeImportCard.svelte`
  (card + modal, only on `/rezepte/neu`), `lib/recipeImport.ts` (pure
  `draftRow`/`blocksSave`, tested) and draft markers in `RecipeEditor` —
  `uncertain` pre-selects the suggestion but, like `unknown` and any imported
  row without a positive amount, blocks saving until resolved (the editor silently
  drops ingredient-less rows on save, so an import row must never reach it
  unresolved).

- **Phase 8 added:** `models.ImportJob` (not in the backup; finished jobs
  older than a day are pruned on the next create, `queued`/`running` ones are
  failed in `lifespan` after a restart). `services/video.py`: magic-byte sniff
  → forced demuxer (`mov`/`matroska` only, so no playlist/concat input),
  `ffprobe` (≤ 3 min), mono 16 kHz WAV, frame 0 + scene changes (0.3) thinned
  evenly to 8, every subprocess with a timeout; `run_job` is a *sync*
  BackgroundTask behind a `threading.Lock` (one job at a time) and deletes its
  temp dir in `finally`. The job stores the *unmatched* draft; `GET
  /api/recipe-import/jobs/{id}` matches against the current catalogue.
  `llm.transcribe()` posts multipart to `{transcribe_base_url}/audio/
  transcriptions` with only the `transcribe_*` key (OpenRouter by default).
  No transcription configured → frames + text only, with a note. The
  real-ffmpeg test is skipped on this Windows host (no ffmpeg); run it in the
  image: `docker build -t kitchenforge:phase8 .` then (Git Bash)
  `MSYS_NO_PATHCONV=1 docker run --rm -v "<repo>/backend/tests:/app/tests:ro"
  -v "<repo>/backend/pytest.ini:/app/pytest.ini:ro" kitchenforge:phase8
  python -m pytest -q -p no:cacheprovider tests`. Frontend: video picker in
  `RecipeImportCard` (job id in localStorage `kitchenforge.importJob`, polled
  every 3 s only while the modal is open), transcription fieldset in
  `AiSettingsSection`.

- **Food search + label photo added (after phase 8, by user request; UI ported
  from the user's openMacro project):**
  `off.search()` + `GET /api/food-search` call `search.openfoodfacts.org`
  (`langs=de`), **not** openMacro's `cgi/search.pl`, which 503'd ~half the
  time in Dec 2026; one attempt per call, the frontend retries 503s after
  0.8 s / 3.2 s (`lib/foodSearch.ts withRetry`). Brands arrive as tags
  (`xx:k-classic` → "K Classic"). `search_terms()` strips Lucene syntax
  (`Ei (M` was a 400); a 4xx is "no hits", only 5xx/429/timeouts are 503. `services/label_import.py` + `POST
  /api/label-import` (1–2 images, reuses phase 7's `_configured`/`_webp`)
  return a `LabelReading` with `uncertain` form fields and German plausibility
  hints (`check_label`, port of openMacro's `checkLabel`). Frontend:
  `OffSearchResults.svelte` (in `/zutaten` under the list and in
  `IngredientModal` under the name via `IngredientForm`'s `afterName`
  snippet), `LabelPhotoModal.svelte`, "Bitte prüfen" flags in
  `IngredientForm`. Names get the brand in brackets because `name` is unique
  and there is no brand column. The scanner's miss state offers the photo when
  AI is set up. Client timeouts (15 s search, 120 s label) must stay above the
  backend's worst case, or `request()` flips the offline banner.
- **Phase 10 (review fixes) added:** `productDraft` returns `{ values,
  missing }`; a nutrient OFF lacks (or the backend dropped as implausible)
  stays 0 but is flagged "Bitte prüfen" (`IngredientModal` `initialFlags` for
  hits/scans opened from `/zutaten`). `LabelAnswer` is lenient: `uncertain:
  null` → `[]`, missing/off-list `basis` → `per100g`, numeric strings (also
  `"4,0"`) parse, unreadable numbers → null, JSON wrapped in prose is found;
  only an answer without a JSON object is 502; a sent but unparseable number is
  flagged. `off._throttle` holds a
  `threading.Lock` through its wait (sync routes run in a thread pool). The
  label photo input has no `capture`, so Android offers camera or gallery.
  `/zutaten` shows the online block above the list when > 5 local hits. The
  `request()` network/cache fallback is `offlineCache.fetchOrCached` (tested).
- **APK camera + barcode (by user request, copied from openMacro):**
  `apk/` depends on `@capacitor/camera` 9 and `@capacitor-mlkit/barcode-scanning`;
  `lib/native.ts` calls them through `Capacitor.nativePromise` (no plugin JS
  in the frontend). In the APK the label photo uses `getPhoto` with
  `source: PROMPT` (camera or gallery), and the scanner opens Google's ML Kit
  scanner (no camera permission; needs Play Services) instead of
  `BarcodeDetector`, which a WebView lacks. Deviation from SPEC §2 ("native
  BarcodeDetector") for the APK only; the browser path is unchanged.
- **OFF search moved to the client (by user request, copied from openMacro):**
  `foodSearch.searchOff` calls `world.openfoodfacts.org/cgi/search.pl`
  directly from the device (CORS, `search_simple=1`, no `cc`/`lc`, 8 s
  timeout; 503/429/time-out/TypeError → `OffBusyError`, retried by
  `withRetry`). Backend `/api/food-search` + `off.search()` are now unused.
  The recipe editor's `IngredientPicker` (`onproduct`) shows the OFF block
  instead of "+ Neue Zutat anlegen"; a complete hit is created on tap, one
  with a missing nutrient opens the form flagged. `/vorrat` keeps `oncreate`.
- **APK calls the AI itself (SPEC §6.8 "KI vom Handy aus"):** `lib/deviceAi.ts`
  keeps base URL + model in localStorage and the key in `SecureKeyPlugin`
  (apk/, Android Keystore AES-GCM; @aparajita/capacitor-secure-storage has no
  Capacitor 9 release). `api.ts` branches `readLabel`/`importRecipeDraft`/
  `getAiSettings` on `isNativeApp()`: prompt from `/api/ai-settings/prompts`,
  model call from the phone (`deviceChat`, `redirect: 'error'`, 400 → retry
  without `response_format`), answer to `/api/{label,recipe}-import/answer`
  for parsing/matching. A 404 there means an outdated Pi. Provider calls do
  **not** go through `request()` (a slow model must not flip `online`).
  `AiSettingsSection device` is the phone block; the plain section in the APK
  only serves the video import (Pi, `getPiAiSettings`). Not run on a phone.

## Conventions

- **Language split:** UI strings German; code, identifiers, comments English.
- **Units:** internal truth is always grams (`amount_g: float`).
- **Rounding:** kcal → integer, P/C/F → 0.1 g, amounts in 1 g steps.
- **Macros:** the frontend computes live (50 ms debounce) but the **backend is
  the authority** on save (SPEC §6.1).
- **Implement SPEC §6 formulas exactly**, including thresholds (protein source
  ≥ 20 g, carb base ≥ 15 g, coverage 🟢100 % / 🟡1–2 missing / ⚪≥60 %).
- **Volume limits:** servings ≥ 1 (Pydantic, so no divide-by-zero); scale factor
  0.5–10×; timers > 24 h rejected.
- **Cook sessions are snapshots** — overrides never mutate the base recipe.
- **Delete protection:** an ingredient used by recipes cannot be deleted (error
  lists the recipes); deleting a recipe cascades but is blocked while active
  CookSessions exist.
- **CSS:** `@theme static` in `app.css` — plain `@theme` gets tree-shaken when
  no component uses a token yet. Dark mode is the `class` strategy via
  `@custom-variant dark`. Every interactive target needs `min-h-[44px]`
  (a base rule covers `button`/`[role=button]`, but **not** plain links).
- **Number inputs bind numbers.** Svelte 5's `bind:value` on
  `<input type="number">` yields a `number` (or `null`), even if the state was
  initialised with `''`. Never call `.trim()`/`.replace()` on it; go through
  `parseGrams()` (accepts both) or `String(x ?? '')`. This crashed cook-mode
  completion once. `svelte-check` does not catch it.
- **Shell (phase 11b):** everything pinned to the bottom lives in the
  layout's `BottomStack` (timer bar → page action bar → nav); `main` pads by
  its measured `--bottom-stack`. A page's action bar is `<PageActions>` (a
  snippet the layout renders, `stores/shell.ts actionBar`), never its own
  `fixed`/`sticky` strip; a submit button there needs `form="<form id>"`.
  Sub pages use `TopAppBar` (`back` = fallback URL; "Zurück" goes through the
  history when the app got there, else `replaceTo` the fallback); the phone
  nav shows on the four main pages only (`lib/back.ts`, tested). Feedback
  goes through `pushToast(msg, kind, { actionLabel, onaction })` → one
  snackbar at a time; offer "Rückgängig" only where an endpoint reverses it.
  Overlays are only `ui/Dialog`/`Sheet`/`ConfirmDialog`/`Menu`: they register
  in the shell's overlay stack, which the APK back button
  (`BackButtonPlugin.java` → window event `kitchenforge:back` →
  `handleNativeBack`) closes top first. Forms that can lose input use
  `<UnsavedGuard dirty={…} />` (a confirmed discard replaces the history
  entry). Write buttons take `<Button write>` (disabled offline, described by
  the banner). Leaving a page after save/delete uses `replaceTo(url)` so
  "Zurück" does not return to the editor. A `.dark` below `<html>` works
  (`body .dark` re-resolves the `--color-*` aliases in `app.css`); keep that
  rule in sync when a token is added.
- **Recipes (phase 11c):** overview filters live in the URL
  (`lib/recipeFilters.ts`, tested; `?q=&tag=&protein=&carb=&sort=`), written
  with `replaceTo(url, true)` (replaceState + keepFocus + noScroll, depth kept).
  The editor's save sequence is `lib/recipeSave.ts` (tested, E1): after the
  first create it keeps `currentId` and moves the URL with SvelteKit's
  *shallow* `replaceState` to `/rezepte/{id}/bearbeiten` (a real `goto` would
  remount the editor and drop the picked photo); a failed photo step stays in
  the editor with an in-place "Erneut versuchen". Ingredient choice in the
  editor is `IngredientPickerScreen` (full-screen Dialog; the old
  `IngredientPicker` is only left in `/vorrat` until 11e); its `initialQuery`
  prefills the search with the AI import's original name, and `autoSearch`
  (rows still `unknown`/`uncertain` only) runs the Open Food Facts search
  without a tap. After an import `suggestProducts` searches OFF for the first
  5 unknown rows, one after the other, and offers `foodSearch.bestHit`
  ("Übernehmen"/"Anderes"); nothing is taken over by itself. Without a
  catalogue match the picker lists `similarIngredients`. `NumberField` has
  `hideLabel`, `inputmode` (`numeric` for grams) and `oninput`; `Stepper` has
  `full` + a `display` snippet. Amount rows are `number | null`: a chosen
  ingredient without an amount blocks saving ("Menge fehlt"), it is never
  dropped silently.
- **Cooking & mealprep (phase 11d):** the cooking mode has one primary
  button in `<PageActions>` that follows the stage (`Schritt n abhaken` →
  `Fertig – Gericht wiegen` → `Kochen abschließen` → `Als Mealprep
  einräumen`); amounts autosave via `flush()` (one PATCH in flight, only
  typed lines sent, flushed on focusout/leave). "Bildschirm anlassen" is
  `lib/keepAwake.ts`: in the APK `KeepAwakePlugin.java`
  (`FLAG_KEEP_SCREEN_ON`, via `native.setKeepScreenOn`), in a browser
  `navigator.wakeLock`; always `set(false)` when the page closes, or the APK
  window stays awake everywhere. `Menu` items take `checked` (→
  `menuitemcheckbox`). Mealprep groups and orders the inventory with
  `mhd.groupInventory` / `sortInventory` (tested) and colours expiry with
  `expiryStatus` (tokens). `TopAppBar` has `live` for the static red dot.
- **Pantry, ingredients, settings (phase 11e):** `/vorrat` adds through
  `IngredientPickerScreen` (the old `IngredientPicker` and `mhd.expiryClass`
  are gone) → optional `IngredientModal` → a small amount/MHD sheet; a stocked
  ingredient opens its entry instead (the POST upserts). Status looks live in
  `lib/catalogView.ts` (tested): `suitabilityLook` (also used by mealprep),
  `coverageLook`, and `blockingRecipes`, which turns the 409 text of an
  ingredient delete into recipe links (matched by „title“, backend unchanged).
  `IngredientForm` edits an `IngredientDraft` (nutrients `number | null`; save
  refuses an empty one, never a silent 0). `Dialog`/`Sheet` take `dirty`:
  ✕, Esc, backdrop and the APK back button then ask "Änderungen verwerfen?"
  (a nested native `<dialog>`); a form's "Abbrechen" calls the Sheet's
  `requestClose()` (`bind:this`). `IconButton` has `write` like `Button`.
  In an `$effect` that resets a form, take the pristine snapshot with
  `untrack`, or the effect re-runs on every keystroke.
- **Tailwind class overrides on primitives:** a `px-4` passed through
  `class` loses to the primitive's own `px-6` (same property, Tailwind's
  order). Use the important suffix (`px-4!`).
- **Width-dependent labels:** use a container query in `rem`
  (`@container` + `@max-[20.25rem]:sr-only`): in container queries `rem`
  follows the root font size, so the switch also happens at 130 % text.
- **Long words wrap globally** (`overflow-wrap: anywhere` on `body`, phase 9).
  That also lets flex items squeeze *numbers*: give big figures
  `whitespace-nowrap` (see `MacroBar`). Inputs next to buttons in a flex row
  need `min-w-0`, the button `shrink-0`.
- **Top safe area:** the layout pads by `env(safe-area-inset-top)` and draws an
  opaque strip there (APK is edge-to-edge); sticky top bars use
  `top-[env(safe-area-inset-top)]`, full-screen overlays pad top and bottom.
- **UI check (phase 9, extended in 11a):** start the "ui-check" preview (scratch DB), seed it
  with `node scripts/ui-stress-data.mjs http://127.0.0.1:8765`, copy
  `scripts/ui-check.js` into `build/`, then eval it in each route via iframes
  (360/375/412 × light/dark × 100/130 %). It finds overflow, clipping, spills,
  overlaps and small tap targets, not ugly-but-fitting layouts: still look.
  Phase 11a added `contrast`, `fixed-overlap`, `focus` (static: programmatic
  focus never matches `:focus-visible` on buttons) and `icon-missing`. Harness
  pitfalls: set the theme through localStorage `kitchenforge.theme` before
  loading the iframe (toggling `.dark` afterwards measures mid-transition
  colours), wait until `document.styleSheets` is non-empty, and unregister
  the service worker after a rebuild or you test the old bundle.
  Phase 11b added `covered` (content left under the BottomStack at the end
  of the page) and the matrix driver `scripts/ui-check-harness.js` (copy it
  into `build/` next to `ui-check.js`; it expects the check source in
  `window.CHECK`). Run the matrix with the Browser pane *shown*: a hidden
  pane throttles timers, so the harness waits via `MessageChannel` and sets
  `--bottom-stack` itself (no frames → the ResizeObserver never fires →
  false `covered`). 11c added recipe routes with URL state to the matrix:
  `/?q=bowl&tag=Mealprep&sort=kcal` and `/?q=gibtsnicht` (no hits). The
  harness `ROUTES` treat `/kochen/2` as active; 11d completed that cook in
  the scratch DB, so re-seed or start a new cook before the next matrix.
- **Design system (phase 11a):** tokens live in `app.css` as `--kf-*` (light in
  `:root`, dark in `.dark`) behind Tailwind colours `bg`, `surface`,
  `surface-2`, `border`, `outline`, `text`, `text-2`, `text-3`, `primary`,
  `on-primary`, `primary-soft`, `on-primary-soft`, `success`, `warning`,
  `danger`, `on-danger`, `protein`, `carbs`, `fat`; type scale utilities
  `type-display` … `type-caption` (rem, ≥ 12 px); `font-num` (DM Mono digits)
  for changing numbers; `rounded-card` (20 px), `shadow-1/2` (none in dark,
  use a `border` there), `ease-standard`, `z-sticky`/`z-bottom-stack`.
  `tests/tokens.test.ts` checks every allowed pair's WCAG contrast from the
  hex values in `app.css`. Primitives are in `src/lib/components/ui/` (Dialog
  and Sheet are `<dialog>.showModal()`, Menu and Snackbar the Popover API —
  no hand-rolled focus traps); the dev-only gallery `/dev/ui` shows them all
  (start the "frontend-dev" preview; the build answers 404). New screens use
  tokens and primitives, never raw `amber-*`/`zinc-*`. A popover element must
  not get a plain `flex`/`grid` class (it overrides the UA `display: none`);
  use `[&:popover-open]:flex`.
- **Icons:** `<Icon name="…">` (`ui/Icon.svelte`), names typed by `IconName`
  from `src/lib/icons.ts`. The font is subset to exactly that list: add a
  name there (sorted), run `node scripts/fetch-fonts.mjs` (writes
  `static/fonts/` + `fonts.lock.json`), commit both; `npm test` fails until
  they match, and `ui-check.js` reports `icon-missing` in the gallery. Fonts
  are precached by Workbox (`woff2` in `globPatterns`) and bundled in
  `build-native`. The theme class is set before first paint by the inline
  script in `app.html` (same localStorage key as `applyTheme`).
- **PWA:** `injectRegister` is disabled and the service worker is registered
  explicitly in `+layout.svelte` via `virtual:pwa-register`, and the manifest is
  linked explicitly in `app.html`. `adapter-static` rewrites `index.html` after
  Vite's HTML transform, so the plugin's automatic head injection is lost.

## Notes

- **Work phase-wise and stop after each phase** (SPEC §12): plan ≤ 10 bullets,
  implement, run the phase checks, then **STOP and report** — what was built,
  how to test manually, assumptions made. Don't roll into the next phase.
- **Out of scope — do not build:** food diary / daily targets / deficit math,
  iOS barcode support (hide the scanner and show a hint on browsers without
  `BarcodeDetector`), offline *writes* (PWA offline = read-only cache),
  multi-user management.
- **Docker works now.** WSL2 2.7.13 with the `docker-desktop` distro is
  installed and Docker Desktop runs; `docker compose up --build` builds and
  serves on port 8000 healthily. Verified: `/api/health` → 200, `/`, `/sw.js`,
  `/manifest.webmanifest`, icons → 200, PWA installable in the browser,
  `journal_mode=wal` + `foreign_keys=1` inside the container, and the named
  volume `kitchenforge_kitchenforge-data` survives a restart.
- **This machine is amd64; the target is ARM64 (Pi 4).** A local compose run
  proves the code and config, *not* the ARM64 deployment — that still needs the
  Pi or a `buildx` `--platform linux/arm64` build.
- **Cleanup done:** the stray `C:\app\data` from the earlier import-time bug is
  removed, and session scratch files under `$TEMP` are deleted. No `*.db` files
  are checked in.
- **SPEC §2 conflict, resolved by the user:** `@vite-pwa/sveltekit` (max 1.1.0)
  peers only `@sveltejs/kit ^1.3.1 || ^2.0.1`, which cannot coexist with
  "newest stable" SvelteKit 3.x. SvelteKit is therefore pinned to the newest
  2.x (2.70.3) so the named PWA package stays. Revisit if the plugin adds Kit 3
  support.
- **Android APK (`apk/`, added after phase 5 by user decision; stage A of 2):**
  a Capacitor 9 shell with the frontend **bundled** (`npm run build:native` in
  `frontend/` → `build-native/`, no PWA plugin, no SW; detected in
  `svelte.config.js` via `npm_lifecycle_event`, because the prerender child
  process does not see argv). It runs at `http://localhost` (`androidScheme:
  'http'`, still a secure context) and reaches the Pi by the home-network IP
  stored in localStorage (`lib/server.ts`: `isNativeApp()` = `window.Capacitor`,
  `apiUrl()` prefixes every `/api` + `/images` path — **route new backend
  URLs, including `<img src>`, through it**). The settings screen probes
  `/api/health` for `"app": "kitchenforge"` before saving. The backend allows
  CORS for exactly `http://localhost` (`APK_ORIGIN` in `main.py`); cleartext
  is on app-wide via `server.cleartext`. Requests time out after 10 s.
  `npm run apk` (in `apk/`) builds the frontend, syncs, and runs Gradle in
  `ghcr.io/cirruslabs/android-sdk:36` (compileSdk 37 is auto-installed into
  the `kitchenforge-android-sdk` volume). Release key: `npm run apk:keystore`
  → `~/.kitchenforge-signing` (never in the repo); without it the build is
  debug-signed. appId `app.kitchenforge` must never change. `versionCode` =
  git commit count. `gradlew` is pinned to LF in `.gitattributes` because
  `core.autocrlf` is on. Icons/splash were rendered once from
  `frontend/static/icons/icon-512-maskable.png` (bg `#D97706`). A WebView has
  no download handling and Capacitor sends foreign-host navigations to an
  external browser, so `BackupDownloadPlugin.java` catches
  `{server}/api/export` and uses DownloadManager. Verified: Gradle debug +
  release builds, aapt/apksigner, and the whole flow in Chromium with a
  stubbed `window.Capacitor` (setup redirect, wrong-IP error, cross-origin GET
  and JSON POST). **Not yet run on a phone.** The passcode is not supported in
  the APK (SameSite=lax cookie cannot cross from localhost to the IP).
  **Stage B, read part (done):** `lib/offlineCache.ts` + `request()` in
  `api.ts` cache allow-listed GETs in localStorage (APK only, keyed by full
  URL, 5 s timeout when a copy exists); `request()` now owns the `online`
  store, so pages must not set `$online = true` themselves. The overview
  pre-fetches every recipe in the APK; images fall back to the initials tile.
  **Cache first, two addresses (by user request):** `request()` answers a
  cached GET at once (`offlineCache.cachedFirst`) and asks the Pi behind it; a
  changed copy fires `onFreshData`, on which every page re-runs its `load()`
  (so a `load()` shows the skeleton only while nothing is on screen, and must
  not overwrite typed input). After any write (`invalidateReads`) the next read
  of each URL is network-first, or a page would show its pre-write list.
  `server.ts` has the slots `home`/`tailscale`; `switchServer()` changes the
  active one. Cache keys always use the home address (`cacheUrl`), never
  `apiUrl()`, so both share one cache. APK only: the PWA keeps NetworkFirst.
  **Stage B, rest (next, agreed with the user):** offline edits for
  pantry, mealprep inventory, recipes and ingredients, synced in the home
  network — GET cache, ordered outbox with client op-IDs deduped server-side,
  temp-ID remapping, failed ops surfaced, last-write-wins; amend SPEC §1.
- Auth is optional and minimal: only when `KITCHENFORGE_PASSCODE` is set
  (HttpOnly cookie, 30 days, value is an HMAC of the passcode). No user
  management. Implemented in phase 5 (`routers/auth.py` + `PasscodeMiddleware`).
  The HMAC key is random per install, created on first use at
  `/app/data/cookie-secret`; deleting that file logs every device out.
- **Image paths are untrusted input.** Always go through `images.resolve()` /
  `images.file_name()`, which accept only `{uuid hex}.webp` inside `IMAGES_DIR`.
  Never `Path(recipe.image_path)` directly: a backup import can carry any
  string there. Uploads are read with `services/uploads.read_limited()`, never
  a bare `await file.read()`.
