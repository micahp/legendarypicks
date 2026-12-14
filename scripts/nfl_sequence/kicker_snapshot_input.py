"""Frozen roster PK role + season-independent historical fit, for legacy V2 ABI only."""
import hashlib
import json
from pathlib import Path
import tempfile
import os

FIT = Path(__file__).resolve().parent / "data" / "kicker-fit-through-2025.json"


def derive(snapshot, cache):
    from pregame_snapshot import load_frozen_snapshot
    from scripts import nfl_team_codes
    snap = load_frozen_snapshot(str(snapshot))
    schedule = snap["schedule"]
    season, week = int(schedule["season"]), int(schedule["week"])
    fit = json.loads(FIT.read_text())
    if fit["schema"] != "kicker-fg-v1" or max(fit["fit_seasons"]) >= season:
        raise ValueError("KICKER_FIT_NOT_PRIOR_SEASONS")
    resolved = snap["roster_resolution"]
    assignments = []
    for side in ("home", "away"):
        team = resolved[side]
        roles = [r for r in team["roles"] if r["role"] == "PK"]
        if len(roles) != 1 or roles[0]["status"] not in ("ASSIGNED", "PROJECTED") or not roles[0]["gsis_id"]:
            raise ValueError("FROZEN_PK_ROLE_UNRESOLVED: " + side)
        role = roles[0]
        pid = role["gsis_id"]
        players = [p for p in team["players"] if p["gsis_id"] == pid and p["pos"] in ("PK", "K")]
        if not any(p["official_eligible"] is True or
                   (role["status"] == "PROJECTED" and p.get("projected_participant") is True
                    and p.get("projection_status") == "PROJECTED_ELEVATION") for p in players):
            raise ValueError("FROZEN_PK_ROLE_INELIGIBLE: " + side)
        code = nfl_team_codes.to_nflverse_team_code(schedule[side + "_team"])
        if code != nfl_team_codes.to_nflverse_team_code(team["team"]):
            raise ValueError("FROZEN_PK_TEAM_MISMATCH")
        assignments.append([season, week, code, pid])
    fit_hash = hashlib.sha256(FIT.read_bytes()).hexdigest()
    data = dict(fit, assignments=sorted(assignments),
                assigned_without_history=sorted({r[3] for r in assignments if r[3] not in fit["kickers"]}),
                built_for_snapshot={"game_ids": [schedule["game_id"]], "season": season, "week": week,
                                    "snapshot_sha256": snap["snapshot_sha256"], "fit_sha256": fit_hash,
                                    "source": "sealed_roster_resolution.PK"})
    payload = (json.dumps(data, sort_keys=True, separators=(",", ":")) + "\n").encode()
    digest = hashlib.sha256(payload).hexdigest()
    cache = Path(cache)
    cache.mkdir(parents=True, exist_ok=True)
    path = cache / (digest + ".kicker-table.json")
    if not path.exists():
        with tempfile.TemporaryDirectory(dir=cache) as tmp:
            candidate = Path(tmp) / path.name
            candidate.write_bytes(payload)
            try:
                os.link(candidate, path)
            except FileExistsError:
                pass
    if path.read_bytes() != payload:
        raise ValueError("DERIVED_KICKER_CACHE_CORRUPT")
    return path
