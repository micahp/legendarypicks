"""Earned collectibles: grading next-goal picks, cards and packs (backend/collectibles.py).

The game data is real: ESPN's summary of Vegas at Minnesota on 2026-12-28 (event 401893012,
won 4-3 in overtime), saved in fixtures/espn_nhl_summary_401893012.json. The picks are test
inputs placed at chosen times around that game's real goal times; they are not fan picks.

Run: cd backend && python3 -m unittest -v test_collectibles
"""
import copy
import json
import os
import sqlite3
import unittest
import unittest.mock

import collectibles as c

FIXTURE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "espn_nhl_summary_401893012.json")
with open(FIXTURE) as fh:
    FINAL = json.load(fh)

GAME = "401893012"
# Real goal times (ESPN wallclock, ms) and scorer ids from the fixture.
FOLIGNO_1ST = 1798486199000   # MIN, 1st 12:53, scorer 5172
LORENZ_2ND = 1798488982000    # MIN, 2nd 7:05, scorer 5080224
STONE_2ND = 1798489795000     # VGK, 2nd 13:29, scorer 5545
BOLDY_OT = 1798493884000      # MIN, OT 0:32, scorer 4565233
MIN_ = 60 * 1000


def _db():
    con = sqlite3.connect(":memory:")
    con.row_factory = sqlite3.Row
    c.ensure_tables(con)
    con.execute("CREATE TABLE predictions (id INTEGER PRIMARY KEY, league TEXT, game_id TEXT,"
                " device_id TEXT, account_id TEXT, match_key TEXT, side TEXT, team_a TEXT, team_b TEXT,"
                " event_date TEXT, created_at_ms INTEGER, lock_at INTEGER, settled_at INTEGER,"
                " result TEXT, points REAL, crowd_share_at_lock REAL)")
    return con


def _live(summary, upto_ms):
    """The same game as it looked live at ``upto_ms``: later goals not yet published."""
    live = copy.deepcopy(summary)
    comp = live["header"]["competitions"][0]
    comp["status"]["type"].update({"state": "in", "completed": False, "name": "STATUS_IN_PROGRESS"})
    live["plays"] = [p for p in live["plays"] if not p.get("scoringPlay")
                     or c._iso_ms(p.get("wallclock")) <= upto_ms]
    return live


NAMES = {p["athlete_id"]: (p["name"], team, p["jersey"]) for team, ps in c.skaters(FINAL).items() for p in ps}


def _insert_pick(con, device, athlete, locked):
    name, team, jersey = NAMES[athlete]
    con.execute("INSERT INTO live_picks(league, game_id, device_id, pick_type, athlete_id, athlete_name,"
                " team_abbrev, jersey, locked_at_ms) VALUES('nhl', ?, ?, 'next_goal', ?, ?, ?, ?, ?)",
                (GAME, device, athlete, name, team, jersey, locked))
    con.commit()


class ReadingTheSummary(unittest.TestCase):
    def test_goals_are_every_scoring_play_in_time_order_with_scorer_and_wallclock(self):
        goals = c.goals(FINAL)
        self.assertEqual(len(goals), 7)
        self.assertEqual([g["scorer_name"] for g in goals][:2], ["Marcus Foligno", "Rieger Lorenz"])
        self.assertEqual(goals[-1]["period"], "OT")
        self.assertTrue(all(g["wallclock_ms"] and g["scorer_id"] for g in goals))
        self.assertEqual(goals[0]["team_abbrev"], "MIN")

    def test_shootout_attempts_are_not_goals(self):
        so = copy.deepcopy(FINAL)
        extra = copy.deepcopy([p for p in so["plays"] if p.get("scoringPlay")][-1])
        extra["period"] = {"number": 5, "displayValue": "SO"}
        extra["wallclock"] = "2026-12-28T21:45:00Z"
        so["plays"].append(extra)
        self.assertEqual(len(c.goals(so)), 7)

    def test_skaters_exclude_goalies_and_carry_numbers(self):
        teams = c.skaters(FINAL)
        self.assertEqual(set(teams), {"VGK", "MIN"})
        boldy = next(p for p in teams["MIN"] if p["athlete_id"] == "4565233")
        self.assertEqual((boldy["name"], boldy["jersey"]), ("Matt Boldy", "12"))
        self.assertFalse(any(p["goalie"] for ps in teams.values() for p in ps))

    def test_game_info_has_colors_and_central_date(self):
        info = c.game_info(FINAL)
        self.assertEqual((info["away"]["abbrev"], info["home"]["abbrev"]), ("VGK", "MIN"))
        self.assertTrue(info["home"]["color"].startswith("#"))
        self.assertEqual(info["game_date"], "2026-12-28")


class GradingNextGoal(unittest.TestCase):
    def test_first_goal_after_lock_decides(self):
        goals = c.goals(FINAL)
        self.assertEqual(c.grade_next_goal(FOLIGNO_1ST + MIN_, "5080224", goals, True, 0)[0], "win")
        self.assertEqual(c.grade_next_goal(FOLIGNO_1ST + MIN_, "5545", goals, True, 0)[0], "loss")

    def test_a_goal_before_the_lock_never_counts(self):
        # Picked Foligno one second after he scored: graded against the next goal (Lorenz).
        result, goal, _ = c.grade_next_goal(FOLIGNO_1ST + 1000, "5172", c.goals(FINAL), True, 0)
        self.assertEqual((result, goal["scorer_name"]), ("loss", "Rieger Lorenz"))

    def test_live_goal_waits_for_the_review_window(self):
        goals = c.goals(_live(FINAL, LORENZ_2ND))
        result, _goal, reason = c.grade_next_goal(FOLIGNO_1ST + MIN_, "5080224", goals, False, LORENZ_2ND + MIN_)
        self.assertIsNone(result)
        self.assertEqual(reason, "goal_under_review_window")
        result, _goal, _ = c.grade_next_goal(FOLIGNO_1ST + MIN_, "5080224", goals, False, LORENZ_2ND + c.STAND_MS)
        self.assertEqual(result, "win")

    def test_no_goal_after_lock_is_void_at_the_final_and_pending_live(self):
        goals = c.goals(FINAL)
        self.assertEqual(c.grade_next_goal(BOLDY_OT + 1000, "4565233", goals, True, 0)[0:3:2], ("void", "no_goal_after_lock"))
        self.assertIsNone(c.grade_next_goal(BOLDY_OT + 1000, "4565233", goals, False, BOLDY_OT + 10 * MIN_)[0])


class SettlingAndCards(unittest.TestCase):
    def test_live_settlement_issues_a_called_it_card_with_rarity(self):
        con = _db()
        for device, athlete in (("d1", "5080224"), ("d2", "5080224"), ("d3", "5545")):
            _insert_pick(con, device, athlete, FOLIGNO_1ST + 2 * MIN_)
        report = c.settle_game_live_picks(con, "nhl", GAME, _live(FINAL, LORENZ_2ND), LORENZ_2ND + c.STAND_MS)
        self.assertEqual((report["settled"], report["cards"]), (3, 2))
        card = c.my_collection(con, "d1", None)["cards"][0]
        self.assertEqual((card["name"], card["ribbon"], card["team"]), ("Rieger Lorenz", "Next goal scorer", "MIN"))
        self.assertEqual(card["eventAt"], LORENZ_2ND)
        self.assertEqual(card["lockedAt"], FOLIGNO_1ST + 2 * MIN_)
        self.assertEqual(card["rarity"]["text"], "2 of 3 fans called it")
        self.assertIsNone(card["rarity"]["percent"])  # fewer than RARITY_MIN_FANS fans
        self.assertEqual(card["signature"], "LP fan")
        self.assertEqual(c.my_collection(con, "d3", None)["cards"], [])

    def test_final_recheck_voids_a_card_whose_goal_was_taken_off(self):
        con = _db()
        _insert_pick(con, "d1", "5080224", FOLIGNO_1ST + 2 * MIN_)
        c.settle_game_live_picks(con, "nhl", GAME, _live(FINAL, LORENZ_2ND), LORENZ_2ND + c.STAND_MS)
        overturned = copy.deepcopy(FINAL)
        overturned["plays"] = [p for p in overturned["plays"] if c._iso_ms(p.get("wallclock")) != LORENZ_2ND]
        report = c.settle_game_live_picks(con, "nhl", GAME, overturned, BOLDY_OT + 60 * MIN_)
        self.assertEqual(report["revoked"], 1)
        row = con.execute("SELECT status, void_reason FROM collectible_cards").fetchone()
        self.assertEqual(tuple(row), ("void", "final_summary_changed_goal"))
        pick = con.execute("SELECT result, goal_scorer_name FROM live_picks").fetchone()
        self.assertEqual(tuple(pick), ("loss", "Mark Stone"))

    def test_settling_twice_issues_one_card(self):
        con = _db()
        _insert_pick(con, "d1", "5080224", FOLIGNO_1ST + 2 * MIN_)
        c.settle_game_live_picks(con, "nhl", GAME, _live(FINAL, LORENZ_2ND), LORENZ_2ND + c.STAND_MS)
        c.settle_game_live_picks(con, "nhl", GAME, FINAL, BOLDY_OT + 60 * MIN_)
        self.assertEqual(con.execute("SELECT COUNT(*) FROM collectible_cards").fetchone()[0], 1)

    def test_place_pick_locks_and_refuses_a_second_open_pick(self):
        con = _db()
        live = _live(FINAL, FOLIGNO_1ST)
        placed = c.place_next_goal_pick(con, "nhl", GAME, "d1", None, "5080224", live, at_ms=FOLIGNO_1ST + MIN_)
        self.assertEqual((placed["athleteName"], placed["jersey"], placed["lockedAt"]), ("Rieger Lorenz", "61", FOLIGNO_1ST + MIN_))
        with self.assertRaises(c.PickError) as err:
            c.place_next_goal_pick(con, "nhl", GAME, "d1", None, "5545", live, at_ms=FOLIGNO_1ST + 2 * MIN_)
        self.assertEqual(err.exception.status, 409)

    def test_place_pick_refuses_a_goalie_a_final_game_and_other_leagues(self):
        con = _db()
        live = _live(FINAL, FOLIGNO_1ST)
        goalie = next(p for p in c.roster(FINAL)["MIN"] if p["goalie"])["athlete_id"]
        for args, status in (((live, "nhl", goalie), 400), ((FINAL, "nhl", "5545"), 409), ((live, "nba", "5545"), 400)):
            summary, league, athlete = args
            with self.assertRaises(c.PickError) as err:
                c.place_next_goal_pick(con, league, GAME, "d1", None, athlete, summary)
            self.assertEqual(err.exception.status, status)


class Packs(unittest.TestCase):
    def _night(self, con, device, winner_result="win"):
        # Winner pick on MIN (home, side B) plus two next-goal picks that both hit.
        con.execute("INSERT INTO predictions(league, game_id, device_id, match_key, side, team_a, team_b,"
                    " event_date, created_at_ms, lock_at, settled_at, result) VALUES('nhl', ?, ?, 'nhl:' || ?,"
                    " 'B', 'Vegas Golden Knights', 'Minnesota Wild', '2026-12-28', 1, 2, 3, ?)",
                    (GAME, device, GAME, winner_result))
        _insert_pick(con, device, "5080224", FOLIGNO_1ST + MIN_)
        _insert_pick(con, device, "5545", LORENZ_2ND + MIN_)
        con.commit()

    def test_three_of_three_earns_a_sealed_pack_of_the_games_top_performers(self):
        con = _db()
        self._night(con, "d1")
        report = c.run(con, lambda *_: FINAL, BOLDY_OT + 60 * MIN_)
        self.assertEqual(report["packs"], 1)
        mine = c.my_collection(con, "d1", None)
        pack = mine["packs"][0]
        self.assertEqual((pack["picksCorrect"], pack["picksTotal"], pack["cardCount"], pack["title"]), (3, 3, 3, "Game Night"))
        self.assertIsNone(pack["openedAt"])
        # Sealed: the pack's cards are hidden until it is opened; the two called-it cards and the
        # winner card show.
        self.assertEqual(sorted(card["kind"] for card in mine["cards"]), ["called_it", "called_it", "called_it"])
        opened = c.open_pack(con, pack["code"], "d1", None)
        self.assertEqual([card["name"] for card in opened["cards"]], ["Matt Boldy", "Mark Stone", "Kirill Kaprizov"])
        self.assertEqual(opened["cards"][0]["statLine"], "1 goal, 1 assist")
        self.assertEqual(len(c.my_collection(con, "d1", None)["cards"]), 6)
        self.assertIsNone(c.open_pack(con, pack["code"], "someone-else", None))

    def test_one_wrong_pick_earns_no_pack(self):
        con = _db()
        self._night(con, "d1", winner_result="loss")
        self.assertEqual(c.run(con, lambda *_: FINAL, BOLDY_OT + 60 * MIN_)["packs"], 0)

    def test_a_pending_winner_pick_keeps_the_game_open(self):
        con = _db()
        self._night(con, "d1")
        con.execute("UPDATE predictions SET settled_at=NULL, result=NULL")
        c.run(con, lambda *_: FINAL, BOLDY_OT + 60 * MIN_)
        self.assertEqual(c.games_to_settle(con), [("nhl", GAME)])
        con.execute("UPDATE predictions SET settled_at=3, result='win'")
        self.assertEqual(c.run(con, lambda *_: FINAL, BOLDY_OT + 60 * MIN_)["packs"], 1)
        self.assertEqual(c.games_to_settle(con), [])

    def test_winner_card_shows_when_the_game_ended_not_when_it_was_graded(self):
        con = _db()
        self._night(con, "d1")
        c.run(con, lambda *_: FINAL, BOLDY_OT + 60 * MIN_)
        card = next(x for x in c.my_collection(con, "d1", None)["cards"] if x["subject"] == "team")
        self.assertEqual((card["name"], card["ribbon"], card["statLine"]), ("Minnesota Wild", "Game winner", "VGK 3, MIN 4"))
        self.assertEqual(card["eventAt"], c.game_end_ms(FINAL))
        self.assertGreaterEqual(card["eventAt"], BOLDY_OT)

    def test_rivalry_title(self):
        info = {"away": {"abbrev": "EDM"}, "home": {"abbrev": "CGY"}}
        self.assertEqual(c.pack_title("nhl", info), "Battle of Alberta")


class Corrections(unittest.TestCase):
    """A final corrected after grading (Discussion 82): rewards follow the new grade."""

    def _store_final(self, con):
        from settlement import stored_summary
        stored_summary.ensure_table(con)
        con.execute("INSERT INTO game_summaries VALUES('nhl', ?, ?, 'post', 1, '2026-12-29T05:00Z', 'test')",
                    (GAME, json.dumps(FINAL)))
        con.commit()

    def _graded_night(self, winner="win"):
        con = _db()
        Packs._night(None, con, "d1", winner_result=winner)
        c.run(con, lambda *_: FINAL, BOLDY_OT + 60 * MIN_)
        return con

    def test_a_win_corrected_to_a_loss_revokes_the_winner_card_and_the_pack_and_both_come_back(self):
        con = self._graded_night()
        pack = c.my_collection(con, "d1", None)["packs"][0]
        c.open_pack(con, pack["code"], "d1", None)
        self.assertEqual(len(c.my_collection(con, "d1", None)["cards"]), 6)
        con.execute("UPDATE predictions SET result='loss', settled_at=?", (c.now_ms(),))
        report = c.reconcile_corrections(con)
        self.assertEqual(report["cards"], {"revoked": 1, "reinstated": 0})
        self.assertEqual(report["packs"]["revoked"], 1)
        mine = c.my_collection(con, "d1", None)
        self.assertEqual(mine["packs"], [])
        self.assertEqual(sorted(x["ribbon"] for x in mine["cards"] if x["status"] == "active"),
                         ["Next goal scorer", "Next goal scorer"])
        voided = {x["ribbon"]: x["voidReason"] for x in mine["cards"] if x["status"] == "void"}
        self.assertEqual(voided, {"Game winner": c.CORRECTED, "Game night": c.PACK_REVOKED})
        self.assertIsNone(c.open_pack(con, pack["code"], "d1", None))
        # Running again changes nothing.
        again = c.reconcile_corrections(con)
        self.assertEqual((again["cards"]["revoked"], again["packs"]["revoked"]), (0, 0))
        # Corrected back: the same card and the same pack return, nothing duplicated.
        con.execute("UPDATE predictions SET result='win', settled_at=?", (c.now_ms(),))
        back = c.reconcile_corrections(con)
        self.assertEqual((back["cards"]["reinstated"], back["packs"]["reinstated"], back["packs"]["awarded"]), (1, 1, 0))
        mine = c.my_collection(con, "d1", None)
        self.assertEqual([p["code"] for p in mine["packs"]], [pack["code"]])
        self.assertEqual(sum(1 for x in mine["cards"] if x["status"] == "active"), 6)
        self.assertEqual(con.execute("SELECT COUNT(*) FROM collectible_cards").fetchone()[0], 6)

    def test_a_loss_corrected_to_a_win_issues_the_card_and_awards_the_pack(self):
        con = self._graded_night(winner="loss")
        self._store_final(con)
        self.assertEqual(c.my_collection(con, "d1", None)["packs"], [])
        self.assertEqual(c.games_to_settle(con), [])  # The final was already judged.
        con.execute("UPDATE predictions SET result='win', settled_at=?", (c.now_ms(),))
        report = c.run(con, lambda *_: FINAL, BOLDY_OT + 60 * MIN_)
        self.assertEqual((report["winner_cards"], report["corrections"]["packs"]["awarded"]), (1, 1))
        self.assertEqual(len(c.my_collection(con, "d1", None)["packs"]), 1)

    def test_welcome_packs_are_never_judged(self):
        con = _db()
        _scoreboard(con)
        with unittest.mock.patch.object(c, "now_ms", return_value=NOW):
            pack = c.claim_welcome_pack(con, "nhl", GAME, "d9", None, FINAL)
        # d9 made no picks on this game; an earned pack would be revoked, a welcome pack is not.
        self.assertEqual(c.rejudge_packs(con, "nhl", GAME)["revoked"], 0)
        self.assertEqual(c.welcome_pack(con, "d9", None)["code"], pack["code"])
        self.assertEqual(len(c.open_pack(con, pack["code"], "d9", None)["cards"]), 3)


def _scoreboard(con, game_id=GAME, start="2026-12-28T19:00Z", state="post"):
    if not c._has_table(con, "scoreboard_snapshots"):
        con.execute("CREATE TABLE scoreboard_snapshots (league TEXT, game_date TEXT, game_id TEXT, payload TEXT,"
                    " state TEXT, start_time TEXT, fetched_at TEXT)")
    payload = json.dumps({"away": {"abbrev": "VGK", "name": "Vegas Golden Knights", "score": 3.0},
                          "home": {"abbrev": "MIN", "name": "Minnesota Wild", "score": 4.0}, "status_detail": "Final/OT"})
    con.execute("INSERT INTO scoreboard_snapshots VALUES('nhl', '2026-12-28', ?, ?, ?, ?, 'x')", (game_id, payload, state, start))
    con.commit()


NOW = c._iso_ms("2026-12-29T00:00:00Z")


class WelcomePack(unittest.TestCase):
    def test_recent_finals_are_offered_newest_first_and_old_or_live_games_are_not(self):
        con = _db()
        _scoreboard(con)
        _scoreboard(con, "old", "2026-12-10T00:00Z")
        _scoreboard(con, "live", "2026-12-28T23:00Z", state="in")
        games = c.welcome_games(con, NOW)
        self.assertEqual([g["gameId"] for g in games], [GAME])
        self.assertEqual((games[0]["away"], games[0]["home"], games[0]["awayScore"], games[0]["homeScore"]), ("VGK", "MIN", 3, 4))

    def test_one_free_pack_per_device_labeled_welcome_never_earned(self):
        con = _db()
        _scoreboard(con)
        with unittest.mock.patch.object(c, "now_ms", return_value=NOW):
            pack = c.claim_welcome_pack(con, "nhl", GAME, "d1", None, FINAL)
            self.assertEqual((pack["kind"], pack["picksCorrect"], pack["picksTotal"], pack["cardCount"]), ("welcome", 0, 0, 3))
            with self.assertRaises(c.PickError) as err:
                c.claim_welcome_pack(con, "nhl", GAME, "d1", None, FINAL)
            self.assertEqual(err.exception.status, 409)
        cards = c.open_pack(con, pack["code"], "d1", None)["cards"]
        self.assertEqual([card["name"] for card in cards], ["Matt Boldy", "Mark Stone", "Kirill Kaprizov"])
        self.assertEqual({(card["kind"], card["ribbon"]) for card in cards}, {("welcome", "Welcome pack")})
        self.assertEqual(c.welcome_pack(con, "d1", None)["code"], pack["code"])

    def test_the_database_refuses_a_second_welcome_pack_even_if_the_check_is_skipped(self):
        con = _db()
        con.execute("INSERT INTO collectible_welcome VALUES('d1', 1, 'acct', 1)")
        with self.assertRaises(sqlite3.IntegrityError):
            con.execute("INSERT INTO collectible_welcome VALUES('d1', 2, NULL, 1)")
        with self.assertRaises(sqlite3.IntegrityError):
            con.execute("INSERT INTO collectible_welcome VALUES('d2', 3, 'acct', 1)")

    def test_one_per_account_across_devices(self):
        con = _db()
        _scoreboard(con)
        _scoreboard(con, "401893999")
        with unittest.mock.patch.object(c, "now_ms", return_value=NOW):
            c.claim_welcome_pack(con, "nhl", GAME, "phone", "acct", FINAL)
            with self.assertRaises(c.PickError):
                c.claim_welcome_pack(con, "nhl", "401893999", "tablet", "acct", FINAL)

    def test_sign_in_keeps_one_welcome_pack_on_the_account(self):
        con = _db()
        _scoreboard(con)
        _scoreboard(con, "401893999")
        with unittest.mock.patch.object(c, "now_ms", return_value=NOW):
            c.claim_welcome_pack(con, "nhl", GAME, "phone", "acct", FINAL)
            c.claim_welcome_pack(con, "nhl", "401893999", "tablet", None, FINAL)  # guest on a second device
        c.claim(con, "tablet", "acct")  # signing in there must not break the one-per-account rule
        n = con.execute("SELECT COUNT(*) FROM collectible_welcome WHERE account_id='acct'").fetchone()[0]
        self.assertEqual(n, 1)
        held = con.execute("SELECT p.account_id FROM collectible_welcome w JOIN collectible_packs p ON p.id=w.pack_id"
                           " WHERE w.device_id='tablet'").fetchone()[0]
        self.assertIsNone(held)

    def test_only_offered_games_can_be_chosen(self):
        con = _db()
        with self.assertRaises(c.PickError) as err:
            c.claim_welcome_pack(con, "nhl", GAME, "d1", None, FINAL)
        self.assertEqual(err.exception.status, 400)

    def test_earned_packs_are_kind_earned(self):
        con = _db()
        Packs()._night(con, "d1")
        c.run(con, lambda *_: FINAL, BOLDY_OT + 60 * MIN_)
        self.assertEqual(c.my_collection(con, "d1", None)["packs"][0]["kind"], "earned")


class PublicCardAndRarity(unittest.TestCase):
    def test_sealed_pack_cards_are_not_public(self):
        con = _db()
        Packs()._night(con, "d1")
        c.run(con, lambda *_: FINAL, BOLDY_OT + 60 * MIN_)
        sealed = con.execute("SELECT code FROM collectible_cards WHERE pack_id IS NOT NULL").fetchone()[0]
        self.assertIsNone(c.public_card(con, sealed))
        called = con.execute("SELECT code FROM collectible_cards WHERE kind='called_it' LIMIT 1").fetchone()[0]
        self.assertEqual(c.public_card(con, called)["signature"], "LP fan")

    def test_rarity_text(self):
        self.assertEqual(c.rarity(1, 1)["text"], "The only fan who called it")
        self.assertEqual(c.rarity(137, 4821), {"count": 137, "total": 4821, "percent": 2.8,
                                               "text": "137 of 4,821 fans called it"})
        self.assertIsNone(c.rarity(0, 5))


if __name__ == "__main__":
    unittest.main()
