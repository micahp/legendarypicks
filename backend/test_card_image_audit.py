import csv
import datetime as dt
import io
import json
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi import HTTPException

import card_image_audit as audit
import card_image_capture as capture
from routers import image_audit as api


def result(folder, **params):
    return json.loads(api.query(folder, params).body)


def test_home_rebuilds_preserve_history_and_mobile_only(tmp_path, monkeypatch):
    from test_home_edition import world, build
    monkeypatch.setattr(capture, "destination", lambda con: tmp_path)
    w = world()
    w["loaders"]["image"] = lambda con, req, now: {"image": {"url": "/mobile.jpg"} if req["slot"] == "mobile" else None}
    payload = build(w)
    count = 1 + sum(len(payload[k]) for k in ("discoveries", "stories", "free_research", "around", "scoreboard", "recent_finals"))
    file, = tmp_path.iterdir()
    first = file.read_bytes()
    assert len(first.splitlines()) == count
    assert result(tmp_path, slot="hero", card_type="lead", missing="1")["daily"][0]["pictures"] == 0
    assert result(tmp_path, slot="mobile", card_type="lead")["rows"][0]["image_url"] == "/mobile.jpg"
    build(w)
    assert file.read_bytes().startswith(first)
    assert len(list(audit.events(tmp_path))) == 2 * count
    assert result(tmp_path, distinct="1")["daily"][0]["cards"] == count


@pytest.mark.parametrize("card,event,outcome", [
    ({"image": {"url": "a"}}, {}, "action"),
    ({"image": {"url": "a", "tier": 3}}, {}, "college_or_old_team"),
    ({"image": {"url": "a", "tier": 4}}, {}, "portrait"),
    ({"image": {"url": "a", "kind": "headshot"}}, {}, "headshot"),
    ({"image": {"url": "a", "tier": 5}}, {}, "team_photo"),
    ({}, {"refused": [{"reason": "expired"}]}, "none_eligible"),
    ({}, {"pending": True}, "pending"),
    ({}, {"error": "unavailable"}, "pipeline_error"),
    ({"fallback": {"score": 2}}, {}, "score_graphic"),
    ({"player_id": None}, {}, "missing_identity"),
    ({}, {}, "logo"),
])
def test_outcome(card, event, outcome):
    trace = [dict(event, league="nba", player="12", slot="story")]
    row = capture.describe("stories", {"league": "nba", "player_id": 12, **card}, {}, trace)
    assert row["image_type"] == outcome
    assert row["image_url"] or row["failure_reason"]


def test_jsonl_filter_export_and_followups(tmp_path):
    row = capture.describe("stories", dict(league="nba", player_id=3, player_name="Test", game_id="9",
                           start_time="2026-12-29", image=dict(url="/a", player_id="4")), {}, [])
    audit.record(tmp_path, "news", [row], audit.timestamp())
    audit.append(tmp_path, [dict(event="client", component="TeamLogo", url="logo"),
                            dict(event="worker", league="nba", player_id="3", team=None, detail={"query": "test"})])
    data = result(tmp_path, mismatch="1", player="tes", game_id="9", game_start_at_from="2026-12-29")
    assert data["daily"][0]["browser"] == 1
    assert data["daily"][0]["coverage"] == 100
    assert data["rows"][0]["followups"][0]["detail"]["query"] == "test"
    assert not result(tmp_path, missing="1")["rows"]
    assert len(json.loads("".join(api.export(data["rows"], "json")))) == 1
    assert list(csv.DictReader(io.StringIO("".join(api.export(data["rows"], "csv")))))[0]["player_name"] == "Test"


def test_retention_corruption_and_concurrent_appends(tmp_path):
    today = dt.datetime.now(dt.timezone.utc).date()
    past = [tmp_path / f"{today - dt.timedelta(days=n)}.jsonl" for n in (90, 91)]
    for f in past:
        f.write_text("broken")
    with ThreadPoolExecutor(4) as workers:
        list(workers.map(lambda n: audit.append(tmp_path, [dict(event="client", url=str(n))]), range(50)))
    assert past[0].exists() and not past[1].exists()
    assert result(tmp_path)["health"]["bad"] == 1
    assert len(list(audit.events(tmp_path))) == 50


def test_fail_closed(monkeypatch):
    monkeypatch.delenv("LP_IMAGE_AUDIT_ADMIN_IDS", raising=False)
    with pytest.raises(HTTPException) as error:
        api.history(None, "Bearer test")
    assert error.value.status_code == 403


def test_published_reads_add_nothing_and_do_not_touch_schema(tmp_path, monkeypatch):
    import _core
    import home_edition_store
    from routers import home
    from test_home_edition import world, build
    path = str(tmp_path / "picks.db")
    folder = audit.directory(path)
    monkeypatch.setattr(_core, "DB", path)
    monkeypatch.setattr(capture, "destination", lambda con: folder)
    w = world()
    first = build(w)
    home_edition_store.publish(path, first, [])
    file, = folder.iterdir()
    before = file.read_bytes()
    for _ in range(2):
        assert json.loads(home.home_edition_payload().body) == first
    assert file.read_bytes() == before
    assert not w["con"].execute("SELECT name FROM sqlite_master WHERE name LIKE 'card_image_%'").fetchall()


def test_read_only_catalog_and_failed_write_do_not_block_builder(tmp_path, monkeypatch):
    import sqlite3
    from test_home_edition import world, build
    blocked = tmp_path / "unwritable"
    blocked.write_text("file, not a directory")
    monkeypatch.setattr(capture, "destination", lambda con: blocked)
    monkeypatch.setattr(audit, "failed_writes", 0)
    assert build(world())["lead"]
    assert audit.failed_writes == 1
    with sqlite3.connect(":memory:") as con:
        con.execute("PRAGMA query_only=ON")
        assert audit.destination(con) is None


def test_authenticated_jsonl_and_client_event(tmp_path, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    app = FastAPI()
    app.include_router(api.router)
    monkeypatch.setattr(api, "DB", tmp_path / "picks.db")
    monkeypatch.setattr(api, "_account", lambda token: "1" if token == "Bearer ok" else None)
    monkeypatch.setenv("LP_IMAGE_AUDIT_ADMIN_IDS", "1,2")
    client = TestClient(app)
    endpoint = "/api/admin/image-audit"
    assert client.get(endpoint).status_code == 403
    assert client.post("/api/image-audit/failure", json={"component": "TeamLogo", "url": "/logo?key=123"}).status_code == 204
    assert not api.DB.exists()
    folder = audit.directory(api.DB)
    assert next(audit.events(folder))["url"] == "/logo"
    headers = {"Authorization": "Bearer ok"}
    assert client.get(endpoint, headers=headers).json()["daily"][0]["browser"] == 1
    assert client.get(endpoint + "?format=json", headers=headers).json() == []


def test_replay_is_separate_and_does_not_guess_missing_reason(tmp_path):
    from test_home_edition import world, build
    fixture = world()
    fixture["loaders"]["image"] = lambda *args: {"image": None}
    snapshot = build(fixture)
    snapshot["generated_at"] = audit.timestamp()
    capture.reconstruct_home(tmp_path, snapshot)
    capture.reconstruct_home(tmp_path, snapshot)
    assert result(tmp_path)["rows"] == []
    replay = result(tmp_path, origin="reconstructed", card_type="lead")
    assert replay["daily"][0]["browser"] is None
    rows = replay["rows"]
    assert len(rows) == 1
    assert rows[0]["image_type"] == "unknown"
