"""POST /api/discovery/events and the compete preferences routes. Needs the API's runtime (FastAPI)."""
import asyncio
import json
import sqlite3
from contextlib import closing
from unittest.mock import patch

import migrate_schema
from routers import discovery


class FakeRequest:
    def __init__(self, payload):
        self.payload = payload

    async def json(self):
        return self.payload


def _setup(tmp_path):
    path = tmp_path / "d.db"
    with closing(sqlite3.connect(path)) as con:
        con.execute(migrate_schema.DISCOVERY_EVENTS_SQL)
        con.execute(migrate_schema.DISCOVERY_EVENTS_UNIQUE_SQL)
    return path


def test_events_are_stored_against_a_hash_and_retries_are_kept_once(tmp_path):
    path = _setup(tmp_path)
    body = {"events": [{"id": "abc-1", "action": "follow", "entity": "team:pwhl:12", "surface": "onboarding"}]}
    with patch.object(discovery, "_db", lambda: sqlite3.connect(path)):
        first = asyncio.run(discovery.post_events(FakeRequest(body), "device-123456", None))
        again = asyncio.run(discovery.post_events(FakeRequest(body), "device-123456", None))
        missing = asyncio.run(discovery.post_events(FakeRequest(body), None, None))
    assert json.loads(first.body) == {"stored": 1, "refused": 0}
    assert json.loads(again.body) == {"stored": 0, "refused": 0}
    assert missing.status_code == 400
    with closing(sqlite3.connect(path)) as con:
        owner = con.execute("SELECT owner_hash FROM discovery_events").fetchone()[0]
    assert "device-123456" not in owner


def test_an_unmigrated_database_never_breaks_the_app(tmp_path):
    with patch.object(discovery, "_db", lambda: sqlite3.connect(tmp_path / "empty.db")):
        res = asyncio.run(discovery.post_events(FakeRequest({"events": [{"id": "abc-2", "action": "app_open"}]}), "device-123456", None))
    assert res.status_code == 202
