"""Build executable GridIron profiles from a hash-pinned SLC roster snapshot.

The profile values are estimated gameplay inputs.  The underlying evidence is
NFL production, NFL combine data and draft/experience metadata; Madden ratings
are neither read nor exported.  Current-season production is strictly limited
to weeks before the frozen game's week.
"""
import argparse
import csv
import hashlib
import importlib.util
import json
import os
import tempfile
from pathlib import Path


HERE = Path(__file__).resolve().parent
RATINGS_PATH = HERE / "ratings.py"
spec = importlib.util.spec_from_file_location("gridiron_ratings", RATINGS_PATH)
ratings = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ratings)


# Ratings passed to the live controller and the behavior they change. Keep this
# list tied to actual consumers in engine/autonomous and fail if it drifts.
LIVE_BEHAVIORS = {
    "SPD": "player top speed and pursuit reach",
    "ACC": "force-limited acceleration",
    "AGI": "lateral acceleration and cut response",
    "STR": "engaged leg drive and block/tackle interaction",
    "AWR": "rating-dependent decision cadence and read quality",
    "PRC": "defensive recognition and reaction",
    "THA": "quarterback throw placement error",
    "BCV": "carrier daylight and lane selection",
    "BSH": "defender block shedding",
    "BTK": "carrier tackle resistance",
    "CAR": "catch/loose-ball security",
    "CTH": "catch probability and ball control",
    "ELU": "carrier evasion and cut selection",
    "FMV": "finesse rush effectiveness",
    "IBL": "initial block engagement",
    "KAC": "kick placement dispersion",
    "KPW": "kick launch power",
    "PBK": "pass protection engagement",
    "PMV": "power rush effectiveness",
    "PUR": "defender pursuit path and speed",
    "RBK": "run blocking engagement",
    "TAK": "tackle selection and completion",
    "TRK": "returner contact resistance and leg drive",
}


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_snapshot(path):
    payload = json.loads(Path(path).read_text())
    snap = payload.get("pregame_snapshot", payload)
    if not isinstance(snap, dict) or not isinstance(snap.get("schedule"), dict):
        raise ValueError("frozen_roster_snapshot_invalid")
    return snap


def team_roster_json(roster, by_gsis, eligible_ids, weekly_by_gsis):
    athletes = []
    seen = set()
    # The depth chart carries detailed on-field roles for starters and backups;
    # the game-week roster membership carries the complete pool that can be
    # selected for an autonomous lineup. Prefer that complete population when
    # the frozen snapshot provides it.
    members = (roster.get("membership") or {}).get("players")
    rows = ([row for row in members if row.get("status") in ("ACT", "DEV")]
            if members is not None else roster.get("players", []))
    for row in rows:
        gsis = row.get("gsis_id")
        if gsis not in eligible_ids:
            continue
        if not gsis:
            raise ValueError("frozen_roster_gsis_missing")
        # Depth charts can list the same player at several roles (for example
        # receiver and returner). One physical player gets one rating profile.
        if gsis in seen:
            continue
        seen.add(gsis)
        identity = by_gsis.get(gsis)
        weekly = weekly_by_gsis.get((roster["team"], gsis))
        if identity is None:
            identity = {}
        if not identity.get("espn_id") and weekly is None:
            raise ValueError("frozen_roster_nfl_identity_unresolved:" + str(gsis))
        position = identity.get("position") or row.get("pos_abb") or row.get("position") or "LB"
        athletes.append({
            "id": identity.get("espn_id") or ("gsis:" + gsis),
            "gsis_id": gsis,
            "nfl_roster_identity": ({"gsis_id": gsis, "height": weekly.get("height"),
                "weight": weekly.get("weight"), "birth_date": weekly.get("birth_date"),
                "years_of_experience": weekly.get("years_exp")} if weekly and not identity.get("espn_id") else {}),
            "fullName": row.get("player_name") or row.get("full_name") or row.get("name")
            or identity.get("display_name") or "",
            "shortName": identity.get("short_name") or identity.get("display_name") or "",
            "jersey": row.get("jersey_number"),
            "age": None,
            "position": {"abbreviation": position},
        })
    return {"athletes": [{"items": athletes}]}


def build(snapshot_path, raw_dir, output_path, weekly_roster_path=None):
    snapshot_path = Path(snapshot_path)
    raw_dir = Path(raw_dir)
    output_path = Path(output_path)
    snapshot = load_snapshot(snapshot_path)
    schedule = snapshot["schedule"]
    season = int(schedule["season"])
    game_week = int(schedule["week"])
    if game_week < 2:
        raise ValueError("frozen_game_week_has_no_prior_current_season_data")
    as_of = snapshot.get("as_of")
    kickoff = schedule.get("scheduled_kickoff_utc")
    if not as_of or not kickoff or as_of >= kickoff:
        raise ValueError("frozen_roster_snapshot_cutoff_invalid")

    inputs = {name: raw_dir / name for name in (
        "players.csv", "combine.csv", "stats_player_reg_%d.csv" % (season - 1),
        "stats_player_week_%d.csv" % season, "roster_weekly_%d.csv" % season,
    )}
    if weekly_roster_path:
        inputs["roster_weekly_%d.csv" % season] = Path(weekly_roster_path)
    missing = [name for name, path in inputs.items() if not path.is_file()]
    if missing:
        raise ValueError("rating_source_files_missing:" + ",".join(missing))
    with open(inputs["players.csv"], newline="") as source:
        identities = list(csv.DictReader(source))
    by_gsis = {row["gsis_id"]: row for row in identities if row.get("gsis_id")}
    with open(inputs["roster_weekly_%d.csv" % season], newline="") as source:
        weekly_rows = [r for r in csv.DictReader(source) if r.get("week") == str(game_week)]
    weekly_by_gsis = {}
    for row in weekly_rows:
        key = (row.get("team"), row.get("gsis_id"))
        if key in weekly_by_gsis:
            raise ValueError("frozen_roster_weekly_identity_duplicate:" + str(key))
        weekly_by_gsis[key] = row
    teams = []
    for side in ("home", "away"):
        roster = snapshot.get("rosters", {}).get(side)
        if not isinstance(roster, dict) or not roster.get("team"):
            raise ValueError("frozen_team_roster_missing:" + side)
        teams.append(roster["team"])
    if len(set(teams)) != 2:
        raise ValueError("frozen_game_team_identity_invalid")

    source_hashes = {name: sha256(path) for name, path in inputs.items()}
    with tempfile.TemporaryDirectory(prefix="gridiron-frozen-ratings-") as temp:
        temp = Path(temp)
        for name, path in inputs.items():
            os.symlink(path.resolve(), temp / name)
        for side, team in zip(("home", "away"), teams):
            resolution = snapshot.get("roster_resolution", {}).get(side, {}).get("players")
            if not isinstance(resolution, list):
                raise ValueError("frozen_roster_resolution_missing:" + side)
            eligible_ids = {p["gsis_id"] for p in resolution if p.get("official_eligible") is True and p.get("gsis_id")}
            data = team_roster_json(snapshot["rosters"][side], by_gsis, eligible_ids, weekly_by_gsis)
            (temp / ("roster_%s.json" % team)).write_text(json.dumps(data))
        ratings.RAW = str(temp)
        ratings.OUT = str(temp / "ratings.json")
        ratings.TEAMS = tuple(teams)
        ratings.SEASON = season
        ratings.PREV = season - 1
        ratings.GAME_WEEK = game_week
        ratings.main()
        payload = json.loads((temp / "ratings.json").read_text())

    snapshot_hash = sha256(snapshot_path)
    payload["meta"].update({
        "schema": "gridiron-player-ratings-provenance-v1",
        "profile_type": "estimated_live_gameplay_inputs",
        "game_id": schedule.get("game_id"),
        "teams": teams,
        "cutoff_utc": as_of,
        "kickoff_utc": kickoff,
        "through_week": game_week - 1,
        "current_season_week_filter": "regular season weeks strictly less than game week",
        "roster_snapshot_id": snapshot.get("roster_snapshot_id"),
        "roster_snapshot_sha256": snapshot_hash,
        "rating_source_class": "estimated",
        "evidence_source_class": "nfl_derived",
        "source_hashes": source_hashes,
        "madden_ratings_included": False,
        "authored_fallbacks_included": False,
        "live_behavior_mapping": LIVE_BEHAVIORS,
        "non_live_catalog_attributes_excluded": sorted(
            set().union(*(set(player["ratings"]) for player in payload["players"].values()))
            - set(LIVE_BEHAVIORS)),
    })

    for player in payload["players"].values():
        measured = sorted(set(player.get("measurables", {})) - set(player.get("imputed_drills", [])))
        imputed = sorted(player.get("imputed_drills", []))
        records = {}
        for key, value in player["ratings"].items():
            if key not in LIVE_BEHAVIORS:
                continue
            support = {"combine_drills_measured": measured, "combine_drills_imputed": imputed,
                       "experience_years": player.get("experience"),
                       "production_evidence_weight": player.get("confidence", {}).get(key)}
            records[key] = {
                "value": value,
                "scale": "0-99 gameplay estimate",
                "source_class": "estimated",
                "evidence_source_class": "nfl_derived",
                "source_id": "GridIron ratings pipeline v1; NFL combine and production, draft and experience priors",
                "as_of": as_of,
                "sample_support": support,
                "uncertainty": {"status": "not_calibrated", "evidence_weight": support["production_evidence_weight"]},
                "behavior": LIVE_BEHAVIORS[key],
            }
        player["rating_records"] = records
        player["ratings"] = {key: record["value"] for key, record in records.items()}
        player["rating_profile"] = {
            "schema": "gridiron-player-ratings-provenance-v1",
            "source_class": "estimated",
            "evidence_source_class": "nfl_derived",
            "as_of": as_of,
            "roster_snapshot_sha256": snapshot_hash,
        }

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(payload, indent=1, sort_keys=True) + "\n")
    return payload


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", required=True)
    parser.add_argument("--raw-dir", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--weekly-roster", help="cutoff-frozen weekly roster CSV")
    args = parser.parse_args()
    result = build(args.snapshot, args.raw_dir, args.output, args.weekly_roster)
    print("wrote %s: %d named players, teams=%s, cutoff=%s through week %d" % (
        args.output, len(result["players"]), ",".join(result["meta"]["teams"]),
        result["meta"]["cutoff_utc"], result["meta"]["through_week"]))


if __name__ == "__main__":
    main()
