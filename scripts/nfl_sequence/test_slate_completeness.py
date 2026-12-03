"""Per-matchup validation for the official-current slate: one failed club refuses only the matchups that need it."""
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import build_current_snapshots as b
import official_current_roster as ocr

GAMES = ['2026_13_ARI_DAL', '2026_13_KC_LA', '2026_13_BUF_NE']


class SlateManifest(unittest.TestCase):
    def test_one_refused_matchup_keeps_the_others_and_the_slate_is_incomplete(self):
        refusals = b.refusals_by_game(['2026_13_ARI_DAL: TEAM_ROSTER_REFUSED ARI: Timeout'])
        slate = b.slate_manifest(GAMES, ['2026_13_KC_LA', '2026_13_BUF_NE'], refusals)
        self.assertFalse(slate['complete'])
        self.assertEqual((slate['requested'], slate['built'], slate['refused']), (3, 2, 1))
        status = {g['game_id']: g for g in slate['games']}
        self.assertEqual(status['2026_13_KC_LA']['status'], 'BUILT')
        self.assertEqual(status['2026_13_ARI_DAL']['status'], 'REFUSED')
        self.assertIn('TEAM_ROSTER_REFUSED ARI', status['2026_13_ARI_DAL']['reason'])

    def test_every_matchup_built_is_complete(self):
        slate = b.slate_manifest(GAMES, GAMES, {})
        self.assertTrue(slate['complete'])
        self.assertEqual(slate['refused'], 0)

    def test_shared_dependency_failure_refuses_every_matchup_and_is_never_complete(self):
        refusals = {g: ['SHARED_DEPENDENCY_FAILED: depth chart download'] for g in GAMES}
        slate = b.slate_manifest(GAMES, [], refusals)
        self.assertFalse(slate['complete'])
        self.assertEqual(slate['built'], 0)
        self.assertTrue(all(g['status'] == 'REFUSED' for g in slate['games']))

    def test_a_refused_matchup_with_no_reason_is_still_reported(self):
        slate = b.slate_manifest(GAMES, GAMES[:1], {})
        missing = [g for g in slate['games'] if g['game_id'] == GAMES[1]][0]
        self.assertEqual(missing['status'], 'REFUSED')
        self.assertEqual(missing['reason'], 'no snapshot was produced')

    def test_empty_request_is_never_complete(self):
        self.assertFalse(b.slate_manifest([], [], {})['complete'])


class RetryOnlyBlocked(unittest.TestCase):
    def test_retry_selects_only_refused_matchups(self):
        slate = b.slate_manifest(GAMES, ['2026_13_KC_LA'], {'2026_13_ARI_DAL': ['TEAM_ROSTER_REFUSED ARI: x']})
        self.assertEqual(b.retry_games(slate), ['2026_13_ARI_DAL', '2026_13_BUF_NE'])

    def test_refusal_lines_group_by_their_game_id(self):
        grouped = b.refusals_by_game(['2026_13_KC_LA: a: b', '2026_13_KC_LA: c', 'no game id here'])
        self.assertEqual(grouped, {'2026_13_KC_LA': ['a: b', 'c']})


class OneFailedClub(unittest.TestCase):
    def test_capture_records_the_failed_club_and_keeps_the_others(self):
        from datetime import datetime, timezone

        class Fetch:
            def fetch_text(self, url, retry=False):
                if 'dallas' in url:
                    raise TimeoutError('club site timed out')
                return '<html></html>'

        sites = {'ARIZONA CARDINALS': 'https://ari.example', 'DALLAS COWBOYS': 'https://dallas.example'}
        codes = {'ARI': 'ARIZONA CARDINALS', 'DAL': 'DALLAS COWBOYS'}
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / 'picks.db'
            sqlite3.connect(db).close()
            sources = Path(tmp) / 'sources'
            sources.mkdir()
            stamp = datetime(2026, 12, 2, 20, 0, tzinfo=timezone.utc)
            with mock.patch.object(ocr, 'TEAM_SITES', sites), \
                 mock.patch.object(ocr, 'parse_roster', lambda page: []), \
                 mock.patch.object(ocr, 'resolve_identities', lambda rows, con, club: []), \
                 mock.patch.object(ocr.nfl_team_codes, 'to_db', lambda t: codes.get(t, t)):
                rows, captures = ocr.capture(db, ['ARI', 'DAL'], 13, sources, stamp, Fetch(),
                                             clock=lambda: stamp)
        self.assertIn('error', captures['DAL'])
        self.assertIn('TimeoutError', captures['DAL']['error'])
        self.assertNotIn('error', captures['ARI'])
        self.assertEqual(rows, [])

    def test_attach_refuses_a_matchup_whose_club_failed(self):
        snapshot = {'rosters': {'away': {'team': 'ARI'}, 'home': {'team': 'DAL'}}, 'schedule': {'week': 13}}
        captures = {'ARI': {'url': 'u', 'error': 'TimeoutError: club site timed out'},
                    'DAL': {'url': 'u', 'fetched_utc': '2026-12-02T20:00:00Z', 'path': '/x', 'sha256': 'x',
                            'players': []}}
        with self.assertRaisesRegex(ValueError, 'TEAM_ROSTER_REFUSED ARI'):
            ocr.attach(snapshot, captures, '2026-12-03T18:00:00Z')

    def test_attach_refuses_a_club_that_was_never_captured(self):
        snapshot = {'rosters': {'away': {'team': 'ARI'}, 'home': {'team': 'DAL'}}, 'schedule': {'week': 13}}
        with self.assertRaisesRegex(ValueError, 'TEAM_ROSTER_NOT_CAPTURED ARI'):
            ocr.attach(snapshot, {}, '2026-12-03T18:00:00Z')


if __name__ == '__main__':
    unittest.main()
