<div align="center">

<img src="docs/screenshots/hero.png" alt="KitchenForge – precise recipe nutrition, cook mode and meal-prep inventory" width="100%">

# KitchenForge

**A self-hosted kitchen companion that tracks what's really on your plate: exact recipe nutrition, a cook mode that accounts for water loss, a freezer inventory that knows when things expire, and AI import that turns a screenshot or cooking video into a calculated recipe, with the cloud model or local LLM of your choice.**

FastAPI · SQLite · SvelteKit · PWA + Android app · runs on a Raspberry Pi

![Python](https://img.shields.io/badge/FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite_WAL-003b57?style=flat-square&logo=sqlite&logoColor=white)
![Svelte](https://img.shields.io/badge/SvelteKit_+_Svelte_5-ff3e00?style=flat-square&logo=svelte&logoColor=white)
![Docker](https://img.shields.io/badge/Docker_Compose-2496ed?style=flat-square&logo=docker&logoColor=white)
![Raspberry Pi](https://img.shields.io/badge/Raspberry_Pi_4-a22846?style=flat-square&logo=raspberrypi&logoColor=white)
![Tests](https://img.shields.io/badge/tests-390_passing-f5a623?style=flat-square)

</div>

---

## Why

Nutrition apps count the *raw* ingredients, but you eat the *cooked* dish. A chili that started at 1.8 kg and simmered down to 1.3 kg has very different macros per 100 g. KitchenForge closes that gap. You weigh the pot after cooking, it subtracts the pot's tare weight and calculates exact values per 100 g cooked. From there it tracks every portion through the fridge and freezer.

## Features

<table>
<tr>
<td width="25%"><img src="docs/screenshots/rezept.png" alt="Recipe"></td>
<td width="25%"><img src="docs/screenshots/kochmodus.png" alt="Cook mode"></td>
<td width="25%"><img src="docs/screenshots/vorrat.png" alt="Pantry"></td>
<td width="25%"><img src="docs/screenshots/kochen-match.png" alt="What can I cook"></td>
</tr>
<tr>
<td align="center"><sub><b>Recipe</b>: live scaling and macros</sub></td>
<td align="center"><sub><b>Cook mode</b>: steps with timers</sub></td>
<td align="center"><sub><b>Pantry</b>: best-before countdown</sub></td>
<td align="center"><sub><b>What can I cook?</b></sub></td>
</tr>
</table>

**🧮 Precise recipe nutrition**
- Ingredient database (BLS/USDA-oriented values per 100 g) with piece weights, fridge and freezer shelf life and freezer suitability.
- **Live scaling** (0.5× to 10×) with macros per portion and in total. The backend recalculates authoritatively on save.
- **Auto-taxonomy:** recipes are tagged on save (protein source, carb base, "high protein", "freezer-friendly"…).

**🍳 Cook mode: raw vs. cooked**
- Each cooking session works on a *snapshot* of the recipe. Adjusting quantities never changes the base recipe.
- Step-by-step view with **timers detected automatically from the text** ("simmer for 45 minutes" → ⏱ 45 min). There is a global timer dock with sound and vibration that stays reliable when the phone goes to sleep.
- Finish by weighing the pot: **cooked weight = gross − tare of the cookware profile** → nutrition per 100 g cooked, plus a **plate calculator** (enter grams, get kcal and macros).

**🧊 Meal prep & freezer inventory**
- Split a cooked dish into containers with known tare weights. The UI shows the remaining amount live and won't let you over-portion.
- **Best-before by the weakest link:** expiry is the shortest shelf life of any ingredient in the dish (fridge days or freezer months).
- A warning before freezing anything that contains an ingredient unsuitable for the freezer. The inventory has a colour-coded countdown.

**🥫 Pantry matching: "What can I cook?"**
- Coverage = matched ingredients ÷ relevant ingredients. Staples (salt, oil…) and optional ingredients never block a recipe.
- 🟢 everything there · 🟡 1–2 missing · ⚪ ≥ 60 %. Recipes that **use up what expires first** rank higher ("uses broccoli").

**📷 Barcodes**
- Barcode scanner (native `BarcodeDetector`) with an **Open Food Facts** lookup and a 90-day SQLite cache.

### 🤖 AI import: from screenshot or video to a calculated recipe

Found a recipe on Instagram, in a cookbook or in a TikTok? Give it to KitchenForge and it becomes a fully calculated recipe:

| Input | What happens |
|---|---|
| **Screenshots / photos** of a recipe | A vision model reads ingredients, amounts, servings and steps |
| **Pasted text** | Same, from text |
| **Screen recording / cooking video** (≤ 3 min) | `ffmpeg` extracts the audio track and up to 8 key frames (scene detection). The speech is transcribed, then one model call combines transcript, frames, caption and screenshots. Text shown on screen wins over what is said, and conflicts are flagged. |
| **Photo of a nutrition label** | Values per 100 g are read into a new ingredient |

**How the pipeline keeps the AI honest**
- **Structured output:** the model has to answer with a JSON schema (`ImportDraft`), and the reply is always validated with Pydantic. If a provider rejects `json_schema`, there is exactly one retry without it.
- **Deterministic post-processing:** ingredient names are matched to the database (exact match, then fuzzy match marked as *uncertain*), and units are converted to grams using piece weights. Macros are calculated by the backend, never by the model.
- **Human in the loop:** the result is always a *draft* in the recipe editor. Anything the model was unsure about (*"amount of oil unreadable"*) appears as a note, and nothing is saved before you review it.
- Videos run as background jobs (one at a time on the Pi), and temporary files are deleted afterwards, also when a job fails.

**Bring your own model: cloud or fully local**
- Works with **any OpenAI-compatible API**: OpenRouter, OpenAI, or a **local model on your home network** via Ollama or LM Studio (`http://192.168.x.x:11434/v1`). With a local model your recipes and photos never leave your home.
- Model search through the provider's `/models` endpoint, with vision-capable models listed first. You can also type any model ID, and there is a one-click connection test. Transcription can use a separate provider.
- AI stays **off until you add a key**. The key lives in a `0600` file on the server (or encrypted in the Android Keystore when the phone makes the call). It is never returned to a client, never logged and never part of a backup. Changing the provider URL requires the key again, so a stored key can't be sent to a new server.

**📱 Android app with offline editing**
- Capacitor shell with the UI built in. It connects to the Pi over the home network and keeps working offline with a read cache plus an **outbox for offline edits** (operation IDs for deduplication, temporary IDs, undo).

<table>
<tr>
<td width="25%"><img src="docs/screenshots/home.png" alt="Recipes"></td>
<td width="25%"><img src="docs/screenshots/kochmodus2.png" alt="Steps"></td>
<td width="25%"><img src="docs/screenshots/zutaten.png" alt="Ingredients"></td>
<td width="25%"><img src="docs/screenshots/einstellungen.png" alt="Settings"></td>
</tr>
</table>

<sub>Screenshots use the built-in seed data. The UI is in German.</sub>

## Architecture

```
 Android phones (PWA or APK)          Raspberry Pi 4 · Docker Compose
 ┌─────────────────────────┐   HTTPS  ┌──────────────────────────────────────┐
 │ SvelteKit UI (Svelte 5) │ ───────▶ │ FastAPI + SQLModel                   │
 │ Service worker / outbox │ Tailscale│  ├─ macros, taxonomy, shelf life,    │
 └─────────────────────────┘  or LAN  │  │  pantry coverage (pure, tested)   │
                                      │  ├─ SQLite (WAL) on a Docker volume  │
                                      │  └─ Open Food Facts · any OpenAI-    │
                                      │     compatible LLM (cloud/Ollama)    │
                                      └──────────────────────────────────────┘
```

- **Single source of truth:** one SQLite database for the whole household. All business logic lives in pure, testable backend services.
- **Security:** an optional passcode login, and the API key is handled as described above.
- **No Google at runtime:** fonts and icons are self-hosted.

## Getting started

```bash
docker compose up --build        # → http://localhost:8000
```

Optional single-user passcode (put it in a local `.env`, never commit it):

```bash
KITCHENFORGE_PASSCODE=your-passcode
```

<details>
<summary><b>Development without Docker</b></summary>

```bash
# Backend (Python 3.11+)
python -m venv .venv && .venv/bin/pip install -r backend/requirements.txt
cd backend && KITCHENFORGE_STATIC_DIR=../frontend/build ../.venv/bin/uvicorn app.main:app --reload

# Frontend
cd frontend && npm install && npm run build   # or: npm run dev

# Tests
cd backend && python -m pytest                # 265 tests
cd frontend && npm test && npm run check      # 125 tests + svelte-check
```

| Variable | Default | Purpose |
|---|---|---|
| `KITCHENFORGE_DB_PATH` | `/app/data/kitchenforge.db` | SQLite file |
| `KITCHENFORGE_STATIC_DIR` | `/app/static` | Frontend build directory |
| `KITCHENFORGE_PASSCODE` | unset | Enables the login |

</details>

<details>
<summary><b>Android app (APK)</b></summary>

`apk/` is a Capacitor shell with the UI built in. On first start it asks for the Pi's IP on the home network and checks `/api/health`. A second address (the Pi's Tailscale IP) can be added in the settings; switch there or in the offline banner. You only need Node and Docker on the PC, not Android Studio.

```bash
cd apk && npm install
npm run apk:keystore   # once; back up ~/.kitchenforge-signing!
npm run apk            # → apk/dist/
```

</details>

## How it was built

I built KitchenForge **spec-first with AI coding agents**, in strictly sequential phases. Each phase ends with a stop, a report and a review before the next one starts.

- [`SPEC.md`](SPEC.md): the binding specification (data model, formulas, edge cases, UI, phase plan)
- [`AGENTS.md`](AGENTS.md): architecture notes and conventions for the agent
- [`REVIEW.md`](REVIEW.md) · [`CHANGES.md`](CHANGES.md) · [`docs/`](docs): code reviews, change log and UX/UI revamp notes

---

<sub>Built by Louis Münch · [MIT License](LICENSE)</sub>
