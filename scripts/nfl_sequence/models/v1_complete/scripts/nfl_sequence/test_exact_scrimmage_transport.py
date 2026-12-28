"""Candidate exact transport tests through existing event adapter."""
import unittest
import ceg_contract as v2
import ceg_contract_v4 as v4
import event_expansion_rules as rules
import gridiron_bridge as bridge
import reducer as r

class ExactTransport(unittest.TestCase):
    def test_research_and_frozen_pins_are_distinct(self):
        self.assertEqual(bridge.ENGINE_COMMIT, '2e8b5a5c1ca52d3c2760295f9825272bbb1c5b19')
        self.assertEqual(bridge.EXACT_PLACEMENT_RESEARCH_ENGINE_COMMIT,
                         '0fb220068564f9397a96ea330df5d5eb43b6624f')
        from unittest.mock import patch
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as root:
            for exact, pin in [(False, bridge.ENGINE_COMMIT),
                               (True, bridge.EXACT_PLACEMENT_RESEARCH_ENGINE_COMMIT),
                               (True, bridge.EXACT_PLACEMENT_CONTACT_ENGINE_COMMIT)]:
                with patch.object(bridge.subprocess, 'check_output', side_effect=[pin+'\n', '']):
                    self.assertEqual(bridge._check_engine(Path(root), exact_legal_placement=exact), pin)
                with patch.object(bridge.subprocess, 'check_output', return_value=(
                        bridge.ENGINE_COMMIT if exact else bridge.EXACT_PLACEMENT_RESEARCH_ENGINE_COMMIT)+'\n'):
                    with self.assertRaisesRegex(ValueError, 'gridiron_engine_commit_mismatch'):
                        bridge._check_engine(Path(root), exact_legal_placement=exact)


    def test_contact_checkpoint_does_not_admit_passing_experiments_or_modified_checkout(self):
        from unittest.mock import patch
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as root:
            self.assertEqual(bridge.EXACT_PLACEMENT_CONTACT_ENGINE_COMMIT,
                             '80f0f54551ff4ad3bd57c27bcdf0af038b868049')
            for exact, pin in [(False, bridge.EXACT_PLACEMENT_CONTACT_ENGINE_COMMIT),
                               (True, 'ae6c8d401b5d7939f093b667bd773a35a8775023'),
                               (True, '86a4b22086849d72f4b57a814e620b5f3d0b0f3f')]:
                with patch.object(bridge.subprocess, 'check_output', return_value=pin+'\n'):
                    with self.assertRaisesRegex(ValueError, 'gridiron_engine_commit_mismatch'):
                        bridge._check_engine(Path(root), exact_legal_placement=exact)
            with patch.object(bridge.subprocess, 'check_output', side_effect=[
                    bridge.EXACT_PLACEMENT_CONTACT_ENGINE_COMMIT+'\n', ' M engine/autonomous-run.js']):
                with self.assertRaisesRegex(ValueError, 'gridiron_engine_modified'):
                    bridge._check_engine(Path(root), exact_legal_placement=True)

    def test_ordinary_exact_candidate_does_not_admit_quarantined_engine(self):
        from unittest.mock import patch
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as root:
            pin = bridge.ORDINARY_EXACT_CANDIDATE_ENGINE_COMMIT
            with patch.object(bridge.subprocess, 'check_output', side_effect=[pin+'\n', '']):
                self.assertEqual(bridge._check_engine(Path(root), exact_legal_placement=True,
                                 ordinary_exact_placement=True), pin)
            for rejected in (bridge.ENGINE_COMMIT, bridge.EXACT_PLACEMENT_RESEARCH_ENGINE_COMMIT,
                             bridge.EXACT_PLACEMENT_CONTACT_ENGINE_COMMIT):
                with patch.object(bridge.subprocess, 'check_output', return_value=rejected+'\n'):
                    with self.assertRaisesRegex(ValueError, 'gridiron_engine_commit_mismatch'):
                        bridge._check_engine(Path(root), exact_legal_placement=True,
                                             ordinary_exact_placement=True)
            with self.assertRaisesRegex(ValueError, 'ordinary_exact_candidate_requires_exact_placement'):
                bridge._check_engine(Path(root), ordinary_exact_placement=True)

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


    def test_exact_punt_and_missed_field_goal_restart(self):
        import ceg_contract_v3 as v3
        from test_ceg_contract_v3 import punt_record
        before=r.PossessionState('A','B',4,40.25,7.5)
        kick=v3.KickV3('punt','A','B',v3.FieldSpotV3(40,'kicking_team'),45,
                       'downed',possession_after='receiving_team',
                       dead_ball_spot=v3.FieldSpotV3(8,'kicking_team'))
        p=v4.from_extended(punt_record(kick),before,8.25)
        applied=rules.apply_exact_extended(before.as_mapping(),p)
        self.assertEqual(applied.state_after['yl'],91.75)
        self.assertEqual(applied.state_after['offense'],'B')
        with self.assertRaisesRegex(ValueError,'dead_ball_projection_mismatch'):
            v4.from_extended(punt_record(kick),before,9.25)
        fg=v3.KickV3('field_goal','A','B',v3.FieldSpotV3(40,'kicking_team'),57,
            'missed',possession_after='receiving_team',
            dead_ball_spot=v3.FieldSpotV3(0,'kicking_team'),
            receiving_restart_spot=v3.FieldSpotV3(53,'receiving_team'))
        base=v3.GeneratedPlayV3(contract=v3.CONTRACT_V3_VERSION,call=v2.PlayCallV2('field_goal'),
            event='field_goal_attempt',yards_gained=None,provenance=self.provenance,
            clock=v2.ClockV2(5),kick=fg,players=v2.PlayerRolesV2(kicker=v2.PlayerRoleV2.named('k')))
        p=v4.from_extended(base,before,None,52.75)
        applied=rules.apply_exact_extended(before.as_mapping(),p)
        self.assertEqual(applied.flags['field_goal_restart_yardline_100'],52.75)
        self.assertEqual(applied.terminal,'field_goal_attempt')

    def test_exact_interception_return(self):
        before=r.PossessionState('A','B',2,40.25,7.5)
        defender=v2.PlayerRoleV2.named('cb')
        base=v2.GeneratedPlayV2(contract=v2.CONTRACT_V2_VERSION,
            call=v2.PlayCallV2('dropback'),event='interception',yards_gained=10,
            provenance=self.provenance,clock=v2.ClockV2(3),
            players=v2.PlayerRolesV2(passer=v2.PlayerRoleV2.named('qb'),interceptor=defender),
            possession=v2.PossessionV2(team='defense',how='interception',
                turnover_spot_yardline_100=30,dead_ball_yardline_100=35,
                return_yards=5,returner=defender))
        p=v4.from_extended(base,before,35.125)
        applied=rules.apply_exact_extended(before.as_mapping(),p)
        self.assertEqual(applied.state_after,{'offense':'B','defense':'A','down':1,'yl':64.875,'togo':10})
        self.assertEqual(applied.flags['return_yards'],5)

    def test_exact_dpi_half_distance_and_decline(self):
        from dataclasses import replace
        before=r.PossessionState('A','B',4,1.5,1.5)
        penalty=v2.PenaltyV2(phase='live_ball',fouls=(v2.PenaltyFoulV2(
            'defensive_pass_interference','defense',0,foul_spot=0,
            player=v2.PlayerRoleV2.named('cb')),),disposition='accepted')
        base=v2.GeneratedPlayV2(contract=v2.CONTRACT_V2_VERSION,
            call=v2.PlayCallV2('dropback'),event='pass_incomplete',yards_gained=0,
            provenance=self.provenance,clock=v2.ClockV2(3),penalty=penalty,
            players=v2.PlayerRolesV2(passer=v2.PlayerRoleV2.named('qb')))
        p=v4.from_base(base,before,r.ScrimmageRuling(1.5))
        self.assertEqual(rules.apply_scrimmage_play(before.as_mapping(),p).state_after['yl'],.75)
        p=v4.from_base(replace(base,penalty=replace(penalty,disposition='declined')),before,r.ScrimmageRuling(1.5))
        result=rules.apply_scrimmage_play(before.as_mapping(),p)
        self.assertEqual(result.terminal,'turnover_on_downs')
        self.assertEqual(result.state_after['yl'],98.5)

    def test_live_dpi_fractional_enforcement_continues_to_next_engine_call(self):
        import autonomous_game as ag
        from event_expansion import EventExpansionSwitches
        for direction in (-1, 1):
            with self.subTest(direction=direction):
                source = object.__new__(ag.AutonomousGameExecution)
                source.exact_legal_placement = True
                source.research_play_policy = False
                source.event_manifest_sha256 = 'f' * 64
                source.seed = 17
                source.team_by_side = {'A': 'AAA', 'B': 'BBB'}
                source.coaching_profiles = {}
                source.coaching_quality = lambda *_args: 100
                source.event_switches = EventExpansionSwitches()
                source.snapshot = {
                    'schedule': {'game_id': 'dpi-fractional-fixture'},
                    'rosters': {
                        'home': {'players': [
                            {'gsis_id': 'qb', 'pos_abb': 'QB', 'team': 'AAA'},
                            {'gsis_id': 'wr', 'pos_abb': 'WR', 'team': 'AAA'}]},
                        'away': {'players': [
                            {'gsis_id': 'cb', 'pos_abb': 'CB', 'team': 'BBB'}]}}}
                state = {'offense': 'A', 'defense': 'B', 'down': 2, 'yl': 1, 'togo': 1}
                goal = 100 if direction == 1 else 0
                los = goal - direction
                call = {'play_id': 'dpi', 'seed': '1',
                        'situation': {'yardline_100': los},
                        'offense': {'team': 'AAA', 'lineup': {'QB': 'qb', 'WR1': 'wr'},
                                    'call': {'family': 'pass', 'concept': 'assigned'}},
                        'defense': {'team': 'BBB', 'lineup': {'LCB': 'cb'}}}
                result = {'schema_version': 'gridiron.autonomous-result.v1',
                          'result': {'event': 'incomplete', 'possession_team': 'AAA',
                                     'carrier_id': None, 'yards_gained': 1,
                                     'is_touchdown': False, 'turnover': False,
                                     'elapsed_seconds': 3, 'final_ball_spot': {'x_yards': goal}},
                          'participants': {'sackers': []},
                          'events': [{'type': 'snap'},
                                     {'type': 'throw', 'target_id': 'wr'},
                                     {'type': 'pass_interference', 'defender_id': 'cb',
                                      'receiver_id': 'wr', 'spot': {'x': goal, 'y': 17}},
                                     {'type': 'whistle', 'reason': 'incomplete',
                                      'ball_spot': {'x': goal, 'y': 17}}]}
                generated = source._map_scrimmage_result(
                    call, result, {}, {}, state, {'play_index': 1, 'direction': direction},
                    {'selection': 'pass'}, 'pass')
                self.assertIsInstance(generated['event_record'], v4.ExactScrimmageV4)
                self.assertEqual(generated['event_record'].yards_gained, 0)
                applied = source.apply_event(state, generated['event_record'])
                self.assertEqual(applied.state_after, {
                    'offense': 'A', 'defense': 'B', 'down': 1, 'yl': .5, 'togo': .5})
                self.assertFalse(applied.penalty_enforcement['play_counts'])
                self.assertIsNone(applied.terminal)
                self.assertEqual(bridge.exact_call_placement(applied.state_after, direction),
                    {'yardline_100': goal - .5 * direction, 'yards_to_go': .5,
                     'legal_placement_version': 'exact-legal-placement-v1'})

    def test_exact_mode_marks_integer_snaps_too(self):
        state={**r.new_series('A','B',20).as_mapping(),'exact_legal_placement':True}
        self.assertEqual(bridge.exact_call_placement(state,1)['legal_placement_version'],'exact-legal-placement-v1')


    def test_loose_fumble_has_no_phantom_recovery(self):
        from dataclasses import replace
        before=r.PossessionState('A','B',4,10,2)
        role=v2.PlayerRoleV2.named('rb')
        base=v2.GeneratedPlayV2(contract=v2.CONTRACT_V2_VERSION,call=v2.PlayCallV2('designed_run'),
            event='run',yards_gained=1,provenance=self.provenance,clock=v2.ClockV2(2),
            players=v2.PlayerRolesV2(rusher=role,fumbler=role),out_of_bounds=True)
        for d in (1,-1):
            x=lambda y:100-y if d==1 else y
            fact={'kind':'retained','impetus':'fumbler','release':{'x':x(9),'y':50},
                  'boundary':{'kind':'sideline','x':x(7),'y':53.333},
                  'legal_x_yards':x(9),'restart_yardline_100':None}
            p=v4.from_loose_fumble(base,before,fact,d)
            result=rules.apply_scrimmage_play(before.as_mapping(),p)
            self.assertEqual(result.terminal,'turnover_on_downs')
            self.assertEqual(result.state_after['yl'],91)
            self.assertTrue(result.flags['fumble'])
            self.assertFalse(result.flags.get('recoverer_id'))
            fact.update(kind='touchback',boundary={'kind':'end_line','x':x(-10),'y':20},
                        legal_x_yards=x(0),restart_yardline_100=80)
            p=v4.from_loose_fumble(base,before,fact,d)
            result=rules.apply_scrimmage_play(before.as_mapping(),p)
            self.assertEqual(result.state_after['yl'],80)
            self.assertEqual(result.flags['fumble_lost_team'],'A')
            self.assertFalse(result.flags.get('recoverer_id'))


    def test_dpi_before_interception_disposition_controls_transition(self):
        from dataclasses import replace
        before=r.PossessionState('A','B',4,40.25,7.5)
        cb=v2.PlayerRoleV2.named('cb')
        base=v2.GeneratedPlayV2(contract=v2.CONTRACT_V2_VERSION,
            call=v2.PlayCallV2('dropback'),event='interception',yards_gained=10,
            provenance=self.provenance,clock=v2.ClockV2(3),
            players=v2.PlayerRolesV2(passer=v2.PlayerRoleV2.named('qb'),interceptor=cb),
            possession=v2.PossessionV2(team='defense',how='interception',
                turnover_spot_yardline_100=30,dead_ball_yardline_100=35,return_yards=5,returner=cb),
            penalty=v2.PenaltyV2(phase='live_ball',fouls=(v2.PenaltyFoulV2(
                'defensive_pass_interference','defense',0,foul_spot=29.125,player=cb),),disposition='accepted'))
        p=v4.from_extended(base,before,35.125)
        applied=rules.apply_exact_extended(before.as_mapping(),p)
        self.assertEqual(applied.state_after,{'offense':'A','defense':'B','down':1,'yl':29.125,'togo':10})
        self.assertFalse(applied.flags['turnover'])
        self.assertFalse(applied.flags['possession_change'])
        self.assertFalse(applied.penalty_enforcement['play_counts'])
        p=v4.from_extended(replace(base,penalty=replace(base.penalty,disposition='declined')),before,35.125)
        applied=rules.apply_exact_extended(before.as_mapping(),p)
        self.assertEqual(applied.state_after['yl'],64.875)
        self.assertEqual(applied.terminal,'turnover')
