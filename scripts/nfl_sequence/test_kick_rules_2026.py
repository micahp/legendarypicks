"""Focused adapter/reducer tests; authored contact witnesses, not full games."""
import unittest
from types import SimpleNamespace
from dataclasses import replace
import autonomous_game as a
import ceg_contract_v3 as c
import gridiron_bridge as bridge
from test_autonomous_game import AutonomousSpecialTeamsTests


class KickRules2026(unittest.TestCase):
    def execute(self, facts, first_x, last_touch=None, spot=65, safety=False, kind='kickoff'):
        source = AutonomousSpecialTeamsTests()._source()
        kicking = [f'AAA-P{i}' for i in range(11)]
        receiving = [f'BBB-P{i}' for i in range(11)]
        call = {'kind': kind, 'seed': '1', 'yardline_100': spot,
                'lineups': {'kicking': {('punter' if kind == 'punt' else 'kicker'): kicking[0],
                                         'coverage': kicking[1:]},
                            'receiving': {'returner': receiving[0], 'blockers': receiving[1:]}}}
        rows = {p['gsis_id']: p for side in ('home', 'away')
                for p in source.snapshot['rosters'][side]['players']}
        source._special_teams_call = lambda *_: (call, rows, {})
        contact = {'first': None if first_x is None else {'kind': 'ground', 'at': {'x': first_x}},
                   'landing_zone_touched': first_x is not None and 80 <= first_x < 100,
                   'last_player_touch_team': last_touch}
        facts = {'distance_yards': 55, 'elapsed_seconds': 4, 'clock_runoff_seconds': 0,
                 'kick_spot_yardline_100': spot, 'possession_after': 'receiving_team',
                 'kick_contact': contact, **facts}
        ids = kicking + receiving
        result = {'schema_version': 'gridiron.autonomous-special-teams.v1',
                  'status': 'complete', 'kind': kind, 'seed': '1', 'result': facts,
                  'diagnostics': {'outcome_inputs': [], 'assignments_executed': 22,
                                  'expected_assignments': 22},
                  'trajectory': {'roster': [{'id': pid} for pid in ids],
                                 'frames': [[0]], 'stride': 1},
                  'events': [{'type': 'assignment_executed', 'player_id': pid} for pid in ids]
                            + [{'type': 'whistle'}]}
        source.session = SimpleNamespace(special_teams=lambda call: (
            bridge._validate_special_teams_result(call, result), {'engine_commit': 'authored-fixture'}))
        generated = source._execute_live_special_teams(kind, 'AAA', 'BBB', spot, 11,
                      free_kick_kind='safety_free_kick' if safety else 'kickoff')
        self.assertNotIn('blocker', generated)
        event = generated['event_record']
        applied = source.apply_event({'offense': 'A', 'defense': 'B', 'down': 1,
                                      'togo': 10, 'yl': spot}, event)
        return event, applied

    def test_touchbacks(self):
        for x, spot, safety, award in ((99.5, 65, False, 20), (None, 65, False, 35),
                                       (102, 80, True, 35), (None, 50, False, 20)):
            with self.subTest(x=x, spot=spot):
                event, applied = self.execute({'result': 'touchback',
                    'dead_ball_yardline_100': award, 'receiving_restart_yardline_100': award},
                    x, spot=spot, safety=safety)
                self.assertEqual(applied.state_after['yl'], 100-award)
                self.assertEqual(event.kick.dead_ball_spot.yardline_100, 0)

    def test_short_landing_beyond_distance_award(self):
        event, applied = self.execute({'result': 'short_of_landing_zone',
            'dead_ball_yardline_100': 21, 'landing_spot_yardline_100': 21}, 79)
        self.assertEqual(applied.state_after['yl'], 60)
        self.assertTrue(applied.flags['penalty_accepted'])

    def test_receiver_muff_oob_no_penalty(self):
        event, applied = self.execute({'result': 'out_of_bounds', 'dead_ball_yardline_100': 15,
            'out_of_bounds_spot_yardline_100': 15, 'kickoff_oob_cause': 'receiving_team_last_touched',
            'muffing_returner_id': 'BBB-P0', 'muffed': True}, 90, 'R')
        self.assertEqual(applied.state_after['yl'], 85)
        self.assertFalse(applied.flags['penalty'])
        self.assertIsNone(event.kick.return_facts)

    def test_kicking_recovery_no_return(self):
        event, applied = self.execute({'result': 'kicking_team_recovery',
            'possession_after': 'kicking_team', 'recovery_team': 'kicking_team',
            'dead_ball_yardline_100': 15, 'recovery_yardline_100': 15,
            'recoverer_id': 'AAA-P2'}, 85, 'K')
        self.assertEqual(applied.state_after['offense'], 'A')
        self.assertEqual(applied.state_after['yl'], 15)
        self.assertIsNone(event.kick.return_facts)

    def test_punt_muff_oob_no_recovery(self):
        event, applied = self.execute({'result': 'out_of_bounds', 'dead_ball_yardline_100': 15,
            'out_of_bounds_spot_yardline_100': 15, 'muffed': True,
            'muffing_returner_id': 'BBB-P0'}, 85, 'R', spot=45, kind='punt')
        self.assertEqual(applied.state_after['yl'], 85)
        self.assertIsNone(event.kick.return_facts)
