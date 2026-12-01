#!/usr/bin/env python3
"""Export the skill-lineup tables for the SLC participation field (research, option A).

Reads the scrimmage table written by build_tables.py and the pinned players.csv, and writes one JSON file with the grouping
transitions, the leave hazards and the on-field rates (lineup_fit.py and participation_model.py). The simulator loads it
with its sha256 (scripts/nfl_sequence/participation_field.py). Only the seasons named by --seasons are read. Production
uses 2022 to 2025. Validation fits 2022 to 2024 and holds out 2025.

Season weights are participation_model.RECENCY unless --decay is given: then each season is weighted decay ** (last
season - season), as selected by the week-over-week backtests (decay 0.75 over six seasons). --leave-power writes the
player leave hazard (participation_field.Field.leave_factor) and its class reference rates.

Usage: python3 export_field.py --tables <scrimmage_participation.csv.gz> --raw-dir <pinned nflverse dir> \
           --seasons 2022,2023,2024,2025 --out <json> [--decay 0.75] [--leave-power 1.5]
"""
import argparse
import hashlib
import json
from pathlib import Path

import lineup_fit
import participation_field as pf
import participation_model as pm

SCHEMA = 'lp.nfl.participation-field.v4'  # v3 codes (-OL<n>, -QB<n>) plus transitions conditioned on the call


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def export(tables, raw_dir, out, seasons, decay=None, leave_power=None):
    """Write the participation field JSON the v2 engine reads (--participation-field) and return its summary.

    tables: the scrimmage_participation table from participation_tables; raw_dir: the pinned players.csv folder;
    seasons: the fit seasons; decay: recency decay per season back from the last; leave_power: the leave hazard power."""
    seasons = {int(season) for season in seasons}
    weights = None if decay is None else {s: decay ** (max(seasons) - s) for s in seasons}
    rows = pm.load_scrimmage(tables, seasons)
    positions = pm.load_positions(raw_dir)
    seqs = lineup_fit.sequences(rows, positions, with_intent=True)
    fitted = lineup_fit.fit(seqs, seasons, weights)
    rates = pm.fit_player_rates(rows, seasons, positions, weights)
    data = {
        'schema': SCHEMA,
        'seasons': sorted(seasons),
        'recency': {str(season): weight for season, weight in (weights or pm.RECENCY).items()},
        'source': {'scrimmage_table': tables.name, 'scrimmage_table_sha256': sha256(tables),
                   'players_csv_sha256': sha256(raw_dir / 'players.csv'), 'scrimmage_rows': len(rows),
                   'game_sequences': len(seqs)},
        'fit_checks': fitted['checks'],
        'league_transitions': fitted['league_transitions'],
        'team_transitions': fitted['team_transitions'],
        'league_transitions_by_intent': fitted['league_transitions_by_intent'],
        'team_transitions_by_intent': fitted['team_transitions_by_intent'],
        'leave_counts': fitted['leave_counts'],
        'appearances': [[pid, team, group, weight]
                        for (pid, team, group), weight in sorted(rates['appearances'].items())],
        'team_plays': [[team, group, weight] for (team, group), weight in sorted(rates['team_plays'].items())],
        'position_prior': [[pos, group, value] for (pos, group), value in sorted(rates['position_prior'].items())],
    }
    if leave_power is not None:
        data['leave_power'] = leave_power
        data['leave_reference_rate'] = pf.leave_reference_rate(rates['appearances'], rates['team_plays'],
                                                               rates['position_prior'], positions)
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, separators=(',', ':'), sort_keys=True) + '\n', encoding='utf-8')
    return {'out': str(out), 'sha256': sha256(out), 'seasons': data['seasons'],
            'scrimmage_rows': len(rows), 'game_sequences': len(seqs), 'fit_checks': fitted['checks'],
            'league_transitions': len(data['league_transitions']),
            'team_transitions': len(data['team_transitions']), 'leave_counts': len(data['leave_counts'])}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--tables', type=Path, required=True)
    ap.add_argument('--raw-dir', type=Path, required=True)
    ap.add_argument('--seasons', required=True, help='comma-separated, for example 2022,2023,2024,2025')
    ap.add_argument('--out', type=Path, required=True)
    ap.add_argument('--decay', type=float, default=None)
    ap.add_argument('--leave-power', type=float, default=None)
    args = ap.parse_args()
    print(json.dumps(export(args.tables, args.raw_dir, args.out, args.seasons.split(','), args.decay,
                            args.leave_power), sort_keys=True))


if __name__ == '__main__':
    main()
