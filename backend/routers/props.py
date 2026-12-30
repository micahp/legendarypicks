"""routers/props.py — props endpoints. Handlers only; shared code lives in _core."""
from fastapi import APIRouter, Header, HTTPException, Query
from fastapi.responses import JSONResponse
from typing import Optional
from _core import *
from prop_game_merge import fold_prop_game
from settlement.boxscore_extract import _find_player_stat
from nfl_prop_actuals import actual_from_log, inactive_games, snap_zero_games
import league_membership
import actual_starts
import json
import logging
import datetime as dt

logger = logging.getLogger(__name__)

router = APIRouter()


# What "still on the board" means, in ONE place because the slate has two query paths (summary and
# fully-nested) and they must not drift apart.
#
# It used to be `pg.date >= date('now')`, and that is two different rulers in one board: `pg.date`
# is a UTC calendar date, but the client groups and labels every game by its LOCAL date derived
# from start_time. A match at 2026-08-17T00:30Z is stored under Aug 17 and rendered as "Sun,
# Aug 16, 7:30 PM" -- so on 2026-08-17 the first thing on the board was a header for YESTERDAY
# holding four games that had already finished (both Sunday-night MLS fixtures, Tiafoe/Sonego,
# Svitolina/Valentova). The board looked frozen in time.
#
# So filter on the instant, not the calendar date. The 3-hour grace keeps a game that is currently
# being played on the board and drops it once it is over; a pregame props board that still lists a
# finished game is offering a bet nobody can take.
#
# COALESCE matters: 17 of the 75 upcoming MLS rows carry no start_time at all (2026-08-17), and a
# bare start_time comparison would silently delete them from the board. Those fall back to the end
# of their stored date, so a row with no time survives the whole day it is dated for.
# Named, because ORDERING needs the same ruler as filtering. 2026-08-19: the filter above
# was fixed to use the instant and the ORDER BY was left on `pg.date`, so once two rows
# disagreed about which calendar day a 21:30 ET kickoff belongs to, a 9:30pm game sorted
# ahead of a 7:00pm one on the same board.
# The fallback is `date(pg.date, '+1 day') || 'T05:00:00'`, not `pg.date || 'T23:59:59Z'`,
# and the difference is the 2026-08-19 convention fix. `pg.date` is now the America/New_York
# SLATE DAY for every league but tennis, so `pg.date || 'T23:59:59Z'` is not the end of that
# day at all -- it is 7:59pm Eastern, in the middle of the evening slate. A timeless row
# dated today fell off the board mid-evening, and only looked roughly right because the
# 3-hour grace below happened to push it to about 11pm.
# 05:00Z is midnight Eastern in EST, the worst case of the two offsets. In EDT that is one
# extra hour of grace for a row whose kickoff we do not know, which is the safe direction:
# this fallback exists precisely so a row with no time is not silently deleted from the board.
_KICKOFF = ("datetime(COALESCE(NULLIF(pg.start_time, ''), "
            "date(pg.date, '+1 day') || 'T05:00:00'))")

_UPCOMING = _KICKOFF + " >= datetime('now', '-3 hours')"


_CorePropIngest = PropIngest


class PropIngest(_CorePropIngest):
    start_time: Optional[str] = None


def _league_sql(column: str, league: Optional[str], leagues: Optional[str]):
    """A bound league predicate supporting one legacy key or a sport rollup."""
    if isinstance(league, str) and league.strip():
        return f" AND LOWER({column}) = ?", [league.strip().lower()]
    league_rollup = leagues if isinstance(leagues, str) else ""
    values = sorted({
        value.strip().lower()
        for value in league_rollup.split(",")
        if value.strip()
    })
    if not values:
        return "", []
    return (
        f" AND LOWER({column}) IN ({','.join('?' for _ in values)})",
        values,
    )


def _ncaaf_slate_display(con, game_ids):
    """Published full team names and ranks for NCAAF slate cards.

    ``prop_games`` carries ingestion identity and may still contain a sportsbook's
    school-only spelling. Rankings are volatile display metadata, so neither one
    belongs in the identity key. Once a row is linked, the stored scoreboard event
    is the authority for both the school-plus-nickname name and its published rank.
    """
    ids = sorted({int(game_id) for game_id in game_ids})
    if not ids:
        return {}
    if con.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' "
        "AND name='scoreboard_snapshots'"
    ).fetchone() is None:
        return {}
    placeholders = ",".join("?" for _ in ids)
    rows = con.execute(
        """SELECT pg.id,ss.payload
           FROM prop_games pg
           JOIN scoreboard_snapshots ss
             ON LOWER(ss.league)=LOWER(pg.league)
            AND ss.game_id=pg.espn_event_id
           WHERE pg.league='ncaaf' AND pg.id IN ({})""".format(placeholders),
        ids,
    ).fetchall()
    display = {}
    for row in rows:
        try:
            payload = json.loads(row["payload"])
        except (TypeError, ValueError):
            continue
        item = {}
        for side in ("home", "away"):
            team = payload.get(side) or {}
            name = str(team.get("name") or "").strip()
            rank = team.get("rank")
            if name:
                item[side] = name
            if isinstance(rank, int) and 1 <= rank <= 25:
                item[side + "_rank"] = rank
        if item:
            display[row["id"]] = item
    return display


def _nba_slate_identity(date, home, away):
    """NBA prop feeds can create separate rows for one date/matchup before linking."""
    return (
        "nba",
        str(date or "").strip(),
        str(home or "").strip().casefold(),
        str(away or "").strip().casefold(),
    )


def _canonical_nba_game_id(rows):
    """Prefer the row with the published ESPN event link, then the oldest id."""
    id_key = "game_id" if "game_id" in rows[0].keys() else "id"
    return min(
        rows,
        key=lambda row: (
            not bool(str(row["espn_event_id"] or "").strip()),
            int(row[id_key]),
        ),
    )[id_key]


def _nba_duplicate_slate_counts(con, game_ids):
    """Count distinct player selections across duplicate game rows without mutating data."""
    placeholders = ",".join("?" for _ in game_ids)
    selections = con.execute(
        "SELECT p.player_id, p.market, p.line, p.side FROM props p "
        "JOIN players pl ON pl.id=p.player_id "
        "WHERE p.game_id IN ({})".format(placeholders),
        tuple(game_ids),
    ).fetchall()
    prop_count = len({
        (row["player_id"], row["market"], row["line"], row["side"])
        for row in selections
    })
    base_market = (
        "CASE WHEN instr(p.market, '___') > 0 "
        "THEN substr(p.market, 1, instr(p.market, '___') - 1) ELSE p.market END"
    )
    market_rows = con.execute(
        "SELECT p.player_id, {} AS market, p.line FROM props p "
        "JOIN players pl ON pl.id=p.player_id "
        "WHERE p.game_id IN ({})".format(base_market, placeholders),
        tuple(game_ids),
    ).fetchall()
    by_market = {}
    seen = set()
    for row in market_rows:
        key = (row["player_id"], row["market"], row["line"])
        if key in seen:
            continue
        seen.add(key)
        by_market[row["market"]] = by_market.get(row["market"], 0) + 1
    return prop_count, by_market

def _prop_fixture_ids(con, game_id):
    """Use the same duplicate-NBA fixture identity as the game slate."""
    selected = con.execute(
        "SELECT league,date,home,away FROM prop_games WHERE id=?", (game_id,)
    ).fetchone()
    if selected and str(selected["league"]).lower() == "nba":
        return [row["id"] for row in con.execute(
            "SELECT id FROM prop_games WHERE LOWER(league)='nba' AND date=? "
            "AND LOWER(TRIM(home))=LOWER(TRIM(?)) AND LOWER(TRIM(away))=LOWER(TRIM(?))",
            (selected["date"], selected["home"], selected["away"]),
        ).fetchall()]
    return [game_id]


@router.get("/api/props")
def list_props(player: Optional[str] = Query(None),
               market: Optional[str] = Query(None),
               league: Optional[str] = Query(None),
               leagues: Optional[str] = Query(None),
               date: Optional[str] = Query(None),
               limit: int = Query(50, ge=1, le=500),
               offset: int = Query(0, ge=0),
               game_id: Optional[int] = None):
    sql = """SELECT p.id, p.market, p.line, p.side, p.source, p.captured_at,
                    p.odds,
                    p.player_id, p.game_id,
                    pl.name AS player_name, pl.team AS player_team, pl.league,
                    pg.home AS game_home, pg.away AS game_away, pg.date AS game_date,
                    r.actual_value, r.hit, r.settled_at
             FROM props p
             JOIN players pl ON pl.id = p.player_id
             JOIN prop_games pg ON pg.id = p.game_id
             LEFT JOIN prop_results r ON r.prop_id = p.id
             WHERE 1=1"""
    import mls_resolution
    sql = sql.replace('pl.team AS player_team', mls_resolution.club_now_sql('pl.id', 'pl.league', 'pl.team', 'NULL', _UPCOMING) + ' AS player_team', 1)
    params = []
    if player:
        sql += " AND pl.name LIKE ?"
        params.append(f"%{player}%")
    if market:
        # Market-first boards group source-specific keys such as
        # `total_bases___player_slug` under their base market.
        sql += " AND (p.market = ? OR instr(p.market, ? || '___') = 1)"
        params.extend((market, market))
    # Filter on the game's competition. Leagues Cup athletes belong to their
    # MLS or Liga MX identity spine, so filtering on pl.league drops the board.
    league_sql, league_params = _league_sql("pg.league", league, leagues)
    sql += league_sql
    params.extend(league_params)
    if date:
        sql += " AND pg.date = ?"
        params.append(date)
    # `captured_at` is shared by every row in one ingest. The id tie-breaker is
    # required for deterministic offset pagination; without it, offers can move
    # between pages and an alternate line can be omitted or duplicated.
    with closing(_db()) as con:
        if game_id is not None:
            fixture_ids = _prop_fixture_ids(con, game_id)
            sql += " AND pg.id IN ({})".format(",".join("?" for _ in fixture_ids))
            params.extend(fixture_ids)
        sql += " ORDER BY p.captured_at DESC, p.id DESC LIMIT ? OFFSET ?"
        params.extend((limit, offset))
        rows = con.execute(sql, params).fetchall()
    return [{"id": r["id"], "market": r["market"], "line": r["line"], "side": r["side"],
             "source": r["source"], "captured_at": r["captured_at"], "odds": r["odds"],
             "player_id": r["player_id"], "game_id": r["game_id"],
             "player_name": r["player_name"], "player_team": r["player_team"],
             "league": r["league"], "game_home": r["game_home"],
             "game_away": r["game_away"], "game_date": r["game_date"],
             "actual_value": r["actual_value"],
             "hit": bool(r["hit"]) if r["hit"] is not None else None,
             "result_status": (
                 "graded" if r["hit"] is not None else
                 "push" if r["actual_value"] is not None else
                 "void" if r["settled_at"] is not None else "pending"
             ),
             "settled_at": r["settled_at"]} for r in rows]


def _parse_teammate_ids(raw, name):
    """'12,34' -> [12, 34]. A malformed list is a 422, never a silent no-filter."""
    if not isinstance(raw, str) or not raw.strip():
        return []
    try:
        return [int(x) for x in raw.split(",")]
    except ValueError:
        raise HTTPException(status_code=422, detail="{} must be comma-separated player ids".format(name))


def _filter_block(without, with_):
    return {"without": without, "with": with_}


def _filter_fields(filtering, without_ids, with_ids, n_games, counts):
    """Response keys that exist only when a without/with filter was passed."""
    if not filtering:
        return {}
    return {"filter": _filter_block(without_ids, with_ids), "n_games": n_games,
            "n_excluded_unknown": counts["unknown"], "n_excluded_not_teammate": counts["not_teammate"]}


def _hit_windows(history):
    """Rates and counts over chronological windows, keeping pushes in place."""
    windows = {"l5": history[:5], "l10": history[:10], "l20": history[:20], "season": history}
    rates, graded, pushes = {}, {}, {}
    for key, games in windows.items():
        decided = [hit for hit in games if hit is not None]
        rates[key] = round(sum(decided) / len(decided), 3) if decided else None
        graded[key] = len(decided)
        pushes[key] = len(games) - len(decided)
    return rates, graded, pushes


@router.get("/api/props/player/{player_id}/teammates-out")
def player_teammates_out(player_id: int, season: Optional[int] = Query(None)):
    """Teammates who missed a game this player played in: the chips behind the "Without" control.

    ``games_out`` is the number of the player's own box-score games (regular season) in which that
    teammate has availability played = 0, so it equals the matched count of a single-teammate
    ``without`` filter. A teammate whose status is unknown in a game contributes nothing to it.
    Offensive skill positions only (QB, RB, FB, WR, TE): those are the teammates whose absence moves
    a player's volume, and a 40-chip list of every inactive defender would bury them.
    """
    with closing(_db()) as con:
        if season is None:
            row = con.execute(
                "SELECT MAX(season) FROM player_game_logs WHERE league='nfl' AND player_id=? "
                "AND source='nflverse_weekly'", (player_id,)).fetchone()
            season = row[0] if row else None
        if season is None:
            return {"player_id": player_id, "season": None, "teammates": []}
        rows = con.execute(
            """SELECT a.player_id, p.name, p.position, COUNT(DISTINCT a.game_id) AS games_out
                 FROM player_game_logs l
                 JOIN player_game_availability a
                   ON a.league='nfl' AND a.game_id=l.game_id AND a.team=l.team
                 JOIN players p ON p.id=a.player_id
                WHERE l.league='nfl' AND l.player_id=? AND l.season=? AND l.source='nflverse_weekly'
                  AND (l.game_type='REG' OR l.game_type IS NULL)
                  AND a.played=0 AND a.player_id<>? AND p.position IN ('QB','RB','FB','WR','TE')
                GROUP BY a.player_id ORDER BY games_out DESC, p.name""",
            (player_id, season, player_id)).fetchall()
    return {"player_id": player_id, "season": season,
            "teammates": [{"player_id": r[0], "name": r[1], "position": r[2], "games_out": r[3]}
                          for r in rows]}


@router.get("/api/props/player/{player_id}/history")
def player_prop_history(player_id: int, market: Optional[str] = Query(None),
                        without: Optional[str] = Query(None),
                        with_: Optional[str] = Query(None, alias="with"),
                        authorization: Optional[str] = Header(default=None)):
    """One row per game and market: the pregame main line and how the player did.

    Rows come from `prop_quotes.player_quotes` (fixed provider order, last capture before
    the start, two-sided line closest to even). `hit` is whether the player went OVER
    that line; a push carries hit None. Until 2026-12-26 this returned every stored row
    (each book, each alternate rung, in-game lines) and its hit rate counted rows.
    """
    import prop_quotes
    without_ids = _parse_teammate_ids(without, "without")
    with_ids = _parse_teammate_ids(with_, "with")
    filtering = bool(without_ids or with_ids)
    with closing(_db()) as con:
        quotes = prop_quotes.player_quotes(con, player_id, market)
        nfl = bool(quotes) and all(quote.get("league") == "nfl" for quote in quotes)
        if filtering:
            import player_splits
            status = player_splits.game_status(con, player_id, without_ids, with_ids)
            nfl_ids = player_splits.prop_game_nfl_ids(con, {q["game_id"] for q in quotes})
            def state_of(pg):
                nfl = nfl_ids.get(pg)
                return "unknown" if nfl is None else status.get(nfl)
            states = {pg: state_of(pg) for pg in {q["game_id"] for q in quotes}}
            quotes = [q for q in quotes if states[q["game_id"]] == "matched"]
            kept_games = {pg for pg, st in states.items() if st == "matched"}
            excluded_unknown = sum(1 for st in states.values() if st == "unknown")
            excluded_not_teammate = sum(1 for st in states.values() if st == "not_teammate")
    quotes = quotes[:200]
    history = [{"id": q["prop_ids"][0], "game_id": q["game_id"], "market": q["market"],
                "line": q["line"], "side": "over", "provider": q["provider"],
                "captured_at": q["last_seen"], "game_date": q["game_date"],
                "actual_value": q["actual_value"],
                "hit": None if q["outcome"] == "push" else q["outcome"] == "over",
                "settled_at": None} for q in quotes]
    settled = [h for h in history if h["hit"] is not None]
    rate_rows = history if nfl else settled
    rates, rates_n, pushes = _hit_windows([row["hit"] for row in rate_rows])
    out = {"player_id": player_id, "history": history, "hit_rate": rates["l20"],
           "total_settled": len(settled), "counts": "games"}
    import entitlements
    with closing(_db()) as gate_con:
        allowed = entitlements.may_read_history(gate_con, authorization, player_id, market or "") if market \
            else (not entitlements.gate_on() or entitlements.account_is_pro(authorization))
    if not allowed:
        return {"player_id": player_id, "locked": True, "reason": "pro", "history": [], "hit_rate": None,
                "total_settled": len(settled), "counts": "games"}
    if filtering:
        out.update(_filter_fields(True, without_ids, with_ids, len(kept_games),
                                  {"unknown": excluded_unknown, "not_teammate": excluded_not_teammate}))
        out.update({"hit_rates": rates, "hit_rate_n": rates_n})
        if nfl:
            out["hit_rate_pushes"] = pushes
    return out


# Which log leagues a chart may read for a prop in this league. Only a
# cross-border competition needs more than its own.
_CHART_LOG_LEAGUES = {
    "lcup": ("lcup", "mls", "ligamx"),
    # A Liga MX athlete's history is his domestic season plus the
    # tournament, and the row reaches here labelled `ligamx` because
    # /api/props returns the player's league rather than the game's.
    "ligamx": ("ligamx", "lcup"),
    "mls": ("mls", "lcup"),
}

_SOCCER_CHART_LEAGUES = frozenset(("mls", "ligamx", "lcup"))
_FOTMOB_STAT_KEYS = {"sot": "shots_on_target"}
_SOCCER_NON_FOTMOB_HISTORY = frozenset(
    ("first_goal_scorer", "passes_attempted", "card_shown")
)

# NHL.com's durable player logs publish every reviewed market except faceoffs
# won. They publish only faceoff percentage. ESPN's already-stored completed
# summaries publish the count as FW, so that one chart reads those database
# snapshots rather than deriving a count from a percentage.
_NHL_SUMMARY_MARKETS = {"faceoffs_won": ("skaters", "FW")}


def _nhl_summary_history(con, player, market):
    mapping = _NHL_SUMMARY_MARKETS.get(market)
    if not mapping:
        return []
    player_columns = {
        str(row[1]) for row in con.execute("PRAGMA table_info(players)")
    }
    if "espn_id" not in player_columns:
        return []
    espn_row = con.execute(
        "SELECT espn_id FROM players WHERE id=?", (player["id"],)
    ).fetchone()
    espn_id = str(espn_row["espn_id"] or "") if espn_row else ""
    if not espn_id:
        return []
    has_summaries = con.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='game_summaries'"
    ).fetchone()
    if not has_summaries:
        return []

    category, stat_key = mapping
    history = []
    summaries = con.execute(
        "SELECT espn_event_id,payload FROM game_summaries "
        "WHERE league='nhl' AND completed=1"
    ).fetchall()
    for stored in summaries:
        payload = json.loads(stored["payload"])
        boxscore = payload.get("boxscore") or {}
        value = _find_player_stat(
            boxscore, player["name"], player["team"] or "",
            category, stat_key, espn_id=espn_id, league="nhl",
        )
        if value is None:
            continue

        team = ""
        for block in boxscore.get("players") or []:
            found = any(
                str((entry.get("athlete") or {}).get("id") or "") == espn_id
                for group in block.get("statistics") or []
                for entry in group.get("athletes") or []
            )
            if found:
                team = str((block.get("team") or {}).get("abbreviation") or "")
                break

        competitions = (payload.get("header") or {}).get("competitions") or []
        competition = competitions[0] if competitions else {}
        game_date = str(competition.get("date") or "")[:10]
        competitors = competition.get("competitors") or []
        mine = next(
            (row for row in competitors
             if str((row.get("team") or {}).get("abbreviation") or "").upper()
             == team.upper()),
            None,
        )
        opponent_row = next((row for row in competitors if row is not mine), None)
        opponent = str(((opponent_row or {}).get("team") or {}).get("abbreviation") or "")
        if not game_date or not team or mine is None or not opponent:
            raise HTTPException(
                status_code=500,
                detail=("stored NHL summary {} has a stat for player {} but no "
                        "complete game context").format(stored["espn_event_id"], player["id"]),
            )
        history.append({
            "game_date": game_date,
            "opponent": opponent,
            "home_away": mine.get("homeAway"),
            "val": value,
        })
    history.sort(key=lambda row: row["game_date"], reverse=True)
    return history[:100]


def _history_value(raw, league, market):
    """Convert a published game-log cell to the market's numeric unit."""
    if raw is None:
        return None
    if league == "nhl" and market == "time_on_ice":
        try:
            minutes, seconds = str(raw).split(":", 1)
            minute_value, second_value = int(minutes), int(seconds)
        except (TypeError, ValueError):
            return None
        if minute_value < 0 or second_value < 0 or second_value >= 60:
            return None
        return round(minute_value + second_value / 60.0, 3)
    try:
        return float(raw)
    except (TypeError, ValueError):
        return None


def prop_history(player_id: int = Query(...),
                 market: str = Query(...),
                 line: float = Query(...),
                 side: str = Query("over"),
                 league: str = Query(...),
                 season: Optional[int] = None,
                 without: Optional[str] = Query(None),
                 with_: Optional[str] = Query(None, alias="with")):
    """Per-game stat history for a prop's player+market, with the line.

    ``without`` / ``with`` (comma-separated teammate player ids, NFL only) keep only the games where
    every ``without`` teammate had played = 0 and every ``with`` teammate played = 1, read through
    player_splits (one definition of "did X play"). Games with unknown availability are excluded and
    counted, never folded into either side.
    """
    without_ids = _parse_teammate_ids(without, "without")
    with_ids = _parse_teammate_ids(with_, "with")
    filtering = bool(without_ids or with_ids)
    if filtering and league != "nfl":
        return {"error": "without/with filters are NFL only", "games": []}
    if (
        league in _SOCCER_CHART_LEAGUES
        and _base_market(market) in _SOCCER_NON_FOTMOB_HISTORY
    ):
        return {
            "error": "market not published in approved FotMob history: {}".format(market),
            "games": [],
        }
    canonical_market = _base_market(market)
    is_nba = league == "nba"
    target_season = season
    if is_nba and target_season is None:
        today = dt.date.today()
        # NBA seasons use their ending year throughout the data pipeline:
        # October 2026 through June 2027 is season 2027.
        target_season = today.year + 1 if today.month >= 7 else today.year
    stat_key = _MARKET_STAT_KEY.get(league, {}).get(canonical_market)
    summary_market = league == "nhl" and canonical_market in _NHL_SUMMARY_MARKETS
    if not stat_key and not summary_market:
        return {"error": f"market not chartable from logs: {market}", "games": []}
    is_nfl = league == "nfl"
    if is_nfl and target_season is None:
        # An NFL season is named for the year it starts in, and the last one stands as "the
        # season" until the next begins in September.
        today = dt.date.today()
        target_season = today.year if today.month >= 9 else today.year - 1
    # A result exactly on the line is a push: neither a hit nor a miss, and out of the rate,
    # which is how settlement grades it.
    pushes = is_nba or is_nfl

    # A cross-border tournament's athletes keep their domestic logs, and the chart
    # is about the PLAYER, not the competition the prop happens to sit in. Reading
    # `league='lcup'` alone gave a Liga MX player his three group games and an MLS
    # player three games instead of a season. The union is the same one the
    # resolver and the settler use.
    log_leagues = _CHART_LOG_LEAGUES.get(league, (league,))
    league_placeholders = ",".join("?" for _ in log_leagues)

    # A match the player never entered is not a 0. Both are stored -- the row is
    # a real record of not playing -- but charting it as zero shots would count
    # an absence as a measured performance and drag every hit-rate window down.
    # 2026-08-25: a bench player charted five games, four of them DNPs, as
    # 0/0/0/0/0 shots.
    #
    # ONE ROW PER APPEARANCE, from `player_game_logs_all`. Providers keep
    # separate tables and the view joins shared appearances on (player_id,
    # game_date), keeping each stat line in its provider column. NBA Stats rows
    # are limited to the active published release; their explicit appearance
    # status travels with the row for DNP and incomplete-data handling.
    #
    # This replaces a ROW_NUMBER() PARTITION BY game_date that existed to hide
    # a duplication. Both providers had been kept as separate ROWS in one
    # table, so 2,619 appearances existed twice and every reader had to know to
    # dedupe or double-count. Federico Vinas charted 12 games,
    # [7,7,4,4,3,3,1,1,1,1,1,1], for six he played.
    #
    # Soccer prop history is deliberately FotMob-only. ESPN may still supply a
    # canonical player id elsewhere in the application, but the user-visible
    # history value must come from the requested non-ESPN publisher. Other
    # leagues retain the established ESPN/FotMob coalescing contract.
    def _val(key):
        if league in _SOCCER_CHART_LEAGUES:
            fotmob_key = _FOTMOB_STAT_KEYS.get(key, key)
            return f"json_extract(fotmob_stats, '$.{fotmob_key}')"
        return (f"COALESCE(json_extract(espn_stats, '$.{key}'),"
                f" json_extract(fotmob_stats, '$.{key}'))")

    def _present(key):
        if league in _SOCCER_CHART_LEAGUES:
            fotmob_key = _FOTMOB_STAT_KEYS.get(key, key)
            return f"json_extract(fotmob_stats, '$.{fotmob_key}') IS NOT NULL"
        return (f"(json_extract(espn_stats, '$.{key}') IS NOT NULL"
                f" OR json_extract(fotmob_stats, '$.{key}') IS NOT NULL)")

    def _nba_provider_val(key):
        return (f"COALESCE(json_extract(sportsdataverse_stats, '$.{key}'),"
                f"json_extract(espn_stats, '$.{key}'),"
                f"json_extract(fotmob_stats, '$.{key}'))")

    # A match the player never entered is not a 0. The summary ingest writes
    # `appearances`, the lazy core read-through writes `minutes`; either at 0
    # means absent, and a row carrying neither is left alone rather than
    # assumed. Checked across BOTH providers so one silent blob cannot readmit
    # a DNP the other correctly marked.
    _PLAYED = (f" AND COALESCE({_val('minutes')}, 1) != 0"
               f" AND COALESCE({_val('appearances')}, 1) != 0")

    # stat_key is either a string (single JSON field) or a list (compound: sum fields)
    if isinstance(stat_key, list):
        keys = stat_key
        # NBA PRA is valid only if every published component exists. Other
        # compound markets retain their established COALESCE behavior.
        if is_nba:
            val_expr = "(" + " + ".join(_val(k) for k in keys) + ")"
        else:
            val_expr = "(" + " + ".join(f"COALESCE({_val(k)}, 0)" for k in keys) + ")"
        # NBA PRA is complete only when all three published components exist;
        # other compound markets keep their established found-any semantics.
        joiner = " AND " if is_nba else " OR "
        where_clause = "(" + joiner.join(_present(k) for k in keys) + ")"
    else:
        keys = None
        val_expr = _val(stat_key)
        where_clause = _present(stat_key)

    with closing(_db()) as con:
        con.row_factory = sqlite3.Row
        # Get player info
        player = con.execute(
            "SELECT id, name, team FROM players WHERE id=?", (player_id,)
        ).fetchone()
        if not player:
            return {"error": "player not found", "games": []}

        has_ufcstats = con.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' "
            "AND name='player_game_logs_ufcstats'"
        ).fetchone() is not None
        has_usopen = con.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' "
            "AND name='player_game_logs_usopen'"
        ).fetchone() is not None
        if summary_market:
            rows = _nhl_summary_history(con, player, canonical_market)
        elif league in ("atp", "wta") and has_usopen:
            tennis_value = f"json_extract(stats, '$.{stat_key}')"
            rows = con.execute(
                f"""SELECT game_date, opponent, NULL AS home_away,
                            {tennis_value} AS val
                       FROM player_game_logs_usopen
                      WHERE player_id=? AND league=?
                        AND {tennis_value} IS NOT NULL
                      ORDER BY game_date DESC LIMIT 100""",
                (player_id, league),
            ).fetchall()
        elif league == "ufc" and has_ufcstats:
            # UFCStats is provider-separated because its native fighter/fight
            # ids do not share ESPN's vocabulary. The profile publishes the
            # completed last-five directly; read that table rather than
            # creating duplicate provider rows in player_game_logs_all.
            ufc_value = f"json_extract(stats, '$.{stat_key}')"
            rows = con.execute(
                f"""SELECT game_date, opponent, NULL AS home_away,
                            {ufc_value} AS val
                       FROM player_game_logs_ufcstats
                      WHERE player_id=? AND league='ufc'
                        AND {ufc_value} IS NOT NULL
                      ORDER BY game_date DESC LIMIT 100""",
                (player_id,),
            ).fetchall()
        else:
            # Get game logs with this stat, most recent first. One row per
            # appearance comes from the view, so there is nothing to dedupe here.
            if is_nba:
                if isinstance(stat_key, list):
                    val_expr = "(" + " + ".join(
                        _nba_provider_val(key) for key in stat_key
                    ) + ")"
                else:
                    val_expr = _nba_provider_val(stat_key)
                minute_expr = ("COALESCE(json_extract(sportsdataverse_stats,'$.MIN'),"
                               "json_extract(espn_stats,'$.MIN'),"
                               "json_extract(fotmob_stats,'$.MIN'),"
                               "json_extract(espn_stats,'$.minutes'),"
                               "json_extract(fotmob_stats,'$.minutes'))")
                season_expr = ("CASE WHEN CAST(strftime('%m', game_date) AS INTEGER) < 7 "
                               "THEN CAST(strftime('%Y', game_date) AS INTEGER) "
                               "ELSE CAST(strftime('%Y', game_date) AS INTEGER)+1 END")
                rows = con.execute(
                    f"""SELECT game_id, game_date, opponent, home_away,
                                {val_expr} AS val, {minute_expr} AS minutes,
                                {season_expr} AS season, game_type,
                                appearance_status
                           FROM player_game_logs_all
                          WHERE player_id=? AND league='nba'
                            AND game_type='REG'
                          ORDER BY game_date DESC, season DESC,
                                   CAST(game_no AS INTEGER) DESC LIMIT 100""",
                    (player_id,),
                ).fetchall()
            elif league == "nfl":
                # Some published NFL log releases carry season/week and a stable
                # game_id but no game_date. Resolve the date from nflverse's
                # published schedule, then sort by season/week so undated rows
                # cannot fall behind older dated seasons.
                published = con.execute(
                    """SELECT p.game_id,
                              COALESCE(NULLIF(p.game_date, ''), s.gameday) AS game_date,
                              p.opponent, p.home_away, p.stats, p.season,
                              CAST(p.game_no AS INTEGER) AS week
                         FROM player_game_logs p
                         LEFT JOIN nfl_schedule s
                           ON s.game_id=p.game_id AND s.season=p.season
                        WHERE p.player_id=? AND p.league='nfl'""",
                    (player_id,),
                )
                rows = []
                for row in published:
                    stats = json.loads(row["stats"])
                    if stats.get("minutes") in (0, "0") or stats.get("appearances") in (0, "0"):
                        continue
                    value = actual_from_log(stats, canonical_market)
                    if value is not None:
                        rows.append({**dict(row), "val": value})
                rows.extend(snap_zero_games(con, player_id, canonical_market))
                if rows:
                    inactive = inactive_games(con, player_id)
                    rows = [row for row in rows if row["game_id"] not in inactive]
                rows.sort(key=lambda r: (r["season"], r["week"] or 0, r["game_date"] or ""),
                          reverse=True)
                rows = rows if filtering else rows[:100]
            else:
                rows = con.execute(
                    f"""SELECT game_id, game_date, opponent, home_away, {val_expr} AS val
                          FROM player_game_logs_all
                         WHERE player_id=? AND league IN ({league_placeholders})
                           AND {where_clause}{_PLAYED}
                         ORDER BY game_date DESC, season DESC, CAST(game_no AS INTEGER) DESC{'' if filtering else ' LIMIT 100'}""",
                    (player_id, *log_leagues)
                ).fetchall()
        if filtering:
            import player_splits
            status = player_splits.game_status(con, player_id, without_ids, with_ids)
            filter_counts = {"unknown": 0, "not_teammate": 0}
            kept_rows = []
            for r in rows:
                state = status.get(r["game_id"], "unknown")
                if state == "matched":
                    kept_rows.append(r)
                elif state in filter_counts:
                    filter_counts[state] += 1
            rows = kept_rows[:100]

    if not rows:
        return {
            "player_id": player_id,
            "player": player["name"],
            "team": player["team"] or "",
            "league": league,
            "market": market,
            "line": line,
            "side": side,
            "projection": None,
            "hit_rate": ({"l5": None, "l10": None, "l20": None, "season": None}
                         if pushes else {"l5": 0, "l10": 0, "l20": 0, "season": 0}),
            "hit_rate_n": {"l5": 0, "l10": 0, "l20": 0, "season": 0},
            **({"hit_rate_pushes": dict.fromkeys(("l5", "l10", "l20", "season"), 0)} if is_nfl else {}),
            "games": [],
            **({"season": target_season} if pushes else {}),
            **_filter_fields(filtering, without_ids, with_ids, 0, filter_counts if filtering else None),
        }

    games = []
    for r in rows:
        val = _history_value(r["val"], league, canonical_market)
        source_status = (r["appearance_status"]
                         if is_nba and "appearance_status" in r.keys() else None)
        if is_nba and source_status == "unknown":
            val = None
        if val is None and not is_nba:
            logger.warning(
                "prop history skipped nonnumeric value player_id=%s league=%s market=%s date=%s",
                player_id, league, canonical_market, r["game_date"],
            )
            continue
        if val is None:
            hit = None
        elif is_nba and source_status in ("dnp", "unknown"):
            hit = None
        elif pushes:
            if side == "over":
                hit = True if val > line else False if val < line else None
            else:
                hit = True if val < line else False if val > line else None
        else:
            hit = val >= line if side == "over" else val <= line
        game = {
            "date": r["game_date"] or "",
            "value": val,
            "opponent": r["opponent"] or "",
            "home": (r["home_away"] == "home") if r["home_away"] else None,
            "hit": hit,
            **({"game_id": r["game_id"]} if filtering else {}),
            **({"season": r["season"]} if is_nfl else {}),
        }
        if is_nba:
            minutes = r["minutes"]
            dnp = source_status == "dnp" or (
                source_status is None and minutes is not None and float(minutes) == 0
            )
            source_played = source_status == "played"
            game.update({
                "status": "dnp" if dnp else ("played" if val is not None else "missing"),
                "appearance_status": ("dnp" if dnp else
                                      "played" if source_played
                                      else "played" if minutes is not None and float(minutes) > 0
                                      else "played" if val is not None else "unknown"),
                "season": r["season"],
                "game_type": r["game_type"],
            })
        games.append(game)

    # Projection: recency-weighted EV from the shared projections module (games is recent-first).
    # A conditional sample is not the player's projection: with a filter, none is published.
    played_games = [g for g in games if g["value"] is not None
                    and (not is_nba or g["status"] == "played")]
    proj = None if filtering else proj_mod.project_stat([g["value"] for g in played_games])
    projection = proj["projection"] if proj else None
    nba_recent = [g for g in games if g["status"] == "played"] if is_nba else games
    season_games = ([g for g in games if g["status"] == "played"
                   and g["season"] == target_season] if is_nba else
                  [g for g in games if g["season"] == target_season] if is_nfl else games)
    rate_games = nba_recent if is_nba else games
    # A DNP is out of every rate above; it is also out of the chart. Listing them drew a
    # bench player as 69 DNP cells around 12 games, which reads as broken data. Prod's
    # history query never returned them, and that is the behavior Micah chose (2026-10-21).
    if is_nba:
        games = [g for g in games if g["status"] != "dnp"]

    windows = {"l5": rate_games[:5], "l10": rate_games[:10],
               "l20": rate_games[:20], "season": season_games}
    graded = {name: [g for g in window if g["hit"] is not None]
              for name, window in windows.items()} if pushes else windows
    sizes = {name: len(window) for name, window in (graded if is_nfl else windows).items()}
    rates = {
        name: round(sum(g["hit"] is True for g in window) / len(window), 3)
        if window else (None if pushes else 0)
        for name, window in graded.items()
    }

    return {
        "player_id": player_id,
        "player": player["name"],
        "team": player["team"] or "",
        "league": league,
        "market": market,
        "line": line,
        "side": side,
        "projection": projection,
        **({"season": target_season} if pushes else {}),
        "hit_rate_n": sizes,
        "hit_rate": rates,
        **({"hit_rate_pushes": {name: len(window) - sizes[name] for name, window in windows.items()}}
           if is_nfl else {}),
        "games": games,
        **_filter_fields(filtering, without_ids, with_ids, len(games), filter_counts if filtering else None),
    }


def locked_history(full: dict) -> dict:
    """What a guest gets for a line that is not one of today's free cards while the Pro gate is
    on: who and what the research covers, how many games and how recent, and no game values or
    hit rates. `locked` is distinct from `error`, so a page can tell a subscription restriction
    apart from missing coverage (docs/STRATEGY-monetization.md)."""
    games = [g for g in (full.get("games") or []) if g.get("value") is not None]
    dates = sorted(str(g.get("date"))[:10] for g in games if g.get("date"))
    keep = ("player_id", "player", "team", "league", "market", "line", "side", "season")
    return {**{k: full[k] for k in keep if k in full},
            "locked": True, "reason": "pro",
            "games_available": len(games),
            "first_game": dates[0] if dates else None,
            "latest_game": dates[-1] if dates else None,
            "projection": None,
            "hit_rate": {"l5": None, "l10": None, "l20": None, "season": None},
            "games": []}


@router.get("/api/props/history")
def prop_history_route(player_id: int = Query(...),
                       market: str = Query(...),
                       line: float = Query(...),
                       side: str = Query("over"),
                       league: str = Query(...),
                       season: Optional[int] = None,
                       without: Optional[str] = Query(None),
                       with_: Optional[str] = Query(None, alias="with"),
                       authorization: Optional[str] = Header(default=None)):
    """The prop chart's history over HTTP. Internal callers (story leads, the homepage, the
    coverage audit) call prop_history() directly and are never gated; this route checks
    entitlements.may_read_history first (Pro accounts, today's free cards, or the gate off)."""
    import entitlements
    full = prop_history(player_id=player_id, market=market, line=line, side=side, league=league,
                        season=season, without=without, with_=with_)
    if full.get("error"):
        return full
    with closing(_db()) as con:
        allowed = entitlements.may_read_history(con, authorization, player_id, market, league)
    return full if allowed else locked_history(full)


@router.get("/api/props/stats")
def prop_stats(market: Optional[str] = Query(None),
               league: Optional[str] = Query(None),
               window: int = Query(30, ge=1, le=365, description="Days of history")):
    sql = """SELECT p.market, p.side,
                    COUNT(*) AS total,
                    SUM(CASE WHEN r.hit = 1 THEN 1 ELSE 0 END) AS hits,
                    AVG(p.line) AS avg_line,
                    AVG(r.actual_value) AS avg_actual
             FROM props p
             JOIN prop_results r ON r.prop_id = p.id
             JOIN players pl ON pl.id = p.player_id
             JOIN prop_games pg ON pg.id = p.game_id
             WHERE r.hit IS NOT NULL
               AND p.captured_at >= date('now', ? || ' days')"""
    params = [f"-{window}"]
    if market:
        sql += " AND p.market = ?"
        params.append(market)
    if league:
        # Same rule as /api/props: hit rates for `lcup` are a property of the
        # competition, not of whichever spine each athlete happens to sit in.
        sql += " AND pg.league = ?"
        params.append(league)
    sql += " GROUP BY p.market, p.side ORDER BY total DESC"
    with closing(_db()) as con:
        rows = con.execute(sql, params).fetchall()
    return [{"market": r["market"], "side": r["side"], "total": r["total"],
             "hits": r["hits"], "hit_rate": round(r["hits"] / r["total"], 3) if r["total"] else 0,
             "avg_line": round(r["avg_line"], 1) if r["avg_line"] else None,
             "avg_actual": round(r["avg_actual"], 1) if r["avg_actual"] else None}
            for r in rows]


@router.get("/api/props/slate")
def props_slate(league: Optional[str] = Query(None),
                leagues: Optional[str] = Query(None),
                date: Optional[str] = Query(None),
                game_id: Optional[int] = Query(None),
                summary: bool = Query(False)):
    """Props grouped by game → team → player, for the Slate tab.

    `summary=1` returns games ONLY (matchup / time / league / prop_count, no nested props) so the slate
    list paints instantly instead of shipping every game's full prop book (the fully-nested slate is
    ~1.4MB / 15k props). The client fetches a single game's props on open via `game_id=`."""
    if summary:
        filters = ""
        filter_params = []
        league_sql, league_params = _league_sql("pg.league", league, leagues)
        filters += league_sql
        filter_params.extend(league_params)
        if date:
            filters += " AND pg.date = ?"
            filter_params.append(date)
        else:
            filters += " AND " + _UPCOMING

        # COUNT(p.id) counted the same question twice once a second book
        # priced a line another already had, so the card header said 495
        # while the card itself listed 454. One number, computed two ways,
        # in one endpoint -- count the distinct questions, as the expanded
        # path does when it dedupes on (market, line, side) per player.
        gsql = ("SELECT pg.id AS game_id, pg.espn_event_id, pg.home, pg.away, "
                "pg.date AS game_date, pg.start_time, {ACTUAL} AS actual_start, "
                "pg.league, COUNT(DISTINCT p.player_id || '|' || p.market || '|' || "
                "p.line || '|' || p.side) AS prop_count "
                "FROM prop_games pg JOIN props p ON p.game_id = pg.id WHERE 1=1" + filters)
        # Order by when the game starts, NOT by `pg.date`. That column carries two
        # conventions (some rows file a 21:30 ET kickoff under the next UTC day), so
        # sorting by it puts a 9:30pm game ahead of a 7:00pm one whenever the two rows
        # disagree. The kickoff instant is the same number for both conventions.
        gsql += (" GROUP BY pg.id HAVING prop_count > 0 ORDER BY " + _KICKOFF
                 + ", pg.home, pg.away")

        base_market = (
            "CASE WHEN instr(p.market, '___') > 0 "
            "THEN substr(p.market, 1, instr(p.market, '___') - 1) ELSE p.market END"
        )
        market_sql = f"""SELECT game_id, market, COUNT(*) AS row_count
                         FROM (
                           SELECT pg.id AS game_id, {base_market} AS market
                           FROM prop_games pg
                           JOIN props p ON p.game_id = pg.id
                           JOIN players pl ON pl.id = p.player_id
                           WHERE 1=1 {filters}
                           GROUP BY pg.id, p.player_id, {base_market}, p.line,
                                    pg.date, pg.home, pg.away
                         ) grouped_markets
                         GROUP BY game_id, market
                         ORDER BY game_id, market"""
        with closing(_db()) as con:
            # The real start of a fight or match, once seen (actual_starts); None before.
            gsql = gsql.replace("{ACTUAL}", "pg.actual_start"
                                if actual_starts.has_column(con) else "NULL")
            grows = con.execute(gsql, filter_params).fetchall()
            market_rows = con.execute(market_sql, filter_params).fetchall()
            ncaaf_display = _ncaaf_slate_display(
                con, [row["game_id"] for row in grows]
            )
        markets_by_game = {}
        for row in market_rows:
            markets_by_game.setdefault(row["game_id"], []).append({
                "market": row["market"],
                "count": row["row_count"],
            })
        grouped = {}
        for row in grows:
            identity = (_nba_slate_identity(row["game_date"], row["home"], row["away"])
                        if str(row["league"]).lower() == "nba"
                        else ("id", row["game_id"]))
            grouped.setdefault(identity, []).append(row)

        result = []
        with closing(_db()) as con:
            for rows_for_game in grouped.values():
                display_row = min(
                    rows_for_game,
                    key=lambda row: (
                        not bool(str(row["espn_event_id"] or "").strip()),
                        int(row["game_id"]),
                    ),
                )
                game_ids = [row["game_id"] for row in rows_for_game]
                if str(display_row["league"]).lower() == "nba" and len(game_ids) > 1:
                    prop_count, market_counts = _nba_duplicate_slate_counts(con, game_ids)
                    game_markets = [
                        {"market": market, "count": count}
                        for market, count in sorted(market_counts.items())
                    ]
                else:
                    prop_count = display_row["prop_count"]
                    game_markets = markets_by_game.get(display_row["game_id"], [])
                display = ncaaf_display.get(display_row["game_id"], {})
                result.append({
                    "game_id": display_row["game_id"],
                    "game_ids": game_ids,
                    "home": display.get("home", display_row["home"]),
                    "away": display.get("away", display_row["away"]),
                    "home_rank": display.get("home_rank"),
                    "away_rank": display.get("away_rank"),
                    "date": display_row["game_date"],
                    "start_time": display_row["start_time"],
                    "actual_start": display_row["actual_start"],
                    "league": display_row["league"],
                    "prop_count": prop_count,
                    "markets": game_markets,
                    "players": [],
                })
        return result

    sql = """SELECT p.id, p.market, p.line, p.side, p.source, p.odds,
                    pl.id AS player_id, pl.name AS player_name, pl.team AS player_team, pl.league,
                    pg.id AS game_id, pg.espn_event_id, pg.home, pg.away,
                    pg.date AS game_date, pg.start_time,
                    pg.league AS game_league
             FROM props p
             JOIN players pl ON pl.id = p.player_id
             JOIN prop_games pg ON pg.id = p.game_id
             WHERE 1=1"""
    import mls_resolution
    sql = sql.replace('pl.team AS player_team', mls_resolution.club_now_sql('pl.id', 'pl.league', 'pl.team', 'NULL', _UPCOMING) + ' AS player_team', 1)
    params = []
    league_sql, league_params = _league_sql("pg.league", league, leagues)
    sql += league_sql
    params.extend(league_params)
    if game_id is not None:
        with closing(_db()) as con:
            fixture_ids = _prop_fixture_ids(con, game_id)
        sql += " AND pg.id IN ({})".format(",".join("?" for _ in fixture_ids))
        params.extend(fixture_ids)
    if date:
        sql += " AND pg.date = ?"
        params.append(date)
    elif game_id is None:
        sql += " AND " + _UPCOMING
    sql += " ORDER BY " + _KICKOFF + ", pg.home, pg.away, pl.name, p.market, p.side"
    with closing(_db()) as con:
        rows = con.execute(sql, params).fetchall()
        ncaaf_display = _ncaaf_slate_display(
            con, [row["game_id"] for row in rows]
        )

    # Group: game → team → player → props
    games = {}
    game_rows = {}
    for r in rows:
        identity = (_nba_slate_identity(r["game_date"], r["home"], r["away"])
                    if str(r["game_league"]).lower() == "nba"
                    else ("id", r["game_id"]))
        game_rows.setdefault(identity, []).append(r)
        gkey = identity
        if gkey not in games:
            published = ncaaf_display.get(r["game_id"], {})
            games[gkey] = {
                "game_id": r["game_id"],
                "home": published.get("home", r["home"]),
                "away": published.get("away", r["away"]),
                "home_rank": published.get("home_rank"),
                "away_rank": published.get("away_rank"),
                "date": r["game_date"],
                "start_time": r["start_time"],
                # The GAME's league, not the player's. `pl.league` here made the
                # expanded slate label Leagues Cup fixture 1494 `mls`, and the
                # value flipped to `ligamx` with whichever athlete sorted first,
                # while `summary=1` (which reads pg.league) said `lcup`. Same
                # endpoint, two answers for one game. Fourth site of the shape
                # fixed in b8c3bd7/b8a3f60; those were WHERE clauses, this one is
                # the response body, so no filter test could reach it.
                "league": r["game_league"],
                "players": {}
            }
        elif (str(r["game_league"]).lower() == "nba"
              and _canonical_nba_game_id(game_rows[identity]) == r["game_id"]):
            games[gkey]["game_id"] = r["game_id"]
        pkey = r["player_id"]
        if pkey not in games[gkey]["players"]:
            games[gkey]["players"][pkey] = {
                "id": r["player_id"],
                "name": r["player_name"],
                "team": r["player_team"],
                "props": [],
                "_seen": {},
            }
        # One question, one row. Two sources can price the same player at the
        # same line -- Bovada's anytime goal scorer and PrizePicks' `goals 0.5`
        # are the same bet -- and appending both put 146 duplicate `goals 0.5
        # OVER` rows on the Leagues Cup cards the day PrizePicks was added.
        #
        # The priced row wins. That is not a preference between books: a line
        # carrying odds answers strictly more than the same line without them
        # (here all 163 Bovada goal rows have odds and all 217 PrizePicks ones
        # do not). Ranking books by name would be a trust list keyed on a name.
        entry = {
            "market": r["market"],
            "line": r["line"],
            "side": r["side"],
            "source": r["source"],
            "odds": r["odds"],
        }
        seen = games[gkey]["players"][pkey]["_seen"]
        key = (r["market"], r["line"], r["side"])
        held = seen.get(key)
        if held is None:
            seen[key] = entry
            games[gkey]["players"][pkey]["props"].append(entry)
        elif held["odds"] is None and r["odds"] is not None:
            held.update(entry)

    # Convert to list sorted by date
    result = sorted(games.values(), key=lambda g: g["date"])
    for g in result:
        g["players"] = sorted(g["players"].values(), key=lambda p: p["name"])
        for player in g["players"]:
            player.pop("_seen", None)
        g["prop_count"] = sum(len(p["props"]) for p in g["players"])

    return result


@router.get("/api/props/player/{player_id}/performance")
def player_performance(player_id: int, market: Optional[str] = Query(None),
                       authorization: Optional[str] = Header(default=None)):
    """Hit rates for a player per market and side, counted in GAMES.

    L5 / L10 / L20 are the last 5, 10 and 20 games. Each game counts once, against the
    one pregame main line `prop_quotes` picks for it: a fixed provider order, that
    provider's last capture before the start, the two-sided line closest to even odds.
    A push counts for neither side. A game with no usable pregame line is left out.

    Until 2026-12-26 this counted ROWS: the newest 200 settled rows, every book, every
    alternate-ladder rung and every line Bovada posted after tip, both sides. One game
    produced 27 "settled" points rows for Jayson Tatum, so his L5, L10 and Season all
    described a single night (points over 0%, while he cleared DraftKings' pregame line
    in 4 of his last 5 games). The query had not changed since 2026-06-15; what changed
    was the data under it: one source per RotoWire book from 2026-08-19, Bovada's
    alternate groups from 2026-09-05, and in-game Bovada lines from about 2026-09-11.

    Weights: last 5 games = 0.5, next 5 = 0.25, next 10 = 0.15, rest = 0.1.
    """
    import prop_quotes
    with closing(_db()) as con:
        quotes = prop_quotes.player_quotes(con, player_id, market)

    # Newest game first, one entry per game and side. `line` and `actual` come from the
    # same quote, so the two sides of a game can never disagree about the number.
    from collections import defaultdict
    groups = defaultdict(list)
    providers = defaultdict(set)
    for q in quotes:
        if q["outcome"] == "push":
            continue
        for side in ("over", "under"):
            groups[f"{q['market']}|{side}"].append(
                {"hit": q["outcome"] == side, "actual": q["actual_value"], "line": q["line"]})
            providers[f"{q['market']}|{side}"].add(q["provider"])

    result = []
    for key, entries in groups.items():
        market_name, side = key.split("|", 1)
        total = len(entries)
        if total == 0:
            continue

        # EMA buckets
        def ema(entries, start, end, weight):
            bucket = entries[start:end]
            if not bucket:
                return None
            return round(sum(1 for e in bucket if e["hit"]) / len(bucket), 3)

        l5 = ema(entries, 0, 5, 0.5)
        l10 = ema(entries, 0, 10, 0.25) if total >= 5 else None
        l20 = ema(entries, 0, 20, 0.15) if total >= 10 else None
        season = ema(entries, 0, total, 0.1)

        # Weighted composite
        parts = []
        if l5 is not None:
            parts.append((l5, 0.5))
        if l10 is not None and total >= 10:
            parts.append((l10, 0.25))
        if l20 is not None and total >= 20:
            parts.append((l20, 0.15))
        parts.append((season, 0.1))
        total_weight = sum(w for _, w in parts)
        weighted = round(sum(r * w for r, w in parts) / total_weight, 3) if total_weight > 0 else season

        # Trend: compare L5 to L20
        trend = "→"
        if l5 is not None and l20 is not None:
            diff = l5 - l20
            if diff > 0.1:
                trend = "↑"
            elif diff < -0.1:
                trend = "↓"

        result.append({
            "market": market_name,
            "side": side,
            "total_settled": total,
            "hit_rate_l5": l5,
            "hit_rate_l10": l10,
            "hit_rate_l20": l20,
            "hit_rate_season": season,
            "hit_rate_weighted": weighted,
            "trend": trend,
            "games": total,
            "providers": sorted(providers[key]),
        })

    result.sort(key=lambda x: x["total_settled"], reverse=True)
    import entitlements
    if entitlements.gate_on() and not entitlements.account_is_pro(authorization):
        # Hit rates are historical prop performance: Pro, except today's free cards. The market
        # and how many settled props stand behind it stay visible.
        with closing(_db()) as gate_con:
            for r in result:
                if not entitlements.is_free(gate_con, player_id, r["market"]):
                    r.update({"locked": True, "hit_rate_l5": None, "hit_rate_l10": None,
                              "hit_rate_l20": None, "hit_rate_season": None,
                              "hit_rate_weighted": None, "trend": None})
    return {"player_id": player_id, "performance": result, "counts": "games"}


def _link_or_fold(con, game_id, league, espn_id):
    """Attach `espn_id` to `game_id`, folding into the row that already holds it.

    `ux_prop_games_event` makes (league, espn_event_id) unique, so this UPDATE raises
    IntegrityError exactly when another row IS this event -- the day-early twin the
    ingest created a moment ago because prop_games.date is a UTC first pitch while the
    board is keyed on the local one.

    That is not an error to swallow. The caller used to wrap the UPDATE in
    `except Exception: pass`, which under the new index leaves the twin sitting there
    permanently UNLINKED: no event id, so settlement never resolves a gamePk for it and
    every prop on it is stranded. Silent, and indistinguishable from a game ESPN has not
    published yet.

    So fold instead, the same way link_prop_games does on its nightly pass -- repoint the
    props onto the row that already carries the id and drop the twin. Returns the id of
    the row that survived.
    """
    try:
        con.execute("UPDATE prop_games SET espn_event_id=? WHERE id=?", (espn_id, game_id))
        return game_id
    except sqlite3.IntegrityError:
        holder = con.execute(
            "SELECT id FROM prop_games WHERE league=? AND espn_event_id=? AND id!=?",
            (league, espn_id, game_id)).fetchone()
        if not holder:
            raise
        keep = holder["id"] if hasattr(holder, "keys") else holder[0]
        return fold_prop_game(con, game_id, keep)


def _roster_league_for_ingest(con, league: str, team: str) -> str:
    """The spine allowed to own this player, which is not always the competition.

    A cross-league tournament is filed under its own competition key, so a Leagues
    Cup game is `lcup` while the athletes playing it are `mls` and `ligamx`. The
    resolver matches on `players.league`, and `players WHERE league='lcup'` has
    always held ZERO rows -- so every prop posted under `lcup` resolved against an
    empty spine and was rejected. Measured 2026-08-25: 370 of 370 Bovada Leagues
    Cup props, "REJECTED all 370 -- nothing in `players` matched".

    This is the same defect `0746e83` fixed inside `ingest_rotowire_props.py`, at a
    second site. That fix does not reach here: this is the HTTP ingest endpoint, a
    different path with its own resolver, which the Bovada scraper posts to.

    Routed by the club's own membership rather than a hand-written club list, and
    AMBIGUOUS FAILS CLOSED: `ATL` is Atlanta United in MLS and Atlante in Liga MX,
    so a code naming two spines resolves to neither and the athlete goes to the
    review queue. Widening `mls` to swallow the tournament is the shadow-player
    defect this whole route exists to avoid.
    """
    if league != "lcup" or not team:
        return league
    rows = con.execute(
        "SELECT DISTINCT league FROM players WHERE team=? AND league IN ('mls','ligamx')",
        (team.strip().upper(),)).fetchall()
    if len(rows) == 1:
        return rows[0][0]
    return league


def _try_link_prop_game(con, row, league, date, game_id):
    """Link a new prop_games row to its ESPN event, and SAY what happened.

    This was `except Exception: pass`, commented "crosswalk is best-effort; don't block
    ingest". The best-effort part is right: this runs inside a request handler, and a
    serving path must not wait on a publisher. Swallowing the exception is the part that
    was wrong. It discarded the only proof the step ever ran.

    What that cost, measured on prod 2026-09-06: 130 prop_games with no espn_event_id
    carrying 1,828 props, and settlement keys on that link for every league except MLB, so
    all 1,828 are permanently unsettleable. Not one of those failures was ever recorded.
    A prop that can never earn a result is a hole in the record of a product whose name is
    picks plus an earned record.

    Never raises: the caller must still ingest the props. Returns (game_id, outcome), where
    outcome is one of linked / no_match / failed, and the caller reports it either way.
    """
    try:
        from link_prop_games import link_prop_game
        import espn_client as _espn
        espn_games = _espn.games(league, date)
        espn_id = link_prop_game(con, row, espn_games)
    except Exception as exc:
        logger.warning(
            "prop_game %s (%s %s): ESPN crosswalk FAILED, game stays unlinked and its "
            "props cannot settle: %s: %s",
            game_id, league, date, type(exc).__name__, exc)
        return game_id, "failed"
    if not espn_id:
        logger.warning(
            "prop_game %s (%s %s): no ESPN match among %d candidates, game stays unlinked "
            "and its props cannot settle",
            game_id, league, date, len(espn_games or []))
        return game_id, "no_match"
    return _link_or_fold(con, game_id, league, espn_id), "linked"


def _game_has_started(start_time, now: dt.datetime) -> bool:
    """True when `start_time` (ISO, UTC) is at or before `now`. Unknown is not started."""
    if not start_time:
        return False
    try:
        start = dt.datetime.fromisoformat(str(start_time).replace("Z", "+00:00"))
    except ValueError:
        return False
    if start.tzinfo is None:
        start = start.replace(tzinfo=dt.timezone.utc)
    return start <= now


def _refused_started(batch, game_id=None, link="not_attempted"):
    return {"status": "refused_started", "game_id": game_id, "ingested": 0,
            "refreshed": 0, "unresolved": 0, "refused_started": len(batch.props),
            "link": link}


@router.post("/api/props/ingest")
def ingest_props(batch: PropIngest):
    """Ingest a batch of props for one game. Creates player/game rows as needed.

    A game that has already started is refused whole. Its lines are not pregame lines,
    and refreshing a stored row would move its `captured_at` past tip, which erases the
    evidence that it was offered before the game (docs/evaluation/prop-history-audit).
    The provider's own start time decides first; the stored one decides when the batch
    carries none. Nothing already stored is touched.
    """
    now_dt = dt.datetime.now(dt.timezone.utc)
    now = now_dt.isoformat()
    # For UFC and tennis the provider's start is the scheduled time, and the fight or
    # match usually begins later; refusing on it threw away real pregame lines. Those
    # leagues are judged below by the start the scoreboard actually saw (actual_starts).
    estimated = str(batch.league or "").lower() in actual_starts.LEAGUES
    if not estimated and _game_has_started(batch.start_time, now_dt):
        return _refused_started(batch)
    # Say the zero: every response reports the crosswalk outcome, so "we did not need to
    # link" is distinguishable from "the link failed" by the caller, not just in a log.
    link_outcome = "already_linked"
    with closing(_db()) as con:
        if batch.league == "nfl":
            import nfl_prop_identity as nfl
            con.execute("BEGIN IMMEDIATE")
            scheduled = nfl.fixture(con, batch.date, batch.home, batch.away)
            if (not scheduled or not scheduled["start_time"] or
                    (batch.espn_event_id and batch.espn_event_id != scheduled["event"])):
                raise HTTPException(status_code=422, detail="Unverified NFL fixture")
            try:
                existing = nfl.game_row(con, scheduled)
            except ValueError as exc:
                raise HTTPException(status_code=409, detail=str(exc)) from exc
            if _game_has_started(scheduled["start_time"], now_dt):
                return _refused_started(batch)
            nfl.ensure_game(con, scheduled, existing)
            batch.espn_event_id = scheduled["event"]
            batch.start_time = scheduled["start_time"]
            batch.home, batch.away = scheduled["home"], scheduled["away"]
        ncaaf_fixture = None
        ncaaf_schedule_available = False
        ncaaf_fixture_status = "unavailable"
        if batch.league == "ncaaf" and not batch.espn_event_id:
            # Serialize NCAAF identity resolution with row creation. The event index
            # protects linked rows; this closes the concurrent unlinked-row gap too.
            con.execute("BEGIN IMMEDIATE")
            from link_prop_games import ncaaf_scoreboard_match
            ncaaf_fixture, ncaaf_fixture_status, ncaaf_schedule_available = (
                ncaaf_scoreboard_match(
                    con, batch.date, batch.home, batch.away
                )
            )
            if ncaaf_fixture_status == "ambiguous":
                logger.warning(
                    "REFUSED ambiguous NCAAF scoreboard fixture %s @ %s on %s",
                    batch.away, batch.home, batch.date,
                )
                raise HTTPException(
                    status_code=422,
                    detail="NCAAF fixture does not resolve to one published event",
                )

        resolved_event_id = (
            batch.espn_event_id
            or (ncaaf_fixture.get("game_id") if ncaaf_fixture else None)
        )
        if resolved_event_id:
            cur = con.execute(
                "SELECT id,league,date,home,away,espn_event_id,start_time "
                "FROM prop_games WHERE espn_event_id=? AND league=?",
                (resolved_event_id, batch.league))
        else:
            cur = con.execute(
                "SELECT id,league,date,home,away,espn_event_id,start_time "
                "FROM prop_games WHERE league=? AND date=? AND home=? AND away=?",
                (batch.league, batch.date, batch.home, batch.away))
        game_row = cur.fetchone()
        if not game_row and ncaaf_fixture:
            # Reuse one prior unlinked row even when its sportsbook spelling differs.
            from link_prop_games import ncaaf_unlinked_game_match
            game_row, prior_match_status = ncaaf_unlinked_game_match(
                con, ncaaf_fixture
            )
            if prior_match_status == "ambiguous":
                raise HTTPException(
                    status_code=422,
                    detail="multiple unlinked NCAAF rows match the published event",
                )
            if not game_row:
                # Also detect an exact source row already linked to a different event.
                game_row = con.execute(
                    "SELECT id,league,date,home,away,espn_event_id,start_time "
                    "FROM prop_games WHERE league=? AND date=? AND home=? AND away=?",
                    (batch.league, batch.date, batch.home, batch.away),
                ).fetchone()
            if (game_row and game_row["espn_event_id"]
                    and game_row["espn_event_id"] != ncaaf_fixture["game_id"]):
                raise HTTPException(
                    status_code=409,
                    detail="NCAAF source fixture conflicts with its stored event link",
                )
        if (not game_row and ncaaf_schedule_available and not ncaaf_fixture):
            logger.warning(
                "REFUSED unmatched NCAAF fixture %s @ %s on %s: published slate "
                "exists but its team pair did not resolve",
                batch.away, batch.home, batch.date,
            )
            raise HTTPException(
                status_code=422,
                detail="NCAAF fixture did not match the published scoreboard",
            )
        if not game_row and ncaaf_fixture:
            fixture_home = (ncaaf_fixture.get("home") or {}).get("name") or (
                ncaaf_fixture.get("home") or {}).get("abbrev") or batch.home
            fixture_away = (ncaaf_fixture.get("away") or {}).get("name") or (
                ncaaf_fixture.get("away") or {}).get("abbrev") or batch.away
            cur = con.execute(
                "INSERT INTO prop_games(league,date,home,away,espn_event_id,start_time) "
                "VALUES(?,?,?,?,?,?)",
                (batch.league, ncaaf_fixture["local_date"], fixture_home,
                 fixture_away, ncaaf_fixture["game_id"], ncaaf_fixture.get("date")),
            )
            game_id = cur.lastrowid
            link_outcome = "linked"
        elif not game_row:
            # A fixture may only be CREATED under a league it plausibly belongs to.
            #
            # On 2026-09-05 two fixtures were written as league='mls': Sassuolo @ Bologna
            # (Serie A) and Guadalajara @ Atletico San Luis (Liga MX). The RotoWire ingest
            # had a guard for exactly this and it was skipped because the vocabulary it
            # reads comes from a live ESPN request that had been refused. But the guard
            # lived in ONE ingest, and this endpoint creates prop_games too, on trust: by
            # row count bovada made 54 of prod's MLS games against RotoWire's 45. A rule
            # enforced on one surface is not enforced.
            #
            # league_membership reads only what the database already holds and issues no
            # request, because this is a request handler and a serving path must never wait
            # on a publisher. It returns None for "cannot check", which is NOT a refusal:
            # a league we barely cover must not have its real fixtures rejected.
            # strict: BOTH clubs must be on record. A fixture in a league is played
            # between two of its members, so one recognised club proves nothing; that is
            # precisely what a cross-competition fixture looks like. This is only safe to
            # demand because `league_clubs` now holds the publisher's complete list.
            belongs = league_membership.belongs(
                con, batch.league, batch.home, batch.away, strict=True)
            if belongs is False:
                logger.warning(
                    "REFUSED %s fixture %s @ %s: neither club is on record in this league, "
                    "so creating it would file every prop under the wrong league",
                    batch.league, batch.away, batch.home)
                raise HTTPException(
                    status_code=422,
                    detail="{} @ {} does not belong to {}".format(
                        batch.away, batch.home, batch.league))
            if belongs is None:
                logger.info(
                    "%s fixture %s @ %s created unchecked: too few clubs on record to "
                    "judge. audit_foreign_fixtures.py is the surface that catches this.",
                    batch.league, batch.away, batch.home)
            cur = con.execute(
                "INSERT INTO prop_games(league,date,home,away,espn_event_id,start_time) VALUES(?,?,?,?,?,?)",
                (batch.league, batch.date, batch.home, batch.away,
                 batch.espn_event_id, batch.start_time))
            game_id = cur.lastrowid
            # Try to link espn_event_id for newly created games
            if not batch.espn_event_id:
                new_row = con.execute(
                    "SELECT id,league,date,home,away,espn_event_id,start_time "
                    "FROM prop_games WHERE id=?",
                    (game_id,)).fetchone()
                game_id, link_outcome = _try_link_prop_game(
                    con, new_row, batch.league, batch.date, game_id)
        else:
            game_id = game_row["id"]
            if ncaaf_fixture:
                if (game_row["espn_event_id"]
                        and game_row["espn_event_id"] != ncaaf_fixture["game_id"]):
                    raise HTTPException(
                        status_code=409,
                        detail="NCAAF fixture conflicts with its stored event link",
                    )
                from link_prop_games import apply_start_time
                apply_start_time(
                    con, game_id, ncaaf_fixture.get("date"), game_row["start_time"],
                    label="%s @ %s" % (batch.away, batch.home),
                )
                fixture_home = (ncaaf_fixture.get("home") or {}).get("name") or (
                    ncaaf_fixture.get("home") or {}).get("abbrev") or batch.home
                fixture_away = (ncaaf_fixture.get("away") or {}).get("name") or (
                    ncaaf_fixture.get("away") or {}).get("abbrev") or batch.away
                con.execute(
                    "UPDATE prop_games SET date=?,home=?,away=?,espn_event_id=? "
                    "WHERE id=?",
                    (ncaaf_fixture["local_date"], fixture_home, fixture_away,
                     ncaaf_fixture["game_id"], game_id),
                )
                link_outcome = (
                    "already_linked"
                    if game_row["espn_event_id"] == ncaaf_fixture["game_id"]
                    else "linked"
                )
            else:
                from link_prop_games import apply_start_time
                apply_start_time(con, game_id, batch.start_time, game_row["start_time"],
                                 label="%s @ %s" % (batch.away, batch.home))
                # If existing game has no espn_event_id, try to link it now
                if not game_row["espn_event_id"] and not batch.espn_event_id:
                    game_id, link_outcome = _try_link_prop_game(
                        con, game_row, batch.league, batch.date, game_id)
        # Only when the batch carries no start of its own. Some stored starts are
        # date-only placeholders (UFC cards and tennis days at 00:00Z), and checking
        # them regardless would refuse a fight's pregame props all through fight day.
        if estimated:
            if _game_has_started(actual_starts.known_start(con, game_id), now_dt):
                con.commit()
                return _refused_started(batch, game_id, link_outcome)
        else:
            stored_start = None if batch.start_time else con.execute(
                "SELECT start_time FROM prop_games WHERE id=?", (game_id,)).fetchone()
            if stored_start and _game_has_started(stored_start["start_time"], now_dt):
                con.commit()
                return _refused_started(batch, game_id, link_outcome)
        ingested = 0
        refreshed = 0
        unresolved = 0
        written = []
        for p in batch.props:
            # Resolve player via identity spine (NEVER silently create)
            roster_league = _roster_league_for_ingest(con, batch.league, p.get("team", ""))
            player_id, confidence = _resolve_player_for_ingest(
                con, p["player_name"], p.get("team", ""), roster_league,
                source=p.get("source", "props"), game_id=game_id)
            if player_id is None:
                unresolved += 1
                continue  # logged to unresolved_players by the resolver
            odds_val = p.get("odds")
            odds_int = None
            if odds_val is not None:
                try:
                    odds_int = int(odds_val)
                except (ValueError, TypeError):
                    odds_int = 100 if str(odds_val).upper() == "EVEN" else None

            # Refresh the existing row rather than inserting a second one.
            #
            # `props` has no UNIQUE constraint, and this endpoint used to INSERT
            # unconditionally, so every scrape of an unchanged board wrote a whole new copy
            # of it. The scrapers run on 30-minute timers. Measured on dev 2026-08-16:
            # 47,827 (game_id, player_id, market, line, side, source) groups holding more
            # than one row. Nothing errored -- the board reads "latest per key" and looked
            # right, while every hit-rate denominator counted the same prop once per scrape.
            #
            # `_wc_direct_ingest` and `_ufc_direct_ingest` in bovada_scraper.py have always
            # done this check; the API path is the one that did not, which is why the two
            # leagues that bypass the API are the two that stayed clean. Same key as
            # ix_props_regrade, so the lookup is indexed.
            source = p.get("source", "manual")
            existing = con.execute(
                "SELECT id FROM props WHERE game_id=? AND player_id=? AND market=? "
                "AND line=? AND side=? AND source IS ?",
                (game_id, player_id, p["market"], p["line"], p["side"], source)).fetchone()
            if existing:
                if odds_int is None:
                    con.execute("UPDATE props SET captured_at=? WHERE id=?", (now, existing["id"]))
                else:
                    con.execute(
                        "UPDATE props SET captured_at=?,odds=?,odds_captured_at=? WHERE id=?",
                        (now, odds_int, now, existing["id"]))
                refreshed += 1
            elif odds_int is not None:
                inserted = con.execute(
                    "INSERT INTO props(game_id,player_id,market,line,side,source,captured_at,odds,odds_captured_at) VALUES(?,?,?,?,?,?,?,?,?)",
                    (game_id, player_id, p["market"], p["line"], p["side"], source, now, odds_int, now))
                ingested += 1
            else:
                inserted = con.execute(
                    "INSERT INTO props(game_id,player_id,market,line,side,source,captured_at) VALUES(?,?,?,?,?,?,?)",
                    (game_id, player_id, p["market"], p["line"], p["side"], source, now))
                ingested += 1
            if batch.league == "nfl":
                written.append((existing["id"] if existing else inserted.lastrowid,
                                game_id, player_id, source, None, p["player_name"], p.get("team")))
        if written:
            nfl.audit_batch(con, written)
        con.commit()
    return {"status": "ok", "game_id": game_id, "ingested": ingested,
            "refreshed": refreshed, "unresolved": unresolved, "link": link_outcome}


@router.post("/api/capture-odds")
def capture_odds(batch: CaptureOddsIn):
    """Write prop_odds_snapshots rows for existing props matched by (player_id, market, line, side).
    Does NOT create new props. Paired odds get de_vig_status='paired', singles get 'single'.
    Line-moved props are logged and skipped."""
    now = dt.datetime.now(dt.timezone.utc).isoformat()
    snapshots = 0
    paired = 0
    single = 0
    skipped_line = 0
    unmatched = 0

    with closing(_db()) as con:
        # Build a map of existing props: (player_id, market, line, side) -> prop_id + existing odds_opp
        existing = {}
        nfl_games = {}
        written = []
        if batch.league != "nfl":
            for r in con.execute(
                "SELECT p.id, p.player_id, p.market, p.line, p.side, p.odds "
                "FROM props p JOIN players pl ON pl.id=p.player_id WHERE pl.league=?",
                (batch.league,)
            ).fetchall():
                key = (r["player_id"], r["market"], round(r["line"], 1), r["side"])
                existing[key] = {"prop_id": r["id"], "odds": r["odds"]}

        # Group scraped props by (player_name, market, line) so we can pair over/under
        by_market = {}
        for p in batch.props:
            pname = p.get("player_name", "")
            mkt = p.get("market", "")
            line = round(float(p.get("line", 0) or 0), 1)
            side = p.get("side", "")
            odds_val = p.get("odds")
            if not pname or not mkt or odds_val is None:
                continue
            try:
                odds_int = int(odds_val)
            except (ValueError, TypeError):
                odds_int = 100 if str(odds_val).upper() == "EVEN" else None
            if odds_int is None:
                continue

            game_id = None
            if batch.league == "nfl":
                import nfl_prop_identity as nfl
                from bovada_scraper.direct import _event_start_iso
                from espn_client.scoreboard import _slate_day
                start = _event_start_iso(p)
                if not start or start <= now:
                    unmatched += 1
                    continue
                key = (_slate_day("nfl", start), p.get("home_team"), p.get("away_team"))
                if key not in nfl_games:
                    scheduled = nfl.fixture(con, *key)
                    game = None
                    if (scheduled and scheduled["start_time"] and
                            scheduled["start_time"] > now and start > now):
                        try:
                            game = nfl.game_row(con, scheduled)
                        except ValueError:
                            logger.warning("Ambiguous NFL odds fixture %s", key)
                    nfl_games[key] = game["id"] if game and game["espn_event_id"] else None
                game_id = nfl_games[key]
                if not game_id:
                    unmatched += 1
                    continue
            player_id, confidence = _resolve_player_for_ingest(
                con, pname, p.get("team", ""), batch.league, source="bovada", game_id=game_id)
            if player_id is None:
                continue

            mkey = (game_id, player_id, mkt, line)
            if mkey not in by_market:
                by_market[mkey] = {}
            by_market[mkey][side] = {"name": pname, "team": p.get("team"), "odds": odds_int}

        # Write snapshots
        for mkey, sides in by_market.items():
            game_id, player_id, mkt, line = mkey
            over_data = sides.get("over")
            under_data = sides.get("under")

            for s, sdata in [("over", over_data), ("under", under_data)]:
                if sdata is None:
                    continue
                prop_key = (player_id, mkt, line, s)
                if game_id:
                    matches = con.execute(
                        "SELECT id AS prop_id FROM props WHERE game_id=? AND player_id=? "
                        "AND market=? AND line=? AND side=? AND source='bovada'",
                        (game_id, *prop_key)).fetchall()
                    prop_info = matches[0] if len(matches) == 1 else None
                else:
                    prop_info = existing.get(prop_key)

                if prop_info is None:
                    # Try to find with looser line matching (line changed)
                    unmatched += 1
                    continue

                # Check line match
                opp_data = under_data if s == "over" else over_data
                odds_opp = opp_data["odds"] if opp_data else None
                de_vig = "paired" if odds_opp is not None else "single"

                # Odds-value-change dedup: skip if odds haven't moved since last snapshot
                last = con.execute(
                    "SELECT odds, odds_opp FROM prop_odds_snapshots WHERE prop_id=? AND side=? ORDER BY captured_at DESC LIMIT 1",
                    (prop_info["prop_id"], s)).fetchone()
                if last and last["odds"] == sdata["odds"] and (last["odds_opp"] or None) == odds_opp:
                    continue  # line didn't move, skip duplicate poll

                con.execute(
                    "INSERT OR IGNORE INTO prop_odds_snapshots(prop_id, side, odds, odds_opp, captured_at, de_vig_status) VALUES(?,?,?,?,?,?)",
                    (prop_info["prop_id"], s, sdata["odds"], odds_opp, now, de_vig))
                if batch.league == "nfl":
                    written.append((prop_info["prop_id"], game_id, player_id, "bovada",
                                    None, sdata["name"], sdata["team"]))
                snapshots += 1
                if de_vig == "paired":
                    paired += 1
                else:
                    single += 1

        if written:
            nfl.audit_batch(con, written)
        con.commit()

    return {
        "status": "ok",
        "snapshots": snapshots,
        "paired": paired,
        "single": single,
        "skipped_line": skipped_line,
        "unmatched": unmatched,
    }
