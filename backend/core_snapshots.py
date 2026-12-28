"""ESPN summary -> our tables: the capture and snapshot path.

Lifted out of `_core.py`. These read a published game summary and persist it —
team stats, scoring plays, game context, rosters — plus the small parsers they
all share (`_parse_int`, `_parse_real`, `_num`).

The DB-only readers `_final_score_from_db` and `_state_from_db` stay in `_core`:
they answer from our own tables and never touch a summary, so they belong with
the game-detail path rather than the capture path.

`_db` is imported INSIDE each function rather than at module scope, on purpose.
`_core.DB` and `_core._db` are patch targets in seven test files; a module-level
`from _core import _db` would bind the real function once at import and make
`mock.patch.object(_core, "_db", ...)` a no-op here — a patch that silently stops
taking effect is worse than no patch. A call-time lookup goes through `_core`'s
namespace every time, so patches apply and the import cycle never forms.
"""
import datetime as dt
import json
from contextlib import closing

import espn_client as espn
from team_stats_json import stats_to_json


def _db():
    """`_core._db`, resolved at call time so test patches are honoured."""
    from _core import _db as _core_db
    return _core_db()


def _parse_int(v):
    try: return int(v)
    except (TypeError, ValueError): return None


def _parse_real(v):
    try: return float(v)
    except (TypeError, ValueError): return None


def _num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def _fetch_summary(league, game_id):
    """Raw ESPN summary payload for a single game. Returns the full JSON dict."""
    return espn.summary(league, game_id)


def _extract_team_stats(league, game_id, summary):
    """Parse boxscore.teams[].statistics[] → list of {team_abbrev, home_away, stats_dict}."""
    bs = summary.get("boxscore", {})
    teams = bs.get("teams", [])
    if not teams:
        # fall back to header
        comp = (summary.get("header", {}).get("competitions") or [{}])[0]
        teams = [{"team": c.get("team", {}),
                   "statistics": [],
                   "_homeAway": c.get("homeAway")}
                  for c in comp.get("competitors", [])]
    out = []
    for t in teams:
        team_info = t.get("team", {})
        abbrev = team_info.get("abbreviation", "")
        home_away = t.get("_homeAway") or t.get("homeAway", "")
        raw = {}
        for s in t.get("statistics", []):
            name = s.get("name")
            if name:
                raw[name] = s.get("displayValue")
        out.append({"team_abbrev": abbrev, "home_away": home_away, "stats": raw})
    return out


def _extract_scoring_plays(league, game_id, summary):
    """Parse the league's published scoring-event collection.

    Clock sports normally expose ``plays``; college football exposes the
    already-filtered ``scoringPlays`` collection; soccer exposes goals inside
    ``keyEvents``.  Treating all three as ``plays`` made MLS and NCAAF look as
    if the publisher supplied nothing.
    """
    if league in ("mls", "wc", "lcup"):
        plays = summary.get("keyEvents") or []
        prefiltered_scoring = False
    elif summary.get("scoringPlays") is not None:
        plays = summary.get("scoringPlays") or []
        prefiltered_scoring = True
    else:
        plays = summary.get("plays") or []
        prefiltered_scoring = False

    comp = (summary.get("header", {}).get("competitions") or [{}])[0]
    competitors = comp.get("competitors") or []
    team_by_id = {
        str((competitor.get("team") or {}).get("id") or ""):
            (competitor.get("team") or {}).get("abbreviation", "")
        for competitor in competitors
    }
    side_by_team_id = {
        str((competitor.get("team") or {}).get("id") or ""):
            competitor.get("homeAway")
        for competitor in competitors
    }
    previous_home = previous_away = 0
    out = []
    for p in plays:
        if not prefiltered_scoring and not p.get("scoringPlay"):
            continue
        period = p.get("period", {})
        clock = p.get("clock", {})
        ptype = p.get("type", {})
        text = p.get("text", "")
        event_team = p.get("team") or {}
        team_id = str(event_team.get("id") or "")
        team_abbrev = event_team.get("abbreviation") or team_by_id.get(team_id, "")
        participants = p.get("participants") or []
        scorer = ""
        if participants:
            scorer = ((participants[0].get("athlete") or {}).get("displayName") or "")

        home_score = _parse_int(p.get("homeScore"))
        away_score = _parse_int(p.get("awayScore"))
        # Soccer keyEvents publish the scoring team but not the running score.
        # One scoring event is one goal; reconstruct from the explicit home/away
        # team identity, never from prose.
        if home_score is None or away_score is None:
            side = side_by_team_id.get(team_id)
            if side == "home":
                previous_home += 1
                home_score, away_score = previous_home, previous_away
            elif side == "away":
                previous_away += 1
                home_score, away_score = previous_home, previous_away
            else:
                home_score = away_score = None
        else:
            previous_home, previous_away = home_score, away_score
        out.append({
            "play_id": str(p.get("id", "")),
            "period": _parse_int(period.get("number")) if period else None,
            "period_disp": period.get("displayValue", "") if period else "",
            "clock": clock.get("displayValue", "") if clock else "",
            "away_score": away_score,
            "home_score": home_score,
            "team_abbrev": team_abbrev,
            "scorer_name": scorer,
            "play_text": text,
            "play_type": ptype.get("text", "") if ptype else "",
        })
    return out


def _extract_game_context(league, game_id, summary):
    """Parse gameInfo + header → {venue_name, venue_city, attendance, officials, home/away}."""
    gi = summary.get("gameInfo", {})
    venue = gi.get("venue", {})
    officials = [o.get("displayName", "") for o in gi.get("officials", [])]
    header = summary.get("header", {})
    comp = (header.get("competitions") or [{}])[0]
    home_team = ""
    away_team = ""
    for c in comp.get("competitors", []):
        ab = c.get("team", {}).get("abbreviation", "")
        if c.get("homeAway") == "home":
            home_team = ab
        else:
            away_team = ab
    import json
    return {
        "venue_name": venue.get("fullName", ""),
        "venue_city": venue.get("address", {}).get("city", ""),
        "attendance": _parse_int(gi.get("attendance")),
        "officials": json.dumps(officials) if officials else "[]",
        "home_team": home_team,
        "away_team": away_team,
    }


def _snapshot_rosters(league, team_abbrev, players):
    now = dt.datetime.now(dt.timezone.utc).isoformat()
    with closing(_db()) as con:
        con.executemany(
            "INSERT INTO roster_snap(captured_at,league,team_abbrev,player_id,name,jersey,position) "
            "VALUES(?,?,?,?,?,?,?)",
            [(now, league, team_abbrev, p["player_id"], p["name"], p["jersey"], p["position"])
             for p in players])
        con.commit()


# Column order for the team_game_stats INSERT, paired with the ESPN key and the
# parser each one needs. Was 38 positional `?` against a 38-item tuple, which is
# a correctness hazard nobody can eyeball: insert a column in the middle and every
# value after it shifts one to the left, silently, into a column of the same type.
_TEAM_STAT_COLUMNS = (
    # (column, espn key, parser)
    ("fgm_fga", "fieldGoalsMade-fieldGoalsAttempted", None),
    ("fg_pct", "fieldGoalPct", _parse_real),
    ("tpm_tpa", "threePointFieldGoalsMade-threePointFieldGoalsAttempted", None),
    ("tp_pct", "threePointFieldGoalPct", _parse_real),
    ("ftm_fta", "freeThrowsMade-freeThrowsAttempted", None),
    ("ft_pct", "freeThrowPct", _parse_real),
    ("rebounds", "totalRebounds", _parse_int),
    ("off_rebounds", "offensiveRebounds", _parse_int),
    ("def_rebounds", "defensiveRebounds", _parse_int),
    ("assists", "assists", _parse_int),
    ("steals", "steals", _parse_int),
    ("blocks", "blocks", _parse_int),
    ("turnovers", "turnovers", _parse_int),
    ("fouls", "fouls", _parse_int),
    ("pts_off_to", "turnoverPoints", _parse_int),
    ("fast_break_pts", "fastBreakPoints", _parse_int),
    ("pts_in_paint", "pointsInPaint", _parse_int),
    ("largest_lead", "largestLead", _parse_int),
    ("lead_changes", "leadChanges", _parse_int),
    ("lead_pct", "leadPercentage", _parse_real),
    ("shots", "shotsTotal", _parse_int),
    ("blocked_shots", "blockedShots", _parse_int),
    ("hits", "hits", _parse_int),
    ("takeaways", "takeaways", _parse_int),
    ("giveaways", "giveaways", _parse_int),
    ("faceoffs_won", "faceoffsWon", _parse_int),
    ("faceoff_pct", "faceoffPercent", _parse_real),
    ("powerplay_goals", "powerPlayGoals", _parse_int),
    ("powerplay_opps", "powerPlayOpportunities", _parse_int),
    ("powerplay_pct", "powerPlayPct", _parse_real),
    ("shorthanded_goals", "shortHandedGoals", _parse_int),
    ("penalties", "penalties", _parse_int),
    ("penalty_min", "penaltyMinutes", _parse_int),
)


def _snapshot_team_game_stats(league, game_id, team_stats_list):
    now = dt.datetime.now(dt.timezone.utc).isoformat()
    # DUAL WRITE during the JSON migration: the blob is the new home, the columns
    # stay populated so a database migrated later than this code still reads
    # correctly. See team_stats_json — readers prefer the blob and fall back.
    # The columns are frozen, not deprecated-in-place: dropping them is a separate
    # step, after prod is backfilled.
    with closing(_db()) as con:
        has_stats = any(
            r[1] == "stats" for r in con.execute("PRAGMA table_info(team_game_stats)")
        )
        names = [c for c, _, _ in _TEAM_STAT_COLUMNS]
        for t in team_stats_list:
            s = t["stats"]
            values = {
                col: (parse(s.get(key)) if parse else s.get(key))
                for col, key, parse in _TEAM_STAT_COLUMNS
            }
            cols = ["league", "game_id", "captured_at", "team_abbrev", "home_away"] + names
            row = [league, game_id, now, t["team_abbrev"], t["home_away"]] + [
                values[c] for c in names
            ]
            if has_stats:
                cols.append("stats")
                row.append(stats_to_json(league, values))
            con.execute(
                "INSERT OR REPLACE INTO team_game_stats(%s) VALUES(%s)"
                % (",".join(cols), ",".join("?" * len(cols))),
                row,
            )
        con.commit()


def _snapshot_scoring_plays(league, game_id, plays):
    now = dt.datetime.now(dt.timezone.utc).isoformat()
    with closing(_db()) as con:
        con.executemany(
            "INSERT OR IGNORE INTO scoring_plays("
            "league,game_id,play_id,captured_at,period,period_disp,clock,"
            "away_score,home_score,team_abbrev,scorer_name,play_text,play_type"
            ") VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
            [(league, game_id, p["play_id"], now,
              p["period"], p["period_disp"], p["clock"],
              p["away_score"], p["home_score"], p["team_abbrev"],
              p["scorer_name"], p["play_text"], p["play_type"])
             for p in plays])
        con.commit()


def _snapshot_game_context(league, game_id, ctx):
    now = dt.datetime.now(dt.timezone.utc).isoformat()
    with closing(_db()) as con:
        con.execute(
            "INSERT OR REPLACE INTO game_context("
            "league,game_id,captured_at,home_team,away_team,"
            "venue_name,venue_city,attendance,officials"
            ") VALUES(?,?,?,?,?,?,?,?,?)",
            (league, game_id, now,
             ctx["home_team"], ctx["away_team"],
             ctx["venue_name"], ctx["venue_city"],
             ctx["attendance"], ctx["officials"]))
        con.commit()


def _snapshot_boxscore_full(league, game_id):
    """One call snapshots team_game_stats + scoring_plays + game_context for a game."""
    try:
        summary = _fetch_summary(league, game_id)
    except Exception:
        return  # game not available yet (pre-game) — silently skip
    capture_box_from_summary(league, game_id, summary, source="espn_summary")


# ── The NBA/NHL box score and scoring timeline, captured on purpose ──
#
# The NBA/NHL game page reads its Box Score tab from team_game_stats and its
# Play-by-Play tab from scoring_plays, keyed by the ESPN event id. Until
# 2026-12-28 the only thing that ever wrote those rows for an ESPN id was the
# game page itself, and only when the page had no team stats AND no context.
# On 2026-08-27 (a0dc576d) the page started taking its context from the
# scoreboard snapshot first, so context was never empty again and that write
# never ran: every NBA/NHL game after that date showed an empty Box Score and
# Play-by-Play (reported on NHL 401892999, PIT at CAR, Dec 26).
#
# `final_box_captures` records the games whose rows came from a COMPLETED
# summary, so a box captured mid-game is replaced once the game is over, and a
# finished game is fetched once rather than on every page view.
FINAL_BOX_LEDGER_DDL = """CREATE TABLE IF NOT EXISTS final_box_captures(
  league TEXT NOT NULL,
  game_id TEXT NOT NULL,
  captured_at TEXT NOT NULL,
  status TEXT NOT NULL,
  source TEXT NOT NULL,
  team_rows INTEGER NOT NULL DEFAULT 0,
  scoring_plays INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY(league, game_id))"""


def ensure_final_box_ledger(con):
    con.execute(FINAL_BOX_LEDGER_DDL)


def summary_status(summary):
    """(state, completed) from a summary's header, or (None, False)."""
    try:
        status_type = summary["header"]["competitions"][0]["status"]["type"]
    except (KeyError, IndexError, TypeError):
        return None, False
    return status_type.get("state"), status_type.get("completed") is True


def final_box_captured(con, league, game_id):
    """True when this game's box was already captured from a completed summary."""
    ensure_final_box_ledger(con)
    row = con.execute(
        "SELECT status FROM final_box_captures WHERE league=? AND game_id=?",
        (league, str(game_id)),
    ).fetchone()
    return bool(row) and row[0] == "captured"


def _upsert_team_rows(con, league, game_id, team_stats, now):
    """One row per team per game. An existing row is updated in place so columns
    other writers own (run_id, source, stats from a season backfill) survive."""
    has_stats = any(r[1] == "stats" for r in con.execute("PRAGMA table_info(team_game_stats)"))
    names = [c for c, _, _ in _TEAM_STAT_COLUMNS]
    written = 0
    for t in team_stats:
        s = t["stats"]
        values = {col: (parse(s.get(key)) if parse else s.get(key))
                  for col, key, parse in _TEAM_STAT_COLUMNS}
        cols = ["captured_at", "home_away"] + names
        row = [now, t["home_away"]] + [values[c] for c in names]
        if has_stats:
            cols.append("stats")
            row.append(stats_to_json(league, values))
        cur = con.execute(
            "UPDATE team_game_stats SET %s WHERE league=? AND game_id=? AND team_abbrev=?"
            % ",".join(c + "=?" for c in cols),
            row + [league, game_id, t["team_abbrev"]],
        )
        if cur.rowcount == 0:
            con.execute(
                "INSERT INTO team_game_stats(%s) VALUES(%s)"
                % (",".join(["league", "game_id", "team_abbrev"] + cols),
                   ",".join("?" * (len(cols) + 3))),
                [league, game_id, t["team_abbrev"]] + row,
            )
        written += 1
    return written


def capture_box_from_summary(league, game_id, summary, source="espn_summary"):
    """Write team stats, scoring plays and game context for one game from one
    ESPN summary, in one transaction. Returns what it did.

    A COMPLETED summary is the final word: the game's scoring plays are replaced
    (a mid-game capture can be missing the late goals) and the ledger records it.
    A live summary only adds the scoring plays not already stored. A summary for a
    game that has not started writes nothing — all-zero rows would read as a final.
    """
    league = league.lower()
    game_id = str(game_id)
    state, completed = summary_status(summary)
    result = {"league": league, "game_id": game_id, "state": state,
              "completed": completed, "team_rows": 0, "scoring_plays": 0,
              "final": False, "source": source}
    if state not in ("in", "post"):
        result["skipped"] = "not_started"
        return result
    final = state == "post" and completed
    team_stats = [t for t in _extract_team_stats(league, game_id, summary)
                  if t.get("team_abbrev") and t.get("home_away") and t.get("stats")]
    plays = [p for p in _extract_scoring_plays(league, game_id, summary) if p.get("play_id")]
    ctx = _extract_game_context(league, game_id, summary)
    now = dt.datetime.now(dt.timezone.utc).isoformat()
    with closing(_db()) as con:
        ensure_final_box_ledger(con)
        result["team_rows"] = _upsert_team_rows(con, league, game_id, team_stats, now)
        if final and plays:
            con.execute("DELETE FROM scoring_plays WHERE league=? AND game_id=?", (league, game_id))
            existing = set()
        else:
            existing = {r[0] for r in con.execute(
                "SELECT play_id FROM scoring_plays WHERE league=? AND game_id=?", (league, game_id))}
        new = [p for p in plays if p["play_id"] not in existing]
        con.executemany(
            "INSERT INTO scoring_plays("
            "league,game_id,play_id,captured_at,period,period_disp,clock,"
            "away_score,home_score,team_abbrev,scorer_name,play_text,play_type"
            ") VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
            [(league, game_id, p["play_id"], now,
              p["period"], p["period_disp"], p["clock"],
              p["away_score"], p["home_score"], p["team_abbrev"],
              p["scorer_name"], p["play_text"], p["play_type"]) for p in new])
        result["scoring_plays"] = len(existing) + len(new)
        if league == "nhl":
            import nhl_highlights
            nhl_highlights.save(con, game_id, summary)
        if ctx.get("home_team") and ctx.get("away_team"):
            con.execute(
                "INSERT OR REPLACE INTO game_context("
                "league,game_id,captured_at,home_team,away_team,"
                "venue_name,venue_city,attendance,officials"
                ") VALUES(?,?,?,?,?,?,?,?,?)",
                (league, game_id, now, ctx["home_team"], ctx["away_team"],
                 ctx["venue_name"], ctx["venue_city"], ctx["attendance"], ctx["officials"]))
        # A completed summary with no team totals or no scoring plays is not a captured
        # box; keep what was stored and leave the game a candidate for the next run.
        if final and result["team_rows"] and plays:
            con.execute(
                "INSERT OR REPLACE INTO final_box_captures(league,game_id,captured_at,status,"
                "source,team_rows,scoring_plays) VALUES(?,?,?,?,?,?,?)",
                (league, game_id, now, "captured", source,
                 result["team_rows"], result["scoring_plays"]))
            result["final"] = True
        elif state == "post" and not completed:
            con.execute(
                "INSERT OR REPLACE INTO final_box_captures(league,game_id,captured_at,status,"
                "source,team_rows,scoring_plays) VALUES(?,?,?,?,?,?,?)",
                (league, game_id, now, "not_completed", source, 0, 0))
        con.commit()
    return result


def box_summary(league, game_id, allow_fetch=True):
    """(summary, source) for one game: the completed summary we already stored
    (game_summaries, written by ingest_game_summaries) first, ESPN only when we
    hold none. (None, None) when nothing is stored and fetching is not allowed."""
    from settlement import stored_summary
    with closing(_db()) as con:
        stored = stored_summary.load(con, league.lower(), str(game_id))
    if stored and summary_status(stored) == ("post", True):
        return stored, "stored_summary"
    if not allow_fetch:
        return None, None
    return espn.summary(league, game_id), "espn_summary"


def capture_box(league, game_id, allow_fetch=True):
    """Capture one game's box from the best summary available. Raises on fetch failure."""
    summary, source = box_summary(league, game_id, allow_fetch=allow_fetch)
    if summary is None:
        return {"league": league, "game_id": str(game_id), "skipped": "no_stored_summary"}
    return capture_box_from_summary(league, game_id, summary, source=source)


# The god-module's `if __name__ == "__main__": uvicorn.run(app, ...)` block rode
# along in the 08-12 split. This module is a snapshot helper, never an entrypoint,
# and it has neither `app` nor `os` — the block was two NameErrors that could only
# fire if someone ran the file directly. Removed rather than imported: serving the
# API from here is not a thing we want to become possible.


# Export the underscore-prefixed helpers; `from _core import *` must keep
# reaching them and the default import-* rule hides a leading underscore.
__all__ = [n for n in dir() if not n.startswith("__")]
