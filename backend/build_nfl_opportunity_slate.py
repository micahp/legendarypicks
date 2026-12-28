#!/usr/bin/env python3
"""Freeze a verified, skill-position slate for Opportunity Fantasy V1.

This input is intentionally separate from the full-game Oracle roster contract:
it uses ESPN's exact athlete ID to resolve the LP canonical player row. The
full-game snapshot builder continues to require GSIS resolution for every
active/reserve player. The projection model only consumes QB/RB/FB/WR/TE rows.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import json
import re
import sqlite3
import sys
import unicodedata
from pathlib import Path
from zoneinfo import ZoneInfo

import nfl_fantasy_projection_baseline as model
import nfl_fantasy_lifecycle as lifecycle

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "scripts" / "nfl_sequence"))
import build_current_snapshots as snapshot_builder  # noqa: E402
import nfl_team_codes  # noqa: E402
from nfl_identity import load_espn_not_current  # noqa: E402

SKILL = {"QB", "RB", "FB", "WR", "TE"}
INCLUDED_GROUPS = {"offense", "injuredReserveOrOut", "suspended"}
# ESPN roster rows that are not current players. Keyed on the ESPN athlete id, never on a name. Each is
# skipped, and recorded in the slate under sources.excluded_roster_rows. Any other unknown id still refuses.
# The reviewed list and its evidence live in data/nfl-identity-reviewed.json, shared with the ADP ingest.
EXCLUDED_ESPN_ROSTER_IDS = load_espn_not_current()
FORMAT = "%Y%m%dT%H%M%SZ"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def source_time(path: Path) -> dt.datetime:
    match = re.search(r"\.(\d{8}T\d{6}Z)\.", path.name)
    if not match:
        raise ValueError(f"source capture timestamp missing from filename: {path.name}")
    return dt.datetime.strptime(match.group(1), FORMAT).replace(tzinfo=dt.timezone.utc)


def norm_name(value: str) -> str:
    value = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode().lower()
    tokens = re.findall(r"[a-z0-9]+", value)
    while tokens and tokens[-1] in {"jr", "sr", "ii", "iii", "iv", "v"}:
        tokens.pop()
    return "".join(tokens)


def compatible_name(left: str, right: str) -> bool:
    if norm_name(left) == norm_name(right):
        return True
    def tokens(value):
        words = re.findall(r"[a-z0-9]+", unicodedata.normalize("NFKD", value)
                           .encode("ascii", "ignore").decode().lower())
        while words and words[-1] in {"jr", "sr", "ii", "iii", "iv", "v"}:
            words.pop()
        return words
    a, b = tokens(left), tokens(right)
    if not (a and b and a[-1] == b[-1]):
        return False
    # Same last name. First names agree on a prefix (Irv/Irvin) or one is a short form inside the
    # other (Drew/Andrew). The ESPN id match is the identity; this only catches a wrong person.
    x, y = sorted((a[0], b[0]), key=len)
    return x[:3] == y[:3] or (len(x) >= 4 and y.endswith(x))


def availability(group: str, athlete: dict, source_time_utc: dt.datetime) -> tuple[str, str | None]:
    injuries = []
    for entry in athlete.get("injuries") or []:
        stamp = entry.get("date")
        if stamp:
            parsed = dt.datetime.fromisoformat(stamp.replace("Z", "+00:00"))
            if parsed.tzinfo is None or parsed > source_time_utc:
                raise ValueError(f"injury fact is after ESPN capture: {athlete.get('id')} {stamp}")
        injuries.append((stamp or "", str(entry.get("status") or "").strip().lower()))
    latest = max(injuries, default=("", ""))[1]
    # Current roster ineligibility overrides a possibly older injury designation.
    if group in {"suspended", "injuredReserveOrOut"}:
        return "out", latest or group
    if latest in {"questionable", "doubtful", "out", "inactive", "injured reserve"}:
        return ({"questionable": "questionable", "doubtful": "doubtful",
                 "out": "out", "inactive": "out", "injured reserve": "out"}[latest], latest)
    if latest and latest not in {"available", "active", "probable", "day-to-day"}:
        raise ValueError(f"unrecognized ESPN injury status {latest!r} for {athlete.get('id')}")
    return "available", latest or None


def build(db_path: str, sources_dir: str, season: int, week: int, *, now=None) -> dict:
    now = now or lifecycle.utcnow()
    source_root = Path(sources_dir).resolve()
    def latest(paths):
        found = list(paths)
        if not found:
            raise ValueError(f"required source file missing under {source_root}")
        return max(found, key=source_time)
    schedule_path = latest(source_root.glob("games.*.csv"))
    depth_path = latest(source_root.glob(f"depth_charts_{season}.*.parquet"))
    roster_paths = {}
    for path in source_root.glob("espn_roster_*.json"):
        team = path.stem.split(".")[0].removeprefix("espn_roster_")
        if team not in roster_paths or source_time(path) > source_time(roster_paths[team]):
            roster_paths[team] = path
    schedule_capture = source_time(schedule_path)
    depth_capture = source_time(depth_path)
    schedule_rows = {}
    with schedule_path.open(newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row.get("season") == str(season) and row.get("week") == str(week) and row.get("game_type") == "REG":
                schedule_rows[row["game_id"]] = row
    if not schedule_rows:
        raise ValueError(f"no regular-season schedule rows for {season} week {week}")
    with sqlite3.connect(Path(db_path).resolve().as_uri() + "?mode=ro", uri=True) as con:
        db_games = lifecycle.week_games(con, season, week)
        if set(schedule_rows) != set(db_games):
            raise ValueError("captured schedule does not cover the same full week as LP")
        pending = lifecycle.open_games(db_games, now)
        if not pending:
            raise ValueError("no unstarted regular-season games")
        schedule_rows = {gid: row for gid, row in schedule_rows.items() if gid in pending}
        codes = {nfl_team_codes.to_nflverse(r[k]) for r in schedule_rows.values()
                 for k in ("away_team", "home_team")}
        roster_paths = {team: path for team, path in roster_paths.items() if team in codes}
        missing_sources = sorted(c for c in codes if c not in roster_paths)
        if missing_sources:
            raise ValueError(f"missing ESPN roster captures: {missing_sources}")
        schedule = {}
        for gid, row in schedule_rows.items():
            dbrow = con.execute("SELECT away_team,home_team,season,week,gameday,gametime,home_score,away_score "
                                 "FROM nfl_schedule WHERE game_id=? AND game_type='REG'", (gid,)).fetchone()
            if dbrow is None or tuple(dbrow[2:4]) != (season, week):
                raise ValueError(f"LP schedule missing or mismatched: {gid}")
            if (nfl_team_codes.to_nflverse(dbrow[0]) != row["away_team"] or
                    nfl_team_codes.to_nflverse(dbrow[1]) != row["home_team"]):
                raise ValueError(f"published schedule team mismatch: {gid}")
            if dbrow[6] is not None or dbrow[7] is not None:
                raise ValueError(f"game already final: {gid}")
            kickoff = dt.datetime.strptime(f"{dbrow[4]} {dbrow[5]}", "%Y-%m-%d %H:%M").replace(
                tzinfo=ZoneInfo("America/New_York")).astimezone(dt.timezone.utc)
            if kickoff != lifecycle.kickoff(row.get("gameday"), row.get("gametime")):
                raise ValueError(f"published schedule kickoff mismatch: {gid}")
            schedule[gid] = (dbrow[0], dbrow[1], kickoff)

        ids: dict[str, list[tuple]] = {}
        for row in con.execute("SELECT id,espn_id,nfl_gsis_id,name,team,position FROM players "
                               "WHERE league='nfl' AND espn_id IS NOT NULL AND espn_id!=''"):
            ids.setdefault(str(row[1]).removesuffix(".0"), []).append(row)

        depth = snapshot_builder.current_depth_by_team(
            str(depth_path), sorted(codes), depth_capture + dt.timedelta(seconds=1), depth_capture)
        # Map only unambiguous, current-team depth-chart records. The exact ESPN
        # ID remains the player identity; GSIS is used solely for chart rank.
        chart_rank = {}
        chart_times = {}
        for team in codes:
            aliases = {team, nfl_team_codes.to_db(team)}
            found = next((depth[a] for a in aliases if a in depth), None)
            if not found:
                raise ValueError(f"depth chart unavailable for {team}")
            if len(found) != 1:
                raise ValueError(f"multiple selected chart timestamps for {team}")
            stamp, rows = next(iter(found.items()))
            chart_times[team] = stamp.isoformat()
            for item in rows:
                chart_rank[(nfl_team_codes.to_nflverse(team), item["gsis_id"])] = item["pos_rank"]

        roster_docs, roster_caps, excluded_rows = {}, {}, []
        for team, path in roster_paths.items():
            payload = json.loads(path.read_text(encoding="utf-8"))
            api_team = nfl_team_codes.to_nflverse(payload["team"]["abbreviation"])
            if api_team != team:
                raise ValueError(f"roster filename/team mismatch: {path.name}")
            captured = dt.datetime.fromisoformat(payload["timestamp"].replace("Z", "+00:00"))
            if captured.tzinfo is None or captured < source_time(path):
                raise ValueError(f"invalid ESPN roster capture time: {team}")
            roster_caps[team] = {"captured_at": captured.isoformat(), "sha256": sha256(path),
                                 "path": str(path),
                                 "url": f"https://site.web.api.espn.com/apis/site/v2/sports/football/nfl/teams/{payload['team']['id']}/roster"}
            rows = []
            seen_ids = set()
            for group in payload.get("athletes", []):
                group_name = group.get("position")
                if group_name not in INCLUDED_GROUPS:
                    continue
                for athlete in group.get("items", []):
                    espn_id = str(athlete.get("id", ""))
                    position = (athlete.get("position") or {}).get("abbreviation")
                    if position not in SKILL:
                        continue
                    if espn_id in EXCLUDED_ESPN_ROSTER_IDS:
                        excluded_rows.append({"team": team, "espn_id": espn_id, "name": athlete.get("fullName"),
                                              "reason": EXCLUDED_ESPN_ROSTER_IDS[espn_id]})
                        continue
                    matches = ids.get(espn_id, [])
                    if len(matches) != 1:
                        raise ValueError(f"ESPN_ID_CANONICAL_PLAYER_MATCH_COUNT {team}/{espn_id}: {len(matches)}")
                    pid, _, gsis, db_name, db_team, db_position = matches[0]
                    if not compatible_name(db_name, athlete.get("fullName", "")):
                        raise ValueError(f"ESPN_ID_NAME_MISMATCH {team}/{espn_id}: {db_name!r} vs {athlete.get('fullName')!r}")
                    if pid in seen_ids:
                        raise ValueError(f"duplicate ESPN roster player id: {team}/{pid}")
                    seen_ids.add(pid)
                    pos = "RB" if position == "FB" else position
                    avail, injury = availability(group_name, athlete, captured)
                    rank = chart_rank.get((team, gsis)) if gsis else None
                    rows.append({"player_id": int(pid), "name": athlete.get("fullName"),
                                 "position": pos, "availability": avail,
                                 "depth_rank": rank, "espn_id": espn_id,
                                 "depth_rank_source": "nflverse_depth_chart" if rank is not None else None,
                                 "roster_group": group_name, "injury_status": injury,
                                 "lp_team_at_capture": db_team, "lp_position_at_capture": db_position,
                                 "gsis_id_for_depth_only": gsis})
            qbs = [r for r in rows if r["position"] == "QB"]
            if not qbs:
                raise ValueError(f"no ESPN QB roster rows: {team}")
            ranked = [r["depth_rank"] for r in qbs if r["depth_rank"] is not None]
            if not ranked:
                raise ValueError(f"no rostered QB appears in current depth chart: {team}")
            next_rank = max(ranked) + 1
            for qb in qbs:
                if qb["depth_rank"] is None:
                    qb["depth_rank"] = next_rank
                    qb["depth_rank_source"] = "unlisted_after_charted_qbs"
                    next_rank += 1
            roster_docs[team] = rows

        as_of = max([schedule_capture, depth_capture] + [
            dt.datetime.fromisoformat(v["captured_at"]) for v in roster_caps.values()])
        roster_times = [dt.datetime.fromisoformat(v["captured_at"]) for v in roster_caps.values()]
        if (max(roster_times) - min(roster_times)).total_seconds() > 30 * 60:
            raise ValueError("ESPN roster captures do not share a 30-minute input window")
        if any((as_of - dt.datetime.fromisoformat(stamp)).total_seconds() > 24 * 3600
               for stamp in chart_times.values()):
            raise ValueError("one or more selected depth charts are older than 24 hours")
        for captured in [schedule_capture, depth_capture, *roster_times]:
            if not dt.timedelta(0) <= now - captured <= lifecycle.MAX_INPUT_AGE:
                raise ValueError("fantasy source capture is future-dated or older than 24 hours")
        games = []
        for gid, (away, home, kickoff) in sorted(schedule.items()):
            if as_of >= kickoff:
                raise ValueError(f"source capture at/after kickoff: {gid}")
            teams = {away, home}
            game_rosters = {team: roster_docs[nfl_team_codes.to_nflverse(team)] for team in teams}
            games.append({"game_id": gid, "away": away, "home": home,
                          "kickoff": kickoff.isoformat().replace("+00:00", "Z"),
                          "rosters": game_rosters})
        slate = {"season": season, "week": week, "as_of": as_of.isoformat().replace("+00:00", "Z"),
                 "source_status": "prospective_verified", "identity_contract": "lp-player-id-via-exact-espn-id",
                 "sources": {"source_directory": str(source_root),
                              "schedule": {"path": str(schedule_path), "sha256": sha256(schedule_path),
                                             "captured_at": schedule_capture.isoformat(),
                                             "url": snapshot_builder.GAMES_URL},
                             "depth_chart": {"path": str(depth_path), "sha256": sha256(depth_path),
                                             "captured_at": depth_capture.isoformat(),
                                             "url": snapshot_builder.DEPTH_URL.format(season=season),
                                             "selected_chart_times": chart_times},
                             "espn_rosters": roster_caps,
                             "excluded_roster_rows": excluded_rows},
                 "games": games}
    model.validate_slate(slate)
    with sqlite3.connect(Path(db_path).resolve().as_uri() + "?mode=ro", uri=True) as con:
        lifecycle.assert_publishable(con, slate, now)
    return slate


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--db", required=True)
    ap.add_argument("--sources", required=True)
    ap.add_argument("--season", required=True, type=int)
    ap.add_argument("--week", required=True, type=int)
    ap.add_argument("--output", required=True)
    args = ap.parse_args()
    result = build(args.db, args.sources, args.season, args.week)
    target = Path(args.output)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("x", encoding="utf-8") as f:
        json.dump(result, f, indent=2, sort_keys=True, allow_nan=False)
        f.write("\n")
    print(json.dumps({"output": str(target), "games": len(result["games"]),
                      "players": sum(len(r) for g in result["games"] for r in g["rosters"].values()),
                      "as_of": result["as_of"], "sha256": sha256(target)}, sort_keys=True))


if __name__ == "__main__":
    main()
