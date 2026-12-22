"""Dump each blocker-rusher gap series plus labels (input for contact_threshold.py). Output is large; keep it out of the repo.

  python3 dump_pairs.py sim|real <root> <out-dir> [arm|week ...]
"""
import math, os, pickle, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import passpro_extract as pe

OUT = []
orig = pe.measure


def wrap(snap):
    t, pos, n = snap['t'], snap['pos'], sum(1 for x in snap['t'] if x <= min(snap['mend'], pe.MECH_END) + 1e-9)
    n_pass = sum(1 for x in t if x <= snap['end'] + 1e-9)
    pairs = {}
    for b in snap['blockers']:
        for r in snap['rushers']:
            pairs[(b, r)] = [math.hypot(pos[b][i][0] - pos[r][i][0], pos[b][i][1] - pos[r][i][1]) for i in range(n)]
    OUT.append({'t': t[:n], 'n_pass': n_pass, 'pairs': pairs, 'label': snap['label'],
                'blockers': snap['blockers'], 'rushers': snap['rushers']})
    return orig(snap)


pe.measure = wrap
orig_add = pe.Writer.add


def add(self, base, *a, **k):
    OUT[-1]['arm'] = base['arm']
    return orig_add(self, base, *a, **k)


pe.Writer.add = add
mode, root, out = sys.argv[1:4]
if mode == 'sim':
    pe.run_sim(root, out + '/tmp', sys.argv[4:] or ['old-main-split', 'current-main-split', 'current-main-unified-fixed',
                                                   'current-main-unified-pass', 'current-main-unified-both', 'dev-unified'])
else:
    pe.run_real(root, out + '/tmp', [int(x) for x in sys.argv[4:]] or [1, 2, 3])
pickle.dump(OUT, open(f'{out}/pairs-{mode}.pkl', 'wb'))
print('pairs dumped', len(OUT))
