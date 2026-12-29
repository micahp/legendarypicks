"""ingest_nfl_weekly_stats.py -- per-game NFL logs COPIED from nflverse's
maintained weekly box score, instead of re-derived from play-by-play.

Why this exists
---------------
`ingest_nfl_pbp_logs.py` aggregates 372-column play-by-play into per-player-game
lines. Its docstring justified that with "nflverse's pre-built weekly summary
404s for 2025". That is false: the release was renamed `player_stats` ->
`stats_player`, and both 2024 and 2025 return 200. The derivation was built on a
premise nobody rechecked.

The cost of re-deriving was eight defects found in one week, every one of them a
bug in a reimplementation of arithmetic nflverse already publishes correctly:
sacks counted as pass attempts, two-point plays counted as attempts and targets,
lateral receiving and rushing yards dropped, EPA summing `no_play`/`field_goal`
rows, a dropbacks regression, and -- in the hand-rolled `fpts()` -- fumbles lost
never subtracted (184 rows), two-point conversions never added (83), and
special-teams touchdowns never credited (15).

Every field the pbp rollup produces is present in the weekly artifact, including
`passing_epa` and `passing_cpoe`. Snap counts and Next Gen metrics already come
from their own ingests (`ingest_nfl_snap_counts.py`,
`ingest_nfl_ngs_receiving.py`) and are untouched here.

Scope of v1, deliberately narrow
--------------------------------
Emits the SAME row set as the pbp rollup -- players with offensive involvement --
so the swap can be diffed row-for-row against the ingest it replaces. The
artifact also carries defensive and kicking lines (19,399 identity-bearing
player-weeks for 2025 against the rollup's 5,377). The artifact has 22
additional all-zero rows with no player id/name/position; those are source
placeholders, not player logs, and are rejected. Expansion is behind
`--all-positions`.

Retention of raw plays (`nfl_pbp`) stays with the pbp ingest. That table is
genuinely additive for future play-level work; it is only the ROLLUP half this
replaces.

Usage: python3 ingest_nfl_weekly_stats.py [--year 2025] [--dry-run]
"""
import argparse
import hashlib
import json
import os
import sqlite3
import time
import sys
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ingest_nfl_logs import ensure_table  # noqa: E402
from team_codes import normalize

DB = os.environ.get("LP_DB_PATH") or os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "data", "picks.db")

SOURCE = "nflverse_weekly"
CACHE_MAX_AGE_S = 6 * 3600
# nflverse's player crosswalk (gsis_id, espn_id, ...). On 10-05 players.nfl_gsis_id held
# ESB ids (Elias, register column esb_id, e.g. Zachariah Branch's 'BRA531428') for rookies,
# so a gsis-only join left 186 2026 players (498 rows: Branch, Jeremiyah Love, Kenyon Sadiq)
# with no player_id. Repaired 2026-10-20 (backend/scripts/nfl_identity_repair.py; the ESB ids now
# live in player_source_ids as source 'esb'). 3-letter+6-digit values that remain are real
# GSIS ids of historic players. gsis -> espn_id -> players.espn_id still bridges by ID, as
# ingest_nfl_depth_charts does, for any player whose GSIS the column lacks.
PLAYERS_URL = ("https://github.com/nflverse/nflverse-data/releases/download/"
               "players/players.parquet")
URL = ("https://github.com/nflverse/nflverse-data/releases/download/"
       "stats_player/stats_player_week_{year}.parquet")

# our key <- official column. The whole point of this module: a mapping, not a
# computation. Anything that needs arithmetic belongs upstream, in nflverse.
_MAP = {
    "att": "attempts",
    "cmp": "completions",
    "pass_yds": "passing_yards",
    "pass_td": "passing_tds",
    "intc": "passing_interceptions",
    "air_yds": "passing_air_yards",
    "pass_epa": "passing_epa",
    "cpoe": "passing_cpoe",
    "carries": "carries",
    "rush_yds": "rushing_yards",
    "rush_td": "rushing_tds",
    "targets": "targets",
    "target_share": "target_share",
    # 2026-10-05: the share family beside target_share, for the per-team share table.
    "air_yards_share": "air_yards_share",
    "wopr": "wopr",
    "rec_air_yds": "receiving_air_yards",
    "rec": "receptions",
    "rec_yds": "receiving_yards",
    "rec_td": "receiving_tds",
    "fpts": "fantasy_points",
    "fpts_ppr": "fantasy_points_ppr",
    # Kicker buckets — published verbatim, never re-derived
    "fg_made": "fg_made",
    "fg_att": "fg_att",
    "fg_missed": "fg_missed",
    "fg_blocked": "fg_blocked",
    "fg_long": "fg_long",
    "fg_pct": "fg_pct",
    "fg_made_0_19": "fg_made_0_19",
    "fg_made_20_29": "fg_made_20_29",
    "fg_made_30_39": "fg_made_30_39",
    "fg_made_40_49": "fg_made_40_49",
    "fg_made_50_59": "fg_made_50_59",
    "fg_made_60_": "fg_made_60_",
    "fg_missed_0_19": "fg_missed_0_19",
    "fg_missed_20_29": "fg_missed_20_29",
    "fg_missed_30_39": "fg_missed_30_39",
    "fg_missed_40_49": "fg_missed_40_49",
    "fg_missed_50_59": "fg_missed_50_59",
    "fg_missed_60_": "fg_missed_60_",
    "pat_made": "pat_made",
    "pat_att": "pat_att",
    "pat_missed": "pat_missed",
    "gwfg_made": "gwfg_made",
    "gwfg_att": "gwfg_att",
    # Sacks taken. Already fetched before today — it is in _NEEDED, and has been
    # since dropbacks needed it — but only ever added to `att` and thrown away.
    # Named `sacks_taken` rather than `sacks` because the D/ST log already
    # publishes `sacks`, meaning the opposite thing.
    "sacks_taken": "sacks_suffered",
    # The Misc block. Published verbatim and stored unsummed: `special_teams_tds`
    # and `fumble_recovery_tds` are the two that make up ESPN's Misc TD, and they
    # are disjoint in the artifact (0 rows carry both). Combining them is
    # presentation, and belongs in the router — this module is a mapping.
    #
    # `pt_return_tds` is deliberately NOT here. It lives in nflverse's punting
    # namespace and means punt-return TDs *allowed*: all 15 nonzero rows in 2025
    # are punters. Summing it into a Misc TD would credit a punter with a
    # touchdown he surrendered.
    "fum": "fumbles_total",
    "fum_lost": "fumbles_lost_total",
    "st_td": "special_teams_tds",
    "fum_rec_td": "fumble_recovery_tds",
    "pass_2pt": "passing_2pt_conversions",
    "rush_2pt": "rushing_2pt_conversions",
    "rec_2pt": "receiving_2pt_conversions",
    # Individual defence (2026-12-28). `def_sacks` keeps the published halves; it is not
    # named `sacks` because the D/ST log uses that for the whole unit. Tackles are the
    # three published parts: solo + with_ast + ast is the box score's total.
    "def_sacks": "def_sacks",
    "def_tkl_solo": "def_tackles_solo",
    "def_tkl_with_ast": "def_tackles_with_assist",
    "def_tkl_ast": "def_tackle_assists",
    "def_int": "def_interceptions",
    "def_td": "def_tds",
}

# Groups are emitted only when the player actually had that role, so a QB does
# not acquire a zero receiving line (the pbp ingest has a test for exactly this).
_PASS_KEYS = ("att", "cmp", "pass_yds", "pass_td", "intc", "air_yds",
              "pass_epa", "cpoe", "dropbacks", "sacks_taken")
_RUSH_KEYS = ("carries", "rush_yds", "rush_td")
_RECV_KEYS = ("targets", "rec", "rec_yds", "rec_td", "rec_air_yds")
# For a defender, and for anyone who made a defensive play: a receiver's tackle after an
# interception is real, but a receiver does not acquire a zero sack line.
_DEF_KEYS = ("def_sacks", "def_tkl_solo", "def_tkl_with_ast", "def_tkl_ast", "def_int", "def_td")
_DEF_GROUPS = ("DL", "LB", "DB")

# Preserve the publisher's numeric prop fields when a role group is omitted.
# In particular, a QB who only ran can have zero passing attempts. Keep these
# values separate so the profile's role-specific fields stay sparse.
_PROP_COMPONENTS = ("att", "cmp", "pass_td", "intc", "pass_yds",
                    "rush_yds", "rec_yds", "rush_td", "rec_td", "def_td")

# target_share is deliberately outside the gate above.  The gate asks "did this
# player have this role *this week*" and uses week volume as the proxy -- fine
# for counting stats, wrong for a share: a receiver who drew no targets in a
# game has a published target_share of 0.0, and dropping the key takes that week
# out of the season denominator, so one busy game becomes the season rate (Tom
# Kennedy read 14.8% against a published 2.5%).  The published artifact carries
# a non-null target_share on every row, so we write every row.
# These published zeros are measurements, not missing data.  They are useful
# only on the position-specific fields that render them, but dropping them here
# makes a zero-target/carry week look unknown in the per-game log and removes
# target-less weeks from season denominators.
_ALWAYS_KEYS = ("target_share", "air_yards_share", "wopr", "targets", "carries")

# Written on every row we emit, like _ALWAYS_KEYS and for a related reason: a
# fumble is not owned by a role. A quarterback, a returner and a receiver can all
# lose one, so gating these behind the pass/rush/recv groups would drop the event
# for exactly the player it did not otherwise belong to. They are also rare
# enough (1.3% of 2025 rows carry a lost fumble, 0.14% a misc TD) that the
# published zeros are what make an absent value distinguishable from a quiet one.
_MISC_KEYS = ("fum", "fum_lost", "st_td", "fum_rec_td",
              "pass_2pt", "rush_2pt", "rec_2pt")
_TWO_POINT_COLS = (
    "passing_2pt_conversions",
    "rushing_2pt_conversions",
    "receiving_2pt_conversions",
)

_KICK_KEYS = (
    "fg_made", "fg_att", "fg_missed", "fg_blocked", "fg_long", "fg_pct",
    "fg_made_0_19", "fg_made_20_29", "fg_made_30_39", "fg_made_40_49",
    "fg_made_50_59", "fg_made_60_",
    "fg_missed_0_19", "fg_missed_20_29", "fg_missed_30_39",
    "fg_missed_40_49", "fg_missed_50_59", "fg_missed_60_",
    "pat_made", "pat_att", "pat_missed",
    "gwfg_made", "gwfg_att",
)

# Replace both the canonical keys and the legacy nflverse names written by
# ingest_nfl_logs.py.  The 2024 DEV rows still carry those legacy aliases; they
# are box-score data, not snap/NGS enrichment, and must not survive the swap.
_OWNED = set(_MAP) | set(_MAP.values()) | {"dropbacks", "interceptions", "prop_components"} | set(_KICK_KEYS)

_NEEDED = sorted(set(_MAP.values()) | {
    "player_id", "player_display_name", "position", "position_group", "season", "week",
    "season_type", "game_id", "team", "opponent_team", "sacks_suffered",
} | set(_TWO_POINT_COLS) | set(_KICK_KEYS))


def fetch(year: int, cache_dir: str) -> str:
    """Download the artifact once and report its sha256.

    nflverse rewrites historical files in place -- the 2020 parquet was
    re-uploaded in 2025 -- so the digest is the only thing that makes a run
    reproducible. Print it; a pinned run should compare against a known value.
    """
    path = os.path.join(cache_dir, "stats_player_week_{}.parquet".format(year))
    # The current season's file is rewritten every week: a cache that never expires would
    # load week 1 forever once this runs daily (2026-10-05).
    if not os.path.exists(path) or time.time() - os.path.getmtime(path) > CACHE_MAX_AGE_S:
        urllib.request.urlretrieve(URL.format(year=year), path)
    with open(path, "rb") as fh:
        digest = hashlib.sha256(fh.read()).hexdigest()
    print("  artifact: {} ({} bytes)".format(os.path.basename(path),
                                             os.path.getsize(path)))
    print("  sha256  : {}".format(digest))
    return path


def _num(v):
    """Parquet nulls arrive as None or NaN; both mean 'absent', not zero."""
    if v is None or v != v:
        return None
    f = float(v)
    # Copy published precision.  Rounding each weekly share before a season AVG
    # moved user-visible target share by 0.1 percentage points for 23 players.
    return int(f) if f.is_integer() else f


def _assert_unique_weeks(table: dict) -> None:
    """Fail before writing if season types reuse a numeric week.

    player_game_logs uses ``game_no=str(week)`` as part of its natural key.  The
    current artifacts continue REG 1-18 into POST 19-22, but a future PRE/REG
    overlap would silently overwrite rows unless that empirical invariant is
    checked on every run.
    """
    season_types_by_week = {}
    for raw_week, raw_season_type in zip(table["week"], table["season_type"]):
        if raw_week is None or raw_season_type is None:
            raise RuntimeError("artifact has a null week or season_type")
        week = int(raw_week)
        season_type = str(raw_season_type).strip()
        if not season_type:
            raise RuntimeError("artifact has a blank season_type for week {}".format(week))
        season_types_by_week.setdefault(week, set()).add(season_type)

    collisions = {
        week: sorted(season_types)
        for week, season_types in season_types_by_week.items()
        if len(season_types) > 1
    }
    if collisions:
        detail = ", ".join(
            "week {} ({})".format(week, "/".join(season_types))
            for week, season_types in sorted(collisions.items())
        )
        raise RuntimeError(
            "artifact reuses game_no week values across season types: {}".format(detail)
        )


def build_rows(path: str, all_positions: bool = False):
    import pyarrow.parquet as pq

    have = set(pq.ParquetFile(path).schema.names)
    missing = [c for c in _NEEDED if c not in have]
    if missing:
        raise RuntimeError("artifact is missing expected columns: {}".format(missing))

    t = pq.read_table(path, columns=_NEEDED).to_pydict()
    _assert_unique_weeks(t)
    out = []
    seen_keys = {}
    for i in range(len(t["player_id"])):
        row = {c: t[c][i] for c in _NEEDED}
        # The 2025 artifact contains one all-zero, identity-free placeholder
        # per week. A NULL natural key bypasses SQLite uniqueness and duplicated
        # all 22 rows on every rerun. No stable player means no player log.
        if not row["player_id"]:
            continue
        att = _num(row["attempts"]) or 0
        sac = _num(row["sacks_suffered"]) or 0
        car = _num(row["carries"]) or 0
        tgt = _num(row["targets"]) or 0
        # A post-catch lateral is credited to the player who ends the play with
        # receiving yards and any touchdown but no target and no reception, so
        # target volume cannot gate the receiving fields or those yards vanish.
        rec_yds = _num(row["receiving_yards"]) or 0
        rec_td = _num(row["receiving_tds"]) or 0
        converted_two_point = any(_num(row[key]) for key in _TWO_POINT_COLS)
        if not all_positions and not (
            att or sac or car or tgt or rec_yds or rec_td or converted_two_point
        ):
            continue

        week = int(row["week"])
        natural_key = (str(row["player_id"]), week)
        if natural_key in seen_keys:
            raise RuntimeError(
                "artifact has duplicate player/week key {} week {} (games {} and {})"
                .format(
                    natural_key[0],
                    week,
                    seen_keys[natural_key],
                    row["game_id"],
                )
            )
        seen_keys[natural_key] = row["game_id"]

        stats = {}
        # A kicker is anyone who attempted a field goal or PAT, or who holds the job: a
        # kicker who played and was never sent out to kick made zero.
        fg_att = _num(row["fg_att"]) or 0
        pat_att_val = _num(row["pat_att"]) or 0
        is_kicker = bool(fg_att or pat_att_val or row["position"] == "K")
        is_defender = (row["position_group"] in _DEF_GROUPS
                       or any(_num(row[_MAP[k]]) for k in _DEF_KEYS))
        groups = ((_PASS_KEYS, att or sac), (_RUSH_KEYS, car),
                  (_RECV_KEYS, tgt or rec_yds or rec_td), (_KICK_KEYS, is_kicker),
                  (_DEF_KEYS, is_defender))
        for keys, active in groups:
            if not active:
                continue
            for k in keys:
                if k == "dropbacks":
                    # verified equal to attempts + sacks_suffered against the
                    # artifact; the only derived value kept, because nflverse
                    # publishes no dropback column.
                    stats[k] = att + sac
                    continue
                v = _num(row[_MAP[k]])
                if v is not None:
                    stats[k] = v
        for k in ("fpts", "fpts_ppr") + _ALWAYS_KEYS + _MISC_KEYS:
            v = _num(row[_MAP[k]])
            if v is not None:
                stats[k] = v
        if not stats:
            continue
        if all_positions:
            stats["prop_components"] = {
                k: v for k in _PROP_COMPONENTS if (v := _num(row[_MAP[k]])) is not None
            }
        out.append({
            "gsis": row["player_id"],
            "week": week,
            "game_id": row["game_id"],
            "team": normalize("nfl", row["team"]),
            "opponent": normalize("nfl", row["opponent_team"]),
            "position": row["position"],
            "season_type": row["season_type"],
            "stats": stats,
        })
    return out


def fetch_gsis_to_espn(cache_dir: str) -> dict:
    """{gsis_id: espn_id} from nflverse's player crosswalk; {} when unavailable."""
    path = os.path.join(cache_dir, "nflverse_players.parquet")
    try:
        if not os.path.exists(path) or time.time() - os.path.getmtime(path) > CACHE_MAX_AGE_S:
            urllib.request.urlretrieve(PLAYERS_URL, path)
        import pyarrow.parquet as pq
        table = pq.read_table(path, columns=["gsis_id", "espn_id"]).to_pydict()
    except Exception as exc:  # noqa: BLE001 -- the gsis join still runs; say so
        print("  crosswalk unavailable ({}); resolving by gsis only".format(exc))
        return {}
    out = {}
    for gsis, espn in zip(table["gsis_id"], table["espn_id"]):
        if gsis and espn is not None and str(espn).strip():
            out[str(gsis)] = str(int(float(espn))) if str(espn).replace(".", "", 1).isdigit() else str(espn)
    return out


def published_game_dates(con: sqlite3.Connection, year: int, rows) -> dict:
    """Return nflverse game id -> published date from ``nfl_schedule``.

    The weekly stats artifact deliberately has no date column. The matching
    nflverse games artifact does, under the same native game id, so refusing an
    incomplete join is safer than writing another generation of undated logs.
    """
    exists = con.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='nfl_schedule'"
    ).fetchone()
    if not exists:
        raise RuntimeError(
            "nfl_schedule is required before NFL weekly stats can publish game_date"
        )
    required = {str(row["game_id"]) for row in rows if row.get("game_id")}
    dates = {
        str(game_id): str(gameday)
        for game_id, gameday in con.execute(
            "SELECT game_id,gameday FROM nfl_schedule WHERE season=?",
            (year,),
        )
        if game_id and gameday
    }
    missing = sorted(required - set(dates))
    if missing:
        preview = ", ".join(missing[:5])
        raise RuntimeError(
            "nfl_schedule has no published game date for {} of {} weekly games: {}{}"
            .format(
                len(missing), len(required), preview,
                " ..." if len(missing) > 5 else "",
            )
        )
    return dates


def upsert_rows(con: sqlite3.Connection, year: int, rows, gsis_to_espn=None) -> tuple:
    """Write canonical weekly rows while preserving other ingests' enrichment."""
    con.row_factory = sqlite3.Row
    ensure_table(con)
    game_dates = published_game_dates(con, year, rows)

    gsis_to_player = {
        r["nfl_gsis_id"]: r["id"]
        for r in con.execute(
            "SELECT id, nfl_gsis_id FROM players WHERE league='nfl' "
            "AND nfl_gsis_id IS NOT NULL AND nfl_gsis_id != ''")
    }
    # An espn_id shared by two spine rows resolves to neither.
    espn_rows = {}
    for r in con.execute("SELECT id, espn_id FROM players WHERE league='nfl' "
                         "AND espn_id IS NOT NULL AND espn_id != ''"):
        espn_rows.setdefault(str(r["espn_id"]), set()).add(r["id"])
    espn_to_player = {e: next(iter(ids)) for e, ids in espn_rows.items() if len(ids) == 1}
    gsis_to_espn = gsis_to_espn or {}

    def resolve(gsis):
        return gsis_to_player.get(gsis) or espn_to_player.get(gsis_to_espn.get(gsis))
    existing = {}
    for r in con.execute(
        "SELECT source_player_key, game_no, stats FROM player_game_logs "
        "WHERE league='nfl' AND season=? AND source_player_key IS NOT NULL "
        "AND game_no IS NOT NULL", (year,)
    ):
        try:
            prior = json.loads(r["stats"])
        except (TypeError, ValueError) as exc:
            raise RuntimeError(
                "invalid NFL stats JSON for source_player_key={} game_no={}".format(
                    r["source_player_key"], r["game_no"])
            ) from exc
        if not isinstance(prior, dict):
            raise RuntimeError(
                "NFL stats must be an object for source_player_key={} game_no={}".format(
                    r["source_player_key"], r["game_no"])
            )
        existing[(r["source_player_key"], r["game_no"])] = prior

    # Retire identity-free rows written by older versions. They cannot belong
    # to a player and their NULL natural key made every rerun non-idempotent.
    con.execute(
        """DELETE FROM player_game_logs
           WHERE league='nfl' AND season=? AND source=?
             AND source_player_key IS NULL""",
        (year, SOURCE),
    )

    written = preserved_rows = 0
    for row in rows:
        game_no = str(row["week"])
        prior = existing.get((row["gsis"], game_no), {})
        # Snap counts and Next Gen metrics belong to other ingests -- carry them
        # through untouched. Box-score keys in either vocabulary are replaced.
        keep = {key: value for key, value in prior.items() if key not in _OWNED}
        if keep:
            preserved_rows += 1
        stats = dict(keep)
        stats.update(row["stats"])
        con.execute(
            """INSERT INTO player_game_logs
               (player_id, league, season, game_no, game_id, game_date, game_type, team, opponent,
                stats, source, source_player_key)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
               ON CONFLICT(league, source_player_key, season, game_no) DO UPDATE SET
                 player_id=COALESCE(excluded.player_id, player_game_logs.player_id),
                 game_id=excluded.game_id,
                 game_date=excluded.game_date,
                 game_type=excluded.game_type,
                 team=excluded.team,
                 opponent=excluded.opponent,
                 stats=excluded.stats,
                 source=excluded.source""",
            (resolve(row["gsis"]), "nfl", year, game_no,
             row["game_id"], game_dates[str(row["game_id"])],
             row.get("season_type"), row["team"], row["opponent"],
             json.dumps(stats),
             SOURCE, row["gsis"]))
        written += 1

    con.commit()
    return written, preserved_rows


def add_missing_keys(con: sqlite3.Connection, year: int, rows) -> tuple:
    """Give stored rows the published fields they lack, and change nothing they hold.

    For seasons loaded before a field was mapped. Unlike upsert_rows it never replaces a
    stored value, so a publisher's later revision of an old season cannot move a number
    that something else already used. A stored row with no game_id also gets its game, date
    and opponent: prod's 2024 rows had none, so their games charted without a date.
    Returns (rows changed, artifact rows with no stored row).
    """
    unlinked = {i for i, in con.execute(
        "SELECT id FROM player_game_logs WHERE league='nfl' AND season=? AND game_id IS NULL", (year,))}
    dates = published_game_dates(con, year, rows) if unlinked else {}
    links = []
    stored = {(k, w): (i, s) for i, k, w, s in con.execute(
        "SELECT id, source_player_key, game_no, stats FROM player_game_logs "
        "WHERE league='nfl' AND season=? AND source_player_key IS NOT NULL", (year,))}
    updates, absent = [], 0
    for row in rows:
        hit = stored.get((row["gsis"], str(row["week"])))
        if hit is None:
            absent += 1
            continue
        if hit[0] in unlinked:
            links.append((row["game_id"], dates[str(row["game_id"])], row["season_type"],
                          row["team"], row["opponent"], hit[0]))
        old = json.loads(hit[1])
        merged = dict(row["stats"])
        merged.update(old)
        components = row["stats"].get("prop_components")
        existing_components = old.get("prop_components")
        if isinstance(components, dict) and isinstance(existing_components, dict):
            merged["prop_components"] = {**components, **existing_components}
        if merged != old:
            updates.append((json.dumps(merged), hit[0]))
    with con:
        con.executemany("UPDATE player_game_logs SET stats=? WHERE id=?", updates)
        con.executemany(
            "UPDATE player_game_logs SET game_id=?, game_date=COALESCE(NULLIF(game_date,''),?), "
            "game_type=COALESCE(game_type,?), team=COALESCE(team,?), opponent=COALESCE(opponent,?) "
            "WHERE id=?", links)
    return len(updates), absent


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--year", type=int, default=2025)
    ap.add_argument("--dry-run", action="store_true",
                    help="build and report, write nothing")
    ap.add_argument("--all-positions", action="store_true",
                    help="include defensive and kicking lines (row-set expansion)")
    ap.add_argument("--add-missing-keys", action="store_true",
                    help="backfill: add fields stored rows lack; never change a stored value or insert a row")
    ap.add_argument("--cache-dir", default="/tmp")
    args = ap.parse_args()

    print("nflverse weekly box score -> player_game_logs  (year={})".format(args.year))
    path = fetch(args.year, args.cache_dir)
    rows = build_rows(path, args.all_positions)
    print("  built {} player-game rows".format(len(rows)))
    if args.dry_run:
        print("  dry run: nothing written")
        return

    con = sqlite3.connect(DB, timeout=120)
    if args.add_missing_keys:
        changed, absent = add_missing_keys(con, args.year, rows)
        con.close()
        print("  added fields to {} stored rows; {} published rows have no stored row".format(changed, absent))
        return
    written, preserved_rows = upsert_rows(con, args.year, rows, fetch_gsis_to_espn(args.cache_dir))
    con.close()
    print("  wrote {} rows ({} carried forward snap/NGS keys)".format(
        written, preserved_rows))


if __name__ == "__main__":
    main()
