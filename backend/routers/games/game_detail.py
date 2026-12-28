"""routers/games/game_detail.py — per-game detail, boxscore, pbp, info, roster."""
import logging

from fastapi import HTTPException, Query
from typing import Optional
from _core import *
from team_stats_contract import build_team_aggregates
from core_snapshots import capture_box, final_box_captured
import datetime as dt
from . import router


def _db():
    """Resolve `routers.games._db` at call time (see scoreboard.py `_db`)."""
    from routers.games import _db as _pkg_db
    return _pkg_db()



@router.get("/api/{league}/team-stats")
def get_team_stats(league: str, game_id: Optional[str] = Query(None)):
    """Per-game team boxscore totals for NBA/NHL/NFL."""
    if league.lower() not in ("nba", "nhl", "nfl"):
        raise HTTPException(400, "team-stats is for nba/nhl/nfl only")
    sql = "SELECT * FROM team_game_stats WHERE league=?"
    params = [league.lower()]
    if game_id:
        sql += " AND game_id=?"
        params.append(game_id)
    sql += " ORDER BY captured_at DESC LIMIT 200"
    with closing(_db()) as con:
        con.row_factory = sqlite3.Row
        rows = con.execute(sql, params).fetchall()
    return [dict(r) for r in rows]


@router.get("/api/{league}/team-aggregates")
def get_team_aggregates(league: str):
    """Season team aggregates with league-specific categories and coverage."""
    lg = league.lower()
    try:
        with closing(_db()) as con:
            con.row_factory = sqlite3.Row
            return build_team_aggregates(con, lg)
    except sqlite3.OperationalError:
        with closing(sqlite3.connect(":memory:")) as con:
            return build_team_aggregates(con, lg)


@router.get("/api/{league}/boxscore/{game_id}")
def get_boxscore(league: str, game_id: str):
    try:
        result = espn.boxscore(league, game_id)
        # Persist team stats + scoring plays + game context (NBA+NHL only)
        lg = league.lower()
        if lg in ("nba", "nhl"):
            try: _snapshot_boxscore_full(lg, game_id)
            except Exception: pass  # snapshot failure must not break the API response
        return result
    except ValueError as e:
        raise HTTPException(404, str(e))


# A live box is refreshed when its newest capture is older than this.
LIVE_BOX_REFRESH_SECONDS = 60


def _box_needs_capture(lg, game_id, out):
    """Should this page view capture the box? Only for a game that has started:
    a final not yet captured from a completed summary, or a live game whose
    stored box is missing or more than a minute old."""
    state = out.get("state")
    if state == "post":
        with closing(_db()) as con:
            return not final_box_captured(con, lg, game_id)
    if state == "in":
        if not out["team_stats"]:
            return True
        with closing(_db()) as con:
            row = con.execute(
                "SELECT MAX(captured_at) FROM team_game_stats WHERE league=? AND game_id=?",
                (lg, game_id)).fetchone()
        try:
            newest = dt.datetime.fromisoformat(row[0])
        except (TypeError, ValueError):
            return True
        if newest.tzinfo is None:
            newest = newest.replace(tzinfo=dt.timezone.utc)
        age = dt.datetime.now(dt.timezone.utc) - newest
        return age.total_seconds() > LIVE_BOX_REFRESH_SECONDS
    return False


@router.get("/api/{league}/game/{game_id}/detail")
def get_game_detail(league: str, game_id: str):
    """NBA/NHL game detail: persisted team stats, scoring timeline, venue, and strength priors."""
    lg = league.lower()
    # Full box-score detail (team stats + scoring timeline) is NBA/NHL only. Other leagues
    # (MLB etc.) still get minimal context — teams, score, state — via the ESPN fallback
    # below, so the game page renders a real matchup header + story + props instead of bailing.
    has_boxscore = lg in ("nba", "nhl")
    out = {"game_id": game_id, "league": lg,
           "team_stats": [], "scoring_plays": [], "context": None, "strength": {},
           "final_score": None, "live_score": None, "state": None,
           "period": None, "clock": None, "status_detail": None,
           "start_time": None,
           # The publisher's phase (ESPN season_type 1/2/3, slug preseason/regular-season/
           # post-season), so the game page can say "preseason" the way the score cards do.
           "season_type": None, "season_slug": None, "subtitle": None}
    # Game state up front so we NEVER label a live/upcoming game "final".
    #
    # DB FIRST. The scoreboard ingest writes a snapshot per minute for a live
    # game carrying state, period, clock and status_detail -- the same four
    # fields this used to open with a publisher request for. Asking ESPN first
    # meant every game-page load spent the budget the live board spends, and a
    # 403 (routine on this box) left the page unable to say whether the game had
    # started. Measured 2026-08-26 on Leagues Cup 401911270: two ESPN calls per
    # page load for values already on disk.
    _gr = {}
    try:
        snap_state, snap_score = _state_and_score_from_snapshot(lg, game_id)
        if snap_state:
            out["state"] = snap_state
            # The score was discarded here (`_`) on the theory that
            # `_final_score_from_db` below would supply it properly. But that
            # reads scoring_plays/team_game_results, which for leagues without a
            # live boxscore capture (mls/lcup/ligamx/ncaaf/atp/wta/nfl) can lag a
            # game that just went final by hours, or never carry it at all for
            # this specific game. Once `context` gets populated from the
            # snapshot's team names a few lines below, the ESPN fallback block
            # that is the ONLY other source of `final_score` never runs, because
            # its guard is `not team_stats and not context` — team_stats is
            # always empty for these leagues, so context alone decided whether
            # a finished game ever got a score. Measured on MLS 761758/761769
            # (2026-08-30): state='post', score in scoreboard_snapshots, and
            # `final_score` stuck at null — the game page rendered "-" instead
            # of the final. Take the score right here so a leaguewide-lagging
            # source-of-record can never blank out a number we already have.
            if snap_state == "post" and snap_score:
                out["final_score"] = snap_score
            for field in ("period", "clock", "status_detail", "season_type", "season_slug", "subtitle"):
                value = _snapshot_field(lg, game_id, field)
                if value is not None:
                    out[field] = value
        start_time = _snapshot_field(lg, game_id, "date")
        if start_time is not None:
            out["start_time"] = start_time
    except Exception:
        pass
    # Only ask the publisher for what the database could not answer.
    if out["state"] is None:
        try:
            _gr = espn.game_result(league, game_id)
            out["state"] = _gr.get("state")
            out["period"] = _gr.get("period")
            out["clock"] = _gr.get("clock")
            out["status_detail"] = _gr.get("status_detail")
        except Exception:
            _gr = {}
    if out["state"] is None:
        # ESPN is the only thing that ever told this page a game was over, so a
        # walled host (403s are routine here) made every finished game render as
        # if it had not kicked off. For the leagues whose results we ingest by
        # season rather than capture live, the DB already knows: a
        # team_game_results row reaching status='completed' IS the published
        # final. Ask it rather than letting a fetch failure decide.
        #
        # Only 'completed' promotes to "post" — the invariant above still holds,
        # because that ingest never writes a row for a game still being played.
        try:
            out["state"] = _state_from_db(lg, game_id)
        except Exception:
            pass
        # team_game_results can lag a game that finished an hour ago: the
        # season-results ingest is a slow sweep, while the scoreboard snapshot
        # is written per-minute for live games and once per finished slate. If
        # the source of record has not caught up, the snapshot is the next DB
        # source that knows the game is over — still zero ESPN requests.
        if out["state"] is None:
            try:
                snap_state, snap_score = _state_and_score_from_snapshot(lg, game_id)
                if snap_state:
                    out["state"] = snap_state
                    if snap_state == "post" and snap_score:
                        out["final_score"] = snap_score
            except Exception:
                pass
    is_final = out["state"] == "post"
    # Final score from OUR DB (scoring_plays) — only when the game is actually over.
    # If the DB has no row yet (scoring_plays / team_game_results lag a game that
    # just finished), keep whatever the snapshot fallback already set rather than
    # clobbering it with None.
    if is_final:
        try:
            db_score = _final_score_from_db(lg, game_id)
            if db_score is not None:
                out["final_score"] = db_score
        except Exception:
            pass
    # Read from DB
    _read_game_detail_from_db(lg, game_id, out)

    # NBA/NHL box score + scoring timeline. These tabs read team_game_stats and
    # scoring_plays, and nothing else writes those rows for an ESPN id between
    # runs of the scheduled capture (capture_final_boxscores.py), so a game that
    # has started and is missing them is captured right here: from the stored
    # completed summary when we have one, ESPN otherwise. This used to live in the
    # fallback below, gated on `not context`; since 2026-08-27 the snapshot always
    # supplies context, so it never ran and every NBA/NHL page lost both tabs.
    if has_boxscore and _box_needs_capture(lg, game_id, out):
        try:
            capture_box(lg, game_id)
        except Exception:
            logging.getLogger(__name__).warning("Box capture failed for %s %s", lg, game_id, exc_info=True)
        out["team_stats"], out["scoring_plays"] = [], []
        _read_game_detail_from_db(lg, game_id, out)

    if lg == "nhl" and out["state"] in ("in", "post"):
        import nhl_highlights
        with closing(_db()) as con:
            out["goal_clips"] = nhl_highlights.read(con, game_id, out["state"] == "post")

    # UFC finish detail (method/round/clock): the snapshot carries it for
    # fights captured after the finish. The frontend ScoreStrip/GameCard
    # render "DEC · R3 5:00" on the winner's line from these fields, so a
    # UFC game page shows how the fight ended, not just that it did.
    if out["state"] == "post" and lg == "ufc":
        try:
            snap_info = _snapshot_result_info(lg, game_id)
            if snap_info:
                out["outcome_method"] = snap_info.get("outcome_method")
                out["outcome_round"] = snap_info.get("outcome_round")
                out["outcome_clock"] = snap_info.get("outcome_clock")
        except Exception:
            pass

    # A live score IS persisted: the scoreboard ingest writes a snapshot per
    # minute for a live game, carrying both sides plus period, clock and status
    # detail. This used to go straight to ESPN with the comment "the live score
    # is not persisted", which was wrong -- and because the fetch is wrapped in a
    # bare except, a 403 or a slow host silently produced NO SCORE on a game the
    # database could already answer. Reported 2026-08-26 on Leagues Cup
    # 401911270, where the snapshot said America 2 - 0 Columbus at Halftime and
    # the page showed nothing.
    #
    # DB first, ESPN only as the fallback. The serving path should not need a
    # publisher for a number it already stores.
    if out["state"] == "in" and not out["live_score"]:
        try:
            snap_state, snap_score = _state_and_score_from_snapshot(lg, game_id)
            if snap_state == "in" and snap_score:
                out["live_score"] = snap_score
                for field, key in (("period", "period"), ("clock", "clock"),
                                   ("status_detail", "status_detail")):
                    if out[field] is None:
                        value = _snapshot_field(lg, game_id, key)
                        if value is not None:
                            out[field] = value
        except Exception:
            pass

    if out["state"] == "in" and not out["live_score"]:
        try:
            result = espn.game_result(league, game_id)
            scores = result.get("scores", {})
            if scores and len(scores) == 2:
                # `scores` is keyed by ESPN abbreviation, so looking it up with a
                # team NAME missed and the fallback key "home" never existed in
                # it either — the score silently came back None. Take the sides
                # from ESPN's own homeAway flag instead of matching vocabularies.
                out["live_score"] = {
                    "home": result.get("home_score"),
                    "away": result.get("away_score"),
                }
                if out["live_score"]["home"] is None or out["live_score"]["away"] is None:
                    out["live_score"] = None
        except Exception:
            pass

    # Team names from the snapshot before the ESPN fallback below. For a league
    # with no persisted boxscore (everything except nba/nhl), `context` was only
    # ever produced by that fallback, so a game page cost a publisher request
    # purely to learn who was playing -- a fact the scoreboard ingest already
    # wrote down. Venue/attendance/officials stay empty here: the snapshot does
    # not carry them, and an empty string is the honest answer rather than a
    # reason to go ask.
    if not out["context"]:
        try:
            home_name = (_snapshot_field(lg, game_id, "home") or {}).get("name")
            away_name = (_snapshot_field(lg, game_id, "away") or {}).get("name")
            if home_name and away_name:
                out["context"] = {
                    "venue_name": "", "venue_city": "",
                    "attendance": None, "officials": [],
                    "home_team": home_name, "away_team": away_name,
                }
        except Exception:
            pass

    # ── Fallback: when boxscore snapshots were never captured (empty DB),
    #     pull team names + scores from ESPN's scoreboard/game_result so the
    #     detail page shows real data instead of AWAY/HOME placeholders. ──
    if not out["team_stats"] and not out["context"]:
        # First, try to populate the DB via the boxscore snapshot pipeline
        # so both this request and future ones get full data.
        if has_boxscore:
            try:
                _snapshot_boxscore_full(lg, game_id)
            except Exception:
                pass  # snapshot may fail for pre-game, which is fine

        # Re-query the DB now that snapshot has run
        _read_game_detail_from_db(lg, game_id, out)
        if is_final:
            db_score = _final_score_from_db(lg, game_id)
            if db_score is not None:
                out["final_score"] = db_score

        # If DB is still empty (e.g. pre-game or snapshot failed),
        # fall back to ESPN's scoreboard summary for minimal context + scores
        if not out["context"]:
            try:
                result = espn.game_result(league, game_id)
                scores = result.get("scores", {})
                # game_result already reports which side is home, from ESPN's own
                # homeAway flag. This used to re-fetch the summary purely to read
                # that flag — a second request for a value we were handed — and
                # when the fetch failed it guessed home by ALPHABETICAL order of
                # the abbreviations, which is a coin flip wearing a sort().
                home_abbrev = result.get("home") or ""
                away_abbrev = result.get("away") or ""

                if result.get("home_score") is not None and result.get("away_score") is not None:
                    sc = {"home": result["home_score"], "away": result["away_score"]}
                    # Only "final" when the game is over; otherwise it's the live
                    # score -- and NEVER overwrite one the DB already answered.
                    # This assigned unconditionally, so the snapshot score set
                    # above was replaced by this fetch on every request: the DB
                    # said 2-0 and the page still depended on ESPN for it.
                    if is_final:
                        if not out["final_score"]:
                            out["final_score"] = sc
                    elif not out["live_score"]:
                        out["live_score"] = sc

                if home_abbrev or away_abbrev:
                    out["context"] = {
                        "venue_name": "", "venue_city": "",
                        "attendance": None, "officials": [],
                        "home_team": home_abbrev, "away_team": away_abbrev,
                    }
            except Exception:
                pass  # ESPN fallback failed — return whatever we have

        # If ESPN is walled (routine on this host since 2026-08-04) the score
        # strip would still render AWAY/HOME placeholders. The scoreboard
        # snapshot always carries the team names it saw — last DB source before
        # giving up, still zero ESPN requests.
        if not out["context"]:
            try:
                snap_ctx = _context_from_snapshot(lg, game_id)
                if snap_ctx:
                    out["context"] = snap_ctx
            except Exception:
                pass

        # Strength priors for whatever teams we ended up with
        if out["context"]:
            for ab in [out["context"]["home_team"], out["context"]["away_team"]]:
                if not ab:
                    continue
                try:
                    if ab not in out["strength"]:
                        out["strength"][ab] = _strength_for(lg, ab)
                except Exception:
                    pass
    else:
        # DB had data — strength priors for both teams
        if out["context"]:
            for ab in [out["context"]["home_team"], out["context"]["away_team"]]:
                if not ab: continue
                try:
                    out["strength"][ab] = _strength_for(lg, ab)
                except Exception:
                    pass

    return out


# ── Per-tab lazy endpoints: boxscore, play-by-play, game info ──
# These serve live ESPN /summary data per tab, additive to the DB-snapshot
# /api/{league}/game/{game_id}/detail path that stays as-is for NBA/NHL.


def _summary_not_started(sm):
    """True if the game hasn't started (ESPN status state == 'pre'). Without this, a scheduled
    game's box score renders the rosters with all-zero stats — indistinguishable from a final."""
    try:
        return sm["header"]["competitions"][0]["status"]["type"]["state"] == "pre"
    except Exception:
        return False


# ESPN's football box-score group names, as the page labels them.
BOX_GROUP_LABELS = {
    "passing": "Passing", "rushing": "Rushing", "receiving": "Receiving", "fumbles": "Fumbles",
    "defensive": "Defense", "interceptions": "Interceptions", "kickReturns": "Kick Returns",
    "puntReturns": "Punt Returns", "kicking": "Kicking", "punting": "Punting",
}


@router.get("/api/{league}/game/{game_id}/boxscore")
def get_game_boxscore(league: str, game_id: str):
    """Live per-tab box score: team stats + player stat tables (US sports) or
    team match stats + lineups (soccer). Returns {available: false} for unsupported leagues."""
    lg = league.lower()
    if lg in ("atp", "wta", "ufc", "cod"):
        return {"available": False}

    try:
        sm = espn.summary(league, game_id)
    except Exception:
        return {"available": False}

    if not sm or not sm.get("boxscore"):
        return {"available": False}
    if _summary_not_started(sm):
        return {"available": False, "notStarted": True}
    bs = sm["boxscore"]

    # ── Soccer (WC / Leagues Cup / MLS) shape ──
    if lg in ("wc", "lcup", "mls", "ligamx"):
        team_stats_raw = []
        for t in bs.get("teams", []):
            ha = t.get("homeAway", "")
            for s in t.get("statistics", []):
                team_stats_raw.append({
                    "label": s.get("name", ""),
                    "home": s.get("displayValue", "") if ha == "home" else None,
                    "away": s.get("displayValue", "") if ha == "away" else None,
                })
        # Merge home/away values per label
        merged: dict = {}
        for ts in team_stats_raw:
            label = ts["label"]
            if label not in merged:
                merged[label] = {"label": label, "home": "", "away": ""}
            if ts["home"] is not None:
                merged[label]["home"] = ts["home"]
            if ts["away"] is not None:
                merged[label]["away"] = ts["away"]
        team_stats = list(merged.values())

        try:
            lups = espn.lineups(league, game_id)
        except Exception:
            lups = []
        def _pos(p):  # ESPN position is an object {name,displayName,abbreviation}; emit the abbrev string
            pos = p.get("position")
            return pos.get("abbreviation", "") if isinstance(pos, dict) else (pos or "")
        lineups = [{"side": lu["side"], "formation": lu["formation"],
                     "players": [{"num": p.get("jersey"), "name": p.get("name"), "pos": _pos(p)}
                                 for p in lu["players"]]} for lu in lups]

        return {"available": True, "teamStats": team_stats, "lineups": lineups}

    # ── US team sports (mlb, nfl, nba, nhl) ──
    # Team totals
    teams = []
    for t in bs.get("teams", []):
        ti = t.get("team", {})
        teams.append({
            "name": ti.get("displayName", ""),
            "abbrev": ti.get("abbreviation", ""),
            "stats": [{"label": s.get("name", ""), "value": s.get("displayValue", "")}
                      for s in t.get("statistics", [])],
        })

    # Player stat tables
    players = []
    for pgrp in bs.get("players", []):
        team_info = pgrp.get("team", {})
        team_abbr = team_info.get("abbreviation", "")
        for sg in pgrp.get("statistics", []):
            # MLB names a group in `type` (batting, pitching); NFL and NCAAF in `name` (passing, kickReturns, ...).
            # Without `name`, every NFL group arrived unnamed and the page had to guess it from its columns.
            raw = sg.get("type") or sg.get("name") or ""
            group_name = BOX_GROUP_LABELS.get(raw, raw[:1].upper() + raw[1:])
            labels = sg.get("labels", [])
            rows = []
            for ath in sg.get("athletes", []):
                a = ath.get("athlete", {})
                rows.append({
                    "name": a.get("displayName", ""),
                    "position": (a.get("position") or {}).get("abbreviation", ""),
                    "stats": ath.get("stats", []),
                })
            players.append({
                "team": team_abbr,
                "group": group_name,
                "columns": labels,
                "rows": rows,
            })

    return {"available": True, "teams": teams, "players": players}


@router.get("/api/nfl/game/{game_id}/highlights")
def nfl_highlights(game_id: str):
    from nfl_highlights import read
    from nfl_recap import espn_clips
    data = read(game_id)
    summary = _stored_nfl_final(game_id)
    return {**data, "clips": data["clips"] + (espn_clips(summary) if summary else [])}


def _stored_nfl_final(game_id: str):
    from nfl_highlights import stored_final
    try:
        with closing(_db()) as con:
            return stored_final(con, game_id)
    except sqlite3.Error:
        logging.getLogger(__name__).warning("NFL stored summary unavailable", exc_info=True)
    return None


@router.get("/api/nfl/game/{game_id}/recap")
def nfl_recap(game_id: str):
    """Headline and photo for a finished game. Stored final only, no publisher request."""
    from nfl_recap import recap
    summary = _stored_nfl_final(game_id)
    if not summary:
        return {"recap": None}
    with closing(_db()) as con:
        return {"recap": recap(con, summary)}


@router.get("/api/{league}/game/{game_id}/playbyplay")
def get_game_playbyplay(league: str, game_id: str):
    """Live per-tab play-by-play: chrono plays (US sports) or key events (soccer)."""
    lg = league.lower()
    if lg in ("atp", "wta", "ufc", "cod"):
        return {"available": False}

    # Final settlement snapshots can already contain the full drive list.
    # Keep the old fallback for live games and incomplete stored payloads.
    sm = _stored_nfl_final(game_id) if lg == "nfl" else None
    try:
        sm = sm or espn.summary(league, game_id)
    except Exception:
        return {"available": False}

    if not sm:
        return {"available": False}

    # ── Soccer (WC / Leagues Cup / MLS) shape ──
    if lg in ("wc", "lcup", "mls", "ligamx"):
        try:
            ev = espn.match_events(league, game_id)
        except Exception:
            ev = {"key_events": [], "commentary": []}

        events = []
        for ke in ev.get("key_events", []):
            etype = "var"
            ke_type = ((ke.get("type") or {}).get("text") or "").lower()
            if "goal" in ke_type or "penalty" in ke_type:
                etype = "goal"
            elif "card" in ke_type or "yellow" in ke_type or "red" in ke_type:
                etype = "card"
            elif "sub" in ke_type:
                etype = "sub"

            # clock.displayValue is like "12'", "45'+2", or "" (kickoff). Take the leading number
            # (stoppage "+2" dropped) so events order correctly instead of collapsing to 0'.
            clock = (ke.get("clock") or {}).get("displayValue", "") or ""
            digits = "".join(c for c in clock.split("+")[0] if c.isdigit())
            minute = int(digits) if digits else 0

            team = ""
            if ke.get("team"):
                team = ke["team"].get("abbreviation", "")

            events.append({
                "minute": minute,
                "type": etype,
                "text": ke.get("text", ""),
                "team": team,
            })

        # Sort by minute
        events.sort(key=lambda e: e["minute"])
        return {"available": True, "events": events}

    # ── US team sports ──
    if lg in ("nfl", "ncaaf"):
        from espn_client.nfl import football_summary_plays
        plays_raw = football_summary_plays(sm)
    else:
        plays_raw = sm.get("plays")
    if not plays_raw:
        return {"available": False}

    periods = []
    current_period = None
    current_label = ""
    current_plays: list = []

    for p in plays_raw:
        pd = p.get("period") or {}
        pd_num = pd.get("number", 0)
        pd_label = pd.get("displayValue") or ""
        if not pd_label and lg in ("nfl", "ncaaf") and isinstance(pd_num, int) and pd_num > 0:
            pd_label = f"Q{pd_num}" if pd_num <= 4 else f"OT {pd_num - 4}"

        if pd_num != current_period:
            if current_period is not None:
                periods.append({"label": current_label, "plays": current_plays})
            current_period = pd_num
            current_label = pd_label
            current_plays = []

        clock = (p.get("clock") or {}).get("displayValue", "")
        current_plays.append({
            **({"playId": str(p["id"])} if lg == "nfl" and p.get("id") else {}),
            "clock": clock,
            "text": p.get("text", ""),
            "scoreAway": p.get("awayScore"),
            "scoreHome": p.get("homeScore"),
            "scoringPlay": bool(p.get("scoringPlay", False)),
        })

    if current_period is not None:
        periods.append({"label": current_label, "plays": current_plays})

    return {"available": True, "periods": periods}


@router.get("/api/{league}/game/{game_id}/gameinfo")
def get_game_gameinfo(league: str, game_id: str):
    """Live per-tab game info: venue, attendance, officials, odds, weather (NFL), broadcasts."""
    lg = league.lower()
    if lg in ("atp", "wta", "ufc", "cod"):
        return {"available": False}

    try:
        sm = espn.summary(league, game_id)
    except Exception:
        return {"available": False}

    if not sm:
        return {"available": False}

    gi = sm.get("gameInfo") or {}
    if not gi:
        return {"available": False}

    venue_data = gi.get("venue") or {}
    officials = [o.get("displayName", "") for o in (gi.get("officials") or [])]

    # Broadcasts
    broadcasts = []
    broadcast_list = gi.get("broadcasts", []) or []
    for b in broadcast_list:
        names = b.get("names", [])
        if names:
            broadcasts.extend(names)
        elif b.get("name"):
            broadcasts.append(b["name"])

    # Also check header.competitions[0].broadcasts
    header = sm.get("header", {})
    comp = (header.get("competitions") or [{}])[0]
    for b in (comp.get("broadcasts") or []):
        names = b.get("names", [])
        if names:
            broadcasts.extend(names)
        elif b.get("name"):
            broadcasts.append(b["name"])
    # Dedupe
    broadcasts = list(dict.fromkeys(broadcasts))

    # Odds
    odds_data = {}
    if comp.get("odds"):
        odds_data = comp["odds"][0] if comp["odds"] else {}
    # Try competitors for odds
    if not odds_data:
        for c in comp.get("competitors", []):
            if c.get("odds"):
                odds_data = c["odds"]
                break

    spread = odds_data.get("details") or odds_data.get("spread") or ""
    over_under = odds_data.get("overUnder") or odds_data.get("over_under") or ""
    favorite = odds_data.get("favorite", "")
    if not favorite:
        for c in comp.get("competitors", []):
            if c.get("favorite"):
                favorite = c.get("team", {}).get("abbreviation", "")

    # Weather (NFL)
    weather = None
    if lg == "nfl":
        w = gi.get("weather") or {}
        if w:
            weather = {
                "temperature": w.get("temperature"),
                "condition": w.get("condition") or w.get("displayValue"),
                "wind": w.get("wind") or w.get("windSpeed"),
            }

    from espn_client.scoreboard import _competition_subtitle
    result: dict = {
        "available": True,
        # The summary carries the bowl name as header.gameNote, not competition notes.
        "subtitle": _competition_subtitle(comp) or (header.get("gameNote") or "").strip() or None,
        "venue": venue_data.get("fullName", ""),
        "city": (venue_data.get("address") or {}).get("city", ""),
        "attendance": gi.get("attendance"),
        "capacity": venue_data.get("capacity") or gi.get("capacity"),
        "officials": officials,
        "odds": {"spread": spread, "overUnder": over_under, "favorite": favorite},
        "broadcasts": broadcasts,
    }
    if weather:
        result["weather"] = weather

    return result


@router.get("/api/{league}/team/{team}/roster")
def get_roster(league: str, team: str):
    try:
        result = espn.roster(league, team)
        # Persist roster (NBA+NHL only)
        lg = league.lower()
        if lg in ("nba", "nhl"):
            try: _snapshot_rosters(lg, team.upper(), result)
            except Exception: pass
        return result
    except ValueError as e:
        raise HTTPException(404, str(e))
