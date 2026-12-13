"""ESPN's current team roster as the canonical membership source for a snapshot.

ESPN files each player in a group: offense, defense and specialTeam are active; injuredReserveOrOut and
suspended are not playable; practiceSquad is not on the active roster. A player whose ESPN id has no
matching NFL id in our players table refuses the team. Nothing is guessed from names.
"""
import sqlite3

ESPN_TEAM_IDS = {'ARI': 22, 'ATL': 1, 'BAL': 33, 'BUF': 2, 'CAR': 29, 'CHI': 3, 'CIN': 4, 'CLE': 5, 'DAL': 6,
                 'DEN': 7, 'DET': 8, 'GB': 9, 'HOU': 34, 'IND': 11, 'JAX': 30, 'KC': 12, 'LV': 13, 'LAC': 24,
                 'LA': 14, 'LAR': 14, 'MIA': 15, 'MIN': 16, 'NE': 17, 'NO': 18, 'NYG': 19, 'NYJ': 20, 'PHI': 21,
                 'PIT': 23, 'SF': 25, 'SEA': 26, 'TB': 27, 'TEN': 10, 'WAS': 28}
GROUP_STATUS = {'offense': 'ACT', 'defense': 'ACT', 'specialTeam': 'ACT',
                'injuredReserveOrOut': 'RES', 'suspended': 'RES', 'practiceSquad': 'DEV'}
CACHE_SECONDS = 1800  # one roster request per team per 30 minutes, to stay clear of rate limits


def roster_url(team_code):
    return f'https://site.web.api.espn.com/apis/site/v2/sports/football/nfl/teams/{ESPN_TEAM_IDS[team_code]}/roster'


def nfl_scope_espn_ids(register):
    """{espn_id: gsis_id} for NFL-side ESPN ids, as the nflverse register lists them. Empty when no register is given."""
    if register is None:
        return {}
    out = {}
    for row in register[['gsis_id', 'espn_id']].dropna().itertuples():
        out[str(int(float(row.espn_id)))] = row.gsis_id
    return out


def gsis_by_espn_id(db_path, register=None):
    """ESPN id -> GSIS for NFL players. An id counts only when the nflverse register lists that same id under that same
    GSIS, so a college id is never read as an NFL id. A player's own espn_id is checked first; an extra id recorded as
    a source-key alias (player_source_ids, source 'espn') never overrides a mapping."""
    con = sqlite3.connect(f'file:{db_path}?mode=ro', uri=True)
    try:
        scope = nfl_scope_espn_ids(register)
        out = {str(e): g for e, g in con.execute(
            "select espn_id, nfl_gsis_id from players where league='nfl' and espn_id is not null and nfl_gsis_id is not null")
            if scope.get(str(e)) == g}
        for key, gsis in con.execute(
                "select s.source_player_key, p.nfl_gsis_id from player_source_ids s "
                "join players p on p.id = s.player_id "
                "where s.source='espn' and s.league='nfl' and p.nfl_gsis_id is not null"):
            if scope.get(str(key)) == gsis:
                out.setdefault(str(key), gsis)
        return out
    finally:
        con.close()


def membership_rows(roster, gsis_for):
    rows, unmatched = [], []
    for group in roster.get('athletes', []):
        status = GROUP_STATUS.get(group.get('position'))
        if status is None:
            raise ValueError(f"ESPN_GROUP_UNKNOWN:{group.get('position')}")
        for item in group.get('items', []):
            espn_id = str(item.get('id'))
            gsis = gsis_for.get(espn_id)
            if not gsis:
                unmatched.append({'espn_id': espn_id, 'name': item.get('fullName'), 'status': status})
                continue
            injuries = item.get('injuries') or []
            rows.append({'gsis_id': gsis, 'name': item.get('fullName'),
                         'position': (item.get('position') or {}).get('abbreviation'), 'status': status,
                         'status_description': (injuries[0].get('status') if injuries else None) or group.get('position'),
                         'espn_id': espn_id})
    return sorted(rows, key=lambda r: r['gsis_id']), unmatched
