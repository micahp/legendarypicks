"""A preview is written for the game about to be played, from facts true of it.

NBA 401902644 (Heat at Raptors in Quebec City, preseason, 2026-10-03) carried a preview written on
2026-08-17 from last season's final records, streaks and form, framed as a standings
race, and cached as final. Three rules close it: no preview more than
PREVIEW_HORIZON_HOURS before tip (and a cached one written earlier is not served),
no records/form when the standings are another season's, and a preseason game is
grounded as an exhibition with no stakes.
"""
import datetime as dt
import sqlite3

import pytest

import core_stories as cs

NOW = dt.datetime(2026, 10, 2, 20, 0, tzinfo=dt.timezone.utc)
DETERMINISTIC_PREGAME = cs._deterministic_pregame_story


def test_too_early_beyond_the_horizon():
    assert cs._too_early_for_preview("2026-10-08T23:30:00Z", now=NOW) is True
    assert cs._too_early_for_preview("2026-10-03T23:30:00Z", now=NOW) is False
    assert cs._too_early_for_preview(None, now=NOW) is False
    assert cs._too_early_for_preview("garbage", now=NOW) is False


def test_preview_written_seven_weeks_early_is_not_final():
    assert cs._preview_written_too_early("2026-08-17 14:02:11", "2026-10-03T23:30Z") is True
    assert cs._preview_written_too_early("2026-10-03 09:00:00", "2026-10-03T23:30Z") is False
    assert cs._preview_written_too_early(None, "2026-10-03T23:30Z") is False


def test_standings_from_another_season():
    assert cs._standings_out_of_season(2026, 2027) is True
    assert cs._standings_out_of_season(2026, 2026) is False
    assert cs._standings_out_of_season(None, 2027) is False


def _db(tmp_path):
    path = str(tmp_path / "s.db")
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE player_game_logs(player_id INT, league TEXT, season INT, team TEXT, "
                "game_date TEXT, game_no INT, stats TEXT)")
    con.execute("CREATE TABLE players(id INT, name TEXT)")
    con.execute("CREATE TABLE props(id INT, game_id INT, player_id INT, market TEXT, side TEXT, line REAL)")
    con.execute("CREATE TABLE prop_games(id INT, league TEXT, espn_event_id TEXT)")
    con.execute("CREATE TABLE scoreboard_snapshots(league TEXT, game_id TEXT, state TEXT, "
                "payload TEXT, fetched_at TEXT)")
    con.commit()
    con.close()
    return path


def _open(path):
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    return con


@pytest.fixture
def harness(tmp_path, monkeypatch):
    import _core
    import espn_client as espn
    import stakes
    path = _db(tmp_path)
    seen = {"grounding": [], "stakes": 0}
    monkeypatch.setattr(_core, "_db", lambda: _open(path))
    monkeypatch.setattr(cs, "_deterministic_pregame_story", lambda *args, **kwargs: None)
    monkeypatch.setattr(_core, "_deepseek_chat",
                        lambda system, grounding: seen["grounding"].append(grounding) or "STORY")
    monkeypatch.setattr(espn, "game_result", lambda lg, gid: {"state": "pre", "home": "MIA"})
    monkeypatch.setattr(espn, "summary", lambda lg, gid: {
        "header": {"season": {"year": 2027, "type": seen.get("type", 1), "name": "2026-27 Preseason"}},
        "lastFiveGames": [{"team": {"displayName": "Miami Heat"},
                           "events": [{"gameResult": "W", "score": "110-100", "gameDate": "2026-04-12T23:00Z",
                                       "opponent": {"abbreviation": "ORL"}}]}]})
    def table(*args, **kwargs):
        return {"season": seen.get("standings_season", 2026),
                "teams": [{"abbrev": "MIA", "name": "Miami Heat", "wins": 37, "losses": 45, "win_pct": 0.451,
                           "streak": "W1", "last10": "5-5", "differential": -1.2}]}

    # NBA standings come from our schedule now, so the table is served there; ESPN stays stubbed for the other leagues.
    monkeypatch.setattr(espn, "team_strength_standings", table)
    monkeypatch.setattr(cs, "_nba_standings_for_season", lambda season: table())
    monkeypatch.setattr(cs, "_nba_facts_as_of_now", lambda: None)
    monkeypatch.setattr(stakes, "for_matchup",
                        lambda *a: seen.__setitem__("stakes", seen["stakes"] + 1) or ["race line"])
    return path, seen


def _gen(start, state="pre"):
    return cs.generate_game_story("nba", "401902644", home="MIA", away="TOR", state=state, start_time=start)


def _soon():
    return (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=20)).strftime("%Y-%m-%dT%H:%MZ")


def _far():
    return (dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=10)).strftime("%Y-%m-%dT%H:%MZ")


def test_no_preview_written_beyond_the_horizon(harness):
    path, seen = harness
    out = _gen(_far())
    assert out["story"] is None and seen["grounding"] == []


def test_preseason_with_nothing_to_say_writes_nothing(harness):
    path, seen = harness
    out = _gen(_soon())
    assert out["story"] is None and seen["grounding"] == [] and seen["stakes"] == 0


def test_preseason_grounding_drops_last_season_but_keeps_current_form(harness, monkeypatch):
    import player_form
    path, seen = harness
    monkeypatch.setattr(player_form, "lines", lambda *a, **k: ["Bam Adebayo: 18 pts Oct 1"])
    monkeypatch.setattr(cs, "_logs_predate_season", lambda *a: False)
    _gen(_soon())
    g = seen["grounding"][-1]
    assert "37-45" not in g and "W1" not in g and "ORL" not in g
    assert "no games played yet this season" in g and "PRESEASON EXHIBITION" in g
    assert seen["stakes"] == 0


def test_rolled_over_table_of_zeros_is_no_record(harness, monkeypatch):
    path, seen = harness
    seen["standings_season"] = 2027
    monkeypatch.setattr(cs, "_nba_standings_for_season", lambda season: {
        "season": 2027, "teams": [{"abbrev": ab, "name": ab, "wins": 0, "losses": 0, "win_pct": 0}
                                  for ab in ("ATL", "BOS", "MIA", "TOR")]})
    out = _gen(_soon())
    assert out["story"] is None and seen["grounding"] == []


def test_in_season_records_still_flow(harness):
    path, seen = harness
    seen["type"], seen["standings_season"] = 2, 2027
    _gen(_soon())
    g = seen["grounding"][-1]
    assert "37-45" in g and "PRESEASON" not in g


def test_preview_cached_seven_weeks_early_is_rewritten_inside_the_window(harness):
    path, seen = harness
    con = _open(path)
    con.execute("CREATE TABLE game_story(league TEXT, game_id TEXT, story TEXT, generated_at TEXT, "
                "has_form INTEGER DEFAULT 0, has_stakes INTEGER DEFAULT 0, form_suppressed INTEGER DEFAULT 0, "
                "PRIMARY KEY(league, game_id))")
    con.execute("INSERT INTO game_story VALUES ('nba','401902644','OLD STANDINGS RACE','2026-08-17 14:02:11',1,1,0)")
    con.commit()
    con.close()
    seen["type"], seen["standings_season"] = 2, 2027
    out = _gen(_soon())
    assert out["story"] == "STORY" and len(seen["grounding"]) == 1


def test_stored_preview_with_nothing_behind_it_is_dropped(harness):
    path, seen = harness
    con = _open(path)
    con.execute("CREATE TABLE game_story(league TEXT, game_id TEXT, story TEXT, generated_at TEXT, "
                "has_form INTEGER DEFAULT 0, has_stakes INTEGER DEFAULT 0, form_suppressed INTEGER DEFAULT 0, "
                "PRIMARY KEY(league, game_id))")
    con.execute("INSERT INTO game_story VALUES ('nba','401902644','RANKED SEVENTH','2026-10-03 01:10:11',1,0,1)")
    con.commit()
    con.close()
    out = cs.generate_game_story("nba", "401902644", refresh=True, home="MIA", away="TOR",
                                 state="pre", start_time=_soon())
    assert out["story"] is None
    assert _open(path).execute("SELECT COUNT(*) FROM game_story").fetchone()[0] == 0


def test_preview_cached_too_early_is_not_served_while_still_too_early(harness):
    path, seen = harness
    con = _open(path)
    con.execute("CREATE TABLE game_story(league TEXT, game_id TEXT, story TEXT, generated_at TEXT, "
                "has_form INTEGER DEFAULT 0, has_stakes INTEGER DEFAULT 0, form_suppressed INTEGER DEFAULT 0, "
                "PRIMARY KEY(league, game_id))")
    con.execute("INSERT INTO game_story VALUES ('nba','401902644','OLD STANDINGS RACE','2026-08-17 14:02:11',1,1,0)")
    con.commit()
    con.close()
    out = _gen(_far())
    assert out["story"] is None and seen["grounding"] == []


def test_upcoming_nba_preview_uses_deterministic_store_without_replacing_llm_cache(
    harness, monkeypatch
):
    import _core
    import espn_client as espn
    import story_engine_runtime as runtime

    path, seen = harness
    con = _open(path)
    con.execute("CREATE TABLE game_story(league TEXT, game_id TEXT, story TEXT, generated_at TEXT, "
                "PRIMARY KEY(league,game_id))")
    con.execute("INSERT INTO game_story VALUES ('nba','401902644','Saved LLM baseline','2026-10-02 19:00:00')")
    con.commit()
    con.close()

    monkeypatch.setattr(cs, "_deterministic_pregame_story", DETERMINISTIC_PREGAME)
    monkeypatch.setenv("LP_DETERMINISTIC_STORY_ENGINE", "1")
    monkeypatch.setattr(cs, "_story_engine_game_context", lambda *args: {
        "league": "nba", "game_id": "401902644", "season": 2027,
        "home": "MIA", "away": "TOR", "state": "pre", "start_utc": _soon(),
    })
    monkeypatch.setattr(_core, "DB", path)
    monkeypatch.setattr(espn, "game_result", lambda *args: (_ for _ in ()).throw(
        AssertionError("deterministic preview must not request ESPN")))
    bundle = {"league": "nba", "game_id": "401902644", "season": 2027,
              "away": "TOR", "home": "MIA", "start_utc": _soon(), "as_of": "cutoff",
              "teams": {}, "league_standings": [], "players": []}
    monkeypatch.setattr(runtime.story_engine, "collect_story_facts", lambda *a, **k: bundle)
    renders = []
    monkeypatch.setattr(runtime.story_engine, "generate_story", lambda *_: renders.append(1) or {
        "story": "CPU deterministic preview.", "angle": {"kind": "matchup"},
        "manifest": {"selected_facts": [], "omitted_facts": []},
    })
    monkeypatch.setattr(runtime, "_quality_record", lambda *_: {
        "gate": "eligible", "score": 90, "hard_failures": [],
    })

    first = _gen(_soon())
    second = _gen(_soon())
    assert first["story"] == "CPU deterministic preview."
    assert first["generator"] == "deterministic" and first["cached"] is False
    assert second["story"] == first["story"] and second["cached"] is True
    assert len(renders) == 1 and seen["grounding"] == []

    con = _open(path)
    assert con.execute("SELECT story FROM game_story WHERE league='nba' AND game_id='401902644'").fetchone()[0] == "Saved LLM baseline"
    stored = con.execute(
        "SELECT story,facts_as_of,input_sha256,evidence_json FROM game_story_deterministic "
        "WHERE league='nba' AND game_id='401902644'").fetchone()
    con.close()
    assert stored[0] == "CPU deterministic preview."
    assert stored[1] and len(stored[2]) == 64 and '"manifest"' in stored[3]
    con = _open(path)
    assert con.execute(
        "SELECT COUNT(*) FROM game_story_deterministic_history WHERE league='nba' AND game_id='401902644'"
    ).fetchone()[0] == 1
    con.close()


def test_story_engine_context_uses_local_schedule_and_snapshot_only(harness, monkeypatch):
    import espn_client as espn
    path, _ = harness
    con = _open(path)
    con.execute("CREATE TABLE nba_schedule(game_id TEXT, espn TEXT, season INTEGER, home_team TEXT, "
                "away_team TEXT, start_utc TEXT, game_date TEXT, ingested_at TEXT, source TEXT)")
    con.execute("INSERT INTO nba_schedule VALUES ('NBA1','401902644',2027,'MIA','TOR',?,?,?,?)",
                (_soon(), "2026-10-02", "2026-10-02 18:00:00", "test"))
    con.commit()
    con.close()
    monkeypatch.setattr(espn, "summary", lambda *a: (_ for _ in ()).throw(
        AssertionError("local context lookup must not request ESPN")))
    game = cs._story_engine_game_context("nba", "401902644", None, None, None, None)
    assert game["season"] == 2027
    assert (game["home"], game["away"]) == ("MIA", "TOR")
    assert game["start_utc"] == _soon()


def test_nfl_engine_context_uses_captured_kickoff_without_network(harness, monkeypatch):
    import json
    import espn_client as espn
    path, _ = harness
    con = _open(path)
    con.execute("CREATE TABLE nfl_schedule(game_id TEXT, espn TEXT, season INTEGER, home_team TEXT, "
                "away_team TEXT, gameday TEXT, ingested_at TEXT, source TEXT)")
    con.execute("INSERT INTO nfl_schedule VALUES ('2026_09_BUF_KC','401900099',2026,'KC','BUF','2026-11-08',?,?)",
                ("2026-10-29 18:00:00", "test"))
    con.execute("ALTER TABLE scoreboard_snapshots ADD COLUMN start_time TEXT")
    con.execute(
        "INSERT INTO scoreboard_snapshots(league,game_id,state,payload,fetched_at,start_time) "
        "VALUES (?,?,?,?,?,?)",
        ("nfl", "401900099", "pre", json.dumps({
            "home": {"abbrev": "KC"}, "away": {"abbrev": "BUF"},
        }), "2026-11-03T10:00:00Z", _soon()),
    )
    con.commit()
    con.close()
    monkeypatch.setattr(espn, "summary", lambda *a: (_ for _ in ()).throw(
        AssertionError("captured NFL context must not request ESPN")))
    game = cs._story_engine_game_context("nfl", "401900099", None, None, None, None)
    assert game["season"] == 2026
    assert (game["home"], game["away"]) == ("KC", "BUF")
    assert game["state"] == "pre" and game["start_utc"] == _soon()
    newer_start = (dt.datetime.fromisoformat(_soon().replace("Z", "+00:00"))
                   + dt.timedelta(minutes=15)).isoformat(timespec="seconds").replace("+00:00", "Z")
    request_game = cs._story_engine_game_context(
        "nfl", "401900099", None, None, None, newer_start)
    kickoff_evidence = next(row for row in request_game["matchup_evidence"]
                            if row["id"].startswith("nfl_kickoff:"))
    assert kickoff_evidence["available_at"] == "request_observation"


def test_kick_skips_games_beyond_the_horizon(monkeypatch, harness, exercise_story_warming):
    started = []
    monkeypatch.setattr(cs._threading, "Thread", lambda target, daemon: started.append(target) or type(
        "T", (), {"start": lambda self: None})())
    cs.kick_game_stories("nba", [
        {"game_id": "far", "home": {"abbrev": "MIA"}, "away": {"abbrev": "TOR"}, "state": "pre", "date": _far()},
        {"game_id": "soon", "home": {"abbrev": "MIA"}, "away": {"abbrev": "TOR"}, "state": "pre", "date": _soon()},
    ])
    # Story generations only; the story-lead warmer runs on its own thread.
    assert len([t for t in started if "kick_game_stories" in t.__qualname__]) == 1


def test_scoreboard_ingest_rechecks_cached_deterministic_previews(
    monkeypatch, harness, exercise_story_warming
):
    path, _ = harness
    con = _open(path)
    con.execute("CREATE TABLE game_story_deterministic(league TEXT,game_id TEXT,story TEXT,generated_at TEXT)")
    con.execute(
        "INSERT INTO game_story_deterministic VALUES (?,?,?,datetime('now'))",
        ("nba", "cached", "Saved CPU preview"),
    )
    con.commit()
    con.close()
    monkeypatch.setenv("LP_DETERMINISTIC_STORY_ENGINE", "1")
    scheduled = []
    monkeypatch.setattr(cs._threading, "Thread", lambda target, daemon=True: scheduled.append(target) or type(
        "T", (), {"start": lambda self: None})())

    cs.kick_game_stories("nba", [
        {"game_id": "cached", "home": {"abbrev": "MIA"}, "away": {"abbrev": "TOR"},
         "state": "pre", "date": _soon()},
    ], refresh_evidence=True)

    assert len(scheduled) == 1


def test_scoreboard_refresh_skips_recent_checks_and_prioritizes_unchecked_games(
    monkeypatch, harness, exercise_story_warming
):
    path, _ = harness
    con = _open(path)
    con.execute("CREATE TABLE game_story_deterministic(league TEXT,game_id TEXT,story TEXT,"
                "generated_at TEXT,last_checked_at TEXT)")
    now = dt.datetime.now(dt.timezone.utc)
    generated_at = now.strftime("%Y-%m-%d %H:%M:%S")
    recently_checked = generated_at
    checked_long_ago = (now - dt.timedelta(minutes=2)).strftime("%Y-%m-%d %H:%M:%S")
    con.executemany(
        "INSERT INTO game_story_deterministic VALUES (?,?,?,?,?)",
        [
            ("nba", "recent-a", "Saved CPU preview", generated_at, recently_checked),
            ("nba", "recent-b", "Saved CPU preview", generated_at, recently_checked),
            ("nba", "recent-c", "Saved CPU preview", generated_at, recently_checked),
            ("nba", "old-check", "Saved CPU preview", generated_at, checked_long_ago),
        ],
    )
    con.commit()
    con.close()
    monkeypatch.setenv("LP_DETERMINISTIC_STORY_ENGINE", "1")
    scheduled = []
    monkeypatch.setattr(cs._threading, "Thread", lambda target, daemon=True: scheduled.append(target) or type(
        "T", (), {"start": lambda self: None})())

    cs.kick_game_stories("nba", [
        {"game_id": game_id, "home": {"abbrev": "MIA"}, "away": {"abbrev": "TOR"},
         "state": "pre", "date": _soon()}
        for game_id in ("recent-a", "recent-b", "recent-c", "old-check")
    ], refresh_evidence=True)

    assert len(scheduled) == 1


def test_scoreboard_refresh_cools_down_failed_games_without_accepted_cache(
    monkeypatch, harness, exercise_story_warming
):
    import threading

    path, _ = harness
    con = _open(path)
    con.execute("CREATE TABLE game_story_deterministic_failure_cooldowns("
                "league TEXT,game_id TEXT,last_failed_at TEXT,PRIMARY KEY(league,game_id))")
    con.executemany(
        "INSERT INTO game_story_deterministic_failure_cooldowns VALUES (?, ?, ?)",
        [
            ("nba", "failed-recent", ""),
            ("nba", "failed-old", ""),
        ],
    )
    # Bind timestamps through SQLite so the due check receives ISO-like UTC values.
    con.execute(
        "UPDATE game_story_deterministic_failure_cooldowns SET last_failed_at=datetime('now') "
        "WHERE game_id='failed-recent'")
    con.execute(
        "UPDATE game_story_deterministic_failure_cooldowns "
        "SET last_failed_at=datetime('now','-2 minutes') WHERE game_id='failed-old'")
    con.commit()
    con.close()
    monkeypatch.setenv("LP_DETERMINISTIC_STORY_ENGINE", "1")
    monkeypatch.setattr(cs, "_story_inflight", set())
    monkeypatch.setattr(cs, "_story_lock", threading.Lock())
    scheduled = []
    monkeypatch.setattr(cs._threading, "Thread", lambda target, daemon=True: scheduled.append(target) or type(
        "T", (), {"start": lambda self: None})())

    games = [
        {"game_id": game_id, "home": {"abbrev": "MIA"}, "away": {"abbrev": "TOR"},
         "state": "pre", "date": _soon()}
        for game_id in ("failed-recent", "failed-old", "never-failed")
    ]
    cs.kick_game_stories("nba", games, refresh_evidence=True)

    assert len(scheduled) == 2
    assert cs._story_inflight == {"failed-old", "never-failed"}


def test_large_slate_never_creates_more_story_threads_than_the_limit(
    monkeypatch, harness, exercise_story_warming
):
    import threading

    scheduled = []
    ran = []

    class DeferredThread:
        def __init__(self, target, daemon=True):
            scheduled.append((target, daemon))

        def start(self):
            pass

    monkeypatch.setattr(cs._threading, "Thread", DeferredThread)
    monkeypatch.setattr(cs, "_story_inflight", set())
    monkeypatch.setattr(cs, "_story_lock", threading.Lock())
    monkeypatch.setattr(cs, "generate_game_story", lambda *a, **k: ran.append((a, k)))

    games = [
        {"game_id": f"game-{i}", "home": {"abbrev": "H"}, "away": {"abbrev": "A"}, "state": "post"}
        for i in range(1220)
    ]
    cs.kick_game_stories("nba", games)

    assert cs._MAX_STORY_WORKERS == 3
    assert len(scheduled) <= 3
    assert len(cs._story_inflight) <= 3
    assert ran == []


def test_unreadable_standings_cite_no_record(harness, monkeypatch):
    import espn_client as espn
    path, seen = harness

    def refused(lg, season=None):
        raise OSError("HTTP Error 403: Forbidden")
    monkeypatch.setattr(espn, "team_strength_standings", refused)
    seen["type"] = 2
    out = _gen(_soon())
    assert out["story"] is None and seen["grounding"] == []


def test_team_missing_from_the_table_gets_no_invented_record(harness):
    path, seen = harness
    seen["type"], seen["standings_season"] = 2, 2027
    _gen(_soon())
    g = seen["grounding"][-1]
    assert "None-None" not in g and "TOR: no published record" in g


def test_finished_story_uses_postgame_scoreboard_record(harness, monkeypatch):
    """NBA and NFL finals no longer reach this writer (test_postgame_runtime.py); NHL and MLB do."""
    import json
    import espn_client as espn
    import matchup_context
    path, seen = harness
    con = _open(path)
    con.execute(
        "INSERT INTO scoreboard_snapshots VALUES (?,?,?,?,?)",
        ("nhl", "401872967", "post", json.dumps({
            "completed": True,
            "away": {"abbrev": "DAL", "name": "Dallas Stars", "record": "2-2"},
            "home": {"abbrev": "STL", "name": "St. Louis Blues", "record": "0-4"},
        }), "2026-10-04T20:14:00Z"),
    )
    con.commit()
    con.close()
    monkeypatch.setattr(espn, "game_result", lambda lg, gid: {
        "state": "post", "home": "STL", "winner": "DAL",
        "scores": {"DAL": 4.0, "STL": 3.0}})
    monkeypatch.setattr(espn, "summary", lambda lg, gid: {
        "header": {"season": {"year": 2026, "type": 2,
                                "name": "2026 Regular Season"}}})
    monkeypatch.setattr(espn, "team_strength_standings", lambda lg, season=None: {
        "season": 2026, "teams": [
            {"abbrev": "DAL", "name": "Dallas Stars", "wins": 1, "losses": 2,
             "win_pct": .333, "streak": "L1", "last10": "1-2", "differential": -2},
            {"abbrev": "STL", "name": "St. Louis Blues", "wins": 0, "losses": 3,
             "win_pct": 0, "streak": "L3", "last10": "0-3", "differential": -4},
        ]})
    monkeypatch.setattr(matchup_context, "context_lines", lambda *a, **k: [])

    out = cs.generate_game_story(
        "nhl", "401872967", refresh=True, home="STL", away="DAL",
        state="post", start_time="2026-10-04T17:00:00Z")
    grounding = seen["grounding"][-1]
    assert out["story"] == "STORY"
    assert "Dallas Stars (DAL): post-game record 2-2" in grounding
    assert "St. Louis Blues (STL): post-game record 0-4" in grounding
    assert "0-3" not in grounding and "1-2" not in grounding
    assert "quality rank" not in grounding


def test_post_scoreboard_row_must_be_completed(harness):
    import json
    path, _ = harness
    con = _open(path)
    con.execute(
        "INSERT INTO scoreboard_snapshots VALUES (?,?,?,?,?)",
        ("nfl", "postponed", "post", json.dumps({
            "completed": False,
            "away": {"abbrev": "DAL", "record": "2-2"},
            "home": {"abbrev": "HOU", "record": "0-4"},
        }), "2026-10-04T20:14:00Z"),
    )
    con.commit()
    con.close()

    assert cs._finished_scoreboard_records("nfl", "postponed") == {}
