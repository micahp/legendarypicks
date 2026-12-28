"""Offline tests. No publisher requests, including on missing snapshots."""
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

import espn_client
import nfl_highlights as nfl
from routers.games import game_detail
from settlement import stored_summary

EVENT = "401873127"
SLUG = "falcons-at-commanders-2026-reg-15"


def tile(key, ids, **extra):
    item = dict(id=key, clipType="In Game Highlight", playIds=ids,
                tags=[dict(slug=SLUG, externalSourceName="games", gameId="a")],
                title="Hellams interception", authorizations={"free": [{}]},
                webLink="https://www.nfl.com/videos/" + key)
    item.update(extra)
    return {"mediaObject": item}


def page(*items):
    data = {"playlistProps": {"highlights": items}}
    query = {"state": {"data": {"data": data}}}
    frame = ["$", "component", None, {"state": {"queries": [query]}}]
    return "<script>self.__next_f.push(" + json.dumps([1, "a:" + json.dumps(frame)]) + ")</script>"


class Highlights(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        db = Path(tmp.name) / "picks.db"
        self.db = db
        self.enterContext(patch.object(nfl, "DB", db))
        self.enterContext(patch.object(game_detail, "_db", lambda: sqlite3.connect(db)))
        self.fetch = self.enterContext(patch.object(espn_client._FETCHER, "fetch", side_effect=AssertionError))
        self.addCleanup(self.fetch.assert_not_called)
        self.con = sqlite3.connect(db)
        self.addCleanup(self.con.close)
        self.con.execute("CREATE TABLE scoreboard_snapshots(league,game_id,payload,fetched_at)")
        self.game = {"game_id": EVENT, "state": "in", "season_type": 2,
                     "season_year": 2026, "season_week": 15,
                     "home": {"nickname": "Commanders"}, "away": {"nickname": "Falcons"}}
        self.con.execute("INSERT INTO scoreboard_snapshots VALUES ('nfl',?,?,0)", (EVENT, json.dumps(self.game)))
        self.con.commit()

    def test_two_interceptions_same_players_and_corrected_title(self):
        data = page(tile("deep", ["2886"]), tile("late", ["4114"]),
                    tile("deep", ["2886"], title="Updated"))
        clips = nfl.catalog(data + data, SLUG, EVENT)
        self.assertEqual({c["playId"]: c["title"] for c in clips},
                         {EVENT+"2886": "Updated", EVENT+"4114": "Hellams interception"})

    def test_restrictions_and_ambiguity(self):
        data = page(tile("multi", ["1", "2"]), tile("game", [], clipType="Game Highlight"),
                    tile("restricted", ["1"], authorizations={}), tile("wrong", ["1"], tags=[]),
                    tile("bad", ["1"], webLink="https://unrelated.example/videos/a"),
                    tile("preview", [], clipType="Preview"))
        self.assertEqual([None, None], [c["playId"] for c in nfl.catalog(data, SLUG, EVENT)])
        with self.assertRaises(ValueError):
            nfl.catalog(data, "other-game", EVENT)

    def test_local_only_live_refresh_removal_and_failure(self):
        self.assertIsNone(game_detail.nfl_highlights(EVENT)["checkedAt"])
        with patch.object(nfl, "urlopen") as call:
            response = call.return_value.__enter__.return_value
            response.geturl.return_value = "https://www.nfl.com/games/" + SLUG
            response.read.return_value = page(tile("late", ["4114"])).encode()
            nfl.collect(self.con, EVENT)
            for _ in range(10):
                self.assertEqual(game_detail.nfl_highlights(EVENT)["clips"][0]["playId"], EVENT+"4114")
            call.assert_called_once()
            response.read.return_value = b"<html>unavailable</html>"
            with self.assertRaises(ValueError):
                nfl.collect(self.con, EVENT)
            self.assertEqual(len(nfl.read(EVENT)["clips"]), 1)
            response.read.return_value = page().encode()
            nfl.collect(self.con, EVENT)
            self.assertEqual(nfl.read(EVENT)["clips"], [])
            self.assertIsNotNone(nfl.read(EVENT)["checkedAt"])

    def test_stored_final_reuses_play_identity(self):
        stored_summary.ensure_table(self.con)
        payload = {"header": {"id": EVENT}, "plays": [{"id": EVENT+"4114", "period":{"number":4}}]}
        self.con.execute("INSERT INTO game_summaries VALUES('nfl',?,?,'post',1,'now','test')",
                         (EVENT, json.dumps(payload)))
        self.con.commit()
        pbp = game_detail.get_game_playbyplay("nfl", EVENT)
        self.assertEqual(pbp["periods"][0]["plays"][0]["playId"], EVENT+"4114")

    def test_cold_pbp_still_only_uses_original_call(self):
        with patch.object(espn_client, "summary", return_value={"plays": [{"id": "123"}]}) as upstream:
            game_detail.get_game_playbyplay("nfl", EVENT)
            game_detail.nfl_highlights(EVENT)
            upstream.assert_called_once_with("nfl", EVENT)
