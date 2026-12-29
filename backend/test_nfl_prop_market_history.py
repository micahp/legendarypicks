"""NFL prop history: longest plays, sacks, kicking points, pushes, seasons and real zeros.

The play and box-score shapes here were checked against the published 2026 files and 191
stored ESPN summaries (docs/evaluation/nfl-prop-coverage/2026-12-28/REPORT.md).
"""
import json
import sqlite3
from unittest import mock

import pytest

import audit_nfl_prop_markets as audit
import core_markets
import ingest_nfl_longest_plays as lp
from routers import props
from settlement.market_mapping import NFL_LOG_MARKETS, resolve_market
from nfl_prop_actuals import actual_from_log
from settlement.settle_game import _nfl_game_logs, _nfl_return_touchdowns_counted_twice


def play(**kw):
    return {**dict.fromkeys(lp._PLAY_COLS), "week": 1, "two_point_attempt": 0, "complete_pass": 0, **kw}


def catch(qb, wr, yards, **kw):
    return play(passer_player_id=qb, passing_yards=yards, receiver_player_id=wr,
                receiving_yards=yards, complete_pass=1, **kw)


def week(pid, position="WR", **kw):
    return {**dict.fromkeys(lp._WEEK_COLS, 0), "player_id": pid, "week": 1, "position": position, **kw}


def one(plays, row):
    out, withheld = lp.longest(plays, [row])
    return out[(row["player_id"], 1)][0], [k for _, _, k in withheld]


class TestLongestPlays:
    def test_the_longest_catch_and_the_throw_behind_it(self):
        plays = [catch("q", "w", 7), catch("q", "w", 31), catch("q", "x", 40)]
        assert one(plays, week("w", receptions=2, targets=3, receiving_yards=38)) == ({"rec_long": 31}, [])
        assert one(plays, week("q", "QB", completions=3, attempts=4, passing_yards=78)) == ({"pass_long": 40}, [])

    def test_a_loss_on_the_only_catch_stays_negative(self):
        assert one([catch("q", "w", -8)], week("w", receptions=1, targets=1, receiving_yards=-8))[0] == {"rec_long": -8}

    def test_a_two_point_catch_is_not_a_gain(self):
        assert one([catch("q", "w", 2, two_point_attempt=1)], week("w", targets=0))[0] == {}

    def test_a_target_with_no_catch_is_zero_and_no_chance_is_unknown(self):
        assert one([], week("w", targets=4))[0] == {"rec_long": 0}
        assert one([], week("w"))[0] == {}

    def test_a_lateral_splits_the_gain_between_the_two_players(self):
        p = catch("q", "w", 10, lateral_receiver_player_id="x", lateral_receiving_yards=25)
        p["passing_yards"] = 35
        assert one([p], week("w", receptions=1, targets=1, receiving_yards=10))[0] == {"rec_long": 10}
        assert one([p], week("x", receiving_yards=25))[0] == {"rec_long": 25}
        assert one([p], week("q", "QB", completions=1, attempts=1, passing_yards=35))[0] == {"pass_long": 35}

    def test_plays_that_do_not_add_up_are_withheld_and_never_zero(self):
        # Jared Goff, 2026 week 12: 3 yards as the second man in a double lateral.
        assert one([], week("q", "QB", receiving_yards=3)) == ({}, ["rec_long"])
        assert one([catch("q", "w", 9)], week("w", receptions=2, targets=2, receiving_yards=9)) == ({}, ["rec_long"])

    def test_write_uses_snaps_for_zeros_and_removes_a_value_that_no_longer_holds(self):
        con = sqlite3.connect(":memory:")
        con.execute("CREATE TABLE player_game_logs(id INTEGER PRIMARY KEY, league TEXT, season INT,"
                    " source_player_key TEXT, game_no TEXT, stats TEXT)")
        for pid, stats in (("played", {"off_snaps": 40}), ("st_only", {"off_snaps": 0}), ("nosnaps", {}),
                           ("held", {"off_snaps": 40, "rec_long": 12, "rec": 1})):
            con.execute("INSERT INTO player_game_logs(league,season,source_player_key,game_no,stats)"
                        " VALUES('nfl',2026,?,'1',?)", (pid, json.dumps(stats)))
        computed = {(p, 1): ({}, "WR") for p in ("played", "st_only", "nosnaps", "held")}
        for _ in range(2):  # the same twice: a rerun changes nothing
            lp.write(con, 2026, computed, [("held", 1, "rec_long")])
            got = {p: json.loads(s) for p, s in con.execute("SELECT source_player_key, stats FROM player_game_logs")}
            assert got["played"] == {"off_snaps": 40, "rec_long": 0, "rush_long": 0}
            assert got["st_only"] == {"off_snaps": 0}
            assert got["nosnaps"] == {}
            assert got["held"] == {"off_snaps": 40, "rec": 1, "rush_long": 0}


@pytest.fixture
def db(tmp_path):
    path = str(tmp_path / "t.db")
    con = sqlite3.connect(path)
    con.executescript("""
        CREATE TABLE players(id INTEGER PRIMARY KEY, name TEXT, team TEXT, league TEXT, espn_id TEXT, nfl_gsis_id TEXT);
        CREATE TABLE player_game_logs(id INTEGER PRIMARY KEY, player_id INT, league TEXT, season INT, game_no TEXT,
          game_id TEXT, game_date TEXT, team TEXT, opponent TEXT, home_away TEXT, stats TEXT, source TEXT);
        CREATE VIEW player_game_logs_all AS SELECT *, stats AS espn_stats, NULL AS fotmob_stats FROM player_game_logs;
        CREATE TABLE nfl_schedule(game_id TEXT, season INT, week INT, gameday TEXT, home_team TEXT, away_team TEXT, espn TEXT);
        CREATE TABLE nfl_snap_counts(player_id INT, season INT, week INT, team TEXT, off_snaps INT, def_snaps INT);
        CREATE TABLE prop_games(id INTEGER PRIMARY KEY, league TEXT, date TEXT, espn_event_id TEXT, final_home INT);
        CREATE TABLE props(id INTEGER PRIMARY KEY, game_id INT, player_id INT, market TEXT, line REAL, side TEXT, source TEXT);
        CREATE TABLE prop_results(prop_id INT, actual_value REAL, hit INT);
        INSERT INTO players VALUES(1,'Edge Rusher','NYG','nfl','11','g1'),(2,'Kicker','DET','nfl','12','g2');
    """)
    for season, wk in ((2025, 18), (2026, 1), (2026, 2), (2026, 3), (2026, 4)):
        con.execute("INSERT INTO nfl_schedule VALUES(?,?,?,?,'NYG','DET',?)",
                    (f"{season}_{wk:02d}", season, wk, f"{season}-09-{wk:02d}", f"e{season}{wk}"))

    def log(pid, season, wk, stats, team="NYG"):
        con.execute("INSERT INTO player_game_logs(player_id,league,season,game_no,game_id,game_date,team,opponent,stats,source)"
                    " VALUES(?,'nfl',?,?,?,?,?,?,?,'nflverse_weekly')",
                    (pid, season, str(wk), f"{season}_{wk:02d}", f"{season}-09-{wk:02d}",
                     team, "DET" if team == "NYG" else "NYG", json.dumps(stats)))
    log(1, 2025, 18, {"def_sacks": 2})
    log(1, 2026, 1, {"def_sacks": 0.5})
    log(1, 2026, 3, {"def_sacks": 1})
    log(2, 2026, 1, {"fg_made": 2, "pat_made": 3})
    log(2, 2026, 2, {"fg_made": 0, "pat_made": 0}, "DET")
    log(3, 2026, 2, {"rec": 1}, "NYG")
    # Week 2: he played, no stat row, others have theirs. Week 4: snaps came in before any stats did.
    con.executemany("INSERT INTO nfl_snap_counts VALUES(1,2026,?,'NYG',0,?)", [(1, 50), (2, 48), (3, 0), (4, 51)])
    con.commit()
    con.close()

    def connect():
        c = sqlite3.connect(path)
        c.row_factory = sqlite3.Row
        return c
    with mock.patch.object(props, "_db", side_effect=connect):
        yield path


def history(market, line, side="over", pid=1, season=2026):
    return props.prop_history(player_id=pid, market=market, line=line, side=side, league="nfl",
                              season=season, without=None, with_=None)


class TestHistory:
    def test_a_sackless_game_with_no_stat_row_is_a_zero_and_an_unpublished_week_is_not(self, db):
        got = history("sacks", 0.5)
        assert [(g["date"], g["value"]) for g in got["games"]] == [
            ("2026-09-03", 1), ("2026-09-02", 0), ("2026-09-01", 0.5), ("2025-09-18", 2)]
        assert got["games"][1]["opponent"] == "DET"

    def test_a_no_target_game_is_zero_but_a_withheld_longest_is_missing(self, db):
        con = sqlite3.connect(db)
        con.execute("UPDATE player_game_logs SET stats='{\"targets\":0,\"off_snaps\":30}' WHERE player_id=1 AND game_id='2026_01'")
        con.execute("UPDATE player_game_logs SET stats='{\"rec\":2,\"rec_yds\":20,\"off_snaps\":40}' WHERE player_id=1 AND game_id='2026_03'")
        con.commit()
        # 2025 week 18 has neither the field nor a snap count: unknown, so left out.
        assert [(g["date"][-2:], g["value"]) for g in history("receptions", 1.5)["games"]] == [("03", 2), ("01", 0)]
        assert history("longest_reception", 9.5)["games"] == []

    def test_a_result_on_the_line_is_a_push_for_both_sides(self, db):
        for side, rate in (("over", 0.667), ("under", 0.333)):
            got = history("sacks", 0.5, side)
            assert got["games"][2]["hit"] is None
            assert got["hit_rate"]["l5"] == rate
            assert got["hit_rate_n"]["l5"] == 3
            assert got["hit_rate_pushes"]["l5"] == 1

    def test_push_keeps_its_place_in_each_window(self, db):
        values = [2, 2, 2, 0, 1, 0] + [1] * 15
        with sqlite3.connect(db) as con:
            con.execute("DELETE FROM player_game_logs WHERE player_id=1")
            con.execute("DELETE FROM nfl_snap_counts WHERE player_id=1")
            con.executemany(
                "INSERT INTO player_game_logs(player_id,league,season,game_no,game_id,game_date,stats)"
                " VALUES(1,'nfl',2026,?,?,?,?)",
                [(21-i, f"game-{21-i}", f"2026-09-{21-i:02d}", json.dumps({"def_sacks": v}))
                 for i, v in enumerate(values)],
            )
        over, under = (history("sacks", 1, side) for side in ("over", "under"))
        sizes = {"l5": 4, "l10": 5, "l20": 5, "season": 5}
        pushes = {"l5": 1, "l10": 5, "l20": 15, "season": 16}
        assert over["hit_rate_n"] == under["hit_rate_n"] == sizes
        assert over["hit_rate_pushes"] == under["hit_rate_pushes"] == pushes
        assert over["hit_rate"] == {"l5": .75, "l10": .6, "l20": .6, "season": .6}
        assert under["hit_rate"] == {"l5": .25, "l10": .4, "l20": .4, "season": .4}
        assert [g["value"] for g in over["games"][:5]] == values[:5]
        with sqlite3.connect(db) as con:
            con.execute("UPDATE player_game_logs SET stats=? WHERE player_id=1",
                        (json.dumps({"def_sacks": 1}),))
        result = history("sacks", 1)
        assert all(rate is None for rate in result["hit_rate"].values())
        assert result["hit_rate_pushes"]["l5"] == 5
        assert result["hit_rate_n"]["l5"] == 0

    def test_partial_team_release_cannot_prove_zero(self, db):
        with sqlite3.connect(db) as con:
            con.execute("DELETE FROM player_game_logs WHERE team='DET' AND game_id='2026_02'")
        assert "2026-09-02" not in {g["date"] for g in history("sacks", .5)["games"]}

    def test_the_season_rate_is_this_season(self, db):
        got = history("sacks", 0.75)
        assert (got["season"], got["hit_rate_n"]["season"], got["hit_rate"]["season"]) == (2026, 3, 0.333)
        assert got["hit_rate"]["l20"] == 0.5
        assert history("sacks", 0.75, season=2024)["hit_rate"]["season"] is None

    def test_kicking_points_are_three_and_one(self, db):
        for market in ("kicking_points", "total_kicking_points___kicker_(det)"):
            assert [g["value"] for g in history(market, 7.5, pid=2)["games"]] == [0, 9]


class TestSettlement:
    def test_every_charted_market_settles(self):
        # `carries` and the *_tds names are our own vocabulary; no provider ships them.
        ours = {"carries", "interceptions", "rushing_tds", "receiving_tds"}
        for market in set(core_markets._MARKET_STAT_KEY["nfl"]) - ours:
            assert market in NFL_LOG_MARKETS or resolve_market("nfl", market), market

    def test_the_new_names_do_not_reach_college(self):
        for market in ("total_completions", "total_interceptions_thrown", "total_kicking_points"):
            assert resolve_market("ncaaf", market) is None

    def test_longest_completion_comes_from_the_log_or_stays_pending(self, db):
        con = props._db()
        con.execute("UPDATE player_game_logs SET stats='{\"pass_long\": 44}' WHERE player_id=1 AND game_id='2026_01'")
        for event_id, expected in (("e20261", 44), ("e20263", None), ("e20264", None)):
            _, logs = _nfl_game_logs(con, event_id)
            assert actual_from_log(logs.get(1, {}), "longest_pass_completion") == expected

    @pytest.mark.parametrize("cells, twice", [
        ({"kickReturns": 1, "defensive": 1}, 1),                      # one score, listed twice
        ({"kickReturns": 1}, 0),                                      # listed once
        ({"defensive": 1, "interceptions": 1}, 0),                    # an interception return
        ({"puntReturns": 1, "defensive": 1, "interceptions": 1}, 0),  # two different scores
    ])
    def test_a_return_touchdown_is_one_touchdown(self, cells, twice):
        box = {"players": [{"team": {"abbreviation": "LV"}, "statistics": [
            {"name": k, "labels": ["TD"], "athletes": [{"athlete": {"id": "9"}, "stats": [str(v)]}]}
            for k, v in cells.items()]}]}
        prop = {"player_name": "R", "player_team": "LV", "espn_id": "9"}
        assert _nfl_return_touchdowns_counted_twice(box, prop) == twice


class TestAudit:
    def props(self, path, *markets):
        con = sqlite3.connect(path)
        con.execute("INSERT INTO prop_games VALUES(1,'nfl','2026-12-28','401873155',NULL)")
        con.executemany("INSERT INTO props(game_id,player_id,market,line,side,source) VALUES(1,?,?,0.5,'over','x')", markets)
        con.commit()
        con.close()

    def test_clean_board_passes(self, db):
        self.props(db, (1, "sacks"), (2, "kicking_points"))
        assert audit.measure(db)["problems"] == []
        assert audit.main(["--db", db, "--check"]) == 0

    def test_a_market_a_book_just_added_fails_the_check(self, db):
        self.props(db, (1, "sacks"), (1, "quarterback_hurries"))
        assert audit.measure(db)["problems"] == [
            "quarterback_hurries: no chart field (1 lines, 1 players)",
            "quarterback_hurries: no settlement field (1 lines)"]
        assert audit.main(["--db", db, "--check"]) == 1

    def test_nothing_to_check_is_not_a_pass(self, db):
        assert audit.main(["--db", db, "--check"]) == 1


def test_empty_scheduled_offseason_is_only_exempt_for_the_recent_window(db):
    import datetime as dt

    class JulyDate(dt.date):
        @classmethod
        def today(cls):
            return cls(2026, 7, 15)

    with mock.patch.object(audit.dt, "date", JulyDate):
        assert audit.measure(db, since="2026-07-08", allow_empty_offseason=True)["problems"] == []
        assert audit.measure(db, since="2026-07-08")["problems"] == [audit.EMPTY_SCOPE]
        assert audit.measure(db, since="2026-02-01", allow_empty_offseason=True)["problems"] == [audit.EMPTY_SCOPE]
