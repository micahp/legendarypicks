"""Kicker rows for the teams of one game, built at snapshot time so the kicker table cannot lag the games it serves.

The rule, per team and kickoff. An active kicker always comes before a practice-squad kicker.
  1. The latest place-kicker depth chart published before kickoff. It must be no more than 7 days old.
  2. The first kicker in depth order who is ACT on the club's official roster and not listed Out.
  3. Otherwise the single ACT kicker on that roster and not listed Out.
  4. Otherwise the single DEV (practice-squad, elevated for the game) kicker not listed Out.
  5. Otherwise refuse. A team with no row is never guessed.

Team codes here are nflverse codes (LA, WAS). The caller converts club roster keys with scripts.nfl_team_codes.
"""
import csv
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

DEPTH_MAX_AGE = timedelta(days=7)
ELIGIBLE = ('ACT', 'DEV')  # roster statuses that can be a kicker at all; ACT always comes first


class KickerRowError(ValueError):
    pass


def _utc(text):
    return datetime.fromisoformat(str(text).replace('Z', '+00:00')).astimezone(timezone.utc)


def kickoff_utc(gameday, gametime):
    local = datetime.fromisoformat(f'{gameday}T{gametime}').replace(tzinfo=ZoneInfo('America/New_York'))
    return local.astimezone(timezone.utc)


def load_games(path, season, game_ids):
    """{nflverse team: kickoff UTC} for the teams in the named games, or refuse if a game is missing."""
    found, kickoffs = set(), {}
    with open(path, newline='', encoding='utf-8') as handle:
        for row in csv.DictReader(handle):
            if int(row['season']) != season:
                continue
            game_id = f"{row['season']}_{int(row['week']):02d}_{row['away_team']}_{row['home_team']}"
            if game_id not in game_ids:
                continue
            found.add(game_id)
            when = kickoff_utc(row['gameday'], row['gametime'])
            kickoffs[row['home_team']] = when
            kickoffs[row['away_team']] = when
    missing = sorted(set(game_ids) - found)
    if missing:
        raise KickerRowError(f'KICKER_GAME_NOT_IN_SCHEDULE: {missing}')
    return kickoffs


def load_depth_kickers(path):
    """[(published UTC, team, rank, gsis_id)] for place kickers, from an nflverse depth chart file."""
    import pyarrow.parquet as pq
    table = pq.read_table(path, columns=['dt', 'team', 'gsis_id', 'pos_abb', 'pos_rank']).to_pydict()
    return [(_utc(table['dt'][i]), table['team'][i], int(table['pos_rank'][i]), table['gsis_id'][i])
            for i in range(len(table['dt'])) if table['pos_abb'][i] == 'PK' and table['gsis_id'][i]]


def assign(kickoffs, depth, eligible, out):
    """Rows [season-less (team, gsis_id, basis)] for the teams in `kickoffs`.

    kickoffs: {team: kickoff UTC}. depth: rows from load_depth_kickers. eligible: {team: {gsis_id: roster status}} with
    only ACT and DEV kickers. out: set of gsis_ids listed Out on the injury report.
    """
    rows, refused = [], []
    for team, kickoff in sorted(kickoffs.items()):
        before = [d for d in depth if d[1] == team and d[0] <= kickoff]
        roster = eligible.get(team, {})
        if not before:
            refused.append(f'{team}: no place-kicker depth chart published before kickoff')
            continue
        latest = max(d[0] for d in before)
        if kickoff - latest > DEPTH_MAX_AGE:
            refused.append(f'{team}: depth chart {latest.isoformat()} is more than 7 days before kickoff')
            continue
        ranked = sorted((rank, gsis) for published, t, rank, gsis in depth if t == team and published == latest)
        pick = next((gsis for _rank, gsis in ranked if roster.get(gsis) == 'ACT' and gsis not in out), None)
        basis = 'depth_chart'
        if pick is None:
            active = [gsis for gsis, status in roster.items() if status == 'ACT' and gsis not in out]
            practice = [gsis for gsis, status in roster.items() if status == 'DEV' and gsis not in out]
            if len(active) == 1:
                pick, basis = active[0], 'single_act_kicker'
            elif not active and len(practice) == 1:
                pick, basis = practice[0], 'elevated_practice_squad_kicker'
            else:
                refused.append(f'{team}: {len(active)} ACT and {len(practice)} practice-squad kickers, none resolvable')
                continue
        rows.append((team, pick, basis))
    if refused:
        raise KickerRowError('KICKER_ROWS_REFUSED: ' + '; '.join(refused))
    return rows


def extend_table(base, season, week, rows):
    """A copy of the kicker table with this week's team rows added. Refuses if any row already exists."""
    existing = {(r[1], r[2]) for r in base['assignments'] if r[0] == season}
    new = []
    for team, gsis, _basis in rows:
        if (week, team) in existing:
            raise KickerRowError(f'KICKER_ROW_ALREADY_PINNED: {season} week {week} {team}')
        new.append([season, week, team, gsis])
    table = dict(base)
    table['assignments'] = sorted(base['assignments'] + new)
    table['assigned_without_history'] = sorted(set(base['assigned_without_history'])
                                               | {gsis for _t, gsis, _b in rows if gsis not in base['kickers']})
    return table, new
