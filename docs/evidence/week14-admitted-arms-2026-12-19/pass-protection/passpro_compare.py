"""Compare pass-protection measurements: six simulated arms against real NFL dropbacks (BDB 2025)."""
import csv, statistics as st, sys
from collections import defaultdict

D = sys.argv[1]
ARMS = ['old-main-split', 'current-main-split', 'current-main-unified-fixed',
        'current-main-unified-pass', 'current-main-unified-both', 'dev-unified']
NAMES = {'old-main-split': 'Old main, split', 'current-main-split': 'Current main, split',
         'current-main-unified-fixed': 'Current main, unified fixed', 'current-main-unified-pass': 'Current main, unified pass',
         'current-main-unified-both': 'Current main, unified pass and run', 'dev-unified': 'Dev, unified',
         'real-all': 'Real, all dropbacks', 'real-matched': 'Real, shotgun 4-man rush'}

def load(src):
    snaps = {(r['arm'], r['game'], r['play']): r for r in csv.DictReader(open(f'{D}/{src}-snaps.csv'))}
    players = list(csv.DictReader(open(f'{D}/{src}-players.csv')))
    return snaps, players

groups = defaultdict(lambda: {'snaps': [], 'players': []})
for src in ('sim', 'real'):
    snaps, players = load(src)
    for k, s in snaps.items():
        keys = [s['arm']] if src == 'sim' else ['real-all'] + (['real-matched'] if s['formation'] == 'SHOTGUN' and s['n_rush'] == '4' else [])
        for g in keys:
            groups[g]['snaps'].append(s)
    for p in players:
        s = snaps.get((p['arm'], p['game'], p['play']))
        keys = [p['arm']] if src == 'sim' else ['real-all'] + (['real-matched'] if s and s['formation'] == 'SHOTGUN' and s['n_rush'] == '4' else [])
        for g in keys:
            groups[g]['players'].append(p)

ORDER = ARMS + ['real-matched', 'real-all']
num = lambda v: float(v) if v not in ('', None) else None
def vals(rows, k, side=None):
    return [x for x in (num(r[k]) for r in rows if side is None or r['side'] == side) if x is not None]
def med(v):
    if not v:
        return 'n/a'
    q = st.quantiles(v, n=4) if len(v) > 1 else [v[0]] * 3
    return f'{st.median(v):.2f} ({q[0]:.2f}-{q[2]:.2f})'
def pct(a, b):
    return f'{100 * a / b:.0f}%' if b else 'n/a'

def table(title, cols):
    print(f'### {title}\n')
    print('| Group | ' + ' | '.join(c[0] for c in cols) + ' |')
    print('|---' * (len(cols) + 1) + '|')
    for g in ORDER:
        if g not in groups:
            continue
        print(f'| {NAMES[g]} | ' + ' | '.join(c[1](groups[g]) for c in cols) + ' |')
    print()

table('Snaps', [
    ('Snaps', lambda g: str(len(g['snaps']))),
    ('Time to throw or sack, s', lambda g: med(vals(g['snaps'], 'end_t'))),
    ('Pressured snaps', lambda g: pct(sum(1 for s in g['snaps'] if s['pressure_t']), len(g['snaps']))),
    ('Time to pressure, s', lambda g: med(vals(g['snaps'], 'pressure_t'))),
    ('Unblocked rushers per snap', lambda g: f"{st.mean(vals(g['snaps'], 'n_unblocked')):.2f}" if g['snaps'] else 'n/a'),
    ('Blockers per snap', lambda g: f"{st.mean(vals(g['snaps'], 'n_block')):.1f}" if g['snaps'] else 'n/a'),
])
def share(rows, k, side):
    v = vals(rows, k, side)
    return pct(sum(1 for x in v if x == 1), len(v))


table('Blockers', [
    ('Gap to rusher at snap, yd', lambda g: med(vals(g['players'], 'gap0', 'block'))),
    ('Blocked a rusher (label)', lambda g: pct(sum(1 for p in g['players'] if p['side'] == 'block' and p['n_blocked'] not in ('', '0')), sum(1 for p in g['players'] if p['side'] == 'block'))),
    ('Gap to blocked rusher at snap, yd', lambda g: med(vals(g['players'], 'pair_gap0', 'block'))),
    ('Snap to first contact, s', lambda g: med(vals(g['players'], 'first_contact_t', 'block'))),
    ('Longest block, s', lambda g: med(vals(g['players'], 'block_dur', 'block'))),
    ('Longest block, engine events, s', lambda g: med(vals(g['players'], 'ev_block_dur', 'block'))),
    ('Pushed back by 1.0 s, yd', lambda g: med(vals(g['players'], 'back_1.0', 'block'))),
    ('Pushed back by 2.0 s, yd', lambda g: med(vals(g['players'], 'back_2.0', 'block'))),
])
table('Rushers', [
    ('Unblocked (label)', lambda g: share(g['players'], 'unblocked', 'rush')),
    ('Unblocked (old 1.0 yd rule)', lambda g: share(g['players'], 'unblocked_geom', 'rush')),
    ('Snap to engaged, s', lambda g: med(vals(g['players'], 'engaged_t', 'rush'))),
    ('Shed before window end', lambda g: pct(sum(1 for p in g['players'] if p['side'] == 'rush' and p['shed_before_end'] == '1'), len(vals(g['players'], 'engaged_t', 'rush')))),
    ('Engaged to disengage, s', lambda g: med(vals(g['players'], 'disengage_dt', 'rush'))),
    ('Rusher reached pressure', lambda g: pct(len(vals(g['players'], 'pressure_t', 'rush')), sum(1 for p in g['players'] if p['side'] == 'rush'))),
])
table('Rusher penetration past the line, yd (median, middle half)', [
    (f'{t} s', (lambda t: lambda g: med(vals(g['players'], f'pen_{t}', 'rush')))(t)) for t in ('0.5', '1.0', '1.5', '2.0', '2.5')])
table('Rusher distance to QB, yd (median, middle half)', [
    (f'{t} s', (lambda t: lambda g: med(vals(g['players'], f'qbdist_{t}', 'rush')))(t)) for t in ('0.5', '1.0', '1.5', '2.0', '2.5')])
