#!/usr/bin/env python3
"""grade_nfl_opportunity_fantasy.py -- grade frozen opportunity-fantasy-v1 runs against actuals.

Read-only. Compares, on the SAME player-games, the frozen opportunity-fantasy-v1 outputs with Spec B V2
and Marcel-lite recomputed as of the same week from the same history (only games before the target
week are read). With --espn-model, the ESPN weekly projections captured in player_projections are added
as a fourth model, and the comparison set is restricted to player-games ESPN also projected.

Scoring basis: PPR minus turnovers, because Marcel-lite does not project INT or lost fumbles.
Error = projected - actual. Projections are conditional on playing: the frozen outputs are
availability-weighted, so they are divided by p_available. ESPN values are used as stored.

Historical mode is restricted to observed stat-log rows; missing rows have unknown participation.
Saved-run mode uses canonical IDs, positive snap evidence and explicit verified zero/nonparticipation facts.
Neither mode treats a missing log as proof of nonparticipation.

Usage:
  python3 grade_nfl_opportunity_fantasy.py --db <picks.db> --runs <dir with run json> --out grades.json \
      --season 2026 --week 9 [--espn-model espn-weekly] [--bootstrap 2000]
"""
import argparse
import glob
import json
import math
import os
import random
import sqlite3
import sys
from collections import defaultdict
from datetime import datetime
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import nfl_player_projection_v2 as V2  # noqa: E402

STAT_COLS = ["tgt", "rec", "rec_yds", "rec_td", "car", "rush_yds", "rush_td", "att", "cmp", "pass_yds", "pass_td"]
ESPN_TO_LP = {"tgt": "tgt", "rec": "rec", "rec_yds": "rec_yds", "rec_td": "rec_td", "rush_att": "car",
              "rush_yds": "rush_yds", "rush_td": "rush_td", "att": "att", "cmp": "cmp",
              "pass_yds": "pass_yds", "pass_td": "pass_td"}
LINEUP = {"QB": 1, "RB": 2, "WR": 2, "TE": 1}
FLEX_POOL = ("RB", "WR", "TE")
ET = ZoneInfo("America/New_York")


def pts_nt(st):
    return (st.get("pass_yds", 0) / 25 + 4 * st.get("pass_td", 0)
            + (st.get("rush_yds", 0) + st.get("rec_yds", 0)) / 10
            + 6 * (st.get("rush_td", 0) + st.get("rec_td", 0)) + st.get("rec", 0))


def opp_of(game_id, team):
    _, _, away, home = game_id.split("_")
    return home if team == away else away


def load_actuals(con, season, week):
    actual = {}
    for pid, team, game_id, stats in con.execute(
            "SELECT player_id, team, game_id, stats FROM player_game_logs WHERE league='nfl' AND season=? "
            "AND source='nflverse_weekly' AND game_id LIKE ?", (season, "%d_%02d_%%" % (season, week))):
        s = json.loads(stats)
        g = lambda k: float(s.get(k) or 0.0)  # sparse keys: absent means 0 for an active row
        a = {"tgt": g("targets"), "rec": g("rec"), "rec_yds": g("rec_yds"), "rec_td": g("rec_td"),
             "car": g("carries"), "rush_yds": g("rush_yds"), "rush_td": g("rush_td"),
             "att": g("att"), "cmp": g("cmp"), "pass_yds": g("pass_yds"), "pass_td": g("pass_td"),
             "intc": g("intc"), "fum_lost": g("fum_lost"), "team": team}
        a["pts_nt"] = pts_nt(a)
        actual[(pid, game_id)] = a
    return actual


def load_espn(con, season, week, model_version):
    """ESPN base-scenario means keyed (player_id, game_id), mapped to LP stat names.
    Fails loudly if any captured ESPN row was written at or after its game's kickoff."""
    proj, captured = {}, {}
    for pid, gid, stat, mean, as_of in con.execute(
            "SELECT player_id, game_id, stat, mean, as_of FROM player_projections WHERE season=? AND week=? "
            "AND source='espn' AND model_version=? AND scenario='base'", (season, week, model_version)):
        if stat not in ESPN_TO_LP or mean is None:
            continue
        proj.setdefault((pid, gid), {})[ESPN_TO_LP[stat]] = float(mean)
        captured[gid] = max(captured.get(gid, as_of), as_of)
    kickoff = {}
    for gid, gameday, gametime in con.execute(
            "SELECT DISTINCT game_id, gameday, gametime FROM nfl_schedule WHERE season=? AND week=? "
            "AND game_type='REG'", (season, week)):
        if gameday and gametime:
            kickoff[gid] = datetime.strptime("%s %s" % (gameday, gametime), "%Y-%m-%d %H:%M").replace(tzinfo=ET)
    for gid, as_of in captured.items():
        cap = datetime.fromisoformat(as_of.replace("Z", "+00:00"))
        if cap.tzinfo is None:
            raise ValueError("ESPN capture has no timezone: %s %s" % (gid, as_of))
        if gid not in kickoff:
            raise ValueError("no kickoff for ESPN game %s" % gid)
        if cap >= kickoff[gid]:
            raise ValueError("ESPN capture for %s is not pregame: %s >= %s" % (gid, cap, kickoff[gid]))
    return proj, captured


def spearman(xs, ys):
    n = len(xs)
    if n < 3:
        return None

    def ranks(v):
        order = sorted(range(n), key=lambda i: v[i])
        r = [0.0] * n
        i = 0
        while i < n:
            j = i
            while j + 1 < n and v[order[j + 1]] == v[order[i]]:
                j += 1
            for t in range(i, j + 1):
                r[order[t]] = (i + j) / 2 + 1
            i = j + 1
        return r
    rx, ry = ranks(xs), ranks(ys)
    mx, my = sum(rx) / n, sum(ry) / n
    cov = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    vx = math.sqrt(sum((a - mx) ** 2 for a in rx))
    vy = math.sqrt(sum((b - my) ** 2 for b in ry))
    return round(cov / (vx * vy), 3) if vx and vy else None



# Saved-run grading uses the published, availability-weighted forecasts, not
# the conditional historical baseline comparison above. Do not impute absence.
SAVED_FORMATS = {"standard": 0.0, "half_ppr": 0.5, "ppr": 1.0}


def saved_run_grade(con, run_id, game_id, evidence=None):
    """Read-only grade of one immutable saved run, keyed by canonical player ID.

    Evidence is an optional JSON object with game_id and players (list).
    Each row has player_id, team, played (boolean), source (nonempty string),
    and optionally actual_stats (all model scoring fields) or
    verified_zero_scoring (true). The latter requires affirmative source
    evidence, not merely a missing offensive box-score row.
    Snap counts establish participation, not by themselves zero production.
    """
    from nfl_fantasy_projection_baseline import fantasy
    run = con.execute(
        "SELECT season,week,as_of,model_version FROM nfl_fantasy_projection_runs "
        "WHERE run_id=? AND league='nfl'", (run_id,)).fetchone()
    if not run or run[3] != "opportunity-fantasy-v1":
        raise ValueError("unknown Opportunity V1 run")
    season, week, as_of, version = run
    if not game_id.startswith(f"{season}_{week:02d}_"):
        raise ValueError("game outside saved run")
    rows = con.execute(
        "SELECT player_id,team,scoring_format,fantasy_points,p_available "
        "FROM nfl_fantasy_projections WHERE run_id=? AND game_id=? "
        "AND league='nfl' AND season=? AND week=?",
        (run_id, game_id, season, week)).fetchall()
    if not rows:
        raise ValueError("no saved forecasts for game")
    forecasts = {}
    for pid, team, fmt, points, pa in rows:
        if fmt not in SAVED_FORMATS:
            raise ValueError("unknown scoring format")
        if not isinstance(pa, (float, int)) or not 0 <= pa <= 1:
            raise ValueError(f"invalid availability {pid}")
        entry = forecasts.setdefault(pid, {"team": team, "p_available": pa, "points": {}})
        if entry["team"] != team or entry["p_available"] != pa or fmt in entry["points"]:
            raise ValueError(f"conflicting saved forecast {pid}")
        if points is not None and not math.isfinite(points):
            raise ValueError(f"nonfinite forecast {pid}")
        entry["points"][fmt] = points
    if any(set(x["points"]) != set(SAVED_FORMATS) for x in forecasts.values()):
        raise ValueError("incomplete scoring formats")
    actual = {}
    for pid, team, raw in con.execute(
        "SELECT player_id,team,stats FROM player_game_logs WHERE league='nfl' "
        "AND season=? AND game_id=? AND source='nflverse_weekly'", (season, game_id)):
        if pid in actual:
            raise ValueError(f"duplicate actual log {pid}")
        actual[pid] = (team, json.loads(raw))
    snaps = {}
    has_snaps = con.execute("SELECT 1 FROM sqlite_master WHERE type='table' "
                            "AND name='nfl_snap_counts'").fetchone()
    if has_snaps:
        for pid, team, off, defense, st in con.execute(
                "SELECT player_id,team,off_snaps,def_snaps,st_snaps "
                "FROM nfl_snap_counts WHERE season=? AND week=?", (season, week)):
            if pid not in forecasts:
                continue
            if pid in snaps or team != forecasts[pid]["team"]:
                raise ValueError(f"conflicting snap identity {pid}")
            vals = (off, defense, st)
            if any(x is not None and (not isinstance(x, int) or x < 0) for x in vals):
                raise ValueError(f"invalid snap count {pid}")
            snaps[pid] = any(x is not None and x > 0 for x in vals)

    explicit = {}
    if evidence is not None:
        if evidence.get("game_id") != game_id or not isinstance(evidence.get("players"), list):
            raise ValueError("participation evidence game mismatch")
        for row in evidence["players"]:
            pid = row["player_id"]
            if (not isinstance(pid, int) or isinstance(pid, bool) or pid in explicit
                    or not isinstance(row.get("played"), bool)
                    or not isinstance(row.get("source"), str) or not row["source"].strip()
                    or not isinstance(row.get("team"), str)):
                raise ValueError(f"invalid participation evidence {pid}")
            explicit[pid] = row
    fields = ("rec", "rec_yds", "rush_yds", "rec_td", "rush_td",
              "pass_yds", "pass_td", "intc", "fum_lost")

    def score_stats(stats, *, sparse=False):
        stats = dict(stats)
        if sparse:
            # Only structurally inactive blocks can be filled. An active block
            # with missing scoring fields is not a measured zero.
            for opportunity, keys in (
                ("att", ("pass_yds", "pass_td", "intc")),
                ("carries", ("rush_yds", "rush_td")),
                ("targets", ("rec", "rec_yds", "rec_td"))):
                if opportunity == "att" and opportunity not in stats:
                    inactive = not any(k in stats for k in keys) and not stats.get("dropbacks")
                else:
                    inactive = stats.get(opportunity) == 0 and not any(k in stats for k in keys)
                if inactive:
                    stats.update(dict.fromkeys(keys, 0))
        if any(not isinstance(stats.get(k), (int, float)) or isinstance(stats[k], bool)
               or not math.isfinite(stats[k]) for k in fields):
            return None
        return {fmt: fantasy(stats, weight) for fmt, weight in SAVED_FORMATS.items()}

    output = []
    for pid, entry in sorted(forecasts.items()):
        row = explicit.get(pid)
        log = actual.get(pid)
        if (row and row["team"] != entry["team"]) or (log and log[0] != entry["team"]):
            raise ValueError(f"team mismatch {pid}")
        stats = log[1] if log else None
        has_activity = bool(stats and any(stats.get(k) for k in
                            ("att", "carries", "targets", "rec", "rec_yds",
                             "rush_yds", "pass_yds", "rec_td", "rush_td", "pass_td",
                             "intc", "fum_lost", "dropbacks")))
        positive = snaps.get(pid, False) or has_activity
        if row and not row["played"] and positive:
            raise ValueError(f"nonparticipation contradicts actual activity {pid}")
        played = row["played"] if row else (True if positive else None)
        observed = score_stats(stats, sparse=True) if stats is not None else None
        if row and "actual_stats" in row:
            supplied = score_stats(row["actual_stats"])
            if supplied is None:
                raise ValueError(f"incomplete explicit scoring evidence {pid}")
            if observed is not None and any(abs(observed[k]-supplied[k]) > 1e-8 for k in SAVED_FORMATS):
                raise ValueError(f"actual scoring conflict {pid}")
            observed = supplied
        if row and (not played or row.get("verified_zero_scoring") is True):
            if observed is not None and any(abs(x) > 1e-8 for x in observed.values()):
                raise ValueError(f"zero evidence contradicts scoring {pid}")
            observed = dict.fromkeys(SAVED_FORMATS, 0.0)
        status = ("unknown_participation" if played is None else
                  "played" if played else "did_not_play")
        output.append({"player_id": pid, "team": entry["team"], "participation": status,
                       "has_stat_log": log is not None, "positive_snap_count": snaps.get(pid),
                       "evidence_source": row["source"] if row else None,
                       "p_available": entry["p_available"],
                       "projected": entry["points"], "actual": observed})

    def metrics(values):
        if not values:
            return {"n": 0, "mae": None, "bias": None}
        return {"n": len(values), "mae": sum(abs(v) for v in values)/len(values),
                "bias": sum(values)/len(values)}

    grades = {}
    for fmt in SAVED_FORMATS:
        eligible = [p for p in output if p["participation"] != "unknown_participation"
                    and p["actual"] is not None and p["projected"][fmt] is not None]
        conditional = [p for p in eligible if p["participation"] == "played"
                       and p["p_available"] > 0]
        grades[fmt] = {
            "unconditional": metrics([p["projected"][fmt]-p["actual"][fmt] for p in eligible]),
            # Conditional on availability, not on receiving offensive snaps.
            "availability_conditional_played": metrics([
                p["projected"][fmt]/p["p_available"]-p["actual"][fmt] for p in conditional]),
        }
    return {"run_id": run_id, "game_id": game_id, "as_of": as_of, "model_version": version,
            "scoring_basis": "Opportunity V1 native scoring; no two-point or return scoring",
            "coverage": {"projected_players": len(output),
                         "played": sum(p["participation"] == "played" for p in output),
                         "did_not_play": sum(p["participation"] == "did_not_play" for p in output),
                         "unknown_participation": sum(p["participation"] == "unknown_participation" for p in output),
                         "missing_actual_scoring": sum(p["actual"] is None for p in output),
                         "actual_log_players_not_projected": sorted(set(actual)-set(forecasts)),
                         "verified_participants_not_projected": sorted(
                             pid for pid, p in explicit.items() if p["played"] and pid not in forecasts)},
            "scoring_formats": grades, "players": output}


def saved_run_main(args):
    if not args.game_id or args.runs or args.espn_model:
        raise ValueError("saved run mode requires --game-id and no --runs/--espn-model")
    evidence = None
    if args.participation_evidence:
        with open(args.participation_evidence) as fh:
            evidence = json.load(fh)
    with sqlite3.connect("file:%s?mode=ro" % os.path.abspath(args.db), uri=True) as con:
        result = saved_run_grade(con, args.saved_run_id, args.game_id, evidence)
    with open(args.out, "x") as fh:
        json.dump(result, fh, indent=2, sort_keys=True)
        fh.write("\n")
    print(json.dumps(result["coverage"], indent=2))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", required=True)
    ap.add_argument("--runs")
    ap.add_argument("--saved-run-id")
    ap.add_argument("--game-id")
    ap.add_argument("--participation-evidence")
    ap.add_argument("--out", required=True)
    ap.add_argument("--season", type=int, default=2026)
    ap.add_argument("--week", type=int)
    ap.add_argument("--espn-model", default=None, help="player_projections.model_version, e.g. espn-weekly")
    ap.add_argument("--bootstrap", type=int, default=2000)
    args = ap.parse_args()
    if args.saved_run_id:
        return saved_run_main(args)
    if not args.runs or args.week is None or args.game_id or args.participation_evidence:
        ap.error('historical mode requires --runs and --week')
    season, week = args.season, args.week

    con = sqlite3.connect("file:%s?mode=ro" % os.path.abspath(args.db), uri=True)
    hist = V2.History.load(con, [season - 1, season])
    actual = load_actuals(con, season, week)
    espn_proj, espn_capture = (load_espn(con, season, week, args.espn_model) if args.espn_model else ({}, {}))

    ours, run_of, ours_proj = {}, {}, {}
    for f in sorted(glob.glob(os.path.join(args.runs, "*.json"))):
        d = json.load(open(f))
        if "players" not in d:
            continue
        for p in d["players"]:
            key = (p["player_id"], p["game_id"])
            ours[key] = p
            run_of[key] = os.path.basename(f)
    for key, p in ours.items():
        pa = p.get("p_available") or 0.0
        if pa > 0:  # frozen values are unconditional; p=0 players have no conditional projection
            ours_proj[key] = {k: float(v) / pa for k, v in p["stats"].items()}

    v2_proj, marcel_proj = {}, {}
    for key, p in ours.items():
        pid, game_id = key
        team, pos = p["team"], p["position"]
        opp = opp_of(game_id, team)
        if pos == "QB":
            r = V2.project_qb(hist, season, week, pid, team, opp, game_id)
        else:
            r = V2.project(hist, season, week, pid, pos, team, opp, game_id)
        if r:
            v2_proj[key] = {k: float(v) for k, v in r.items() if not k.startswith("_")}
        mv = {}
        for col in STAT_COLS:
            x = V2.marcel(hist, season, week, pid, col)
            if x is not None:
                mv[col] = float(x)
        if mv:
            marcel_proj[key] = mv

    models = {"opportunity_fantasy_v1": ours_proj, "spec_b_v2": v2_proj, "marcel_lite": marcel_proj}
    if args.espn_model:
        models[args.espn_model] = espn_proj
    names = tuple(models)

    played = [k for k in ours if k in actual]
    common = [k for k in played if all(k in models[n] for n in names)]
    games = sorted({k[1] for k in common})

    def fpts(proj):
        return pts_nt({k: proj.get(k, 0.0) for k in STAT_COLS})

    def err(keys, proj, fn):
        e = [fn(proj[k], actual[k]) for k in keys]
        if not e:
            return {"n": 0}
        return {"n": len(e), "mae": round(sum(abs(x) for x in e) / len(e), 3),
                "rmse": round(math.sqrt(sum(x * x for x in e) / len(e)), 3),
                "bias_proj_minus_actual": round(sum(e) / len(e), 3)}

    metrics = {
        "targets": lambda p, a: p.get("tgt", 0) - a["tgt"],
        "carries": lambda p, a: p.get("car", 0) - a["car"],
        "rec_yds": lambda p, a: p.get("rec_yds", 0) - a["rec_yds"],
        "rush_yds": lambda p, a: p.get("rush_yds", 0) - a["rush_yds"],
        "pass_yds": lambda p, a: p.get("pass_yds", 0) - a["pass_yds"],
        "fantasy_ppr_no_turnovers": lambda p, a: fpts(p) - a["pts_nt"],
    }
    errors = {m: {n: err(common, models[n], fn) for n in names} for m, fn in metrics.items()}

    # paired game-clustered bootstrap on fantasy absolute error (opportunity minus each baseline)
    by_game = {g: [k for k in common if k[1] == g] for g in games}
    rng = random.Random(20261130)
    boot = {}
    ours_p = models["opportunity_fantasy_v1"]
    for base_name in names[1:]:
        base = models[base_name]
        per_game = {g: sum(abs(fpts(ours_p[k]) - actual[k]["pts_nt"]) - abs(fpts(base[k]) - actual[k]["pts_nt"])
                           for k in by_game[g]) for g in games}
        n_game = {g: len(by_game[g]) for g in games}
        total_n = sum(n_game.values())
        draws = []
        for _ in range(args.bootstrap):
            s = [rng.choice(games) for _ in games]
            draws.append(sum(per_game[g] for g in s) / sum(n_game[g] for g in s))
        draws.sort()
        lo = draws[int(0.025 * len(draws))]
        hi = draws[int(0.975 * len(draws)) - 1]
        boot["opportunity_minus_%s" % base_name] = {
            "fantasy_mae_diff": round(sum(per_game.values()) / total_n, 3),
            "ci95_game_cluster": [round(lo, 3), round(hi, 3)], "player_games": total_n, "games": len(games)}

    by_run = defaultdict(list)
    for k in common:
        by_run[run_of[k]].append(k)
    ranks = {}
    for name in names:
        proj = models[name]
        per_run = {}
        for run, keys in sorted(by_run.items()):
            pos_rho = {}
            for pos in ("QB", "RB", "WR", "TE"):
                ks = [k for k in keys if ours[k]["position"] == pos]
                if len(ks) >= 3:
                    pos_rho[pos] = {"n": len(ks), "spearman": spearman([fpts(proj[k]) for k in ks],
                                                                        [actual[k]["pts_nt"] for k in ks])}
            ordered = sorted(keys, key=lambda k: -fpts(proj[k]))
            actual_order = sorted(keys, key=lambda k: -actual[k]["pts_nt"])
            topn = {}
            for n in (12, 24):
                if len(keys) >= n:
                    hit = len(set(ordered[:n]) & set(actual_order[:n]))
                    topn[str(n)] = {"precision": round(hit / n, 3), "hits": hit, "of": n}
            per_run[run] = {"n": len(keys), "positional_spearman": pos_rho, "top_n_precision": topn}
        ranks[name] = per_run

    def lineup(keys, score):
        chosen = []
        for pos, n in LINEUP.items():
            cand = sorted([k for k in keys if ours[k]["position"] == pos], key=lambda k: -score(k))
            chosen += cand[:n]
        flex = sorted([k for k in keys if ours[k]["position"] in FLEX_POOL and k not in chosen],
                      key=lambda k: -score(k))
        return chosen + flex[:1]

    regret = {}
    if by_run:
        big = max(by_run, key=lambda r: len({k[1] for k in by_run[r]}))
        keys = by_run[big]
        oracle_total = sum(actual[k]["pts_nt"] for k in lineup(keys, lambda k: actual[k]["pts_nt"]))
        for name in names:
            proj = models[name]
            total = sum(actual[k]["pts_nt"] for k in lineup(keys, lambda k: fpts(proj[k])))
            regret[name] = {"run": big, "lineup_actual": round(total, 2), "oracle": round(oracle_total, 2),
                            "regret": round(oracle_total - total, 2)}

    coverage = {
        "projected_player_games": len(ours),
        "projected_with_actual_log_row": len(played),
        "projected_without_log_row_participation_unknown": len(ours) - len(played),
        "projected_p_available_zero_no_conditional": len([k for k in ours if k not in ours_proj]),
        "spec_b_v2_no_projection": len([k for k in ours if k not in v2_proj]),
        "marcel_lite_no_projection": len([k for k in ours if k not in marcel_proj]),
        "common_evaluation_set": len(common),
        "games_in_common_set": len(games),
        "actual_player_games_not_projected": len([k for k in actual if k not in ours]),
        "projected_with_zero_prior_games": len([k for k in ours if ours[k].get("prior_games") == 0]),
    }
    if args.espn_model:
        coverage["espn_player_games"] = len(espn_proj)
        coverage["espn_games"] = sorted(espn_capture)
        coverage["espn_capture_utc"] = {g: espn_capture[g] for g in sorted(espn_capture)}
        coverage["espn_projections_for_ours_not_in_common"] = len([k for k in ours if k in ours_proj and k not in espn_proj])
    result = {"season": season, "week": week, "scoring_basis": "PPR minus turnovers",
              "error_definition": "projected - actual", "conditional_on_playing": True,
              "models": list(names), "coverage": coverage, "errors_common_set": errors,
              "fantasy_rmse_common_set": {n: errors["fantasy_ppr_no_turnovers"][n]["rmse"] for n in names},
              "paired_bootstrap": boot, "rank_metrics_by_run": ranks, "lineup_regret_largest_run": regret}
    with open(args.out, "w") as fh:
        json.dump(result, fh, indent=2, sort_keys=True)
        fh.write("\n")
    print(json.dumps(coverage, indent=1))


if __name__ == "__main__":
    main()
