"""More game stats for the Week 14 arm run, per team-game, with the real Week 14 games for comparison."""
import collections, glob, gzip, json, os, sqlite3, statistics as st, sys
from pathlib import Path
R = Path(sys.argv[1])
ARMS = ['old-main-split', 'current-main-split', 'current-main-unified-fixed',
        'current-main-unified-pass', 'current-main-unified-both', 'dev-unified']
DROP = ('pass_complete', 'pass_incomplete', 'interception', 'sack')
COLS = ['drives', 'plays', 'rush_att', 'ypc', 'run20', 'run10_19', 'stuff', 'run_p50', 'pass_att', 'comp_pct',
        'ypa', 'sack_rate', 'int', 'fum_lost', 'punts', 'fga', 'td', 'fourth_go', 'fourth_conv', 'penalties']
HEAD = ['Drives', 'Plays', 'Rush att', 'Yd per carry', 'Runs 20+', 'Runs 10-19', 'Runs 0 or less', 'Run median',
        'Pass att', 'Comp %', 'Yd per att', 'Sack %', 'INT', 'Fum lost', 'Punts', 'FG att', 'TD',
        '4th-down tries', '4th-down conv', 'Penalties']

def summarise(c, runs, games):
    tg = 2 * games
    drop = c['drop'] or 1
    return {'drives': c['drives'] / tg, 'plays': c['plays'] / tg, 'rush_att': len(runs) / tg,
            'ypc': sum(runs) / max(len(runs), 1), 'run20': 100 * sum(r >= 20 for r in runs) / max(len(runs), 1),
            'run10_19': 100 * sum(10 <= r < 20 for r in runs) / max(len(runs), 1),
            'stuff': 100 * sum(r <= 0 for r in runs) / max(len(runs), 1), 'run_p50': st.median(runs) if runs else 0,
            'pass_att': c['att'] / tg, 'comp_pct': 100 * c['comp'] / max(c['att'], 1), 'ypa': c['pass_yds'] / max(c['att'], 1),
            'sack_rate': 100 * c['sack'] / drop, 'int': c['int'] / tg, 'fum_lost': c['fum'] / tg, 'punts': c['punt'] / tg,
            'fga': c['fga'] / tg, 'td': c['td'] / tg, 'fourth_go': c['go'] / tg, 'fourth_conv': c['conv'] / tg,
            'penalties': c['pen'] / tg}

def fmt(k, v):
    if v is None:
        return 'n/a'
    return f'{v:.0f}%' if k in ('run20', 'run10_19', 'stuff', 'comp_pct') else f'{v:.1f}%' if k == 'sack_rate' else f'{v:.1f}'

rows = []
for arm in ARMS:
    c, runs, games = collections.Counter(), [], 0
    for f in glob.glob(f'{R}/out/{arm}/*.json.gz'):
        if f.endswith('.full.json.gz'):
            continue
        p = json.load(gzip.open(f, 'rt'))
        t = p['record']['stats']['team']
        games += 1
        for s in 'AB':
            c['drives'] += t[s].get('drives', 0); c['td'] += t[s].get('touchdowns', 0)
            c['fum'] += t[s].get('fumbles_lost', 0); c['pass_yds'] += t[s].get('pass_yds', 0)
        for d in p['record']['drives']:
            for x in d['plays']:
                e, o, b, a = x.get('event_type'), x.get('outcome') or {}, x.get('state_before') or {}, x.get('state_after') or {}
                y = o.get('yards_gained') or 0
                if e == 'run':
                    runs.append(y)
                if e in DROP:
                    c['drop'] += 1
                if e in ('pass_complete', 'pass_incomplete', 'interception'):
                    c['att'] += 1
                c['comp'] += e == 'pass_complete'; c['sack'] += e == 'sack'; c['int'] += e == 'interception'
                c['punt'] += e == 'punt'; c['fga'] += e == 'field_goal_attempt'
                c['plays'] += e in DROP + ('run',)
                c['pen'] += bool(o.get('penalty'))
                if b.get('down') == 4 and e in DROP + ('run',):
                    c['go'] += 1
                    c['conv'] += (a.get('offense_team') == b.get('offense_team') and a.get('down') == 1) or bool(o.get('touchdown'))
    rows.append((arm, summarise(c, runs, games)))

db = sqlite3.connect(f'file:{R}/inputs/slim.db?mode=ro', uri=True)
q = list(db.execute('select game_id,posteam,drive,play_type,yards_gained,complete_pass,passing_yards,sack,interception,'
                    'fumble_lost,touchdown,down,penalty,pass_attempt,series_result,two_point_attempt from nfl_pbp where season=2026 and week=14'))
c, runs = collections.Counter(), []
games = len({r[0] for r in q})
c['drives'] = len({(r[0], r[1], r[2]) for r in q if r[1] and r[2] is not None})
for (g, pos, drv, pt, y, comp, pyds, sack, inter, fl, td, down, pen, patt, sres, two) in q:
    y = y or 0
    if two:
        continue
    if pt == 'run':
        runs.append(y)
    if pt == 'pass':
        c['drop'] += 1
        if sack: c['sack'] += 1
        else: c['att'] += 1
        c['comp'] += bool(comp); c['pass_yds'] += pyds or 0; c['int'] += bool(inter)
    c['plays'] += pt in ('run', 'pass'); c['punt'] += pt == 'punt'; c['fga'] += pt == 'field_goal'
    c['fum'] += bool(fl); c['td'] += bool(td) and pt in ('run', 'pass', 'punt', 'kickoff', 'field_goal')
    c['pen'] += bool(pen)
    if down == 4 and pt in ('run', 'pass'):
        c['go'] += 1; c['conv'] += sres in ('First down', 'Touchdown')
real = summarise(c, runs, games)
# The slim.db copy has penalty and fumble_lost empty for every play; do not show them as zero.
for k, col in (('fum_lost', 'fumble_lost'), ('penalties', 'penalty')):
    if db.execute(f'select count({col}) from nfl_pbp where season=2026 and week=14').fetchone()[0] == 0:
        real[k] = None
rows.append(('Real Week 14', real))

for part in (COLS[:10], COLS[10:]):
    print('| Arm | ' + ' | '.join(HEAD[COLS.index(k)] for k in part) + ' |')
    print('|---' * (len(part) + 1) + '|')
    for name, s in rows:
        print(f'| {name} | ' + ' | '.join(fmt(k, s[k]) for k in part) + ' |')
    print()
