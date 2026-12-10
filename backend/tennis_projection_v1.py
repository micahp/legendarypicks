"""Free, date-specific tennis projections built from pre-match Sackmann history.

This is a read-only walk-forward forecast. A match's date and later results are
excluded from its training data. Player inputs are Sackmann IDs resolved through
the tennis spine; unresolved IDs simply have no player-level projection.
"""
from __future__ import annotations

import json
import math
import re
import sqlite3
from collections import defaultdict
from itertools import groupby
from typing import Any

import tennis_point_model as point_model
import tennis_match_sim as match_sim

ELO_START = 1500.0
ELO_K = 32.0
P0_SHRINK_MATCHES = 10.0
# Surface values were checked against the 2026 official ATP/WTA calendars. Grand
# Slam format and final-set rules follow the 2026 ITF Grand Slam Rule Book. Names
# are aliases from the ESPN event field; an unknown surface remains unavailable.
EVENT_IDS = {
    "315": {"surface": "Hard", "best_of": 3, "final_set": "tiebreak", "final_set_tiebreak_at": 6},
    "381": {"surface": "Hard", "best_of": 3, "final_set": "tiebreak", "final_set_tiebreak_at": 6},
}
GRAND_SLAMS = {
    "australian open": {"surface": "Hard", "names": ("australian open",)},
    "roland garros": {"surface": "Clay", "names": ("roland garros", "french open")},
    "wimbledon": {"surface": "Grass", "names": ("wimbledon", "the championships")},
    "us open": {"surface": "Hard", "names": ("us open", "united states open")},
}
HISTORY_START = 20200101
TOTAL_GAMES_HISTORY_START = 20000101
TOTAL_GAMES_SUPPORT_MAX = 120
TOTAL_GAMES_DIRICHLET = 0.1
MODEL_VERSIONS = {
    "winner": "global-surface-elo-blend-v1",
    "winnerPointSim": "serve-return-point-simulator-v1",
    "aces": {"atp": "p1-history-exposure-nb-v1", "wta": "p0-match-rate-nb-v1"},
    "doubleFaults": {"atp": "p1-history-exposure-nb-v1", "wta": "p0-match-rate-nb-v1"},
    "totalGames": "historical-format-surface-empirical-v1",
}
P1_SHRINK_MATCHES = 10.0
P1_SHRINK_SERVICE_POINTS = 2000.0


def resolve_event_metadata(tour: str, event_id: str, event_name: str) -> dict[str, Any] | None:
    """Resolve only tournament rules supported by an official source."""
    known = EVENT_IDS.get(str(event_id))
    if known:
        return dict(known)
    name = str(event_name or "").casefold()
    for slug, metadata in GRAND_SLAMS.items():
        if any(alias in name for alias in metadata["names"]):
            return {
                "surface": metadata["surface"],
                "best_of": 5 if tour == "atp" else 3,
                "final_set": "tiebreak",
                "final_set_tiebreak_at": 6,
                "final_set_tiebreak_points": 10,
                "event_key": slug,
            }
    return None


# v1 keeps its own tables so its stored projections and locks never mix with the active v2 rows.
LOCK_TABLE = "tennis_model_locks_v1"


def _ensure_store(con: sqlite3.Connection) -> None:
    con.execute("CREATE TABLE IF NOT EXISTS tennis_projection_days_v1 ("
                "league TEXT NOT NULL, model_day TEXT NOT NULL, computed_at TEXT NOT NULL, "
                "PRIMARY KEY (league, model_day))")
    con.execute("CREATE TABLE IF NOT EXISTS tennis_projection_candidates_v1 ("
                "league TEXT NOT NULL, model_day TEXT NOT NULL, game_id TEXT NOT NULL, projection TEXT NOT NULL, "
                "PRIMARY KEY (league, model_day, game_id))")


def ensure_lock_schema(con: sqlite3.Connection) -> None:
    """Same shape as tennis_model_locks, which holds the active model's locks."""
    con.execute(f"CREATE TABLE IF NOT EXISTS {LOCK_TABLE}("
                "league TEXT NOT NULL,game_date TEXT NOT NULL,game_id TEXT NOT NULL,start_time TEXT NOT NULL,"
                "locked_at TEXT NOT NULL,projection TEXT NOT NULL,model_version TEXT,PRIMARY KEY(league,game_id))")


def needs_projection_refresh(stored: dict[str, Any] | None, matches: list[dict[str, Any]]) -> bool:
    """A stored v1 day is reused unless a match on it has no stored projection."""
    return stored is None or any(str(match.get("gameId")) not in stored for match in matches)


def stored_candidates(con: sqlite3.Connection, league: str, model_day: str) -> dict[str, Any] | None:
    """Projections precomputed for one league and UTC model day, or None if that day was never computed."""
    _ensure_store(con)
    if con.execute("SELECT 1 FROM tennis_projection_days_v1 WHERE league=? AND model_day=?",
                   (league, model_day)).fetchone() is None:
        return None
    rows = con.execute("SELECT game_id, projection FROM tennis_projection_candidates_v1 WHERE league=? AND model_day=?",
                       (league, model_day)).fetchall()
    candidates = {game_id: json.loads(projection) for game_id, projection in rows}
    expected = {
        "winner": MODEL_VERSIONS["winner"],
        "winnerPointSim": MODEL_VERSIONS["winnerPointSim"],
        "aces": MODEL_VERSIONS["aces"][league],
        "doubleFaults": MODEL_VERSIONS["doubleFaults"][league],
        "totalGames": MODEL_VERSIONS["totalGames"],
    }
    if any((candidate.get("modelVersions") or {}) != expected for candidate in candidates.values()):
        return None
    return candidates


def store_candidates(con: sqlite3.Connection, league: str, model_day: str,
                     candidates: dict[str, Any], computed_at: str) -> None:
    """Replace the stored projections for one league and UTC model day."""
    _ensure_store(con)
    con.execute("DELETE FROM tennis_projection_candidates_v1 WHERE league=? AND model_day=?", (league, model_day))
    con.executemany("INSERT INTO tennis_projection_candidates_v1 (league, model_day, game_id, projection) VALUES (?,?,?,?)",
                    [(league, model_day, game_id, json.dumps(projection)) for game_id, projection in candidates.items()])
    con.execute("INSERT OR REPLACE INTO tennis_projection_days_v1 (league, model_day, computed_at) VALUES (?,?,?)",
                (league, model_day, computed_at))


def forget_days(con: sqlite3.Connection, league: str, model_days: list[str]) -> None:
    """Drop stored projections for these days so the next read recomputes them."""
    _ensure_store(con)
    for model_day in model_days:
        con.execute("DELETE FROM tennis_projection_candidates_v1 WHERE league=? AND model_day=?", (league, model_day))
        con.execute("DELETE FROM tennis_projection_days_v1 WHERE league=? AND model_day=?", (league, model_day))


def _logistic(value: float) -> float:
    if value >= 0:
        return 1.0 / (1.0 + math.exp(-value))
    exp_value = math.exp(value)
    return exp_value / (1.0 + exp_value)


def _logit(value: float) -> float:
    value = min(max(value, 1e-9), 1.0 - 1e-9)
    return math.log(value / (1.0 - value))


def _complete(score: str | None) -> bool:
    return score is not None and not any(token in score for token in ("RET", "W/O", "DEF", "ABD"))


def _games_interval(distribution: dict[int, float]) -> list[int] | None:
    if not distribution:
        return None
    lo = hi = None
    cumulative = 0.0
    for games, probability in sorted(distribution.items()):
        cumulative += probability
        if lo is None and cumulative >= 0.10:
            lo = games
        if cumulative >= 0.90:
            hi = games
            break
    return [int(lo), int(hi)] if lo is not None and hi is not None else None


def _total_games_from_score(score: str | None) -> int | None:
    if not _complete(score):
        return None
    without_match_tiebreak = re.sub(r"\[[^\]]*\]", " ", score)
    sets = re.findall(r"(\d+)\s*-\s*(\d+)", without_match_tiebreak)
    if not sets:
        return None
    total = sum(int(home) + int(away) for home, away in sets)
    return total if 0 <= total <= TOTAL_GAMES_SUPPORT_MAX else None


def _historical_total_games_distribution(counts: list[int]) -> dict[str, float]:
    """Smoothed empirical PMF on 0..120, with equal Dirichlet mass per outcome."""
    denominator = len(counts) + TOTAL_GAMES_DIRICHLET * (TOTAL_GAMES_SUPPORT_MAX + 1)
    probabilities = [TOTAL_GAMES_DIRICHLET / denominator] * (TOTAL_GAMES_SUPPORT_MAX + 1)
    for count in counts:
        if 0 <= count <= TOTAL_GAMES_SUPPORT_MAX:
            probabilities[count] += 1.0 / denominator
    return {str(count): probability for count, probability in enumerate(probabilities)}


def _count_distribution(mean: float, dispersion: float, maximum: int) -> dict[str, float]:
    """NB2 predictive count probabilities, truncated only after retaining at least 99.9% mass."""
    if not math.isfinite(mean) or mean < 0 or not math.isfinite(dispersion):
        return {}
    if mean == 0:
        return {"0": 1.0}
    if dispersion <= 1e-9:
        probs = [math.exp(-mean)]
        for count in range(1, maximum + 1):
            probs.append(probs[-1] * mean / count)
    else:
        size = 1.0 / dispersion
        log_p = math.log(size / (size + mean))
        log_q = math.log(mean / (size + mean))
        probs = [math.exp(size * log_p)]
        for count in range(1, maximum + 1):
            probs.append(probs[-1] * ((count - 1 + size) / count) * math.exp(log_q))
    total = sum(probs)
    if total <= 0:
        return {}
    # Store the overflow tail in the last bin so the released distribution sums to one.
    probs[-1] += max(0.0, 1.0 - total)
    total = sum(probs)
    return {str(i): p / total for i, p in enumerate(probs)}


def _count_dispersion(counts: list[float]) -> float:
    """Method-of-moments NB2 dispersion from prior complete match counts."""
    if len(counts) < 2:
        return 0.0
    mean = sum(counts) / len(counts)
    if mean <= 0:
        return 0.0
    variance = sum((value - mean) ** 2 for value in counts) / (len(counts) - 1)
    return max(0.0, (variance - mean) / (mean * mean))


def project_day(con: sqlite3.Connection, tour: str, day: str, matches: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Return forecasts keyed by ESPN game ID, using data dated before `day`."""
    cutoff = int(day.replace("-", ""))
    table = f"tennis_{tour}_matches"
    sql = (
        f"SELECT tourney_date,surface,winner_id,loser_id,best_of,score,"
        f"w_svpt,w_1stWon,w_2ndWon,l_svpt,l_1stWon,l_2ndWon,w_ace,l_ace,w_df,l_df "
        f"FROM {table} WHERE {point_model.TOUR_FILTER[tour]} AND tourney_date BETWEEN ? AND ? "
        "AND winner_id IS NOT NULL AND loser_id IS NOT NULL ORDER BY tourney_date,match_num"
    )

    global_elo: dict[str, float] = defaultdict(lambda: ELO_START)
    surface_elo: dict[tuple[str, str], float] = defaultdict(lambda: ELO_START)
    state = point_model.OnlineStats(baseline_years=0, half_life_years=None, player_half_life=2.0)
    format_count: dict[int, int] = defaultdict(int)
    format_aces: dict[int, float] = defaultdict(float)
    df_format_count: dict[int, int] = defaultdict(int)
    player_count: dict[tuple[str, int], int] = defaultdict(int)
    df_player_count: dict[tuple[str, int], int] = defaultdict(int)
    player_aces: dict[tuple[str, int], float] = defaultdict(float)
    player_dfs: dict[tuple[str, int], float] = defaultdict(float)
    player_svpt: dict[tuple[str, int], float] = defaultdict(float)
    player_match_points: dict[tuple[str, int], float] = defaultdict(float)
    player_df_svpt: dict[tuple[str, int], float] = defaultdict(float)
    player_df_match_points: dict[tuple[str, int], float] = defaultdict(float)
    format_svpt: dict[int, float] = defaultdict(float)
    format_match_points: dict[int, float] = defaultdict(float)
    format_df_svpt: dict[int, float] = defaultdict(float)
    format_df_match_points: dict[int, float] = defaultdict(float)
    format_dfs: dict[int, float] = defaultdict(float)
    observed_aces: list[float] = []
    observed_dfs: list[float] = []
    total_games_by_surface: dict[tuple[int, str], list[int]] = defaultdict(list)
    total_games_by_format: dict[int, list[int]] = defaultdict(list)
    overall_count = overall_aces = 0.0

    total_games_sql = (
        f"SELECT best_of,surface,score FROM {table} WHERE {point_model.TOUR_FILTER[tour]} "
        "AND tourney_date BETWEEN ? AND ? AND winner_id IS NOT NULL AND loser_id IS NOT NULL "
        "ORDER BY tourney_date,match_num"
    )
    for historical_best_of, historical_surface, score in con.execute(
            total_games_sql, (TOTAL_GAMES_HISTORY_START, cutoff - 1)):
        historical_best_of = int(historical_best_of or 3)
        actual_games = _total_games_from_score(score) if _complete(score) else None
        if historical_best_of in (3, 5) and actual_games is not None:
            total_games_by_surface[(historical_best_of, str(historical_surface or ""))].append(actual_games)
            total_games_by_format[historical_best_of].append(actual_games)

    history_rows = con.execute(sql, (HISTORY_START, cutoff - 1))
    for _, rows_for_day in groupby(history_rows, key=lambda item: item[0]):
        day_rows = list(rows_for_day)
        global_updates = []
        surface_updates = []
        for row in day_rows:
            winner, loser, surface = str(row[2]), str(row[3]), str(row[1] or "")
            expected = _logistic((global_elo[winner] - global_elo[loser]) * math.log(10.0) / 400.0)
            global_updates.append((winner, loser, ELO_K * (1.0 - expected)))
            if surface:
                expected_surface = _logistic(
                    (surface_elo[(winner, surface)] - surface_elo[(loser, surface)]) * math.log(10.0) / 400.0
                )
                surface_updates.append((winner, loser, surface, ELO_K * (1.0 - expected_surface)))
        # No match on a date informs another match from that same date.
        for winner, loser, delta in global_updates:
            global_elo[winner] += delta
            global_elo[loser] -= delta
        for winner, loser, surface, delta in surface_updates:
            surface_elo[(winner, surface)] += delta
            surface_elo[(loser, surface)] -= delta

        for row in day_rows:
            date, surface, winner, loser, best_of, score = row[:6]
            winner, loser = str(winner), str(loser)
            best_of = int(best_of or 3)
            surface = str(surface or "")
            wsv, w1, w2, lsv, l1, l2 = row[6:12]
            wace, lace, wdf, ldf = row[12:16]
            if _complete(score) and None not in (wace, lace):
                format_count[best_of] += 2
                format_aces[best_of] += float(wace) + float(lace)
                player_count[(winner, best_of)] += 1
                player_count[(loser, best_of)] += 1
                player_aces[(winner, best_of)] += float(wace)
                player_aces[(loser, best_of)] += float(lace)
                player_svpt[(winner, best_of)] += float(wsv or 0)
                player_svpt[(loser, best_of)] += float(lsv or 0)
                player_match_points[(winner, best_of)] += float(wsv or 0) + float(lsv or 0)
                player_match_points[(loser, best_of)] += float(wsv or 0) + float(lsv or 0)
                format_svpt[best_of] += float(wsv or 0) + float(lsv or 0)
                format_match_points[best_of] += float(wsv or 0) + float(lsv or 0)
                observed_aces.extend((float(wace), float(lace)))
                overall_count += 2
                overall_aces += float(wace) + float(lace)
            if _complete(score) and wdf is not None and ldf is not None:
                df_format_count[best_of] += 2
                format_dfs[best_of] += float(wdf) + float(ldf)
                df_player_count[(winner, best_of)] += 1
                df_player_count[(loser, best_of)] += 1
                player_dfs[(winner, best_of)] += float(wdf)
                player_dfs[(loser, best_of)] += float(ldf)
                player_df_svpt[(winner, best_of)] += float(wsv or 0)
                player_df_svpt[(loser, best_of)] += float(lsv or 0)
                player_df_match_points[(winner, best_of)] += float(wsv or 0) + float(lsv or 0)
                player_df_match_points[(loser, best_of)] += float(wsv or 0) + float(lsv or 0)
                format_df_svpt[best_of] += float(wsv or 0) + float(lsv or 0)
                format_df_match_points[best_of] += float(wsv or 0) + float(lsv or 0)
                observed_dfs.extend((float(wdf), float(ldf)))
            if (surface and _complete(score) and None not in (wsv, w1, w2, lsv, l1, l2)
                    and wsv > 0 and lsv > 0):
                state.add((int(date), surface, winner, loser, wsv, w1, w2, lsv, l1, l2))

    state.expire(cutoff)
    source_ids: dict[str, str] = {}
    for match in matches:
        for side in ("home", "away"):
            identity = (match.get("identity") or {}).get(side) or {}
            if identity.get("espn_id") and identity.get("sackmann_player_id"):
                source_ids[str(identity["espn_id"])] = str(identity["sackmann_player_id"])

    out: dict[str, dict[str, Any]] = {}
    for match in matches:
        event_id = str(match.get("tournamentId") or "")
        event_rules = resolve_event_metadata(tour, event_id, str(match.get("event") or ""))
        surface = event_rules["surface"] if event_rules else None
        best_of = int(event_rules["best_of"]) if event_rules else 3
        sides = {}
        for side in ("home", "away"):
            athlete_id = str(match.get(f"{side}AthleteId") or "")
            sides[side] = source_ids.get(athlete_id)
        home_id, away_id = sides["home"], sides["away"]

        projection: dict[str, Any] = {
            "probability": None,
            "homeWinProbability": None,
            "homeWinProbabilityPointSim": None,
            "projectedWinner": None,
            "homeAces": None,
            "awayAces": None,
            "homeAcesDistribution": None,
            "awayAcesDistribution": None,
            "homeDoubleFaults": None,
            "awayDoubleFaults": None,
            "homeDoubleFaultsDistribution": None,
            "awayDoubleFaultsDistribution": None,
            "totalGames": None,
            "totalGamesInterval": None,
            "totalGamesDistribution": None,
            "totalGamesLabel": None,
            "unavailableReason": None,
            "modelVersion": "tennis-global-surface-elo-blend-v1",
            "modelVersions": {
                "winner": MODEL_VERSIONS["winner"],
                "winnerPointSim": MODEL_VERSIONS["winnerPointSim"],
                "aces": MODEL_VERSIONS["aces"][tour],
                "doubleFaults": MODEL_VERSIONS["doubleFaults"][tour],
                "totalGames": MODEL_VERSIONS["totalGames"],
            },
        }
        if home_id and away_id:
            p_global = _logistic((global_elo[home_id] - global_elo[away_id]) * math.log(10.0) / 400.0)
            p_surface = (
                _logistic((surface_elo[(home_id, surface)] - surface_elo[(away_id, surface)]) * math.log(10.0) / 400.0)
                if surface else p_global
            )
            p_home = _logistic(0.5 * (_logit(p_global) + _logit(p_surface)))
            projection["homeWinProbability"] = p_home
            projection["probability"] = p_home if p_home >= 0.5 else 1.0 - p_home
            projection["projectedWinner"] = match["home"] if p_home >= 0.5 else match["away"]

            # Independent challenger: estimate each player's point-win rate from
            # the pre-match serve/return model, then integrate exact match rules.
            # Unknown event rules stay unavailable rather than assuming BO3.
            if surface and event_rules:
                serve_home = point_model.point_prob(
                    state.serve(home_id, surface, 250.0),
                    state.returns(away_id, surface, 250.0), state.baseline(surface))
                serve_away = point_model.point_prob(
                    state.serve(away_id, surface, 250.0),
                    state.returns(home_id, surface, 250.0), state.baseline(surface))
                rules = {"bestOf": best_of, "finalSet": event_rules["final_set"],
                         "finalSetTiebreakAt": event_rules["final_set_tiebreak_at"]}
                if event_rules.get("final_set_tiebreak_points"):
                    rules["finalSetTiebreakPoints"] = event_rules["final_set_tiebreak_points"]
                first_home = match_sim.match_distribution(serve_home, serve_away, rules, "A")
                first_away = match_sim.match_distribution(serve_home, serve_away, rules, "B")
                if max(first_home["unresolved"], first_away["unresolved"]) <= 1e-6:
                    projection["homeWinProbabilityPointSim"] = 0.5 * (first_home["p_a"] + first_away["p_a"])

            tour_mean = format_aces[best_of] / format_count[best_of] if format_count[best_of] else (
                overall_aces / overall_count if overall_count else None
            )
            if tour_mean is not None:
                for side, pid, field in (("home", home_id, "homeAces"), ("away", away_id, "awayAces")):
                    n = player_count[(pid, best_of)]
                    p0_mean = (player_aces[(pid, best_of)] + P0_SHRINK_MATCHES * tour_mean) / (n + P0_SHRINK_MATCHES)
                    mean = p0_mean
                    df_n = df_player_count[(pid, best_of)]
                    df_tour_mean = (format_dfs[best_of] / df_format_count[best_of]
                                    if df_format_count[best_of] else 0.0)
                    df_p0_mean = (player_dfs[(pid, best_of)] + P0_SHRINK_MATCHES * df_tour_mean) / (
                        df_n + P0_SHRINK_MATCHES)
                    if tour == "atp":
                        tour_rate_ace = format_aces[best_of] / format_svpt[best_of] if format_svpt[best_of] else 0.0
                        tour_rate_df = format_dfs[best_of] / format_df_svpt[best_of] if format_df_svpt[best_of] else 0.0
                        rate_ace = (player_aces[(pid, best_of)] + P1_SHRINK_SERVICE_POINTS * tour_rate_ace) / (
                            player_svpt[(pid, best_of)] + P1_SHRINK_SERVICE_POINTS)
                        rate_df = (player_dfs[(pid, best_of)] + P1_SHRINK_SERVICE_POINTS * tour_rate_df) / (
                            player_df_svpt[(pid, best_of)] + P1_SHRINK_SERVICE_POINTS)
                        tour_side_svpt = format_svpt[best_of] / format_count[best_of]
                        tour_match_svpt = format_match_points[best_of] / (format_count[best_of] / 2)
                        player_side_svpt = (player_svpt[(pid, best_of)] + P1_SHRINK_MATCHES * tour_side_svpt) / (
                            n + P1_SHRINK_MATCHES)
                        opponent = away_id if side == "home" else home_id
                        opponent_n = player_count[(opponent, best_of)]
                        opponent_match_mean = (player_match_points[(opponent, best_of)] +
                                               P1_SHRINK_MATCHES * tour_match_svpt) / (opponent_n + P1_SHRINK_MATCHES)
                        expected_svpt = player_side_svpt * opponent_match_mean / tour_match_svpt
                        mean = expected_svpt * rate_ace
                    ace_dispersion = _count_dispersion(observed_aces)
                    ace_max = max(60, int(mean + 12 * math.sqrt(mean + mean * mean * ace_dispersion)))
                    projection[side + "AcesDistribution"] = _count_distribution(
                        mean, ace_dispersion, ace_max)
                    projection[field] = mean
                    if df_format_count[best_of] and format_df_svpt[best_of] > 0:
                        if tour == "atp":
                            df_tour_side_svpt = format_df_svpt[best_of] / df_format_count[best_of]
                            df_tour_match_svpt = format_df_match_points[best_of] / (df_format_count[best_of] / 2)
                            df_player_side_svpt = (player_df_svpt[(pid, best_of)] +
                                                   P1_SHRINK_MATCHES * df_tour_side_svpt) / (
                                                       df_n + P1_SHRINK_MATCHES)
                            df_opponent_n = df_player_count[(opponent, best_of)]
                            df_opponent_match_mean = (player_df_match_points[(opponent, best_of)] +
                                                      P1_SHRINK_MATCHES * df_tour_match_svpt) / (
                                                          df_opponent_n + P1_SHRINK_MATCHES)
                            expected_df_svpt = (df_player_side_svpt * df_opponent_match_mean / df_tour_match_svpt
                                                if df_tour_match_svpt else 0.0)
                            df_p0_mean = expected_df_svpt * rate_df
                        df_field = "homeDoubleFaults" if side == "home" else "awayDoubleFaults"
                        projection[df_field] = df_p0_mean
                        df_dispersion = _count_dispersion(observed_dfs)
                        df_max = max(45, int(df_p0_mean + 12 * math.sqrt(
                            df_p0_mean + df_p0_mean * df_p0_mean * df_dispersion)))
                        projection[side + "DoubleFaultsDistribution"] = _count_distribution(
                            df_p0_mean, df_dispersion, df_max)

            if event_rules and surface:
                historical = total_games_by_surface[(best_of, surface)]
                if len(historical) < 100:
                    historical = total_games_by_format[best_of]
                if historical:
                    distribution = _historical_total_games_distribution(historical)
                    projection["totalGames"] = sum(
                        int(count) * probability for count, probability in distribution.items())
                    projection["totalGamesInterval"] = _games_interval(
                        {int(count): probability for count, probability in distribution.items()})
                    projection["totalGamesDistribution"] = distribution
            elif not event_rules:
                projection["totalGamesLabel"] = "Event surface is not mapped yet."
        else:
            projection["unavailableReason"] = "One or both player IDs are not mapped through the tennis spine."

        out[str(match["gameId"])] = projection
    return out
