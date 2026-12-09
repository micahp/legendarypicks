"""Retrospective multi-market prop pilot for opportunity-fantasy-v1, no changes to point models.

Each market uses a common centered empirical residual distribution from earlier Marcel
forecasts, one residual per player-game for that market. Compare on identical strictly
pregame two-sided sportsbook quotes with explicit settled over outcomes.

Markets (projection source where it exists):
  receiving_yards, receptions, targets            raw V2 distribution and V2-Platt
  passing_yards, pass_attempts, pass_completions,
  passing_touchdowns                              raw V2 distribution and V2-Platt (lead passer only)
  rushing_yards                                   no raw V2 distribution: shared residual and market only

Probability families per quote:
  market, coin_flip                               always
  marcel/opportunity/espn_shared_residual         one shared residual per market; ESPN only where published
  v2_raw                                          engine P(over) from its simulated draws
  v2_platt_pooled                                 existing forward pooled map (grade_nfl_prop_probabilities.grade
                                                  + nfl_prop_calibration), model id v2-platt
  v2_platt_receiving_yards_only                   forward map fitted on receiving-yards items only

Forecast cutoff: Opportunity quotes are the latest two-sided quote at or before the game's Opportunity
cutoff. Games without an Opportunity forecast (and every game when no run directory is given) use the
kickoff rule. ESPN is one coherent capture per game at or before that same cutoff.

Participation: a player-game is played when its log shows off_snaps > 0. A played player must carry the
stat, or the item is excluded and counted. A stat key alone is never treated as participation.

Cohorts: a quote is matched when it has every family its market supports (and Opportunity, when the week
has an Opportunity run). Brier is reported quote-weighted and equally weighted by player-game. ESPN
cohorts are matched quotes that also have a captured ESPN value.
"""
import argparse
from collections import Counter, defaultdict
import json
import math
from pathlib import Path
import random
import sqlite3

import grade_nfl_prop_probabilities as prop
import nfl_player_projection_v2 as eng
import nfl_prop_calibration as calibration

MIN_RESIDUALS = 30
MIN_PLATT_ITEMS = 200
MIN_PLATT_PLAYER_GAMES = 30
DRAWS = 2000
RECV = ("RB", "WR", "TE")


def _spec(row, raw, stat, v2, positions, lead_qb=False):
    return {"row": row, "raw": raw, "stat": stat, "v2": v2, "positions": positions, "lead_qb": lead_qb}


# row: Row attribute (history, Marcel). raw: player-game log key. stat: Opportunity and ESPN stat key.
# v2: (draw kind, draw index) from the existing grader's index maps, or None when no raw distribution exists.
MARKETS = {
    "receiving_yards": _spec("rec_yds", "rec_yds", "rec_yds", ("rec", prop.RECEIVING["receiving_yards"][0]), RECV),
    "receptions": _spec("rec", "rec", "rec", ("rec", prop.RECEIVING["receptions"][0]), RECV),
    "targets": _spec("tgt", "targets", "tgt", ("rec", prop.RECEIVING["targets"][0]), RECV),
    "rushing_yards": _spec("rush_yds", "rush_yds", "rush_yds", None, ("QB", "RB", "WR", "TE")),
    "passing_yards": _spec("pass_yds", "pass_yds", "pass_yds", ("qb", prop.PASSING["passing_yards"][0]), ("QB",), True),
    "pass_attempts": _spec("att", "att", "att", ("qb", prop.PASSING["pass_attempts"][0]), ("QB",), True),
    "pass_completions": _spec("cmp", "cmp", "cmp", ("qb", prop.PASSING["pass_completions"][0]), ("QB",), True),
    "passing_touchdowns": _spec("pass_td", "pass_td", "pass_td", ("qb", prop.PASSING["passing_touchdowns"][0]),
                                ("QB",), True),
}
ESPN_STATS = tuple(sorted({m["stat"] for m in MARKETS.values()}))


def probability(mean, residuals, line):
    # Center the empirical distribution to preserve the source point estimate.
    # Laplace smoothing prevents finite-sample probabilities of exactly 0 or 1.
    if not residuals or not all(math.isfinite(x) for x in (mean, line, *residuals)):
        raise ValueError("invalid probability inputs")
    center = sum(residuals) / len(residuals)
    return (1 + sum(mean + r - center > line for r in residuals)) / (len(residuals) + 2)


def verified_actual(stats, spec):
    """(value, None) for a verified played player-game, else (None, reason)."""
    if stats is None:
        return None, "no_log_row"
    snaps = stats.get("off_snaps")
    if isinstance(snaps, bool) or not isinstance(snaps, (int, float)) or not math.isfinite(snaps):
        return None, "no_participation_field"
    if snaps <= 0:
        return None, "not_played"
    value = stats.get(spec["raw"])
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return None, "missing_active_stat"
    return float(value), None


def read_runs(directory, season, week, schedule):
    out, cuts = {}, {}
    for file in sorted(Path(directory).glob("*.json")):
        d = json.loads(file.read_text())
        if (d.get("model_version"), d.get("season"), d.get("week")) != (
                "opportunity-fantasy-v1", season, week):
            raise ValueError(f"unexpected run identity: {file}")
        cut = prop._captured_utc(d["as_of"])
        for p in d["players"]:
            gid = p["game_id"]
            key = (gid, p["player_id"])
            if gid not in schedule or schedule[gid][0] != week or cut is None or cut >= schedule[gid][1]:
                raise ValueError(f"invalid forecast cutoff: {gid}")
            if key in out or (gid in cuts and cuts[gid] != cut):
                raise ValueError(f"duplicate or mixed forecast: {gid}")
            cuts[gid] = cut
            out[key] = p
    if not out:
        raise ValueError("no frozen forecasts")
    return out, cuts


def espn_runs(con, season, week, cuts, schedule):
    """One coherent ESPN capture per game: the latest run at or before that game's cutoff.

    Keys are (game_id, player_id, stat). A player's stat is used only from the run chosen for the game.
    """
    candidates = defaultdict(dict)
    marks = ",".join("?" * len(ESPN_STATS))
    for gid, pid, run, stamp, stat, mean in con.execute(
            "SELECT game_id,player_id,run_id,as_of,stat,mean FROM player_projections "
            "WHERE league='nfl' AND season=? AND week=? AND source='espn' "
            "AND model_version='espn-weekly' AND scenario='base' AND stat IN (%s)" % marks,
            (season, week) + ESPN_STATS):
        cap = prop._captured_utc(stamp)
        if gid not in cuts or cap is None or cap > cuts[gid] or cap >= schedule[gid][1]:
            continue
        group = candidates[gid].setdefault((cap, run), {})
        if (pid, stat) in group:
            raise ValueError("duplicate ESPN stat")
        if mean is not None and math.isfinite(mean):
            group[pid, stat] = mean
    points, evidence = {}, {}
    for gid, runs in candidates.items():
        cap, run = max(runs)
        evidence[gid] = {"as_of": cap.isoformat(), "run_id": run}
        points.update({(gid, pid, stat): m for (pid, stat), m in runs[cap, run].items()})
    return points, evidence


def score(rows):
    """Quote-weighted Brier per probability family."""
    if not rows:
        return {}
    return {name: sum((r["probabilities"][name] - r["over"]) ** 2 for r in rows) / len(rows)
            for name in rows[0]["probabilities"]}


def score_player_games(rows):
    """Equally weighted Brier: each player-game counts once, as the mean of its quotes' errors."""
    if not rows:
        return {}
    groups = defaultdict(list)
    for r in rows:
        groups[(r["game_id"], r["player_id"])].append(r)
    return {name: sum(sum((r["probabilities"][name] - r["over"]) ** 2 for r in g) / len(g)
                      for g in groups.values()) / len(groups)
            for name in rows[0]["probabilities"]}


def paired_player_game_difference(rows, base):
    """Equally weighted mean Brier difference (model minus base), one value per player-game."""
    groups = defaultdict(list)
    for r in rows:
        groups[(r["game_id"], r["player_id"])].append(r)
    out = {}
    for name in rows[0]["probabilities"]:
        if name == base:
            continue
        out[name] = sum(sum((r["probabilities"][name] - r["over"]) ** 2
                            - (r["probabilities"][base] - r["over"]) ** 2 for r in g) / len(g)
                        for g in groups.values()) / len(groups)
    return out


def paired_intervals(rows, base, draws=5000, seed=20261201):
    """Mean Brier difference (model minus base) with two cluster bootstraps.

    Game clusters and player-game clusters are both reported. Neither replaces the other:
    player-game clusters are the honest unit when one player-game has several book quotes.
    Each bootstrap resamples clusters with replacement and takes the ratio of summed
    differences to summed quotes, so the point estimate matches the mean over quotes.
    """
    rng = random.Random(seed)
    clusterings = {"game": lambda r: r["game_id"],
                   "player_game": lambda r: (r["game_id"], r["player_id"])}
    out = {}
    for name in rows[0]["probabilities"]:
        if name == base:
            continue
        diffs = [((r["probabilities"][name] - r["over"]) ** 2 - (r["probabilities"][base] - r["over"]) ** 2, r)
                 for r in rows]
        entry = {"mean_brier_difference": sum(d for d, _ in diffs) / len(diffs), "draws": draws}
        for label, key_fn in clusterings.items():
            groups = defaultdict(lambda: [0.0, 0])
            for d, r in diffs:
                g = groups[key_fn(r)]
                g[0] += d
                g[1] += 1
            keys = sorted(groups)
            stats = []
            for _ in range(draws):
                total, count = 0.0, 0
                for k in (rng.choice(keys) for _ in keys):
                    total += groups[k][0]
                    count += groups[k][1]
                stats.append(total / count)
            stats.sort()
            entry["ci95_%s_clustered" % label] = [stats[int(0.025 * draws)], stats[int(0.975 * draws) - 1]]
            entry["clusters_%s" % label] = len(keys)
        out[name] = entry
    return out


def cohort_summary(rows, base="market"):
    """Brier tables for one cohort. Families are the keys every row in the cohort carries."""
    if not rows:
        return {"quotes": 0}
    keys = set.intersection(*(set(r["probabilities"]) for r in rows))
    slim = [{"game_id": r["game_id"], "player_id": r["player_id"], "over": r["over"],
             "probabilities": {k: r["probabilities"][k] for k in keys}} for r in rows]
    summary = {"quotes": len(slim),
               "player_games": len({(r["game_id"], r["player_id"]) for r in slim}),
               "games": len({r["game_id"] for r in slim}),
               "families": sorted(keys),
               "brier_quote_weighted": score(slim),
               "brier_player_game_equal": score_player_games(slim)}
    if base in keys:
        summary["paired_vs_market"] = paired_intervals(slim, base, draws=DRAWS)
        summary["paired_vs_market_player_game_equal"] = paired_player_game_difference(slim, base)
    return summary


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--db", required=True)
    ap.add_argument("--runs", help="Opportunity run directory. Omit for a week with no frozen forecasts.")
    ap.add_argument("--out", required=True)
    ap.add_argument("--season", type=int, default=2026)
    ap.add_argument("--week", type=int, default=9)
    a = ap.parse_args()
    with sqlite3.connect(Path(a.db).resolve().as_uri() + "?mode=ro", uri=True) as con:
        schedule = {}
        for gid, week, day, time in con.execute(
                "SELECT game_id,week,gameday,gametime FROM nfl_schedule WHERE season=? "
                "AND game_type='REG' AND home_score IS NOT NULL AND away_score IS NOT NULL",
                (a.season,)):
            if day and time:
                schedule[gid] = (week, prop.schedule_times.kickoff_utc(day, time))
        ours, cuts = read_runs(a.runs, a.season, a.week, schedule) if a.runs else ({}, {})
        has_opp = bool(ours)
        cut_for = {gid: cuts.get(gid, kick) for gid, (w, kick) in schedule.items() if w == a.week}
        espn, espn_evidence = espn_runs(con, a.season, a.week, cut_for, schedule)
        hist = eng.History.load(con, [a.season - 1, a.season])
        row_map = {}
        for r in hist.rows:
            if r.season == a.season and r.game_id in schedule and r.week <= a.week:
                k = (r.game_id, r.pid)
                if k in row_map:
                    raise ValueError(f"duplicate actual {k}")
                row_map[k] = r
        logs = {}
        for gid, pid, raw in con.execute(
                "SELECT game_id,player_id,stats FROM player_game_logs "
                "WHERE league='nfl' AND season=? AND source='nflverse_weekly'", (a.season,)):
            if gid not in schedule or schedule[gid][0] > a.week:
                continue
            if (gid, pid) in logs:
                raise ValueError(f"duplicate player-game log {(gid, pid)}")
            logs[gid, pid] = json.loads(raw)
        items, quote_skips = prop.collect(con, a.season, pregame_only=True, cutoffs=cuts,
                                          markets=tuple(MARKETS))
        # The pooled forward map is the existing serving definition: grade() items, all markets, earlier weeks.
        pooled_graded, _skipped, _disagree = prop.grade(con, a.season, hist=hist, population="pregame")
        pooled_map = calibration.map_for_week(con, a.season, a.week, "pregame", graded=pooled_graded)
        pooled_raw = {(g["game_id"], g["player_id"], g["market"], g["line"]): g["p_ours"] for g in pooled_graded}
        projector = prop.Projector(hist)
        excluded = Counter()
        residuals = defaultdict(dict)
        platt_train, platt_pgs = [], set()
        pending = []
        raw_checked = raw_mismatch = 0
        for gid, pid, market, book, line, p_market, hit in items:
            spec = MARKETS[market]
            if gid not in schedule or not 2 <= schedule[gid][0] <= a.week:
                excluded["week_out_of_range"] += 1
                continue
            w = schedule[gid][0]
            k = (gid, pid)
            r = row_map.get(k)
            if r is None:
                excluded["no_history_row"] += 1
                continue
            if r.pos not in spec["positions"]:
                excluded["position"] += 1
                continue
            if spec["lead_qb"] and prop.pregame_leader(hist, a.season, r.team, r.week) != pid:
                excluded["not_pregame_lead_passer"] += 1
                continue
            actual, reason = verified_actual(logs.get(k), spec)
            if reason:
                excluded[reason] += 1
                continue
            y = int(actual > line)
            if hit not in (0, 1) or int(hit) != y:
                excluded["unsettled_or_disagrees"] += 1
                continue
            marcel = eng.marcel(hist, a.season, w, pid, spec["row"])
            if marcel is None or not math.isfinite(marcel):
                excluded["missing_marcel"] += 1
                continue
            raw = None
            if spec["v2"]:
                kind, idx = spec["v2"]
                draws = projector.draws(a.season, r, kind)
                if draws is None:
                    excluded["missing_raw_v2"] += 1
                    continue
                raw = sum(d[idx] > line for d in draws) / len(draws)
                if (gid, pid, market, line) in pooled_raw:
                    raw_checked += 1
                    raw_mismatch += abs(pooled_raw[gid, pid, market, line] - raw) > 1e-12
            if w < a.week:
                residuals[market][k] = actual - marcel
                if market == "receiving_yards" and raw is not None:
                    platt_train.append((raw, y))
                    platt_pgs.add(k)
                continue
            p = ours.get(k)
            opp = None
            if p is not None and p["p_available"] == 1 and p["position"] == r.pos:
                opp = p["stats"].get(spec["stat"])
                if opp is not None and not math.isfinite(opp):
                    opp = None
            pending.append({"gid": gid, "pid": pid, "market": market, "book": book, "line": line,
                            "p_market": p_market, "y": y, "actual": actual, "raw": raw, "marcel": marcel,
                            "opp": opp, "espn": espn.get((gid, pid, spec["stat"])), "team": r.team,
                            "pos": r.pos, "cutoff": "opportunity_cutoff" if gid in cuts else "kickoff"})
        platt = None
        if len(platt_train) >= MIN_PLATT_ITEMS and len(platt_pgs) >= MIN_PLATT_PLAYER_GAMES:
            aa, bb = calibration.fit_platt(platt_train)
            if math.isfinite(aa) and math.isfinite(bb) and aa > 0:
                platt = (aa, bb)
        active = {m: list(v.values()) for m, v in residuals.items() if len(v) >= MIN_RESIDUALS}
        rows = []
        for t in pending:
            res = active.get(t["market"])
            if res is None:
                excluded["insufficient_residuals"] += 1
                continue
            line = t["line"]
            probs = {"market": t["p_market"], "coin_flip": .5,
                     "marcel_shared_residual": probability(t["marcel"], res, line)}
            if t["opp"] is not None:
                probs["opportunity_shared_residual"] = probability(t["opp"], res, line)
            if t["espn"] is not None:
                probs["espn_shared_residual"] = probability(t["espn"], res, line)
            if t["raw"] is not None:
                probs["v2_raw"] = t["raw"]
                if pooled_map:
                    probs["v2_platt_pooled"] = calibration.apply_map(pooled_map[0], pooled_map[1], t["raw"])
                if t["market"] == "receiving_yards" and platt:
                    probs["v2_platt_receiving_yards_only"] = calibration.apply_map(platt[0], platt[1], t["raw"])
            required = {"market", "coin_flip", "marcel_shared_residual"}
            if has_opp:
                required.add("opportunity_shared_residual")
            if MARKETS[t["market"]]["v2"]:
                required |= {"v2_raw", "v2_platt_pooled"}
            if t["market"] == "receiving_yards":
                required.add("v2_platt_receiving_yards_only")
            rows.append({"game_id": t["gid"], "player_id": t["pid"], "market": t["market"], "book": t["book"],
                         "line": line, "actual": t["actual"], "over": t["y"], "team": t["team"], "pos": t["pos"],
                         "cutoff_basis": t["cutoff"],
                         "points": {"opportunity": t["opp"], "espn": t["espn"], "marcel": t["marcel"]},
                         "probabilities": probs,
                         "matched": required <= set(probs),
                         "espn_present": "espn_shared_residual" in probs})
        if not rows:
            raise ValueError("no graded quotes")
        cohorts = {}
        matched = [r for r in rows if r["matched"]]
        cohorts["matched_all_markets"] = cohort_summary(matched)
        v2 = [r for r in matched if MARKETS[r["market"]]["v2"]]
        cohorts["matched_v2_markets"] = cohort_summary(v2)
        cohorts["matched_espn_all_markets"] = cohort_summary([r for r in matched if r["espn_present"]])
        for m in MARKETS:
            cohorts["market:" + m] = cohort_summary([r for r in matched if r["market"] == m])
            cohorts["espn:" + m] = cohort_summary([r for r in matched if r["market"] == m and r["espn_present"]])
        result = {
            "season": a.season, "week": a.week, "status": "retrospective_unverified_multi_market_pilot",
            "opportunity_run": has_opp, "opportunity_games": sorted(cuts),
            "espn_runs": espn_evidence,
            "cutoff_basis_by_game": {g: ("opportunity_cutoff" if g in cuts else "kickoff") for g in cut_for},
            "training": {
                "residual_player_games": {m: len(v) for m, v in residuals.items()},
                "markets_with_residuals": sorted(active),
                "receiving_yards_platt": {"parameters": list(platt) if platt else None,
                                          "items": len(platt_train), "player_games": len(platt_pgs)},
                "pooled_v2_platt": {"parameters": list(pooled_map[:2]) if pooled_map else None,
                                    "items": pooled_map[2] if pooled_map else None,
                                    "player_games": pooled_map[3] if pooled_map else None},
            },
            "raw_v2_pooled_consistency": {"checked": raw_checked, "mismatched": raw_mismatch},
            "quote_skips_all_markets": quote_skips, "excluded": dict(excluded),
            "quotes": len(rows), "matched_quotes": len(matched),
            "cohorts": cohorts, "rows": rows,
        }
        with open(a.out, "x") as f:
            json.dump(result, f, indent=2, sort_keys=True, allow_nan=False)
        print(json.dumps({k: v for k, v in result.items() if k != "rows"}, indent=2, default=str)[:4000])


if __name__ == "__main__":
    main()
