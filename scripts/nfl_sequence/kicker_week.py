"""Kicker rows for the teams of one game, built at snapshot time so the kicker table cannot lag the games it serves.

Every decision is made as of the snapshot cutoff, never kickoff. A depth chart published after the cutoff is not used.

The rule, per team:
  1. The latest place-kicker depth chart published at or before the cutoff. It must be no more than 7 days old at the
     cutoff, and the game must not have started yet.
  2. The first kicker in depth order who is ACT on the club's official roster and not listed Out.
  3. Otherwise the single ACT kicker on that roster and not listed Out.
  4. Otherwise the single DEV (practice-squad) kicker not listed Out. This is a PROJECTED elevation: nothing in the
     snapshot confirms that he will be elevated, so the row says so.
  5. Otherwise refuse. A team with no row is never guessed.

Injured practice-squad players carry status DEV_INJ on the roster. They are never a kicker candidate.

Team codes here are nflverse codes (LA, WAS). The caller converts club roster keys with scripts.nfl_team_codes.
"""
import csv
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

DEPTH_MAX_AGE = timedelta(days=7)
ELIGIBLE_STATUSES = ('ACT', 'DEV')  # DEV_INJ is excluded on purpose
BASIS_DEPTH = 'depth_chart'
BASIS_SINGLE_ACT = 'single_act_kicker'
BASIS_PROJECTED_ELEVATION = 'projected_practice_squad_elevation'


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


def assign(cutoff, kickoffs, depth, eligible, out):
    """One row per team in `kickoffs`: {team, gsis_id, basis, evidence}. Refuses, listing every team it cannot place.

    cutoff: the snapshot's as-of time (UTC). kickoffs: {team: kickoff UTC}. depth: rows from load_depth_kickers.
    eligible: {team: {gsis_id: roster status}} from the official club roster captured for this snapshot.
    out: set of gsis_ids listed Out on the injury report as of the cutoff.
    """
    cutoff = cutoff.astimezone(timezone.utc)
    rows, refused = [], []
    for team, kickoff in sorted(kickoffs.items()):
        if kickoff <= cutoff:
            refused.append(f'{team}: kickoff {kickoff.isoformat()} is not after the cutoff')
            continue
        known = [d for d in depth if d[1] == team and d[0] <= cutoff]
        roster = eligible.get(team, {})
        if not known:
            refused.append(f'{team}: no place-kicker depth chart published at or before the cutoff')
            continue
        latest = max(d[0] for d in known)
        if cutoff - latest > DEPTH_MAX_AGE:
            refused.append(f'{team}: latest depth chart {latest.isoformat()} is more than 7 days before the cutoff')
            continue
        ranked = sorted((rank, gsis) for published, t, rank, gsis in depth if t == team and published == latest)
        pick = next((gsis for _rank, gsis in ranked
                     if roster.get(gsis) == 'ACT' and gsis not in out), None)
        basis = BASIS_DEPTH
        if pick is None:
            active = [g for g, status in roster.items() if status == 'ACT' and g not in out]
            practice = [g for g, status in roster.items() if status == 'DEV' and g not in out]
            if len(active) == 1:
                pick, basis = active[0], BASIS_SINGLE_ACT
            elif not active and len(practice) == 1:
                pick, basis = practice[0], BASIS_PROJECTED_ELEVATION
            else:
                refused.append(f'{team}: {len(active)} ACT and {len(practice)} practice-squad kickers, none resolvable')
                continue
        depth_rank = next((rank for rank, gsis in ranked if gsis == pick), None)
        rows.append({
            'team': team, 'gsis_id': pick, 'basis': basis,
            'evidence': {
                'cutoff_utc': cutoff.isoformat(), 'kickoff_utc': kickoff.isoformat(),
                'depth_published_utc': latest.isoformat(), 'depth_rank': depth_rank,
                'roster_status': roster.get(pick), 'listed_out': pick in out,
                'elevation_confirmed': False if basis == BASIS_PROJECTED_ELEVATION else None,
            },
        })
    if refused:
        raise KickerRowError('KICKER_ROWS_REFUSED: ' + '; '.join(refused))
    return rows


def extend_table(base, season, week, rows):
    """A copy of the kicker table with this week's team rows added. Refuses if a row for the team and week exists."""
    existing = {(r[1], r[2]) for r in base['assignments'] if r[0] == season}
    new = []
    for row in rows:
        if (week, row['team']) in existing:
            raise KickerRowError(f"KICKER_ROW_ALREADY_PINNED: {season} week {week} {row['team']}")
        new.append([season, week, row['team'], row['gsis_id']])
    table = dict(base)
    table['assignments'] = sorted(base['assignments'] + new)
    table['assigned_without_history'] = sorted(
        set(base['assigned_without_history']) | {r['gsis_id'] for r in rows if r['gsis_id'] not in base['kickers']})
    return table, new
