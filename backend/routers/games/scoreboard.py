"""routers/games/scoreboard.py — /api/{league}/games serving path and its helpers."""
import datetime as dt
import json
import threading
import time

from fastapi import HTTPException, Query
from fastapi.responses import JSONResponse
from typing import Optional
from _core import *
from . import router
from .contexts import _attach_cod_detail_ids


def _db():
    """Resolve `routers.games._db` at call time.

    Tests patch the package attribute (`patch.object(games, "_db", fixture)`)
    before calling handlers, so the DB door must be read through the package
    namespace when a handler runs, not bound at import time.
    """
    from routers.games import _db as _pkg_db
    return _pkg_db()


def kick_game_stories(*args, **kwargs):
    """Resolve `routers.games.kick_game_stories` at call time (see `_db`)."""
    from routers.games import kick_game_stories as _pkg_kgs
    return _pkg_kgs(*args, **kwargs)



# How stale our own last read may be before the serving path stops trusting it.
# The schedule timer runs every 10 minutes and the live poller every minute, so
# anything past this means a timer is not running -- and a dead timer must
# degrade to calling the publisher, not quietly serve a half-hour-old score.
# Staleness that nobody can see is worse than a slow page: a frozen board looks
# exactly like a correct one.
_SNAPSHOT_MAX_AGE = 15 * 60
_LOCAL_ONLY_LEAGUES = {"unl", "friendlies"}


def _scoreboard_snapshot(league: str, game_date: str):
    """Our stored slate for this day, or None to fall through to the publisher.

    None means one of two things, and both of them are honest reasons to ask
    upstream: we have never fetched this (league, date), or what we hold is
    older than `_SNAPSHOT_MAX_AGE`. An empty list is different -- it is the
    publisher having told us there are no games -- and it is served as such.
    """
    try:
        import scoreboard_store
        stored = scoreboard_store.read(league, game_date)
    except Exception as exc:
        print(f"[scores] snapshot unreadable league={league} date={game_date}: "
              f"{type(exc).__name__}: {exc}")
        return None
    if stored is None:
        return None
    age = stored.get("age_seconds")
    if age is None:
        return None
    if age > _SNAPSHOT_MAX_AGE:
        states = {str(game.get("state") or "").lower()
                  for game in stored["games"]}
        # Never serve a stale live score. Scheduled and completed games are
        # durable publisher facts, though, and must not disappear merely
        # because the next timer tick or shared lock is late.
        safe_stale = bool(stored["games"]) and "in" not in states
        if not safe_stale and not _nothing_newer_to_have(league, game_date):
            return None
    return stored["games"], age


def _capture_completed_day(league: str, game_date: str, games):
    """Persist a finished day the ingest never got to, so it is asked once.

    Merged, not replaced: a partial answer must never erase a final we hold.
    Returns ``(games, stale)`` from the store, or None when the write failed.

    This is the only write the serving path makes, and it is what turns the
    "never ask about a finished day" rule from a promise into a fact: the next
    viewer reads SQLite. A failure here is logged and swallowed -- the response
    is already correct, and a board must not 500 because a cache write did.
    """
    try:
        import scoreboard_store
        return scoreboard_store.merge_completed(league, game_date, games)
    except Exception as exc:
        print(f"[scores] could not store completed day league={league} "
              f"date={game_date}: {type(exc).__name__}: {exc}")
        return None


def _nothing_newer_to_have(league: str, game_date: str) -> bool:
    """Is this snapshot old because a timer died, or because it is finished?

    The age ceiling exists to catch a dead timer. It must not also retire the
    days the ingest is deliberately not refreshing -- an out-of-season league,
    a day where every game is final, a slate the publisher said was empty. Those
    go hours or months without a write BY DESIGN, and falling through to ESPN
    for them would put back exactly the per-request upstream call this replaced,
    on the leagues that need it least.
    """
    try:
        import league_activity
        import scoreboard_store
        if league_activity.plays_on(league, game_date) is False:
            return True
        wanted, _ = scoreboard_store.needs_refresh(league, game_date)
        return not wanted
    except Exception:
        # Unknown is not "fine". Fall through and ask the publisher.
        return False


def _results_for_day(league: str, game_date: str):
    """Return ``(games, gaps)`` from ``team_game_results`` for one day.

    ``games`` are the usable finals in the scoreboard's shared shape. ``gaps``
    are the games the table itself says exist on this day but cannot show a
    final for: a row still ``scheduled``, a one-sided pair, or contradictory
    scores. A nonempty ``games`` therefore never reads as a whole slate.

    ``team_game_results.game_date`` is day-precision data.  Keep it that way:
    inventing ``T00:00:00Z`` would move the result onto the prior viewer-local
    day throughout the Americas.  The browser recognizes a date-only value and
    keeps it in the backend bucket that was requested.

    A game is usable only when the published result holds exactly one home row
    and one away row with reciprocal scores.
    """
    league = league.lower()
    try:
        with closing(_db()) as con:
            rows = con.execute(
                "SELECT game_id, game_date, team, opponent, home_away,"
                " score_for, score_against, status"
                " FROM team_game_results WHERE league=? AND game_date=?"
                " ORDER BY game_id, home_away, team",
                (league, game_date),
            ).fetchall()
    except sqlite3.Error as exc:
        print(
            f"[scores] DB fallback unavailable league={league} "
            f"date={game_date} error={type(exc).__name__}: {exc}"
        )
        return [], []

    grouped = {}
    for row in rows:
        grouped.setdefault(str(row["game_id"]), []).append(row)

    games, gaps, rejected = [], [], []
    for game_id, pair in grouped.items():
        done = [row for row in pair if row["status"] == "completed"]
        homes = [row for row in done if row["home_away"] == "home"]
        aways = [row for row in done if row["home_away"] == "away"]
        if (
            len(homes) == 1
            and len(aways) == 1
            and homes[0]["score_for"] is not None
            and aways[0]["score_for"] is not None
            and homes[0]["score_against"] == aways[0]["score_for"]
            and aways[0]["score_against"] == homes[0]["score_for"]
        ):
            home, away = homes[0], aways[0]
            games.append({
                "game_id": game_id,
                "date": str(home["game_date"]),
                "date_precision": "day",
                "state": "post",
                "completed": True,
                "status": home["status"],
                "home": {"abbrev": home["team"], "score": home["score_for"]},
                "away": {"abbrev": away["team"], "score": away["score_for"]},
            })
            continue
        if done:
            rejected.append(game_id)
        row = pair[0]
        sides = (row["team"], row["opponent"])
        home, away = sides if row["home_away"] == "home" else sides[::-1]
        gaps.append({
            "game_id": game_id,
            "home": {"abbrev": home, "score": None},
            "away": {"abbrev": away, "score": None},
        })

    if (games or gaps) and league in ("nhl", "nfl", "mlb", "ncaaf", "nba"):
        from game_angle import detail_id
        with closing(_db()) as con:
            for item in games + gaps:
                linked = detail_id(con, league, game_date, item)
                if linked and linked != item["game_id"]:
                    item["detail_game_id"] = linked

    refiled = _final_on_another_day(league, game_date, games + gaps)
    if refiled:
        games = [g for g in games if _published_id(g) not in refiled]
        gaps = [g for g in gaps if _published_id(g) not in refiled]

    if rejected:
        print(
            f"[scores] DB fallback rejected {len(rejected)} unpaired or "
            f"contradictory games league={league} date={game_date}: "
            f"{','.join(rejected[:10])}"
        )
    return games, gaps


def _published_id(game) -> str:
    """The publisher's id for a row that may be keyed in another vocabulary."""
    return str(game.get("detail_game_id") or game["game_id"])


def _final_on_another_day(league: str, game_date: str, items):
    """Ids whose final the snapshot store files under a different day only.

    The store files by the league's slate day, worked out from the start time. A
    results job that filed by UTC date puts a late game on the following day, and
    the board would then show it on both. It is left to the day it was played.
    """
    ids = [_published_id(item) for item in items]
    if not ids:
        return set()
    try:
        with closing(_db()) as con:
            rows = con.execute(
                "SELECT game_id, game_date, payload FROM scoreboard_snapshots"
                " WHERE league=? AND game_date LIKE '____-__-__'"
                f" AND game_id IN ({','.join('?' * len(ids))})",
                [league] + ids).fetchall()
    except sqlite3.OperationalError as exc:
        print(f"[scores] slate day unchecked league={league} date={game_date}: {exc}")
        return set()
    import scoreboard_store
    here = {row["game_id"] for row in rows if row["game_date"] == game_date}
    return {row["game_id"] for row in rows
            if row["game_id"] not in here and scoreboard_store.is_final(json.loads(row["payload"]))}


def _games_from_db(league: str, game_date: str):
    """The usable finals alone, for a caller with no other source to reconcile."""
    return _results_for_day(league, game_date)[0]


def _matchup(league: str, game):
    """The two teams as an unordered key in one vocabulary, or None if unknown.

    Unordered because publishers disagree about who is home at a neutral site.
    """
    from team_codes import key_code
    codes = []
    for side in ("home", "away"):
        code = (game.get(side) or {}).get("abbrev")
        if not code:
            return None
        try:
            codes.append(key_code(league, str(code)))
        except ValueError:
            codes.append(str(code).strip().upper())
    return tuple(sorted(codes))


def _scoreline(league: str, game):
    """{team: score}, so a scoreline compares equal whoever is listed as home."""
    from team_codes import key_code
    line = {}
    for side in ("home", "away"):
        team = game.get(side) or {}
        code, score = str(team.get("abbrev") or ""), team.get("score")
        try:
            code = key_code(league, code)
        except ValueError:
            code = code.strip().upper()
        try:
            line[code] = None if score is None else float(score)
        except (TypeError, ValueError):
            line[code] = None
    return line


def _reconcile_slate(league: str, results, gaps, slate):
    """Merge one day's stored finals with the published slate, one row per game.

    Returns ``(games, added, missing)``. A stored final always wins over the
    slate's copy of the same game. A slate game no final accounts for is added.
    ``missing`` names each game a source expects and no source can show.

    Games match on id first (``detail_game_id`` is the publisher's id for a row
    keyed in another vocabulary), then on the two teams, equal scorelines first,
    so each half of a doubleheader claims its own row. Every slate row can be
    claimed once, which is what stops a game appearing twice.
    """
    slate_by_id = {}
    for game in slate:
        slate_by_id.setdefault(str(game.get("game_id")), game)
    unclaimed = dict(slate_by_id)

    games, unlinked, seen = [], [], set()
    first = {}
    for result in results:
        published_id = _published_id(result)
        if published_id in seen:
            other = first[published_id]
            same = _matchup(league, result) == _matchup(league, other)
            print(f"[scores] {'duplicate stored result' if same else 'one id on two games'} "
                  f"league={league} game={result['game_id']} published_id={published_id}")
            if same:
                continue
            # The crosswalk gave one id to two different games. Both were played;
            # which of them the id belongs to is unknown, so neither links to it.
            for game in (result, other):
                game.pop("detail_game_id", None)
            games.append(result)
            continue
        first[published_id] = result
        seen.add(published_id)
        games.append(result)
        if unclaimed.pop(published_id, None) is None and published_id not in slate_by_id:
            unlinked.append(result)

    def claim(item, same_score):
        teams = _matchup(league, item)
        if teams is None:
            return None
        for game_id, game in unclaimed.items():
            if _matchup(league, game) != teams:
                continue
            if same_score and _scoreline(league, game) != _scoreline(league, item):
                continue
            return unclaimed.pop(game_id)
        return None

    for same_score in (True, False):
        waiting = []
        for result in unlinked:
            match = claim(result, same_score)
            if match is None:
                waiting.append(result)
                continue
            if str(match["game_id"]) != result["game_id"]:
                result["detail_game_id"] = str(match["game_id"])
            if not same_score and match.get("state") == "post":
                print(f"[scores] stored result and slate disagree league={league} "
                      f"game={result['game_id']} slate_game={match['game_id']}")
        unlinked = waiting

    added = list(unclaimed.values())
    if results:
        # Stored finals carry team codes only. A name on one row alone would make
        # the board label that game differently from every other one.
        added = [{**game, **{
            side: {k: v for k, v in (game.get(side) or {}).items()
                   if k not in ("name", "nickname")}
            for side in ("home", "away")}} for game in added]
    missing = []
    for gap in gaps:
        published_id = _published_id(gap)
        if published_id in slate_by_id or published_id in seen:
            continue
        seen.add(published_id)  # both sources can name the same absent game
        teams = _matchup(league, gap)
        if teams and any(_matchup(league, game) == teams for game in added):
            continue
        # A frozen live row (it carries a state) whose final we already hold
        # under another id is the same game, and its id is the detail link.
        held = next((r for r in unlinked
                     if gap.get("state") and _matchup(league, r) == teams), None)
        if held is not None:
            unlinked.remove(held)
            held["detail_game_id"] = published_id
            continue
        missing.append(gap["game_id"])
    return games + added, added, missing


def _is_completed_day(league: str, game_date: str) -> bool:
    """Is this slate day over on the league's own clock?

    ``game_date`` is the slate day (America/New_York for most leagues). The
    server runs on UTC, whose date rolls over at 19:00 or 20:00 Eastern, so a
    server-date comparison called tonight's slate finished during prime time.
    """
    import scoreboard_store
    try:
        return dt.date.fromisoformat(game_date) < dt.date.fromisoformat(
            scoreboard_store._today_for(league))
    except ValueError:
        return False


# A known gap is worth one request to the publisher, not one per page view. An
# answer that closes it is stored and never asked for again; this bounds one that
# does not. A day old enough to be settled is asked about once a day at most.
_GAP_RETRY_SECONDS = 15 * 60
_OLD_GAP_RETRY_SECONDS = 24 * 60 * 60
_OLD_GAP_DAYS = 2
_gap_asked_at = {}
_gap_lock = threading.Lock()


def _may_ask_about_gap(league: str, game_date: str) -> bool:
    import scoreboard_store
    age = (dt.date.fromisoformat(scoreboard_store._today_for(league))
           - dt.date.fromisoformat(game_date)).days
    wait = _GAP_RETRY_SECONDS if age <= _OLD_GAP_DAYS else _OLD_GAP_RETRY_SECONDS
    now = time.monotonic()
    with _gap_lock:
        last = _gap_asked_at.get((league, game_date))
        if last is not None and now - last < wait:
            return False
        _gap_asked_at[(league, game_date)] = now
        return True


def _split_frozen(rows):
    """``(servable, frozen)``: a live score nobody refreshed must not be served."""
    frozen = [g for g in rows if str(g.get("state") or "").lower() == "in"]
    return [g for g in rows if g not in frozen], frozen


def _completed_day_slate(league: str, game_date: str, *, allow_upstream: bool = True):
    """``(games, source, snapshot_age, missing)`` for a day that is over.

    ``team_game_results`` and ``scoreboard_snapshots`` are filled by different
    jobs from different publishers, and either can lag the other by hours: on
    2026-12-27 the snapshot had the late game final five hours before nflverse
    published its score. Neither one alone proves the slate is whole, so both
    are read and reconciled. This costs SQLite reads only.

    The publisher is asked when we hold nothing for the day, or when a game is
    known to lack a result: a source names it and neither can show it, its live
    score froze, or it is still "scheduled" after it should have been played.
    `_may_ask_about_gap` bounds that per day, however many people are looking.
    """
    import scoreboard_store
    results, gaps = _results_for_day(league, game_date)
    snapshot = _scoreboard_snapshot(league, game_date)
    if snapshot is not None:
        slate, age = snapshot
        stuck = []
    else:
        # Unusable as a whole usually means one game froze mid-play. Its live
        # score must not be served, but the other games beside it are still facts.
        age = None
        try:
            stored = (scoreboard_store.read(league, game_date) or {}).get("games") or []
        except Exception as exc:
            print(f"[scores] snapshot unreadable league={league} date={game_date}: "
                  f"{type(exc).__name__}: {exc}")
            stored = []
        slate, stuck = _split_frozen(stored)

    def reconcile(slate, stuck):
        games, added, missing = _reconcile_slate(league, results, gaps + stuck, slate)
        # An overdue row stays on the board, since the game is real, but it is
        # counted as missing: we cannot show what happened in it.
        overdue = [str(g["game_id"]) for g in added if scoreboard_store.is_overdue(g)]
        return games, added, missing + overdue

    games, added, missing = reconcile(slate, stuck)
    if results:
        source = "team_game_results+scoreboard_snapshots" if added else "team_game_results"
    elif snapshot is not None or slate:
        source = "scoreboard_snapshots"
    else:
        source = "unavailable"
    if not added and results:
        age = None

    nothing_held = snapshot is None and not games and not missing
    if allow_upstream and league not in _LOCAL_ONLY_LEAGUES and (
            nothing_held or (missing and _may_ask_about_gap(league, game_date))):
        try:
            published = espn.games(league, game_date)
        except ValueError as exc:
            if not games:
                raise HTTPException(404, str(exc))
            print(f"[scores] gap uncapturable league={league} date={game_date}: {exc}")
        except Exception as exc:
            print(f"[scores] completed day uncapturable league={league} "
                  f"date={game_date}: {type(exc).__name__}: {exc}")
        else:
            # An empty answer for a day we hold games for is not evidence the
            # games were not played, so it changes nothing.
            if published or nothing_held:
                merged = _capture_completed_day(league, game_date, published)
                if merged is not None:
                    rows, stale = merged
                    frozen = [g for g in stale if g.get("state") == "in"]
                    slate = [g for g in rows if g not in frozen]
                else:
                    # Not stored, still true: show the answer beside our finals.
                    rows = {str(g["game_id"]): g for g in published}
                    rows.update({str(g["game_id"]): g for g in slate
                                 if scoreboard_store.is_final(g)})
                    slate = list(rows.values())
                    frozen = [g for g in stuck if str(g["game_id"]) not in rows]
                games, added, missing = reconcile(slate, frozen)
                source = "team_game_results+espn" if results else "espn"
                age = None

    if missing:
        print(f"[scores] slate incomplete league={league} date={game_date} "
              f"served={len(games)} missing={','.join(missing[:10])}")
    return games, source, age, missing


@router.get("/api/{league}/games")
def get_games(league: str, date: Optional[str] = Query(None, description="YYYY-MM-DD (default today)")):
    if league.lower() == "cod":
        # Call of Duty League — breakingpoint.gg (persists completed matches)
        # Falls back to cdl_client if breakingpoint is unreachable
        try:
            import breakingpoint_client
            matches = breakingpoint_client.get_cod_matches(date_str=date)
            if matches:
                # EWC bracket rows: reconcile against the indexed PandaScore codmw EWC window
                # (once per refresh) so raw "TBD" participants never reach the scoreboard. Non-EWC
                # CDL rows pass through unchanged. See routers/esports/cod_ewc.py.
                from routers.esports.cod_ewc import reconcile_cod_matches
                matches = reconcile_cod_matches(matches)
                return _attach_cod_detail_ids(matches)
        except Exception as e:
            print(f"[sports_service] breakingpoint failed ({e}), falling back to cdl_client")
        import cdl_client
        return _attach_cod_detail_ids(cdl_client.get_matches(date_str=date))
    lg = league.lower()
    data_source = "espn"
    requested_date = date or dt.date.today().isoformat()
    is_completed_day = date is not None and _is_completed_day(lg, date)

    games = None
    snapshot_age = None
    missing = []
    if is_completed_day:
        games, data_source, snapshot_age, missing = _completed_day_slate(
            lg, requested_date)
    else:
        # Rung 1 is now OUR OWN last read of the publisher, not the publisher.
        # `ingest_scoreboards.py` refreshes the slate on a timer and re-reads
        # only what is in flight, so the page costs a SQLite read and the
        # upstream spend stops scaling with how many people are on the site.
        # Measured 2026-08-18: a cold board was 22 ESPN requests, and the
        # serving process answers its own per-host ceiling with a 60 second
        # sleep, so the board stalled itself every few loads.
        snapshot = _scoreboard_snapshot(lg, requested_date)
        if snapshot is not None:
            games, snapshot_age = snapshot
            data_source = "scoreboard_snapshots"
    if lg in _LOCAL_ONLY_LEAGUES and data_source == "espn":
        # FotMob-only competitions are populated by the registry job. A missed
        # snapshot is unavailable evidence, not permission to call ESPN or to
        # manufacture an empty published slate.
        games = []
        data_source = "unavailable"
    if not is_completed_day and data_source == "espn":
        try:
            games = espn.games(league, date)
        except ValueError as e:
            raise HTTPException(404, str(e))
        except Exception as exc:
            games = _games_from_db(lg, requested_date)
            data_source = "team_game_results" if games else "unavailable"
            if not games:
                # Third rung. We persist FINISHED games, so on the day itself
                # the DB has nothing and the board goes blank — which is exactly
                # when ESPN's per-host request COUNT runs out. Bovada is a
                # different host with the same slate, and its per-event endpoint
                # carries score and clock. It never invents one: a game it
                # cannot vouch for arrives with score None and renders as a dash.
                try:
                    import scoreboard_fallback
                    games = scoreboard_fallback.bovada_games(lg, requested_date)
                    if games:
                        data_source = "bovada"
                except Exception as fallback_exc:
                    print(f"[scores] bovada fallback failed league={lg}: "
                          f"{type(fallback_exc).__name__}: {fallback_exc}")
                    games = []
            print(
                f"[scores] publisher unavailable league={lg} date={requested_date} "
                f"error={type(exc).__name__}: {exc}; "
                f"fallback_games={len(games)} source={data_source}"
            )

    # ── finished-game final score: prefer our captured final ───────────────
    # The schedule above is ESPN-first because live and upcoming games are not
    # persisted.  For a post-state game, however, prefer OUR captured final
    # (scoring_plays, then team_game_results) over the scoreboard tick. These
    # helpers are DB-only; they make no additional ESPN request.
    if data_source == "espn":
        for g in games:
            if g.get("state") != "post":
                continue
            final = _final_score_from_db(lg, g["game_id"])
            if final:
                if g.get("home"):
                    g["home"]["score"] = final["home"]
                if g.get("away"):
                    g["away"]["score"] = final["away"]
    # "Write the preview whenever we find out about the game." That used to mean
    # this handler, because the page load was the fetch. It is not any more: the
    # ingest is where we find out, so `ingest_scoreboards.py` kicks the stories
    # and this only covers the path where the handler did call the publisher
    # itself. Leaving it on the snapshot path as well would put the generation
    # back into the request that the snapshot exists to keep cheap.
    if data_source == "espn" and lg in ("nba", "nhl", "mlb", "nfl"):
        kick_game_stories(lg, games, refresh_evidence=True)
    max_age = 15 if data_source == "unavailable" else 30
    headers = {
        "Cache-Control": f"public, max-age={max_age}",
        "X-LP-Data-Source": data_source,
    }
    if snapshot_age is not None:
        # How old the publisher's answer is, not how old the response is. A
        # score with no age is a claim about now that we cannot support.
        headers["X-LP-Data-Age"] = str(snapshot_age)
    if missing:
        # Say so when a game we know about cannot be shown. A short slate looks
        # exactly like a complete one.
        headers["X-LP-Slate-Missing"] = str(len(missing))
    return JSONResponse(content=games, headers=headers)


@router.get("/api/{league}/kalshi-live")
def get_kalshi_live(league: str):
    """Live tennis points from the trade desk's Kalshi poller (atp and wta only)."""
    from kalshi_live_state import TOUR_BY_LEAGUE, read_live
    if league.lower() not in TOUR_BY_LEAGUE:
        raise HTTPException(status_code=404, detail="kalshi-live is tennis only (atp, wta)")
    return JSONResponse(content=read_live(league))
