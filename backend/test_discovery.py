"""Discovery measurement and synced follows (docs/specifications/MOBILE-ONBOARDING.md)."""
import json
import sqlite3
from contextlib import closing

import discovery_report
import discovery_store
import migrate_schema

NOW = 1_798_646_400_000  # 2026-12-30T00:00:00Z
DAY = 86_400_000


def _db():
    con = sqlite3.connect(":memory:")
    con.execute(migrate_schema.DISCOVERY_EVENTS_SQL)
    con.execute(migrate_schema.DISCOVERY_EVENTS_UNIQUE_SQL)
    return con


def test_events_keep_only_allowed_fields_and_store_once():
    con = _db()
    owner = discovery_store.owner_hash("device-123456", None)
    events = [
        {"id": "e-0001", "at": NOW, "action": "follow", "entity": "team:pwhl:12", "sport": "hockey", "surface": "onboarding",
         "intro": {"id": "pwhl-vanguards", "reason": "place", "rank": 1, "version": "baseline-v1"},
         "hometown": "Las Vegas", "school": "UT", "query": "vegas", "stake": 20, "side": "home"},
        {"id": "e-0001", "at": NOW, "action": "follow", "entity": "team:pwhl:12"},          # a retry
        {"id": "e-0002", "at": NOW, "action": "anything"},                                    # unknown name
        {"id": "e-0003", "at": NOW, "action": "open", "entity": "Las Vegas, NV"},           # not a typed id
    ]
    stored, refused = discovery_store.store(con, owner, events, NOW)
    assert (stored, refused) == (2, 1)
    rows = con.execute("SELECT * FROM discovery_events ORDER BY id").fetchall()
    text = json.dumps(rows)
    for private in ("Las Vegas", "UT", "vegas", "home", "20"):
        assert private not in text.replace("pwhl-vanguards", ""), private
    assert rows[0][4] == "team:pwhl:12"
    assert rows[1][4] is None, "an untyped entity is dropped, the event kept"


def test_owner_is_the_account_when_signed_in_and_never_the_raw_device_id():
    a = discovery_store.owner_hash("device-123456", None)
    b = discovery_store.owner_hash("device-123456", "user-1")
    assert a != b and "device-123456" not in a + b
    assert discovery_store.owner_hash("short", None) is None


def test_preferences_merge_per_key_newest_wins_and_never_duplicates():
    vanguards = {"type": "team", "league": "pwhl", "id": "12", "name": "Vegas Vanguards"}
    allen = {"type": "athlete", "league": "nba", "id": "29436", "name": "Jarrett Allen"}
    phone = {"v": 2, "leagues": ["nhl"], "leaguesAt": 5, "completedAt": 100,
             "followSet": {"team:pwhl:12": {"on": True, "at": 10, "entity": vanguards},
                           "athlete:nba:29436": {"on": False, "at": 20, "entity": allen}}}
    account = {"v": 2, "leagues": ["nba"], "leaguesAt": 1, "completedAt": 50,
               "followSet": {"team:pwhl:12": {"on": True, "at": 3, "entity": vanguards},
                             "athlete:nba:29436": {"on": True, "at": 4, "entity": allen}},
               "hideSet": {"reyes": {"on": True, "at": 2}}}
    merged = discovery_store.merge(account, phone)
    assert merged["leagues"] == ["nhl"]
    assert merged["completedAt"] == 50
    assert sorted(k for k, v in merged["followSet"].items() if v["on"]) == ["team:pwhl:12"], "the newer unfollow wins"
    assert merged["hideSet"] == {"reyes": {"on": True, "at": 2}}
    bad = discovery_store.clean_preferences({"v": 2, "leagues": ["nhl", "xfl"], "followSet": {"Las Vegas": {"on": True, "at": 1}}})
    assert bad["leagues"] == ["nhl"] and bad["followSet"] == {}


def test_preferences_are_saved_per_account():
    con = sqlite3.connect(":memory:")
    con.execute("CREATE TABLE users(id TEXT PRIMARY KEY)")
    con.execute("INSERT INTO users VALUES('u1')")
    con.execute(discovery_store.PREFERENCES_SQL)
    discovery_store.save_preferences(con, "u1", {"v": 2, "leagues": ["nhl"], "leaguesAt": 1})
    discovery_store.save_preferences(con, "u1", {"v": 2, "leagues": ["pwhl"], "leaguesAt": 2})
    assert discovery_store.read_preferences(con, "u1")["leagues"] == ["pwhl"]
    assert discovery_store.read_preferences(con, "u2") is None


def _event(owner, action, at, **kw):
    return {"owner_hash": owner, "event": action, "entity": kw.get("entity"), "sport": kw.get("sport"),
            "surface": kw.get("surface", "app"), "intro": kw.get("intro"), "reason": kw.get("reason"),
            "version": kw.get("version"), "arm": None, "detail": json.dumps(kw["detail"]) if "detail" in kw else None,
            "occurred_at": at}


def test_report_counts_all_starts_and_only_voluntary_returns_on_another_day():
    start = NOW - 40 * DAY
    v = "baseline-v1"
    rows = [
        # Fan a: completes, follows the Vanguards, comes back on day 3 and opens them.
        _event("a", "onboarding_start", start),
        _event("a", "onboarding_screen", start + 1, detail={"screen": "Discover"}),
        _event("a", "intro_impression", start + 2, entity="team:pwhl:12", sport="hockey", reason="place", version=v),
        _event("a", "intro_open", start + 3, entity="team:pwhl:12"),
        _event("a", "follow", start + 4, entity="team:pwhl:12"),
        _event("a", "onboarding_complete", start + 5, detail={"ms": 42000, "exit": "home"}),
        _event("a", "open", start + 4000, entity="team:pwhl:12"),            # same day: not a return
        _event("a", "app_open", start + 3 * DAY),
        _event("a", "open", start + 3 * DAY + 10, entity="team:pwhl:12"),
        # Fan b: abandons on screen 1 but still counts as a start.
        _event("b", "onboarding_start", start, version=v),
        _event("b", "intro_impression", start + 2, entity="league:pwhl", sport="hockey", reason="related", version=v),
        # Fan c: follows, and only a notification brings them back.
        _event("c", "onboarding_start", start),
        _event("c", "intro_impression", start + 2, entity="team:pwhl:12", sport="hockey", reason="place", version=v),
        _event("c", "follow", start + 4, entity="team:pwhl:12"),
        _event("c", "open", start + 2 * DAY, entity="team:pwhl:12", surface="notification"),
    ]
    out = discovery_report.report(rows, NOW)["baseline-v1"]
    assert out["onboarding"]["starts"] == 3
    assert out["onboarding"]["completed"] == "1/3 (33.3%)"
    assert out["onboarding"]["median_seconds_to_home"] == 42.0
    assert out["onboarding"]["returned_another_day_within_7"] == "1/3 (33.3%)"
    team = out["funnel"]["type:team"]
    assert team["exposed"] == 2
    assert team["followed"] == "2/2 (100.0%)"
    assert team["voluntary_return_7d"] == "1/2 (50.0%)"
    assert out["funnel"]["reason:related"]["followed"] == "0/1 (0.0%)"


def test_a_follow_too_recent_to_judge_is_not_counted_as_a_miss():
    rows = [
        _event("a", "intro_impression", NOW - DAY, entity="team:pwhl:12", reason="place", version="activity-v1"),
        _event("a", "follow", NOW - DAY, entity="team:pwhl:12"),
    ]
    out = discovery_report.report(rows, NOW)["activity-v1"]["funnel"]["all"]
    assert out["voluntary_return_7d"] == "no data"
    assert out["follows_not_yet_observable_7d"] == 1
