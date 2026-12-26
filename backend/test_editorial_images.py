"""Library-first editorial images: the rules of docs/research/editorial-images/library.mjs,
applied to Home Edition's real player ids."""
import datetime as dt
import json
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

import editorial_images as ei

ROOT = Path(__file__).resolve().parent.parent
RESEARCH = ROOT / "docs" / "research" / "editorial-images"
NOW = dt.datetime(2026, 12, 26, 18, 0, tzinfo=dt.timezone.utc)
REQ = {"league": "nfl", "player": "4775", "team": "LAR", "opponent": "SEA", "slot": "hero"}


@pytest.fixture
def media(tmp_path):
    shutil.copy(RESEARCH / "corum-hero.png", tmp_path / "corum-hero.png")
    return tmp_path


def sample(**patch):
    row = {**ei.load_catalog()[0], "reviewer": "unit-test", "rights": "cleared"}  # synthetic approval
    row.update(patch)
    return row


def select(media, *rows, request=REQ):
    return ei.lookup(request, items=list(rows), now=NOW, media=media, allow_test_only=False)


def test_the_catalog_publishes_nothing_yet(media):
    out = ei.lookup(REQ, now=NOW, media=media, allow_test_only=False)
    assert out["usable"] is False
    assert [m["action"] for m in out["matches"]] == ["excluded", "wrong-context"]
    for league, player, team, opp in (("nba", "29413", "LAL", "CLE"), ("nhl", "25921", "WSH", "PHI")):
        res = ei.lookup({"league": league, "player": player, "team": team, "opponent": opp, "slot": "story"},
                        now=NOW, media=media, allow_test_only=False)
        assert (res["action"], res["usable"]) == ("review", False)


def test_reuse_precedes_crop_then_background_then_reference_only(media):
    rows = [sample(id=v, slots={"hero": v}) for v in ("reference-only", "background", "crop", "as-is")]
    for expected in ("reuse", "crop", "background", "reference-only"):
        out = select(media, *rows)
        assert out["action"] == expected and out["usable"] is (expected == "reuse")
        rows.pop()
    assert select(media)["action"] == "source-photo"


@pytest.mark.parametrize("patch", [
    {"league": "nba"}, {"player": "999"}, {"team": "BUF"}, {"opponent": "CLE"}, {"rights": "pending"},
    {"rights": "blocked"}, {"expires": "2020-01-01T00:00:00Z"}, {"file": "absent.png"}, {"sha256": "bad"},
    {"reviewer": ""}, {"credit": ""}, {"slots": {"hero": "reject"}}, {"slots": {"mobile": "as-is"}},
])
def test_different_contexts_unreviewed_and_damaged_assets_are_not_reused(media, patch):
    assert select(media, sample(**patch))["usable"] is False


def test_an_opponent_neutral_asset_is_reused_for_any_opponent(media):
    assert select(media, sample(opponent="*"))["usable"] is True
    with pytest.raises(ValueError, match="player"):
        ei.lookup({**REQ, "player": ""}, items=[], now=NOW)


def test_test_only_assets_render_only_under_the_sandbox_switch_and_say_so(media):
    row = ei.load_catalog()[0]
    assert ei.lookup(REQ, items=[row], now=NOW, media=media, allow_test_only=False)["usable"] is False
    out = ei.lookup(REQ, items=[row], now=NOW, media=media, allow_test_only=True)
    img = ei.image_for(out, "hero")
    assert img["test_only"] is True and img["disclosure"] == "AI illustration"
    assert img["focal"] == {"x": 62, "y": 30} and img["url"] == "/editorial/corum-hero.png"


def test_a_second_request_reuses_the_same_asset_with_no_generation(media, monkeypatch):
    con = sqlite3.connect(":memory:")
    items = [sample(opponent="*")]
    monkeypatch.setattr(ei, "MEDIA", media)
    first = ei.resolve(con, REQ, now=NOW, items=items)
    second = ei.resolve(con, REQ, now=NOW + dt.timedelta(minutes=5), items=items)
    assert first["selected"] == second["selected"] == "corum-reconstruction"
    assert first["image"]["url"] == second["image"]["url"]
    rows = con.execute("SELECT action, selected, generated FROM editorial_image_lookups").fetchall()
    assert rows == [("reuse", "corum-reconstruction", 0)] * 2


def test_the_python_rules_match_the_offline_prototype(media, tmp_path):
    """Same catalog rows, same requests: library.mjs and this module agree."""
    if not shutil.which("node"):
        pytest.skip("node not installed")
    rows = [sample(id=f"r{i}", **p) for i, p in enumerate(
        [{}, {"rights": "pending"}, {"opponent": "CLE"}, {"slots": {"hero": "crop"}}, {"opponent": "*"}])]
    for r in rows:
        r["file"] = "corum-hero.png"
    script = tmp_path / "parity.mjs"
    script.write_text(
        "import { lookup } from %s\n" % json.dumps((RESEARCH / "library.mjs").as_uri()) +
        "const rows = JSON.parse(process.argv[2])\n" +
        "for (const r of rows) console.log(lookup(JSON.parse(process.argv[3]), [r]).matches[0].action)\n")
    out = subprocess.run(["node", str(script), json.dumps(rows), json.dumps(REQ)], capture_output=True,
                         text=True, cwd=RESEARCH, check=True).stdout.split()
    ours = [ei.lookup(REQ, items=[r], now=NOW, media=RESEARCH, allow_test_only=False)["matches"][0]["action"]
            for r in rows]
    assert out == ours


def test_the_tools_crop_without_generating_and_clear_only_with_a_reviewer(tmp_path):
    """scripts/editorial_images.py: crop keeps provenance, review refuses an unnamed clearance,
    and the cleared crop is then reused by the homepage lookup."""
    import hashlib, os
    (tmp_path / "orig").mkdir(); (tmp_path / "media").mkdir()
    shutil.copy(RESEARCH / "corum-hero.png", tmp_path / "orig" / "o.png")
    digest = hashlib.sha256((tmp_path / "orig" / "o.png").read_bytes()).hexdigest()
    (tmp_path / "cat.json").write_text(json.dumps([{
        "id": "o", "league": "nfl", "player": "4775", "team": "LAR", "opponent": "SEA", "kind": "photo",
        "file": "o.png", "stored": "originals", "sha256": digest, "source": "test", "credit": "test",
        "rights": "pending", "slots": {"hero": "review"}}]))
    env = {**os.environ, "LP_EDITORIAL_CATALOG": str(tmp_path / "cat.json"),
           "LP_EDITORIAL_MEDIA": str(tmp_path / "media"), "LP_EDITORIAL_ORIGINALS": str(tmp_path / "orig"),
           "LP_EDITORIAL_PREVIEWS": str(tmp_path / "prev")}
    tool = [sys.executable, str(ROOT / "scripts" / "editorial_images.py")]
    run = lambda *a, ok=True: subprocess.run(tool + list(a), env=env, capture_output=True, text=True, check=ok)
    run("crop", "--parent", "o", "--id", "c", "--box", "200,0,1400,788", "--focal", "60,30", "--slot", "hero",
        "--opponent", "*")
    row = [r for r in json.loads((tmp_path / "cat.json").read_text()) if r["id"] == "c"][0]
    assert row["parent"] == "o" and row["crop"]["of"] == [1672, 941] and row["rights"] == "pending"
    assert "No other edits" in row["changes"]
    assert run("review", "--id", "c", "--slot", "hero=as-is", "--rights", "cleared", ok=False).returncode != 0
    run("review", "--id", "c", "--slot", "hero=as-is", "--rights", "cleared", "--reviewer", "unit test")
    items = json.loads((tmp_path / "cat.json").read_text())
    out = ei.lookup(REQ, items=items, now=NOW, media=tmp_path / "media", allow_test_only=False)
    assert (out["action"], out["selected"]) == ("reuse", "c")
    assert [m["action"] for m in out["matches"] if m["id"] == "o"] == ["review"]  # the original is not served


# --------------------------------------------------------------------- a missing catalog

def test_a_missing_catalog_fails_loudly_instead_of_returning_nothing(tmp_path, monkeypatch, caplog):
    gone = tmp_path / "nowhere" / "catalog.json"
    monkeypatch.setattr(ei, "CATALOG", gone)
    with caplog.at_level("ERROR", logger="editorial_images"):
        with pytest.raises(ei.CatalogUnavailable, match="catalog missing at"):
            ei.lookup(REQ, now=NOW)
    assert any(str(gone) in r.getMessage() for r in caplog.records)
    status = ei.catalog_status(media=tmp_path)
    assert status["ok"] is False and str(gone) in status["error"]


def test_an_unreadable_catalog_fails_loudly_too(tmp_path):
    bad = tmp_path / "catalog.json"
    bad.write_text("{not json")
    with pytest.raises(ei.CatalogUnavailable, match="unreadable"):
        ei.load_catalog(bad)
    bad.write_text('{"items": []}')
    with pytest.raises(ei.CatalogUnavailable, match="not a list"):
        ei.load_catalog(bad)


def test_status_flags_a_cleared_image_whose_file_is_not_deployed(tmp_path, media):
    cat = tmp_path / "catalog.json"
    rows = [{"id": "here", "rights": "cleared", "file": "corum-hero.png"},
            {"id": "gone", "rights": "cleared", "file": "absent.jpg"},
            {"id": "lead", "rights": "pending", "file": "absent.jpg"}]
    cat.write_text(json.dumps(rows))
    status = ei.catalog_status(cat, media)
    assert (status["entries"], status["cleared"], status["missing_files"], status["ok"]) == (3, 2, ["gone"], False)
    cat.write_text(json.dumps(rows[:1] + rows[2:]))
    assert ei.catalog_status(cat, media)["ok"] is True


def test_the_homepage_names_the_missing_catalog_and_health_says_degraded(tmp_path, monkeypatch):
    import home_edition
    gone = tmp_path / "catalog.json"
    monkeypatch.setattr(ei, "CATALOG", gone)
    absent = {}
    img = home_edition._image(None, {"image": home_edition.load_image}, "nfl", 4775, "LAR", "SEA",
                              "hero", NOW, absent)
    assert img is None and absent["images"] == f"image library unavailable: catalog missing at {gone}"

    from routers.games import misc
    monkeypatch.setattr(misc, "_db", lambda: sqlite3.connect(":memory:"))
    info = misc.health()
    assert info["status"] == "degraded" and str(gone) in info["editorial_images"]["error"]
    monkeypatch.setattr(ei, "CATALOG", ROOT / "data" / "editorial-images" / "catalog.json")
    assert misc.health()["editorial_images"]["ok"] is True
