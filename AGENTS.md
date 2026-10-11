# KitchenForge — Agent Memory

Self-hosted, mobile-first PWA for precise recipe nutrition calculation, live
scaling, an active cooking mode with raw-vs-cooked math, mealprep/freezer
inventory, and pantry matching. Single household, single tenant.

## Project

- **Status: spec-first, no code yet.** The repo currently contains only
  `SPEC.md` (German, binding). Phase 0 (scaffold) is not built.
- `SPEC.md` is the **single source of truth** ("verbindlich"). Build nothing
  that is not in it. On ambiguity: make an assumption, mark the code
  `// TODO(ANNahme): ...`, and list it in the phase report.
- Stack is **fixed** (SPEC §2): FastAPI + Pydantic v2 + SQLModel + Uvicorn,
  SQLite in WAL mode at `/app/data/kitchenforge.db`, SvelteKit + Tailwind +
  `lucide-svelte`, `@vite-pwa/sveltekit`, Pillow→WebP for images, native
  `BarcodeDetector` (no ZXing), Open Food Facts v2 for barcode lookup only.
- No additional dependencies without a justification in the phase report.
  Specifically excluded: other ORMs, Redis, Celery, extra state-management
  frameworks (Svelte stores suffice).
- Target hardware: Raspberry Pi 4 (ARM64) via Docker Compose, HTTPS through
  Tailscale Serve. Clients are Android phones in Chrome; desktop is secondary.

## Commands

Nothing is runnable yet — these are the **target** commands from SPEC §12/§13
per project layout (§3). Verify each against the real manifest once Phase 0
lands; they are unverified guesses until then.

- Backend dev: `uvicorn app.main:app --reload` (from `backend/`)
- Backend tests: `python -m pytest`
- Frontend dev / check / build: `npm run dev`, `npm run check`, `npm run build`
- Full stack: `docker compose up`

Reliability checks required after **every** phase (SPEC §13.2): frontend
`npm run check` + build, backend `python -m pytest` or smoke tests; fix
failures before reporting.

## Architecture

Layout is fixed by SPEC §3; the load-bearing pieces:

- `backend/app/main.py` — FastAPI app, static-file serving of the built
  frontend (same-origin, so CORS is **off**).
- `backend/app/db.py` — engine, WAL pragma, session.
- `backend/app/models.py` — SQLModel entities; schema is specified verbatim in
  SPEC §5 and is binding.
- `backend/app/routers/` — one router per resource: recipes, ingredients,
  tags, cook_sessions, batches, pantry, barcode, backup, settings.
- `backend/app/services/` — pure domain logic, keep formulas here:
  `macros.py`, `taxonomy.py`, `shelf_life.py`, `coverage.py`, `images.py`,
  `off.py`.
- `backend/app/seed.py` — idempotent seed data (SPEC §11).
- `frontend/src/lib/stores/` — `timerStore`, `pantryStore` only.
- `Dockerfile` — multi-stage: frontend build → backend serves the static bundle.

## Conventions

- **Language split:** UI strings in German; code, identifiers, and comments in
  English.
- **Units:** internal truth is always grams (`amount_g: float`). Piece-based UI
  input is display-only and maps back to grams via `piece_weight_g`.
- **Rounding:** kcal → integer, P/C/F → 0.1 g, amounts in 1 g steps.
- **Macros:** frontend computes live (50 ms debounce in the editor) for
  responsiveness, but the **backend is the authority** on save (SPEC §6.1).
- **Implement SPEC §6 formulas exactly**, including thresholds (e.g. protein
  source ≥ 20 g, carb base ≥ 15 g, coverage categories 🟢100 % / 🟡1–2 missing
  / ⚪≥60 %).
- **Volume limits:** servings ≥ 1 (enforced by Pydantic so divide-by-zero is
  impossible); scale factor 0.5–10×; timers > 24 h rejected.
- **Cook sessions are snapshots.** Overrides live in `CookSessionIngredient`
  and must **never** mutate the base recipe.
- **Delete protection:** deleting an ingredient used by recipes is blocked with
  an error listing the recipes; deleting a recipe cascades to
  RecipeIngredient/RecipeStep/RecipeTag but is blocked while active
  CookSessions exist.
- `TODO(ANNahme)` is the established marker for assumptions — keep that exact
  spelling so assumptions stay greppable.
- UI rules: touch targets ≥ 44 px, content `max-w-2xl` centered, Tailwind dark
  mode via `class` strategy, no emojis in components except the specifically
  specified 🟢🟡🔴/❄️ markers.

## Notes

- **Work phase-wise and stop after each phase** (SPEC §12): a short plan of at
  most 10 bullets, implement, run the phase checks, then **STOP and report** —
  what was built, how to test manually, assumptions made. Do not roll into the
  next phase unprompted.
- **Out of scope — do not build:** food diary / daily targets / deficit math,
  iOS barcode support (hide the scanner button and show a hint on browsers
  without `BarcodeDetector`, e.g. no `Secure Context`), offline *writes*
  (PWA offline = read-only cache), multi-user management.
- **`git` is not installed on this machine.** SPEC §13.4 asks for a
  Conventional-Commit step per logical change, and Docker/Node are also
  unavailable here, so Phase 0 scaffolding and its `docker compose up` /
  PWA-installable DoD cannot be verified locally as written — flag this in the
  phase report rather than silently skipping the checks.
- Auth is optional and minimal: only when `KITCHENFORGE_PASSCODE` is set
  (HttpOnly cookie, 30 days). No user management.
