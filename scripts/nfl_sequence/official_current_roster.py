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
            'reserve/suspended by club': 'RES', 'practice squad/injured': 'DEV_INJ', 'practice squad/international': 'DEV',
            # Waived with no recall: off the club, so not on the roster for any game.
            'waivers/no recall': 'CUT',
            # Traded away, observed on the MIN page 2026-12-20 (Josh Ross): off the club, so not on the roster for any game.
            'trd': 'TRD',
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
    if 'active' not in sections or 'practice squad' not in sections or not 45 <= counts['ACT'] <= 55 or not 1 <= counts['DEV'] <= 22:
        # The rule is 16 practice squad plus up to 2 international players; injured practice squad players are DEV_INJ.
        # A club page can list one or two extra while a signing and its matching release are both shown
        # (BAL 2026-12-20 listed 19). Practice squad players do not play unless elevated, so a small
        # overage must not refuse the game. The cap of 22 still catches a wrong table.
        raise ValueError(f'OFFICIAL_ROSTER_SECTION_OR_COUNT_INVALID {dict(counts)}')
    keys = [tr.name_key(r['name']) for r in result]
    if len(keys) != len(set(keys)):
        raise ValueError('OFFICIAL_ROSTER_DUPLICATE_NAME')
    return result


SUFFIXES = {'jr', 'sr', 'ii', 'iii', 'iv', 'v'}


def _name_only(name):
    """Name for same-person comparison: case, spacing and a trailing generational suffix ignored."""
    words = tr.name_key(name).replace('.', '').split()
    if len(words) > 1 and words[-1] in SUFFIXES:
        words = words[:-1]
    return ' '.join(words)


# The club page and our players table use different position words (K and PK, OL and OT). Positions are compared by group.
POSITION_GROUP = {
    'K': 'kicker', 'PK': 'kicker', 'P': 'punter', 'LS': 'long_snapper',
    'QB': 'quarterback', 'RB': 'back', 'FB': 'back', 'HB': 'back', 'WR': 'receiver', 'TE': 'tight_end',
    'OL': 'offensive_line', 'OT': 'offensive_line', 'OG': 'offensive_line', 'G': 'offensive_line',
    'C': 'offensive_line', 'T': 'offensive_line',
    'DL': 'defensive_line', 'DE': 'defensive_line', 'DT': 'defensive_line', 'NT': 'defensive_line', 'EDGE': 'defensive_line',
    'LB': 'linebacker', 'ILB': 'linebacker', 'OLB': 'linebacker', 'MLB': 'linebacker',
    'DB': 'defensive_back', 'CB': 'defensive_back', 'S': 'defensive_back', 'FS': 'defensive_back', 'SS': 'defensive_back',
    'SAF': 'defensive_back',
}


def _group(position):
    return POSITION_GROUP.get((position or '').strip().upper())


def _groups(position):
    """Every position group a club page lists. The page writes combined positions such as 'C/G' and 'T/G'."""
    parts = [p.strip().upper() for p in (position or '').split('/') if p.strip()]
    return {g for g in (POSITION_GROUP.get(p) for p in parts) if g}


def _position_ok(stored, page):
    """The stored position must have a known group, and the page must list that group."""
    stored_group = _group(stored)
    return stored_group is not None and stored_group in _groups(page)


def _same_name_same_position(con, name, page_position, club_db, *, include_missing_nfl_id=False):
    """The single stored NFL player with this name and position group; a club match breaks a tie between two of them."""
    key = _name_only(name)
    id_clause = '' if include_missing_nfl_id else ' AND nfl_gsis_id IS NOT NULL'
    candidates = [r for r in con.execute(
        "SELECT id, name, nfl_gsis_id, team, position FROM players "
        "WHERE league='nfl'" + id_clause)
        if _name_only(r['name']) == key and _position_ok(r['position'], page_position)
        and (r['position'] or '').strip()]
    if len(candidates) > 1:
        candidates = [r for r in candidates if (r['team'] or '').upper() == club_db]
    return candidates[0] if len(candidates) == 1 else None


def register_gsis(register, club_db, name, page_position):
    """The one nflverse register GSIS id this club page player can be, or None.

    The register lists each player's legal and common first names and football name. A page name matches when its
    first name equals one of them or is a prefix of one (Chris/Christian, Josh/Joshua), the last name is equal, the
    register team is this club and the position groups overlap. Exactly one candidate is required. A nickname that
    is not a prefix (Mike/Michael) is not matched here, so it stays unresolved.
    """
    if register is None:
        return None
    parts = [p for p in name.replace('.', '').split() if p]
    if len(parts) > 2 and parts[-1].casefold() in ('jr', 'sr', 'ii', 'iii', 'iv'):
        parts = parts[:-1]
    if len(parts) < 2:
        return None
    def _plain(text):
        return _plain_name(text)
    first = _plain(parts[0])
    last_names = {_plain(parts[-1]), _plain(' '.join(parts[1:]))}  # "Jesus" and "De Jesus" both name the last name
    for group in load_last_name_groups():
        if last_names & group:
            last_names |= group
    # Positions differ between sources (a player is DE on one page and LB in another), so the register match does
    # not test position. Club, last name, first name and a single GSIS decide it.
    hits = set()
    register_club = nfl_team_codes.to_nflverse(club_db)
    for row in register[register['latest_team'] == register_club].itertuples():
        if not (_last_name_parts(row.last_name) & last_names):
            continue
        firsts = [_plain(v) for v in (row.first_name, getattr(row, 'common_first_name', None),
                                      getattr(row, 'football_name', None)) if isinstance(v, str)]
        if not any(same_first_name(first, f) for f in firsts):
            continue
        hits.add(row.gsis_id)
    return hits.pop() if len(hits) == 1 else None


OVERRIDES_PATH = Path(__file__).resolve().parent / 'data' / 'official_identity_overrides.json'


CROSSWALK_PATH = Path(__file__).resolve().parent / 'data' / 'nickname_crosswalk.json'


def load_last_name_groups(path=CROSSWALK_PATH):
    """Groups of last-name variants (Beard and Beard-Aigret), each a set of plain lowercase names."""
    import json
    return [frozenset(_plain_name(n) for n in g) for g in json.loads(Path(path).read_text()).get('last_name_groups', [])]


def _plain_name(text):
    import unicodedata
    folded = unicodedata.normalize('NFKD', str(text)).encode('ascii', 'ignore').decode()
    return folded.replace('.', '').replace("'", '').casefold()


def _last_name_parts(text):
    """A last name and each of its hyphen or space parts: 'Beard-Aigret' gives Beard-Aigret, Beard and Aigret."""
    plain = _plain_name(text)
    return {plain} | {part for part in plain.replace('-', ' ').split() if part}


def load_first_name_groups(path=CROSSWALK_PATH):
    """Nickname groups: every first name in a group names the same person as the others."""
    import json
    groups = {}
    for group in json.loads(Path(path).read_text())['groups']:
        names = frozenset(name.casefold() for name in group)
        for name in names:
            groups.setdefault(name, set()).update(names)
    return groups


_NICKNAMES = None


def same_first_name(page_first, reg_first):
    """True when two first names are equal, a prefix of each other, or in the same nickname group."""
    global _NICKNAMES
    if _NICKNAMES is None:
        _NICKNAMES = load_first_name_groups()
    a = str(page_first).replace('.', '').replace("'", '').casefold()
    b = str(reg_first).replace('.', '').replace("'", '').casefold()
    if not a or not b:
        return False
    if a == b or (min(len(a), len(b)) >= 3 and (a.startswith(b) or b.startswith(a))):
        return True
    return b in _NICKNAMES.get(a, set())


def load_overrides(path=OVERRIDES_PATH):
    """Owner-confirmed (club, page name) -> GSIS identities. Read once per capture."""
    import json
    data = json.loads(Path(path).read_text())
    return {(o['club'], o['page_name']): o['gsis_id'] for o in data['overrides']}


def register_confirms(register, gsis, club_db, name):
    """True when the register lists this GSIS for this club with a matching last name and a matching first name."""
    if register is None or not gsis:
        return False
    parts = [p for p in name.replace('.', '').split() if p]
    if len(parts) > 2 and parts[-1].casefold() in ('jr', 'sr', 'ii', 'iii', 'iv'):
        parts = parts[:-1]
    if len(parts) < 2:
        return False
    last_names = {_plain_name(parts[-1]), _plain_name(' '.join(parts[1:]))}
    for group in load_last_name_groups():
        if last_names & group:
            last_names |= group
    register_club = nfl_team_codes.to_nflverse(club_db)
    for row in register[register['gsis_id'] == gsis].itertuples():
        if not (_last_name_parts(row.last_name) & last_names):
            continue
        firsts = [_plain_name(v) for v in (row.first_name, getattr(row, 'common_first_name', None),
                                          getattr(row, 'football_name', None)) if isinstance(v, str)]
        if any(same_first_name(parts[0], f) for f in firsts):
            return True
    return False


def resolve_identities(rows, con, club, register=None, overrides=None):
    """Resolve each page row to one NFL GSIS id.

    The identity spine resolves the name first, as props ingest does. A spine answer is used only when its stored
    position agrees with the page. Otherwise the stored NFL player with the same name and the page's position is used.
    Membership comes from the official club page, so a stored club that differs is recorded, not refused: stale
    affiliation is what the page corrects. A name and position that match no single stored player refuse the roster.
    """
    import _core
    club_db = nfl_team_codes.to_db(club)
    out, gaps = [], []
    for row in rows:
        page_position = (row.get('position') or '').strip().upper()
        pid, confidence = _core._resolve_player_for_ingest(con, row['name'], club_db, 'nfl', source='official_current')
        stored = con.execute("SELECT id, nfl_gsis_id, team, league, position FROM players WHERE id=?", (pid,)).fetchone() if pid else None
        override = (overrides or {}).get((club_db, row['name']))
        if override and stored is not None and stored['nfl_gsis_id'] != override:
            stored = None  # an owner-confirmed GSIS wins over a name match to a different player (BAL Webb Jr. 2026-12-20)
        if stored is not None and stored['league'] == 'nfl' and stored['nfl_gsis_id'] and _position_ok(stored['position'], page_position):
            chosen, basis = stored, f'identity_spine:{confidence}'
            if (overrides or {}).get((club_db, row['name'])) == stored['nfl_gsis_id']:
                basis = 'owner_confirmed_override'  # the owner confirmed this exact name-to-GSIS pair
            elif register_confirms(register, stored['nfl_gsis_id'], club_db, row['name']):
                basis = 'spine_confirmed_by_register'
        else:
            # The club page carries no player ID. First try the nflverse register: a unique register player whose GSIS
            # is already a stored NFL row. Then name and position together. A miss is a gap, never a club-only match.
            confirmed = (overrides or {}).get((club_db, row['name']))
            gsis = confirmed or register_gsis(register, club_db, row['name'], page_position)
            by_gsis = con.execute("SELECT id, nfl_gsis_id, team, league, position FROM players "
                                  "WHERE league='nfl' AND nfl_gsis_id=?", (gsis,)).fetchone() if gsis else None
            if by_gsis is not None:
                chosen, basis = by_gsis, ('owner_confirmed_override' if confirmed else 'nflverse_register')
            else:
                # Some current nflverse rows use a stable non-GSIS NFL key (for example
                # HEN032810). Bind that key to an exact name/position spine row only when
                # the unique club/register match already established the identity.
                register_spine = (_same_name_same_position(
                    con, row['name'], page_position, club_db, include_missing_nfl_id=True)
                    if gsis else None)
                if register_spine is not None and not register_spine['nfl_gsis_id']:
                    chosen, basis = register_spine, 'nflverse_register_spine_name'
                else:
                    chosen = _same_name_same_position(con, row['name'], page_position, club_db)
                    basis = 'name_and_position'
        if chosen is None:
            gaps.append(row)
            continue
        identity_id = chosen['nfl_gsis_id']
        if identity_id is None and basis == 'nflverse_register_spine_name':
            identity_id = gsis
        out.append(dict(row, gsis_id=identity_id, identity_basis=basis,
                        stored_team=chosen['team'], stored_position=chosen['position'], page_club=club_db))
    if gaps:
        raise ValueError('OFFICIAL_ROSTER_UNMATCHED: ' + '; '.join(r['name']+' '+r['status'] for r in gaps))
    if len({r['gsis_id'] for r in out}) != len(out):
        raise ValueError('OFFICIAL_ROSTER_DUPLICATE_GSIS')
    return sorted(out,key=lambda r:r['gsis_id'])


def capture(db, teams, week, sources, stamp, fetch, *, clock=None, register=None, overrides=None):
    clock = clock or (lambda: datetime.now(timezone.utc))
    overrides = load_overrides() if overrides is None else overrides
    # Read-write: a name the spine cannot place is written to the unresolved_players review queue, as props ingest does.
    con = sqlite3.connect(Path(db).resolve(strict=True).as_uri(), uri=True)
    con.row_factory = sqlite3.Row
    captures, weekly = {}, []
    for team in teams:
        canonical = nfl_team_codes.to_db(team)
        url = TEAM_SITES[canonical] + '/team/players-roster/'
        try:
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
            rows = resolve_identities(parse_roster(page), con, canonical, register=register,
                                      overrides=overrides)
        except Exception as exc:
            # One club's failure is that club's problem. Every matchup that needs this club is refused by name;
            # matchups that do not need it still build. Shared inputs (database, depth, schedule) are not here.
            captures[team] = {'url': url, 'error': f'{type(exc).__name__}: {exc}'}
            continue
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
        item = captures.get(team)
        if item is None:
            raise ValueError(f'TEAM_ROSTER_NOT_CAPTURED {team}')
        if 'error' in item:
            raise ValueError(f"TEAM_ROSTER_REFUSED {team}: {item['error']}")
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
    # Raw club HTML proves membership, not the GSIS mapping. Verified bindings: an owner-confirmed override, a
    # unique nflverse-register GSIS, a spine match (our verified identity spine), and a spine match the register
    # confirms. Name-and-position matches stay unverified.
    accepted = {'owner_confirmed_override', 'nflverse_register', 'nflverse_register_spine_name',
                'spine_confirmed_by_register', 'identity_spine:high'}
    reasons = []
    for side in ('away', 'home'):
        for player in snapshot['rosters'][side]['membership']['players']:
            if player.get('identity_basis') not in accepted:
                reasons.append(f"{side} {player['name']}: identity basis {player.get('identity_basis')!r}")
    snapshot['evaluation']['official_current_evidence'] = {
        'captures': {side: snapshot['rosters'][side]['membership']['sha256'] for side in ('away', 'home')},
        'accepted_identity_bases': sorted(accepted), 'unaccepted_identities': len(reasons)}
    if reasons:
        snapshot['evaluation']['verified'] = False
        if snapshot['evaluation'].get('class') != 'post_kickoff_finalized':  # a finalized class is already unverified
            snapshot['evaluation']['class'] = 'official_current_roster_research'
        snapshot['evaluation'].setdefault('unverified_inputs', []).extend(reasons)
    return snapshot
