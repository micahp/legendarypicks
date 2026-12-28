import asyncio
import json
import sqlite3
from contextlib import closing
from unittest.mock import patch

import migrate_schema
import participation_report
from routers import participation


class FakeRequest:
    def __init__(self, payload):
        self.payload = payload

    async def json(self):
        return self.payload


def _db(path):
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    return con


def _setup(tmp_path):
    path = tmp_path / "p.db"
    with closing(sqlite3.connect(path)) as con:
        con.execute(migrate_schema.PARTICIPATION_EVENTS_SQL)
    return path


def test_events_store_a_hash_not_the_device_and_reject_unknown_names(tmp_path):
    path = _setup(tmp_path)
    with patch.object(participation, "_db", lambda: _db(path)):
        ok = asyncio.run(participation.post_event(FakeRequest({"event": "pick_made", "surface": "game"}), "device-123456"))
        bad = asyncio.run(participation.post_event(FakeRequest({"event": "anything"}), "device-123456"))
    assert json.loads(ok.body) == {"stored": True}
    assert bad.status_code == 400
    with closing(sqlite3.connect(path)) as con:
        rows = con.execute("SELECT device_hash, event, cohort, surface FROM participation_events").fetchall()
    assert rows == [(participation.device_hash("device-123456"), "pick_made", "off", "game")]
    assert "device-123456" not in rows[0][0]


def test_cohort_split_is_off_unless_enabled_and_stable_when_on():
    assert participation.cohort_for("device-123456", enabled=False) == "off"
    first = participation.cohort_for("device-123456", enabled=True)
    assert first in participation.COHORTS
    assert participation.cohort_for("device-123456", enabled=True) == first
    seen = {participation.cohort_for(f"device-{i:06d}", enabled=True) for i in range(40)}
    assert seen == set(participation.COHORTS)


def test_report_prints_denominators_and_no_data_for_empty_rates(tmp_path):
    path = _setup(tmp_path)
    week = participation_report.WEEK_MS
    with closing(sqlite3.connect(path)) as con:
        con.executemany(
            "INSERT INTO participation_events(device_hash,event,cohort,created_at) VALUES(?,?,?,?)",
            [("a", "home_seen", "off", 0), ("a", "competition_seen", "off", 1), ("a", "pick_made", "off", 2),
             ("a", "result_seen", "off", 3), ("a", "home_seen", "off", week + 5), ("b", "home_seen", "off", 0)])
        con.commit()
        rows = participation_report.report(con)
    assert rows == [{"cohort": "off", "devices": 2, "next_week_return": "1/2 (50.0%)",
                     "discovery_to_entry": "1/1 (100.0%)", "submitted_to_result_view": "1/1 (100.0%)"}]
