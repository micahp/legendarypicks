#!/usr/bin/env python3
"""Build pregame snapshots for upcoming NFL games from data fetched now. One command; refuses rather than build stale.

Every run downloads the published nflverse depth chart and schedule, so it never reads an old local copy. Then, per game:
  - the schedule row comes from the fetched nfldata games.csv; the kickoff is checked against the NFL scoreboard
  - each team's depth chart is the newest capture at or before the cutoff (the build time); pregame_snapshot.build
    refuses one older than 24 hours (STALE_DEPTH_CHART)
  - injuries are the RotoWire news in --db, each with its publish time; a game status from a team's previous game is
    dropped (oracle.rotowire_injury_report)
  - membership defaults to the nflverse weekly roster; ESPN is an explicit comparison source only
  - roster_preflight resolves each team's playable roster (Out and inactive players excluded, the next eligible player
    promoted, reasons recorded) and writes it into the snapshot as roster_resolution, so every model reads one roster.
    Any preflight FAIL refuses the game: depth chart over 24 hours old, injury report without publish times, no
    eligible QB1, an unresolved required role, a player on both teams, or a resolved QB1 with no passing-yards prop in
    --props-db (joined on the GSIS id; a game with no QB prop yet cannot be checked and is refused)
Nothing is written unless every requested game passes. Each game is written in the pack runner's format
({pregame_snapshot, runtime_model_inputs} plus <game>.streak.json, win-loss streaks known at the cutoff).
Snapshot construction does not establish readiness for any selected engine.
The manifest records each source, its capture time and hash.

Usage:
  python3 scripts/nfl_sequence/build_current_snapshots.py --db picks.db --week 11 --out DIR [--games 2026_11_CIN_WAS ...]
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import resource
import time
import sys
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / 'backend'), str(ROOT / 'scripts' / 'nfl_sequence'), str(ROOT)]
import oracle  # noqa: E402
import pregame_snapshot  # noqa: E402
import roster_preflight  # noqa: E402
from prop_identity import resolve_market_qbs, priced_qbs as qb_sets  # noqa: E402
from cutoff_to_model_snapshot import write_runner_file, BUILD_RUNTIME_READINESS  # noqa: E402
from paced_http import Fetcher  # noqa: E402
import espn_roster  # noqa: E402
import roster_event_sources  # noqa: E402
from scripts import nfl_team_codes  # noqa: E402

DEPTH_URL = 'https://github.com/nflverse/nflverse-data/releases/download/depth_charts/depth_charts_{season}.parquet'
GAMES_URL = 'https://github.com/nflverse/nfldata/raw/master/data/games.csv'
WEEKLY_ROSTER_URL = 'https://github.com/nflverse/nflverse-data/releases/download/weekly_rosters/roster_weekly_{season}.parquet'
DEFAULT_MEMBERSHIP_SOURCE = 'nflverse'


CHUNK_BYTES = 1 << 20


def file_sha256(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as handle:
        for chunk in iter(lambda: handle.read(CHUNK_BYTES), b''):
            digest.update(chunk)
    return digest.hexdigest()


def download(url, path):
    digest = hashlib.sha256()
    with urllib.request.urlopen(url, timeout=120) as response, path.open('wb') as handle:
        for chunk in iter(lambda: response.read(CHUNK_BYTES), b''):
            digest.update(chunk)
            handle.write(chunk)
    return digest.hexdigest()


def current_depth_by_team(path, teams, cutoff, captured, *, batch_size=8192):
    """Read projected parquet batches, retaining only the latest eligible chart per requested team.

    Preserve the original chart selection boundary: choose the newest timestamp
    with non-null identity/rank before the downstream identity/rank checks.
    Historical replay continues to use oracle.archive_depth_by_team.
    """
    import pandas as pd
    import pyarrow.parquet as pq
    columns = ['team', 'dt', 'gsis_id', 'player_name', 'pos_abb', 'pos_rank']
    wanted = {nfl_team_codes.to_db(team) for team in teams}
    latest, selected = {}, {}
    if captured > cutoff:
        raise ValueError('DEPTH_CAPTURE_AFTER_CUTOFF')
    with pq.ParquetFile(path) as parquet:
        for batch in parquet.iter_batches(batch_size=batch_size, columns=columns):
            frame = batch.to_pandas()
            frame = frame[frame['gsis_id'].notna() & frame['pos_rank'].notna()]
            frame = frame.assign(_dt=pd.to_datetime(frame['dt'], utc=True))
            for (source_team, stamp), group in frame.groupby(['team', '_dt'], sort=False):
                team = nfl_team_codes.to_db(source_team)
                if team not in wanted or stamp > cutoff:
                    continue
                if team in latest and stamp < latest[team]:
                    continue
                if team not in latest or stamp > latest[team]:
                    latest[team] = stamp
                    selected[team] = []
                selected[team].extend(
                    {'gsis_id': str(row.gsis_id), 'player_name': str(row.player_name),
                     'pos_abb': str(row.pos_abb), 'pos_rank': int(float(row.pos_rank)),
                     'captured_utc': captured} for row in group.itertuples())
    out = {}
    for team, stamp in latest.items():
        for alias in {team, nfl_team_codes.to_nflverse(team)}:
            out[alias] = {stamp.to_pydatetime(): selected[team]}
    return out


def weekly_roster_rows(path, teams, week, *, batch_size=8192):
    """Project only the fields used by attach_membership and retain the requested week/teams."""
    import pyarrow as pa
    import pyarrow.parquet as pq
    import pyarrow.compute as pc
    columns = ['team', 'week', 'gsis_id', 'full_name', 'position', 'status', 'status_description_abbr']
    wanted = sorted({nfl_team_codes.to_nflverse(team) for team in teams})
    selected = []
    with pq.ParquetFile(path) as parquet:
        for batch in parquet.iter_batches(batch_size=batch_size, columns=columns):
            team_match = pc.is_in(batch.column('team'), value_set=pa.array(wanted, type=batch.column('team').type))
            week_match = pc.equal(batch.column('week'), int(week))
            selected.extend(batch.filter(pc.and_(team_match, week_match)).to_pylist())
    return selected


def load_roster_baseline(manifest_path, season, week, teams):
    """Reuse an immutable prior nflverse capture; never pretend a new download is historical."""
    manifest_path = Path(manifest_path)
    manifest = json.loads(manifest_path.read_text())
    meta = manifest['sources']['weekly_roster']
    if manifest.get('membership_source', 'nflverse') != 'nflverse':
        raise ValueError('ROSTER_BASELINE_NOT_NFLVERSE')
    ids = [item['game_id'].split('_') for item in manifest['games']]
    pairs = {(int(parts[0]), int(parts[1])) for parts in ids}
    if len(pairs) != 1:
        raise ValueError('ROSTER_BASELINE_WEEK_AMBIGUOUS')
    base_season, base_week = pairs.pop()
    if base_season != season or base_week not in (week, week - 1):
        raise ValueError('ROSTER_BASELINE_WEEK_UNSUPPORTED')
    path = Path(meta['path'])
    if not path.is_file():
        path = manifest_path.parent / 'sources' / path.name
    if file_sha256(path) != meta['sha256']:
        raise ValueError('ROSTER_BASELINE_HASH_MISMATCH')
    rows = weekly_roster_rows(path, teams, base_week)
    for row in rows:
        row['week'] = week
        # A game-specific inactive label does not survive into a new game.
        if base_week != week and row['status'] == 'INA':
            row['status'] = 'ACT'
            row['status_description_abbr'] = None
    return rows, {}, {'weekly_roster': {**meta, 'path': str(path), 'baseline_week': base_week,
                                         'baseline_manifest_sha256': file_sha256(manifest_path)}}


def attach_reconstructed_membership(snap, rows, meta, db, cutoff, audit_path):
    baseline_at = meta['fetched_utc']
    if pregame_snapshot.parse_as_of(baseline_at) > pregame_snapshot.parse_as_of(cutoff):
        raise ValueError('ROSTER_BASELINE_AFTER_CUTOFF')
    roster_preflight.attach_membership(snap, rows, f"{meta['url']} baseline {baseline_at}")
    audits = {}
    for side in ('away', 'home'):
        roster = snap['rosters'][side]
        team = nfl_team_codes.to_db(roster['team'])
        schedule = snap['schedule']
        previous = roster_event_sources.previous_game_day(db, team, schedule['gameday'])
        evidence = roster_event_sources.load_events(db, team, baseline_at, cutoff,
                                                   schedule['game_id'], schedule['gameday'], previous)
        roster['membership_replay'] = {**evidence, 'baseline_at': baseline_at,
                                       'baseline_sha256': meta['sha256']}
        audits[side] = roster['membership_replay']
    with audit_path.open('x') as handle:
        json.dump(audits, handle, indent=2, sort_keys=True)
    if any(audit['unresolved'] for audit in audits.values()):
        raise ValueError(f'ROSTER_REPLAY_UNRESOLVED {audit_path}')
    # Candidate evidence has not established complete transaction coverage.
    snap['evaluation']['verified'] = False
    snap['evaluation']['class'] = 'roster_reconstruction_research'
    snap['evaluation'].setdefault('unverified_inputs', []).append('transaction feed coverage not established')
    return snap


def capture_membership_inputs(source, args, teams, sources, stamp, fetch):
    """Only the explicitly selected source is acquired. No automatic ESPN fallback."""
    if source == 'reconstructed':
        return load_roster_baseline(args.roster_baseline_manifest, args.season, args.week, teams)
    if source == 'nflverse':
        url = WEEKLY_ROSTER_URL.format(season=args.season)
        path = sources / f'roster_weekly_{args.season}.{stamp:%Y%m%dT%H%M%SZ}.parquet'
        digest = download(url, path)
        acquired = datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z')
        rows = weekly_roster_rows(path, teams, args.week)
        return rows, {}, {'weekly_roster': {'url': url, 'fetched_utc': acquired,
                                             'path': str(path), 'sha256': digest}}
    if source != 'espn':
        raise ValueError(f'unknown membership source: {source}')
    gsis_for = espn_roster.gsis_by_espn_id(args.db)
    captures = {}
    for team in teams:
        url = espn_roster.roster_url(team)
        payload = fetch.json(url, ttl=0)
        acquired = datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z')
        path = sources / f'espn_roster_{team}.{stamp:%Y%m%dT%H%M%SZ}.json'
        with path.open('x') as handle:
            json.dump(payload, handle, sort_keys=True)
        rows, gaps = espn_roster.membership_rows(payload, gsis_for)
        captures[team] = {'url': url, 'fetched_utc': acquired, 'path': str(path),
                          'sha256': file_sha256(path), 'players': rows, 'unmatched': gaps}
    return [], captures, {'espn_rosters': {
        team: {k: capture[k] for k in ('url', 'fetched_utc', 'path', 'sha256')}
        for team, capture in captures.items()}}


def memory_marker(stage, started):
    print(f'SNAPSHOT_STAGE {stage} elapsed_s={time.monotonic()-started:.2f} '
          f'peak_rss_kib={resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}',
          file=sys.stderr, flush=True)


def schedule_rows(path, season, week, fetched_at):
    """{game_id: [(fetched_at, row)]} for the regular-season week, in the shape pregame_snapshot reads from archives."""
    out = {}
    with open(path, newline='') as handle:
        for row in csv.DictReader(handle):
            if row['season'] != str(season) or row['week'] != str(week) or row['game_type'] != 'REG':
                continue
            keep = {k: (row[k] or None) for k in row}
            keep['season'], keep['week'] = int(row['season']), int(row['week'])
            out[row['game_id']] = [(fetched_at, keep)]
    return out


def market_qbs(props_db, game_id, gameday, espn_event_id=None, *, as_of):
    return qb_sets(resolve_market_qbs(props_db, game_id, gameday, espn_event_id, as_of))


def attach_espn_roster_statuses(snapshot, db_path, cutoff):
    """Attach stable-GSIS ESPN reserve/suspension facts separately to each team's roster."""
    added = []
    for side in ('away', 'home'):
        roster = snapshot['rosters'][side]
        gsis_ids = {p.get('gsis_id') for p in roster.get('players', [])}
        gsis_ids.update(p.get('gsis_id') for p in (roster.get('membership') or {}).get('players', []))
        report = dict(roster.get('injury_report') or {})
        existing = {p.get('gsis_id') for p in report.get('players', [])}
        statuses = [row for row in oracle.espn_roster_unavailability(db_path, cutoff, gsis_ids - existing)
                    if row.get('team') and nfl_team_codes.to_db(row['team']) == nfl_team_codes.to_db(roster['team'])]
        if not statuses:
            continue
        # The base snapshot may share the league-wide injury report object between both teams.
        report = dict(roster.get('injury_report') or {})
        report['players'] = list(report.get('players', [])) + statuses
        roster['injury_report'] = report
        added.extend(dict(row, roster_team=roster['team']) for row in statuses)
    return added


def attach_espn_membership(snapshot, captures, cutoff):
    """Membership for each team from ESPN's current roster (canonical). Any unmatched player refuses the team."""
    snap = roster_preflight.unwrap(snapshot)
    week = int(snap['schedule']['week'])
    for side in ('away', 'home'):
        team = nfl_team_codes.to_nflverse(snap['rosters'][side]['team'])
        if team not in espn_roster.ESPN_TEAM_IDS:
            raise ValueError(f'ESPN_TEAM_UNKNOWN {team}')
        capture = captures[team]
        if pregame_snapshot.parse_as_of(capture['fetched_utc']) > pregame_snapshot.parse_as_of(cutoff):
            raise ValueError(f'ESPN_ROSTER_AFTER_CUTOFF {team}')
        rows, unmatched = capture['players'], capture['unmatched']
        playing_gaps = [u for u in unmatched if u['status'] in ('ACT', 'RES')]
        if playing_gaps:
            raise ValueError(f"ESPN_UNMATCHED_ACTIVE_OR_RESERVE {team}: " + '; '.join(f"{u['espn_id']} {u['name']}" for u in playing_gaps[:5]))
        if not rows:
            raise ValueError(f'ESPN_EMPTY {team}')
        snap['rosters'][side]['membership'] = {'source': capture['url'], 'fetched_utc': capture['fetched_utc'], 'sha256': capture['sha256'], 'week': week, 'players': rows,
                                               'not_in_players_table': unmatched}
    return snapshot


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--db', required=True, help='database with players and RotoWire news (nfl_player_news_updates)')
    ap.add_argument('--props-db', help='database with props and prop_games; default --db')
    ap.add_argument('--season', type=int, default=2026)
    ap.add_argument('--week', type=int, required=True)
    ap.add_argument('--games', nargs='*', help='game ids; default every game in the week that has not started')
    ap.add_argument('--out', type=Path, required=True)
    ap.add_argument('--membership-source', choices=('nflverse', 'espn', 'reconstructed'), default=DEFAULT_MEMBERSHIP_SOURCE,
                    help='nflverse default; espn reference; reconstructed offline candidate')
    ap.add_argument('--roster-baseline-manifest', type=Path, help='prior nflverse build manifest for reconstructed membership')
    args = ap.parse_args(argv)
    args.props_db = args.props_db or args.db
    if (args.membership_source == 'reconstructed') != bool(args.roster_baseline_manifest):
        ap.error('reconstructed membership requires --roster-baseline-manifest; other modes do not accept it')

    started = time.monotonic()
    now = datetime.now(timezone.utc).replace(microsecond=0)
    sources = args.out / 'sources'
    sources.mkdir(parents=True, exist_ok=True)
    depth_path = sources / f'depth_charts_{args.season}.{now:%Y%m%dT%H%M%SZ}.parquet'
    games_path = sources / f'games.{now:%Y%m%dT%H%M%SZ}.csv'
    depth_sha = download(DEPTH_URL.format(season=args.season), depth_path)
    depth_at = datetime.now(timezone.utc)
    games_sha = download(GAMES_URL, games_path)
    games_at = datetime.now(timezone.utc)
    memory_marker('downloads', started)
    schedule = schedule_rows(games_path, args.season, args.week, games_at)
    wanted = args.games or sorted(schedule)
    missing = [g for g in wanted if g not in schedule]
    if missing:
        raise SystemExit(f'NOT_IN_SCHEDULE: {missing}')

    teams = sorted({nfl_team_codes.to_nflverse(schedule[game][0][1][side + '_team'])
                    for game in wanted for side in ('away', 'home')})
    fetch = Fetcher(min_interval=3.0,
                    host_budget=len(wanted) + 5 + (len(teams) if args.membership_source == 'espn' else 0),
                    on_exhausted='refuse')
    weekly_roster, captures, membership_sources = capture_membership_inputs(
        args.membership_source, args, teams, sources, now, fetch)
    now = datetime.now(timezone.utc)
    cutoff = now.isoformat().replace('+00:00', 'Z')
    memory_marker('roster_captures', started)
    depth = current_depth_by_team(depth_path, teams, now, depth_at)
    memory_marker('current_depth', started)
    injury, unmatched = oracle.rotowire_injury_report(args.db, now)
    newest_news = max(p['published_utc'] for p in injury['players'])
    memory_marker('injury_report', started)
    built, refused, espn_statuses_by_game = [], [], {}
    for game_id in wanted:
        row = schedule[game_id][0][1]
        db_row = dict(row, home_team=nfl_team_codes.to_db(row['home_team']), away_team=nfl_team_codes.to_db(row['away_team']))
        try:
            kickoff, url = oracle.scoreboard_kickoff(fetch, db_row)
            if kickoff.replace(tzinfo=timezone.utc) <= now:
                raise ValueError(f'GAME_ALREADY_STARTED {game_id}')
            snap = pregame_snapshot.build(args.db, game_id, cutoff, kickoff_utc=f'{kickoff:%Y-%m-%dT%H:%M:%SZ}',
                                          kickoff_source_url=url, archive_schedule=schedule, archive_depth=depth,
                                          injury_report=injury)
        except ValueError as exc:
            refused.append(str(exc))
            continue
        try:
            if args.membership_source == 'nflverse':
                meta = membership_sources['weekly_roster']
                roster_preflight.attach_membership(
                    snap, weekly_roster, f"{meta['url']} fetched {meta['fetched_utc']}")
            elif args.membership_source == 'reconstructed':
                attach_reconstructed_membership(snap, weekly_roster, membership_sources['weekly_roster'],
                                                args.db, cutoff, sources / f'{game_id}.roster-replay.json')
            else:
                attach_espn_membership(snap, captures, cutoff)
        except ValueError as exc:
            refused.append(str(exc))
            continue
        espn_statuses_by_game[game_id] = attach_espn_roster_statuses(snap, args.db, now)
        evidence = resolve_market_qbs(args.props_db, game_id, row['gameday'], row.get('espn'), cutoff)
        snap['market_qb_evidence'] = evidence
        priced_qbs = qb_sets(evidence)
        try:
            rows, resolved = roster_preflight.check(snap, priced_qbs)
        except ValueError as exc:
            refused.append(f'{game_id}: {exc}')
            continue
        print(roster_preflight.render(f'PREFLIGHT {game_id}', rows))
        bad = roster_preflight.failed(rows)
        if bad:
            refused.extend(f'{game_id}: {name}: {detail}' for name, _, detail in bad)
            continue
        built.append((game_id, oracle.finalize_model_snapshot(snap, priced_qbs)))
    if refused:
        print('\n'.join(f'REFUSED {line}' for line in refused))
        raise SystemExit(f'{len(refused)} refusals, {len(built)} of {len(wanted)} games passed; nothing written')

    memory_marker('snapshots_validated', started)
    db_hash = file_sha256(args.db)
    memory_marker('database_hash', started)
    manifest = {'schema': 'lp-nfl-current-snapshot-build-1', 'cutoff_utc': cutoff, 'db': args.db,
                'db_sha256': db_hash, 'props_db': args.props_db, 'membership_source': args.membership_source,
                'sources': {'depth_chart': {'url': DEPTH_URL.format(season=args.season), 'fetched_utc': depth_at.isoformat(),
                                            'path': str(depth_path), 'sha256': depth_sha},
                            'schedule': {'url': GAMES_URL, 'fetched_utc': games_at.isoformat(), 'path': str(games_path), 'sha256': games_sha},
                            **membership_sources,
                            'injury_news': {'table': 'nfl_player_news_updates', 'newest_published_utc': newest_news,
                                            'players_listed': injury['listed'], 'obsolete_dropped': len(injury['obsolete']),
                                            'unmatched': len(unmatched)}},
                'max_depth_chart_age_hours': pregame_snapshot.MAX_DEPTH_CHART_AGE.total_seconds() / 3600,
                'runtime_readiness': BUILD_RUNTIME_READINESS, 'games': []}
    for game_id, snap in built:
        path = args.out / f'{game_id}.json'
        streaks, _used = oracle.build_streaks(args.db, now, game_id)
        loaded = write_runner_file(snap, streaks, path)
        manifest['games'].append({'game_id': game_id, 'path': str(path), 'snapshot_sha256': loaded['snapshot_sha256'],
                                  'kickoff_utc': loaded['schedule']['scheduled_kickoff_utc'],
                                  'depth_chart_at': {s: loaded['rosters'][s]['snapshot_at'] for s in ('away', 'home')},
                                  'roster_resolution_hash': loaded['roster_resolution']['content_hash'],
                                  'espn_player_statuses_added': espn_statuses_by_game.get(game_id, [])})
    (args.out / 'manifest.json').write_text(json.dumps(manifest, indent=2, sort_keys=True) + '\n')
    memory_marker('outputs_written', started)
    print(f'BUILT {len(built)} snapshots in {args.out}; model readiness NOT_EVALUATED')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
