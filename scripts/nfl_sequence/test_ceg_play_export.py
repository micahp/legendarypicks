"""Regression coverage for CEG's optional accepted-drive play export."""
import collections
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import ceg_game
import ceg_harness
import e1_drive


class CEGPlayExportTest(unittest.TestCase):
    def game(self, export):
        art = {'special': {'K4': {}}, 'clock': {
            'oob': None, 'live': None, 'dead': None,
            'to_first': None, 'to_more': None}, 'gen': None, 'season': 2026}
        with patch.object(ceg_harness, 'Provider') as provider:
            provider.return_value.counts = collections.Counter()
            return ceg_game.Game(art, 300001, export_plays=export)

    def test_drive_records_are_ordered_and_reconcile_without_changing_summary(self):
        def sample(start, seed, pool, simulation_id, **kwargs):
            records = []
            for seq, (event, yards) in enumerate(
                    [('pass_complete', 22), ('run', 4), ('penalty', 0)], 1):
                records.append({
                    'id': f'{simulation_id}:{seq}', 'sequence': seq,
                    'event_type': event, 'state_before': {'offense_team': start['offense']},
                    'state_after': {'offense_team': start['defense']},
                    'outcome': {'yards_gained': yards}})
            return records, 'punt'

        results = []
        for export in (False, True):
            g = self.game(export)
            with patch.object(e1_drive, 'simulate', side_effect=sample), \
                    patch.object(e1_drive, 'check_drive'), \
                    patch.object(ceg_harness, 'CEGClock') as clock:
                clock.return_value.timeouts = {'offense': 3, 'defense': 3}
                for offense in 'AB':
                    g.drive(offense, 75, 1, 800)
            results.append(g.result())
        compact, detailed = results
        plays = detailed.pop('plays')
        self.assertIn('accepted_e1_drive_records', detailed.pop('play_export_scope'))
        self.assertEqual(detailed.pop('team_codes'), {'A': None, 'B': None})
        self.assertEqual(compact, detailed)
        self.assertNotIn('plays', compact)
        self.assertEqual(len(plays), sum(s['plays'] for s in compact['stats'].values()))
        self.assertEqual(len({p['id'] for p in plays}), 6)
        self.assertEqual([p['state_before']['offense_team'] for p in plays], list('AAABBB'))
        self.assertEqual([p['event_type'] for p in plays],
                         ['pass_complete', 'run', 'penalty'] * 2)
        self.assertEqual(sum(p['outcome']['yards_gained'] for p in plays),
                         sum(s['yards'] for s in compact['stats'].values()))
        self.assertEqual(json.loads(json.dumps(plays)), plays)
        for p in plays:
            for state in ('state_before', 'state_after'):
                self.assertEqual((p[state]['home_score'], p[state]['away_score']), (0, 0))

    def test_terminal_score_uses_real_scoring_event_not_try(self):
        g = self.game(True)
        for side, points, kind in [('A', 6, 'offense'), ('B', 6, 'defense'),
                                   ('B', 6, 'punt_return'), ('A', 3, 'field_goal'),
                                   ('B', 2, 'safety')]:
            with self.subTest(kind=kind):
                p = {'state_before': {'home_score': 10, 'away_score': 7},
                     'state_after': {'home_score': 10, 'away_score': 7}}
                index = len(g.events)
                g.events.append((2, 30, side, kind, points))
                if points == 6:
                    g.events.append((2, 30, side, 'try_one', 1))
                g._export_terminal_score(p, index)
                self.assertEqual(p['state_after'],
                                 {'home_score': 10 + (points if side == 'A' else 0),
                                  'away_score': 7 + (points if side == 'B' else 0)})
                self.assertEqual(p['state_before'], {'home_score': 10, 'away_score': 7})

    def test_failed_drive_is_not_exported(self):
        g = self.game(True)
        with patch.object(e1_drive, 'simulate', return_value=(None, 'test_halt')), \
                patch.object(ceg_harness, 'CEGClock'):
            self.assertIsNone(g.drive('A', 75, 1, 800))
        self.assertEqual(g.result()['plays'], [])
        self.assertIn('test_halt', g.result()['blocked'])

    def test_player_matchup_identity_is_snapshot_authoritative(self):
        snapshot = {'schedule': {'game_id': '2026_13_KC_LA',
                                 'home_team': 'LAR', 'away_team': 'KC'}}
        match = {'game_id': '2026_13_KC_LA', 'home': 'LA', 'away': 'KC'}
        self.assertEqual(ceg_game.validate_player_matchup(None, snapshot), {'A': 'LAR', 'B': 'KC'})
        self.assertEqual(ceg_game.validate_player_matchup([match], snapshot), {'A': 'LAR', 'B': 'KC'})
        for bad in ([], [match, match], [dict(match, away='BUF')], [dict(match, game_id='other')],
                    [dict(match, home='KC', away='LA')]):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                ceg_game.validate_player_matchup(bad, snapshot)

    def test_multi_matchup_writer_keeps_seed_records_only_when_requested(self):
        def fake_game(art, seed, home, away, export_plays=False):
            result = {'seed': seed, 'home': 20, 'away': 17, 'blocked': None}
            if export_plays:
                result['plays'] = [{'id': str(seed), 'event_type': 'run'}]
            return SimpleNamespace(seed=seed, play=lambda: result)

        matchups = [{'game_id': 'g1', 'home': 'LA', 'away': 'KC'},
                    {'game_id': 'g2', 'home': 'DEN', 'away': 'PIT'}]
        with TemporaryDirectory() as tmp, patch.object(ceg_game, 'Game', side_effect=fake_game):
            outputs = []
            for export in (False, True):
                args = SimpleNamespace(games=2, seed=300001, artifact='fixture',
                                       export_plays=export, out=Path(tmp) / str(export))
                ceg_game.run_matchups(args, {}, matchups)
                outputs.append(json.loads(args.out.read_text()))
        compact, detailed = outputs
        for j, matchup in enumerate(detailed['games']):
            records = matchup.pop('seed_records')
            expected = [300001 + 1000 * j, 300002 + 1000 * j]
            self.assertEqual([r['seed'] for r in records], expected)
            self.assertEqual([r['plays'][0]['id'] for r in records], list(map(str, expected)))
        self.assertEqual(compact, detailed)


if __name__ == '__main__':
    unittest.main()
