"""Offline comparison of already captured snapshot artifacts; no API calls."""
import argparse
import json
from pathlib import Path

from pregame_snapshot import load_frozen_snapshot, parse_as_of
from roster_preflight import resolve
from scripts import nfl_team_codes


def score(predicted, reference):
    tp = len(predicted & reference)
    return {'predicted': len(predicted), 'reference': len(reference), 'matched': tp,
            'precision': tp / len(predicted) if predicted else None,
            'recall': tp / len(reference) if reference else None,
            'false_positive_ids': sorted(predicted-reference),
            'false_negative_ids': sorted(reference-predicted)}


def compare(baseline, candidate, reference, max_cutoff_gap_minutes=30):
    if len({s['schedule']['game_id'] for s in (baseline, candidate, reference)}) != 1:
        raise ValueError('different games')
    times = [parse_as_of(s['as_of']) for s in (baseline, candidate, reference)]
    gap = (max(times) - min(times)).total_seconds() / 60
    if gap > max_cutoff_gap_minutes:
        raise ValueError(f'comparison cutoff gap {gap:.2f} min exceeds {max_cutoff_gap_minutes}')
    if not all(candidate['rosters'][side].get('membership_replay') is not None for side in ('away','home')):
        raise ValueError('candidate missing transaction replay')
    out = {'game_id': baseline['schedule']['game_id'], 'cutoff_gap_minutes': gap,
           'cutoffs': {k: s['as_of'] for k, s in [('baseline', baseline), ('candidate', candidate), ('reference', reference)]},
           'reference_limit': 'ESPN roster membership is a comparison source, not official gameday truth', 'teams': {}}
    results = [resolve(s) for s in (baseline, candidate, reference)]
    for side in ('away', 'home'):
        team = baseline['rosters'][side]['team']
        if any(nfl_team_codes.to_db(s['rosters'][side]['team']) != nfl_team_codes.to_db(team) for s in (candidate, reference)):
            raise ValueError('different teams')
        if '/roster' not in reference['rosters'][side]['membership'].get('source', ''):
            raise ValueError('reference must be an explicit ESPN roster capture')
        ref_members = reference['rosters'][side]['membership']['players']
        ref_active = {p['gsis_id'] for p in ref_members if p['status'] in ('ACT', 'INA')}
        raw = {p['gsis_id'] for p in baseline['rosters'][side]['membership']['players'] if p['status'] in ('ACT', 'INA')}
        a, c, ref = [result[side] for result in results]
        active = lambda result: {p['gsis_id'] for p in result['players'] if p['membership'] in ('ACTIVE_ROSTER','ELEVATED')}
        eligible = lambda result: {p['gsis_id'] for p in result['players'] if p['official_eligible']}
        roles = lambda result: {p['role']: p['gsis_id'] for p in result['roles']}
        out['teams'][team] = {'raw_weekly_active': score(raw, ref_active),
                              'baseline_active': score(active(a), ref_active),
                              'candidate_active': score(active(c), ref_active),
                              'baseline_eligibility_agreement': score(eligible(a), eligible(ref)),
                              'candidate_eligibility_agreement': score(eligible(c), eligible(ref)),
                              'roles': {'baseline': roles(a), 'candidate': roles(c), 'reference': roles(ref)},
                              'blocks': {'baseline': a['blocks'], 'candidate': c['blocks'], 'reference': ref['blocks']},
                              'reference_unmatched': reference['rosters'][side]['membership'].get('not_in_players_table', [])}
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    for field in ('baseline', 'candidate', 'reference'):
        ap.add_argument('--' + field, required=True, type=Path)
    ap.add_argument('--out', required=True, type=Path)
    ap.add_argument('--max-cutoff-gap-minutes', type=float, default=30)
    args = ap.parse_args()
    report = compare(*(load_frozen_snapshot(str(getattr(args, key))) for key in ('baseline','candidate','reference')),
                     max_cutoff_gap_minutes=args.max_cutoff_gap_minutes)
    with args.out.open('x') as handle:
        json.dump(report, handle, indent=2, sort_keys=True)


if __name__ == '__main__':
    main()
