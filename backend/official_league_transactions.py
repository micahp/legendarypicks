"""Archive league-wide NFL transaction tables using the existing content store.

A successful crawl proves retrieval of pages, not roster completeness. The
date interval is inclusive; all six categories must be captured together.
No writes outside the explicitly selected development database.
"""
import gzip
import hashlib
import json
import re
import sqlite3
from contextlib import closing
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.parse import urljoin, urlsplit, parse_qs, parse_qsl, urlencode

from official_team_transactions import SCHEMA, TableRows

CATEGORIES = ('trades', 'signings', 'reserve-list', 'waivers', 'terminations', 'other')
BASE = 'https://www.nfl.com/transactions/league/'
# Without an Accept header nfl.com ignores the page cursor and returns page one again (checked 2026-12-01).
REQUEST_HEADERS = {'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36',
                   'Accept': 'text/html,*/*;q=0.8', 'Accept-Language': 'en-US,en;q=0.9'}
HEADER = ['from', 'to', 'date', 'name', 'position', 'transaction']
NICKNAMES = dict(zip(
    'Cardinals Falcons Ravens Bills Panthers Bears Bengals Browns Cowboys Broncos Lions Packers Texans Colts Jaguars Chiefs Rams Chargers Raiders Dolphins Vikings Patriots Saints Giants Jets Eagles Steelers Seahawks 49ers Buccaneers Titans Commanders'.split(),
    'ARI ATL BAL BUF CAR CHI CIN CLE DAL DEN DET GB HOU IND JAX KC LAR LAC LV MIA MIN NE NO NYG NYJ PHI PIT SEA SF TB TEN WSH'.split()))
BATCH_SCHEMA = """
CREATE TABLE IF NOT EXISTS official_league_transaction_batches (
    sha256 TEXT PRIMARY KEY, observed_utc TEXT NOT NULL,
    since_date TEXT NOT NULL, through_date TEXT NOT NULL, manifest_json TEXT NOT NULL
);
"""


class LeaguePage(TableRows):
    def __init__(self):
        super().__init__()
        self.links = []
        self.link = None
        self.label = []
        self.text = []

    def handle_starttag(self, tag, attrs):
        super().handle_starttag(tag, attrs)
        if tag == 'a':
            self.link = dict(attrs).get('href')
            self.label = []

    def handle_data(self, data):
        super().handle_data(data)
        self.text.append(data)
        if self.link:
            self.label.append(data)

    def handle_endtag(self, tag):
        super().handle_endtag(tag)
        if tag == 'a' and self.link:
            self.links.append((self.link, ' '.join(' '.join(self.label).split())))
            self.link = None


def team_code(value):
    compact = re.sub(r'\s+', '', value).casefold()
    if compact in ('', '--', '-'):
        return None
    for nickname, code in NICKNAMES.items():
        n = nickname.casefold()
        if compact in (n, n+n):
            return code
    raise ValueError(f'unknown NFL transaction team: {value!r}')


def next_target(url, href):
    """The next-page URL with its cursor percent-encoded. A raw '=' in the cursor makes the site return page one again."""
    target = urljoin(url, href)
    p, current = urlsplit(target), urlsplit(url)
    query = urlencode(parse_qsl(p.query, keep_blank_values=True))
    if (p.scheme, p.netloc, p.path) != (current.scheme, current.netloc, current.path) or not parse_qs(query).get('after'):
        raise ValueError('invalid NFL transaction next-page link')
    return p._replace(query=query).geturl()


def parse_page(page, category, month, url):
    parser = LeaguePage()
    parser.feed(page)
    result = []
    header = False
    for row in parser.rows:
        if [x.casefold() for x in row] == HEADER:
            header = True
            continue
        if not header:
            continue
        if len(row) != 6 or not re.fullmatch(r'\d{1,2}/\d{1,2}', row[2]):
            raise ValueError('unexpected NFL transaction table row')
        day = datetime.strptime(f'{month[:4]}/{row[2]}', '%Y/%m/%d').date().isoformat()
        if not day.startswith(month) or not row[3] or not row[5]:
            raise ValueError('invalid NFL transaction row')
        origin, dest = team_code(row[0]), team_code(row[1])
        if not origin and not dest:
            raise ValueError('transaction has no team')
        result.append({'from': origin, 'to': dest, 'date': day, 'name': row[3],
                       'position': row[4], 'transaction': row[5], 'category': category})
    words = ' '.join(' '.join(parser.text).split()).casefold()
    empty = 'no transactions available' in words and 'no results' in words
    if not result and not empty:
        raise ValueError('NFL transaction table missing or empty without explicit no-results marker')
    candidates = set()
    for href, label in parser.links:
        if label.casefold() != 'next page':
            continue
        candidates.add(next_target(url, href))
    if len(candidates) > 1 or (empty and (result or candidates)):
        raise ValueError('ambiguous NFL transaction page')
    return result, next(iter(candidates), None)


def months_between(since, through):
    first, last = date.fromisoformat(since), date.fromisoformat(through)
    if first > last:
        raise ValueError('transaction interval reversed')
    current = first.replace(day=1)
    while current <= last:
        yield current.strftime('%Y-%m')
        current = date(current.year + (current.month == 12), current.month % 12 + 1, 1)


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'))


def collect(db, since, through, fetch, *, clock=None, max_pages=40):
    clock = clock or (lambda: datetime.now(timezone.utc))
    months = list(months_between(since, through))
    if len(months) > 2:
        raise ValueError('collect at most two months per transaction interval')
    uri = Path(db).resolve(strict=True).as_uri() + '?mode=rw'
    with closing(sqlite3.connect(uri, uri=True, timeout=30)) as con:
        con.executescript(SCHEMA + BATCH_SCHEMA)
        manifest = {'since': since, 'through': through, 'pages': []}
        for month in months:
            for category in CATEGORIES:
                url = f'{BASE}{category}/{month.replace("-", "/")}'
                seen_urls, seen_rows, last_day = set(), set(), None
                for page_no in range(1, max_pages+1):
                    if url in seen_urls:
                        raise ValueError('NFL transaction cursor loop')
                    seen_urls.add(url)
                    page = fetch.fetch_text(url, retry=False)
                    observed = clock()
                    if observed.tzinfo is None:
                        raise ValueError('observation time requires timezone')
                    stamp = observed.astimezone(timezone.utc).isoformat(timespec='microseconds')
                    rows, next_url = parse_page(page, category, month, url)
                    for row in rows:
                        key = canonical(row)
                        if key in seen_rows or (last_day and row['date'] > last_day):
                            raise ValueError('duplicate or out-of-order NFL transaction page')
                        seen_rows.add(key)
                        last_day = row['date']
                    raw = page.encode('utf-8')
                    sha = hashlib.sha256(raw).hexdigest()
                    with con:
                        con.execute('INSERT OR IGNORE INTO official_team_transaction_content VALUES (?,?)',
                                    (sha, gzip.compress(raw, mtime=0)))
                    manifest['pages'].append({'category': category, 'month': month, 'url': url,
                                              'observed_utc': stamp, 'sha256': sha, 'rows': len(rows)})
                    # Include the entire baseline date; do not stop on an equal-date boundary.
                    if not next_url or (rows and rows[-1]['date'] < since):
                        break
                    url = next_url
                else:
                    raise ValueError('NFL transaction pagination budget exhausted')
        stamp = max(p['observed_utc'] for p in manifest['pages'])
        if through > stamp[:10]:
            raise ValueError('transaction collection cannot certify a future date')
        encoded = canonical(manifest)
        sha = hashlib.sha256(encoded.encode()).hexdigest()
        with con:
            con.execute('INSERT OR IGNORE INTO official_league_transaction_batches VALUES (?,?,?,?,?)',
                        (sha, stamp, since, through, encoded))
        return {'sha256': sha, 'observed_utc': stamp, 'pages': len(manifest['pages']),
                'rows': sum(p['rows'] for p in manifest['pages']), 'complete': False}
