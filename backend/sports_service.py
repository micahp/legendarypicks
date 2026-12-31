#!/usr/bin/env python3
"""sports_service.py — unified multi-league sports API (ESPN-backed) + prediction store.

ONE service. Replaces the old sportsipy-based `sports_service` and the NBA-only `nba_service`
(now a deprecation stub). All data flows through espn_client (free, reliable, every league).

This file is the thin app shell. As of the 2026-06-27 refactor the routes live in
routers/ (games, players, props, analytics, game_extras) and the shared DB/helpers/models
live in _core.py. See docs/RETRO-2026-06-27.md for why the 2125-line god-file was split.
"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import os
from contextlib import closing


# --- esports API keys: self-hydrate BEFORE importing routers ------------------------------------
# Esports data (PandaScore/GRID/YouTube) silently degrades if this process is launched without its
# API keys — e.g. `npm run dev:backend`, which does NOT source them. On 2026-07-13 a keyless dev
# relaunch dropped every scheduled-match logo (PandaScore enrichment carries them) with no error.
# Make the app self-sufficient: fill any MISSING key from the dev secrets file if it exists (a no-op
# in the prod container, where that file is absent and keys arrive via compose env), then log
# presence loudly so a degraded launch is never silent again. Must run before `from routers ...`
# because routers/esports/grid.py reads GRID_API_KEY at IMPORT time.
def _hydrate_esports_keys():
    keys = ("PANDASCORE_API_KEY", "GRID_API_KEY", "YOUTUBE_API_KEY", "DEEPSEEK_API_KEY",
            "KICK_CLIENT_ID", "KICK_CLIENT_SECRET")
    envfile = "/root/.hermes/.env"
    if any(not os.environ.get(k) for k in keys) and os.path.exists(envfile):
        try:
            with open(envfile) as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith("#") or "=" not in line:
                        continue
                    k, _, v = line.partition("=")
                    if k.strip() in keys and not os.environ.get(k.strip()):
                        os.environ[k.strip()] = v.strip().strip('"').strip("'")
        except Exception:
            pass
    missing = [k for k in keys if not os.environ.get(k)]
    print(f"ESPORTS KEYS: present={[k for k in keys if os.environ.get(k)]} missing={missing}")
    if missing:
        print("=" * 72)
        print(f"WARNING  ESPORTS DEGRADED — missing {missing}. Scheduled-match logos and live "
              f"PandaScore/GRID surfacing will be ABSENT. Source keys before launch.")
        print("=" * 72)


_hydrate_esports_keys()

import espn_client as espn  # noqa: E402  (must import after key hydration; grid.py reads its key at import)
from _core import ALLOWED_ORIGINS, _db, _normalize_name  # noqa: E402  (_normalize_name re-exported for ingest scripts)
from news_editorial import ensure_image_column  # noqa: E402
from routers import (  # noqa: E402
    games,
    players,
    props,
    analytics,
    game_extras,
    esports,
    live_discounts,
    swing_board,
    set_watch,
    parlay_board,
    upcoming_board,
    momentum,
    news,
    plays,
    ufc_picks,
    nfl_offseason,
    nfl_usage,
    nfl_draft_notes,
    nfl_mock_draft,
    nfl_schedule_api,
    watch,
    nfl_model,
    nhl_model,
    nba_model,
    fbs_model,
    home,
)

with closing(_db()) as _con:
    ensure_image_column(_con)
    _con.commit()

app = FastAPI(title="Legendary Picks Sports API", description="Multi-league sports data (ESPN)", version="2.0.0")
print(f"DEBUG: espn_client leagues: {sorted(espn.LEAGUES)}")
app.add_middleware(CORSMiddleware, allow_origins=ALLOWED_ORIGINS, allow_credentials=True,
                   allow_methods=["*"], allow_headers=["*"])

# PWHL before games: /api/{league}/games and its siblings would otherwise answer 404 for it.
from routers import pwhl as pwhl_router  # noqa: E402
app.include_router(pwhl_router.router)
app.include_router(games.router)
from routers.models import nfl as nfl_playoff_odds  # noqa: E402
from routers.games import soccer_form  # noqa: E402
app.include_router(soccer_form.router)
from routers.games import ufc_optimizer  # noqa: E402
app.include_router(ufc_optimizer.router)
app.include_router(players.router)
app.include_router(props.router)
app.include_router(analytics.router)
app.include_router(game_extras.router)
app.include_router(esports.router)
app.include_router(live_discounts.router)
app.include_router(swing_board.router)
app.include_router(set_watch.router)
app.include_router(parlay_board.router)
app.include_router(upcoming_board.router)
app.include_router(momentum.router)
app.include_router(news.router)
app.include_router(plays.router)
app.include_router(ufc_picks.router)
app.include_router(nfl_offseason.router)
app.include_router(nfl_usage.router)
app.include_router(nfl_model.router)
app.include_router(nhl_model.router)
app.include_router(nba_model.router)
from routers import nba_weekly_lineups as nba_weekly_lineups_router  # noqa: E402
app.include_router(nba_weekly_lineups_router.router)
from routers import nba_dfs as nba_dfs_router  # noqa: E402
app.include_router(nba_dfs_router.router)
app.include_router(fbs_model.router)
app.include_router(home.router)
app.include_router(nfl_playoff_odds.router)
app.include_router(nfl_draft_notes.router)
app.include_router(nfl_mock_draft.router)
app.include_router(nfl_schedule_api.router)
app.include_router(watch.router)
from routers import radio as radio_router  # noqa: E402
app.include_router(radio_router.router)
from routers import brackets as brackets_router  # noqa: E402
app.include_router(brackets_router.router)
from routers import compete as compete_router  # noqa: E402
app.include_router(compete_router.router)
from routers import billing as billing_router  # noqa: E402
app.include_router(billing_router.router)
from routers import participation as participation_router  # noqa: E402
app.include_router(participation_router.router)
from routers import discovery as discovery_router  # noqa: E402
app.include_router(discovery_router.router)
from routers import collectibles as collectibles_router  # noqa: E402
from routers import image_audit
app.include_router(collectibles_router.router)
app.include_router(image_audit.router)
# League news engine router registered above (news) — see routers/news.py.


@app.on_event("startup")
def _refuse_unmigrated_database():
    """Refuse to serve a database this build was not migrated for.

    The 2026-08-05 defects each shipped because the database lagged the code:
    ``no such column: pa`` and its siblings are only reachable when the app
    serves a schema it was not built against. Fail loudly at boot instead.
    Migrations are applied as a separate, observable step
    (``backend/migrate_all.py --apply`` targets prod and dev together), never
    implicitly here.

    Tests point LP_DB_PATH at throwaway files and construct routers directly;
    they opt out with LP_SKIP_MIGRATION_CHECK=1 (set in backend/conftest.py).
    """
    if os.environ.get("LP_SKIP_MIGRATION_CHECK") == "1":
        return
    import migrate_all
    from _core import DB as _app_db

    migrate_all.refuse_unmigrated(_app_db)


@app.on_event("startup")
def _start_background_warmers():
    # Keep the lazily-cached esports board fresh without depending on organic traffic (prod has ~0).
    # No-op unless enabled — see routers/esports/slate.ESPORTS_WARMER_INTERVAL_S.
    esports.slate.start_esports_warmer()
