#!/usr/bin/env python3
"""Build Oracle snapshots for a scheduled game window or an upcoming slate."""
import argparse
import json
import os
import sqlite3
import subprocess
import sys
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DB = Path('/root/legendarypicks/backend/data/picks.dev.db')
OUTPUT = Path('/root/runs')
API = 'http://127.0.0.1:8096/api/nfl/games?date='
PLAYER_REGISTER_URL = 'https://github.com/nflverse/nflverse-data/releases/download/players/players.parquet'


def fetch_player_register(attempt, now):
    """Current nflverse player register, saved with the attempt. Club-page players match to GSIS ids through it; without
    it the builder matches by name and stored position only, and refuses players whose stored position differs."""
    path = attempt / 'sources' / f"players.{now.strftime('%Y%m%dT%H%M%SZ')}.parquet"
    path.parent.mkdir(exist_ok=True)
    with urllib.request.urlopen(PLAYER_REGISTER_URL, timeout=180) as response:
        path.write_bytes(response.read())
    return path


def utc(value):
    result = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if result.tzinfo is None:
        raise ValueError('SCOREBOARD_TIMEZONE_MISSING')
    return result.astimezone(timezone.utc)


def marker_for(game_id, path, snapshot, target_cutoff):
    """(kind, record). READY only when the snapshot existed by the T-90 cutoff. A later capture is kept as LATE, so it
    never reads as a valid pregame snapshot and never stops a later valid capture from being built."""
    as_of = utc(snapshot['as_of'])
    verified = (snapshot.get('evaluation') or {}).get('verified') is True
    timing = 'early' if as_of < target_cutoff else 'exact' if as_of == target_cutoff else 'late'
    kind = 'LATE' if timing == 'late' else 'READY' if verified else 'UNVERIFIED'
    return kind, {'game_id': game_id, 'snapshot': str(path), 'as_of': snapshot['as_of'],
                  'target_cutoff_utc': target_cutoff.isoformat(), 'available_by_target_cutoff': as_of <= target_cutoff,
                  'capture_timing': timing, 'snapshot_verified': verified,
                  'exact_cutoff_verified': verified and timing == 'exact',
                  'runtime_readiness': 'not_evaluated'}


def has_ready(folder, game_id):
    for path in folder.glob(f'*/READY-{game_id}.json'):
        record = json.loads(path.read_text())
        if record.get('snapshot_verified') is True and record.get('membership_source') == 'official-current':
            return True
    return False


def enforce_runtime():
    """Refuse to capture under any interpreter or package set other than the locked canonical runtime."""
    sys.path.insert(0, str(ROOT / 'scripts' / 'nfl_sequence'))
    import runtime_provenance
    runtime_provenance.enforce()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--slate', action='store_true', help='capture upcoming games for the next seven days')
    args = parser.parse_args()
    enforce_runtime()
    now = datetime.now(timezone.utc)
    games = {}
    days = range(8) if args.slate else range(2)
    for day in {now.date() + timedelta(days=n) for n in days}:
        url = API + day.isoformat()
        with urllib.request.urlopen(url, timeout=15) as response:
            body = response.read()
            age = response.headers.get('X-LP-Data-Age')
            source = response.headers.get('X-LP-Data-Source')
            if age is None and source == 'espn':
                # The API asked ESPN during this request, so the games are current as of now.
                age = '0'
        observed = datetime.now(timezone.utc)
        rows = json.loads(body)
        if not isinstance(rows, list) or not source or source == 'unavailable':
            raise ValueError('SCOREBOARD_UNAVAILABLE')
        for game in rows:
            if game.get('state') != 'pre' or game.get('completed') or game.get('date_precision') == 'day':
                continue
            status = str(game.get('status') or '').lower()
            if not status or any(word in status for word in ('delay', 'postpon', 'cancel', 'suspend', 'tbd')):
                continue
            kickoff = utc(game['date'])
            minutes = (kickoff - now).total_seconds() / 60
            # Capture before the T-90 cutoff. The pregame window is 15 minutes wide, so a run every 15 minutes always lands in it.
            low, high = (90, 7 * 24 * 60) if args.slate else (90, 105)
            if not low <= minutes <= high:
                continue
            if age is None or not 0 <= float(age) <= 900:
                raise ValueError('SCOREBOARD_STALE:' + str(age))
            games[str(game['game_id'])] = (game, kickoff, url, source, age, observed)
    if not games:
        print('NO_SNAPSHOT_CUTOFF_DUE', flush=True)
        return 0
    sys.path.insert(0, str(ROOT / 'scripts'))
    import nfl_team_codes
    groups = {}
    with sqlite3.connect(DB.resolve().as_uri() + '?mode=ro', uri=True) as conn:
        for event_id, (event, kickoff, url, source, age, observed) in games.items():
            rows = conn.execute('SELECT game_id, season, week, away_team, home_team FROM nfl_schedule '
                                'WHERE CAST(espn AS TEXT)=? OR game_id=?', (event_id, event_id)).fetchall()
            if len(rows) != 1:
                raise ValueError('SCHEDULE_MAPPING_NOT_UNIQUE:' + event_id)
            game_id, season, week, away, home = rows[0]
            if (nfl_team_codes.to_db(event['away']['abbrev']) != nfl_team_codes.to_db(away) or
                    nfl_team_codes.to_db(event['home']['abbrev']) != nfl_team_codes.to_db(home)):
                raise ValueError('SCOREBOARD_TEAM_MISMATCH:' + game_id)
            group = 'slate-' + now.strftime('%Y%m%d') if args.slate else kickoff.strftime('%Y%m%dT%H%M%SZ')
            folder = OUTPUT / f'week-{week:02d}' / 'snapshots' / 'automatic' / group
            if has_ready(folder, game_id):
                continue
            groups.setdefault((season, week, folder), []).append((game_id, kickoff, url, source, age, event, observed))
    incomplete = False
    for (season, week, folder), entries in groups.items():
        folder.mkdir(parents=True, exist_ok=True)
        if len(list(folder.glob('attempt-*'))) >= 3:
            raise ValueError('SNAPSHOT_RETRY_LIMIT:' + str(folder))
        attempt = folder / now.strftime('attempt-%Y%m%dT%H%M%S%fZ')
        attempt.mkdir()
        register = fetch_player_register(attempt, now)
        evidence = [{'game_id': game_id, 'url': url, 'source': source, 'age_seconds': age,
                     'observed_utc': observed.isoformat(), 'event': event}
                    for game_id, _, url, source, age, event, observed in entries]
        (attempt / 'scoreboard-evidence.json').write_text(json.dumps(evidence, indent=2) + '\n')
        cmd = [sys.executable, str(ROOT / 'scripts/nfl_sequence/build_current_snapshots.py'), '--db', str(DB),
               '--season', str(season), '--week', str(week), '--out', str(attempt), '--membership-source', 'official-current',
               '--player-register', str(register), '--games']
        cmd.extend(row[0] for row in entries)
        env = dict(os.environ, OMP_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1', MKL_NUM_THREADS='1')
        result = subprocess.run(cmd, check=False, cwd=ROOT, env=env, timeout=600)
        manifest_path = attempt / 'manifest.json'
        slate_path = attempt / 'slate_manifest.json'
        if not manifest_path.is_file() or not slate_path.is_file():
            raise RuntimeError(f'SNAPSHOT_BUILD_NO_MANIFEST: exit={result.returncode}')
        manifest = json.loads(manifest_path.read_text())
        slate = json.loads(slate_path.read_text())
        if manifest.get('membership_source') != 'official-current':
            raise ValueError('SNAPSHOT_MEMBERSHIP_SOURCE_MISMATCH')
        completed = {g['game_id'] for g in manifest['games']}
        accepted = {g['game_id'] for g in slate['games'] if g['status'] == 'BUILT'}
        if completed != accepted:
            raise ValueError('SNAPSHOT_MANIFEST_MISMATCH')
        incomplete |= result.returncode != 0 or not slate['complete']
        for game_id, kickoff, *_ in entries:
            if game_id not in completed:
                continue
            path = attempt / (game_id + '.json')
            wrapper = json.loads(path.read_text())
            snap = wrapper.get('pregame_snapshot', wrapper)
            kind, record = marker_for(game_id, path, snap, kickoff - timedelta(minutes=90))
            record['membership_source'] = 'official-current'
            incomplete |= kind != 'READY'
            (attempt / (kind + '-' + game_id + '.json')).write_text(json.dumps(record, indent=2) + '\n')
            print('SNAPSHOT_' + kind, game_id, path, flush=True)
    return 1 if incomplete else 0


if __name__ == '__main__':
    raise SystemExit(main())
