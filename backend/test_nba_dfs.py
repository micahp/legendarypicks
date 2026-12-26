"""NBA daily fantasy (DraftKings-style classic): rules, salaries, entries, late swap, Out players,
live scoring, leaderboard and finalization.

Game A is a real ESPN NBA summary (MIN at NY, 2023-03-20, Julius Randle's 57), trimmed, from
`fixtures/espn_nba_summary_401469228.json`. A daily slate needs two games, so game B (BOS at MIA, later
the same Eastern day) is the same box relabeled with other teams and athlete ids. Unit-test data only.
"""
import copy
import json
import os
import sqlite3
import sys
import unittest
from datetime import date, datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(__file__))

import ingest_nba_injury_report
import ingest_nba_schedule
import nba_dfs
import nba_dfs_entries as entries
import nba_dfs_salaries as salaries
import nba_weekly_stats as stats
import refresh_nba_dfs
from ingest_nfl_logs import ensure_table as ensure_logs
from roster_membership import create_roster_schema

FIXTURE = os.path.join(os.path.dirname(__file__), "fixtures", "espn_nba_summary_401469228.json")
DAY = date(2023, 3, 20)
GAME_A, GAME_B = "401469228", "401469999"
TIP_A = datetime(2023, 3, 20, 23, 30, tzinfo=timezone.utc)   # 7:30 PM ET
TIP_B = datetime(2023, 3, 21, 2, 0, tzinfo=timezone.utc)     # 10:00 PM ET, same Eastern day
BEFORE = datetime(2023, 3, 20, 15, tzinfo=timezone.utc)
LIVE_A = TIP_A + timedelta(hours=1)                          # A live, B not started
FINAL = TIP_B + timedelta(hours=3)
DEV_A, DEV_B, DEV_C = "device-aaaa-1111", "device-bbbb-2222", "device-cccc-3333"
ROSTER_POS = {"PG": "G", "SG": "G", "SF": "F", "PF": "F", "C": "C", "G": "G", "F": "F"}


def box(game="A", state="final"):
    payload = json.load(open(FIXTURE))
    if game == "B":
        swap = {"MIN": "BOS", "NY": "MIA"}
        for c in payload["header"]["competitions"][0]["competitors"]:
            c["team"]["abbreviation"] = swap[c["team"]["abbreviation"]]
        for block in payload["boxscore"]["players"]:
            block["team"]["abbreviation"] = swap[block["team"]["abbreviation"]]
            for row in block["statistics"][0]["athletes"]:
                row["athlete"]["id"] = "9" + row["athlete"]["id"]
                row["athlete"]["displayName"] = "B " + row["athlete"]["displayName"]
    if state == "live":
        payload["header"]["competitions"][0]["status"]["type"] = {
            "id": "2", "name": "STATUS_IN_PROGRESS", "state": "in", "completed": False,
            "detail": "4:11 - 3rd Quarter", "shortDetail": "Q3 4:11"}
    return payload


class FantasyPoints(unittest.TestCase):
    def test_draftkings_points_by_hand(self):
        line = lambda pts, tpm, reb, ast, stl, blk, to: {"PTS": pts, "3PM": tpm, "REB": reb, "AST": ast,
                                                          "STL": stl, "BLK": blk, "TO": to}
        self.assertEqual(nba_dfs.fantasy_hundredths(line(57, 8, 4, 1, 0, 0, 4)), 6550)   # Randle 65.5
        self.assertEqual(nba_dfs.fantasy_hundredths(line(24, 3, 4, 11, 2, 1, 2)), 5350)  # Conley 53.5 with DD
        self.assertEqual(nba_dfs.fantasy_hundredths(line(10, 1, 9, 5, 1, 0, 3)), 2975)   # 9 boards: no DD
        # Triple-double: +1.5 for the double-double and +3 for the triple.
        self.assertEqual(nba_dfs.fantasy_hundredths(line(10, 0, 10, 10, 0, 0, 0)), 1000 + 1250 + 1500 + 450)
        self.assertEqual(nba_dfs.bonus_label(line(10, 0, 10, 10, 0, 0, 0)), "TD")
        with self.assertRaises(ValueError):
            nba_dfs.fantasy_hundredths({"PTS": 10, "REB": 1, "AST": 1, "STL": 0, "BLK": 0, "TO": 0})

    def test_positions(self):
        self.assertEqual(nba_dfs.eligible_positions("PG", "G"), ("PG",))
        self.assertEqual(nba_dfs.eligible_positions("SG", "GF"), ("SG", "SF"))
        self.assertEqual(nba_dfs.eligible_positions("C", "FC"), ("PF", "C"))
        self.assertEqual(nba_dfs.eligible_positions("G", "G"), ("PG", "SG"))
        self.assertEqual(nba_dfs.eligible_positions(None, "F"), ("SF", "PF"))
        self.assertEqual(nba_dfs.eligible_positions(None, "GF"), ("SG", "SF"))
        with self.assertRaises(nba_dfs.RuleError):
            nba_dfs.eligible_positions(None, None)

    def test_salary_scale(self):
        self.assertEqual(nba_dfs.salary_for(None), 3000)
        self.assertEqual(nba_dfs.salary_for(10), 3000)
        self.assertEqual(nba_dfs.salary_for(31.23), 6200)
        self.assertEqual(nba_dfs.salary_for(50), 10000)
        self.assertEqual(nba_dfs.salary_for(70), 11000)


class Seeded(unittest.TestCase):
    def setUp(self):
        c = self.c = sqlite3.connect(":memory:")
        c.row_factory = sqlite3.Row
        c.executescript(ingest_nba_schedule.SCHEMA)
        c.execute("CREATE TABLE players (id INTEGER PRIMARY KEY, name TEXT, league TEXT, espn_id TEXT)")
        create_roster_schema(c)
        ensure_logs(c)
        for gid, tip, away, home in ((GAME_A, TIP_A, "MIN", "NY"), (GAME_B, TIP_B, "BOS", "MIA")):
            c.execute("""INSERT INTO nba_schedule (game_id, season, season_type, game_code, game_date, start_utc,
                         away_team, home_team, status, status_text, espn, source, ingested_at)
                         VALUES (?, 2023, 'REG', ?, '2023-03-20', ?, ?, ?, 1, 'sched', ?, 'test', 'x')""",
                      (gid, gid, tip.strftime("%Y-%m-%dT%H:%M:%SZ"), away, home, gid))
        snap = c.execute("""INSERT INTO roster_snapshots (league, season, source, captured_at, published_at,
                     source_checksum, source_payload, team_count, player_count, status)
                     VALUES ('nba', 2023, 'test', '2023-03-20T00:00:00Z', '2023-03-20T00:00:00Z', 'x', '[]',
                     4, 0, 'published')""").lastrowid
        self.ids = {}
        pid = 100
        for game in ("A", "B"):
            for block in box(game)["boxscore"]["players"]:
                team = block["team"]["abbreviation"]
                for row in block["statistics"][0]["athletes"]:
                    a = row["athlete"]
                    pid += 1
                    pos = a["position"]["abbreviation"]
                    self.ids[a["displayName"]] = pid
                    c.execute("INSERT INTO players VALUES (?,?,'nba',?)", (pid, a["displayName"], a["id"]))
                    c.execute("""INSERT INTO roster_memberships (snapshot_id, player_id, source_player_key, team,
                                 position, jersey, roster_status, display_name) VALUES (?,?,?,?,?,'0','active',?)""",
                              (snap, pid, f"k{pid}", team, "GF" if a["displayName"] == "Kyle Anderson"
                               else ROSTER_POS[pos], a["displayName"]))
                    if a["displayName"] != "Josh Hart":  # Hart: no ESPN position stored, nba.com G decides
                        salaries.record_position(c, pid, pos, a["id"], "2023-03-19", "test")
        c.commit()

    def lineup(self, **override):
        picks = {"PG": "Mike Conley", "SG": "RJ Barrett", "SF": "Kyle Anderson", "PF": "Julius Randle",
                 "C": "Rudy Gobert", "G": "Jalen Brunson", "F": "Taurean Prince", "UTIL": "B Mitchell Robinson"}
        picks.update(override)
        return {slot: self.ids[name] for slot, name in picks.items()}

    def injury(self, name, team, status, day="2023-03-20", published="2023-03-20T17:00:00Z", url="r1"):
        c = self.c
        c.executescript(ingest_nba_injury_report.SCHEMA)
        c.execute("INSERT OR IGNORE INTO nba_injury_reports VALUES (?,?,?,?,?,?)", (url, published, published, "x", 1, 1))
        c.execute("INSERT OR IGNORE INTO nba_injury_report_teams VALUES (?,?,?,?,1)", (url, day, "BOS@MIA", team))
        c.execute("INSERT INTO nba_injury_report_entries VALUES (?,?,?,?,?,?,?,?)",
                  (url, day, "BOS@MIA", team, name, self.ids[name], status, "Injury/Illness - Test"))
        c.commit()


class Salaries(Seeded):
    def log(self, name, day, minutes, pts, season=2023, game_type="REG"):
        stats_line = {"MIN": minutes, "PTS": pts, "3PM": 0, "REB": 0, "AST": 0, "STL": 0, "BLK": 0, "TO": 0}
        self.c.execute("""INSERT INTO player_game_logs (player_id, league, season, game_no, game_id, game_date,
                          team, stats, source, source_player_key, game_type)
                          VALUES (?, 'nba', ?, ?, ?, ?, 'NY', ?, 'espn', ?, ?)""",
                       (self.ids[name], season, day, day, day, json.dumps(stats_line), f"s{self.ids[name]}", game_type))

    def test_fppg_uses_games_played_this_season_before_the_slate(self):
        self.log("Julius Randle", "2023-03-15", 35, 48)
        self.log("Julius Randle", "2023-03-17", 36, 52)
        self.log("Julius Randle", "2023-03-18", 0, 0)        # did not play: not in the average
        self.log("Julius Randle", "2023-03-20", 37, 57)      # the slate's own day: not known yet
        self.log("Julius Randle", "2022-12-01", 30, 10, season=2022)  # last season: ignored
        f = salaries.recent_fppg(self.c, [self.ids["Julius Randle"]], DAY)[self.ids["Julius Randle"]]
        self.assertEqual((f["fppg"], f["games"], f["through"]), (50.0, 2, "2023-03-17"))
        row = entries.build_slate(self.c, DAY, BEFORE)
        p = entries._players(self.c, row["id"])[self.ids["Julius Randle"]]
        self.assertEqual((p["salary"], p["fppg"]), (10000, 50.0))
        self.assertEqual(entries._players(self.c, row["id"])[self.ids["Mike Conley"]]["salary"], 3000)


class SlatesAndEntries(Seeded):
    def test_a_day_the_lobby_does_not_offer_yet_is_not_frozen(self):
        early = BEFORE - timedelta(days=2)
        with self.assertRaises(entries.EntryError) as refused:
            entries.pool_view(self.c, DAY, early)
        self.assertEqual(refused.exception.code, "no_slate")
        self.assertIsNone(entries.stored_slate(self.c, DAY))
        self.assertIsNotNone(entries.build_slate(self.c, DAY, BEFORE - timedelta(days=1)))

    def test_slate_freezes_pool_with_positions_and_is_never_built_after_first_tip(self):
        self.assertIsNone(entries.build_slate(self.c, DAY, TIP_A))
        row = entries.build_slate(self.c, DAY, BEFORE)
        self.assertEqual((row["id"], row["first_lock"], row["last_lock"]),
                         ("nba-dfs-2023-03-20", "2023-03-20T23:30:00Z", "2023-03-21T02:00:00Z"))
        players = entries._players(self.c, row["id"])
        self.assertEqual(json.loads(players[self.ids["Kyle Anderson"]]["positions"]), ["SG", "SF"])
        self.assertEqual(json.loads(players[self.ids["Josh Hart"]]["positions"]), ["PG", "SG"])
        self.assertEqual(json.loads(players[self.ids["Rudy Gobert"]]["positions"]), ["C"])
        self.assertEqual(len(players), 54)

    def test_enter_validates_slots_cap_and_two_games(self):
        entries.build_slate(self.c, DAY, BEFORE)
        owner = entries.owner_key(DEV_A)
        saved = entries.save_entry(self.c, DAY, owner, self.lineup(), now=BEFORE)
        self.assertEqual((saved["revision"], saved["entries_closed"]), (1, False))
        with self.assertRaises(entries.EntryError) as bad_slot:
            entries.save_entry(self.c, DAY, owner, self.lineup(PG="Rudy Gobert", C="Mike Conley"), now=BEFORE)
        self.assertEqual(bad_slot.exception.code, "slot")
        with self.assertRaises(entries.EntryError) as one_game:
            entries.save_entry(self.c, DAY, owner, self.lineup(UTIL="Naz Reid"), now=BEFORE)
        self.assertEqual(one_game.exception.code, "games")
        self.c.execute("UPDATE nba_dfs_slate_players SET salary=11000")
        self.c.commit()
        with self.assertRaises(entries.EntryError) as cap:
            entries.save_entry(self.c, DAY, owner, self.lineup(), now=BEFORE)
        self.assertEqual(cap.exception.code, "cap")

    def test_out_player_cannot_be_added_but_shows_in_pool(self):
        entries.build_slate(self.c, DAY, BEFORE)
        self.injury("B Mitchell Robinson", "BOS", "Out")
        self.injury("B Josh Hart", "BOS", "Questionable")
        pool = entries.pool_view(self.c, DAY, BEFORE)
        out = next(p for p in pool["players"] if p["id"] == self.ids["B Mitchell Robinson"])
        self.assertEqual((out["injury"]["letter"], out["addable"]), ("O", False))
        q = next(p for p in pool["players"] if p["id"] == self.ids["B Josh Hart"])
        self.assertEqual((q["injury"]["letter"], q["addable"]), ("Q", True))
        with self.assertRaises(entries.EntryError) as refused:
            entries.save_entry(self.c, DAY, entries.owner_key(DEV_A), self.lineup(), now=BEFORE)
        self.assertEqual((refused.exception.code, refused.exception.status), ("out", 422))

    def test_out_report_for_another_day_does_not_block(self):
        entries.build_slate(self.c, DAY, BEFORE)
        self.injury("B Mitchell Robinson", "BOS", "Out", day="2023-03-18")
        entries.save_entry(self.c, DAY, entries.owner_key(DEV_A), self.lineup(), now=BEFORE)

    def test_late_swap(self):
        entries.build_slate(self.c, DAY, BEFORE)
        owner = entries.owner_key(DEV_A)
        entries.save_entry(self.c, DAY, owner, self.lineup(), now=BEFORE)
        with self.assertRaises(entries.EntryError) as closed:
            entries.save_entry(self.c, DAY, entries.owner_key(DEV_C), self.lineup(), now=LIVE_A)
        self.assertEqual((closed.exception.code, closed.exception.status), ("entries_closed", 423))
        swapped = entries.save_entry(self.c, DAY, owner, self.lineup(UTIL="B Julius Randle"), now=LIVE_A)
        self.assertEqual(swapped["revision"], 2)
        with self.assertRaises(entries.EntryError) as locked_slot:
            entries.save_entry(self.c, DAY, owner, self.lineup(PF="B Taurean Prince", UTIL="B Julius Randle"),
                               now=LIVE_A)
        self.assertEqual((locked_slot.exception.code, locked_slot.exception.status), ("slot_locked", 423))
        with self.assertRaises(entries.EntryError) as locked_player:
            entries.save_entry(self.c, DAY, owner, self.lineup(UTIL="Naz Reid"), now=LIVE_A)
        self.assertEqual(locked_player.exception.code, "player_locked")
        with self.assertRaises(entries.EntryError) as done:
            entries.save_entry(self.c, DAY, owner, self.lineup(UTIL="B Josh Hart"), now=FINAL)
        self.assertEqual(done.exception.code, "locked")
        # An Out player already in a slot may stay; another swap elsewhere still saves.
        self.injury("B Julius Randle", "BOS", "Out")
        entries.save_entry(self.c, DAY, owner, self.lineup(UTIL="B Julius Randle"), now=LIVE_A)


class Scoring(Seeded):
    def setUp(self):
        super().setUp()
        entries.build_slate(self.c, DAY, BEFORE)
        self.a = entries.owner_key(DEV_A)
        self.b = entries.owner_key(DEV_B)
        entries.save_entry(self.c, DAY, self.a, self.lineup(), now=BEFORE, display_name="Micah")
        entries.save_entry(self.c, DAY, self.b, self.lineup(F="Jaden McDaniels"), now=BEFORE)

    def test_three_pointers_read_from_the_real_box(self):
        parsed = stats.parse_summary(box())
        randle = next(l for l in parsed["lines"] if l["name"] == "Julius Randle")
        self.assertEqual(randle["stats"], {"PTS": 57, "REB": 4, "AST": 1, "STL": 0, "BLK": 0, "TO": 4, "3PM": 8})
        bad = box()
        bad["boxscore"]["players"][0]["statistics"][0]["athletes"][0]["stats"][2] = "9-8"
        with self.assertRaises(stats.SummaryError):
            stats.parse_summary(bad)

    def test_live_points_ranks_and_unstarted_game(self):
        stats.store_summary(self.c, GAME_A, GAME_A, box("A", "live"), observed_at=LIVE_A)
        live = entries.live_entry(self.c, DAY, self.a, LIVE_A + timedelta(minutes=1))
        by_slot = {s["slot"]: s for s in live["slots"]}
        self.assertEqual(by_slot["PF"]["points"], 65.5)
        self.assertEqual((by_slot["PG"]["points"], by_slot["PG"]["bonus"]), (53.5, "DD"))
        self.assertEqual(by_slot["UTIL"]["state"], "scheduled")
        self.assertIsNone(by_slot["UTIL"]["points"])
        # Conley 53.5, Barrett 19, Anderson 29.75, Randle 65.5, Gobert 33.25, Brunson 45.5, Prince 47.25
        self.assertEqual(live["points"], 293.75)
        self.assertEqual((live["rank"], live["entries"], live["players_left"]), (1, 2, 1))
        self.assertEqual(by_slot["PF"]["drafted_pct"], 100.0)
        board = entries.leaderboard_view(self.c, DAY, LIVE_A + timedelta(minutes=1), owner=self.a)
        self.assertEqual([(r["rank"], r["name"], r["points"]) for r in board["rows"]],
                         [(1, "Micah", 293.75), (2, board["rows"][1]["name"], 268.5)])
        self.assertTrue(board["you"]["you"])

    def test_bench_player_in_a_live_game_is_not_called_a_coachs_decision(self):
        def benched(state, reason):
            payload = box("A", state)
            for block in payload["boxscore"]["players"]:
                for row in block["statistics"][0]["athletes"]:
                    if row["athlete"]["displayName"] == "Julius Randle":
                        row.update(didNotPlay=True, reason=reason, stats=[])
            return payload

        def randle(at):
            slots = entries.live_entry(self.c, DAY, self.a, at + timedelta(minutes=1))["slots"]
            return next(s for s in slots if s["name"] == "Julius Randle")

        stats.store_summary(self.c, GAME_A, GAME_A, benched("live", "COACH'S DECISION"), observed_at=LIVE_A)
        self.assertEqual((randle(LIVE_A)["reason"], randle(LIVE_A)["points"]), ("not_entered", 0))
        hurt = LIVE_A + timedelta(minutes=3)
        stats.store_summary(self.c, GAME_A, GAME_A, benched("live", "RIGHT ANKLE SPRAIN"), observed_at=hurt)
        self.assertEqual(randle(hurt)["reason"], "RIGHT ANKLE SPRAIN")
        final = LIVE_A + timedelta(hours=1)
        stats.store_summary(self.c, GAME_A, GAME_A, benched("final", "COACH'S DECISION"), observed_at=final)
        self.assertEqual(randle(final)["reason"], "COACH'S DECISION")

    def test_out_player_is_flagged_in_the_lobby_and_not_playing_now(self):
        payload = box("A", "live")
        for block in payload["boxscore"]["players"]:
            for row in block["statistics"][0]["athletes"]:
                if row["athlete"]["displayName"] == "Julius Randle":
                    randle_stats = row["stats"]
                    row.update(didNotPlay=True, reason="COACH'S DECISION", stats=[])
        stats.store_summary(self.c, GAME_A, GAME_A, payload, observed_at=LIVE_A)
        now = LIVE_A + timedelta(minutes=1)

        def counts():
            row = next(r for r in entries.leaderboard_view(self.c, DAY, now, owner=self.a)["rows"] if r["you"])
            return (entries.live_entry(self.c, DAY, self.a, now)["players_live"], row["players_live"],
                    entries.my_contests(self.c, self.a, now)["live"][0]["players_live"])

        def flagged():
            slate = next(s for s in entries.lobby(self.c, now, self.a)["slates"])
            return [(p["name"], p["locked"]) for p in slate["out_players"]]

        self.assertEqual((counts(), flagged()), ((7, 7, 7), []))
        self.injury("Julius Randle", "NY", "Out")
        self.injury("B Mitchell Robinson", "BOS", "Out")
        self.injury("Jalen Brunson", "NY", "Out")  # listed Out, but the box shows Brunson playing
        self.assertEqual(counts(), (6, 6, 6))
        self.assertEqual(flagged(), [("Julius Randle", True), ("B Mitchell Robinson", False)])
        for block in payload["boxscore"]["players"]:  # Randle checks in: a minute played, no counting stat yet
            for line in block["statistics"][0]["athletes"]:
                if line["athlete"]["displayName"] == "Julius Randle":
                    line.update(didNotPlay=False, stats=["0-0" if "-" in v else "0" for v in randle_stats])
        now = LIVE_A + timedelta(minutes=4)
        stats.store_summary(self.c, GAME_A, GAME_A, payload, observed_at=LIVE_A + timedelta(minutes=3))
        self.assertEqual((counts(), flagged()), ((7, 7, 7), [("B Mitchell Robinson", False)]))
        self.assertEqual(entries.lobby(self.c, now)["slates"][0]["out_players"], [], "only your own lineup is flagged")

    def test_tipped_game_without_a_read_withholds_ranks(self):
        stats.store_summary(self.c, GAME_A, GAME_A, box("A", "live"), observed_at=LIVE_A)
        later = TIP_B + timedelta(minutes=30)
        board = entries.leaderboard_view(self.c, DAY, later)
        self.assertTrue(all(r["rank"] is None for r in board["rows"]))
        self.assertIsNotNone(board["ranks_withheld"])

    def test_final_settles_and_corrections_revise(self):
        stats.store_summary(self.c, GAME_A, GAME_A, box("A"), observed_at=FINAL)
        stats.store_summary(self.c, GAME_B, GAME_B, box("B"), observed_at=FINAL)
        result = entries.finalize(self.c, DAY, FINAL + timedelta(minutes=1))
        self.assertEqual((result["status"], result["revision"]), ("finalized", 1))
        mine = entries.my_contests(self.c, self.a, FINAL + timedelta(minutes=1))
        self.assertEqual(len(mine["completed"]), 1)
        self.assertEqual(mine["completed"][0]["rank"], 1)
        fixed = box("A")
        row = next(r for r in fixed["boxscore"]["players"][1]["statistics"][0]["athletes"]
                   if r["athlete"]["displayName"] == "Julius Randle")
        row["stats"][-1] = "55"
        fixed["header"]["competitions"][0]["competitors"][0]["score"] = str(
            int(fixed["header"]["competitions"][0]["competitors"][0]["score"]) - 2)
        stats.store_summary(self.c, GAME_A, GAME_A, fixed, observed_at=FINAL + timedelta(hours=1))
        again = entries.finalize(self.c, DAY, FINAL + timedelta(hours=1, minutes=1))
        self.assertEqual((again["status"], again["revision"], again["reason"]), ("finalized", 2, "stat_correction"))

    def test_lobby_and_my_contests_upcoming(self):
        tomorrow = self.c.execute("SELECT COUNT(*) FROM nba_dfs_slates").fetchone()[0]
        lobby = entries.lobby(self.c, BEFORE, self.a)
        self.assertEqual([s["day"] for s in lobby["slates"]], ["2023-03-20"])
        self.assertEqual((lobby["slates"][0]["entries"], lobby["slates"][0]["state"]), (2, "open"))
        self.assertIsNotNone(lobby["slates"][0]["entry_id"])
        self.assertEqual(tomorrow, 1)
        self.assertEqual(len(entries.my_contests(self.c, self.a, BEFORE)["upcoming"]), 1)

    def test_refresh_reads_each_started_game_once_and_settles(self):
        calls = []

        def fetch(league, event):
            calls.append(event)
            return box("A") if event == GAME_A else box("B")

        report = refresh_nba_dfs.run(self.c, FINAL, apply=True, fetch_summary=fetch)
        self.assertEqual(sorted(calls), [GAME_A, GAME_B])
        today = next(d for d in report["days"] if d["day"] == "2023-03-20")
        self.assertEqual(today["finalize"]["status"], "finalized")
        refresh_nba_dfs.run(self.c, FINAL + timedelta(minutes=3), apply=True, fetch_summary=fetch)
        self.assertEqual(len(calls), 2, "a final read is not repeated inside the hourly recheck")

    def test_games_on_from_first_tip_until_the_last_final(self):
        self.c.row_factory = entries.sqlite3.Row
        row = entries.stored_slate(self.c, DAY)
        first, last = entries._parse(row["first_lock"]), entries._parse(row["last_lock"])
        on = lambda now: refresh_nba_dfs.games_on(self.c, now)
        self.assertEqual(on(first - timedelta(seconds=1)), [])
        self.assertEqual(on(first), ["2023-03-20"])
        self.assertEqual(on(last + refresh_nba_dfs.GAMES_ON_LIMIT), [], "a game that never ends does not hold it on")
        stats.store_summary(self.c, GAME_A, GAME_A, box("A"), observed_at=FINAL)
        self.assertEqual(on(FINAL), ["2023-03-20"], "one game is still not final")
        stats.store_summary(self.c, GAME_B, GAME_B, box("B"), observed_at=FINAL)
        self.assertEqual(on(FINAL), [])
        self.c.execute("UPDATE nba_weekly_game_observations SET state='postponed' WHERE game_id=?", (GAME_B,))
        self.assertEqual(on(FINAL), [], "a postponed game ends the night too")


if __name__ == "__main__":
    unittest.main()


class Api(Seeded):
    """The HTTP routes, on the seeded database, with the router's clock pinned."""

    def test_routes(self):
        from unittest import mock
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        from routers import nba_dfs as route

        import tempfile
        path = os.path.join(tempfile.mkdtemp(), "dfs.db")
        self.c.commit()
        disk = sqlite3.connect(path)
        self.c.backup(disk)
        disk.close()

        def Shared(_):
            con = sqlite3.connect(path, timeout=10)
            con.row_factory = sqlite3.Row
            return con

        app = FastAPI()
        app.include_router(route.router)
        client = TestClient(app)
        headers = {"X-Device-Id": DEV_A}
        with mock.patch.object(route, "_db", lambda: Shared(self.c)), \
                mock.patch.object(route, "_now", lambda: BEFORE):
            lobby = client.get("/api/nba/dfs/slates", headers=headers).json()
            self.assertEqual(lobby["slates"][0]["id"], "nba-dfs-2023-03-20")
            pool = client.get("/api/nba/dfs/slates/2023-03-20/pool").json()
            self.assertEqual(len(pool["players"]), 54)
            self.assertEqual([s["id"] for s in pool["slots"]], list(nba_dfs.SLOTS))
            saved = client.put("/api/nba/dfs/slates/2023-03-20/entry", headers=headers,
                               json={"picks": self.lineup()})
            self.assertEqual(saved.status_code, 200, saved.text)
            self.assertEqual(client.put("/api/nba/dfs/slates/2023-03-20/entry", json={"picks": {}}).status_code, 400)
            self.assertEqual(client.get("/api/nba/dfs/my-contests", headers=headers).json()["upcoming"][0]["day"],
                             "2023-03-20")
        with mock.patch.object(route, "_db", lambda: Shared(self.c)), \
                mock.patch.object(route, "_now", lambda: LIVE_A):
            late = client.put("/api/nba/dfs/slates/2023-03-20/entry", headers={"X-Device-Id": DEV_B},
                              json={"picks": self.lineup()})
            self.assertEqual((late.status_code, late.json()["detail"]["code"]), (423, "entries_closed"))
            live = client.get("/api/nba/dfs/slates/2023-03-20/live", headers=headers)
            self.assertEqual(live.status_code, 200, live.text)
            board = client.get("/api/nba/dfs/slates/2023-03-20/leaderboard", headers=headers).json()
            self.assertEqual(board["total"], 1)
