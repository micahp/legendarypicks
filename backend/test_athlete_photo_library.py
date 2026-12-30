"""Offline tests for the shared athlete photo library (docs/specifications/ATHLETE-PHOTO-LIBRARY.md):
free photos for every league, Home previews that show only real photos, collectible cards that
queue what they miss, and pack card art through the existing image pipeline, off by default.

Source files are synthetic Commons-shaped records modeled on Matt Boldy (Minnesota Wild), the
player the December 28 inventory listed with no image. No network is used: any outside request
or unexpected model call fails the test.
"""
import datetime as dt
import json
import os
import sqlite3
import tempfile
import unittest
import urllib.parse
import urllib.request
from pathlib import Path
from unittest.mock import patch

import athlete_photo_worker as apw
import card_art
import collectibles
import editorial_images as lib
import editorial_pipeline
import recap_photo_worker as rw
import recap_photos as rp
from test_recap_photos import CC_BY, picture

NOW = dt.datetime(2026, 12, 28, 23, 0, tzinfo=dt.timezone.utc)
BOLDY = 9101
DESC = {
    "File:Matt Boldy Wild vs Blackhawks.jpg": ("Matt Boldy of the Minnesota Wild skates with the puck against the "
                                               "Chicago Blackhawks", "2025-01-14", ["Category:Matt Boldy"]),
    "File:Matt Boldy Boston College.jpg": ("Matt Boldy shoots for Boston College hockey", "2020-02-01",
                                           ["Category:Matt Boldy", "Category:Boston College Eagles men's ice hockey"]),
    "File:Wild forwards 2024.jpg": ("Matt Boldy and Kirill Kaprizov with the Minnesota Wild", "2024-03-02",
                                    ["Category:Matt Boldy", "Category:Kirill Kaprizov"]),
    "File:Matt Boldy NC.jpg": ("Matt Boldy of the Minnesota Wild in a game", "2025-02-01", ["Category:Matt Boldy"]),
}


class FakeCommons:
    """Commons and Wikidata answers for Matt Boldy, an ice hockey player item."""

    def __init__(self, files=None):
        self.calls, self.bytes = [], picture()
        self.files = list(files or DESC)

    def get_json(self, url):
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
        self.calls.append(q)
        if "/api/" in url and "games" in url:
            return {"games": [{"game_id": "401", "away": {"abbrev": "MIN"}, "home": {"abbrev": "CHI"}}]}
        if "wikidata" in url:
            if q["action"] == "wbsearchentities":
                return {"search": [{"id": "Q7"}]}
            claim = lambda v: [{"mainsnak": {"datavalue": {"value": v}}}]
            if "claims" in q.get("props", ""):
                return {"entities": {"Q7": {"labels": {"en": {"value": "Matt Boldy"}},
                                            "claims": {"P106": claim({"id": "Q11774891"}), "P373": claim("Matt Boldy")}}}}
            return {"entities": {}}
        if q.get("list") == "categorymembers":
            rows = [{"ns": 6, "title": t} for t in self.files] if q["cmtitle"] == "Category:Matt Boldy" else []
            return {"query": {"categorymembers": rows}}
        if q.get("list") == "search":
            return {"query": {"search": []}}
        if q.get("action") == "wbgetentities":
            return {"entities": {}}
        if q.get("prop") == "imageinfo|categories":
            pages = []
            for i, title in enumerate(q["titles"].split("|")):
                desc, date, cats = DESC[title]
                meta = {**CC_BY, "ImageDescription": desc, "DateTimeOriginal": date}
                if title.endswith("NC.jpg"):
                    meta = {**meta, "LicenseShortName": "CC BY-NC 2.0",
                            "LicenseUrl": "https://creativecommons.org/licenses/by-nc/2.0"}
                pages.append({"pageid": 7000 + i, "title": title,
                              "imageinfo": [{"mime": "image/jpeg", "thumburl": f"https://upload.example/{i}.jpg",
                                             "descriptionurl": f"https://commons.wikimedia.org/wiki/{title}",
                                             "width": 1600, "height": 1067, "sha1": f"sha{i}",
                                             "extmetadata": {k: {"value": v} for k, v in meta.items()}}],
                              "categories": [{"title": c} for c in cats]})
            return {"query": {"pages": pages}}
        raise AssertionError(f"unexpected request {q}")

    def get_bytes(self, url):
        return self.bytes


def schema(con):
    con.executescript(f"""
    CREATE TABLE players(id INTEGER PRIMARY KEY, name TEXT, team TEXT, league TEXT, espn_id TEXT, active INTEGER DEFAULT 1);
    INSERT INTO players VALUES ({BOLDY}, 'Matt Boldy', 'MIN', 'nhl', '4565257', 1);
    INSERT INTO players VALUES (9102, 'Connor Bedard', 'CHI', 'nhl', '5149125', 1);
    """)
    con.commit()


class Base(unittest.TestCase):
    def setUp(self):
        self.con = sqlite3.connect(":memory:")
        self.con.row_factory = sqlite3.Row
        self.addCleanup(self.con.close)
        schema(self.con)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.media = Path(folder.name)
        p = patch.object(lib, "MEDIA", self.media)
        p.start()
        self.addCleanup(p.stop)
        net = patch.object(urllib.request, "urlopen", side_effect=AssertionError("outside request"))
        net.start()
        self.addCleanup(net.stop)
        apw.init(self.con)
        self.carousel = patch.object(apw, "load_carousel", return_value=(
            {"contract": "home-edition-v1", "day": "2026-12-28", "lead": None,
             "discoveries": [], "scoreboard": []},
            {"contract": "home-live-v1", "day": "2026-12-28", "scoreboard": []}))
        self.load_carousel = self.carousel.start()
        self.addCleanup(self.carousel.stop)

    def fill(self, t=None):
        apw.enqueue(self.con, {"league": "nhl", "player_id": BOLDY, "team": "MIN", "priority": 1}, NOW)
        return apw.work(self.con, 5, t or FakeCommons(), self.media, now=NOW)


class FreePhotosForEveryLeague(Base):
    def test_hockey_captions_are_game_action_and_name_nhl_teams(self):
        f = {"title": "File:x.jpg", "description": DESC["File:Matt Boldy Wild vs Blackhawks.jpg"][0],
             "categories": ["Category:Matt Boldy"], "date": "2025-01-14", "depicts": []}
        who = rp.classify(f, {"name": "Matt Boldy", "qid": "Q7", "categories": ["Category:Matt Boldy"], "humans": set()},
                          league="nhl")
        self.assertTrue(who["verified"])
        self.assertEqual(who["scene"], "game")
        self.assertEqual(sorted(who["teams"]), ["CHI", "MIN"])
        self.assertEqual(who["season"], 2024)  # NHL seasons are keyed by their start year
        self.assertEqual(rp.season_of("nhl", "2025-10-20"), 2025)
        self.assertEqual(rp.season_of("mlb", "2025-10-20"), 2025)

    def test_nfl_behaviour_is_unchanged_by_the_league_parameter(self):
        self.assertEqual(rp.teams_named("Baltimore Ravens vs Cincinnati Bengals"), ["BAL", "CIN"])
        self.assertEqual(rp.teams_named("Baltimore Ravens vs Cincinnati Bengals", "nhl"), [])

    def test_an_undated_game_photo_for_his_team_is_tier_two_not_rejected(self):
        ev = {"subject_kind": "player", "lp_id": "1", "classification": {"verified": True, "scene": "game",
                                                                         "teams": ["MIN"], "date": None}}
        story = {"team": "MIN", "opponent": None, "event_date": None, "subject_id": "1"}
        self.assertEqual(rp.tier_of(ev, story)[0], 2)

    def test_the_worker_publishes_real_photos_ranked_for_his_team_and_keeps_rejections(self):
        out = self.fill()
        self.assertEqual(out[0]["status"], "complete")
        self.assertEqual(out[0]["identity"], "one ice hockey player item")
        rows = lib._rows(self.con, "SELECT * FROM athlete_images WHERE player_id=?", (str(BOLDY),))
        self.assertEqual(len(rows), 2)  # Wild game action and the college photo; group and NC files are out
        self.assertTrue(all(r["kind"] == "photo" and r["cost_usd"] == 0 and r["model"] is None for r in rows))
        best = lib.lookup(self.con, {"league": "nhl", "player": str(BOLDY), "team": "MIN", "opponent": "CHI",
                                     "slot": "hero"}, kinds=lib.REAL_PHOTOS)
        image = lib.image_for(best, "hero")
        self.assertEqual(image["tier"], 2)
        self.assertIn("Wild vs Blackhawks", best["item"]["source_title"])
        self.assertIn("All-Pro Reels", image["credit"])
        reasons = {r["source_id"]: r["reason"] for r in self.con.execute(
            "SELECT source_id, reason FROM recap_photo_candidates WHERE league='nhl' AND status='rejected'")}
        self.assertTrue(any("also shows" in (r or "") for r in reasons.values()))
        self.assertTrue(any("rights" in (r or "") for r in reasons.values()))
        # No paid queue and no paid call on this path.
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM image_jobs").fetchone()[0], 0)

    def test_no_write_is_left_open_while_a_photo_downloads(self):
        t, held = FakeCommons(), []
        t.get_bytes = lambda url: held.append(self.con.in_transaction) or t.bytes
        self.fill(t)
        self.assertGreater(len(held), 1)
        self.assertNotIn(True, held)

    def test_a_college_file_photo_is_captioned_and_ranks_below_his_team(self):
        self.fill(FakeCommons(files=["File:Matt Boldy Boston College.jpg"]))
        res = lib.lookup(self.con, {"league": "nhl", "player": str(BOLDY), "team": "MIN", "opponent": "*",
                                    "slot": "mobile"}, kinds=lib.REAL_PHOTOS)
        image = lib.image_for(res, "mobile")
        self.assertEqual(image["tier"], 3)
        self.assertTrue(image["archive_caption"].startswith("File photo · college"))

    def test_a_player_who_fails_identity_stays_queued_with_the_reason(self):
        out = self.fill(FakeCommons(files=["File:Wild forwards 2024.jpg"]))
        self.assertEqual(out[0]["status"], "none_found")
        job = self.con.execute("SELECT status, last_error, next_attempt_at FROM athlete_photo_jobs").fetchone()
        self.assertEqual(job["status"], "none_found")
        self.assertIn("also shows", job["last_error"])
        self.assertIsNotNone(job["next_attempt_at"])
        later = apw.due_jobs(self.con, NOW + dt.timedelta(days=8), 10)
        self.assertEqual([j["player_id"] for j in later], [str(BOLDY)])

    def test_a_source_that_stops_passing_is_withdrawn(self):
        self.fill()
        self.con.execute("UPDATE recap_photo_candidates SET status='rejected' WHERE league='nhl'")
        apw.publish(self.con, "nhl", str(BOLDY), "MIN", "Matt Boldy", self.media, NOW)
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM athlete_images WHERE status='usable'").fetchone()[0], 0)

    def test_warm_queues_tonights_rosters_and_coverage_counts_them(self):
        t = FakeCommons()
        out = apw.warm(self.con, days=1, leagues=["nhl"], now=NOW, api="http://lp.test/api", t=t)
        self.assertEqual(out["queued"], 2)
        jobs = {r["player_id"]: r["priority"] for r in self.con.execute("SELECT player_id, priority FROM athlete_photo_jobs")}
        self.assertEqual(jobs, {str(BOLDY): 6, "9102": 6})
        apw.work(self.con, 1, t, self.media, now=NOW)  # Boldy only; Bedard is left for the report
        cov = apw.coverage(self.con, "nhl", "2026-12-28", self.media, "http://lp.test/api", t)
        self.assertEqual((cov["tonight"]["players"], cov["tonight"]["with_photo"]), (2, 1))
        missing = [r for r in cov["tonight"]["rows"] if not r["photo"]]
        self.assertEqual(missing[0]["player"], "Connor Bedard")
        self.assertEqual(missing[0]["job"], "queued")


class Wikidata:
    """Answers for items keyed by id; the shapes are the live replies of December 28, 2026."""

    def __init__(self, *items):
        self.items = dict(items)

    def get_json(self, url):
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
        if q["action"] == "wbsearchentities":
            return {"search": [{"id": i} for i in self.items]}
        return {"entities": {i: self.items[i] for i in q["ids"].split("|") if i in self.items}}


def item(qid, name, lang="en", **claims):
    def value(v):
        return [{"mainsnak": {"datavalue": {"value": v}}}]
    return qid, {"labels": {lang: {"value": name}},
                 "claims": {"P106": value({"id": "Q3665646"}), **{p: value(v) for p, v in claims.items()}}}


class TheRightPlayer(Base):
    """Two Devin Bookers play basketball: the Suns guard (born 1996) and a center born 1991."""
    SUNS = item("Q20031362", "Devin Booker", P373="Devin Booker (basketball, born 1996)", P3685="3136193")
    CENTER = item("Q15409290", "Devin Booker", P373="Devin Booker (basketball, born 1991)")

    def who(self, *items, ids=None):
        return rw.resolve_athlete(Wikidata(*items), self.name, "Phoenix Suns", "nba", ids)

    def setUp(self):
        super().setUp()
        self.name = "Devin Booker"

    def test_a_publisher_id_picks_the_right_namesake(self):
        who = self.who(self.CENTER, self.SUNS, ids={"P3685": "3136193"})
        self.assertEqual((who["qid"], who["categories"]),
                         ("Q20031362", ["Category:Devin Booker (basketball, born 1996)"]))

    def test_namesakes_without_a_matching_id_stay_unresolved(self):
        self.assertIsNone(self.who(self.CENTER, self.SUNS)["qid"])
        # The Suns guard is ruled out by his id, but nothing shows that the other man is ours.
        other = self.who(self.CENTER, self.SUNS, ids={"P3685": "999"})
        self.assertEqual((other["qid"], other["categories"]), (None, []))
        self.assertIsNone(self.who(self.SUNS, ids={"P3685": "999"})["qid"])

    def test_a_name_stored_for_all_languages_is_found(self):
        self.name = "Nikola Jokic"
        star = item("Q17281073", "Nikola Jokić", "mul", P373="Nikola Jokić", P3685="3112335")
        stub = item("Q142857955", "Nikola Jokić")
        self.assertEqual(self.who(star, stub, ids={"P3685": "3112335"})["qid"], "Q17281073")

    def test_ids_come_from_the_players_table(self):
        self.assertEqual(rw.publisher_ids(self.con, BOLDY, "nhl"), {"P3687": "4565257"})  # no nhl_id column here
        self.assertEqual(rw.publisher_ids(self.con, BOLDY, "nba"), {})

    def test_year_categories_under_his_own_are_his_and_a_namesakes_are_not(self):
        states = {"cat:Category:Josh Allen": "exhausted", "cat:Category:Josh Allen in 2021": "exhausted",
                  "cat:Category:Josh Allen (baseball)": "exhausted", 'search:"Josh Allen"': "failed"}
        self.assertEqual(rw.own_categories({"categories": ["Category:Josh Allen"]}, states),
                         ["Category:Josh Allen", "Category:Josh Allen in 2021"])


class OtherTeamGame(unittest.TestCase):
    """Filip Hronek with the 2017 Calder Cup, and a 2026 Olympics shot from the far stand."""
    WHO = {"verified": True, "scene": "game", "date": "2017-06-13", "teams": []}

    def ok(self, title="File:Hronek1721 35838414336 o (40584280261).jpg", **who):
        return apw._other_team_game({"title": title, "classification": {**self.WHO, **who}}, "Filip Hronek")

    def test_only_a_verified_dated_game_photo_titled_with_his_name(self):
        self.assertTrue(self.ok())
        self.assertFalse(self.ok("File:Czechia-France pools game at the 2026 Olympics 18.jpg"))
        for who in ({"verified": False}, {"scene": "unknown"}, {"date": None}, {"teams": ["DET"]}):
            self.assertFalse(self.ok(**who), who)



class BackfillRecentBoard(Base):
    def setUp(self):
        super().setUp()
        self.con.executescript("""
          CREATE TABLE prop_games(id INTEGER PRIMARY KEY, league TEXT, date TEXT);
          CREATE TABLE props(id INTEGER PRIMARY KEY, game_id INTEGER, player_id INTEGER);
          INSERT INTO prop_games VALUES (1, 'nhl', '2026-12-28'), (2, 'nhl', '2026-12-22'),
                                    (3, 'nhl', '2026-12-21'), (4, 'nba', '2026-12-28');
          INSERT INTO props VALUES (1, 1, 9101), (2, 1, 9101), (3, 2, 9101),
                                  (4, 1, 9102), (5, 3, 9102), (6, 4, 9101), (7, 1, 9999);
        """)

    def test_dry_run_and_apply_preserve_identity_and_retries(self):
        apw.enqueue(self.con, {"league": "nhl", "player_id": BOLDY, "team": "MIN", "priority": 1}, NOW)
        due = (NOW + dt.timedelta(hours=10)).isoformat()
        self.con.execute("UPDATE athlete_photo_jobs SET status='incomplete', next_attempt_at=? WHERE player_id=?", (due, str(BOLDY)))
        self.con.commit()
        before = self.con.total_changes
        plan = apw.backfill(self.con, now=NOW, media=self.media)
        self.assertEqual(self.con.total_changes, before)
        self.assertEqual(plan["by_league"]["nhl"]["players"], 3)
        self.assertEqual(plan["by_league"]["nhl"]["new"], 1)
        self.assertEqual(plan["by_league"]["nba"]["unresolved"], 1)
        self.assertEqual(plan["by_league"]["nhl"]["unresolved"], 1)
        self.assertEqual(plan["missing"][0]["board_days"], 2)
        self.assertEqual(plan["missing"][0]["prop_rows"], 3)
        self.assertEqual(apw.backfill(self.con, now=NOW, media=self.media, apply=True)["enqueued_or_reprioritized"], 1)
        self.assertEqual(self.con.execute("SELECT priority,status,next_attempt_at FROM athlete_photo_jobs WHERE player_id=?", (str(BOLDY),)).fetchone()[:], (1, "incomplete", due))
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM athlete_photo_jobs").fetchone()[0], 2)
        plan = apw.backfill(self.con, now=NOW, media=self.media, apply=True)
        self.assertEqual(plan["by_league"]["nhl"]["new"], 0)
        self.assertEqual(plan["enqueued_or_reprioritized"], 0)
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM athlete_photo_jobs").fetchone()[0], 2)

    def test_already_covered_player_not_seeded_again(self):
        self.fill()
        plan = apw.backfill(self.con, now=NOW, media=self.media)
        self.assertEqual(plan["by_league"]["nhl"]["covered"], 1)
        self.assertNotIn(BOLDY, [r["player_id"] for r in plan["missing"]])

    def test_disk_reserve_leaves_queued_jobs_untouched(self):
        apw.backfill(self.con, now=NOW, media=self.media, apply=True)
        transport = FakeCommons()
        result = apw.work(self.con, t=transport, media=self.media, now=NOW, min_free_bytes=10**30)
        self.assertEqual(result, [])
        self.assertEqual(transport.calls, [])
        self.assertEqual(self.con.execute("SELECT SUM(attempts) FROM athlete_photo_jobs").fetchone()[0], 0)

    def test_direct_wikidata_image_is_discovered_during_search_outage(self):
        class Direct(FakeCommons):
            def get_json(self, url):
                reply = super().get_json(url)
                q = self.calls[-1]
                if "wikidata" in url and "claims" in q.get("props", ""):
                    reply["entities"]["Q7"]["claims"]["P18"] = [
                        {"mainsnak": {"datavalue": {"value": "Matt Boldy Wild vs Blackhawks.jpg"}}}]
                if q.get("list") == "categorymembers":
                    return {"query": {"categorymembers": []}}
                if q.get("list") == "search":
                    return {"error": {"code": rw.SEARCH_BUSY}}
                return reply
        out = self.fill(Direct())
        self.assertGreater(out[0]["photos"], 0)
        self.assertIsNotNone(apw.has_photo(self.con, "nhl", str(BOLDY), "MIN", "hero", self.media))


class BusySource(Base):
    class Busy(FakeCommons):
        def get_json(self, url):
            reply = super().get_json(url)
            return {"error": {"code": rw.SEARCH_BUSY}} if self.calls[-1].get("list") == "search" else reply

    def test_category_photos_publish_while_search_is_busy_and_search_is_asked_once(self):
        t = self.Busy()
        out = self.fill(t)
        self.assertGreater(out[0]["photos"], 0)
        self.assertEqual((out[0]["status"], out[0]["reason"]), ("incomplete", apw.SEARCH_UNFINISHED))
        self.assertEqual(sum(c.get("list") == "search" for c in t.calls), 1)
        self.assertEqual(apw.due_jobs(self.con, NOW + dt.timedelta(hours=11), 10), [])
        self.assertEqual(len(apw.due_jobs(self.con, NOW + dt.timedelta(hours=13), 10)), 1)

    def test_due_featured_retry_goes_before_not_yet_searched_roster(self):
        self.fill(self.Busy())
        apw.enqueue(self.con, {"league": "nhl", "player_id": 9102, "team": "CHI", "priority": 9}, NOW)
        due = apw.due_jobs(self.con, NOW + dt.timedelta(days=1), 10)
        self.assertEqual([j["player_id"] for j in due], [str(BOLDY), "9102"])

    def test_busy_search_missing_featured_slot_retries_early(self):
        apw.enqueue(self.con, {"league": "nhl", "player_id": BOLDY, "team": "MIN", "priority": 1}, NOW)
        job = apw.due_jobs(self.con, NOW, 1)[0]
        detail = {"problems": [apw.SEARCH_UNFINISHED], "athlete": {}}
        for rows in ([], [{"slots": {"hero": True, "mobile": False}}]):
            with patch.object(apw, "search_athlete", return_value=detail), patch.object(apw, "publish", return_value=rows):
                apw.work_job(self.con, None, self.media, job, NOW)
            self.assertEqual(apw.due_jobs(self.con, NOW + dt.timedelta(hours=1), 10), [])
            self.assertEqual(len(apw.due_jobs(self.con, NOW + dt.timedelta(hours=3), 10)), 1)


    def test_query_service_lag_does_not_stop_a_read_but_database_lag_waits(self):
        class Lagged:
            def __init__(self, kind):
                self.kind, self.urls = kind, []

            def get_json(self, url):
                self.urls.append(url)
                return {"error": {"code": "maxlag", "type": self.kind}} if "maxlag" in url else {"search": []}
        t = Lagged("wikibase-queryservice")
        self.assertEqual(rw.api(t, rw.WIKIDATA, {}), {"search": []})
        t = Lagged("db")
        with patch.object(rw.time, "sleep") as wait, self.assertRaises(rw.Refused):
            rw.api(t, rw.WIKIDATA, {})
        self.assertEqual([c.args[0] for c in wait.call_args_list], list(rw.LAG_WAITS))


class CarouselFirst(Base):
    def payload(self, pid=BOLDY, team="MIN", league="nhl", images=None):
        game = {"league": league, "game_id": "game1", "state": "in",
                "home": {"abbrev": team, "score": 1}, "away": {"abbrev": "CHI", "score": 0}}
        lead = {**game, "featured": {"player_id": pid, "player": "Featured player", "team": team},
                "images": images or {"hero": None, "mobile": None}}
        return ({"contract": "home-edition-v1", "day": "2026-12-28", "lead": lead,
                 "discoveries": [], "scoreboard": [game]},
                {"contract": "home-live-v1", "day": "2026-12-28", "scoreboard": [game]})

    def queue(self, pid, team="MIN", league="nhl", priority=9):
        apw.enqueue(self.con, {"league": league, "player_id": pid, "team": team, "priority": priority}, NOW)

    def mark_busy(self, pid, actual_at):
        self.con.execute("UPDATE athlete_photo_jobs SET status='incomplete', next_attempt_at=?, last_error=? "
                         "WHERE player_id=?", ((NOW + dt.timedelta(hours=12)).isoformat(),
                                               apw.SEARCH_UNFINISHED, str(pid)))
        self.con.execute("""INSERT INTO recap_photo_searches(league,subject_key,query_key,state,error,updated_at)
                            VALUES ('nhl',?,'search:name','failed',?,?)""",
                         (rp.player_key(pid), "commons.wikimedia.org refused: " + rw.SEARCH_BUSY,
                          actual_at.isoformat()))
        self.con.commit()

    def test_old_busy_retry_is_promoted_and_background_never_runs(self):
        self.queue(BOLDY)
        self.queue(9102, "CHI", priority=1)
        self.mark_busy(BOLDY, NOW - dt.timedelta(minutes=11))
        # Original worker would select the unrelated player because the visible one is not due.
        self.assertEqual([j["player_id"] for j in apw.due_jobs(self.con, NOW, 5)], ["9102"])
        self.load_carousel.return_value = self.payload()
        with patch.object(apw, "work_job", return_value={}) as run:
            apw.work(self.con, 5, FakeCommons(), self.media, now=NOW)
        self.assertEqual([c.args[3]["player_id"] for c in run.call_args_list], [str(BOLDY)])
        self.assertGreaterEqual(self.load_carousel.call_count, 2)

    def test_active_cooldown_pauses_bulk_and_survives_new_batch(self):
        self.queue(BOLDY)
        self.queue(9102, "CHI")
        self.mark_busy(BOLDY, NOW - dt.timedelta(minutes=2))
        self.load_carousel.return_value = self.payload()
        t = FakeCommons()
        with patch.object(apw, "work_job") as run:
            for _ in range(2):
                self.assertEqual(apw.work(self.con, 20, t, self.media, now=NOW), [])
            run.assert_not_called()
        row = self.con.execute("SELECT next_attempt_at FROM athlete_photo_jobs WHERE player_id=?",
                               (str(BOLDY),)).fetchone()
        self.assertEqual(row[0], (NOW + dt.timedelta(minutes=8)).isoformat())

    def test_new_missing_carousel_player_preempts_next_background_job_even_other_league(self):
        empty = self.load_carousel.return_value
        self.load_carousel.side_effect = [empty, self.payload(), self.payload()]
        self.queue(44, "BOS", "nba")
        self.queue(45, "BOS", "nba")
        with patch.object(apw, "work_job", return_value={}) as run:
            apw.work(self.con, 2, FakeCommons(), self.media, league="nba", now=NOW)
        self.assertEqual([c.args[3]["player_id"] for c in run.call_args_list], ["44", str(BOLDY)])

    def test_completed_background_job_with_missing_crop_gets_one_recovery_pass(self):
        self.queue(BOLDY)
        self.queue(9102, "CHI")
        self.con.execute("UPDATE athlete_photo_jobs SET status='complete' WHERE player_id=?", (str(BOLDY),))
        self.con.commit()
        self.load_carousel.return_value = self.payload()
        detail = {"problems": [], "athlete": {}}
        rows = [{"slots": {"hero": True, "mobile": False}}]
        with patch.object(apw, "search_athlete", return_value=detail) as search, patch.object(apw, "publish", return_value=rows):
            apw.work(self.con, 20, FakeCommons(), self.media, now=NOW)
            apw.work(self.con, 20, FakeCommons(), self.media, now=NOW)
        self.assertEqual(search.call_count, 1)
        self.assertEqual(self.con.execute("SELECT status FROM athlete_photo_jobs WHERE player_id=?",
                                          ("9102",)).fetchone()[0], "queued")
        self.assertEqual(self.con.execute("SELECT status FROM athlete_photo_jobs WHERE player_id=?",
                                          (str(BOLDY),)).fetchone()[0], "incomplete")

    def test_persisted_busy_cooldown_skips_text_for_new_visible_player(self):
        self.queue(9102)
        self.mark_busy(9102, NOW - dt.timedelta(minutes=2))
        self.load_carousel.return_value = self.payload()
        t = FakeCommons()
        with patch.object(apw, "publish", return_value=[]):
            apw.work(self.con, 1, t, self.media, now=NOW)
        self.assertFalse(any(c.get("list") == "search" for c in t.calls))
        self.assertTrue(any(c.get("list") == "categorymembers" for c in t.calls))

    def test_api_failure_never_falls_through_to_bulk(self):
        self.queue(9102)
        self.load_carousel.side_effect = OSError("dev endpoint inaccessible")
        with patch.object(apw, "work_job") as run, self.assertRaisesRegex(RuntimeError, "backfill paused"):
            apw.work(self.con, 20, FakeCommons(), self.media, now=NOW)
        run.assert_not_called()

    def test_only_missing_mobile_current_result_and_excludes_canceled_games(self):
        (self.media / "ok.jpg").write_bytes(b"photo")
        image = {"url": lib.URL_PREFIX + "ok.jpg", "kind": "photo"}
        edition, live = self.payload(images={"hero": image, "mobile": None})
        edition["lead"]["current"] = {"subject": {"lp_id": 9102, "name": "Actual result", "team": "MIN"}}
        misses = list(apw.carousel_missing(edition, live, self.media))
        self.assertEqual((misses[0]["player_id"], misses[0]["slots"]), ("9102", ["mobile"]))
        live["scoreboard"][0]["flag"] = "canceled"
        self.assertEqual(list(apw.carousel_missing(edition, live, self.media)), [])

    def test_disk_snapshot_publishes_photo_without_search_and_preserves_research(self):
        import home_edition_store as store
        self.fill()  # actual fake Commons search, rights/identity/crop gates and library publish
        db = self.media / "copy.db"
        with sqlite3.connect(db) as disk:
            self.con.backup(disk)
            edition, live = self.payload()
            store.publish(str(db), edition, [{"untouched": "board"}])
            before = store._path(str(db)).read_bytes().split(b"\n", 1)[1]
            self.load_carousel.side_effect = lambda api: (store.read(str(db))[1], live)
            self.load_carousel.return_value = None
            # Make the recovered image available immediately without another provider query.
            t = FakeCommons()
            self.assertEqual(apw.work(disk, 1, t, self.media, now=NOW), [])
            fresh = store.read(str(db))[1]
            self.assertTrue(fresh["lead"]["images"]["hero"])
            self.assertTrue(fresh["lead"]["images"]["mobile"])
            self.assertEqual(t.calls, [])
            self.assertEqual(store._path(str(db)).read_bytes().split(b"\n", 1)[1], before)
            original = fresh["lead"].pop("images")
            edition["lead"].pop("images")
            self.assertEqual(fresh, edition)
            self.assertTrue(original["hero"]["credit"])

    def test_snapshot_compare_and_swap_rejects_changed_edition(self):
        import home_edition_store as store
        db = str(self.media / "copy.db")
        edition, _ = self.payload()
        store.publish(db, edition, [])
        expected = json.loads(json.dumps(edition))
        expected["lead"]["headline"] = "old"
        before = store._path(db).read_bytes()
        self.assertFalse(store.refresh_carousel_images(db, expected, {("nhl", "game1"): {"hero": {"url": "new"}}}))
        self.assertEqual(store._path(db).read_bytes(), before)


class HomeShowsOnlyRealPhotos(Base):
    def test_an_illustration_is_never_served_to_a_real_photo_request_and_a_miss_goes_to_the_free_queue(self):
        (self.media / "ill.jpg").write_bytes(picture())
        self.con.execute("""INSERT INTO athlete_images(id, league, player_id, team, opponent, status, kind, file,
                            cost_usd, created_at) VALUES ('ill','nhl',?, 'MIN','*','usable','illustration','ill.jpg',0.04,?)""",
                         (str(BOLDY), NOW.isoformat()))
        self.con.commit()
        req = {"league": "nhl", "player": str(BOLDY), "team": "MIN", "opponent": "CHI", "slot": "hero", "priority": 1}
        out = lib.resolve(self.con, req, now=NOW, kinds=lib.REAL_PHOTOS, queue="free")
        self.assertIsNone(out["image"])
        self.assertEqual(self.con.execute("SELECT priority FROM athlete_photo_jobs").fetchone()[0], 1)
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM image_jobs").fetchone()[0], 0)
        # Without the filter (the paid pipeline's own reads) the illustration is still there.
        self.assertTrue(lib.lookup(self.con, req)["usable"])

    def test_a_slot_whose_crop_failed_is_skipped(self):
        self.fill()
        self.con.execute("UPDATE athlete_images SET validation_json=json_set(validation_json, '$.slots.hero', json('false'))")
        self.con.commit()
        req = {"league": "nhl", "player": str(BOLDY), "team": "MIN", "opponent": "*"}
        self.assertFalse(lib.lookup(self.con, {**req, "slot": "hero"}, kinds=lib.REAL_PHOTOS)["usable"])
        self.assertTrue(lib.lookup(self.con, {**req, "slot": "story"}, kinds=lib.REAL_PHOTOS)["usable"])

    def test_a_game_story_gets_a_named_player_who_is_still_on_the_team(self):
        self.fill()
        image = lib.team_photo(self.con, "nhl", ["CHI", None, "MIN"], "story", now=NOW)
        self.assertTrue(image["archive_caption"].startswith("Matt Boldy · File photo"), image["archive_caption"])
        self.assertIsNone(lib.team_photo(self.con, "nhl", ["CHI"], "story", now=NOW))
        self.con.execute("UPDATE players SET team='CHI' WHERE id=?", (BOLDY,))  # traded: the MIN row no longer serves
        self.assertIsNone(lib.team_photo(self.con, "nhl", ["CHI", "MIN"], "story", now=NOW))

    def test_home_hits_and_misses_do_not_wait_for_the_ingest_writer(self):
        import home_edition
        import publish_home_edition
        from contextlib import closing
        path = self.media / "photos.db"
        with closing(sqlite3.connect(path, timeout=1)) as reader, closing(sqlite3.connect(path)) as writer:
            reader.execute("PRAGMA journal_mode=WAL")
            lib.init(reader)
            (self.media / "hit.jpg").touch()
            reader.execute("""INSERT INTO athlete_images
                (id,league,player_id,team,status,kind,file,created_at)
                VALUES ('hit','nhl','1','MIN','usable','photo','hit.jpg',?)""", (NOW.isoformat(),))
            reader.commit()
            writes = []
            reader.set_trace_callback(writes.append)
            writer.execute("BEGIN IMMEDIATE")
            try:
                req = dict(league="nhl", team="MIN", opponent="CHI", slot="hero", priority=1)
                hit = home_edition.load_image(reader, dict(req, player="1"), NOW)
                miss = home_edition.load_image(reader, dict(req, player="2"), NOW)
                self.assertEqual(hit["image"]["id"], "hit")
                self.assertIsNone(miss["image"])
                self.assertFalse(any(sql.strip().upper().startswith(("BEGIN", "INSERT", "CREATE", "UPDATE"))
                                     for sql in writes), writes)
            finally:
                writer.rollback()
            # The request leaves no record. The publisher asks for the same slots and records them.
            for player in ("1", "2"):
                publish_home_edition._photo(reader, dict(req, player=player), NOW)
            self.assertEqual(reader.execute("SELECT player, selected FROM editorial_image_lookups ORDER BY player").fetchall(),
                             [("1", "hit"), ("2", None)])
            self.assertEqual(reader.execute("SELECT player_id, priority FROM athlete_photo_jobs").fetchall(), [("2", 1)])
            self.assertEqual(reader.execute("SELECT COUNT(*) FROM image_jobs").fetchone()[0], 0)

    def test_home_asks_for_real_photos_on_the_free_queue(self):
        import publish_home_edition
        seen = {}
        with patch.object(lib, "resolve", side_effect=lambda con, request, now=None, **kw: seen.update(kw) or {"image": None}):
            publish_home_edition._photo(self.con, {"league": "nhl"}, NOW)
        self.assertEqual(seen, {"kinds": lib.REAL_PHOTOS, "queue": "free", "schema_ready": True})


class FakeModels:
    """OpenRouter answers for the existing pipeline's image model and checker."""

    def __init__(self, likeness=0.9, logos=False):
        self.calls, self.likeness, self.logos = [], likeness, logos

    def chat(self, payload):
        self.calls.append(payload)
        if payload.get("modalities"):
            import base64
            url = "data:image/jpeg;base64," + base64.b64encode(picture(seed=7, w=800, h=1200)).decode()
            return {"choices": [{"message": {"images": [{"image_url": {"url": url}}]}}], "usage": {"cost": 0.039}}
        verdict = {"likeness": self.likeness, "logos_or_wordmarks": self.logos, "other_text": False,
                   "number_seen": "12", "other_people": False, "anatomy_ok": True, "artifacts_ok": True,
                   "confidence": 0.9, "reasons": ["logo on the chest"] if self.logos else []}
        return {"choices": [{"message": {"content": json.dumps(verdict)}}], "usage": {"cost": 0.002}}


class PackCardArt(Base):
    def setUp(self):
        super().setUp()
        self.fill()
        card_art.enqueue(self.con, {"league": "nhl", "player_id": BOLDY, "team": "MIN", "player": "Matt Boldy",
                                    "jersey": "12", "color": "#154734", "priority": 1}, NOW)

    def test_off_by_default_makes_no_call(self):
        models = FakeModels()
        with patch.dict(os.environ, {"LP_CARD_ART": "", "OPENROUTER_API_KEY": "k"}):
            out = card_art.work(self.con, 5, models, self.media, NOW)
        self.assertEqual(out["skipped"], "LP_CARD_ART is off")
        self.assertEqual(models.calls, [])

    def test_uses_the_pipelines_model_and_budget_and_stores_labeled_art(self):
        models = FakeModels()
        with patch.dict(os.environ, {"LP_CARD_ART": "shadow", "OPENROUTER_API_KEY": "k"}):
            out = card_art.work(self.con, 5, models, self.media, NOW)
        self.assertEqual(out["made"], 1)
        self.assertEqual(models.calls[0]["model"], editorial_pipeline.IMAGE_MODEL)
        self.assertEqual(models.calls[0]["image_config"], {"aspect_ratio": "2:3"})
        self.assertIn("no logos", models.calls[0]["messages"][0]["content"][0]["text"])
        self.assertEqual(models.calls[1]["model"], editorial_pipeline.VALIDATOR_MODEL)
        art = lib.lookup(self.con, {"league": "nhl", "player": str(BOLDY), "team": "MIN", "opponent": "*",
                                    "slot": "mobile"}, kinds=lib.CARD_ART)
        image = lib.image_for(art, "mobile")
        self.assertEqual(image["disclosure"], "AI artwork")
        self.assertIn("reference photo: All-Pro Reels", image["credit"])
        spent = self.con.execute("SELECT SUM(cost_usd) FROM image_attempts WHERE stage LIKE 'card_art%'").fetchone()[0]
        self.assertAlmostEqual(spent, 0.041)
        # A real photo request never gets the art.
        self.assertFalse(lib.lookup(self.con, {"league": "nhl", "player": str(BOLDY), "team": "MIN", "opponent": "*",
                                               "slot": "mobile"}, kinds=("card_art_x",))["usable"])

    def test_a_logo_fails_the_check_and_the_daily_budget_stops_spending(self):
        models = FakeModels(logos=True)
        budget = editorial_pipeline.Budget(self.con, run_limit=1.0, daily_limit=0.05, now=NOW)
        with patch.dict(os.environ, {"LP_CARD_ART": "shadow", "OPENROUTER_API_KEY": "k"}):
            out = card_art.work(self.con, 5, models, self.media, NOW, budget=budget)
        self.assertEqual(out["made"], 0)
        self.assertEqual(out["results"][0]["status"], "stopped")
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM athlete_images WHERE kind='card_art' AND status='usable'")
                         .fetchone()[0], 0)
        self.assertLessEqual(budget.spent, 0.05 + 1e-9)

    def test_no_verified_reference_means_no_call(self):
        self.con.execute("UPDATE athlete_images SET validation_json=json_set(validation_json, '$.identity', 'none')")
        self.con.commit()
        models = FakeModels()
        with patch.dict(os.environ, {"LP_CARD_ART": "shadow", "OPENROUTER_API_KEY": "k"}):
            out = card_art.work(self.con, 5, models, self.media, NOW)
        self.assertEqual(out["results"][0]["status"], "waiting")
        self.assertEqual(models.calls, [])


class CollectibleCards(Base):
    def test_a_card_with_no_photo_queues_the_athlete_and_a_pack_card_queues_art(self):
        photo = collectibles.card_photo(self.con, "nhl", "4565257", "MIN", "CHI", pack=True, jersey="12")
        self.assertIsNone(photo)
        self.assertEqual(self.con.execute("SELECT priority, reason FROM athlete_photo_jobs").fetchone()[:],
                         (1, "collectible card"))
        self.assertEqual(self.con.execute("SELECT jersey FROM card_art_jobs").fetchone()[0], "12")

    def test_called_it_cards_get_the_free_photo_and_pack_cards_get_art_only_when_on(self):
        self.fill()
        free = collectibles.card_photo(self.con, "nhl", "4565257", "MIN", "CHI")
        self.assertEqual(free["kind"], "photo")
        with patch.dict(os.environ, {"LP_CARD_ART": "shadow", "OPENROUTER_API_KEY": "k"}):
            card_art.enqueue(self.con, {"league": "nhl", "player_id": BOLDY, "team": "MIN"}, NOW)
            card_art.work(self.con, 5, FakeModels(), self.media, NOW)
            self.assertEqual(collectibles.card_photo(self.con, "nhl", "4565257", "MIN", "CHI", pack=True)["kind"], "photo")
        with patch.dict(os.environ, {"LP_CARD_ART": "on"}):
            self.assertEqual(collectibles.card_photo(self.con, "nhl", "4565257", "MIN", "CHI", pack=True)["kind"], "card_art")
            self.assertEqual(collectibles.card_photo(self.con, "nhl", "4565257", "MIN", "CHI", pack=False)["kind"], "photo")


if __name__ == "__main__":
    unittest.main()
