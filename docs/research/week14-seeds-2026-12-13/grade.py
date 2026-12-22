#!/usr/bin/env python3
"""Week 14: grade the v1 seed runs against the final scores, the game lines and the prop lines. Read-only.

Inputs come from the database (opened read-only) and the run folders:
  finals and game lines   nfl_schedule (nflverse): away_score, home_score, spread_line, total_line, moneylines
  player box scores       player_game_logs, source nflverse_weekly, joined to the sim by players.nfl_gsis_id
  prop lines              props, via grade_nfl_prop_probabilities.collect(pregame_only=True): sportsbooks only,
                          latest two-sided quote before kickoff, no-vig P(over), whole-number lines excluded

Games: only valid seeds count (outcome valid_full_game). Win, cover and over are the share of valid seeds; a seed tie
on the spread or total counts as not covered and not over. The market win probability is the no-vig moneyline pair;
the market cover and over are 0.5. Brier = mean of (probability - outcome)^2.

Props: sim P(over) is the share of valid seeds whose player stat is above the line. A player absent from a seed's box
score has 0 in that seed. A player absent from every seed is ungraded (not in the sim). A player with no box-score row
is ungraded (did not play). A push (actual equal to the line) is ungraded. The sim side is over when sim P(over) is
above market P(over), under when below, and no pick when equal. With 10 seeds, sim P(over) moves in steps of 0.1.

Usage: python3 grade.py --db backend/data/picks.dev.db --run DIR [--run DIR ...] --out grades.json
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import sqlite3
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'backend'))
import grade_nfl_prop_probabilities as props_grader  # noqa: E402

# market -> (sim (section, key) parts, actual stats keys). Values are summed.
MARKETS = {
    'receiving_yards': ([('receiving', 'yds')], ['rec_yds']),
    'receptions': ([('receiving', 'rec')], ['rec']),
    'targets': ([('receiving', 'tgt')], ['targets']),
    'rushing_yards': ([('rushing', 'yds')], ['rush_yds']),
    'rush_attempts': ([('rushing', 'att')], ['carries']),
    'total_rush_attempts': ([('rushing', 'att')], ['carries']),
    'rushing_touchdowns': ([('rushing', 'td')], ['rush_td']),
    'rushing_receiving_yards': ([('rushing', 'yds'), ('receiving', 'yds')], ['rush_yds', 'rec_yds']),
    'rushing_receiving_touchdowns': ([('rushing', 'td'), ('receiving', 'td')], ['rush_td', 'rec_td']),
    'passing_yards': ([('passing', 'yds')], ['pass_yds']),
    'passing_rushing_yards': ([('passing', 'yds'), ('rushing', 'yds')], ['pass_yds', 'rush_yds']),
    'pass_attempts': ([('passing', 'att')], ['att']),
    'total_passing_attempts': ([('passing', 'att')], ['att']),
    'pass_completions': ([('passing', 'comp')], ['cmp']),
    'total_completions': ([('passing', 'comp')], ['cmp']),
    'passing_touchdowns': ([('passing', 'td')], ['pass_td']),
    'total_passing_touchdowns': ([('passing', 'td')], ['pass_td']),
    'interceptions_thrown': ([('passing', 'int')], ['intc']),
    'total_interceptions_thrown': ([('passing', 'int')], ['intc']),
}


def brier(pairs):
    return round(statistics.fmean((p - o) ** 2 for p, o in pairs), 4) if pairs else None


def implied(odds):
    return 100 / (odds + 100) if odds > 0 else -odds / (-odds + 100)


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load_runs(run_dirs):
    """(run, game_id) -> list of valid outcomes, plus each file's checksum."""
    runs, files = {}, {}
    for run in run_dirs:
        for path in sorted(Path(run).glob('2026_*.json')):
            data = json.loads(path.read_text())
            outcomes = [o for o in data['summary']['outcomes'] if o.get('valid_full_game')]
            runs[(Path(run).name, path.stem)] = outcomes
            files[str(path)] = sha256(path)
    return runs, files


def sim_value(player, parts):
    return sum((player.get(section) or {}).get(key, 0) for section, key in parts)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--db', required=True)
    ap.add_argument('--run', action='append', required=True, type=Path)
    ap.add_argument('--out', required=True, type=Path)
    args = ap.parse_args(argv)
    con = sqlite3.connect('file:%s?mode=ro' % args.db, uri=True)
    runs, files = load_runs(args.run)
    game_ids = sorted({g for _, g in runs})

    sched = {r[0]: r[1:] for r in con.execute(
        'SELECT game_id, away_team, home_team, away_score, home_score, spread_line, total_line, '
        'away_moneyline, home_moneyline FROM nfl_schedule WHERE game_id IN (%s)' % ','.join('?' * len(game_ids)),
        game_ids)}
    gsis = {pid: g for pid, g in con.execute("SELECT id, nfl_gsis_id FROM players WHERE league='nfl'")}
    actual = {}
    for pid, gid, stats in con.execute(
            "SELECT player_id, game_id, stats FROM player_game_logs WHERE league='nfl' AND source='nflverse_weekly' "
            'AND game_id IN (%s)' % ','.join('?' * len(game_ids)), game_ids):
        actual[(gid, pid)] = json.loads(stats)

    games, ungraded_games = [], []
    for (run, gid), outcomes in sorted(runs.items()):
        away, home, a_pts, h_pts, spread, total, a_ml, h_ml = sched[gid]
        if a_pts is None or h_pts is None:
            ungraded_games.append({'run': run, 'game_id': gid, 'reason': 'no_final_score'})
            continue
        n = len(outcomes)
        margins = [o['home_points'] - o['away_points'] for o in outcomes]
        totals = [o['home_points'] + o['away_points'] for o in outcomes]
        p_win = sum(m > 0 for m in margins) / n
        p_cover = sum(m > spread for m in margins) / n
        p_over = sum(t > total for t in totals) / n
        h_imp, a_imp = implied(h_ml), implied(a_ml)
        mkt_win = h_imp / (h_imp + a_imp)
        margin, tot = h_pts - a_pts, h_pts + a_pts
        games.append({
            'run': run, 'game_id': gid, 'valid_seeds': n,
            'actual': {'away': a_pts, 'home': h_pts},
            'lines': {'spread_line': spread, 'total_line': total, 'away_moneyline': a_ml, 'home_moneyline': h_ml},
            'sim_mean': {'away': round(statistics.fmean(o['away_points'] for o in outcomes), 2),
                         'home': round(statistics.fmean(o['home_points'] for o in outcomes), 2)},
            'sim_p': {'home_win': p_win, 'home_cover': p_cover, 'over': p_over},
            'market_p_home_win': round(mkt_win, 4),
            'result': {'home_won': int(margin > 0), 'home_covered': int(margin > spread), 'went_over': int(tot > total),
                       'push_spread': margin == spread, 'push_total': tot == total},
        })
        g = games[-1]
        g['total_abs_error'] = round(abs(statistics.fmean(totals) - tot), 2)
        g['margin_abs_error'] = round(abs(statistics.fmean(margins) - margin), 2)

    items, skipped = props_grader.collect(con, 2026, pregame_only=True, markets=tuple(MARKETS))
    props, unresolved = [], collections.Counter()
    by_game = collections.defaultdict(list)
    for item in items:
        if item[0] in game_ids:
            by_game[item[0]].append(item)
    for (run, gid), outcomes in sorted(runs.items()):
        if sched[gid][2] is None:
            continue
        n = len(outcomes)
        boxes = [{p['player_id']: p for p in (o.get('box_score') or {}).get('player', [])} for o in outcomes]
        for _, pid, market, book, line, p_mkt, _hit in by_game[gid]:
            sim_parts, act_keys = MARKETS[market]
            g = gsis.get(pid)
            stats = actual.get((gid, pid))
            if stats is None:
                unresolved['did_not_play'] += 1
                continue
            if not g or not any(g in b for b in boxes):
                unresolved['not_in_sim'] += 1
                continue
            act = sum(stats.get(k, 0) or 0 for k in act_keys)
            if act == line:
                unresolved['push'] += 1
                continue
            sims = [sim_value(b[g], sim_parts) if g in b else 0 for b in boxes]
            p_sim = sum(v > line for v in sims) / n
            over = int(act > line)
            side = 'over' if p_sim > p_mkt else 'under' if p_sim < p_mkt else None
            props.append({'run': run, 'game_id': gid, 'player_id': pid, 'gsis_id': g, 'market': market,
                          'book': book, 'line': line, 'p_market': round(p_mkt, 4), 'p_sim': p_sim,
                          'sim_mean': round(statistics.fmean(sims), 2), 'actual': act, 'over': over,
                          'side': side, 'side_hit': None if side is None else int((side == 'over') == bool(over))})

    def prop_summary(rows):
        picked = [r for r in rows if r['side'] is not None]
        return {'graded': len(rows),
                'brier_sim': brier([(r['p_sim'], r['over']) for r in rows]),
                'brier_market': brier([(r['p_market'], r['over']) for r in rows]),
                'sides_picked': len(picked),
                'side_hit_rate': round(sum(r['side_hit'] for r in picked) / len(picked), 4) if picked else None}

    run_names = sorted({r for r, _ in runs})
    summary = {}
    for run in run_names:
        gr = [g for g in games if g['run'] == run]
        pr = [p for p in props if p['run'] == run]
        markets = collections.defaultdict(list)
        for p in pr:
            markets[p['market']].append(p)
        summary[run] = {
            'games_graded': len(gr),
            'brier_home_win_sim': brier([(g['sim_p']['home_win'], g['result']['home_won']) for g in gr]),
            'brier_home_win_market': brier([(g['market_p_home_win'], g['result']['home_won']) for g in gr]),
            'brier_cover_sim': brier([(g['sim_p']['home_cover'], g['result']['home_covered'])
                                      for g in gr if not g['result']['push_spread']]),
            'brier_over_sim': brier([(g['sim_p']['over'], g['result']['went_over'])
                                     for g in gr if not g['result']['push_total']]),
            'mean_total_abs_error': round(statistics.fmean(g['total_abs_error'] for g in gr), 2) if gr else None,
            'mean_margin_abs_error': round(statistics.fmean(g['margin_abs_error'] for g in gr), 2) if gr else None,
            'props': prop_summary(pr),
            'props_by_market': {m: prop_summary(v) for m, v in sorted(markets.items())},
        }

    out = {'graded_from': {'db': args.db, 'run_files_sha256': files},
           'prop_collect_skipped': skipped, 'props_unresolved': dict(unresolved),
           'ungraded_games': ungraded_games, 'summary': summary, 'games': games, 'props': props}
    args.out.write_text(json.dumps(out, indent=1, sort_keys=True) + '\n')
    for run in run_names:
        s = summary[run]
        print(run, json.dumps({k: v for k, v in s.items() if k != 'props_by_market'}))
    print('ungraded games:', ungraded_games)
    print('props unresolved:', dict(unresolved), 'collect skipped:', skipped)


if __name__ == '__main__':
    main()
