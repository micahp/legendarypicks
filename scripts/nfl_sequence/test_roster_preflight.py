"""The shared roster preflight: the depth chart is not the game-day roster.

Regression cases from week 11 2026: an Out QB1 who still has a prop line (Carson Beck, ARI), several QBs with lines, an
injury status from a previous game, a starter on two teams, and an Out receiver who still gets simulated targets.
"""
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1] / 'backend')]
import game_state  # noqa: E402
import oracle  # noqa: E402
import roster_preflight as rp  # noqa: E402

CUTOFF = '2026-11-22T16:30:00Z'
BECK, JOHNSON, AGUILAR, MINSHEW = '00-0041561', '00-0026300', '00-0041203', '00-0035289'


def player(gsis, name, pos, rank, team):
    return {'gsis_id': gsis, 'player_name': name, 'pos_abb': pos, 'pos_rank': rank, 'team': team,
            'snapshot_at': '2026-11-22T15:12:52Z'}


def team_rows(team, prefix, qbs):
    rows = [player(g, n, 'QB', r, team) for g, n, r in qbs]
    rows += [player(f'{prefix}-RB1', f'{team} RB', 'RB', 1, team), player(f'{prefix}-WR1', f'{team} WR1', 'WR', 1, team),
             player(f'{prefix}-WR2', f'{team} WR2', 'WR', 2, team), player(f'{prefix}-WR3', f'{team} WR3', 'WR', 3, team),
             player(f'{prefix}-TE1', f'{team} TE', 'TE', 1, team), player(f'{prefix}-PK', f'{team} K', 'PK', 1, team)]
    return rows


def snapshot(injuries, away_qbs=None, home_extra=()):
    away_qbs = away_qbs or [(BECK, 'Carson Beck', 1), (JOHNSON, 'Josh Johnson', 2), (AGUILAR, 'Joey Aguilar', 3),
                            (MINSHEW, 'Gardner Minshew II', 4)]
    report = {'players': [{'gsis_id': g, 'report_status': s, 'published_utc': '2026-11-21T19:25:31+00:00'}
                          for g, s in injuries.items()], 'obsolete': []}
    snap = {'as_of': CUTOFF, 'snapshot_sha256': 'x',
            'schedule': {'game_id': '2026_11_ARI_KC', 'away_team': 'ARI', 'home_team': 'KC', 'week': 11},
            'rosters': {'away': {'team': 'ARI', 'snapshot_at': '2026-11-22T15:12:52Z', 'injury_report': report,
                                 'players': team_rows('ARI', 'ARI', away_qbs)},
                        'home': {'team': 'KC', 'snapshot_at': '2026-11-22T15:12:52Z', 'injury_report': report,
                                 'players': team_rows('KC', 'KC', [('00-0033873', 'Patrick Mahomes', 1)]) + list(home_extra)}}}
    for side in ('away', 'home'):
        snap['rosters'][side]['membership'] = {'week': 11, 'players': [
            {'gsis_id': p['gsis_id'], 'name': p['player_name'], 'position': p['pos_abb'], 'status': 'ACT'}
            for p in snap['rosters'][side]['players']]}
    return snap


def set_status(snap, side, gsis, status, name=None, position=None):
    members = snap['rosters'][side]['membership']['players']
    row = next((m for m in members if m['gsis_id'] == gsis), None)
    if row is None:
        members.append({'gsis_id': gsis, 'name': name, 'position': position, 'status': status})
    else:
        row['status'] = status


def result(rows, name):
    return next(r for r in rows if r[0] == name)


class OutQuarterback(unittest.TestCase):
    def test_elevation_requires_cutoff_visible_event_and_never_overrides_out(self):
        snap = snapshot({})
        set_status(snap, 'away', 'ARI-PK', 'DEV')
        event = {'id': 'elevation-1', 'gsis_id': 'ARI-PK', 'kind': 'elevation',
                 'observed_utc': '2026-11-22T16:29:59Z'}
        snap['rosters']['away']['membership_events'] = [event]
        resolved = rp.resolve(snap)
        kicker = next(p for p in resolved['away']['players'] if p['gsis_id'] == 'ARI-PK')
        self.assertTrue(kicker['official_eligible'])
        self.assertEqual(kicker['membership'], 'ELEVATED')
        event['observed_utc'] = '2026-11-22T16:30:01Z'
        kicker = next(p for p in rp.resolve(snap)['away']['players'] if p['gsis_id'] == 'ARI-PK')
        self.assertFalse(kicker['official_eligible'])
        event['observed_utc'] = '2026-11-22T16:29:59Z'
        snap['rosters']['away']['injury_report']['players'].append(
            {'gsis_id': 'ARI-PK', 'report_status': 'Out'})
        kicker = next(p for p in rp.resolve(snap)['away']['players'] if p['gsis_id'] == 'ARI-PK')
        self.assertFalse(kicker['official_eligible'])

    def test_oracle_direct_builder_attaches_and_seals_roster(self):
        import pandas as pd
        import pregame_snapshot
        snap = snapshot({BECK: 'Out'})
        weekly = [{'team': snap['rosters'][side]['team'], 'week': 11,
                   'gsis_id': p['gsis_id'], 'full_name': p['player_name'],
                   'position': p['pos_abb'], 'status': 'ACT', 'status_description_abbr': None}
                  for side in ('away', 'home') for p in snap['rosters'][side]['players']]
        conn = MagicMock()
        conn.execute.return_value.fetchone.return_value = {'game_id': '2026_11_ARI_KC', 'gameday': '2026-11-22', 'espn': '123'}
        with tempfile.TemporaryDirectory() as folder:
            roster_path = Path(folder) / 'weekly.parquet'
            roster_path.write_bytes(b'frozen')
            with patch.object(oracle, 'connect', return_value=conn), \
                 patch.object(oracle, 'scoreboard_kickoff', return_value=(datetime(2026, 11, 22, 18, tzinfo=timezone.utc), 'source')), \
                 patch.object(pregame_snapshot, 'build', return_value=snap), \
                 patch('roster_event_sources.attach_observed_elevations') as attach_elevations, \
                 patch('prop_identity.resolve_market_qbs', return_value={
                     'game_id': '2026_11_ARI_KC', 'as_of': CUTOFF,
                     'expected_espn_event_id': '123', 'matched_espn_event_id': '123',
                     'method': 'espn_event_id', 'prop_game_id': 32927,
                     'quotes': [{'team': 'ARI', 'gsis_id': JOHNSON, 'captured_at': CUTOFF},
                                {'team': 'KC', 'gsis_id': '00-0033873', 'captured_at': CUTOFF}]}), \
                 patch.object(pd, 'read_parquet', return_value=pd.DataFrame(weekly)):
                result_snapshot = oracle.build_snapshot('unused', '2026_11_ARI_KC', CUTOFF, fetch=object(),
                    weekly_roster=roster_path, weekly_roster_available_at=CUTOFF,
                    injury_report={'players': []}, injury_available_at=CUTOFF)
        attach_elevations.assert_called_once()
        self.assertEqual(result_snapshot['roster_resolution']['content_hash'], rp.resolve(result_snapshot)['content_hash'])
        self.assertTrue(result_snapshot['snapshot_sha256'])

    def test_oracle_finalizes_roster_and_refuses_missing_membership(self):
        snap = snapshot({BECK: 'Out'})
        set_status(snap, 'away', 'ARI-WR2', 'RES')
        result_snapshot = oracle.finalize_model_snapshot(snap)
        self.assertEqual(result_snapshot['roster_resolution']['content_hash'], rp.resolve(result_snapshot)['content_hash'])
        self.assertEqual(rp.exclusions_applied(result_snapshot, rp.resolve(result_snapshot))[1], 'PASS')
        self.assertTrue(any(p['gsis_id'] == 'ARI-WR2' and p['report_status'] == 'Out'
                            for p in result_snapshot['rosters']['away']['injury_report']['players']))
        bad = snapshot({BECK: 'Out'})
        del bad['rosters']['away']['membership']
        with self.assertRaisesRegex(ValueError, 'SNAPSHOT_ROSTER_PREFLIGHT_FAILED'):
            oracle.finalize_model_snapshot(bad)
        bad = snapshot({BECK: 'Out'})
        bad['rosters']['away']['membership']['week'] = 10
        with self.assertRaisesRegex(ValueError, 'SNAPSHOT_ROSTER_PREFLIGHT_FAILED'):
            oracle.finalize_model_snapshot(bad)

    def test_oracle_snapshot_refuses_unavailable_or_late_roster_inputs(self):
        with self.assertRaisesRegex(ValueError, 'SNAPSHOT_ROSTER_INPUTS_REQUIRED'):
            oracle.build_snapshot('unused', 'unused', CUTOFF)
        with self.assertRaisesRegex(ValueError, 'SNAPSHOT_SOURCE_AFTER_CUTOFF: weekly_roster'):
            oracle.build_snapshot('unused', 'unused', CUTOFF, weekly_roster='unused',
                                  weekly_roster_available_at='2026-11-22T16:31:00Z',
                                  injury_report={}, injury_available_at=CUTOFF)
        with self.assertRaisesRegex(ValueError, 'SNAPSHOT_SOURCE_AFTER_CUTOFF: depth_chart'):
            oracle.build_snapshot('unused', 'unused', CUTOFF, weekly_roster='unused',
                                  weekly_roster_available_at=CUTOFF, injury_report={}, injury_available_at=CUTOFF,
                                  depth_parquet='unused', depth_available_at='2026-11-22T16:31:00Z')
        snap = snapshot({BECK: 'Out'})
        snap['rosters']['away']['snapshot_at'] = '2026-11-22T16:31:00Z'
        with self.assertRaisesRegex(ValueError, 'SNAPSHOT_SOURCE_AFTER_CUTOFF: away_depth_chart'):
            oracle.finalize_model_snapshot(snap)
        snap = snapshot({BECK: 'Out'})
        snap['rosters']['away']['injury_report']['source_available_utc'] = '2026-11-22T16:31:00Z'
        with self.assertRaisesRegex(ValueError, 'SNAPSHOT_SOURCE_AFTER_CUTOFF'):
            oracle.finalize_model_snapshot(snap)

    def test_an_out_qb1_with_a_prop_line_is_excluded_and_the_backup_promoted(self):
        snap = snapshot({BECK: 'Out', AGUILAR: 'Out', MINSHEW: 'Out'})
        rows, resolved = rp.check(snap, {'ARI': {BECK, JOHNSON}, 'KC': {'00-0033873'}})
        self.assertEqual(rp.resolved_qb1(resolved['away']), JOHNSON)
        self.assertEqual(result(rows, 'ARI resolved eligible QB1')[1], 'PASS')
        self.assertIn('promoted over Carson Beck [injury_out]', result(rows, 'ARI resolved eligible QB1')[2])
        self.assertEqual(result(rows, 'ARI resolved QB1 has a passing-yards prop')[1], 'PASS')
        role = next(r for r in resolved['away']['roles'] if r['role'] == 'QB1')
        self.assertEqual(role['extra']['excluded_ranked_ahead'], [BECK])
        beck = next(p for p in resolved['away']['players'] if p['gsis_id'] == BECK)
        self.assertEqual((beck['depth_rank'], beck['exclusion_reason']), (1, 'injury_out'))  # original rank kept

    def test_a_missing_prop_line_is_a_warning_and_does_not_block(self):
        # No current line for ARI is uncertainty; a current line on another team is irrelevant.
        rows, _ = rp.check(snapshot({BECK: 'Out'}), {'ARI': set(), 'KC': {'00-0033873'}})
        self.assertEqual(result(rows, 'ARI resolved QB1 has a passing-yards prop')[1], 'WARN')
        self.assertFalse([r for r in rp.failed(rows) if 'passing-yards prop' in r[0]])

    def test_a_different_qb_is_the_only_priced_qb_and_blocks(self):
        rows, _ = rp.check(snapshot({}), {'ARI': {JOHNSON}, 'KC': {'00-0033873'}})
        self.assertEqual(result(rows, 'ARI resolved QB1 has a passing-yards prop')[1], 'FAIL')
        self.assertTrue([r for r in rp.failed(rows) if 'passing-yards prop' in r[0]])

    def test_no_eligible_qb_blocks(self):
        snap = snapshot({BECK: 'Out', JOHNSON: 'Out', AGUILAR: 'Out', MINSHEW: 'Out'})
        rows, resolved = rp.check(snap)
        self.assertEqual(result(rows, 'ARI resolved eligible QB1')[1], 'FAIL')
        self.assertIn('unresolved_QB1', resolved['away']['blocks'])

    def test_an_injury_report_without_publish_times_fails(self):
        snap = snapshot({BECK: 'Out'})
        for p in snap['rosters']['away']['injury_report']['players']:
            del p['published_utc']
        rows, _ = rp.check(snap)
        self.assertEqual(result(rows, 'ARI injury report applies to this game')[1], 'FAIL')


class ObsoleteStatus(unittest.TestCase):
    def test_a_game_status_from_the_previous_game_is_dropped_and_a_reserve_status_is_kept(self):
        last = {'ARI': datetime(2026, 11, 15, 21, 5, tzinfo=timezone.utc)}
        latest = {AGUILAR: ('INACTIVE', '2026-11-15T19:51:13+00:00', 'ARZ'),
                  BECK: ('OUT', '2026-11-21T19:25:31+00:00', 'ARZ'),
                  MINSHEW: ('IR', '2026-11-10T04:40:51+00:00', 'ARZ')}
        players, obsolete = oracle.split_obsolete(latest, last)
        self.assertEqual(sorted(p['gsis_id'] for p in players), sorted([BECK, MINSHEW]))
        self.assertEqual([p['gsis_id'] for p in obsolete], [AGUILAR])

    def test_reserve_suspended_status_maps_to_out_and_persists(self):
        players, obsolete = oracle.split_obsolete(
            {BECK: ('RESERVE-SUS', '2026-11-25T19:25:31+00:00', 'ARZ')}, {})
        self.assertEqual(obsolete, [])
        self.assertEqual(players, [{'gsis_id': BECK, 'report_status': 'Out',
                                    'rotowire_status': 'RESERVE-SUS',
                                    'published_utc': '2026-11-25T19:25:31+00:00', 'team': 'ARZ'}])

    def test_espn_reserve_status_uses_gsis_and_cutoff_timestamps(self):
        with tempfile.NamedTemporaryFile() as db:
            con = __import__('sqlite3').connect(db.name)
            con.execute('CREATE TABLE players(league TEXT,nfl_gsis_id TEXT,injury_status TEXT,last_news_date TEXT,'
                        'team TEXT,espn_id TEXT,updated_at TEXT)')
            con.execute('INSERT INTO players VALUES(?,?,?,?,?,?,?)',
                        ('nfl', BECK, 'INJURY_RESERVE', '1795746262000', 'DEN', '4603189', '2026-11-27T10:10:44+00:00'))
            con.commit()
            con.close()
            rows = oracle.espn_roster_unavailability(
                db.name, datetime(2026, 11, 27, 17, 7, 40, tzinfo=timezone.utc), [BECK])
            self.assertEqual(rows, [{'gsis_id': BECK, 'report_status': 'Out', 'rotowire_status': None,
                                     'published_utc': '2026-11-27T02:24:22+00:00', 'team': 'DEN',
                                     'source': 'espn_player_status', 'source_status': 'INJURY_RESERVE',
                                     'espn_id': '4603189'}])
            self.assertEqual(oracle.espn_roster_unavailability(
                db.name, datetime(2026, 11, 27, 2, 0, 0, tzinfo=timezone.utc), [BECK]), [])


class ObsoleteFlagIntegration(unittest.TestCase):
    def test_legacy_obsolete_metadata_remains_hash_compatible(self):
        snap = snapshot({AGUILAR: 'Out'})
        old = {'gsis_id': BECK, 'team': 'ARI', 'rotowire_status': 'OUT', 'report_status': 'Out',
               'published_utc': '2026-11-15T19:51:13+00:00', 'previous_kickoff_utc': '2026-11-15T21:05:00+00:00',
               'extra_flags': ['previous_game_out_no_current_report']}
        report = snap['rosters']['away']['injury_report']
        before = rp.resolve(snap)
        report['obsolete'] = [old]
        resolved = rp.resolve(snap)
        beck = next(p for p in resolved['away']['players'] if p['gsis_id'] == BECK)
        self.assertTrue(beck['official_eligible'])
        self.assertIn('previous_game_out_no_current_report', beck['flags'])
        self.assertNotEqual(before['content_hash'], resolved['content_hash'])
        sealed = oracle.finalize_model_snapshot(snap)
        self.assertEqual(sealed['roster_resolution']['content_hash'], rp.resolve(sealed)['content_hash'])
        self.assertEqual(rp.resolved_qb1(resolved['away']), BECK)

    def test_legacy_report_and_current_designation(self):
        snap = snapshot({BECK: 'Questionable'})
        before = rp.resolve(snap)
        old = {'gsis_id': BECK, 'team': 'ARI', 'rotowire_status': 'OUT', 'report_status': 'Out',
               'published_utc': '2026-11-15T19:51:13+00:00', 'previous_kickoff_utc': '2026-11-15T21:05:00+00:00'}
        snap['rosters']['away']['injury_report']['obsolete'] = [old]
        self.assertEqual(before['content_hash'], rp.resolve(snap)['content_hash'])
        old['extra_flags'] = ['previous_game_out_no_current_report']
        self.assertEqual(before['content_hash'], rp.resolve(snap)['content_hash'])

    def test_future_obsolete_marker_is_refused(self):
        snap = snapshot({AGUILAR: 'Out'})
        snap['rosters']['away']['injury_report']['obsolete'] = [{
            'gsis_id': BECK, 'team': 'ARI', 'rotowire_status': 'OUT', 'report_status': 'Out',
            'published_utc': '2026-11-22T16:00:00Z', 'previous_kickoff_utc': '2026-11-22T17:00:00Z',
            'extra_flags': ['previous_game_out_no_current_report']}]
        with self.assertRaisesRegex(ValueError, 'not cutoff-valid'):
            rp.resolve(snap)


class Membership(unittest.TestCase):
    def test_an_active_kicker_off_the_depth_chart_replaces_a_reserve_kicker(self):
        # BAL week 9: Tyler Loop on a reserve list, Jake Moody active (elevated) but not on the depth chart
        snap = snapshot({})
        set_status(snap, 'away', 'ARI-PK', 'RES')
        set_status(snap, 'away', 'MOODY', 'ACT', 'Jake Moody', 'K')
        rows, resolved = rp.check(snap)
        pk = next(r for r in resolved['away']['roles'] if r['role'] == 'PK')
        self.assertEqual((pk['gsis_id'], pk['basis']), ('MOODY', 'unique_candidate'))

    def test_a_sole_practice_squad_kicker_is_projected(self):
        snap = snapshot({})
        set_status(snap, 'away', 'ARI-PK', 'RES')
        set_status(snap, 'away', 'SQUAD', 'DEV', 'Squad Kicker', 'K')
        _, resolved = rp.check(snap)
        pk = next(r for r in resolved['away']['roles'] if r['role'] == 'PK')
        self.assertEqual((pk['gsis_id'], pk['status']), ('SQUAD', 'PROJECTED'))

    def test_a_depth_chart_qb_cut_or_not_yet_signed_is_not_used(self):
        # BAL week 9: Brissett on the depth chart, cut by ARI and not yet on BAL's weekly roster
        snap = snapshot({})
        set_status(snap, 'away', BECK, 'CUT')
        _, resolved = rp.check(snap)
        self.assertEqual(rp.resolved_qb1(resolved['away']), JOHNSON)

    def test_a_game_day_inactive_is_excluded(self):
        snap = snapshot({})
        set_status(snap, 'away', BECK, 'INA')
        _, resolved = rp.check(snap)
        self.assertEqual(rp.resolved_qb1(resolved['away']), JOHNSON)

    def test_no_weekly_roster_fails(self):
        snap = snapshot({})
        del snap['rosters']['away']['membership']
        rows, _ = rp.check(snap)
        self.assertEqual(result(rows, 'ARI roster membership from the weekly roster')[1], 'FAIL')

    def test_a_starter_listed_on_both_teams_blocks(self):
        traded = player(JOHNSON, 'Josh Johnson', 'QB', 2, 'KC')
        rows, _ = rp.check(snapshot({BECK: 'Out'}, home_extra=[traded]))
        self.assertEqual(result(rows, 'conflicting player-team memberships')[1], 'FAIL')


class Postflight(unittest.TestCase):
    def test_unknown_player_or_team_is_not_ignored(self):
        snap = snapshot({BECK: 'Out'})
        run = {'player_boxscores_by_seed': [{'seed': 1, 'players': [
            {'player_id': JOHNSON, 'player_name': 'Josh Johnson', 'player_team': 'ARI', 'passing': {'att': 30}},
            {'player_id': '00-0033873', 'player_name': 'Patrick Mahomes', 'player_team': 'KC', 'passing': {'att': 35}},
            {'player_id': 'unknown', 'player_name': 'Unknown', 'player_team': 'ARI'},
            {'player_id': JOHNSON, 'player_name': 'Wrong club', 'player_team': 'DEN'}]}]}
        rows = rp.postflight(snap, run)
        self.assertEqual(result(rows, 'player box scores belong to eligible team rosters')[1], 'FAIL')

    def test_score_only_requires_explicit_capability_and_output(self):
        snap = snapshot({BECK: 'Out'})
        run = {'player_lines_available': False}
        self.assertEqual(rp.postflight(snap, run)[0][1], 'FAIL')
        self.assertEqual(rp.postflight(snap, run, score_only=True)[0][1], 'NOT_APPLICABLE')
        self.assertEqual(rp.postflight(snap, {}, score_only=True)[0][1], 'FAIL')

    def test_an_out_receiver_with_simulated_targets_fails(self):
        snap = snapshot({BECK: 'Out', 'ARI-WR1': 'Out'})
        run = {'player_boxscores_by_seed': [{'seed': 1, 'players': [
            {'player_id': JOHNSON, 'player_name': 'Josh Johnson', 'player_team': 'ARI', 'passing': {'att': 30}},
            {'player_id': '00-0033873', 'player_name': 'Patrick Mahomes', 'player_team': 'KC', 'passing': {'att': 35}},
            {'player_id': 'ARI-WR1', 'player_name': 'ARI WR1', 'player_team': 'ARI', 'receiving': {'tgt': 4}}]}]}
        rows = rp.postflight(snap, run)
        self.assertEqual(result(rows, 'excluded players receiving stats')[1], 'FAIL')
        self.assertEqual(result(rows, 'ARI simulated passer is the resolved QB1')[1], 'PASS')

    def test_a_simulated_passer_who_is_not_the_resolved_qb1_fails(self):
        snap = snapshot({BECK: 'Out'})
        run = {'player_boxscores_by_seed': [{'seed': 1, 'players': [
            {'player_id': BECK, 'player_name': 'Carson Beck', 'player_team': 'ARI', 'passing': {'att': 30}},
            {'player_id': '00-0033873', 'player_name': 'Patrick Mahomes', 'player_team': 'KC', 'passing': {'att': 35}}]}]}
        rows = rp.postflight(snap, run)
        self.assertEqual(result(rows, 'ARI simulated passer is the resolved QB1')[1], 'FAIL')
        self.assertEqual(result(rows, 'excluded players receiving stats')[1], 'FAIL')

    def test_a_receiver_trick_pass_listed_first_does_not_make_him_the_passer(self):
        # 2026-11-23 CIN at WAS v1.6 smoke seed: Van Jefferson 1 attempt, Jayden Daniels 36
        snap = snapshot({BECK: 'Out'})
        run = {'player_boxscores_by_seed': [{'seed': 1, 'players': [
            {'player_id': 'ARI-WR1', 'player_name': 'ARI WR1', 'player_team': 'ARI', 'passing': {'att': 1}},
            {'player_id': JOHNSON, 'player_name': 'Josh Johnson', 'player_team': 'ARI', 'passing': {'att': 36}},
            {'player_id': '00-0033873', 'player_name': 'Patrick Mahomes', 'player_team': 'KC', 'passing': {'att': 35}}]}]}
        rows = rp.postflight(snap, run)
        self.assertEqual(result(rows, 'ARI simulated passer is the resolved QB1')[1], 'PASS')


class Exclusions(unittest.TestCase):
    def test_reserve_and_practice_squad_depth_players_reach_the_engine_as_out_without_changing_the_resolution(self):
        snap = snapshot({BECK: 'Out'})
        set_status(snap, 'away', 'ARI-WR2', 'RES')
        set_status(snap, 'away', 'ARI-WR3', 'DEV')
        resolved = rp.resolve(snap)
        rp.apply_exclusions(snap, resolved)
        added = {p['gsis_id']: p['reason'] for p in snap['rosters']['away']['injury_report']['players']
                 if p.get('source') == rp.EXCLUSION_SOURCE}
        self.assertEqual(added, {'ARI-WR2': 'membership_reserve', 'ARI-WR3': 'membership_practice_squad'})
        self.assertNotIn(BECK, added)  # already Out in the report
        self.assertEqual(rp.resolve(snap)['content_hash'], resolved['content_hash'])
        rows, _ = rp.check(snap)
        self.assertEqual(result(rows, 'ARI injury report applies to this game')[1], 'PASS')

    def test_a_snapshot_built_without_exclusions_fails_the_batch_check(self):
        # 2026-11-23 CIN at WAS: built before apply_exclusions, same resolution hash, McLaurin (RES) got targets
        snap = snapshot({BECK: 'Out'})
        set_status(snap, 'away', 'ARI-WR2', 'RES')
        resolved = rp.resolve(snap)
        name, status, detail = rp.exclusions_applied(snap, resolved)
        self.assertEqual(status, 'FAIL')
        self.assertIn('1 excluded', detail)
        rp.apply_exclusions(snap, resolved)
        self.assertEqual(rp.exclusions_applied(snap, resolved)[1], 'PASS')


class EngineSelection(unittest.TestCase):
    def test_the_engine_never_picks_an_out_qb1_as_passer(self):
        snap = snapshot({BECK: 'Out'})
        snap['roster_resolution'] = rp.resolve(snap)
        ref = game_state.Reference.__new__(game_state.Reference)
        ref.participants = {}
        play = {'event_type': 'pass_incomplete', 'sequence': 1,
                'outcome': {'sampled_from': {'game_id': 'g', 'play_id': 1}}}
        snap['model_reference'] = {}
        out = ref.participants_for(play, offense_team='B', snapshot=snap, seed=1)
        self.assertEqual(out['passer_id'], JOHNSON)


if __name__ == '__main__':
    unittest.main()
