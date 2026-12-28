"""Participant checks for the V1 Complete live-play path.

The snapshot's resolved roster is the source of eligibility, read the same way
every model reads it (V2's kicker rule): an official participant, or a projected
practice-squad elevation that the snapshot assigned to a role. V1 Complete adds
no eligibility rule of its own (Micah 2026-12-22).
"""
from types import MappingProxyType


def eligible_ids(resolved_team):
    if resolved_team.get('schema') != 'lp-nfl-resolved-roster-2':
        raise ValueError('v1_complete_roster_schema_missing')
    if resolved_team.get('blocks'):
        raise ValueError('v1_complete_roster_blocked:' + ','.join(resolved_team['blocks']))
    players = resolved_team.get('players')
    if not isinstance(players, list):
        raise ValueError('v1_complete_roster_players_missing')
    by_id = {}
    for player in players:
        player_id = player.get('gsis_id')
        if not player_id:
            raise ValueError('v1_complete_roster_player_id_missing')
        valid = (player.get('official_eligible') is True
                 or (player.get('projected_participant') is True
                     and player.get('projection_status') == 'PROJECTED_ELEVATION'))
        if player_id in by_id and by_id[player_id] != valid:
            raise ValueError('v1_complete_roster_conflicting_eligibility:' + player_id)
        by_id[player_id] = valid
    for role in resolved_team.get('roles', []):
        if role.get('required') and (role.get('status') not in ('ASSIGNED', 'PROJECTED')
                                     or not by_id.get(role.get('gsis_id'), False)):
            raise ValueError('v1_complete_roster_unresolved_role:' + str(role.get('role')))
    return frozenset(player_id for player_id, valid in by_id.items() if valid)


def eligible_rows(resolved_team):
    """Immutable, team-specific eligible positions; published depth ranks sort first."""
    allowed = eligible_ids(resolved_team)
    ranks = [p['depth_rank'] for p in resolved_team['players'] if p.get('depth_rank') is not None]
    unranked = max(ranks, default=0) + 1
    rows = []
    for player in resolved_team['players']:
        if player['gsis_id'] in allowed:
            rank = player.get('depth_rank')
            rows.append(MappingProxyType({
                'gsis_id': player['gsis_id'], 'player_name': player['name'],
                'pos_abb': player['pos'], 'pos_rank': rank if type(rank) is int and rank > 0 else unranked,
                'team': resolved_team['team'], 'rank_source': 'published_depth' if rank else 'unranked_sort_only',
            }))
    return tuple(rows)


def require_participants(resolved_team, selected_ids):
    allowed = eligible_ids(resolved_team)
    for player_id in selected_ids:
        if player_id not in allowed:
            raise ValueError('v1_complete_roster_ineligible_participant:' + str(player_id))
    return allowed


def participant_validator(resolved):
    """Make a per-play check for the existing SLC pre-event participant chooser.

    This covers the player records that chooser returns. Other selection paths,
    including defense and special teams, still need their own checks.
    """
    allowed = {side: eligible_ids(resolved[side]) for side in ('home', 'away')}

    def validate(offense, pre_event):
        if offense not in ('A', 'B'):
            raise ValueError('v1_complete_roster_unknown_offense:' + str(offense))
        side = 'home' if offense == 'A' else 'away'
        if pre_event is None:
            return
        for value in pre_event.values():
            if isinstance(value, dict) and 'gsis_id' in value and value['gsis_id'] not in allowed[side]:
                raise ValueError('v1_complete_roster_ineligible_participant:' + str(value['gsis_id']))

    return validate
