"""Labeled blocker-rusher pairs: gap at snap, closest gap, and snap-to-threshold time at 1.0, 1.25 and 1.5 yd.

Input: pair gap series dumped by dump_pairs.py (scratch pickles, not kept). Labels are whole-play on both sides.
  python3 contact_threshold.py pairs-sim.pkl pairs-real.pkl
"""
import pickle, statistics as st, sys
from collections import Counter, defaultdict

groups = defaultdict(list)
for f in sys.argv[1:]:
    for s in pickle.load(open(f, 'rb')):
        groups[s.get('arm', 'real')].append(s)


def med(v):
    q = st.quantiles(v, n=4)
    return f'{st.median(v):.2f} ({q[0]:.2f}-{q[2]:.2f})'


print('| Group | Pairs | Gap at snap, yd | At snap: within 0.7 yd / exactly 1.00 yd | Closest gap, yd | Snap to 1.0 yd, s (never) | to 1.25 yd | to 1.5 yd |')
print('|---|---|---|---|---|---|---|---|')
for a, ss in groups.items():
    g0, lo, tie, mins, reach = [], 0, 0, [], {e: [] for e in (1.0, 1.25, 1.5)}
    never = Counter()
    for s in ss:
        for k in s['label']:
            if k not in s['pairs']:
                continue
            g = s['pairs'][k]
            g0.append(g[0]); mins.append(min(g)); lo += g[0] <= 0.7; tie += abs(g[0] - 1.0) < 1e-3
            for e in reach:
                i = next((i for i, x in enumerate(g) if x <= e + 1e-3), None)
                if i is None:
                    never[e] += 1
                else:
                    reach[e].append(s['t'][i])
    n = len(g0)
    cells = [f'{med(reach[e])} ({never[e] / n:.0%})' for e in reach]
    print(f'| {a} | {n} | {med(g0)} | {lo / n:.0%} / {tie / n:.0%} | {med(mins)} | ' + ' | '.join(cells) + ' |')
