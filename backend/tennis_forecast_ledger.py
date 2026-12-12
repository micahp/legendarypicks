"""Append-only, per-target tennis forecast locks and proper-score grading."""
from __future__ import annotations

import json
import math
import sqlite3
from typing import Any


TARGETS = {
    "winner": ("homeWinProbability",),
    "total_games": ("totalGames", "totalGamesDistribution"),
    "aces": ("homeAces", "awayAces", "homeAcesDistribution", "awayAcesDistribution"),
    "double_faults": ("homeDoubleFaults", "awayDoubleFaults", "homeDoubleFaultsDistribution",
                      "awayDoubleFaultsDistribution"),
}


def ensure_schema(con: sqlite3.Connection) -> None:
    con.execute("""CREATE TABLE IF NOT EXISTS tennis_match_df_overrides(
        league TEXT NOT NULL CHECK(league IN ('atp','wta')),
        game_date TEXT NOT NULL,
        game_id TEXT NOT NULL,
        home_double_faults INTEGER NOT NULL,
        away_double_faults INTEGER NOT NULL,
        source TEXT NOT NULL,
        source_url TEXT NOT NULL,
        verified_at TEXT NOT NULL,
        PRIMARY KEY(league, game_date, game_id)
    )""")
    con.execute("""CREATE TABLE IF NOT EXISTS tennis_forecast_locks(
        league TEXT NOT NULL CHECK(league IN ('atp','wta')),
        game_id TEXT NOT NULL,
        target TEXT NOT NULL,
        model_version TEXT NOT NULL,
        game_date TEXT NOT NULL,
        start_time TEXT NOT NULL,
        locked_at TEXT NOT NULL,
        forecast_json TEXT NOT NULL,
        PRIMARY KEY(league, game_id, target, model_version)
    )""")
    con.execute("""CREATE TABLE IF NOT EXISTS tennis_forecast_grades(
        league TEXT NOT NULL CHECK(league IN ('atp','wta')),
        game_id TEXT NOT NULL,
        target TEXT NOT NULL,
        model_version TEXT NOT NULL,
        actual_json TEXT NOT NULL,
        scores_json TEXT NOT NULL,
        graded_at TEXT NOT NULL,
        PRIMARY KEY(league, game_id, target, model_version),
        FOREIGN KEY(league, game_id, target, model_version)
          REFERENCES tennis_forecast_locks(league, game_id, target, model_version)
    )""")


def lock_projection(con: sqlite3.Connection, league: str, game_id: str, game_date: str,
                    start_time: str, locked_at: str, projection: dict[str, Any]) -> int:
    """Lock each available target by its own method version; existing locks are immutable."""
    ensure_schema(con)
    versions = projection.get("modelVersions") or {}
    locked = 0
    winner_versions = ((versions.get("winner"), "homeWinProbability"),
                       (versions.get("winnerPointSim"), "homeWinProbabilityPointSim"))
    for version, probability_key in winner_versions:
        probability = projection.get(probability_key)
        if version and probability is not None:
            payload = {"homeWinProbability": probability}
            cur = con.execute("""INSERT OR IGNORE INTO tennis_forecast_locks
                (league,game_id,target,model_version,game_date,start_time,locked_at,forecast_json)
                VALUES(?,?,?,?,?,?,?,?)""",
                              (league, str(game_id), "winner", str(version), game_date, start_time, locked_at,
                               json.dumps(payload, sort_keys=True, separators=(",", ":"))))
            locked += int(cur.rowcount == 1)
    for target, fields in TARGETS.items():
        if target == "winner":
            continue
        version = versions.get({"total_games": "totalGames", "double_faults": "doubleFaults"}.get(target, target))
        if not version:
            continue
        payload = {key: projection.get(key) for key in fields if projection.get(key) is not None}
        if not payload:
            continue
        cur = con.execute("""INSERT OR IGNORE INTO tennis_forecast_locks
            (league,game_id,target,model_version,game_date,start_time,locked_at,forecast_json)
            VALUES(?,?,?,?,?,?,?,?)""",
                          (league, str(game_id), target, str(version), game_date, start_time, locked_at,
                           json.dumps(payload, sort_keys=True, separators=(",", ":"))))
        locked += int(cur.rowcount == 1)
    return locked


def _distribution_scores(distribution: dict[str, Any], outcome: int) -> dict[str, float] | None:
    try:
        probs = {int(k): float(v) for k, v in distribution.items()}
    except (AttributeError, TypeError, ValueError):
        return None
    if not probs or any(not math.isfinite(p) or p < 0 for p in probs.values()):
        return None
    total = sum(probs.values())
    if total <= 0 or abs(total - 1.0) > 1e-5:
        return None
    log_score = -math.log(max(probs.get(outcome, 0.0), 1e-15))
    crps = 0.0
    cdf = 0.0
    for value in range(0, max(max(probs), outcome) + 1):
        cdf += probs.get(value, 0.0)
        crps += (cdf - float(outcome <= value)) ** 2
    expected = sum(value * probability for value, probability in probs.items())
    return {"log_score": log_score, "crps": crps, "absolute_error": abs(expected - outcome),
            "expected": expected}


def _winner_scores(forecast: dict[str, Any], predicted_home_probability: Any, actual_home: bool) -> dict[str, float] | None:
    try:
        p = float(predicted_home_probability)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(p) or not 0 <= p <= 1:
        return None
    y = float(actual_home)
    return {"brier": (p - y) ** 2,
            "log_loss": -math.log(max(p if actual_home else 1.0 - p, 1e-15))}


def grade_final_matches(con: sqlite3.Connection, now: str) -> dict[str, int]:
    """Grade every locked target for which this stored final supplies an outcome."""
    ensure_schema(con)
    report = {"locked": 0, "graded": 0, "awaiting_target": 0}
    rows = con.execute("""SELECT l.*,s.payload AS scoreboard_payload,s.state,
        o.home_aces,o.away_aces,d.home_double_faults,d.away_double_faults
        FROM tennis_forecast_locks l
        JOIN scoreboard_snapshots s ON s.league=l.league AND s.game_id=l.game_id
        LEFT JOIN tennis_match_stats_overrides o ON o.league=l.league AND o.game_id=l.game_id AND o.game_date=l.game_date
        LEFT JOIN tennis_match_df_overrides d ON d.league=l.league AND d.game_id=l.game_id AND d.game_date=l.game_date
        WHERE LOWER(s.state)='post'""").fetchall()
    for row in rows:
        report["locked"] += 1
        try:
            game = json.loads(row["scoreboard_payload"])
            forecast = json.loads(row["forecast_json"])
        except (TypeError, ValueError):
            report["awaiting_target"] += 1
            continue
        home, away = game.get("home") or {}, game.get("away") or {}
        try:
            hs, aws = home.get("sets") or [], away.get("sets") or []
            total_games = sum(int(v) for v in hs + aws) if hs and len(hs) == len(aws) else None
        except (TypeError, ValueError):
            total_games = None
        winner = None
        try:
            if home.get("score") is not None and away.get("score") is not None:
                winner = "home" if float(home["score"]) > float(away["score"]) else "away" if float(away["score"]) > float(home["score"]) else None
        except (TypeError, ValueError):
            pass
        if winner is None and "retir" in str(game.get("status") or "").lower():
            try:
                home_games = sum(int(value) for value in home.get("sets") or [])
                away_games = sum(int(value) for value in away.get("sets") or [])
                if home_games != away_games:
                    winner = "home" if home_games > away_games else "away"
            except (TypeError, ValueError):
                pass
        actuals: dict[str, Any] = {}
        if winner:
            actuals["winner"] = winner
        if total_games is not None:
            actuals["total_games"] = total_games
        if row["home_aces"] is not None and row["away_aces"] is not None:
            actuals["aces"] = {"home": int(row["home_aces"]), "away": int(row["away_aces"])}
        if row["home_double_faults"] is not None and row["away_double_faults"] is not None:
            actuals["double_faults"] = {"home": int(row["home_double_faults"]), "away": int(row["away_double_faults"])}
        target = row["target"]
        if target not in actuals:
            report["awaiting_target"] += 1
            continue
        actual = actuals[target]
        scores: dict[str, Any] = {}
        if target == "winner":
            score = _winner_scores(forecast, forecast.get("homeWinProbability"), actual == "home")
            if score is not None:
                scores.update(score)
        elif target == "total_games":
            score = _distribution_scores(forecast.get("totalGamesDistribution") or {}, int(actual))
            if score:
                scores.update(score)
            if forecast.get("totalGames") is not None:
                scores["mean_absolute_error"] = abs(float(forecast["totalGames"]) - int(actual))
        else:
            metric = "aces" if target == "aces" else "double_faults"
            names = (("home", "homeAcesDistribution", "homeAces"), ("away", "awayAcesDistribution", "awayAces")) if metric == "aces" else (
                ("home", "homeDoubleFaultsDistribution", "homeDoubleFaults"),
                ("away", "awayDoubleFaultsDistribution", "awayDoubleFaults"))
            for side, distribution_key, mean_key in names:
                side_score = _distribution_scores(forecast.get(distribution_key) or {}, int(actual[side]))
                if side_score:
                    scores[side] = side_score
                if forecast.get(mean_key) is not None:
                    scores.setdefault(side, {})["mean_absolute_error"] = abs(float(forecast[mean_key]) - int(actual[side]))
        if not scores:
            report["awaiting_target"] += 1
            continue
        con.execute("""INSERT INTO tennis_forecast_grades
            (league,game_id,target,model_version,actual_json,scores_json,graded_at) VALUES(?,?,?,?,?,?,?)
            ON CONFLICT(league,game_id,target,model_version) DO UPDATE SET
              actual_json=excluded.actual_json,scores_json=excluded.scores_json,graded_at=excluded.graded_at""",
                    (row["league"], row["game_id"], target, row["model_version"],
                     json.dumps(actual, sort_keys=True), json.dumps(scores, sort_keys=True), now))
        report["graded"] += 1
    return report
