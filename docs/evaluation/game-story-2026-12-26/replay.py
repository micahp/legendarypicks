"""Offline replay of transcribed page evidence, using the real lead reader and SQL joins."""
import csv
import json
from pathlib import Path
import sqlite3
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / 'backend'))
import story_lead as sl


def replay(row):
    lg, gid = row['league'], row['event']
    game = dict(state='post', completed=True,
                away=dict(abbrev=row['away'], score=float(row['a'])),
                home=dict(abbrev=row['home'], score=float(row['h'])))
    con = sqlite3.connect(':memory:')
    con.row_factory = sqlite3.Row
    sl._ensure(con)
    con.executescript("""
    CREATE TABLE scoreboard_snapshots(league,game_id,state,start_time,payload,fetched_at);
    CREATE TABLE players(id,name,team);
    CREATE TABLE prop_games(id,league,espn_event_id);
    CREATE TABLE props(id INTEGER PRIMARY KEY,game_id,player_id,market);
    CREATE TABLE prop_results(prop_id,actual_value REAL,settled_at);
    """)
    con.execute('INSERT INTO scoreboard_snapshots VALUES(?,?, "post", NULL,?, NULL)',
                (lg, gid, json.dumps(game)))
    con.execute('INSERT INTO prop_games VALUES(1,?,?)', (lg, gid))
    ids = {}

    def add(name, team, key, value):
        if name not in ids:
            ids[name] = len(ids) + 1
            con.execute('INSERT INTO players VALUES(?,?,?)', (ids[name], name, team))
        if value:
            pid = con.execute('INSERT INTO props VALUES(NULL,1,?,?)', (ids[name], key)).lastrowid
            con.execute("INSERT INTO prop_results VALUES(?,?,'observed')", (pid, value))
        return ids[name]

    old = 'Recap only'
    if row['player']:
        key, line = row['market'], float(row['line'])
        label = sl.FEATURE_MARKETS[lg][key][2]
        pid = add(row['player'], row['featured_team'], key, row['actual'])
        win = {n: dict(games=n, cleared=int(row[f'over{n}'])) for n in [5, 20]}
        if not line.is_integer():
            for w in win.values():
                w['pushes'] = 0
            floor = sl.FEATURE_MARKETS[lg][key][3]
            bonus = min(1, line / (3 * floor)) * .15
            row['scores'] = sl._legacy_score(win, bonus), sl._score(win, bonus)
        featured = dict(player_id=pid, player=row['player'], team=row['featured_team'],
                        market=key, market_label=label, line=line, windows=list(win.values()))
        con.execute('INSERT INTO game_story_lead(league,game_id,payload) VALUES(?,?,?)',
                    (lg, gid, json.dumps(dict(featured=featured))))
        old = f"{row['player']} · {label.lower()} {line:g}"
    winner = row['away'] if int(row['a']) > int(row['h']) else row['home']
    for item in filter(None, row['winner_stats'].split(',')):
        name, key, value = item.split(':')
        add(name, winner, key, value)
    out = sl.get_lead(con, lg, gid)
    con.close()
    angle = out['current']
    assert angle['phase'] == 'final'
    grade = angle['resolution']
    assert bool(grade) == bool(row['actual'])
    result = f"{grade['actual']:g} {grade['side']}" if grade else ('Unsettled' if row['player'] else '—')
    return old, result, angle['headline']


def report():
    with (HERE / 'games.psv').open() as f:
        rows = list(csv.DictReader(f, delimiter='|'))
    table = [replay(row) for row in rows]
    assert len({r['event'] for r in rows}) == 26
    assert sum(bool(r['player']) for r in rows) == 19
    assert table[13][1:] == ('0 under', 'CAR score 8 goals against PIT in 8–2 win')
    assert table[3][1] == '8 under'
    lines = ['''# December 26, 2026 · Legendary Picks replay

26 finals on the Central date. The old column identifies the published pregame feature still visible at final. Seven pages only had recaps. The new column runs the final selector against the observed scores and selected settled stats. This compares what readers see after the game. It cannot identify a different pregame winner from a missing board.

| League | Away at home | Published feature | Actual vs published line | New final lead |
|---|---|---|---|---|''']
    for r, (old, result, headline) in zip(rows, table):
        link = f"https://rica-abraham-relate-hazardous.trycloudflare.com/game/{r['league']}/{r['event']}"
        lines.append(f"| {r['league'].upper()} | [{r['away']} @ {r['home']}]({link}) | {old} | {result} | {headline} |")
    lines.append("""
## Same pregame evidence, different rankings

These are ranks across 18 surviving half-point features, not the full player pools or a reconstruction of publication order. First place is the strongest shift. Lower is better. The two columns use identical lines and clearance counts without final results. Ties share rank. Nesmith’s integer line lacks archived push counts. The previous ranker rewarded every five-game sweep. The new one compares the five games against the preceding 15 with smoothing and a smaller prominence adjustment.

| Published player | Over in last 5 | Over in prior 15 | Old rank | New rank |
|---|---:|---:|---:|---:|""")
    pool = [r for r in rows if 'scores' in r]
    for r in sorted(pool, key=lambda r: -r['scores'][1]):
        a, b = [1 + sum(q['scores'][i] > s for q in pool) for i, s in enumerate(r['scores'])]
        k = int(r['over5'])
        lines.append(f"| {r['player']} | {k} | {int(r['over20'])-k} | {a} | {b} |")
    lines.append("""
## Reproduce and interpret

Run `python3 docs/evaluation/game-story-2026-12-26/replay.py` from the repository root. The script uses in-memory SQLite and the game lead reader. Source data in [games.psv](games.psv) was transcribed from LP game pages and checked against the score slate. The linked preview tunnel may expire. IDs inside the temporary player and prop tables are local join keys. Team abbreviations stand in for display names. The winner stats are observed candidates, not complete box scores. A full database may produce additional candidates.

Queen scored eight against the published 10.5 even though the later board showed 7.5. Garland had no confirmed result. The UCF recap said 7–6, conflicting with the 24–3 score header. The Pittsburgh recap referred to a lone goal despite the 8–2 score. The replay uses the score header. No results are fed back into pregame selection. New builds save both selections on the same eligible board for future audits.
""")
    return '\n'.join(lines)


if __name__ == '__main__':
    (HERE / 'README.md').write_text(report())
