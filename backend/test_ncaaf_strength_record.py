#!/usr/bin/env python3
"""College football's season record comes from the publisher's `overall` W-L.

Reported by Micah 2026-12-29 on NCAAF 401874425 (Oklahoma State at Clemson,
bowl game): the game page showed "1-null" under both teams. The detail
endpoint's `strength` rows read wins=1, losses=None for both, while our own
conference standings (which parse the `overall` displayValue) had both at 8-4.

CFB's /standings entries carry no `losses` stat and a `wins` stat that is not
the season record, so the generic `_team_strength_rows` reader paired a wrong
win count with a missing loss count. The payloads below are in that shape: a
bare `wins` stat, no `losses`, and the record in `overall`.
"""
import os
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import espn_client as espn  # noqa: E402


def cfb_entry(abbrev, name, overall, wins_stat, streak, diff_stat):
    return {
        "team": {"abbreviation": abbrev, "displayName": name},
        "stats": [
            {"name": "wins", "value": wins_stat, "displayValue": str(wins_stat)},
            {"name": "differential", "value": diff_stat},
            {"name": "overall", "displayValue": overall},
            {"name": "streak", "displayValue": streak},
        ],
    }


CFB_STANDINGS = {
    "children": [
        {"name": "Atlantic Coast Conference", "standings": {"entries": [
            cfb_entry("CLEM", "Clemson Tigers", "8-4", 1, "W2", -59.0),
        ]}},
        {"name": "Big 12 Conference", "standings": {"entries": [
            cfb_entry("OKST", "Oklahoma State Cowboys", "8-4", 1, "W2", -20.0),
        ]}},
    ],
}


class NcaafStrengthRecord(unittest.TestCase):
    def setUp(self):
        patch = mock.patch.object(espn, "_get", return_value=CFB_STANDINGS)
        patch.start()
        self.addCleanup(patch.stop)

    def test_game_401874425_teams_carry_their_published_record(self):
        # The detail endpoint's _strength_for reads these rows from
        # team_strength_map and matches the context's team names against them.
        smap = espn.team_strength_map("ncaaf")
        for abbrev, name in (("CLEM", "Clemson Tigers"), ("OKST", "Oklahoma State Cowboys")):
            row = smap[abbrev]
            self.assertEqual(row["name"], name)
            self.assertEqual((row["wins"], row["losses"]), (8, 4), name)

    def test_win_pct_follows_the_published_record(self):
        row = espn.team_strength_map("ncaaf")["CLEM"]
        self.assertAlmostEqual(row["win_pct"], 8 / 12, places=4)

    def test_the_bare_differential_is_not_served_as_the_season_margin(self):
        # /api/ncaaf/strength served CLEM -59 and OKST -20 on Dec 29 2026. Their
        # 2026 finals on our schedule pages add up to +18 (251-233) and +130
        # (501-371). The bare stat is not the season margin, so none is served.
        smap = espn.team_strength_map("ncaaf")
        self.assertIsNone(smap["CLEM"]["differential"])
        self.assertIsNone(smap["OKST"]["differential"])

    def test_streak_is_copied_as_published(self):
        # W2 is right for both: Clemson beat Duke and South Carolina, Oklahoma
        # State beat Arizona State and Kansas to close the regular season.
        smap = espn.team_strength_map("ncaaf")
        self.assertEqual(smap["CLEM"]["streak"], "W2")
        self.assertEqual(smap["OKST"]["streak"], "W2")

    def test_no_published_record_stays_absent(self):
        source = {"children": [{"name": "Big 12 Conference", "standings": {"entries": [{
            "team": {"abbreviation": "OKST", "displayName": "Oklahoma State Cowboys"},
            "stats": [{"name": "wins", "value": 1}],
        }]}}]}
        with mock.patch.object(espn, "_get", return_value=source):
            row = espn.team_strength_map("ncaaf")["OKST"]
        self.assertIsNone(row["losses"])

    def test_leagues_with_a_losses_stat_keep_it(self):
        source = {"children": [{"name": "East", "standings": {"entries": [{
            "team": {"abbreviation": "BOS", "displayName": "Boston Celtics"},
            "stats": [
                {"name": "wins", "value": 50}, {"name": "losses", "value": 32},
                {"name": "winPercent", "value": 0.61},
                {"name": "pointDifferential", "value": 4.2},
                {"name": "overall", "displayValue": "50-32"},
            ],
        }]}}]}
        with mock.patch.object(espn, "_get", return_value=source):
            row = espn.team_strength_map("nba")["BOS"]
        self.assertEqual((row["wins"], row["losses"], row["win_pct"]), (50, 32, 0.61))
        self.assertEqual(row["differential"], 4.2)


if __name__ == "__main__":
    unittest.main()
