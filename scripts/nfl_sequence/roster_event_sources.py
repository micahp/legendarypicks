"""Cutoff-safe roster membership events from stored player-news evidence."""
import re
import sqlite3
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pregame_snapshot
import roster_preflight


WEEK_HEADLINE = re.compile(r'\bweek\s+(\d+)\b', re.I)


def _previous_kickoff(con, team, before):
    """UTC kickoff of the team's last scheduled game before `before` (nfl_schedule gametime is US Eastern)."""
    from scripts import nfl_team_codes
    eastern, want, latest = ZoneInfo('America/New_York'), nfl_team_codes.to_db(team), None
    try:
        rows = con.execute("SELECT gameday, gametime, home_team, away_team FROM nfl_schedule "
                           "WHERE gameday IS NOT NULL AND gametime IS NOT NULL").fetchall()
    except sqlite3.OperationalError as exc:
        if 'no such table' not in str(exc):
            raise
        return None  # no schedule: a headline without a week cannot be scoped, so it is not used
    for row in rows:
        if want not in (nfl_team_codes.to_db(row['home_team']), nfl_team_codes.to_db(row['away_team'])):
            continue
        kick = datetime.strptime(f"{row['gameday']} {row['gametime']}", '%Y-%m-%d %H:%M').replace(
            tzinfo=eastern).astimezone(timezone.utc)
        if kick < before and (latest is None or kick > latest):
            latest = kick
    return latest


def attach_observed_elevations(snapshot, db, cutoff):
    """Attach stable-ID, cutoff-observed current-game practice-squad elevations.

    RotoWire words elevations many ways ("Elevated for Week 15", "Elevated from practice squad",
    "Gets elevated for Week 15", "Elevated for MNF"). Any headline with "elevat" whose notes name the
    practice squad counts. A headline naming another week does not. One without a week counts when it
    was published after the team's previous kickoff, since an elevation lasts one game. Week 15 2026:
    PIT's Badgley ("Elevated from practice squad", 12-19) was missed by the old exact-headline match.
    """
    week = int(snapshot['schedule']['week'])
    kickoff_text = snapshot['schedule'].get('scheduled_kickoff_utc')
    kickoff = pregame_snapshot.parse_as_of(kickoff_text) if kickoff_text else cutoff
    with sqlite3.connect(f'file:{db}?mode=ro', uri=True) as con:
        con.row_factory = sqlite3.Row
        for side in ('away', 'home'):
            roster = snapshot['rosters'][side]
            practice = {p['gsis_id'] for p in (roster.get('membership') or {}).get('players', [])
                        if p.get('status') == 'DEV' and p.get('gsis_id')}
            previous = 'unread'
            rows = con.execute('''SELECT u.update_id, u.player_id, u.published_utc, u.first_seen_utc,
                                         u.headline, u.notes, p.nfl_gsis_id
                                  FROM nfl_player_news_updates u JOIN players p ON p.id = u.player_id
                                  WHERE u.team = ? AND u.match = 'crosswalk'
                                    AND lower(u.headline) LIKE ?''',
                               (roster['team'], '%elevat%')).fetchall()
            events = []
            for row in rows:
                gsis = row['nfl_gsis_id']
                if gsis not in practice or 'practice squad' not in (row['notes'] or '').lower():
                    continue
                named = WEEK_HEADLINE.search(row['headline'] or '')
                published = pregame_snapshot.parse_as_of(row['published_utc'])
                if named:
                    if int(named.group(1)) != week:
                        continue
                else:
                    if previous == 'unread':
                        previous = _previous_kickoff(con, roster['team'], kickoff)
                    if previous is None or published <= previous:
                        continue
                observed = pregame_snapshot.parse_as_of(row['first_seen_utc'])
                if published > cutoff or observed > cutoff:
                    continue
                # Refuse to infer current membership if a later, cutoff-visible
                # roster update may have superseded the elevation.
                later = con.execute('''SELECT published_utc, first_seen_utc, headline, notes
                                       FROM nfl_player_news_updates WHERE player_id = ?''',
                                    (row['player_id'],)).fetchall()
                conflicting = False
                for update in later:
                    if not update['published_utc'] or not update['first_seen_utc']:
                        continue
                    at = pregame_snapshot.parse_as_of(update['published_utc'])
                    seen = pregame_snapshot.parse_as_of(update['first_seen_utc'])
                    text = ((update['headline'] or '') + ' ' + (update['notes'] or '')).lower()
                    if published < at <= cutoff and seen <= cutoff and any(
                            phrase in text for phrase in ('revert', 'released', 'waived', 'inactive',
                                                          'injured reserve', 'suspended')):
                        conflicting = True
                        break
                if conflicting:
                    continue
                # The resolver accepts whole seconds. Round upward so a
                # fractional observed timestamp is never backdated.
                whole = observed.replace(microsecond=0)
                if observed.microsecond:
                    whole += timedelta(seconds=1)
                if whole > cutoff:
                    continue
                stamp = whole.strftime('%Y-%m-%dT%H:%M:%SZ')
                event_id = f'rotowire-elevation-{row["update_id"]}-{gsis}'
                events.append({'id': event_id, 'kind': 'elevation', 'gsis_id': gsis,
                               'observed_utc': stamp, 'effective_utc': stamp,
                               'source': 'nfl_player_news_updates.crosswalk',
                               'source_update_id': row['update_id'],
                               'published_utc': row['published_utc'],
                               'first_seen_utc': row['first_seen_utc']})
            # One elevation per player. Repeated reports of the same elevation keep the earliest observation;
            # two elevations for one player would read as a contradiction and block the roster.
            earliest = {}
            for event in events:
                current = earliest.get(event['gsis_id'])
                if current is None or (event['observed_utc'], event['id']) < (current['observed_utc'], current['id']):
                    earliest[event['gsis_id']] = event
            roster['membership_events'] = sorted(earliest.values(), key=lambda e: (e['observed_utc'], e['id']))


def attach_roster_evidence(snapshot, db, cutoff, weekly_rows, source):
    """The one roster-evidence step both snapshot builders run: weekly membership, then cutoff-visible elevations.
    Roster resolution and sealing come after this in each builder."""
    roster_preflight.attach_membership(snapshot, weekly_rows, source)
    attach_observed_elevations(snapshot, db, cutoff)
    return snapshot


