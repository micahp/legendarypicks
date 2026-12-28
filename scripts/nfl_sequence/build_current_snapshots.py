#!/usr/bin/env python3
"""Build pregame snapshots for upcoming NFL games from data fetched now. One command; refuses rather than build stale.

Every run downloads the published nflverse depth chart and schedule, so it never reads an old local copy. Then, per game:
  - the schedule row comes from the fetched nfldata games.csv; the kickoff is checked against the NFL scoreboard
  - each team's depth chart is the newest capture at or before the cutoff (the build time); pregame_snapshot.build
    refuses one older than 24 hours (STALE_DEPTH_CHART)
  - cutoff-visible RotoWire OUT states persist across weeks and seasons until a newer status or a recorded later appearance clears them;
    each target game's own participation is excluded from injury resolution (oracle.rotowire_injury_report)
  - membership defaults to the nflverse weekly roster; ESPN is not a build input
  - roster_preflight resolves each team's playable roster (Out and inactive players excluded, the next eligible player
    promoted, reasons recorded) and writes it into the snapshot as roster_resolution, so every model reads one roster.
    Any preflight FAIL refuses the game: depth chart over 24 hours old, injury report without publish times, no
    eligible QB1, an unresolved required role, a player on both teams, or a resolved QB1 with no passing-yards prop in
    --props-db (joined on GSIS ID; no current line is a warning, while only a different QB priced is a hard failure)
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
import subprocess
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
import transaction_replay  # noqa: E402
import official_transaction_replay  # noqa: E402
import official_current_roster  # noqa: E402
from roster_event_sources import attach_observed_elevations  # noqa: E402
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


def official_unverified_reasons(feed, audits, meta):
    """Why an official-source reconstruction is not verified. Empty when both official logs are stored, reconciled and
    clean, and the baseline effective time was not supplied by an operator."""
    reasons = []
    if feed.get('source') != 'official_reconciled':
        reasons.append(f"{feed.get('source')} uses one official log; league and team logs are both required")
    for side, audit in audits.items():
        if not audit.get('coverage_verified'):
            reasons.append(f'{side}: official coverage not verified (a source is missing or has gaps)')
        if (audit.get('comparison') or {}).get('complete') is not True:
            reasons.append(f'{side}: league and team logs are not fully reconciled')
        if audit.get('unresolved'):
            reasons.append(f"{side}: {len(audit['unresolved'])} unresolved transaction items")
    if meta.get('effective_time_operator_supplied'):
        reasons.append('roster baseline effective time is operator-supplied; not independently verified')
    return reasons


def attach_reconstructed_membership(snap, rows, meta, db, cutoff, audit_path, feed):
    acquired_at = meta['fetched_utc']
    baseline_at = meta.get('effective_utc') or acquired_at
    if not (pregame_snapshot.parse_as_of(baseline_at) <= pregame_snapshot.parse_as_of(acquired_at)
            <= pregame_snapshot.parse_as_of(cutoff)):
        raise ValueError('ROSTER_BASELINE_AFTER_CUTOFF_OR_EFFECTIVE_AFTER_ACQUISITION')
    if meta.get('effective_utc') and not meta.get('effective_basis'):
        raise ValueError('ROSTER_BASELINE_EFFECTIVE_BASIS_MISSING')
    if feed.get('source') == 'official_reconciled' and not meta.get('effective_utc'):
        raise ValueError('ROSTER_BASELINE_EFFECTIVE_TIME_REQUIRED: prior roster acquisition is not membership effective time')
    roster_preflight.attach_membership(snap, rows, f"{meta['url']} baseline {baseline_at}")
    audits = {}
    for side in ('away', 'home'):
        roster = snap['rosters'][side]
        team = nfl_team_codes.to_db(roster['team'])
        schedule = snap['schedule']
        previous = transaction_replay.previous_game_day(db, team, schedule['gameday'])
        params = (db, team, baseline_at, cutoff, schedule['game_id'], schedule['gameday'], previous)
        if feed.get('source') == 'official_reconciled':
            evidence = official_transaction_replay.load_reconciled_events(*params)
        elif feed.get('source') == 'official_league':
            evidence = official_transaction_replay.load_league_events(*params)
            evidence['team_reconciliation'] = official_transaction_replay.compare_league_team(
                evidence, official_transaction_replay.load_events(*params))
            evidence['espn_reconciliation'] = official_transaction_replay.compare_stored(evidence, *params)
        elif feed.get('source') == 'official_team':
            evidence = official_transaction_replay.load_events(*params)
            # Reconciliation is optional, not a second required data source.
            evidence['espn_reconciliation'] = official_transaction_replay.compare_stored(evidence, *params)
        else:
            evidence = transaction_replay.load_events(*params)
        roster['membership_replay'] = {**evidence, 'baseline_at': baseline_at,
                                       'baseline_sha256': meta['sha256']}
        if meta.get('effective_utc'):
            roster['membership_replay']['baseline_acquired_at'] = acquired_at
            roster['membership_replay']['baseline_effective_basis'] = meta['effective_basis']
        audits[side] = roster['membership_replay']
    with audit_path.open('x') as handle:
        json.dump(audits, handle, indent=2, sort_keys=True)
    if any(audit['unresolved'] for audit in audits.values()):
        raise ValueError(f'ROSTER_REPLAY_UNRESOLVED {audit_path}')
    # Verified only when every ticker item fetched back to the baseline day is stored, and the fetch precedes the cutoff.
    if feed.get('source') in ('official_team', 'official_league', 'official_reconciled'):
        reasons = official_unverified_reasons(feed, audits, meta)
        if reasons:
            snap['evaluation']['verified'] = False
            snap['evaluation']['class'] = 'roster_reconstruction_research'
            snap['evaluation'].setdefault('unverified_inputs', []).extend(reasons)
    elif meta.get('effective_time_operator_supplied'):
        snap['evaluation']['verified'] = False
        snap['evaluation']['class'] = 'roster_reconstruction_research'
        snap['evaluation'].setdefault('unverified_inputs', []).append(
            'operator-supplied roster effective time is not independently verified')
    elif feed['stored_missing'] or pregame_snapshot.parse_as_of(feed['fetched_utc']) > pregame_snapshot.parse_as_of(cutoff):
        snap['evaluation']['verified'] = False
        snap['evaluation']['class'] = 'roster_reconstruction_research'
        snap['evaluation'].setdefault('unverified_inputs', []).append(
            f"transaction feed coverage not established: {len(feed['stored_missing'])} fetched items not stored")
    return snap


def capture_membership_inputs(source, args, teams, sources, stamp, fetch):
    """Only the explicitly selected source is acquired. No automatic ESPN fallback."""
    if source == 'reconstructed':
        rows, captures, meta = load_roster_baseline(args.roster_baseline_manifest, args.season, args.week, teams)
        if getattr(args, 'roster_baseline_effective_at', None):
            if not getattr(args, 'roster_baseline_effective_basis', None):
                raise ValueError('ROSTER_BASELINE_EFFECTIVE_BASIS_MISSING')
            weekly = meta['weekly_roster']
            if weekly.get('effective_utc') and weekly['effective_utc'] != args.roster_baseline_effective_at:
                raise ValueError('ROSTER_BASELINE_EFFECTIVE_TIME_CONFLICT')
            weekly['effective_utc'] = args.roster_baseline_effective_at
            weekly['effective_basis'] = args.roster_baseline_effective_basis
            weekly['effective_time_operator_supplied'] = True
        if getattr(args, 'transaction_source', 'espn') == 'reconciled':
            meta['transaction_feed'] = {'source': 'official_reconciled', 'coverage_verified': False}
            return rows, captures, meta
        if getattr(args, 'transaction_source', 'espn') == 'league':
            meta['transaction_feed'] = {'source': 'official_league', 'coverage_verified': False}
            return rows, captures, meta
        if getattr(args, 'transaction_source', 'espn') == 'official':
            meta['transaction_feed'] = {'source': 'official_team', 'coverage_verified': False}
            return rows, captures, meta
        baseline_day = (meta['weekly_roster'].get('effective_utc') or meta['weekly_roster']['fetched_utc'])[:10]
        items, pages = transaction_replay.feed_items_through(fetch, baseline_day)
        meta['transaction_feed'] = {
            'url': transaction_replay.SOURCE_URL, 'fetched_utc': datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z'),
            'pages': pages, 'items': len(items), 'stored_missing': transaction_replay.coverage_gap(args.db, items)}
        return rows, captures, meta
    if source == 'nflverse':
        url = WEEKLY_ROSTER_URL.format(season=args.season)
        path = sources / f'roster_weekly_{args.season}.{stamp:%Y%m%dT%H%M%SZ}.parquet'
        digest = download(url, path)
        acquired = datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z')
        rows = weekly_roster_rows(path, teams, args.week)
        return rows, {}, {'weekly_roster': {'url': url, 'fetched_utc': acquired,
                                             'path': str(path), 'sha256': digest}}
    if source == 'official-current':
        import pandas as pd
        # Without a register, club-page players match by name and position only. The production run passes one.
        player_register = getattr(args, 'player_register', None)
        register = pd.read_parquet(player_register) if player_register else None
        rows, captures = official_current_roster.capture(args.db, teams, args.week, sources, stamp, fetch,
                                                         register=register)
        meta = {'official_current_rosters': {
            team: {k: item[k] for k in ('url', 'fetched_utc', 'path', 'sha256')}
            for team, item in captures.items() if 'error' not in item}}
        if player_register:
            meta['nflverse_player_register'] = {'path': str(player_register),
                                                'sha256': file_sha256(player_register), 'rows': len(register)}
        return rows, captures, meta
    if source != 'espn':
        raise ValueError(f'unknown membership source: {source}')
    import pandas as pd
    player_register = getattr(args, 'player_register', None)
    register = pd.read_parquet(player_register) if player_register else None
    gsis_for = espn_roster.gsis_by_espn_id(args.db, register=register)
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


def slate_manifest(requested, built, refusals):
    """One row per requested matchup. `complete` is true only when every requested matchup was built.

    `refusals` maps game id to refusal reasons. A matchup with no snapshot and no reason is refused, never silently
    dropped, so an incomplete slate cannot read as complete.
    """
    built = set(built)
    games = []
    for game_id in requested:
        if game_id in built:
            games.append({'game_id': game_id, 'status': 'BUILT', 'reason': None})
        else:
            reasons = refusals.get(game_id) or ['no snapshot was produced']
            games.append({'game_id': game_id, 'status': 'REFUSED', 'reason': '; '.join(reasons)})
    n_built = sum(1 for g in games if g['status'] == 'BUILT')
    return {'schema': 'lp-nfl-slate-manifest-1', 'requested': len(games), 'built': n_built,
            'refused': len(games) - n_built, 'complete': bool(games) and n_built == len(games), 'games': games}


def refusals_by_game(lines):
    """Refusal text grouped by the game id it starts with ("GAME_ID: reason")."""
    out = {}
    for line in lines:
        game_id, sep, reason = line.partition(': ')
        if sep:
            out.setdefault(game_id, []).append(reason)
    return out


def retry_games(slate):
    """The matchups a previous slate refused. Only these are rebuilt on retry."""
    return [g['game_id'] for g in slate['games'] if g['status'] == 'REFUSED']


KICKER_BASE_SHA256 = '0c0e1fc4ea73b125acadfae1262cbf6181f1348e567c5f01ad4e73771a22c852'
KICKER_BASE_DEFAULT = Path(__file__).resolve().parent / 'data' / 'kicker-table-through-week12.json'


def write_kicker_table(args, wanted, captures, depth_path, games_path, depth_sha, games_sha, injury, cutoff, *, filename='kicker-table.json'):
    """Extend the base kicker table with the rows for the games built, from the depth chart, the games file, the
    official club rosters captured in this run, and the injury report. Refuses when any team has no row."""
    import kicker_week
    if args.membership_source != 'official-current':
        raise SystemExit('KICKER_TABLE_REQUIRES_OFFICIAL_CURRENT_ROSTERS')
    base_path = Path(args.kicker_base_table or KICKER_BASE_DEFAULT)
    if file_sha256(base_path) != KICKER_BASE_SHA256:
        raise SystemExit(f'KICKER_BASE_TABLE_CHANGED: {base_path}')
    base = json.loads(base_path.read_text())
    kickoffs = kicker_week.load_games(games_path, args.season, wanted)
    eligible = {}
    for club, capture in captures.items():
        if 'error' in capture:
            continue
        eligible[nfl_team_codes.to_nflverse(club)] = {
            p['gsis_id']: p['status'] for p in capture['players']
            if p['position'] == 'K' and p['status'] in kicker_week.ELIGIBLE_STATUSES}
    out = {p['gsis_id'] for p in injury['players'] if p['report_status'] == 'Out'}
    rows = kicker_week.assign(cutoff, kickoffs, kicker_week.load_depth_kickers(depth_path), eligible, out)
    table, new = kicker_week.extend_table(base, args.season, args.week, rows)
    table['rows_detail'] = rows
    table['built_for_snapshot'] = {
        'game_ids': list(wanted), 'season': args.season, 'week': args.week, 'rows': len(new),
        'base_table': str(base_path), 'base_table_sha256': file_sha256(base_path),
        'depth_charts_sha256': depth_sha, 'games_sha256': games_sha,
        'rule': 'depth chart first, then the single ACT kicker; refuse otherwise (scripts/nfl_sequence/kicker_week.py)',
    }
    out_path = args.out / filename
    with out_path.open('x') as handle:
        handle.write(json.dumps(table, indent=1, sort_keys=True) + '\n')
    print(f'KICKER_TABLE rows={len(new)} path={out_path} sha256={file_sha256(out_path)}')
    return out_path


def build_game_snapshot(db_path, game_id, cutoff, *, season, kickoff_utc, kickoff_source_url,
                       archive_schedule, archive_depth, evaluation):
    """Build one frozen roster from injury evidence scoped to this target game's cutoff."""
    injury_report, unmatched = oracle.rotowire_injury_report(
        db_path, pregame_snapshot.parse_as_of(cutoff), season=season, target_game_id=game_id)
    snapshot = pregame_snapshot.build(
        db_path, game_id, cutoff, kickoff_utc=kickoff_utc, kickoff_source_url=kickoff_source_url,
        archive_schedule=archive_schedule, archive_depth=archive_depth, injury_report=injury_report,
        evaluation=evaluation)
    return snapshot, unmatched


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--db', required=True, help='database with players and RotoWire news (nfl_player_news_updates)')
    ap.add_argument('--props-db', help='database with props and prop_games; default --db')
    ap.add_argument('--season', type=int, default=2026)
    ap.add_argument('--week', type=int, required=True)
    ap.add_argument('--games', nargs='*', help='game ids; default every game in the week that has not started')
    ap.add_argument('--finalize-started', action='store_true',
                    help=('also build games that already kicked off, from current data, as class post_kickoff_finalized; '
                          'never a pregame snapshot'))
    ap.add_argument('--player-register', type=str,
                    help='nflverse players register (parquet); official-current uses it to match club-page players to GSIS ids')
    ap.add_argument('--retry-slate-manifest', type=Path,
                    help='rebuild only the matchups this earlier slate_manifest.json refused')
    ap.add_argument('--out', type=Path, required=True)
    ap.add_argument('--membership-source', choices=('nflverse', 'espn', 'reconstructed', 'official-current'), default=DEFAULT_MEMBERSHIP_SOURCE,
                    help='nflverse default; official-current direct club roster candidate; espn reference; reconstructed offline candidate')
    ap.add_argument('--kicker-base-table', type=Path,
                    help='kicker table to extend (default: the versioned copy in data/); official-current only')
    ap.add_argument('--roster-baseline-manifest', type=Path, help='prior nflverse build manifest for reconstructed membership')
    ap.add_argument('--transaction-source', choices=('reconciled', 'league', 'official', 'espn'), default='reconciled',
                    help='reconstructed membership: reconcile stored official league/team logs; standalone controls remain available')
    ap.add_argument('--roster-baseline-effective-at', help='explicit membership effective UTC; never infer from download time')
    ap.add_argument('--roster-baseline-effective-basis', help='documentary basis for effective time (research assumption if unproven)')
    ap.add_argument('--v1-complete-ratings-tool', type=Path, help='Gridiron frozen-roster ratings builder')
    ap.add_argument('--v1-complete-raw', type=Path, help='cutoff-safe ratings source files')
    ap.add_argument('--v1-complete-source-manifest', type=Path,
                    help='JSON with captured_at_utc and sha256 for each ratings source')
    ap.add_argument('--v1-complete-participation', type=Path)
    ap.add_argument('--v1-complete-snap-counts', type=Path)
    args = ap.parse_args(argv)
    if args.retry_slate_manifest:
        args.games = retry_games(json.loads(args.retry_slate_manifest.read_text()))
        if not args.games:
            raise SystemExit('RETRY_NOTHING_TO_DO: the earlier slate has no refused matchups')
    import runtime_provenance
    runtime_provenance.enforce()
    args.props_db = args.props_db or args.db
    if (args.membership_source == 'reconstructed') != bool(args.roster_baseline_manifest):
        ap.error('reconstructed membership requires --roster-baseline-manifest; other modes do not accept it')
    if bool(args.roster_baseline_effective_at) != bool(args.roster_baseline_effective_basis):
        ap.error('provide both roster baseline effective time and basis')
    if args.roster_baseline_effective_at and args.membership_source != 'reconstructed':
        ap.error('effective-time override applies only to reconstructed membership')
    v1_options = (args.v1_complete_ratings_tool, args.v1_complete_raw,
                  args.v1_complete_source_manifest, args.v1_complete_participation,
                  args.v1_complete_snap_counts)
    if any(v1_options) and not all(v1_options):
        ap.error('V1 Complete requires the ratings tool, raw directory, source manifest, participation and snap counts')
    if all(v1_options) and not args.v1_complete_ratings_tool.with_name('ratings.py').is_file():
        ap.error('V1 Complete ratings tool requires its ratings.py dependency')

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
    kickoff_facts, kickoff_errors = {}, {}
    for game_id in wanted:
        row = schedule[game_id][0][1]
        db_row = dict(row, home_team=nfl_team_codes.to_db(row['home_team']), away_team=nfl_team_codes.to_db(row['away_team']))
        try:
            # The nflverse schedule's Eastern kickoff, not the ESPN scoreboard.
            kickoff = oracle._et_to_utc(db_row['gameday'], db_row['gametime'])
            kickoff_facts[game_id] = (kickoff, GAMES_URL, datetime.now(timezone.utc))
        except Exception as exc:
            if args.membership_source != 'official-current':
                raise
            kickoff_errors[game_id] = f'{type(exc).__name__}: {exc}'
    weekly_roster, captures, membership_sources = capture_membership_inputs(
        args.membership_source, args, teams, sources, now, fetch)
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
            captured_at = pregame_snapshot.parse_as_of(source.get('captured_at_utc'))
            if captured_at > now or file_sha256(args.v1_complete_raw / name) != source.get('sha256'):
                raise ValueError('V1_COMPLETE_RATINGS_SOURCE_INVALID: ' + name)
        for name, artifact in (('participation', args.v1_complete_participation),
                               ('snap_counts', args.v1_complete_snap_counts)):
            source = source_manifest.get(name, {})
            captured_at = pregame_snapshot.parse_as_of(source.get('captured_at_utc'))
            if captured_at > now or file_sha256(artifact) != source.get('sha256'):
                raise ValueError('V1_COMPLETE_SOURCE_INVALID: ' + name)
    memory_marker('roster_captures', started)
    v1_weekly_path = None
    if all(v1_options):
        import pandas as pd
        v1_weekly_path = sources / f'roster_weekly_{args.season}_week_{args.week}.csv'
        pd.DataFrame([r for r in weekly_roster if int(r['week']) == args.week]).to_csv(v1_weekly_path, index=False)
    depth = current_depth_by_team(depth_path, teams, now, depth_at)
    memory_marker('current_depth', started)
    injury, unmatched = oracle.rotowire_injury_report(args.db, now, season=args.season)
    newest_news = max((p['published_utc'] for p in injury['players']), default=None)
    memory_marker('injury_report', started)
    built, refused, espn_statuses_by_game = [], [], {}
    for game_id in wanted:
        try:
            row = schedule[game_id][0][1]
            try:
                if game_id in kickoff_errors:
                    raise ValueError('KICKOFF_REFUSED: ' + kickoff_errors[game_id])
                kickoff, url, kickoff_observed = kickoff_facts[game_id]
                started = kickoff.replace(tzinfo=timezone.utc) <= now
                if started and not args.finalize_started:
                    raise ValueError(f'GAME_ALREADY_STARTED {game_id}')
                snap, _game_unmatched = build_game_snapshot(
                    args.db, game_id, cutoff, season=args.season,
                    kickoff_utc=f'{kickoff:%Y-%m-%dT%H:%M:%SZ}', kickoff_source_url=url,
                    archive_schedule=schedule, archive_depth=depth,
                    evaluation='post_kickoff_finalized' if started else 'prospective_forecast')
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
                snap['evaluation'] = {'class': 'post_kickoff_finalized' if started else 'prospective_forecast',
                                      'verified': not provenance['unverified'] and not started,
                                      'unverified_inputs': provenance['unverified']}
                if provenance['unverified'] and not started:
                    raise ValueError('SNAPSHOT_INPUT_PROVENANCE_UNVERIFIED: ' + '; '.join(provenance['unverified']))
            except ValueError as exc:
                refused.append(f'{game_id}: {exc}')
                continue
            try:
                if args.membership_source == 'nflverse':
                    meta = membership_sources['weekly_roster']
                    roster_preflight.attach_membership(
                        snap, weekly_roster, f"{meta['url']} fetched {meta['fetched_utc']}")
                elif args.membership_source == 'reconstructed':
                    attach_reconstructed_membership(snap, weekly_roster, membership_sources['weekly_roster'],
                                                    args.db, cutoff, sources / f'{game_id}.roster-replay.json',
                                                    membership_sources['transaction_feed'])
                elif args.membership_source == 'official-current':
                    official_current_roster.attach(snap, captures, cutoff)
                else:
                    attach_espn_membership(snap, captures, cutoff)
                attach_observed_elevations(snap, args.db, pregame_snapshot.parse_as_of(cutoff))
            except ValueError as exc:
                refused.append(f'{game_id}: {exc}')
                continue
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
        except Exception as exc:
            if args.membership_source != 'official-current':
                raise
            refused.append(f'{game_id}: {type(exc).__name__}: {exc}')
    if refused and args.membership_source != 'official-current':
        print('\n'.join(f'REFUSED {line}' for line in refused))
        raise SystemExit(f'{len(refused)} refusals, {len(built)} of {len(wanted)} games passed; nothing written')
    if refused:
        # Official-current slates keep every validated matchup and report the rest by name.
        print('\n'.join(f'REFUSED {line}' for line in refused))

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
        try:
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
        except Exception as exc:
            if args.membership_source != 'official-current':
                raise
            refused.append(f'{game_id}: OUTPUT_REFUSED {type(exc).__name__}: {exc}')
    (args.out / 'manifest.json').write_text(json.dumps(manifest, indent=2, sort_keys=True) + '\n')
    memory_marker('outputs_written', started)
    if args.membership_source == 'official-current':
        slate = slate_manifest(wanted, [g['game_id'] for g in manifest['games']], refusals_by_game(refused))
        (args.out / 'slate_manifest.json').write_text(json.dumps(slate, indent=2, sort_keys=True) + '\n')
        print(f"SLATE {slate['built']} of {slate['requested']} matchups built; complete={slate['complete']}")
        if not slate['complete']:
            raise SystemExit(f"SLATE_INCOMPLETE: {slate['refused']} matchup(s) refused; see slate_manifest.json")
    print(f"BUILT {len(manifest['games'])} snapshots in {args.out}; model readiness NOT_EVALUATED")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
