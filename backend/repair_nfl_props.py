"""Replay only the reviewed December 29 NFL identities. Default is rollback."""
import argparse
import csv
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import sqlite3

import nfl_prop_identity as nfl

AUDIT = Path(__file__).resolve().parents[1] / "docs/evaluation/open-nfl-props/2026-12-29"


def manifest():
    fingerprints = {
        "open-props.csv": "758a045f021a25f760638de1c1cd0612422d4ab8fcef6ffa2bb4106562a3d53e",
        "player-ids.csv": "12a7e8d9b3ead2f66d2e0ae889bdf9890c6841c6751c7837b5f0f383ebb3f55f",
        "player-games.csv": "484f3e19e28bb30dcdfae147afa5c5dca7dee21d9fc3cb31ed8389ac0c2d3888",
    }

    def read(name):
        if hashlib.sha256((AUDIT / name).read_bytes()).hexdigest() != fingerprints[name]:
            raise ValueError(f"Audit changed: {name}")
        with (AUDIT / name).open(newline="") as f:
            yield from csv.DictReader(f)

    pairs = {int(r["stored_id"]): r for r in read("player-ids.csv") if r["right_gsis_id"]}
    games = {(r["player_id"], r["prop_game_id"]): r for r in read("player-games.csv")
             if r["cause"] == "wrong_player"}
    scope = {}
    for r in read("open-props.csv"):
        if r["cause"] != "wrong_player":
            continue
        g = games[r["player_id"], r["prop_game_id"]]
        pair = pairs[int(r["player_id"])]
        if (g["nfl_game_id"] != r["nfl_game_id"] or g["right_player_id"] != r["right_player_id"]
                or pair["right_id"] != r["right_player_id"]):
            raise ValueError("Inconsistent audit files")
        scope[int(r["prop_id"])] = dict(r, event=g["espn_event_id"], date=g["date"])
    if len(scope) != 5772 or len(pairs) != 14:
        raise ValueError("Incomplete audit")
    return pairs, scope


def verified_pair(con, old, pair):
    new = int(pair["right_id"])
    for pid, side in [(old, "stored"), (new, "right")]:
        person = con.execute("""SELECT espn_id,nfl_gsis_id FROM players
                              WHERE id=? AND league='nfl'""", (pid,)).fetchone()
        if not person or tuple(str(v or "") for v in person) != (
                pair[side+"_espn_id"], pair[side+"_gsis_id"]):
            return False
    return con.execute("""SELECT count(*) FROM players WHERE league='nfl'
                         AND (espn_id=? OR nfl_gsis_id=?)""",
                       (pair["right_espn_id"], pair["right_gsis_id"])).fetchone()[0] == 1


def roster_check(con, r, old, new):
    game = con.execute("SELECT * FROM prop_games WHERE id=? AND league='nfl'",
                       (int(r["prop_game_id"]),)).fetchone()
    if (not game or game["date"] != r["date"] or str(game["espn_event_id"]) != r["event"]
            or game["final_home"] is None or game["final_away"] is None
            or dict(game).get("cancelled_at")):
        return "unconfirmed_final", None
    f = nfl.fixture(con, game["date"], game["home"], game["away"])
    if not f or f["event"] != r["event"] or f["game_id"] != r["nfl_game_id"]:
        return "schedule_conflict", None
    if not con.execute("SELECT julianday(?)=julianday(?)",
                       (game["start_time"], f["start_time"])).fetchone()[0]:
        return "kickoff_conflict", None
    evidence = nfl.game_teams(con, f["game_id"])
    # Snap counts are weekly, so they also list players from the week's other games. A
    # stored player seen only on a third club that week was not in this game. Any row for
    # this game itself, or a snap for one of its two clubs, still holds the prop.
    in_game = any(con.execute(f"SELECT 1 FROM {table} WHERE league='nfl' AND game_id=? AND player_id=?",
                              (f["game_id"], old)).fetchone()
                  for table in ("player_game_logs", "player_game_availability"))
    if in_game or evidence[old] & {f["home"], f["away"]}:
        return "old_player_present", None
    clubs = evidence[new]
    if len(clubs) != 1 or not clubs <= {f["home"], f["away"]}:
        return "missing_or_conflicting_roster", None
    return None, f["start_time"]


def replay(con, pairs, scope):
    from settlement import settle_game
    if not con.in_transaction:
        raise ValueError("Transaction required")
    for table in ("player_game_logs", "player_game_availability"):
        columns = {r[1] for r in con.execute(f"PRAGMA table_info({table})")}
        if not {"player_id", "league", "game_id", "team"} <= columns:
            raise ValueError(f"Missing historical roster columns in {table}")
    con.execute("SELECT season,week,player_id,team,off_snaps,def_snaps,st_snaps FROM nfl_snap_counts LIMIT 0")
    bindings, invalid = {}, set()
    for old, pair in pairs.items():
        key, new = pair["rotowire_key"], int(pair["right_id"])
        if not verified_pair(con, old, pair):
            invalid.add(old)
            continue
        if key:
            before = nfl.binding(con, key)
            if before == old:
                changed = con.execute("""UPDATE player_source_ids SET player_id=?
                    WHERE source='rotowire' AND league='nfl' AND source_player_key=? AND player_id=?""",
                    (new, key, old)).rowcount
                if changed != 1:
                    raise ValueError("Binding changed")
            bindings[key] = [before, nfl.binding(con, key), new]

    checks, changes, held, outcomes = {}, {}, {}, {}
    by_game = defaultdict(set)
    has_proof = con.execute("SELECT 1 FROM sqlite_master WHERE name='nfl_prop_evidence'").fetchone()
    for prop_id, r in scope.items():
        old, new, gid = int(r["player_id"]), int(r["right_player_id"]), int(r["prop_game_id"])
        p = con.execute("""SELECT p.*,pr.prop_id AS graded FROM props p
                         LEFT JOIN prop_results pr ON pr.prop_id=p.id WHERE p.id=?""", (prop_id,)).fetchone()
        if not p or (p["game_id"], p["market"], p["source"]) != (gid, r["market"], r["source"]):
            held[prop_id] = "row_changed"
        elif p["player_id"] == new:
            held[prop_id] = "already_corrected"
        elif p["player_id"] != old or p["graded"] is not None:
            held[prop_id] = "owner_changed_or_graded"
        elif old in invalid:
            held[prop_id] = "publisher_ids_changed"
        elif r["source"].startswith("rotowire:") and bindings.get(
                pairs[old]["rotowire_key"], [None, None])[1] != new:
            held[prop_id] = "source_key_conflict"
        elif has_proof and con.execute("SELECT 1 FROM nfl_prop_evidence WHERE prop_id=?",
                                       (prop_id,)).fetchone():
            held[prop_id] = "review_capture_evidence"
        else:
            if (old, gid) not in checks:
                checks[old, gid] = roster_check(con, r, old, new)
            reason, kickoff = checks[old, gid]
            if reason:
                held[prop_id] = reason
            elif not con.execute("SELECT julianday(?) < julianday(?)",
                                 (p["captured_at"], kickoff)).fetchone()[0]:
                held[prop_id] = "late_or_unknown_capture"
            elif con.execute("""SELECT 1 FROM props WHERE game_id=? AND player_id=?
                    AND market=? AND line=? AND side=? AND source=?""",
                    (gid, new, p["market"], p["line"], p["side"], p["source"])).fetchone():
                held[prop_id] = "duplicate_line"
            else:
                if con.execute("""UPDATE props SET player_id=? WHERE id=? AND player_id=?
                        AND NOT EXISTS (SELECT 1 FROM prop_results WHERE prop_id=?)""",
                        (new, prop_id, old, prop_id)).rowcount != 1:
                    raise ValueError("Scope changed")
                changes[prop_id] = [gid, old, new, p["source"], p["market"], p["line"],
                                    p["side"], p["captured_at"]]
                by_game[gid].add(prop_id)

    for gid, ids in by_game.items():
        result = settle_game(con, gid, repair_ids=ids)
        if result.get("errors") or result.get("identity_holds") or not con.in_transaction:
            raise ValueError(f"Review settlement for {gid}: {result}")
        for pid in ids:
            row = con.execute("SELECT actual_value,hit FROM prop_results WHERE prop_id=?", (pid,)).fetchone()
            outcomes[pid] = list(row) if row else None
    return dict(bindings=bindings, invalid_pairs=sorted(invalid), changes=changes,
                held=held, outcomes=outcomes)


def run(con, pairs, scope, apply=None):
    con.execute("BEGIN IMMEDIATE")
    try:
        report = replay(con, pairs, scope)
        digest = hashlib.sha256(json.dumps(report, sort_keys=True).encode()).hexdigest()
        if apply is not None:
            if digest != apply:
                raise ValueError("Replay differs from reviewed plan. Rolling back.")
            con.commit()
        return dict(report, digest=digest, applied=apply is not None)
    finally:
        con.rollback()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--apply", metavar="REVIEWED_DIGEST")
    args = parser.parse_args()
    pairs, scope = manifest()
    with args.report.open("x") as out:
        con = sqlite3.connect(args.db.resolve(strict=True).as_uri()+"?mode=rw", uri=True, timeout=30)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA foreign_keys=ON")
        try:
            report = run(con, pairs, scope, args.apply)
            json.dump(report, out, sort_keys=True, indent=2)
        finally:
            con.close()
    print("Applied" if report["applied"] else "Rolled back", report["digest"])
    print("Key changes", sum(a != b for a,b,_ in report["bindings"].values()))
    print("Invalid pairs", report["invalid_pairs"])
    print("Moved", len(report["changes"]), "Skipped", Counter(report["held"].values()))
    print("Results", Counter("pending" if v is None else "void" if v[0] is None else "graded"
                             for v in report["outcomes"].values()))
