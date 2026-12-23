"""NBA weekly lineup entries, stats persistence, scoring, leaderboard and finalization.

The box score is a real ESPN NBA summary (MIN at NY, 2023-03-20, Julius Randle's 57), trimmed, from
`fixtures/espn_nba_summary_401469228.json`. Roster, players and ids are seeded from it.
"""
import copy
import json
import os
import sqlite3
import sys
import unittest
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(__file__))

import ingest_nba_schedule
import nba_weekly_entries as entries
import nba_weekly_stats as stats
import refresh_nba_weekly_stats
from nba_weekly_lineups import fantasy_tenths
from roster_membership import create_roster_schema
from routers.nba_weekly_lineups import build_pool

FIXTURE = os.path.join(os.path.dirname(__file__), "fixtures", "espn_nba_summary_401469228.json")
GAME = "401469228"
WEEK = (datetime(2023, 3, 20, 4, tzinfo=timezone.utc), datetime(2023, 3, 27, 4, tzinfo=timezone.utc))
OPEN = datetime(2023, 3, 20, 15, tzinfo=timezone.utc)
TIP = datetime(2023, 3, 20, 23, 30, tzinfo=timezone.utc)
LIVE = TIP + timedelta(hours=1)
FINAL = TIP + timedelta(hours=3)
DEVICE_A, DEVICE_B, DEVICE_C = "device-aaaa-1111", "device-bbbb-2222", "device-cccc-3333"


def summary(state="final"):
    payload = json.load(open(FIXTURE))
    if state == "live":
        payload["header"]["competitions"][0]["status"]["type"] = {
            "id": "2", "name": "STATUS_IN_PROGRESS", "state": "in", "completed": False,
            "detail": "3rd Quarter", "shortDetail": "Q3 4:11"}
    return payload


class Seeded(unittest.TestCase):
    """One real game in the week, both rosters published, players keyed by ESPN id."""

    def setUp(self):
        c = self.c = sqlite3.connect(":memory:")
        c.row_factory = sqlite3.Row
        c.executescript(ingest_nba_schedule.SCHEMA)
        c.execute("CREATE TABLE players (id INTEGER PRIMARY KEY, name TEXT, league TEXT, espn_id TEXT)")
        create_roster_schema(c)
        c.execute("""INSERT INTO nba_schedule (game_id, season, season_type, game_code, game_date, start_utc,
                     away_team, home_team, status, status_text, espn, source, ingested_at)
                     VALUES (?, 2023, 'REG', ?, '2023-03-20', '2023-03-20T23:30:00Z', 'MIN', 'NY', 1,
                             '7:30 pm ET', ?, 'test', '2023-03-20T00:00:00Z')""", (GAME, GAME, GAME))
        snap = c.execute("""INSERT INTO roster_snapshots (league, season, source, captured_at, published_at,
                     source_checksum, source_payload, team_count, player_count, status)
                     VALUES ('nba', 2023, 'test', '2023-03-20T00:00:00Z', '2023-03-20T00:00:00Z', 'x', '[]',
                     2, 0, 'published')""").lastrowid
        self.ids = {}
        pid = 100
        for block in summary()["boxscore"]["players"]:
            team = block["team"]["abbreviation"]
            for row in block["statistics"][0]["athletes"]:
                a = row["athlete"]
                if a["displayName"] == "Nathan Knight":
                    continue  # not in our players or roster: must be counted unresolved
                pid += 1
                espn_id = None if a["displayName"] == "Jalen Brunson" else a["id"]  # binds by name+team
                self._member(snap, pid, a["displayName"], team, a["position"]["abbreviation"], espn_id)
        pid += 1
        self._member(snap, pid, "Karl-Anthony Towns", "MIN", "C", "3136195")  # inactive: not in the box
        c.commit()
        self.pool = build_pool(c, *WEEK, OPEN)

    def _member(self, snap, pid, name, team, position, espn_id):
        self.ids[name] = pid
        self.c.execute("INSERT INTO players VALUES (?,?,'nba',?)", (pid, name, espn_id))
        self.c.execute("""INSERT INTO roster_memberships (snapshot_id, player_id, source_player_key, team,
                          position, jersey, roster_status, display_name) VALUES (?,?,?,?,?,'0','active',?)""",
                       (snap, pid, f"k{pid}", team, position, name))

    def lineup(self, g1, g2, f1, f2, c):
        return {"G1": self.ids[g1], "G2": self.ids[g2], "F1": self.ids[f1], "F2": self.ids[f2], "C": self.ids[c]}


class SummaryParsing(Seeded):
    def test_real_box_score_reads_exactly(self):
        parsed = stats.parse_summary(summary())
        self.assertEqual((parsed["state"], parsed["away_team"], parsed["home_team"]), ("final", "MIN", "NY"))
        self.assertEqual((parsed["away_score"], parsed["home_score"]), (140, 134))
        self.assertTrue(parsed["box_complete"], "listed player points add up to both final scores")
        randle = next(l for l in parsed["lines"] if l["name"] == "Julius Randle")
        self.assertEqual(randle["stats"], {"PTS": 57, "REB": 4, "AST": 1, "STL": 0, "BLK": 0, "TO": 4})
        self.assertEqual(fantasy_tenths(randle["stats"]), 570 + 48 + 15 - 40)
        rose = next(l for l in parsed["lines"] if l["name"] == "Derrick Rose")
        self.assertTrue(rose["did_not_play"])
        self.assertIsNone(rose["stats"])

    def test_malformed_rows_refuse_instead_of_defaulting(self):
        bad = summary()
        bad["boxscore"]["players"][0]["statistics"][0]["athletes"][0]["stats"][13] = "--"
        with self.assertRaises(stats.SummaryError):
            stats.parse_summary(bad)
        short = summary()
        short["boxscore"]["players"][0]["statistics"][0]["athletes"][0]["stats"].pop()
        with self.assertRaises(stats.SummaryError):
            stats.parse_summary(short)
        unlabeled = summary()
        unlabeled["boxscore"]["players"][0]["statistics"][0]["labels"][13] = "POINTS"
        unlabeled["boxscore"]["players"][0]["statistics"][0].pop("names")
        with self.assertRaises(stats.SummaryError):
            stats.parse_summary(unlabeled)

    def test_status_mapping_never_infers_final(self):
        self.assertEqual(stats.game_state({"name": "STATUS_FINAL", "state": "post", "completed": True}), "final")
        self.assertEqual(stats.game_state({"name": "STATUS_FINAL", "state": "post", "completed": False}), "unknown")
        self.assertEqual(stats.game_state({"name": "STATUS_POSTPONED", "state": "post"}), "postponed")
        self.assertEqual(stats.game_state({"name": "STATUS_IN_PROGRESS", "state": "in"}), "live")
        self.assertEqual(stats.game_state({"name": "STATUS_SCHEDULED", "state": "pre"}), "scheduled")


class StatsPersistence(Seeded):
    def test_final_store_resolves_binds_and_records_inactive(self):
        result = stats.store_summary(self.c, GAME, GAME, summary(), observed_at=FINAL)
        self.assertEqual(result["unresolved"], 1, "Nathan Knight has no canonical player")
        self.assertEqual(result["inactive"], 1, "Towns is on the MIN roster and not in the complete box")
        row = self.c.execute("SELECT * FROM nba_weekly_player_game_stats WHERE player_id=?",
                             (self.ids["Jalen Brunson"],)).fetchone()
        self.assertEqual((row["pts"], row["ast"], row["espn_athlete_id"]), (23, 10, "3934672"))
        bound = self.c.execute("SELECT player_id FROM player_source_ids WHERE source='espn' AND source_player_key='3934672'")
        self.assertEqual(bound.fetchone()[0], self.ids["Jalen Brunson"])
        towns = self.c.execute("SELECT did_not_play, dnp_reason, pts FROM nba_weekly_player_game_stats "
                               "WHERE player_id=?", (self.ids["Karl-Anthony Towns"],)).fetchone()
        self.assertEqual(tuple(towns), (1, "inactive_not_listed", None))
        rose = self.c.execute("SELECT did_not_play, dnp_reason FROM nba_weekly_player_game_stats WHERE player_id=?",
                              (self.ids["Derrick Rose"],)).fetchone()
        self.assertEqual(tuple(rose), (1, "COACH'S DECISION"))

    def test_incomplete_final_box_records_no_inactive_dnp(self):
        payload = summary()
        payload["header"]["competitions"][0]["competitors"][0]["score"] = "135"  # NY total no longer matches
        result = stats.store_summary(self.c, GAME, GAME, payload, observed_at=FINAL)
        self.assertFalse(result["box_complete"])
        self.assertEqual(result["inactive"], 0)
        obs = {o.game_id: o for o in stats.observations(self.c, [GAME], FINAL)}[GAME]
        self.assertNotIn(self.ids["Karl-Anthony Towns"], {p.player_id for p in obs.players})

    def test_live_rows_are_zero_so_far_never_dnp(self):
        stats.store_summary(self.c, GAME, GAME, summary("live"), observed_at=LIVE)
        obs = stats.observations(self.c, [GAME], LIVE)[0]
        self.assertEqual(obs.state, "live")
        lines = {p.player_id: p for p in obs.players}
        self.assertFalse(lines[self.ids["Derrick Rose"]].did_not_play)
        self.assertEqual(lines[self.ids["Derrick Rose"]].stats, dict.fromkeys(stats.STAT_COLUMNS, 0))
        self.assertEqual(lines[self.ids["Karl-Anthony Towns"]].stats, dict.fromkeys(stats.STAT_COLUMNS, 0))
        self.assertEqual(lines[self.ids["Julius Randle"]].stats["PTS"], 57)

    def test_correction_to_a_final_line_is_receipted(self):
        stats.store_summary(self.c, GAME, GAME, summary(), observed_at=FINAL)
        corrected = summary()
        for block in corrected["boxscore"]["players"]:
            for row in block["statistics"][0]["athletes"]:
                if row["athlete"]["displayName"] == "Julius Randle":
                    row["stats"][10] = "3"  # turnovers 4 -> 3
        result = stats.store_summary(self.c, GAME, GAME, corrected, observed_at=FINAL + timedelta(hours=1))
        self.assertEqual(result["corrections"], 1)
        receipt = self.c.execute("SELECT previous, current FROM nba_weekly_stat_corrections").fetchone()
        self.assertEqual((json.loads(receipt[0])["tov"], json.loads(receipt[1])["tov"]), (4, 3))


class RefreshRequests(Seeded):
    def test_one_fetch_per_game_regardless_of_entries_and_none_when_settled(self):
        for device, lineup in ((DEVICE_A, ("Jalen Brunson", "Mike Conley", "Julius Randle", "Taurean Prince", "Rudy Gobert")),
                               (DEVICE_B, ("Jalen Brunson", "Mike Conley", "Julius Randle", "Taurean Prince", "Rudy Gobert")),
                               (DEVICE_C, ("RJ Barrett", "Josh Hart", "Kyle Anderson", "Obi Toppin", "Naz Reid"))):
            entries.save_entry(self.c, self.pool, entries.owner_key(device), self.lineup(*lineup), now=OPEN)
        calls = []

        def fetch(league, event):
            calls.append((league, event))
            return summary("live") if len(calls) == 1 else summary()

        self.assertEqual(stats.refresh_games(self.c, *WEEK, now=TIP - timedelta(minutes=1), fetch_summary=fetch)["games"], 0)
        stats.refresh_games(self.c, *WEEK, now=LIVE, fetch_summary=fetch)
        stats.refresh_games(self.c, *WEEK, now=FINAL, fetch_summary=fetch)
        self.assertEqual(calls, [("nba", GAME), ("nba", GAME)], "one read per run for the game, not per entry")
        later = FINAL + stats.CORRECTION_WINDOW + timedelta(minutes=1)
        self.assertEqual(stats.refresh_games(self.c, *WEEK, now=later, fetch_summary=fetch)["games"], 0)
        self.assertEqual(len(calls), 2)

    def test_stored_completed_summary_is_reused_without_a_request(self):
        self.c.execute("""CREATE TABLE game_summaries(league TEXT, espn_event_id TEXT, payload TEXT, state TEXT,
                          completed INTEGER, fetched_at TEXT, source TEXT, PRIMARY KEY(league, espn_event_id))""")
        self.c.execute("INSERT INTO game_summaries VALUES ('nba', ?, ?, 'post', 1, ?, 'espn_summary')",
                       (GAME, json.dumps(summary()), FINAL.isoformat()))

        def fetch(*_):
            raise AssertionError("no request when the completed summary is stored")

        counts = stats.refresh_games(self.c, *WEEK, now=FINAL, fetch_summary=fetch)
        self.assertEqual((counts["reused_stored"], counts["fetched"], counts["failed"]), (1, 0, 0))

    def test_scoreboard_pre_holds_the_read(self):
        self.c.execute("""CREATE TABLE scoreboard_snapshots(league TEXT, game_date TEXT, game_id TEXT, payload TEXT,
                          state TEXT, start_time TEXT, fetched_at TEXT, source TEXT)""")
        self.c.execute("INSERT INTO scoreboard_snapshots VALUES ('nba','2023-03-20',?,'{}','pre',NULL,?,NULL)",
                       (GAME, LIVE.isoformat()))
        self.assertEqual(stats.games_to_read(self.c, *WEEK, LIVE), [])


class Entries(Seeded):
    def test_save_edit_fetch_and_lock(self):
        owner = entries.owner_key(DEVICE_A)
        first = entries.save_entry(self.c, self.pool, owner, self.lineup(
            "Jalen Brunson", "Mike Conley", "Julius Randle", "Taurean Prince", "Rudy Gobert"), now=OPEN)
        self.assertEqual((first["revision"], first["locked"]), (1, False))
        self.assertTrue(first["display_name"].startswith("Guest "))
        second = entries.save_entry(self.c, self.pool, owner, self.lineup(
            "Jalen Brunson", "Mike Conley", "Julius Randle", "Taurean Prince", "Mitchell Robinson"),
            now=OPEN + timedelta(hours=1), display_name="Micah's five")
        self.assertEqual((second["id"], second["revision"], second["display_name"]), (first["id"], 2, "Micah's five"))
        fetched = entries.get_entry(self.c, second["contest_id"], owner, OPEN + timedelta(hours=2))
        self.assertEqual(fetched["picks"]["C"], self.ids["Mitchell Robinson"])
        with self.assertRaises(entries.EntryError) as locked:
            entries.save_entry(self.c, self.pool, owner, self.lineup(
                "Jalen Brunson", "Mike Conley", "Julius Randle", "Taurean Prince", "Rudy Gobert"), now=TIP)
        self.assertEqual(locked.exception.status, 423)
        self.assertTrue(entries.get_entry(self.c, second["contest_id"], owner, TIP)["locked"])
        history = self.c.execute("SELECT COUNT(*) FROM nba_weekly_entry_history").fetchone()[0]
        self.assertEqual(history, 2)

    def test_rules_refuse_bad_lineups(self):
        owner = entries.owner_key(DEVICE_A)
        for picks in (self.lineup("Rudy Gobert", "Mike Conley", "Julius Randle", "Taurean Prince", "Naz Reid"),
                      self.lineup("Mike Conley", "Mike Conley", "Julius Randle", "Taurean Prince", "Naz Reid"),
                      {"G1": self.ids["Mike Conley"]},
                      {**self.lineup("Jalen Brunson", "Mike Conley", "Julius Randle", "Taurean Prince", "Naz Reid"),
                       "C": 999999}):
            with self.assertRaises(entries.EntryError):
                entries.save_entry(self.c, self.pool, owner, picks, now=OPEN)
        self.assertEqual(self.c.execute("SELECT COUNT(*) FROM nba_weekly_entries").fetchone()[0], 0)

    def test_owner_key_and_account_attach(self):
        for bad in (None, "", "short", "has space in it", "x" * 80):
            with self.assertRaises(entries.EntryError):
                entries.owner_key(bad)
        owner = entries.owner_key(DEVICE_A)
        entries.save_entry(self.c, self.pool, owner, self.lineup(
            "Jalen Brunson", "Mike Conley", "Julius Randle", "Taurean Prince", "Rudy Gobert"), now=OPEN)
        self.assertEqual(entries.attach_account(self.c, owner, "user_123"), 1)
        row = self.c.execute("SELECT owner_key, account_id FROM nba_weekly_entries").fetchone()
        self.assertEqual(tuple(row), (owner, "user_123"))


class ScoringAndLeaderboard(Seeded):
    def setUp(self):
        super().setUp()
        self.a, self.b, self.c3 = (entries.owner_key(d) for d in (DEVICE_A, DEVICE_B, DEVICE_C))
        lineup = ("Jalen Brunson", "Mike Conley", "Julius Randle", "Taurean Prince", "Rudy Gobert")
        entries.save_entry(self.c, self.pool, self.a, self.lineup(*lineup), now=OPEN, display_name="A")
        entries.save_entry(self.c, self.pool, self.b, self.lineup(*lineup), now=OPEN, display_name="B")
        entries.save_entry(self.c, self.pool, self.c3, self.lineup(
            "RJ Barrett", "Josh Hart", "Kyle Anderson", "Obi Toppin", "Karl-Anthony Towns"), now=OPEN,
            display_name="C")
        self.cid = entries.contest_id_for(WEEK[0])

    def expected(self, names):
        parsed = {l["name"]: l for l in stats.parse_summary(summary())["lines"]}
        return sum(fantasy_tenths(parsed[n]["stats"]) for n in names if parsed.get(n, {}).get("stats"))

    def test_before_lock_no_ranks(self):
        board = entries.leaderboard_view(self.c, self.cid, OPEN, owner=self.a)
        self.assertEqual(board["contest"]["state"], "open")
        self.assertEqual(board["ranks_withheld"], "Ranks start at lock")
        self.assertTrue(all(r["rank"] is None for r in board["rows"]))

    def test_final_scores_ties_and_finalization(self):
        stats.store_summary(self.c, GAME, GAME, summary(), observed_at=FINAL)
        now = FINAL + timedelta(minutes=5)
        mine = entries.live_entry(self.c, self.cid, self.a, now)
        names = ("Jalen Brunson", "Mike Conley", "Julius Randle", "Taurean Prince", "Rudy Gobert")
        self.assertEqual(round(mine["points"] * 10), self.expected(names))
        self.assertTrue(mine["final"])
        towns = entries.live_entry(self.c, self.cid, self.c3, now)
        towns_slot = next(s for s in towns["slots"] if s["slot"] == "C")
        self.assertEqual((towns_slot["games"][0]["scoring_state"], towns_slot["games"][0]["reason"],
                          towns_slot["points"]), ("dnp", "inactive_not_listed", 0.0))
        board = entries.leaderboard_view(self.c, self.cid, now, owner=self.a)
        ranks = {r["name"]: r["rank"] for r in board["rows"]}
        self.assertEqual(ranks, {"A": 1, "B": 1, "C": 3})
        self.assertEqual(board["you"]["name"], "A")
        self.assertNotIn("picks", board["rows"][0])
        self.assertEqual(entries.finalize(self.c, self.cid, now)["status"], "finalized")
        self.assertEqual(entries.finalize(self.c, self.cid, now)["status"], "unchanged")
        corrected = summary()
        for block in corrected["boxscore"]["players"]:
            for row in block["statistics"][0]["athletes"]:
                if row["athlete"]["displayName"] == "Josh Hart":
                    row["stats"][7] = "110"  # assists 4 -> 110: C now leads
        stats.store_summary(self.c, GAME, GAME, corrected, observed_at=now + timedelta(hours=1))
        result = entries.finalize(self.c, self.cid, now + timedelta(hours=1))
        self.assertEqual((result["status"], result["revision"], result["reason"]), ("finalized", 2, "stat_correction"))
        top = self.c.execute("SELECT e.display_name FROM nba_weekly_results r JOIN nba_weekly_entries e "
                             "ON e.id=r.entry_id WHERE r.rank=1").fetchall()
        self.assertEqual([r[0] for r in top], ["C"])

    def test_missing_evidence_withholds_ranks_and_blocks_finalization(self):
        payload = summary()
        payload["header"]["competitions"][0]["competitors"][1]["score"] = "141"  # box no longer complete
        stats.store_summary(self.c, GAME, GAME, payload, observed_at=FINAL)
        now = FINAL + timedelta(minutes=5)
        board = entries.leaderboard_view(self.c, self.cid, now)
        self.assertIsNotNone(board["ranks_withheld"])
        towns = entries.live_entry(self.c, self.cid, self.c3, now)
        self.assertIsNone(towns["rank"])
        self.assertEqual(next(s for s in towns["slots"] if s["slot"] == "C")["games"][0]["scoring_state"],
                         "missing_stats")
        self.assertEqual(entries.finalize(self.c, self.cid, now)["status"], "incomplete")

    def test_live_then_stale(self):
        stats.store_summary(self.c, GAME, GAME, summary("live"), observed_at=LIVE)
        live = entries.live_entry(self.c, self.cid, self.a, LIVE + timedelta(minutes=2))
        self.assertEqual(live["contest"]["state"], "live")
        self.assertEqual(live["counts"]["live"], 5)
        self.assertIsNotNone(live["rank"])
        stale = entries.live_entry(self.c, self.cid, self.a, LIVE + entries.MAX_LIVE_AGE + timedelta(minutes=1))
        self.assertIsNone(stale["rank"])
        self.assertEqual(stale["counts"]["unavailable"], 5)

    def test_unstarted_games_are_upcoming_and_do_not_withhold_ranks(self):
        self.c.execute("""INSERT INTO nba_schedule (game_id, season, season_type, game_code, game_date, start_utc,
                          away_team, home_team, status, status_text, espn, source, ingested_at)
                          VALUES ('later', 2023, 'REG', 'later', '2023-03-22', '2023-03-22T23:30:00Z', 'NY', 'MIN',
                          1, '7:30 pm ET', 'later-espn', 'test', '2023-03-20T00:00:00Z')""")
        pool = build_pool(self.c, *WEEK, OPEN)
        entries.save_entry(self.c, pool, self.a, self.lineup(
            "Jalen Brunson", "Mike Conley", "Julius Randle", "Taurean Prince", "Rudy Gobert"), now=OPEN)
        stats.store_summary(self.c, GAME, GAME, summary(), observed_at=FINAL)
        now = FINAL + timedelta(hours=1)
        mine = entries.live_entry(self.c, self.cid, self.a, now)
        self.assertEqual((mine["counts"]["final"], mine["counts"]["upcoming"], mine["counts"]["unavailable"]), (5, 5, 0))
        self.assertIsNotNone(mine["rank"])
        self.assertFalse(mine["final"])
        self.assertEqual(entries.finalize(self.c, self.cid, now)["status"], "not_final")
        after_tip = datetime(2023, 3, 22, 23, 45, tzinfo=timezone.utc)
        self.assertIsNone(entries.live_entry(self.c, self.cid, self.a, after_tip)["rank"],
                          "a started game with no read is unknown, not zero")

    def test_player_breakdown_and_refresh_job_settle(self):
        report = refresh_nba_weekly_stats.run(self.c, FINAL, apply=True, fetch_summary=lambda *_: summary())
        this_week = report["weeks"][1]
        self.assertEqual(this_week["reads"]["fetched"], 1)
        self.assertEqual(this_week["finalize"]["status"], "finalized")
        detail = entries.player_breakdown(self.c, self.cid, self.ids["Julius Randle"], FINAL)
        self.assertEqual(detail["games"][0]["stats"]["PTS"], 57)
        self.assertEqual(detail["points"], 59.3)
        self.assertEqual((detail["games"][0]["opponent"], detail["games"][0]["away"]), ("MIN", False))


if __name__ == "__main__":
    unittest.main()
