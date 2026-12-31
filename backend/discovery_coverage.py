"""Read-only onboarding supply audit. See docs/how-to/discovery-coverage.md."""
import argparse
from collections import Counter, defaultdict
from contextlib import closing
from datetime import datetime, timezone, timedelta
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import time
import unicodedata
from urllib.parse import urlsplit

import team_codes

ROOT = Path(__file__).resolve().parents[1]
BIO = ('hometown', 'home_town', 'birth_city', 'birthplace', 'birth_place',
       'high_school', 'highschool', 'college', 'university', 'college_name')
# Explicit local search probes. A city mention is not evidence of a player's origins.
PLACES = ('Alief', 'Elsik', 'Houston', 'Austin', 'Las Vegas', 'Dallas',
          'Chicago', 'Miami', 'Vancouver', 'Boulder', 'Vanguards', 'PWHL')


def norm(x):
    s = unicodedata.normalize('NFKD', str(x or '').casefold())
    return ' '.join(re.findall(r'[^\W_]+', ''.join(c for c in s if not unicodedata.combining(c))))


def date(s):
    d = datetime.fromisoformat(s.replace('Z', '+00:00'))
    return (d if d.tzinfo else d.replace(tzinfo=timezone.utc)).astimezone(timezone.utc)


def load(path):
    return json.loads((ROOT / path).read_text(encoding='utf8'))


def phrases(text, index):
    words = text.split()
    for i, w in enumerate(words):
        for phrase, key in index.get(w, ()):
            if words[i:i+len(phrase)] == phrase:
                yield key


def add(index, phrase, key):
    words = norm(phrase).split()
    if words:
        index[words[0]].append((words, key))


def team_names():
    names = {}
    for league, teams in load('docs/espn-team-codes-2026-07-27.json').items():
        for code, name in teams.items():
            names[league, team_codes.key_code(league, code)] = name
    return names


def audit(db, end, days, pause=0, since=None):
    start = since or end - timedelta(days=days)
    if start >= end:
        raise ValueError('Start must precede cutoff')
    initial = db.execute('PRAGMA data_version').fetchone()[0]
    tables = {t for t, in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}

    def columns(t):
        return {r[1] for r in db.execute('PRAGMA table_info("' + t.replace('"','""') + '")')}

    for table, required in [('players', 'id name league team'),
                            ('news_items', 'id league headline url source published first_seen')]:
        missing = set(required.split()) - columns(table)
        if missing:
            raise ValueError(f'{table} missing {sorted(missing)}')
    fields = [k for k in BIO if k in columns('players')]
    report = dict(cutoff=end.isoformat(), recent_start=start.isoformat(),
                  player_fields={k: 0 if k in fields else None for k in BIO},
                  possible_other_sources={})
    for t in sorted(tables):
        if re.search(r'athlete|player|roster|school|college|bio', t, re.I):
            cols = sorted(c for c in columns(t) if re.search(
                r'city|birth|school|college|university|hometown|season|bio|alma_mater', c, re.I))
            if cols:
                report['possible_other_sources'][t] = cols
    report['data_version_before'] = initial
    last = db.execute('SELECT max(id) FROM news_items').fetchone()[0]
    if last is None:
        raise ValueError('Empty news_items')
    codes = team_names()

    def team(lg, value):
        if not value:
            return ''
        try:
            return codes.get((lg, team_codes.normalize(lg, value)), value)
        except team_codes.UnknownTeamCode:
            return value

    schools = load('mobile/schools.json')
    college = {norm(v[1]): k for k, v in load('mobile/collegeTeams.json').items() if v[1]}
    app = defaultdict(list)
    for aid, name, lg, tm, sid in load('mobile/athletes.json'):
        app[lg, norm(name), norm(tm)].append((aid, str(sid)))
    rosters = {'roster_snapshots', 'roster_memberships'} <= tables
    report['published_rosters'] = []
    current, seasons = {}, defaultdict(set)
    if rosters:
        for lg, season, stamp in db.execute(
                "SELECT league, season, published_at FROM roster_snapshots WHERE status='published'"):
            report['published_rosters'].append([lg, season, stamp])
        for pid, lg, tm, season, status, name, rs in db.execute("""
            SELECT m.player_id,s.league,m.team,s.season,s.status,m.display_name,m.roster_status
            FROM roster_memberships m JOIN roster_snapshots s ON s.id=m.snapshot_id
            WHERE s.status='published' OR s.league='ncaaf'"""):
            if status == 'published':
                current[pid] = (lg, norm(name), team(lg, tm), rs)
            if lg == 'ncaaf':
                seasons[pid].add((norm(name), team(lg, tm), season))
    else:
        report['roster_gap'] = 'No complete roster table pair'
    population = defaultdict(Counter)
    people, identities = {}, defaultdict(list)
    by_school, by_team = defaultdict(set), defaultdict(set)
    by_bio = defaultdict(set)
    sql = 'SELECT ' + ','.join(['id','league','name','team'] + fields) + ' FROM players ORDER BY id'
    for pid, lg, name, raw, *values in db.execute(sql):
        lg = lg.lower()
        stats = population[lg]
        stats['rows'] += 1
        full = norm(name)
        tm = team(lg, raw)
        origin = 'players.team'
        if pid in current:
            league, display, published_team, status = current[pid]
            if (league, display) == (lg, full):
                tm, origin = published_team, 'published roster/' + status
                stats['published_name_matches'] += 1
            else:
                stats['roster_identity_conflict'] += 1
                tm, origin = '', 'conflict'
        people[pid] = dict(id=pid, league=lg, name=name, team=tm, team_source=origin)
        identities[lg, full].append(pid)
        if tm:
            by_team[lg, tm].add(pid)
        for field, value in zip(fields, values):
            if norm(value) not in ('', 'unknown', 'none', 'null', 'n a'):
                report['player_fields'][field] += 1
                for place in PLACES:
                    if ' '+norm(place)+' ' in ' '+norm(value)+' ':
                        by_bio[field, place, lg].add(pid)
    if not people:
        raise ValueError('Empty players')
    full_index, surname, team_index = defaultdict(list), defaultdict(list), defaultdict(list)
    # Include even ambiguous names in collision checks. Dropping them would
    # make another player on the same team appear uniquely identifiable.
    eligible = set()
    for pid, person in people.items():
        parts = norm(person['name']).split()
        if parts and person['team']:
            surname[person['league'], norm(person['team']), parts[-1]].append(pid)
    for (lg, full), ids in identities.items():
        if len(ids) != 1 or len(full.split()) < 2:
            population[lg]['ambiguous_or_short'] += len(ids)
            continue
        pid = ids[0]
        p = people[pid]
        tm = p['team']
        add(full_index, full, pid)
        eligible.add(pid)
        links = app.get((lg, full, norm(tm)), [])
        if tm and len(links) == 1 and links[0][1] in schools:
            aid, sid = links[0]
            basis = 'id_and_context' if aid == pid else 'candidate_only'
            p['directory_id'] = aid
            p['directory_basis'] = basis
            stats[basis] += 1
            by_school[sid, lg, 'directory'].add(pid)
            population[lg]['directory_school'] += 1
        if lg == 'ncaaf':
            for display, school_team, year in sorted(seasons[pid]):
                sid = college.get(norm(school_team))
                if display == full and sid in schools:
                    by_school[sid, lg, str(year)].add(pid)
    for lg, tm in {(lg, tm) for (lg, _), tm in codes.items()}:
        if len(norm(tm).split()) > 1:
            add(team_index, tm, (lg, tm))
    aliases = defaultdict(set)
    for (lg, _), tm in codes.items():
        if lg in ('nba', 'nfl', 'nhl', 'mlb') and len(norm(tm).split()) > 1:
            aliases[lg, norm(tm).split()[-1]].add(tm)
    for (lg, word), teams in sorted(aliases.items()):
        if len(teams) == 1 and len(word) >= 4:
            add(team_index, word, (lg, next(iter(teams))))
    # Store only bounded, reviewable samples. Count distinct normalized headlines per league.
    counts, samples = defaultdict(Counter), defaultdict(dict)
    unique, totals, matched = set(), Counter(), defaultdict(set)
    probes = defaultdict(list)
    for place in PLACES:
        add(probes, place, place)

    def record(key, item):
        window = item['window']
        counts[key][window] += 1
        bucket = samples[key].setdefault(window, [])
        bucket.append(item)
        bucket.sort(key=lambda x: (x['published'], x['id']), reverse=True)
        del bucket[3:]

    cursor = -1
    while cursor < last:
        rows = db.execute("""SELECT id,league,headline,source,url,published,first_seen
                              FROM news_items WHERE id>? AND id<=? ORDER BY id LIMIT 1000""",
                          (cursor, last)).fetchall()
        if not rows:
            break
        for cursor, lg, title, source, url, published, first_seen in rows:
            totals['rows'] += 1
            try:
                pub, seen = date(published), date(first_seen)
                link = urlsplit(url)
            except (ValueError, TypeError, AttributeError, OverflowError):
                totals['invalid_date_or_link'] += 1
                continue
            if max(pub, seen) > end:
                totals['after_cutoff'] += 1
                continue
            lg, h = lg.lower(), norm(title)
            if not h or link.scheme not in ('https','http') or not link.hostname or link.username:
                totals['invalid_title_or_url'] += 1
                continue
            key = (lg, hashlib.sha256(h.encode()).digest())
            if key in unique:
                totals['duplicates'] += 1
                continue
            unique.add(key)
            window = 'recent' if pub >= start else 'archive'
            stats = population[lg]
            stats[window] += 1
            totals[window] += 1
            item = dict(id=cursor, league=lg, headline=title[:350], source=source,
                        published=pub.isoformat(), window=window, url=url)
            for place in sorted(set(phrases(h, probes))):
                record(('mention', place, lg), item)
            teams = {tm for league, tm in phrases(h, team_index) if league == lg}
            exact = {pid for pid in phrases(h, full_index) if people[pid]['league'] == lg}
            extra = set()
            for tm in sorted(teams):
                record(('market', tm, lg), item)
                for word in set(h.split()):
                    ids = surname.get((lg, norm(tm), word), ())
                    if len(word) >= 4 and len(ids) == 1 and ids[0] in eligible and word not in norm(tm).split():
                        if not any(norm(people[x]['name']).split()[-1] == word for x in exact):
                            extra.add(ids[0])
            if exact:
                totals[window+'_full'] += 1
                stats[window+'_full'] += 1
            if exact or extra:
                stats[window+'_either'] += 1
                totals[window+'_either'] += 1
            for pid in sorted(exact | extra):
                matched[window].add(pid)
                record(('player', pid), dict(item, method='full' if pid in exact else 'team+surname'))
        if pause:
            time.sleep(pause)
    if not unique:
        raise ValueError(f'No eligible news: {totals}')
    report.update(news=totals, by_league=population, news_max_id=last,
                  data_version_after=db.execute('PRAGMA data_version').fetchone()[0])

    def group(key, ids):
        result = dict(selection=key, players=len(ids))
        for w in ('recent', 'archive'):
            hits = sorted(ids & matched[w])
            result[w+'_players'] = len(hits)
            result[w+'_examples'] = [dict(people[i], articles=samples['player',i].get(w, []))
                                     for i in hits[:5]]
        result['review_only_ids'] = sum(people[i].get('directory_basis') == 'candidate_only' for i in ids)
        result['fact_candidates'] = [people[i] for i in sorted(ids)[:5]]
        return result

    report['school_groups'] = [dict(group(k,v), school=schools[k[0]][0])
                               for k,v in sorted(by_school.items())]
    report['directory_id_context_schools'] = len({
        k[0] for k, ids in by_school.items() if k[2] == 'directory'
        and any(people[i].get('directory_basis') == 'id_and_context' for i in ids)})
    report['school_count'] = len({k[0] for k in by_school})
    for w in ('recent','archive'):
        report[w+'_schools'] = len({k[0] for k,v in by_school.items() if v & matched[w]})
        report[w+'_players'] = len(matched[w])
    report['ut_2013_17'] = [x for x in report['school_groups'] if x['selection'][0]=='228778'
                            and x['selection'][2] in ('2013','2014','2015','2016','2017')]
    report['same_school_team'] = []
    for (sid, lg, basis), ids in sorted(by_school.items()):
        if basis != 'directory':
            continue
        for tm in sorted({people[i]['team'] for i in ids}):
            shared = ids & by_team[lg, tm]
            if len(shared) > 1 or shared & matched['recent']:
                report['same_school_team'].append(dict(group([sid, lg, tm], shared), school=schools[sid][0]))
    report['bio_probes'] = [group(k,v) for k,v in sorted(by_bio.items())]
    report['markets_and_mentions'] = [dict(selection=k, counts=counts[k], examples=samples[k])
                                       for k in sorted(counts) if k[0]!='player']
    report['directory_rows'] = sum(map(len, app.values()))
    report['directory_school_rows'] = sum(sid in schools for v in app.values() for aid, sid in v)
    report['news_leads'] = []
    for pid in sorted(matched['recent'] | matched['archive']):
        key = ('player', pid)
        report['news_leads'].append(dict(people[pid], counts=counts[key], examples=samples[key]))
    report['league_examples'] = [group([lg], {pid for pid,p in people.items() if p['league']==lg})
                                 for lg in sorted(population)]
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--db', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--as-of', default=datetime.now(timezone.utc).isoformat())
    window = parser.add_mutually_exclusive_group()
    window.add_argument('--days', type=int, default=7)
    window.add_argument('--since', type=date, help='ISO start of recent window, UTC by default')
    args = parser.parse_args()
    if args.days < 1 or args.out.exists():
        parser.error('Use positive days and a new output file')
    os.umask(0o077)
    uri = args.db.resolve(strict=True).as_uri() + '?mode=ro'
    with closing(sqlite3.connect(uri, uri=True, timeout=2)) as db:
        db.execute('PRAGMA query_only=ON')
        db.execute('PRAGMA trusted_schema=OFF')
        db.execute('PRAGMA cache_size=-8192')
        result = audit(db, date(args.as_of), args.days, pause=0.05, since=args.since)
    result['script_sha256'] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    result['input_sha256'] = {
        p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest()
        for p in ('mobile/athletes.json', 'mobile/schools.json', 'mobile/collegeTeams.json',
                  'docs/espn-team-codes-2026-07-27.json', 'backend/team_codes.py')}
    with args.out.open('x', encoding='utf8') as out:
        json.dump(result, out, ensure_ascii=False, indent=2)
    print(json.dumps({k:v for k,v in result.items() if not isinstance(v, list)}, indent=2))


if __name__ == '__main__':
    main()
