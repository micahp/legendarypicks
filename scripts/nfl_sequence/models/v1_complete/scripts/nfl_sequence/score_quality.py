"""Full-game promotion tripwire; not a score model or an NFL legality rule.

Keep every seed and its unmodified score. A tripwire stops acceptance of the
candidate, never clips scores, forces wins, or replaces a failed seed.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import date
from pathlib import Path

from football_assertions import FootballAssertionError

VERSION = 'v1-complete-score-quality-v1'
# Provisional conservative investigation thresholds, not fitted NFL quantiles.
TEAM_POINTS_LIMIT = 80
MARGIN_LIMIT = 70
TOTAL_LIMIT = 120
TEAM_HISTORY_GAMES = 16
MIN_TEAM_HISTORY = 6
TEAM_TAIL_BUFFER = 21
TEAM_TAIL_FLOOR = 50


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True,
                                     separators=(',', ':')).encode()).hexdigest()


def load_context(db, snapshot):
    """Use only earlier regular-season games from the frozen local source DB.

    Exclude the target game, same-day games and current/future weeks. Score
    revision availability is not established by chronology; this is explicitly
    a diagnostic reference, not independently verified forecast evidence.
    """
    schedule = snapshot['schedule']
    cutoff = date.fromisoformat(snapshot['as_of'][:10]).isoformat()
    cutoff = min(cutoff, schedule['gameday'][:10])
    season, week = int(schedule['season']), int(schedule['week'])
    teams = {}
    with sqlite3.connect(Path(db).resolve().as_uri() + '?mode=ro', uri=True) as con:
        for side, team in (('A', schedule['home_team']), ('B', schedule['away_team'])):
            rows = con.execute(
                """SELECT game_id, season, week, gameday, home_team, away_team,
                          home_score, away_score FROM nfl_schedule
                   WHERE game_type='REG' AND season>=? AND season<=?
                     AND (season<? OR week<?) AND gameday<?
                     AND game_id<>? AND (home_team=? OR away_team=?)
                     AND home_score IS NOT NULL AND away_score IS NOT NULL
                   ORDER BY gameday DESC, game_id DESC LIMIT ?""",
                (season - 1, season, season, week, cutoff, schedule['game_id'],
                 team, team, TEAM_HISTORY_GAMES)).fetchall()
            games = []
            for gid, yr, wk, day, home, away, hp, ap in rows:
                if type(hp) is not int or type(ap) is not int or min(hp, ap) < 0:
                    raise ValueError('score_reference_invalid_points:' + gid)
                pf, pa = (hp, ap) if team == home else (ap, hp)
                games.append(dict(game_id=gid, season=yr, week=wk, gameday=day,
                                  points_for=pf, points_against=pa))
            teams[side] = {'team': team, 'games': games}
    result = {'version': VERSION, 'game_id': schedule['game_id'],
              'cutoff_exclusive_date': cutoff, 'teams': teams,
              'source': 'frozen_local_nfl_schedule_chronological_reference',
              'availability_verified': False}
    result['sha256'] = _digest(result)
    return result


def evaluate(record, context=None):
    """Return all independent violations, including offense and opponent defense."""
    points = record.get('points') or {}
    a, b = points.get('A'), points.get('B')
    report = {'version': VERSION, 'points': points, 'violations': [],
              'reference_sha256': (context or {}).get('sha256'),
              'team_checks': []}
    if not record.get('complete_game'):
        report['status'] = 'not_complete'
        return report
    violations = report['violations']
    def flag(code, **details):
        violations.append({'code': code, **details})
    if type(a) is not int or type(b) is not int or min(a, b) < 0:
        flag('score_not_nonnegative_integer')
    else:
        if max(a, b) >= TEAM_POINTS_LIMIT:
            flag('absolute_team_score', actual=max(a, b), threshold=TEAM_POINTS_LIMIT)
        if abs(a-b) >= MARGIN_LIMIT:
            flag('absolute_margin', actual=abs(a-b), threshold=MARGIN_LIMIT)
        if a+b >= TOTAL_LIMIT:
            flag('absolute_total', actual=a+b, threshold=TOTAL_LIMIT)
        refs = (context or {}).get('teams', {})
        for scoring, defending in (('A', 'B'), ('B', 'A')):
            for side, field, code in ((scoring, 'points_for', 'team_scoring_tail'),
                                      (defending, 'points_against', 'opponent_allowance_tail')):
                ref = refs.get(side, {})
                games = ref.get('games', [])
                actual = points[scoring]
                identity = (record.get('team_identity') or {}).get(side) or {}
                if (not ref.get('team') or (identity.get('team') and
                        identity['team'] != ref['team']) or len(games) < MIN_TEAM_HISTORY):
                    flag('missing_team_score_reference', side=side, metric=field,
                         team=ref.get('team'), sample_size=len(games))
                    continue
                observed = [g[field] for g in games]
                limit = max(TEAM_TAIL_FLOOR, max(observed) + TEAM_TAIL_BUFFER)
                check = {'metric': field, 'team': ref['team'], 'scoring_side': scoring,
                         'actual': actual, 'sample_size': len(observed),
                         'observed_max': max(observed), 'investigate_above': limit}
                report['team_checks'].append(check)
                if actual > limit:
                    flag(code, **check)
    report['status'] = 'rejected' if violations else 'passed'
    return report


def assert_accepted(report):
    if report.get('status') != 'passed':
        raise FootballAssertionError('DISTRIBUTION_WARNING', 'full_game_score_quality_gate',
                                     context={'score_quality': report})
