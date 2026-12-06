import unittest
from batch_launch_gate import run_stage, require_full_seed_census


def row(seed):
    return {'seed': seed, 'valid_full_game': True, 'complete_game': True,
            'score_scope': 'valid_final', 'home_points': 21, 'away_points': 17}


class BatchGateTests(unittest.TestCase):
    def test_failed_smoke_prevents_next_wave(self):
        attempted = []
        def worker(job):
            attempted.append(job)
            return job != 0
        self.assertFalse(run_stage(range(1000), worker, lambda j, r, e: e is None and r, 1))
        self.assertEqual(attempted, [0])

    def test_parallel_failure_never_starts_later_wave(self):
        attempted = []
        def worker(job):
            attempted.append(job)
            if job == 1:
                raise ValueError('invalid')
            return True
        self.assertFalse(run_stage(range(1000), worker, lambda j, r, e: e is None and r, 3))
        self.assertEqual(sorted(attempted), [0, 1, 2])

    def test_success_drains_all_jobs(self):
        accepted = []
        self.assertTrue(run_stage(range(7), lambda j: j, lambda j, r, e: not accepted.append(r) and e is None, 3))
        self.assertEqual(sorted(accepted), list(range(7)))

    def test_census_rejects_missing_duplicate_invalid_and_nonfinal(self):
        self.assertEqual(require_full_seed_census([row(10), row(11)], 10, 2), 2)
        for rows in ([row(10)], [row(10), row(10)], [row(10), {**row(11), 'valid_full_game': False}],
                     [row(10), {**row(11), 'score_scope': 'partial'}]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                require_full_seed_census(rows, 10, 2)

    def test_penalty_research_requires_exact_scope_and_flags(self):
        research = {**row(10), 'score_scope': 'research_mechanically_verified_final',
                    'research_only_penalty_model': True, 'forecast_release_validated': False}
        self.assertEqual(require_full_seed_census([research], 10, 1, research_penalties=True), 1)
        with self.assertRaises(ValueError):
            require_full_seed_census([research], 10, 1)
        for broken in ({**research, 'forecast_release_validated': True},
                       {**research, 'research_only_penalty_model': False},
                       {**research, 'score_scope': 'valid_final'},
                       {**research, 'complete_game': False}):
            with self.assertRaises(ValueError):
                require_full_seed_census([broken], 10, 1, research_penalties=True)

    def test_release_validated_scope_needs_engine_release_flag(self):
        released = {**row(10), 'score_scope': 'release_validated_final',
                    'forecast_release_validated': True}
        self.assertEqual(require_full_seed_census([released, row(11)], 10, 2), 2)
        for broken in ({**released, 'forecast_release_validated': False},
                       {**released, 'forecast_release_validated': None},
                       # A mechanically valid game with a research penalty model is
                       # research_mechanically_verified_final, never release-validated.
                       {**row(10), 'score_scope': 'research_mechanically_verified_final'}):
            with self.subTest(scope=broken['score_scope'],
                              flag=broken.get('forecast_release_validated')):
                with self.assertRaises(ValueError):
                    require_full_seed_census([broken, row(11)], 10, 2)


if __name__ == '__main__':
    unittest.main()
