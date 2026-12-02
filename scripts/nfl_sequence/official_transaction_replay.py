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
    ('activation', r'Reinstated (.+?) from (?:the )?(?:IR|injured reserve|reserve/injured)(?: list)?'),
    ('activation', r'(.+?) reinstated from (?:the )?(?:IR|injured reserve|reserve/injured)(?: list)?'),
    ('signing_active', r'Claimed (.+?) off waivers'),
    ('signing_active', r'(.+?) claimed off waivers'),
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


def league_actions(row, team):
    """Map explicit structured labels; do not infer reserve activation from a signing."""
    label = row['transaction'].casefold()
    a, b = row['from'], row['to']
    if label in ('traded', 'assigned via waivers') and a and b and a != b:
        return [('trade_away' if label == 'traded' else 'release') if team == a else 'signing_active']
    if label in ('practice squad', 'practice squad veteran', 'international practice squad') and b == team:
        return ['signing_practice']
    if label in ('free agent signing', 'active roster contract') and b == team:
        return ['signing_active']
    if label in ('reserve/injured', 'reserve/pup', 'reserve/nfi', 'reserve/non-football injury') and team in (a,b) and a == b:
        return ['ir']
    if label.startswith('reserve/suspended') and a == b == team:
        return ['suspension']
    if label in ('waived, no recall', 'terminated via waivers, all contracts',
                 'terminated, vested veteran, all contracts', 'practice squad contract terminated',
                 'practice squad contracts terminated') and a == team and b in (None,team):
        return ['release']
    if label in ('activated from reserve/injured', 'activated from reserve/pup', 'activated from reserve/nfi') and a == b == team:
        return ['activation']
    if label in ('standard elevation', 'practice squad elevation') and a == b == team:
        return ['elevation']
    return None


def load_league_events(db, team, baseline_at, cutoff, game_id, gameday, previous_gameday):
    """Read the newest whole cutoff-visible league capture; no network access."""
    import json
    import official_league_transactions as league
    team = nfl_team_codes.to_db(team)
    start, end = tr.utc(baseline_at), tr.utc(cutoff)
    if start > end:
        raise ValueError('ROSTER_BASELINE_AFTER_CUTOFF')
    gaps, events = [], []
    with closing(sqlite3.connect(Path(db).resolve(strict=True).as_uri() + '?mode=ro', uri=True)) as con:
        con.row_factory = sqlite3.Row
        if not con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='official_league_transaction_batches'").fetchone():
            return {'events': [], 'unresolved': [{'reason': 'league_transaction_catalog_missing'}], 'source': 'official_league'}
        records = con.execute("SELECT * FROM official_league_transaction_batches WHERE since_date<=? AND through_date>=?",
                              (start.date().isoformat(), end.date().isoformat())).fetchall()
        valid = [r for r in records if start < tr.utc(r['observed_utc']) <= end and tr.utc(tr.z(tr.utc(r['observed_utc']))) <= end]
        if not valid:
            return {'events': [], 'unresolved': [{'reason': 'league_transaction_capture_missing_at_cutoff'}], 'source': 'official_league'}
        capture = max(valid, key=lambda r: tr.utc(r['observed_utc']))
        manifest = json.loads(capture['manifest_json'])
        if hashlib.sha256(league.canonical(manifest).encode()).hexdigest() != capture['sha256']:
            raise ValueError('LEAGUE_TRANSACTION_MANIFEST_HASH_MISMATCH')
        if (manifest['since'],manifest['through']) != (capture['since_date'],capture['through_date']):
            raise ValueError('LEAGUE_TRANSACTION_INTERVAL_MISMATCH')
        groups = {(p['month'],p['category']) for p in manifest['pages']}
        if groups != {(m,c) for m in league.months_between(manifest['since'],manifest['through']) for c in league.CATEGORIES}:
            raise ValueError('LEAGUE_TRANSACTION_CATEGORIES_MISSING')
        identities = {}
        for row in con.execute("SELECT name,nfl_gsis_id,position FROM players WHERE league='nfl' AND nfl_gsis_id IS NOT NULL"):
            identities.setdefault(tr.name_key(row['name']), []).append(dict(row))
        seen = set()
        for page in manifest['pages']:
            observed = tr.utc(page['observed_utc'])
            if tr.utc(tr.z(observed)) > end:
                raise ValueError('LEAGUE_TRANSACTION_PAGE_AFTER_CUTOFF')
            record = con.execute("SELECT html_gzip FROM official_team_transaction_content WHERE sha256=?", (page['sha256'],)).fetchone()
            if record is None:
                raise ValueError('LEAGUE_TRANSACTION_PAGE_MISSING')
            raw = gzip.decompress(record[0])
            if hashlib.sha256(raw).hexdigest() != page['sha256']:
                raise ValueError('LEAGUE_TRANSACTION_PAGE_HASH_MISMATCH')
            rows, _ = league.parse_page(raw.decode(),page['category'],page['month'],page['url'])
            if len(rows) != page['rows']:
                raise ValueError('LEAGUE_TRANSACTION_ROW_COUNT_MISMATCH')
            for row in rows:
                day = row['date']
                if team not in (row['from'],row['to']) or day < start.date().isoformat() or day > end.date().isoformat():
                    continue
                if day == start.date().isoformat() or day > observed.date().isoformat() or observed <= start:
                    gaps.append({'reason': 'ambiguous_baseline_or_future_effective_day', 'row': row})
                    continue
                actions = league_actions(row,team)
                if actions is None:
                    gaps.append({'reason':'unsupported_league_transaction','row':row})
                    continue
                matches = identities.get(tr.name_key(row['name']),[])
                if len(matches) != 1 or not matches[0]['position']:
                    gaps.append({'reason':'unresolved_or_ambiguous_identity','row':row})
                    continue
                person = matches[0]
                effective = min(observed,datetime.combine(date.fromisoformat(day)+timedelta(days=1),time(12),timezone.utc))
                for kind in actions:
                    if kind == 'elevation':
                        if previous_gameday is None:
                            gaps.append({'reason':'elevation_game_scope_unknown','row':row})
                            continue
                        if day <= previous_gameday or day > gameday:
                            continue
                    key = (day,person['nfl_gsis_id'],kind)
                    if key in seen:
                        continue
                    seen.add(key)
                    event = {'id':'league-txn:'+tr.digest([team,*key]),'kind':kind,
                             'gsis_id':person['nfl_gsis_id'],'name':person['name'],'pos':person['position'],
                             'team':team,'observed_utc':tr.z(observed),'effective_utc':tr.z(effective),
                             'source_url':page['url'],'source_sha256':page['sha256'],'source_date':day,
                             'source_row':row,'identity_basis':'unique_exact_name_to_gsis'}
                    if kind == 'elevation':
                        event['game_id'] = game_id
                    events.append(event)
    from collections import defaultdict
    kinds = defaultdict(set)
    for event in events:
        kinds[(event['source_date'],event['gsis_id'])].add(event['kind'])
    for key, values in kinds.items():
        if len(values) > 1:
            gaps.append({'reason':'ambiguous_same_day_transitions','date':key[0],'gsis_id':key[1],'kinds':sorted(values)})
    return {'events':events,'unresolved':gaps,'source':'official_league',
            'capture':{'sha256':capture['sha256'],'observed_utc':capture['observed_utc'],
                       'since':manifest['since'],'through':manifest['through'],'pages':manifest['pages']}}


def compare_league_team(league_evidence, team_evidence):
    """Compare the same date/team/GSIS/event kind; neither feed is ground truth."""
    result = compare(league_evidence, team_evidence)
    comparison = {'matched':result['matched'],'league_only':result['official_only'],
                  'team_only':result['espn_only'],'league_unresolved':result['official_unresolved'],
                  'team_unresolved':result['espn_unresolved']}
    # Complete only when every item on either side matched: any unmatched or unresolved item is a disagreement.
    comparison['complete'] = not any(comparison[k] for k in ('league_only', 'team_only', 'league_unresolved', 'team_unresolved'))
    return comparison


def reconcile_official(league_evidence, team_evidence, *, team, baseline_at, cutoff, game_id):
    """Union explicit, cutoff-visible official events; never infer coverage from silence.

    Same-date duplicates are collapsed by identity, kind and club. Conflicting
    membership moves on the same day are quarantined, not resolved by source
    priority. Retain both original evidence sets for reproduction.
    """
    team = nfl_team_codes.to_db(team)
    start, end = tr.utc(baseline_at), tr.utc(cutoff)
    sources = {'league': league_evidence, 'team': team_evidence}
    missing_reasons = {
        'league_transaction_catalog_missing', 'league_transaction_capture_missing_at_cutoff',
        'official_transaction_catalog_missing', 'official_transaction_capture_missing_at_cutoff',
    }
    coverage_gaps, unresolved, groups = [], [], {}
    available = 0
    for source, evidence in sources.items():
        missing = [g for g in evidence['unresolved'] if g['reason'] in missing_reasons]
        if missing:
            coverage_gaps.extend(dict(g, source=source) for g in missing)
            if evidence['events']:
                raise ValueError('missing capture cannot supply events')
        else:
            available += 1
        for gap in evidence['unresolved']:
            if gap['reason'] not in missing_reasons:
                unresolved.append(dict(gap, source=source))
        for e in evidence['events']:
            day = date.fromisoformat(e['source_date'])
            observed, effective = tr.utc(e['observed_utc']), tr.utc(e['effective_utc'])
            if (nfl_team_codes.to_db(e['team']) != team or not start < observed <= end
                    or not start < effective <= end or effective > observed
                    or not start.date() < day <= observed.date()
                    or (e['kind'] == 'elevation' and e.get('game_id') != game_id)):
                unresolved.append({'reason': 'reconciled_event_outside_window', 'source': source, 'event': e})
                continue
            key = (team, e['source_date'], e['gsis_id'], e['kind'], e.get('game_id'))
            groups.setdefault(key, []).append((source, e))
    if not available:
        unresolved.append({'reason': 'no_official_transaction_capture'})
    events, by_day = [], {}
    for key, copies in sorted(groups.items()):
        # Keep the earliest actual observation; date-based effective times
        # are upper bounds, not precise transaction times.
        copies.sort(key=lambda item: (tr.utc(item[1]['observed_utc']), item[0], item[1]['id']))
        event = dict(copies[0][1])
        event['id'] = 'official-reconciled:' + tr.digest(key)
        event['corroboration'] = [{'source': source, 'event': e} for source, e in copies]
        events.append(event)
        if event['kind'] != 'return_to_practice':
            by_day.setdefault(key[:3], set()).add(event['kind'])
    for key, kinds in sorted(by_day.items()):
        if len(kinds) > 1:
            unresolved.append({'reason': 'cross_source_same_day_conflict', 'team': key[0],
                               'date': key[1], 'gsis_id': key[2], 'kinds': sorted(kinds)})
    return {'events': sorted(events, key=lambda e: (e['effective_utc'], e['observed_utc'], e['id'])),
            'unresolved': unresolved, 'coverage_gaps': coverage_gaps,
            'source': 'official_reconciled', 'coverage_verified': available == len(sources) and not coverage_gaps,
            'sources': sources, 'comparison': compare_league_team(league_evidence, team_evidence)}


def load_reconciled_events(db, team, baseline_at, cutoff, game_id, gameday, previous_gameday):
    params = (db, team, baseline_at, cutoff, game_id, gameday, previous_gameday)
    result = reconcile_official(load_league_events(*params), load_events(*params),
                                team=team, baseline_at=baseline_at, cutoff=cutoff, game_id=game_id)
    # A stored ESPN-only transaction is a discrepancy, not silently accepted
    # as a new membership fact or a proof that the official sources are wrong.
    result['espn_reconciliation'] = compare_stored(result, *params)
    return result
