#!/usr/bin/env python3
"""Export a small, byte-verified LP replay panel from an existing full game.

No simulator invocation, input rebuild, or rating estimation. The recorded
compact calls omit player profiles; reconstruct them using the actual bridge
filter and the frozen source rating file, and refuse any digest mismatch.
"""
import argparse
import hashlib
import json
import math
from collections import defaultdict
from pathlib import Path

import gridiron_bridge as bridge


def canonical_sha(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def file_sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def restore_call(compact, rating_rows):
    call = dict(compact)
    ids = call.pop('player_profile_ids', None)
    expected = call.pop('player_profiles_sha256', None)
    call.pop('player_special_ratings', None)
    lineup = [*call['offense']['lineup'].values(), *call['defense']['lineup'].values()]
    if len(lineup) != 22 or len(set(lineup)) != 22:
        raise ValueError('not a unique 22-player scrimmage call')
    if ids is not None and sorted(lineup) != ids:
        raise ValueError('compact profile identity mismatch')
    if 'player_profiles' in call:
        if set(call['player_profiles']) != set(lineup):
            raise ValueError('full profile identity mismatch')
        if expected and canonical_sha(call['player_profiles']) != expected:
            raise ValueError('full profile digest mismatch')
        return call
    if not expected or ids is None:
        raise ValueError('compact profile digest missing')
    family = call['offense']['call']['family']
    qb = call['offense']['lineup']['QB']
    profiles = {}
    for pid in lineup:
        row = rating_rows[pid]
        mass = row.get('physics', {}).get('mass')
        if type(mass) not in (int, float) or not math.isfinite(mass) or mass <= 0:
            raise ValueError('missing frozen player mass:' + pid)
        profiles[pid] = {'ratings': bridge._scrimmage_ratings(row['ratings'], family=family,
                                                            player_id=pid, quarterback_id=qb),
                         'physics': {'mass': mass}}
    if canonical_sha(profiles) != expected:
        raise ValueError('restored profile digest mismatch; do not replay altered profiles')
    call['player_profiles'] = profiles
    return call


def compatible(play):
    call = (play.get('autonomous_execution') or {}).get('call') or {}
    situation = call.get('situation') or {}
    offense = call.get('offense') or {}
    defense = call.get('defense') or {}
    if (not call.get('assignments') or call.get('research_playbook_version')
            or offense.get('formation') != 'singleback_11'
            or defense.get('call', {}).get('coverage') != 'cover_1'
            or offense.get('call', {}).get('concept') not in ('inside_zone', 'assigned')):
        return False
    return all(type(situation.get(k)) in (int, float) and float(situation[k]).is_integer()
               and 1 <= situation[k] <= 99 for k in ('yardline_100', 'yards_to_go'))


def export_panel(payload, rating_rows, target):
    record = payload['record']
    plays = [p for drive in record['drives'] for p in drive['plays']]
    opponents = {p.get('autonomous_execution', {}).get('call', {}).get('offense', {}).get('team')
                 for p in plays if compatible(p)}
    opponents.discard(None)
    if target not in opponents or len(opponents) != 2:
        raise ValueError('target or opponent missing from compatible saved scrimmage calls')
    opponent = next(iter(opponents - {target}))
    selected = []
    for club in (target, opponent):
        for family in ('run', 'pass'):
            candidates = []
            for p in plays:
                if not compatible(p):
                    continue
                out = p['outcome']
                call = p['autonomous_execution']['call']
                if call['offense']['team'] != club or call['offense']['call']['family'] != family:
                    continue
                penalty = out.get('penalty_enforcement') or {}
                if penalty.get('accepted') and not penalty.get('play_counts'):
                    continue
                if club == target and family == 'run' and not (
                        out.get('touchdown') and not out.get('return_touchdown') and p['event_type'] == 'run'):
                    continue
                if club == target and family == 'pass' and p['event_type'] != 'pass_incomplete':
                    continue
                candidates.append(p)
            if not candidates:
                raise ValueError(f'no saved compatible witness: {club}:{family}')
            p = candidates[0]
            execution = p['autonomous_execution']
            call = restore_call(execution['call'], rating_rows)
            selected.append({'call': call, 'original_call_sha256': canonical_sha(call),
                             'game_id': payload['game_id'], 'game_seed': payload['seed'],
                             'play_id': p['id'], 'state_before': p['state_before'],
                             'outcome': p['outcome'],
                             'original_engine_result': execution.get('result'),
                             'original_ceg_event': execution.get('ceg_event')})
    return selected


def clock_diagnostic(payload):
    groups = defaultdict(lambda: {'count': 0, 'recorded_charge_s': 0,
                                  'measured_live_s': 0, 'derived_nonlive_charge_s': 0,
                                  'missing_live_evidence': 0, 'zero_charge': 0})
    drives = payload['record']['drives']
    for drive in drives:
        for play in drive['plays']:
            out = play['outcome']
            g = groups[play['event_type']]
            g['count'] += 1
            charge = out['clock_runoff_seconds']
            g['recorded_charge_s'] += charge
            g['zero_charge'] += int(charge == 0)
            inputs = (out.get('lifecycle_clock') or {}).get('inputs') or {}
            live = inputs.get('measured_live_seconds')
            if type(live) not in (float, int) or not math.isfinite(live) or live < 0:
                g['missing_live_evidence'] += 1
                continue
            g['measured_live_s'] += live
            # Diagnostic decomposition only: charge beyond the rounded-up
            # measured live duration. Not a second implementation of clock rules.
            g['derived_nonlive_charge_s'] += max(0, charge - math.ceil(live))
    return {'drive_records': len(drives), 'play_records': sum(g['count'] for g in groups.values()),
            'by_event': dict(groups),
            'scope': 'recorded drive-play charge only; kickoff and period boundaries separate; no clock policy changes'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, required=True)
    parser.add_argument('--ratings', type=Path, required=True)
    parser.add_argument('--target-team', required=True)
    parser.add_argument('--output', type=Path, required=True, help='new output directory')
    args = parser.parse_args()
    payload = json.loads(args.game.read_text())
    if not payload.get('accepted') or not payload['summary']['valid_full_game']:
        raise ValueError('expected accepted original full-game evidence')
    digest = file_sha(args.ratings)
    if digest != payload['inputs']['ratings_profile_sha256']:
        raise ValueError('original frozen rating file hash mismatch')
    rows, _ = bridge._ratings(args.ratings)
    panel = export_panel(payload, rows, args.target_team)
    args.output.mkdir(parents=True, exist_ok=False)
    for name, obj in [('calls.json', panel), ('clock.json', clock_diagnostic(payload)),
                      ('manifest.json', {'game_sha256': file_sha(args.game), 'ratings_sha256': digest,
                                         'original_engine_commit': payload['inputs']['gridiron_engine_commit'],
                                         'selection': 'first compatible target rushing TD and incompletion; first compatible opponent run and pass; no changed inputs',
                                         'call_sha256': [x['original_call_sha256'] for x in panel]})]:
        (args.output / name).write_text(json.dumps(obj, indent=2) + '\n')


if __name__ == '__main__':
    main()
