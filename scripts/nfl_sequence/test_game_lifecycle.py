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
