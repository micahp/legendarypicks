"""Grade week 15 sims (SLC V1.5, V2 Simplified, V1 Complete main and dev) against final scores.
Reads saved outputs only. Writes grades.json and GRADES.md to the out folder given as argv[2]."""
import csv, glob, gzip, json, os, sys, collections

GAMES_CSV, OUT = sys.argv[1], sys.argv[2]
SLC = '/root/runs/week-15/slc-family-100-20261220/out'
V1C = '/root/runs/week-15/v1c/out'
SLC_MODELS = ['v1.5-reconciled', 'v2-simplified-reconciled']
V1C_ARMS = {'ade7ba6': 'V1 Complete main (split, ade7ba6)', 'dcc4112': 'V1 Complete dev (unified, dcc4112)'}

actual, market = {}, {}
for r in csv.DictReader(open(GAMES_CSV)):
    if r['season'] == '2026' and r['week'] == '15':
        market[r['game_id']] = (float(r['spread_line']), float(r['total_line']))
        if r['away_score'] != '':
            actual[r['game_id']] = (int(r['away_score']), int(r['home_score']))

def v1c_complete(s, row):
    return (row.get('validation_error') is None and not row.get('error') and s.get('legal_game_complete') is True
            and s.get('autonomous_player_execution_complete') is True and s.get('blocker') is None
            and not s.get('unsupported_rules') and s.get('status') in ('complete_regulation', 'complete_overtime')
            and s.get('valid_full_game', True) is True and s.get('snapshot_verified', True) is True)

def game_line(gid, away, home, p_home, n, blocked, extra=None):
    a, h = actual[gid]; spread, total = market[gid]
    margin, tot = home - away, home + away
    am, at = h - a, h + a
    outcome = 1.0 if am > 0 else (0.0 if am < 0 else 0.5)
    d = {'game': gid, 'n': n, 'blocked': blocked, 'away_mean': round(away, 1), 'home_mean': round(home, 1),
         'p_home': round(p_home, 3), 'actual': [a, h], 'spread': spread, 'total': total,
         'brier': round((p_home - outcome) ** 2, 4), 'margin_err': round(abs(margin - am), 1),
         'total_err': round(abs(tot - at), 1),
         'win_right': None if am == 0 else int((p_home > 0.5) == (am > 0)) if p_home != 0.5 else None,
         'cover_right': None if am == spread or margin == spread else int((margin > spread) == (am > spread)),
         'over_right': None if at == total or tot == total else int((tot > total) == (at > total))}
    if extra: d.update(extra)
    return d

models = collections.OrderedDict()
for m in SLC_MODELS:
    rows = []
    for gid in sorted(actual):
        f = f'{SLC}/{gid[5:]}/{m}.json.gz'
        if not os.path.exists(f):
            continue
        d = json.load(gzip.open(f))
        s = d['summary']; v = s['valid_full_game_distribution']
        extra = {'snapshot_class': d.get('snapshot_class'), 'run_class': d.get('run_class')}
        if s['valid_full_games']:
            blocked = s['attempted_games'] - s['valid_full_games']
            rows.append(game_line(gid, v['scores']['away']['mean'], v['scores']['home']['mean'],
                                  v['win_probability']['home'] + 0.5 * v['win_probability']['tie'],
                                  s['valid_full_games'], blocked, extra))
        else:  # research class with score_scope regulation_end_only: grade the completed games' recorded scores
            o = [x for x in s['outcomes'] if x.get('complete_game') and x.get('status') in ('complete_regulation', 'complete_overtime')]
            hw = sum(1.0 if x['home_points'] > x['away_points'] else 0.5 if x['home_points'] == x['away_points'] else 0.0 for x in o)
            extra['score_scope'] = 'regulation_end_only'
            rows.append(game_line(gid, sum(x['away_points'] for x in o) / len(o), sum(x['home_points'] for x in o) / len(o),
                                  hw / len(o), len(o), s['attempted_games'] - len(o), extra))
    models[m] = rows

for arm, label in V1C_ARMS.items():
    per = collections.defaultdict(lambda: {'n': 0, 'a': 0, 'h': 0, 'hw': 0.0, 'bad': 0, 'acc': 0, 'att': 0})
    for line in open(f'{V1C}/{arm}/rows.jsonl'):
        r = json.loads(line); g = per[r['game']]; g['att'] += 1
        s = r.get('summary') or {}
        if not v1c_complete(s, r):
            g['bad'] += 1; continue
        g['n'] += 1; g['a'] += s['away_points']; g['h'] += s['home_points']
        g['hw'] += 1.0 if s['home_points'] > s['away_points'] else (0.5 if s['home_points'] == s['away_points'] else 0.0)
        g['acc'] += 1 if r.get('accepted') else 0
    rows = []
    for gid in sorted(actual):
        g = per.get(gid)
        if not g or g['n'] == 0:
            continue
        rows.append(game_line(gid, g['a'] / g['n'], g['h'] / g['n'], g['hw'] / g['n'], g['n'], g['bad'],
                              {'score_check_passed': g['acc'], 'seeds_attempted': g['att']}))
    models[label] = rows

# market as a model: p_home from spread is not stored; use the line itself for margin/total errors only
mrows = []
for gid in sorted(actual):
    spread, total = market[gid]
    mrows.append(game_line(gid, (total - spread) / 2, (total + spread) / 2, 0.5, 0, 0))
models['Market (closing line)'] = mrows

def agg(rows, games=None):
    rows = [r for r in rows if games is None or r['game'] in games]
    if not rows:
        return None
    k = len(rows)
    def frac(key):
        v = [r[key] for r in rows if r[key] is not None]
        return f'{sum(v)}/{len(v)}'
    return {'games': k, 'brier': round(sum(r['brier'] for r in rows) / k, 3),
            'margin_err': round(sum(r['margin_err'] for r in rows) / k, 1),
            'total_err': round(sum(r['total_err'] for r in rows) / k, 1),
            'win_right': frac('win_right'), 'cover_right': frac('cover_right'), 'over_right': frac('over_right'),
            'ppt': round(sum(r['away_mean'] + r['home_mean'] for r in rows) / (2 * k), 1),
            'blocked': f"{sum(r['blocked'] for r in rows)}/{sum(r['n'] + r['blocked'] for r in rows)}"}

os.makedirs(OUT, exist_ok=True)
json.dump({'actual': actual, 'market': market, 'models': models}, open(f'{OUT}/grades.json', 'w'), indent=1)

done = sorted(actual)
v1c_games = sorted(set.intersection(*[{r['game'] for r in models[l]} for l in V1C_ARMS.values()]))
L = []
L.append('# Week 15 sims: graded against final scores\n')
L.append(f'Graded {os.environ.get("GRADED_AT", "")}. Final scores and closing lines come from the nflverse games file. '
         f'{len(done)} of 16 games are final. DET at MIN and NE at KC are not final yet.\n')
L.append('- SLC models: 100 seeds per game, seeds 300001 to 300100.')
L.append('- V1 Complete is still running. Only games with saved seeds are graded. A seed counts when the game completed; the score-quality check is not applied, and the number of seeds that passed it is shown.')
L.append('- Brier uses the home win share of seeds (a tie counts half). Cover uses the closing spread, Over uses the closing total. Pushes are left out.')
L.append('- BAL at PIT ended 13-13. It has no win result. Its SLC runs used a snapshot finalized after kickoff (post_kickoff_finalized). For V1.5 that run stored scores as regulation_end_only, so its BAL grade uses those recorded scores.')
L.append('- The market row has no win probability, so its Brier is not meaningful (shown as 0.250).\n')
hdr = '| Model | Games | Brier | Margin error | Total error | Win right | Cover right | Over right | Points per team | Blocked seeds |\n|---|---|---|---|---|---|---|---|---|---|'
def table(title, games):
    L.append(f'## {title}\n'); L.append(hdr)
    for name, rows in models.items():
        a = agg(rows, set(games))
        if a:
            L.append(f"| {name} | {a['games']} | {a['brier']:.3f} | {a['margin_err']} | {a['total_err']} | {a['win_right']} | {a['cover_right']} | {a['over_right']} | {a['ppt']} | {a['blocked']} |")
    L.append('')
table(f'All final games ({len(done)})', done)
table(f'Games with V1 Complete seeds in both arms (MIA_GB is partial) ({len(v1c_games)}: {", ".join(g[8:] for g in v1c_games)})', v1c_games)
L.append('## By game (mean simulated score away-home, home win share in brackets)\n')
names = list(models)[:-1]
L.append('| Game | Actual | Spread | Total | ' + ' | '.join(names) + ' |')
L.append('|---' * (4 + len(names)) + '|')
for gid in done:
    a, h = actual[gid]; sp, to = market[gid]
    cells = []
    for n in names:
        r = next((x for x in models[n] if x['game'] == gid), None)
        cells.append(f"{r['away_mean']:.0f}-{r['home_mean']:.0f} ({r['p_home']:.2f}) n={r['n']}" if r else 'not run yet')
    L.append(f'| {gid[8:]} | {a}-{h} | {sp} | {to} | ' + ' | '.join(cells) + ' |')
L.append('\n## V1 Complete score-quality check\n')
L.append('| Arm | Game | Seeds attempted | Completed | Passed score check |\n|---|---|---|---|---|')
for arm, label in V1C_ARMS.items():
    for r in models[label]:
        L.append(f"| {label} | {r['game'][8:]} | {r['seeds_attempted']} | {r['n']} | {r['score_check_passed']} |")
open(f'{OUT}/GRADES.md', 'w').write('\n'.join(L) + '\n')
print('\n'.join(L))
