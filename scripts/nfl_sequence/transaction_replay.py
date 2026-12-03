"""Conservative offline replay of the existing NFL transaction ticker.

Date-only transactions use first observation as the effective-time upper bound.
Unresolved descriptions or identities are evidence gaps, never guessed events.
No network requests and no changes to the source database.
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from collections import Counter
from contextlib import closing
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from scripts import nfl_team_codes

SOURCE_URL = 'https://site.web.api.espn.com/apis/site/v2/sports/football/nfl/transactions'
PATTERNS = (
    ('signing_active', r'Signed (.+?) to (?:the |their )?(?:active|53-man) roster'),
    ('signing_practice', r'Signed (.+?) to (?:the |their )?practice squad'),
    ('elevation', r'Elevated (.+?) from (?:the |their )?practice squad'),
    ('ir', r'Placed (.+?) on (?:the )?(?:injured reserve|reserve/injured|reserve/PUP|reserve/NFI)(?: list)?'),
    ('activation', r'Reinstated (.+?) from (?:the )?(?:IR|injured reserve|reserve/injured)(?: list)?'),
    ('waiver_claim_pending', r'Claimed (.+?) off waivers(?: from .+)?'),
    ('activation', r'Activated (.+?) from (?:the )?(?:injured reserve|reserve/injured|reserve/PUP|reserve/NFI)(?: list)?'),
    ('return_to_practice', r'Designated (.+?) to return to practice'),
    ('suspension', r'Placed (.+?) on (?:the )?reserve/suspended(?: list)?'),
    ('release', r'(?:Released|Waived) (.+)'),
    ('trade_away', r'Traded (.+?) to (?:the )?.+'),
)
POS_CODES = ('QB', 'RB', 'FB', 'WR', 'TE', 'OT', 'OG', 'OL', 'C', 'T', 'G', 'DE', 'DT', 'DL', 'NT', 'LB', 'ILB', 'OLB',
             'CB', 'DB', 'S', 'FS', 'SS', 'K', 'PK', 'P', 'LS', 'EDGE')
POSITION = re.compile(r'^(?:' + '|'.join(POS_CODES) + r')\s+', re.I)


def utc(value):
    parsed = datetime.fromisoformat(str(value).replace('Z', '+00:00'))
    if parsed.tzinfo is None:
        raise ValueError('transaction evidence requires timezone')
    return parsed.astimezone(timezone.utc)


def z(value):
    # Never move an observation backward across a second-resolution cutoff.
    if value.microsecond:
        value += timedelta(seconds=1)
    return value.replace(microsecond=0).strftime('%Y-%m-%dT%H:%M:%SZ')


def name_key(value):
    return ' '.join(str(value).replace('’', "'").casefold().split())


def parse(description):
    text = description.strip().rstrip('.')
    for kind, pattern in PATTERNS:
        match = re.fullmatch(pattern, text, re.I)
        if match:
            return kind, POSITION.sub('', match.group(1)).strip()
    return None


def parse_moves(description):
    """Every move in one ticker row as (kind, name tokens), or None if any sentence is unsupported.

    A row can hold several sentences ("Released X from the practice squad. Signed Y to the practice squad.") and one
    signing can name two players ("Signed DB A B and QB C D to the practice squad"). Each sentence and each name is
    its own move. Name tokens keep the words after the position code; resolve_person decides how many are the name.
    """
    moves = []
    # Split only before a capitalised word: "Ronnie Harrison Jr. and WR Malik" stays one sentence.
    for sentence in re.split(r'\.\s+(?=[A-Z])', description.strip().rstrip('.')):
        text = sentence.strip()
        for kind, pattern in PATTERNS:
            match = re.fullmatch(pattern, text, re.I)
            if match:
                break
        else:
            return None
        parts = re.split(r'\s+and\s+(?=(?:' + '|'.join(POS_CODES) + r')\s)', match.group(1), flags=re.I)
        for part in parts:
            tokens = [token.strip(',;:') for token in POSITION.sub('', part.strip(), count=1).split()]
            tokens = [token for token in tokens if token]
            if tokens:
                moves.append((kind, tokens))
    return moves or None


def stable_identity(raw, tokens):
    """The player a ticker row names by a stable ID, or None.

    The ESPN ticker carries text only, with no player ID. Matching the name text to the players table would be a
    name-only binding, which is not allowed. Until a source that carries IDs is wired in, every move stays a gap.
    """
    return None


def digest(row):
    return hashlib.sha256(json.dumps(row, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def load_events(db_path, team, baseline_at, cutoff, game_id, gameday, previous_gameday):
    """Return normalized events and unresolved source rows for one team's game.

    Only transactions whose source day is after the baseline day can be safely
    ordered relative to a date-only baseline. Same-day newly observed rows are
    quarantined. Elevations apply to the next game only (caller supplies the
    previous and target game dates); a past-game elevation is not replayed.
    """
    team = nfl_team_codes.to_db(team)
    baseline, end = utc(baseline_at), utc(cutoff)
    if baseline > end:
        raise ValueError('ROSTER_BASELINE_AFTER_CUTOFF')
    events, gaps = [], []
    with closing(sqlite3.connect(f'file:{Path(db_path).resolve()}?mode=ro', uri=True)) as con:
        con.row_factory = sqlite3.Row
        if not con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='nfl_transactions'").fetchone():
            return {'events': [], 'unresolved': [{'reason': 'transaction_table_missing'}], 'source': SOURCE_URL}
        query = ("SELECT id,txn_date,team_abbr,description,ingested_at FROM nfl_transactions "
                 "WHERE substr(txn_date,1,10)>=? AND substr(txn_date,1,10)<=? "
                 "ORDER BY txn_date,ingested_at,id")
        for record in con.execute(query, (baseline.date().isoformat(), end.date().isoformat())):
            raw = dict(record)
            try:
                observed = utc(raw['ingested_at'])
                source_day = date.fromisoformat(raw['txn_date'][:10])
            except (TypeError, ValueError):
                gaps.append({'reason': 'invalid_transaction_time', 'row': raw})
                continue
            if observed > end or source_day > end.date() or utc(z(observed)) > end:
                continue
            if observed <= baseline:
                continue
            try:
                if nfl_team_codes.to_db(raw['team_abbr']) != team:
                    continue
            except (TypeError, ValueError):
                gaps.append({'reason': 'unknown_transaction_team', 'row': raw})
                continue
            if source_day <= baseline.date() or source_day > observed.date():
                gaps.append({'reason': 'ambiguous_baseline_or_future_effective_day', 'row': raw})
                continue
            moves = parse_moves(raw['description'])
            if moves is None:
                gaps.append({'reason': 'unsupported_description', 'row': raw})
                continue
            for index, (kind, tokens) in enumerate(moves):
                if kind == 'waiver_claim_pending':
                    # A cross-club claim needs the previous club's membership reconciled before it can be replayed.
                    gaps.append({'reason': 'transaction_requires_verified_identity_and_membership', 'row': raw,
                                 'name': ' '.join(tokens), 'candidate_kind': kind})
                    continue
                person = stable_identity(raw, tokens)
                if person is None:
                    # The ticker text has no player ID, and a name match is never a binding.
                    gaps.append({'reason': 'no_stable_identifier_in_row', 'row': raw, 'name': ' '.join(tokens),
                                 'candidate_kind': kind})
                    continue
                suffix = '' if len(moves) == 1 else f'.{index}'
                event = {'id': 'nfl-txn:' + str(raw['id']) + suffix, 'kind': kind, 'gsis_id': person['nfl_gsis_id'],
                         'name': person['name'], 'pos': person['position'], 'team': team,
                         'observed_utc': z(observed), 'effective_utc': z(observed),
                         'source_url': SOURCE_URL, 'source_sha256': digest(raw), 'source_row': raw,
                         'source_date': source_day.isoformat(), 'identity_basis': 'unique_exact_name_to_gsis'}
                if kind == 'elevation':
                    if previous_gameday is None:
                        gaps.append({'reason': 'elevation_game_scope_unknown', 'row': raw})
                        continue
                    if source_day.isoformat() <= previous_gameday:
                        continue
                    if source_day.isoformat() > gameday:
                        continue
                    event['game_id'] = game_id
                events.append(event)
    return {'events': events, 'unresolved': gaps, 'source': SOURCE_URL}


def previous_game_day(db_path, team, gameday):
    codes = (nfl_team_codes.to_db(team), nfl_team_codes.to_nflverse(team))
    with closing(sqlite3.connect(f'file:{Path(db_path).resolve()}?mode=ro', uri=True)) as con:
        return con.execute(
            "SELECT max(gameday) FROM nfl_schedule WHERE gameday<? "
            "AND (home_team IN (?,?) OR away_team IN (?,?))",
            (gameday, *codes, *codes)
        ).fetchone()[0]


def feed_key(date, team, description):
    return (str(date)[:16], str(team), ' '.join(str(description).split()))


def feed_items_through(fetch, since_date, *, max_pages=6):
    """Newest-first ticker items from page 1 until a page reaches back before since_date (YYYY-MM-DD).

    Refuses if no page within max_pages reaches back that far: coverage of the baseline day cannot be shown."""
    items = []
    for page in range(1, max_pages + 1):
        payload = fetch.json(f'{SOURCE_URL}?page={page}', ttl=0)
        batch = payload.get('transactions') or payload.get('items') or []
        items.extend(batch)
        if not batch:
            break
        if min(item['date'][:10] for item in batch) < since_date:
            return items, page
    raise ValueError('TRANSACTION_FEED_DOES_NOT_REACH_BASELINE')


def coverage_gap(db_path, items):
    """Feed items the store does not hold. Empty means every fetched item is stored."""
    with closing(sqlite3.connect(f'file:{db_path}?mode=ro', uri=True)) as con:
        stored = Counter(feed_key(date, team, description) for date, team, description in con.execute(
            'SELECT txn_date, team_abbr, description FROM nfl_transactions'))
    wanted = Counter(feed_key(item['date'], item['team']['abbreviation'], item['description']) for item in items)
    return sorted((wanted - stored).elements())
