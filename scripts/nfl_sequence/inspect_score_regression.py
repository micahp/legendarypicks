#!/usr/bin/env python3
"""Inspect archived autonomous full-game outputs without running or altering games."""
import argparse
import collections
import json
from pathlib import Path


def inspect(payload):
    r = payload.get('record', payload)
    drives = r.get('drives') or []
    kicks = r.get('kickoffs') or []
    scoring = []
    totals = collections.Counter()
    drive_counts = collections.Counter()
    snaps = collections.Counter()
    runoff = collections.Counter()
    event_counts = collections.Counter()
    def add_score(team, kind, points, **location):
        if type(points) is not int or points <= 0:
            return
        totals[team] += points
        scoring.append(dict(team=team, kind=kind, points=points, **location))
    for d in drives:
        off = d.get('offense_team')
        drive_counts[str(off)] += 1
        plays = d.get('plays') or []
        for p in plays:
            o = p.get('outcome') or {}
            snaps[str(off)] += 1
            n = o.get('clock_runoff_seconds')
            if type(n) is int:
                runoff[str(off)] += n
            event_counts[str(off) + ':' + str(p.get('event_type'))] += 1
        q = d.get('points_scored_on_drive') or {}
        last = plays[-1] if plays else {}
        last_o = last.get('outcome') or {}
        if q:
            team = q.get('team')
            terminal = d.get('terminal')
            kind = ('field_goal' if d.get('field_goal_made') is True else
                    'safety' if terminal == 'safety' else
                    'special_teams_touchdown' if last.get('event_type') in
                    ('punt','blocked_punt','field_goal','blocked_field_goal') else
                    'offensive_touchdown' if team == off else 'defensive_touchdown')
            add_score(team, kind, q.get('points'), drive=d.get('index'),
                      offense=off, quarter=d.get('end_quarter'), clock=d.get('end_clock'),
                      plays=len(plays), start=(plays[0].get('state_before') if plays else None),
                      final_event=last.get('event_type'), final_outcome=last_o,
                      final_sequence=last.get('sequence'))
            add_score('B' if team == 'A' else 'A', 'try_return', q.get('opponent_points',0),
                      drive=d.get('index'))
    for i,k in enumerate(kicks):
        team=k.get('scoring_team')
        add_score(team, 'free_kick_' + str(k.get('terminal')), k.get('points_scored'),
                  kickoff=i, facts=k)
        add_score('B' if team == 'A' else 'A','kick_try_return',k.get('opponent_points',0),kickoff=i)
    return {'game_id':payload.get('game_id',r.get('game_id')), 'seed':payload.get('seed',r.get('seed')),
            'inputs':payload.get('inputs'), 'team_identity':r.get('team_identity'),
            'points':r.get('points'), 'credited_score_totals':dict(totals),
            'scoring_sum_matches':all(totals[k]==v for k,v in (r.get('points') or {}).items()),
            'drive_counts':dict(drive_counts), 'drive_event_counts':dict(snaps),
            'recorded_runoff_seconds':dict(runoff), 'events_by_offense':dict(event_counts),
            'team_stats':(r.get('stats') or {}).get('team'), 'scoring_events':scoring}


def compare(a,b):
    x,y=a.get('inputs') or {}, b.get('inputs') or {}
    return {k:{'first':x.get(k),'other':y.get(k)} for k in sorted(set(x)|set(y)) if x.get(k)!=y.get(k)}


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('files', nargs='+', type=Path)
    args=ap.parse_args()
    results=[inspect(json.loads(p.read_text())) for p in args.files]
    print(json.dumps({'runs':[{'path':str(p),**r} for p,r in zip(args.files,results)],
                      'input_differences_from_first':[compare(results[0],r) for r in results[1:]]},
                     indent=2,sort_keys=True))


if __name__=='__main__':
    main()
