#!/usr/bin/env python3
"""Compare the live point-model simulator with a direct historical count distribution.

Protocol frozen in this implementation before the run: walk forward by match date;
use only complete main-tour matches dated before the target date; score 2023 through
the latest stored date; compare the exact simulator (unknown first server averaged
over both sides) with an expanding empirical distribution by best-of and surface.
Primary scores are negative log probability and discrete CRPS. Report central
interval coverage and randomized-free mid-PIT bins for calibration. This is internal
research on Sackmann-derived data only; it does not authorize product use.

Usage: python backend/tennis_total_games_backtest.py --db <db> --tour atp --out <json>
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sqlite3
import sys
from collections import defaultdict
from itertools import groupby
from typing import Any

import tennis_match_sim as sim
import tennis_point_model as tpm

TEST_START = 20230101
TEST_END = 20261231
SUPPORT_MAX = 120
DIRICHLET = 0.1
INCOMPLETE = ("RET", "W/O", "DEF", "ABD")


def complete(score: str | None) -> bool:
    return score is not None and not any(token in score for token in INCOMPLETE)


def total_games(score: str) -> int | None:
    """Sum completed set game scores; bracketed match tiebreak points are not games."""
    without_match_tiebreak = re.sub(r"\[[^\]]*\]", " ", score)
    sets = re.findall(r"(\d+)\s*-\s*(\d+)", without_match_tiebreak)
    if not sets:
        return None
    return sum(int(a) + int(b) for a, b in sets)


def _normalise(raw: dict[int, float]) -> dict[int, float]:
    resolved = sum(raw.values())
    if resolved <= 0:
        return {}
    return {value: mass / resolved for value, mass in raw.items()}


def empirical_distribution(counts: list[int]) -> dict[int, float]:
    denom = len(counts) + DIRICHLET * (SUPPORT_MAX + 1)
    out = {value: DIRICHLET / denom for value in range(SUPPORT_MAX + 1)}
    for count in counts:
        if 0 <= count <= SUPPORT_MAX:
            out[count] += 1.0 / denom
    return out


def distribution_metrics(dist: dict[int, float], observed: int) -> dict[str, float]:
    if not dist:
        raise ValueError("empty predictive distribution")
    log_score = -math.log(max(dist.get(observed, 0.0), 1e-15))
    cdf = 0.0
    crps = 0.0
    pit = 0.0
    for value in range(SUPPORT_MAX + 1):
        probability = dist.get(value, 0.0)
        if value == observed:
            pit = cdf + probability / 2.0
        cdf += probability
        crps += (cdf - float(observed <= value)) ** 2
    return {"log_score": log_score, "crps": crps,
            "expected": sum(value * probability for value, probability in dist.items()), "pit": pit,
            "coverage_50": float(_interval_coverage(dist, observed, 0.50)),
            "coverage_80": float(_interval_coverage(dist, observed, 0.80)),
            "coverage_90": float(_interval_coverage(dist, observed, 0.90))}


def _interval_coverage(dist: dict[int, float], observed: int, level: float) -> bool:
    tail = (1.0 - level) / 2.0
    lo = hi = None
    cdf = 0.0
    for value in range(SUPPORT_MAX + 1):
        cdf += dist.get(value, 0.0)
        if lo is None and cdf >= tail:
            lo = value
        if cdf >= 1.0 - tail:
            hi = value
            break
    return lo is not None and hi is not None and lo <= observed <= hi


def _mean(values: list[float]) -> float | None:
    return sum(values) / len(values) if values else None


def summarise(records: list[dict[str, Any]], model: str) -> dict[str, Any]:
    chosen = [row for row in records if model in row]
    if not chosen:
        return {"n": 0}
    model_rows = [row[model] for row in chosen]
    observed = [row["actual"] for row in chosen]
    pit_bins = [0] * 10
    for row in model_rows:
        pit_bins[min(int(row["pit"] * 10), 9)] += 1
    n = len(chosen)
    return {
        "n": n,
        "log_score": _mean([row["log_score"] for row in model_rows]),
        "crps": _mean([row["crps"] for row in model_rows]),
        "mean_predicted": _mean([row["expected"] for row in model_rows]),
        "mean_observed": _mean(observed),
        "bias": _mean([row["expected"] - y for row, y in zip(model_rows, observed)]),
        "coverage_50": _mean([row["coverage_50"] for row in model_rows]),
        "coverage_80": _mean([row["coverage_80"] for row in model_rows]),
        "coverage_90": _mean([row["coverage_90"] for row in model_rows]),
        "mid_pit_bins": pit_bins,
    }


def _paired(records: list[dict[str, Any]], score: str, reps: int = 1000, seed: int = 20261015) -> dict[str, float]:
    diffs = [row["simulator"][score] - row["historical"][score] for row in records]
    if not diffs:
        return {"n": 0}
    # Stable local PRNG keeps the same result across Python processes.
    import random
    rng = random.Random(seed)
    draws = sorted(sum(diffs[rng.randrange(len(diffs))] for _ in diffs) / len(diffs) for _ in range(reps))
    return {"n": len(diffs), "mean_difference_simulator_minus_historical": sum(diffs) / len(diffs),
            "ci_low": draws[int(0.025 * reps)], "ci_high": draws[int(0.975 * reps) - 1]}


def run(db: str, tour: str) -> tuple[list[dict[str, Any]], dict[str, int]]:
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        rows = list(con.execute(
            f"SELECT tourney_date,surface,winner_id,loser_id,best_of,score,"
            f"w_svpt,w_1stWon,w_2ndWon,l_svpt,l_1stWon,l_2ndWon "
            f"FROM tennis_{tour}_matches WHERE {tpm.TOUR_FILTER[tour]} "
            "AND tourney_date BETWEEN 20000101 AND ? AND winner_id IS NOT NULL AND loser_id IS NOT NULL "
            "ORDER BY tourney_date,match_num", (TEST_END,)))
    finally:
        con.close()

    state = tpm.OnlineStats(baseline_years=0, half_life_years=None, player_half_life=2.0)
    historical: dict[tuple[int, str], list[int]] = defaultdict(list)
    historical_by_format: dict[int, list[int]] = defaultdict(list)
    records: list[dict[str, Any]] = []
    counts: dict[str, int] = defaultdict(int)
    for date, day_rows_iter in groupby(rows, key=lambda row: row[0]):
        day_rows = list(day_rows_iter)
        state.expire(int(date))
        if TEST_START <= date <= TEST_END:
            for row in day_rows:
                surface, winner, loser, best_of, score = row[1:6]
                counts["test_matches"] += 1
                if best_of not in (3, 5):
                    counts["excluded_format"] += 1
                    continue
                if not complete(score):
                    counts["excluded_incomplete_score"] += 1
                    continue
                actual = total_games(score)
                if actual is None or actual > SUPPORT_MAX:
                    counts["excluded_unparseable_or_out_of_support"] += 1
                    continue
                baseline_counts = historical.get((int(best_of), str(surface)), [])
                if len(baseline_counts) < 100:
                    baseline_counts = historical_by_format[int(best_of)]
                    baseline_source = "tour_format"
                else:
                    baseline_source = "format_surface"
                if not baseline_counts:
                    counts["excluded_no_historical_baseline"] += 1
                    continue
                historical_dist = empirical_distribution(baseline_counts)
                p_a = tpm.point_prob(state.serve(winner, surface, 250.0), state.returns(loser, surface, 250.0), state.baseline(surface))
                p_b = tpm.point_prob(state.serve(loser, surface, 250.0), state.returns(winner, surface, 250.0), state.baseline(surface))
                rules = {"bestOf": int(best_of), "finalSet": "tiebreak", "finalSetTiebreakAt": 6}
                if "[" in score:
                    rules.update({"finalSet": "match_tiebreak", "finalSetTiebreakPoints": 10})
                first = sim.match_distribution(p_a, p_b, rules, "A")
                second = sim.match_distribution(p_a, p_b, rules, "B")
                unresolved = 0.5 * (first["unresolved"] + second["unresolved"])
                if unresolved > 1e-6:
                    counts["excluded_unresolved_simulation"] += 1
                    continue
                raw = defaultdict(float)
                for source in (first["total_games"], second["total_games"]):
                    for games, mass in source.items():
                        raw[int(games)] += 0.5 * mass
                simulator_dist = _normalise(raw)
                records.append({"date": int(date), "year": int(date) // 10000, "surface": str(surface),
                                "best_of": int(best_of), "actual": actual,
                                "baseline_source": baseline_source,
                                "historical": distribution_metrics(historical_dist, actual),
                                "simulator": distribution_metrics(simulator_dist, actual)})
                counts["scored"] += 1

        # Same-day results enter both models only after that day's forecasts.
        for row in day_rows:
            if complete(row[5]):
                value = total_games(row[5])
                if value is not None and value <= SUPPORT_MAX and row[4] in (3, 5):
                    historical[(int(row[4]), str(row[1]))].append(value)
                    historical_by_format[int(row[4])].append(value)
            if None not in row[6:12] and row[6] > 0 and row[9] > 0:
                state.add((int(row[0]), str(row[1]), row[2], row[3], *row[6:12]))

    return records, dict(counts)


def report(records: list[dict[str, Any]], counts: dict[str, int], tour: str) -> dict[str, Any]:
    return {
        "tour": tour,
        "evidence": "historical development; not prospective confirmation",
        "counts": counts,
        "overall": {model: summarise(records, model) for model in ("simulator", "historical")},
        "paired": {score: _paired(records, score) for score in ("log_score", "crps")},
        "by_year": {str(year): {model: summarise([r for r in records if r["year"] == year], model)
                                for model in ("simulator", "historical")}
                    for year in sorted({r["year"] for r in records})},
        "by_surface": {surface: {model: summarise([r for r in records if r["surface"] == surface], model)
                                  for model in ("simulator", "historical")}
                       for surface in sorted({r["surface"] for r in records})},
        "by_format": {str(best_of): {model: summarise([r for r in records if r["best_of"] == best_of], model)
                                     for model in ("simulator", "historical")}
                      for best_of in sorted({r["best_of"] for r in records})},
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", required=True)
    parser.add_argument("--tour", required=True, choices=sorted(tpm.TOUR_FILTER))
    parser.add_argument("--out", required=True)
    args = parser.parse_args(argv)
    records, counts = run(args.db, args.tour)
    result = report(records, counts, args.tour)
    with open(args.out, "w") as stream:
        json.dump(result, stream, indent=2, allow_nan=False)
    print(json.dumps({"tour": args.tour, "counts": counts, "paired": result["paired"],
                      "overall": result["overall"]}, indent=2, allow_nan=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
