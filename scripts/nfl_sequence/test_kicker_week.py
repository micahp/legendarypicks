"""Kicker rows for a game, as of the snapshot cutoff: depth chart first, then active, then a projected elevation."""
import csv
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

import kicker_week as kw

KICKOFF = datetime(2026, 12, 4, 1, 15, tzinfo=timezone.utc)
CUTOFF = KICKOFF - timedelta(hours=30)
LATEST = CUTOFF - timedelta(hours=8)


def depth(team, *ranked, when=LATEST):
    return [(when, team, rank, gsis) for rank, gsis in enumerate(ranked, start=1)]


def picks(rows):
    return [(r['team'], r['gsis_id'], r['basis']) for r in rows]


class AssignTests(unittest.TestCase):
    def test_first_active_depth_kicker_is_chosen(self):
        rows = kw.assign(CUTOFF, {'LA': KICKOFF}, depth('LA', '29822', '39750'),
                         {'LA': {'29822': 'ACT', '39750': 'ACT'}}, set())
        self.assertEqual([('LA', '29822', kw.BASIS_DEPTH)], picks(rows))

    def test_a_kicker_listed_out_is_skipped_for_the_next_active_on_depth(self):
        rows = kw.assign(CUTOFF, {'LA': KICKOFF}, depth('LA', '29822', '39750'),
                         {'LA': {'29822': 'ACT', '39750': 'ACT'}}, {'29822'})
        self.assertEqual([('LA', '39750', kw.BASIS_DEPTH)], picks(rows))

    def test_active_kicker_comes_before_a_practice_squad_kicker_ranked_first(self):
        rows = kw.assign(CUTOFF, {'KC': KICKOFF}, depth('KC', '29597', '33303'),
                         {'KC': {'29597': 'DEV', '33303': 'ACT'}}, set())
        self.assertEqual([('KC', '33303', kw.BASIS_DEPTH)], picks(rows))

    def test_injured_practice_squad_kicker_is_never_a_candidate(self):
        with self.assertRaisesRegex(kw.KickerRowError, 'none resolvable'):
            kw.assign(CUTOFF, {'LA': KICKOFF}, depth('LA', '29822'),
                      {'LA': {'29822': 'DEV_INJ'}}, set())

    def test_reserve_kicker_is_not_eligible_on_depth(self):
        rows = kw.assign(CUTOFF, {'LA': KICKOFF}, depth('LA', '38905', '39750'),
                         {'LA': {'38905': 'RES', '39750': 'ACT'}}, set())
        self.assertEqual([('LA', '39750', kw.BASIS_DEPTH)], picks(rows))

    def test_no_active_kicker_uses_the_single_act_kicker_on_the_roster(self):
        rows = kw.assign(CUTOFF, {'BAL': KICKOFF}, depth('BAL', '40074'),
                         {'BAL': {'38562': 'ACT', '40074': 'RES'}}, set())
        self.assertEqual([('BAL', '38562', kw.BASIS_SINGLE_ACT)], picks(rows))

    def test_no_active_kicker_takes_a_single_practice_squad_kicker_as_projected_only(self):
        rows = kw.assign(CUTOFF, {'LA': KICKOFF}, depth('LA', '29822', '39750'),
                         {'LA': {'39750': 'DEV'}}, set())
        self.assertEqual([('LA', '39750', kw.BASIS_PROJECTED_ELEVATION)], picks(rows))
        self.assertIs(False, rows[0]['evidence']['elevation_confirmed'])

    def test_two_active_kickers_and_no_depth_match_refuses(self):
        with self.assertRaisesRegex(kw.KickerRowError, 'KICKER_ROWS_REFUSED'):
            kw.assign(CUTOFF, {'BAL': KICKOFF}, depth('BAL', '40074'),
                      {'BAL': {'38562': 'ACT', '36816': 'ACT'}}, set())

    def test_depth_chart_published_after_the_cutoff_is_not_used(self):
        with self.assertRaisesRegex(kw.KickerRowError, 'at or before the cutoff'):
            kw.assign(CUTOFF, {'LA': KICKOFF}, depth('LA', '29822', when=CUTOFF + timedelta(hours=2)),
                      {'LA': {'29822': 'ACT'}}, set())

    def test_depth_chart_older_than_seven_days_at_the_cutoff_refuses(self):
        with self.assertRaisesRegex(kw.KickerRowError, '7 days'):
            kw.assign(CUTOFF, {'LA': KICKOFF}, depth('LA', '29822', when=CUTOFF - timedelta(days=9)),
                      {'LA': {'29822': 'ACT'}}, set())

    def test_a_game_already_started_at_the_cutoff_refuses(self):
        with self.assertRaisesRegex(kw.KickerRowError, 'not after the cutoff'):
            kw.assign(KICKOFF + timedelta(minutes=5), {'LA': KICKOFF}, depth('LA', '29822'),
                      {'LA': {'29822': 'ACT'}}, set())

    def test_each_row_keeps_its_evidence(self):
        row = kw.assign(CUTOFF, {'LA': KICKOFF}, depth('LA', '29822'),
                        {'LA': {'29822': 'ACT'}}, set())[0]
        self.assertEqual(1, row['evidence']['depth_rank'])
        self.assertEqual('ACT', row['evidence']['roster_status'])
        self.assertIsNone(row['evidence']['elevation_confirmed'])
        self.assertEqual(CUTOFF.isoformat(), row['evidence']['cutoff_utc'])


class ExtendTests(unittest.TestCase):
    BASE = {'schema': 'kicker-fg-v1', 'kickers': {'29822': {'offset': 0.1}, '39750': {'offset': 0.0}},
            'assignments': [[2026, 10, 'LA', '29822']], 'assigned_without_history': []}

    def row(self, team, gsis):
        return {'team': team, 'gsis_id': gsis, 'basis': kw.BASIS_DEPTH, 'evidence': {}}

    def test_rows_are_added_and_base_is_kept(self):
        table, new = kw.extend_table(self.BASE, 2026, 12, [self.row('LA', '29822')])
        self.assertEqual([[2026, 10, 'LA', '29822'], [2026, 12, 'LA', '29822']], table['assignments'])
        self.assertEqual([[2026, 12, 'LA', '29822']], new)
        self.assertEqual([[2026, 10, 'LA', '29822']], self.BASE['assignments'])

    def test_a_row_already_pinned_refuses(self):
        with self.assertRaisesRegex(kw.KickerRowError, 'ALREADY_PINNED'):
            kw.extend_table(self.BASE, 2026, 10, [self.row('LA', '29822')])

    def test_a_kicker_without_a_fit_is_recorded(self):
        table, _ = kw.extend_table(self.BASE, 2026, 12, [self.row('KC', '99999')])
        self.assertEqual(['99999'], table['assigned_without_history'])


class GamesTests(unittest.TestCase):
    def write_games(self, tmp, rows):
        path = Path(tmp) / 'games.csv'
        with path.open('w', newline='') as handle:
            writer = csv.writer(handle)
            writer.writerow(['season', 'week', 'gameday', 'gametime', 'home_team', 'away_team'])
            writer.writerows(rows)
        return path

    def test_a_named_game_missing_from_the_schedule_refuses(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self.write_games(tmp, [['2026', '12', '2026-11-25', '20:00', 'LA', 'GB']])
            with self.assertRaisesRegex(kw.KickerRowError, 'NOT_IN_SCHEDULE'):
                kw.load_games(path, 2026, ['2026_13_KC_LA'])

    def test_kickoffs_are_converted_from_eastern_time(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self.write_games(tmp, [['2026', '13', '2026-12-03', '19:15', 'LA', 'KC']])
            kickoffs = kw.load_games(path, 2026, ['2026_13_KC_LA'])
            self.assertEqual(datetime(2026, 12, 4, 0, 15, tzinfo=timezone.utc), kickoffs['LA'])


if __name__ == '__main__':
    unittest.main()
