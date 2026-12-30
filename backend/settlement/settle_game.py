#!/usr/bin/env python3
"""settle_game.py — top-level driver: grade all unsettled props for one game."""
import datetime as dt
import json
import re
import sqlite3

from core_markets import NFL_ZERO_EVIDENCE, NFL_WITHHOLDS, _MARKET_STAT_KEY
from nfl_prop_actuals import actual_from_log, inactive_games, snap_zero_games

from settlement.market_mapping import (
    NFL_LOG_MARKETS, normalize_market, resolve_compound_market, resolve_market)
from settlement.boxscore_extract import (
    _find_player_stat,
    _find_player_compound_stat,
    _player_appeared,
    _player_did_not_play,
)
import sys

from settlement.mlb_api import _fetch_mlb_gamepk, _fetch_mlb_final
from settlement.mlb_settle import _settle_mlb_props
from settlement.ufc_settle import (
    _settle_ufc_props,
    _ufcstats_game_is_final,
)
from settlement.mls_settle import _settle_mls_props
from settlement.tennis_settle import _settle_tennis_props, _tennis_snapshot
from settlement.wc_settle import _settle_wc_props
from settlement.ncaaf_settle import _settle_ncaaf_props
from settlement.nba_settle import settle_from_sportsdataverse
from settlement import stored_summary
import nba_sportsdataverse

# The soccer competitions that grade off the roster-stat surface.
_SOCCER_LEAGUES = ("mls", "lcup", "ligamx")


def _latest_scoreboard_snapshot(con: sqlite3.Connection, league: str,
                                event_id: str):
    if not con.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' "
            "AND name='scoreboard_snapshots'").fetchone():
        return None
    row = con.execute("""
        SELECT state, payload
        FROM scoreboard_snapshots
        WHERE league=? AND game_id=?
        ORDER BY fetched_at DESC
        LIMIT 1
    """, (league, str(event_id))).fetchone()
    if not row:
        return None
    try:
        payload = json.loads(row["payload"] or "{}")
    except (TypeError, ValueError):
        payload = {}
    return {"state": row["state"], "payload": payload}


def _score(value):
    if isinstance(value, dict):
        value = value.get("value", value.get("displayValue"))
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return int(number) if number.is_integer() else number


def _final_scores(snapshot_payload: dict, summary_payload):
    home = _score((snapshot_payload.get("home") or {}).get("score"))
    away = _score((snapshot_payload.get("away") or {}).get("score"))
    if home is not None and away is not None:
        return home, away
    competition = (((summary_payload or {}).get("header") or {}).get(
        "competitions") or [{}])[0]
    scores = {}
    for competitor in competition.get("competitors") or []:
        scores[competitor.get("homeAway")] = _score(competitor.get("score"))
    return scores.get("home"), scores.get("away")


def _unsettled_count(con: sqlite3.Connection, game_id: int) -> int:
    """Count the props an early-return leaves open.

    Every normal settler accounts for each input as settled, pending, or
    unmappable.  The finality/link/source guards must preserve that denominator
    too; returning ``pending=0`` for a game with no snapshot made hundreds of
    real props disappear from the batch summary.
    """
    return int(con.execute("""
        SELECT COUNT(*)
        FROM props p
        LEFT JOIN prop_results pr ON pr.prop_id=p.id
        WHERE p.game_id=? AND pr.prop_id IS NULL
    """, (game_id,)).fetchone()[0])


def _pending_result(con: sqlite3.Connection, game_id: int, *, msg: str = "",
                    error_msg: str = "", errors: int = 0) -> dict:
    result = {"settled": 0, "void": 0, "unmappable": 0,
              "pending": _unsettled_count(con, game_id), "errors": errors}
    if msg:
        result["msg"] = msg
    if error_msg:
        result["error_msg"] = error_msg
    return result


def _void_cancelled_game(con: sqlite3.Connection, game_id: int) -> dict:
    """Persist one terminal NULL result per open prop on a sourced cancellation."""
    now = dt.datetime.now(dt.timezone.utc).isoformat()
    prop_ids = [row[0] for row in con.execute(
        "SELECT p.id FROM props p LEFT JOIN prop_results pr ON pr.prop_id=p.id "
        "WHERE p.game_id=? AND pr.prop_id IS NULL", (game_id,))]
    con.executemany(
        "INSERT INTO prop_results(prop_id,actual_value,hit,settled_at) "
        "VALUES (?,NULL,NULL,?)",
        ((prop_id, now) for prop_id in prop_ids),
    )
    con.commit()
    return {"settled": 0, "void": len(prop_ids), "unmappable": 0,
            "pending": 0, "errors": 0,
            "msg": f"game {game_id}: publisher-confirmed cancellation"}


def _publisher_cancellation_reason(result: dict):
    """Return ESPN's explicit cancellation text; never infer it from state."""
    if result.get("completed") is True:
        return None
    for field in ("status", "status_detail"):
        value = str(result.get(field) or "").strip()
        normalized = re.sub(r"[^a-z]", "", value.lower())
        if "postpon" in normalized or "cancel" in normalized:
            return value
    return None


def _nfl_game_logs(con, event_id):
    tables = {row[0] for row in con.execute(
        "SELECT name FROM sqlite_master WHERE name IN ('nfl_schedule', 'player_game_logs')")}
    if len(tables) != 2:
        return None, {}
    game_ids = con.execute("SELECT game_id FROM nfl_schedule WHERE espn=?", (str(event_id),)).fetchall()
    if len(game_ids) != 1:
        return None, {}
    game_id = game_ids[0][0]
    logs = {}
    for player_id, raw in con.execute(
        "SELECT player_id, stats FROM player_game_logs WHERE league='nfl' AND game_id=?",
        (game_id,),
    ):
        if player_id in logs:
            logs[player_id] = {}  # Contradictory rows cannot establish a value.
        else:
            logs[player_id] = json.loads(raw)
    return game_id, logs


def _nfl_return_touchdowns_counted_twice(box, prop) -> float:
    """ESPN lists some kick and punt return scores in the defensive TD cell as well.

    In the 2026 box scores 3 of 5 return touchdowns appear in both places. Return the
    overlap so one touchdown is not graded as two.
    """
    def cell(category):
        return _find_player_stat(box, prop["player_name"], prop["player_team"], category, "TD",
                                 espn_id=prop["espn_id"], league="nfl") or 0.0
    returns = cell("kickReturns") + cell("puntReturns")
    # An interception return is in the defensive cell on its own account.
    return min(returns, max(cell("defensive") - cell("interceptions"), 0.0))


def settle_game(con: sqlite3.Connection, game_id: int, *, repair_ids=None) -> dict:
    """Settle all unsettled props for one prop_games row."""
    game_columns = {row[1] for row in con.execute("PRAGMA table_info(prop_games)")}
    cancellation = ("cancelled_at, cancel_reason, cancel_source"
                    if "cancelled_at" in game_columns
                    else "NULL AS cancelled_at, NULL AS cancel_reason, NULL AS cancel_source")
    game = con.execute(
        "SELECT id, league, home, away, date, espn_event_id, final_home, final_away, "
        f"start_time, {cancellation} FROM prop_games WHERE id=?",
        (game_id,)
    ).fetchone()
    if not game:
        return {"settled": 0, "void": 0, "unmappable": 0, "errors": 1, "error_msg": "game not found"}

    # Repairs own their transaction. Never enter a finality or cancellation branch
    # that commits independently or writes outcomes outside the reviewed set.
    if repair_ids is not None and (not con.in_transaction or game["league"] != "nfl"
            or game["cancelled_at"] or not game["espn_event_id"]
            or game["final_home"] is None or game["final_away"] is None):
        raise ValueError("NFL repair requires a final linked game and an open transaction")
    if game["cancelled_at"] and game["cancel_source"]:
        return _void_cancelled_game(con, game_id)

    league = game["league"]
    espn_event_id = game["espn_event_id"]
    if not espn_event_id and league != "mlb":
        return _pending_result(
            con, game_id,
            msg=f"game {game_id}: no durable publisher event link")
    if not espn_event_id:
        if game["final_home"] is None:
            # Through the PACKAGE, at call time. These were module-level names
            # on the pre-split settlement.py and the finality tests replace them
            # with stubs; against the copies this module bound at import, the
            # stubs are ignored and the test asserts against the live MLB Stats
            # API instead of its own fixture.
            _pkg = sys.modules["settlement"]
            pk = getattr(_pkg, "_fetch_mlb_gamepk", _fetch_mlb_gamepk)(
                game["date"], game["home"], game["away"],
                start_time=game["start_time"])
            final = getattr(_pkg, "_fetch_mlb_final", _fetch_mlb_final)(pk) if pk else None
            if not final:
                return _pending_result(
                    con, game_id,
                    msg=f"game {game_id}: not final yet (no ESPN link; MLB "
                        f"gamePk={pk or 'unresolved'})")
            con.execute("UPDATE prop_games SET final_home=?, final_away=? WHERE id=?",
                        (final[0], final[1], game_id))
            con.commit()
            game = dict(game, final_home=final[0], final_away=final[1])

    # Tennis settlement is DB-first. The scoreboard ingest already persists the
    # per-player set scores and completion state needed by every tennis market we
    # accept; issuing one summary/boxscore request per prop_game would add fan-out
    # and the generic team-sport parser cannot identify tennis athletes anyway.
    if league in ("atp", "wta"):
        snapshot = _tennis_snapshot(con, league, espn_event_id)
        if not snapshot:
            return _pending_result(
                con, game_id,
                msg=f"game {game_id}: no durable tennis scoreboard snapshot")
        if snapshot["state"] != "post":
            return _pending_result(
                con, game_id,
                msg=f"game {game_id}: tennis snapshot is "
                    f"{snapshot['state'] or 'unknown'}")
        props = con.execute("""
            SELECT p.id, p.market, p.line, p.side, p.player_id,
                   pl.name as player_name, pl.team as player_team,
                   pl.espn_id as espn_id
            FROM props p
            JOIN players pl ON pl.id = p.player_id
            LEFT JOIN prop_results pr ON pr.prop_id = p.id
            WHERE p.game_id = ? AND pr.prop_id IS NULL
        """, (game_id,)).fetchall()
        if not props:
            return {"settled": 0, "void": 0, "unmappable": 0, "pending": 0,
                    "errors": 0, "msg": f"game {game_id}: no unsettled props"}
        return _settle_tennis_props(con, props, snapshot)

    # World Cup player logs are written only from publisher-completed matches.
    # They are the durable source for the four player markets we ingest, so no
    # per-game network request or generic team boxscore interpretation is needed.
    if league == "wc":
        published = con.execute(
            "SELECT 1 FROM player_game_logs WHERE league='wc' AND game_id=? LIMIT 1",
            (str(espn_event_id),),
        ).fetchone()
        if not published:
            return _pending_result(
                con, game_id,
                msg=f"game {game_id}: no completed World Cup player logs")
        props = con.execute("""
            SELECT p.id, p.market, p.line, p.side, p.player_id,
                   pl.name as player_name, pl.team as player_team,
                   pl.espn_id as espn_id
            FROM props p
            JOIN players pl ON pl.id = p.player_id
            LEFT JOIN prop_results pr ON pr.prop_id = p.id
            WHERE p.game_id = ? AND pr.prop_id IS NULL
        """, (game_id,)).fetchall()
        if not props:
            return {"settled": 0, "void": 0, "unmappable": 0, "pending": 0,
                    "errors": 0, "msg": f"game {game_id}: no unsettled props"}
        return _settle_wc_props(con, espn_event_id, props)

    # A completed SportsDataverse game is an authoritative finality record and
    # already carries its published score. It can settle NBA props without an
    # ESPN scoreboard snapshot or ESPN player boxscore.
    nba_source_game = (
        nba_sportsdataverse.current_source_game(con, espn_event_id)
        if league == "nba" and espn_event_id else None
    )
    if nba_source_game is not None and game["final_home"] is None:
        con.execute(
            "UPDATE prop_games SET final_home=?,final_away=? WHERE id=?",
            (nba_source_game["home_score"], nba_source_game["away_score"], game_id),
        )
        con.commit()
        game = {key: game[key] for key in game.keys()}
        game["final_home"] = nba_source_game["home_score"]
        game["final_away"] = nba_source_game["away_score"]

    # UFCStats publishes completed bouts only. When every fighter with a numeric
    # prop has one unambiguous, result-bearing row, that source is sufficient
    # finality evidence and settlement does not need a scoreboard snapshot.
    ufcstats_final = (
        league == "ufc"
        and _ufcstats_game_is_final(con, game_id, game["date"])
    )

    # ── Is the game actually over? ──────────────────────────────────────────────
    if game["final_home"] is None and not ufcstats_final:
        snapshot = _latest_scoreboard_snapshot(con, league, espn_event_id)
        if not snapshot:
            return _pending_result(
                con, game_id, msg=f"game {game_id}: no_scoreboard_snapshot")
        snapshot_payload = snapshot["payload"]
        result = {
            "completed": snapshot_payload.get("completed") is True,
            "status": snapshot_payload.get("status"),
            "status_detail": snapshot_payload.get("status_detail"),
        }
        reason = _publisher_cancellation_reason(result)
        cancellation_columns = {"cancelled_at", "cancel_reason", "cancel_source"}
        if reason and cancellation_columns.issubset(game_columns):
            con.execute(
                "UPDATE prop_games SET cancelled_at=?, cancel_reason=?, "
                "cancel_source=? WHERE id=? AND cancelled_at IS NULL",
                (dt.datetime.now(dt.timezone.utc).isoformat(), reason,
                 "espn", game_id),
            )
            con.commit()
            return _void_cancelled_game(con, game_id)
        if snapshot["state"] != "post":
            return _pending_result(
                con, game_id,
                msg=f"game {game_id}: scoreboard snapshot is "
                    f"{snapshot['state'] or 'unknown'}")
        if league != "ufc":
            summary_payload = stored_summary.load(con, league, espn_event_id)
            home_score, away_score = _final_scores(
                snapshot_payload, summary_payload)
            if home_score is not None and away_score is not None:
                con.execute(
                    "UPDATE prop_games SET final_home=?, final_away=? WHERE id=?",
                    (home_score, away_score, game_id))
                con.commit()

    # ── MLB: use MLB Stats API for accurate TB/doubles/strikeouts ──
    if league == "mlb":
        props = con.execute("""
            SELECT p.id, p.market, p.line, p.side, p.player_id, pl.name as player_name, pl.team as player_team,
                   pl.espn_id as espn_id
            FROM props p
            JOIN players pl ON pl.id = p.player_id
            LEFT JOIN prop_results pr ON pr.prop_id = p.id
            WHERE p.game_id = ? AND pr.prop_id IS NULL
        """, (game_id,)).fetchall()
        if not props:
            return {"settled": 0, "void": 0, "unmappable": 0, "errors": 0,
                    "msg": f"game {game_id}: no unsettled props"}
        import settlement
        result = settlement._settle_mlb_props(con, game, props)
        result.setdefault("errors", 0)
        return result

    if league == "ufc":
        props = con.execute("""
            SELECT p.id, p.market, p.line, p.side, p.player_id,
                   pl.name as player_name, pl.team as player_team,
                   pl.espn_id as espn_id
            FROM props p
            JOIN players pl ON pl.id = p.player_id
            LEFT JOIN prop_results pr ON pr.prop_id = p.id
            WHERE p.game_id = ? AND pr.prop_id IS NULL
        """, (game_id,)).fetchall()
        if not props:
            return {"settled": 0, "void": 0, "unmappable": 0, "pending": 0,
                    "errors": 0, "msg": f"game {game_id}: no unsettled props"}
        return _settle_ufc_props(con, game, props)

    # Every soccer competition grades from durable per-appearance rows.  A live
    # summary is retained only as a lazy fallback for first-goal ordering when
    # the stored first_goal field cannot answer that event market.
    if league in _SOCCER_LEAGUES:
        props = con.execute("""
            SELECT p.id, p.market, p.line, p.side, p.player_id,
                   pl.name as player_name, pl.team as player_team,
                   pl.espn_id as espn_id
            FROM props p
            JOIN players pl ON pl.id = p.player_id
            LEFT JOIN prop_results pr ON pr.prop_id = p.id
            WHERE p.game_id = ? AND pr.prop_id IS NULL
        """, (game_id,)).fetchall()
        if not props:
            return {"settled": 0, "void": 0, "unmappable": 0, "pending": 0,
                    "errors": 0, "msg": f"game {game_id}: no unsettled props"}
        return _settle_mls_props(
            con,
            game,
            props,
            summary_loader=lambda: stored_summary.load(
                con, league, espn_event_id),
        )

    # NCAAF grades the durable CFBD line first and falls back to the site
    # boxscore for what the line cannot answer; every attempt lands in
    # settlement_attempts. See settlement/ncaaf_settle.py.
    if league == "ncaaf":
        props = con.execute("""
            SELECT p.id, p.market, p.line, p.side, p.player_id,
                   pl.name as player_name, pl.team as player_team,
                   pl.espn_id as espn_id
            FROM props p
            JOIN players pl ON pl.id = p.player_id
            LEFT JOIN prop_results pr ON pr.prop_id = p.id
            WHERE p.game_id = ? AND pr.prop_id IS NULL
        """, (game_id,)).fetchall()
        if not props:
            return {"settled": 0, "void": 0, "unmappable": 0, "pending": 0,
                    "errors": 0, "msg": f"game {game_id}: no unsettled props"}
        return _settle_ncaaf_props(
            con, game, props,
            boxscore_loader=lambda: stored_summary.boxscore(
                con, league, espn_event_id))

    if league == "nba":
        props = con.execute("""
            SELECT p.id,p.market,p.line,p.side,p.player_id
              FROM props p
              LEFT JOIN prop_results pr ON pr.prop_id=p.id
             WHERE p.game_id=? AND pr.prop_id IS NULL
        """, (game_id,)).fetchall()
        if not props:
            return {"settled": 0, "void": 0, "unmappable": 0, "pending": 0,
                    "errors": 0, "msg": f"game {game_id}: no unsettled props"}
        sourced = settle_from_sportsdataverse(
            con, game_id, str(espn_event_id), props
        )
        if sourced is not None:
            return sourced

    box = stored_summary.boxscore(con, league, espn_event_id)
    if not box and league != "nfl":
        return _pending_result(
            con, game_id, msg=f"game {game_id}: no_stored_summary")

    # Find unsettled props for this game
    # A late capture may be a live line. Keep it pending even if the game
    # is subsequently linked or the player is corrected.
    timing = "0"
    if league == "nfl" and game["start_time"] and any(
            col[1] == "captured_at" for col in con.execute("PRAGMA table_info(props)")):
        timing = "coalesce(julianday(p.captured_at) >= julianday(:kickoff), 1)"
    props = con.execute(f"""
        SELECT p.id, p.market, p.line, p.side, p.player_id, pl.name as player_name, pl.team as player_team,
               pl.espn_id as espn_id, {timing} as possible_live
        FROM props p
        JOIN players pl ON pl.id = p.player_id
        LEFT JOIN prop_results pr ON pr.prop_id = p.id
        WHERE p.game_id = :game AND pr.prop_id IS NULL
    """, {"game": game_id, "kickoff": game["start_time"]}).fetchall()

    settled = 0
    void = 0
    unmappable = 0
    pending = 0
    errors = 0
    now = dt.datetime.now(dt.timezone.utc).isoformat()

    nfl_game_id, nfl_logs = _nfl_game_logs(con, espn_event_id) if league == "nfl" else (None, {})
    holds = {}
    if league == "nfl":
        from nfl_prop_identity import identity_holds
        if repair_ids is not None:
            props = [p for p in props if p["id"] in repair_ids]
            if {p["id"] for p in props} != repair_ids:
                raise ValueError("NFL repair scope changed")
        holds = identity_holds(con, game, nfl_game_id, props, box)
    special_only = set()
    if nfl_game_id and {"off_snaps", "def_snaps", "st_snaps"} <= {
            col[1] for col in con.execute("PRAGMA table_info(player_game_availability)")}:
        special_only = {r[0] for r in con.execute(
            """SELECT player_id FROM player_game_availability
               WHERE league='nfl' AND game_id=? AND st_snaps>0 AND off_snaps=0 AND def_snaps=0""",
            (nfl_game_id,))}
    nfl_zeros = {}
    nfl_inactive = {}
    for prop in props:
        market = normalize_market(prop["market"])
        if prop["id"] in holds or prop["possible_live"] or (prop["player_id"] in special_only and
                                      NFL_ZERO_EVIDENCE.get(market) == "off_snaps"):
            pending += 1
            continue
        log_key = NFL_LOG_MARKETS.get(market) if league == "nfl" else None
        nfl_field = _MARKET_STAT_KEY["nfl"].get(market) if league == "nfl" else None
        mapping = resolve_market(league, prop["market"])
        if mapping is None and not nfl_field:
            unmappable += 1
            continue

        if not prop["espn_id"]:
            # Name only: no player-ID match. The box-score section is found by the stored club, and that club is
            # today's club, not the club the player was on in this game. Leave it pending. See
            # docs/issues/settlement-name-only-pending.md.
            pending += 1
            continue

        category, stat_key = mapping or (None, None)
        stats = nfl_logs.get(prop["player_id"])
        logged = actual_from_log(stats, market) if stats is not None and nfl_field else None
        if stats and (stats.get("minutes") in (0, "0") or stats.get("appearances") in (0, "0")):
            logged = None
        zero = False
        if nfl_game_id and stats is None and nfl_field:
            key = (prop["player_id"], market)
            if key not in nfl_zeros:
                nfl_zeros[key] = bool(snap_zero_games(con, *key, game_id=nfl_game_id))
            zero = nfl_zeros[key]
        if nfl_game_id and prop["player_id"] not in nfl_inactive:
            nfl_inactive[prop["player_id"]] = bool(inactive_games(
                con, prop["player_id"], game_id=nfl_game_id))
        if league == "nfl" and (
            nfl_inactive.get(prop["player_id"]) or _player_did_not_play(
                box, prop["player_name"], "", espn_id=prop["espn_id"], league=league)
        ):
            if logged is not None or zero:
                pending += 1
                continue
            con.execute(
                "INSERT INTO prop_results(prop_id, actual_value, hit, settled_at) VALUES (?,NULL,NULL,?)",
                (prop["id"], now),
            )
            void += 1
            continue

        if logged is not None:
            actual = logged
        elif (log_key or (stats is not None and nfl_field)
              or (isinstance(nfl_field, str) and nfl_field in NFL_WITHHOLDS)):
            actual = None
        elif box and category is None and mapping is not None:
            components = resolve_compound_market(league, prop["market"])
            if not components:
                unmappable += 1
                continue
            actual = _find_player_compound_stat(
                box, prop["player_name"], prop["player_team"],
                [component[0] for component in components],
                [component[1] for component in components],
                espn_id=prop["espn_id"],
                missing_as_zero=league == "ncaaf", league=league)
            if actual and league == "nfl" and stat_key == "total_touchdowns":
                actual -= _nfl_return_touchdowns_counted_twice(box, prop)
        elif box and mapping is not None:
            actual = _find_player_stat(
                box, prop["player_name"], prop["player_team"],
                category, stat_key, espn_id=prop["espn_id"], league=league)
        else:
            actual = None
        if zero:
            actual = 0.0 if actual is None or actual == 0 else None

        # ESPN omits a player from a category when his result there is zero.
        # Grade that omission as zero only when another boxscore category
        # independently proves the same stable athlete appeared. A player
        # absent from the whole boxscore remains pending instead of turning a
        # possible DNP into a losing over/winning under.
        if (actual is None and league == "ncaaf"
                and _player_appeared(
                    box, prop["player_name"], prop["player_team"],
                    espn_id=prop["espn_id"], league=league)):
            actual = 0.0

        # A missing player stat is not a zero. For NBA, only ESPN's explicit
        # didNotPlay marker is sufficient evidence to settle as a void.
        if (actual is None and league == "nba"
                and _player_did_not_play(
                    box, prop["player_name"], prop["player_team"],
                    espn_id=prop["espn_id"], league=league)):
            try:
                con.execute(
                    "INSERT INTO prop_results(prop_id, actual_value, hit, settled_at) "
                    "VALUES (?,NULL,NULL,?)", (prop["id"], now))
                void += 1
            except Exception:
                errors += 1
            continue

        if actual is None:
            pending += 1
            continue

        line = prop["line"]
        side = (prop["side"] or "").lower()
        if side == "over":
            hit = 1 if actual > line else (0 if actual < line else None)
        elif side == "under":
            hit = 1 if actual < line else (0 if actual > line else None)
        else:
            unmappable += 1
            continue

        try:
            con.execute(
                "INSERT INTO prop_results(prop_id, actual_value, hit, settled_at) VALUES (?,?,?,?)",
                (prop["id"], actual, hit, now))
            settled += 1
        except Exception as e:
            errors += 1

    if repair_ids is None:
        con.commit()
    return {"settled": settled, "void": void, "unmappable": unmappable,
            "pending": pending, "errors": errors, **({"identity_holds": holds} if holds else {})}
