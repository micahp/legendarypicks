from scripts.nfl_sequence import game_stats
from scripts.nfl_sequence import field_coordinates


def play(event, yards, **participants):
    return {
        'event_type': event,
        'state_before': {'offense_team': 'A', 'defense_team': 'B', 'yardline_100': 50},
        'outcome': {'yards_gained': yards, 'touchdown': False, 'turnover': event == 'interception'},
        'participants': {'attribution': 'autonomous_execution', 'passer_id': None,
                         'rusher_id': None, 'receiver_id': None, **participants},
    }


def drive(*plays):
    return {'offense_team': 'A', 'plays': plays, 'quarter_start': 1,
            'clock_start': 900, 'end_quarter': 1, 'end_clock': 850,
            'terminal': 'punt', 'field_goal_made': None}


def test_contact_depth_and_missing_evidence():
    a = play('run', 8, rusher_id='rb', first_contact_depth_yards=3)
    b = play('run', 2, rusher_id='rb')
    rows = game_stats.player_lines([drive(a, b)])
    assert rows[0]['rushing']['yards_after_contact'] == 5
    assert rows[0]['rushing']['contact_observed_attempts'] == 1
    assert rows[0]['rushing']['long'] == 8
    coverage = game_stats.statistical_availability([drive(a, b)], [], 'autonomous_execution')
    assert coverage['player']['rushing.yards_after_contact'] == {
        'status': 'partial', 'observed_plays': 1, 'eligible_plays': 2}


def test_sack_credit_and_team_defense():
    p = play('sack', -6, passer_id='qb', sacker_ids=['d1', 'd2'],
             sacker_0_side='B', sacker_1_side='B')
    teams = game_stats.team_stats([drive(p)], {'A': 0, 'B': 0})
    assert teams['B']['sacks'] == teams['A']['sacks_taken'] == 1
    assert teams['B']['defensive_sack_yds'] == 6
    coverage = game_stats.statistical_availability([drive(p)], [], 'autonomous_execution')
    assert coverage['team']['defensive_sacks']['status'] == 'observed'
    assert coverage['team']['defensive_sack_yards']['status'] == 'observed'
    rows = game_stats.player_lines([drive(p)])
    assert sum(row.get('defense', {}).get('sacks', 0) for row in rows) == 1
    assert sum(row.get('defense', {}).get('sack_yds', 0) for row in rows) == 6
    assert next(row for row in rows if row['player_id'] == 'qb')['passing']['sack_yds'] == -6


def test_nullified_play_excluded():
    p = play('run', 8, rusher_id='rb', first_contact_depth_yards=3)
    p['outcome']['penalty_enforcement'] = {'play_counts': False}
    assert game_stats.player_lines([drive(p)]) == []
    coverage = game_stats.statistical_availability([drive(p)], [], 'autonomous_execution')
    assert coverage['player']['rushing.yards_after_contact']['eligible_plays'] == 0


def test_kickoff_participation():
    event = {'participants': {'attribution': 'autonomous_execution',
                              'stat_actor_0_side': 'A',
                              'stat_facts': [{'player_id': 'k', 'role': 'stat_actor_0',
                                              'category': 'participation',
                                              'key': 'special_teams_snaps', 'value': 1}]}}
    assert game_stats.player_lines([], [event])[0]['participation']['special_teams_snaps'] == 1


def test_completed_air_yards_and_yac():
    p = play('pass_complete', 12, passer_id='qb', receiver_id='wr', catch_depth_yards=5)
    rows = {r['player_id']: r for r in game_stats.player_lines([drive(p)])}
    receiving = rows['wr']['receiving']
    assert receiving['completed_air_yds'] == 5
    assert receiving['yac'] == 7
    assert receiving['completed_air_yds'] + receiving['yac'] == receiving['yds']


def test_special_teams_coverage_requires_full_lineup():
    facts = [{'player_id': str(i), 'role': str(i), 'category': 'participation',
              'key': 'special_teams_snaps', 'value': 1} for i in range(22)]
    events = [{'participants': {'stat_facts': facts}}, {'participants': {}}]
    result = game_stats.statistical_availability([], events, 'autonomous_execution')
    assert result['player']['participation.special_teams_snaps'] == {
        'status': 'partial', 'observed_plays': 1, 'eligible_plays': 2}


def test_individual_kick_block():
    p = play('punt', 0, stat_actor_0_side='B', stat_facts=[
        {'player_id': 'd', 'role': 'stat_actor_0', 'category': 'defense',
         'key': 'kick_blocks', 'value': 1}])
    rows = game_stats.player_lines([drive(p)])
    assert rows[0]['defense']['kick_blocks'] == 1


def test_absolute_contact_coordinates_convert_for_both_directions_and_negative_gain():
    # Gridiron absolute LOS x is 80 moving +x and 20 moving -x.
    assert field_coordinates.offense_relative_depth_from_x(77, 80, 1) == -3
    assert field_coordinates.offense_relative_depth_from_x(23, 20, -1) == -3
    assert field_coordinates.offense_relative_depth_from_x(85, 80, 1) == 5
    assert field_coordinates.offense_relative_depth_from_x(15, 20, -1) == 5
    p = play('run', -5, rusher_id='rb', first_contact_depth_yards=-3)
    row = game_stats.player_lines([drive(p)])[0]
    assert row['rushing']['yds'] == -5
    assert row['rushing']['yards_after_contact'] == -2


def test_broken_tackle_and_extra_point_actor_attribution():
    p = play('run', 9, rusher_id='rb', stat_facts=[
        {'player_id': 'rb', 'role': 'carrier', 'category': 'diagnostics',
         'key': 'broken_tackles', 'value': 1}])
    d = drive(p)
    d['points_scored_on_drive'] = {'try': {
        'kind': 'extra_point', 'made': True, 'kicker_id': 'k',
        'kicker_details': {'name': 'Kicker', 'team': 'AAA', 'side': 'A'}}}
    rows = {row['player_id']: row for row in game_stats.player_lines([d])}
    assert rows['rb']['diagnostics']['broken_tackles'] == 1
    assert rows['k']['kicking']['extra_point_att'] == 1
    assert rows['k']['kicking']['extra_point_made'] == 1


def test_unavailable_contact_stat_is_not_reported_as_zero():
    p = play('run', 6, rusher_id='rb')
    availability = game_stats.statistical_availability([drive(p)], [], 'autonomous_execution')
    assert availability['player']['rushing.yards_after_contact'] == {
        'status': 'unavailable', 'observed_plays': 0, 'eligible_plays': 1}


def test_missing_fumble_return_yards_remains_unavailable_for_turnover():
    p = play('fumble_lost', 0, rusher_id='rb', recoverer_id='defender')
    p['outcome'].update({'fumble': True, 'turnover': True})
    availability = game_stats.statistical_availability([drive(p)], [], 'autonomous_execution')
    assert availability['player']['miscellaneous.fumble_return_yards'] == {
        'status': 'unavailable', 'observed_plays': 0, 'eligible_plays': 1}


def test_extra_point_block_is_in_team_and_player_stats_and_coverage():
    participants = {
        'stat_facts_complete': True,
        'stat_facts': [{'player_id': 'defender', 'role': 'blocker', 'category': 'defense',
                        'key': 'kick_blocks', 'value': 1}],
        'blocker_side': 'B',
    }
    d = drive()
    d['points_scored_on_drive'] = {
        'team': 'A',
        'try': {'kind': 'extra_point', 'made': False, 'stat_participants': participants,
                'execution': {'result': {'result': {'result': 'blocked'}}}},
    }
    teams = game_stats.team_stats([d], {'A': 0, 'B': 0})
    assert teams['B']['kick_blocks'] == 1
    rows = {row['player_id']: row for row in game_stats.player_lines([d])}
    assert rows['defender']['defense']['kick_blocks'] == 1
    availability = game_stats.statistical_availability([d], [], 'autonomous_execution')
    assert availability['team']['kick_blocks'] == {
        'status': 'observed', 'observed_plays': 1, 'eligible_plays': 1}


def test_return_touchdown_false_is_observed_not_partial():
    p = play('punt', 0, returner_id='returner')
    p['outcome'].update({'punt_return': True, 'return_yards': 4, 'return_touchdown': False})
    coverage = game_stats.statistical_availability([drive(p)], [], 'autonomous_execution')
    assert coverage['player']['returning.td'] == {
        'status': 'observed', 'observed_plays': 1, 'eligible_plays': 1}


def test_ceg_without_player_contact_facts_keeps_extended_stats_unavailable():
    p = play('run', 5, rusher_id='rb')
    p['participants']['attribution'] = 'ceg_player_aware'
    stats = game_stats.compute([drive(p)], {'A': 0, 'B': 0})
    assert stats['statistical_availability']['player']['rushing.yards_after_contact'] == {
        'status': 'unavailable', 'observed_plays': 0, 'eligible_plays': 1}
    assert stats['statistical_availability']['player']['defense.tackles']['status'] == 'unavailable'
