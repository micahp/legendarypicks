"""Capture direct official club roster membership, independent of transaction feeds.

The website is evidence of listed membership at actual observation, not
game-day eligibility or historical publication time. Strict regular-season
table checks and unique identities deliberately refuse ambiguous pages.
"""
from collections import Counter
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import sqlite3

from official_team_transactions import TableRows
from ingest_team_injury_articles import TEAM_SITES
import transaction_replay as tr
from scripts import nfl_team_codes

HEADER = ('player', '#', 'pos', 'ht', 'wt', 'age', 'exp', 'college')
SECTIONS = {'active': 'ACT', 'practice squad': 'DEV', 'reserve/injured': 'RES',
            'reserve/pup': 'RES', 'reserve/nfi': 'RES', 'reserve/non-football injury': 'RES',
            'reserve/non-football illness': 'RES', 'reserve/suspended': 'RES',
            'reserve/exempt': 'RES', 'reserve/retired': 'RET', 'exempt': 'EXE'}


class RosterTables(TableRows):
    def __init__(self):
        super().__init__()
        self.heading = None
        self.heading_tag = None
        self.parts = []
        self.tables = []
        self.table = None

    def handle_starttag(self, tag, attrs):
        if tag in ('h2','h3','h4','h5','h6','caption'):
            self.heading_tag, self.parts = tag, []
        if tag == 'table':
            self.rows = []
            self.table = {'section': self.heading}
        super().handle_starttag(tag, attrs)

    def handle_data(self, data):
        if self.heading_tag:
            self.parts.append(data)
        super().handle_data(data)

    def handle_endtag(self, tag):
        super().handle_endtag(tag)
        if tag == self.heading_tag:
            heading = ' '.join(''.join(self.parts).split()).casefold()
            if tag == 'caption' and self.table is not None:
                self.table['section'] = heading
            else:
                self.heading = heading
            self.heading_tag = None
        if tag == 'table' and self.table is not None:
            self.tables.append((self.table['section'], self.rows))
            self.table = None


def parse_roster(page):
    parser = RosterTables()
    parser.feed(page)
    result, sections = [], set()
    for section, rows in parser.tables:
        if not rows or tuple(x.casefold() for x in rows[0]) != HEADER:
            continue
        if section not in SECTIONS or section in sections:
            raise ValueError(f'OFFICIAL_ROSTER_UNKNOWN_OR_DUPLICATE_SECTION {section!r}')
        sections.add(section)
        for row in rows[1:]:
            if len(row) != len(HEADER) or not row[0] or not row[2]:
                raise ValueError(f'OFFICIAL_ROSTER_INVALID_ROW {row!r}')
            result.append({'name': row[0], 'position': row[2], 'jersey': row[1],
                           'status': SECTIONS[section], 'status_description': section})
    counts = Counter(r['status'] for r in result)
    # In-season conservative guard: no silent partial active table.
    # A legitimate short roster needs explicit investigation, not a guessed fill.
    if 'active' not in sections or 'practice squad' not in sections or not 45 <= counts['ACT'] <= 55 or not 1 <= counts['DEV'] <= 17:
        raise ValueError(f'OFFICIAL_ROSTER_SECTION_OR_COUNT_INVALID {dict(counts)}')
    keys = [tr.name_key(r['name']) for r in result]
    if len(keys) != len(set(keys)):
        raise ValueError('OFFICIAL_ROSTER_DUPLICATE_NAME')
    return result


def identities(db):
    result = {}
    with closing(sqlite3.connect(Path(db).resolve(strict=True).as_uri()+'?mode=ro', uri=True)) as con:
        for name, gsis in con.execute("SELECT name,nfl_gsis_id FROM players WHERE league='nfl' AND nfl_gsis_id IS NOT NULL"):
            if name and gsis:
                result.setdefault(tr.name_key(name), set()).add(gsis)
    return result


def resolve_identities(rows, crosswalk):
    out, gaps = [], []
    for row in rows:
        ids = crosswalk.get(tr.name_key(row['name']), set())
        if len(ids) != 1:
            gaps.append(row)
        else:
            out.append(dict(row, gsis_id=next(iter(ids)), identity_basis='unique_exact_name_to_gsis'))
    if gaps:
        raise ValueError('OFFICIAL_ROSTER_UNMATCHED: ' + '; '.join(r['name']+' '+r['status'] for r in gaps))
    if len({r['gsis_id'] for r in out}) != len(out):
        raise ValueError('OFFICIAL_ROSTER_DUPLICATE_GSIS')
    return sorted(out,key=lambda r:r['gsis_id'])


def capture(db, teams, week, sources, stamp, fetch, *, clock=None):
    clock = clock or (lambda: datetime.now(timezone.utc))
    crosswalk = identities(db)
    captures, weekly = {}, []
    for team in teams:
        canonical = nfl_team_codes.to_db(team)
        url = TEAM_SITES[canonical] + '/team/players-roster/'
        page = fetch.fetch_text(url, retry=False)
        observed = clock()
        if observed.tzinfo is None:
            raise ValueError('OFFICIAL_ROSTER_OBSERVATION_REQUIRES_TIMEZONE')
        acquired = observed.astimezone(timezone.utc).isoformat()
        raw = page.encode('utf-8')
        path = Path(sources) / f'official_roster_{canonical}.{stamp:%Y%m%dT%H%M%SZ}.html'
        with path.open('xb') as f:
            f.write(raw)
        # Save rejected raw evidence too.
        rows = resolve_identities(parse_roster(page),crosswalk)
        captures[team] = {'url':url,'fetched_utc':acquired,'path':str(path),
                          'sha256':hashlib.sha256(raw).hexdigest(),'players':rows}
        weekly.extend({'team':team,'week':week,'gsis_id':r['gsis_id'],'full_name':r['name'],
                       'position':r['position'],'status':r['status'],
                       'status_description_abbr':r['status_description']} for r in rows)
    return weekly,captures


def attach(snapshot, captures, cutoff):
    """Check stored bytes and acquisition, then use the existing membership shape."""
    end = tr.utc(cutoff)
    for side in ('away','home'):
        roster = snapshot['rosters'][side]
        team = nfl_team_codes.to_nflverse(roster['team'])
        item = captures[team]
        if tr.utc(item['fetched_utc']) > end:
            raise ValueError('OFFICIAL_ROSTER_AFTER_CUTOFF '+team)
        raw = Path(item['path']).read_bytes()
        if hashlib.sha256(raw).hexdigest() != item['sha256']:
            raise ValueError('OFFICIAL_ROSTER_HASH_MISMATCH '+team)
        parsed = parse_roster(raw.decode('utf-8'))
        keys = lambda rows: sorted((r['name'],r['status'],r['position'],r['jersey']) for r in rows)
        if keys(parsed) != keys(item['players']):
            raise ValueError('OFFICIAL_ROSTER_CAPTURE_ROW_MISMATCH '+team)
        roster['membership'] = {'source':item['url'],'fetched_utc':item['fetched_utc'],'sha256':item['sha256'],
                                'week':int(snapshot['schedule']['week']),'players':item['players'],
                                'source_kind':'official_current_roster','not_in_players_table':[]}
    # A direct current roster is not a historical or game-day roster.
    # Until actual live parser/identity acceptance, leave the forecast gate explicit.
    snapshot['evaluation']['verified'] = False
    snapshot['evaluation']['class'] = 'official_current_roster_research'
    snapshot['evaluation'].setdefault('unverified_inputs',[]).append(
        'official current roster capture requires live parser and membership acceptance')
    return snapshot
