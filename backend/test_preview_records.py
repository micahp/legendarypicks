import json
import sqlite3

import core_stories as stories


def test_nfl_preview_reads_the_lead_record_and_rejects_dropped_tie():
    con = sqlite3.connect(":memory:")
    con.row_factory = sqlite3.Row
    con.execute("CREATE TABLE scoreboard_snapshots(league,game_id,state,start_time,payload,fetched_at)")
    game = {"home": {"abbrev": "DET", "record": "11-3"},
            "away": {"abbrev": "NYG", "record": "8-5-1"}}
    con.execute("INSERT INTO scoreboard_snapshots VALUES ('nfl','401873155','pre',NULL,?,1)",
                (json.dumps(game),))
    records = stories._nfl_preview_records(con, "401873155")
    assert records == {"NYG": "8-5-1", "DET": "11-3"}
    assert stories._drops_tie("an 8-5 Giants team", records)
    assert not stories._drops_tie("Detroit (11-3) hosts the 8-5-1 Giants", records)
    assert not stories._drops_tie("18-5 and 8-50", records)
    con.execute("UPDATE scoreboard_snapshots SET state='post'")
    assert not stories._nfl_preview_records(con, "401873155")


def test_schedule_fallback_counts_ties_and_published_record_wins():
    row = dict(wins=8, losses=5, ties=1)
    assert stories._preview_record(row, None) == "8-5-1"
    assert stories._preview_record(row, "9-5-1") == "9-5-1"
    assert stories._preview_record(dict(row, ties=0), None) == "8-5"


def test_legacy_preview_replaces_cached_omission(tmp_path, monkeypatch):
    def connect():
        con = sqlite3.connect(tmp_path / "game.db")
        con.row_factory = sqlite3.Row
        return con

    start = (stories.dt.datetime.now(stories.dt.timezone.utc) + stories.dt.timedelta(hours=2)).isoformat()
    with connect() as con:
        con.execute("CREATE TABLE scoreboard_snapshots(league,game_id,state,start_time,payload,fetched_at)")
        con.execute("CREATE TABLE player_game_logs(league,season)")
        con.execute("INSERT INTO player_game_logs VALUES('nfl',2025)")
        game = {"away": {"abbrev": "NYG", "record": "8-5-1"}}
        con.execute("INSERT INTO scoreboard_snapshots VALUES ('nfl','1','pre',?,?,1)", (start, json.dumps(game)))
    monkeypatch.setenv("LP_DETERMINISTIC_STORY_ENGINE", "0")
    monkeypatch.setattr(stories, "_db", connect)
    monkeypatch.setattr(stories, "_game_season_year", lambda *_: 2026)
    monkeypatch.setattr(stories, "_game_season_type", lambda *_: 2)
    monkeypatch.setattr(stories.espn, "game_result", lambda *_: {"state": "pre", "scores": {"DET": 0, "NYG": 0}})
    monkeypatch.setattr(stories, "_nfl_standings_for_game", lambda _: {"season": 2026, "teams": [
        dict(abbrev="NYG", wins=8, losses=5, ties=1), dict(abbrev="DET", wins=11, losses=3)]})
    prompts = []
    def writer(system, prompt):
        prompts.append(prompt)
        return "Detroit hosts the 8-5-1 Giants."
    monkeypatch.setattr(stories, "_deepseek_chat", writer)
    stories.generate_game_story("nfl", "1")
    with connect() as con:
        con.execute("UPDATE game_story SET story='An 8-5 Giants team', form_suppressed=0")
    assert "8-5-1" in stories.generate_game_story("nfl", "1")["story"]
    assert len(prompts) == 2 and "8-5-1" in prompts[-1]
