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
