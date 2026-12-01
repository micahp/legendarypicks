#!/usr/bin/env python3
"""Build pregame snapshots for upcoming NFL games from data fetched now. One command; refuses rather than build stale.

Every run downloads the published nflverse depth chart and schedule, so it never reads an old local copy. Then, per game:
  - the schedule row comes from the fetched nfldata games.csv; the kickoff is checked against the NFL scoreboard
  - each team's depth chart is the newest capture at or before the cutoff (the build time); pregame_snapshot.build
    refuses one older than 24 hours (STALE_DEPTH_CHART)
  - injuries are the RotoWire news in --db, each with its publish time; a game status from a team's previous game is
    dropped (oracle.rotowire_injury_report)
  - each team's membership is the nflverse weekly roster for the game's week, fetched now (attach_membership)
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
import io
import json
import sqlite3
import subprocess
import sys
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / 'backend'), str(ROOT / 'scripts' / 'nfl_sequence'), str(ROOT)]
import oracle  # noqa: E402
import pregame_snapshot  # noqa: E402
import roster_preflight  # noqa: E402
from roster_event_sources import attach_observed_elevations, attach_roster_evidence  # noqa: E402
from prop_identity import resolve_market_qbs, priced_qbs as qb_sets  # noqa: E402
from cutoff_to_model_snapshot import write_runner_file, BUILD_RUNTIME_READINESS  # noqa: E402
from paced_http import Fetcher  # noqa: E402
from scripts import nfl_team_codes  # noqa: E402

DEPTH_URL = 'https://github.com/nflverse/nflverse-data/releases/download/depth_charts/depth_charts_{season}.parquet'
GAMES_URL = 'https://github.com/nflverse/nfldata/raw/master/data/games.csv'
WEEKLY_ROSTER_URL = 'https://github.com/nflverse/nflverse-data/releases/download/weekly_rosters/roster_weekly_{season}.parquet'


def download(url, path):
    with urllib.request.urlopen(url, timeout=120) as response:
        data = response.read()
    path.write_bytes(data)
    return hashlib.sha256(data).hexdigest()


def file_sha256(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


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


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--db', required=True, help='database with players and RotoWire news (nfl_player_news_updates)')
    ap.add_argument('--props-db', help='database with props and prop_games; default --db')
    ap.add_argument('--season', type=int, default=2026)
    ap.add_argument('--week', type=int, required=True)
    ap.add_argument('--games', nargs='*', help='game ids; default every game in the week that has not started')
    ap.add_argument('--out', type=Path, required=True)
    ap.add_argument('--v1-complete-ratings-tool', type=Path,
                    help='Gridiron frozen-roster ratings builder')
    ap.add_argument('--v1-complete-raw', type=Path,
                    help='cutoff-safe ratings source files')
    ap.add_argument('--v1-complete-source-manifest', type=Path,
                    help='JSON with captured_at_utc and sha256 for each ratings source')
    ap.add_argument('--v1-complete-participation', type=Path)
    ap.add_argument('--v1-complete-snap-counts', type=Path)
    args = ap.parse_args(argv)
    import runtime_provenance
    runtime_provenance.enforce()
    args.props_db = args.props_db or args.db

    v1_options = (args.v1_complete_ratings_tool, args.v1_complete_raw,
                  args.v1_complete_source_manifest, args.v1_complete_participation,
                  args.v1_complete_snap_counts)
    if any(v1_options) and not all(v1_options):
        ap.error('V1 Complete requires the ratings tool, raw directory, source manifest, participation and snap counts')
    if all(v1_options) and not args.v1_complete_ratings_tool.with_name('ratings.py').is_file():
        ap.error('V1 Complete ratings tool requires its ratings.py dependency')

    now = datetime.now(timezone.utc).replace(microsecond=0)
    sources = args.out / 'sources'
    sources.mkdir(parents=True, exist_ok=True)
    depth_path = sources / f'depth_charts_{args.season}.{now:%Y%m%dT%H%M%SZ}.parquet'
    games_path = sources / f'games.{now:%Y%m%dT%H%M%SZ}.csv'
    depth_sha = download(DEPTH_URL.format(season=args.season), depth_path)
    depth_at = datetime.now(timezone.utc)
    games_sha = download(GAMES_URL, games_path)
    games_at = datetime.now(timezone.utc)
    roster_path = sources / f'roster_weekly_{args.season}.{now:%Y%m%dT%H%M%SZ}.parquet'
    roster_sha = download(WEEKLY_ROSTER_URL.format(season=args.season), roster_path)
    roster_at = datetime.now(timezone.utc)
    schedule = schedule_rows(games_path, args.season, args.week, games_at)
    wanted = args.games or sorted(schedule)
    missing = [g for g in wanted if g not in schedule]
    if missing:
        raise SystemExit(f'NOT_IN_SCHEDULE: {missing}')
    fetch = Fetcher(min_interval=3.0, host_budget=len(wanted) + 5, on_exhausted='refuse')
    kickoff_facts = {}
    for game_id in wanted:
        row = schedule[game_id][0][1]
        db_row = dict(row, home_team=nfl_team_codes.to_db(row['home_team']), away_team=nfl_team_codes.to_db(row['away_team']))
        kickoff, url = oracle.scoreboard_kickoff(fetch, db_row)
        kickoff_facts[game_id] = (kickoff, url, datetime.now(timezone.utc))
    # The cutoff follows all acquisitions, including kickoff verification.
    # Round up, not down, for the whole-second roster resolver.
    now = datetime.now(timezone.utc).replace(microsecond=0) + timedelta(seconds=1)
    time.sleep(max(0.0, (now - datetime.now(timezone.utc)).total_seconds()))
    cutoff = now.isoformat().replace('+00:00', 'Z')
    if all(v1_options):
        source_manifest = json.loads(args.v1_complete_source_manifest.read_text())
        for name in ('players.csv', 'combine.csv', f'stats_player_reg_{args.season - 1}.csv',
                     f'stats_player_week_{args.season}.csv'):
            source = source_manifest.get(name, {})
            captured = pregame_snapshot.parse_as_of(source.get('captured_at_utc'))
            if captured > now or file_sha256(args.v1_complete_raw / name) != source.get('sha256'):
                raise ValueError('V1_COMPLETE_RATINGS_SOURCE_INVALID: ' + name)
        for name, artifact in (('participation', args.v1_complete_participation),
                               ('snap_counts', args.v1_complete_snap_counts)):
            source = source_manifest.get(name, {})
            captured = pregame_snapshot.parse_as_of(source.get('captured_at_utc'))
            if captured > now or file_sha256(artifact) != source.get('sha256'):
                raise ValueError('V1_COMPLETE_SOURCE_INVALID: ' + name)
    import pandas as pd
    weekly_frame = pd.read_parquet(roster_path)
    weekly_roster = weekly_frame.to_dict('records')
    v1_weekly_path = None
    if all(v1_options):
        v1_weekly_path = sources / f'roster_weekly_{args.season}_week_{args.week}.csv'
        weekly_frame[(weekly_frame['season'] == args.season) &
                     (weekly_frame['week'] == args.week)].to_csv(v1_weekly_path, index=False)
    depth = oracle.archive_depth_by_team(sources / 'no-archives', since=f'{args.season}-08-01T00:00:00Z',
                                         extra_parquet=[(depth_path, depth_at)])
    injury, unmatched = oracle.rotowire_injury_report(args.db, now)
    newest_news = max(p['published_utc'] for p in injury['players'])

    built, refused, espn_statuses_by_game = [], [], {}
    for game_id in wanted:
        row = schedule[game_id][0][1]
        try:
            kickoff, url, kickoff_observed = kickoff_facts[game_id]
            if kickoff.replace(tzinfo=timezone.utc) <= now:
                raise ValueError(f'GAME_ALREADY_STARTED {game_id}')
            snap = pregame_snapshot.build(args.db, game_id, cutoff, kickoff_utc=f'{kickoff:%Y-%m-%dT%H:%M:%SZ}',
                                          kickoff_source_url=url, archive_schedule=schedule, archive_depth=depth,
                                          injury_report=injury, evaluation='prospective_forecast')
            frozen_schedule = snap['schedule']
            oracle.check_captured_schedule(frozen_schedule, row)
            frozen_schedule['kickoff_observed_utc'] = kickoff_observed.isoformat()
            frozen_schedule['availability_classification'] = pregame_snapshot.CAPTURED_SCHEDULE
            frozen_schedule['capture_provenance'] = {
                'source': GAMES_URL, 'captured_at_utc': games_at.isoformat(), 'sha256': games_sha}
            for roster in snap['rosters'].values():
                roster['source'] = 'nflverse_depth_charts_capture'
                roster['depth_chart_capture'] = {
                    'source': DEPTH_URL.format(season=args.season),
                    'source_available_utc': depth_at.isoformat(), 'sha256': depth_sha}
            provenance = pregame_snapshot.input_provenance(frozen_schedule, snap['rosters'],
                                                           pregame_snapshot.parse_as_of(cutoff))
            snap['evaluation'] = {'class': 'prospective_forecast', 'verified': not provenance['unverified'],
                                  'unverified_inputs': provenance['unverified']}
            if provenance['unverified']:
                raise ValueError('SNAPSHOT_INPUT_PROVENANCE_UNVERIFIED: ' + '; '.join(provenance['unverified']))
        except ValueError as exc:
            refused.append(str(exc))
            continue
        try:
            attach_roster_evidence(snap, args.db, now, weekly_roster,
                                   f'{WEEKLY_ROSTER_URL.format(season=args.season)} sha256 {roster_sha} fetched {roster_at.isoformat()}')
        except ValueError as exc:
            refused.append(str(exc))
            continue
        espn_statuses_by_game[game_id] = attach_espn_roster_statuses(snap, args.db, now)
        evidence = resolve_market_qbs(args.props_db, game_id, row['gameday'], row.get('espn'), cutoff)
        snap['market_qb_evidence'] = evidence
        priced_qbs = qb_sets(evidence)
        rows, resolved = roster_preflight.check(snap, priced_qbs)
        print(roster_preflight.render(f'PREFLIGHT {game_id}', rows))
        bad = roster_preflight.failed(rows)
        if bad:
            refused.extend(f'{game_id}: {name}: {detail}' for name, _, detail in bad)
            continue
        built.append((game_id, oracle.finalize_model_snapshot(snap, priced_qbs)))
    if refused:
        print('\n'.join(f'REFUSED {line}' for line in refused))
        raise SystemExit(f'{len(refused)} refusals, {len(built)} of {len(wanted)} games passed; nothing written')

    manifest = {'schema': 'lp-nfl-current-snapshot-build-1', 'cutoff_utc': cutoff, 'db': args.db,
                'db_sha256': file_sha256(args.db), 'props_db': args.props_db,
                'sources': {'depth_chart': {'url': DEPTH_URL.format(season=args.season), 'fetched_utc': depth_at.isoformat(),
                                            'path': str(depth_path), 'sha256': depth_sha},
                            'schedule': {'url': GAMES_URL, 'fetched_utc': games_at.isoformat(), 'path': str(games_path), 'sha256': games_sha},
                            'weekly_roster': {'url': WEEKLY_ROSTER_URL.format(season=args.season), 'fetched_utc': roster_at.isoformat(),
                                              'path': str(roster_path), 'sha256': roster_sha},
                            'injury_news': {'table': 'nfl_player_news_updates', 'newest_published_utc': newest_news,
                                            'players_listed': injury['listed'], 'obsolete_dropped': len(injury['obsolete']),
                                            'unmatched': len(unmatched)}},
                'max_depth_chart_age_hours': pregame_snapshot.MAX_DEPTH_CHART_AGE.total_seconds() / 3600,
                'runtime_readiness': BUILD_RUNTIME_READINESS, 'games': []}
    for game_id, snap in built:
        path = args.out / f'{game_id}.json'
        streaks, _used = oracle.build_streaks(args.db, now, game_id)
        loaded = write_runner_file(snap, streaks, path)
        v1_inputs = None
        if all(v1_options):
            ratings_path = args.out / f'{game_id}.v1-complete-ratings.json'
            subprocess.run([sys.executable, str(args.v1_complete_ratings_tool), '--snapshot', str(path),
                            '--raw-dir', str(args.v1_complete_raw), '--weekly-roster', str(v1_weekly_path),
                            '--output', str(ratings_path)], check=True)
            ratings = json.loads(ratings_path.read_text())
            if (ratings.get('meta') or {}).get('roster_snapshot_sha256') != file_sha256(path):
                raise ValueError('V1_COMPLETE_RATINGS_SNAPSHOT_MISMATCH: ' + game_id)
            eligible = {p['gsis_id'] for side in ('home', 'away')
                        for p in loaded['roster_resolution'][side]['players']
                        if p.get('official_eligible') is True and p.get('gsis_id')}
            rated = {p['gsis'] for p in ratings.get('players', {}).values() if p.get('gsis')}
            if eligible - rated:
                raise ValueError('V1_COMPLETE_RATINGS_ELIGIBLE_PLAYERS_MISSING: ' + ','.join(sorted(eligible - rated)))
            v1_inputs = {'ratings': str(ratings_path), 'ratings_sha256': file_sha256(ratings_path),
                         'participation': str(args.v1_complete_participation),
                         'participation_sha256': file_sha256(args.v1_complete_participation),
                         'snap_counts': str(args.v1_complete_snap_counts),
                         'snap_counts_sha256': file_sha256(args.v1_complete_snap_counts),
                         'ratings_tool_sha256': file_sha256(args.v1_complete_ratings_tool),
                         'ratings_engine_sha256': file_sha256(args.v1_complete_ratings_tool.with_name('ratings.py')),
                         'weekly_roster_sha256': file_sha256(v1_weekly_path),
                         'ratings_source_manifest_sha256': file_sha256(args.v1_complete_source_manifest)}
        manifest['games'].append({'game_id': game_id, 'path': str(path), 'snapshot_sha256': loaded['snapshot_sha256'],
                                  'kickoff_utc': loaded['schedule']['scheduled_kickoff_utc'],
                                  'depth_chart_at': {s: loaded['rosters'][s]['snapshot_at'] for s in ('away', 'home')},
                                  'roster_resolution_hash': loaded['roster_resolution']['content_hash'],
                                  'espn_player_statuses_added': espn_statuses_by_game.get(game_id, []),
                                  'v1_complete_inputs': v1_inputs})
    (args.out / 'manifest.json').write_text(json.dumps(manifest, indent=2, sort_keys=True) + '\n')
    print(f'BUILT {len(built)} snapshots in {args.out}; model readiness NOT_EVALUATED')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
