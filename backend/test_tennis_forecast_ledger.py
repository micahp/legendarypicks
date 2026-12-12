import json
import sqlite3

from tennis_forecast_ledger import grade_final_matches, lock_projection


def _db():
    con = sqlite3.connect(":memory:")
    con.row_factory = sqlite3.Row
    con.execute("CREATE TABLE scoreboard_snapshots(league TEXT,game_id TEXT,payload TEXT,state TEXT)")
    con.execute("""CREATE TABLE tennis_match_stats_overrides(
        league TEXT,game_date TEXT,game_id TEXT,home_aces INTEGER,away_aces INTEGER)""")
    return con


def _projection(winner_version="elo-v1"):
    return {
        "homeWinProbability": 0.7,
        "homeWinProbabilityPointSim": 0.6,
        "totalGames": 20.5,
        "totalGamesDistribution": {"19": 0.25, "20": 0.5, "21": 0.25},
        "homeAces": 4.0,
        "awayAces": 5.0,
        "homeAcesDistribution": {"3": 0.25, "4": 0.5, "5": 0.25},
        "awayAcesDistribution": {"4": 0.25, "5": 0.5, "6": 0.25},
        "modelVersions": {
            "winner": winner_version,
            "winnerPointSim": "point-sim-v1",
            "totalGames": "games-v1",
            "aces": "aces-v1",
            "doubleFaults": "df-v1",
        },
    }


def test_target_and_version_are_part_of_the_immutable_lock_identity():
    con = _db()
    when = "2026-10-15T12:00:00+00:00"
    assert lock_projection(con, "atp", "g1", "2026-10-15", when, when, _projection()) == 4
    assert lock_projection(con, "atp", "g1", "2026-10-15", when, "later", _projection()) == 0
    assert lock_projection(con, "atp", "g1", "2026-10-15", when, "later", _projection("elo-v2")) == 1
    versions = con.execute("SELECT target,model_version FROM tennis_forecast_locks ORDER BY target,model_version").fetchall()
    assert [(r["target"], r["model_version"]) for r in versions] == [
        ("aces", "aces-v1"), ("total_games", "games-v1"), ("winner", "elo-v1"),
        ("winner", "elo-v2"), ("winner", "point-sim-v1")]


def test_grade_calculates_home_oriented_brier_and_count_distribution_scores():
    con = _db()
    now = "2026-10-16T12:00:00+00:00"
    lock_projection(con, "atp", "g1", "2026-10-15", "start", now, _projection())
    con.execute("INSERT INTO scoreboard_snapshots VALUES(?,?,?,?)", (
        "atp", "g1", json.dumps({"home": {"name": "A", "score": 2, "sets": [6, 6]},
                                  "away": {"name": "B", "score": 0, "sets": [4, 3]}}), "post"))
    con.execute("INSERT INTO tennis_match_stats_overrides VALUES(?,?,?,?,?)", ("atp", "2026-10-15", "g1", 4, 6))

    report = grade_final_matches(con, now)
    assert report == {"locked": 4, "graded": 4, "awaiting_target": 0}
    rows = con.execute("SELECT target,model_version,scores_json FROM tennis_forecast_grades").fetchall()
    scores = {(r["target"], r["model_version"]): json.loads(r["scores_json"]) for r in rows}
    assert abs(scores[("winner", "elo-v1")]["brier"] - 0.09) < 1e-12
    assert abs(scores[("winner", "point-sim-v1")]["brier"] - 0.16) < 1e-12
    assert scores[("total_games", "games-v1")]["expected"] == 20.0
    assert scores[("total_games", "games-v1")]["crps"] == 0.625
    assert scores[("aces", "aces-v1")]["home"]["absolute_error"] == 0.0
    assert scores[("aces", "aces-v1")]["away"]["log_score"] > 0


def test_forecast_without_source_results_is_not_graded_as_zero():
    con = _db()
    when = "2026-10-15T12:00:00+00:00"
    lock_projection(con, "wta", "g2", "2026-10-15", when, when, _projection())
    con.execute("INSERT INTO scoreboard_snapshots VALUES(?,?,?,?)", (
        "wta", "g2", json.dumps({"home": {"score": 2, "sets": [6, 6]},
                                  "away": {"score": 1, "sets": [4, 4]}}), "post"))

    report = grade_final_matches(con, when)
    assert report["graded"] == 3
    assert report["awaiting_target"] == 1
    assert con.execute("SELECT COUNT(*) FROM tennis_forecast_grades WHERE target='aces'").fetchone()[0] == 0
