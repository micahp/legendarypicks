"""Offline tests for the free NFL recap photos (docs/specifications/NFL-RECAP-PHOTO-FALLBACKS.md).

The fixtures model the four December 27, 2026 recaps the spec names: Jaguars-Cowboys (Trevor
Lawrence), Raiders-Titans (Ashton Jeanty), Chargers-Dolphins (Ladd McConkey) and Ravens-Browns
(Justice Hill). Source files are synthetic Commons-shaped records: no network is used, and any
model call or outside request fails the test.
"""
import io
import json
import os
import random
import sqlite3
import tempfile
import unittest
import urllib.parse
import urllib.request
from pathlib import Path
from unittest.mock import patch

import editorial_images
import editorial_pipeline
import recap_photo_worker as worker
import recap_photos as rp

CC_BY = {"LicenseShortName": "CC BY 2.0", "LicenseUrl": "https://creativecommons.org/licenses/by/2.0",
         "Artist": "<a href='x'>All-Pro Reels</a>", "Copyrighted": "True"}


def picture(seed=1, w=1600, h=1067):
    """A sharp subject in the upper middle on a dark field: passes the local crop checks."""
    from PIL import Image
    rnd = random.Random(seed)
    im = Image.new("RGB", (w, h), (12, 14, 18))
    px = im.load()
    for y in range(int(h * 0.12), int(h * 0.62)):
        for x in range(int(w * 0.46), int(w * 0.66)):
            v = rnd.randint(40, 255)
            px[x, y] = (v, v // 2, 255 - v)
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=92)
    return buf.getvalue()


def evidence(source, lp_id, scene="game", teams=("BAL",), date="2024-12-21", verified=True, college=False,
             file=None, crops=True, subject_kind="player"):
    ok = {"ok": True, "focal": {"x": 50, "y": 30}, "sharpness": 900, "subject_share": 0.9, "cropped": True}
    return {"source_id": source, "provider": "commons", "lp_id": lp_id, "subject_kind": subject_kind,
            "page": f"https://commons.wikimedia.org/wiki/{source}", "file": file or f"recap-nfl-{source.split(':')[-1]}.jpg",
            "width": 1600, "height": 1067, "name": "Player",
            "license": {"ok": True, "attribution": "All-Pro Reels, CC BY 2.0, via Wikimedia Commons",
                        "url": CC_BY["LicenseUrl"], "name": "CC BY 2.0", "share_alike": False},
            "classification": {"verified": verified, "scene": scene, "teams": list(teams), "date": date,
                               "season": rp.nfl_season(date), "college": college,
                               "identity_reason": None if verified else "no evidence this file shows him",
                               **({"people": [], "wide": True} if subject_kind == "team" else {})},
            "crops": {s: dict(ok) if crops else {"ok": False, "reason": "soft"} for s in rp.SLOTS}}


class Rights(unittest.TestCase):
    def test_accepts_cc_by_by_sa_cc0_and_public_domain(self):
        self.assertTrue(rp.license_gate(CC_BY)["ok"])
        sa = rp.license_gate({**CC_BY, "LicenseShortName": "CC BY-SA 4.0",
                              "LicenseUrl": "https://creativecommons.org/licenses/by-sa/4.0"})
        self.assertTrue(sa["ok"] and sa["share_alike"] and sa["version"] == "4.0")
        self.assertEqual(rp.license_gate({"LicenseShortName": "CC0", "LicenseUrl": "http://creativecommons.org/publicdomain/zero/1.0/",
                                          "Copyrighted": "False"})["kind"], "cc0")
        self.assertTrue(rp.license_gate({"LicenseShortName": "Public domain", "Copyrighted": "False"})["ok"])

    def test_rejects_nc_nd_unclear_contradictory_and_credit_less(self):
        for meta, why in (
                ({**CC_BY, "LicenseShortName": "CC BY-NC 2.0", "LicenseUrl": "https://creativecommons.org/licenses/by-nc/2.0"}, "forbids"),
                ({**CC_BY, "LicenseShortName": "CC BY-ND 2.0", "LicenseUrl": "https://creativecommons.org/licenses/by-nd/2.0"}, "forbids"),
                ({**CC_BY, "LicenseUrl": "https://creativecommons.org/licenses/by/4.0"}, "contradicts"),
                ({**CC_BY, "LicenseUrl": "https://example.com/licenses/by/2.0"}, "no matching canonical link"),
                ({**CC_BY, "Artist": ""}, "no creator"),
                ({"LicenseShortName": "Public domain", "Copyrighted": "True"}, "marked copyrighted"),
                ({"LicenseShortName": "Fair use"}, "forbids"),
                ({}, "no machine-readable")):
            verdict = rp.license_gate(meta)
            self.assertFalse(verdict["ok"], meta)
            self.assertIn(why, verdict["reason"])


class Identity(unittest.TestCase):
    HILL = {"name": "Justice Hill", "qid": "Q1", "categories": ["Category:Justice Hill"]}

    def test_depicts_or_personal_category_plus_caption_verify(self):
        f = {"title": "File:Ravens at Browns 2024.jpg", "description": "Running back rushes", "categories": [],
             "depicts": ["Q1"], "date": "2024-12-21"}
        self.assertEqual(rp.classify(f, self.HILL)["method"], "depicts")
        f = {"title": "File:Justice Hill 43.jpg", "description": "Justice Hill rushes against the Cleveland Browns",
             "categories": ["Category:Justice Hill", "Category:Baltimore Ravens players"], "date": "2024-12-21 13:00"}
        who = rp.classify(f, self.HILL)
        self.assertEqual((who["method"], who["scene"], who["teams"], who["date"]),
                         ("category+caption", "game", ["BAL", "CLE"], "2024-12-21"))

    def test_a_filename_or_a_mention_among_several_players_is_not_enough(self):
        name_only = {"title": "File:Justice Hill.jpg", "description": "", "categories": ["Category:Football"]}
        self.assertFalse(rp.classify(name_only, self.HILL)["verified"])
        crowd = {"title": "File:Justice Hill and Lamar Jackson.jpg", "description": "Justice Hill with Lamar Jackson",
                 "categories": ["Category:Justice Hill", "Category:Lamar Jackson"]}
        who = rp.classify(crowd, self.HILL)
        self.assertFalse(who["verified"])
        self.assertIn("Lamar Jackson", who["identity_reason"])
        others = {"title": "File:x.jpg", "description": "", "categories": [], "depicts": ["Q1", "Q9"]}
        self.assertFalse(rp.classify(others, {**self.HILL, "humans": {"Q9"}})["verified"])

    def test_college_practice_and_portrait_scenes(self):
        college = {"title": "File:Justice Hill Oklahoma State.jpg", "description": "Justice Hill carries the ball",
                   "categories": ["Category:Justice Hill", "Category:Oklahoma State Cowboys football"], "date": "2018-10-06"}
        who = rp.classify(college, self.HILL)
        self.assertTrue(who["college"])
        self.assertEqual(who["teams"], [])
        camp = {"title": "File:Ladd McConkey training camp.jpg", "description": "Ladd McConkey at Chargers training camp",
                "categories": ["Category:Ladd McConkey"], "date": "2025-07-30"}
        self.assertEqual(rp.classify(camp, {"name": "Ladd McConkey", "categories": ["Category:Ladd McConkey"]})["scene"], "practice")

    def test_a_trophy_event_is_never_game_action(self):
        # Commons metadata as served for File:P20231113AS-0587.jpg and File:MarkStone2023.jpg.
        stone = {"name": "Mark Stone", "qid": "Q473524", "categories": ["Category:Mark Stone"], "humans": {"Q473524"}}
        event = {"title": "File:P20231113AS-0587.jpg", "date": "2023-11-13", "depicts": ["Q473524"],
                 "description": "President Joe Biden and Vegas Golden Knights team captain Mark Stone walk through the Cross "
                                "Hall of the White House, Monday, November 13, 2023, to an East Room event celebrating the "
                                "team's 2023 Stanley Cup victory. (Official White House Photo by Adam Schultz)",
                 "categories": ["Category:Mark Stone", "Category:People with the Stanley Cup"]}
        who = rp.classify(event, stone, league="nhl")
        self.assertEqual(who["scene"], "portrait")
        self.assertFalse(who["verified"])
        self.assertIn("Joe Biden", who["identity_reason"])
        alone = {**event, "description": "Mark Stone at a press conference. (Photo by Adam Schultz)"}
        self.assertTrue(rp.classify(alone, stone, league="nhl")["verified"])
        warmup = {"title": "File:MarkStone2023.jpg", "depicts": ["Q473524"], "date": "2023-11-14", "categories": [],
                  "description": "Vegas Golden Knights captain Mark Stone, during warmups prior to a game against the "
                                 "Washington Capitals on November 14, 2023."}
        who = rp.classify(warmup, stone, league="nhl")
        self.assertEqual((who["scene"], who["verified"]), ("warmup", True))

    def test_the_client_name_carries_a_contact_address(self):
        self.assertIn("https://legendarypicks.xyz", worker.UA)


class Selection(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.media = Path(folder.name)

    def files(self, *evs):
        for ev in evs:
            (self.media / ev["file"]).write_bytes(b"x")
        return list(evs)

    def pick(self, cands, team="BAL", opp="CLE", subject="501", slot="story", day="2026-12-27"):
        return rp.select("nfl", "401873149", day, team, opp, subject, "standout", slot, cands, self.media)

    def test_hill_nfl_action_beats_the_2018_college_candidate_found_first(self):
        college = evidence("commons:1", "501", teams=(), college=True, date="2018-10-06")
        nfl = evidence("commons:99", "501", teams=("BAL", "CIN"), date="2024-11-07")
        out = self.pick(self.files(college, nfl))
        self.assertEqual((out["winner"], out["tier"]), ("commons:99", 2))
        self.assertEqual(out["image"]["archive_caption"], "File photo · Nov 7, 2024")
        only_college = self.pick(self.files(college))
        self.assertEqual(only_college["tier"], 3)
        self.assertIn("college", only_college["image"]["archive_caption"])

    def test_mcconkey_training_camp_loses_to_game_action(self):
        camp = evidence("commons:2", "502", scene="practice", teams=("LAC",), date="2025-07-30")
        game = evidence("commons:3", "502", teams=("LAC", "KC"), date="2025-09-05")
        out = self.pick(self.files(camp, game), team="LAC", opp="MIA", subject="502")
        self.assertEqual((out["winner"], out["tier"]), ("commons:3", 2))
        self.assertEqual(self.pick(self.files(camp), team="LAC", opp="MIA", subject="502")["image"]["archive_caption"],
                         "Practice photo · Jul 30, 2025")

    def test_a_file_photo_names_a_team_only_when_the_file_says_the_player_was_on_it(self):
        """Real Commons descriptions. The other side is named as often as the player's own."""
        for name, text, team in (
                ("Tage Thompson", "St. Louis Blues forward Tage Thompson during a game against the Pittsburgh Penguins, "
                 "October 4, 2017", "STL"),
                ("Karel Vejmelka", "Karel Vejmelka playing with the Coyotes vs Maple Leafs. Karel Vejmelka, goaltender with "
                 "the Arizona Coyotes prior to a game against the Toronto Maple Leafs", None),
                ("Eeli Tolvanen", "Eeli Tolvanen, forward with the Seattle Kraken chases the puck", "SEA"),
                ("Karel Vejmelka", "NHL game between the Arizona Coyotes and Seattle Kraken on April 6, 2023.", None),
                ("Zach Bogosian", "Zach Bogosian of the Winnepeg Jets during a game against the Pittsburgh Penguins", None),
                ("Olli Maatta", "Former Pittsburgh Penguins defenseman Olli Maatta", None),
                ("Jordan Eberle", "Edmonton Oilers forward Jordan Eberle. Jordan Eberle of the Seattle Kraken", None)):
            self.assertEqual(rp.own_team(text, name, "nhl"), team, text)

    def test_the_opponent_is_never_captioned_as_the_players_team(self):
        ev = evidence("commons:9", "77", teams=("PIT", "STL"), date="2017-10-04")
        story = {"league": "nhl", "team": "BUF"}
        ev.update(name="Tage Thompson", title="File:Tage Thompson.jpg", description="")
        self.assertEqual(rp._caption(ev, 3, story), "File photo · Oct 4, 2017")
        ev["description"] = "St. Louis Blues forward Tage Thompson during a game against the Pittsburgh Penguins"
        self.assertEqual(rp._caption(ev, 3, story), "File photo · with the St. Louis Blues · Oct 4, 2017")

    def test_lawrence_earlier_action_against_the_same_opponent_still_gets_an_archive_caption(self):
        old = evidence("commons:4", "503", teams=("JAX", "DAL"), date="2022-12-18")
        out = self.pick(self.files(old), team="JAX", opp="DAL", subject="503")
        self.assertEqual(out["tier"], 2)
        self.assertEqual(out["image"]["archive_caption"], "File photo · Dec 18, 2022")
        today = evidence("commons:5", "503", teams=("JAX", "DAL"), date="2026-12-27")
        out = self.pick(self.files(old, today), team="JAX", opp="DAL", subject="503")
        self.assertEqual((out["tier"], out["image"]["archive_caption"]), (1, None))

    def test_jeanty_compares_every_nfl_candidate_against_college_and_portraits(self):
        cands = self.files(evidence("commons:6", "504", teams=(), college=True, date="2024-11-30"),
                           evidence("commons:7", "504", scene="portrait", teams=("LV",), date="2025-04-25"),
                           evidence("commons:8", "504", teams=("LV", "DEN"), date="2025-10-19"),
                           evidence("commons:9", "504", teams=("LV", "TEN"), date="2025-12-07"))
        out = self.pick(cands, team="LV", opp="TEN", subject="504")
        self.assertEqual(out["winner"], "commons:9")  # same tier: the one against today's opponent

    def test_gates_are_never_outweighed(self):
        bad = [evidence("commons:10", "501", verified=False), evidence("commons:11", "502"),
               {**evidence("commons:12", "501"), "license": {"ok": False, "reason": "non-commercial"}},
               evidence("commons:13", "501", crops=False), {**evidence("commons:14", "501"), "generated": True}]
        out = self.pick(self.files(*bad))
        self.assertIsNone(out["image"])
        self.assertEqual(out["tier"], 6)
        reasons = {c["source_id"]: c["reason"] for c in out["considered"]}
        self.assertIn("evidence", reasons["commons:10"])
        self.assertEqual(reasons["commons:11"], "different player")
        self.assertIn("rights", reasons["commons:12"])
        self.assertIn("crop", reasons["commons:13"])
        self.assertIn("generated", reasons["commons:14"])

    def test_missing_or_withdrawn_file_reselects_and_choice_is_stable(self):
        a, b = evidence("commons:20", "501", date="2024-11-07"), evidence("commons:21", "501", date="2023-10-01")
        self.files(a, b)
        first = self.pick([a, b])
        self.assertEqual(first["winner"], "commons:20")
        again = self.pick([b, a])  # order of rows never changes the choice
        self.assertEqual((again["winner"], again["image"]), (first["winner"], first["image"]))
        (self.media / a["file"]).unlink()
        self.assertEqual(self.pick([a, b])["winner"], "commons:21")

    def test_a_failed_hero_crop_can_still_fill_a_story_card(self):
        ev = evidence("commons:30", "501")
        ev["crops"]["hero"] = {"ok": False, "reason": "head under the headline"}
        self.files(ev)
        self.assertIsNone(self.pick([ev], slot="hero")["image"])
        self.assertEqual(self.pick([ev], slot="story")["winner"], "commons:30")

    def test_team_headline_starts_at_game_action_then_team_scenes(self):
        scene = evidence("commons:40", None, scene="stadium", teams=("BAL",), subject_kind="team")
        action = evidence("commons:41", None, teams=("BAL", "CLE"), date="2026-12-27", subject_kind="team")
        self.files(scene, action)
        self.assertEqual(self.pick([scene, action], subject=None)["tier"], 1)
        self.assertEqual(self.pick([scene], subject=None)["tier"], 5)

    def test_score_graphic_needs_a_verified_complete_final(self):
        game = {"state": "post", "away": {"abbrev": "CLE", "name": "Browns", "score": 20.0},
                "home": {"abbrev": "BAL", "name": "Ravens", "score": 23.0}}
        g = rp.score_graphic("nfl", game, "Justice Hill runs for 102 yards")
        self.assertEqual((g["winner"], g["home"]["score"], g["stat"]), ("home", 23, "Justice Hill runs for 102 yards"))
        self.assertIsNone(rp.score_graphic("nfl", {**game, "state": "in"}))
        self.assertIsNone(rp.score_graphic("nfl", {**game, "home": {"abbrev": "BAL", "score": None}}))


class FakeCommons:
    """Commons and Wikidata answers for Justice Hill. The NFL file sits on the second page of his
    category, behind 60 college files, the case the old 12-result cut missed."""

    def __init__(self, refuse_page=None):
        self.refuse_page, self.calls, self.bytes = refuse_page, [], picture()
        self.cat = [{"ns": 6, "title": f"File:Justice Hill Oklahoma State {i}.jpg"} for i in range(60)] + \
                   [{"ns": 6, "title": "File:Justice Hill Ravens vs Bengals.jpg"}, {"ns": 14, "title": "Category:Justice Hill in 2024"}]
        self.sub = [{"ns": 6, "title": "File:Justice Hill Ravens vs Bengals.jpg"}]

    def get_json(self, url):
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
        self.calls.append(q)
        if "wikidata" in url:
            if q["action"] == "wbsearchentities":
                return {"search": [{"id": "Q1"}]}
            claims = lambda pid, v: [{"mainsnak": {"datavalue": {"value": v}}}]
            if "claims" in q.get("props", ""):
                return {"entities": {"Q1": {"labels": {"en": {"value": "Justice Hill"}},
                                            "claims": {"P106": claims("P106", {"id": "Q19204627"}),
                                                       "P373": claims("P373", "Justice Hill")}}}}
            return {"entities": {}}
        if q.get("list") == "categorymembers":
            rows = self.cat if q["cmtitle"] == "Category:Justice Hill" else self.sub if q["cmtitle"].endswith("in 2024") else []
            start = int(q.get("cmcontinue", 0))
            if self.refuse_page is not None and start == self.refuse_page:
                self.refuse_page = None
                return {"error": {"code": "ratelimited"}}
            page = rows[start:start + 50]
            more = {"continue": {"cmcontinue": str(start + 50), "continue": "-||"}} if start + 50 < len(rows) else {}
            return {"query": {"categorymembers": page}, **more}
        if q.get("list") == "search":
            return {"query": {"search": []}}
        if q.get("action") == "wbgetentities":
            return {"entities": {}}
        if q.get("prop") == "imageinfo|categories":
            pages = []
            for i, title in enumerate(q["titles"].split("|")):
                nfl = "Bengals" in title
                meta = {**CC_BY, "ImageDescription": ("Justice Hill rushes, Baltimore Ravens vs Cincinnati Bengals"
                                                      if nfl else "Justice Hill rushes for Oklahoma State"),
                        "DateTimeOriginal": "2024-11-07 20:15:00" if nfl else "2018-10-06"}
                digits = "".join(ch for ch in title if ch.isdigit()) or "0"
                pages.append({"pageid": 9000 if nfl else 100 + int(digits) % 8000, "title": title,
                              "imageinfo": [{"mime": "image/jpeg", "thumburl": f"https://upload.example/{i}.jpg",
                                             "descriptionurl": f"https://commons.wikimedia.org/wiki/{title}",
                                             "width": 1600, "height": 1067, "sha1": f"sha{title}", "extmetadata":
                                             {k: {"value": v} for k, v in meta.items()}}],
                              "categories": [{"title": "Category:Justice Hill"}] +
                                            ([] if nfl else [{"title": "Category:Oklahoma State Cowboys football"}])})
            return {"query": {"pages": pages}}
        raise AssertionError(f"unexpected request {q}")

    def get_bytes(self, url):
        return self.bytes


def schema(con):
    con.executescript("""
    CREATE TABLE players(id INTEGER PRIMARY KEY, name TEXT, league TEXT, espn_id TEXT);
    INSERT INTO players VALUES (501, 'Justice Hill', 'nfl', '4038441');
    CREATE TABLE scoreboard_snapshots(league TEXT, game_date TEXT, game_id TEXT, payload TEXT, state TEXT,
      start_time TEXT, fetched_at TEXT, source TEXT, PRIMARY KEY(league, game_date, game_id));
    CREATE TABLE game_story(league TEXT, game_id TEXT, story TEXT, generated_at TEXT, deterministic INTEGER,
      story_phase TEXT, PRIMARY KEY(league, game_id));
    CREATE TABLE game_summaries(league TEXT, espn_event_id TEXT, completed INTEGER, state TEXT, payload TEXT);
    CREATE TABLE prop_games(id INTEGER PRIMARY KEY, league TEXT, espn_event_id TEXT);
    CREATE TABLE props(id INTEGER PRIMARY KEY, game_id INTEGER, player_id INTEGER, market TEXT);
    CREATE TABLE prop_results(prop_id INTEGER, actual_value REAL, settled_at TEXT);
    """)
    game = {"game_id": "401873149", "state": "post", "completed": True, "status": "Final",
            "away": {"abbrev": "CLE", "name": "Cleveland Browns", "score": 20.0, "winner": False},
            "home": {"abbrev": "BAL", "name": "Baltimore Ravens", "score": 23.0, "winner": True}}
    con.execute("INSERT INTO scoreboard_snapshots VALUES ('nfl','2026-12-27','401873149',?, 'post',"
                "'2026-12-27T18:00:00Z','2026-12-27T22:00:00Z','espn')", (json.dumps(game),))
    con.execute("INSERT INTO game_story VALUES ('nfl','401873149','Baltimore beat Cleveland 23-20.',"
                "'2026-12-27 22:30:00',1,'recap')")
    summary = {"header": {"id": "401873149", "competitions": [{"date": "2026-12-27T18:00Z", "competitors": [
        {"homeAway": "home", "winner": True, "score": "23", "team": {"id": "33", "abbreviation": "BAL", "name": "Ravens", "color": "29126f"}},
        {"homeAway": "away", "winner": False, "score": "20", "team": {"id": "5", "abbreviation": "CLE", "name": "Browns", "color": "472a08"}}]}]},
        "scoringPlays": [], "plays": [{"id": "1"}],
        "boxscore": {"players": [{"team": {"id": "33", "abbreviation": "BAL"}, "statistics": [
            {"athletes": [{"athlete": {"id": "4038441", "displayName": "Justice Hill"}}]}]}]}}
    con.execute("INSERT INTO game_summaries VALUES ('nfl','401873149',1,'post',?)", (json.dumps(summary),))
    con.execute("INSERT INTO prop_games VALUES (1,'nfl','401873149')")
    con.execute("INSERT INTO props VALUES (1,1,501,'rushing_yards')")
    con.execute("INSERT INTO prop_results VALUES (1,102,'2026-12-28')")
    con.execute("UPDATE players SET name='Justice Hill'")
    con.execute("ALTER TABLE players ADD COLUMN team TEXT")
    con.execute("UPDATE players SET team='BAL'")
    con.commit()


class Worker(unittest.TestCase):
    def setUp(self):
        self.con = sqlite3.connect(":memory:")
        self.con.row_factory = sqlite3.Row
        self.addCleanup(self.con.close)
        schema(self.con)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.media = Path(folder.name)
        for target, value in ((editorial_images, "MEDIA"),):
            p = patch.object(target, value, self.media)
            p.start()
            self.addCleanup(p.stop)
        env = patch.dict(os.environ, {"LP_RECAP_PHOTOS": "on"})
        env.start()
        self.addCleanup(env.stop)
        # Any model call or real outside request fails the test.
        paid = patch.object(editorial_pipeline.Transport, "chat", side_effect=AssertionError("paid call"))
        paid.start()
        self.addCleanup(paid.stop)
        net = patch.object(urllib.request, "urlopen", side_effect=AssertionError("outside request"))
        net.start()
        self.addCleanup(net.stop)

    def run_worker(self, t):
        return worker.run(self.con, "2026-12-27", "2026-12-27", t, self.media)

    def test_finds_the_nfl_file_beyond_the_first_pages_and_publishes_it(self):
        t = FakeCommons()
        self.run_worker(t)
        row = self.con.execute("SELECT status, file FROM recap_photo_candidates WHERE source_id='commons:9000'").fetchone()
        self.assertEqual(row["status"], "eligible")
        self.assertTrue((self.media / row["file"]).is_file())
        pages = [c for c in t.calls if c.get("cmtitle") == "Category:Justice Hill"]
        self.assertGreaterEqual(len(pages), 2)
        college = self.con.execute("SELECT COUNT(*) FROM recap_photo_candidates WHERE status='eligible' AND "
                                   "source_id<>'commons:9000'").fetchone()[0]
        self.assertEqual(college, 60)  # the college files stay eligible for tier 3; NFL action outranks them
        self.assertFalse(any("chat" in str(c) for c in t.calls))

    def test_news_home_and_detail_read_the_same_choice_with_no_requests_or_jobs(self):
        import game_story_feed as feed
        import datetime as dt
        self.run_worker(FakeCommons())
        now = dt.datetime(2026, 12, 28, 12, tzinfo=dt.timezone.utc)
        listed = feed.list_cards(self.con, now=now, league="nfl")["stories"][0]
        self.assertEqual(listed["title"], "Justice Hill runs for 102 yards as Baltimore Ravens beat Cleveland Browns 23–20")
        self.assertEqual((listed["image"]["id"], listed["image"]["tier"]), ("commons:9000", 2))
        self.assertEqual(listed["image"]["archive_caption"], "File photo · Nov 7, 2024")
        self.assertEqual(listed["fallback"]["stat"], "Justice Hill runs for 102 yards")
        self.assertNotIn("body", listed)
        self.assertNotIn("lead", listed)
        with patch("game_story_feed.game_story_feed", wraps=feed.game_story_feed):
            detail = feed.list_cards  # same enrichment function backs the detail route
        detail = feed.enrich(self.con, [c for c in feed.game_story_feed(self.con, now=now, league="nfl")])[0]
        self.assertEqual(detail["image"], listed["image"])
        self.assertIn("body", detail)
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM sqlite_master WHERE name='image_jobs' AND "
                                          "(SELECT COUNT(*) FROM image_jobs) > 0").fetchone()[0], 0)

    def test_an_interrupted_scan_resumes_and_a_second_run_changes_nothing(self):
        self.run_worker(FakeCommons(refuse_page=50))
        state = self.con.execute("SELECT state, cursor_json FROM recap_photo_searches WHERE query_key='cat:Category:Justice Hill'").fetchone()
        self.assertEqual(state["state"], "incomplete")
        self.assertIn("50", state["cursor_json"])
        work = self.con.execute("SELECT status FROM recap_photo_work WHERE subject_key='player:501'").fetchone()
        self.assertEqual(work["status"], "incomplete")
        t = FakeCommons()
        self.run_worker(t)
        self.assertEqual(self.con.execute("SELECT state FROM recap_photo_searches WHERE query_key='cat:Category:Justice Hill'"
                                          ).fetchone()[0], "exhausted")
        resumed = [c for c in t.calls if c.get("cmtitle") == "Category:Justice Hill"]
        self.assertEqual(resumed[0].get("cmcontinue"), "50")
        again = FakeCommons()
        out = self.run_worker(again)
        self.assertEqual(again.calls, [])
        self.assertTrue(all(w["status"] == "unchanged" for r in out if "work" in r for w in r["work"].values()))

    def test_switch_off_does_nothing_and_shadow_serves_nothing(self):
        import game_story_feed as feed
        import datetime as dt
        with patch.dict(os.environ, {"LP_RECAP_PHOTOS": "off"}):
            self.assertEqual(self.run_worker(FakeCommons()), [])
        self.run_worker(FakeCommons())
        with patch.dict(os.environ, {"LP_RECAP_PHOTOS": "shadow"}):
            card = feed.list_cards(self.con, now=dt.datetime(2026, 12, 28, 12, tzinfo=dt.timezone.utc), league="nfl")["stories"][0]
        self.assertNotIn("image", card)

    def test_a_generated_library_image_never_suppresses_the_search(self):
        editorial_images.init(self.con)
        self.con.execute("""INSERT INTO athlete_images(id, league, player_id, team, status, kind, treatment_level, file,
                            created_at) VALUES ('ill', 'nfl', '501', 'BAL', 'usable', 'illustration', 5, 'x.jpg', '2026-12-26')""")
        self.run_worker(FakeCommons())
        rows = dict(self.con.execute("SELECT source_id, status FROM recap_photo_candidates WHERE source_id IN "
                                     "('library:ill', 'commons:9000')").fetchall())
        self.assertEqual(rows, {"library:ill": "rejected", "commons:9000": "eligible"})


    def test_failed_downloads_leave_the_work_resumable(self):
        broken = FakeCommons()
        broken.get_bytes = lambda url: (_ for _ in ()).throw(worker.Refused("upload host down"))
        self.run_worker(broken)
        status = self.con.execute("SELECT status FROM recap_photo_work WHERE subject_key='player:501'").fetchone()[0]
        self.assertEqual(status, "incomplete")
        healthy = FakeCommons()
        self.run_worker(healthy)
        self.assertTrue(healthy.calls)
        self.assertEqual(self.con.execute("SELECT status FROM recap_photo_candidates WHERE source_id='commons:9000'"
                                          ).fetchone()[0], "eligible")

    def test_an_unreadable_people_lookup_never_verifies_by_depicts_and_stays_resumable(self):
        class Flaky(FakeCommons):
            def get_json(self, url):
                q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
                if "wikidata" in url and q.get("action") == "wbgetentities" and q.get("ids") == "Q77":
                    return {"error": {"code": "ratelimited"}}
                if "commons.wikimedia" in url and q.get("action") == "wbgetentities":
                    return {"entities": {"M9000": {"statements": {"P180": [
                        {"mainsnak": {"datavalue": {"value": {"id": "Q1"}}}},
                        {"mainsnak": {"datavalue": {"value": {"id": "Q77"}}}}]}}}}
                return super().get_json(url)
        t = Flaky()
        t.cat = [{"ns": 6, "title": "File:Ravens vs Bengals 2024.jpg"}]
        self.run_worker(t)
        row = self.con.execute("SELECT status, reason FROM recap_photo_candidates WHERE source_id='commons:9000'").fetchone()
        self.assertEqual(row[0], "rejected")
        self.assertIn("could not check", row[1])
        self.assertEqual(self.con.execute("SELECT status FROM recap_photo_work WHERE subject_key='player:501'").fetchone()[0],
                         "incomplete")


class Crops(unittest.TestCase):
    def test_local_checks_pass_a_clear_subject_and_fail_a_tiny_or_soft_one(self):
        good = worker.crop_checks(picture())
        self.assertTrue(all(c["ok"] for c in good.values()), good)
        tiny = worker.crop_checks(picture(w=600, h=400))
        self.assertFalse(tiny["hero"]["ok"])
        from PIL import Image
        flat = io.BytesIO()
        Image.new("RGB", (1600, 1067), (90, 90, 90)).save(flat, "JPEG")
        self.assertFalse(any(c["ok"] for c in worker.crop_checks(flat.getvalue()).values()))
        self.assertFalse(worker.crop_checks(b"not an image")["story"]["ok"])

    def test_free_transport_cannot_make_a_model_call(self):
        self.assertFalse(hasattr(worker.FreeTransport(), "chat"))


if __name__ == "__main__":
    unittest.main()


class ReviewFindings(unittest.TestCase):
    """The five findings from Micah's independent review of f0b6b6f2, plus their siblings."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.media = Path(folder.name)

    def team_ev(self, f, humans=None):
        who = rp.classify(f, None, humans=humans) if humans is not None else rp.classify(f, None)
        ev = evidence("commons:" + "".join(ch for ch in f["title"] if ch.isalnum())[:40].lower(), None, subject_kind="team")
        ev["classification"] = who
        (self.media / ev["file"]).write_bytes(b"x")
        return ev

    def pick(self, ev, subject):
        return rp.select("nfl", "401873149", "2026-12-27", "BAL", "CLE", subject, "standout", "story", [ev], self.media)

    def test_an_opposing_players_close_up_is_never_a_team_photo(self):
        garrett = {"title": "File:Myles Garrett 2026.jpg", "date": "2026-12-27",
                   "description": "Cleveland Browns defensive end Myles Garrett rushes against the Baltimore Ravens",
                   "categories": ["Category:Myles Garrett", "Category:Cleveland Browns players"]}
        for subject in ("501", None):
            self.assertIsNone(self.pick(self.team_ev(garrett), subject)["image"], subject)
        uncategorized = {"title": "File:Browns at Ravens 2026.jpg", "date": "2026-12-27",
                         "description": "Myles Garrett of the Cleveland Browns tackles in the game against the Baltimore Ravens",
                         "categories": []}
        self.assertIsNone(self.pick(self.team_ev(uncategorized), None)["image"])
        depicted = {"title": "File:Ravens Browns 2026 game.jpg", "date": "2026-12-27", "depicts": ["Q77"],
                    "description": "Baltimore Ravens game against the Cleveland Browns", "categories": []}
        self.assertIsNone(self.pick(self.team_ev(depicted, humans={"Q77"}), None)["image"])

    def test_a_wide_stadium_scene_still_serves_as_team_context(self):
        wide = {"title": "File:M&T Bank Stadium 2026.jpg", "date": "2026-12-27",
                "description": "Wide view of M&T Bank Stadium during the Baltimore Ravens game against the Cleveland Browns",
                "categories": ["Category:M&T Bank Stadium"]}
        out = self.pick(self.team_ev(wide), "501")
        self.assertEqual(out["tier"], 5)

    def test_disputed_or_uncertain_public_domain_is_rejected(self):
        for meta in ({"LicenseShortName": "Public domain disputed"}, {"LicenseShortName": "PD-disputed"},
                     {"LicenseShortName": "Public domain (uncertain)"}, {"LicenseShortName": "PD-US-unpublished"},
                     {"LicenseShortName": "Public domain", "UsageTerms": "Copyright status disputed"},
                     {"LicenseShortName": "Public domain", "Restrictions": "copyright status questionable"},
                     {**CC_BY, "UsageTerms": "license disputed"}):
            self.assertFalse(rp.license_gate(meta)["ok"], meta)
        self.assertTrue(rp.license_gate({"LicenseShortName": "Public domain", "Copyrighted": "False"})["ok"])

    def test_a_filename_and_category_without_a_caption_naming_him_is_not_enough(self):
        hill = {"name": "Justice Hill", "qid": "Q1", "categories": ["Category:Justice Hill"]}
        no_caption = {"title": "File:Justice Hill 43.jpg", "description": "", "categories": ["Category:Justice Hill"]}
        self.assertFalse(rp.classify(no_caption, hill)["verified"])
        other = {"title": "File:Justice Hill.jpg", "description": "Justice Hill and Lamar Jackson celebrate a touchdown",
                 "categories": ["Category:Justice Hill"]}
        who = rp.classify(other, hill)
        self.assertFalse(who["verified"])
        self.assertIn("Lamar Jackson", who["identity_reason"])
        fine = {"title": "File:IMG_2041.jpg",
                "description": "Baltimore Ravens running back Justice Hill (43) rushes against the Cincinnati Bengals on Thursday Night Football",
                "categories": ["Category:Justice Hill"]}
        self.assertTrue(rp.classify(fine, hill)["verified"])


