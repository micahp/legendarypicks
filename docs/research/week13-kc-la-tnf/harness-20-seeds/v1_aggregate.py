"""Aggregate the V1 Complete 20-game batch from its per-game JSON files."""
import glob
import json
import statistics as st
import sys

rows = []
for path in sorted(glob.glob(sys.argv[1] + '/*.json')):
    d = json.load(open(path))
    s = d['summary']
    rows.append({'seed': d['seed'], 'accepted': d['accepted'], 'valid': s['valid_full_game'], 'status': s['status'],
                 'home': s['home_points'], 'away': s['away_points'], 'drives': s['drives'], 'plays': s['scrimmage_plays']})
mean = lambda xs: round(st.mean(xs), 2)
out = {'games': len(rows), 'accepted': sum(r['accepted'] for r in rows), 'valid_full_games': sum(r['valid'] for r in rows),
       'statuses': sorted(set(r['status'] for r in rows)), 'seed_range': [rows[0]['seed'], rows[-1]['seed']],
       'home_points_mean': mean([r['home'] for r in rows]), 'away_points_mean': mean([r['away'] for r in rows]),
       'total_points_mean': mean([r['home'] + r['away'] for r in rows]),
       'drives_mean': mean([r['drives'] for r in rows]), 'scrimmage_plays_mean': mean([r['plays'] for r in rows]),
       'rows': rows}
print(json.dumps(out, indent=1))
