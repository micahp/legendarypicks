#!/usr/bin/env python3
"""Named-roster capability probe; no full games, calibration, or outcome forcing.

Uses the actual V1 Complete pre-snap input builder, assigned executor,
classification, typed CEG adapter and exact possession reducer. Each fixed
seed starts from the same authored legal state. Family is a pre-snap
experimental input. Do not change ratings, lineups, policy or seed population
after viewing results. This is not a forecast or a distribution-fit experiment.
"""
from __future__ import annotations
import argparse
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import subprocess
import sys

HERE=Path(__file__).resolve().parent
REPO=HERE.parents[1]
sys.path[:0]=[str(HERE),str(REPO),str(REPO/'backend')]
import autonomous_game as ag
import gridiron_bridge as bridge

SCHEMA='lp-named-scrimmage-capability-v1'
FAMILIES=('run','pass')
SIDES=('A','B')
DIRECTIONS=(1,-1)
SEEDS=tuple(range(300001,300033))


def digest(obj):
    return hashlib.sha256(json.dumps(obj,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def pass_measurements(call,result):
    """Physical catch point and terminal displacement, never target-route depth."""
    catch=next((e for e in result['events'] if e['type']=='catch'),None)
    raw=result.get('result') or {}
    if not catch or not isinstance(catch.get('at'),dict) or not raw.get('final_ball_spot'):
        return None
    x=catch['at']['x']
    direction=call['situation']['offense_direction']
    air=(x-call['situation']['yardline_100'])*direction
    yac=(raw['final_ball_spot']['x_yards']-x)*direction
    gain=air+yac
    return {'air_yards':air,'yards_after_catch':yac,'gain':gain,
            'gain_band':'nonpositive' if gain<1 else 'short' if gain<10 else 'medium' if gain<20 else 'explosive',
            'air_band':'behind_los' if air<0 else 'short' if air<10 else 'medium' if air<20 else 'deep',
            'catch_player':catch['player_id']}


def positive(call,result,generated,applied,state,family):
    raw=result['result']; events=result['events']
    ids={e.get('player_id') for e in events if e['type']=='assignment_executed'}
    expected=set(call['offense']['lineup'].values())|set(call['defense']['lineup'].values())
    steps=('snap','snap_receive','handoff','whistle') if family=='run' else ('snap','snap_receive','throw','catch','whistle')
    offset=-1
    for step in steps:
        offset=next((i for i in range(offset+1,len(events)) if events[i]['type']==step),-1)
        if offset<0:return False
    gain=(raw['final_ball_spot']['x_yards']-call['situation']['yardline_100'])*state['offense_direction']
    if abs(gain-raw['yards_gained'])>.004:return False
    if family=='run':
        correct_actor=raw['carrier_id']==call['offense']['lineup']['RB']
    else:
        measured=pass_measurements(call,result)
        correct_actor=(measured is not None and measured['catch_player']==raw['carrier_id'] and
            raw['carrier_id'] in [call['offense']['lineup'][slot] for slot in ('WR1','WR2','WR3','TE','RB')])
    legal=applied.state_after
    positive_legal=(applied.terminal=='touchdown' and applied.scoring_team==state['offense']
        or legal is not None and legal['offense']==state['offense'] and legal['yl']<state['yl'])
    return bool(result['status']=='complete' and result['diagnostics']['reconciliation']['ok']
        and result['diagnostics']['outcome_inputs']==[] and len(ids)==22 and ids==expected
        and correct_actor and raw['possession_team']==call['offense']['team']
        and not raw['turnover'] and not raw.get('fumble') and not raw.get('loose_ball_ruling')
        and not any(e['type'] in ('pass_interference','interception','fumble') for e in events)
        and generated['event']==('run' if family=='run' else 'pass_complete')
        and generated['row']['yards_gained']>0 and gain>=1 and positive_legal)


def probe(source,side,family,direction,seed,concept='default'):
    state={'offense':side,'defense':'B' if side=='A' else 'A','quarter':2,'clock':430,
           'down':2,'togo':6,'yl':55,'offense_direction':direction,'exact_legal_placement':True}
    context={'direction':direction,'play_index':seed,'score_diff':0}
    source.last_generated_play=None
    source.current_score_diff=0
    source.current_team=side
    source.play_index=seed
    prepared=source.participation.prepare(source.team_by_side[side],state,
                       source._decision_seed(seed,'gridiron'),group='11')
    call,provenance=bridge.build_call(source.snapshot_path,source.field,source.participation_sha256,
        source.profile_paths,source.playbook_manifest,seed=source._decision_seed(seed,'gridiron'),
        family=family,state=state,ratings_path=source._rating_profile_path(),prepared_participation=prepared,
        resolved_rosters=source._actor_resolved_rosters)
    if family=='pass' and concept!='default':
        # Explicit pre-snap research calls, not a modification of the game playcaller.
        call['assignments']=source.session.request('example_assignments',
            concept='slant_flat' if concept=='flat_first' else concept,
            coverage='man',direction=call['offense']['call']['direction'])['value']
        if concept=='flat_first':call['assignments']['offense']['QB']['read_order']=['WR3','WR2','WR1','RB']
    provenance={**provenance,'probe_concept':concept}
    # Isolated snap: do not commit participation history or consume a subsequent snap.
    call['output_mode']='result_only'
    source.last_generated_play={'call':call,'state':state,'provenance':provenance}
    result,timing=source.session.play(call)
    generated=source._map_scrimmage_result(call,result,timing,provenance,state,context,
                  {'selection':'predeclared_capability_probe'},family)
    applied=source.apply_event(state,generated['event_record'])
    row={'side':side,'family':family,'direction':direction,'seed':seed,'state':state,'probe_concept':concept,
        'call':call,'call_sha256':digest(call),'provenance':provenance,'result':result,
        'events_sha256':digest(result['events']),'typed_event':asdict(generated['event_record']),
        'mapped_event':generated['event'],'mapped_row':generated['row'],
        'legal_after':applied.state_after,'terminal':applied.terminal,'flags':applied.flags,
        'pass_measurements':pass_measurements(call,result) if family=='pass' else None,
        'positive':positive(call,result,generated,applied,state,family)}
    return row


def run(args):
    out=args.output
    out.mkdir(parents=True,exist_ok=False)
    source=ag.AutonomousGameExecution(seed=300001,snapshot_path=str(args.snapshot),
        participation_path=str(args.participation_field),participation_sha256=args.participation_sha256,
        playbook_dir=str(args.playbook_dir),playbook_manifest=str(args.playbook_manifest),
        engine_root=str(args.engine_root),ratings_path=str(args.rating_profile),
        participation_snap_counts=(args.participation_snap_counts,args.participation_snap_counts_sha256)
            if args.participation_snap_counts else None,
        participation_entry_current=args.participation_entry_current,
        allow_unverified_snapshot=args.allow_unverified_snapshot,exact_legal_placement=True)
    try:
        meta={'schema':SCHEMA,'game_id':source.snapshot['schedule']['game_id'],
            'snapshot_file_sha256':hashlib.sha256(args.snapshot.read_bytes()).hexdigest(),
            'snapshot_sha256':source.snapshot['snapshot_sha256'],'engine_commit':source.session.commit,
            'lp_commit':subprocess.check_output(['git','rev-parse','HEAD'],cwd=REPO,text=True).strip(),
            'preflight':source.preflight_report,'seed_population':list(SEEDS),'cells':[]}
        (out/'manifest.json').write_text(json.dumps(meta,indent=2,sort_keys=True)+'\n')
        witnesses=[]
        with (out/'attempts.jsonl').open('x') as stream:
            for side in SIDES:
                for family in FAMILIES:
                    for direction in DIRECTIONS:
                        counts={'attempts':0,'executed':0,'positive':0,'errors':0}
                        name=f'{side}-{family}-{direction}'
                        bands=('positive',) if family=='run' else ('short','medium','explosive')
                        first={}
                        counts['positive_by_band']={b:0 for b in bands}
                        concepts=('default',) if family=='run' else ('default','flat_first','curls')
                        counts['by_concept']={}
                        for concept in concepts:
                            cell={'attempts':0,'executed':0,'positive':0,'errors':0,'positive_by_band':{b:0 for b in bands}}
                            counts['by_concept'][concept]=cell
                            for seed in SEEDS:
                                counts['attempts']+=1;cell['attempts']+=1
                                try:
                                    row=probe(source,side,family,direction,seed,concept)
                                    counts['executed']+=1;cell['executed']+=1
                                    if row['positive']:
                                        counts['positive']+=1;cell['positive']+=1
                                        band='positive' if family=='run' else row['pass_measurements']['gain_band']
                                        counts['positive_by_band'][band]+=1;cell['positive_by_band'][band]+=1
                                        if band not in first:first[band]=row
                                except Exception as exc:
                                    counts['errors']+=1;cell['errors']+=1
                                    row={'side':side,'family':family,'direction':direction,'seed':seed,'probe_concept':concept,
                                         'positive':False,'error_type':type(exc).__name__,'error':str(exc),
                                         'last_generated_play':getattr(source,'last_generated_play',None)}
                                stream.write(json.dumps(row,sort_keys=True,separators=(',',':'))+'\n');stream.flush()
                        for band,example in first.items():
                            # Replay original call, with complete trajectory output. No other input changes.
                            from copy import deepcopy
                            call=deepcopy(example['call']);call.pop('output_mode',None)
                            replay,timing=source.session.play(call)
                            if replay['result']!=example['result']['result'] or replay['events']!=example['result']['events']:
                                raise AssertionError('witness replay changed result or events:'+name+':'+band)
                            (out/(name+'-'+band+'-witness.json')).write_text(json.dumps({'attempt':example,'replay_call':call,
                                'replay':replay,'timing':timing},sort_keys=True,separators=(',',':'))+'\n')
                            witnesses.append({'cell':name,'band':band,'seed':example['seed'],'result':example['result']['result'],
                                              'pass_measurements':example['pass_measurements']})
                        counts['missing_required_bands']=[b for b in (('positive',) if family=='run' else ('short','medium')) if b not in first]
                        meta['cells'].append({'side':side,'family':family,'direction':direction,**counts})
                        print(json.dumps(meta['cells'][-1],sort_keys=True),flush=True)
        meta['witnesses']=witnesses
        meta['passed']=not any(c['missing_required_bands'] for c in meta['cells'])
        meta['scope']='512 isolated named-player snaps; default and authored alternative calls reported separately'
        (out/'summary.json').write_text(json.dumps(meta,indent=2,sort_keys=True)+'\n')
        return 0 if meta['passed'] else 1
    finally:source.close()


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('snapshot','participation-field','playbook-dir','playbook-manifest','engine-root','rating-profile','output'):
        p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--participation-sha256',required=True)
    p.add_argument('--participation-snap-counts',type=Path)
    p.add_argument('--participation-snap-counts-sha256')
    p.add_argument('--participation-entry-current',action=argparse.BooleanOptionalAction,default=True)
    p.add_argument('--allow-unverified-snapshot',action='store_true')
    args=p.parse_args(argv)
    if bool(args.participation_snap_counts)!=bool(args.participation_snap_counts_sha256) or (
            args.participation_entry_current and not args.participation_snap_counts):
        p.error('match frozen participation snap-count path/hash and HE configuration')
    return run(args)


if __name__=='__main__':raise SystemExit(main())
