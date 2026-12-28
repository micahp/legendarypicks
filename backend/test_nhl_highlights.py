"""Reduced VGK at MIN ESPN summary, 2026-12-28. No publisher requests."""
import datetime as dt
import sqlite3

from nhl_highlights import goal_clips, read, save


def summary():
    return {
        "plays": [{"id": "401893012000002320", "scoringPlay": True,
                   "participants": [{"type": "scorer", "athlete": {"displayName": "Marcus Foligno"}}]}],
        "videos": [{"id": 50902678, "headline": "Marcus Foligno scores shorty vs. Golden Knights",
                    "originalPublishDate": "2026-12-28T19:42:07Z",
                    "timeRestrictions": {"embargoDate": "2026-12-28T19:42:07Z",
                                         "expirationDate": "2027-07-31T04:00:00Z"},
                    "links": {"web": {"href": "https://www.espn.com/video/clip/_/id/50902678"}}}],
    }


NOW = dt.datetime(2026, 12, 28, 20, tzinfo=dt.timezone.utc)


def test_unique_goal_only():
    data = summary()
    video = data["videos"][0]
    data["videos"].extend([None, dict(video, headline="Marcus Foligno makes beautiful save"),
                           dict(video, headline="Marcus Foligno scores but goal overturned"),
                           dict(video, headline="Vegas vs. Minnesota: Game Highlights"), video])
    clip, = goal_clips(data, NOW)
    assert clip["playId"] == "401893012000002320"
    assert clip["url"].endswith("/50902678")
    assert not goal_clips(data, NOW - dt.timedelta(days=1))
    assert not goal_clips(data, NOW + dt.timedelta(days=365))


def test_ambiguous_or_corrected_scorer_stays_game_level():
    data = summary()
    data["plays"].append(dict(data["plays"][0], id="second"))
    assert goal_clips(data, NOW)[0]["playId"] is None
    data["plays"][0]["participants"][0]["type"] = "assister"
    assert goal_clips(data, NOW)[0]["playId"] is None


def test_game_scope_and_expiry_on_read():
    data = summary()
    video = data["videos"][0]
    video["timeRestrictions"] = {"embargoDate": "2000-01-01T00:00Z", "expirationDate": "2999-01-01T00:00Z"}
    with sqlite3.connect(":memory:") as db:
        assert not read(db, "401893012", False)
        save(db, "401893012", data)
        assert read(db, "401893012", False)[0]["playId"] == "401893012000002320"
        assert not read(db, "other", False)
        db.execute("UPDATE nhl_goal_clips SET clips=replace(clips,'2999-', '2001-')")
        assert not read(db, "401893012", True)
