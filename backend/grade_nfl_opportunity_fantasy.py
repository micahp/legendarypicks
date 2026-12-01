#!/usr/bin/env python3
"""grade_nfl_opportunity_fantasy.py -- grade frozen opportunity-fantasy-v1 runs against actuals.

Read-only. Compares, on the SAME player-games, the frozen opportunity-fantasy-v1 outputs with Spec B V2
and Marcel-lite recomputed as of the same week from the same history (only games before the target
week are read). With --espn-model, the ESPN weekly projections captured in player_projections are added
as a fourth model, and the comparison set is restricted to player-games ESPN also projected.

Scoring basis: PPR minus turnovers, because Marcel-lite does not project INT or lost fumbles.
Error = projected - actual. Projections are conditional on playing: the frozen outputs are
availability-weighted, so they are divided by p_available. ESPN values are used as stored.

A projected player with no log row in the target week is treated as not played and left out of every
error figure. Coverage is reported.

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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", required=True)
    ap.add_argument("--runs", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--season", type=int, default=2026)
    ap.add_argument("--week", type=int, required=True)
    ap.add_argument("--espn-model", default=None, help="player_projections.model_version, e.g. espn-weekly")
    ap.add_argument("--bootstrap", type=int, default=2000)
    args = ap.parse_args()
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
        "projected_without_log_row_not_played": len(ours) - len(played),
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
