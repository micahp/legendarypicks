"""Normalize cutoff-observed official club logs for the existing roster resolver.

Only explicit actions and exact unique GSIS matches are admitted. Unknown prose,
same-day baseline ambiguity and conflicting actions remain visible blockers.
ESPN is compared offline, not queried. This candidate does not certify coverage.
"""
import gzip
import hashlib
import re
import sqlite3
from contextlib import closing
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path

import official_team_transactions as official
import transaction_replay as tr
from scripts import nfl_team_codes

# Keep patterns narrow. Both verb-first (Rams) and player-first (Chiefs) forms.
ACTIVE = r'(?:the |an )?(?:active roster(?: contract)?|53-man roster)'
RESERVE = r'(?:the )?(?:injured reserve|reserve/injured|reserve/pup|reserve/nfi|reserve)(?: list)?'
PS = r'(?:the )?practice squad'
RULES = (
    ('elevation', r'Activated (.+?) from ' + PS + r' \(standard elevation\)'),
    ('elevation', r'(.+?) activated via standard elevation'),
    ('signing_active', r'Signed (.+?) from ' + PS + r' to ' + ACTIVE),
    ('signing_active', r'Signed (.+?) to ' + ACTIVE + r'(?: from ' + PS + r"| off .+?practice squad)?"),
    ('signing_active', r'(.+?) signed to ' + ACTIVE + r'(?: from ' + PS + r')?'),
    ('signing_active', r'Signed free agent (.+)'),
    ('signing_practice', r'Signed (.+?) to ' + PS + r'(?: \(veteran\))?'),
    ('signing_practice', r'(.+?) signed to ' + PS),
    ('ir', r'Placed (.+?) on ' + RESERVE),
    ('ir', r'(.+?) placed on ' + RESERVE),
    ('activation', r'Activated (.+?) from ' + RESERVE),
    ('activation', r'(.+?) activated from ' + RESERVE),
    ('release', r'(?:Waived/No Recall|Waived|Released) (.+)'),
    ('release', r'(.+?) (?:waived|released|practice squad contracts? terminated)'),
    ('release', r'Terminated \(by club\) (.+?) from ' + PS),
    ('release', r'Terminated \(by club\) from ' + PS + r' (.+)'),
    ('return_to_practice', r'Designated (.+?) (?:for return|to return to practice)'),
    ('return_to_practice', r'(.+?) (?:designated to return to practice|returned to practice)'),
)


def clauses(text):
    # Initials such as E.J. Smith are not sentence boundaries.
    return [s.strip().rstrip('.') for s in re.split(r'(?<!\b[A-Z])\.\s+(?=[A-Z])|;\s*', text) if s.strip()]


def normalize(text, identities):
    result, gaps = [], []
    for clause in clauses(text):
        match = next(((kind, m.group(1)) for kind, pattern in RULES
                      if (m := re.fullmatch(pattern, clause, re.I))), None)
        if match is None:
            gaps.append({'reason': 'unsupported_official_description', 'description': clause})
            continue
        kind, names = match
        for raw in re.split(r',\s*|\s+(?:and|&)\s+', names):
            name = tr.POSITION.sub('', re.sub(r'\s*\([A-Z]+\)$', '', raw.strip())).strip()
            matches = identities.get(tr.name_key(name), [])
            if len(matches) != 1 or not matches[0]['position']:
                gaps.append({'reason': 'unresolved_or_ambiguous_identity', 'description': clause, 'name': name})
                continue
            result.append((kind, matches[0]))
    return result, gaps


def load_events(db, team, baseline_at, cutoff, game_id, gameday, previous_gameday):
    team = nfl_team_codes.to_db(team)
    start, end = tr.utc(baseline_at), tr.utc(cutoff)
    if start > end:
        raise ValueError('ROSTER_BASELINE_AFTER_CUTOFF')
    gaps, events = [], []
    with closing(sqlite3.connect(Path(db).resolve(strict=True).as_uri() + '?mode=ro', uri=True)) as con:
        con.row_factory = sqlite3.Row
        if not con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='official_team_transaction_observations'").fetchone():
            return {'events': [], 'unresolved': [{'reason': 'official_transaction_catalog_missing'}], 'source': 'official_team'}
        records = con.execute("""
            SELECT o.*, c.html_gzip FROM official_team_transaction_observations o
            JOIN official_team_transaction_content c ON c.sha256=o.sha256
            WHERE team=? AND season=?
        """, (team, int(game_id.split('_')[0]))).fetchall()
        valid = [r for r in records if start < tr.utc(r['observed_utc']) <= end and tr.utc(tr.z(tr.utc(r['observed_utc']))) <= end]
        if not valid:
            return {'events': [], 'unresolved': [{'reason': 'official_transaction_capture_missing_at_cutoff'}], 'source': 'official_team'}
        capture = max(valid, key=lambda r: tr.utc(r['observed_utc']))
        raw = gzip.decompress(capture['html_gzip'])
        if hashlib.sha256(raw).hexdigest() != capture['sha256']:
            raise ValueError('OFFICIAL_TRANSACTION_HASH_MISMATCH')
        rows = official.parse_log(raw.decode('utf-8'), capture['season'])
        identities = {}
        for row in con.execute("SELECT name,nfl_gsis_id,position FROM players WHERE league='nfl' AND nfl_gsis_id IS NOT NULL"):
            identities.setdefault(tr.name_key(row['name']), []).append(dict(row))
        observed = tr.utc(capture['observed_utc'])
        if min(day for day, _ in rows) > start.date().isoformat():
            gaps.append({'reason': 'official_log_does_not_reach_baseline'})
        seen = set()
        for day, text in rows:
            source_day = date.fromisoformat(day)
            if source_day < start.date():
                continue
            if source_day == start.date() or source_day > observed.date():
                gaps.append({'reason': 'ambiguous_baseline_or_future_effective_day', 'date': day, 'description': text})
                continue
            normalized, errors = normalize(text, identities)
            gaps.extend(dict(e, date=day) for e in errors)
            # A date-only US transaction is known effective no later than the
            # following UTC noon or observation, whichever came first.
            effective = min(observed, datetime.combine(source_day + timedelta(days=1), time(12), timezone.utc))
            for kind, person in normalized:
                if kind == 'elevation':
                    if previous_gameday is None:
                        gaps.append({'reason': 'elevation_game_scope_unknown', 'date': day, 'name': person['name']})
                        continue
                    if day <= previous_gameday or day > gameday:
                        continue
                key = (day, person['nfl_gsis_id'], kind)
                if key in seen:
                    continue
                seen.add(key)
                event = {'id': 'official-txn:' + tr.digest([team, *key]), 'kind': kind,
                         'gsis_id': person['nfl_gsis_id'], 'name': person['name'], 'pos': person['position'],
                         'team': team, 'observed_utc': tr.z(observed), 'effective_utc': tr.z(effective),
                         'source_url': capture['url'], 'source_sha256': capture['sha256'],
                         'source_date': day, 'source_row': text, 'identity_basis': 'unique_exact_name_to_gsis'}
                if kind == 'elevation':
                    event['game_id'] = game_id
                events.append(event)
    # Same player/day, incompatible transitions cannot be ordered from dates.
    from collections import defaultdict
    kinds = defaultdict(set)
    for e in events:
        if e['kind'] != 'return_to_practice':
            kinds[(e['source_date'], e['gsis_id'])].add(e['kind'])
    for key, values in kinds.items():
        if len(values) > 1:
            gaps.append({'reason': 'ambiguous_same_day_transitions', 'date': key[0], 'gsis_id': key[1], 'kinds': sorted(values)})
    return {'events': events, 'unresolved': gaps, 'source': 'official_team',
            'capture': {k: capture[k] for k in ('team', 'season', 'url', 'observed_utc', 'sha256')}}


def compare(official_evidence, espn_evidence):
    """Diagnostic only: matched normalized events, not proof of completeness."""
    def keys(evidence):
        return {(e['source_date'], e['team'], e['gsis_id'], e['kind']) for e in evidence['events']}
    a, b = keys(official_evidence), keys(espn_evidence)
    return {'matched': len(a & b), 'official_only': sorted(a-b), 'espn_only': sorted(b-a),
            'espn_unresolved': espn_evidence['unresolved'], 'official_unresolved': official_evidence['unresolved'],
            'complete': False}


def compare_stored(evidence, *params):
    try:
        return compare(evidence, tr.load_events(*params))
    except (sqlite3.Error, ValueError, KeyError, TypeError) as exc:
        return {'complete': False, 'available': False, 'reason': str(exc)}
