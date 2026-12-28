#!/usr/bin/env python3
"""Run N seeds of the current engine for every pregame snapshot in a folder, one game at a time.

Each game is one simulate_pregame_batch run with --snapshot-file, so every game uses the same engine and code path.
Existing outputs are refused, never overwritten. summary.json records each game's requested and valid seeds.

  python3 scripts/nfl_sequence/run_snapshot_seeds.py --snapshots DIR --db picks.db --out DIR [--seeds 10]
"""
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BATCH = ROOT / 'scripts' / 'nfl_sequence' / 'simulate_pregame_batch.py'
SNAPSHOT_NAME = re.compile(r'^\d{4}_\d{2}_[A-Z0-9]+_[A-Z0-9]+\.json$')  # e.g. 2026_14_BUF_GB.json


def snapshot_files(folder):
    return sorted(p for p in Path(folder).iterdir() if SNAPSHOT_NAME.match(p.name))


def run_game(snapshot, db, seeds, out):
    """One game, N seeds. Returns the game's summary row."""
    log = out.with_suffix('.log')
    with log.open('x') as handle:
        code = subprocess.run([sys.executable, str(BATCH), '--snapshot-file', str(snapshot), '--db', db,
                               '--games', str(seeds), '--out', str(out)],
                              stdout=handle, stderr=subprocess.STDOUT).returncode
    row = {'game': snapshot.stem, 'snapshot': str(snapshot), 'out': str(out), 'log': str(log), 'exit_code': code,
           'requested': seeds, 'valid': None, 'error': None}
    if code or not out.exists():
        row['error'] = f'BATCH_FAILED: see {log}'
        return row
    summary = json.loads(out.read_text())['summary']
    row['requested'] = summary['requested_games']
    row['valid'] = summary['valid_full_games']
    row['status_counts'] = summary['status_counts']
    return row


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--snapshots', type=Path, required=True)
    ap.add_argument('--db', required=True, help='database opened read-only by the batch')
    ap.add_argument('--out', type=Path, required=True)
    ap.add_argument('--seeds', type=int, default=10)
    a = ap.parse_args(argv)
    files = snapshot_files(a.snapshots)
    if not files:
        raise SystemExit(f'NO_SNAPSHOTS: {a.snapshots}')
    a.out.mkdir(parents=True, exist_ok=True)
    summary_path = a.out / 'summary.json'
    if summary_path.exists():
        raise SystemExit(f'EXISTING_OUTPUT_REFUSED: {summary_path}')
    rows = []
    for snapshot in files:
        out = a.out / (snapshot.stem + '.json')
        if out.exists():
            raise SystemExit(f'EXISTING_OUTPUT_REFUSED: {out}')
        row = run_game(snapshot, a.db, a.seeds, out)
        rows.append(row)
        print(f"{row['game']} valid={row['valid']}/{row['requested']} exit={row['exit_code']} {row['error'] or ''}",
              flush=True)
    summary = {'seeds_per_game': a.seeds, 'games': len(rows),
               'games_with_all_seeds_valid': sum(1 for r in rows if r['valid'] == r['requested'] and not r['error']),
               'rows': rows}
    summary_path.write_text(json.dumps(summary, indent=1) + '\n')
    print(f"SUMMARY games={summary['games']} all_seeds_valid={summary['games_with_all_seeds_valid']}", flush=True)
    return 0 if summary['games_with_all_seeds_valid'] == summary['games'] else 1


if __name__ == '__main__':
    sys.exit(main())
