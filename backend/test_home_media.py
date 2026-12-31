import datetime as dt
import json
import os
import tempfile
import unittest
from unittest.mock import patch

import home_reels as reels
from home_play_context import attach


class Reels(unittest.TestCase):
    game = dict(game_id="401", league="nba", state="post", start_time="2026-12-03T01:00Z",
                away=dict(nickname="Lakers"), home=dict(nickname="Pelicans"))
    title = "LAKERS at PELICANS | FULL GAME HIGHLIGHTS | December 2, 2026"
    playable = b'{"playabilityStatus":{"status":"OK","playableInEmbed":true}}'

    def feed(self, league="nba", root=None, author="NBA", entries=None):
        channel = reels.CHANNELS[league]
        # YouTube's feed root lists the channel without "UC" (seen Dec 30); entries keep it.
        root = channel[2:] if root is None else root
        entries = entries or [("abcdefghijk", self.title)]
        body = "".join(f"<entry><yt:videoId>{v}</yt:videoId><yt:channelId>{channel}</yt:channelId><title>{t}</title></entry>" for v, t in entries)
        return (f'<feed xmlns="http://www.w3.org/2005/Atom" xmlns:yt="http://www.youtube.com/xml/schemas/2015">'
                f'<yt:channelId>{root}</yt:channelId><author><name>{author}</name></author>{body}</feed>').encode()

    def fetch(self, url, watch=None, league="nba"):
        if "oembed" in url:
            return json.dumps({"type": "video", "author_name": league.upper(), "thumbnail_url": "https://i.ytimg.com/vi/x/hqdefault.jpg"}).encode()
        if "/watch?" in url:
            return watch if watch is not None else self.playable
        return self.feed(league, author=league.upper())

    def test_feed_root_without_uc_is_the_official_channel(self):
        report = {}
        rows = list(reels.collect("nba", [self.game], self.fetch, report))
        self.assertEqual(rows[0]["playback"], {"kind": "youtube", "id": "abcdefghijk"})
        self.assertEqual({k: report[k] for k in ("discovered", "matched", "playable", "link_only", "eligible")},
                         {"discovered": 1, "matched": 1, "playable": 1, "link_only": 0, "eligible": 1})
        self.assertTrue(reels.same_channel("WJ2lWNubArHWmf3FIHbfcQ", "UCWJ2lWNubArHWmf3FIHbfcQ"))
        with self.assertRaises(ValueError):
            list(reels.collect("nba", [self.game], lambda u: self.feed(root="UCsomeoneElse0000000000")))
        with self.assertRaises(ValueError):
            list(reels.collect("nba", [self.game], lambda u: self.feed(author="Fan Uploads")))

    def test_embedding_off_or_unknown_makes_a_link_not_a_player(self):
        for page in (b'{"playabilityStatus":{"status":"OK","playableInEmbed":false}}',
                     b'{"playabilityStatus":{"status":"UNPLAYABLE","playableInEmbed":true}}', b"<html></html>"):
            report = {}
            rows = list(reels.collect("nba", [self.game], lambda u: self.fetch(u, watch=page), report))
            self.assertEqual(rows[0]["playback"], {"kind": "link"})
            self.assertEqual(rows[0]["source_url"], "https://www.youtube.com/watch?v=abcdefghijk")
            self.assertEqual((report["playable"], report["link_only"]), (0, 1))

    def test_snapshot_keeps_playable_and_link_only_reels_and_expires(self):
        now = dt.datetime.now(dt.timezone.utc)
        with tempfile.TemporaryDirectory() as root, patch.dict(os.environ, {"LP_HOME_REELS": root + "/clips.json"}):
            play = list(reels.collect("nba", [self.game], self.fetch))[0]
            link = dict(list(reels.collect("nba", [dict(self.game, game_id="402")],
                                           lambda u: self.fetch(u, watch=b"{}")))[0], clip_id="bcdefghijkl",
                        source_url="https://www.youtube.com/watch?v=bcdefghijkl")
            forged = dict(play, clip_id="cdefghijklm", playback={"kind": "youtube", "id": "zzzzzzzzzzz"},
                          source_url="https://www.youtube.com/watch?v=cdefghijklm")
            reels.location().write_text(json.dumps([dict(r, verified=now.isoformat()) for r in (play, link, forged)]))
            slate = [self.game, dict(self.game, game_id="402")]
            self.assertEqual(sorted(r["playback"]["kind"] for r in reels.read(slate, now)), ["link", "youtube"])
            self.assertFalse(reels.read([dict(self.game, game_id="403")], now))
            self.assertFalse(reels.read(slate, now + dt.timedelta(days=1)))

    def test_nhl_title_and_date(self):
        game = dict(self.game, league="nhl", away=dict(nickname="Oilers"), home=dict(nickname="Capitals"))
        self.assertTrue(reels.matches("Oilers vs. Capitals | NHL Highlights | Dec 2, 2026", game))
        self.assertFalse(reels.matches("Oilers vs. Capitals | NHL Highlights | Dec 12, 2026", game))
        # A stored NHL final with abbreviations and a calendar day cannot be matched until filled.
        bare = dict(game, start_time="2026-12-02", away={"abbrev": "EDM"}, home={"abbrev": "WSH"})
        self.assertFalse(reels.matches("Oilers vs. Capitals | NHL Highlights | Dec 2, 2026", bare))

    def test_nhl_final_names_and_start_come_from_the_stored_summary(self):
        import sqlite3
        import home_edition
        summary = {"header": {"competitions": [{"date": "2026-12-30T00:00Z", "competitors": [
            {"homeAway": "home", "team": {"abbreviation": "MTL", "displayName": "Montreal Canadiens", "name": "Canadiens"}},
            {"homeAway": "away", "team": {"abbreviation": "CBJ", "displayName": "Columbus Blue Jackets", "name": "Blue Jackets"}}]}]}}
        with tempfile.TemporaryDirectory() as root:
            db = root + "/picks.db"
            con = sqlite3.connect(db)
            from settlement import stored_summary
            stored_summary.ensure_table(con)
            con.execute("INSERT INTO game_summaries VALUES('nhl','401893019',?,'post',1,'2026-12-30T04:00Z','test')", (json.dumps(summary),))
            con.commit(); con.close()
            # Shaped like GET /api/nhl/games?date=2026-12-29 for that game (real row, Dec 30).
            row = {"league": "nhl", "game_id": "401893019", "state": "post", "start_time": "2026-12-29",
                   "home": {"abbrev": "MTL", "score": 3.0}, "away": {"abbrev": "CBJ", "score": 4.0}, "flag": None}
            filled = reels.fill_from_db([row], db)[0]
            self.assertEqual((filled["home"]["nickname"], filled["away"]["nickname"], filled["start_time"]),
                             ("Canadiens", "Blue Jackets", "2026-12-30T00:00Z"))
            self.assertTrue(reels.matches("Blue Jackets at Canadiens | NHL Highlights | December 29, 2026", filled))
            # A summary for other clubs fills nothing.
            other = dict(row, home={"abbrev": "TOR"}, away={"abbrev": "LA"})
            self.assertNotIn("name", reels.fill_from_db([other], db)[0]["home"])
            self.assertIsNone(home_edition.summary_meta({"header": {"competitions": [{"date": "2026-12-29"}]}}))

    def test_reject_ambiguous_wrong_day_wrong_game_and_blocked(self):
        for games in [[self.game] * 2, [dict(self.game, state="in")],
                      [dict(self.game, start_time="2026-12-04T01:00Z")],
                      [dict(self.game, home={"name": "Miami Heat"})]]:
            self.assertFalse(list(reels.collect("nba", games, self.fetch)))
        def blocked(url):
            if "oembed" in url:
                raise OSError("unavailable")
            return self.fetch(url)
        report = {}
        self.assertFalse(list(reels.collect("nba", [self.game], blocked, report)))
        self.assertEqual(report["rejected"], {"private, removed or blocked": 1})


class Plays(unittest.TestCase):
    def test_td_and_conversion_stay_separate(self):
        clips = [{"playId": key} for key in ("1112", "1113", "2")]
        def play(key, away, kind):
            return dict(id=key, awayScore=away, homeScore=21, period={"number": 4},
                        clock={"displayValue": "0:55"}, type={"text": kind})
        plays = [play("1111", 7, "Rush"), play("1112", 13, "Passing Touchdown"), play("1113", 14, "XP")]
        attach(plays, clips)
        self.assertEqual(clips[0]["playScore"]["before"]["away"], 7)
        self.assertTrue(clips[0]["playScore"]["touchdown"])
        self.assertEqual(clips[1]["playScore"]["before"]["away"], 13)
        self.assertNotIn("playScore", clips[2])
        unverified = [{"playId": "1112"}]
        attach([{}, plays[1]], unverified)
        self.assertNotIn("playScore", unverified[0])
        attach(plays + plays, unverified)
        self.assertNotIn("playScore", unverified[0])
