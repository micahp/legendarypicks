"""Official club transaction-page observations, in the existing LP database.

Raw HTML is stored once per content hash. An observation time is not a
publication timestamp. No completeness claim follows from a successful fetch.
"""
import gzip
import hashlib
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
import re

import team_codes

SCHEMA = """
CREATE TABLE IF NOT EXISTS official_team_transaction_content (
    sha256 TEXT PRIMARY KEY, html_gzip BLOB NOT NULL
);
CREATE TABLE IF NOT EXISTS official_team_transaction_observations (
    team TEXT NOT NULL, season INTEGER NOT NULL, url TEXT NOT NULL,
    observed_utc TEXT NOT NULL, sha256 TEXT NOT NULL,
    PRIMARY KEY(team, season, observed_utc, sha256)
);
"""


class TableRows(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rows, self.row, self.cell = [], None, None

    def handle_starttag(self, tag, attrs):
        if tag == 'tr':
            self.row = []
        elif tag in ('td', 'th') and self.row is not None:
            self.cell = []
        elif tag in ('br', 'p', 'div') and self.cell is not None:
            self.cell.append(' ')

    def handle_endtag(self, tag):
        if tag in ('td', 'th') and self.cell is not None:
            self.row.append(' '.join(''.join(self.cell).split()))
            self.cell = None
        elif tag == 'tr' and self.row is not None:
            self.rows.append(self.row)
            self.row = None

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)


def parse_log(page, season):
    parser = TableRows()
    parser.feed(page)
    rows = []
    for row in parser.rows:
        if len(row) != 2 or not re.fullmatch(r'\d{1,2}/\d{1,2}', row[0]):
            continue
        day = datetime.strptime(f'{season}/{row[0]}', '%Y/%m/%d').date().isoformat()
        if not row[1]:
            raise ValueError('empty dated transaction row')
        rows.append((day, row[1]))
    if not rows:
        raise ValueError('no dated transaction rows parsed')
    return rows


def collect(db, sites, season, fetch, *, teams=None, clock=None):
    clock = clock or (lambda: datetime.now(timezone.utc))
    selected = sorted(set(team_codes.normalize('nfl', t) for t in (teams or sites)))
    if not selected or not set(selected) <= set(sites):
        raise ValueError('unknown team')
    uri = Path(db).resolve(strict=True).as_uri() + '?mode=rw'
    lines, failures = [], []
    with closing(sqlite3.connect(uri, uri=True, timeout=30)) as con:
        con.executescript(SCHEMA)
        for team in selected:
            url = f'{sites[team]}/team/transactions/{season}'
            try:
                page = fetch.fetch_text(url, retry=False)
                observed = clock()
                if observed.tzinfo is None:
                    raise ValueError('observation time requires timezone')
                stamp = observed.astimezone(timezone.utc).isoformat(timespec='microseconds')
                rows = parse_log(page, season)
                raw = page.encode('utf-8')
                sha = hashlib.sha256(raw).hexdigest()
                with con:
                    con.execute('INSERT OR IGNORE INTO official_team_transaction_content VALUES (?,?)',
                                (sha, gzip.compress(raw, mtime=0)))
                    con.execute('INSERT OR IGNORE INTO official_team_transaction_observations VALUES (?,?,?,?,?)',
                                (team, season, url, stamp, sha))
                lines.append(f'{team}: {len(rows)} official dated rows; {sha}')
            except Exception as exc:
                failures.append(f'{team}: {exc}')
    return lines, failures
