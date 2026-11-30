from scripts.nfl_sequence import game_stats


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
    rows = game_stats.player_lines([drive(p)])
    assert sum(row.get('defense', {}).get('sacks', 0) for row in rows) == 1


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
