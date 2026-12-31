# Legendary Picks

Legendary Picks is a sports data and prediction product for following live games, player performance, props, league standings, and esports.

This repository began as an FCL / NBA Top Shot experiment. NBA Top Shot moved into the core product space, so Legendary Picks pivoted away from that dependency and became an independent, data-first sports product. The old Flow setup is historical scaffolding, not the product architecture or a supported development path.

## Get the Android app

**[Download the Android beta](https://github.com/micahp/legendarypicks/releases/download/android-beta-7fc079ed/LegendaryPicks-7fc079ed.apk)** and follow the [install steps](docs/INSTALL-ANDROID.md). It needs Android 7 or newer.

## Run the mobile app (iOS / Android)

The Expo SDK 58 app lives in `mobile/`. Install Node.js 22.13+ and a compatible Expo Go app on your phone. From the repository root:

```bash
cd mobile
npm install
npx expo start --go
```

For a phone on a different network (including cellular), use the ngrok tunnel that worked in the December 12 device session:

```bash
cd mobile
npx expo start --go --tunnel ngrok
```

Run the second block from the repository root after installing dependencies, instead of the first block's start command. If Expo requests `@expo/ngrok`, allow it to install; see the [mobile setup guide](mobile/README.md) for manual setup and troubleshooting.

On iPhone, scan the terminal QR code using the regular Camera app and open Expo Go. On Android, use Expo Go's QR scanner. Sign into the same Expo account in the CLI and on the phone. A remote server does not have to appear in the Expo Go project list; use the current session's launch link or QR code. Keep Metro running.

No Mac, Xcode, EAS build, publishing step or Next.js server is needed to launch native Home. It is rendered from `mobile/NativeHome.js` and reads JSON from the existing public `https://legendarypicks.xyz/api` by default. Optional `EXPO_PUBLIC_LP_API_BASE` overrides the API; optional `EXPO_PUBLIC_LP_WEB_ORIGIN` selects a frontend only for legacy web tools opened on demand. Native Home changes appear through Metro, not a web deployment.

See [mobile/README.md](mobile/README.md) for LAN/tunnel commands, dependency checks, connection troubleshooting and internal builds.

## Consumer mobile direction

[Mobile experience and onboarding](docs/specifications/MOBILE-ONBOARDING.md) describes the proposed shift toward discovering athletes through hometowns, schools and shared history, the first Houston walkthrough and how to measure return visits.

## Research and modeling documentation

**Start with the [Legendary Picks handbook](docs/README.md)** for model definitions (SLC, CEG, Gridiron, Liquid AI), versioned model cards, evaluation and research evidence. [Model registry](docs/model-cards/README.md) · [Glossary](docs/architecture/GLOSSARY.md).

## Architecture

```text
Publishers and data releases
        |
        v
Ingest scripts (the only data writers)
        |
        v
SQLite canonical data store
        |
        v
FastAPI /api/*
        |
        v
Next.js application
```

The browser request path is database-backed. It must not scrape ESPN, load large data libraries, or construct replacement data on demand. Source collection belongs in explicit ingest jobs; the UI and API serve published or last-known-good data honestly.

## Repository map

| Location | Responsibility |
| --- | --- |
| `mobile/` | Expo iOS/Android app, native Home and navigation, direct API reads and legacy web tools. |
| `pages/` | Next.js routes: scores, game detail, leagues, players, props, esports, and NFL tools. |
| `components/` | Reusable UI, including score cards, game-detail tabs, league desks, props, and mock draft. |
| `services/sports.ts` | Frontend client for the FastAPI contract. |
| `backend/sports_service.py` | FastAPI application shell; mounts the focused API routers. |
| `backend/routers/` | API endpoints for games, players, props, analytics, news, esports, and league-specific features. |
| `backend/_core.py` | Shared DB access, models, helpers, and API contracts. |
| `backend/ingest_*.py` | Explicit source-to-database ingestion jobs. |
| `backend/data/` | SQLite databases and checked data artifacts. Databases are never baked into an image. |
| `docs/` | Product specifications, runbooks, data contracts, migration plans, and handoffs. |

## Repository root hygiene

Keep the root for project entry points (`README.md`, `AGENTS.md`, `CHANGELOG.md`), source directories, and files required by build, test, configuration or deployment tooling. Put new task briefs and plans in the appropriate `docs/` area, results and evidence in the associated research/report area, and superseded handoffs in the archive. Do not create `TASK-*`, `RESULT-*`, `CODEX-TASK-*`, or other one-off Markdown files at the root. Preserve historical evidence and verify consumers before relocating tracked files.

## Development

[Canonical Python runtime and migration policy](docs/PYTHON-RUNTIME.md). Use centrally provisioned `lp-python`, not an independent backend venv.

The normal development stack is Next.js plus FastAPI:

```bash
# Terminal 1 — from the repository root
npm run dev

# Terminal 2 — backend dependencies live in the project virtualenv
cd backend
lp-python -m uvicorn sports_service:app --reload
```

The frontend proxies `/api/*` through `API_PROXY_TARGET`; use the environment configuration for the active stack rather than hardcoding a backend host in browser code.

For game lookup, API discovery and cutoff-valid NFL snapshot selection, see the [API agent guide](docs/API-AGENT-GUIDE.md).

For managed development, the shared `dev` worktree normally serves the frontend on `:3096` and backend on `:8096`. Production is a separate Docker Compose stack, normally `:3100` and `:8100`. Do not restart, deploy, or migrate either environment as part of ordinary feature work.

## Data and release rules

- Ingest scripts are the only database writers. API handlers and pages are read-only consumers.
- Resolve people, teams, and games using stable source IDs—not display names. Unresolved records go to review; they are not silently duplicated or discarded.
- Code and data promotion are separate steps. A successful build or HTTP 200 does not prove a page has real data.
- Verify a change in the rendered route and against an independent source where correctness matters.
- Keep feature work in an isolated `/root/lp-*` worktree. Preserve concurrent WIP and stage only the intended paths.

## Key documents

- [Project handbook](docs/README.md) — maintained architecture, research and model navigation; start with this README and `AGENTS.md` for onboarding.
- [Former root task and result archive](docs/archive/root-history/README.md) — historical briefs, reports, handoffs, plans and assessments (not current instructions).
- [`AGENTS.md`](AGENTS.md) — mandatory engineering, UI, data, and operations rules.
- [`docs/RUNBOOK-prod-promotion.md`](docs/RUNBOOK-prod-promotion.md) — required procedure before a production promotion.
- [`docs/IDENTITY-SPINE-STATE.md`](docs/IDENTITY-SPINE-STATE.md) — canonical player identity status and safeguards.
- [`docs/SPEC-player-identity-spine.md`](docs/SPEC-player-identity-spine.md) — identity model and migration design.

## Testing

Run focused tests for the surface you change. Backend tests use the backend virtualenv; frontend tests use Jest from the repository root. Before declaring a feature complete, check the real API payload and render the corresponding page in a browser.
