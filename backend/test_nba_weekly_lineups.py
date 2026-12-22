"""Pure contract fixtures only; no claims about publisher or database coverage."""
import unittest
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from nba_weekly_lineups import (
    Candidate, Contest, GameObservation, GROUPED_STARTERS, PlayerLine, SlateGame,
    fantasy_tenths, leaderboard, score_lineup, weekly_window, HistoricalGame, historical_baseline,
    position_eligibility,
)

UTC = timezone.utc
START, END = weekly_window(date(2026, 12, 21))
LOCK = START + timedelta(hours=12)
G1, G2 = SlateGame('game-a', LOCK), SlateGame('game-b', LOCK + timedelta(days=2))
NOW = LOCK + timedelta(hours=1)
AGE = timedelta(minutes=3)
STATS = {'PTS': 25, 'REB': 8, 'AST': 10, 'STL': 2, 'BLK': 1, 'TO': 3}
PICKS = {'G1': 1, 'G2': 2, 'F1': 3, 'F2': 4, 'C': 5}
POOL = tuple(Candidate(i, frozenset({p}), ('game-a', 'game-b') if i == 1 else ('game-a',), 10)
             for i, p in enumerate(('G', 'G', 'F', 'F', 'C', 'G'), 1))
CONTEST = Contest('nba-example', START, END, START - timedelta(days=1), LOCK,
                  (G1, G2), POOL, GROUPED_STARTERS, 50)


def observed(gid, state, now=NOW, players=()):
    return GameObservation(gid, state, now, 'synthetic-contract-fixture', tuple(players))


def lines(ids=(1, 2, 3, 4, 5, 6), stats=STATS):
    return tuple(PlayerLine(pid, dict(stats)) for pid in ids)


def score(obs, picks=PICKS, now=NOW):
    return score_lineup(CONTEST, picks, obs, now=now, max_live_age=AGE)


class TestWeeklyContest(unittest.TestCase):
    def test_published_positions_map_to_grouped_slot_eligibility(self):
        expected = {
            'G': frozenset({'G'}), 'GF': frozenset({'G', 'F'}),
            'F': frozenset({'F'}), 'FC': frozenset({'F', 'C'}),
            'C': frozenset({'C'}), 'PG': frozenset({'G'}),
            'SG': frozenset({'G'}), 'SF': frozenset({'F'}),
            'PF': frozenset({'F'}),
        }
        for position, slots in expected.items():
            with self.subTest(position=position):
                self.assertEqual(position_eligibility(position), slots)
        self.assertEqual(position_eligibility('F-G'), frozenset({'G', 'F'}))
        self.assertEqual(position_eligibility('C-F'), frozenset({'F', 'C'}))
        for unavailable in ('', 'NA', 'Guard-Forward', 'unknown'):
            with self.subTest(position=unavailable), self.assertRaises(ValueError):
                position_eligibility(unavailable)

    def test_combo_players_can_fill_each_eligible_grouped_slot(self):
        candidates = tuple(
            replace(candidate, eligible_positions=position_eligibility(position))
            for candidate, position in zip(POOL, ('G', 'G', 'GF', 'F', 'FC', 'C'))
        )
        contest = replace(CONTEST, candidates=candidates)
        self.assertEqual(dict(contest.validate_lineup(PICKS)), PICKS)

    def test_scoring_exact_and_negative(self):
        self.assertEqual(fantasy_tenths(STATS), 556)
        self.assertEqual(fantasy_tenths(dict.fromkeys(STATS, 0) | {'TO': 1}), -10)

    def test_missing_and_malformed_stats_refused(self):
        for invalid in ({}, STATS | {'PTS': None}, STATS | {'PTS': True}, STATS | {'AST': -1}, STATS | {'REB': 1.2}):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                fantasy_tenths(invalid)

    def test_week_crosses_dst_in_local_calendar(self):
        a, b = weekly_window(date(2026, 3, 8))
        self.assertEqual((a.hour, b.hour), (5, 4))
        self.assertEqual(b - a, timedelta(hours=167))
        a, b = weekly_window(date(2026, 11, 1))
        self.assertEqual(b - a, timedelta(hours=169))

    def test_invalid_time_and_slate(self):
        for patch in ({'locks_at': LOCK.replace(tzinfo=None)}, {'games': (G1, G1)},
                      {'locks_at': LOCK + timedelta(seconds=1)}, {'games': (SlateGame('x', END),)},
                      {'candidates': POOL + (POOL[0],)}, {'slots': (GROUPED_STARTERS[0],)*2}):
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                replace(CONTEST, **patch)

    def test_all_slots_and_positions_and_duplicate_ids(self):
        self.assertEqual(dict(CONTEST.validate_lineup(PICKS)), PICKS)
        for picks in ({}, PICKS | {'extra': 6}, PICKS | {'G2': 1}, PICKS | {'C': 6},
                      PICKS | {'G2': 999}, PICKS | {'G1': True}):
            with self.subTest(picks=picks), self.assertRaises(ValueError):
                CONTEST.validate_lineup(picks)

    def test_salary_cap_and_missing_prices(self):
        with self.assertRaisesRegex(ValueError, 'cap exceeded'):
            replace(CONTEST, salary_cap=49).validate_lineup(PICKS)
        c = replace(CONTEST, candidates=(replace(POOL[0], salary=None), *POOL[1:]))
        with self.assertRaisesRegex(ValueError, 'unavailable'):
            c.validate_lineup(PICKS)
        self.assertEqual(dict(replace(c, salary_cap=None).validate_lineup(PICKS)), PICKS)

    def test_lock_exact_boundary_and_before_open(self):
        self.assertEqual(dict(CONTEST.validate_submission(PICKS, LOCK-timedelta(microseconds=1))), PICKS)
        for now in (LOCK, LOCK+timedelta(seconds=1), CONTEST.opens_at-timedelta(seconds=1)):
            with self.assertRaisesRegex(ValueError, 'not open'):
                CONTEST.validate_submission(PICKS, now)

    def test_pregame_has_null_points(self):
        before = LOCK-timedelta(minutes=1)
        result = score([observed('game-a','scheduled',before), observed('game-b','scheduled',before)], now=before)
        self.assertIsNone(result.observed_tenths)
        self.assertTrue(result.coverage_complete)
        self.assertFalse(result.final)
        self.assertTrue(all(r.points_tenths is None for r in result.contributions))

    def test_live_then_final_week_accumulation_and_correction(self):
        first = observed('game-a','live',players=lines())
        upcoming = observed('game-b','scheduled')
        result = score([first,upcoming])
        self.assertEqual(result.observed_tenths, 2780)
        self.assertTrue(result.coverage_complete)
        self.assertFalse(result.final)
        end = G2.start_at + timedelta(hours=3)
        final_a = observed('game-a','final',NOW+timedelta(hours=2), lines())
        final_b = observed('game-b','final',end, lines((1,)))
        corrected_a = observed('game-a','final',end, lines(stats=STATS | {'PTS': 24}))
        final = score([final_b,final_a,first,final_a],now=end)
        self.assertEqual(final.observed_tenths, 3336)
        self.assertTrue(final.final)
        self.assertEqual(score([final_b,corrected_a,final_a],now=end).observed_tenths, 3286)

    def test_missing_final_and_explicit_dnp(self):
        obs = observed('game-a','final',players=(*lines((1,2,3)),PlayerLine(4,None,True)))
        result = score([obs,observed('game-b','scheduled')])
        self.assertFalse(result.coverage_complete)
        self.assertEqual(result.observed_tenths,1668)
        by = {r.player_id:r for r in result.contributions if r.game_id=='game-a'}
        self.assertEqual((by[4].state,by[4].points_tenths),('dnp',0))
        self.assertEqual((by[5].state,by[5].points_tenths),('missing_stats',None))
        with self.assertRaises(ValueError): observed('game-a','live',players=(PlayerLine(1,None,True),))
        with self.assertRaises(ValueError): PlayerLine(1,STATS,True)

    def test_stale_delayed_postponed_suspended_void_unknown(self):
        for state in ('postponed','suspended','unknown'):
            with self.subTest(state=state):
                result=score([observed('game-a',state),observed('game-b','scheduled')])
                self.assertFalse(result.final)
                self.assertFalse(result.coverage_complete)
        result=score([observed('game-a','live',NOW-AGE-timedelta(seconds=1),lines()),observed('game-b','scheduled')])
        self.assertFalse(result.coverage_complete)
        self.assertEqual(result.contributions[0].state,'stale')
        self.assertEqual(result.observed_tenths,2780)
        self.assertTrue(score([observed('game-a','delayed'),observed('game-b','scheduled')]).coverage_complete)
        self.assertFalse(score([observed('game-a','scheduled'),observed('game-b','scheduled')]).coverage_complete)
        result=score([observed('game-a','void'),observed('game-b','void')])
        self.assertTrue(result.final)
        self.assertEqual(result.observed_tenths,0)
        self.assertTrue(all(r.points_tenths is None for r in result.contributions))

    def test_observation_identity_and_time_refusals(self):
        for obs in ([observed('outside','final')], [observed('game-a','live',NOW+timedelta(seconds=1))],
                    [observed('game-a','live',LOCK-timedelta(seconds=1))],
                    [observed('game-a','live',players=lines()),observed('game-a','final',players=lines())]):
            with self.subTest(obs=obs), self.assertRaises(ValueError): score(obs)
        with self.assertRaises(ValueError): observed('game-a','live',players=(PlayerLine(1,STATS),PlayerLine(1,STATS)))

    def test_final_cannot_silently_regress_and_old_conflicts_refused(self):
        final = observed('game-a','final',NOW,lines())
        later = NOW+timedelta(seconds=1)
        with self.assertRaisesRegex(ValueError, 'regressed'):
            score([observed('game-a','live',later,lines()),final],now=later)
        with self.assertRaisesRegex(ValueError, 'conflicting'):
            score([observed('game-a','final',later,lines()),final,observed('game-a','live',NOW,lines())],now=later)

    def test_historical_baseline_shows_sample_and_dnp_separately(self):
        played = HistoricalGame('old-a',LOCK-timedelta(days=2),PlayerLine(1,STATS))
        dnp = HistoricalGame('old-b',LOCK-timedelta(days=1),PlayerLine(1,None,True))
        rate = historical_baseline(1,[played,dnp],cutoff=LOCK)
        self.assertEqual((rate.games_with_evidence,rate.appearances,rate.mean_points_when_played,rate.mean_points_per_observed_game),(2,1,55.6,27.8))
        self.assertIsNone(historical_baseline(1,[],cutoff=LOCK).mean_points_when_played)
        for sample in ([played,played],[replace(played,available_at=LOCK+timedelta(seconds=1))],[replace(played,line=PlayerLine(2,STATS))]):
            with self.assertRaises(ValueError): historical_baseline(1,sample,cutoff=LOCK)

    def test_rank_ties_and_partial_coverage(self):
        entries={'b':PICKS,'a':PICKS,'c':PICKS | {'G1':6}}
        all_lines=(*lines((1,2,3,4,5)), PlayerLine(6,STATS | {'PTS':24}))
        obs=[observed('game-a','live',players=all_lines),observed('game-b','scheduled')]
        board=leaderboard(CONTEST,entries,obs,now=NOW,max_live_age=AGE)
        self.assertEqual([(r.entry_id,r.rank) for r in board],[('a',1),('b',1),('c',3)])
        missing=[observed('game-a','live',players=lines((1,2,3,4,5))),observed('game-b','scheduled')]
        self.assertTrue(all(r.rank is None for r in leaderboard(CONTEST,entries,missing,now=NOW,max_live_age=AGE)))
        self.assertEqual(leaderboard(CONTEST,{},obs,now=NOW,max_live_age=AGE),())
        before=LOCK-timedelta(seconds=1)
        pre=[observed('game-a','scheduled',before),observed('game-b','scheduled',before)]
        self.assertTrue(all(r.rank is None for r in leaderboard(CONTEST,entries,pre,now=before,max_live_age=AGE)))


if __name__ == '__main__':
    unittest.main()
