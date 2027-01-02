"""Replay real settlement and both collection reads against an isolated SQLite store."""
import asyncio
import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from threading import Barrier
from unittest.mock import patch

import pytest
import collectibles as core
import pack_rewards as rewards
import routers.games as games
from routers.games import predictions
from routers import collectibles as api
from test_sports_predict_api import _create_db, _connection, FakeRequest

NOW = core._iso_ms("2027-01-02T20:00Z")


@pytest.fixture
def db(tmp_path):
    path = tmp_path / 'test.db'
    _create_db(path)
    with closing(_connection(path)) as c:
        core.ensure_tables(c)
        c.execute(rewards.SCHEMA)
        for i in range(9):
            lg, gid = ['nba','nfl','nhl'][i%3], str(i)
            day = '2027-01-01'
            game = dict(state='post', away=dict(abbrev='A'+gid, score=3),
                        home=dict(abbrev='B'+gid, score=2))
            c.execute("INSERT INTO scoreboard_snapshots VALUES (?,?,?,?,?,?,?)",
                      (lg, day, gid, json.dumps(game), 'post', day+'T18:00Z', day))
        c.commit()
    with patch.object(core, 'now_ms', lambda: NOW), patch.object(api, '_db', lambda: _connection(path)), \
            patch.object(games, '_db', lambda: _connection(path)):
        yield path


def pick(db, sides, device='me'):
    with closing(_connection(db)) as c:
        for i, side in enumerate(sides):
            lg = ['nba','nfl','nhl'][i%3]
            c.execute("""INSERT INTO predictions
                (device_id, league, game_id, match_key, side, predicted_winner, created_at, lock_at)
                VALUES (?,?,?,?,?,?,?,?)""", (device, lg, str(i), lg+':'+str(i), side, side, 'x', NOW-i))
        c.commit()


def me():
    return json.loads(api.my_collectibles(None, None, 'me', None).body)


def buy(seq=0, cost=20):
    return asyncio.run(api.redeem_standard(FakeRequest(dict(sequence=seq, cost=cost)), 'me', None))


def test_settlement_to_open_no_double_spend(db):
    pick(db,'AA')
    pick(db,'B','other')
    assert me()['rewards']['balance'] == 0
    assert predictions.settle_sports_picks()['settled'] == 3
    assert me()['rewards']['balance'] == 25
    assert buy(cost=0).status_code == 409
    assert buy(cost=True).status_code == 400
    pack = json.loads(buy().body)['pack']
    assert pack['kind'] == 'standard'
    assert me()['cards'] == []
    assert me()['rewards']['balance'] == 5
    assert me()['rewards']['points'] == 2.5
    assert json.loads(buy().body)['pack']['code'] == pack['code']
    assert buy(1).status_code == 409
    assert api.open_pack(pack['code'],'other',None).status_code == 404
    with closing(_connection(db)) as c:
        code = c.execute('SELECT code FROM collectible_cards LIMIT 1').fetchone()[0]
        assert core.public_card(c, code) is None
    assert api.open_pack(pack['code'],'me',None).status_code == 200
    assert len(me()['cards']) == 3
    assert me()['rewards']['achievements'][-1]['earned']


def test_concurrent_replays_issue_one_pack(db):
    pick(db, 'AAAAA')
    predictions.settle_sports_picks()
    w = me()['rewards']
    assert w['free'] and w['balance'] == 60
    assert w['achievements'][3]['earned']
    assert buy().status_code == 409
    barrier = Barrier(2)
    def redeem(_):
        barrier.wait()
        return json.loads(buy(cost=0).body)['pack']['code']
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert len(set(pool.map(redeem, [1,2]))) == 1
    assert not me()['rewards']['free']
    assert me()['rewards']['balance'] == 60
    assert buy(1, 0).status_code == 409
    assert buy(1).status_code == 200
    assert me()['rewards']['balance'] == 40
    assert len(me()['packs']) == 2


def test_no_invented_cards_or_partial_debit(db):
    pick(db, 'AAA')
    predictions.settle_sports_picks()
    with closing(_connection(db)) as c:
        c.execute("DELETE FROM scoreboard_snapshots WHERE game_id>'2'")
        c.execute("UPDATE scoreboard_snapshots SET payload='{}' WHERE game_id='1'")
        c.commit()
    assert buy().status_code == 409
    assert me()['rewards']['spent'] == 0
    assert not me()['packs']


def test_other_ledgers_void_and_grade_corrections(db):
    pick(db, 'AA')
    predictions.settle_sports_picks()
    with closing(_connection(db)) as c:
        for table, key in [('ufc_picks','fight_key'),('esports_picks','match_key')]:
            c.execute(f'CREATE TABLE {table}(id INTEGER PRIMARY KEY,device_id,{key},result,points,lock_at,settled_at)')
            c.execute(f"INSERT INTO {table} VALUES(1,'me','a','win',1.25,?,?)", (NOW,NOW+200000))
            c.execute(f"INSERT INTO {table} VALUES(2,'me','b','void',NULL,?,?)", (NOW,NOW+200001))
        c.commit()
        assert me()['rewards']['balance'] == 55
        c.execute("UPDATE predictions SET result='loss',points=0")
        c.commit()
        assert me()['rewards']['balance'] == 25
        assert me()['rewards']['bonus'] == 0
