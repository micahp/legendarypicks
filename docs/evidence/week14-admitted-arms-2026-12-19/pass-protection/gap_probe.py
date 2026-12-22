"""Blocker to nearest-rusher distance over the first second, sim and real, to set the contact distance."""
import csv, glob, gzip, json, math, statistics as st, sys
from collections import defaultdict

STEPS = [0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.7, 1.0]

def series(pos, blockers, rushers, t):
    out = defaultdict(list)
    for b in blockers:
        for s in STEPS:
            i = next((k for k, x in enumerate(t) if abs(x - s) < 0.051), None)
            if i is None:
                continue
            out[s].append(min(math.hypot(pos[b][i][0] - pos[r][i][0], pos[b][i][1] - pos[r][i][1]) for r in rushers))
    return out

def show(name, acc):
    print(name, ' '.join(f'{s:.1f}s:{st.median(acc[s]):.2f}/{sorted(acc[s])[len(acc[s]) // 10]:.2f}' for s in STEPS if acc[s]))

sim = defaultdict(list)
for f in sorted(glob.glob('/root/runs/week-14/admitted-local-smoke/out/current-main-unified-pass/*-300001.full.json.gz'))[:3]:
    rec = json.load(gzip.open(f, 'rt'))['record']
    for d in rec['drives']:
        for x in d['plays']:
            ae = x.get('autonomous_execution')
            if not ae or x['event_type'] not in ('pass_complete', 'pass_incomplete', 'interception', 'sack'):
                continue
            er = ae['engine_result']; tr = er['trajectory']
            task = {e['player_id']: e['task'].get('kind') for e in er['events'] if e['type'] == 'assignment_executed'}
            ro = tr['roster']; fr = tr['frames'][::3]
            pos = {p['id']: [(f[j * 6], f[j * 6 + 1]) for f in fr] for j, p in enumerate(ro)}
            bl = [p['id'] for p in ro if p['slot'] in ('LT', 'LG', 'C', 'RG', 'RT')]
            ru = [p['id'] for p in ro if task.get(p['id']) == 'rush']
            for s, v in series(pos, bl, ru, [i * 0.1 for i in range(len(fr))]).items():
                sim[s] += v
show('sim  median/p10', sim)

root = '/root/nfl-tracking-data/bdb2025/code-data'
pos_of = {r['nflId']: r['position'] for r in csv.DictReader(open(f'{root}/players.csv'))}
drop = {(r['gameId'], r['playId']): r['possessionTeam'] for r in csv.DictReader(open(f'{root}/plays.csv')) if r['isDropback'] == 'TRUE'}
rush = defaultdict(set)
for r in csv.DictReader(open(f'{root}/player_play.csv')):
    if r['wasInitialPassRusher'] == '1':
        rush[(r['gameId'], r['playId'])].add(r['nflId'])
real = defaultdict(list); cur, buf, done = None, [], 0

def flush(key, rows):
    global done
    if key not in drop or not rows:
        return
    snap = next((int(r['frameId']) for r in rows if r['frameType'] == 'SNAP'), None)
    if snap is None:
        return
    by = defaultdict(dict)
    for r in rows:
        by[r['nflId']][int(r['frameId'])] = (float(r['x']), float(r['y']))
    clubs = {r['nflId']: r['club'] for r in rows}
    bl = [p for p in by if clubs[p] == drop[key] and pos_of.get(p) in ('T', 'G', 'C')]
    ru = [p for p in rush[key] if p in by]
    if not bl or not ru:
        return
    frames = [f for f in range(snap, snap + 11) if all(f in by[p] for p in bl + ru)]
    if not frames or frames[0] != snap:
        return
    pos = {p: [by[p][f] for f in frames] for p in bl + ru}
    for s, v in series(pos, bl, ru, [(f - snap) / 10 for f in frames]).items():
        real[s] += v
    done += 1

with open(f'{root}/tracking_week_1.csv', newline='') as fh:
    for r in csv.DictReader(fh):
        key = (r['gameId'], r['playId'])
        if key != cur:
            flush(cur, buf); cur, buf = key, []
            if done >= 300:
                break
        if key in drop and r['frameType'] != 'BEFORE_SNAP':
            buf.append(r)
show(f'real median/p10 ({done} plays)', real)
