"""Offline tests. Field names follow the stored final of event 401873154."""
import copy
import datetime as dt
import sqlite3
import unittest
from unittest.mock import patch

import editorial_images
import nfl_recap as recap

NOW = dt.datetime(2026, 12, 28, 12, tzinfo=dt.timezone.utc)
AWAY = {"id": "30", "abbreviation": "JAX", "name": "Jaguars", "color": "007487"}
HOME = {"id": "6", "abbreviation": "DAL", "name": "Cowboys", "color": "002a5c"}


def play(text, away, home, team=AWAY, period=4):
    return dict(text=text, awayScore=away, homeScore=home, team={"id": team["id"]},
                period={"number": period}, clock={"displayValue": "11:58"})


def final(plays, away="30", home="24"):
    return {"scoringPlays": plays, "header": {"competitions": [{"competitors": [
        dict(homeAway="home", team=HOME, score=home, winner=int(home) > int(away)),
        dict(homeAway="away", team=AWAY, score=away, winner=int(away) > int(home))]}]},
        "boxscore": {"players": [{"team": {"id": "30"}, "statistics": [{"athletes": [
            {"athlete": {"id": "4360310", "displayName": "Trevor Lawrence"}}]}]}]}}


GAME = final([
    play("Cam Little 55 Yd Field Goal", 17, 10), play("George Pickens 13 Yd pass from Dak Prescott (Brandon Aubrey Kick)", 17, 17, HOME),
    play("Brevyn Spann-Ford 5 Yd pass from Dak Prescott (Brandon Aubrey Kick)", 20, 24, HOME),
    play("Ameer Abdullah 7 Yd pass from Trevor Lawrence (Cam Little Kick)", 27, 24),
    play("Cam Little 54 Yd Field Goal", 30, 24)])


def video(**extra):
    item = {"id": 5, "headline": "Go-ahead TD", "duration": 23, "originalPublishDate": "2026-12-28T04:16:27Z",
            "timeRestrictions": {"embargoDate": "2026-12-28T04:16:00Z", "expirationDate": "2026-12-30T04:16:00Z"},
            "links": {"web": {"href": "https://www.espn.com/video/clip/_/id/5/go-ahead-td"},
                      "source": {"href": "https://media.example/5.mp4"}}}
    item.update(extra)
    return item


class Recap(unittest.TestCase):
    def setUp(self):
        self.con = sqlite3.connect(":memory:")
        self.addCleanup(self.con.close)
        self.con.execute("CREATE TABLE players(id, league, espn_id)")
        self.con.execute("INSERT INTO players VALUES(13234, 'nfl', '4360310')")

    def headline(self, summary):
        with patch.object(editorial_images, "load_catalog", return_value=[]):
            return recap.recap(self.con, summary)["headline"]

    def test_headline_is_the_score_that_put_the_winner_ahead_for_good(self):
        self.assertEqual(self.headline(GAME),
                         "Ameer Abdullah’s 7-yard touchdown catch lifts Jaguars past Cowboys, 30-24")

    def test_headline_other_scores_and_plain_fallback(self):
        for text, want in (("Travis Etienne Jr. 18 Yd Rush (Cam Little Kick)", "Travis Etienne Jr.’s 18-yard touchdown run lifts"),
                           ("Cam Little 54 Yd Field Goal", "Cam Little’s 54-yard field goal lifts"),
                           ("Montaric Brown 30 Yd Interception Return (Cam Little Kick)", "Jaguars beat Cowboys, 7-0")):
            self.assertTrue(self.headline(final([play(text, 7, 0)], "7", "0")).startswith(want), text)

    def test_scoring_list_that_misses_the_final_score_names_no_play(self):
        cut = copy.deepcopy(GAME)
        cut["scoringPlays"].pop()
        self.assertEqual(self.headline(cut), "Jaguars beat Cowboys, 30-24")
        self.assertEqual(self.headline(final([])), "Jaguars beat Cowboys, 30-24")

    def test_early_lead_that_held_is_not_called_the_winner(self):
        early = final([play("Cam Little 24 Yd Field Goal", 3, 0, period=1),
                       play("Bhayshul Tuten 18 Yd Rush (Cam Little Kick)", 10, 0)], "10", "0")
        self.assertEqual(self.headline(early), "Jaguars beat Cowboys, 10-0")
        self.assertEqual(recap.recap(self.con, early)["play"]["period"], 1)

    def test_tie_has_no_recap(self):
        self.assertIsNone(recap.recap(self.con, final([], "24", "24")))

    def test_photo_is_looked_up_by_espn_id_and_catalog_failure_keeps_the_page(self):
        image = {"id": "a", "url": "/editorial/a.jpg"}
        with patch.object(editorial_images, "resolve", return_value={"image": image}) as resolve:
            self.assertEqual(recap.recap(self.con, GAME)["image"]["alt"], "Trevor Lawrence")
        resolve.assert_called_once_with(None, dict(league="nfl", player="13234", team="JAX", opponent="DAL", slot="hero"))
        with patch.object(editorial_images, "resolve", side_effect=editorial_images.CatalogUnavailable):
            self.assertIsNone(recap.recap(self.con, GAME)["image"])

    def test_espn_clips_are_page_links_inside_their_window(self):
        clip, = recap.espn_clips({"videos": [video()]}, NOW)
        self.assertEqual((clip["url"], clip["playId"], clip["source"]),
                         ("https://www.espn.com/video/clip/_/id/5/go-ahead-td", None, "ESPN"))
        self.assertNotIn("mp4", str(clip))
        self.assertEqual([], recap.espn_clips({"videos": [video()]}, NOW + dt.timedelta(days=2)))
        bad = [video(id=6), video(links={}), video(timeRestrictions={}), video(headline=""), None, video(originalPublishDate=None),
               video(links={"web": {"href": "https://elsewhere.example/video/clip/_/id/5"}})]
        self.assertEqual([], recap.espn_clips({"videos": bad}, NOW))
        self.assertEqual([], recap.espn_clips({}, NOW))


if __name__ == "__main__":
    unittest.main()
