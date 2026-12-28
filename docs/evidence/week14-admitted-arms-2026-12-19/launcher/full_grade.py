"""Grade the full Week 14 arm run: 15 games x 10 seeds per arm, saved games only."""
import collections, glob, gzip, json, os, sqlite3, sys
from pathlib import Path
R = Path(sys.argv[1])
ARMS = ['old-main-split', 'current-main-split', 'current-main-unified-fixed',
        'current-main-unified-pass', 'current-main-unified-both', 'dev-unified']
db = sqlite3.connect(f'file:{R}/inputs/slim.db?mode=ro', uri=True)
real = {r[0]: r[1:] for r in db.execute('select game_id,away_score,home_score,away_moneyline,home_moneyline,spread_line,total_line from nfl_schedule where season=2026 and week=14')}
imp = lambda ml: -ml / (-ml + 100) if ml < 0 else 100 / (ml + 100)
print('| Arm | Games x seeds | Winners right | Win Brier | Margin error | Total error | Points per team | Rush yd per team | Comp / att per team | Sacks per team | Score check passed |')
print('|---|---|---|---|---|---|---|---|---|---|---|')
for arm in ARMS:
    per = collections.defaultdict(list); tot = collections.Counter(); n = 0
    for f in glob.glob(f'{R}/out/{arm}/*.json.gz'):
        if f.endswith('.full.json.gz'): continue
        game = os.path.basename(f)[:-8].rsplit('-', 1)[0]
        p = json.load(gzip.open(f, 'rt')); s, t = p['summary'], p['record']['stats']['team']
        per[game].append((s['home_points'], s['away_points']))
        tot['pts'] += s['home_points'] + s['away_points']
        for k in ('rush_yds', 'pass_comp', 'pass_att'): tot[k] += t['A'].get(k, 0) + t['B'].get(k, 0)
        tot['sacks'] += sum(x.get('event_type') == 'sack' for d in p['record']['drives'] for x in d['plays'])
        tot['acc'] += bool(p['accepted']); n += 1
    right = brier = merr = terr = 0
    for game, xs in per.items():
        ra, rh = real[game][0], real[game][1]
        pw = sum(h > a for h, a in xs) / len(xs) + 0.5 * sum(h == a for h, a in xs) / len(xs)
        hw = 1.0 if rh > ra else 0.0 if rh < ra else 0.5
        right += (pw > 0.5) == (hw == 1.0) if pw != 0.5 else 0
        brier += (pw - hw) ** 2
        merr += abs(sum(h - a for h, a in xs) / len(xs) - (rh - ra))
        terr += abs(sum(h + a for h, a in xs) / len(xs) - (rh + ra))
    g, tg = len(per), 2 * n
    print(f"| {arm} | {g} x {n // g} | {right} of {g} | {brier / g:.3f} | {merr / g:.1f} | {terr / g:.1f} | {tot['pts'] / tg:.1f} | {tot['rush_yds'] / tg:.0f} | {tot['pass_comp'] / tg:.1f} / {tot['pass_att'] / tg:.1f} | {tot['sacks'] / tg:.2f} | {tot['acc']} of {n} |")
right = brier = merr = terr = 0
for game in per:
    ra, rh, aml, hml, spread, total = real[game]
    ph = imp(hml) / (imp(hml) + imp(aml)); hw = 1.0 if rh > ra else 0.0 if rh < ra else 0.5
    right += (ph > 0.5) == (hw == 1.0); brier += (ph - hw) ** 2
    merr += abs(spread - (rh - ra)); terr += abs(total - (rh + ra))
g = len(per)
print(f"| Betting market | {g} | {right} of {g} | {brier / g:.3f} | {merr / g:.1f} | {terr / g:.1f} | | | | | |")
print(f"REALPTS {sum(real[x][0] + real[x][1] for x in per) / (2 * g):.1f}")
