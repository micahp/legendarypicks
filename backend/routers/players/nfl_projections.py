"""nfl_projections -- Spec B section 6 API: version 2 player projections, ESPN beside them, and the record.

GET /api/nfl/projections/player/{player_id}   the coming game: v2 scenarios, Marcel-lite, ESPN's, optional P(over)
GET /api/nfl/projections?week=&season=        the slate (base scenario, v2 beside ESPN)
GET /api/nfl/projections/record?season=       graded record per week and stat: v2 vs Marcel-lite vs ESPN

Rows come from player_projections written by nfl_player_projections_job.py and capture_espn_weekly_projections.py.
For each (game, player, stat, scenario, model_version) the latest run is shown. A projection is conditional on the
player playing; p_plays is how likely that is. Nothing here computes a projection on a request except the P(over),
which is simulated from the stored means with a fixed seed.
"""
import math
import json
import sqlite3
import nfl_fantasy_lifecycle as lifecycle
from contextlib import closing
from typing import Optional

from fastapi import APIRouter, HTTPException, Query

from . import router

MARKET_STAT = {"receiving_yards": "rec_yds", "receptions": "rec", "receiving_tds": "rec_td", "targets": "tgt"}
PASS_MARKET_STAT = {"passing_yards": "pass_yds", "pass_attempts": "att", "pass_completions": "cmp",
                    "passing_touchdowns": "pass_td"}
V2, MARCEL, ESPN = "v2", "marcel-lite", "espn-weekly"
MODELS = (V2, "v2-platt")


def _calibration_map(con, season, week, model="v2-platt"):
    """(a, b) for the week's forward Platt map, or None when there is no map (serve the raw number)."""
    try:
        row = con.execute(
            "SELECT a, b, n_items, fitted_at_utc FROM nfl_prop_calibration "
            "WHERE season=? AND week=? AND model_version=?", (season, week, model)).fetchone()
    except sqlite3.OperationalError:
        return None
    return {"a": row[0], "b": row[1], "n_items": row[2], "fitted_at_utc": row[3]} if row else None


def _logistic(a, b, p):
    """Platt map on the logit scale: sigmoid(a * logit(p) + b)."""
    p = min(max(p, 1e-9), 1 - 1e-9)
    z = a * math.log(p / (1.0 - p)) + b
    if z >= 0:
        return 1.0 / (1.0 + math.exp(-z))
    e = math.exp(z)
    return e / (1.0 + e)


def _db_pkg():
    from routers.players import _db as _pkg
    return _pkg()


def _latest(con, season, week, player_id=None):
    sql = ("SELECT pp.game_id, pp.player_id, pp.team, pp.stat, pp.mean, pp.median, pp.p10, pp.p90, pp.scenario, "
           "pp.model_version, pp.p_plays, pp.as_of, pp.run_id FROM player_projections pp JOIN ("
           "SELECT game_id g, player_id p, stat s, scenario sc, model_version mv, MAX(as_of) m FROM player_projections "
           "WHERE league='nfl' AND season=? AND week=?" + (" AND player_id=?" if player_id else "") +
           " GROUP BY 1,2,3,4,5) x ON pp.game_id=x.g AND pp.player_id=x.p AND pp.stat=x.s AND pp.scenario=x.sc "
           "AND pp.model_version=x.mv AND pp.as_of=x.m WHERE pp.league='nfl' AND pp.season=? AND pp.week=?")
    args = [season, week] + ([player_id] if player_id else []) + [season, week]
    return con.execute(sql, args).fetchall()


def _line(row):
    return {"mean": row[4], "median": row[5], "p10": row[6], "p90": row[7]}


@router.get("/api/nfl/projections/player/{player_id}")
def nfl_player_projection(player_id: int, week: Optional[int] = Query(None), season: Optional[int] = Query(None),
                          market: Optional[str] = Query(None), line: Optional[float] = Query(None),
                          model: str = V2):
    if model not in MODELS:
        raise HTTPException(400, "unknown model %r; choose one of %s" % (model, ", ".join(MODELS)))
    with closing(_db_pkg()) as con:
        player = con.execute("SELECT id, name, team FROM players WHERE id=? AND league='nfl'", (player_id,)).fetchone()
        if not player:
            raise HTTPException(404, "Player not found")
        if week is None or season is None:
            nxt = con.execute(
                "SELECT pp.season, pp.week FROM player_projections pp JOIN nfl_schedule s ON s.game_id=pp.game_id "
                "WHERE pp.player_id=? AND pp.model_version='v2' AND s.home_score IS NULL "
                "ORDER BY pp.season, pp.week LIMIT 1", (player_id,)).fetchone()
            if nxt is None:
                return {"player_id": player_id, "name": player[1], "projection": None,
                        "reason": "no version 2 projection for an unplayed game"}
            season, week = nxt
        rows = _latest(con, season, week, player_id)
        if not rows:
            return {"player_id": player_id, "name": player[1], "season": season, "week": week, "projection": None,
                    "reason": "no version 2 projection for this week (fewer than 3 earlier games, listed Out or "
                              "Doubtful, not a running back, wide receiver or tight end, or not the team's "
                              "expected passer)"}
        game_id = rows[0][0]
        out = {"player_id": player_id, "name": player[1], "team": rows[0][2], "season": season, "week": week,
               "game_id": game_id, "model": "v2", "scenarios": {}, "marcel": {}, "espn": {}, "p_plays": None,
               "as_of": None, "conditional_on_playing": True}
        for r in rows:
            if r[9] == V2:
                out["scenarios"].setdefault(r[8], {})[r[3]] = _line(r)
                out["p_plays"], out["as_of"] = r[10], r[11]
            elif r[9] == MARCEL:
                out["marcel"][r[3]] = r[4]
            elif r[9] == ESPN:
                out["espn"][r[3]] = r[4]
        if market and line is not None:
            stat = MARKET_STAT.get(market)
            base = out["scenarios"].get("base", {})
            if stat and {"tgt", "rec", "rec_yds", "rec_td"} <= set(base):
                import nfl_player_projection_v2 as eng
                t = base["tgt"]["mean"]
                if t > 0:
                    draws = eng.simulate(t, base["rec"]["mean"] / t,
                                         base["rec_yds"]["mean"] / base["rec"]["mean"] if base["rec"]["mean"] > 0 else 0.0,
                                         base["rec_td"]["mean"] / t, n=4000, seed=7)
                    out["prob_over"] = {"market": market, "line": line, "p_over": round(
                        eng.summarize(draws, {"rec": 0, "rec_yds": 1, "rec_td": 2, "tgt": 3}[stat], line)["p_over"], 4),
                        "given": "plays"}
            pstat = PASS_MARKET_STAT.get(market)
            if pstat and set(PASS_MARKET_STAT.values()) <= set(base):
                import nfl_player_projection_v2 as eng
                a = base["att"]["mean"]
                c = base["cmp"]["mean"]
                if a > 0:
                    draws = eng.simulate_qb(a, c / a, base["pass_yds"]["mean"] / c if c > 0 else 0.0,
                                            base["pass_td"]["mean"] / a, n=4000, seed=7)
                    out["prob_over"] = {"market": market, "line": line, "p_over": round(
                        eng.summarize(draws, {"cmp": 0, "pass_yds": 1, "pass_td": 2, "att": 3}[pstat], line)["p_over"], 4),
                        "given": "plays"}
        po = out.get("prob_over")
        if po is not None and model == "v2-platt":
            cmap = _calibration_map(con, season, week)
            po["p_over_raw"] = po["p_over"]
            if cmap:
                po["p_over"] = round(_logistic(cmap["a"], cmap["b"], po["p_over"]), 4)
                po["calibration"] = dict(cmap, status="applied")
            else:
                po["calibration"] = {"status": "raw_no_map",
                                     "note": "no earlier graded week to fit on; served raw, not calibrated"}
        out["model"] = model
        return out


@router.get("/api/nfl/projections")
def nfl_projection_slate(week: Optional[int] = Query(None), season: Optional[int] = Query(None)):
    with closing(_db_pkg()) as con:
        if season is None:
            season = con.execute("SELECT MAX(season) FROM player_projections").fetchone()[0]
        weeks = [w for (w,) in con.execute(
            "SELECT DISTINCT week FROM player_projections WHERE league='nfl' AND season=? AND model_version='v2' "
            "ORDER BY week", (season,))]
        if week is None:
            week = weeks[-1] if weeks else None
        if week is None:
            return {"season": season, "week": None, "weeks": [], "conditional_on_playing": True, "players": []}
        names = {pid: (n, pos) for pid, n, pos in con.execute(
            "SELECT id, name, position FROM players WHERE league='nfl'")}
        by = {}
        for r in _latest(con, season, week):
            if r[8] != "base":
                continue
            e = by.setdefault((r[0], r[1]), {"game_id": r[0], "player_id": r[1], "team": r[2],
                                             "name": names.get(r[1], ("", ""))[0], "position": names.get(r[1], ("", ""))[1],
                                             "p_plays": None, "v2": {}, "marcel": {}, "espn": {}})
            if r[9] == V2:
                e["v2"][r[3]] = _line(r)
                e["p_plays"] = r[10]
            elif r[9] == MARCEL:
                e["marcel"][r[3]] = r[4]
            elif r[9] == ESPN:
                e["espn"][r[3]] = r[4]
        players = sorted((e for e in by.values() if e["v2"]),
                         key=lambda e: -(e["v2"].get("rec_yds") or {"mean": 0})["mean"])
    return {"season": season, "week": week, "weeks": weeks, "conditional_on_playing": True, "players": players}


@router.get("/api/nfl/projections/record")
def nfl_projection_record(season: Optional[int] = Query(None)):
    """Graded error per week and stat; versions are compared on the same player-games only."""
    import grade_nfl_player_projections as grader
    with closing(_db_pkg()) as con:
        if season is None:
            season = con.execute("SELECT MAX(season) FROM player_projection_grades").fetchone()[0]
        weeks = [w for (w,) in con.execute(
            "SELECT DISTINCT week FROM player_projection_grades WHERE season=? ORDER BY week", (season,))]
        out = []
        for w in weeks:
            present = sorted({v for (v,) in con.execute(
                "SELECT DISTINCT model_version FROM player_projection_grades WHERE season=? AND week=? AND scenario='base'",
                (season, w))})
            counts = {v: dict(zip(("graded", "dnp"), con.execute(
                "SELECT COUNT(DISTINCT CASE WHEN played=1 THEN game_id||'|'||player_id END), "
                "COUNT(DISTINCT CASE WHEN played=0 THEN game_id||'|'||player_id END) FROM player_projection_grades "
                "WHERE season=? AND week=? "
                "AND model_version=? AND scenario='base'", (season, w, v)).fetchone())) for v in present}
            out.append({"week": w, "counts": counts,
                        "stats": grader.summary(con, season, w, versions=present)})
        return {"season": season, "weeks": out,
                "note": "Errors are mean absolute error and bias (projection minus actual) over the player-games every "
                        "listed version projected and the player played. Players who did not play are not scored."}


FANTASY_FORMATS = ("ppr", "half_ppr", "standard")
FANTASY_POSITIONS = ("QB", "RB", "WR", "TE", "FLEX")
OPPORTUNITY_V1 = "opportunity-fantasy-v1"


def _fantasy_scope(con, season, week):
    return lifecycle.upcoming_scope(con, season, week)


def _fantasy_view(con, season, week, scoring_format, *, now=None):
    """Compose latest complete game slices, never individual rows from different runs."""
    now = now or lifecycle.utcnow()
    schedule = lifecycle.week_games(con, season, week)
    chosen = {}
    query = (
        "SELECT DISTINCT p.game_id,r.run_id,r.as_of,r.generated_at,r.source_status,"
        "r.input_sha256,r.history_sha256,r.source_manifest_json "
        "FROM nfl_fantasy_projection_runs r JOIN nfl_fantasy_projections p ON p.run_id=r.run_id "
        "WHERE r.league='nfl' AND r.season=? AND r.week=? AND r.model_version=? AND p.scoring_format=?")
    for gid, rid, as_of, generated, status, input_hash, history_hash, manifest in con.execute(
            query, (season, week, OPPORTUNITY_V1, scoring_format)):
        if gid not in schedule or status != "prospective_verified":
            continue
        try:
            captured, written = lifecycle.instant(as_of), lifecycle.instant(generated)
        except (ValueError, TypeError, AttributeError):
            continue
        start, scored = schedule[gid]
        if not captured <= written <= now or written >= start:
            continue
        # A score without a credible elapsed kickoff is inconsistent; do not serve.
        if scored and start > now:
            continue
        key = (captured, written, rid)
        if gid not in chosen or key > chosen[gid][0]:
            chosen[gid] = (key, {"run_id": rid, "as_of": as_of, "generated_at": generated,
                                "source_status": status, "input_sha256": input_hash,
                                "history_sha256": history_hash,
                                "locked": start <= now or scored,
                                "stale": start > now and now - captured > lifecycle.MAX_INPUT_AGE,
                                "source_manifest": json.loads(manifest)})
    players = []
    ids = sorted({v[1]["run_id"] for v in chosen.values()})
    if ids:
        sql = ("SELECT p.run_id,p.game_id,p.player_id,COALESCE(NULLIF(p.player_name,''),players.name),"
               "p.team,p.opponent,p.position,p.fantasy_points,p.availability,p.p_available,p.prior_games,p.stats_json "
               "FROM nfl_fantasy_projections p LEFT JOIN players ON players.id=p.player_id "
               "WHERE p.scoring_format=? AND p.run_id IN (" + ",".join("?" for _ in ids) + ")")
        for rid, gid, pid, name, team, opp, pos, points, avail, prob, prior, stats in con.execute(
                sql, [scoring_format, *ids]):
            if gid not in chosen or chosen[gid][1]["run_id"] != rid:
                continue
            evidence = chosen[gid][1]
            players.append({"game_id": gid, "player_id": pid, "name": name, "team": team,
                            "opponent": opp, "position": pos, "projected_fantasy_points": points,
                            "availability": avail, "p_available": prob, "prior_games": prior,
                            "projected_stats": json.loads(stats), "run_id": rid,
                            "as_of": evidence["as_of"], "generated_at": evidence["generated_at"],
                            "source_status": evidence["source_status"],
                            "locked": evidence["locked"], "stale": evidence["stale"]})
    lifecycle.rank_rows(players)
    games = {gid: data for gid, (_, data) in chosen.items()}
    # Keep original per-game provenance. A composed view is not itself a forecast run.
    latest = max(chosen.values(), default=None, key=lambda value: value[0])
    single = latest[1] if latest and len(ids) == 1 else {}
    public_games = {gid: {k: v for k, v in data.items() if k != "source_manifest"}
                    for gid, data in games.items()}
    missing = sorted(set(schedule) - set(games))
    return {"model": OPPORTUNITY_V1, "season": season, "week": week,
            "format": scoring_format, "run_id": single.get("run_id"), "run_ids": ids,
            "as_of": latest[1]["as_of"] if latest else None,
            "generated_at": latest[1]["generated_at"] if latest else None,
            "source_status": latest[1]["source_status"] if latest else None,
            "input_sha256": single.get("input_sha256"), "history_sha256": single.get("history_sha256"),
            "projection_count": len(players), "games_expected": len(schedule), "games_covered": len(games),
            "missing_games": missing, "stale_games": sorted(gid for gid, data in games.items() if data["stale"]),
            "game_forecasts": public_games, "players": players}


@router.get("/api/nfl/fantasy-projections")
def nfl_fantasy_projection_slate(
    week: Optional[int] = Query(None), season: Optional[int] = Query(None),
    scoring_format: str = Query("ppr", alias="format"),
    position: Optional[str] = Query(None),
):
    scoring_format = scoring_format.lower()
    position = position.upper() if position else None
    if scoring_format not in FANTASY_FORMATS:
        raise HTTPException(400, "format must be ppr, half_ppr, or standard")
    if position and position not in FANTASY_POSITIONS:
        raise HTTPException(400, "position must be QB, RB, WR, TE, or FLEX")
    with closing(_db_pkg()) as con:
        try:
            season, week = _fantasy_scope(con, season, week)
            if season is None or week is None:
                return {"model": OPPORTUNITY_V1, "season": season, "week": week,
                        "format": scoring_format, "position": position, "ready": False,
                        "reason": "no upcoming regular-season games", "players": []}
            view = _fantasy_view(con, season, week, scoring_format)
            players = []
            for p in view["players"]:
                if position == "FLEX" and p["position"] not in ("RB", "WR", "TE"):
                    continue
                if position and position != "FLEX" and p["position"] != position:
                    continue
                rank = p["flex_rank"] if position == "FLEX" else p["position_rank"]
                players.append(dict(p, rank=rank,
                                    fantasy_tier=(f"FLEX{(rank-1)//12+1}" if position == "FLEX" and rank
                                                  else p["fantasy_tier"])))
            return dict(view, position=position or "ALL", ready=bool(players),
                        reason=None if players else "no Opportunity V1 forecasts for this week and filter",
                        rank_basis="flex" if position == "FLEX" else "position", players=players)
        except sqlite3.OperationalError as exc:
            if "nfl_fantasy_projection" in str(exc):
                return {"model": OPPORTUNITY_V1, "season": season, "week": week,
                        "format": scoring_format, "position": position, "ready": False,
                        "reason": "Opportunity V1 projection storage has not been migrated", "players": []}
            raise


@router.get("/api/nfl/fantasy-projections/player/{player_id}")
def nfl_player_fantasy_projection(
    player_id: int, week: Optional[int] = Query(None), season: Optional[int] = Query(None),
    scoring_format: str = Query("ppr", alias="format"),
):
    scoring_format = scoring_format.lower()
    if scoring_format not in FANTASY_FORMATS:
        raise HTTPException(400, "format must be ppr, half_ppr, or standard")
    with closing(_db_pkg()) as con:
        player = con.execute("SELECT id,name FROM players WHERE id=? AND league='nfl'", (player_id,)).fetchone()
        if not player:
            raise HTTPException(404, "Player not found")
    # Both surfaces use identical week selection, game slices and full-slate ranks.
    view = nfl_fantasy_projection_slate(week, season, scoring_format, None)
    matches = [p for p in view["players"] if p["player_id"] == player_id]
    if len(matches) == 1:
        return dict(matches[0], model=OPPORTUNITY_V1, season=view["season"], week=view["week"],
                    format=scoring_format)
    return {"model": OPPORTUNITY_V1, "player_id": player_id, "name": player[1],
            "season": view["season"], "week": view["week"], "projection": None,
            "reason": view.get("reason") or "no unique player forecast on this weekly slate"}
