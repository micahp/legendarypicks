import copy
import unittest
from inspect_score_regression import inspect
from simulate_autonomous_gridiron import accepted_game
from score_quality import evaluate


class ScoreAcceptanceIntegration(unittest.TestCase):
    def payload(self, a, b):
        record={'complete_game':True,'legal_game_complete':True,'points':{'A':a,'B':b},
                'team_identity':{'A':{'team':'LV'},'B':{'team':'CLE'}}}
        context={'teams':{'A':{'team':'LV','games':[{'points_for':20,'points_against':31}]*8},
                          'B':{'team':'CLE','games':[{'points_for':21,'points_against':24}]*8}}}
        return {'record':record,'score_reference':context,'score_quality':evaluate(record,context),
                'summary':{'valid_full_game':True,'legal_game_complete':True,
                    'autonomous_player_execution_complete':True,'snapshot_verified':True,'blocker':None}}
    def test_acceptance_cannot_certify_extreme_score(self):
        good=self.payload(7,28)
        self.assertTrue(accepted_game(good))
        bad=self.payload(97,6)
        self.assertFalse(accepted_game(bad))
        bad['score_quality']=copy.deepcopy(good['score_quality'])
        self.assertFalse(accepted_game(bad))
        del good['score_quality']
        self.assertFalse(accepted_game(good))
    def test_forensic_points_and_return_attribution(self):
        record={'points':{'A':14,'B':3},'drives':[
            {'index':1,'offense_team':'A','terminal':'touchdown','points_scored_on_drive':{'team':'A','points':7}},
            {'index':2,'offense_team':'B','terminal':'field_goal','field_goal_made':True,'points_scored_on_drive':{'team':'B','points':3}}],
            'kickoffs':[{'scoring_team':'A','terminal':'touchdown','points_scored':7}]}
        result=inspect({'record':record})
        self.assertTrue(result['scoring_sum_matches'])
        self.assertEqual([s['kind'] for s in result['scoring_events']],['offensive_touchdown','field_goal','free_kick_touchdown'])

if __name__=='__main__':
    unittest.main()
