"""Focused live call-boundary regression. Synthetic input artifacts, real Field,
Policy, roster-role resolution, bridge and pinned Node execution."""
import os
from pathlib import Path
from unittest.mock import Mock
import pytest

import autonomous_game
import gridiron_bridge as bridge
import participation_field as pf
from shared_participation import Policy
from test_participation_field import _data, _roster, _player


@pytest.fixture
def prepared_game(monkeypatch):
    offense = _roster() + [_player(role.lower(), role) for role in ('LT', 'LG', 'C', 'RG', 'RT')]
    defense = [_player('d-' + role, role) for role in
               ('LDE', 'LDT', 'RDT', 'RDE', 'MLB', 'WLB', 'NB', 'LCB', 'RCB', 'SS', 'FS')]
    field = pf.Field(_data(seasons=[2024]), 'a' * 64)
    resolved = {'home': {'rows': offense}, 'away': {'rows': defense}}
    snapshot = {'snapshot_sha256': 'b' * 64, 'evaluation': {'verified': False},
                'schedule': {'home_team': 'MIN', 'away_team': 'SF', 'season': 2026,
                             'week': 2, 'game_id': 'fixture-personnel-first'},
                'rosters': {'home': {'players': offense}, 'away': {'players': defense}}}
    ratings = {p['gsis_id']: {'ratings': {k: 70 for k in bridge.SCRIMMAGE_RATING_KEYS},
                             'physics': {'mass': 90}} for p in offense + defense}
    monkeypatch.setattr(bridge.pregame_snapshot, 'load_frozen_snapshot', lambda _path: snapshot)
    monkeypatch.setattr(bridge.v1_complete_roster, 'eligible_rows', lambda r: list(r['rows']))
    monkeypatch.setattr(bridge.v1_complete_roster, 'eligible_ids',
                        lambda r: {p['gsis_id'] for p in r['rows']})
    monkeypatch.setattr(bridge, '_profile', lambda *_: {'pass_rate': .5})
    monkeypatch.setattr(bridge, '_ratings', lambda _: (ratings, {'schema': 'synthetic_fixture'}))
    policy = Policy.__new__(Policy)
    policy.field, policy.rosters, policy.qbs = field, {'MIN': offense}, {'MIN': 'qb1'}
    policy.previous, policy.update, policy.provenance = {}, None, {'entry_current': False}
    game = object.__new__(autonomous_game.AutonomousGameExecution)
    game.seed, game.team_by_side, game.participation = 17, {'A': 'MIN', 'B': 'SF'}, policy
    game.snapshot_path, game.field, game.participation_sha256 = 'synthetic', field, field.sha256
    game.profile_paths, game.playbook_manifest = 'synthetic', 'synthetic'
    game._actor_resolved_rosters = resolved
    game._rating_profile_path = lambda: 'synthetic'
    state = {'offense': 'A', 'defense': 'B', 'quarter': 1, 'clock': 600,
             'down': 2, 'togo': 7, 'yl': 50, 'offense_direction': 1}
    if os.environ.get('GRIDIRON_TEST_EXACT') == '1':
        state['exact_legal_placement'] = True
    return game, state, offense


@pytest.mark.parametrize('family', ['run', 'pass'])
def test_full_lineup_before_family_and_real_engine(prepared_game, family):
    game, state, _ = prepared_game
    observed = []
    def choose(situation, side, play_index, personnel):
        assert situation == state and side == 'A' and play_index == 1
        assert not game.participation.previous
        assert personnel['personnel'] == '11' and personnel['formation'] == 'singleback_11'
        assert personnel['supported_families'] == ('run', 'pass')
        assert len(set(personnel['offense_lineup'].values()) | set(personnel['defense_lineup'].values())) == 22
        observed.append(personnel)
        return family
    game._choose_family = choose
    call, provenance, selected = game._prepare_scrimmage_call(state, 'A', 1, 'gridiron')
    assert len(observed) == 1 and provenance['family_selection_after_lineup']
    assert observed[0]['offense_lineup'] == call['offense']['lineup']
    assert observed[0]['defense_lineup'] == call['defense']['lineup']
    assert call['offense']['call']['family'] == family
    assert set(selected['slots']) | {selected['qb1']} <= set(call['offense']['lineup'].values())
    assert not game.participation.previous
    root = os.environ.get('GRIDIRON_ENGINE_TEST_ROOT')
    if not root:
        pytest.skip('native pinned engine checkout not provided')
    assert (Path(root) / 'engine/autonomous/slc-server.js').is_file()
    kwargs = {'exact_legal_placement': True} if state.get('exact_legal_placement') else {}
    with bridge.GridironSession(root, player_evaluation_mode='shared_snapshot', **kwargs) as session:
        result, timing = session.play(call)
    assert result['status'] == 'complete'
    assert result['diagnostics']['reconciliation']['ok']
    assert result['diagnostics']['assignments_executed'] == 22
    assert any(e['type'] == 'snap' for e in result['events'])
    assert result['events'][-1]['type'] == 'whistle'
    game._commit_scrimmage_participation(selected, result)
    assert game.participation.previous['MIN'] == selected
    print({'family': family, 'pin': timing['engine_commit'], 'events': len(result['events'])})


def test_unsupported_family_and_incomplete_unit_fail_before_execution(prepared_game):
    game, state, offense = prepared_game
    with pytest.raises(ValueError, match='gridiron_bridge_family_unsupported'):
        game._prepare_scrimmage_call(state, 'A', 1, 'gridiron', forced_family='rpo')
    assert not game.participation.previous
    game._choose_family = Mock(return_value='run')
    offense[:] = [p for p in offense if p['pos_abb'] != 'C']
    with pytest.raises(ValueError, match='gridiron_missing_line_role:C'):
        game._prepare_scrimmage_call(state, 'A', 1, 'gridiron')
    game._choose_family.assert_not_called()
    assert not game.participation.previous


def test_only_executed_snap_commits_participation(prepared_game):
    game, state, _ = prepared_game
    _, _, selected = game._prepare_scrimmage_call(state, 'A', 1, 'two_point_gridiron', forced_family='run')
    game._commit_scrimmage_participation(selected, {'events': [{'type': 'penalty'}, {'type': 'whistle'}]})
    assert not game.participation.previous
    game._commit_scrimmage_participation(selected, {'events': [{'type': 'snap'}, {'type': 'whistle'}]})
    assert game.participation.previous['MIN'] == selected
    _, _, following = game._prepare_scrimmage_call(state, 'A', 2, 'gridiron', forced_family='run')
    for pid in set(selected['lineup']) & set(following['lineup']):
        if pid not in following['selection'].get('entrants', []):
            assert following['lineup'][pid] >= 1
    assert game.participation.previous['MIN'] == selected


@pytest.mark.parametrize('down,decision', [(2, None), (4, 'go'), (4, 'punt')])
def test_actual_event_source_orders_personnel_selection_and_execution(prepared_game, down, decision):
    game, state, _ = prepared_game
    state = dict(state, down=down)
    game.snapshot = {'schedule': {'game_id': 'fixture-personnel-first'}}
    game._select_fourth_down = Mock(return_value=(decision, {}))
    sequence = []
    def choose(situation, side, play_index, personnel):
        assert side == 'A' and play_index == 1 and situation['down'] == down
        assert not game.participation.previous
        assert len(personnel['offense_lineup']) == len(personnel['defense_lineup']) == 11
        sequence.append(('choose', personnel))
        return 'run'
    def play(call):
        assert sequence[0][0] == 'choose'
        assert call['offense']['lineup'] == sequence[0][1]['offense_lineup']
        assert call['defense']['lineup'] == sequence[0][1]['defense_lineup']
        sequence.append(('play', call))
        return {'events': [{'type': 'snap'}]}, {}
    game._choose_family = choose
    game.session = Mock()
    game.session.play.side_effect = play
    game._map_scrimmage_result = Mock(return_value={'event': 'run'})
    result = game.event_source(state, {'play_index': 1, 'direction': 1})
    if decision == 'punt':
        assert result['event'] == 'punt'
        assert not sequence and not game.participation.previous
        game.session.play.assert_not_called()
    else:
        assert result['event'] == 'run'
        assert [step[0] for step in sequence] == ['choose', 'play']
        assert game.participation.previous['MIN']['group'] == '11'
        game._map_scrimmage_result.assert_called_once()
