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

    def fetch(self, url):
        if "oembed" in url:
            return b'{"type": "video", "author_name": "NBA"}'
        return (f'<feed xmlns="http://www.w3.org/2005/Atom" xmlns:yt="http://www.youtube.com/xml/schemas/2015">'
                f'<entry><yt:videoId>abcdefghijk</yt:videoId><yt:channelId>{reels.CHANNELS["nba"]}</yt:channelId>'
                f'<title>{self.title}</title></entry></feed>').encode()

    def test_official_video_and_expiry(self):
        now = dt.datetime.now(dt.timezone.utc)
        with tempfile.TemporaryDirectory() as root, patch.dict(os.environ, {"LP_HOME_REELS": root + "/clips.json"}):
            rows = list(reels.collect("nba", [self.game], self.fetch))
            self.assertEqual(rows[0]["playback"], {"kind": "youtube", "id": "abcdefghijk"})
            reels.location().write_text(json.dumps([dict(rows[0], verified=now.isoformat())]))
            self.assertEqual(len(reels.read([self.game], now)), 1)
            self.assertFalse(reels.read([dict(self.game, game_id="402")], now))
            self.assertFalse(reels.read([self.game], now + dt.timedelta(days=1)))

    def test_nhl_title_and_date(self):
        game = dict(self.game, league="nhl", away=dict(nickname="Oilers"), home=dict(nickname="Capitals"))
        self.assertTrue(reels.matches("Oilers vs. Capitals | NHL Highlights | Dec 2, 2026", game))
        self.assertFalse(reels.matches("Oilers vs. Capitals | NHL Highlights | Dec 12, 2026", game))

    def test_reject_ambiguous_wrong_day_wrong_game_and_blocked(self):
        for games in [[self.game] * 2, [dict(self.game, state="in")],
                      [dict(self.game, start_time="2026-12-04T01:00Z")],
                      [dict(self.game, home={"name": "Miami Heat"})]]:
            self.assertFalse(list(reels.collect("nba", games, self.fetch)))
        def blocked(url):
            if "oembed" in url:
                raise OSError("unavailable")
            return self.fetch(url)
        self.assertFalse(list(reels.collect("nba", [self.game], blocked)))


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
