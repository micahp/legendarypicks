"""Retrospective receiving-yards prop pilot, no changes to underlying point models.

Use a common centered empirical residual distribution from earlier Marcel
forecasts, one residual per player-game. Compare on identical strictly pregame
two-sided sportsbook quotes with explicit settled over outcomes. Restrict
Opportunity forecasts to p_available=1 (do not equate availability with
participation). ESPN is selected as a coherent game-level run at or before the
Opportunity cutoff. The market price is the latest two-sided quote at or before
the same Opportunity cutoff. This is a shared uncertainty sanity check, not a
fitted provider-specific distribution or a prospective forecast.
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

MARKET = "receiving_yards"
MIN_RESIDUALS = 30
MIN_PLATT_ITEMS = 200
MIN_PLATT_PLAYER_GAMES = 30


def probability(mean, residuals, line):
    # Center the empirical distribution to preserve the source point estimate.
    # Laplace smoothing prevents finite-sample probabilities of exactly 0 or 1.
    if not residuals or not all(math.isfinite(x) for x in (mean, line, *residuals)):
        raise ValueError("invalid probability inputs")
    center = sum(residuals) / len(residuals)
    return (1 + sum(mean + r - center > line for r in residuals)) / (len(residuals) + 2)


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
    candidates = defaultdict(dict)
    for gid, pid, run, stamp, mean in con.execute(
            "SELECT game_id,player_id,run_id,as_of,mean FROM player_projections "
            "WHERE league='nfl' AND season=? AND week=? AND source='espn' "
            "AND model_version='espn-weekly' AND scenario='base' AND stat='rec_yds'",
            (season, week)):
        cap = prop._captured_utc(stamp)
        if gid not in cuts or cap is None or cap > cuts[gid] or cap >= schedule[gid][1]:
            continue
        group = candidates[gid].setdefault((cap, run), {})
        if pid in group:
            raise ValueError("duplicate ESPN stat")
        if mean is not None and math.isfinite(mean):
            group[pid] = mean
    points, evidence = {}, {}
    for gid, runs in candidates.items():
        cap, run = max(runs)
        evidence[gid] = {"as_of": cap.isoformat(), "run_id": run}
        points.update({(gid, pid): m for pid, m in runs[cap, run].items()})
    return points, evidence


def score(rows):
    if not rows:
        return {}
    return {name: sum((r["probabilities"][name] - r["over"]) ** 2 for r in rows) / len(rows)
            for name in rows[0]["probabilities"]}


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


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--db", required=True)
    ap.add_argument("--runs", required=True)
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
        ours, cuts = read_runs(a.runs, a.season, a.week, schedule)
        espn, espn_evidence = espn_runs(con, a.season, a.week, cuts, schedule)
        hist = eng.History.load(con, [a.season - 1, a.season])
        row_map = {}
        for r in hist.rows:
            if r.season == a.season and r.game_id in schedule and r.week <= a.week:
                k = (r.game_id, r.pid)
                if k in row_map:
                    raise ValueError(f"duplicate actual {k}")
                row_map[k] = r
        # Do not infer measured receiving yards from an absent active stat.
        actuals = {}
        for gid, pid, raw in con.execute(
                "SELECT game_id,player_id,stats FROM player_game_logs "
                "WHERE league='nfl' AND season=? AND source='nflverse_weekly'", (a.season,)):
            if gid not in schedule or schedule[gid][0] > a.week:
                continue
            s = json.loads(raw)
            value = s.get("rec_yds")
            if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value):
                if (gid, pid) in actuals:
                    raise ValueError("duplicate receiving actual")
                actuals[gid, pid] = value
        items, quote_skips = prop.collect(con, a.season, pregame_only=True, cutoffs=cuts)
        projector = prop.Projector(hist)
        excluded = Counter()
        train_errors, train_platt, train_pgs = {}, [], set()
        target = []
        for gid, pid, market, book, line, p_market, hit in items:
            if market != MARKET or gid not in schedule or not 2 <= schedule[gid][0] <= a.week:
                continue
            w = schedule[gid][0]
            k = (gid, pid)
            r, actual = row_map.get(k), actuals.get(k)
            if r is None or r.pos not in ("RB", "WR", "TE") or actual is None:
                excluded["unsupported_or_missing_actual"] += 1
                continue
            y = int(actual > line)
            if hit not in (0, 1) or int(hit) != y:
                excluded["unsettled_or_disagrees"] += 1
                continue
            marcel = eng.marcel(hist, a.season, w, pid, "rec_yds")
            if marcel is None or not math.isfinite(marcel):
                excluded["missing_marcel"] += 1
                continue
            if w == a.week:
                p = ours.get(k)
                if p is None or p["p_available"] != 1 or p["position"] != r.pos or k not in espn:
                    excluded["missing_common_available_forecast"] += 1
                    continue
                mean = p["stats"].get("rec_yds")
                if mean is None or not math.isfinite(mean):
                    excluded["missing_opportunity_stat"] += 1
                    continue
            draws = projector.draws(a.season, r, "rec")
            if draws is None:
                excluded["missing_raw_v2"] += 1
                continue
            raw = sum(d[1] > line for d in draws) / len(draws)
            if w < a.week:
                train_errors[k] = actual - marcel
                train_platt.append((raw, y))
                train_pgs.add(k)
            else:
                target.append((gid, pid, book, line, actual, y, p_market, raw, mean, espn[k], marcel))
        residuals = list(train_errors.values())
        if len(residuals) < MIN_RESIDUALS:
            raise ValueError(f"insufficient prior residuals: {len(residuals)}")
        if len(train_platt) < MIN_PLATT_ITEMS or len(train_pgs) < MIN_PLATT_PLAYER_GAMES:
            raise ValueError("insufficient prior Platt training support")
        # Receiving-yards-only forward refit, explicitly not the historical
        # pooled all-market serving map.
        aa, bb = calibration.fit_platt(train_platt)
        if not math.isfinite(aa) or not math.isfinite(bb) or aa <= 0:
            raise ValueError("unusable forward calibration")
        rows = []
        for gid, pid, book, line, actual, y, market, raw, opportunity, espn_mean, marcel in target:
            rows.append({"game_id": gid, "player_id": pid, "book": book, "line": line,
                         "actual": actual, "over": y,
                         "points": {"opportunity": opportunity, "espn": espn_mean, "marcel": marcel},
                         "probabilities": {
                             "opportunity_shared_residual": probability(opportunity, residuals, line),
                             "espn_shared_residual": probability(espn_mean, residuals, line),
                             "marcel_shared_residual": probability(marcel, residuals, line),
                             "v2_raw": raw, "v2_platt_receiving_yards_only": calibration.apply_map(aa, bb, raw),
                             "market": market, "coin_flip": .5}})
        if not rows:
            raise ValueError("no common settled quotes")
        result = {"season": a.season, "week": a.week, "market": MARKET,
                  "status": "retrospective_unverified_shared_residual_pilot",
                  "training_weeks": "2 through target week minus one",
                  "residual_player_games": len(residuals), "platt_training_quotes": len(train_platt),
                  "platt_training_player_games": len(train_pgs), "platt_parameters": [aa, bb],
                  "quote_skips_all_markets": quote_skips, "excluded": dict(excluded),
                  "espn_runs": espn_evidence, "forecast_cutoffs": {g: t.isoformat() for g, t in cuts.items()},
                  "quotes": len(rows), "player_games": len({(r["game_id"], r["player_id"]) for r in rows}),
                  "games": len({r["game_id"] for r in rows}), "brier": score(rows),
                  "paired_vs_market": paired_intervals(rows, "market"), "rows": rows}
        with open(a.out, "x") as f:
            json.dump(result, f, indent=2, sort_keys=True, allow_nan=False)
        print(json.dumps({k: v for k, v in result.items() if k != "rows"}, indent=2))


if __name__ == "__main__":
    main()
