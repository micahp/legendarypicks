"""A finished day shows every game a source knows about, once.

Measured 2026-12-27: `team_game_results` held eight NFL finals and one row still
`scheduled` (the 20:20 kickoff), while `scoreboard_snapshots` already held the
ninth game final. The board served the eight. The rows below keep those shapes.
"""
import datetime as dt
import json
import sqlite3

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import espn_client
import scoreboard_store
from routers import games
from routers.games import scoreboard

DAY = "2026-12-27"
UTC = dt.timezone.utc


@pytest.fixture
def board(tmp_path, monkeypatch):
    path = str(tmp_path / "board.db")
    monkeypatch.setenv("LP_DB_PATH", path)

    def connect():
        con = sqlite3.connect(path)
        con.row_factory = sqlite3.Row
        return con

    with connect() as con:
        con.executescript("""
            CREATE TABLE team_game_results(
              league TEXT NOT NULL, game_id TEXT NOT NULL, team TEXT NOT NULL,
              game_date TEXT, opponent TEXT, home_away TEXT, score_for REAL,
              score_against REAL, status TEXT, PRIMARY KEY(league, game_id, team));
            CREATE TABLE nfl_schedule(game_id TEXT PRIMARY KEY, espn TEXT);
        """)
    scoreboard_store.init()
    monkeypatch.setattr(games, "_db", connect)
    monkeypatch.setattr(games, "kick_game_stories", lambda *a, **k: None)
    monkeypatch.setattr(scoreboard, "_final_score_from_db", lambda *a, **k: None)
    scoreboard._gap_asked_at.clear()

    class Board:
        asked = []
        published = AssertionError("a held day must not reach the publisher")

        def result(self, game_id, away, home, score=None, league="nfl", day=DAY, espn=None):
            a, h = score or (None, None)
            status = "completed" if score else "scheduled"
            with connect() as con:
                con.executemany("INSERT INTO team_game_results VALUES(?,?,?,?,?,?,?,?,?)", [
                    (league, game_id, away, day, home, "away", a, h, status),
                    (league, game_id, home, day, away, "home", h, a, status)])
                if espn:
                    con.execute("INSERT INTO nfl_schedule VALUES(?,?)", (game_id, espn))

        def sql(self, statement, *params):
            with connect() as con:
                return con.execute(statement, params).fetchall()

        def get(self, league="nfl", day=DAY):
            return client.get(f"/api/{league}/games", params={"date": day})

    held = Board()
    held.asked = []

    def publisher(league, date):
        held.asked.append((league, date))
        if isinstance(held.published, Exception):
            raise held.published
        return held.published

    monkeypatch.setattr(espn_client, "games", publisher)
    app = FastAPI()
    app.include_router(games.router)
    client = TestClient(app)
    return held


def snap(game_id, away, home, score=(None, None), state="post", date="2026-12-27T18:00Z"):
    return {"game_id": game_id, "date": date, "state": state,
            "completed": state == "post", "status": "Final" if state == "post" else state,
            "away": {"abbrev": away, "name": f"{away} full name", "score": score[0]},
            "home": {"abbrev": home, "name": f"{home} full name", "score": score[1]}}


def matchups(response):
    return sorted((g["away"]["abbrev"], g["away"]["score"], g["home"]["abbrev"],
                   g["home"]["score"]) for g in response.json())


def age_snapshot(board, **delta):
    old = (dt.datetime.now(UTC) - dt.timedelta(**delta)).isoformat(timespec="seconds")
    board.sql("UPDATE scoreboard_refresh SET fetched_at=?", old)


def test_a_final_the_results_table_lacks_comes_from_the_snapshot(board):
    board.result("2026_16_SF_KC", "SF", "KC", (9, 20), espn="401873153")
    board.result("2026_16_JAX_DAL", "JAX", "DAL", espn="401873154")
    scoreboard_store.save("nfl", DAY, [
        snap("401873153", "SF", "KC", (9.0, 20.0)),
        snap("401873154", "JAX", "DAL", (30.0, 24.0), date="2026-12-28T01:20Z")])
    age_snapshot(board, hours=12)
    response = board.get()
    assert matchups(response) == [("JAX", 30.0, "DAL", 24.0), ("SF", 9.0, "KC", 20.0)]
    assert response.headers["X-LP-Data-Source"] == "team_game_results+scoreboard_snapshots"
    assert "X-LP-Slate-Missing" not in response.headers
    late = next(g for g in response.json() if g["home"]["abbrev"] == "DAL")
    assert late["game_id"] == "401873154"
    assert late["home"] == {"abbrev": "DAL", "score": 24.0}  # labelled like its neighbours
    assert board.asked == []


def test_a_complete_day_keeps_its_stored_results_unchanged(board):
    board.result("2026_16_SF_KC", "SF", "KC", (9, 20), espn="401873153")
    scoreboard_store.save("nfl", DAY, [snap("401873153", "SF", "KC", (9.0, 20.0))])
    response = board.get()
    assert response.headers["X-LP-Data-Source"] == "team_game_results"
    assert response.json() == [{
        "game_id": "2026_16_SF_KC", "date": DAY, "date_precision": "day",
        "state": "post", "completed": True, "status": "completed",
        "home": {"abbrev": "KC", "score": 20.0}, "away": {"abbrev": "SF", "score": 9.0},
        "detail_game_id": "401873153"}]


def test_a_stored_result_wins_over_a_disagreeing_snapshot(board):
    board.result("2026020500", "BOS", "MTL", (3, 2), league="nhl")
    scoreboard_store.save("nhl", DAY, [snap("401800001", "BOS", "MTL", (2.0, 2.0))])
    response = board.get("nhl")
    assert matchups(response) == [("BOS", 3.0, "MTL", 2.0)]
    assert response.json()[0]["detail_game_id"] == "401800001"


def test_team_code_aliases_do_not_duplicate_a_game(board):
    # nflverse writes LA and WAS, the publisher writes LAR and WSH; no crosswalk row.
    board.result("2026_16_LA_WAS", "LA", "WAS", (20, 17))
    scoreboard_store.save("nfl", DAY, [snap("401873199", "LAR", "WSH", (20.0, 17.0))])
    assert len(board.get().json()) == 1


def test_one_game_stored_under_two_ids_is_shown_once(board):
    board.result("2026_16_SF_KC", "SF", "KC", (9, 20), espn="401873153")
    board.result("401873153", "SF", "KC", (9, 20))
    scoreboard_store.save("nfl", DAY, [snap("401873153", "SF", "KC", (9.0, 20.0))])
    assert len(board.get().json()) == 1


def test_a_doubleheader_keeps_both_games(board):
    board.result("700002", "NYY", "BOS", (4, 1), league="mlb")
    scoreboard_store.save("mlb", DAY, [snap("401800011", "NYY", "BOS", (2.0, 7.0)),
                                       snap("401800012", "NYY", "BOS", (4.0, 1.0))])
    assert matchups(board.get("mlb")) == [("NYY", 2.0, "BOS", 7.0), ("NYY", 4.0, "BOS", 1.0)]


@pytest.mark.parametrize("damage", [
    "DELETE FROM team_game_results WHERE team='JAX'",
    "UPDATE team_game_results SET score_against=99 WHERE team='JAX'",
    "UPDATE team_game_results SET home_away='home' WHERE team='JAX'",
])
def test_an_unusable_pair_is_recovered_from_the_snapshot(board, damage):
    board.result("2026_16_SF_KC", "SF", "KC", (9, 20), espn="401873153")
    board.result("2026_16_JAX_DAL", "JAX", "DAL", (30, 24), espn="401873154")
    board.sql(damage)
    scoreboard_store.save("nfl", DAY, [snap("401873153", "SF", "KC", (9.0, 20.0)),
                                       snap("401873154", "JAX", "DAL", (30.0, 24.0))])
    assert matchups(board.get()) == [("JAX", 30.0, "DAL", 24.0), ("SF", 9.0, "KC", 20.0)]


def test_a_known_gap_with_no_snapshot_is_asked_for_once_and_stored(board):
    board.result("2026_16_SF_KC", "SF", "KC", (9, 20), espn="401873153")
    board.result("2026_16_JAX_DAL", "JAX", "DAL", espn="401873154")
    board.published = [snap("401873153", "SF", "KC", (9.0, 20.0)),
                       snap("401873154", "JAX", "DAL", (30.0, 24.0))]
    for _ in range(3):
        assert len(board.get().json()) == 2
    assert board.asked == [("nfl", DAY)]


def test_a_refused_gap_keeps_the_results_says_so_and_does_not_hammer(board):
    board.result("2026_16_SF_KC", "SF", "KC", (9, 20), espn="401873153")
    board.result("2026_16_JAX_DAL", "JAX", "DAL", espn="401873154")
    board.published = RuntimeError("403")
    for _ in range(3):
        response = board.get()
        assert matchups(response) == [("SF", 9.0, "KC", 20.0)]
        assert response.headers["X-LP-Slate-Missing"] == "1"
    assert board.asked == [("nfl", DAY)]


def test_an_empty_answer_does_not_erase_the_stored_slate(board):
    board.result("2026_16_JAX_DAL", "JAX", "DAL", espn="401873154")
    scoreboard_store.save("nfl", DAY, [
        snap("401873153", "SF", "KC", (9.0, 20.0)),
        snap("401873154", "JAX", "DAL", (10.0, 3.0), state="in")])
    age_snapshot(board, hours=2)
    board.published = []
    response = board.get()
    assert matchups(response) == [("SF", 9.0, "KC", 20.0)]
    assert response.headers["X-LP-Slate-Missing"] == "1"
    assert board.sql("SELECT COUNT(*) FROM scoreboard_snapshots")[0][0] == 2


def test_a_frozen_live_row_does_not_hide_or_duplicate_a_stored_final(board):
    board.result("2026020500", "BOS", "MTL", (3, 2), league="nhl")
    scoreboard_store.save("nhl", DAY, [snap("401800001", "BOS", "MTL", (1.0, 2.0), state="in")])
    age_snapshot(board, hours=2)
    response = board.get("nhl")
    assert matchups(response) == [("BOS", 3.0, "MTL", 2.0)]
    assert response.json()[0]["detail_game_id"] == "401800001"
    assert board.asked == []


@pytest.mark.parametrize("now, state", [
    # 21:30 Eastern on the 27th. The server's UTC date is already the 28th.
    (dt.datetime(2026, 12, 28, 2, 30, tzinfo=UTC), "in"),
    # 00:20 Eastern on the 28th, a late game still running.
    (dt.datetime(2026, 12, 28, 5, 20, tzinfo=UTC), "in"),
    # 01:24 Eastern, final in the snapshot and not in the results table.
    (dt.datetime(2026, 12, 28, 6, 24, tzinfo=UTC), "post"),
])
def test_the_late_game_stays_on_its_own_day_overnight(board, monkeypatch, now, state):
    monkeypatch.setattr(scoreboard_store, "_now", lambda: now)
    board.result("2026_16_SF_KC", "SF", "KC", (9, 20), espn="401873153")
    board.result("2026_16_JAX_DAL", "JAX", "DAL", espn="401873154")
    scoreboard_store.save("nfl", DAY, [
        snap("401873153", "SF", "KC", (9.0, 20.0)),
        snap("401873154", "JAX", "DAL", (30.0, 24.0), state=state, date="2026-12-28T01:20Z")])
    response = board.get()
    late = [g for g in response.json() if g["home"]["abbrev"] == "DAL"]
    assert [g["state"] for g in late] == [state]
    assert len(response.json()) == 2
    assert board.asked == []


def test_tonight_is_not_a_finished_day_in_prime_time(board, monkeypatch):
    monkeypatch.setattr(scoreboard_store, "_now",
                        lambda: dt.datetime(2026, 12, 28, 2, 30, tzinfo=UTC))
    assert scoreboard._is_completed_day("nfl", DAY) is False
    assert scoreboard._is_completed_day("nfl", "2026-12-26") is True
    assert scoreboard._is_completed_day("atp", DAY) is True  # tennis files by UTC date


def test_the_audit_counts_the_hidden_game_and_flags_a_missing_one(board, capsys):
    import audit_scoreboard_slates
    board.result("2026_16_SF_KC", "SF", "KC", (9, 20), espn="401873153")
    board.result("2026_16_JAX_DAL", "JAX", "DAL", espn="401873154")
    scoreboard_store.save("nfl", DAY, [snap("401873153", "SF", "KC", (9.0, 20.0))])
    row = audit_scoreboard_slates.audit_day("nfl", DAY)
    assert (row["before"], row["after"], row["missing"]) == (1, 1, ["2026_16_JAX_DAL"])
    scoreboard_store.save("nfl", DAY, [snap("401873153", "SF", "KC", (9.0, 20.0)),
                                       snap("401873154", "JAX", "DAL", (30.0, 24.0))])
    row = audit_scoreboard_slates.audit_day("nfl", DAY)
    assert (row["before"], row["after"], row["missing"]) == (1, 2, [])
    json.dumps(row)


SF_KC = ("401873153", "SF", "KC", (9.0, 20.0))
JAX_DAL = ("401873154", "JAX", "DAL", (30.0, 24.0))
BOTH = [("JAX", 30.0, "DAL", 24.0), ("SF", 9.0, "KC", 20.0)]


def stored_ids(board):
    return sorted(row[0] for row in board.sql("SELECT game_id FROM scoreboard_snapshots"))


def test_a_game_both_sources_lack_is_recovered_though_a_snapshot_exists(board):
    board.result("2026_16_SF_KC", "SF", "KC", (9, 20), espn="401873153")
    board.result("2026_16_JAX_DAL", "JAX", "DAL", espn="401873154")
    scoreboard_store.save("nfl", DAY, [snap(*SF_KC)])
    board.published = [snap(*SF_KC), snap(*JAX_DAL)]
    for _ in range(3):
        response = board.get()
        assert matchups(response) == BOTH
        assert "X-LP-Slate-Missing" not in response.headers
    assert board.asked == [("nfl", DAY)]


@pytest.mark.parametrize("with_results", [True, False])
def test_a_partial_answer_never_erases_a_stored_final(board, with_results):
    if with_results:
        board.result("2026_16_NYG_PHI", "NYG", "PHI", (7, 10), espn="401873150")
    scoreboard_store.save("nfl", DAY, [
        snap("401873150", "NYG", "PHI", (7.0, 10.0)), snap(*SF_KC),
        snap("401873154", "JAX", "DAL", (10.0, 3.0), state="in")])
    age_snapshot(board, hours=2)
    board.published = [snap(*JAX_DAL)]
    for _ in range(2):
        response = board.get()
        assert matchups(response) == sorted(BOTH + [("NYG", 7.0, "PHI", 10.0)])
    assert stored_ids(board) == ["401873150", "401873153", "401873154"]
    assert board.asked == [("nfl", DAY)]


def test_an_unfinished_answer_does_not_replace_a_stored_final(board):
    board.result("2026_16_JAX_DAL", "JAX", "DAL", espn="401873154")
    scoreboard_store.save("nfl", DAY, [snap(*SF_KC)])
    board.published = [snap("401873153", "SF", "KC", (3.0, 0.0), state="in"), snap(*JAX_DAL)]
    assert matchups(board.get()) == BOTH


def test_a_partial_answer_does_not_make_a_frozen_score_look_live(board):
    scoreboard_store.save("nfl", DAY, [
        snap(*SF_KC), snap("401873154", "JAX", "DAL", (10.0, 3.0), state="in")])
    age_snapshot(board, hours=2)
    board.published = [snap(*SF_KC)]
    for _ in range(3):
        response = board.get()
        assert matchups(response) == [("SF", 9.0, "KC", 20.0)]
        assert response.headers["X-LP-Slate-Missing"] == "1"
    assert board.asked == [("nfl", DAY)]


@pytest.mark.parametrize("hours", [0, 12])
@pytest.mark.parametrize("with_results", [True, False])
def test_a_game_still_scheduled_after_its_day_gets_its_final(board, hours, with_results):
    if with_results:
        board.result("2026_16_SF_KC", "SF", "KC", (9, 20), espn="401873153")
    scoreboard_store.save("nfl", DAY, [snap(*SF_KC), snap("401873154", "JAX", "DAL", state="pre")])
    age_snapshot(board, hours=hours)
    board.published = [snap(*SF_KC), snap(*JAX_DAL)]
    for _ in range(2):
        response = board.get()
        assert matchups(response) == BOTH
        assert {g["state"] for g in response.json()} == {"post"}
    assert board.asked == [("nfl", DAY)]


@pytest.mark.parametrize("state", ["post", "pre"])
@pytest.mark.parametrize("status", ["Postponed", "Canceled"])
def test_a_postponed_or_canceled_game_is_an_answer(board, state, status):
    called_off = {**snap("401873154", "JAX", "DAL", state=state),
                  "completed": False, "status": status}
    scoreboard_store.save("nfl", DAY, [snap(*SF_KC), called_off])
    response = board.get()
    assert [g["status"] for g in response.json()] == ["Final", status]
    assert "X-LP-Slate-Missing" not in response.headers
    assert board.asked == []


def test_an_overdue_game_the_publisher_calls_postponed_is_settled_by_one_request(board):
    scoreboard_store.save("nfl", DAY, [snap("401873154", "JAX", "DAL", state="pre")])
    board.published = [{**snap("401873154", "JAX", "DAL"), "completed": False,
                        "status": "Postponed"}]
    for _ in range(2):
        assert board.get().json()[0]["status"] == "Postponed"
        scoreboard._gap_asked_at.clear()
    assert board.asked == [("nfl", DAY)]


def test_a_game_moved_to_a_later_day_leaves_its_old_day(board):
    scoreboard_store.save("nfl", DAY, [snap(*SF_KC), snap("401873154", "JAX", "DAL", state="pre")])
    scoreboard_store.save("nfl", "2026-12-29", [snap("401873154", "JAX", "DAL", state="pre")])
    board.published = [snap(*SF_KC)]
    response = board.get()
    assert matchups(response) == [("SF", 9.0, "KC", 20.0)]
    assert "X-LP-Slate-Missing" not in response.headers


def test_an_overdue_game_nobody_can_close_stays_visible_counted_and_bounded(board, monkeypatch):
    scoreboard_store.save("nfl", DAY, [snap(*SF_KC), snap("401873154", "JAX", "DAL", state="pre")])
    board.published = RuntimeError("403")
    now = [1000.0]
    monkeypatch.setattr(scoreboard.time, "monotonic", lambda: now[0])

    def requests_over_a_day(days_later):
        monkeypatch.setattr(scoreboard_store, "_now", lambda: dt.datetime(
            2026, 12, 27, 18, tzinfo=UTC) + dt.timedelta(days=days_later))
        board.asked.clear()
        scoreboard._gap_asked_at.clear()
        for _ in range(24 * 12):
            now[0] += 300
            response = board.get()
            assert len(response.json()) == 2
            assert response.headers["X-LP-Slate-Missing"] == "1"
        return len(board.asked)

    assert requests_over_a_day(1) == 96
    assert requests_over_a_day(10) == 1


def test_another_publishers_slate_is_taken_whole_or_not_at_all(board):
    fotmob = [snap("6580836", "Dallas", "Portland", (1, 0)),
              snap("6580837", "Inter Miami CF", "Columbus", (2, 1), state="in")]
    scoreboard_store.save("mls", DAY, fotmob, source="fotmob")
    age_snapshot(board, hours=2)
    first, second = snap("401", "POR", "DAL", (0, 1)), snap("402", "CLB", "MIA", (1, 3))
    board.published = [second]
    assert matchups(board.get("mls")) == [("Dallas", 1, "Portland", 0)]
    assert stored_ids(board) == ["6580836", "6580837"]
    scoreboard._gap_asked_at.clear()
    board.published = [first, second]
    assert len(board.get("mls").json()) == 2
    assert stored_ids(board) == ["401", "402"]


def test_a_recovered_final_is_shown_when_it_cannot_be_stored(board, monkeypatch):
    board.result("2026_16_JAX_DAL", "JAX", "DAL", espn="401873154")
    scoreboard_store.save("nfl", DAY, [snap(*SF_KC)])
    board.published = [snap(*JAX_DAL)]

    def locked(*args, **kwargs):
        raise sqlite3.OperationalError("database is locked")
    monkeypatch.setattr(scoreboard_store, "merge_completed", locked)
    assert matchups(board.get()) == BOTH
    assert stored_ids(board) == ["401873153"]


# The timer jobs write through `scoreboard_store.save`, so the same rule holds there.

def run_job(board, monkeypatch, published, league="nfl"):
    import ingest_scoreboards
    board.published = published
    monkeypatch.setattr(espn_client, "scoreboard_raw", lambda *a, **k: {})
    written, error = ingest_scoreboards._refresh(league, DAY, verbose=False)
    assert error is None
    return written


@pytest.mark.parametrize("published", [[], [snap(*JAX_DAL)]])
def test_the_job_keeps_a_final_a_partial_answer_left_out(board, monkeypatch, published):
    scoreboard_store.save("nfl", DAY, [snap(*SF_KC), snap(*JAX_DAL)])
    age_snapshot(board, hours=1)
    assert run_job(board, monkeypatch, published) == len(published)
    assert stored_ids(board) == ["401873153", "401873154"]
    assert board.sql("SELECT game_count FROM scoreboard_refresh")[0][0] == 2
    assert scoreboard_store.read("nfl", DAY)["age_seconds"] < 60
    assert scoreboard_store.needs_refresh("nfl", DAY) == (False, "every game final")


def test_the_job_keeps_asking_about_a_live_game_a_partial_answer_left_out(board, monkeypatch):
    live = snap("401873154", "JAX", "DAL", (10.0, 3.0), state="in")
    scoreboard_store.save("nfl", DAY, [snap(*SF_KC), live])
    age_snapshot(board, minutes=20)
    run_job(board, monkeypatch, [snap(*SF_KC)])
    assert stored_ids(board) == ["401873153", "401873154"]
    assert scoreboard_store.read("nfl", DAY)["age_seconds"] >= 20 * 60
    assert scoreboard_store.needs_refresh("nfl", DAY)[0] is True
    run_job(board, monkeypatch, [snap(*SF_KC), snap(*JAX_DAL)])
    assert scoreboard_store.needs_refresh("nfl", DAY) == (False, "every game final")
    assert matchups(board.get()) == BOTH


@pytest.mark.parametrize("dropped", [
    snap("401873154", "JAX", "DAL", state="pre"),
    {**snap("401873154", "JAX", "DAL"), "completed": False, "status": "Postponed"},
])
def test_the_job_still_drops_an_unplayed_game_the_publisher_dropped(board, monkeypatch, dropped):
    scoreboard_store.save("nfl", DAY, [snap(*SF_KC), dropped])
    run_job(board, monkeypatch, [snap(*SF_KC)])
    assert stored_ids(board) == ["401873153"]


def test_the_job_accepts_a_correction_to_a_final(board, monkeypatch):
    scoreboard_store.save("nfl", DAY, [snap(*JAX_DAL)])
    run_job(board, monkeypatch, [snap("401873154", "JAX", "DAL", (30.0, 27.0))])
    assert scoreboard_store.read("nfl", DAY)["games"][0]["home"]["score"] == 27.0


def test_the_job_drops_a_game_now_filed_under_another_day(board, monkeypatch):
    scoreboard_store.save("nfl", DAY, [snap(*SF_KC), snap(*JAX_DAL)])
    scoreboard_store.save("nfl", "2026-12-28", [snap(*JAX_DAL)])
    run_job(board, monkeypatch, [snap(*SF_KC)])
    assert [g["game_id"] for g in scoreboard_store.read("nfl", DAY)["games"]] == ["401873153"]


def test_the_job_does_not_keep_another_publishers_copy(board, monkeypatch):
    scoreboard_store.save("mls", DAY, [snap("6580836", "Dallas", "Portland", (1, 0))],
                          source="fotmob")
    run_job(board, monkeypatch, [snap("401", "POR", "DAL", (0, 1))], league="mls")
    assert stored_ids(board) == ["401"]


def test_two_games_that_share_one_crosswalk_id_are_both_shown(board):
    # Measured: nfl_schedule gives 301114022 to both of these on 2010-11-14.
    board.result("2010_10_HOU_JAX", "HOU", "JAX", (24, 31), espn="301114022", day="2010-11-14")
    board.result("2010_10_SEA_ARI", "SEA", "ARI", (36, 18), espn="301114022", day="2010-11-14")
    response = board.get(day="2010-11-14")
    assert [g["game_id"] for g in response.json()] == ["2010_10_HOU_JAX", "2010_10_SEA_ARI"]
    assert not any("detail_game_id" in g for g in response.json())


def test_a_late_game_filed_by_utc_date_shows_only_on_its_slate_day(board):
    # Measured: 401907924 started 2026-09-30T00:08Z, the evening of the 29th in New York.
    board.result("401907896", "CHW", "HOU", (6, 3), league="mlb", day="2026-09-29")
    board.result("401907924", "BOS", "NYY", (0, 9), league="mlb", day="2026-09-30")
    board.result("401907972", "PHI", "ATL", (4, 3), league="mlb", day="2026-09-30")
    scoreboard_store.save("mlb", "2026-09-29", [snap("401907896", "CHW", "HOU", (6.0, 3.0)),
                                                snap("401907924", "BOS", "NYY", (0.0, 9.0))])
    scoreboard_store.save("mlb", "2026-09-30", [snap("401907972", "PHI", "ATL", (4.0, 3.0))])
    assert [g["home"]["abbrev"] for g in board.get("mlb", "2026-09-29").json()] == ["HOU", "NYY"]
    assert [g["home"]["abbrev"] for g in board.get("mlb", "2026-09-30").json()] == ["ATL"]
