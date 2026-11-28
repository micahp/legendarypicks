"""Candidate exact transport tests through existing event adapter."""
import unittest
import ceg_contract as v2
import ceg_contract_v4 as v4
import event_expansion_rules as rules
import gridiron_bridge as bridge
import reducer as r

class ExactTransport(unittest.TestCase):
    def setUp(self):
        self.provenance = v2.ProvenanceV2(generator='test', version='1', manifest_sha256='a'*64)

    def test_exact_pre_snap_bridge_in_both_directions(self):
        for d,x in [(1,96.5),(-1,3.5)]:
            p=bridge.exact_call_placement(r.new_series('A','B',3.5).as_mapping(),d)
            self.assertEqual(p,{'yardline_100':x,'yards_to_go':3.5,'legal_placement_version':'exact-legal-placement-v1'})
        self.assertEqual(bridge.exact_call_placement(r.new_series('A','B',20).as_mapping(),1),
                         {'yardline_100':80,'yards_to_go':10})

    def test_raw_spot_stat_projection_and_exact_reducer(self):
        before=r.new_series('A','B',3.5)
        ruling=v4.ruling_from_engine(before,97.75,1,'tackle','run')
        self.assertEqual(ruling.dead_ball_yardline_100,2.25)
        base=v2.GeneratedPlayV2(contract=v2.CONTRACT_V2_VERSION,
            call=v2.PlayCallV2('designed_run'),event='run',yards_gained=2,
            provenance=self.provenance,clock=v2.ClockV2(runoff_seconds=1),
            players=v2.PlayerRolesV2(rusher=v2.PlayerRoleV2.named('rb')))
        p=v4.from_base(base,before,ruling)
        result=rules.apply_scrimmage_play(before.as_mapping(),p)
        self.assertEqual(result.state_after,{'offense':'A','defense':'B','down':2,'yl':2.25,'togo':2.25})
        self.assertIsNone(result.terminal)
        with self.assertRaisesRegex(ValueError,'before_state_mismatch'):
            rules.apply_scrimmage_play(r.new_series('A','B',3).as_mapping(),p)
        with self.assertRaises(ValueError):
            v2.validate_v2(before.as_mapping(),base)

    def test_legal_boundary_is_not_rounded_score(self):
        before=r.new_series('A','B',.25)
        ruling=v4.ruling_from_engine(before,99.99,1,'tackle','run')
        self.assertEqual(ruling.kind,'down')
        self.assertAlmostEqual(ruling.dead_ball_yardline_100,.01)
        self.assertEqual(v4.statistical_spot(ruling.dead_ball_yardline_100),1)
        with self.assertRaises(ValueError):
            v4.ruling_from_engine(before,99.9,1,'touchdown','run')
        self.assertEqual(v4.ruling_from_engine(before,100,1,'touchdown','run').kind,'touchdown')

    def test_exact_penalty_replay_then_next_snap(self):
        before=r.new_series('A','B',7)
        base=v2.GeneratedPlayV2(contract=v2.CONTRACT_V2_VERSION,call=None,event='no_play',
            yards_gained=None,provenance=self.provenance,clock=v2.ClockV2(0),play_void=True,
            penalty=v2.PenaltyV2(phase='pre_snap',
                fouls=(v2.PenaltyFoulV2('neutral_zone_infraction','defense',5),),
                disposition='accepted',play_void=True))
        play=v4.from_base(base,before,None)
        applied=rules.apply_scrimmage_play(before.as_mapping(),play)
        self.assertEqual(applied.state_after,{'offense':'A','defense':'B','down':1,'yl':3.5,'togo':3.5})
        self.assertEqual(bridge.exact_call_placement(applied.state_after,1)['yardline_100'],96.5)
        with self.assertRaisesRegex(rules.UnsupportedEventTransition,'fractional_penalty_state'):
            rules.apply_scrimmage_play(before.as_mapping(),base)

    def test_live_mapper_emits_exact_ruling(self):
        import autonomous_game as ag
        from unittest.mock import patch
        source = object.__new__(ag.AutonomousGameExecution)
        source.exact_legal_placement = True
        source.event_manifest_sha256 = 'f'*64
        source.snapshot = {'schedule': {'game_id': 'fixture'}}
        before = r.new_series('A', 'B', 3.5).as_mapping()
        call = {'play_id': 'fixture', 'seed': '1', 'offense': {'team': 'AAA',
                'lineup': {'QB': 'qb1', 'RB': 'rb1'},
                'call': {'family': 'run', 'concept': 'inside_zone'}},
                'situation': {'yardline_100': 96.5}}
        result = {'schema_version': 'gridiron.autonomous-result.v1', 'result': {
            'event': 'tackle', 'possession_team': 'AAA', 'carrier_id': 'rb1',
            'yards_gained': 1.25, 'is_touchdown': False, 'turnover': False,
            'elapsed_seconds': 3, 'final_ball_spot': {'x_yards': 97.75}},
            'participants': {'sackers': []}, 'events': []}
        with patch.object(source, '_participants', return_value={}):
            generated = source._map_scrimmage_result(call, result, {}, {}, before,
                {'direction': 1, 'play_index': 1}, {'selection': 'fixture'}, 'run')
        self.assertEqual(generated['row']['yards_gained'], 2)
        self.assertIsInstance(generated['event_record'], v4.ExactScrimmageV4)
        self.assertEqual(rules.apply_scrimmage_play(before, generated['event_record']).state_after['yl'], 2.25)
