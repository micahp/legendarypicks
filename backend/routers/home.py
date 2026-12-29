"""Homepage featured payload: the real numbers behind the hero slides and the chain cards.

READ-ONLY. GET /api/home/featured returns every piece the homepage shows, each chosen by a fixed
rule so the same database always gives the same page. Nothing here invents a number: a piece that
cannot be computed is null and `absent` names it with a reason; the frontend hides that slide or
card instead of drawing a placeholder.

Selection rules
  prop       Market receiving_yards, side over, NFL props captured in the last 36 hours that belong
             to a game that has not started (prop_games.start_time after now, UTC; a game with no
             start time is excluded). A finished game's line is never featured. For each
             player take the line offered by the most distinct sources (ties: the most recently
             captured line, then the higher line). Keep players whose line has at least 8 distinct
             sources and at least 20 games of history (the chart, all seasons, from
             routers/props.py prop_history, called as is so hit rates and games equal the prop board
             chart). Pick the highest line; ties by more sources, then lowest player id. If nobody
             qualifies, relax once to at least 5 sources; if still nobody, the prop is null and
             `absent` says why. prop_history reads at most 100 games.
  game       Adopted model only (nfl_model.ADOPTED, label 'v1 points'), locked = 1. The most recent
             game (by gameday, gametime, game_id) with a final score in nfl_schedule and a row in
             projection_grades; if none, the next locked game not yet final whose kickoff is not in
             the past; if none, null. The line is the lock's own snapshot (or the lock row for older
             locks), never the live schedule.
  playoffs   Top five teams by p_playoffs (ties by team code) from the latest complete run, found
             with the same helpers as /api/nfl/playoff-odds. `sims` is the run's own params_json n.
  record     The adopted model's Model Pick win-loss-push for the latest locked season, from
             nfl_model.record_payload; null with no graded pick. no_pick and no_line are not counted.
  chain      player = the featured prop's player with the recency-weighted projection that
             prop_history returns (null when the prop is null); game = the featured game; market =
             the featured game's model win probability beside the market's, from the locked
             moneylines with the vig removed (null if either moneyline is missing); season = the top
             playoff team and the next three.

Spread convention (nflverse): positive spread = home team favored. The featured pick is the Model
Pick from nfl_model.model_pick_for (docs/MODEL-PICK-RULES.md, "NFL order"), built from the same
frozen lock inputs as the Model page, so the two pages cannot disagree. pick_result is its grade
once projection_grades holds the final.
"""
from __future__ import annotations

import datetime as dt
import json
import sqlite3
from contextlib import closing
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Header, HTTPException
from fastapi.responses import FileResponse, JSONResponse

from _core import _db
import check_nfl_schedule_scores as cs
import nfl_metrics as mt
from routers import nfl_model
from routers import props as props_router
from routers.models import nfl as nfl_models

router = APIRouter()

PROP_LEAGUE = "nfl"
PROP_WINDOW_HOURS = 36
PROP_MIN_GAMES = 20
PROP_MARKET = "receiving_yards"
PROP_MIN_SOURCES = (8, 5)      # the rule, then its one stated relaxation
CHART_GAMES = 20
PLAYOFF_TOP_N = 5


def _f(x):
    return None if x is None else float(x)


def _now(now: Optional[dt.datetime]) -> dt.datetime:
    return now or dt.datetime.now(dt.timezone.utc)


def _iso(t: dt.datetime) -> str:
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse_ts(s: Optional[str]) -> Optional[dt.datetime]:
    if not s:
        return None
    try:
        t = dt.datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    except ValueError:
        return None
    return t if t.tzinfo else t.replace(tzinfo=dt.timezone.utc)


# ---------------------------------------------------------------- prop

def featured_prop(con, now: dt.datetime) -> Dict[str, Any]:
    """Return {'prop': dict or None, 'reason': str or None, 'history': raw prop_history or None}."""
    cutoff = _iso(now - dt.timedelta(hours=PROP_WINDOW_HOURS))
    rows = con.execute(
        "SELECT p.id, p.player_id, p.market, p.line, p.captured_at, p.source, p.game_id, g.start_time "
        "FROM props p JOIN prop_games g ON g.id = p.game_id "
        "WHERE g.league = ? AND p.market = ? AND p.side = 'over' AND p.captured_at >= ? "
        "AND g.start_time IS NOT NULL AND p.player_id IS NOT NULL ORDER BY p.captured_at, p.id",
        (PROP_LEAGUE, PROP_MARKET, cutoff)).fetchall()
    # start_time is stored with either a Z or a +00:00 suffix, so compare parsed instants, not strings.
    rows = [r for r in rows if (_parse_ts(r[7]) or now) > now]
    # Per player and line: the distinct sources offering it and its latest capture row.
    lines: Dict[Any, Dict[str, Any]] = {}
    for r in rows:                       # ascending, so the last row per line is the latest
        d = lines.setdefault((r[1], float(r[3])), {"sources": set(), "row": r})
        if r[5]:
            d["sources"].add(r[5])
        d["row"] = r
    # One line per player: most sources, then latest capture, then the higher line.
    consensus: Dict[Any, Any] = {}
    for (player_id, line), d in lines.items():
        stamp = _parse_ts(d["row"][4])
        key = (len(d["sources"]), stamp.timestamp() if stamp else 0.0, line)
        if player_id not in consensus or key > consensus[player_id][0]:
            consensus[player_id] = (key, d["row"], len(d["sources"]))
    best = None
    for min_sources in PROP_MIN_SOURCES:
        # Best first, and stop at the first player with enough history: the same pick as scoring
        # everyone, without reading a game log for every candidate.
        order = sorted(((-float(r[3]), -n_src, player_id, r) for player_id, (key, r, n_src)
                        in consensus.items() if n_src >= min_sources), key=lambda t: t[:3])
        for _, neg_src, player_id, r in order:
            h = props_router.prop_history(player_id=player_id, market=PROP_MARKET, line=float(r[3]),
                                          side="over", league=PROP_LEAGUE)
            if h.get("error") or not h.get("games") or len(h["games"]) < PROP_MIN_GAMES:
                continue
            best = (r, h, -neg_src)
            break
        if best is not None:
            break
    if best is None:
        return {"prop": None, "history": None,
                "reason": "no upcoming game has a widely offered receiving yards line"}
    r, h, n_sources = best
    game = con.execute("SELECT home, away, date, start_time FROM prop_games WHERE id = ?",
                       (r[6],)).fetchone()
    recent = list(reversed(h["games"][:CHART_GAMES]))      # oldest first for the chart
    prop = {
        "player_id": h["player_id"], "player": h["player"], "team": h["team"],
        "market": h["market"], "line": float(r[3]), "side": "over",
        "matchup": ({"home": game[0], "away": game[1], "date": game[2], "start_time": game[3]}
                    if game else None),
        "hit_rate": h["hit_rate"], "hit_rate_n": h["hit_rate_n"],
        **({"hit_rate_pushes": h["hit_rate_pushes"]} if "hit_rate_pushes" in h else {}),
        "games": [{"date": g["date"], "opponent": g["opponent"], "home": g["home"],
                   "value": g["value"], "hit": g["hit"]} for g in recent],
        "sources": n_sources,
        "source": {"line": "props board, offered by %d sources" % n_sources,
                   "history": "player game logs via /api/props/history",
                   "as_of": r[4]},
    }
    return {"prop": prop, "history": h, "reason": None}


# ---------------------------------------------------------------- game

def _no_vig(home_ml, away_ml) -> Optional[float]:
    """Home win probability from two American moneylines with the vig removed."""
    if home_ml is None or away_ml is None:
        return None

    def imp(ml):
        ml = float(ml)
        if ml == 0:
            return None
        return 100.0 / (ml + 100.0) if ml > 0 else -ml / (-ml + 100.0)

    h, a = imp(home_ml), imp(away_ml)
    if h is None or a is None or h + a <= 0:
        return None
    return h / (h + a)


def featured_game(con, now: dt.datetime) -> Dict[str, Any]:
    rows = con.execute(
        "SELECT g.game_id, g.season, g.week, g.home, g.away, g.proj_home, g.proj_away, "
        "       g.proj_margin, g.proj_total, g.p_home_win, g.locked_at, g.market_spread, "
        "       g.market_total, s.snapshot_id, s.spread_line, s.total_line, s.home_moneyline, "
        "       s.away_moneyline, s.captured_at, pg.margin_err, pg.actual_home, pg.actual_away, "
        "       sc.gameday, sc.gametime, sc.home_score, sc.away_score, sc.result "
        "FROM game_projections g "
        "JOIN model_runs r ON r.run_id = g.run_id AND r.status = 'ok' "
        "JOIN nfl_schedule sc ON sc.game_id = g.game_id "
        "LEFT JOIN nfl_line_snapshots s ON s.snapshot_id = g.line_snapshot_id "
        "LEFT JOIN projection_grades pg ON pg.league = g.league AND pg.game_id = g.game_id "
        "     AND pg.model_version = g.model_version "
        "WHERE g.league = 'nfl' AND g.locked = 1 AND g.model_version = ?",
        (nfl_model.ADOPTED,)).fetchall()
    graded, upcoming = [], []
    for r in rows:
        final = r["home_score"] is not None and r["away_score"] is not None and r["result"] is not None
        kick = cs.kickoff_utc(r["gameday"], r["gametime"]) if r["gameday"] else None
        order = (r["gameday"] or "", r["gametime"] or "", r["game_id"])
        if final and r["margin_err"] is not None:
            graded.append((order, r, kick))
        elif not final and kick is not None and kick >= now:
            upcoming.append((order, r, kick))
    if graded:
        _, r, kick = max(graded, key=lambda t: t[0])
    elif upcoming:
        _, r, kick = min(upcoming, key=lambda t: t[0])
    else:
        return {"game": None,
                "reason": "no locked game of the adopted model has a final score and grade, "
                          "and none is upcoming"}
    names = {x[0]: x[1] for x in con.execute(
        "SELECT team, team_name FROM nfl_teams WHERE season = ?", (r["season"],))}
    snap = r["snapshot_id"] is not None
    # The frozen lines, COALESCE(snapshot, lock row): the same inputs the Model page and grader use.
    spread = _f(r["spread_line"] if r["spread_line"] is not None else r["market_spread"])
    total = _f(r["total_line"] if r["total_line"] is not None else r["market_total"])
    margin = _f(r["proj_margin"])
    final = (r["home_score"] is not None and r["away_score"] is not None and r["result"] is not None)
    has_scores = r["proj_home"] is not None and r["proj_away"] is not None
    pick = nfl_model.model_pick_for(nfl_model.StrengthTiers(con, r["season"]), r["gameday"],
                                    r["home"], r["away"], spread, total, margin,
                                    _f(r["proj_total"]))
    graded = r["margin_err"] is not None
    game = {
        "game_id": r["game_id"], "season": r["season"], "week": r["week"],
        "home": r["home"], "away": r["away"],
        "home_name": names.get(r["home"]), "away_name": names.get(r["away"]),
        "kickoff_utc": _iso(kick) if kick else None,
        "proj_home": _f(r["proj_home"]) if has_scores else None,
        "proj_away": _f(r["proj_away"]) if has_scores else None,
        "our_margin": margin, "our_total": _f(r["proj_total"]),
        "p_home_win": _f(r["p_home_win"]),
        "market_spread": spread,
        "pick": pick,
        "final": {"home": _f(r["home_score"]), "away": _f(r["away_score"])} if final else None,
        "pick_result": mt.grade_pick(pick, r["actual_home"], r["actual_away"]) if graded else None,
        "model_label": nfl_model.describe(None, nfl_model.ADOPTED)["label"],
        "source": {"projection": "locked projection, %s" % nfl_model.ADOPTED,
                   "line": "nfl_line_snapshots" if snap else "lock row",
                   "as_of": r["locked_at"]},
        "_market_p_home": _no_vig(r["home_moneyline"], r["away_moneyline"]) if snap else None,
    }
    return {"game": game, "reason": None}


# ---------------------------------------------------------------- record

def featured_record(con) -> Dict[str, Any]:
    """Adopted model's Model Pick tally for the latest locked season (nfl_model.record_payload).
    `games` counts win + loss + push only; no_pick and no_line are not in it."""
    row = con.execute("SELECT MAX(g.season) FROM game_projections g "
                      "JOIN model_runs r ON r.run_id = g.run_id AND r.status = 'ok' "
                      "WHERE g.league = 'nfl' AND g.locked = 1").fetchone()
    if row is None or row[0] is None:
        return {"record": None, "reason": "no locked NFL projection exists"}
    season = int(row[0])
    mine = [r for r in nfl_model.record_payload(con, season) if r["version"] == nfl_model.ADOPTED]
    if not mine or not mine[0]["pick"]:
        return {"record": None, "reason": "no graded game for the adopted model in %d" % season}
    tally = mine[0]["pick"]
    w, l, p = tally["win"], tally["loss"], tally["push"]
    if w + l + p == 0:
        return {"record": None, "reason": "no graded Model Pick for the adopted model"}
    return {"record": {"season": season, "win": w, "loss": l, "push": p, "games": w + l + p,
                       "model_label": mine[0]["label"],
                       "source": {"table": "projection_grades", "model_version": nfl_model.ADOPTED}},
            "reason": None}


# ---------------------------------------------------------------- playoff odds

def featured_playoffs(con) -> Dict[str, Any]:
    try:
        season = nfl_models._season(con, None, "playoff_odds")
        run = nfl_models._latest_complete_run(con, "playoff_odds", season, None, None, 32)
        identity = nfl_models._team_identity(con, season)
    except HTTPException as e:
        return {"playoff_odds": None, "reason": str(e.detail)}
    rows = con.execute(
        "SELECT team, p_playoffs FROM playoff_odds WHERE run_id = ? AND p_playoffs IS NOT NULL",
        (run["run_id"],)).fetchall()
    rows = sorted(rows, key=lambda x: (-x[1], x[0]))[:PLAYOFF_TOP_N]
    if len(rows) < PLAYOFF_TOP_N:
        return {"playoff_odds": None, "reason": "the latest run has fewer than %d teams with odds"
                                                % PLAYOFF_TOP_N}
    sims = None
    p = con.execute("SELECT params_json FROM model_runs WHERE run_id = ?", (run["run_id"],)).fetchone()
    if p and p[0]:
        try:
            n = json.loads(p[0]).get("n")
            sims = int(n) if isinstance(n, (int, float)) else None
        except (ValueError, TypeError):
            sims = None
    return {"playoff_odds": {
        "season": run["season"], "week": run["week"], "teams_in_run": run["teams"], "sims": sims,
        "top": [{"team": t, "team_name": identity[t]["team_name"], "p_playoffs": float(pp)}
                for t, pp in rows],
        "source": {"table": "playoff_odds", "model_version": run["model_version"],
                   "run_id": run["run_id"], "as_of": run["as_of"]}}, "reason": None}


# ---------------------------------------------------------------- payload

def featured_payload(
    con,
    now: Optional[dt.datetime] = None,
    fp: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    now = _now(now)
    con.row_factory = sqlite3.Row
    absent: Dict[str, str] = {}
    fp = featured_prop(con, now) if fp is None else fp
    fg = featured_game(con, now)
    fo = featured_playoffs(con)
    fr = featured_record(con)
    prop, game, odds = fp["prop"], fg["game"], fo["playoff_odds"]
    for name, piece, reason in (("prop", prop, fp["reason"]), ("game", game, fg["reason"]),
                                ("playoff_odds", odds, fo["reason"])):
        if piece is None:
            absent[name] = reason

    if fr["record"] is None:
        absent["record"] = fr["reason"]
    market_p = game.pop("_market_p_home") if game else None
    player_chain = None
    if prop is not None and fp["history"].get("projection") is not None:
        player_chain = {"player": prop["player"], "market": prop["market"], "line": prop["line"],
                        "matchup": prop["matchup"], "projection": fp["history"]["projection"],
                        "games": len(fp["history"]["games"]), "source": {
                            "projection": "recency-weighted mean of the player's game log "
                                          "(analytics/projections.py)", "as_of": prop["source"]["as_of"]}}
    if player_chain is None:
        absent["chain.player"] = absent.get("prop") or "the featured prop has no projection"
    market_chain = None
    if game is not None and market_p is not None:
        market_chain = {"home": game["home"], "away": game["away"], "home_name": game["home_name"],
                        "away_name": game["away_name"], "model_p_home_win": game["p_home_win"],
                        "market_p_home_win": market_p,
                        "source": {"model": game["source"]["projection"],
                                   "market": "locked moneylines, vig removed",
                                   "as_of": game["source"]["as_of"]}}
    if market_chain is None:
        absent["chain.market"] = absent.get("game") or "the featured game has no locked moneylines"
    season_chain = None
    if odds is not None:
        season_chain = {"top": odds["top"][0], "next": odds["top"][1:4], "sims": odds["sims"],
                        "week": odds["week"], "source": odds["source"]}
    return {"contract": "home-featured-v1", "generated_at": _iso(now),
            "prop": prop, "game": game, "playoff_odds": odds, "record": fr["record"],
            "chain": {"player": player_chain, "game": game, "market": market_chain,
                      "season": season_chain},
            "absent": absent}


# The prop preview is generated by the scheduled home_prop_refresh job and stored in the database.
# This endpoint reads that published row; the short process cache bounds repeated payload work.
PROP_CACHE_TABLE = "home_prop_cache"
NO_PREVIEW = {
    "prop": None,
    "history": None,
    "reason": "the prop preview has not been generated yet",
}


def prop_cache_read(con) -> Optional[Any]:
    """Return (generated_at, prop block), or None before the first scheduled refresh."""
    if con.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
        (PROP_CACHE_TABLE,),
    ).fetchone() is None:
        return None
    row = con.execute(
        f"SELECT generated_at, payload FROM {PROP_CACHE_TABLE} WHERE id=1"
    ).fetchone()
    return None if row is None else (row[0], json.loads(row[1]))


def prop_cache_write(con, now: dt.datetime, fp: Dict[str, Any]) -> None:
    """Publish a preview into the migration-created cache table."""
    con.execute(
        f"INSERT OR REPLACE INTO {PROP_CACHE_TABLE} (id, generated_at, payload) "
        "VALUES (1, ?, ?)",
        (_iso(now), json.dumps(fp)),
    )
    con.commit()


CACHE_SECONDS = 300
_cache: Dict[str, Any] = {"at": 0.0, "payload": None}


@router.get("/api/home/featured")
def home_featured():
    import time
    if _cache["payload"] is None or time.monotonic() - _cache["at"] > CACHE_SECONDS:
        with closing(_db()) as con:
            con.row_factory = sqlite3.Row
            stored = prop_cache_read(con)
            fp = stored[1] if stored else dict(NO_PREVIEW)
            _cache["payload"] = featured_payload(con, fp=fp)
        _cache["at"] = time.monotonic()
    return JSONResponse(_cache["payload"], headers={"X-LP-Data-Source": "db"})


# ── the homepage edition: pregame stories and prop research (home_edition.py) ─────────────

EDITION_CACHE_SECONDS = 60
_edition_cache: Dict[str, Any] = {"at": 0.0, "payload": None, "health_revision": None}


def _edition(con) -> Dict[str, Any]:
    global _edition_cache
    import time
    import home_edition
    import prop_provider_health
    now = dt.datetime.now(dt.timezone.utc)
    revision = prop_provider_health.revision(con, now)
    cached = _edition_cache
    if (cached["payload"] is not None and cached["health_revision"] == revision
            and time.monotonic() - cached["at"] <= EDITION_CACHE_SECONDS):
        return cached["payload"]
    payload = home_edition.build(con, now=now)
    # Store the response and its revision together even when another request rebuilds it.
    _edition_cache = {"payload": payload, "at": time.monotonic(), "health_revision": revision}
    return payload


@router.get("/api/home/edition")
def home_edition_payload():
    with closing(_db()) as con:
        con.row_factory = sqlite3.Row
        payload = _edition(con)
    return JSONResponse(payload, headers={"X-LP-Data-Source": "db"})


LIVE_CACHE_SECONDS = 30
_live_cache: Dict[str, Any] = {"at": 0.0, "payload": None}


@router.get("/api/home/live")
def home_live_payload():
    """The homepage's once-a-minute refresh: scoreboard rows and stored clip metadata, read in
    bulk (home_live.py). Research, leads and stories stay on the 60-second edition."""
    import time
    import home_live
    if _live_cache["payload"] is None or time.monotonic() - _live_cache["at"] > LIVE_CACHE_SECONDS:
        with closing(_db()) as con:
            con.row_factory = sqlite3.Row
            _live_cache["payload"] = home_live.live(con)
        _live_cache["at"] = time.monotonic()
    return JSONResponse(_live_cache["payload"], headers={"X-LP-Data-Source": "db", "Cache-Control": "no-store"})


@router.get("/api/editorial/{name}")
def editorial_file(name: str):
    """A published library image (editorial_images.py). Served by the backend from the writable
    media folder, so an image the pipeline publishes shows without rebuilding the frontend.
    Names are content-hashed, so they never change and can be cached for a year."""
    import editorial_images
    if not editorial_images.safe_file(name):
        raise HTTPException(status_code=404, detail="Not found")
    path = editorial_images.MEDIA / name
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Not found")
    media = "image/png" if name.endswith(".png") else "image/webp" if name.endswith(".webp") else "image/jpeg"
    return FileResponse(path, media_type=media, headers={"Cache-Control": "public, max-age=31536000, immutable"})


@router.get("/api/home/research")
def home_research(q: str = "", league: str = "", offset: int = 0, limit: int = 25,
                  authorization: Optional[str] = Header(default=None)):
    """Search today's board. A Legendary Pro account (entitlements.account_is_pro) gets every
    row's windows; everyone else gets them on the free cards only."""
    import entitlements
    import home_edition
    pro = entitlements.account_is_pro(authorization)
    limit = max(1, min(int(limit), 50))
    offset = max(0, int(offset))
    with closing(_db()) as con:
        con.row_factory = sqlite3.Row
        return home_edition.research(con, q=q[:80], league=league[:10], offset=offset, limit=limit,
                                     edition=_edition(con), pro=pro)


@router.post("/api/home/research-open")
def home_research_open(body: Dict[str, Any]):
    """Count one opened research chart (the Trending research section reads these)."""
    import home_edition
    try:
        player_id = int(body.get("player_id"))
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="player_id must be a number")
    with closing(_db()) as con:
        ok = home_edition.record_open(con, str(body.get("league") or ""), player_id,
                                      str(body.get("market") or ""), dt.datetime.now(dt.timezone.utc))
    if not ok:
        raise HTTPException(status_code=400, detail="not a prop key")
    return {"ok": True}
