"""Build executable GridIron profiles from a hash-pinned SLC roster snapshot.

The profile values are estimated gameplay inputs.  The underlying evidence is
NFL production, NFL combine data and draft/experience metadata; Madden ratings
are neither read nor exported.  Current-season production is strictly limited
to weeks before the frozen game's week.
"""
import argparse
import csv
import gzip
from datetime import date, datetime
import hashlib
import importlib.util
import json
import os
import tempfile
from pathlib import Path


HERE = Path(__file__).resolve().parent
RATINGS_PATH = HERE / "ratings.py"
def load_engine(path):
    spec = importlib.util.spec_from_file_location("gridiron_ratings", path)
    if spec is None or spec.loader is None:
        raise ValueError("rating_engine_missing:" + str(path))
    engine = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(engine)
    return engine


def latest_weekly(rows, season, week):
    """Prior/current-week biographies only, not membership evidence."""
    out = {}
    for row in rows:
        if row.get("season") != str(season) or row.get("game_type") != "REG":
            continue
        try:
            w = int(row.get("week", ""))
        except (TypeError, ValueError):
            continue
        g = row.get("gsis_id")
        if not g or not 1 <= w <= week:
            continue
        old = out.get(g, [])
        if not old or w > int(old[0]["week"]):
            out[g] = [row]
        elif w == int(old[0]["week"]):
            old.append(row)
    return out


def open_csv(path):
    path = Path(path)
    if path.suffix == '.gz':
        return gzip.open(path, mode='rt', newline='')
    return open(path, newline='')


def index_register(rows):
    by_gsis, duplicates = {}, set()
    for row in rows:
        g = row.get("gsis_id")
        if not g:
            continue
        if g in by_gsis:
            duplicates.add(g)
        by_gsis[g] = row
    return by_gsis, duplicates


BIO_FIELDS = {"display_name": "full_name", "position": "position",
              "height": "height", "weight": "weight", "birth_date": "birth_date",
              "years_of_experience": "years_exp", "pfr_id": "pfr_id",
              "college": "college", "draft_pick": "draft_number"}


def resolve_identity(gsis, by_gsis, duplicates, weekly_by_gsis, cutoff):
    if gsis in duplicates:
        raise ValueError("frozen_roster_duplicate_register_gsis:" + gsis)
    original = by_gsis.get(gsis)
    weekly = weekly_by_gsis.get(gsis, [])
    if original is None and not weekly:
        raise ValueError("frozen_roster_nfl_identity_unresolved:" + gsis)
    identity = dict(original or {"gsis_id": gsis})
    proof = {"gsis_id": gsis, "register_row": original is not None, "weekly_fields": {}}
    if not identity.get("espn_id"):
        # Existing GSIS rows do not require ESPN. Fill absent bio fields from
        # a unique, already-published row with the same GSIS, never by name.
        if len(weekly) == 1:
            for target, source in BIO_FIELDS.items():
                if not identity.get(target) and weekly[0].get(source):
                    identity[target] = weekly[0][source]
                    proof["weekly_fields"][target] = weekly[0]["week"]
        try:
            height = str(identity["height"])
            if "-" in height:
                feet, inches = map(int, height.split("-"))
                if not 0 <= inches < 12:
                    raise ValueError("height")
                height = str(12 * feet + inches)
            if not 50 <= float(height) <= 90 or not 100 <= float(identity["weight"]) <= 450:
                raise ValueError("dimensions")
            if not 0 <= float(identity["years_of_experience"]) <= 40:
                raise ValueError("experience")
            if date.fromisoformat(identity["birth_date"]) >= cutoff.date():
                raise ValueError("birth date")
            if not identity.get("display_name") or not identity.get("position"):
                raise ValueError("name/position")
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError("frozen_roster_missing_or_invalid_biography:" + gsis) from exc
        identity["height"] = height
    proof["espn_id"] = identity.get("espn_id") or None
    return identity, proof


def transport_key(gsis):
    # A private legacy-reader join token, NOT an ESPN identifier.
    return "gsis:" + gsis


def write_transport_register(path, fields, originals, selected):
    """The engine's old reader indexes players.csv by espn_id. Adapt only its
    temporary input, without editing source identities or the database."""
    if not {"gsis_id", "espn_id"}.issubset(fields):
        raise ValueError("frozen_roster_register_columns_missing")
    if any(str(row.get("espn_id") or "").startswith("gsis:") for row in originals):
        raise ValueError("frozen_roster_transport_namespace_collision")
    emitted = set()
    with path.open("x", newline="") as target:
        writer = csv.DictWriter(target, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for row in originals:
            g = row.get("gsis_id")
            if g in selected:
                # Only change the join token. Keep original league calibration
                # data, except filling genuine missing biography for this row.
                row = {**row, **selected[g], "espn_id": transport_key(g)}
                emitted.add(g)
            writer.writerow(row)
        for g in sorted(set(selected) - emitted):
            # A weekly-only identity must not expand league calibration.
            writer.writerow({**selected[g], "espn_id": transport_key(g), "status": ""})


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


def team_roster_json(roster, by_gsis, duplicates, eligible_ids, weekly_by_gsis, cutoff):
    athletes, selected, evidence = [], {}, {}
    members = (roster.get("membership") or {}).get("players")
    rows = members if members is not None else roster.get("players", [])
    for row in rows:
        gsis = row.get("gsis_id")
        if gsis not in eligible_ids or gsis in selected:
            continue
        identity, proof = resolve_identity(gsis, by_gsis, duplicates, weekly_by_gsis, cutoff)
        selected[gsis], evidence[gsis] = identity, proof
        position = identity.get("position") or row.get("pos_abb") or row.get("position")
        if not position:
            raise ValueError("frozen_roster_position_missing:" + gsis)
        athletes.append({
            "id": transport_key(gsis), "gsis_id": gsis,
            "nfl_roster_identity": identity,
            "fullName": row.get("player_name") or row.get("full_name") or row.get("name")
                or identity.get("display_name") or "",
            "shortName": identity.get("short_name") or identity.get("display_name") or "",
            "jersey": row.get("jersey_number"), "age": None,
            "position": {"abbreviation": position},
        })
    if set(selected) != set(eligible_ids):
        raise ValueError("frozen_roster_missing_members:" + ",".join(sorted(set(eligible_ids) - set(selected))))
    return {"athletes": [{"items": athletes}]}, selected, evidence


def build(snapshot_path, raw_dir, output_path, weekly_roster_path=None, *,
          ratings_engine=RATINGS_PATH, only_gsis=None):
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
    cutoff = datetime.fromisoformat(as_of.replace("Z", "+00:00")) if as_of else None
    start = datetime.fromisoformat(kickoff.replace("Z", "+00:00")) if kickoff else None
    if cutoff is None or start is None or cutoff.tzinfo is None or start.tzinfo is None or cutoff >= start:
        raise ValueError("frozen_roster_snapshot_cutoff_invalid")
    ratings = load_engine(ratings_engine)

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
        reader = csv.DictReader(source)
        identities = list(reader)
        fieldnames = reader.fieldnames
    by_gsis, duplicates = index_register(identities)
    with open_csv(inputs["roster_weekly_%d.csv" % season]) as source:
        weekly_by_gsis = latest_weekly(csv.DictReader(source), season, game_week)
    allowed = {}
    for side in ("home", "away"):
        resolution = snapshot.get("roster_resolution", {}).get(side, {}).get("players")
        if not isinstance(resolution, list):
            raise ValueError("frozen_roster_resolution_missing:" + side)
        allowed[side] = {p["gsis_id"] for p in resolution if p.get("official_eligible") is True and p.get("gsis_id")}
    if allowed["home"] & allowed["away"]:
        raise ValueError("frozen_roster_double_eligibility")
    universe = allowed["home"] | allowed["away"]
    requested = set(only_gsis) if only_gsis is not None else universe
    if not requested or not requested <= universe:
        raise ValueError("frozen_roster_requested_gsis_not_eligible")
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
            if name != "players.csv":
                os.symlink(path.resolve(), temp / name)
        selected, evidence = {}, {}
        for side, team in zip(("home", "away"), teams):
            data, rows, proofs = team_roster_json(snapshot["rosters"][side], by_gsis, duplicates,
                                                  requested & allowed[side], weekly_by_gsis, cutoff)
            selected.update(rows)
            evidence.update(proofs)
            (temp / ("roster_%s.json" % team)).write_text(json.dumps(data))
        write_transport_register(temp / "players.csv", fieldnames, identities, selected)
        transport_sha = sha256(temp / "players.csv")
        ratings.RAW = str(temp)
        ratings.OUT = str(temp / "ratings.json")
        ratings.TEAMS = tuple(teams)
        ratings.SEASON = season
        ratings.PREV = season - 1
        ratings.GAME_WEEK = game_week
        ratings.main()
        payload = json.loads((temp / "ratings.json").read_text())

    canonical = {}
    for key, player in payload["players"].items():
        gsis = player.get("gsis")
        if gsis not in requested or gsis in canonical or str(key) != transport_key(gsis):
            raise ValueError("frozen_roster_rating_identity_mismatch:" + str(key))
        player["id"] = gsis
        player["espn_id"] = evidence[gsis]["espn_id"]
        player["rating_identity"] = evidence[gsis]
        canonical[gsis] = player
    if set(canonical) != requested:
        raise ValueError("frozen_roster_rating_coverage_mismatch:" + ",".join(sorted(requested - set(canonical))))
    payload["players"] = canonical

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
        "ratings_engine_sha256": sha256(ratings_engine),
        "scratch_transport_register_sha256": transport_sha,
        "rating_identity_key": "gsis",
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
    with output_path.open("x") as target:
        target.write(json.dumps(payload, indent=1, sort_keys=True) + "\n")
    return payload


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", required=True)
    parser.add_argument("--raw-dir", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--weekly-roster", help="cutoff-frozen weekly roster CSV")
    parser.add_argument("--ratings-engine", type=Path, default=RATINGS_PATH)
    parser.add_argument("--only-gsis", action="append", help="rate only a missing canonical player")
    args = parser.parse_args()
    result = build(args.snapshot, args.raw_dir, args.output, args.weekly_roster,
                   ratings_engine=args.ratings_engine, only_gsis=args.only_gsis)
    print("wrote %s: %d named players, teams=%s, cutoff=%s through week %d" % (
        args.output, len(result["players"]), ",".join(result["meta"]["teams"]),
        result["meta"]["cutoff_utc"], result["meta"]["through_week"]))


if __name__ == "__main__":
    main()
