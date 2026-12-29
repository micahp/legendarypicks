"""Pick a current game angle without altering a published preview. No network calls."""
from collections import defaultdict
from math import isfinite
import json
import logging
import re
import sqlite3

LOG = logging.getLogger(__name__)
SOCCER = {'wc','mls','ligamx','lcup','unl','friendlies','epl','ucl','laliga','bundesliga','seriea','ligue1'}
BASKETBALL = {'nba','wnba','ncaab','ncaaw'}
HOCKEY = {'nhl','pwhl'}
FOOTBALL = {'nfl','ncaaf'}
BAD = re.compile('postpon|cancel|abandon|suspend|no contest|delay|forfeit', re.I)


def number(t):
    # The scoreboard parser emits floats even when goals are whole numbers.
    raw = str(t.get('score'))
    return int(float(raw)) if re.fullmatch(r'\d{1,3}(?:\.0+)?', raw) else None


def market(lg, name):
    key = name.split('___')[0].strip().lower()
    return 'shots' if lg in HOCKEY and key == 'shots_on_goal' else key


def actuals(con, lg, gid):
    """Collapse providers and sides. Do not count a void, or resolve conflicting numbers."""
    if not con.execute("SELECT 1 FROM sqlite_master WHERE name='prop_results'").fetchone():
        return []
    try:
        rows = con.execute("""
            SELECT DISTINCT pl.id, pl.name, pl.team, p.market, r.actual_value
            FROM prop_games g JOIN props p ON p.game_id=g.id
            JOIN prop_results r ON r.prop_id=p.id JOIN players pl ON pl.id=p.player_id
            WHERE g.espn_event_id=? AND lower(g.league)=? AND r.settled_at IS NOT NULL
            AND r.actual_value IS NOT NULL AND trim(pl.name)<>''""", (str(gid), lg))
        values = defaultdict(set)
        for pid, name, team, key, value in rows:
            if key and isinstance(value, (float, int)) and isfinite(value):
                values[(str(pid), name, team, market(lg, key))].add(value)
        return [(*key, next(iter(nums))) for key, nums in values.items() if len(nums) == 1]
    except sqlite3.OperationalError:
        LOG.exception("No settlement evidence for %s/%s", lg, gid)
        return []


def resolution(lg, featured, stats):
    if not featured:
        return None
    if any(featured.get(k) is None for k in ('player_id', 'player', 'market', 'market_label', 'line', 'team')):
        return None
    line = featured['line']
    actual = next((v for pid, _, team, k, v in stats if str(pid) == str(featured['player_id'])
                   and team == featured['team'] and k == market(lg, featured['market'])), None)
    if actual is None:
        return None
    side = 'over' if actual > line else 'under' if actual < line else 'push'
    history = featured.get('last_five') or []
    window = next((w for w in featured.get('windows', []) if w['games'] == 5), {})
    continued = (len(history) == 5 and side != 'push' and
                 all((r['value'] - line) * (actual - line) > 0 for r in history))
    if not history and window:
        continued = (side == 'over' and window['cleared'] == 5 or
                     side == 'under' and window['cleared'] == 0 and window.get('pushes') == 0)
    return dict(actual=actual, line=line, side=side, continued=continued,
                text=f"{featured['player']} · {featured['market_label']} · {actual:g} vs {line:g} ({side})"
                     + (" · Six straight on this side of the line" if continued else ""))


def standout(lg, key, v, total):
    # Editorial thresholds, never estimates of probabilities or league records.
    if v <= 0:
        return None
    if lg in HOCKEY | SOCCER:
        if key == 'goals' and v <= total and v >= 2:
            return (110 if v >= 3 else 66, f"scores {v:g} goals")
        if key == 'points' and lg in HOCKEY and v <= total and v >= 3:
            return (min(94, 54 + 9*v), f"records {v:g} points")
    if lg in BASKETBALL and key == 'points' and 30 <= v <= total:
        return (min(115, 2*v + 5), f"scores {v:g}")
    if lg in FOOTBALL:
        for stat, floor, verb in [('rushing_yards',100,'runs for'), ('receiving_yards',100,'posts'),
                                  ('passing_yards',300,'throws for')]:
            if key == stat and v >= floor:
                unit = 'receiving yards' if key == 'receiving_yards' else 'yards'
                return (min(100, 70*v/floor), f"{verb} {v:g} {unit}")
    if lg == 'mlb':
        if key == 'home_runs' and 2 <= v <= total:
            return (90, f"hits {v:g} home runs")
        if key == 'strikeouts' and v >= 10:
            return (min(104, 8*v), f"strikes out {v:g}")
    return None


def choose(lg, game, stats=(), featured=None):
    """Return the best supported angle. The preview stays separate, even on a tie."""
    state = str(game.get('state')).lower()
    final = state in ('post','final','completed')
    if not final and state not in ('in','live','in_progress'):
        return None
    detail = ' '.join(str(game.get(k) or '') for k in ('status','status_detail'))
    if BAD.search(detail) or (final and game.get('completed') is False):
        return None
    a, b = game.get('away') or {}, game.get('home') or {}
    x, y = number(a), number(b)
    left, right = a.get('name') or a.get('abbrev'), b.get('name') or b.get('abbrev')
    if None in (x, y) or not left or not right:
        return None
    scores = [x, y]
    result = resolution(lg, featured, stats) if final else None
    def angle(kind, text, rank, subject=None):
        # The subject travels with the headline so a photo can show the athlete it names
        # (docs/specifications/NFL-RECAP-PHOTO-FALLBACKS.md). Headline choice ignores it.
        winner = a.get('abbrev') if x > y else b.get('abbrev') if y > x else None
        return dict(phase='final' if final else 'live', kind=kind, headline=text,
                    team=a.get('abbrev') if x > y else None, scores=scores, rank=round(rank, 3), resolution=result,
                    subject=subject or {'kind': 'team', 'team': winner, 'lp_id': None, 'role': kind})
    if lg not in BASKETBALL | HOCKEY | FOOTBALL | SOCCER | {'mlb'} or x == y or (final and (lg in SOCCER and re.search('penalt|pens|aggregate', detail, re.I)
                            or (a if x < y else b).get('winner') is True)):
        return angle('score', f'{left} {x}–{y} {right}' + (' · ' + detail if detail else ''), 40)
    if y > x:
        a, b, left, right, x, y = b, a, right, left, y, x
    score = f'{x}–{y}'
    if not final:
        return angle('live', f'{left} lead {right} {score}', 40)
    margin = x-y
    options = [angle('result', f'{left} beat {right} {score}', 40)]
    # Scores are authoritative. Do not imply events, records or causes from a margin.
    if lg in HOCKEY | SOCCER | {'mlb'} and y == 0:
        options.append(angle('shutout', f'{left} shut out {right} {score}', 80+min(margin, 12)))
    if lg in HOCKEY and x >= 7:
        options.append(angle('scoring', f'{left} score {x} goals against {right} in {score} win', 100))
    threshold = (20 if lg in BASKETBALL else 17 if lg in FOOTBALL else
                 4 if lg in HOCKEY else 3 if lg in SOCCER else 7 if lg == 'mlb' else None)
    if threshold and margin >= threshold:
        options.append(angle('margin', f'{left} rout {right} {score}', min(98, 55+20*margin/threshold)))
    if margin == 1 and lg in BASKETBALL | FOOTBALL | HOCKEY | SOCCER | {'mlb'}:
        options.append(angle('close', f'{left} edge {right} {score}', 55))
    if (result and result['continued'] and result['side'] == 'over'
            and featured.get('team') == a.get('abbrev')):
        import story_lead
        verb, unit, *_ = story_lead.FEATURE_MARKETS.get(lg, {}).get(featured['market'], ('had', featured['market_label'].lower()))
        options.append(angle('streak', f"{featured['player']} {verb} {result['actual']:g} {unit} in {left}’s {score} win", 60,
                             {'kind': 'player', 'lp_id': str(featured['player_id']), 'team': featured['team'],
                              'name': featured['player'], 'role': 'streak',
                              'stat': f"{result['actual']:g} {unit}"}))
    for pid, name, team, key, value in stats:
        if not team or team != a.get('abbrev') or not name:
            continue
        perf = standout(lg, key, value, x)
        if perf:
            rank, phrase = perf
            options.append(angle('player', f'{name} {phrase} as {left} beat {right} {score}', rank,
                                 {'kind': 'player', 'lp_id': str(pid), 'team': team, 'name': name,
                                  'role': 'standout', 'stat': phrase}))
    return min(options, key=lambda r: (-r['rank'], r['headline']))


def current(con, lg, gid, game, lead=None):
    stats = actuals(con, lg, gid) if str(game.get('state')).lower() in ('post','final','completed') else ()
    return choose(lg, game, stats, (lead or {}).get('featured'))


def detail_id(con, league, day, game):
    """Match a day-only results row to a single published event, never by score alone."""
    if league == 'nfl':
        try:
            row = con.execute("SELECT espn FROM nfl_schedule WHERE game_id=?", (game['game_id'],)).fetchone()
            if row and re.fullmatch(r'\d+(?:\.0)?', str(row[0])):
                return str(row[0]).split('.')[0]
        except sqlite3.OperationalError:
            LOG.warning('NFL schedule unavailable for %s', game['game_id'])
    if not con.execute("SELECT 1 FROM sqlite_master WHERE name='scoreboard_snapshots'").fetchone():
        return None
    matches = set()
    for gid, payload in con.execute("SELECT game_id,payload FROM scoreboard_snapshots WHERE league=? AND game_date=? AND state='post'",
                                    (league,day)):
        try:
            p = json.loads(payload)
            if all(game[k]['abbrev'] == p[k]['abbrev'] and number(game[k]) is not None
                   and number(game[k]) == number(p[k])
                   for k in ('away','home')):
                matches.add(str(gid))
        except (ValueError, KeyError, TypeError):
            continue
    return matches.pop() if len(matches) == 1 else None
