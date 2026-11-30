import unittest
from dataclasses import replace
import game_lifecycle as l
from reducer import new_series


class Lifecycle(unittest.TestCase):
    def state(self,quarter=1,clock=100,scores=(0,0),timeouts=(3,3),**kw):
        return l.State(quarter,clock,'scrimmage',scores,timeouts,new_series('A','B',3.5),
                       directions=(1,-1,-1,1,1),**kw)

    def test_fractional_series_survives_period_boundary(self):
        s=replace(self.state(clock=1),clock=0,phase='period_end')
        n=l.advance_period(s,l.Restart('half_start','A','B'))
        self.assertEqual((n.quarter,n.clock,n.series,n.direction('A')),(2,900,s.series,-1))

    def test_half_and_overtime_restart(self):
        s=replace(self.state(2,10,timeouts=(0,1)),clock=0,phase='period_end')
        n=l.advance_period(s,l.Restart('half_start','A','B'))
        self.assertEqual((n.quarter,n.clock,n.timeouts,n.phase,n.series),(3,900,(3,3),'free_kick_pending',None))
        n=replace(n,quarter=4,clock=0,phase='period_end',restart=None)
        n=l.advance_period(n,l.Restart('half_start','A','B'))
        self.assertEqual(n.phase,'overtime_pending')
        n=l.begin_overtime(n,l.Restart('overtime_start','B','A'),1)
        self.assertEqual((n.quarter,n.clock,n.timeouts),(5,600,(2,2)))

    def test_touchdown_try_then_free_kick_is_untimed(self):
        s=self.state(2,20)
        n=l.award(s,'touchdown','A')
        self.assertEqual((n.phase,n.scores,n.clock,n.series),('try_pending',(6,0),20,None))
        with self.assertRaises(ValueError):l.schedule(n,l.Restart('post_score','A','B'))
        n=l.resolve_try(n,'A',0,2)
        self.assertEqual((n.phase,n.scores,n.clock,n.restart.kind),('free_kick_pending',(6,2),20,'post_score'))
        with self.assertRaises(ValueError):l.resolve_try(n,'A',1,0)

    def test_score_with_no_meaningful_final_try(self):
        n=l.award(replace(self.state(4,1),phase='period_end',clock=0),'touchdown','A')
        self.assertEqual((n.phase,n.scores),('final',(6,0)))
        n=l.award(replace(self.state(4,1,scores=(0,7)),phase='period_end',clock=0),'touchdown','A')
        self.assertEqual(n.phase,'try_pending')

    def test_overtime_opportunities_not_second_receive_win(self):
        s=self.state(5,100,timeouts=(2,2),ot_receiver='A',ot_opportunities=('A',),ot_possessions=('A',))
        n=l.award(s,'touchdown','A')
        self.assertEqual(n.phase,'try_pending')
        n=l.resolve_try(n,'A',1,0)
        n=l.kick_opportunity(n,n.restart)
        # Both have opportunity, but B must complete its first possession.
        self.assertEqual(n.ot_opportunities,('A','B'))
        n=l.start_series(n,new_series('B','A',75))
        self.assertEqual(n.phase,'scrimmage')
        self.assertEqual(n.ot_possessions,('A','B'))
        n=l.start_series(n,new_series('A','B',50))
        self.assertEqual(n.phase,'final')

    def test_clock_boundary_warning_and_extension(self):
        for q in (2,4,5):
            x=l.down_clock(q,125,None,32,live_seconds=3)
            self.assertEqual((x.clock,x.warning,x.runoff),(120,True,5))
            x=l.down_clock(q,123,None,30,live_seconds=5)
            self.assertEqual((x.clock,x.warning,x.runoff),(118,True,5))
            x=l.down_clock(q,2,None,7,live_seconds=5,extend=True)
            self.assertEqual((x.clock,x.untimed,x.terminal),(0,True,None))
            x=l.down_clock(q,0,None,0,live_seconds=0,untimed=True,no_play=True)
            self.assertTrue(x.untimed)
            x=l.down_clock(q,0,None,5,live_seconds=5,untimed=True)
            self.assertEqual(x.clock,0)
            self.assertFalse(x.untimed)
            self.assertTrue(x.expired)
        self.assertEqual(l.charge_timeout((1,2),'A'),(0,2))
        with self.assertRaises(ValueError):l.charge_timeout((0,2),'A')


    def test_second_possession_touchdown_can_require_try(self):
        s=self.state(5,40,scores=(0,7),timeouts=(2,2),ot_receiver='B',
                     ot_opportunities=('B','A'),ot_possessions=('B','A'))
        n=l.award(s,'touchdown','A')
        self.assertEqual((n.phase,n.scores),('try_pending',(6,7)))
        n=l.resolve_try(n,'A',1,0)
        self.assertEqual((n.phase,n.scores),('free_kick_pending',(7,7)))
        n=l.award(s,'touchdown','A')
        n=l.resolve_try(n,'A',2,0)
        self.assertEqual((n.phase,n.scores),('final',(8,7)))

    def test_free_kick_clock_is_not_scrimmage_clock(self):
        self.assertEqual(l.free_kick_clock(1,900,0).clock,900)
        self.assertEqual(l.free_kick_clock(5,122,4).clock,118)
        self.assertTrue(l.free_kick_clock(5,122,4).warning)

    def test_actual_game_score_and_kick_dispatch(self):
        import game_state as gs
        from types import SimpleNamespace
        import random
        class Source:
            exact_legal_placement=True
            def try_after_touchdown(self,situation):
                self.try_situation=situation
                return 1,gs.try_record('extra_point',True),None
        source=Source()
        game=gs._Game(1,SimpleNamespace(),gs.CoinTossLedger('A','B','receive'),random.Random(1),execution_source=source)
        game._exact_series(new_series('A','B',3.5).as_mapping())
        game.clock=10
        record={}
        game._exact_score('touchdown','A',record)
        self.assertEqual(game.points['A'],7)
        self.assertEqual(source.try_situation['margin'],6)
        self.assertEqual(game.lifecycle_phase,'free_kick_pending')
        self.assertIsNone(game.yl)
        seen=[]
        game._kick=lambda *args:seen.append(args)
        game._exact_dispatch()
        self.assertEqual(seen,[('post_score','A','B')])
        self.assertEqual(record['points_scored_on_drive']['points'],7)

    def test_actual_game_does_not_start_try_on_final_irrelevant_td(self):
        import game_state as gs
        from types import SimpleNamespace
        import random
        source=SimpleNamespace(exact_legal_placement=True)
        game=gs._Game(1,SimpleNamespace(),gs.CoinTossLedger('A','B','receive'),random.Random(1),execution_source=source)
        game._exact_series(new_series('A','B',3.5).as_mapping())
        game.quarter=4
        game.clock=0
        game.lifecycle_phase='period_end'
        game.lifecycle_series=None
        record={}
        game._exact_score('touchdown','A',record)
        self.assertEqual(game.status,'complete_regulation')
        self.assertEqual(game.points['A'],6)
        self.assertIsNone(record['points_scored_on_drive']['try'])


    def test_actual_e1_drive_extension_then_touchdown_and_restart(self):
        """Typed producer fixture through the real E1 and _Game paths; no physics or random batch."""
        import game_state as gs
        import reducer as r
        import ceg_contract as v2
        import ceg_contract_v4 as v4
        import event_expansion_rules as rules
        from dataclasses import asdict
        from types import SimpleNamespace
        import random
        seen=[]
        class Source:
            exact_legal_placement=True
            def special_teams(self,*args):raise AssertionError('unexpected kick in drive')
            def event_source(self,state,context):
                seen.append(dict(state))
                before=r.PossessionState.from_mapping(state)
                p=v2.ProvenanceV2('fixture','1','a'*64)
                if len(seen)==1:
                    ev='pass_incomplete'; reason='incomplete'; end=before.yardline_100; yards=0
                    base=v2.GeneratedPlayV2(contract=v2.CONTRACT_V2_VERSION,call=v2.PlayCallV2('dropback'),
                        event=ev,yards_gained=yards,provenance=p,clock=v2.ClockV2(4),
                        players=v2.PlayerRolesV2(passer=v2.PlayerRoleV2.named('qb')),
                        penalty=v2.PenaltyV2(phase='live_ball',fouls=(v2.PenaltyFoulV2(
                            'defensive_pass_interference','defense',0,foul_spot=0,
                            player=v2.PlayerRoleV2.named('cb')),),disposition='accepted'))
                    ruling=r.ScrimmageRuling(end)
                else:
                    ev='run'; reason='touchdown'; end=0; yards=v4.statistical_spot(before.yardline_100)
                    base=v2.GeneratedPlayV2(contract=v2.CONTRACT_V2_VERSION,call=v2.PlayCallV2('designed_run'),
                        event=ev,yards_gained=yards,provenance=p,clock=v2.ClockV2(4),
                        players=v2.PlayerRolesV2(rusher=v2.PlayerRoleV2.named('rb')),
                        scoring=v2.ScoringV2('touchdown','offense'))
                    ruling=r.ScrimmageRuling(0,'touchdown')
                record=v4.from_base(base,before,ruling)
                x=100-end if context['direction']==1 else end
                return {'event':ev,'row':{'game_id':'fixture','play_id':context['play_index'],
                    'play_type':'run' if ev=='run' else 'pass','yards_gained':yards,'live_elapsed_seconds':4,
                    'participants':{'timeout':False,'out_of_bounds':False}},
                    'clock_runoff_seconds':4,'spot':None,'event_record':record,
                    'execution':{'ceg_event':asdict(record),'result':{'result':{'event':reason,
                        'final_ball_spot':{'x_yards':x}}}}}
            def apply_event(self,state,record):
                return rules.apply_scrimmage_play(state,record)
            def try_after_touchdown(self,situation):
                self.situation=situation
                return 1,gs.try_record('extra_point',True),None
        source=Source()
        game=gs._Game(1,SimpleNamespace(),gs.CoinTossLedger('A','B','receive'),random.Random(1),execution_source=source)
        game._exact_series(new_series('A','B',1.5).as_mapping())
        game.quarter,game.clock=2,2
        kicks=[]
        def kick(kind,kicker,receiver):
            kicks.append((kind,kicker,receiver,game.quarter,game.clock,dict(game.timeouts)))
            # A score on the next kick must not leak into the preceding drive.
            game._exact_score('touchdown',receiver,{},free_kick=True)
        game._kick=kick
        game._drive()
        self.assertIsNone(game.blocker)
        self.assertEqual(len(seen),2)
        self.assertEqual((seen[1]['clock'],seen[1]['yl'],seen[1]['untimed_down']),(0,.75,True))
        drive=game.drives[0]
        self.assertEqual(drive['terminal'],'touchdown')
        self.assertEqual(drive['plays'][-1]['outcome']['clock_runoff_seconds'],0)
        self.assertEqual(drive['plays'][-1]['state_after']['home_score'],7)
        self.assertEqual(drive['plays'][-1]['state_after']['away_score'],0)
        self.assertEqual(kicks,[('half_start','A','B',3,900,{'A':3,'B':3})])
        self.assertEqual((game.points['A'],game.points['B']),(7,7))


    def test_exact_fourth_down_control_has_no_invented_ev(self):
        from autonomous_game import AutonomousGameExecution
        source=object.__new__(AutonomousGameExecution)
        source.exact_legal_placement=True
        source.research_play_policy=True
        for y,togo,q,c,margin,expected in ((60,5,1,500,0,'punt'),(23,4,1,500,0,'field_goal'),
                (24,4,1,500,0,'punt'),(40,1,1,500,0,'go'),(15,7,4,90,-7,'go')):
            source.current_score_diff=margin
            decision,evidence=source._select_fourth_down({'yl':y,'togo':togo,'quarter':q,'clock':c},'A',1)
            self.assertEqual(decision,expected)
            self.assertIsNone(evidence['candidate_expected_points'])
            self.assertIsNone(evidence['field_goal_make_probability'])
