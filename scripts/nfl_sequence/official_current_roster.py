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
            'reserve/exempt': 'RES', 'reserve/retired': 'RET', 'exempt': 'EXE',
            # Observed on club pages 2026-12-01. A player on physically-unable-to-perform or designated-to-return
            # cannot play, so these are reserve, never active.
            'active/physically unable to perform': 'RES', 'reserve/physically unable to perform': 'RES',
            'reserve/injured; designated for return': 'RES', 'reserve/designated to return': 'RES',
            'reserve/suspended by club': 'RES', 'practice squad/injured': 'DEV', 'practice squad/international': 'DEV',
            'commissioner exempt': 'EXE'}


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


def resolve_identities(rows, con, club):
    """Resolve each page name through the stored identity spine, the same resolver props ingest uses: exact, normalized,
    folded, reviewed name_alias, then the publisher roster. A name the spine cannot place refuses the whole roster."""
    import _core
    club_db = nfl_team_codes.to_db(club)
    out, gaps, evidence_conflicts = [], [], []
    for row in rows:
        pid, confidence = _core._resolve_player_for_ingest(con, row['name'], club_db, 'nfl', source='official_current')
        stored = con.execute("SELECT nfl_gsis_id, team, league FROM players WHERE id=?", (pid,)).fetchone() if pid else None
        if stored is None or not stored['nfl_gsis_id']:
            gaps.append(row)
        elif stored['league'] != 'nfl' or (stored['team'] or '').upper() != club_db:
            # The official club page is the team evidence. A stored row that names another club or league is a conflict.
            evidence_conflicts.append(f"{row['name']} page {club_db} stored {stored['team']} {stored['league']}")
        else:
            out.append(dict(row, gsis_id=stored['nfl_gsis_id'], identity_basis=f'identity_spine:{confidence}'))
    if evidence_conflicts:
        raise ValueError('OFFICIAL_ROSTER_TEAM_EVIDENCE_CONFLICT: ' + '; '.join(evidence_conflicts))
    if gaps:
        raise ValueError('OFFICIAL_ROSTER_UNMATCHED: ' + '; '.join(r['name']+' '+r['status'] for r in gaps))
    if len({r['gsis_id'] for r in out}) != len(out):
        raise ValueError('OFFICIAL_ROSTER_DUPLICATE_GSIS')
    return sorted(out,key=lambda r:r['gsis_id'])


def capture(db, teams, week, sources, stamp, fetch, *, clock=None):
    clock = clock or (lambda: datetime.now(timezone.utc))
    # Read-write: a name the spine cannot place is written to the unresolved_players review queue, as props ingest does.
    con = sqlite3.connect(Path(db).resolve(strict=True).as_uri(), uri=True)
    con.row_factory = sqlite3.Row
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
        rows = resolve_identities(parse_roster(page), con, canonical)
        captures[team] = {'url':url,'fetched_utc':acquired,'path':str(path),
                          'sha256':hashlib.sha256(raw).hexdigest(),'players':rows}
        weekly.extend({'team':team,'week':week,'gsis_id':r['gsis_id'],'full_name':r['name'],
                       'position':r['position'],'status':r['status'],
                       'status_description_abbr':r['status_description']} for r in rows)
    con.close()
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
