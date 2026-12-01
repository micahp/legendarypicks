import sqlite3
import tempfile
import unittest
from pathlib import Path

import score_quality


class ScoreQualityTest(unittest.TestCase):
    def setUp(self):
        self.context = {'teams': {
            'A': {'team': 'LV', 'games': [{'points_for': 20, 'points_against': 31} for _ in range(8)]},
            'B': {'team': 'CLE', 'games': [{'points_for': 21, 'points_against': 24} for _ in range(8)]}}}

    def record(self, a, b):
        return {'complete_game': True, 'valid_full_game': True, 'legal_game_complete': True,
                'points': {'A': a, 'B': b},
                'team_identity': {'A': {'team': 'LV'}, 'B': {'team': 'CLE'}}}

    def test_97_6_rejected_at_three_levels_without_mutating_record(self):
        r = self.record(97, 6)
        q = score_quality.evaluate(r, self.context)
        self.assertEqual(q['status'], 'rejected')
        codes = {v['code'] for v in q['violations']}
        self.assertTrue({'absolute_team_score', 'absolute_margin',
                         'team_scoring_tail', 'opponent_allowance_tail'} <= codes)
        self.assertEqual(r['points'], {'A': 97, 'B': 6})
        self.assertTrue(r['legal_game_complete'])
        with self.assertRaisesRegex(AssertionError, 'full_game_score_quality_gate'):
            score_quality.assert_accepted(q)

    def test_both_historical_scores_and_typical_upset_are_allowed(self):
        for a, b in ((0,11),(7,28),(31,17),(17,20),(0,0)):
            score_quality.assert_accepted(score_quality.evaluate(self.record(a,b), self.context))

    def test_contextual_failures_below_absolute_limit(self):
        q = score_quality.evaluate(self.record(60, 10), self.context)
        self.assertEqual({v['code'] for v in q['violations']},
                         {'team_scoring_tail', 'opponent_allowance_tail'})

    def test_reference_missing_or_mismatched_fails_closed(self):
        self.assertEqual(score_quality.evaluate(self.record(20,17))['status'], 'rejected')
        self.context['teams']['A']['team'] = 'KC'
        self.assertEqual(score_quality.evaluate(self.record(20,17), self.context)['status'], 'rejected')

    def test_cutoff_and_orientation(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'db.sqlite'
            with sqlite3.connect(path) as db:
                db.execute('CREATE TABLE nfl_schedule(game_id TEXT, season INT, week INT, gameday TEXT, home_team TEXT, away_team TEXT, home_score INT, away_score INT, game_type TEXT)')
                db.executemany('INSERT INTO nfl_schedule VALUES (?,?,?,?,?,?,?,?,?)', [
                    ('prior',2026,10,'2026-11-10','CLE','LV',24,17,'REG'),
                    ('same-day',2026,11,'2026-11-25','LV','CLE',99,0,'REG'),
                    ('future',2026,13,'2026-12-10','LV','CLE',99,0,'REG'),
                    ('target',2026,12,'2026-11-29','LV','CLE',99,0,'REG'),
                    ('same-week',2026,12,'2026-11-24','LV','CLE',99,0,'REG')])
            snapshot = {'as_of':'2026-11-25T18:00:00Z', 'schedule':{
                'game_id':'target','season':2026,'week':12,'gameday':'2026-11-29',
                'home_team':'LV','away_team':'CLE'}}
            ctx = score_quality.load_context(path, snapshot)
            self.assertEqual(ctx['teams']['A']['games'], [dict(game_id='prior',season=2026,
                week=10,gameday='2026-11-10',points_for=17,points_against=24)])
            self.assertEqual(ctx['teams']['B']['games'][0]['points_against'], 17)
            self.assertEqual(ctx, score_quality.load_context(path,snapshot))


if __name__ == '__main__':
    unittest.main()
