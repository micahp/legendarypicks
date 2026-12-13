#!/usr/bin/env python3
"""Run N seeds for every pregame snapshot attempt that has no finished seed run yet. Driven by a timer.

For each automatic snapshot attempt under /root/runs/week-*/snapshots/automatic, the seed output goes to the matching
folder under /root/runs/week-*/seeds/. An attempt is done when its seed folder has summary.json. A seed folder with
partial output and no summary is reported and left alone: partial raw output is never deleted here.

  python3 scripts/nfl_sequence/run_pregame_seed_batches.py --db backend/data/picks.dev.db [--seeds 10]
"""
import argparse
import fcntl
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from run_snapshot_seeds import SNAPSHOT_NAME  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
RUNS = Path('/root/runs')
LOCK = '/run/legendarypicks-pregame-seeds.lock'
SEED_RUNNER = ROOT / 'scripts' / 'nfl_sequence' / 'run_snapshot_seeds.py'


def attempts(runs):
    """Snapshot attempt folders with at least one built game, oldest first."""
    found = []
    for attempt in sorted(runs.glob('week-*/snapshots/automatic/*/attempt-*')):
        if not attempt.is_dir() or not any(SNAPSHOT_NAME.match(p.name) for p in attempt.iterdir()):
            continue
        found.append(attempt)
    return found


def seed_folder(attempt):
    """week-14/snapshots/automatic/<group>/attempt-X -> week-14/seeds/<group>/attempt-X"""
    week = attempt.parents[3]
    return week / 'seeds' / attempt.parent.name / attempt.name


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--db', required=True, help='database opened read-only by the batch')
    ap.add_argument('--seeds', type=int, default=10)
    ap.add_argument('--runs', type=Path, default=RUNS, help='run root (default /root/runs)')
    a = ap.parse_args(argv)
    lock = open(LOCK if a.runs == RUNS else str(a.runs / '.pregame-seeds.lock'), 'w')
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        print('TICK busy: a previous seed run still holds the lock', flush=True)
        return 0
    ran, failed = 0, False
    for attempt in attempts(a.runs):
        out = seed_folder(attempt)
        if (out / 'summary.json').exists():
            continue
        if out.exists():
            print(f'PARTIAL_OUTPUT_NEEDS_REVIEW {out}', flush=True)
            continue
        print(f'SEEDS start {attempt} -> {out}', flush=True)
        code = subprocess.run([sys.executable, str(SEED_RUNNER), '--snapshots', str(attempt), '--db', a.db,
                               '--out', str(out), '--seeds', str(a.seeds)], cwd=ROOT).returncode
        # 0: every seed valid. 1: some games have blocked seeds by design; the summary still holds. Other: crash.
        print(f'SEEDS done {attempt} exit={code}', flush=True)
        failed |= code not in (0, 1)
        ran += 1
    print(f'TICK attempts_run={ran}', flush=True)
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
