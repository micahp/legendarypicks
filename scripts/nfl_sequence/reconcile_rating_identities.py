"""Reconcile missing rating identities using cutoff-pinned weekly roster evidence.

No fuzzy/name join, eligibility edits, synthetic biographical data or rating
calculation. The output is a derived players.csv for the existing rating builder.
Input capture times must come from the archived source manifests, not the time
this command is run. Never replace the historical source file.
"""
from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import json
from pathlib import Path

from v1_complete_roster import eligible_ids

# Only equivalent published fields; absence remains absence.
FIELDS = {
    'gsis_id': 'gsis_id', 'display_name': 'full_name', 'position': 'position',
    'birth_date': 'birth_date', 'height': 'height', 'weight': 'weight',
    'years_of_experience': 'years_exp', 'espn_id': 'espn_id',
    'pfr_id': 'pfr_id', 'college': 'college', 'status': 'status',
    'last_season': 'season', 'draft_pick': 'draft_number',
}
REQUIRED = ('gsis_id', 'display_name', 'position', 'birth_date', 'height',
            'weight', 'years_of_experience')


def digest(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def read_csv(path, expected):
    if digest(path) != expected:
        raise ValueError('RATING_IDENTITY_SOURCE_HASH_MISMATCH:' + str(path))
    opener = gzip.open if str(path).endswith('.gz') else open
    with opener(path, 'rt', newline='', encoding='utf-8-sig') as stream:
        reader = csv.DictReader(stream)
        if not reader.fieldnames or len(set(reader.fieldnames)) != len(reader.fieldnames):
            raise ValueError('RATING_IDENTITY_INVALID_HEADER:' + str(path))
        return reader.fieldnames, list(reader)


def reconcile(snapshot, columns, identity_rows, weekly_rows, normalize_team):
    if not set(REQUIRED).issubset(columns):
        raise ValueError('RATING_IDENTITY_REQUIRED_COLUMNS_MISSING')
    schedule = snapshot['schedule']
    resolved = snapshot['roster_resolution']
    eligible = {}
    for side in ('home', 'away'):
        team = normalize_team(schedule[side + '_team'])
        if normalize_team(resolved[side]['team']) != team:
            raise ValueError('RATING_IDENTITY_RESOLVED_TEAM_MISMATCH:' + side)
        for pid in eligible_ids(resolved[side]):
            if pid in eligible:
                raise ValueError('RATING_IDENTITY_DOUBLE_ELIGIBILITY:' + pid)
            eligible[pid] = team

    indexed = {}
    for row in identity_rows:
        pid = row.get('gsis_id')
        if not pid:
            continue
        if pid in indexed:
            raise ValueError('RATING_IDENTITY_DUPLICATE_GSIS:' + pid)
        indexed[pid] = row
    missing = set(eligible) - set(indexed)
    candidates = {pid: [] for pid in missing}
    for row in weekly_rows:
        pid = row.get('gsis_id')
        if pid not in missing:
            continue
        if (row.get('season') != str(schedule['season'])
                or row.get('week') != str(schedule['week'])
                or row.get('game_type') != schedule['game_type']):
            continue
        candidates[pid].append(row)

    additions = []
    evidence = []
    unresolved = {}
    # A secondary ID already assigned to a different GSIS is a contradiction.
    secondary = ('espn_id', 'pfr_id')
    occupied = {key: {} for key in secondary}
    for pid, row in indexed.items():
        for key in secondary:
            val = row.get(key)
            if val:
                occupied[key].setdefault(val, set()).add(pid)
    for pid in sorted(missing):
        matches = candidates[pid]
        if len(matches) != 1:
            unresolved[pid] = 'weekly_row_count:' + str(len(matches))
            continue
        row = matches[0]
        if normalize_team(row.get('team')) != eligible[pid]:
            unresolved[pid] = 'weekly_team_mismatch'
            continue
        derived = {key: row.get(FIELDS[key]) or '' if key in FIELDS else ''
                   for key in columns}
        absent = [key for key in REQUIRED if not derived[key]]
        if absent:
            unresolved[pid] = 'missing_published_fields:' + ','.join(absent)
            continue
        # The legacy rating pipeline accepts height in inches. A roster may
        # instead publish feet-inches; convert units, do not estimate stature.
        height = derived['height']
        try:
            if '-' in height:
                feet, inches = map(int, height.split('-'))
                if not 0 <= inches < 12:
                    raise ValueError('invalid inch component')
                height = str(12 * feet + inches)
            if not 50 <= float(height) <= 90 or not 100 <= float(derived['weight']) <= 450:
                raise ValueError('invalid body dimensions')
            if not 0 <= float(derived['years_of_experience']) <= 40:
                raise ValueError('invalid experience')
            from datetime import date
            if date.fromisoformat(derived['birth_date']) >= date.fromisoformat(snapshot['as_of'][:10]):
                raise ValueError('invalid birth date')
        except (TypeError, ValueError):
            unresolved[pid] = 'invalid_published_biographical_fields'
            continue
        derived['height'] = height
        conflicts = [key for key in secondary if derived.get(key)
                     and occupied[key].get(derived[key], set()) - {pid}]
        if conflicts:
            unresolved[pid] = 'secondary_id_conflict:' + ','.join(conflicts)
            continue
        for key in secondary:
            if derived.get(key):
                occupied[key].setdefault(derived[key], set()).add(pid)
        additions.append(derived)
        evidence.append({'gsis_id': pid, 'team': eligible[pid],
                         'source_row': row, 'derived_fields': {k: v for k, v in derived.items() if v}})
    if unresolved:
        raise ValueError('RATING_IDENTITY_UNRESOLVED:' + json.dumps(unresolved, sort_keys=True))
    return identity_rows + additions, evidence


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('snapshot', 'players', 'weekly-roster', 'output-dir'):
        parser.add_argument('--' + name, type=Path, required=True)
    for name in ('snapshot-sha256', 'players-sha256', 'weekly-sha256',
                 'players-observed-utc', 'weekly-observed-utc'):
        parser.add_argument('--' + name, required=True)
    args = parser.parse_args(argv)
    from pregame_snapshot import load_frozen_snapshot, parse_as_of
    import roster_preflight
    from scripts.nfl_team_codes import to_db
    if digest(args.snapshot) != args.snapshot_sha256:
        raise ValueError('RATING_IDENTITY_SNAPSHOT_FILE_HASH_MISMATCH')
    snapshot = load_frozen_snapshot(str(args.snapshot))
    cutoff = parse_as_of(snapshot['as_of'])
    for stamp in (args.players_observed_utc, args.weekly_observed_utc):
        if parse_as_of(stamp) > cutoff:
            raise ValueError('RATING_IDENTITY_SOURCE_AFTER_CUTOFF:' + stamp)
    checks, resolved = roster_preflight.check(snapshot)
    checks.append(roster_preflight.exclusions_applied(snapshot, resolved))
    if roster_preflight.failed(checks) or snapshot.get('roster_resolution', {}).get('content_hash') != resolved['content_hash']:
        raise ValueError('RATING_IDENTITY_ROSTER_PREFLIGHT_FAILED')
    columns, identities = read_csv(args.players, args.players_sha256)
    _, roster = read_csv(args.weekly_roster, args.weekly_sha256)
    rows, evidence = reconcile(snapshot, columns, identities, roster, to_db)
    args.output_dir.mkdir(parents=True, exist_ok=False)
    output = args.output_dir / 'players.csv'
    with output.open('x', newline='', encoding='utf-8') as stream:
        writer = csv.DictWriter(stream, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)
    manifest = {'schema': 'lp-rating-identity-reconciliation-1',
                'game_id': snapshot['schedule']['game_id'], 'as_of': snapshot['as_of'],
                'snapshot_file_sha256': args.snapshot_sha256,
                'snapshot_sha256': snapshot['snapshot_sha256'],
                'roster_resolution_hash': resolved['content_hash'],
                'inputs': {'players': {'path': str(args.players), 'sha256': args.players_sha256,
                                       'observed_utc': args.players_observed_utc},
                           'weekly_roster': {'path': str(args.weekly_roster), 'sha256': args.weekly_sha256,
                                             'observed_utc': args.weekly_observed_utc}},
                'input_rows': len(identities), 'added_rows': evidence,
                'output_rows': len(rows), 'output_sha256': digest(output)}
    (args.output_dir / 'manifest.json').write_text(json.dumps(manifest, indent=2, sort_keys=True) + '\n')
    print(json.dumps({'added': len(evidence), 'output': str(output), 'sha256': manifest['output_sha256']}))


if __name__ == '__main__':
    main()
