"""Cutoff-safe roster membership events from stored player-news evidence."""
import sqlite3
from datetime import timedelta

import pregame_snapshot
import roster_preflight


def attach_observed_elevations(snapshot, db, cutoff):
    """Attach stable-ID, cutoff-observed current-week practice-squad elevations."""
    week = int(snapshot['schedule']['week'])
    with sqlite3.connect(f'file:{db}?mode=ro', uri=True) as con:
        con.row_factory = sqlite3.Row
        for side in ('away', 'home'):
            roster = snapshot['rosters'][side]
            practice = {p['gsis_id'] for p in (roster.get('membership') or {}).get('players', [])
                        if p.get('status') == 'DEV' and p.get('gsis_id')}
            rows = con.execute('''SELECT u.update_id, u.player_id, u.published_utc, u.first_seen_utc,
                                         u.notes, p.nfl_gsis_id
                                  FROM nfl_player_news_updates u JOIN players p ON p.id = u.player_id
                                  WHERE u.team = ? AND u.match = 'crosswalk' AND u.headline = ?''',
                               (roster['team'], f'Elevated for Week {week}')).fetchall()
            events = []
            for row in rows:
                gsis = row['nfl_gsis_id']
                if gsis not in practice or 'practice squad' not in (row['notes'] or '').lower():
                    continue
                published = pregame_snapshot.parse_as_of(row['published_utc'])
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


