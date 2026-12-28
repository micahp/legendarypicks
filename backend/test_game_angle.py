import json
import sqlite3

import pytest

import game_angle as ga
import story_lead as sl


def game(x=2.0, y=8.0, **kwargs):
    return {**dict(state='post', away=dict(abbrev='PIT', score=x),
                   home=dict(abbrev='CAR', score=y)), **kwargs}


def test_score_and_identity_guards():
    for value in (None, -1, 1.5, False, 'nan'):
        assert ga.choose('nhl', game(value)) is None
    for state in ['pre', 'cancelled', 'unknown']:
        assert ga.choose('nhl', game(state=state)) is None
    assert ga.choose('nhl', game(status_detail='Postponed')) is None
    assert ga.choose('nhl', game(completed=False)) is None
    assert ga.choose('nhl', game(state='in'))['phase'] == 'live'
    assert ga.choose('mls', game(1, 1))['kind'] == 'score'
    assert ga.choose('wc', game(2, 1, status_detail='Final on penalties'))['kind'] == 'score'


@pytest.mark.parametrize('lg', sorted(set(sl.FEATURE_MARKETS) | {'unl', 'friendlies'}))
def test_league_can_select_a_final_without_a_preview(lg):
    assert ga.choose(lg, game())['phase'] == 'final'


def test_performances_must_match_winner_and_sport():
    players = [('1', 'A', 'PIT', 'points', 50), ('2', 'B', 'CAR', 'points', 41)]
    assert ga.choose('nba', game(109, 117), players)['headline'].startswith('B scores 41')
    assert ga.choose('nhl', game(), players)['kind'] == 'scoring'
    assert ga.choose('mlb', game(0, 5))['kind'] == 'shutout'
    for lg in ('ncaaf', 'nfl'):
        assert ga.choose(lg, game(17, 24), [('1','A','CAR','rushing_yards',128)])['kind'] == 'player'


def test_same_board_sweep_vs_shift():
    sweep = sl._windows([0]*5 + [1]*7 + [0]*8, .5)
    shift = sl._windows([1]*4 + [0]*2 + [1] + [0]*13, .5)
    assert sl._legacy_score(sweep) > sl._legacy_score(shift)
    assert sl._score(sweep) < sl._score(shift)
    assert sl._score(sl._windows([2]*20, 2)) == 0


def test_published_line_never_moves():
    featured = dict(player='A', player_id=1, team='PIT', market='points',
                    market_label='Points', line=10.5)
    stats = [('1','A','PIT','points',8)]
    assert ga.resolution('nba', featured, stats)['side'] == 'under'
    assert ga.resolution('nba', dict(featured, line=8), stats)['side'] == 'push'
    assert ga.resolution('nba', dict(featured, team='CAR'), stats) is None
    assert ga.resolution('nba', featured, []) is None


def test_route_read_and_conflicting_settlements(tmp_path, monkeypatch):
    from routers import game_extras
    db = tmp_path / 'stories.db'

    def connect():
        con = sqlite3.connect(db)
        con.row_factory = sqlite3.Row
        return con

    monkeypatch.setattr(game_extras, '_db', connect)
    con = connect()
    sl._ensure(con)
    con.executescript("""
        CREATE TABLE scoreboard_snapshots(league,game_date,game_id,state,start_time,payload,fetched_at);
        CREATE TABLE prop_games(id,league,espn_event_id);
        CREATE TABLE players(id,name,team);
        CREATE TABLE props(id,game_id,player_id,market);
        CREATE TABLE prop_results(prop_id,actual_value,settled_at);
        INSERT INTO players VALUES(26135,'Kaedan Korczak','PIT');
        INSERT INTO prop_games VALUES(1,'nhl','401892999'),(2,'nba','401892999');
        INSERT INTO props VALUES(1,1,26135,'points'),(2,2,26135,'points'),(3,1,26135,'points');
        INSERT INTO prop_results VALUES(1,0,'done'),(2,30,'done'),(3,NULL,'void');
    """)
    featured = dict(player_id=26135, player='Kaedan Korczak', team='PIT', market='points',
                    market_label='Points', line=.5, last_five=[dict(value=0)]*5)
    con.execute("INSERT INTO game_story_lead(league,game_id,payload) VALUES('nhl','401892999',?)",
                (json.dumps(dict(featured=featured)),))
    con.execute("INSERT INTO scoreboard_snapshots VALUES('nhl','2026-12-26','401892999','post',NULL,?,NULL)",
                (json.dumps(game()),))
    con.commit()
    assert ga.detail_id(con,'nhl','2026-12-26',game(2,8)) == '401892999'
    read = lambda: game_extras.game_story_lead('nhl','401892999')
    result = read()
    assert result['current']['scores'] == [2,8]
    assert result['current']['resolution']['continued']
    assert result['lead']['featured'] == featured
    con.execute("UPDATE prop_results SET actual_value=1 WHERE prop_id=3")
    con.execute("INSERT INTO scoreboard_snapshots VALUES('nhl','2026-12-26','other','post',NULL,?,NULL)",
                (json.dumps(game()),))
    con.commit()
    assert ga.detail_id(con,'nhl','2026-12-26',game()) is None
    assert read()['current']['resolution'] is None
    con.close()
