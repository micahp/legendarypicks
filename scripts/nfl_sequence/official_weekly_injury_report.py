"""Read the NFL's published weekly game-status article with cutoff provenance."""
from __future__ import annotations

from datetime import datetime, timezone
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import urllib.request

import roster_preflight
from scripts import nfl_team_codes


TEAM_LABELS = {
    '49ERS': 'SF', 'BEARS': 'CHI', 'BENGALS': 'CIN', 'BILLS': 'BUF', 'BRONCOS': 'DEN',
    'BROWNS': 'CLE', 'BUCCANEERS': 'TB', 'BUCS': 'TB', 'CARDINALS': 'ARI', 'CHARGERS': 'LAC',
    'CHIEFS': 'KC', 'COLTS': 'IND', 'COMMANDERS': 'WSH', 'COWBOYS': 'DAL', 'DOLPHINS': 'MIA',
    'EAGLES': 'PHI', 'FALCONS': 'ATL', 'GIANTS': 'NYG', 'JAGUARS': 'JAX', 'JETS': 'NYJ',
    'LIONS': 'DET', 'PACKERS': 'GB', 'PANTHERS': 'CAR', 'PATRIOTS': 'NE', 'RAIDERS': 'LV',
    'RAMS': 'LAR', 'RAVENS': 'BAL', 'SAINTS': 'NO', 'SEAHAWKS': 'SEA', 'STEELERS': 'PIT',
    'TEXANS': 'HOU', 'TITANS': 'TEN', 'VIKINGS': 'MIN',
}
STATUS = {'OUT': 'Out', 'DOUBTFUL': 'Doubtful', 'QUESTIONABLE': 'Questionable'}


class _JSONLD(HTMLParser):
    def __init__(self):
        super().__init__()
        self._active = False
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag == 'script' and dict(attrs).get('type') == 'application/ld+json':
            self._active = True
            self.parts.append('')

    def handle_endtag(self, tag):
        if tag == 'script' and self._active:
            self._active = False

    def handle_data(self, data):
        if self._active:
            self.parts[-1] += data


def _parse_time(value, label):
    if not value:
        raise ValueError(f'OFFICIAL_INJURY_REPORT_{label}_MISSING')
    stamp = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if stamp.tzinfo is None:
        raise ValueError(f'OFFICIAL_INJURY_REPORT_{label}_TIMEZONE_MISSING')
    return stamp.astimezone(timezone.utc)


def _truncate_unclosed(value):
    """Cut a status line at its first unclosed '(' and report whether it did. The publisher sometimes leaves a note open,
    as in 'Colston Loveland (knee('. The name and status before the note are kept. A stray ')' is left for the splitter
    to refuse."""
    opened = []
    for index, char in enumerate(value):
        if char == '(':
            opened.append(index)
        elif char == ')':
            if not opened:
                return value, False
            opened.pop()
    if not opened:
        return value, False
    return value[:opened[0]].rstrip(), True


def _split_entries(value):
    entries, start, depth = [], 0, 0
    for index, char in enumerate(value):
        if char == '(':
            depth += 1
        elif char == ')':
            depth -= 1
            if depth < 0:
                raise ValueError('OFFICIAL_INJURY_REPORT_UNBALANCED_PARENS')
        elif char == ',' and depth == 0:
            entries.append(value[start:index].strip())
            start = index + 1
    if depth:
        raise ValueError('OFFICIAL_INJURY_REPORT_UNBALANCED_PARENS')
    entries.append(value[start:].strip())
    return [entry for entry in entries if entry]


def parse_document(document: str, season: int, week: int, cutoff):
    """Parse a captured NFL.com NewsArticle and refuse reports unavailable at cutoff."""
    parser = _JSONLD()
    parser.feed(document)
    articles = []
    for raw in parser.parts:
        try:
            article = json.loads(raw)
        except json.JSONDecodeError:
            continue
        if article.get('@type') == 'NewsArticle':
            articles.append(article)
    matching = [a for a in articles if re.search(
        rf'\bWeek\s+{week}\b', str(a.get('headline', '')), re.I)
        and re.search(rf'\bWeek\s+{week}\b.*\b{season}\b', str(a.get('articleBody', '')), re.I)]
    if len(matching) != 1:
        raise ValueError(f'OFFICIAL_INJURY_REPORT_ARTICLE_AMBIGUOUS: week {week} season {season}')
    article = matching[0]
    published = _parse_time(article.get('datePublished'), 'PUBLISHED_AT')
    available = _parse_time(article.get('dateModified') or article.get('datePublished'), 'AVAILABLE_AT')
    cutoff = cutoff if cutoff.tzinfo else cutoff.replace(tzinfo=timezone.utc)
    if available > cutoff or published > cutoff:
        raise ValueError('OFFICIAL_INJURY_REPORT_AFTER_CUTOFF')
    body = str(article.get('articleBody') or '')
    if not re.search(rf'\ball\s+\d+\s+games\s+in\s+Week\s+{week}\b', body, re.I):
        raise ValueError('OFFICIAL_INJURY_REPORT_NOT_COMPLETE_WEEKLY_ARTICLE')

    team = None
    teams, players, repairs = set(), [], []
    for line in body.splitlines():
        label = line.strip().rstrip(':').upper()
        if label in TEAM_LABELS:
            team = nfl_team_codes.to_db(TEAM_LABELS[label])
            teams.add(team)
            continue
        match = re.match(r'^(OUT|DOUBTFUL|QUESTIONABLE):\s*(.*)$', line.strip(), re.I)
        if not match or team is None:
            continue
        status = STATUS[match.group(1).upper()]
        value, repaired = _truncate_unclosed(match.group(2))
        if repaired:
            repairs.append(line.strip())  # kept in the output, so the publisher's malformed text stays visible
        for entry in _split_entries(value):
            entry = re.sub(r'\s*\([^)]*\)\s*$', '', entry).strip()
            entry = re.sub(r'^[A-Z]{1,5}\s+', '', entry).strip()
            if not entry:
                raise ValueError('OFFICIAL_INJURY_REPORT_PLAYER_NAME_EMPTY')
            players.append({'team': team, 'name': entry, 'report_status': status})
    if not teams:
        raise ValueError('OFFICIAL_INJURY_REPORT_HAS_NO_TEAM_SECTIONS')
    keys = [(p['team'], _name_key(p['name'])) for p in players]
    if len(keys) != len(set(keys)):
        raise ValueError('OFFICIAL_INJURY_REPORT_DUPLICATE_PLAYER_STATUS')
    return {'url': f'https://www.nfl.com/news/nfl-week-{week}-injury-report-{season}-season',
            'headline': article['headline'], 'published_utc': published.isoformat(),
            'available_utc': available.isoformat(), 'teams': sorted(teams), 'players': players,
            'source_repairs': repairs}


def _name_key(name):
    return re.sub(r'[^a-z0-9]', '', name.lower())


def fetch(season: int, week: int, cutoff, output_path):
    url = f'https://www.nfl.com/news/nfl-week-{week}-injury-report-{season}-season'
    request = urllib.request.Request(url, headers={'User-Agent': 'LegendaryPicks/1.0'})
    with urllib.request.urlopen(request, timeout=30) as response:
        document = response.read().decode('utf-8')
    path = Path(output_path)
    path.write_text(document, encoding='utf-8')
    import hashlib
    digest = hashlib.sha256(document.encode('utf-8')).hexdigest()
    parsed = parse_document(document, season, week, cutoff)
    parsed.update({'path': str(path), 'sha256': digest})
    return parsed


def apply(snapshot, report):
    """Resolve official player names only against the matchup's stable-ID roster, then make the report authoritative."""
    snap = roster_preflight.unwrap(snapshot)
    target_teams = set()
    for side in ('away', 'home'):
        team = nfl_team_codes.to_db(snap['rosters'][side]['team'])
        target_teams.add(team)
        if team not in report['teams']:
            raise ValueError(f'OFFICIAL_INJURY_REPORT_TEAM_MISSING: {team}')
    resolved = []
    for entry in report['players']:
        if entry['team'] not in target_teams:
            continue
        roster = next(snap['rosters'][s] for s in ('away', 'home')
                      if nfl_team_codes.to_db(snap['rosters'][s]['team']) == entry['team'])
        members = roster.get('membership', {}).get('players', [])
        matches = [m for m in members if _name_key(m.get('name') or '') == _name_key(entry['name'])]
        if len(matches) != 1:
            raise ValueError(f"OFFICIAL_INJURY_REPORT_IDENTITY_UNRESOLVED: {entry['team']} {entry['name']}")
        resolved.append({'gsis_id': matches[0]['gsis_id'], 'team': entry['team'],
                         'report_status': entry['report_status'], 'source': 'official_nfl_weekly_report',
                         'published_utc': report['published_utc'], 'source_url': report['url']})
    side_reports = [snap['rosters'][side].setdefault('injury_report', {}) for side in ('away', 'home')]
    comparable = [{k: ([p for p in v if p.get('source') != roster_preflight.EXCLUSION_SOURCE]
                       if k == 'players' else v)
                   for k, v in value.items() if k != 'roster_exclusions_added'} for value in side_reports]
    if comparable[0] != comparable[1]:
        raise ValueError('INJURY_REPORT_SNAPSHOT_SIDES_DISAGREE')
    injury_reports = list({id(value): value for value in side_reports}.values())
    # A complete official game-week report supersedes game-specific RotoWire statuses for these teams.
    for injury in injury_reports:
        injury['players'] = [p for p in injury.get('players', [])
                             if (p.get('source') == roster_preflight.EXCLUSION_SOURCE
                                 or not (p.get('team') and nfl_team_codes.to_db(p['team']) in target_teams
                                         and p.get('rotowire_status') in ('OUT', 'DOUBTFUL', 'QUESTIONABLE', 'INACTIVE')))]
        injury['players'].extend(resolved)
        injury['listed'] = len(injury['players'])
        injury['unscoped_inactives'] = [p for p in injury.get('unscoped_inactives', [])
                                        if nfl_team_codes.to_db(p['team']) not in target_teams]
        injury['official_complete_teams'] = sorted(set(injury.get('official_complete_teams', [])) | target_teams)
        injury['official_weekly_report'] = {k: report[k] for k in ('url', 'headline', 'published_utc', 'available_utc', 'sha256')
                                            if k in report}
        injury['source_available_utc'] = report['available_utc']
    return snapshot
