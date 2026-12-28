"""The oracle answers from stored rows only: next slate, projection status, last sim run, and unknowns as None."""
import hashlib
import json
import sqlite3
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import oracle  # noqa: E402


def test_score_source_update_uses_model_checker_and_pins_source(tmp_path):
    oracle._nfl_sequence_modules()
    import pregame_snapshot
    model = tmp_path / 'model' / 'scripts' / 'nfl_sequence'
    model.mkdir(parents=True)
    (model / 'season_layers.py').write_text(
        'import hashlib\nfrom datetime import timedelta\n'
        'class Evidence:\n'
        '    @classmethod\n'
        '    def for_target(cls, db, season, game_id, kickoff):\n'
        '        obj = cls(); obj.cutoff = kickoff - timedelta(minutes=90); obj.game_ids = ("prior",); return obj\n'
        'def check_score_source(db, evidence, path, expected_sha256):\n'
        '    actual = hashlib.sha256(open(path, "rb").read()).hexdigest()\n'
        '    if actual != expected_sha256: raise ValueError("score hash mismatch")\n'
        '    return {"path": str(path), "sha256": actual, "games_checked": 3}\n')
    snapshot = pregame_snapshot.reseal({
        'schema': pregame_snapshot.SCHEMA, 'as_of': '2026-11-27T18:30:00Z',
        'schedule': {'game_id': '2026_12_DEN_PIT', 'season': 2026, 'week': 12, 'game_type': 'REG',
                     'home_team': 'PIT', 'away_team': 'DEN', 'scheduled_kickoff_utc': '2026-11-27T20:00:00Z'},
        'model_reference': {}, 'rosters': {'home': {'team': 'PIT', 'players': []},
                                           'away': {'team': 'DEN', 'players': []}}})
    snapshot_file = tmp_path / 'snapshot.json'
    snapshot_file.write_text(json.dumps(snapshot))
    score_file = tmp_path / 'scores.parquet'
    score_file.write_bytes(b'fixture')
    score_manifest = tmp_path / 'source.json'
    source = {'path': score_file.name, 'sha256': hashlib.sha256(score_file.read_bytes()).hexdigest(),
              'available_at_utc': '2026-11-27T18:00:00Z'}
    score_manifest.write_text(json.dumps(source))
    result = oracle.update_score_source(tmp_path / 'db.sqlite', snapshot_file, tmp_path / 'model', score_manifest)
    assert result['games_checked'] == 3
    assert result['season_score_file_sha256'] == source['sha256']
    assert result['snapshot_sha256'] == snapshot['snapshot_sha256']
    source['available_at_utc'] = '2026-11-27T19:00:00Z'
    score_manifest.write_text(json.dumps(source))
    with pytest.raises(ValueError, match='SCORE_SOURCE_AFTER_CUTOFF'):
        oracle.update_score_source(tmp_path / 'db.sqlite', snapshot_file, tmp_path / 'model', score_manifest)
    revised = oracle.update_score_source(tmp_path / 'db.sqlite', snapshot_file, tmp_path / 'model',
                                         score_manifest, allow_revised=True)
    assert revised['score_source_scope'] == 'retrospective_score_revision'
    assert revised['eligible_game_ids'] == ['prior']
    assert revised['season_score_file_sha256'] == source['sha256']
    # A finalized snapshot can be later than T-90 while the model still uses
    # only the historical games available at its own earlier cutoff.
    snapshot['as_of'] = '2026-11-27T18:36:00Z'
    snapshot_file.write_text(json.dumps(pregame_snapshot.reseal(snapshot)))
    later = oracle.update_score_source(tmp_path / 'db.sqlite', snapshot_file, tmp_path / 'model',
                                       score_manifest, allow_revised=True)
    assert later['cutoff_utc'] == '2026-11-27T18:36:00+00:00'
    assert later['model_cutoff_utc'] == '2026-11-27T18:30:00+00:00'
    assert later['eligible_game_ids'] == ['prior']
    source['available_at_utc'] = '2026-11-27T18:33:00Z'
    score_manifest.write_text(json.dumps(source))
    with pytest.raises(ValueError, match='SCORE_SOURCE_AFTER_CUTOFF'):
        oracle.update_score_source(tmp_path / 'db.sqlite', snapshot_file, tmp_path / 'model', score_manifest)


def _score_source_fixture(tmp_path, evaluation):
    oracle._nfl_sequence_modules()
    import pregame_snapshot
    model = tmp_path / 'model' / 'scripts' / 'nfl_sequence'
    model.mkdir(parents=True)
    (model / 'season_layers.py').write_text(
        'import hashlib\nfrom datetime import timedelta\n'
        'class Evidence:\n'
        '    @classmethod\n'
        '    def for_target(cls, db, season, game_id, kickoff):\n'
        '        obj = cls(); obj.cutoff = kickoff - timedelta(minutes=90); obj.game_ids = ("prior",); return obj\n'
        'def check_score_source(db, evidence, path, expected_sha256):\n'
        '    actual = hashlib.sha256(open(path, "rb").read()).hexdigest()\n'
        '    return {"path": str(path), "sha256": actual, "games_checked": 3}\n')
    snapshot = {
        'schema': pregame_snapshot.SCHEMA, 'as_of': '2026-11-27T20:30:00Z',  # after the 20:00 kickoff
        'schedule': {'game_id': '2026_12_DEN_PIT', 'season': 2026, 'week': 12, 'game_type': 'REG',
                     'home_team': 'PIT', 'away_team': 'DEN', 'scheduled_kickoff_utc': '2026-11-27T20:00:00Z'},
        'model_reference': {}, 'rosters': {'home': {'team': 'PIT', 'players': []},
                                           'away': {'team': 'DEN', 'players': []}}}
    if evaluation is not None:
        snapshot['evaluation'] = evaluation
    snapshot = pregame_snapshot.reseal(snapshot)
    snapshot_file = tmp_path / 'snapshot.json'
    snapshot_file.write_text(json.dumps(snapshot))
    score_file = tmp_path / 'scores.parquet'
    score_file.write_bytes(b'fixture')
    manifest = tmp_path / 'source.json'
    manifest.write_text(json.dumps({'path': score_file.name, 'sha256': hashlib.sha256(score_file.read_bytes()).hexdigest(),
                                    'available_at_utc': '2026-11-27T21:00:00Z'}))
    return snapshot_file, manifest


# Copied from the real Week 14 finalized snapshot 2026_14_ATL_CLE.
CLEAN_FINALIZED = {'class': 'post_kickoff_finalized', 'verified': False, 'unverified_inputs': [],
                   'official_current_evidence': {'accepted_identity_bases': ['identity_spine:high'],
                                                 'captures': {'away': 'a' * 64, 'home': 'b' * 64},
                                                 'unaccepted_identities': 0}}


def test_score_source_accepts_a_clean_finalized_snapshot_cut_off_after_kickoff(tmp_path):
    snapshot_file, manifest = _score_source_fixture(tmp_path, CLEAN_FINALIZED)
    result = oracle.update_score_source(tmp_path / 'db.sqlite', snapshot_file, tmp_path / 'model', manifest,
                                        allow_revised=True)
    # the history cutoff still comes from the kickoff, not from the later snapshot time
    assert result['model_cutoff_utc'] == '2026-11-27T18:30:00+00:00'
    assert result['eligible_game_ids'] == ['prior']


@pytest.mark.parametrize('evaluation, message', [
    (None, 'not before scheduled kickoff'),
    ({'class': 'prospective_forecast', 'verified': True, 'unverified_inputs': []}, 'not before scheduled kickoff'),
    (dict(CLEAN_FINALIZED, **{'class': 'official_current_roster_research'}), 'not before scheduled kickoff'),
    # the loader accepts a finalized class, so only this guard stops a dirty one
    (dict(CLEAN_FINALIZED, unverified_inputs=['depth_chart']), 'SCORE_SOURCE_SNAPSHOT_NOT_PREGAME'),
    (dict(CLEAN_FINALIZED, official_current_evidence={'captures': {'away': 'a' * 64, 'home': 'b' * 64},
                                                      'unaccepted_identities': 3}), 'SCORE_SOURCE_SNAPSHOT_NOT_PREGAME'),
])
def test_score_source_still_refuses_other_snapshots_cut_off_after_kickoff(tmp_path, evaluation, message):
    snapshot_file, manifest = _score_source_fixture(tmp_path, evaluation)
    with pytest.raises(ValueError, match=message):
        oracle.update_score_source(tmp_path / 'db.sqlite', snapshot_file, tmp_path / 'model', manifest,
                                   allow_revised=True)


SCHEMA = """
CREATE TABLE nfl_schedule (game_id TEXT, season INTEGER, game_type TEXT, week INTEGER, gameday TEXT, gametime TEXT,
    away_team TEXT, home_team TEXT, away_score INTEGER, home_score INTEGER, source TEXT, ingested_at TEXT,
    first_observed TEXT);
CREATE TABLE nfl_schedule_versions (game_id TEXT, observed_at TEXT, content_sha256 TEXT);
CREATE TABLE nfl_line_snapshots (snapshot_id INTEGER PRIMARY KEY, league TEXT, game_id TEXT, source TEXT,
    captured_at TEXT, spread_line REAL, total_line REAL);
CREATE TABLE game_projections (run_id TEXT, league TEXT, game_id TEXT, season INTEGER, week INTEGER, locked INTEGER,
    locked_at TEXT);
CREATE TABLE model_runs (run_id TEXT, league TEXT, season INTEGER, week INTEGER, model TEXT, model_version TEXT,
    started_at TEXT, finished_at TEXT, status TEXT);
"""


def make_db(path, schedule=(), projections=(), lines=(), runs=()):
    conn = sqlite3.connect(path)
    conn.executescript(SCHEMA)
    conn.executemany('INSERT INTO nfl_schedule VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)', schedule)
    conn.executemany('INSERT INTO game_projections (run_id, league, game_id, season, week, locked, locked_at) '
                     'VALUES (?,?,?,?,?,?,?)', projections)
    conn.executemany('INSERT INTO nfl_line_snapshots (league, game_id, source, captured_at, spread_line, total_line) '
                     'VALUES (?,?,?,?,?,?)', lines)
    conn.executemany('INSERT INTO model_runs VALUES (?,?,?,?,?,?,?,?,?)', runs)
    conn.commit()
    conn.close()
    return str(path)


def game(game_id, season, week, gameday, home_score=None, away='AAA', home='BBB'):
    away_score = None if home_score is None else home_score - 3
    return (game_id, season, 'REG', week, gameday, '13:00', away, home, away_score, home_score, 'nflverse_games',
            None, None)


@pytest.fixture
def season_db(tmp_path):
    schedule = [game('2026_10_AAA_BBB', 2026, 10, '2026-11-12', home_score=20),
                game('2026_11_CCC_DDD', 2026, 11, '2026-11-22', away='CCC', home='DDD'),
                game('2026_11_EEE_FFF', 2026, 11, '2026-11-19', away='EEE', home='FFF')]
    return make_db(tmp_path / 'picks.db', schedule=schedule)


def test_next_slate_is_the_week_of_the_first_unplayed_game_on_or_after_today(season_db):
    slate, stale = oracle.next_slate(oracle.connect(season_db), '2026-11-17')
    assert (slate['season'], slate['week']) == (2026, 11)
    assert stale == []


def test_an_unplayed_game_dated_before_today_is_a_warning_not_the_next_slate(tmp_path):
    schedule = [game('2026_10_AAA_BBB', 2026, 10, '2026-11-12'),
                game('2026_11_EEE_FFF', 2026, 11, '2026-11-19', away='EEE', home='FFF')]
    path = make_db(tmp_path / 'picks.db', schedule=schedule)
    answer = oracle.build_answer(path, '2026-11-17', store=str(tmp_path / 'no-store'))
    assert answer['next_slate']['week'] == 11
    assert answer['warnings'] == ['unplayed game dated before today: 2026_10_AAA_BBB (2026-11-12)']


def test_projection_status_is_none_preview_or_locked(tmp_path):
    schedule = [game('2026_11_EEE_FFF', 2026, 11, '2026-11-19', away='EEE', home='FFF'),
                game('2026_11_CCC_DDD', 2026, 11, '2026-11-22', away='CCC', home='DDD'),
                game('2026_11_GGG_HHH', 2026, 11, '2026-11-22', away='GGG', home='HHH')]
    projections = [('preview-run', 'nfl', '2026_11_EEE_FFF', 2026, 11, 0, None),
                   ('locked-run', 'nfl', '2026_11_CCC_DDD', 2026, 11, 1, '2026-11-18T12:00:00Z')]
    path = make_db(tmp_path / 'picks.db', schedule=schedule, projections=projections)
    detail = {g['game_id']: g for g in oracle.build_answer(path, '2026-11-17',
                                                           store=str(tmp_path / 'no-store'))['next_slate']['games_detail']}
    assert detail['2026_11_EEE_FFF']['projections']['status'] == 'preview'
    assert detail['2026_11_CCC_DDD']['projections']['status'] == 'locked'
    assert detail['2026_11_GGG_HHH']['projections']['status'] == 'none'


def test_a_missing_line_is_none_not_a_guess(tmp_path):
    schedule = [game('2026_11_EEE_FFF', 2026, 11, '2026-11-19', away='EEE', home='FFF')]
    path = make_db(tmp_path / 'picks.db', schedule=schedule)
    answer = oracle.build_answer(path, '2026-11-17', store=str(tmp_path / 'no-store'))
    assert answer['next_slate']['first_game']['line'] is None
    assert answer['next_slate']['first_game']['schedule_first_observed'] is None


def test_the_last_sim_run_is_the_newest_entry_of_any_week():
    entries = [{'run_id': 'old', 'season': 2026, 'week': 8, 'game_id': 'A', 'created_at_utc': '2026-10-27T18:00:00Z'},
               {'run_id': 'new', 'season': 2026, 'week': 10, 'game_id': 'B', 'created_at_utc': '2026-11-10T09:00:00Z'}]
    assert oracle.last_sim_run(entries)['run_id'] == 'new'
    assert oracle.last_sim_run([]) is None
    assert [r['run_id'] for r in oracle.slate_sim_runs(entries, 2026, 8)] == ['old']


def test_the_database_is_opened_read_only(season_db):
    conn = oracle.connect(season_db)
    with pytest.raises(sqlite3.OperationalError):
        conn.execute("DELETE FROM nfl_schedule")
    conn.close()


def test_no_unplayed_game_on_or_after_today_says_so(tmp_path):
    path = make_db(tmp_path / 'picks.db', schedule=[game('2026_10_AAA_BBB', 2026, 10, '2026-11-12', home_score=20)])
    answer = oracle.build_answer(path, '2026-11-17', store=str(tmp_path / 'no-store'))
    assert answer['next_slate'] is None
    assert 'no unplayed NFL game' in oracle.render_text(answer)


def test_full_slate_lists_every_game_of_the_next_slate_in_kickoff_order(season_db, tmp_path):
    slate = oracle.full_slate(season_db, '2026-11-17', store=str(tmp_path / 'no-store'))
    assert (slate['season'], slate['week'], slate['games_total'], slate['unplayed']) == (2026, 11, 2, 2)
    assert [g['game_id'] for g in slate['games']] == ['2026_11_EEE_FFF', '2026_11_CCC_DDD']


def test_full_slate_of_a_named_week_ignores_today_and_shows_scores(season_db, tmp_path):
    slate = oracle.full_slate(season_db, '2026-11-17', season=2026, week=10,
                              store=str(tmp_path / 'no-store'))
    assert slate['games_total'] == 1
    assert slate['games'][0]['played'] is True
    assert slate['games'][0]['home_score'] == 20


def test_full_slate_of_a_week_with_no_games_is_none(season_db):
    assert oracle.full_slate(season_db, '2026-11-17', season=2026, week=18) is None


def test_game_detail_returns_every_stored_fact_for_one_game(tmp_path):
    schedule = [game('2026_11_EEE_FFF', 2026, 11, '2026-11-19', away='EEE', home='FFF')]
    projections = [('preview-run', 'nfl', '2026_11_EEE_FFF', 2026, 11, 0, None)]
    lines = [('nfl', '2026_11_EEE_FFF', 'odds_api', '2026-11-18T12:00:00Z', -3.5, 47.5)]
    runs = [('preview-run', 'nfl', 2026, 11, 'nfl-v1', 'v1', '2026-11-17T17:00:00Z', None, 'preview')]
    path = make_db(tmp_path / 'picks.db', schedule=schedule, projections=projections, lines=lines, runs=runs)
    conn = sqlite3.connect(path)
    conn.execute('INSERT INTO nfl_schedule_versions VALUES (?,?,?)', ('2026_11_EEE_FFF', '2026-11-16 09:00:00', 'abc'))
    conn.commit()
    conn.close()
    detail = oracle.game_detail(path, '2026_11_EEE_FFF', store=str(tmp_path / 'no-store'))
    assert detail['schedule']['away_team'] == 'EEE'
    assert detail['schedule_versions'][0]['content_sha256'] == 'abc'
    assert detail['lines'][0]['spread_line'] == -3.5
    assert detail['projection_status']['status'] == 'preview'
    assert detail['projections'][0]['run_id'] == 'preview-run'
    assert detail['model_runs_for_week'][0]['model'] == 'nfl-v1'
    assert detail['sim_runs'] == []


def test_an_unknown_game_id_has_no_detail(season_db):
    assert oracle.game_detail(season_db, '2099_01_XXX_YYY', store='/nonexistent') is None


class FakeScoreboard:
    def __init__(self, events):
        self.payload = {'events': events}
        self.urls = []

    def json(self, url, ttl=None):
        self.urls.append(url)
        return self.payload


def espn_event(date, home, away):
    return {'date': date, 'competitions': [{'competitors': [
        {'homeAway': 'home', 'team': {'abbreviation': home}}, {'homeAway': 'away', 'team': {'abbreviation': away}}]}]}


TNF = {'game_id': '2026_11_IND_HOU', 'gameday': '2026-11-19', 'gametime': '20:15', 'away_team': 'IND', 'home_team': 'HOU'}


def test_scoreboard_kickoff_agrees_with_the_schedule_read_as_eastern():
    fake = FakeScoreboard([espn_event('2026-11-20T01:15Z', 'HOU', 'IND')])
    kickoff, url = oracle.scoreboard_kickoff(fake, TNF)
    assert kickoff == oracle.datetime(2026, 11, 20, 1, 15)
    assert url.endswith('/nfl/scoreboard?dates=20261119')


def test_scoreboard_kickoff_refuses_a_different_time():
    fake = FakeScoreboard([espn_event('2026-11-19T00:15Z', 'HOU', 'IND')])
    with pytest.raises(ValueError, match='differs from schedule'):
        oracle.scoreboard_kickoff(fake, TNF)


class FakeSnapUpdate:
    @staticmethod
    def load_published(raw_dir, season, players_csv=None):
        return {'schema': 'fake', 'season': season, 'team_snaps': [['HOU', 9, 0.6], ['HOU', 11, 0.7]],
                'player_snaps': [['HOU', 9, 'p1', 'WR', 40.0], ['HOU', 11, 'p1', 'WR', 41.0]],
                'active': [['HOU', 9, ['p1']], ['HOU', 11, ['p1']]], 'coverage': {'offense_rows': 2}}


def test_snap_counts_keep_only_the_weeks_played(monkeypatch):
    monkeypatch.setitem(sys.modules, 'snap_update', FakeSnapUpdate)
    data = oracle.build_snap_counts('/raw', '/players.csv', 2026, 10)
    assert [row[1] for row in data['team_snaps']] == [9]
    assert [row[1] for row in data['player_snaps']] == [9]
    assert [row[1] for row in data['active']] == [9]
    assert data['through_week'] == 10


def test_snap_counts_refuse_a_season_with_no_week_through_the_cutoff(monkeypatch):
    monkeypatch.setitem(sys.modules, 'snap_update', FakeSnapUpdate)
    with pytest.raises(ValueError, match='through week 8'):
        oracle.build_snap_counts('/raw', '/players.csv', 2026, 8)


def test_scoreboard_kickoff_refuses_when_the_game_is_missing_or_ambiguous():
    with pytest.raises(ValueError, match='0 matching'):
        oracle.scoreboard_kickoff(FakeScoreboard([espn_event('2026-11-20T01:15Z', 'HOU', 'JAX')]), TNF)
    twice = [espn_event('2026-11-20T01:15Z', 'HOU', 'IND')] * 2
    with pytest.raises(ValueError, match='2 matching'):
        oracle.scoreboard_kickoff(FakeScoreboard(twice), TNF)


def test_a_streak_is_the_current_run_and_ties_break_nothing():
    assert oracle._streak(['W', 'W', 'L', 'W', 'T']) == 'W1'
    assert oracle._streak(['L', 'L', 'W', 'W']) == 'W2'
    assert oracle._streak(['T']) == ''
    assert oracle._streak([]) == ''


def test_streak_file_counts_only_games_available_at_the_cutoff(tmp_path):
    path = tmp_path / 'streaks.db'
    conn = sqlite3.connect(path)
    conn.executescript("""CREATE TABLE nfl_schedule (game_id TEXT, season INTEGER, game_type TEXT, gameday TEXT,
        gametime TEXT, home_team TEXT, away_team TEXT, home_score INTEGER, away_score INTEGER);""")
    games = [
        ('g1', '2026-11-08', '13:00', 'HOU', 'IND', 20, 10),   # HOU wins
        ('g2', '2026-11-15', '13:00', 'IND', 'HOU', 30, 27),   # IND wins, HOU loses
        ('g3', '2026-11-15', '13:00', 'WSH', 'LAR', 17, 24),   # LAR wins -> LA, WSH loses -> WAS
        ('g4', '2026-11-17', '20:15', 'DEN', 'KC', 20, 17),    # kicks off after the cutoff
        ('target', '2026-11-19', '20:15', 'HOU', 'IND', None, None),
    ]
    conn.executemany("INSERT INTO nfl_schedule VALUES (?,?,?,?,?,?,?,?,?)",
                     [(gid, 2026, 'REG', day, time, home, away, hs, as_) for gid, day, time, home, away, hs, as_ in games])
    conn.commit()
    conn.close()
    cutoff = oracle.datetime(2026, 11, 17, 12, 0, tzinfo=oracle.timezone.utc)
    payload, used = oracle.build_streaks(path, cutoff, 'target')
    assert used == ['g1', 'g2', 'g3']
    assert payload['teams']['HOU'] == {'streak': 'L1'}
    assert payload['teams']['IND'] == {'streak': 'W1'}
    assert payload['teams']['LA'] == {'streak': 'W1'}
    assert payload['teams']['WAS'] == {'streak': 'L1'}
    assert 'DEN' not in payload['teams']


def test_player_prop_comparison_reads_the_forward_platt_rows(tmp_path):
    path = tmp_path / 'props.db'
    conn = sqlite3.connect(path)
    conn.executescript("""CREATE TABLE players (id INTEGER PRIMARY KEY, name TEXT);
        CREATE TABLE player_forward_platt (run_id TEXT, game_id TEXT, team TEXT, player_id INTEGER, market TEXT,
            line REAL, source TEXT, over_odds INTEGER, under_odds INTEGER, p_over_fair REAL, p_over_raw REAL,
            p_over_platt REAL, books_at_line INTEGER, selection TEXT, model_version TEXT, as_of TEXT);""")
    conn.execute("INSERT INTO players VALUES (1, 'Pat Test')")
    conn.executemany("INSERT INTO player_forward_platt VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", [
        ('r1', 'G1', 'IND', 1, 'receptions', 4.5, 'rotowire:fanduel', -110, -110, 0.5, 0.45, 0.6, 2,
         'nearest_even_odds', 'v2-platt', 't'),
        ('r1', 'G1', 'IND', 1, 'rushing_yards', 40.5, 'rotowire:fanduel', -115, -105, 0.51, 0.5, 0.48, 1,
         'nearest_even_odds', 'v2-platt', 't')])
    conn.commit()
    conn.close()
    rows = oracle.player_prop_comparison(path, 'G1')
    assert [r['market'] for r in rows] == ['receptions', 'rushing_yards']
    assert rows[0]['player'] == 'Pat Test'
    assert rows[0]['edge_platt'] == 0.1
    assert oracle.player_prop_comparison(path, 'NOPE') == []


def test_player_prop_comparison_refuses_a_database_without_the_table(tmp_path):
    path = tmp_path / 'empty.db'
    sqlite3.connect(path).close()
    with pytest.raises(ValueError, match='not readable'):
        oracle.player_prop_comparison(path, 'G1')


def test_streak_file_names_each_team_by_both_codes(tmp_path):
    path = tmp_path / 'codes.db'
    conn = sqlite3.connect(path)
    conn.executescript("""CREATE TABLE nfl_schedule (game_id TEXT, season INTEGER, game_type TEXT, gameday TEXT,
        gametime TEXT, home_team TEXT, away_team TEXT, home_score INTEGER, away_score INTEGER);""")
    conn.executemany("INSERT INTO nfl_schedule VALUES (?,?,?,?,?,?,?,?,?)", [
        ('W1', 2026, 'REG', '2026-11-08', '13:00', 'WSH', 'NYG', 20, 10),
        ('W2', 2026, 'REG', '2026-11-09', '13:00', 'LAR', 'ARI', 30, 6),
        ('T', 2026, 'REG', '2026-11-19', '20:15', 'HOU', 'IND', None, None)])
    conn.commit()
    conn.close()
    cutoff = oracle.datetime(2026, 11, 17, 12, 0, tzinfo=oracle.timezone.utc)
    payload, _ = oracle.build_streaks(path, cutoff, 'T')
    assert payload['teams']['WAS'] == payload['teams']['WSH'] == {'streak': 'W1'}
    assert payload['teams']['LA'] == payload['teams']['LAR'] == {'streak': 'W1'}


def test_delayed_inactive_does_not_exclude_walker_from_next_game():
    from datetime import datetime
    oracle._nfl_sequence_modules()
    import roster_preflight
    frozen_path = Path(__file__).resolve().parents[1] / (
        "docs/research/tnf-2026-12-03/snapshot/prospective-merged.json")
    frozen = json.loads(frozen_path.read_text())
    snap = frozen["pregame_snapshot"]
    walker = "00-0038134"
    original = next(p for p in snap["roster_resolution"]["away"]["players"]
                    if p["gsis_id"] == walker)
    assert original["exclusion_reason"] == "injury_out"
    kickoff = datetime.fromisoformat(snap["schedule"]["scheduled_kickoff_utc"].replace("Z", "+00:00"))
    # Limit the regression to KC; unrelated team evidence is not reinterpreted.
    report = snap["rosters"]["away"]["injury_report"]
    kc = [r for r in report["players"] if r.get("team") == "KC"]
    retained, unscoped = oracle.split_unscoped_inactives(kc, {"KC": kickoff})
    assert any(r["gsis_id"] == walker for r in unscoped)
    assert any(r["gsis_id"] == "00-0036557" for r in retained)
    report["players"] = [r for r in report["players"] if r.get("team") != "KC"] + retained
    report["unscoped_inactives"] = unscoped
    resolved = roster_preflight.resolve(frozen)
    player = next(p for p in resolved["away"]["players"] if p["gsis_id"] == walker)
    assert player["official_eligible"] and player["projected_participant"]
    assert "injury_report_missing" in player["flags"]
    assert "unscoped_inactive_no_current_report" in player["flags"]


def test_inactive_window_preserves_current_and_reserve_labels():
    from datetime import datetime, timezone
    kickoff = datetime(2026, 12, 4, 1, 15, tzinfo=timezone.utc)
    def row(pid, status, date):
        return {"gsis_id": pid, "team": "KC", "rotowire_status": status,
                "report_status": "Out", "published_utc": date}
    rows = [row("old", "INACTIVE", "2026-11-29T20:10:12+00:00"),
            row("current", "INACTIVE", "2026-12-03T23:45:00+00:00"),
            row("reserve", "IR-R", "2026-11-24T00:00:00+00:00"),
            row("out", "OUT", "2026-12-03T02:45:04+00:00")]
    keep, unknown = oracle.split_unscoped_inactives(rows, {"KC": kickoff})
    assert {p["gsis_id"] for p in keep} == {"current", "reserve", "out"}
    assert [p["gsis_id"] for p in unknown] == ["old"]
    keep, unknown = oracle.split_unscoped_inactives(rows, {})
    assert {p["gsis_id"] for p in unknown} == {"old", "current"}


def test_inactive_with_return_date_after_next_game_counts_as_out():
    """Week 15 2026: Henley (LAC, return 12-27) was posted 24h44m before the
    Thursday kickoff and Maye (NE, return 2027-01-03) eight days before his game.
    Both were out, and both were kept as active by the 24-hour window alone."""
    from datetime import datetime, timezone
    kickoff = datetime(2026, 12, 18, 1, 15, tzinfo=timezone.utc)  # Thu 12-17 20:15 ET
    def row(pid, date, ret=None):
        r = {"gsis_id": pid, "team": "LAC", "rotowire_status": "INACTIVE",
             "report_status": "Out", "published_utc": date}
        if ret:
            r["return_date"] = ret
        return r
    rows = [row("henley", "2026-12-17T00:31:23+00:00", "2026-12-27"),
            row("long", "2026-12-09T00:00:00+00:00", "2027-01-03"),
            row("back_for_game", "2026-12-09T00:00:00+00:00", "2026-12-17"),
            row("no_date", "2026-12-09T00:00:00+00:00")]
    keep, unknown = oracle.split_unscoped_inactives(rows, {"LAC": kickoff})
    assert {p["gsis_id"] for p in keep} == {"henley", "long"}
    assert all(p["scope"] == "return_date_after_next_game" for p in keep)
    assert {p["gsis_id"] for p in unknown} == {"back_for_game", "no_date"}
    # No known next game: a return date cannot scope the label.
    keep, unknown = oracle.split_unscoped_inactives(rows, {})
    assert not keep


def test_saved_fantasy_grade_distinguishes_missing_zero_and_inactive():
    from grade_nfl_opportunity_fantasy import saved_run_grade
    con = sqlite3.connect(":memory:")
    con.executescript("""
        CREATE TABLE nfl_fantasy_projection_runs(run_id TEXT, league TEXT, season INT,
            week INT, as_of TEXT, model_version TEXT);
        CREATE TABLE nfl_fantasy_projections(run_id TEXT, game_id TEXT, league TEXT,
            season INT, week INT, player_id INT, team TEXT, scoring_format TEXT,
            fantasy_points REAL, p_available REAL);
        CREATE TABLE player_game_logs(player_id INT, team TEXT, stats TEXT,
            league TEXT, season INT, game_id TEXT, source TEXT);
        CREATE TABLE nfl_snap_counts(player_id INT, team TEXT, off_snaps INT,
            def_snaps INT, st_snaps INT, season INT, week INT);
    """)
    gid = "2026_13_KC_LA"
    con.execute("INSERT INTO nfl_fantasy_projection_runs VALUES (?,?,?,?,?,?)",
                ("r", "nfl", 2026, 13, "2026-12-02T00:00:00Z", "opportunity-fantasy-v1"))
    for pid in range(1, 6):
        for fmt in ("standard", "half_ppr", "ppr"):
            con.execute("INSERT INTO nfl_fantasy_projections VALUES (?,?,?,?,?,?,?,?,?,?)",
                        ("r", gid, "nfl", 2026, 13, pid, "KC", fmt, 4.0, 0.5))
    stats = {"att": 0, "carries": 2, "rush_yds": 30, "rush_td": 0,
             "targets": 0, "fum_lost": 0}
    con.execute("INSERT INTO player_game_logs VALUES (?,?,?,?,?,?,?)",
                (1, "KC", json.dumps(stats), "nfl", 2026, gid, "nflverse_weekly"))
    con.executemany("INSERT INTO nfl_snap_counts VALUES (?,?,?,?,?,?,?)",
                    [(1, "KC", 10, 0, 0, 2026, 13),
                     (2, "KC", 10, 0, 0, 2026, 13),
                     (5, "KC", 4, 0, 0, 2026, 13)])
    evidence = {"game_id": gid, "players": [
        {"player_id": 2, "team": "KC", "played": True,
         "verified_zero_scoring": True, "source": "fixture verified complete box score"},
        {"player_id": 3, "team": "KC", "played": False, "source": "fixture gamebook inactive"}]}
    before = con.total_changes
    result = saved_run_grade(con, "r", gid, evidence)
    assert con.total_changes == before
    assert result["coverage"]["played"] == 3
    assert result["coverage"]["did_not_play"] == 1
    assert result["coverage"]["unknown_participation"] == 1
    assert result["coverage"]["missing_actual_scoring"] == 2
    standard = result["scoring_formats"]["standard"]
    assert standard["unconditional"]["n"] == 3
    assert standard["unconditional"]["mae"] == 3.0
    assert standard["availability_conditional_played"]["n"] == 2
    assert standard["availability_conditional_played"]["mae"] == 6.5
    evidence["players"][0]["played"] = False
    with pytest.raises(ValueError, match="contradicts actual activity"):
        saved_run_grade(con, "r", gid, evidence)
    con.close()
