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


class IntegerBlockedKickRegression(unittest.TestCase):
    def test_new_possession_requires_a_legal_new_series_at_producer(self):
        state = {'offense': 'A', 'defense': 'B', 'down': 4, 'togo': 5, 'yl': 55}
        row = {'kick_type': 'field_goal', 'classification_status': 'classified_next_snap',
               'possession_after_role': 'receiving_team', 'next_snap_yardline_100': 45,
               'next_snap_down': 1, 'next_snap_ydstogo': 10}
        for event in ('direct', 'play'):
            for update in ({'next_snap_down': 2}, {'next_snap_ydstogo': 5}):
                with self.subTest(event=event, update=update):
                    with self.assertRaisesRegex(ValueError, 'possession change must be first-and-10'):
                        if event == 'direct':
                            r.apply_blocked_kick(state, 'blocked_field_goal', {**row, **update})
                        else:
                            r.apply_play(state, 'blocked_field_goal', 0, kick_outcome={**row, **update})

    def test_projected_first_and_goal_must_expand_to_new_series(self):
        for role in ('receiving_team', 'kicking_team'):
            with self.subTest(role=role):
                source_los = 95 if role == 'receiving_team' else 5
                row = {'kick_type': 'punt', 'classification_status': 'classified_next_snap',
                       'possession_after_role': role, 'yardline_100': source_los,
                       'next_snap_yardline_100': 5, 'next_snap_down': 1,
                       'next_snap_ydstogo': 5, 'next_snap_yards_from_los': 0}
                state = {'offense': 'A', 'defense': 'B', 'down': 4, 'togo': 5, 'yl': 50}
                projected = r.project_blocked_kick_next_snap(row, state)
                self.assertEqual(projected['next_snap_yardline_100'], 50)
                self.assertEqual(projected['next_snap_ydstogo'], 10)
                after, _, _ = r.apply_blocked_kick(state, 'blocked_punt', projected)
                self.assertEqual(after['togo'], 10)
                self.assertEqual(after['offense'], 'B' if role == 'receiving_team' else 'A')

    def test_projected_retained_non_first_down_preserves_source_distance(self):
        state = {'offense': 'A', 'defense': 'B', 'down': 3, 'togo': 5, 'yl': 50}
        row = {'kick_type': 'punt', 'classification_status': 'classified_next_snap',
               'possession_after_role': 'kicking_team', 'next_snap_yards_from_los': -2,
               'next_snap_down': 4, 'next_snap_ydstogo': 7}
        after, terminal, _ = r.apply_blocked_kick(state, 'blocked_punt',
                                                   r.project_blocked_kick_next_snap(row, state))
        self.assertEqual(after, {'offense': 'A', 'defense': 'B', 'down': 4, 'togo': 7, 'yl': 52})
        self.assertIsNone(terminal)
