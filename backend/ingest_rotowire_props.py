#!/usr/bin/env python3
"""Ingest player props from the RotoWire picks relay.

    LP_DB_PATH=data/picks.dev.db python ingest_rotowire_props.py nfl
    LP_DB_PATH=data/picks.dev.db python ingest_rotowire_props.py nfl --dry-run
    LP_DB_PATH=data/picks.dev.db python ingest_rotowire_props.py nfl --from-archive DATE

## Why this exists

Measured 2026-08-19 against the archive: we carried **zero NFL props** while the relay
carried 24 NFL markets, inside the draft window that orders the whole roadmap. NCAAF is
the same shape and opens Aug 29. `ingest_rotowire_archive.py` already stores the whole
payload daily; this is the first thing that parses it into `props`.

## What it does and does not take

Only the publisher's **Game** category, which is a prop on one player in one fixture and
is what `props` can express. The **Season** category (753 NFL rows on 2026-08-19) is
season-long futures with no fixture, so it has no `game_id` to hang on. Those are counted
and reported every run, never silently dropped, and they want their own table.

## Identity

An Underdog-style crosswalk, for the same reason: a name is not a key. RotoWire publishes
its own player id inside `link` (`.../matthew-stafford-5971`), so a player is resolved
once and bound in `player_source_ids`. NFL rechecks roster and fixture on every board. First
resolution is by exact name, then by name plus team, then by a suffix-stripped name plus
team, because RotoWire drops generational suffixes: it says "Chris Godwin", our spine says
"Chris Godwin Jr.". Measured on the 2026-08-19 board, that ladder resolves 172 of 172.
A player who does not resolve is queued in `unresolved_players`, never minted.

Teams are mapped onto the ESPN vocabulary, which is canonical here (`reference_lp_team_code
_vocabularies`). NFL publishes codes and exactly one disagrees, `WAS` against our `WSH`.
MLS publishes club display names, and the relay files MLS under a `Soccer` label it shares
with La Liga, Ligue 1, Serie A and the Premier League, so resolving BOTH clubs against
MLS's own roster is the competition filter as well as the team map. An unresolved club
refuses rather than inventing a fixture.

The club matcher has to see through OUR spellings as well as the publisher's: our own rows
say `DC United` and `Los Angeles FC` where ESPN says `D.C. United` and `LAFC`, and a club
we cannot resolve in our own table mints a duplicate beside the fixture we already had.

## Books

The relay carries several books per prop at different lines, so `source` is
`rotowire:<book>` and each book's line is its own row. Bovada rows are untouched, and a
per-book source means "what did PrizePicks hang on this?" stays answerable.
"""
import argparse
import collections
import datetime as dt
import glob
import gzip
import json
import os
import re
import sqlite3
import sys
import unicodedata
from typing import Dict, List, Optional, Tuple

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import ingest_rotowire_archive as archive
import mls_resolution
from espn_client.scoreboard import _slate_day
from team_codes import (
    ALIASES as TEAM_CODE_ALIASES,
    CANONICAL as CANONICAL_TEAM_CODES,
    UnknownTeamCode,
    normalize as normalize_team_code,
)

DB = os.environ.get("LP_DB_PATH") or os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "data", "picks.db"
)
SOURCE = "rotowire"

# The publisher's sport label, plus how to read a team off it.
#
# `code` leagues publish an abbreviation and we only have to fix the ones that disagree
# with ESPN. `club` leagues publish a full display name, and one sport label covers several
# competitions: "Soccer" carries MLS, La Liga, Ligue 1, Serie A and the Premier League in
# the same payload. So for those, resolving BOTH clubs against the league's own roster IS
# the membership test, and a fixture whose clubs are not MLS clubs is simply not ours.
# `day` is which calendar day a fixture is filed under.
#
# Measured 2026-08-19 on the rendered board: the slate groups games by `start_time`, not by
# this column, and falls back to `date` only when a row has no kickoff. So the truthful
# local slate day is the right value everywhere, and matching the UTC dates that Bovada's
# MLS rows carry would only make a fallback read as tomorrow.
#
# The rows that actually break the board are the ones with NO `start_time`: 17 of 30 MLS
# rows on 2026-08-19, against 0 of 30 NFL and 0 of 10 MLB. The board cannot place those at
# all. See `_fill_missing_start_time`.
LEAGUES = {
    # Every NFL spelling backend/team_codes.py knows (it had its own one-entry copy, WAS only, before 2026-11-04).
    "nfl": {"sport": "NFL", "kind": "code", "teams": TEAM_CODE_ALIASES.get("nfl", {})},
    # Hockey uses the same durable fixture contract as college football: both
    # clubs and the exact kickoff must match one stored scoreboard event before
    # a prop game can be created. RotoWire's UTA/LAK/TBL/SJS/NJD spellings are
    # normalized into ESPN's canonical vocabulary by the reviewed aliases.
    "nhl": {"sport": "NHL", "kind": "fixture_scoreboard",
            "aliases": TEAM_CODE_ALIASES.get("nhl", {})},
    # 2026-10-05: the relay's first NBA Game props (preseason Points, market 47).
    "nba": {"sport": "NBA", "kind": "fixture_scoreboard",
            "aliases": TEAM_CODE_ALIASES.get("nba", {})},
    # College teams arrive as school names while our spine uses ESPN codes.  Resolve
    # them only through the durable ESPN scoreboard and require the exact scheduled
    # fixture before creating a prop game.  The relay also carries next week's board;
    # an event absent from our published schedule is retained in the archive but cannot
    # be guessed into the database.
    "ncaaf": {"sport": "CFB", "kind": "fixture_scoreboard", "aliases": {
        "north carolina state": "NCSU",
        # Relay spellings the stored scoreboard vocabulary cannot resolve, measured on
        # the live 2026-10-02 board (21 players queued unverified_team without these):
        # the relay writes the state/full form where the scoreboard writes the school
        # form ("Miami (FL)" vs "Miami Hurricanes", "Louisiana-Monroe" vs
        # "UL Monroe Warhawks", "Army West Point" vs "Army Black Knights",
        # "Connecticut" vs "UConn Huskies"). "Appalachian State" was measured on the
        # 2026-10-02 binding replay: the relay's full school form against the
        # vocabulary's nickname form ("App State Mountaineers"), 11 players queued.
        "appalachian state": "APP",
        "appalachian state mountaineers": "APP",
        # Bovada writes the AP school form where the scoreboard writes the nickname
        # ("Mississippi" vs "Ole Miss"), measured on the 2026-10-02 fixture audit:
        # 44 stored Bovada props on Ole Miss fixtures misfiled as wrong_team.
        "mississippi": "MISS",
        # Bovada keeps the former full school name while ESPN shortened the
        # display name to Sam Houston. Both publish SHSU for the same program.
        "sam houston state": "SHSU",
        "miami (fl)": "MIA",
        "miami fl": "MIA",
        "connecticut": "CONN",
        "louisiana-monroe": "ULM",
        "louisiana monroe": "ULM",
        "army west point": "ARMY",
    }, "player_aliases": {
        # NC State's official 2026 roster publishes both full names and nicknames:
        # Jayden "Duke" Scott and Joshisa "Jojo" Trader.  Scope these reviewed
        # aliases to NCSU; neither nickname is a league-wide identity key.
        ("NCSU", "duke scott"): "jayden scott",
        ("NCSU", "jojo trader"): "joshisa trader",
    }},
    # RotoWire publishes codes, while MLB prop_games stores ESPN display names.
    # Both halves come from durable scoreboard snapshots; `team_codes` only
    # normalizes known cross-publisher code variants before that lookup.
    "mlb": {"sport": "MLB", "kind": "scoreboard", "team_count": 30},
    "mls": {"sport": "Soccer", "kind": "club", "aliases": {
        # Everything else falls out of accent folding, case folding, space squashing and
        # an optional trailing FC/SC. These are genuinely different names for one club,
        # and they come from BOTH sides: the relay's spelling and the spelling already
        # sitting in our own `prop_games` rows, because a club we cannot resolve in our
        # own table mints a duplicate fixture beside the one we had.
        "new york red bulls": "RBNY",
        "los angeles football club": "LAFC",
        "los angeles fc": "LAFC",
        "los angeles galaxy": "LA",
    }},
    # Leagues Cup is specifically one MLS club against one Liga MX club. Both
    # memberships are reconstructed from durable scoreboards below; neither
    # domestic league vocabulary is widened by hand here.
    "lcup": {"sport": "Soccer", "kind": "cross_club",
              "mls_team_count": 30, "ligamx_team_count": 18},
}

# marketID -> (the marketName we verified it under, our key).
#
# Keyed on the publisher's id because that is the stable thing, and checked against the
# name because an id whose name moved underneath us is a different market wearing the same
# number. A market that is not in here is REPORTED, never guessed at: the whole point of a
# controlled vocabulary is that `passing_yards` means one thing across every publisher.
NFL_GAME_MARKETS = {
    4: ("Field Goals Made", "field_goals_made"),
    7: ("Interceptions Thrown", "interceptions_thrown"),
    8: ("Kicking Points", "kicking_points"),
    12: ("Passing Touchdowns", "passing_touchdowns"),
    13: ("Passing Yards", "passing_yards"),
    14: ("Passing + Rushing Yards", "passing_rushing_yards"),
    15: ("Total Touchdowns", "total_touchdowns"),
    19: ("Receiving Yards", "receiving_yards"),
    20: ("Receptions", "receptions"),
    23: ("Rushing Yards", "rushing_yards"),
    24: ("Rushing + Receiving Touchdowns", "rushing_receiving_touchdowns"),
    25: ("Rushing + Receiving Yards", "rushing_receiving_yards"),
    26: ("Sacks", "sacks"),
    32: ("Extra Points Made", "extra_points_made"),
    # ADDED 2026-08-26. The publisher's own catalogue carries 20 NFL Game markets
    # across the eight archived days; we mapped fourteen, so these five were counted
    # as UNMAPPED and discarded on every run. Same shape as the Soccer three above.
    # Every one is already answerable by `nflverse_weekly`: targets 10,087 rows,
    # carries 7,991, rush_td 4,713, att 503, cmp 503.
    9: ("Pass Attempts", "pass_attempts"),
    10: ("Pass Completions", "pass_completions"),
    17: ("Targets", "targets"),
    21: ("Rush Attempts", "rush_attempts"),
    22: ("Rushing Touchdowns", "rushing_touchdowns"),
    # ADDED 2026-12-28, once the weekly ingest stored individual defence and the settlement
    # map had a field for each. The relay had shipped them since 2026-10-05 (6 since 11-17).
    1: ("Assisted Tackles", "assisted_tackles"),
    6: ("Fumbles Lost", "fumbles_lost"),
    27: ("Solo Tackles", "solo_tackles"),
    28: ("Tackles + Assists", "tackles_assists"),
    # NOT added: 2 Completion Percentage, a ratio no stored field answers yet.
    # NOT added: 130 Fantasy Score. It is a composite of a scoring formula the
    # publisher does not send, so nothing downstream could settle it -- the same
    # deferral already applied to the MLB and soccer Fantasy Score ids.
}
NFL_UNSUPPORTED_GAME_MARKETS = {
    2: "Completion Percentage",
    **dict.fromkeys((129, 130, 131, 479), "Fantasy Score"),
}
CFB_GAME_MARKETS = {
    99: ("Field Goals Made", "field_goals_made"),
    102: ("Interceptions Thrown", "interceptions_thrown"),
    103: ("Kicking Points", "kicking_points"),
    104: ("Pass Attempts", "pass_attempts"),
    105: ("Pass Completions", "pass_completions"),
    107: ("Passing Touchdowns", "passing_touchdowns"),
    108: ("Passing Yards", "passing_yards"),
    109: ("Passing + Rushing Yards", "passing_rushing_yards"),
    110: ("Total Touchdowns", "total_touchdowns"),
    113: ("Receiving Touchdowns", "receiving_touchdowns"),
    114: ("Receiving Yards", "receiving_yards"),
    115: ("Receptions", "receptions"),
    116: ("Rush Attempts", "rush_attempts"),
    117: ("Rushing Touchdowns", "rushing_touchdowns"),
    118: ("Rushing Yards", "rushing_yards"),
    119: ("Rushing + Receiving Touchdowns", "rushing_receiving_touchdowns"),
    120: ("Rushing + Receiving Yards", "rushing_receiving_yards"),
    127: ("Extra Points Made", "extra_points_made"),
    # 138 and 139 are provider-specific fantasy composites without a published
    # scoring formula, so they remain reported and unavailable for settlement.
}
SOCCER_GAME_MARKETS = {
    # 143 and 150 first shipped in the 2026-10-05 relay payload. Both settle from stored
    # MLS logs: Goals from `goals`, Goals + Assists as the sum (a numeric line, not the
    # yes/no `goal_or_assist`: "over 1.5" and "to record one" are different questions).
    143: ("Goals + Assists", "goals_assists"),
    150: ("Goals", "goals"),
    147: ("Chances Created", "chances_created"),
    # 148, 156 and 158 were dropped silently until 2026-08-25. The publisher's own
    # catalogue carries twelve Soccer Game markets across the seven archived days and
    # the live payload; we mapped eight, so Tackles, Passes and Fouls Committed were
    # counted as UNMAPPED and discarded on every run.
    148: ("Fouls Committed", "fouls_committed"),
    151: ("Goals Allowed", "goals_allowed"),
    152: ("Shots on Target", "shots_on_target"),
    154: ("Saves", "saves"),
    155: ("Shots", "shots"),
    # 156 is the completed-pass line and 161 is the attempted one. Two markets, two
    # keys: a pass that did not find a team-mate settles one and not the other.
    156: ("Passes", "passes"),
    157: ("Clearances", "clearances"),
    158: ("Tackles", "tackles"),
    159: ("Crosses", "crosses"),
    161: ("Passes Attempted", "passes_attempted"),
    # 160 Fantasy Score stays absent on purpose, as the MLB ids below do: it is a
    # composite of a scoring formula this publisher does not publish, so nothing
    # downstream could settle it. It is reported as UNMAPPED rather than ingested.
}
MLB_GAME_MARKETS = {
    # Numeric count lines. These deliberately do not use the `_any` markets:
    # "over 1.5 hits" and "to record a hit" are different questions even
    # though the eventual boxscore field is the same.
    216: ("Doubles", "doubles"),
    218: ("Home Runs", "home_runs"),
    219: ("Total Bases", "total_bases"),
    220: ("Runs", "runs"),
    221: ("RBI", "rbis"),
    # 222 is a BATTER line. 232 below is the pitcher's walks-allowed line.
    222: ("Walks", "batter_walks"),
    226: ("Hits+Runs+RBI", "hits_runs_rbis"),
    229: ("Earned Runs", "earned_runs"),
    230: ("Pitcher Strikeouts", "strikeouts"),
    231: ("Hits Allowed", "hits_allowed"),
    232: ("Walks Allowed", "walks"),
    234: ("Outs", "outs"),
    238: ("Hits", "hits"),
    # Singles, Wins, and both Fantasy Score ids remain absent on purpose. They
    # have no verified boxscore/scoring-formula mapping and are reported below.
}
NHL_GAME_MARKETS = {
    80: ("Goals", "goals"),
    81: ("Assists", "assists"),
    82: ("Points", "points"),
    83: ("Shots on Goal", "shots"),
    87: ("Hits", "hits"),
    88: ("Faceoffs Won", "faceoffs_won"),
    89: ("Blocked Shots", "blocked_shots"),
    90: ("Time on Ice", "time_on_ice"),
    # First shipped 2026-10-05. Settled from the stored ESPN box score's published
    # fields: goalies SV and GA, skaters +/- (ESPN's `SOG` is shootout goals, not this).
    85: ("Goals Allowed", "goals_allowed"),
    86: ("Goalie Saves", "saves"),
    92: ("Plus Minus", "plus_minus"),
    # 95 Power Play Points is outside the reviewed market set and remains
    # reported as unmapped rather than entering a market we cannot settle.
}
NBA_GAME_MARKETS = {
    # Core 7 + PRA. The relay currently has no verified FGM/FTM Game market
    # ids; those stay supported in the canonical market vocabulary for Bovada
    # and for future RotoWire names, without guessing an id here.
    34: ("Assists", "assists"),
    35: ("Blocks", "blocks"),
    36: ("Steals", "steals"),
    37: ("Turnovers", "turnovers"),
    41: ("3PT Made", "threes"),
    47: ("Points", "points"),
    50: ("Rebounds", "rebounds"),
    52: ("PTS+REB+AST", "points_rebounds_assists"),
}
NBA_NAME_FALLBACKS = {
    "field goals made": ("Field Goals Made", "field_goals_made"),
    "fgm": ("FGM", "field_goals_made"),
    "free throws made": ("Free Throws Made", "free_throws_made"),
    "ftm": ("FTM", "free_throws_made"),
}
MARKETS = {
    "nfl": NFL_GAME_MARKETS,
    "ncaaf": CFB_GAME_MARKETS,
    "mlb": MLB_GAME_MARKETS,
    "mls": SOCCER_GAME_MARKETS,
    "lcup": SOCCER_GAME_MARKETS,
    "nhl": NHL_GAME_MARKETS,
    "nba": NBA_GAME_MARKETS,
}

_SUFFIXES = {"jr", "jr.", "sr", "sr.", "ii", "iii", "iv", "v"}
_LINK_ID = re.compile(r"-(\d+)/?$")


def normalize_name(value: str) -> str:
    """Accent-folded, punctuation-free lowercase, for comparing two spellings."""
    text = unicodedata.normalize("NFKD", value or "")
    text = "".join(c for c in text if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def strip_suffix(value: str) -> str:
    """`Chris Godwin Jr.` -> `chris godwin`. RotoWire publishes the bare name."""
    parts = normalize_name(value).split()
    while parts and parts[-1] in _SUFFIXES:
        parts.pop()
    return " ".join(parts)


def _board_day(league: str, start: dt.datetime) -> Optional[str]:
    """The local day this fixture is played on. See the note on LEAGUES."""
    return _slate_day(league, start.isoformat().replace("+00:00", "Z"))


def source_player_key(entity: Dict) -> Optional[str]:
    """RotoWire's own player id, off the end of its profile link."""
    match = _LINK_ID.search((entity.get("link") or "").strip())
    return match.group(1) if match else None


def ensure_schema(con: sqlite3.Connection) -> None:
    con.execute("""CREATE TABLE IF NOT EXISTS player_source_ids(
        id INTEGER PRIMARY KEY AUTOINCREMENT, source TEXT NOT NULL, league TEXT NOT NULL,
        source_player_key TEXT NOT NULL, player_id INTEGER NOT NULL,
        first_seen TEXT NOT NULL, last_seen TEXT NOT NULL)""")
    con.execute("CREATE UNIQUE INDEX IF NOT EXISTS ux_player_source_ids "
                "ON player_source_ids(source, league, source_player_key)")
    con.execute("""CREATE TABLE IF NOT EXISTS prop_game_source_ids(
        id INTEGER PRIMARY KEY AUTOINCREMENT, source TEXT NOT NULL, league TEXT NOT NULL,
        source_game_key TEXT NOT NULL, game_id INTEGER NOT NULL,
        first_seen TEXT NOT NULL, last_seen TEXT NOT NULL)""")
    con.execute("CREATE UNIQUE INDEX IF NOT EXISTS ux_prop_game_source_ids "
                "ON prop_game_source_ids(source, league, source_game_key)")


def parse(payload: Dict, league: str) -> Tuple[List[Dict], Dict]:
    """Board rows for one league, plus the counts needed to reconcile against the source.

    Every row carries the publisher's own ids, so nothing downstream has to re-derive
    identity from a display string.
    """
    spec = LEAGUES[league]
    markets = MARKETS[league]
    events = {e["eventID"]: e for e in payload.get("events", [])}
    entities = {e["entityID"]: e for e in payload.get("entities", [])}
    published = {m["marketID"]: m for m in payload.get("markets", [])}

    counts = collections.Counter()
    unmapped_markets = collections.Counter()
    renamed_markets = {}
    unsupported_markets = collections.Counter()
    nfl_market_alerts = collections.Counter()
    rows = []

    for prop in payload.get("props", []):
        market = published.get(prop.get("marketID"))
        if league == "nfl":
            line_count = sum(line.get("line") is not None for line in prop.get("lines") or [])
            market_id = prop.get("marketID")
            if not market and any(
                (entities.get(entity_id) or {}).get("sport") == "NFL"
                for entity_id in prop.get("entities") or []
            ) and line_count:
                nfl_market_alerts[("UNKNOWN", market_id, None)] += line_count
        if not market or market.get("sport") != spec["sport"]:
            continue
        counts["sport_props"] += 1
        if market.get("category") != "Game":
            counts["season_props"] += 1
            continue
        counts["game_props"] += 1

        known = markets.get(market["marketID"])
        if not known and league == "nba":
            # These two scoped markets have not appeared in the archive under a
            # stable relay id. Accept only exact known names while refusing to
            # infer an id or loosen any already-mapped id/name pair.
            known = NBA_NAME_FALLBACKS.get(
                str(market.get("marketName") or "").strip().lower()
            )
        if league == "nfl" and not known:
            unsupported = NFL_UNSUPPORTED_GAME_MARKETS.get(market["marketID"])
            if unsupported == market.get("marketName") and unsupported is not None:
                unsupported_markets[(market["marketID"], unsupported)] += line_count
                continue
            if line_count:
                nfl_market_alerts[("RENAMED" if unsupported else "UNKNOWN",
                                   market["marketID"], market.get("marketName"))] += line_count
        if not known:
            unmapped_markets[(market["marketID"], market.get("marketName"))] += 1
            continue
        expected_name, market_key = known
        if market.get("marketName") != expected_name:
            # The id we trust now names something else. Report it and take nothing:
            # writing these would file a new market's lines under an old market's key.
            renamed_markets[market["marketID"]] = (expected_name, market.get("marketName"))
            if league == "nfl" and line_count:
                nfl_market_alerts[("RENAMED", market["marketID"], market.get("marketName"))] += line_count
            continue

        participants = prop.get("entities") or []
        if len(participants) != 1:
            counts["not_a_single_player"] += 1
            continue
        entity = entities.get(participants[0])
        if not entity:
            counts["entity_missing"] += 1
            continue
        event = events.get(entity.get("eventID"))
        if not event or not event.get("gameID") or "homeTeam" not in event:
            counts["event_missing"] += 1
            continue

        start = dt.datetime.fromtimestamp(event["eventTime"], dt.timezone.utc)
        for line in prop.get("lines") or []:
            if line.get("line") is None:
                continue
            for side in ("over", "under"):
                rows.append({
                    "source_game_key": str(event["gameID"]),
                    "source_player_key": source_player_key(entity),
                    "player_name": entity.get("name"),
                    "team": entity.get("team"),
                    "position": entity.get("pos"),
                    "home": event["homeTeam"],
                    "away": event["awayTeam"],
                    "date": _board_day(league, start),
                    "start_time": start.isoformat().replace("+00:00", "Z"),
                    "market": market_key,
                    "line": float(line["line"]),
                    "side": side,
                    "odds": line.get(side),
                    "book": line.get("book") or "unknown",
                })
    return rows, {
        "counts": counts,
        "unmapped_markets": unmapped_markets,
        "renamed_markets": renamed_markets,
        "unsupported_markets": unsupported_markets,
        "nfl_market_alerts": nfl_market_alerts,
    }


def resolve_player(con: sqlite3.Connection, league: str, row: Dict, now: str,
                   team_code: Optional[str] = None,
                   roster_league: Optional[str] = None) -> Optional[int]:
    """The canonical player id for one board row, or None once it has been queued.

    `team_code` is the club already resolved onto our vocabulary. It matters: the relay
    names an NFL player's team `WAS` and an MLS player's `New York City FC`, while the
    spine says `WSH` and `NYC`, so comparing the raw strings would silently fail every
    fallback that needs a team.
    """
    if league in ("mls", "lcup") and mls_resolution.cutover_enabled():
        return _resolve_membership_gated(con, league, row, now, team_code)
    if league == "nfl":
        from nfl_prop_identity import candidates as nfl_candidates
        clubs = {row["home"], row["away"]}
        matches = nfl_candidates(con, row["player_name"], team_code, clubs) if team_code else []
        pid = matches[0] if len(matches) == 1 else None
        key = row.get("source_player_key")
        if pid is None:
            queue_unresolved(con, league, row, now, "ambiguous" if matches else "not_in_spine")
        elif key:
            try:
                bind_player_source_key(con, league, key, pid, now)
            except SourceIdentityConflict:
                queue_unresolved(con, league, row, now, "source_identity_conflict")
                return None
        return pid
    roster_league = roster_league or league
    # NCAAF resolves under the strict rule (step 2 of the 2026-10-02 repair order):
    # source team = roster team = one fixture team. Everywhere else the historical
    # behavior stands untouched.
    strict = LEAGUES[league]["kind"] == "fixture_scoreboard"
    key = row.get("source_player_key")
    bound_player_id = None
    if key:
        bound = con.execute(
            "SELECT player_id FROM player_source_ids WHERE source=? AND league=? "
            "AND source_player_key=?", (SOURCE, league, key)).fetchone()
        if bound:
            if not strict:
                return bound["player_id"]
            # A durable binding is evidence, not authority. It was written by whoever
            # resolved first — for NCAAF that was a sole league-wide name match, which
            # is how Jack Stevens' RotoWire key kept pointing at the Wagner row after
            # the real Washington State row arrived (DIAGNOSIS-ncaaf-settlement). The
            # binding is accepted only while the bound row still sits on the relay's
            # team; otherwise the strict resolution below decides, and supersedes or
            # queues.
            bound_player_id = bound["player_id"]
            bound_row = con.execute(
                "SELECT team FROM players WHERE id=?", (bound_player_id,)).fetchone()
            bound_team = ((bound_row["team"] if bound_row else "") or "").upper()
            if team_code and bound_team == team_code.upper():
                return bound_player_id
        if roster_league != league:
            bound = con.execute(
                "SELECT player_id FROM player_source_ids WHERE source=? AND league=? "
                "AND source_player_key=?", (SOURCE, roster_league, key)).fetchone()
            if bound:
                bind_player_source_key(con, league, key, bound["player_id"], now)
                return bound["player_id"]

    published = normalize_name(row["player_name"])
    reviewed_alias = (LEAGUES[league].get("player_aliases") or {}).get(
        ((team_code or "").upper(), published)
    )
    if reviewed_alias:
        published = normalize_name(reviewed_alias)
    roster = [dict(r) for r in con.execute(
        "SELECT id, name, team, active%s FROM players WHERE league=?" % (
            ", position" if strict else ""), (roster_league,))]
    candidates = [r for r in roster if normalize_name(r["name"]) == published]

    if strict and not team_code:
        # The relay's team is the one third of the identity triple we can check here.
        # If the vocabulary cannot resolve it, nothing downstream can verify
        # source team = roster team, so nothing may be accepted on the name alone.
        candidates = []
    elif strict and candidates and team_code:
        # A same-name player at another school is not a candidate. This is the exact
        # defect that filed Winston Watkins (TOW) onto LSU fixtures: the league-wide
        # match was non-empty, so the club-scoped rules never ran and _pick_one kept
        # the wrong-team row.
        candidates = [r for r in candidates
                      if (r["team"] or "").upper() == team_code.upper()]

    if not candidates and team_code:
        # Every fallback below is scoped to one club and must land on exactly one
        # player, because a looser name rule across a whole league is how a prop ends up
        # on the wrong athlete without anything raising.
        club = [r for r in roster if (r["team"] or "").upper() == team_code.upper()]
        for rule in (_same_but_for_a_suffix, _same_but_for_a_middle_name, _a_mononym):
            candidates = [r for r in club if rule(r["name"], row["player_name"])]
            if candidates:
                break

    if strict and len(candidates) > 1:
        # Position is the SECONDARY guard: it only narrows candidates the team rule
        # already accepted, and it never disqualifies a sole team-verified match.
        # Vocabularies differ between publishers (PK/K, DB/CB), so an empty or
        # unresolved position on either side is compatible.
        candidates = _narrow_by_position(candidates, row.get("position"))

    player_id = _pick_one(candidates, team_code, require_team=strict)
    if player_id is None:
        if strict and not team_code:
            queue_unresolved(con, league, row, now, "unverified_team")
        else:
            queue_unresolved(con, league, row, now,
                             "ambiguous" if candidates else "not_in_spine")
        return None
    if key:
        if strict and bound_player_id is not None and bound_player_id != player_id:
            # The binding failed revalidation and the strict re-resolve named a
            # different, team-verified row. Keeping the old binding would feed every
            # later run the wrong human again; the strict rule is the revalidation
            # the durable binding was supposed to be.
            con.execute(
                "UPDATE player_source_ids SET player_id=?, last_seen=? "
                "WHERE source=? AND league=? AND source_player_key=?",
                (player_id, now, SOURCE, league, key))
            return player_id
        bind_player_source_key(con, league, key, player_id, now)
    return player_id


def _resolve_membership_gated(con: sqlite3.Connection, league: str, row: Dict, now: str,
                              team_code: Optional[str]) -> Optional[int]:
    """MLS and Leagues Cup under the cutover: the person must be on the club now, by the membership snapshot.

    A key already bound to a current member keeps that binding. Otherwise the gated resolver decides by name, and
    that answer is not written back as a binding: only identity onboarding creates or binds people. A departed
    person is never returned, even when the stored club or an old binding still names them.
    """
    import _core  # lazy: the gated resolver lives there, so this ingest loads the app only when the cutover is on
    key = row.get("source_player_key")
    if key:
        bound = con.execute(
            "SELECT player_id FROM player_source_ids WHERE source=? AND league=? AND source_player_key=?",
            (SOURCE, league, key)).fetchone()
        if bound and bound["player_id"] in (mls_resolution.members_as_of(con) or {}):
            return bound["player_id"]
    player_id, _confidence = _core._resolve_player_for_ingest(
        con, row["player_name"], team_code or "", league, source=SOURCE)
    if player_id is None:
        queue_unresolved(con, league, row, now, "not_in_spine")
    return player_id


def _same_but_for_a_suffix(ours: str, published: str) -> bool:
    """`Chris Godwin Jr.` is `Chris Godwin`. The relay drops generational suffixes."""
    return strip_suffix(ours) == strip_suffix(published)


def _same_but_for_a_middle_name(ours: str, published: str) -> bool:
    """`Juan Manuel Sanabria` is `Juan Sanabria`: same first and last, middle dropped."""
    mine, theirs = strip_suffix(ours).split(), strip_suffix(published).split()
    if len(mine) < 2 or len(theirs) < 2 or (len(mine) == len(theirs)):
        return False
    return (mine[0], mine[-1]) == (theirs[0], theirs[-1])


def _a_mononym(ours: str, published: str) -> bool:
    """`Luighi` is `Luighi Hanri`. One published name against a full name on the club."""
    theirs = strip_suffix(published).split()
    mine = strip_suffix(ours).split()
    return len(theirs) == 1 and len(mine) > 1 and mine[0] == theirs[0]


def _player_team_code(con: sqlite3.Connection, cache: Dict, player_id: int) -> str:
    """The canonical player's spine team, upper-cased, read once per run."""
    if player_id not in cache:
        found = con.execute(
            "SELECT team FROM players WHERE id=?", (player_id,)).fetchone()
        cache[player_id] = ((found["team"] if found else "") or "").strip().upper()
    return cache[player_id]


def _narrow_by_position(candidates: List[Dict], position: Optional[str]) -> List[Dict]:
    """The team-valid candidates whose position does not contradict the relay's.

    Secondary means narrow, never eliminate: if nothing is compatible (or nothing was
    published on either side), every candidate stands and the team rule alone decides.
    """
    theirs = (position or "").strip().upper()
    if not theirs:
        return candidates
    compatible = [c for c in candidates
                  if not (c.get("position") or "").strip()
                  or (c.get("position") or "").strip().upper() == theirs]
    return compatible or candidates


def _pick_one(candidates: List[Dict], team: Optional[str],
              require_team: bool = False) -> Optional[int]:
    """One id, or None. Never a guess between two live rows."""
    if require_team:
        # The strict rule (NCAAF step 2): identity needs the relay's team. A sole
        # league-wide name match on another roster is a wrong human, not a resolution.
        if not team:
            return None
        same_team = [c for c in candidates
                     if (c["team"] or "").upper() == team.upper()]
        if len(same_team) == 1:
            return same_team[0]["id"]
        if not same_team:
            return None
        # Same team, several rows (spine duplicates): prefer the active one, else refuse.
        active = [c for c in same_team if c["active"]]
        return active[0]["id"] if len(active) == 1 else None
    if len(candidates) == 1:
        return candidates[0]["id"]
    if not candidates:
        return None
    same_team = [c for c in candidates if (c["team"] or "").upper() == (team or "").upper()]
    if len(same_team) == 1:
        return same_team[0]["id"]
    # Our own spine holds duplicate rows for a few stars (measured 2026-08-19: Davante
    # Adams and Patrick Mahomes each have two NFL rows, one active). Prefer the active
    # one; if that is still not unique, refuse and let the queue show it.
    active = [c for c in (same_team or candidates) if c["active"]]
    return active[0]["id"] if len(active) == 1 else None


def bind_player_source_key(con: sqlite3.Connection, league: str, key: str,
                           player_id: int, now: str) -> None:
    existing = con.execute(
        "SELECT player_id FROM player_source_ids WHERE source=? AND league=? "
        "AND source_player_key=?", (SOURCE, league, key)).fetchone()
    if existing:
        if existing["player_id"] != player_id:
            raise SourceIdentityConflict(
                "rotowire player {} was {}, now resolves to {}".format(
                    key, existing["player_id"], player_id))
        con.execute("UPDATE player_source_ids SET last_seen=? WHERE source=? AND league=? "
                    "AND source_player_key=?", (now, SOURCE, league, key))
        return
    con.execute(
        "INSERT INTO player_source_ids(source,league,source_player_key,player_id,"
        "first_seen,last_seen) VALUES(?,?,?,?,?,?)",
        (SOURCE, league, key, player_id, now, now))


class SourceIdentityConflict(RuntimeError):
    """A stable source key now names a different canonical row."""


class TeamVocabulary(dict):
    """Normalized spelling -> code, plus display names and league membership."""

    def __init__(self, aliases=None, display_names=None, memberships=None):
        super().__init__(aliases or {})
        self.display_names = dict(display_names or {})
        self.memberships = {
            name: set(codes) for name, codes in (memberships or {}).items()
        }


class TeamVocabularyError(RuntimeError):
    """Durable team evidence is absent, incomplete, or internally conflicting."""


def queue_unresolved(con: sqlite3.Connection, league: str, row: Dict, now: str,
                     reason: str) -> None:
    if league == "nfl":
        existing = con.execute("""SELECT id,count FROM unresolved_players
            WHERE source=? AND league=? AND raw_name=? AND source_player_key IS ?
              AND team IS ? AND reason=?""",
            (SOURCE, league, row["player_name"], row.get("source_player_key"), row["team"], reason)
        ).fetchone()
    else:
        existing = con.execute(
            "SELECT id, count FROM unresolved_players WHERE source=? AND league=? AND raw_name=?",
            (SOURCE, league, row["player_name"])).fetchone()
    if existing:
        con.execute("UPDATE unresolved_players SET count=? WHERE id=?",
                    ((existing["count"] or 0) + 1, existing["id"]))
        return
    con.execute(
        "INSERT INTO unresolved_players(source,raw_name,league,team,first_seen,count,"
        "source_player_key,reason) VALUES(?,?,?,?,?,1,?,?)",
        (SOURCE, row["player_name"], league, row["team"], now,
         row.get("source_player_key"), reason))


def resolve_game(con: sqlite3.Connection, league: str, row: Dict, now: str,
                 vocabulary: Optional[Dict[str, str]] = None,
                 allow_new: bool = True) -> Optional[int]:
    """The canonical prop_games id for one fixture, created only when it is new.

    `allow_new=False` means "match a fixture we already know, or give up". The caller passes
    it when the club vocabulary could not be built, because minting is the one operation a
    later, better-informed run cannot undo: a wrong game row collects props, and every one
    of them is then filed under the wrong league.
    """
    if league == "nfl":
        import nfl_prop_identity as nfl
        scheduled = nfl.fixture(con, row["date"], row["home"], row["away"])
        captured = dt.datetime.fromisoformat(now.replace("Z", "+00:00"))
        if not scheduled or not captured.tzinfo or captured >= dt.datetime.fromisoformat(scheduled["start_time"]):
            return None
        existing = nfl.game_row(con, scheduled)
        mapped = con.execute("""SELECT game_id FROM prop_game_source_ids
            WHERE source=? AND league=? AND source_game_key=?""",
            (SOURCE, league, row["source_game_key"])).fetchone()
        if (mapped and (not existing or mapped[0] != existing["id"])) or (not existing and not allow_new):
            return None
        game_id = nfl.ensure_game(con, scheduled, existing)
        con.execute("""INSERT INTO prop_game_source_ids
            (source,league,source_game_key,game_id,first_seen,last_seen)
            VALUES(?,?,?,?,?,?) ON CONFLICT(source,league,source_game_key)
            DO UPDATE SET last_seen=excluded.last_seen""",
            (SOURCE, league, row["source_game_key"], game_id, now, now))
        return game_id
    if not allow_new and not con.execute(
            "SELECT 1 FROM prop_game_source_ids WHERE source=? AND league=? "
            "AND source_game_key=?", (SOURCE, league, row["source_game_key"])).fetchone():
        return None
    home_code = resolve_team(vocabulary, row["home"])
    away_code = resolve_team(vocabulary, row["away"])
    # What we MATCH on is always the resolved code, so "CF Montreal", "CF Montréal" and
    # "MTL" all find the one game rather than minting a third row beside the two we
    # already had. What we STORE is whatever that league's rows already carry: codes for
    # NFL, club display names for MLS. Writing a code into a table of display names, or a
    # display name into a table of codes, is how a second vocabulary gets started.
    if LEAGUES[league]["kind"] == "fixture_scoreboard":
        fixture = _scheduled_fixture(con, league, row, vocabulary)
        if fixture is None:
            return None
        home, away = fixture["home"], fixture["away"]
    elif LEAGUES[league]["kind"] == "code":
        home, away = home_code or row["home"], away_code or row["away"]
    elif LEAGUES[league]["kind"] == "scoreboard":
        display_names = getattr(vocabulary, "display_names", {})
        home, away = display_names.get(home_code), display_names.get(away_code)
        if not home or not away:
            raise TeamVocabularyError(
                "no stored display name for resolved {} fixture {} @ {}".format(
                    league, away_code, home_code))
    else:
        home, away = row["home"], row["away"]

    mapped = con.execute(
        "SELECT game_id FROM prop_game_source_ids WHERE source=? AND league=? "
        "AND source_game_key=?", (SOURCE, league, row["source_game_key"])).fetchone()
    if mapped and _game_exists(con, mapped["game_id"]):
        con.execute("UPDATE prop_game_source_ids SET last_seen=? WHERE source=? AND league=? "
                    "AND source_game_key=?", (now, SOURCE, league, row["source_game_key"]))
        return mapped["game_id"]
    if mapped:
        # Folded into another row by link_prop_games or dedupe_prop_games. See
        # prop_game_merge: the mapping is stale, not the identity.
        con.execute("DELETE FROM prop_game_source_ids WHERE source=? AND league=? "
                    "AND source_game_key=?", (SOURCE, league, row["source_game_key"]))

    # MLB's board date has already been normalized to the same New York slate day
    # used by scoreboards. Exact-day matching is required because baseball series
    # routinely repeat the same two clubs on consecutive dates; a +/-1 window
    # silently folds the next game into yesterday's fixture. The older league
    # paths retain their tolerance for publisher date disagreements.
    if LEAGUES[league]["kind"] == "fixture_scoreboard":
        existing = con.execute(
            "SELECT id FROM prop_games WHERE league=? AND espn_event_id=?",
            (league, fixture["game_id"]),
        ).fetchone()
        if existing:
            game_id = existing["id"]
            _fill_missing_start_time(con, game_id, {"start_time": fixture["start_time"]})
        else:
            game_id = con.execute(
                "INSERT INTO prop_games(league,date,home,away,espn_event_id,start_time) "
                "VALUES(?,?,?,?,?,?)",
                (league, row["date"], home, away, fixture["game_id"],
                 fixture["start_time"]),
            ).lastrowid
        con.execute(
            "INSERT INTO prop_game_source_ids(source,league,source_game_key,game_id,"
            "first_seen,last_seen) VALUES(?,?,?,?,?,?)",
            (SOURCE, league, row["source_game_key"], game_id, now, now),
        )
        return game_id

    if LEAGUES[league]["kind"] == "scoreboard":
        candidates = con.execute(
            "SELECT id, home, away FROM prop_games WHERE league=? AND date=? ORDER BY id",
            (league, row["date"])).fetchall()
    else:
        candidates = con.execute(
            "SELECT id, home, away FROM prop_games WHERE league=? "
            "AND date BETWEEN date(?,'-1 day') AND date(?,'+1 day') ORDER BY id",
            (league, row["date"], row["date"])).fetchall()
    existing = [
        c for c in candidates
        if (resolve_team(vocabulary, c["home"]), resolve_team(vocabulary, c["away"]))
        == (home_code, away_code)
    ]
    if existing:
        game_id = existing[0]["id"]
        _fill_missing_start_time(con, game_id, row)
    else:
        game_id = con.execute(
            "INSERT INTO prop_games(league,date,home,away,espn_event_id,start_time) "
            "VALUES(?,?,?,?,'',?)",
            (league, row["date"], home, away, row["start_time"])).lastrowid
    con.execute(
        "INSERT INTO prop_game_source_ids(source,league,source_game_key,game_id,"
        "first_seen,last_seen) VALUES(?,?,?,?,?,?)",
        (SOURCE, league, row["source_game_key"], game_id, now, now))
    return game_id


def _fill_missing_start_time(con: sqlite3.Connection, game_id: int, row: Dict) -> bool:
    """Give a matched row the kickoff it never had. Fills only, never overwrites.

    The board places a game by its kickoff, so a row without one cannot be put on a day at
    all: measured 2026-08-19, 17 of 30 MLS rows carried no `start_time` and the relay was
    handing us the exact instant for them while we threw it away, because a start time was
    only written when this ingest CREATED the row.

    Overwriting an existing value would be a different and much worse thing, since the row
    may already carry the publisher's own corrected time.
    """
    if not row.get("start_time"):
        return False
    changed = con.execute(
        "UPDATE prop_games SET start_time=? WHERE id=? "
        "AND (start_time IS NULL OR start_time='')",
        (row["start_time"], game_id)).rowcount
    if changed:
        print("  filled a missing start_time on game {}: {}".format(
            game_id, row["start_time"]))
    return bool(changed)


def _game_exists(con: sqlite3.Connection, game_id: int) -> bool:
    return con.execute("SELECT 1 FROM prop_games WHERE id=?", (game_id,)).fetchone() is not None


def upsert_prop(con: sqlite3.Connection, game_id: int, player_id: int, row: Dict,
                now: str, written=None) -> str:
    source = "{}:{}".format(SOURCE, row["book"])
    existing = con.execute(
        "SELECT id,captured_at FROM props WHERE game_id=? AND player_id=? AND market=? AND line=? "
        "AND side=? AND source=?",
        (game_id, player_id, row["market"], row["line"], row["side"], source)).fetchone()
    if existing:
        try:
            incoming = dt.datetime.fromisoformat(now.replace("Z", "+00:00"))
            stored = dt.datetime.fromisoformat(
                str(existing["captured_at"] or "").replace("Z", "+00:00"))
        except ValueError:
            incoming = stored = None
        if incoming is not None and stored is not None and incoming < stored:
            return "stale_archive"
        con.execute("UPDATE props SET captured_at=?, odds=?, odds_captured_at=? WHERE id=?",
                    (now, row["odds"], now if row["odds"] is not None else None,
                     existing["id"]))
        if written is not None:
            written.append((existing["id"], game_id, player_id, source, row.get("source_player_key"),
                            row["player_name"], row["team"]))
        return "refreshed"
    inserted = con.execute(
        "INSERT INTO props(game_id,player_id,market,line,side,source,captured_at,odds,"
        "odds_captured_at) VALUES(?,?,?,?,?,?,?,?,?)",
        (game_id, player_id, row["market"], row["line"], row["side"], source, now,
         row["odds"], now if row["odds"] is not None else None))
    if written is not None:
        written.append((inserted.lastrowid, game_id, player_id, source, row.get("source_player_key"),
                        row["player_name"], row["team"]))
    return "new"


def ingest(rows: List[Dict], league: str, dry_run: bool = False,
           captured_at: Optional[str] = None) -> Dict:
    # A 30s busy timeout, not the 5s default: the scoreboard timers write every minute
    # and prod's props ingest is already 500ing on `database is locked` (roadmap B14).
    # Waiting for the writer is correct here; failing the run and dropping a slate of
    # props is not.
    con = sqlite3.connect(DB, timeout=30)
    con.row_factory = sqlite3.Row
    ensure_schema(con)
    now = captured_at or dt.datetime.now(dt.timezone.utc).isoformat()
    summary = collections.Counter()
    summary["board_rows"] = len(rows)
    games, players = {}, {}
    written = []
    player_teams = {}

    vocabulary = team_vocabulary(con, league)
    try:
        if league == "nfl":
            con.execute("BEGIN IMMEDIATE")
        for row in rows:
            if vocabulary is not None and not _fixture_is_known(league, row, vocabulary):
                summary["unknown_team"] += 1
                continue
            player_key = row.get("source_player_key") or row["player_name"]
            if league == "nfl":
                import nfl_prop_identity as nfl
                fixture_key = (row["source_game_key"], row["date"], row["home"], row["away"])
                club = nfl.team(row["team"])
                if not vocabulary or not club or club not in (nfl.team(row["home"]), nfl.team(row["away"])):
                    summary["unverifiable_fixture"] += 1
                    continue
                if fixture_key not in games:
                    try:
                        games[fixture_key] = resolve_game(con, league, row, now, vocabulary)
                    except ValueError:
                        games[fixture_key] = None
                game_id = games[fixture_key]
                if not game_id:
                    summary["unverifiable_fixture"] += 1
                    continue
                player_key = (player_key, club, row["player_name"])
                if player_key not in players:
                    players[player_key] = resolve_player(con, league, row, now, club)
                if not players[player_key]:
                    summary["unresolved_player_rows"] += 1
                    continue
                summary[upsert_prop(con, game_id, players[player_key], row, now, written)] += 1
                continue
            if player_key not in players:
                players[player_key] = resolve_player(
                    con, league, row, now, resolve_team(vocabulary, row["team"]),
                    _roster_league(league, row, vocabulary))
            player_id = players[player_key]
            if player_id is None:
                summary["unresolved_player_rows"] += 1
                continue
            if row["source_game_key"] not in games:
                games[row["source_game_key"]] = resolve_game(
                    con, league, row, now, vocabulary, allow_new=vocabulary is not None)
            if games[row["source_game_key"]] is None:
                # Fail CLOSED on "cannot check". The club vocabulary comes from ESPN's
                # conference standings, and a refusal there used to skip the team check
                # entirely and admit whatever the relay published. On 2026-09-05 17:18 that
                # let Sassuolo @ Bologna (Serie A) and Guadalajara @ Atletico San Luis
                # (Liga MX) into prod as MLS fixtures, with Bernardeschi's Serie A prop
                # resolving by name onto our stale Toronto row.
                summary["unverifiable_fixture"] += 1
                continue
            if LEAGUES[league]["kind"] == "fixture_scoreboard" and vocabulary is not None:
                # Step 2, third edge: the canonical player's roster team must be one of
                # the fixture's two teams before the prop is published. The relay's own
                # team was already verified in resolve_player; this catches a stale
                # binding, a spine row that moved, and any path that never saw the
                # relay's team word. Without the vocabulary there is nothing to check
                # against, and the row is skipped rather than trusted.
                fixture_codes = {resolve_team(vocabulary, row["home"]),
                                 resolve_team(vocabulary, row["away"])} - {None}
                roster_team = _player_team_code(con, player_teams, player_id)
                allowed = {str(code).upper() for code in fixture_codes}
                if fixture_codes and roster_team not in allowed:
                    summary["wrong_team_rows"] += 1
                    queue_unresolved(con, league, row, now, "wrong_team")
                    continue
            summary[upsert_prop(con, games[row["source_game_key"]], player_id, row, now)] += 1
        if written:
            nfl.audit_batch(con, written)
        if dry_run:
            con.rollback()
        else:
            con.commit()
    finally:
        con.close()

    summary["games"] = len(games)
    summary["players"] = len([p for p in players.values() if p is not None])
    summary["unresolved_players"] = len([p for p in players.values() if p is None])
    # A plain dict, so a key nobody incremented reads as 0 in the report rather than
    # raising: `**Counter()` drops absent keys, it does not default them.
    return {key: summary[key] for key in (
        "board_rows", "new", "refreshed", "games", "players", "unresolved_players",
        "unresolved_player_rows", "unknown_team", "unverifiable_fixture",
        "wrong_team_rows", "stale_archive")}


def team_vocabulary(con: sqlite3.Connection, league: str) -> Optional[Dict[str, str]]:
    """{how a publisher might spell a club: our canonical code}, or None if unknowable.

    Every league reads this from its own published list rather than from whoever
    happens to have a roster row: a real team with an empty roster is not an unknown team,
    and reading the vocabulary off `players` would have called it one. NFL's list is
    `nfl_schedule`, the league calendar we already store. MLS's is ESPN's conference
    standings, which publishes all 30 clubs with an abbreviation and a display name, at a
    cost of one cached request. MLB reads the 30 clubs already stored in durable
    scoreboard snapshots: each payload carries abbreviation and display name.

    None means "no published vocabulary here", and then nothing is refused on the strength
    of a check we could not make.
    """
    spec = LEAGUES[league]
    if spec["kind"] == "code":
        has_table = con.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='nfl_schedule'"
        ).fetchone()
        if not has_table:
            return None
        codes = {r[0] for r in con.execute("SELECT DISTINCT home_team FROM nfl_schedule")}
        codes |= {r[0] for r in con.execute("SELECT DISTINCT away_team FROM nfl_schedule")}
        codes.discard(None)
        if not codes:
            return None
        # Keys are normalized, values are the canonical code, the same shape the club
        # branch builds, so `resolve_team` has one lookup rule for both leagues.
        index = {normalize_name(code): code for code in codes}
        index.update({normalize_name(publisher): ours
                      for publisher, ours in spec["teams"].items() if ours in codes})
        return index

    if spec["kind"] == "scoreboard":
        return _scoreboard_team_vocabulary(con, league, spec["team_count"])

    if spec["kind"] == "fixture_scoreboard":
        return _fixture_scoreboard_team_vocabulary(
            con, league, spec.get("aliases") or {})

    if spec["kind"] == "cross_club":
        return _lcup_team_vocabulary(
            con, spec["mls_team_count"], spec["ligamx_team_count"])

    import espn_client as espn
    try:
        standings = espn.mls_conference_standings()
    except Exception as exc:
        # A refusal is not a vocabulary. This used to say "so check nothing" and return
        # None, which skipped the team check and admitted every fixture the relay
        # published. Now existing fixtures still refresh and NEW ones are refused, so an
        # ESPN outage costs us new games rather than wrong ones.
        print("  club vocabulary unavailable ({}: {}); existing fixtures still refresh, "
              "NEW fixtures are refused this run".format(type(exc).__name__, exc))
        return None
    index = {}
    for group in standings.get("groups") or []:
        for club in group.get("rows") or []:
            code, name = club.get("abbrev"), club.get("name")
            if not code or not name:
                continue
            index[normalize_name(code)] = code
            index[_squash(normalize_name(code))] = code
            for spelling in _club_spellings(name):
                index[spelling] = code
                index[_squash(spelling)] = code
    for spelling, code in (spec.get("aliases") or {}).items():
        index[spelling] = code
        index[_squash(spelling)] = code
    return index or None


def _fixture_scoreboard_team_vocabulary(
    con: sqlite3.Connection, league: str, aliases: Dict[str, str]
) -> TeamVocabulary:
    """Team names and codes from the durable fixtures this database can prove."""
    has_table = con.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='scoreboard_snapshots'"
    ).fetchone()
    if not has_table:
        raise TeamVocabularyError(
            "scoreboard_snapshots is required for {} fixture identity".format(league))

    index, display_names = {}, {}
    for stored in con.execute(
        "SELECT payload FROM scoreboard_snapshots WHERE LOWER(league)=?", (league,)
    ):
        try:
            payload = json.loads(stored[0])
        except (TypeError, ValueError):
            raise TeamVocabularyError(
                "malformed {} scoreboard snapshot payload".format(league))
        for side in ("home", "away"):
            team = payload.get(side) or {}
            code = str(team.get("abbrev") or "").strip().upper()
            name = str(team.get("name") or "").strip()
            nickname = str(team.get("nickname") or "").strip()
            if not code or not name:
                continue
            # Canonical where the directory knows the code (ESPN flips abbrevs
            # mid-season: Jacksonville State JVST -> JXST on 2026-09-19), raw where it
            # does not. The NCAAF scoreboard legitimately includes an FCS opponent
            # beside an FBS club (today: NDSU and Sacramento State).  Those codes are
            # outside the group-80 FBS directory by definition, but the published
            # fixture is still authoritative.  Accept the scoreboard's code for
            # fixture identity; player resolution remains restricted to our NCAAF
            # spine and therefore fails closed for an opponent we do not cover.
            try:
                code = normalize_team_code(league, code)
            except UnknownTeamCode:
                pass
            prior = display_names.get(code)
            if prior is not None and prior != name:
                raise TeamVocabularyError(
                    "{} code {} has conflicting names: {!r}, {!r}".format(
                        league, code, prior, name))
            display_names[code] = name
            spellings = {code, name}
            if nickname and normalize_name(name).endswith(normalize_name(nickname)):
                school = normalize_name(name)[:-len(normalize_name(nickname))].strip()
                if school:
                    spellings.add(school)
            for spelling in spellings:
                key = normalize_name(spelling)
                index[key] = code
                index[_squash(key)] = code

    if not display_names:
        raise TeamVocabularyError(
            "{} scoreboard vocabulary is empty".format(league))
    for spelling, code in aliases.items():
        if code not in display_names:
            # The stored scoreboard has not covered this club yet. A code inside the
            # league's canonical directory is still provably in-league, so a
            # hand-recorded spelling may map to it; anything else stays unmapped
            # rather than admitting a club no publisher proved.
            try:
                if normalize_team_code(league, code) != code:
                    continue
            except UnknownTeamCode:
                continue
        key = normalize_name(spelling)
        index[key] = code
        index[_squash(key)] = code
    return TeamVocabulary(index, display_names)


def _fixture_code(league: str, raw) -> str:
    """A scoreboard abbreviation in the same space the vocabulary resolves to.

    Canonical where team_codes knows the spelling, raw where it does not (FCS
    opponents are deliberately outside the directory). Comparing both sides in one
    space is what makes a mid-season ESPN abbreviation flip (JVST -> JXST) a
    non-event instead of a fixture that matches nothing.
    """
    code = str(raw or "").strip().upper()
    if not code:
        return code
    try:
        return normalize_team_code(league, code)
    except UnknownTeamCode:
        return code


def _scheduled_fixture(
    con: sqlite3.Connection, league: str, row: Dict,
    vocabulary: Optional[Dict[str, str]],
) -> Dict[str, str]:
    """The one published fixture matching both teams and the exact kickoff."""
    home_code = resolve_team(vocabulary, row.get("home"))
    away_code = resolve_team(vocabulary, row.get("away"))
    matches = []
    for stored in con.execute(
        "SELECT payload FROM scoreboard_snapshots WHERE LOWER(league)=?", (league,)
    ):
        try:
            payload = json.loads(stored[0])
        except (TypeError, ValueError):
            raise TeamVocabularyError(
                "malformed {} scoreboard snapshot payload".format(league))
        home = payload.get("home") or {}
        away = payload.get("away") or {}
        if (_fixture_code(league, home.get("abbrev")),
                _fixture_code(league, away.get("abbrev"))) != (home_code, away_code):
            continue
        published_start = str(payload.get("date") or "")
        try:
            published_instant = dt.datetime.fromisoformat(
                published_start.replace("Z", "+00:00"))
            source_instant = dt.datetime.fromisoformat(
                str(row.get("start_time") or "").replace("Z", "+00:00"))
        except ValueError:
            continue
        if published_instant != source_instant:
            continue
        matches.append({
            "game_id": str(payload.get("game_id") or ""),
            "start_time": published_instant.isoformat().replace("+00:00", "Z"),
            "home": str(home.get("name") or ""),
            "away": str(away.get("name") or ""),
        })
    valid = [match for match in matches if all(match.values())]
    if len(valid) != 1:
        # A miss, not a raise (2026-10-05). The relay lists next weekend's NCAAF games
        # before our scoreboard publishes them; raising here aborted the whole multi-league
        # step from 12:05 on, so NHL and NBA, which run after NCAAF, never ran. The row is
        # counted as unverifiable_fixture and nothing is minted.
        print("  UNPUBLISHED fixture: {} {} @ {} at {} matched {} published games".format(
            league, row.get("away"), row.get("home"), row.get("start_time"), len(valid)))
        return None
    return valid[0]


def _scoreboard_team_vocabulary(
    con: sqlite3.Connection, league: str, expected_count: int
) -> TeamVocabulary:
    """Build a complete code/display vocabulary from durable scoreboard rows.

    Unlike the MLS branch this performs no request and has no permissive `None`
    fallback. An incomplete set cannot prove an unknown code is outside MLB, so
    the entire ingest fails closed before it can mint a parallel fixture.
    """
    has_table = con.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='scoreboard_snapshots'"
    ).fetchone()
    if not has_table:
        raise TeamVocabularyError("scoreboard_snapshots is required for MLB team identity")

    display_names = {}
    for stored in con.execute(
        "SELECT payload FROM scoreboard_snapshots WHERE LOWER(league)=?", (league,)
    ):
        try:
            payload = json.loads(stored[0])
        except (TypeError, ValueError):
            raise TeamVocabularyError("malformed MLB scoreboard snapshot payload")
        for side in ("home", "away"):
            team = payload.get(side) or {}
            raw_code = team.get("abbrev")
            display = str(team.get("name") or "").strip()
            if not raw_code or not display:
                continue
            try:
                code = normalize_team_code(league, raw_code)
            except UnknownTeamCode as exc:
                raise TeamVocabularyError(str(exc))
            prior = display_names.get(code)
            if prior is not None and prior != display:
                raise TeamVocabularyError(
                    "MLB code {} has conflicting display names: {!r}, {!r}".format(
                        code, prior, display))
            display_names[code] = display

    expected_codes = set(CANONICAL_TEAM_CODES.get(league, ()))
    resolved_codes = set(display_names)
    if (
        len(resolved_codes) != expected_count
        or resolved_codes != expected_codes
    ):
        raise TeamVocabularyError(
            "MLB scoreboard vocabulary is incomplete: resolved {}/{} clubs; "
            "missing={}, unexpected={}".format(
                len(resolved_codes), expected_count,
                sorted(expected_codes - resolved_codes),
                sorted(resolved_codes - expected_codes),
            )
        )

    index = {}
    for code, display in display_names.items():
        index[normalize_name(code)] = code
        index[normalize_name(display)] = code
    # These aliases are the repository's already-published cross-source code
    # vocabulary (for this archive, notably CWS -> CHW), not a new handwritten
    # list in the RotoWire path.
    for raw_code, code in TEAM_CODE_ALIASES.get(league, {}).items():
        if code in display_names:
            index[normalize_name(raw_code)] = code
    return TeamVocabulary(index, display_names)


def _lcup_team_vocabulary(
    con: sqlite3.Connection, expected_mls_count: int, expected_ligamx_count: int
) -> TeamVocabulary:
    """Build the MLS/Liga MX union while preserving each membership.

    The complete MLS population and every Leagues Cup opponent come from our
    durable scoreboard payloads. Existing ``lcup`` prop-game names may add a
    spelling only after joining to one of those published identities.
    """
    has_snapshots = con.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='scoreboard_snapshots'"
    ).fetchone()
    if not has_snapshots:
        raise TeamVocabularyError(
            "scoreboard_snapshots is required for Leagues Cup team identity")

    def published(league: str) -> Dict[str, Tuple[str, str]]:
        clubs = {}
        for stored in con.execute(
            "SELECT payload FROM scoreboard_snapshots WHERE LOWER(league)=?", (league,)
        ):
            try:
                payload = json.loads(stored[0])
            except (TypeError, ValueError):
                raise TeamVocabularyError(
                    "malformed {} scoreboard snapshot payload".format(league))
            for side in ("home", "away"):
                team = payload.get(side) or {}
                code = str(team.get("abbrev") or "").strip().upper()
                name = str(team.get("name") or "").strip()
                if not code or not name:
                    continue
                name_key = normalize_name(name)
                prior = clubs.get(name_key)
                if prior is not None and prior[0] != code:
                    raise TeamVocabularyError(
                        "{} name {!r} has conflicting codes: {}, {}".format(
                            league, name, prior[0], code))
                clubs[name_key] = (code, name)
        return clubs

    mls = published("mls")
    if len(mls) != expected_mls_count:
        raise TeamVocabularyError(
            "MLS scoreboard vocabulary is incomplete: resolved {}/{} clubs".format(
                len(mls), expected_mls_count))
    tournament = published("lcup")
    if not tournament:
        raise TeamVocabularyError("Leagues Cup scoreboard vocabulary is empty")
    liga_mx = {key: value for key, value in tournament.items() if key not in mls}
    if len(liga_mx) != expected_ligamx_count:
        raise TeamVocabularyError(
            "Liga MX Leagues Cup vocabulary is incomplete: resolved {}/{} clubs".format(
                len(liga_mx), expected_ligamx_count))

    index = {}
    display_names = {}
    memberships = {"mls": set(), "ligamx": set()}
    code_identities = collections.defaultdict(set)
    for membership, clubs in (("mls", mls), ("ligamx", liga_mx)):
        for code, name in clubs.values():
            identity = "{}:{}".format(membership, code)
            memberships[membership].add(identity)
            display_names[identity] = name
            code_identities[normalize_name(code)].add(identity)
            for spelling in _club_spellings(name):
                index[spelling] = identity
                index[_squash(spelling)] = identity
    # A raw abbreviation is accepted only when it names one identity in the
    # union. `ATL` is deliberately absent: ESPN publishes it for both Atlanta
    # United and Atlante, so resolving that string would be a guess.
    for code, identities in code_identities.items():
        if len(identities) == 1:
            index[code] = next(iter(identities))
    # Reuse the reviewed MLS cross-publisher spellings without adding Liga MX
    # identities to the MLS vocabulary itself.
    for spelling, code in LEAGUES["mls"].get("aliases", {}).items():
        identity = "mls:{}".format(code)
        if identity in memberships["mls"]:
            key = normalize_name(spelling)
            index[key] = identity
            index[_squash(key)] = identity

    has_prop_games = con.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='prop_games'"
    ).fetchone()
    if has_prop_games:
        for home, away in con.execute(
            "SELECT home,away FROM prop_games WHERE LOWER(league)='lcup'"
        ):
            for raw in (home, away):
                if not raw:
                    continue
                code = resolve_team(index, raw)
                if not code:
                    raise TeamVocabularyError(
                        "stored Leagues Cup club is outside published vocabulary: {!r}".format(raw))
                key = normalize_name(raw)
                index[key] = code
                index[_squash(key)] = code

    return TeamVocabulary(
        index,
        display_names,
        memberships=memberships,
    )


def _club_spellings(name: str) -> List[str]:
    """A display name plus optional published Club/FC/SC decoration.

    The relay says "Chicago Fire" and "Atlanta United" where ESPN says "Chicago Fire FC"
    and "Atlanta United FC", and says "Vancouver Whitecaps FC" where ESPN drops it. The
    suffix is decoration on both sides, so both spellings point at the same club. Liga MX
    has the same boundary spelling in the other direction: ESPN says ``Necaxa`` while the
    relay says ``Club Necaxa``.
    """
    base = normalize_name(name)
    out = [base]
    parts = base.split()
    if len(parts) > 1 and parts[0] == "club":
        out.append(" ".join(parts[1:]))
    else:
        out.append("club {}".format(base))
    if len(parts) > 1 and parts[-1] in {"fc", "sc", "cf"}:
        out.append(" ".join(parts[:-1]))
    else:
        out.extend(["{} {}".format(base, suffix) for suffix in ("fc", "sc")])
    # A LEADING decoration, not just trailing. ESPN's Leagues Cup scoreboard says
    # `Monterrey`; the watcher's stored fixture (from Bovada) says `CF Monterrey`.
    # The existing suffix logic never matched it -- `cf` there is a trailing token
    # this function already strips, but here it's the first word, so `resolve_team`
    # returned None and the watcher's 15-min poll raised TeamVocabularyError on
    # every run from 2026-08-25T17:02 onward. Same shape as the `club` prefix two
    # lines up; `cf` gets the same two-way handling.
    if len(parts) > 1 and parts[0] == "cf":
        out.append(" ".join(parts[1:]))
    else:
        out.append("cf {}".format(base))
    return out


def resolve_team(vocabulary: Optional[Dict[str, str]], raw: Optional[str]) -> Optional[str]:
    """The canonical code for one spelling, or None if it is not this league's."""
    if not raw:
        return None
    if vocabulary is None:
        return raw
    key = normalize_name(raw)
    for candidate in (key, _squash(key)):
        if candidate in vocabulary:
            return vocabulary[candidate]
    parts = key.split()
    if len(parts) > 1 and parts[-1] in {"fc", "sc", "cf"}:
        base = " ".join(parts[:-1])
        for candidate in (base, _squash(base)):
            if candidate in vocabulary:
                return vocabulary[candidate]
    return None


def _squash(key: str) -> str:
    """`d c united` and `dc united` are the same club.

    Punctuation folding turns ESPN's `D.C. United` into `d c united` and our own stored
    `DC United` into `dc united`, and comparing those two as written minted a second
    fixture for a game we already had.
    """
    return key.replace(" ", "")


def _fixture_is_known(
    league: str, row: Dict, vocabulary: Optional[Dict[str, str]]
) -> bool:
    """Both clubs resolve; a tournament must cross its two member leagues."""
    home = resolve_team(vocabulary, row["home"])
    away = resolve_team(vocabulary, row["away"])
    if not home or not away:
        return False
    if LEAGUES[league]["kind"] != "cross_club":
        return True
    memberships = getattr(vocabulary, "memberships", {})
    mls = memberships.get("mls", set())
    liga_mx = memberships.get("ligamx", set())
    return ((home in mls and away in liga_mx)
            or (home in liga_mx and away in mls))


def _roster_league(
    league: str, row: Dict, vocabulary: Optional[Dict[str, str]]
) -> str:
    """Return the canonical player spine allowed to own this tournament player."""
    if LEAGUES[league]["kind"] != "cross_club":
        return league
    code = resolve_team(vocabulary, row.get("team"))
    memberships = getattr(vocabulary, "memberships", {})
    if code in memberships.get("mls", set()):
        return "mls"
    if code in memberships.get("ligamx", set()):
        # There IS a Liga MX player spine as of 2026-08-25 (ESPN soccer/mex.1,
        # 558 players across 18 clubs, filed under league='ligamx'). Before it
        # existed this branch returned `league`, which reads `players WHERE
        # league='lcup'` -- a table that has always held zero rows -- so every
        # Liga MX athlete queued as `not_in_spine` and half of each fixture's
        # props never reached the board. Routing to the club's own league is
        # what makes the tournament resolvable from BOTH sides without
        # widening `mls`, which is still the defect this route exists to avoid.
        return "ligamx"
    # A club in neither membership fails closed: the same Soccer bucket also
    # carries EPL, Serie A, La Liga and Segunda.
    return league


def load_archive(date_str: str) -> Dict:
    matches = sorted(glob.glob(os.path.join(
        archive.ARCHIVE_DIR, "rotowire-{}.json*".format(date_str))))
    if not matches:
        raise SystemExit("no archived payload for {} in {}".format(date_str, archive.ARCHIVE_DIR))
    path = matches[0]
    opener = gzip.open if path.endswith(".gz") else open
    with opener(path, "rt") as handle:
        return json.load(handle)


def load_archive_file(path: str) -> Dict:
    absolute = os.path.abspath(path)
    if not os.path.isfile(absolute):
        raise SystemExit("archived payload does not exist: {}".format(absolute))
    opener = gzip.open if absolute.endswith(".gz") else open
    with opener(absolute, "rt") as handle:
        return json.load(handle)


def ingest_payload(payload: Dict, league: str, dry_run: bool = False,
                   captured_at: Optional[str] = None) -> int:
    """Parse and publish one league from an already-fetched relay payload."""
    rows, report = parse(payload, league)
    counts = report["counts"]
    # The sport label, not the league: "Soccer" is MLS plus four European competitions,
    # and reporting 183 of them as "MLS props" would overstate our coverage five ways.
    print("Source: {} {} props, {} of them Game category, {} Season (no fixture, not "
          "ingested).".format(counts["sport_props"], LEAGUES[league]["sport"],
                              counts["game_props"], counts["season_props"]))

    for (market_id, name), n in sorted(report["unmapped_markets"].items(),
                                       key=lambda kv: -kv[1]):
        print("  UNMAPPED market {} '{}': {} props not ingested".format(market_id, name, n))
    for market_id, (was, now_name) in report["renamed_markets"].items():
        print("  RENAMED market {}: we mapped '{}', the relay now says '{}'. Refusing "
              "until the vocabulary is reviewed.".format(market_id, was, now_name))
    for reason in ("not_a_single_player", "entity_missing", "event_missing"):
        if counts[reason]:
            print("  {}: {} props skipped".format(reason, counts[reason]))

    summary = ingest(rows, league, dry_run=dry_run, captured_at=captured_at)
    print("Ingest: {new} new, {refreshed} refreshed across {games} games and {players} "
          "players; {unresolved_players} players queued ({unresolved_player_rows} rows)."
          .format(**summary))
    if summary["stale_archive"]:
        print("  {} archived rows were older than stored live rows; newer odds retained."
              .format(summary["stale_archive"]))
    if summary["unknown_team"]:
        # For a club league this is the competition filter doing its job, not a defect:
        # a fixture whose clubs are not in this league is another league's fixture.
        kind = LEAGUES[league]["kind"]
        label = (
            "rows under this sport label but not in this league" if kind == "club"
            else "rows not proven to be an MLS-vs-Liga MX fixture" if kind == "cross_club"
            else "rows on a team code the league does not publish"
        )
        print("  {} {}.".format(summary["unknown_team"], label))
    for (market_id, name), line_count in report["unsupported_markets"].items():
        print(f"  UNSUPPORTED provider=rotowire league=nfl id={market_id} "
              f"name={name!r} affected_lines={line_count}")
    for (reason, market_id, name), line_count in report["nfl_market_alerts"].items():
        print(f"  {reason} provider=rotowire league=nfl id={market_id} "
              f"name={name!r} affected_lines={line_count}")
    if report["nfl_market_alerts"]:
        return 4  # Provider runner escalates market drift even if another provider succeeds.
    if dry_run:
        print("dry run -- nothing written.")
        return 0
    # A board with rows we correctly REJECTED is not a failure. `game_props`
    # counts the SPORT label, and RotoWire files MLS under a `Soccer` label it
    # shares with La Liga, Serie A, Ligue 1 and the Premier League. On a day
    # with no MLS fixtures the whole soccer board is another competition's, the
    # membership filter rejects all of it, and this used to exit 2 and take the
    # systemd unit down with it.
    #
    # Measured 2026-08-24: ESPN reports 0 MLS matches that day, the relay's
    # soccer board is Osasuna/Bologna/Real Madrid/Chelsea, and every row is
    # correctly rejected. Replayed against 08-22 (13 matches) the same code
    # ingests 90 props across 9 games, so nothing about MLS is broken.
    #
    # The real failure is rows that PASSED the league filter and still wrote
    # nothing. That is what this now checks.
    # Both values are expanded book/side rows. `counts["game_props"]` is source
    # prop objects and cannot be subtracted from `unknown_team` without making a
    # multi-book board look negative.
    considered = summary["board_rows"] - summary["unknown_team"]
    if considered > 0 and not (summary["new"] + summary["refreshed"]):
        print("ERROR: {} {} rows passed the league filter and none ingested."
              .format(considered, league))
        return 2
    if counts["game_props"] and considered <= 0:
        print("  no {} fixtures on this board; every row belonged to another "
              "competition. Not an error.".format(league))
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("league", nargs="+", choices=sorted(LEAGUES))
    parser.add_argument("--dry-run", action="store_true",
                        help="parse and resolve, write nothing")
    parser.add_argument("--from-archive", metavar="YYYY-MM-DD",
                        help="read an archived payload instead of making a request")
    parser.add_argument("--archive-file", metavar="PATH",
                        help="read this exact archived payload instead of making a request")
    args = parser.parse_args(argv)

    if args.from_archive and args.archive_file:
        parser.error("--from-archive and --archive-file are mutually exclusive")
    captured_at = None
    if args.archive_file:
        payload = load_archive_file(args.archive_file)
        archive_path = os.path.abspath(args.archive_file)
        captured_at = dt.datetime.fromtimestamp(
            os.path.getmtime(archive_path), dt.timezone.utc).isoformat()
        print("Reading the archived payload {} captured at {}.".format(
            archive_path, captured_at))
    elif args.from_archive:
        payload = load_archive(args.from_archive)
        print("Reading the archived payload for {}.".format(args.from_archive))
    else:
        payload, _ = archive.fetch()
        print("Fetched the RotoWire relay once for {}.".format(
            ", ".join(args.league)))

    result = 0
    for league in args.league:
        print("--- {} ---".format(league))
        result = max(result, ingest_payload(
            payload, league, dry_run=args.dry_run, captured_at=captured_at))
    return result


if __name__ == "__main__":
    sys.exit(main())
