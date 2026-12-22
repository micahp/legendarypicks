"""Pass-protection measurements per player and per snap, from simulated or real tracking.

Both sources go through the same geometry at 10 Hz (simulated frames are 30 Hz and are
downsampled). Time 0 is the snap. The window ends at the throw, sack or scramble.

  python3 passpro_extract.py sim  <arm-run-folder> <out-dir> [arm ...]
  python3 passpro_extract.py real <bdb-code-data> <out-dir> [week ...]

Writes <out-dir>/<source>-players.csv and <out-dir>/<source>-snaps.csv.
"""
import csv, glob, gzip, json, math, os, sys
from collections import defaultdict

ENGAGE = 1.0       # yards between centers that counts as in contact, for labeled pairs only
                   # (real labeled pairs: median closest gap 0.72 yd, 85% reach 1.0 yd)
MECH_END = 3.0     # seconds: contact, block, push-back and penetration use snap to min(play end, 3.0)
RELEASE_GAP = 0.2  # seconds apart before an engagement counts as ended
PRESSURE = 2.0     # yards from the QB that counts as pressure
TIMES = (0.5, 1.0, 1.5, 2.0, 2.5)
OL_SLOTS = ('LT', 'LG', 'C', 'RG', 'RT')
NAN = float('nan')

PLAYER_COLS = ['source', 'arm', 'game', 'play', 'player', 'side', 'slot', 'gap0', 'first_contact_t', 'block_dur',
               'back_1.0', 'back_2.0', 'back_end', 'engaged_t', 'disengage_dt', 'shed_before_end', 'unblocked',
               'pressure_t'] + [f'pen_{t}' for t in TIMES] + [f'qbdist_{t}' for t in TIMES] + [
               'label_pressure_t', 'ev_first_engage', 'ev_shed_t', 'ev_block_dur', 'n_blocked', 'pair_gap0', 'unblocked_geom']
SNAP_COLS = ['source', 'arm', 'game', 'play', 'outcome', 'end_t', 'mech_end_t', 'n_block', 'n_rush', 'n_unblocked', 'pressure_t',
             'label_pressure_t', 'formation', 'down', 'togo']


def measure(snap):
    """snap: dict with t (list), pos {pid: [(x, y)]}, blockers, rushers, qb, los, dir, end."""
    t, pos, end = snap['t'], snap['pos'], snap['end']
    n_pass = sum(1 for x in t if x <= end + 1e-9)
    n = sum(1 for x in t if x <= min(snap['mend'], MECH_END) + 1e-9)
    depth = lambda x: snap['dir'] * (x - snap['los'])
    dist = lambda a, b, i: math.hypot(pos[a][i][0] - pos[b][i][0], pos[a][i][1] - pos[b][i][1])
    at = lambda s: next((i for i in range(n) if abs(t[i] - s) < 0.051), None)
    qb = snap['qb']
    rows, rush_pressure = [], []

    def spans(a, b):
        out, start, last = [], None, None
        for i in range(n):
            if dist(a, b, i) <= ENGAGE:
                if start is None:
                    start = i
                last = i
            elif start is not None and t[i] - t[last] > RELEASE_GAP:
                out.append((start, last)); start = None
        if start is not None:
            out.append((start, last))
        return out

    # Who blocked whom comes from whole-play labels on both sides: engine block_engage events (sim)
    # or BDB blockedPlayerNFLId (real, which has no times). Geometry only times those pairs.
    blocked = set(snap['label'])
    pair_gap0 = lambda pairs: min((dist(a, b, 0) for a, b in pairs), default=NAN)

    for b in snap['blockers']:
        mine = [r for r in snap['rushers'] if (b, r) in blocked]
        pair = [s for r in mine for s in spans(b, r)]
        first = min((t[s] for s, _ in pair), default=NAN)
        dur = max((t[e] - t[s] for s, e in pair), default=NAN)
        back = {}
        for s in (1.0, 2.0):
            i = at(s)
            back[s] = depth(pos[b][0][0]) - depth(pos[b][i][0]) if i is not None else NAN
        back_end = depth(pos[b][0][0]) - depth(pos[b][n - 1][0])
        gap0 = min(dist(b, r, 0) for r in snap['rushers'])
        rows.append({'player': b, 'side': 'block', 'gap0': gap0, 'first_contact_t': first, 'block_dur': dur,
                     'back_1.0': back[1.0], 'back_2.0': back[2.0], 'back_end': back_end,
                     'n_blocked': len(mine), 'pair_gap0': pair_gap0([(b, r) for r in mine])})

    for r in snap['rushers']:
        mine = [b for b in snap['blockers'] if (b, r) in blocked]
        engaged = [i for i in range(n) if any(dist(b, r, i) <= ENGAGE for b in mine)]
        near_pass = [i for i in range(min(n, n_pass)) if any(dist(b, r, i) <= ENGAGE for b in snap['blockers'])]
        press = next((t[i] for i in range(n_pass) if qb and dist(r, qb, i) <= PRESSURE), NAN)
        rush_pressure.append(press)
        row = {'player': r, 'side': 'rush', 'pressure_t': press}
        if engaged:
            row['engaged_t'] = t[engaged[0]]
            # The engagement ends at the first gap longer than RELEASE_GAP before the window ends.
            stop = None
            for a, b2 in zip(engaged, engaged[1:] + [None]):
                if b2 is None or t[b2] - t[a] > RELEASE_GAP:
                    stop = a; break
            ended = stop is not None and t[n - 1] - t[stop] > RELEASE_GAP
            row['disengage_dt'] = t[stop] - t[engaged[0]] if ended else NAN
            row['shed_before_end'] = int(ended)
        row['unblocked'] = 0 if mine else 1
        row['unblocked_geom'] = 0 if near_pass else 1   # the old rule: no blocker within ENGAGE before the throw
        row['pair_gap0'] = pair_gap0([(b, r) for b in mine])
        for s in TIMES:
            i = at(s)
            row[f'pen_{s}'] = -depth(pos[r][i][0]) if i is not None else NAN
            row[f'qbdist_{s}'] = dist(r, qb, i) if (i is not None and qb) else NAN
        rows.append(row)

    snap_row = {'end_t': t[n_pass - 1], 'mech_end_t': t[n - 1], 'n_block': len(snap['blockers']), 'n_rush': len(snap['rushers']),
                'n_unblocked': sum(r.get('unblocked', 0) for r in rows if r['side'] == 'rush'),
                'pressure_t': min((p for p in rush_pressure if p == p), default=NAN)}
    return rows, snap_row


def fmt(v):
    if isinstance(v, float):
        return '' if v != v else f'{v:.3f}'
    return v


class Writer:
    def __init__(self, out, source):
        os.makedirs(out, exist_ok=True)
        self.p = csv.DictWriter(open(f'{out}/{source}-players.csv', 'w', newline=''), PLAYER_COLS, extrasaction='ignore')
        self.s = csv.DictWriter(open(f'{out}/{source}-snaps.csv', 'w', newline=''), SNAP_COLS, extrasaction='ignore')
        self.p.writeheader(); self.s.writeheader(); self.n = 0

    def add(self, base, rows, snap_row, slots, extra_player=None, extra_snap=None):
        for r in rows:
            r.update(base); r['slot'] = slots.get(r['player'], '')
            r.update((extra_player or {}).get(r['player'], {}))
            self.p.writerow({k: fmt(v) for k, v in r.items()})
        snap_row.update(base); snap_row.update(extra_snap or {})
        self.s.writerow({k: fmt(v) for k, v in snap_row.items()}); self.n += 1


def run_sim(root, out, arms):
    w = Writer(out, 'sim')
    for arm in arms:
        for f in sorted(glob.glob(f'{root}/out/{arm}/*-300001.full.json.gz')):
            game = os.path.basename(f).split('-')[0]
            rec = json.load(gzip.open(f, 'rt'))['record']
            for d in rec['drives']:
                for x in d['plays']:
                    ae = x.get('autonomous_execution')
                    if not ae or x['event_type'] not in ('pass_complete', 'pass_incomplete', 'interception', 'sack'):
                        continue
                    er = ae['engine_result']; tr = er['trajectory']; ev = er['events']
                    roster = tr['roster']; ids = [p['id'] for p in roster]; slots = {p['id']: p['slot'] for p in roster}
                    task = {e['player_id']: e['task'].get('kind') for e in ev if e['type'] == 'assignment_executed'}
                    blockers = [p['id'] for p in roster if p['team'] == 'O' and (task.get(p['id']) in ('block', 'pull_block') or (p['id'] not in task and p['slot'] in OL_SLOTS))]
                    rushers = [p['id'] for p in roster if p['team'] == 'D' and task.get(p['id']) == 'rush']
                    qb = next((p['id'] for p in roster if p['slot'] == 'QB'), None)
                    fr = tr['frames'][::3]  # 30 Hz to 10 Hz
                    t = [i * 3 / tr['hz'] for i in range(len(fr))]
                    k = len(roster) * 6
                    pos = {pid: [(f[j * 6], f[j * 6 + 1]) for f in fr] for j, pid in enumerate(ids)}
                    los = fr[0][k]
                    qx = pos[qb][0][0] if qb else los
                    dirn = 1 if los > qx else -1
                    ends = [e['t'] for e in ev if e['type'] in ('throw', 'sack', 'tackle', 'whistle')]
                    end = min(ends) if ends else t[-1]
                    mends = [e['t'] for e in ev if e['type'] in ('sack', 'tackle', 'whistle')]
                    mend = min(mends) if mends else t[-1]
                    # Engine labels: first engage per pair, and the longest engage-to-release span per blocker
                    # over rushers, clipped to the same window as the geometric block length.
                    label, opened, held = {}, {}, defaultdict(float)
                    wend = min(mend, MECH_END)

                    def span(k2, t0, t1):
                        if t0 < wend and k2[1] in rushers:
                            held[k2[0]] = max(held[k2[0]], min(t1, wend) - t0)

                    for e in ev:
                        k2 = (e.get('blocker_id'), e.get('defender_id'))
                        if e['type'] == 'block_engage':
                            label.setdefault(k2, e['t']); opened[k2] = e['t']
                        elif e['type'] == 'block_release' and k2 in opened:
                            span(k2, opened.pop(k2), e['t'])
                    for k2, t0 in opened.items():
                        span(k2, t0, wend)
                    snap = {'t': t, 'pos': pos, 'blockers': blockers, 'rushers': rushers, 'qb': qb, 'los': los, 'dir': dirn, 'end': end, 'mend': mend,
                            'label': label}
                    rows, srow = measure(snap)
                    first_ev, shed_ev = {}, {}
                    for e in ev:
                        if e['type'] == 'block_engage':
                            first_ev.setdefault(e['blocker_id'], e['t'])
                        if e['type'] == 'shed':
                            shed_ev.setdefault(e['by'], e['t'])
                    extra = {pid: {'ev_first_engage': first_ev.get(pid, NAN), 'ev_shed_t': shed_ev.get(pid, NAN),
                                   'ev_block_dur': held[pid] if pid in held else NAN} for pid in ids}
                    snapinfo = next((e for e in ev if e['type'] == 'snap'), {})
                    sb = x.get('state_before') or {}
                    w.add({'source': 'sim', 'arm': arm, 'game': game, 'play': x.get('id')}, rows, srow, slots, extra,
                          {'outcome': x['event_type'], 'formation': snapinfo.get('snap_type', ''), 'down': sb.get('down'),
                           'togo': round(sb.get('yards_to_go') or 0, 1)})
    print('sim snaps', w.n)


def run_real(root, out, weeks):
    w = Writer(out, 'real')
    pos_of = {r['nflId']: r['position'] for r in csv.DictReader(open(f'{root}/players.csv'))}
    plays = {}
    for r in csv.DictReader(open(f'{root}/plays.csv')):
        if r['isDropback'] == 'TRUE':
            plays[(r['gameId'], r['playId'])] = r
    pp = defaultdict(dict)
    for r in csv.DictReader(open(f'{root}/player_play.csv')):
        key = (r['gameId'], r['playId'])
        if key in plays:
            pp[key][r['nflId']] = r
    END = {'pass_forward', 'qb_sack', 'qb_strip_sack', 'run', 'pass_shovel', 'fumble', 'qb_spike'}

    def flush(key, rows):
        if key not in plays or not rows:
            return
        info, roles = plays[key], pp[key]
        snap_f = next((int(r['frameId']) for r in rows if r['frameType'] == 'SNAP'), None)
        if snap_f is None:
            return
        left = rows[0]['playDirection'] == 'left'
        by = defaultdict(dict)
        end_f = mend_f = None
        for r in rows:
            f = int(r['frameId'])
            if f < snap_f:
                continue
            x, y = float(r['x']), float(r['y'])
            if left:
                x, y = 120 - x, 53.3 - y
            by[r['nflId']][f] = (x, y)
            if r['event'] in END and (end_f is None or f < end_f):
                end_f = f
            if r['event'] in ('qb_sack', 'qb_strip_sack', 'tackle', 'out_of_bounds', 'fumble') and (mend_f is None or f < mend_f):
                mend_f = f
        frames = sorted({f for d in by.values() for f in d})
        ball = by.get('NA')
        if not ball or snap_f not in ball:
            return
        rushers = [p for p, r in roles.items() if r.get('wasInitialPassRusher') == '1' and p in by]
        offense = info['possessionTeam']
        clubs = {r['nflId']: r['club'] for r in rows}
        blockers = [p for p, r in roles.items() if p in by and clubs.get(p) == offense and
                    (pos_of.get(p) in ('T', 'G', 'C') or r.get('blockedPlayerNFLId1') not in ('', 'NA', None))]
        qb = next((p for p in by if clubs.get(p) == offense and pos_of.get(p) == 'QB'), None)
        if not rushers or not blockers or not qb:
            return
        frames = [f for f in frames if all(f in by[p] for p in blockers + rushers + [qb])]
        if not frames or frames[0] != snap_f:
            return
        t = [(f - snap_f) / 10 for f in frames]
        pos = {p: [by[p][f] for f in frames] for p in blockers + rushers + [qb]}
        end = (end_f - snap_f) / 10 if end_f else min(t[-1], 4.0)
        mend = (mend_f - snap_f) / 10 if mend_f else t[-1]
        label = {(p, roles[p][k]): None for p in blockers for k in ('blockedPlayerNFLId1', 'blockedPlayerNFLId2', 'blockedPlayerNFLId3')
                 if roles[p].get(k) not in ('', 'NA', None)}
        snap = {'t': t, 'pos': pos, 'blockers': blockers, 'rushers': rushers, 'qb': qb, 'los': ball[snap_f][0], 'dir': 1, 'end': end, 'mend': mend,
                'label': label}
        prow, srow = measure(snap)
        lab = {p: {'label_pressure_t': float(r['timeToPressureAsPassRusher']) if r.get('timeToPressureAsPassRusher') not in ('', 'NA', None) else NAN}
               for p, r in roles.items()}
        labs = [v['label_pressure_t'] for p, v in lab.items() if p in rushers and v['label_pressure_t'] == v['label_pressure_t']]
        w.add({'source': 'real', 'arm': 'real', 'game': key[0], 'play': key[1]}, prow, srow, {p: pos_of.get(p, '') for p in pos}, lab,
              {'outcome': info['passResult'], 'formation': info['offenseFormation'], 'down': info['down'], 'togo': info['yardsToGo'],
               'label_pressure_t': min(labs) if labs else NAN})

    for wk in weeks:
        cur, buf = None, []
        with open(f'{root}/tracking_week_{wk}.csv', newline='') as fh:
            for r in csv.DictReader(fh):
                key = (r['gameId'], r['playId'])
                if key != cur:
                    flush(cur, buf); cur, buf = key, []
                if key in plays and r['frameType'] != 'BEFORE_SNAP':
                    buf.append(r)
            flush(cur, buf)
        print('real week', wk, 'snaps so far', w.n, flush=True)


if __name__ == '__main__':
    mode, root, out = sys.argv[1:4]
    if mode == 'sim':
        run_sim(root, out, sys.argv[4:] or ['old-main-split', 'current-main-split', 'current-main-unified-fixed',
                                            'current-main-unified-pass', 'current-main-unified-both', 'dev-unified'])
    else:
        run_real(root, out, [int(x) for x in sys.argv[4:]] or [1, 2, 3])
