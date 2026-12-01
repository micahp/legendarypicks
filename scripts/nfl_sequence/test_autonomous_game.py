import sys
import random
import json
import os
import re
import tempfile
from types import SimpleNamespace
from contextlib import contextmanager
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import autonomous_game  # noqa: E402
import ceg_contract  # noqa: E402
import ceg_contract_v3  # noqa: E402
import event_expansion_rules  # noqa: E402
import gridiron_bridge  # noqa: E402
import game_state  # noqa: E402
import e1_drive  # noqa: E402
import game_stats  # noqa: E402
import roster_preflight  # noqa: E402
import v1_complete_roster  # noqa: E402
from event_expansion import EventExpansionSwitches  # noqa: E402


class ResearchPassBreadthTests(unittest.TestCase):
    def source(self):
        source = object.__new__(autonomous_game.AutonomousGameExecution)
        source.seed = 300001
        return source

    def test_research_selector_reproducible_and_reaches_all_concepts(self):
        source = self.source()
        draws = [source._choose_research_pass_concept(i) for i in range(256)]
        self.assertEqual(draws, [source._choose_research_pass_concept(i) for i in range(256)])
        self.assertEqual(set(draws), set(gridiron_bridge.RESEARCH_PASS_CONCEPTS))
        self.assertNotEqual(source._decision_seed(1, 'play_family'),
                            source._decision_seed(1, 'research_pass_concept_v1'))

    def test_flat_first_uses_existing_diagram_with_distinct_progression(self):
        call = {'offense': {'call': {'family': 'pass', 'concept': 'assigned', 'direction': 'right'}},
                'defense': {'call': {'coverage': 'cover_1'}}}
        assignments = {'offense': {'QB': {'read_order': ['WR2', 'WR3', 'WR1', 'RB']}},
                       'defense': {'LCB': {'kind': 'man', 'target_slot': 'WR1'}}}
        calls = []
        def request(op, **kwargs):
            calls.append((op, kwargs))
            return {'value': assignments}
        session = SimpleNamespace(request=request)
        with patch.object(gridiron_bridge, '_validate_coverage_assignments') as validate:
            gridiron_bridge.assign_research_pass(session, call, 'flat_first')
            validate.assert_called_once_with(call)
        self.assertEqual(calls, [('example_assignments',
                                  {'concept': 'slant_flat', 'coverage': 'man', 'direction': 'right'})])
        self.assertEqual(call['assignments']['offense']['QB']['read_order'], ['WR3', 'WR2', 'WR1', 'RB'])
        with self.assertRaises(ValueError):
            gridiron_bridge.assign_research_pass(session, call, 'not_a_concept')

    def test_game_event_source_selects_before_execution_and_keeps_legacy(self):
        from unittest.mock import Mock
        for exact, research in ((False, False), (True, False), (True, True)):
            source = self.source()
            source.exact_legal_placement = exact
            source.research_play_policy = research
            source.team_by_side = {'A': 'AAA', 'B': 'BBB'}
            source.snapshot_path = source.field = source.participation_sha256 = None
            source.profile_paths = source.playbook_manifest = None
            source.participation = Mock()
            source._choose_family = Mock(return_value='pass')
            source._rating_profile_path = Mock(return_value=None)
            source._choose_research_pass_concept = Mock(return_value='curls')
            source._map_scrimmage_result = Mock(return_value={'event': 'pass_complete'})
            call = {'offense': {'call': {'family': 'pass', 'concept': 'assigned', 'direction': 'right'}},
                    'defense': {'call': {'coverage': 'cover_1'}}}
            provenance = {}
            def attach(session, actual, concept):
                self.assertEqual(concept, 'curls')
                actual['assignments'] = {'diagram': concept}
            def execute(actual):
                self.assertEqual('assignments' in actual, research)
                return {'events': [{'type': 'snap'}]}, {}
            source.session = SimpleNamespace(play=execute)
            state = {'offense': 'A', 'down': 2, 'togo': 6, 'yl': 55}
            with patch.object(gridiron_bridge, 'build_call', return_value=(call, provenance)), \
                    patch.object(gridiron_bridge, 'assign_research_pass', side_effect=attach) as assign:
                source.event_source(state, {'play_index': 9, 'direction': 1})
                self.assertEqual(assign.call_count, int(research))
            source.participation.commit.assert_called_once()
            self.assertEqual('pass_concept_selection' in provenance, research)
            if research:
                self.assertEqual(provenance['pass_concept_selection']['selected_concept'], 'curls')
                note = source._map_scrimmage_result.call_args.args[6]
                self.assertEqual(note['pass_concept_selection'], provenance['pass_concept_selection'])


class AutonomousLaunchGate(unittest.TestCase):
    def test_unverified_snapshot_rejected_before_roster_or_engine_work(self):
        with patch.object(roster_preflight, 'check') as check:
            with self.assertRaisesRegex(ValueError, 'AUTONOMOUS_SNAPSHOT_UNVERIFIED'):
                autonomous_game.require_snapshot_for_launch({'evaluation': {'verified': False}})
            check.assert_not_called()

    def test_missing_special_teams_rating_rejected_before_engine(self):
        ratings = {name: 70 for name in autonomous_game.SPECIAL_TEAMS_RATING_KEYS}
        coverage = [f'c{i}' for i in range(10)]
        blockers = [f'b{i}' for i in range(10)]
        call = {'kind': 'punt', 'lineups': {'kicking': {'punter': 'p', 'coverage': coverage},
                                          'receiving': {'returner': 'r', 'blockers': blockers}},
                'player_profiles': {pid: {'ratings': dict(ratings)}
                                    for pid in ['p', 'r', *coverage, *blockers]}}
        autonomous_game.validate_special_teams_profiles(call)
        del call['player_profiles']['p']['ratings']['KPW']
        with self.assertRaisesRegex(ValueError, 'punt:p:KPW'):
            autonomous_game.validate_special_teams_profiles(call)

    def test_frozen_roster_resolution_must_match(self):
        snapshot = {'evaluation': {'verified': True}, 'roster_resolution': {'content_hash': 'old'}}
        with patch.object(roster_preflight, 'check', return_value=([], {'content_hash': 'new'})), \
                patch.object(roster_preflight, 'exclusions_applied', return_value=('exclusions', 'PASS', '')):
            with self.assertRaisesRegex(ValueError, 'ROSTER_RESOLUTION_MISSING_OR_MISMATCH'):
                autonomous_game.require_snapshot_for_launch(snapshot)
            snapshot['roster_resolution']['content_hash'] = 'new'
            self.assertEqual(autonomous_game.require_snapshot_for_launch(snapshot), {'content_hash': 'new'})


class AutonomousPassInterferenceTests(unittest.TestCase):
    def test_actor_attribution_uses_expected_roster_not_last_duplicate_row(self):
        source = object.__new__(autonomous_game.AutonomousGameExecution)
        source.team_by_side = {'A': 'AAA', 'B': 'BBB'}
        source.snapshot = {'rosters': {
            'home': {'players': [{'gsis_id': 'rb1', 'team': 'AAA', 'pos_abb': 'RB'}]},
            'away': {'players': [{'gsis_id': 'rb1', 'team': 'BBB', 'pos_abb': 'RB'}]}}}
        call = {'offense': {'lineup': {'QB': 'qb1', 'RB': 'rb1'}},
                'defense': {'lineup': {}}}
        result = {'result': {'carrier_id': 'rb1'}, 'participants': {}, 'events': []}
        part = source._participants(call, result, 'run', {'offense': 'A'})
        self.assertEqual((part['rusher_team'], part['rusher_side']), ('AAA', 'A'))
        result['result']['carrier_id'] = 'missing'
        with self.assertRaisesRegex(ValueError, 'gridiron_actor_not_on_expected_roster'):
            source._participants(call, result, 'run', {'offense': 'A'})

    def test_live_interference_becomes_a_spot_foul_before_scheduling_or_result_is_reused(self):
        source = object.__new__(autonomous_game.AutonomousGameExecution)
        source.event_manifest_sha256 = 'f' * 64
        source.team_by_side = {'A': 'AAA', 'B': 'BBB'}
        source.coaching_profiles = {}
        source.seed = 17
        source.snapshot = {
            'schedule': {'game_id': 'fixture', 'home_team': 'AAA', 'away_team': 'BBB'},
            'rosters': {
                'home': {'players': [
                    {'gsis_id': 'qb1', 'player_name': 'Quarterback', 'pos_abb': 'QB', 'team': 'AAA'},
                    {'gsis_id': 'wr1', 'player_name': 'Receiver', 'pos_abb': 'WR', 'team': 'AAA'},
                ]},
                'away': {'players': [
                    {'gsis_id': 'cb1', 'player_name': 'Defender', 'pos_abb': 'CB', 'team': 'BBB'},
                ]},
            },
        }
        call = {
            'play_id': 'fixture-pass', 'seed': '17',
            'offense': {'team': 'AAA', 'lineup': {'QB': 'qb1'},
                        'call': {'family': 'pass', 'concept': 'assigned'}},
            'defense': {'team': 'BBB', 'lineup': {}},
            'situation': {'yardline_100': 60},
        }
        result = {
            'schema_version': 'gridiron.autonomous-pass.v1',
            'result': {'yards_gained': 8, 'elapsed_seconds': 2.4,
                       'final_ball_spot': {'x_yards': 68}, 'event': 'incomplete',
                       'turnover': False, 'is_touchdown': False, 'carrier_id': None},
            'events': [
                {'type': 'throw', 'target_id': 'wr1'},
                {'type': 'pass_interference', 'defender_id': 'cb1', 'receiver_id': 'wr1',
                 'spot': {'x': 68, 'y': 17}},
            ],
            'participants': {'sackers': []},
        }
        for direction, los_x, foul_x in ((1, 60, 68), (-1, 40, 32)):
            with self.subTest(direction=direction):
                call['situation']['yardline_100'] = los_x
                result['result']['final_ball_spot']['x_yards'] = foul_x
                result['events'][1]['spot']['x'] = foul_x
                generated = source._map_scrimmage_result(
                    call, result, {}, {},
                    {'offense': 'A', 'defense': 'B', 'down': 2, 'togo': 7, 'yl': 40},
                    {'play_index': 1, 'direction': direction}, {'selection': 'pass'}, 'pass')

                self.assertEqual(generated['event'], 'pass_incomplete')
                self.assertEqual(generated['row']['yards_gained'], 0)
                self.assertEqual(generated['row']['participants']['penalty_offender_id'], 'cb1')
                foul = generated['event_record'].penalty.fouls[0]
                self.assertEqual((foul.penalty_type, foul.team, foul.yards_assessed, foul.foul_spot),
                                 ('defensive_pass_interference', 'defense', 0, 32))
                applied = event_expansion_rules.apply_scrimmage_play(
                    {'offense': 'A', 'defense': 'B', 'down': 2, 'togo': 7, 'yl': 40},
                    generated['event_record'], switches=EventExpansionSwitches())
                self.assertEqual(applied.state_after,
                                 {'offense': 'A', 'defense': 'B', 'down': 1, 'togo': 10, 'yl': 32})
                self.assertTrue(applied.flags['penalty'])


class AutonomousTimeoutRulesTests(unittest.TestCase):
    def test_possession_change_does_not_call_a_redundant_team_timeout(self):
        model = object.__new__(autonomous_game.AutonomousTimeoutDecisions)
        model.execution = SimpleNamespace(
            coaching_quality=lambda *_args: 99,
            _decision_seed=lambda *_args: 1)
        model.left = {'A': 3, 'B': 3}
        model.points = {'A': 0, 'B': 7}
        caller, record = model.decide(
            None,
            {'offense': 'A', 'quarter': 4, 'clock': 80},
            {'offense': 'B', 'defense': 'A', 'down': 1},
            None, 'interception', {'clock_stopped': False, 'out_of_bounds': False})
        self.assertIsNone(caller)
        self.assertEqual(record['decision'], 'possession_change_already_stops_clock')
        self.assertEqual(model.left, {'A': 3, 'B': 3})


class AutonomousPossessionHistoryTests(unittest.TestCase):
    def test_retained_fumble_can_be_advanced_into_offensive_touchdown(self):
        source = object.__new__(autonomous_game.AutonomousGameExecution)
        source.event_manifest_sha256 = 'f' * 64
        call = {
            'play_id': 'retained-fumble-touchdown', 'seed': '300030',
            'offense': {'team': 'BUF', 'lineup': {'QB': 'qb1', 'RB': 'runner'},
                        'call': {'family': 'run', 'concept': 'inside_zone'}},
        }
        fumble = {
            'fumbler_id': 'runner', 'recoverer_id': 'runner',
            'recovery_side': 'O', 'recovery_team': 'BUF',
            'fumble_spot': {'x': 48.57174030855444},
            'recovery_spot': {'x': 48.88268809455996},
            'dead_ball_spot': {'x': 0}, 'return_yards': 49,
            'return_displacement_yards': 48.88268809455996,
        }
        result = {
            'schema_version': 'gridiron.autonomous-result.v1',
            'result': {'event': 'touchdown', 'possession_team': 'BUF',
                       'carrier_id': 'runner', 'yards_gained': 49,
                       'is_touchdown': True, 'turnover': False,
                       'elapsed_seconds': 12.5, 'fumble': fumble},
            'participants': {'sackers': []}, 'events': [],
        }
        state = {'offense': 'A', 'defense': 'B', 'down': 2, 'togo': 11, 'yl': 49}

        generated = source._ceg_play(
            call, result, 'run', 0, state, -1, 49, 0, 'touchdown', None, None, None)

        self.assertEqual(generated.scoring, ceg_contract.ScoringV2('touchdown', 'offense'))
        self.assertEqual(generated.yards_gained, 0)  # rushing gain ends at the fumble spot
        applied = event_expansion_rules.apply_scrimmage_play(state, generated)
        self.assertEqual(applied.terminal, 'touchdown')
        self.assertEqual(applied.scoring_team, 'A')
        self.assertEqual(applied.flags['fumble_return_yards'], 49)

    def test_interception_at_goal_line_requires_explicit_touchdown_fact(self):
        source = object.__new__(autonomous_game.AutonomousGameExecution)
        source.event_manifest_sha256 = 'f' * 64
        call = {
            'play_id': 'interception-return-touchdown', 'seed': 'fixture',
            'offense': {'team': 'AAA', 'lineup': {'QB': 'qb1'},
                        'call': {'family': 'pass', 'concept': 'four_verticals'}},
        }
        result = {
            'schema_version': 'gridiron.autonomous-result.v1',
            'result': {'event': 'interception', 'possession_team': 'BBB',
                       'carrier_id': 'defender', 'yards_gained': 0,
                       'is_touchdown': False, 'turnover': True,
                       'elapsed_seconds': 3, 'fumble': None},
            'participants': {'interceptor': 'defender', 'sackers': []}, 'events': [],
        }
        state = {'offense': 'A', 'defense': 'B', 'down': 1, 'togo': 10, 'yl': 50}

        with self.assertRaisesRegex(ValueError, 'gridiron_interception_goal_line_needs_touchdown'):
            source._ceg_play(
                call, result, 'interception', 0, state, 1, 50, 0, 'tackle',
                {'at': {'x': 50}}, None, None)

    def test_defensive_fumble_recovered_in_opponent_end_zone_scores_from_dead_ball_fact(self):
        source = object.__new__(autonomous_game.AutonomousGameExecution)
        source.event_manifest_sha256 = 'f' * 64
        call = {
            'play_id': 'defensive-fumble-return-touchdown', 'seed': '300029',
            'offense': {'team': 'AAA', 'lineup': {'QB': 'qb1', 'RB': 'fumbler'},
                        'call': {'family': 'run', 'concept': 'inside_zone'}},
        }
        result = {
            'schema_version': 'gridiron.autonomous-result.v1',
            'result': {'event': 'tackle', 'possession_team': 'BBB',
                       'carrier_id': 'defender', 'yards_gained': -2,
                       'is_touchdown': False, 'turnover': True,
                       'elapsed_seconds': 2, 'fumble': None},
            'participants': {'sackers': []}, 'events': [],
        }
        state = {'offense': 'A', 'defense': 'B', 'down': 1, 'togo': 5, 'yl': 95}

        for direction, recovery_x, dead_x in ((1, 3, 0), (-1, 97, 100)):
            with self.subTest(direction=direction):
                result['result']['fumble'] = {
                    'fumbler_id': 'fumbler', 'recoverer_id': 'defender',
                    'recovery_side': 'D', 'recovery_team': 'BBB',
                    'fumble_spot': {'x': recovery_x},
                    'recovery_spot': {'x': recovery_x},
                    'dead_ball_spot': {'x': dead_x}, 'return_yards': 3,
                    'return_displacement_yards': 3,
                }
                generated = source._ceg_play(
                    call, result, 'run', -2, state, direction, 5, dead_x,
                    'tackle', None, None, None)

                self.assertEqual(generated.scoring,
                                 ceg_contract.ScoringV2('touchdown', 'defense'))
                applied = event_expansion_rules.apply_scrimmage_play(state, generated)
                self.assertEqual(applied.terminal, 'touchdown')
                self.assertEqual(applied.scoring_team, 'B')
                self.assertTrue(applied.flags['return_touchdown'])

    def test_defensive_fumble_return_uses_endpoint_yards_after_raw_coordinate_check(self):
        source = object.__new__(autonomous_game.AutonomousGameExecution)
        source.event_manifest_sha256 = 'f' * 64
        call = {
            'play_id': 'fumble-return-endpoint-quantization', 'seed': '300015',
            'offense': {'team': 'GB', 'lineup': {'QB': 'qb1', 'RB': 'fumbler'},
                        'call': {'family': 'run', 'concept': 'inside_zone'}},
        }
        fumble = {
            'fumbler_id': 'fumbler', 'recoverer_id': 'recoverer',
            'recovery_side': 'D', 'recovery_team': 'LAR',
            'fumble_spot': {'x': 32.298354409535946, 'y': 27.634532709169928},
            'recovery_spot': {'x': 32.528160532074864, 'y': 27.18059331740051},
            'dead_ball_spot': {'x': 35.25672075085281, 'y': 27.444130240879},
            'return_yards': 2,
            'return_displacement_yards': 2.728560218777943,
        }
        result = {
            'schema_version': 'gridiron.autonomous-result.v1',
            'result': {'event': 'tackle', 'possession_team': 'LAR', 'carrier_id': 'recoverer',
                       'yards_gained': -3.257, 'is_touchdown': False, 'turnover': True,
                       'elapsed_seconds': 3.867, 'fumble': fumble},
            'participants': {'sackers': []}, 'events': [],
        }
        state = {'offense': 'B', 'defense': 'A', 'down': 3, 'togo': 12, 'yl': 32}

        generated = source._ceg_play(
            call, result, 'run', -3, state, -1, 32, 35.25672075085281, 'tackle',
            None, None, None)

        self.assertEqual(generated.possession.recovery_spot_yardline_100, 33)
        self.assertEqual(generated.possession.dead_ball_yardline_100, 35)
        self.assertEqual(generated.possession.return_yards, 2)
        applied = event_expansion_rules.apply_scrimmage_play(
            state, generated, switches=EventExpansionSwitches())
        self.assertEqual(applied.state_after['offense'], 'A')
        self.assertEqual(applied.flags['return_yards'], 2)

        result['result']['fumble'] = {**fumble, 'return_displacement_yards': 2.4}
        with self.assertRaisesRegex(ValueError, 'gridiron_fumble_return_yards_disagree_with_raw_endpoints'):
            source._ceg_play(
                call, result, 'run', -3, state, -1, 32, 35.25672075085281, 'tackle',
                None, None, None)
        result['result']['fumble'] = {**fumble, 'return_yards': 3}
        with self.assertRaisesRegex(ValueError,
                                    'gridiron_fumble_statistical_return_yards_disagree_with_rounded_spots'):
            source._ceg_play(
                call, result, 'run', -3, state, -1, 32, 35.25672075085281, 'tackle',
                None, None, None)

    def test_retained_fumble_adapter_matches_kept_possession_contract(self):
        source = object.__new__(autonomous_game.AutonomousGameExecution)
        source.event_manifest_sha256 = 'f' * 64
        source.team_by_side = {'A': 'AAA', 'B': 'BBB'}
        source.snapshot = {'rosters': {
            'home': {'players': [{'gsis_id': 'rb1', 'team': 'AAA', 'pos_abb': 'RB'}]},
            'away': {'players': []}}}
        call = {'play_id': 'retained-fumble', 'seed': '1',
                'offense': {'team': 'AAA', 'lineup': {'QB': 'qb1', 'RB': 'rb1'},
                            'call': {'family': 'run', 'concept': 'inside_zone'}}}
        fumble = {'fumbler_id': 'rb1', 'recoverer_id': 'rb1', 'recovery_side': 'O',
                  'recovery_team': 'AAA', 'fumble_spot': {'x': 62},
                  'recovery_spot': {'x': 63}, 'dead_ball_spot': {'x': 65},
                  'return_yards': 2, 'return_displacement_yards': 2}
        result = {'schema_version': 'gridiron.autonomous-result.v1',
                  'result': {'event': 'tackle', 'possession_team': 'AAA', 'carrier_id': 'rb1',
                             'yards_gained': 5, 'is_touchdown': False, 'turnover': False,
                             'elapsed_seconds': 3, 'fumble': fumble},
                  'participants': {'sackers': []}, 'events': []}
        state = {'offense': 'A', 'defense': 'B', 'down': 2, 'togo': 7, 'yl': 40}
        generated = source._ceg_play(call, result, 'run', 2, state, 1, 60, 65,
                                     'tackle', None, None, None)
        self.assertEqual(generated.possession.how, 'kept')
        self.assertIsNone(generated.possession.return_yards)
        self.assertEqual(generated.players.returner.player_id, 'rb1')
        applied = event_expansion_rules.apply_scrimmage_play(state, generated)
        self.assertEqual(applied.state_after['yl'], 35)
        self.assertEqual(applied.flags['fumble_recovery_team'], 'A')
        self.assertEqual(source._participants(call, result, 'run', state)['returner_side'], 'A')

    def test_live_boundary_projection_keeps_interior_tackles_and_fumble_geometry(self):
        # Both field directions; the old floor-of-displacement turns a tackle
        # inside the one-yard line into a safety, and end-zone fumbles can
        # produce a statistical gain outside the field.
        for direction in (-1, 1):
            for fumble_y in (None, 99.75, 100.25):
                with self.subTest(direction=direction, fumble_y=fumble_y):
                    source = object.__new__(autonomous_game.AutonomousGameExecution)
                    source.event_manifest_sha256 = 'f' * 64
                    source.team_by_side = {'A': 'MIN', 'B': 'SF'}
                    source.snapshot = {'schedule': {'game_id': 'boundary-fixture'}}
                    source._participants = lambda *_args: {}
                    source.event_switches = EventExpansionSwitches()
                    state = {'offense': 'A', 'defense': 'B', 'down': 1, 'togo': 10, 'yl': 99}
                    x = lambda y: 100-y if direction == 1 else y
                    los = x(99)
                    dead_y = 99.75 if fumble_y is None else 98
                    final = x(dead_y)
                    fumble = None if fumble_y is None else {
                        'fumbler_id': 'rb', 'recoverer_id': 'rb', 'returner_id': 'rb',
                        'recovery_side': 'O', 'recovery_team': 'MIN',
                        'fumble_spot': {'x': x(fumble_y)},
                        'recovery_spot': {'x': x(99)},
                        'dead_ball_spot': {'x': final},
                        'return_yards': 1, 'return_displacement_yards': 1,
                    }
                    call = {'play_id': 'boundary', 'seed': '1',
                            'offense': {'team': 'MIN', 'lineup': {'QB': 'qb', 'RB': 'rb'},
                                        'call': {'family': 'run', 'concept': 'inside_zone'}},
                            'situation': {'yardline_100': los}}
                    result = {'schema_version': 'gridiron.autonomous-result.v1',
                              'result': {'event': 'tackle', 'possession_team': 'MIN',
                                         'carrier_id': 'rb', 'yards_gained': (final-los)*direction,
                                         'is_touchdown': False, 'turnover': False,
                                         'elapsed_seconds': 3, 'final_ball_spot': {'x_yards': final},
                                         'fumble': fumble},
                              'participants': {'sackers': []}, 'events': []}
                    generated = source._map_scrimmage_result(
                        call, result, {}, {}, state, {'play_index': 1, 'direction': direction},
                        {'selection': 'run'}, 'run')
                    record = generated['event_record']
                    self.assertEqual(record.yards_gained, -1 if fumble_y == 100.25 else 0)
                    applied = source.apply_event(state, record)
                    self.assertIsNone(applied.terminal)
                    self.assertEqual(applied.state_after['yl'], 99 if fumble is None else 98)
                    self.assertFalse(applied.flags['safety'])

    def test_dead_ball_in_established_offense_end_zone_reaches_authoritative_safety(self):
        for direction in (-1, 1):
            for exact in (False, True):
                with self.subTest(direction=direction, exact=exact):
                    source = object.__new__(autonomous_game.AutonomousGameExecution)
                    source.event_manifest_sha256 = 'f' * 64
                    source.exact_legal_placement = exact
                    source.team_by_side = {'A': 'MIN', 'B': 'SF'}
                    source.snapshot = {'schedule': {'game_id': 'held-end-zone'}}
                    source._participants = lambda *_args: {}
                    source.event_switches = EventExpansionSwitches()
                    state = {'offense': 'A', 'defense': 'B', 'down': 1, 'togo': 10, 'yl': 97}
                    x = lambda y: 100-y if direction == 1 else y
                    los, raw = x(97), x(100.4)
                    call = {'play_id': 'safety', 'seed': '1',
                            'offense': {'team': 'MIN', 'lineup': {'QB': 'qb', 'RB': 'rb'},
                                        'call': {'family': 'run', 'concept': 'inside_zone'}},
                            'situation': {'yardline_100': los}}
                    result = {'schema_version': 'gridiron.autonomous-result.v1',
                              'result': {'event': 'out_of_bounds', 'possession_team': 'MIN',
                                         'carrier_id': 'rb', 'yards_gained': (raw-los)*direction,
                                         'is_touchdown': False, 'turnover': False,
                                         'elapsed_seconds': 3, 'final_ball_spot': {'x_yards': raw}},
                              'participants': {'sackers': []},
                              'events': [{'type': 'snap'},
                                         {'type': 'handoff', 'from': 'qb', 'to': 'rb'},
                                         {'type': 'whistle', 'reason': 'out_of_bounds',
                                          'ball_spot': {'x': raw, 'y': 0}}]}
                    generated = source._map_scrimmage_result(
                        call, result, {}, {}, state, {'play_index': 1, 'direction': direction},
                        {'selection': 'run'}, 'run')
                    record = generated['event_record']
                    self.assertEqual(record.yards_gained, -3)
                    self.assertEqual(record.scoring.kind, 'safety')
                    applied = source.apply_event(state, record)
                    self.assertEqual(applied.terminal, 'safety')
                    self.assertEqual(applied.scoring_team, 'B')
                    self.assertIsNone(applied.state_after)
                    self.assertTrue(applied.flags['safety'])
                    self.assertEqual(result['result']['event'], 'out_of_bounds')
                    self.assertEqual(result['result']['final_ball_spot']['x_yards'], raw)
                    result['result']['possession_team'] = 'SF'
                    with self.assertRaisesRegex(ValueError, 'needs_established_offense_possession'):
                        source._map_scrimmage_result(
                            call, result, {}, {}, state, {'play_index': 1, 'direction': direction},
                            {'selection': 'run'}, 'run')

    def test_gridiron_field_spot_rounding_matches_javascript_at_half_yards(self):
        for value, expected in ((32.499999, 32), (32.5, 33), (32.500001, 33), (0.5, 1), (99.5, 100)):
            with self.subTest(value=value):
                self.assertEqual(autonomous_game._gridiron_yardline_round(value, 'test'), expected)

    def test_pass_interference_endzone_geometry_maps_to_legal_rule_spot(self):
        for direction, x, expected in ((1, 100.4, 0), (1, -0.2, 100),
                                       (-1, -0.2, 0), (-1, 100.4, 100)):
            with self.subTest(direction=direction, x=x):
                self.assertEqual(
                    autonomous_game._pass_interference_foul_spot_yardline100(x, direction), expected)
        with self.assertRaisesRegex(ValueError, 'gridiron_pass_interference_spot_invalid'):
            autonomous_game._pass_interference_foul_spot_yardline100(float('nan'), 1)

    def test_rejected_transition_preserves_exact_generated_play_inputs(self):
        source = object.__new__(autonomous_game.AutonomousGameExecution)
        source.event_switches = EventExpansionSwitches()
        source.last_generated_play = {'call': {'seed': 'exact-seed', 'concept': 'assigned'}}
        provenance = ceg_contract.ProvenanceV2('test', '1', 'a' * 64)
        generated = ceg_contract.GeneratedPlayV2(
            contract=ceg_contract.CONTRACT_V2_VERSION,
            call=ceg_contract.PlayCallV2('designed_run'), event='run', yards_gained=0,
            provenance=provenance, clock=ceg_contract.ClockV2(1))
        state = {'quarter': 4, 'clock': 846, 'offense': 'A', 'yl': 3, 'down': 1, 'togo': 3}
        with patch.object(event_expansion_rules, 'apply_scrimmage_play',
                          side_effect=ceg_contract.ContractViolationV2('fixture_rejection')):
            with self.assertRaisesRegex(ceg_contract.ContractViolationV2, 'fixture_rejection'):
                source.apply_event(state, generated)
        self.assertEqual(source.last_failed_transition['call'], source.last_generated_play['call'])
        self.assertEqual(source.last_failed_transition['state'], state)
        self.assertEqual(source.last_failed_transition['error'], 'fixture_rejection')
        self.assertEqual(source.last_failed_transition['event_record']['event'], 'run')

    def test_v2_goal_line_gain_requires_the_offensive_team_to_score(self):
        state = {'down': 1, 'togo': 3, 'yl': 3}
        event = ceg_contract.GeneratedPlayV2(
            contract=ceg_contract.CONTRACT_V2_VERSION,
            call=ceg_contract.PlayCallV2('designed_run'), event='run', yards_gained=3,
            provenance=ceg_contract.ProvenanceV2('test', '1', 'b' * 64),
            clock=ceg_contract.ClockV2(1),
            players=ceg_contract.PlayerRolesV2(rusher=ceg_contract.PlayerRoleV2.named('rb')))
        with self.assertRaisesRegex(ceg_contract.ContractViolationV2,
                                    'goal_line_gain_needs_offensive_touchdown_fact'):
            ceg_contract.validate_v2(state, event)

    def test_fumble_endpoint_stats_cover_both_directions_and_recovery_teams(self):
        source = object.__new__(autonomous_game.AutonomousGameExecution)
        source.event_manifest_sha256 = 'f' * 64
        source.team_by_side = {'A': 'GB', 'B': 'LAR'}
        call = {'play_id': 'fumble-rounding-directions', 'seed': '300015',
                'offense': {'team': 'GB', 'lineup': {'QB': 'qb1'},
                            'call': {'family': 'run', 'concept': 'inside_zone'}}}
        coords = {'fumbler_id': 'fumbler', 'recoverer_id': 'recoverer', 'returner_id': 'recoverer',
                  'recovery_team': 'GB'}
        result = {'schema_version': 'gridiron.autonomous-result.v1',
                  'result': {'event': 'tackle', 'possession_team': 'GB', 'carrier_id': 'recoverer',
                             'yards_gained': 0, 'is_touchdown': False, 'turnover': False,
                             'elapsed_seconds': 1, 'fumble': {}},
                  'participants': {'sackers': []}, 'events': []}
        for direction in (-1, 1):
            for recovery_side in ('O', 'D'):
                with self.subTest(direction=direction, recovery_side=recovery_side):
                    source.snapshot = {'rosters': {
                        'home': {'players': [{'gsis_id': 'fumbler', 'team': 'GB', 'pos_abb': 'RB'}]
                                 + ([{'gsis_id': 'recoverer', 'team': 'GB', 'pos_abb': 'RB'}]
                                    if recovery_side == 'O' else [])},
                        'away': {'players': ([{'gsis_id': 'recoverer', 'team': 'LAR', 'pos_abb': 'LB'}]
                                             if recovery_side == 'D' else [])}}}
                    dead_x = 39.5 if direction == 1 else 41.5
                    row = {**coords, 'recovery_side': recovery_side,
                           'recovery_team': 'GB' if recovery_side == 'O' else 'LAR',
                           'fumble_spot': {'x': 40.5, 'y': 26.5},
                           'recovery_spot': {'x': 40.5, 'y': 26.5},
                           'dead_ball_spot': {'x': dead_x, 'y': 26.5}}
                    row['return_yards'] = -1 if recovery_side == 'O' else 1
                    # Continuous geometry follows the carrier's advance direction;
                    # statistical yards use rounded endpoints in the offense frame.
                    row['return_displacement_yards'] = (dead_x - 40.5) * (
                        direction if recovery_side == 'O' else -direction)
                    result['result']['fumble'] = row
                    state = {'offense': 'A', 'defense': 'B', 'down': 2, 'togo': 7, 'yl': 40}
                    generated = source._ceg_play(
                        call, result, 'run', 0, state, direction, 40, dead_x, 'tackle',
                        None, None, None)
                    self.assertEqual(generated.possession.recovery_spot_yardline_100,
                                     autonomous_game._gridiron_yardline_round(
                                         100 - 40.5 if direction == 1 else 40.5, 'test'))
                    self.assertEqual(generated.possession.dead_ball_yardline_100,
                                     autonomous_game._gridiron_yardline_round(
                                         100 - dead_x if direction == 1 else dead_x, 'test'))
                    self.assertEqual(generated.possession.return_yards,
                                     None if recovery_side == 'O' else 1)
                    applied = event_expansion_rules.apply_scrimmage_play(state, generated)
                    self.assertEqual(applied.flags['fumble_return_yards'],
                                     -1 if recovery_side == 'O' else 1)
                    self.assertTrue(applied.flags['fumble'])
                    start = {**state, 'quarter': 4, 'clock': 1, 'dir': direction}
                    participants = source._participants(call, result, 'run', state)
                    def produce(_state, _context):
                        return {'event': 'run', 'event_record': generated,
                                'clock_runoff_seconds': 1,
                                'row': {'game_id': 'fixture', 'play_id': 1, 'play_type': 'run',
                                        'yards_gained': 0, 'live_elapsed_seconds': 1,
                                        'dead_ball_seconds': 0, 'clock_stopped': False,
                                        'participants': participants}}
                    plays, terminal = e1_drive.simulate(start, 1, {}, 'fumble-stat',
                        event_source=produce, event_applier=event_expansion_rules.apply_scrimmage_play)
                    self.assertIsNotNone(plays, terminal)
                    self.assertTrue(plays[0]['outcome']['fumble'])
                    self.assertEqual(plays[0]['outcome']['fumble_return_yards'],
                                     -1 if recovery_side == 'O' else 1)
                    drive = {'offense_team': 'A', 'quarter_start': 4, 'clock_start': 1,
                             'end_quarter': 4, 'end_clock': 0, 'terminal': terminal,
                             'field_goal_made': None, 'plays': plays}
                    stats = game_stats.compute([drive], {'A': 0, 'B': 0})
                    lines = {line['player_id']: line for line in stats['player']}
                    self.assertEqual(lines['fumbler']['miscellaneous']['fumbles'], 1)
                    self.assertEqual(lines['recoverer']['miscellaneous']['fumble_return_yards'],
                                     -1 if recovery_side == 'O' else 1)
                    teams = stats['team']
                    self.assertEqual(teams['A']['fumbles'], 1)
                    self.assertEqual(teams['A'].get('fumbles_lost', 0), int(recovery_side == 'D'))
                    recovery_team = 'A' if recovery_side == 'O' else 'B'
                    self.assertEqual(teams[recovery_team]['fumble_return_yards'],
                                     -1 if recovery_side == 'O' else 1)

    def test_interception_return_fumble_recovered_by_original_offense_maps_by_history(self):
        source = object.__new__(autonomous_game.AutonomousGameExecution)
        source.event_manifest_sha256 = 'f' * 64
        source.team_by_side = {'A': 'AAA', 'B': 'BBB'}
        source.event_switches = EventExpansionSwitches()
        source.snapshot = {
            'schedule': {'game_id': 'fixture', 'home_team': 'AAA', 'away_team': 'BBB'},
            'rosters': {
                'home': {'players': [
                    {'gsis_id': 'qb1', 'player_name': 'Quarterback', 'pos_abb': 'QB', 'team': 'AAA'},
                    {'gsis_id': 'wr1', 'player_name': 'Receiver', 'pos_abb': 'WR', 'team': 'AAA'},
                    {'gsis_id': 'ol1', 'player_name': 'Center', 'pos_abb': 'C', 'team': 'AAA'},
                ]},
                'away': {'players': [
                    {'gsis_id': 'db1', 'player_name': 'Defender', 'pos_abb': 'CB', 'team': 'BBB'},
                ]},
            },
        }
        call = {
            'play_id': 'interception-return-offense-recovery', 'seed': '19',
            'offense': {'team': 'AAA', 'lineup': {'QB': 'qb1'},
                        'call': {'family': 'pass', 'concept': 'assigned'}},
            'situation': {'yardline_100': 40},
        }
        result = {
            'schema_version': 'gridiron.autonomous-result.v1',
            'result': {'event': 'tackle', 'possession_team': 'AAA', 'carrier_id': 'ol1',
                       'yards_gained': 10, 'is_touchdown': False, 'turnover': False,
                       'final_ball_spot': {'x_yards': 50, 'y_yards': 20}, 'elapsed_seconds': 6,
                       'fumble': {'fumbler_id': 'db1', 'fumble_spot': {'x': 47, 'y': 20},
                                  'recovery_team': 'AAA', 'recovery_side': 'O',
                                  'recoverer_id': 'ol1', 'recovery_spot': {'x': 48, 'y': 20},
                                  'returner_id': 'ol1', 'dead_ball_spot': {'x': 50, 'y': 20},
                                  'return_yards': 2, 'return_displacement_yards': 2}},
            'events': [
                {'type': 'throw', 'target_id': 'wr1'},
                {'type': 'interception', 'player_id': 'db1', 'at': {'x': 45, 'y': 20}},
                {'type': 'fumble', 'fumbler_id': 'db1', 'fumble_spot': {'x': 47, 'y': 20}},
                {'type': 'fumble_recovery', 'fumbler_id': 'db1', 'recoverer_id': 'ol1',
                 'team': 'O', 'recovery_team': 'AAA', 'recovery_spot': {'x': 48, 'y': 20}},
            ],
            'participants': {'interceptor': 'db1', 'sackers': []},
        }
        state = {'offense': 'A', 'defense': 'B', 'down': 2, 'togo': 7, 'yl': 60}
        generated = source._map_scrimmage_result(
            call, result, {'execution_time_ms': 1}, {}, state,
            {'play_index': 8, 'direction': 1}, {'selection': 'pass'}, 'pass')

        self.assertEqual(generated['execution']['classification'], {
            'original_offensive_action': {'family': 'pass', 'concept': 'assigned'},
            'snap_event': 'interception',
            'possession_history': [
                {'type': 'interception', 'player_id': 'db1', 'at': {'x': 45, 'y': 20}},
                {'type': 'fumble', 'fumbler_id': 'db1', 'fumble_spot': {'x': 47, 'y': 20}},
                {'type': 'fumble_recovery', 'fumbler_id': 'db1', 'recoverer_id': 'ol1',
                 'team': 'O', 'recovery_team': 'AAA', 'recovery_spot': {'x': 48, 'y': 20}},
            ],
            'final_possession_team': 'AAA', 'scoring': None, 'dead_ball_reason': 'tackle',
        })
        self.assertIsInstance(generated['event_record'], ceg_contract_v3.GeneratedPlayV3)
        applied = source.apply_event(state, generated['event_record'])
        self.assertEqual(applied.state_after, {'offense': 'A', 'defense': 'B', 'down': 1, 'togo': 10, 'yl': 50})
        self.assertTrue(applied.flags['interception'])
        self.assertFalse(applied.flags['possession_change'])
        self.assertEqual(generated['event_record'].possession.returner.player_id, 'ol1')
        self.assertEqual(generated['event_record'].turnover_chain.post_recovery_return_yards, 2)


class AutonomousTryExecutionTests(unittest.TestCase):
    def test_live_extra_point_uses_named_opponent_and_does_not_raise(self):
        source = object.__new__(autonomous_game.AutonomousGameExecution)
        source.current_team = 'A'
        source.team_by_side = {'A': 'AAA', 'B': 'BBB'}
        source.teams = ('AAA', 'BBB')
        source.play_index = 1
        source.coaching_profiles = {}
        source._decision_seed = lambda *_args: 1
        source._execute_live_special_teams = lambda *args: {
            'participants': {'kicker_name': 'Named Kicker'},
            'execution': {'call': {'lineups': {'kicking': {'kicker': 'AAA-K'}}},
                          'result': {'result': {'result': 'made'}}},
        }

        class FixedRandom:
            def __init__(self, *_args):
                pass

            def random(self):
                return 0.99

        with patch.object(autonomous_game.random, 'Random', FixedRandom):
            points, record, blocker = source.try_after_touchdown(
                {'margin': 7, 'quarter': 1, 'clock': 600, 'offense_direction': 1, 'scoring_team': 'A'})

        self.assertEqual((points, record['kind'], blocker), (1, 'extra_point', None))

    def test_two_point_branch_reads_participants_from_generated_row(self):
        source = object.__new__(autonomous_game.AutonomousGameExecution)
        source.current_team = 'A'
        source.team_by_side = {'A': 'AAA', 'B': 'BBB'}
        source.teams = ('AAA', 'BBB')
        source.play_index = 4
        source.coaching_profiles = {'BBB': {'two_point_tendency': 1.0}}
        source.coaching_quality = lambda *_args: 1
        source._decision_seed = lambda *_args: 11
        source._choose_family = lambda *_args: 'run'
        from unittest.mock import Mock
        source.participation = Mock()
        source.snapshot_path = 'fixture-snapshot.json'
        source.field = object()
        source.participation_sha256 = 'a' * 64
        source.profile_paths = {}
        source.playbook_manifest = 'fixture-playbook-manifest.json'
        source._rating_profile_path = lambda: 'fixture-ratings.json'
        source.session = SimpleNamespace(play=lambda _call: ({'live': 'result', 'events': [{'type': 'snap'}]}, {'elapsed': 1}))
        participants = {'rusher_id': 'AAA-RB', 'receiver_id': None, 'passer_id': None}
        generated = {'row': {'participants': participants}, 'execution': {'trace': 'live'},
                     'event_record': object()}
        source._map_scrimmage_result = lambda *_args: generated
        source.apply_event = lambda *_args: SimpleNamespace(terminal='touchdown', scoring_team='B')
        observed = {}

        def build_call(*_args, **kwargs):
            observed.update(kwargs['state'])
            observed['direction'] = kwargs['state']['offense_direction']
            self.assertIs(kwargs['prepared_participation'], source.participation.prepare.return_value)
            family = kwargs['choose_family']({'supported_families': ('run', 'pass')})
            return {'offense': {'call': {'concept': 'inside_zone', 'family': family}}}, {}

        class FixedRandom:
            def __init__(self, *_args):
                pass

            def random(self):
                return 0.0

        with patch.object(gridiron_bridge, 'build_call', side_effect=build_call), \
                patch.object(autonomous_game.random, 'Random', FixedRandom):
            points, record, blocker = source.try_after_touchdown(
                {'margin': 0, 'quarter': 3, 'clock': 400, 'offense_direction': -1, 'scoring_team': 'B'})

        self.assertIsNone(blocker)
        self.assertEqual(points, 2)
        self.assertEqual(observed['offense'], 'B')
        self.assertEqual(observed['direction'], -1)
        self.assertEqual((observed['quarter'], observed['clock'], observed['yl'], observed['togo']),
                         (3, 400, 2, 2))
        source.participation.commit.assert_called_once_with(source.participation.prepare.return_value)
        self.assertEqual(record['try_actor_ids'], ['AAA-RB'])
        self.assertEqual(record['execution']['player_ids'], participants)


class AutonomousSpecialTeamsOutcomeAudit(unittest.TestCase):
    def test_gridiron_emitted_result_inventory_has_one_explicit_v3_handler_each(self):
        source = AutonomousSpecialTeamsTests()._source()
        handlers = autonomous_game.GRIDIRON_SPECIAL_TEAMS_RESULT_HANDLERS
        emitted = autonomous_game.GRIDIRON_SPECIAL_TEAMS_EMITTED_RESULTS
        for kind, results in emitted.items():
            self.assertTrue(set(results) <= set(handlers[kind]))
        self.assertEqual(set(handlers['kickoff']) - set(emitted['kickoff']), {'fair_catch'})
        special_teams = (Path(source.engine_root) / 'engine' / 'autonomous' / 'special-teams.js').read_text()
        literal_results = set(re.findall(r"\bresult:\s*'([^']+)'", special_teams))
        self.assertEqual(literal_results, {'muff', 'touchback', 'fair_catch', 'return', 'blocked'})
        self.assertIn('result: deadReason', special_teams)
        self.assertIn("out_of_bounds: deadReason === 'out_of_bounds'", special_teams)
        self.assertIn('result: resultName', special_teams)
        self.assertIn("resultName = made ? 'made' : 'missed'", special_teams)
        self.assertIn("resultName = 'blocked'", special_teams)
        passing = (Path(source.engine_root) / 'engine' / 'autonomous' / 'passing.js').read_text()
        terminal_literals = set(re.findall(r"finish\('([^']+)'", passing))
        self.assertEqual(autonomous_game.GRIDIRON_SCRIMMAGE_DEAD_BALL_REASONS - {'touchback'},
                         terminal_literals | {'tackle'})
        self.assertIn("interception ? 'interception' : 'catch'", passing)
        for event in ('fumble', 'fumble_recovery', 'pass_interference'):
            self.assertIn(f"W.event('{event}'", passing)
class TryDirectionTests(unittest.TestCase):
    def test_try_situation_includes_current_offense_direction(self):
        game = object.__new__(game_state._Game)
        game.ledger = SimpleNamespace(teams=('A', 'B'), attacks_x100=lambda _team, _quarter: -1)
        game.points = {'A': 7, 'B': 0}
        game.quarter = 3
        game.clock = 100
        game.offense = 'A'
        game.drives = [{'offense_team': 'A', 'touchdown_scored_by': 'A'}]
        self.assertEqual(game._try_situation('A')['offense_direction'], -1)


class AutonomousSpecialTeamsTests(unittest.TestCase):
    def test_special_teams_selects_eligible_membership_only_punter(self):
        source = self._source()
        source.snapshot['rosters']['home']['players'][0]['pos_abb'] = 'RB'
        member = {'gsis_id': 'AAA-M', 'player_name': 'Member', 'pos_abb': 'P',
                  'pos_rank': 999, 'team': 'AAA'}
        source._eligible_rosters = {
            side: tuple(source.snapshot['rosters'][side]['players']) + ((member,) if side == 'home' else ())
            for side in ('home', 'away')}
        source.rating_rows['AAA-M'] = source.rating_rows['AAA-P0']
        with self._valid_preflight(source), tempfile.NamedTemporaryFile() as ratings:
            source.ratings_path = ratings.name
            with patch.object(v1_complete_roster, 'eligible_ids', side_effect=lambda resolved: {
                    row['gsis_id'] for rows in source._eligible_rosters.values() for row in rows}), \
                    patch.object(gridiron_bridge, '_ratings', return_value=(source.rating_rows, {})):
                call, _, _ = source._special_teams_call('punt', 'AAA', 'BBB', 45, 1)
        self.assertEqual(call['lineups']['kicking']['punter'], 'AAA-M')

    def test_attribution_uses_eligible_membership_only_players(self):
        source = self._source()
        source.snapshot['rosters']['away']['membership'] = {'players': [
            {'gsis_id': 'BBB-M', 'status': 'ACT'}, {'gsis_id': 'BBB-OUT', 'status': 'ACT'}]}
        resolved = {'away': {'schema': 'lp-nfl-resolved-roster-2', 'blocks': [], 'roles': [],
                             'players': [
                                 {'gsis_id': 'BBB-M', 'name': 'Membership Player', 'pos': 'RB',
                                  'official_eligible': True, 'membership': 'ACTIVE_ROSTER',
                                  'exclusion_reason': None},
                                 {'gsis_id': 'BBB-OUT', 'name': 'Unavailable Player', 'pos': 'RB',
                                  'official_eligible': False, 'membership': 'ACTIVE_ROSTER',
                                  'exclusion_reason': 'injury_out'}]}}
        with patch.object(roster_preflight, 'resolve', return_value=resolved):
            call = {'offense': {'lineup': {'QB': 'BBB-P0'}}}
            result = {'result': {'carrier_id': 'BBB-M', 'fumble': None},
                      'events': [], 'participants': {}}
            actor = source._participants(call, result, 'run', {'offense': 'B'})
            self.assertEqual((actor['rusher_id'], actor['rusher_team'], actor['rusher_name']),
                             ('BBB-M', 'BBB', 'Membership Player'))
            with self.assertRaisesRegex(ValueError, 'gridiron_actor_not_on_expected_roster:BBB-OUT:B'):
                source._actor_row('BBB-OUT', 'B')
            with self.assertRaisesRegex(ValueError, 'gridiron_actor_not_on_expected_roster:BBB-M:A'):
                source._actor_row('BBB-M', 'A')

    @contextmanager
    def _valid_preflight(self, source, ineligible=()):
        resolved = {}
        for side in ('home', 'away'):
            players = {p['gsis_id'] for p in source.snapshot['rosters'][side]['players']}
            resolved[side] = {
                'schema': 'lp-nfl-resolved-roster-2', 'blocks': [], 'roles': [],
                'players': [
                    {'gsis_id': pid, 'official_eligible': pid not in ineligible,
                     'membership': 'RESERVE' if pid in ineligible else 'ACTIVE_ROSTER',
                     'exclusion_reason': 'membership_reserve' if pid in ineligible else None}
                    for pid in sorted(players)
                ],
            }
        with patch.object(roster_preflight, 'check', return_value=([], resolved)), \
                patch.object(roster_preflight, 'exclusions_applied',
                             return_value=('exclusions reach the engine as Out', 'PASS', 'all excluded players Out')):
            yield

    def _source(self):
        source = object.__new__(autonomous_game.AutonomousGameExecution)
        source.seed = 7
        source.play_index = 11
        source.event_manifest_sha256 = 'f' * 64
        source.team_by_side = {'A': 'AAA', 'B': 'BBB'}
        source.engine_root = os.environ.get(
            'GRIDIRON_ENGINE_TEST_ROOT',
            str(Path(__file__).resolve().parents[3] / 'gridiron-v1-complete-implementation'))
        source.event_switches = EventExpansionSwitches()
        source.teams = ('AAA', 'BBB')
        source.coaching_profiles = {}
        source.session = None
        source.ratings_path = None
        ratings = {name: 70 for name in (
            'SPD', 'ACC', 'AGI', 'STR', 'AWR', 'PUR', 'TAK', 'BSH', 'RBK', 'IBL',
            'CTH', 'CAR', 'BCV', 'ELU', 'TRK', 'PRC', 'KPW', 'KAC', 'BTK', 'FMV', 'PMV')}
        def player(team, index, position):
            pid = f'{team}-P{index}'
            return {'gsis_id': pid, 'player_name': f'Player {pid}', 'pos_abb': position,
                    'pos_rank': index + 1, 'team': team}
        source.snapshot = {
            'schedule': {'home_team': 'AAA', 'away_team': 'BBB'},
            'rosters': {
                'home': {'players': [player('AAA', i, 'P' if i == 0 else 'PK' if i == 1 else 'RB')
                                     for i in range(11)]},
                'away': {'players': [player('BBB', i, 'PR' if i == 0 else 'WR')
                                     for i in range(11)]},
            },
        }
        source.rating_rows = {
            p['gsis_id']: {'ratings': dict(ratings), 'physics': {}}
            for side in ('home', 'away') for p in source.snapshot['rosters'][side]['players']}
        return source

    def test_goal_line_interception_touchback_uses_the_turnover_spot_not_offensive_yards(self):
        source = self._source()
        source.snapshot['schedule']['game_id'] = 'goal-line-interception-touchback'
        call = {
            'play_id': 'goal-line-interception-touchback', 'seed': '17',
            'offense': {'team': 'AAA', 'lineup': {'QB': 'AAA-P0', 'WR1': 'AAA-P1'},
                        'call': {'family': 'pass', 'concept': 'assigned'}},
            'defense': {'team': 'BBB', 'lineup': {'LCB': 'BBB-P0'}},
            'situation': {'yardline_100': 8},
        }
        result = {
            'schema_version': 'gridiron.autonomous-pass.v1',
            'result': {'yards_gained': 8, 'elapsed_seconds': 4.5,
                       'final_ball_spot': {'x_yards': 0}, 'event': 'tackle',
                       'turnover': True, 'is_touchdown': False,
                       'carrier_id': 'BBB-P0', 'possession_team': 'BBB', 'fumble': None},
            'events': [
                {'type': 'throw', 'target_id': 'AAA-P1'},
                {'type': 'interception', 'player_id': 'BBB-P0',
                 'at': {'x': 0, 'y': 13}},
            ],
            'participants': {'interceptor': 'BBB-P0', 'sackers': []},
        }
        state = {'offense': 'A', 'defense': 'B', 'down': 2, 'togo': 8, 'yl': 8}
        generated = source._map_scrimmage_result(
            call, result, {}, {}, state, {'play_index': 1, 'direction': -1},
            {'selection': 'pass'}, 'pass')

        self.assertTrue(generated['event_record'].possession.touchback)
        self.assertEqual(generated['event_record'].yards_gained, 0)
        self.assertEqual(generated['row']['yards_gained'], 0)
        applied = source.apply_event(state, generated['event_record'])
        self.assertEqual(applied.state_after, {'offense': 'B', 'defense': 'A',
                                               'down': 1, 'togo': 10, 'yl': 80})

    def test_near_goal_line_interception_does_not_round_into_a_score(self):
        # A defender acquires the ball a quarter-yard short of the goal line.
        # The statistical turnover spot is the one, not the end zone. Exercise
        # the actual mapping and reducer, with mirrored physical coordinates.
        for direction, los, catch_x, dead_x in (
                (1, 92, 99.75, 98), (-1, 8, .25, 2)):
            with self.subTest(direction=direction):
                source = self._source()
                source.snapshot['schedule']['game_id'] = 'near-goal-interception'
                call = {'play_id': 'near-goal-interception', 'seed': 'fixture',
                        'offense': {'team': 'AAA', 'lineup': {'QB': 'AAA-P0', 'WR1': 'AAA-P1'},
                                    'call': {'family': 'pass', 'concept': 'assigned'}},
                        'defense': {'team': 'BBB', 'lineup': {'LCB': 'BBB-P0'}},
                        'situation': {'yardline_100': los}}
                result = {
                    'schema_version': 'gridiron.autonomous-pass.v1',
                    'result': {'yards_gained': (dead_x-los)*direction,
                               'elapsed_seconds': 4.5,
                               'final_ball_spot': {'x_yards': dead_x},
                               'event': 'tackle', 'turnover': True,
                               'is_touchdown': False, 'carrier_id': 'BBB-P0',
                               'possession_team': 'BBB', 'fumble': None},
                    'events': [{'type': 'throw', 'target_id': 'AAA-P1'},
                               {'type': 'interception', 'player_id': 'BBB-P0',
                                'at': {'x': catch_x, 'y': 13}}],
                    'participants': {'interceptor': 'BBB-P0', 'sackers': []}}
                state = {'offense': 'A', 'defense': 'B', 'down': 2,
                         'togo': 8, 'yl': 8}
                generated = source._map_scrimmage_result(
                    call, result, {}, {}, state, {'play_index': 1, 'direction': direction},
                    {'selection': 'pass'}, 'pass')
                record = generated['event_record']
                self.assertEqual(record.possession.turnover_spot_yardline_100, 1)
                self.assertEqual(record.possession.dead_ball_yardline_100, 2)
                self.assertEqual(record.possession.return_yards, 1)
                self.assertFalse(record.possession.touchback)
                self.assertIsNone(record.scoring)
                applied = source.apply_event(state, record)
                self.assertEqual(applied.terminal, 'turnover')
                self.assertEqual(applied.state_after,
                                 {'offense': 'B', 'defense': 'A', 'down': 1,
                                  'togo': 10, 'yl': 98})
                self.assertEqual(record.yards_gained, 7)
                self.assertEqual(generated['row']['yards_gained'], 7)
                self.assertEqual(generated['execution']['result']['events'][1]['at']['x'],
                                 catch_x)

    def test_live_gridiron_punt_enters_slc_adapter_with_22_executed_players(self):
        source = self._source()
        with tempfile.TemporaryDirectory() as tmp:
            rating_path = Path(tmp) / 'ratings.json'
            rating_path.write_text(json.dumps({'players': {}}))
            source.ratings_path = str(rating_path)
            source.session = gridiron_bridge.GridironSession(source.engine_root)
            row = {'play_id': 12, 'live_elapsed_seconds': 4, 'decision_note': {},
                   'participants': {'attribution': 'autonomous_execution'}}
            with self._valid_preflight(source), patch.object(gridiron_bridge, '_ratings',
                    return_value=(source.rating_rows, {'dataset': 'test-ratings.json', 'source': 'test_estimates'})):
                generated = source.special_teams(
                    'punt', {'offense': 'A', 'defense': 'B', 'yl': 45}, row, 4, None, random.Random(3))
            source.session.close()
        self.assertNotIn('blocker', generated)
        event_record = generated['event_record']
        self.assertEqual(event_record.event, 'punt')
        self.assertEqual(event_record.contract, ceg_contract_v3.CONTRACT_V3_VERSION)
        self.assertEqual(event_record.kick.return_facts.returner.status, 'named')
        self.assertEqual(len(generated['execution']['result']['trajectory']['roster']), 22)
        self.assertEqual(generated['execution']['result']['diagnostics']['assignments_executed'], 22)
        self.assertTrue(all('BTK' not in p['ratings']
                            for p in generated['execution']['call']['player_profiles'].values()))
        applied = source.apply_event(
            {'offense': 'A', 'defense': 'B', 'down': 4, 'togo': 5, 'yl': 45}, event_record)
        self.assertIn(applied.terminal, (None, 'punt', 'touchdown', 'safety'))
        if applied.state_after is not None:
            self.assertIn(applied.state_after['offense'], ('A', 'B'))
        self.assertIn('punt_return', applied.flags)
        self.assertEqual(generated['execution']['result']['diagnostics']['outcome_inputs'], [])

    def test_gridiron_kickoff_muff_return_touchdown_crosses_slc_adapter_and_reducer(self):
        source = self._source()
        kicking = [f'AAA-P{i}' for i in range(11)]
        receiving = [f'BBB-P{i}' for i in range(11)]
        source.rating_rows[receiving[0]]['ratings']['CTH'] = 1
        profiles = {pid: {'ratings': {key: value for key, value in row['ratings'].items()
                                      if key in autonomous_game.SPECIAL_TEAMS_RATING_KEYS},
                          'physics': {}}
                    for pid, row in source.rating_rows.items()}
        player_rows = {p['gsis_id']: p for side in ('home', 'away')
                       for p in source.snapshot['rosters'][side]['players']}
        call = {
            'schema_version': 'gridiron.autonomous-special-teams.v1', 'kind': 'kickoff',
            'seed': '5', 'kicking_team': 'AAA', 'receiving_team': 'BBB',
            'yardline_100': 65, 'ball_lateral_yards': 26.67,
            'lineups': {'kicking': {'kicker': kicking[1],
                                    'coverage': [pid for pid in kicking if pid != kicking[1]]},
                        'receiving': {'returner': receiving[0], 'blockers': receiving[1:]}},
            'player_profiles': profiles,
        }
        source._special_teams_call = lambda *_args: (call, player_rows, {'source': 'test-ratings'})
        source.session = gridiron_bridge.GridironSession(source.engine_root)
        try:
            generated = source._execute_live_special_teams('kickoff', 'AAA', 'BBB', 65, 11)
        finally:
            source.session.close()
        self.assertNotIn('blocker', generated)
        facts = generated['execution']['result']['result']
        self.assertEqual((facts['result'], facts['scoring'], facts['scoring_team']),
                         ('muff', 'touchdown', 'receiving_team'))
        self.assertEqual(facts['return_yards'], 99)
        self.assertNotIn('touchback', facts)
        event = generated['event_record']
        self.assertEqual(event.kick.result, 'muff')
        self.assertIsNone(event.kick.receiving_restart_spot)
        self.assertEqual(event.kick.return_facts.recovery_spot.yardline_100, 1)
        applied = source.apply_event(
            {'offense': 'A', 'defense': 'B', 'down': 1, 'togo': 10, 'yl': 65}, event)
        self.assertEqual(applied.terminal, 'touchdown')
        self.assertEqual(applied.scoring_team, 'B')
        self.assertIsNone(applied.state_after)
        self.assertFalse(applied.flags.get('touchback', False))
        self.assertTrue(applied.flags['fumble'])
        self.assertEqual(applied.flags['fumbler_id'], receiving[0])
        kickoff_event = {
            'result': 'muff', 'returner_id': generated['participants']['returner_id'],
            'return_yards': facts['return_yards'], 'terminal': applied.terminal,
            'flags': applied.flags, 'participants': generated['participants'],
        }
        stat_rows = {row['player_id']: row for row in game_stats.player_lines([], [kickoff_event])}
        muffing_player = stat_rows[receiving[0]]
        self.assertEqual(muffing_player['miscellaneous']['fumbles'], 1)
        self.assertEqual(muffing_player['miscellaneous']['fumble_recoveries'], 1)
        self.assertEqual(muffing_player['returning']['fumble_return_yds'], 99)
        self.assertEqual(muffing_player['returning']['td'], 1)

    def test_generated_scrimmage_fumble_recovery_crosses_gridiron_slc_runtime(self):
        source = self._source()
        source.snapshot['schedule']['game_id'] = 'generated-fumble-test'
        offense_ids = [f'AAA-P{i}' for i in range(11)]
        defense_ids = [f'BBB-P{i}' for i in range(11)]
        offense_lineup = dict(zip(('QB', 'RB', 'LT', 'LG', 'C', 'RG', 'RT', 'TE', 'WR1', 'WR2', 'WR3'),
                                  offense_ids))
        defense_lineup = dict(zip(('LEDGE', 'LDT', 'RDT', 'REDGE', 'MLB', 'WLB', 'NB', 'LCB', 'RCB', 'SS', 'FS'),
                                  defense_ids))
        ratings = {name: 70 for name in (
            'SPD', 'ACC', 'AGI', 'STR', 'AWR', 'RBK', 'IBL', 'PBK', 'BSH', 'PMV',
            'FMV', 'TAK', 'BTK', 'ELU', 'BCV', 'TRK', 'PUR', 'CAR', 'PRC', 'CTH', 'CIT')}
        profiles = {pid: {'ratings': dict(ratings), 'physics': {}} for pid in offense_ids + defense_ids}
        profiles[offense_lineup['RB']]['ratings']['CAR'] = 1
        for pid in defense_ids:
            profiles[pid]['ratings'].update({'TAK': 99, 'STR': 99, 'PRC': 99})
        state = {'offense': 'A', 'defense': 'B', 'down': 1, 'togo': 10, 'yl': 60}
        generated_by_direction = {}
        selected_seed_by_direction = {}
        with gridiron_bridge.GridironSession(source.engine_root) as session:
            front_check = {
                'schema_version': 'gridiron.autonomous-play.v1',
                'mode': 'autonomous_from_snap', 'play_id': 'even-front-assignment-check',
                'seed': 'even-front-assignment-check', 'output_mode': 'result_only',
                'situation': {'quarter': 1, 'clock_seconds': 600, 'down': 1,
                              'yards_to_go': 10, 'yardline_100': 40,
                              'offense_direction': 1, 'ball_lateral_yards': 26.67},
                'offense': {'team': 'AAA', 'formation': 'singleback_11',
                            'call': {'family': 'run', 'concept': 'inside_zone',
                                     'direction': 'right', 'snap_type': 'under_center'},
                            'lineup': offense_lineup},
                'defense': {'team': 'BBB', 'call': {'front': 'even', 'coverage': 'cover_3',
                            'run_fit': 'spill_force'}, 'lineup': defense_lineup},
                'player_profiles': profiles,
            }
            front_result, _ = session.play(front_check)
            self.assertEqual(len(front_result['trajectory']['roster']), 22)
            self.assertEqual({p['id'] for p in front_result['trajectory']['roster']},
                             set(offense_ids + defense_ids))
            self.assertEqual(sum(event['type'] == 'assignment_executed'
                                 for event in front_result['events']), 22)
            for direction, seeds in ((1, range(100)), (-1, range(100))):
                for seed in seeds:
                    call = {
                        'schema_version': 'gridiron.autonomous-play.v1',
                        'mode': 'autonomous_from_snap',
                        'play_id': f'generated-fumble-test:{direction}:{seed}',
                        'seed': str(seed), 'output_mode': 'result_only',
                        'situation': {'quarter': 1, 'clock_seconds': 600, 'down': 1,
                                      'yards_to_go': 10,
                                      'yardline_100': 40 if direction == 1 else 60,
                                      'offense_direction': direction, 'ball_lateral_yards': 26.67},
                        'offense': {'team': 'AAA', 'formation': 'singleback_11',
                                    'call': {'family': 'run', 'concept': 'inside_zone',
                                             'direction': 'right', 'snap_type': 'under_center'},
                                    'lineup': offense_lineup},
                        'defense': {'team': 'BBB', 'call': {'front': 'nickel_over', 'coverage': 'cover_3',
                                    'run_fit': 'spill_force'}, 'lineup': defense_lineup},
                        'player_profiles': profiles,
                    }
                    result, timing = session.play(call)
                    if ((result['result'].get('fumble') or {}).get('recovery_side') == 'D'
                            and not result['result'].get('is_touchdown')):
                        generated_by_direction[direction] = source._map_scrimmage_result(
                            call, result, timing, {}, state,
                            {'direction': direction, 'play_index': seed},
                            {'selection': 'controlled live fumble scenario'}, 'run')
                        selected_seed_by_direction[direction] = seed
                        break
        self.assertEqual(set(generated_by_direction), {-1, 1},
                         'live run fumbles must cross the adapter in both field directions')
        self.assertEqual(set(selected_seed_by_direction), {-1, 1})
        for generated in generated_by_direction.values():
            execution = generated['execution']['result']
            self.assertEqual(len(execution['trajectory']['roster']), 22)
            self.assertTrue(any(event['type'] == 'fumble' for event in execution['events']))
            self.assertTrue(any(event['type'] == 'fumble_recovery' for event in execution['events']))
            self.assertEqual(generated['event_record'].possession.how, 'fumble_recovery')
            self.assertTrue(generated['event_record'].fumble)
            applied = source.apply_event(state, generated['event_record'])
            self.assertEqual(applied.terminal, 'turnover')
            self.assertEqual(applied.state_after['offense'], 'B')
            self.assertTrue(applied.flags['fumble'])

    def test_generated_pass_outcome_does_not_invent_fumble_facts(self):
        source = self._source()
        source.snapshot['schedule']['game_id'] = 'generated-pass-fumble-test'
        offense_ids = [f'AAA-P{i}' for i in range(11)]
        defense_ids = [f'BBB-P{i}' for i in range(11)]
        offense_lineup = dict(zip(('QB', 'RB', 'LT', 'LG', 'C', 'RG', 'RT', 'TE', 'WR1', 'WR2', 'WR3'),
                                  offense_ids))
        defense_lineup = dict(zip(('LEDGE', 'LDT', 'RDT', 'REDGE', 'MLB', 'WLB', 'NB', 'LCB', 'RCB', 'SS', 'FS'),
                                  defense_ids))
        ratings = {name: 70 for name in (
            'SPD', 'ACC', 'AGI', 'STR', 'AWR', 'RBK', 'IBL', 'PBK', 'BSH', 'PMV',
            'FMV', 'TAK', 'BTK', 'ELU', 'BCV', 'TRK', 'PUR', 'CAR', 'PRC', 'CTH', 'CIT')}
        profiles = {pid: {'ratings': dict(ratings), 'physics': {}} for pid in offense_ids + defense_ids}
        for pid in offense_ids:
            profiles[pid]['ratings']['CAR'] = 1
        for pid in defense_ids:
            profiles[pid]['ratings'].update({'TAK': 99, 'STR': 99, 'PRC': 99})
        state = {'offense': 'A', 'defense': 'B', 'down': 1, 'togo': 10, 'yl': 60}
        with gridiron_bridge.GridironSession(source.engine_root) as session:
            for direction, seed in ((1, '13'), (-1, '4')):
                call = {
                    'schema_version': 'gridiron.autonomous-play.v1',
                    'mode': 'autonomous_from_snap',
                    'play_id': f'generated-pass-fumble-test:{direction}:{seed}',
                    'seed': seed, 'output_mode': 'result_only',
                    'situation': {'quarter': 1, 'clock_seconds': 600, 'down': 1,
                                  'yards_to_go': 10,
                                  'yardline_100': 40 if direction == 1 else 60,
                                  'offense_direction': direction, 'ball_lateral_yards': 26.67},
                    'offense': {'team': 'AAA', 'formation': 'singleback_11',
                                'call': {'family': 'pass', 'concept': 'slant_flat',
                                         'direction': 'right', 'snap_type': 'shotgun'},
                                'lineup': offense_lineup},
                    'defense': {'team': 'BBB', 'call': {'front': 'nickel', 'coverage': 'cover_1'},
                                'lineup': defense_lineup},
                    'player_profiles': profiles,
                }
                result, timing = session.play(call)
                fumble = result['result'].get('fumble')
                generated = source._map_scrimmage_result(
                    call, result, timing, {}, state,
                    {'direction': direction, 'play_index': int(seed)},
                    {'selection': 'controlled live pass-fumble scenario'}, 'pass')
                execution = generated['execution']['result']
                self.assertTrue(any(event['type'] == 'throw' for event in execution['events']))
                if fumble is None:
                    self.assertIsNone(generated['event_record'].possession)
                    self.assertFalse(generated['event_record'].fumble)
                    continue
                self.assertEqual(fumble['recovery_side'], 'D')
                self.assertTrue(any(event['type'] == 'fumble' for event in execution['events']))
                self.assertTrue(any(event['type'] == 'fumble_recovery' for event in execution['events']))
                self.assertEqual(generated['event_record'].possession.how, 'fumble_recovery')
                self.assertEqual(generated['event_record'].possession.returner.player_id,
                                 fumble['returner_id'])
                self.assertEqual(generated['event_record'].possession.return_yards,
                                 fumble['return_yards'])
                applied = source.apply_event(state, generated['event_record'])
                self.assertEqual(applied.terminal, 'turnover')
                self.assertEqual(applied.state_after['offense'], 'B')
                self.assertTrue(applied.flags['fumble'])

    def test_generated_punt_return_touchdown_crosses_gridiron_slc_runtime(self):
        source = self._source()
        source._decision_seed = lambda _play_index, _purpose: 1
        for pid, row in source.rating_rows.items():
            values = {'SPD': 30, 'ACC': 70, 'AGI': 70, 'STR': 40, 'AWR': 30,
                      'PUR': 20, 'TAK': 20, 'BSH': 20, 'RBK': 20, 'IBL': 20,
                      'CTH': 60, 'CAR': 60, 'BCV': 60, 'ELU': 60, 'TRK': 60,
                      'PRC': 30, 'KPW': 70, 'KAC': 70}
            if pid == 'AAA-P0':
                values.update({'SPD': 60, 'ACC': 60, 'AGI': 60, 'STR': 55, 'AWR': 65})
            if pid == 'BBB-P0':
                values.update({'SPD': 99, 'ACC': 99, 'AGI': 99, 'AWR': 99, 'CTH': 99,
                               'STR': 90, 'BSH': 99, 'CAR': 99, 'BCV': 99, 'ELU': 99,
                               'TRK': 99, 'PRC': 99})
            elif pid.startswith('BBB-'):
                values.update({'SPD': 99, 'ACC': 99, 'AGI': 99, 'STR': 99,
                               'RBK': 99, 'IBL': 99, 'BSH': 99})
            row['ratings'] = values
        with tempfile.TemporaryDirectory() as tmp:
            rating_path = Path(tmp) / 'ratings.json'
            rating_path.write_text(json.dumps({'players': {}}))
            source.ratings_path = str(rating_path)
            source.session = gridiron_bridge.GridironSession(source.engine_root)
            row = {'play_id': 12, 'live_elapsed_seconds': 4, 'decision_note': {},
                   'participants': {'attribution': 'autonomous_execution'}}
            try:
                with self._valid_preflight(source), patch.object(gridiron_bridge, '_ratings',
                        return_value=(source.rating_rows, {'dataset': 'test-ratings.json', 'source': 'test_estimates'})):
                    generated = None
                    for seed in range(100):
                        source._decision_seed = lambda _index, _purpose, seed=seed: seed
                        candidate = source.special_teams(
                            'punt', {'offense': 'A', 'defense': 'B', 'yl': 99}, row, 4, None,
                            random.Random(3))
                        if candidate.get('execution', {}).get('result', {}).get('result', {}).get('scoring') == 'touchdown':
                            generated = candidate
                            break
                    self.assertIsNotNone(generated, 'seeded live punts must include a return touchdown')
            finally:
                source.session.close()
        execution = generated['execution']['result']
        self.assertEqual(execution['result']['scoring'], 'touchdown')
        self.assertEqual(execution['diagnostics']['assignments_executed'], 22)
        self.assertIn('touchdown', [event['type'] for event in execution['events']])
        applied = source.apply_event(
            {'offense': 'A', 'defense': 'B', 'down': 4, 'togo': 1, 'yl': 99},
            generated['event_record'])
        self.assertEqual((applied.terminal, applied.scoring_team), ('touchdown', 'B'))
        self.assertTrue(applied.flags['return_touchdown'])

    def test_generated_field_goal_executes_22_players_and_enters_slc_adapter(self):
        source = self._source()
        with tempfile.TemporaryDirectory() as tmp:
            rating_path = Path(tmp) / 'ratings.json'
            rating_path.write_text(json.dumps({'players': {}}))
            source.ratings_path = str(rating_path)
            source.session = gridiron_bridge.GridironSession(source.engine_root)
            row = {'play_id': 15, 'live_elapsed_seconds': 4, 'decision_note': {},
                   'participants': {'attribution': 'autonomous_execution'}}
            try:
                with self._valid_preflight(source), patch.object(gridiron_bridge, '_ratings',
                        return_value=(source.rating_rows, {'dataset': 'test-ratings.json', 'source': 'test_estimates'})):
                    generated = source.special_teams(
                        'field_goal_attempt', {'offense': 'A', 'defense': 'B', 'yl': 35},
                        row, 4, None, random.Random(3))
            finally:
                source.session.close()
        self.assertNotIn('blocker', generated)
        self.assertEqual(generated['event_record'].event, 'field_goal_attempt')
        self.assertEqual(generated['event_record'].kick.result, generated['execution']['result']['result']['result'])
        self.assertIn(generated['event_record'].kick.result, ('made', 'missed', 'blocked'))
        execution = generated['execution']['result']
        self.assertEqual(execution['diagnostics']['assignments_executed'], 22)
        self.assertEqual(len(execution['trajectory']['roster']), 22)
        self.assertEqual(execution['diagnostics']['outcome_inputs'], [])
        call = generated['execution']['call']
        kicker_id = call['lineups']['kicking']['kicker']
        kicker_ratings = call['player_profiles'][kicker_id]['ratings']
        field_goal_evidence = generated['metadata']['special_teams_execution']['field_goal_execution']
        self.assertEqual(field_goal_evidence['kick_power_rating'], kicker_ratings['KPW'])
        self.assertEqual(field_goal_evidence['kick_accuracy_rating'], kicker_ratings['KAC'])
        applied = source.apply_event(
            {'offense': 'A', 'defense': 'B', 'down': 4, 'togo': 1, 'yl': 35}, generated['event_record'])
        if generated['event_record'].kick.result == 'blocked':
            self.assertIn(applied.terminal, ('turnover', 'turnover_on_downs', None, 'touchdown', 'safety'))
        else:
            self.assertEqual(applied.terminal, 'field_goal_attempt')

    def test_missed_field_goal_restart_uses_live_holder_spot_not_line_of_scrimmage(self):
        source = self._source()
        source.seed = 300016
        source.team_by_side = {'A': 'AAA', 'B': 'BBB'}
        source.event_manifest_sha256 = 'f' * 64
        call = {'lineups': {'kicking': {'kicker': 'AAA-K'}},
                'player_profiles': {'AAA-K': {'ratings': {'KPW': 70, 'KAC': 70}}}}
        source._special_teams_call = lambda *_args: (call, {'AAA-K': {'gsis_id': 'AAA-K',
            'team': 'AAA', 'pos_abb': 'K'}}, {'source': 'fixture'})
        facts = {'result': 'missed', 'possession_after': 'receiving_team',
                 'kick_spot_yardline_100': 44, 'distance_yards': 61,
                 'dead_ball_yardline_100': 0, 'elapsed_seconds': 3.5,
                 'clock_runoff_seconds': 4, 'scoring': None}
        source.session = SimpleNamespace(special_teams=lambda _call: (
            {'status': 'complete', 'schema_version': 'gridiron.autonomous-special-teams.v1',
             'result': facts, 'events': [], 'trajectory': {}},
            {'engine_commit': 'fixture'}))

        with tempfile.TemporaryDirectory() as tmp:
            ratings_path = Path(tmp) / 'ratings.json'
            ratings_path.write_text('{}')
            source._rating_profile_path = lambda: str(ratings_path)
            with patch.object(gridiron_bridge, '_ratings', return_value=(
                    {'AAA-K': {'ratings': {'KPW': 70, 'KAC': 70}}}, {'source': 'fixture'})):
                generated = source._execute_live_special_teams(
                    'field_goal', 'A', 'B', 44, 16,
                    {'play_id': 16, 'participants': {}, 'decision_note': {}})

        self.assertNotIn('blocker', generated)
        self.assertEqual(generated['event_record'].kick.kick_spot.yardline_100, 44)
        self.assertEqual(generated['event_record'].kick.receiving_restart_spot.yardline_100, 49)
        applied = source.apply_event(
            {'offense': 'A', 'defense': 'B', 'down': 4, 'togo': 8, 'yl': 44},
            generated['event_record'])
        self.assertEqual(applied.flags['field_goal_restart_yardline_100'], 49)

    def test_generated_blocked_field_goal_recovery_enters_slc_transition(self):
        source = self._source()
        source._decision_seed = lambda _play_index, _purpose: 0
        for pid, row in source.rating_rows.items():
            row['ratings'].update({'SPD': 76, 'ACC': 75, 'AGI': 75, 'BSH': 70, 'IBL': 70})
            if pid.startswith('AAA-'):
                row['ratings']['IBL'] = 1
            else:
                row['ratings'].update({'SPD': 99, 'ACC': 99, 'AGI': 99, 'BSH': 99})
        with tempfile.TemporaryDirectory() as tmp:
            rating_path = Path(tmp) / 'ratings.json'
            rating_path.write_text(json.dumps({'players': {}}))
            source.ratings_path = str(rating_path)
            source.session = gridiron_bridge.GridironSession(source.engine_root)
            row = {'play_id': 16, 'live_elapsed_seconds': 4, 'decision_note': {},
                   'participants': {'attribution': 'autonomous_execution'}}
            try:
                with self._valid_preflight(source), patch.object(gridiron_bridge, '_ratings',
                        return_value=(source.rating_rows, {'dataset': 'test-ratings.json', 'source': 'test_estimates'})):
                    generated = source.special_teams(
                        'field_goal_attempt', {'offense': 'A', 'defense': 'B', 'yl': 35},
                        row, 4, None, random.Random(3))
            finally:
                source.session.close()
        self.assertNotIn('blocker', generated)
        self.assertEqual(generated['event_record'].kick.result, 'blocked')
        execution = generated['execution']['result']
        self.assertEqual(execution['diagnostics']['assignments_executed'], 22)
        self.assertEqual(sum(e['type'] == 'kick_blocked' for e in execution['events']), 1)
        applied = source.apply_event(
            {'offense': 'A', 'defense': 'B', 'down': 4, 'togo': 1, 'yl': 35},
            generated['event_record'])
        self.assertIn(applied.terminal, ('turnover', 'turnover_on_downs', None, 'touchdown', 'safety'))
        self.assertIsNotNone(applied.flags['blocked_kick'])
        self.assertEqual(applied.scoring_team, 'A' if generated['event_record'].kick.result == 'made' else None)

    def test_generated_out_of_bounds_punt_uses_v3_dead_spot_and_next_possession(self):
        source = self._source()
        source.snapshot['rosters']['away']['players'][-1]['pos_abb'] = 'PK'
        source._decision_seed = lambda _play_index, purpose: 5 if purpose == 'gridiron_punt' else 12
        original_call = source._special_teams_call

        def near_sideline(kind, *args):
            call, players, provenance = original_call(kind, *args)
            if kind == 'punt':
                call['ball_lateral_yards'] = 1.01
            return call, players, provenance

        source._special_teams_call = near_sideline
        with tempfile.TemporaryDirectory() as tmp:
            rating_path = Path(tmp) / 'ratings.json'
            rating_path.write_text(json.dumps({'players': {}}))
            source.ratings_path = str(rating_path)
            source.session = gridiron_bridge.GridironSession(source.engine_root)
            try:
                with patch.object(gridiron_bridge, '_ratings', return_value=(source.rating_rows, {
                        'dataset': 'test-ratings.json', 'source': 'test_estimates'})):
                    with self._valid_preflight(source):
                        record = source.special_teams(
                            'punt', {'offense': 'A', 'defense': 'B', 'yl': 40},
                            {'play_id': 84, 'participants': {'attribution': 'autonomous_execution'}},
                            4, None, random.Random(3))
            finally:
                source.close()
        self.assertNotIn('blocker', record)
        kick = record['event_record'].kick
        self.assertEqual(kick.result, 'out_of_bounds')
        self.assertIsNotNone(kick.out_of_bounds_spot)
        applied = source.apply_event(
            {'offense': 'A', 'defense': 'B', 'down': 4, 'togo': 1, 'yl': 40},
            record['event_record'])
        self.assertEqual(applied.state_after['offense'], 'B')
        self.assertEqual(applied.state_after['yl'], 100 - kick.dead_ball_spot.yardline_100)
        self.assertFalse(applied.flags.get('punt_return'))
        execution = record['execution']['result']
        self.assertEqual(execution['status'], 'complete')
        self.assertEqual(execution['result']['result'], 'out_of_bounds')
        self.assertIsNone(execution['result']['returner_id'])
        self.assertEqual(execution['diagnostics']['assignments_executed'], 22)

    def test_generated_kickoff_out_of_bounds_enforces_selected_v3_restart(self):
        source = self._source()
        original_call = source._special_teams_call

        def near_sideline(kind, *args):
            call, players, provenance = original_call(kind, *args)
            if kind == 'kickoff':
                call['ball_lateral_yards'] = 1.01
            return call, players, provenance

        source._special_teams_call = near_sideline
        with tempfile.TemporaryDirectory() as tmp:
            rating_path = Path(tmp) / 'ratings.json'
            rating_path.write_text(json.dumps({'players': {}}))
            source.ratings_path = str(rating_path)
            source.session = gridiron_bridge.GridironSession(source.engine_root)
            try:
                with self._valid_preflight(source), patch.object(gridiron_bridge, '_ratings',
                        return_value=(source.rating_rows, {'dataset': 'test-ratings.json',
                                                           'source': 'test_estimates'})):
                    # The formerly failing kickoff must execute through the real bridge.
                    formerly_failed = source._execute_live_special_teams(
                        'kickoff', 'A', 'B', 65, 1001, free_kick_kind='kickoff')
                    self.assertNotIn('blocker', formerly_failed)
                    # This separate kickoff exercises out-of-bounds enforcement.
                    generated = source._execute_live_special_teams(
                        'kickoff', 'A', 'B', 65, 1007, free_kick_kind='kickoff')
                    self.assertNotIn('blocker', generated)
            finally:
                source.close()
        self.assertIsNotNone(generated, 'seeded live kicks must expose the sideline enforcement path')
        kick = generated['event_record'].kick
        self.assertEqual(kick.kind, 'kickoff')
        self.assertEqual(kick.kickoff_oob.cause, 'kicking_team_out_of_bounds')
        self.assertIn(kick.kickoff_oob.choice, ('at_out_of_bounds_spot', 'at_distance_from_kick'))
        applied = source.apply_event(
            {'offense': 'A', 'defense': 'B', 'down': 1, 'togo': 10, 'yl': 65},
            generated['event_record'])
        self.assertEqual(applied.state_after['offense'], 'B')
        self.assertEqual(applied.state_after['yl'], kick.kickoff_oob.restart_spot.yardline_100)
        self.assertTrue(applied.flags['kickoff_out_of_bounds'])
        self.assertTrue(applied.flags['penalty_accepted'])
        self.assertEqual(generated['execution']['result']['diagnostics']['assignments_executed'], 22)

    def test_missing_named_specialist_fails_closed(self):
        source = self._source()
        source.snapshot['rosters']['home']['players'] = [
            p for p in source.snapshot['rosters']['home']['players'] if p['pos_abb'] != 'P']
        source.ratings_path = '/tmp/irrelevant-ratings.json'
        with self._valid_preflight(source):
            generated = source.special_teams(
                'punt', {'offense': 'A', 'defense': 'B', 'yl': 45},
                {'play_id': 13, 'participants': {}}, 4, None, random.Random(3))
        self.assertEqual(generated['blocker'], 'autonomous_eligible_punter_missing:AAA')

    def test_ineligible_named_punter_is_not_selected_as_specialist(self):
        source = self._source()
        with self._valid_preflight(source, ineligible={'AAA-P0'}):
            with self.assertRaisesRegex(ValueError, 'autonomous_eligible_punter_missing:AAA'):
                source._special_teams_call('punt', 'AAA', 'BBB', 45, 1)

    def test_field_goal_without_a_named_rated_kicker_fails_closed(self):
        source = self._source()
        source.rating_rows['AAA-P1']['ratings'].pop('KAC')
        row = {'play_id': 14, 'live_elapsed_seconds': 4,
               'participants': {'attribution': 'autonomous_execution'}}
        with tempfile.TemporaryDirectory() as tmp:
            rating_path = Path(tmp) / 'ratings.json'
            rating_path.write_text(json.dumps({'players': {}}))
            source.ratings_path = str(rating_path)
            source.session = gridiron_bridge.GridironSession(source.engine_root)
            try:
                with self._valid_preflight(source), patch.object(gridiron_bridge, '_ratings',
                        return_value=(source.rating_rows, {'dataset': 'test-ratings.json', 'source': 'test_estimates'})):
                    generated = source.special_teams(
                        'field_goal_attempt', {'offense': 'A', 'defense': 'B', 'yl': 40},
                        row, 4, None, random.Random(9))
            finally:
                source.session.close()
        self.assertIn('AAA-P1.ratings_missing:KAC', generated['blocker'])


class ResearchRPOAttributionTests(unittest.TestCase):
    def fixture(self, direction=1, branch='run'):
        source = object.__new__(autonomous_game.AutonomousGameExecution)
        source.exact_legal_placement = True
        source.event_manifest_sha256 = 'f' * 64
        source.team_by_side = {'A': 'GB', 'B': 'LAR'}
        source.event_switches = EventExpansionSwitches()
        source.snapshot = {'schedule': {'game_id': 'rpo-fixture'}, 'rosters': {
            'home': {'players': [
                {'gsis_id': p, 'team': 'GB', 'pos_abb': pos}
                for p, pos in [('qb1', 'QB'), ('rb1', 'RB'), ('wr1', 'WR')]]},
            'away': {'players': [{'gsis_id': 'lb1', 'team': 'LAR', 'pos_abb': 'LB'}]}}}
        los = 40 if direction == 1 else 60
        call = {'play_id': 'rpo-fixture', 'seed': '1', 'research_playbook_version': 'playbook-lab-v1',
                'situation': {'yardline_100': los},
                'offense': {'team': 'GB', 'lineup': {'QB': 'qb1', 'RB': 'rb1', 'WR1': 'wr1'},
                            'call': {'family': 'pass', 'concept': 'assigned'}},
                'defense': {'lineup': {'MLB': 'lb1'}},
                'assignments': {'offense': {'QB': {'rpo_read': {'defender_slot': 'MLB'}}}}}
        events = [{'type': 'snap_receive', 'quarterback_id': 'qb1'},
                  {'type': 'rpo_read', 'player_id': 'qb1', 'defender_id': 'lb1',
                   'choice': 'give' if branch == 'run' else 'pass'}]
        if branch == 'run':
            events.append({'type': 'handoff', 'kind': 'rpo_give', 'from': 'qb1', 'to': 'rb1'})
        else:
            events.extend([{'type': 'throw', 'target_id': 'wr1'},
                           {'type': 'catch', 'player_id': 'wr1', 'at': {'x': los + 2 * direction}}])
        result = {'schema_version': 'gridiron.autonomous-result.v1',
                  'events': events, 'participants': {'sackers': []},
                  'result': {'event': 'tackle', 'actual_family': branch, 'possession_team': 'GB',
                             'carrier_id': 'rb1' if branch == 'run' else 'wr1',
                             'final_ball_spot': {'x_yards': los + 4 * direction, 'y_yards': 26},
                             'yards_gained': 4, 'elapsed_seconds': 2, 'is_touchdown': False,
                             'turnover': False, 'fumble': None}}
        state = {'offense': 'A', 'defense': 'B', 'down': 2, 'togo': 7, 'yl': 60}
        return source, call, result, state

    def test_mesh_branch_reaches_typed_reducer_and_participant_attribution(self):
        for direction in (-1, 1):
            for branch in ('run', 'pass'):
                with self.subTest(direction=direction, branch=branch):
                    source, call, result, state = self.fixture(direction, branch)
                    mapped = source._map_scrimmage_result(
                        call, result, {}, {}, state, {'direction': direction, 'play_index': 1},
                        {'selection': 'pass'}, 'pass')
                    record = mapped['event_record']
                    self.assertEqual(record.event, 'run' if branch == 'run' else 'pass_complete')
                    self.assertEqual(record.call.intent, 'designed_run' if branch == 'run' else 'dropback')
                    self.assertEqual(mapped['row']['participants']['rusher_id'], 'rb1' if branch == 'run' else None)
                    self.assertEqual(mapped['row']['participants']['passer_id'], None if branch == 'run' else 'qb1')
                    self.assertEqual(mapped['row']['participants']['receiver_id'], None if branch == 'run' else 'wr1')
                    self.assertEqual(mapped['execution']['classification']['original_offensive_action']['family'], 'pass')
                    applied = source.apply_event(state, record)
                    self.assertEqual(applied.state_after, {**state, 'down': 3, 'togo': 3, 'yl': 56})
                    from execution_evidence import compact_live_execution
                    compact = compact_live_execution(mapped['execution'])
                    self.assertEqual(compact['result']['event_summary']['rpo_execution_events'], result['events'])

    def test_drive_box_score_and_independent_reconciliation(self):
        import copy
        import exact_scrimmage_check
        for direction in (-1, 1):
            for branch in ('run', 'pass'):
                with self.subTest(direction=direction, branch=branch):
                    source, call, result, state = self.fixture(direction, branch)
                    start = {**state, 'quarter': 4, 'clock': 1, 'dir': direction}
                    def produce(st, context):
                        return source._map_scrimmage_result(
                            call, result, {}, {}, st, context, {'selection': 'pass'}, 'pass')
                    plays, terminal = e1_drive.simulate(
                        start, 1, {}, 'rpo-stats', event_source=produce,
                        event_applier=source.apply_event, lifecycle_exact=True, warned_quarters=(4,))
                    self.assertIsNotNone(plays, terminal)
                    self.assertEqual(len(plays), 1)
                    exact_scrimmage_check.check(plays[0])
                    drive = {'offense_team': 'A', 'quarter_start': 4, 'clock_start': 1,
                             'end_quarter': 4, 'end_clock': 0, 'terminal': terminal,
                             'field_goal_made': None, 'plays': plays}
                    stats = game_stats.compute([drive], {'A': 0, 'B': 0})
                    team = stats['team']['A']
                    lines = {line['player_id']: line for line in stats['player']}
                    self.assertEqual(team.get('rush_att', 0), int(branch == 'run'))
                    self.assertEqual(team.get('pass_att', 0), int(branch == 'pass'))
                    if branch == 'run':
                        self.assertEqual(lines['rb1']['rushing']['att'], 1)
                        self.assertEqual(lines['rb1']['rushing']['yds'], 4)
                        bad = copy.deepcopy(plays[0])
                        bad['participants']['rusher_id'] = 'qb1'
                        with self.assertRaisesRegex(AssertionError, 'rpo_give_stat_actor'):
                            exact_scrimmage_check.check(bad)
                    else:
                        self.assertEqual(lines['qb1']['passing']['comp'], 1)
                        self.assertEqual(lines['qb1']['passing']['yds'], 4)
                        self.assertEqual(lines['wr1']['receiving']['rec'], 1)
                        self.assertEqual(lines['wr1']['receiving']['yds'], 4)

    def test_false_give_labels_and_contradictory_mesh_events_rejected(self):
        for mutation in ('missing_give', 'wrong_recipient', 'throw_after_give', 'wrong_branch', 'missing_read'):
            with self.subTest(mutation=mutation):
                _, call, result, _ = self.fixture()
                if mutation == 'missing_give':
                    result['events'].pop()
                elif mutation == 'wrong_recipient':
                    result['events'][-1]['to'] = 'wr1'
                elif mutation == 'throw_after_give':
                    result['events'].append({'type': 'throw', 'target_id': 'wr1'})
                elif mutation == 'wrong_branch':
                    result['result']['actual_family'] = 'pass'
                elif mutation == 'missing_read':
                    result['events'].pop(1)
                with self.assertRaisesRegex(ValueError, 'gridiron_rpo_'):
                    autonomous_game.classify_live_scrimmage_result(call, result)


if __name__ == '__main__':
    unittest.main()
