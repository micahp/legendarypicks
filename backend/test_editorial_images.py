"""The athlete image library and its automated pipeline, end to end with fake network calls.

The fakes stand in for Wikimedia Commons and OpenRouter only; everything else (licensing rules,
image checks, treatment choice, validation, storage, queue, budget, serving) is the real code.
"""
import base64
import datetime as dt
import io
import json
import random
import sqlite3
import urllib.parse
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

import editorial_images as lib
import editorial_pipeline as pipe

NOW = dt.datetime(2026, 12, 26, 18, 0, tzinfo=dt.timezone.utc)
CC_BY = {"LicenseUrl": "https://creativecommons.org/licenses/by/2.0", "LicenseShortName": "CC BY 2.0",
         "Artist": "<a href='x'>Erik Drost</a>"}


def picture(w=1600, h=900, seed=1, subject=(0.55, 0.15, 0.85, 0.95)) -> bytes:
    """A busy synthetic photo: noise for texture (so it reads as sharp), a subject block and a
    dark lower left where a headline goes."""
    rnd = random.Random(seed)
    im = Image.new("RGB", (w, h), (30, 40, 60))
    d = ImageDraw.Draw(im)
    for _ in range(900):
        x, y = rnd.randrange(w), rnd.randrange(h)
        d.rectangle((x, y, x + rnd.randrange(4, 30), y + rnd.randrange(4, 30)),
                    fill=(rnd.randrange(256), rnd.randrange(256), rnd.randrange(256)))
    x0, y0, x1, y1 = subject
    d.rectangle((x0 * w, y0 * h, x1 * w, y1 * h), fill=(240, 200, 40))
    d.rectangle((0, h * 0.55, w * 0.62, h), fill=(8, 8, 12))
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=90)
    return buf.getvalue()


def jpeg_url(data: bytes) -> str:
    return "data:image/jpeg;base64," + base64.b64encode(data).decode()


class FakeNet(pipe.Transport):
    """Commons answers from `files`; the vision model answers from `verdicts` by file title; the
    image model returns `generated`; the validator fails the first `fail_validations` checks."""

    def __init__(self, files, verdicts, generated=None, fail_validations=0, team_files=(), ball_counts=(1, 1)):
        super().__init__(api_key="test")
        # team_files answer only the team-and-season search (Commons filing a photo under the team)
        self.files, self.verdicts, self.team_files, self.ball_counts = files, verdicts, list(team_files), ball_counts
        self.generated = generated or picture(seed=9)
        self.fail_validations = fail_validations
        self.calls = {"image": 0, "vision": 0, "validate": 0}
        self.edition = {}

    def get_json(self, url):
        if "home/edition" in url:
            return self.edition
        if "list=categorymembers" in url or "list=search" in url:
            key = "categorymembers" if "categorymembers" in url else "search"
            team = "Pacers" in urllib.parse.unquote_plus(url)
            return {"query": {key: [{"title": f["title"]} for f in (self.team_files if team else self.files)]}}
        asked = urllib.parse.unquote_plus(url)
        pool = [f for f in self.files + self.team_files if f["title"] in asked]
        return {"query": {"pages": {str(i): {"title": f["title"], "imageinfo": [{
            "mime": "image/jpeg", "url": "https://upload/" + f["title"], "thumburl": "https://upload/" + f["title"],
            "descriptionurl": "https://commons/" + f["title"], "width": 1600, "height": 900, "sha1": "x",
            "extmetadata": {k: {"value": v} for k, v in f["meta"].items()}}]} for i, f in enumerate(pool)}}}

    def get_bytes(self, url):
        title = url.split("/", 3)[-1]
        return next(f["bytes"] for f in self.files + self.team_files if f["title"] == title)

    def chat(self, payload):
        model, text = payload["model"], payload["messages"][0]["content"][0]["text"]
        if payload.get("modalities"):
            self.calls["image"] += 1
            return {"choices": [{"message": {"images": [{"image_url": {"url": jpeg_url(self.generated)}}]}}],
                    "usage": {"cost": 0.039}}
        if model == pipe.VALIDATOR_MODEL:
            self.calls["validate"] += 1
            if "independent checker" not in text:
                body = {"face_point": [0.7, 0.3], "ball_count": self.ball_counts[0]}
            else:
                ok = self.fail_validations <= 0
                self.fail_validations -= 1
                body = {"likeness": 0.9 if ok else 0.4, "uniform_team_correct": True, "jersey_number_correct": True,
                        "anatomy_ok": ok, "ball_ok": True, "ball_count": self.ball_counts[1], "equipment_ok": True, "artifacts_ok": True,
                        "opponent_neutral_ok": True, "face_clipped": {"hero": False, "mobile": False},
                        "headline_readable": {"hero": True, "mobile": True}, "confidence": 0.9 if ok else 0.5,
                        "pass": ok, "reasons": [] if ok else ["extra finger on left hand"]}
            return {"choices": [{"message": {"content": json.dumps(body)}}], "usage": {"cost": 0.004}}
        self.calls["vision"] += 1
        title = next(f["title"] for f in self.files + self.team_files if f["title"] in text)
        return {"choices": [{"message": {"content": json.dumps(self.verdicts[title])}}], "usage": {"cost": 0.002}}


def verdict(**kw):
    base = {"identity_confidence": 0.95, "is_single_main_subject": True, "correct_team": True,
            "correct_uniform": True, "jersey_number_seen": "23", "face_visible": True, "face_point": [0.7, 0.3],
            "subject_box": [0.55, 0.15, 0.85, 0.95], "pose": "jump shot", "action": "three-point jump shot",
            "background_quality": 0.8, "watermark_or_text_overlay": False, "sharp": True, "headline_space": True,
            "identity_reference_usable": True, "uniform_reference_usable": False, "directly_publishable": True,
            "recommended_action": "use", "reason": "test"}
    base.update(kw)
    return base


@pytest.fixture
def con():
    c = sqlite3.connect(":memory:")
    lib.init(c)
    c.execute("CREATE TABLE players(id INTEGER PRIMARY KEY, name TEXT, team TEXT, league TEXT)")
    c.execute("INSERT INTO players VALUES (25160, 'Aaron Nesmith', 'IND', 'nba')")
    c.execute("CREATE TABLE roster_snapshots(id INTEGER PRIMARY KEY, league TEXT, status TEXT)")
    c.execute("CREATE TABLE roster_memberships(snapshot_id INTEGER, player_id TEXT, jersey TEXT)")
    c.execute("INSERT INTO roster_snapshots VALUES (1, 'nba', 'published')")
    c.execute("INSERT INTO roster_memberships VALUES (1, '25160', '23')")
    c.commit()
    return c


@pytest.fixture
def media(tmp_path, monkeypatch):
    m = tmp_path / "media"
    m.mkdir()
    monkeypatch.setattr(lib, "MEDIA", m)
    return m


def nesmith_job(con, priority=1):
    lib.enqueue(con, {"league": "nba", "player_id": 25160, "player": "Aaron Nesmith", "team": "IND",
                      "team_name": "Indiana Pacers", "priority": priority}, NOW)


REQ = {"league": "nba", "player": "25160", "team": "IND", "opponent": "UTAH", "slot": "hero"}
CELTICS = "File:Aaron Nesmith (51688510120).jpg"


# ----------------------------------------------------------------------- licensing

@pytest.mark.parametrize("meta,ok", [
    (CC_BY, True),
    ({"LicenseUrl": "https://creativecommons.org/licenses/by-sa/4.0", "LicenseShortName": "CC BY-SA 4.0", "Artist": "A"}, True),
    ({"LicenseUrl": "https://creativecommons.org/publicdomain/zero/1.0/", "LicenseShortName": "CC0"}, True),
    ({"LicenseShortName": "Public domain"}, True),
    ({"LicenseUrl": "https://creativecommons.org/licenses/by-nc/2.0", "LicenseShortName": "CC BY-NC 2.0", "Artist": "A"}, False),
    ({"LicenseUrl": "https://creativecommons.org/licenses/by-nd/2.0", "LicenseShortName": "CC BY-ND 2.0", "Artist": "A"}, False),
    ({"LicenseShortName": "All rights reserved"}, False),
    ({}, False),
    ({"LicenseUrl": "https://creativecommons.org/licenses/by/2.0", "LicenseShortName": "CC BY 2.0"}, False),
])
def test_eligibility_comes_only_from_machine_readable_licenses(meta, ok):
    eligible, reason, attribution = pipe.eligibility(meta)
    assert eligible is ok, reason
    if ok and "Artist" in meta:
        assert "Wikimedia Commons" in attribution


# ------------------------------------------------------------- Nesmith end to end

def test_nesmith_gets_a_generated_pacers_illustration_from_his_celtics_photo(con, media):
    celtics = {"title": CELTICS, "meta": CC_BY, "bytes": picture(seed=2)}
    net = FakeNet([celtics], {CELTICS: verdict(correct_team=False, correct_uniform=False,
                                               directly_publishable=False, recommended_action="generate")})
    nesmith_job(con)
    out = pipe.work(con, t=net, now=NOW)
    assert [r["status"] for r in out] == ["done"] and out[0]["level"] == 5
    assert net.calls["image"] == 1
    asset = lib._rows(con, "SELECT * FROM athlete_images WHERE status='usable'")[0]
    assert (asset["kind"], asset["opponent"], asset["model"]) == ("illustration", "*", pipe.IMAGE_MODEL)
    assert "No. 23" in asset["prompt"] and "Indiana Pacers" in asset["prompt"] and "three-point" in asset["prompt"]
    assert asset["attribution"].startswith("AI illustration; reference: Erik Drost")
    assert asset["cost_usd"] > 0 and json.loads(asset["validation_json"])["checks"]["readable"]
    # the page reads it for any opponent, with the disclosure, and nothing is generated on request
    page = lib.resolve(con, REQ, now=NOW)
    assert page["image"]["url"] == "/api/editorial/" + asset["file"]
    assert page["image"]["disclosure"] == "AI illustration"
    assert (media / asset["file"]).is_file()
    rep = pipe.report(con, "nba", "25160")
    assert rep["totals"]["generation_calls"] == 1 and rep["references"][0]["eligible"] == 1


def test_the_second_run_reuses_the_asset_with_no_generation(con, media):
    celtics = {"title": CELTICS, "meta": CC_BY, "bytes": picture(seed=2)}
    net = FakeNet([celtics], {CELTICS: verdict(correct_team=False, correct_uniform=False)})
    nesmith_job(con)
    pipe.work(con, t=net, now=NOW)
    con.execute("UPDATE image_jobs SET status='queued'")  # the same athlete requested again
    second = pipe.work(con, t=net, now=NOW)
    assert second[0]["level"] == 0 and second[0]["cost"] == 0.0
    assert net.calls["image"] == 1
    assert con.execute("SELECT SUM(generated) FROM image_attempts").fetchone()[0] == 1
    for _ in range(3):
        lib.resolve(con, REQ, now=NOW)
    assert con.execute("SELECT SUM(generated) FROM editorial_image_lookups").fetchone()[0] == 0


# ---------------------------------------------------- cheapest treatment first

def run_one(con, v, **net_kw):
    f = {"title": "File:Athlete.jpg", "meta": CC_BY, "bytes": picture(seed=3)}
    net = FakeNet([f], {f["title"]: v}, **net_kw)
    nesmith_job(con)
    return pipe.work(con, t=net, now=NOW)[0], net


def test_a_good_current_team_photo_is_used_unchanged(con, media):
    out, net = run_one(con, verdict())
    assert out["level"] == 1 and net.calls["image"] == 0
    asset = lib._rows(con, "SELECT * FROM athlete_images WHERE status='usable'")[0]
    assert asset["kind"] == "photo" and "Erik Drost" in asset["attribution"]
    assert lib.resolve(con, REQ, now=NOW)["image"]["disclosure"] is None


def test_a_small_subject_is_cropped_without_a_model(con, media):
    out, net = run_one(con, verdict(subject_box=[0.6, 0.4, 0.75, 0.9]))
    assert out["level"] == 2 and net.calls["image"] == 0
    assert lib._rows(con, "SELECT kind FROM athlete_images WHERE status='usable'")[0]["kind"] == "crop"


def test_a_subject_at_the_edge_gets_its_background_extended(con, media):
    out, net = run_one(con, verdict(face_point=[0.95, 0.3], subject_box=[0.7, 0.1, 1.0, 1.0]))
    assert out["level"] == 3 and net.calls["image"] == 1


def test_poor_surroundings_get_a_generative_edit(con, media):
    out, net = run_one(con, verdict(background_quality=0.2))
    assert out["level"] == 4 and net.calls["image"] == 1


def test_a_failed_validation_is_stored_as_rejected_and_retried(con, media):
    out, net = run_one(con, verdict(correct_team=False, correct_uniform=False), fail_validations=1)
    assert out["status"] == "done" and net.calls["image"] == 2
    rejected = lib._rows(con, "SELECT * FROM athlete_images WHERE status='rejected'")
    assert rejected and "extra finger" in rejected[0]["rejection"] and rejected[0]["file"].startswith("rejected/")
    usable = lib._rows(con, "SELECT prompt FROM athlete_images WHERE status='usable'")[0]
    assert "Fix these problems" in usable["prompt"]


def test_every_attempt_failing_leaves_the_logo_and_schedules_a_retry(con, media, monkeypatch):
    monkeypatch.setattr(pipe, "MAX_GENERATIONS", 2)
    out, net = run_one(con, verdict(correct_team=False, correct_uniform=False), fail_validations=9)
    assert out["status"] == "fallback" and net.calls["image"] == 2
    job = lib._rows(con, "SELECT * FROM image_jobs")[0]
    assert job["status"] == "fallback" and job["next_attempt_at"] > NOW.isoformat()
    assert lib.resolve(con, REQ, now=NOW)["image"] is None


def test_without_any_eligible_reference_nothing_is_invented(con, media):
    nc = {"LicenseUrl": "https://creativecommons.org/licenses/by-nc/2.0", "LicenseShortName": "CC BY-NC 2.0", "Artist": "A"}
    net = FakeNet([{"title": "File:Nesmith NC.jpg", "meta": nc, "bytes": picture()}], {})
    nesmith_job(con)
    out = pipe.work(con, t=net, now=NOW)[0]
    assert out["status"] == "fallback" and net.calls["image"] == 0 and net.calls["vision"] == 0
    ref = lib._rows(con, "SELECT * FROM image_references")[0]
    assert ref["eligible"] == 0 and "non-commercial" in ref["ineligible_reason"]


def test_the_budget_stops_spending_and_puts_the_job_back(con, media):
    net = FakeNet([{"title": CELTICS, "meta": CC_BY, "bytes": picture()}],
                  {CELTICS: verdict(correct_team=False, correct_uniform=False)})
    nesmith_job(con)
    out = pipe.work(con, t=net, budget=pipe.Budget(con, run_limit=0.01, now=NOW), now=NOW)
    assert out[0]["status"] == "stopped" and net.calls["image"] == 0
    assert lib._rows(con, "SELECT status FROM image_jobs")[0]["status"] == "queued"


# ---------------------------------------------------------------- queue and pages

def test_a_page_miss_queues_the_athlete_opponent_neutral_at_the_page_priority(con, media):
    lib.resolve(con, {**REQ, "name": "Aaron Nesmith", "team_name": "Indiana Pacers", "priority": 4}, now=NOW)
    lib.resolve(con, {**REQ, "slot": "mobile", "priority": 1}, now=NOW)
    jobs = lib._rows(con, "SELECT * FROM image_jobs")
    assert len(jobs) == 1 and (jobs[0]["opponent"], jobs[0]["priority"], jobs[0]["player"]) == ("*", 1, "Aaron Nesmith")


def test_the_queue_runs_lead_first(con, media):
    for pid, prio in ((1, 5), (2, 1), (3, 3)):
        lib.enqueue(con, {"league": "nba", "player_id": pid, "team": "IND", "priority": prio}, NOW)
    assert [j["player_id"] for j in pipe._jobs(con, NOW, 10)] == ["2", "3", "1"]


def test_todays_edition_fills_the_queue(con, media):
    net = FakeNet([], {})
    net.edition = {"scoreboard": [{"league": "nba", "home": {"abbrev": "UTAH", "name": "Utah Jazz"},
                                   "away": {"abbrev": "IND", "name": "Indiana Pacers"}}],
                   "lead": {"league": "nba", "featured": {"player_id": 25160, "player": "Aaron Nesmith", "team": "IND"}},
                   "discoveries": [{"league": "nhl", "featured": {"player_id": 7, "player": "X", "team": "NYI"}}],
                   "free_research": [{"league": "nba", "player_id": 25160, "player": "Aaron Nesmith", "team": "IND"}]}
    assert pipe.enqueue_edition(con, net, api="http://x/api") == 3
    jobs = {j["player_id"]: j for j in lib._rows(con, "SELECT * FROM image_jobs")}
    assert jobs["25160"]["priority"] == 1 and jobs["25160"]["team_name"] == "Indiana Pacers" and jobs["7"]["priority"] == 2


def test_only_one_worker_runs_at_a_time(con, media):
    import fcntl
    held = open(media / ".worker.lock", "w")
    fcntl.flock(held, fcntl.LOCK_EX)
    nesmith_job(con)
    assert pipe.work(con, t=FakeNet([], {}), now=NOW) == []
    fcntl.flock(held, fcntl.LOCK_UN)


def test_card_crops_and_headline_contrast_are_checked_on_the_real_card_shapes():
    data = picture()
    comps = pipe.card_composites(data, pipe.focal_points((1600, 900), [0.7, 0.3]), "A headline as long as the edition's own.")
    assert set(comps) == {"hero-780x420", "mobile-358x268", "story-340x191", "story-358x201"}
    assert Image.open(io.BytesIO(comps["mobile-358x268"])).size == (716, 536)
    assert pipe.headline_contrast(comps["hero-780x420"], "hero") >= 4.5
    white = io.BytesIO()
    Image.new("RGB", (1600, 900), (250, 250, 250)).save(white, "JPEG")
    bright = pipe.card_composites(white.getvalue(), {}, "x")["story-340x191"]
    assert pipe.headline_contrast(bright, "story") < 4.5


# ------------------------------------------------------------- serving and health

def test_focal_points_keep_the_face_in_the_card():
    # object-position x% puts the face in the middle of a phone card: window left edge plus half the card
    f = lib.focal_for((358, 268), (1600, 900), (0.55, 0.3))
    full = 1600 * 268 / 900
    assert abs(0.55 * full - (f["x"] / 100 * (full - 358) + 179)) < 1
    assert lib.focal_for((780, 420), (1600, 900), (0.5, 0.5))["x"] == 50.0
    assert lib.focal_for((358, 268), (1600, 900), (0.98, 0.3))["x"] == 100.0


def test_files_are_served_by_the_backend_without_a_frontend_rebuild(media):
    from fastapi import HTTPException
    from routers import home
    (media / "nba-25160-abc.jpg").write_bytes(picture())
    resp = home.editorial_file("nba-25160-abc.jpg")
    assert Path(resp.path) == media / "nba-25160-abc.jpg" and "immutable" in resp.headers["cache-control"]
    for bad in ("../picks.db", "rejected%2Fx.jpg", "x.svg", ".worker.lock", "nope.jpg"):
        with pytest.raises(HTTPException):
            home.editorial_file(bad)


def test_a_missing_media_folder_is_loud(con, tmp_path, monkeypatch, caplog):
    gone = tmp_path / "gone"
    monkeypatch.setattr(lib, "MEDIA", gone)
    with caplog.at_level("ERROR", logger="editorial_images"):
        with pytest.raises(lib.LibraryUnavailable):
            lib.lookup(con, REQ, now=NOW)
    assert any(str(gone) in r.getMessage() for r in caplog.records)
    assert lib.library_status(con)["ok"] is False

    import home_edition
    absent = {}
    assert home_edition._image(con, {"image": home_edition.load_image}, "nba", 25160, "IND", "UTAH",
                               "hero", NOW, absent) is None
    assert absent["images"] == f"image library unavailable: media folder missing at {gone}"

    from routers.games import misc
    monkeypatch.setattr(misc, "_db", lambda: con)
    info = misc.health()
    assert info["status"] == "degraded" and str(gone) in info["editorial_images"]["error"]


def test_health_flags_a_usable_image_whose_file_is_gone(con, media):
    con.execute("""INSERT INTO athlete_images(id, league, player_id, team, status, kind, file, created_at)
                   VALUES ('a', 'nba', '1', 'IND', 'usable', 'photo', 'nba-1-x.jpg', ?)""", (NOW.isoformat(),))
    status = lib.library_status(con)
    assert status["ok"] is False and status["missing_files"] == ["a"]
    (media / "nba-1-x.jpg").write_bytes(b"x")
    assert lib.library_status(con)["ok"] is True


class RefusingNet(FakeNet):
    """Commons as it answered on 2026-12-26: HTTP 200 with an error key for the accented name."""

    def __init__(self, *a, refuse=("%C4%8D",), **kw):
        super().__init__(*a, **kw)
        self.refuse = refuse

    def get_json(self, url):
        if "list=search" in url and any(r in url for r in self.refuse):
            return {"error": {"code": "cirrussearch-too-busy-error"}}
        return super().get_json(url)


def test_a_refused_accented_search_is_asked_again_without_accents():
    net = RefusingNet([{"title": "File:Luka.jpg", "meta": CC_BY, "bytes": picture()}], {})
    assert [c["title"] for c in pipe.discover(net, '"Luka Dončić"')] == ["File:Luka.jpg"]


def test_a_refused_search_is_an_error_not_an_empty_answer():
    with pytest.raises(RuntimeError, match="too-busy"):
        pipe.discover(RefusingNet([], {}, refuse=("list=search",)), '"Aaron Nesmith"')


def test_a_call_on_our_own_provider_key_counts_at_the_providers_price():
    byok = {"usage": {"cost": 0, "is_byok": True, "cost_details": {"upstream_inference_cost": 0.0011}}}
    assert pipe._cost(byok, "vision") == pytest.approx(0.0011)
    assert pipe._cost({"usage": {"cost": 0, "is_byok": True}}, "vision") == pipe.EST_COST["vision"]
    assert pipe._cost({"usage": {"cost": 0.004, "is_byok": False}}, "vision") == pytest.approx(0.004)


def test_face_under_the_desktop_headline_fails_for_free():
    """The Nesmith miss (Dec 26): a face low and left sits under the headline block. The
    deterministic check catches it without a model call; a face up and right passes."""
    size = (1344, 768)
    low_left = [0.3, 0.8]
    focal = pipe.focal_points(size, low_left)
    clear = pipe.face_clear(size, focal, low_left)
    assert clear["hero-780x420"] is False
    up_right = [0.7, 0.3]
    clear = pipe.face_clear(size, pipe.focal_points(size, up_right), up_right)
    assert all(clear.values()), clear
    x, y = pipe.face_in_window((780, 420), size, pipe.focal_points(size, up_right)["hero"], up_right)
    assert abs(x - 0.7) < 0.01 and 0.25 < y < 0.35  # a 16:9 image has no width to spare in the lead


def test_refocus_recomputes_focal_points_for_free(tmp_path):
    con = sqlite3.connect(tmp_path / "r.db")
    lib.init(con)
    con.execute("INSERT INTO athlete_images (id, league, player_id, player, team, status, kind, file, width, height,"
                " focal_json, validation_json, created_at) VALUES ('a','nba','1','X','IND','usable','illustration',"
                "'a.jpg',1344,768,?,?, '2026-12-26')",
                (json.dumps({"mobile": {"x": 50, "y": 10}}), json.dumps({"face_point": [0.6, 0.3]})))
    con.execute("INSERT INTO athlete_images (id, league, player_id, player, team, status, kind, file, width, height,"
                " created_at) VALUES ('b','nba','2','Y','IND','usable','photo','b.jpg',1344,768,'2026-12-26')")
    out = {r["id"]: r for r in pipe.refocus(con)}
    assert out["a"]["refocused"] and out["a"]["after"] == pipe.focal_points((1344, 768), [0.6, 0.3])
    assert out["b"]["refocused"] is False
    stored = json.loads(con.execute("SELECT focal_json FROM athlete_images WHERE id='a'").fetchone()[0])
    assert set(stored) == {"hero", "mobile", "story"}


def test_a_real_photo_filed_under_the_team_wins_over_an_illustration(con, media):
    """Dec 26: Commons had current photos of Doncic and Ovechkin, but only the team-and-season
    search found them, and the pipeline generated anyway. A team-search photo of the athlete in
    the current uniform is now published before any generation."""
    celtics = {"title": CELTICS, "meta": CC_BY, "bytes": picture(seed=2)}
    pacers = {"title": "File:Pacers vs Knicks 2026 (1).jpg", "meta": CC_BY, "bytes": picture(seed=5)}
    net = FakeNet([celtics], {CELTICS: verdict(correct_team=False, correct_uniform=False, recommended_action="generate"),
                              pacers["title"]: verdict()}, team_files=[pacers])
    nesmith_job(con)
    out = pipe.work(con, t=net, now=NOW)
    assert out[0]["status"] == "done" and out[0]["level"] == 1
    assert net.calls["image"] == 0
    asset = lib._rows(con, "SELECT * FROM athlete_images WHERE status='usable'")[0]
    assert asset["kind"] == "photo" and asset["source_title"] == pacers["title"]


def test_a_team_photo_of_someone_else_is_only_a_uniform_reference(con, media):
    celtics = {"title": CELTICS, "meta": CC_BY, "bytes": picture(seed=2)}
    other = {"title": "File:Tyrese Haliburton 2026.jpg", "meta": CC_BY, "bytes": picture(seed=6)}
    net = FakeNet([celtics], {CELTICS: verdict(correct_team=False, correct_uniform=False, recommended_action="generate"),
                              other["title"]: verdict(identity_confidence=0.1, uniform_reference_usable=True)},
                  team_files=[other])
    nesmith_job(con)
    out = pipe.work(con, t=net, now=NOW)
    assert out[0]["level"] == 5 and net.calls["image"] == 1
    asset = lib._rows(con, "SELECT * FROM athlete_images WHERE status='usable'")[0]
    assert "current uniform design" in asset["prompt"]


@pytest.mark.parametrize("counts", [(2, 1), (1, 2), (None, 1), ("two", 1)])
def test_an_image_with_two_balls_or_an_uncounted_ball_is_rejected(con, media, monkeypatch, counts):
    """The Dec 26 Corum image passed with a football in each arm. Both counts must say one."""
    monkeypatch.setattr(pipe, "MAX_GENERATIONS", 1)
    celtics = {"title": CELTICS, "meta": CC_BY, "bytes": picture(seed=2)}
    net = FakeNet([celtics], {CELTICS: verdict(correct_team=False, correct_uniform=False, recommended_action="generate")},
                  ball_counts=counts)
    nesmith_job(con)
    out = pipe.work(con, t=net, now=NOW)
    assert out[0]["status"] == "fallback"
    rejected = lib._rows(con, "SELECT * FROM athlete_images WHERE status='rejected'")[0]
    assert "failed ball" in rejected["rejection"]


def test_ball_count_rule():
    assert pipe.ball_count_ok(1, 1, "1") and pipe.ball_count_ok(None, 3)
    assert not pipe.ball_count_ok(1, 1, 2) and not pipe.ball_count_ok(1, None)


def test_recheck_rejects_a_saved_image_with_two_balls_and_queues_it_again(con, media):
    celtics = {"title": CELTICS, "meta": CC_BY, "bytes": picture(seed=2)}
    net = FakeNet([celtics], {CELTICS: verdict(correct_team=False, correct_uniform=False, recommended_action="generate")})
    nesmith_job(con)
    pipe.work(con, t=net, now=NOW)
    net.ball_counts = (2, 2)
    out = pipe.recheck(con, t=net, budget=pipe.Budget(con, run_limit=0.1), media=media)
    assert out[0]["passed"] is False and "failed ball" in out[0]["reasons"][0]
    assert not lib._rows(con, "SELECT 1 FROM athlete_images WHERE status='usable'")
    assert lib._rows(con, "SELECT status FROM image_jobs")[0]["status"] == "queued"
    assert net.calls["image"] == 1  # the recheck itself generates nothing


def test_retire_takes_an_image_out_and_queues_the_athlete(con, media):
    celtics = {"title": CELTICS, "meta": CC_BY, "bytes": picture(seed=2)}
    net = FakeNet([celtics], {CELTICS: verdict(correct_team=False, correct_uniform=False, recommended_action="generate")})
    nesmith_job(con)
    pipe.work(con, t=net, now=NOW)
    asset = lib._rows(con, "SELECT id FROM athlete_images WHERE status='usable'")[0]["id"]
    assert pipe.retire(con, asset, "real photo missed")["retired"]
    row = lib._rows(con, "SELECT status, rejection FROM athlete_images WHERE id=?", (asset,))[0]
    assert row == {"status": "rejected", "rejection": "retired: real photo missed"}
    assert pipe.retire(con, asset, "again")["retired"] is False
