import datetime as dt
import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import _core
import entitlements
import home_edition
import home_edition_store
import prop_provider_health
import publish_home_edition
import story_lead
from home_lead_inputs import LeadInputs
from routers import home


def _edition(now):
    return {"contract": "home-edition-v1", "day": home_edition.ct_day(now),
            "scoreboard": [{"league": "nfl", "game_id": "401873155"}],
            "generated_at": now.isoformat(), "free_research": [], "absent": {}}


def _client():
    app = FastAPI()
    app.include_router(home.router)
    return TestClient(app)


def test_home_delivery_and_search_never_build_under_ingestion_lock(tmp_path, monkeypatch):
    path = str(tmp_path / "picks.db")
    now = dt.datetime.now(dt.timezone.utc)
    edition = _edition(now)
    board = [dict(league="nfl", player="Avery", player_id=1, market="receptions", team="DET",
                  matchup="NYG at DET", market_label="Receptions",
                  start_time=(now + dt.timedelta(hours=3)).isoformat()),
             dict(league="nfl", player="Past", player_id=2, market="receptions",
                  start_time=(now - dt.timedelta(minutes=1)).isoformat())]
    home_edition_store.publish(path, edition, board)
    monkeypatch.setattr(_core, "DB", path)
    monkeypatch.setattr(entitlements, "account_is_pro", lambda _: False)

    def forbidden(*args, **kwargs):
        raise AssertionError("delivery tried to open the writer DB or build an edition")

    monkeypatch.setattr(home, "_db", forbidden)
    monkeypatch.setattr(home_edition, "build", forbidden)
    with sqlite3.connect(path) as ingestion, _client() as client:
        ingestion.execute("BEGIN IMMEDIATE")
        with ThreadPoolExecutor(5) as pool:
            responses = list(pool.map(lambda _: client.get("/api/home/edition"), range(10)))
        assert all(r.status_code == 200 and r.json() == edition for r in responses)
        assert len({r.content for r in responses}) == 1
        results = client.get("/api/home/research?league=nfl").json()
        assert [row["player"] for row in results["rows"]] == ["Avery"]
        ingestion.rollback()


def test_failed_refresh_keeps_the_previous_bytes(tmp_path, monkeypatch):
    path = str(tmp_path / "picks.db")
    now = dt.datetime.now(dt.timezone.utc)
    edition = _edition(now)
    home_edition_store.publish(path, edition, [])
    original = home_edition_store.read(path)[0]
    with sqlite3.connect(path) as con:
        con.executescript("""
            CREATE TABLE prop_games(id INTEGER, league TEXT, start_time TEXT);
            CREATE TABLE props(game_id INTEGER, source TEXT, captured_at TEXT);
        """)
        prop_provider_health.publish(con, home_edition.LEAD_LEAGUES, now)

        def incomplete(*args, **kwargs):
            return {**edition, "absent": {"scoreboard_nhl": "scoreboard read failed: RuntimeError"}}

        monkeypatch.setattr(home_edition, "build", incomplete)
        with pytest.raises(RuntimeError, match="scoreboard_nhl"):
            publish_home_edition.refresh(con, path, now=now, loaders={"lead": object()})
    assert home_edition_store.read(path)[0] == original


def test_yesterdays_edition_serves_until_the_next_one(tmp_path, monkeypatch):
    path = str(tmp_path / "picks.db")
    old = _edition(dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=1))
    home_edition_store.publish(path, old, [])
    monkeypatch.setattr(_core, "DB", path)
    with _client() as client:
        response = client.get("/api/home/edition")
    assert response.status_code == 200 and response.json() == old
    assert home_edition_store.published_day(path) == old["day"]


def test_new_provider_exclusion_removes_only_the_pieces_quoting_it(tmp_path):
    path = str(tmp_path / "picks.db")
    def lead(gid, source, **extra):
        return {"league": "nfl", "game_id": gid, "frozen": False, "featured": {"provider_source": source}, **extra}
    def row(pid, source):
        return {"league": "nfl", "player_id": pid, "market": "receptions", "provider_source": source}
    board = [row(1, "rotowire:sleeper"), row(2, "prizepicks")]
    edition = {
        **_edition(dt.datetime.now(dt.timezone.utc)),
        "lead": lead("1", "rotowire:sleeper"),
        "discoveries": [lead("2", "prizepicks"), lead("3", "rotowire:sleeper", frozen=True)],
        "free_research": [{**row(1, "rotowire:sleeper"), "frozen": False}, {**row(2, "prizepicks"), "frozen": False}],
        "stories": [{"id": "a", "league": "nfl", "kind": "preview", "lead": lead("1", "rotowire:sleeper")},
                    {"id": "b", "league": "nfl", "kind": "recap"}],
        "research": {"total": 2, "free": 2, "leagues": [{"league": "nfl", "count": 2}], "rows": board},
        "trending": [{"league": "nfl", "player_id": pid, "market": "receptions", "line": 4.5} for pid in (1, 2)],
    }
    home_edition_store.publish(path, edition, board, exclusions={"nfl": {"bovada"}})
    home_edition_store.publish_exclusions(path, {"nfl": {"bovada"}})
    assert home_edition_store.read(path)[1] == edition

    home_edition_store.publish_exclusions(path, {"nfl": {"bovada", "rotowire"}})
    body, served, rows = home_edition_store.read(path)
    assert json.loads(body) == served
    assert served["lead"]["game_id"] == "2"
    assert [item["game_id"] for item in served["discoveries"]] == ["3"]
    assert [card["player_id"] for card in served["free_research"]] == [2]
    assert [story["id"] for story in served["stories"]] == ["b"]
    assert rows == [board[1]] and served["research"] == {
        "total": 1, "free": 1, "leagues": [{"league": "nfl", "count": 1}], "rows": [board[1]]}
    assert [item["line"] for item in served["trending"]] == [None, 4.5]


def test_player_history_is_reused_across_lines_and_rebuilt_on_a_stat_correction(monkeypatch):
    now = dt.datetime.now(dt.timezone.utc)
    with sqlite3.connect(":memory:") as con:
        con.executescript("""
            CREATE TABLE player_game_logs_all(player_id INTEGER, league TEXT, game_date TEXT,
                season INTEGER, game_no INTEGER, game_id TEXT, value INTEGER);
            INSERT INTO player_game_logs_all VALUES(1,'nba','2026-12-25',2027,20,'401910207',21);
        """)
        loads = []

        def history(league, player, market, line):
            loads.append(line)
            value = con.execute("SELECT value FROM player_game_logs_all").fetchone()[0]
            return {"games": [{"date": "2026-12-25", "value": value, "hit": value > line}]}

        monkeypatch.setattr(story_lead, "load_history", history)
        inputs = LeadInputs(con, now)
        first = inputs.loaders["history"]("nba", 1, "points", 20.5)
        assert inputs.loaders["history"]("nba", 1, "points", 21.5) == first
        inputs.save_histories()
        assert LeadInputs(con, now).loaders["history"]("nba", 1, "points", 21.5) == first
        assert loads == [20.5]

        con.execute("UPDATE player_game_logs_all SET value=22")
        corrected = LeadInputs(con, now).loaders["history"]("nba", 1, "points", 21.5)
        assert corrected["games"] == [{"date": "2026-12-25", "value": 22}]
        assert loads == [20.5, 21.5]


def test_daily_worker_skips_duplicate_and_lead_job_never_publishes(tmp_path, monkeypatch):
    path = str(tmp_path / "picks.db")
    now = dt.datetime.now(dt.timezone.utc)
    monkeypatch.setenv("LP_DB_PATH", path)
    monkeypatch.setattr("sys.argv", ["publish_home_edition.py"])
    calls = []

    def build(con, db_path):
        calls.append("edition")
        today = {**_edition(now), "research": {"total": 0}}
        home_edition_store.publish(db_path, today, [])
        return today

    with sqlite3.connect(path) as con:
        con.execute("CREATE TABLE scoreboard_snapshots(league, game_id, state, start_time)")
        con.execute("INSERT INTO scoreboard_snapshots VALUES('nba','123','pre',?)",
                    (story_lead._iso(now + dt.timedelta(hours=1)),))
    monkeypatch.setattr(publish_home_edition, "refresh", build)
    monkeypatch.setattr(publish_home_edition, "_health", lambda *_: {})
    monkeypatch.setattr(story_lead, "refresh_lead", lambda con, lg, gid, **kw: calls.append(gid))
    home_edition_store.publish(path, _edition(now - dt.timedelta(days=1)), [])
    publish_home_edition.main()
    publish_home_edition.main()
    monkeypatch.setattr("sys.argv", ["publish_home_edition.py", "--leads-only"])
    publish_home_edition.main()
    assert calls == ["edition", "123"]
    monkeypatch.setattr("sys.argv", ["publish_home_edition.py", "--force"])
    publish_home_edition.main()
    assert calls == ["edition", "123", "edition"]


def test_missing_daily_edition_never_starts_build(tmp_path, monkeypatch):
    monkeypatch.setattr(_core, "DB", str(tmp_path / "picks.db"))
    monkeypatch.setattr(home_edition, "build", lambda *_a, **_kw: pytest.fail("on-demand build"))
    with _client() as client:
        assert client.get("/api/home/edition").status_code == 503
    assert not list(tmp_path.iterdir())
