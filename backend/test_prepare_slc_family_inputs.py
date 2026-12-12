"""prepare_slc_family_inputs: start from the previous week's artifacts, reuse them, and report every gap."""
import json
import tempfile
import unittest
from pathlib import Path

import oracle


def _snapshot(game_id, gsis_ids, verified=True):
    players = [{'gsis_id': g} for g in gsis_ids]
    return {'schedule': {'game_id': game_id},
            'rosters': {'away': {'membership': {'players': players[:1]}},
                        'home': {'membership': {'players': players[1:]}}},
            'evaluation': {'verified': verified}}


class PrepareSlcFamilyInputs(unittest.TestCase):
    def _folders(self, tmp):
        root = Path(tmp)
        snaps, prior, out = root / 'snaps', root / 'prior', root / 'out'
        snaps.mkdir()
        prior.mkdir()
        return snaps, prior, out

    def _reference_files(self, prior):
        (prior / 'participation-field-v4.json').write_text('{}')
        (prior / 'participation-snap-counts-2026.json').write_text('{}')
        (prior / 'playbook-manifest.json').write_text('{}')

    def test_covered_players_are_merged_and_missing_ones_block(self):
        with tempfile.TemporaryDirectory() as tmp:
            snaps, prior, out = self._folders(tmp)
            (prior / 'ratings-G0.json').write_text(json.dumps(
                {'players': {'1': {'id': 1, 'gsis': 'A1', 'ovr': 70}}}))
            self._reference_files(prior)
            (snaps / 'G1.json').write_text(json.dumps(_snapshot('G1', ['A1', 'B2'])))
            m = oracle.prepare_slc_family_inputs(snaps, prior, out, season=2026, week=13)
            self.assertEqual(m['status'], 'blocked')
            self.assertEqual(m['games'][0]['player_ratings']['covered'], 1)
            self.assertEqual(m['games'][0]['player_ratings']['missing'], 1)
            merged = json.loads((out / 'ratings-G1.json').read_text())
            self.assertEqual(list(merged['players']), ['1'])
            self.assertIn({'game_id': 'G1', 'artifact': 'player_ratings', 'reason': 'not covered by prior week',
                           'missing_gsis': ['B2']}, m['blockers'])

    def test_complete_coverage_with_reused_files_is_ready(self):
        with tempfile.TemporaryDirectory() as tmp:
            snaps, prior, out = self._folders(tmp)
            (prior / 'ratings-G0.json').write_text(json.dumps(
                {'players': {'1': {'id': 1, 'gsis': 'A1'}, '2': {'id': 2, 'gsis': 'B2'}}}))
            self._reference_files(prior)
            (snaps / 'G1.json').write_text(json.dumps(_snapshot('G1', ['A1', 'B2'])))
            m = oracle.prepare_slc_family_inputs(snaps, prior, out, season=2026, week=13)
            self.assertEqual(m['status'], 'ready')
            self.assertEqual(m['blockers'], [])
            self.assertEqual(set(m['shared']), {'participation_field', 'snap_counts', 'playbook_manifest'})
            self.assertTrue(all(v['source'] == 'reused_prior_week' for v in m['shared'].values()))

    def test_a_missing_reference_file_blocks_the_whole_family(self):
        with tempfile.TemporaryDirectory() as tmp:
            snaps, prior, out = self._folders(tmp)
            (prior / 'ratings-G0.json').write_text(json.dumps({'players': {}}))
            (snaps / 'G1.json').write_text(json.dumps(_snapshot('G1', ['A1'])))
            m = oracle.prepare_slc_family_inputs(snaps, prior, out, season=2026, week=13)
            self.assertEqual(m['status'], 'blocked')
            self.assertIn('participation_field', [b['artifact'] for b in m['blockers']])

    def test_an_unverified_snapshot_is_a_blocker(self):
        with tempfile.TemporaryDirectory() as tmp:
            snaps, prior, out = self._folders(tmp)
            (prior / 'ratings-G0.json').write_text(json.dumps({'players': {'1': {'id': 1, 'gsis': 'A1'}}}))
            self._reference_files(prior)
            (snaps / 'G1.json').write_text(json.dumps(_snapshot('G1', ['A1'], verified=False)))
            m = oracle.prepare_slc_family_inputs(snaps, prior, out, season=2026, week=13)
            self.assertIn({'game_id': 'G1', 'artifact': 'roster_snapshot', 'reason': 'snapshot is not verified'},
                          m['blockers'])


if __name__ == '__main__':
    unittest.main()
