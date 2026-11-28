"""Precision core + frozen adapter parity; no assertion of full-game migration."""
import unittest
import math
import reducer as r
import penalty_enforcement as p
import event_expansion_rules as rules

class LegalPossessionReducer(unittest.TestCase):
    def test_half_distance_actual_enforcement_and_next_down(self):
        before = r.new_series('A','B',7)
        ps = p.DownState(1,7,7,'A')
        award = p.enforce(before=ps,after_play=ps,phase='pre_snap',
            offender='defense',foul='neutral_zone_infraction',accepted=True)
        legal = r.enforced_possession(before,award.state)
        self.assertEqual(legal.yardline_100,3.5)
        self.assertEqual(legal.to_go,3.5)
        self.assertEqual(legal.line_to_gain,0)
        following,terminal,_ = r.reduce_scrimmage_ruling(legal,r.ScrimmageRuling(2.25))
        self.assertIsNone(terminal)
        self.assertEqual(following.as_mapping(),{'offense':'A','defense':'B','down':2,'yl':2.25,'togo':2.25})
        after,terminal,flags = r.reduce_scrimmage_ruling(following,r.ScrimmageRuling(0,'touchdown'))
        self.assertIsNone(after)
        self.assertEqual(terminal,'touchdown')
        self.assertTrue(flags['touchdown'])
        # The current frozen contract still cannot transport this state.
        with self.assertRaisesRegex(rules.UnsupportedEventTransition,'fractional_penalty_state'):
            rules._state_from_down_state(before.as_mapping(),award.state)

    def test_fractional_line_to_gain_and_turnover(self):
        before = r.PossessionState('A','B',4,50.25,0.75)
        next_state,terminal,_=r.reduce_scrimmage_ruling(before,r.ScrimmageRuling(49.75))
        self.assertEqual(terminal,'turnover_on_downs')
        self.assertEqual(next_state.as_mapping(),{'offense':'B','defense':'A','down':1,'yl':50.25,'togo':10})
        next_state,terminal,_=r.reduce_scrimmage_ruling(before,r.ScrimmageRuling(49.5))
        self.assertIsNone(terminal)
        self.assertEqual(next_state.yardline_100,49.5)
        self.assertEqual(next_state.down,1)
        self.assertEqual(next_state.to_go,10)

    def test_half_yard_is_not_a_score(self):
        before=r.new_series('A','B',1)
        nxt,term,_=r.reduce_scrimmage_ruling(before,r.ScrimmageRuling(.01))
        self.assertIsNone(term); self.assertEqual(nxt.yardline_100,.01)
        for kind,y in [('touchdown',.01),('down',0),('safety',99.99),('down',float('nan'))]:
            with self.subTest(kind=kind,y=y),self.assertRaises(ValueError):
                r.reduce_scrimmage_ruling(before,r.ScrimmageRuling(y,kind))
        for y in (True,0,100,float('inf')):
            with self.assertRaises(ValueError):r.new_series('A','B',y)

    def test_integer_adapter_against_independent_reference(self):
        # Exhaustive integer ordinary down/line-to-gain parity, both scoring
        # boundaries, first down and change of possession.
        cases=0
        for yl in range(1,100):
            for togo in range(1,min(yl,10)+1):
                for down in range(1,5):
                    st={'offense':'A','defense':'B','down':down,'yl':yl,'togo':togo}
                    for yards in set((yl,yl-100,0,min(togo,yl),togo-1)):
                        y=yl-yards
                        after,term,_=r.apply_play(st,'run',yards)
                        if y==0: expected,terminal=None,'touchdown'
                        elif y==100: expected,terminal=None,'safety'
                        elif yards>=togo: expected,terminal={'offense':'A','defense':'B','down':1,'yl':y,'togo':min(10,y)},None
                        elif down==4: expected,terminal={'offense':'B','defense':'A','down':1,'yl':100-y,'togo':min(10,100-y)},'turnover_on_downs'
                        else: expected,terminal={**st,'down':down+1,'yl':y,'togo':togo-yards},None
                        self.assertEqual((after,term),(expected,terminal))
                        cases+=1
        print('INTEGER_REDUCER_PARITY',cases)
