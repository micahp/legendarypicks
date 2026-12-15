"""Launcher tests: no reference tables, engine process or live game required."""
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import simulate_autonomous_gridiron as runner


class BatchAcceptance(unittest.TestCase):
    def exercise(self, bad=None, fail_preflight=False, count=4, changed_provenance=None, extreme=None):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            snapshot_path = root / 'snapshot.json'
            snapshot_path.write_text('{}')
            args = SimpleNamespace(output=root / 'batch.json', snapshot=snapshot_path, seed=10, games=count)
            snapshot = {'schedule': {'game_id': 'g'}, 'snapshot_sha256': 's'}
            ready = {'snapshot_file_sha256': runner._sha(snapshot_path), 'preflight': {'pin': 'p'}, 'runtime_provenance': {'engine_commit': 'a'*40}}
            context = {'teams': {'A': {'team': 'LV', 'games': [{'points_for': 20, 'points_against': 31}]*8},
                                 'B': {'team': 'CLE', 'games': [{'points_for': 21, 'points_against': 24}]*8}}}
            attempted = []
            def one(args, snapshot, ref, excluded, execution_args, seed, path):
                attempted.append(seed)
                summary = {'valid_full_game': seed != bad, 'legal_game_complete': seed != bad,
                           'autonomous_player_execution_complete': seed != bad, 'snapshot_verified': True,
                           'blocker': 'fixture_failure' if seed == bad else None, 'unsupported_rules': [],
                           'status': 'blocked' if seed == bad else 'complete_regulation'}
                payload = {'seed': seed, 'game_id': 'g', 'summary': summary,
                           'accepted': seed != bad, 'runtime_provenance': ({'engine_commit': 'b'*40} if seed == changed_provenance
                                                  else ready['runtime_provenance']), 'inputs': {'snapshot_file_sha256': ready['snapshot_file_sha256']},
                           'record': {'seed': seed, 'game_id': 'g', 'snapshot_hash': 's',
                                      'autonomous_input_preflight': ready['preflight'],
                                      'complete_game': seed != bad,
                                      'points': {'A': 97 if seed == extreme else 21, 'B': 6 if seed == extreme else 17},
                                      'team_identity': {'A': {'team': 'LV'}, 'B': {'team': 'CLE'}}},
                           'score_reference': context}
                payload['score_quality'] = runner.score_quality.evaluate(payload['record'], context)
                try:
                    runner.score_quality.assert_accepted(payload['score_quality'])
                except AssertionError as exc:
                    payload['score_quality_error'] = str(exc)
                payload['accepted'] = runner.accepted_game(payload)
                runner.write_output(path, payload)
                return payload
            with patch.object(runner, 'preflight', return_value=ready,
                              side_effect=ValueError('missing ratings') if fail_preflight else None), \
                    patch.object(runner, 'simulate_one', side_effect=one):
                result = runner.run_batch(args, snapshot, object(), {}, {'allow_unverified_snapshot': False})
            self.assertEqual(json.loads(args.output.read_text()), result)
            return result, attempted

    def test_ordinary_is_default_and_exact_is_explicit(self):
        required = ['--snapshot','snapshot.json','--participation-field','participation.json',
                    '--participation-sha256','hash','--playbook-dir','playbooks',
                    '--playbook-manifest','manifest.json','--engine-root','engine',
                    '--output','output.json','--preflight-only']
        seen = []
        def capture(args):
            seen.append(args.exact_legal_placement)
            return {'status': 'ready_for_smoke'}
        with patch.object(runner, 'run', side_effect=capture):
            self.assertEqual(runner.main(required), 0)
            self.assertEqual(runner.main(required + ['--exact-legal-placement']), 0)
        self.assertEqual(seen, [False, True])
        with patch.object(runner, 'run', return_value={'status': 'ready_for_smoke'}) as run:
            self.assertEqual(runner.main(required + ['--ordinary-exact-placement']), 0)
            self.assertTrue(run.call_args.args[0].ordinary_exact_placement)
            self.assertFalse(run.call_args.args[0].research_play_policy)
            for conflict in ('--exact-legal-placement', '--research-play-policy'):
                with self.assertRaises(SystemExit):
                    runner.main(required + ['--ordinary-exact-placement', conflict])

    def test_failed_preflight_zero_seeds(self):
        result, attempted = self.exercise(fail_preflight=True, count=1000)
        self.assertEqual(attempted, [])
        self.assertEqual(result['status'], 'blocked_by_preflight')

    def test_failed_smoke_never_runs_remaining_999(self):
        result, attempted = self.exercise(bad=10, count=1000)
        self.assertEqual(attempted, [10])
        self.assertEqual(result['status'], 'blocked_by_smoke')
        self.assertEqual(result['valid_full_games'], 0)

    def test_later_invalid_seed_stops_without_replacement(self):
        result, attempted = self.exercise(bad=12, count=1000)
        self.assertEqual(attempted, [10, 11, 12])
        self.assertEqual(result['status'], 'aborted_invalid_seed')
        self.assertEqual(result['valid_full_games'], 2)

    def test_extreme_score_aborts_batch_without_replacement(self):
        result, attempted = self.exercise(extreme=11, count=1000)
        self.assertEqual(attempted, [10, 11])
        self.assertEqual(result['valid_full_games'], 1)
        self.assertEqual(result['status'], 'aborted_invalid_seed')
        self.assertIn('full_game_score_quality_gate', result['failure']['error'])
        self.assertFalse(result['results'][-1]['accepted'])

    def test_provenance_change_stops_batch(self):
        result, attempted = self.exercise(changed_provenance=11)
        self.assertEqual(attempted, [10, 11])
        self.assertEqual(result['valid_full_games'], 1)
        self.assertEqual(result['status'], 'aborted_invalid_seed')
        self.assertIn('GAME_INPUT_IDENTITY_CHANGED_AFTER_PREFLIGHT', result['failure']['error'])

    def test_manifest_export_engine_identity_survives_provenance(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / 'engine').mkdir()
            (root / 'engine' / 'index.js').write_text('// fixture')
            (root / 'package.json').write_text('{}')
            expected = runner.gridiron_bridge.ENGINE_COMMIT
            files = {str(x.relative_to(root)): runner._sha(x)
                     for x in (root / 'engine' / 'index.js', root / 'package.json')}
            (root / 'slc-gridiron-manifest.json').write_text(json.dumps(
                {'schema': 'slc-gridiron-files-1', 'commit': expected, 'files': files}))
            verified = runner.gridiron_bridge._check_engine(root)
            self.assertEqual(verified, expected)
            fixture = root / 'input.json'
            fixture.write_text('{}')
            args = SimpleNamespace(snapshot=fixture, participation_sha256='a'*64,
                                   playbook_manifest=fixture, engine_root=root, score_reference={'sha256': 'c'*64})
            execution = {'participation_snap_counts': None, 'ratings_path': fixture}
            described = {'python_version': '3.12.13', 'python_executable': '/venv/bin/python',
                         'prefix': '/venv', 'packages': {}}
            with patch.object(runner.runtime_provenance, 'preflight', return_value=described), \
                    patch.object(runner.runtime_provenance, 'engine_commit', return_value='b'*40) as git:
                result = runner.runtime_provenance_block(args, SimpleNamespace(model_inputs={}),
                                                         execution, verified)
            self.assertEqual(result['engine_commit'], expected)
            git.assert_called_once_with(runner.REPO)
            (root / 'engine' / 'index.js').write_text('// changed')
            with self.assertRaisesRegex(ValueError, 'gridiron_engine_integrity_mismatch'):
                runner.gridiron_bridge._check_engine(root)

    def test_play_counts_distinguish_credited_offense_from_all_drive_events(self):
        record = {'stats': {'team': {'A': {'plays': 1}, 'B': {}}},
                  'drives': [{'plays': [{'event_type': 'run'}, {'event_type': 'punt'}]},
                             {'plays': [{'event_type': 'field_goal_attempt'}]}]}
        self.assertEqual(runner._play_counts(record), {'scrimmage_plays': 1, 'drive_event_count': 3})

    def test_success_counts_smoke_once(self):
        result, attempted = self.exercise()
        self.assertEqual(attempted, [10, 11, 12, 13])
        self.assertEqual(result['status'], 'complete')
        self.assertEqual(result['valid_full_games'], 4)
        self.assertEqual(result['runtime_provenance'], {'engine_commit': 'a'*40})


if __name__ == '__main__':
    unittest.main()
