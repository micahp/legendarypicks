#!/usr/bin/env python3
"""Replay one complete past NBA week through the weekly lineup contest, from archived ESPN summaries.

This is the acceptance harness for entries, stats, scoring, leaderboard and finalization. It drives the
same functions the API routes call, against a throwaway SQLite database, on a pinned clock that moves
through the week. The ESPN data is the real `/summary` payload for each game, read from a directory of
archived JSON files (sportsdataverse/hoopR-data `nba/json/raw/<event>.json`) instead of the network.

What the archive cannot give is an in-progress box score: it holds each game's final summary only. So a
read during a game returns the real header with status "in progress" and no box; lineups with a player in
that game show "stats missing" and ranks are withheld until the final read, exactly as production would
behave if ESPN served no box. Reads after a game's end return the archived final summary.

    python tools/replay_nba_weekly_week.py build  --summaries DIR --monday 2023-03-20 --db /tmp/replay.db
    python tools/replay_nba_weekly_week.py run    --summaries DIR --db /tmp/replay.db --until 2023-03-23T16:00:00Z
    python tools/replay_nba_weekly_week.py report --summaries DIR --db /tmp/replay.db --out report.json

`build` seeds nba_schedule (ESPN event id as the game id), players (with ESPN ids) and one published roster
snapshot from the players listed on the week's boxes. `run` submits the test entries at the start and
processes summary reads every READ_EVERY up to --until (resumable). `report` reconciles every scored
player-game against the raw box and play-by-play, and every team against its final score.
"""
from __future__ import annotations

import argparse
import collections
import glob
import json
import os
import sqlite3
import sys
from datetime import date, datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import ingest_nba_schedule  # noqa: E402
import nba_weekly_entries as entries  # noqa: E402
import nba_weekly_stats as stats  # noqa: E402
from nba_weekly_lineups import weekly_window  # noqa: E402
from roster_membership import create_roster_schema  # noqa: E402
from routers.nba_weekly_lineups import build_pool  # noqa: E402
from team_codes import normalize  # noqa: E402

READ_EVERY = timedelta(minutes=30)
GAME_LENGTH = timedelta(hours=2, minutes=40)
SUBMIT_AT = "16:00:00Z"  # Monday noon ET (EDT in March), before the first tip

# Test entries: device id, display name, lineup by player name. Names must be on the week's boxes.
TEST_ENTRIES = [
    ("replay-device-a", "Replay A", {"G1": "Shai Gilgeous-Alexander", "G2": "Stephen Curry",
                                     "F1": "Giannis Antetokounmpo", "F2": "Domantas Sabonis", "C": "Joel Embiid"}),
    ("replay-device-b", "Replay B", {"G1": "Luka Doncic", "G2": "Trae Young", "F1": "Jayson Tatum",
                                     "F2": "Julius Randle", "C": "Nikola Jokic"}),
    ("replay-device-c", "Replay C", {"G1": "Donovan Mitchell", "G2": "Devin Booker", "F1": "LeBron James",
                                     "F2": "Anthony Davis", "C": "Bam Adebayo"}),
    ("replay-device-d", "Replay D", {"G1": "De'Aaron Fox", "G2": "Tyrese Haliburton", "F1": "Jimmy Butler",
                                     "F2": "Paolo Banchero", "C": "Joel Embiid"}),
    ("replay-device-e", "Replay E", {"G1": "Shai Gilgeous-Alexander", "G2": "Stephen Curry",
                                     "F1": "Giannis Antetokounmpo", "F2": "Domantas Sabonis", "C": "Joel Embiid"}),
]


def _iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)


def load_summaries(directory: str) -> dict[str, dict]:
    return {os.path.basename(p)[:-5]: json.load(open(p)) for p in sorted(glob.glob(os.path.join(directory, "*.json")))}


def _header(payload):
    comp = payload["header"]["competitions"][0]
    teams = {c["homeAway"]: normalize("nba", c["team"]["abbreviation"]) for c in comp["competitors"]}
    return _parse(comp["date"].replace("Z", ":00Z") if comp["date"].count(":") == 1 else comp["date"]), teams


def connect(path: str) -> sqlite3.Connection:
    connection = sqlite3.connect(path, timeout=30)
    connection.row_factory = sqlite3.Row
    return connection


def build(connection, summaries: dict[str, dict], monday: date) -> dict:
    starts_at, ends_at = weekly_window(monday)
    connection.executescript(ingest_nba_schedule.SCHEMA)
    connection.execute("""CREATE TABLE IF NOT EXISTS players(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL,
                          team TEXT, league TEXT NOT NULL, espn_id TEXT, active INTEGER DEFAULT 1, position TEXT,
                          updated_at TEXT, UNIQUE(espn_id, league))""")
    create_roster_schema(connection)
    connection.execute("CREATE TABLE IF NOT EXISTS replay_meta(key TEXT PRIMARY KEY, value TEXT)")
    athletes: dict[str, dict] = {}
    games = 0
    for event_id, payload in summaries.items():
        start, teams = _header(payload)
        if not starts_at <= start < ends_at:
            continue
        games += 1
        connection.execute(
            """INSERT OR REPLACE INTO nba_schedule (game_id, season, season_type, game_code, game_date, start_utc,
                   away_team, home_team, label, status, status_text, espn, source, ingested_at)
               VALUES (?, 2023, 'REG', ?, ?, ?, ?, ?, NULL, 1, 'Scheduled', ?, 'replay:espn-summary-archive', ?)""",
            (event_id, event_id, start.date().isoformat(), _iso(start), teams["away"], teams["home"], event_id,
             _iso(starts_at)))
        for block in payload["boxscore"]["players"]:
            team = normalize("nba", block["team"]["abbreviation"])
            for row in block["statistics"][0]["athletes"]:
                a = row["athlete"]
                rec = athletes.setdefault(a["id"], {"name": a["displayName"], "teams": collections.Counter(),
                                                    "positions": collections.Counter()})
                rec["teams"][team] += 1
                rec["positions"][(a.get("position") or {}).get("abbreviation")] += 1
    members = []
    for espn_id, rec in sorted(athletes.items()):
        team = rec["teams"].most_common(1)[0][0]
        position = rec["positions"].most_common(1)[0][0]
        cur = connection.execute("INSERT OR IGNORE INTO players(name, team, league, espn_id, position) VALUES (?,?,?,?,?)",
                                 (rec["name"], team, "nba", espn_id, position))
        pid = connection.execute("SELECT id FROM players WHERE league='nba' AND espn_id=?", (espn_id,)).fetchone()[0]
        members.append((pid, espn_id, team, position, rec["name"]))
    captured = _iso(starts_at - timedelta(hours=12))
    snap = connection.execute(
        """INSERT INTO roster_snapshots (league, season, source, captured_at, published_at, source_checksum,
               source_payload, team_count, player_count, status)
           VALUES ('nba', 2023, 'replay:espn-box-athletes', ?, ?, 'replay', '[]', ?, ?, 'published')""",
        (captured, captured, len({m[2] for m in members}), len(members))).lastrowid
    connection.executemany(
        """INSERT INTO roster_memberships (snapshot_id, player_id, source_player_key, team, position, jersey,
               roster_status, display_name) VALUES (?,?,?,?,?,NULL,'active',?)""",
        [(snap, pid, espn_id, team, position, name) for pid, espn_id, team, position, name in members])
    connection.execute("INSERT OR REPLACE INTO replay_meta VALUES ('monday', ?)", (monday.isoformat(),))
    connection.commit()
    return {"games": games, "players": len(members), "teams": len({m[2] for m in members})}


def _week(connection):
    monday = date.fromisoformat(connection.execute("SELECT value FROM replay_meta WHERE key='monday'").fetchone()[0])
    return monday, weekly_window(monday)


def make_fetch(connection, summaries, counter):
    tips = {r["espn"]: _parse(r["start_utc"]) for r in connection.execute("SELECT espn, start_utc FROM nba_schedule")}

    def fetch(league, event_id, *, now):
        counter[event_id] += 1
        payload = summaries[event_id]
        if now < tips[event_id] + GAME_LENGTH:
            live = {"header": json.loads(json.dumps(payload["header"])), "boxscore": {"players": []}}
            live["header"]["competitions"][0]["status"]["type"] = {
                "id": "2", "name": "STATUS_IN_PROGRESS", "state": "in", "completed": False,
                "detail": "In progress (archive holds no live box)"}
            for c in live["header"]["competitions"][0]["competitors"]:
                c["score"] = ""
            return live
        return payload
    return fetch


def submit_entries(connection, now: datetime) -> list[dict]:
    monday, (starts_at, ends_at) = _week(connection)
    pool = build_pool(connection, starts_at, ends_at, now)
    by_name = {p["name"]: p["id"] for p in pool["players"]}
    saved = []
    for device, name, lineup in TEST_ENTRIES:
        picks = {slot: by_name[player] for slot, player in lineup.items()}
        saved.append(entries.save_entry(connection, pool, entries.owner_key(device), picks, now=now, display_name=name))
    return saved


def run(connection, summaries: dict[str, dict], until: datetime) -> dict:
    entries.ensure_schema(connection)
    monday, (starts_at, ends_at) = _week(connection)
    meta = dict(connection.execute("SELECT key, value FROM replay_meta").fetchall())
    counter = collections.Counter(json.loads(meta.get("reads", "{}")))
    submit = _parse(f"{monday.isoformat()}T{SUBMIT_AT}")
    log = []
    if "submitted" not in meta and until >= submit:
        saved = submit_entries(connection, submit)
        connection.execute("INSERT OR REPLACE INTO replay_meta VALUES ('submitted', ?)", (_iso(submit),))
        log.append({"at": _iso(submit), "submitted": len(saved)})
    first_tip = _parse(connection.execute("SELECT MIN(start_utc) FROM nba_schedule").fetchone()[0])
    clock = _parse(meta["clock"]) + READ_EVERY if "clock" in meta else first_tip
    fetch = make_fetch(connection, summaries, counter)
    last = None
    while clock <= until:
        for week_start, week_end in ((starts_at, ends_at),):
            counts = stats.refresh_games(connection, week_start, week_end, now=clock,
                                         fetch_summary=lambda league, event, _c=clock: fetch(league, event, now=_c))
            if counts["games"]:
                log.append({"at": _iso(clock), **{k: v for k, v in counts.items() if v}})
            done = entries.finalize(connection, entries.contest_id_for(week_start), clock)
            if done["status"] in {"finalized"}:
                log.append({"at": _iso(clock), "finalize": done})
        last = clock
        clock += READ_EVERY
    if last is not None:
        connection.execute("INSERT OR REPLACE INTO replay_meta VALUES ('clock', ?)", (_iso(last),))
    connection.execute("INSERT OR REPLACE INTO replay_meta VALUES ('reads', ?)", (json.dumps(counter),))
    connection.commit()
    return {"until": _iso(until), "events": log, "summary_reads_total": sum(counter.values()),
            "summary_reads_per_game_max": max(counter.values(), default=0)}


# --- reconciliation: an independent read of the raw payloads ---------------------------------------

_KEYS = {"points": "PTS", "rebounds": "REB", "assists": "AST", "steals": "STL", "blocks": "BLK", "turnovers": "TO"}
_WEIGHTS = {"PTS": 1.0, "REB": 1.2, "AST": 1.5, "STL": 3.0, "BLK": 3.0, "TO": -1.0}


def raw_box(payload) -> dict[str, dict]:
    """Athlete id -> stats from ESPN's `keys` field names (not the labels the ingest uses)."""
    out = {}
    for block in payload["boxscore"]["players"]:
        group = block["statistics"][0]
        keys = group["keys"]
        for row in group["athletes"]:
            if row.get("stats"):
                values = dict(zip(keys, row["stats"]))
                out[row["athlete"]["id"]] = {_KEYS[k]: int(values[k]) for k in _KEYS}
            else:
                out[row["athlete"]["id"]] = None
    return out


def pbp_points_assists(payload) -> tuple[collections.Counter, collections.Counter]:
    """Points and assists per athlete from play-by-play: scorer is participant 0, assister participant 1."""
    points, assists = collections.Counter(), collections.Counter()
    for play in payload.get("plays") or []:
        if not play.get("scoringPlay"):
            continue
        parts = play.get("participants") or []
        if not parts:
            continue
        points[parts[0]["athlete"]["id"]] += int(play.get("scoreValue") or 0)
        if len(parts) > 1 and "assist" in (play.get("text") or "").lower():
            assists[parts[1]["athlete"]["id"]] += 1
    return points, assists


def report(connection, summaries: dict[str, dict], now: datetime) -> dict:
    monday, (starts_at, ends_at) = _week(connection)
    cid = entries.contest_id_for(starts_at)
    espn_of = {r["id"]: r["espn_id"] for r in connection.execute("SELECT id, espn_id FROM players")}
    contest_games = {r["game_id"]: r["espn"] for r in connection.execute("SELECT game_id, espn FROM nba_schedule")}
    checks = {"player_games_scored": 0, "fantasy_points_match": 0, "box_stat_match": 0,
              "pbp_points_match": 0, "pbp_assists_match": 0, "dnp_confirmed_absent_or_flagged": 0,
              "teams": 0, "team_points_match_final": 0, "team_stat_totals_match": 0}
    mismatches = []
    # 1. Every team: listed player points == final score; player sums == team box totals (REB AST STL BLK TO).
    for event_id in contest_games.values():
        payload = summaries[event_id]
        comp = payload["header"]["competitions"][0]
        finals = {c["team"]["abbreviation"]: int(c["score"]) for c in comp["competitors"]}
        team_box = {t["team"]["abbreviation"]: {s["name"]: s["displayValue"] for s in t["statistics"]}
                    for t in payload["boxscore"]["teams"]}
        for block in payload["boxscore"]["players"]:
            team = block["team"]["abbreviation"]
            group = block["statistics"][0]
            rows = [dict(zip(group["keys"], r["stats"])) for r in group["athletes"] if r.get("stats")]
            checks["teams"] += 1
            if sum(int(r["points"]) for r in rows) == finals[team]:
                checks["team_points_match_final"] += 1
            else:
                mismatches.append(f"{event_id} {team}: player points != final")
            tb = team_box[team]
            team_ok = all(sum(int(r[k]) for r in rows) == int(tb[k2]) for k, k2 in (
                ("assists", "assists"), ("steals", "steals"), ("blocks", "blocks")))
            # Team rebounds/turnovers include team (non-player) rows; compare player rows to the box totals line.
            totals = dict(zip(group["keys"], group["totals"]))
            team_ok = team_ok and all(sum(int(r[k]) for r in rows) == int(totals[k])
                                      for k in ("rebounds", "turnovers", "points"))
            checks["team_stat_totals_match"] += int(team_ok)
            if not team_ok:
                mismatches.append(f"{event_id} {team}: player stat sums != team box")
    # 2. Every player-game any entry counted: API value == independent recompute from the raw payload.
    entry_rows = connection.execute("SELECT * FROM nba_weekly_entries WHERE contest_id=?", (cid,)).fetchall()
    seen = set()
    per_entry = []
    for e in entry_rows:
        live = entries.live_entry(connection, cid, e["owner_key"], now)
        recomputed = 0.0
        for slot in live["slots"]:
            for g in slot["games"]:
                key = (slot["player"]["id"], g["game_id"])
                payload = summaries[contest_games[g["game_id"]]]
                box = raw_box(payload)
                espn_id = espn_of[slot["player"]["id"]]
                raw = box.get(espn_id)
                expect = round(sum(raw[k] * w for k, w in _WEIGHTS.items()), 1) if raw else 0.0
                recomputed += expect
                if key in seen:
                    continue
                seen.add(key)
                checks["player_games_scored"] += 1
                if raw is None:
                    ok = g["scoring_state"] == "dnp"
                    checks["dnp_confirmed_absent_or_flagged"] += int(ok)
                    if not ok:
                        mismatches.append(f"{key}: no stats on the raw box but state {g['scoring_state']}")
                    if g["points"] not in (0, 0.0):
                        mismatches.append(f"{key}: DNP scored {g['points']}")
                    else:
                        checks["fantasy_points_match"] += 1
                    continue
                if g["points"] is not None and abs(g["points"] - expect) < 1e-9:
                    checks["fantasy_points_match"] += 1
                else:
                    mismatches.append(f"{key}: API {g['points']} vs raw {expect}")
                if g["stats"] == raw:
                    checks["box_stat_match"] += 1
                else:
                    mismatches.append(f"{key}: API stats {g['stats']} vs raw {raw}")
                pts, ast = pbp_points_assists(payload)
                checks["pbp_points_match"] += int(pts.get(espn_id, 0) == raw["PTS"])
                checks["pbp_assists_match"] += int(ast.get(espn_id, 0) == raw["AST"])
                if pts.get(espn_id, 0) != raw["PTS"]:
                    mismatches.append(f"{key}: play-by-play points {pts.get(espn_id, 0)} vs box {raw['PTS']}")
        per_entry.append({"name": e["display_name"], "api_points": live["points"], "rank": live["rank"],
                          "recomputed_points": round(recomputed, 1), "final": live["final"],
                          "match": live["points"] is not None and abs(live["points"] - recomputed) < 1e-6})
    # 3. The full population: every stored player-game line (not only entered players) vs the raw box and
    #    play-by-play, and every listed athlete is stored or counted unresolved.
    population = collections.Counter()
    for event_id in contest_games.values():
        payload = summaries[event_id]
        box = raw_box(payload)
        pts, ast = pbp_points_assists(payload)
        rows = {r["espn_athlete_id"]: r for r in connection.execute(
            "SELECT * FROM nba_weekly_player_game_stats WHERE game_id=? AND espn_athlete_id IS NOT NULL", (event_id,))}
        for athlete_id, raw in box.items():
            population["athletes_on_box"] += 1
            row = rows.get(athlete_id)
            if row is None:
                mismatches.append(f"{event_id} athlete {athlete_id}: on the box, not stored")
                continue
            if raw is None:
                population["dnp_rows"] += 1
                population["dnp_rows_ok"] += int(row["did_not_play"] == 1 and row["pts"] is None)
                continue
            stored = {k: row[c] for k, c in stats.STAT_COLUMNS.items()}
            population["played_rows"] += 1
            if stored == raw:
                population["played_rows_match_box"] += 1
            else:
                mismatches.append(f"{event_id} athlete {athlete_id}: stored {stored} vs box {raw}")
            population["pbp_points_match"] += int(pts.get(athlete_id, 0) == raw["PTS"])
            population["pbp_assists_match"] += int(ast.get(athlete_id, 0) == raw["AST"])
    checks["population"] = dict(population)
    board = entries.leaderboard_view(connection, cid, now)
    history = [dict(r) for r in connection.execute(
        "SELECT revision, finalized_at, reason FROM nba_weekly_result_history WHERE contest_id=?", (cid,))]
    obs = connection.execute("""SELECT COUNT(DISTINCT game_id), SUM(athletes_listed), SUM(athletes_resolved),
                                SUM(inactive_recorded) FROM nba_weekly_game_observations o
                                WHERE observed_at=(SELECT MAX(observed_at) FROM nba_weekly_game_observations
                                                   WHERE game_id=o.game_id)""").fetchone()
    meta = dict(connection.execute("SELECT key, value FROM replay_meta").fetchall())
    reads = collections.Counter(json.loads(meta.get("reads", "{}")))
    return {"contest": cid, "as_of": _iso(now), "checks": checks, "mismatches": mismatches,
            "entries": sorted(per_entry, key=lambda r: (r["rank"] or 99, r["name"])),
            "leaderboard": [{k: r[k] for k in ("rank", "name", "points", "final")} for r in board["rows"]],
            "result_history": history,
            "games": {"with_final_reads": obs[0], "athletes_listed": obs[1], "athletes_resolved": obs[2],
                      "inactive_dnp_rows": obs[3]},
            "summary_reads": {"total": sum(reads.values()), "games": len(reads),
                              "max_per_game": max(reads.values(), default=0), "entries": len(entry_rows)}}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("stage", choices=["build", "run", "report"])
    parser.add_argument("--summaries", required=True)
    parser.add_argument("--db", required=True)
    parser.add_argument("--monday")
    parser.add_argument("--until")
    parser.add_argument("--out")
    args = parser.parse_args(argv)
    summaries = load_summaries(args.summaries)
    connection = connect(args.db)
    if args.stage == "build":
        result = build(connection, summaries, date.fromisoformat(args.monday))
    elif args.stage == "run":
        result = run(connection, summaries, _parse(args.until))
    else:
        monday, (starts_at, ends_at) = _week(connection)
        result = report(connection, summaries, _parse(args.until) if args.until else ends_at + timedelta(hours=8))
    text = json.dumps(result, indent=1, default=str)
    if args.out:
        open(args.out, "w").write(text)
    print(text if args.stage != "run" else json.dumps({k: v for k, v in result.items() if k != "events"}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
