"""The V1.6 geometry filter: a fumble source row whose net gain crosses a goal line is left out at the live state.

The two states are the week 11 seeds that stopped with `sack_fumble_lost loss N carries the ball past its own goal
line`: MIA at BUF seed 300081 (3rd and 8 at 97, loss of 9) and MIN at SF seed 300097 (3rd and 7 at 92, loss of 10).
"""
import inspect
import random
import unittest
from unittest.mock import patch

import e1_drive
import game_state as gs
import reducer
import slc_playcall as slc
from test_slc_playcall import blank_artifact


def sample(event, yards):
    return (event, {'yards_gained': yards, 'game_id': 'g', 'play_id': 1}, 5, None)


class TurnoverGeometry(unittest.TestCase):
    def test_week11_sack_fumbles_behind_own_goal_line_are_ineligible(self):
        self.assertFalse(e1_drive._turnover_geometry_eligible(sample('sack_fumble_lost', -9), {'yl': 97}))
        self.assertFalse(e1_drive._turnover_geometry_eligible(sample('sack_fumble_lost', -10), {'yl': 92}))

    def test_the_same_rows_stay_eligible_where_they_fit(self):
        self.assertTrue(e1_drive._turnover_geometry_eligible(sample('sack_fumble_lost', -9), {'yl': 60}))
        self.assertTrue(e1_drive._turnover_geometry_eligible(sample('fumble_lost', 4), {'yl': 30}))

    def test_a_fumble_gain_past_the_opponent_goal_line_is_ineligible(self):
        self.assertFalse(e1_drive._turnover_geometry_eligible(sample('fumble_lost', 12), {'yl': 8}))

    def test_other_events_are_never_filtered(self):
        for event in ('run', 'pass_complete', 'sack', 'interception', 'punt'):
            self.assertTrue(e1_drive._turnover_geometry_eligible(sample(event, -30), {'yl': 95}))

    def test_the_reducer_still_refuses_the_state_so_the_filter_is_what_prevents_it(self):
        st = {'offense': 'A', 'defense': 'B', 'down': 3, 'togo': 8, 'yl': 97}
        with self.assertRaisesRegex(ValueError, 'past its own goal line'):
            reducer.apply_play(st, 'sack_fumble_lost', -9, spot=20)

    def test_the_filter_is_mandatory(self):
        self.assertIs(inspect.signature(e1_drive.simulate).parameters['geometry_filter'].default, True)
        with self.assertRaisesRegex(ValueError, 'geometry is mandatory'):
            e1_drive.simulate({}, 1, {}, 'disabled', geometry_filter=False)

    def test_goal_line_endpoints_need_recovery_facts(self):
        for event, yl, yards in [('sack_fumble_lost', 96, -4), ('fumble_lost', 4, 4),
                                  ('fumble_lost', 96, -5), ('fumble_lost', 4, 5)]:
            with self.subTest(event=event, yl=yl, yards=yards):
                self.assertFalse(e1_drive._turnover_geometry_eligible(sample(event, yards), {'yl': yl}))
                with self.assertRaisesRegex(reducer.UnmodelledOutcome, 'goal_line_fumble_recovery_unresolved'):
                    reducer.apply_play({'offense': 'A', 'defense': 'B', 'down': 2,
                                        'togo': min(10, yl), 'yl': yl}, event, yards, spot=20)

    @staticmethod
    def _row(i, yards, spot=1):
        row = {'game_id': '2025_01_AAA_BBB', 'play_id': i, 'game_date': '2025-09-01',
               'season': 2025, 'down': 2, 'ydstogo': 10, 'yardline_100': 96,
               'yards_gained': yards, 'touchdown': 0, 'play_type': 'pass', 'posteam': 'AAA'}
        return ('sack_fumble_lost', row, 5, spot)

    def test_den_pit_failed_state_through_game_drive_and_real_sampler(self):
        # Exact failed live state; synthetic observed rows, not a full seed replay.
        rows = [self._row(0, -5, 20)] + [self._row(i, -3) for i in range(1, 61)]
        key = (2, e1_drive.e0.ydstogo_bucket(10), e1_drive.e0.yardline_bucket(96))
        pool = {key: rows}
        sampler = slc.PlayCallSampler(slc.PlayCallLayer(blank_artifact(100.0)),
                                      side_teams={'A': 'AAA', 'B': 'BBB'})
        ref = gs.Reference(pool, [], {}, {}, contextual_sampler=sampler)
        ref.geometry_filter = False  # a legacy reference cannot turn off the moving engine's guard
        game = gs._Game(300048, ref, gs.CoinTossLedger('A', 'B', 'receive'), random.Random(1))
        game.quarter, game.clock, game.offense, game.defense = 2, 250, 'B', 'A'
        game.down, game.togo, game.yl, game.next_play_sequence = 2, 10, 96, 66
        game._drive()
        self.assertIsNone(game.blocker)
        self.assertEqual(len(game.drives), 1)
        play = game.drives[0]['plays'][0]
        self.assertEqual(play['sequence'], 66)
        self.assertEqual(play['event_type'], 'sack_fumble_lost')
        self.assertEqual(play['outcome']['yards_gained'], -3)
        self.assertTrue(play['outcome']['turnover'])
        self.assertFalse(play['outcome']['touchdown'])
        self.assertFalse(play['outcome']['safety'])
        self.assertEqual(play['sampling']['turnover_geometry_filter']['excluded_rows'], 1)
        self.assertEqual((game.offense, game.yl, game.down, game.togo), ('A', 1, 1, 1))
        self.assertEqual((game.points['A'], game.points['B']), (0, 0))
        self.assertEqual(len(rows), 61)  # reference unchanged

    def test_all_illegal_source_rows_refuse_without_resampling_or_fabricating_score(self):
        key = (2, e1_drive.e0.ydstogo_bucket(10), e1_drive.e0.yardline_bucket(96))
        start = {'quarter': 2, 'clock': 250, 'offense': 'B', 'defense': 'A',
                 'down': 2, 'togo': 10, 'yl': 96, 'dir': 1}
        plays, reason = e1_drive.simulate(start, 300048, {key: [self._row(0, -5)]}, 'no-support')
        self.assertIsNone(plays)
        self.assertEqual(reason, 'goal_line_fumble_source_cell_has_no_geometrically_legal_outcome')

    def test_both_backoff_paths_obey_the_live_geometry_predicate(self):
        rows = [self._row(0, -5)] + [self._row(i, -3) for i in range(1, 13)]
        state = {'quarter': 2, 'clock': 250, 'down': 2, 'togo': 10, 'yl': 96, 'score_diff': 0}
        for materialized in (False, True):
            with self.subTest(materialized=materialized):
                sampler = slc.PlayCallSampler(slc.PlayCallLayer(blank_artifact(100.0)))
                sampler.source_pool = {'cell': rows}
                if materialized:
                    sampler.source_support_artifact = {}
                    ids = [(row[1]['game_id'], row[1]['play_id']) for row in rows]
                    with patch('slc_materialized_history.backoff_ids', return_value=ids):
                        candidates, fallback = sampler._backoff_candidates(
                            state, 'dropback', False, source_row_filter=e1_drive._turnover_geometry_eligible)
                else:
                    candidates, fallback = sampler._backoff_candidates(
                        state, 'dropback', False, source_row_filter=e1_drive._turnover_geometry_eligible)
                self.assertEqual(fallback, 'exact_cell')
                self.assertEqual(len(candidates), 12)
                self.assertTrue(all(row[1]['yards_gained'] == -3 for row in candidates))


if __name__ == '__main__':
    unittest.main()
