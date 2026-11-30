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
    after={**state,'phase':'scrimmage','restart':None,'series':{'offense':'A','defense':'B','down':1,'yardline_100':65,'to_go':10}}
    r['lifecycle_transitions'].append({'version':audit.LIFECYCLE,'reason':'new_possession','before':copy.deepcopy(state),'after':after})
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

    def test_missing_version_cannot_bypass_checker(self):
        r=prefix();del r['lifecycle_version']
        self.assertEqual(audit.reconcile(r)['status'],'fail')
        from evidence_e2 import legality_check
        self.assertFalse(legality_check.legal_modelled(r))

    def test_mutated_macro_possession_is_rejected(self):
        r=prefix()
        r['lifecycle_transitions'][1]['after']['series']['yardline_100']=64.25
        result=audit.reconcile(r)
        self.assertIn('transition_series_sequence',[f['code'] for f in result['findings']])

    def test_live_game_record_prefix_passes(self):
        """Real _Game.run -> typed kick adapter -> record -> independent checker."""
        import game_state as gs
        import ceg_contract as v2
        import ceg_contract_v3 as v3
        import ceg_contract_v4 as v4
        import reducer
        import event_expansion_rules as rules
        from dataclasses import asdict
        from types import SimpleNamespace
        import random
        class Source:
            exact_legal_placement=True
            def kick(self,kind,kicker,receiver,context):
                k=v3.KickV3('kickoff',kicker,receiver,v3.FieldSpotV3(65,'kicking_team'),65,'touchback',
                            possession_after='receiving_team',dead_ball_spot=v3.FieldSpotV3(0,'kicking_team'),
                            receiving_restart_spot=v3.FieldSpotV3(65,'receiving_team'),landing_zone_touched=False)
                p=v3.GeneratedPlayV3(contract=v3.CONTRACT_V3_VERSION,call=v2.PlayCallV2('kickoff'),
                    event='kickoff',yards_gained=None,provenance=v2.ProvenanceV2('fixture','1','a'*64),
                    clock=v2.ClockV2(0),kick=k,players=v2.PlayerRolesV2(kicker=v2.PlayerRoleV2.named('k')))
                e=v4.from_extended(p,reducer.new_series(kicker,receiver,65),0,65)
                return {'clock_runoff_seconds':0,'event_record':e,'participants':{'kicker_id':'k','kicker_side':kicker},
                        'execution':{'ceg_event':asdict(e),'result':{'result':{'clock_runoff_seconds':0}}}}
            def special_teams(self,*args):
                raise AssertionError('unexpected scrimmage kick')
            def event_source(self,state,context):
                before=reducer.PossessionState.from_mapping(state)
                base=v2.GeneratedPlayV2(contract=v2.CONTRACT_V2_VERSION,call=v2.PlayCallV2('designed_run'),
                    event='run',yards_gained=0,provenance=v2.ProvenanceV2('fixture','1','a'*64),
                    clock=v2.ClockV2(4),players=v2.PlayerRolesV2(rusher=v2.PlayerRoleV2.named('rb')))
                e=v4.from_base(base,before,reducer.ScrimmageRuling(before.yardline_100))
                x=100-before.yardline_100 if context['direction']==1 else before.yardline_100
                return {'event':'run','row':{'game_id':'fixture','play_id':context['play_index'],'play_type':'run',
                    'yards_gained':0,'live_elapsed_seconds':4,'participants':{'timeout':False,'out_of_bounds':False,
                    'rusher_id':'rb','rusher_side':state['offense'],'attribution':'autonomous_execution'}},
                    'clock_runoff_seconds':4,'spot':None,'event_record':e,
                    'execution':{'ceg_event':asdict(e),'result':{'result':{'event':'tackle','elapsed_seconds':4,
                    'final_ball_spot':{'x_yards':x}}}}}
            def apply_event(self,state,event):
                return rules.apply_exact_extended(state,event) if isinstance(event,v4.ExactExtendedV4) else rules.apply_scrimmage_play(state,event)
        game=gs._Game(1,SimpleNamespace(),gs.CoinTossLedger('A','B','receive'),random.Random(1),execution_source=Source())
        record=game.run(max_drives=1).record()
        self.assertEqual(record['blocker'],'drive_limit')
        self.assertEqual(record['independent_reconciliation']['status'],'prefix_pass',record['independent_reconciliation'])
        self.assertFalse(record['valid_full_game'])
        gs.validate_game(record)
        self.assertEqual(len(record['drives'][0]['plays']),4)
        self.assertEqual(record['drives'][0]['terminal'],'turnover_on_downs')
        self.assertEqual(record['stats']['team']['A']['rush_att'],4)
        bad=copy.deepcopy(record)
        bad['drives'][0]['plays'][1]['state_before']['yardline_100']+=.5
        self.assertEqual(audit.reconcile(bad)['status'],'fail')
        bad=copy.deepcopy(record)
        next(p for p in bad['stats']['player'] if p['player_id']=='rb')['rushing']['att']=3
        self.assertEqual(audit.reconcile(bad)['status'],'fail')
