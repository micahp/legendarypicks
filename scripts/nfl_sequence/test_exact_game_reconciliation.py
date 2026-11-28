"""Adversarial record fixtures: deliberately mutate one fact at a time."""
import copy
import unittest
import exact_game_reconciliation as audit
import game_stats


def kick():
    ev={'contract':'ceg-play-4-exact-extended','legal_before':{'offense':'B','defense':'A','down':1,'yardline_100':65,'to_go':10},
        'legal_dead_ball_yardline_100':0,'legal_restart_yardline_100':65,'scoring':None,'clock':{'runoff_seconds':0},
        'kick':{'kind':'kickoff','kicking_team':'B','receiving_team':'A','result':'touchback',
                'possession_after':'receiving_team','landing_zone_touched':False},
        'players':{'kicker':{'status':'named','player_id':'k'}}}
    return {'kind':'half_start','kicking_team':'B','receiving_team':'A','quarter':1,'clock_before':900,
        'clock_after':900,'runoff_seconds':0,'clock_expired_during_kickoff':False,'after_drive':0,
        'result':'touchback','terminal':'kickoff','spot_yardline_100':65,'possession_after':'A',
        'ceg_event':ev,'execution':{'ceg_event':copy.deepcopy(ev),'result':{'result':{'clock_runoff_seconds':0}}},
        'participants':{'kicker_id':'k','kicker_side':'B','attribution':'autonomous_execution'},
        'lifecycle_clock':{'runoff':0,'clock':900},'clock_transition':{'stoppages':[]},'two_minute_warning':False}


def prefix():
    k=kick()
    state={'quarter':1,'clock':900,'phase':'free_kick_pending','scores':[0,0],
        'restart':{'kind':'half_start','kicker':'B','receiver':'A'}}
    r={'lifecycle_version':audit.LIFECYCLE,'simulation_id':'fixture','ledger':{'winner':'A','loser':'B','winner_choice':'receive'},
       'kickoffs':[k],'drives':[],'boundaries':[],'points':{'A':0,'B':0},'final_quarter':1,'final_clock_seconds':900,
       'status':'blocked','blocker':'drive_limit','complete_game':False,'valid_full_game':False,'lifecycle_final_phase':'blocked',
       'lifecycle_transitions':[{'version':audit.LIFECYCLE,'reason':'free_kick_started','before':state,'after':copy.deepcopy(state)}]}
    r['stats']=game_stats.compute([],r['points'],r['kickoffs'])
    return r


class Reconciliation(unittest.TestCase):
    def test_kick_prefix(self):
        self.assertEqual(audit.reconcile(prefix())['status'],'prefix_pass',audit.reconcile(prefix()))

    def test_mutations_fail(self):
        cases=[
            ('kick_restart_spot',lambda r:r['kickoffs'][0].update(spot_yardline_100=64.5)),
            ('kick_obligation',lambda r:r['kickoffs'][0].update(kind='post_score')),
            ('final_score',lambda r:r['points'].update(A=6)),
            ('kick_end_clock',lambda r:r['kickoffs'][0].update(clock_after=899)),
            ('player_stat:k:kicking.kickoffs',lambda r:r['stats']['player'][0]['kicking'].update(kickoffs=2)),
            ('team_stat:B:kickoffs',lambda r:r['stats']['team']['B'].update(kickoffs=2)),
            ('transition_kick_sequence',lambda r:r['lifecycle_transitions'][0]['before']['restart'].update(kind='post_score')),
            ('premature_game_completion',lambda r:r.update(complete_game=True)),
        ]
        for code,mutate in cases:
            with self.subTest(code=code):
                r=prefix();mutate(r);result=audit.reconcile(r)
                self.assertEqual(result['status'],'fail',result)
                self.assertIn(code,[f['code'] for f in result['findings']],result)

    def test_exact_td_stat_yards_stay_integer(self):
        p={'state_before':{'yardline_100':.75},'outcome':{'touchdown':True,'lifecycle_clock':{ 'version':audit.LIFECYCLE}}}
        self.assertEqual(game_stats._credited(p,1),1)
        self.assertIs(type(game_stats._credited(p,1)),int)

    def test_frozen_records_not_applicable(self):
        self.assertEqual(audit.reconcile({})['status'],'not_applicable')
