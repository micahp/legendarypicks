"""One preflight for every NFL run: resolve each team's playable roster from a pregame snapshot, and check a run used it.

The depth chart is not the game-day roster. resolve() feeds the snapshot's depth chart and injury report through
roster_resolution.resolve_team (the lp-nfl-resolved-roster-2 contract): Out and inactive players are excluded, the
highest-ranked eligible backup is promoted, original depth ranks and every exclusion reason are kept. check() turns that
into the PASS/FAIL table a run must clear. Membership comes from the nflverse weekly roster attached by
attach_membership (ACT active, DEV practice squad, RES reserve list, INA game-day inactive, CUT/RET/TRD departed); active
and practice-squad players missing from the depth chart join the pool unranked, so the practice-squad rule
(roster_resolution _pick) can project a sole candidate. postflight() reads a finished run's player box scores and fails when an
excluded player got any stats or a team's passer was not its resolved QB1.

Snapshot builders call resolve() and refuse on any FAIL; runners call check() before a run and postflight() after it.
"""
from __future__ import annotations

import hashlib
import json
from collections import Counter
from datetime import datetime, timedelta

import roster_resolution

# Commits whose source ledger does not record participation_field.entry_current. HE is still on: their
# --participation-entry-current-season defaults on and the registry passes it, which the gate then requires.
HE_UNREPORTED_COMMITS = {"fa8c2ff9d531941616142ae6072119961500d381"}  # v2-frozen-tnf

MAX_DEPTH_AGE = timedelta(hours=24)
# Roles every team must fill. One group per role family, so one player never fills two slots of the same family.
ROLES = [
    {'role': 'QB1', 'positions': ['QB'], 'required': True, 'group': 'QB'},
    {'role': 'RB1', 'positions': ['RB'], 'required': True, 'group': 'RB'},
    {'role': 'WR1', 'positions': ['WR'], 'required': True, 'group': 'WR'},
    {'role': 'WR2', 'positions': ['WR'], 'required': True, 'group': 'WR'},
    {'role': 'TE1', 'positions': ['TE'], 'required': True, 'group': 'TE'},
    {'role': 'PK', 'positions': ['PK', 'K'], 'required': True, 'group': 'PK', 'kind': 'PK'},
]
INJURY = {'Out': 'OUT', 'Doubtful': 'DOUBTFUL', 'Questionable': 'QUESTIONABLE'}
MEMBERSHIP = {'ACT': 'ACTIVE_ROSTER', 'INA': 'ACTIVE_ROSTER', 'DEV': 'PRACTICE_SQUAD', 'RES': 'RESERVE',
              'EXE': 'RESERVE', 'CUT': 'DEPARTED', 'RET': 'DEPARTED', 'TRD': 'DEPARTED', 'TRC': 'DEPARTED',
              'TRT': 'DEPARTED', 'DEV_INJ': 'PRACTICE_SQUAD'}
ROSTER_POS = {'K': 'PK'}  # the weekly roster says K where the depth chart says PK


def attach_membership(snapshot, weekly_rows, source):
    """Write each team's nflverse weekly roster (the snapshot's week) into rosters[side]['membership']."""
    snap = unwrap(snapshot)
    week = int(snap['schedule']['week'])
    from scripts import nfl_team_codes
    for side in ('away', 'home'):
        team = nfl_team_codes.to_nflverse(snap['rosters'][side]['team'])
        rows = [{'gsis_id': r['gsis_id'], 'name': r['full_name'], 'position': r['position'], 'status': r['status'],
                 'status_description': r['status_description_abbr'] if isinstance(r.get('status_description_abbr'), str) else None}
                for r in weekly_rows if r['team'] == team and int(r['week']) == week and isinstance(r.get('gsis_id'), str)]
        if not rows:
            raise ValueError(f'NO_WEEKLY_ROSTER {team} week {week} in {source}')
        snap['rosters'][side]['membership'] = {'source': source, 'week': week, 'players': sorted(rows, key=lambda r: r['gsis_id'])}
    return snapshot


def _utc(text):
    return datetime.fromisoformat(text.replace('Z', '+00:00'))


def _z(text):
    return _utc(text).strftime('%Y-%m-%dT%H:%M:%SZ')


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def unwrap(snapshot):
    """The pregame snapshot inside a runner file, or the snapshot itself."""
    return snapshot.get('pregame_snapshot', snapshot)


def _obsolete_flags(roster, report, as_of, current):
    """Carry only explicitly marked, cutoff-eligible old OUT/INACTIVE evidence.
    A newer status supersedes it; it never changes official eligibility.
    Unmarked legacy reports retain their existing sealed resolution identity.
    """
    cutoff = _utc(as_of)
    flags = {}
    for row in report.get('obsolete', []):
        if 'extra_flags' not in row:
            continue
        if row['extra_flags'] != ['previous_game_out_no_current_report']:
            raise ValueError('invalid obsolete injury flags')
        from scripts import nfl_team_codes
        if nfl_team_codes.to_db(row['team']) != nfl_team_codes.to_db(roster['team']):
            continue
        published, previous = (_utc(row[key]) for key in ('published_utc', 'previous_kickoff_utc'))
        if published.tzinfo is None or previous.tzinfo is None or not published < previous <= cutoff:
            raise ValueError('obsolete injury evidence is not cutoff-valid')
        if row.get('rotowire_status') not in ('OUT', 'INACTIVE') or row.get('report_status') != 'Out':
            raise ValueError('obsolete flag requires prior OUT or INACTIVE evidence')
        gsis = row['gsis_id']
        if gsis not in current:
            flags[gsis] = row['extra_flags']
    return flags


def combine_events(replay_events, news_events):
    """One event list from the transaction replay and the news elevations. A player elevated by both counts once,
    at the earliest observation; two elevations for one player would read as a contradiction and block the roster."""
    combined, elevations = [], {}
    for event in list(replay_events) + list(news_events):
        if event.get('kind') != 'elevation':
            combined.append(event)
            continue
        current = elevations.get(event['gsis_id'])
        if current is None or (event['observed_utc'], event['id']) < (current['observed_utc'], current['id']):
            elevations[event['gsis_id']] = event
    return sorted(combined + list(elevations.values()),
                  key=lambda e: (e.get('effective_utc') or e['observed_utc'], e['observed_utc'], e['id']))


def resolve(snapshot):
    """{'away': resolved, 'home': resolved, 'matchup_blocks': [...], 'content_hash': ...} for one pregame snapshot."""
    snap = unwrap(snapshot)
    as_of = _z(snap['as_of'])
    out = {}
    for side in ('away', 'home'):
        roster = snap['rosters'][side]
        report = roster.get('injury_report') or {}
        status = {p['gsis_id']: p['report_status'] for p in report.get('players', []) if p.get('source') != EXCLUSION_SOURCE}
        membership = roster.get('membership') or {}
        members = {m['gsis_id']: m for m in membership.get('players', [])}
        replay = roster.get('membership_replay')
        events = []
        if replay is not None:
            if replay['unresolved']:
                raise ValueError(f"ROSTER_REPLAY_UNRESOLVED {roster['team']}: {len(replay['unresolved'])} source rows")
            acquired = replay.get('baseline_acquired_at', replay['baseline_at'])
            if not _utc(replay['baseline_at']) <= _utc(acquired) <= _utc(snap['as_of']):
                raise ValueError('ROSTER_BASELINE_AFTER_CUTOFF')
            if 'baseline_acquired_at' in replay and not replay.get('baseline_effective_basis'):
                raise ValueError('ROSTER_BASELINE_EFFECTIVE_BASIS_MISSING')
            from scripts import nfl_team_codes
            events = [e for e in replay['events'] if e.get('kind') != 'elevation' or e.get('game_id') == snap['schedule']['game_id']]
            if any(nfl_team_codes.to_db(e['team']) != nfl_team_codes.to_db(roster['team']) for e in events):
                raise ValueError('ROSTER_REPLAY_WRONG_TEAM')
            if any(_utc(e['observed_utc']) <= _utc(replay['baseline_at']) or
                   _utc(e['observed_utc']) > _utc(snap['as_of']) or
                   _utc(e['effective_utc']) > _utc(snap['as_of']) or
                   ('baseline_acquired_at' in replay and _utc(e['effective_utc']) <= _utc(replay['baseline_at'])) for e in events):
                raise ValueError('ROSTER_REPLAY_EVENT_OUTSIDE_WINDOW')
        rows = {}
        for p in roster['players']:
            member = members.get(p['gsis_id'])
            row = rows.setdefault(p['gsis_id'], {
                'gsis_id': p['gsis_id'], 'name': p['player_name'], 'pos': p['pos_abb'],
                'membership': MEMBERSHIP.get(member['status'], 'UNKNOWN') if member else 'UNKNOWN',
                'depth_rank': p['pos_rank'], 'injury': INJURY.get(status.get(p['gsis_id'])),
                'observed_utc': _z(roster['snapshot_at']), 'positions': []})
            row['positions'].append((p['pos_abb'], p['pos_rank']))
        for gsis, m in members.items():
            if gsis not in rows and (m['status'] in ('ACT', 'DEV') or replay is not None):
                pos = ROSTER_POS.get(m['position'], m['position'])
                rows[gsis] = {'gsis_id': gsis, 'name': m['name'], 'pos': pos, 'membership': MEMBERSHIP.get(m['status'], 'UNKNOWN'),
                              'depth_rank': None, 'injury': INJURY.get(status.get(gsis)),
                              'observed_utc': _z(roster['snapshot_at']), 'positions': [(pos, None)]}
        # New signings enter the candidate pool even without a depth-chart row.
        for event in events:
            gsis = event['gsis_id']
            if gsis not in rows and event['kind'].startswith('signing_'):
                pos = ROSTER_POS.get(event['pos'], event['pos'])
                rows[gsis] = {'gsis_id': gsis, 'name': event['name'], 'pos': pos,
                              'membership': 'UNKNOWN', 'depth_rank': None,
                              'injury': INJURY.get(status.get(gsis)), 'observed_utc': event['observed_utc']}
        for gsis, flags in _obsolete_flags(roster, report, as_of, status).items():
            if gsis in rows:
                rows[gsis]['extra_flags'] = flags
        # Game-unbound INACTIVE news is an unknown current designation,
        # not evidence of either injury clearance or a current exclusion.
        from scripts import nfl_team_codes
        for fact in report.get('unscoped_inactives', []):
            if nfl_team_codes.to_db(fact['team']) != nfl_team_codes.to_db(roster['team']):
                continue
            if (fact.get('rotowire_status') != 'INACTIVE'
                    or fact.get('reason') != 'inactive_not_in_next_game_window'
                    or _utc(fact['published_utc']) > _utc(as_of)):
                raise ValueError('invalid unscoped inactive evidence')
            gsis = fact['gsis_id']
            if gsis in rows and gsis not in status:
                rows[gsis]['injury'] = 'MISSING'
                flags = rows[gsis].setdefault('extra_flags', [])
                flags.append('unscoped_inactive_no_current_report')
        inactives = [g for g, m in members.items() if m['status'] == 'INA']
        news_events = roster.get('membership_events', [])
        if not isinstance(news_events, list):
            raise ValueError('roster_membership_events_invalid')
        events = combine_events(events, news_events)
        out[side] = roster_resolution.resolve_team(snap['schedule']['game_id'], roster['team'], as_of,
                                                   list(rows.values()), events, ROLES, inactives=inactives)
    out['matchup_blocks'] = roster_resolution.check_matchup([out['away'], out['home']])
    out['content_hash'] = _digest({k: (v['content_hash'] if isinstance(v, dict) else v) for k, v in out.items()})
    return out


EXCLUSION_SOURCE = 'roster_resolution'


def apply_exclusions(snapshot, resolved):
    """Pass every exclusion to the engine through the injury report, the one channel all packs obey: a player the resolver
    excluded for any reason other than an Out status (reserve list, practice squad not elevated, departed, inactive,
    unknown membership) is added as Out with source roster_resolution and the reason. resolve() ignores these rows, so
    the resolution and its hash do not change. Each side gets its own copy of the report."""
    snap = unwrap(snapshot)
    for side in ('away', 'home'):
        roster = snap['rosters'][side]
        report = dict(roster.get('injury_report') or {})
        players = [p for p in report.get('players', []) if p.get('source') != EXCLUSION_SOURCE]
        out = {p['gsis_id'] for p in players if p['report_status'] == 'Out'}
        on_depth = {p['gsis_id'] for p in roster['players']}
        added = {}
        for p in resolved[side]['players']:
            if not p['official_eligible'] and p['gsis_id'] in on_depth and p['gsis_id'] not in out:
                added[p['gsis_id']] = {'gsis_id': p['gsis_id'], 'report_status': 'Out', 'source': EXCLUSION_SOURCE,
                                       'reason': p['exclusion_reason']}
        report['players'] = players + [added[g] for g in sorted(added)]
        report['roster_exclusions_added'] = len(added)
        roster['injury_report'] = report
    return snapshot


def exclusions_applied(snapshot, resolved):
    """Row: every excluded depth-chart player is Out in that side's injury report, the channel the packs obey. A snapshot
    built before apply_exclusions keeps the same resolution hash, so only this check catches it."""
    snap = unwrap(snapshot)
    missing = []
    for side in ('away', 'home'):
        roster = snap['rosters'][side]
        out = {p['gsis_id'] for p in (roster.get('injury_report') or {}).get('players', []) if p['report_status'] == 'Out'}
        on_depth = {p['gsis_id'] for p in roster['players']}
        missing += [f"{roster['team']} {p['name']}" for p in resolved[side]['players']
                    if not p['official_eligible'] and p['gsis_id'] in on_depth and p['gsis_id'] not in out]
    return ('exclusions reach the engine as Out', 'FAIL' if missing else 'PASS',
            f'{len(missing)} excluded players not Out: {", ".join(missing[:8])}' if missing else 'all excluded players Out')


def resolved_qb1(resolved_team):
    return next(r['gsis_id'] for r in resolved_team['roles'] if r['role'] == 'QB1')


def excluded(resolved_team):
    """{gsis_id: (name, exclusion reason)} for players the resolver removed."""
    return {p['gsis_id']: (p['name'], p['exclusion_reason']) for p in resolved_team['players'] if not p['official_eligible']}


MAX_MARKET_QUOTE_AGE = timedelta(hours=24)


def _market_qbs_from_evidence(snapshot):
    """Validate and extract the cutoff-fresh QB market evidence sealed into a snapshot."""
    snap = unwrap(snapshot)
    evidence = snap.get('market_qb_evidence')
    if not isinstance(evidence, dict):
        raise ValueError('SNAPSHOT_MARKET_QB_EVIDENCE_MISSING')
    cutoff = _utc(snap['as_of'])
    as_of = _utc(str(evidence.get('as_of', '')).replace('Z', '+00:00'))
    schedule = snap['schedule']
    if (cutoff.tzinfo is None or as_of.tzinfo is None or as_of != cutoff
            or evidence.get('game_id') != schedule.get('game_id')):
        raise ValueError('SNAPSHOT_MARKET_QB_EVIDENCE_MISMATCH')
    method = evidence.get('method')
    expected, matched = evidence.get('expected_espn_event_id'), evidence.get('matched_espn_event_id')
    if (method not in ('espn_event_id', 'team_date') or evidence.get('prop_game_id') is None
            or (method == 'espn_event_id' and (not expected or matched != expected))
            or (expected and matched not in (None, expected))
            or (schedule.get('espn') and expected != str(schedule['espn']).strip())):
        raise ValueError('SNAPSHOT_MARKET_QB_EVENT_UNRESOLVED')
    quotes = evidence.get('quotes')
    if not isinstance(quotes, list):
        raise ValueError('SNAPSHOT_MARKET_QB_QUOTES_INVALID')
    teams = {snap['rosters'][side]['team'] for side in ('away', 'home')}
    priced = {}
    for quote in quotes:
        if (not isinstance(quote, dict) or quote.get('team') not in teams
                or not isinstance(quote.get('gsis_id'), str) or not quote['gsis_id']):
            raise ValueError('SNAPSHOT_MARKET_QB_QUOTE_IDENTITY_INVALID')
        captured_text = str(quote.get('captured_at', '')).replace('Z', '+00:00')
        captured = datetime.fromisoformat(captured_text)
        if captured.tzinfo is None:
            raise ValueError('SNAPSHOT_MARKET_QB_QUOTE_TIMEZONE_MISSING')
        if captured > cutoff:
            raise ValueError('SNAPSHOT_MARKET_QB_QUOTE_AFTER_CUTOFF')
        if captured < cutoff - MAX_MARKET_QUOTE_AGE:
            continue
        priced.setdefault(quote['team'], set()).add(quote['gsis_id'])
    return priced


def check(snapshot, market_qbs=None):
    """(rows, resolved): rows are (check, PASS/FAIL, detail). market_qbs is {team: {gsis ids with a passing-yards prop}}
    or None when no market is checked."""
    snap = unwrap(snapshot)
    resolved = resolve(snapshot)
    cutoff = _utc(snap['as_of'])
    rows = []
    evidence = snap.get('market_qb_evidence')
    evaluation_class = (snap.get('evaluation') or {}).get('class')
    if evidence is not None:
        evidence_qbs = _market_qbs_from_evidence(snap)
        if market_qbs is None:
            market_qbs = evidence_qbs
        elif {team: set(ids) for team, ids in market_qbs.items()} != evidence_qbs:
            raise ValueError('SNAPSHOT_MARKET_QB_EVIDENCE_CONTENT_MISMATCH')
    elif evaluation_class in ('prospective_forecast', 'post_kickoff_finalized'):
        rows.append(('current QB market evidence available', 'FAIL', 'sealed cutoff-aware evidence is missing'))
    for side in ('away', 'home'):
        roster, res = snap['rosters'][side], resolved[side]
        team = roster['team']
        age = cutoff - _utc(roster['snapshot_at'])
        members = (roster.get('membership') or {}).get('players', [])
        unknown = sorted(p['name'] for p in res['players'] if p['membership'] == 'UNKNOWN' and p['depth_rank'] is not None)
        membership_week = (roster.get('membership') or {}).get('week')
        rows.append((f'{team} roster membership from the weekly roster',
                     'PASS' if members and membership_week == snap['schedule']['week'] else 'FAIL',
                     f"{len(members)} players, week {(roster.get('membership') or {}).get('week')}; "
                     f"{len(set(unknown))} depth-chart players not on it" + (f": {', '.join(sorted(set(unknown))[:5])}" if unknown else '')))
        rows.append((f'{team} depth chart current', 'PASS' if timedelta(0) <= age <= MAX_DEPTH_AGE else 'FAIL',
                     f"{roster['snapshot_at']}, {age.total_seconds() / 3600:.1f}h before the cutoff"))
        report = roster.get('injury_report') or {}
        published = [p.get('published_utc') for p in report.get('players', []) if p.get('source') != EXCLUSION_SOURCE]
        late = [t for t in published if t and _utc(t) > cutoff]
        ok = bool(report.get('players')) and all(published) and not late
        rows.append((f'{team} injury report applies to this game', 'PASS' if ok else 'FAIL',
                     f"{len(published)} statuses, {sum(1 for t in published if not t)} without a publish time, "
                     f"{len(late)} after the cutoff, {len(report.get('obsolete', []))} dropped as from a previous game"))
        qb = resolved_qb1(res)
        role = next(r for r in res['roles'] if r['role'] == 'QB1')
        names = {p['gsis_id']: p['name'] for p in res['players']}
        detail = f"{names.get(qb)} ({qb})" if qb else 'none'
        if role['extra'].get('promoted'):
            detail += ' promoted over ' + ', '.join(f"{names[g]} [{excluded(res)[g][1]}]" for g in role['extra']['excluded_ranked_ahead'])
        rows.append((f'{team} resolved eligible QB1', 'PASS' if qb and role['status'] == 'ASSIGNED' else 'FAIL', detail))
        if market_qbs is not None:
            priced = market_qbs.get(team, set())
            if qb in priced:
                market_status = 'PASS'
                market_detail = f"priced: {sorted(names.get(g, g) for g in priced)}"
            elif priced:
                market_status = 'FAIL'
                market_detail = f"resolved QB1 is unpriced; market prices: {sorted(names.get(g, g) for g in priced)}"
            else:
                market_status = 'WARN'
                market_detail = 'no current passing-yards prop'
            rows.append((f'{team} resolved QB1 has a passing-yards prop', market_status, market_detail))
        rows.append((f'{team} unresolved required roles', 'PASS' if not res['blocks'] else 'FAIL',
                     ', '.join(res['blocks']) or '0'))
    rows.append(('conflicting player-team memberships', 'PASS' if not resolved['matchup_blocks'] else 'FAIL',
                 ', '.join(resolved['matchup_blocks']) or '0'))
    return rows, resolved


def postflight(snapshot, run_output, resolved=None, *, score_only=False):
    """Rows for a finished run: excluded players with stats, and seeds whose passer was not the resolved QB1."""
    snap = unwrap(snapshot)
    resolved = resolved or resolve(snapshot)
    teams = {snap['rosters'][s]['team']: resolved[s] for s in ('away', 'home')}
    seeds = run_output.get('player_boxscores_by_seed') or []
    if not seeds:
        if score_only and run_output.get('player_lines_available') is False:
            return [('player statistics verification', 'NOT_APPLICABLE',
                     'registered score-only model: player props and roster usage unverified')]
        return [('run has player box scores', 'FAIL', 'no player_boxscores_by_seed')]
    out_hits, passers = Counter(), {t: Counter() for t in teams}
    unknown = Counter()
    eligible = {team: {p['gsis_id'] for p in res['players'] if p['official_eligible']}
                for team, res in teams.items()}
    for seed in seeds:
        attempts = {t: Counter() for t in teams}
        for p in seed['players']:
            res = teams.get(p.get('player_team'))
            if res is None:
                unknown[(str(p.get('player_team')), str(p.get('player_id')))] += 1
                continue
            if p['player_id'] in excluded(res):
                out_hits[(p['player_team'], p['player_name'])] += 1
            elif p['player_id'] not in eligible[p['player_team']]:
                unknown[(p['player_team'], str(p['player_id']))] += 1
            if (p.get('passing') or {}).get('att'):
                attempts[p['player_team']][p['player_id']] += p['passing']['att']
        # the seed's passer is the player with the most attempts, so a receiver's trick pass does not count
        for team, counts in attempts.items():
            if counts:
                passers[team][counts.most_common(1)[0][0]] += 1
    rows = [('run has player box scores', 'PASS', f'{len(seeds)} seeds'),
            ('excluded players receiving stats', 'PASS' if not out_hits else 'FAIL',
             ', '.join(f'{t} {n} in {c} seeds' for (t, n), c in out_hits.items()) or '0'),
            ('player box scores belong to eligible team rosters', 'PASS' if not unknown else 'FAIL',
             ', '.join(f'{t} {p}: {c}' for (t, p), c in unknown.items()) or '0')]
    for team, res in teams.items():
        qb = resolved_qb1(res)
        top = passers[team].most_common(1)
        main = top[0][0] if top else None
        rows.append((f'{team} simulated passer is the resolved QB1', 'PASS' if main == qb else 'FAIL',
                     f'most seeds: {main}, resolved: {qb}'))
    return rows


def render(title, rows):
    width = max(len(r[0]) for r in rows)
    return '\n'.join([title] + [f'  {name:<{width}}  {result}  {detail}' for name, result, detail in rows])


def failed(rows):
    return [r for r in rows if r[1] == 'FAIL']



def source_postflight(snapshot_path, report_path, model, start, count):
    """Adapt the existing source boxscore ABI to the canonical roster gate.

    Source boxscores include zero-stat roster members; only actual production or
    modeled participation should be treated as player usage. Never drop a seed.
    """
    from pathlib import Path
    import pregame_snapshot
    from batch_launch_gate import require_report
    from prop_identity import validated_priced_qbs
    from slc_model_registry import get_model
    spec = get_model(model)
    snap = pregame_snapshot.load_frozen_snapshot(str(snapshot_path))
    report_path = Path(report_path)
    report = json.loads(report_path.read_text())
    game = snap["schedule"]["game_id"]
    flags = spec.get("experimental_flags", {})
    require_report(report, game, snap["snapshot_sha256"], spec["code_commit"], start, count,
                   research_penalties=flags.get("research_only_penalties") is True)
    profile = report.get("slc_profile_manifest") or {}
    if (profile.get("profile") != spec["profile"]
            or (spec.get("profile_model_id") and profile.get("model_id") != spec["profile_model_id"])
            or sorted(profile.get("disabled_layers") or []) != sorted(spec.get("disabled_layers", []))):
        raise ValueError("SOURCE_PROFILE_MISMATCH")
    method = flags.get("row_conditioning_method")
    if method:
        row = (report.get("execution_verification") or {}).get("row_conditioning") or {}
        if ((profile.get("experimental_row_conditioning") or {}).get("method") != method
                or row.get("runtime_exercised") is not True
                or not (row.get("observed_method_counts") or {}).get(method)):
            raise ValueError("SOURCE_ROW_CONDITIONING_NOT_EXERCISED")
    if flags.get("current_streak_context") is False and (profile.get("enabled_layers") or {}).get("current_streak_context"):
        raise ValueError("SOURCE_STREAK_POLICY_MISMATCH")
    if flags.get("participation_entry_current") is True:
        with report_path.with_suffix(".seeds.jsonl").open() as ledger:
            header = json.loads(next(ledger))["header"]
        field = (header.get("research_integration") or {}).get("participation_field") or {}
        unreported = ("entry_current" not in field and spec["code_commit"] in HE_UNREPORTED_COMMITS
                      and "--participation-entry-current-season" in spec.get("build_args", []))
        if field.get("entry_current") is not True and not unreported:
            raise ValueError("SOURCE_HE_NOT_ENABLED")
    checks, resolved = check(snap, validated_priced_qbs(snap))
    checks.append(exclusions_applied(snap, resolved))
    if (snap.get("roster_resolution") or {}).get("content_hash") != resolved["content_hash"] or failed(checks):
        raise ValueError("SOURCE_ROSTER_PREFLIGHT_FAILED")
    if (report.get("boxscore_export") or {}).get("enabled") is not True:
        raise ValueError("SOURCE_BOXSCORE_EXPORT_REQUIRED")
    outcomes = {row["seed"]: row for row in report["summary"]["outcomes"]}
    boxes = []
    seen = set()
    with report_path.with_suffix(".boxscores.jsonl").open() as stream:
        header = json.loads(next(stream))
        if (header.get("type") != "manifest" or header.get("game_id") != game
                or header.get("source_cutoff") != snap["as_of"]
                or header.get("configuration_hash") != profile.get("configuration_hash")):
            raise ValueError("SOURCE_BOXSCORE_HEADER_MISMATCH")
        for line in stream:
            box = json.loads(line)
            seed = box.get("seed")
            if (box.get("type") != "game" or box.get("game_id") != game
                    or box.get("configuration_hash") != profile.get("configuration_hash")
                    or type(seed) is not int or seed in seen
                    or not start <= seed < start + count
                    or (box.get("reconciliation") or {}).get("status") != "passed"):
                raise ValueError("SOURCE_BOXSCORE_IDENTITY_OR_ACCOUNTING_MISMATCH")
            points = {team["home_away"]: team["stats"]["points"] for team in box["teams"]}
            if points != {side: outcomes[seed][side + "_points"] for side in ("home", "away")}:
                raise ValueError("SOURCE_BOXSCORE_SCORE_MISMATCH")
            seen.add(seed)
            players = []
            for player in box["players"]:
                active = bool(player.get("snaps")) or any(
                    any(value != 0 and value is not None for value in (player.get(cat) or {}).values())
                    for cat in ("passing", "rushing", "receiving", "miscellaneous"))
                if active:
                    players.append({"player_id": player["stable_player_id"], "player_team": player["team"],
                                    "player_name": player["name"], "passing": player.get("passing") or {}})
            boxes.append({"seed": seed, "players": players})
    if seen != set(range(start, start + count)):
        raise ValueError("SOURCE_BOXSCORE_SEED_CENSUS_MISMATCH")
    rows = postflight(snap, {"player_boxscores_by_seed": boxes}, resolved)
    if failed(rows):
        raise ValueError("SOURCE_ROSTER_POSTFLIGHT_FAILED: " + repr(failed(rows)))
    return rows


if __name__ == "__main__":
    import argparse
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    parser = argparse.ArgumentParser(description="Canonical roster postflight for source runs")
    parser.add_argument("--source-postflight", action="store_true", required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--snapshot", required=True, type=Path)
    parser.add_argument("--report", required=True, type=Path)
    parser.add_argument("--seed-start", required=True, type=int)
    parser.add_argument("--games", required=True, type=int)
    args = parser.parse_args()
    print(render("SOURCE POSTFLIGHT", source_postflight(args.snapshot, args.report, args.model,
                                                       args.seed_start, args.games)))
