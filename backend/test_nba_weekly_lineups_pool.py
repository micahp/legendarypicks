import os
import sqlite3
import sys
import unittest
from datetime import date, datetime, timezone

sys.path.insert(0, os.path.dirname(__file__))

from fastapi import HTTPException

import ingest_nba_schedule
from roster_membership import create_roster_schema
from routers.nba_weekly_lineups import build_pool, pick_week


def _db():
    c = sqlite3.connect(":memory:")
    c.row_factory = sqlite3.Row
    c.executescript(ingest_nba_schedule.SCHEMA)
    c.execute("CREATE TABLE players (id INTEGER PRIMARY KEY, name TEXT)")
    create_roster_schema(c)
    return c


def _game(c, gid, start, away, home, status=1, text="7:30 pm ET"):
    c.execute(
        """INSERT INTO nba_schedule (game_id, season, season_type, game_code, game_date, start_utc,
               away_team, home_team, status, status_text, source, ingested_at)
           VALUES (?, 2027, 'REG', ?, ?, ?, ?, ?, ?, ?, 'nba.com', '2026-12-22T00:00:00Z')""",
        (gid, gid, start[:10], start, away, home, status, text))


def _roster(c, rows, status="published", captured="2026-12-22T21:22:17.120270+00:00"):
    cur = c.execute(
        """INSERT INTO roster_snapshots (league, season, source, captured_at, published_at,
               source_checksum, source_payload, team_count, player_count, status)
           VALUES ('nba', 2027, 'nba.com:team-roster', ?, ?, 'x', '[]', 3, ?, ?)""",
        (captured, captured, len(rows), status))
    for pid, name, team, pos in rows:
        if pid is not None:
            c.execute("INSERT OR IGNORE INTO players (id, name) VALUES (?, ?)", (pid, name))
        c.execute(
            """INSERT INTO roster_memberships (snapshot_id, player_id, source_player_key, team,
                   position, jersey, roster_status, display_name)
               VALUES (?, ?, ?, ?, ?, '0', 'active', ?)""",
            (cur.lastrowid, pid, f"k{pid}{name}", team, pos, name))


WEEK = (datetime(2026, 12, 28, 5, tzinfo=timezone.utc), datetime(2027, 1, 4, 5, tzinfo=timezone.utc))
NOW = datetime(2026, 12, 22, 22, tzinfo=timezone.utc)


class PoolTest(unittest.TestCase):
    def setUp(self):
        self.c = _db()
        _game(self.c, "g1", "2026-12-29T00:30:00Z", "NO", "TOR")
        _game(self.c, "g2", "2026-12-30T00:30:00Z", "BKN", "NO")
        _game(self.c, "g3", "2026-12-31T00:30:00Z", "BKN", "TOR", text="PPD")
        _game(self.c, "out", "2027-01-04T05:00:00Z", "NO", "TOR")  # next Monday 00:00 ET: outside
        _roster(self.c, [
            (1, "Guard", "NO", "G"), (2, "Wing", "BKN", "GF"), (3, "Big", "TOR", "FC"),
            (4, "Center", "TOR", "C"), (5, "Idle", "LAL", "F"), (6, "Odd", "NO", "XX"),
        ])

    def test_pool_uses_published_positions_and_this_weeks_games(self):
        pool = build_pool(self.c, *WEEK, NOW)
        self.assertEqual([g["id"] for g in pool["games"]], ["g1", "g2", "g3"])
        self.assertEqual(pool["games"][2]["state"], "postponed")
        self.assertEqual(pool["games"][0]["day"], "Mon")
        players = {p["id"]: p for p in pool["players"]}
        self.assertEqual(sorted(players), [1, 2, 3, 4])
        self.assertEqual(players[2]["eligible_positions"], ["G", "F"])
        self.assertEqual(players[3]["eligible_positions"], ["F", "C"])
        self.assertEqual(players[1]["game_ids"], ["g1", "g2"])
        self.assertEqual(players[2]["game_ids"], ["g2"], "a postponed game does not count")
        self.assertEqual(pool["roster"]["excluded"], {
            "no_player_id": 0, "unsupported_position": 1, "not_active": 0, "no_game_this_week": 1})
        self.assertEqual(pool["roster"]["members"], 6)
        self.assertEqual(pool["week"]["locks_at"], "2026-12-29T00:30:00Z")
        self.assertFalse(pool["week"]["locked"])
        self.assertEqual(pool["week"]["label"], "Dec 28-Jan 3")
        self.assertEqual([s["id"] for s in pool["slots"]], ["G1", "G2", "F1", "F2", "C"])
        self.assertEqual(pool["scoring"]["weights"]["AST"], 1.5)

    def test_only_the_published_snapshot_is_read(self):
        _roster(self.c, [(9, "Old", "NO", "G")], status="superseded",
                captured="2026-11-12T00:00:00+00:00")
        pool = build_pool(self.c, *WEEK, NOW)
        self.assertNotIn(9, {p["id"] for p in pool["players"]})
        self.assertEqual(pool["roster"]["age_days"], 0.0)

    def test_no_published_roster_is_an_error_not_an_empty_pool(self):
        self.c.execute("UPDATE roster_snapshots SET status='superseded'")
        with self.assertRaises(HTTPException) as caught:
            build_pool(self.c, *WEEK, NOW)
        self.assertEqual(caught.exception.status_code, 503)

    def test_injury_status_from_each_teams_newest_submitted_report_and_out_last(self):
        import ingest_nba_injury_report as inj
        self.c.executescript(inj.SCHEMA)
        def report(url, at, teams, entries):
            self.c.execute("INSERT INTO nba_injury_reports VALUES (?,?,?,?,?,?)", (url, at, at, "x", len(entries), len(teams)))
            for team, day, submitted in teams:
                self.c.execute("INSERT INTO nba_injury_report_teams VALUES (?,?,?,?,?)", (url, day, "A@B", team, submitted))
            for team, day, name, pid, status in entries:
                self.c.execute("INSERT INTO nba_injury_report_entries VALUES (?,?,?,?,?,?,?,?)",
                               (url, day, "A@B", team, name, pid, status, "Injury/Illness - Knee"))
        # Older report: Guard (NO) out, Big (TOR) out.
        report("r1", "2026-12-21T23:45:00+00:00", [("NO", "2026-12-21", 1), ("TOR", "2026-12-21", 1)],
               [("NO", "2026-12-21", "Guard", 1, "Out"), ("TOR", "2026-12-21", "Big", 3, "Out")])
        # Newer report: NO submitted without Guard (no designation now); TOR not yet submitted.
        report("r2", "2026-12-22T22:45:00+00:00", [("NO", "2026-12-22", 1), ("TOR", "2026-12-22", 0)],
               [("NO", "2026-12-22", "Wing", 2, "Questionable")])
        pool = build_pool(self.c, *WEEK, NOW)
        players = {p["id"]: p for p in pool["players"]}
        self.assertIsNone(players[1]["injury"], "left off a newer submitted report: no designation")
        self.assertEqual(players[3]["injury"]["status"], "Out", "TOR keeps its last submitted report")
        self.assertEqual(players[3]["injury"]["game_date"], "2026-12-21")
        self.assertIsNone(players[2]["injury"], "Wing is BKN, not NO: the row is keyed on team and id")
        self.assertEqual(pool["players"][-1]["id"], 3, "Out players go last")
        self.assertEqual(pool["injury_report"]["teams_covered"], 2)

    def test_no_injury_tables_means_no_injury_data_said_so(self):
        pool = build_pool(self.c, *WEEK, NOW)
        self.assertIsNone(pool["injury_report"])
        self.assertTrue(all(p["injury"] is None for p in pool["players"]))

    def test_default_week_moves_on_once_the_week_locks(self):
        _game(self.c, "this", "2026-12-22T00:00:00Z", "NO", "TOR", status=3, text="Final")
        self.assertEqual(pick_week(self.c, None, NOW), WEEK)
        early = datetime(2026, 12, 21, 20, tzinfo=timezone.utc)
        self.assertEqual(pick_week(self.c, None, early)[0], datetime(2026, 12, 21, 5, tzinfo=timezone.utc))
        self.assertEqual(pick_week(self.c, date(2026, 12, 23), NOW)[0],
                         datetime(2026, 12, 21, 5, tzinfo=timezone.utc))
        locked = build_pool(self.c, *pick_week(self.c, date(2026, 12, 23), NOW), NOW)
        self.assertTrue(locked["week"]["locked"])


if __name__ == "__main__":
    unittest.main()
