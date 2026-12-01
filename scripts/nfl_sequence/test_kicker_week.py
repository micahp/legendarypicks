"""Kicker rows for a game: depth chart first, one ACT kicker as fallback, refusals instead of guesses."""
import csv
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

import kicker_week as kw

KICKOFF = datetime(2026, 12, 4, 1, 15, tzinfo=timezone.utc)
LATEST = KICKOFF - timedelta(hours=8)


def depth(team, *ranked, when=LATEST):
    return [(when, team, rank, gsis) for rank, gsis in enumerate(ranked, start=1)]


class AssignTests(unittest.TestCase):
    def test_first_eligible_depth_kicker_is_chosen(self):
        rows = kw.assign({'LA': KICKOFF}, depth('LA', '29822', '39750'),
                         {'LA': {'29822': 'ACT', '39750': 'ACT'}}, set())
        self.assertEqual([('LA', '29822', 'depth_chart')], rows)

    def test_a_kicker_listed_out_is_skipped_for_the_next_on_depth(self):
        rows = kw.assign({'LA': KICKOFF}, depth('LA', '29822', '39750'),
                         {'LA': {'29822': 'ACT', '39750': 'ACT'}}, {'29822'})
        self.assertEqual([('LA', '39750', 'depth_chart')], rows)

    def test_practice_squad_kicker_ranked_first_loses_to_the_active_kicker(self):
        rows = kw.assign({'KC': KICKOFF}, depth('KC', '29597', '33303'),
                         {'KC': {'29597': 'DEV', '33303': 'ACT'}}, set())
        self.assertEqual([('KC', '33303', 'depth_chart')], rows)

    def test_no_active_kicker_takes_the_single_elevated_practice_squad_kicker(self):
        rows = kw.assign({'LA': KICKOFF}, depth('LA', '29822', '39750'),
                         {'LA': {'39750': 'DEV'}}, set())
        self.assertEqual([('LA', '39750', 'elevated_practice_squad_kicker')], rows)

    def test_two_practice_squad_kickers_and_no_active_refuses(self):
        with self.assertRaisesRegex(kw.KickerRowError, 'none resolvable'):
            kw.assign({'LA': KICKOFF}, depth('LA', '29822'),
                      {'LA': {'39750': 'DEV', '38905': 'DEV'}}, set())

    def test_reserve_kicker_is_not_eligible_on_depth(self):
        rows = kw.assign({'LA': KICKOFF}, depth('LA', '38905', '39750'),
                         {'LA': {'38905': 'RES', '39750': 'ACT'}}, set())
        self.assertEqual([('LA', '39750', 'depth_chart')], rows)

    def test_no_eligible_on_depth_uses_the_single_act_kicker(self):
        rows = kw.assign({'BAL': KICKOFF}, depth('BAL', '40074'),
                         {'BAL': {'38562': 'ACT', '40074': 'RES'}}, set())
        self.assertEqual([('BAL', '38562', 'single_act_kicker')], rows)

    def test_no_eligible_and_two_act_kickers_refuses(self):
        with self.assertRaisesRegex(kw.KickerRowError, 'KICKER_ROWS_REFUSED'):
            kw.assign({'BAL': KICKOFF}, depth('BAL', '40074'),
                      {'BAL': {'38562': 'ACT', '36816': 'ACT'}}, set())

    def test_stale_depth_chart_refuses(self):
        with self.assertRaisesRegex(kw.KickerRowError, '7 days'):
            kw.assign({'LA': KICKOFF}, depth('LA', '29822', when=KICKOFF - timedelta(days=9)),
                      {'LA': {'29822': 'ACT'}}, set())

    def test_no_depth_chart_before_kickoff_refuses(self):
        with self.assertRaisesRegex(kw.KickerRowError, 'no place-kicker depth chart'):
            kw.assign({'LA': KICKOFF}, depth('LA', '29822', when=KICKOFF + timedelta(hours=1)),
                      {'LA': {'29822': 'ACT'}}, set())


class ExtendTests(unittest.TestCase):
    BASE = {'schema': 'kicker-fg-v1', 'kickers': {'29822': {'offset': 0.1}, '39750': {'offset': 0.0}},
            'assignments': [[2026, 10, 'LA', '29822']], 'assigned_without_history': []}

    def test_rows_are_added_and_base_is_kept(self):
        table, new = kw.extend_table(self.BASE, 2026, 12, [('LA', '29822', 'depth_chart')])
        self.assertEqual([[2026, 10, 'LA', '29822'], [2026, 12, 'LA', '29822']], table['assignments'])
        self.assertEqual([[2026, 12, 'LA', '29822']], new)
        self.assertEqual([[2026, 10, 'LA', '29822']], self.BASE['assignments'])

    def test_a_row_already_pinned_refuses(self):
        with self.assertRaisesRegex(kw.KickerRowError, 'ALREADY_PINNED'):
            kw.extend_table(self.BASE, 2026, 10, [('LA', '29822', 'depth_chart')])

    def test_a_kicker_without_a_fit_is_recorded(self):
        table, _ = kw.extend_table(self.BASE, 2026, 12, [('KC', '99999', 'depth_chart')])
        self.assertEqual(['99999'], table['assigned_without_history'])


class GamesTests(unittest.TestCase):
    def test_a_named_game_missing_from_the_schedule_refuses(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'games.csv'
            with path.open('w', newline='') as handle:
                writer = csv.writer(handle)
                writer.writerow(['season', 'week', 'gameday', 'gametime', 'home_team', 'away_team'])
                writer.writerow(['2026', '12', '2026-11-25', '20:00', 'LA', 'GB'])
            with self.assertRaisesRegex(kw.KickerRowError, 'NOT_IN_SCHEDULE'):
                kw.load_games(path, 2026, ['2026_13_KC_LA'])

    def test_kickoffs_are_converted_from_eastern_time(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'games.csv'
            with path.open('w', newline='') as handle:
                writer = csv.writer(handle)
                writer.writerow(['season', 'week', 'gameday', 'gametime', 'home_team', 'away_team'])
                writer.writerow(['2026', '13', '2026-12-03', '19:15', 'LA', 'KC'])
            kickoffs = kw.load_games(path, 2026, ['2026_13_KC_LA'])
            self.assertEqual(datetime(2026, 12, 4, 0, 15, tzinfo=timezone.utc), kickoffs['LA'])


if __name__ == '__main__':
    unittest.main()
