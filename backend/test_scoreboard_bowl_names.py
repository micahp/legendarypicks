"""Real ESPN Dec 22, 2026 scoreboard event notes (trimmed)."""
from espn_client.scoreboard import _normalize_team_events
import json

EVENTS = json.loads(r'''
[
  {
    "id": "401874409",
    "date": "2026-12-22T18:30Z",
    "season": {
      "year": 2026,
      "type": 3,
      "slug": "post-season"
    },
    "competitions": [
      {
        "notes": [
          {
            "type": "event",
            "headline": "Sanders Grossman Law Puerto Rico Bowl"
          }
        ],
        "type": {
          "id": "42",
          "abbreviation": "Bowl Game"
        },
        "status": {
          "clock": 0.0,
          "displayClock": "0:00",
          "period": 0,
          "type": {
            "id": "1",
            "name": "STATUS_SCHEDULED",
            "state": "pre",
            "completed": false,
            "description": "Scheduled",
            "detail": "Tue, December 22nd at 1:30 PM EST",
            "shortDetail": "12/22 - 1:30 PM EST"
          }
        },
        "competitors": [
          {
            "homeAway": "home",
            "score": "0",
            "team": {
              "displayName": "Miami (OH) RedHawks",
              "abbreviation": "M-OH",
              "name": "RedHawks"
            }
          },
          {
            "homeAway": "away",
            "score": "0",
            "team": {
              "displayName": "Delaware Blue Hens",
              "abbreviation": "DEL",
              "name": "Blue Hens"
            }
          }
        ]
      }
    ]
  },
  {
    "id": "401874410",
    "date": "2026-12-22T22:00Z",
    "season": {
      "year": 2026,
      "type": 3,
      "slug": "post-season"
    },
    "competitions": [
      {
        "notes": [
          {
            "type": "event",
            "headline": "StaffDNA Cure Bowl"
          }
        ],
        "type": {
          "id": "42",
          "abbreviation": "Bowl Game"
        },
        "status": {
          "clock": 0.0,
          "displayClock": "0:00",
          "period": 0,
          "type": {
            "id": "1",
            "name": "STATUS_SCHEDULED",
            "state": "pre",
            "completed": false,
            "description": "Scheduled",
            "detail": "Tue, December 22nd at 5:00 PM EST",
            "shortDetail": "12/22 - 5:00 PM EST"
          }
        },
        "competitors": [
          {
            "homeAway": "home",
            "score": "0",
            "team": {
              "displayName": "Georgia Southern Eagles",
              "abbreviation": "GASO",
              "name": "Eagles"
            }
          },
          {
            "homeAway": "away",
            "score": "0",
            "team": {
              "displayName": "Toledo Rockets",
              "abbreviation": "TOL",
              "name": "Rockets"
            }
          }
        ]
      }
    ]
  },
  {
    "id": "401874411",
    "date": "2026-12-23T01:30Z",
    "season": {
      "year": 2026,
      "type": 3,
      "slug": "post-season"
    },
    "competitions": [
      {
        "notes": [
          {
            "type": "event",
            "headline": "Radiance Technologies Independence Bowl"
          }
        ],
        "type": {
          "id": "42",
          "abbreviation": "Bowl Game"
        },
        "status": {
          "clock": 0.0,
          "displayClock": "0:00",
          "period": 0,
          "type": {
            "id": "1",
            "name": "STATUS_SCHEDULED",
            "state": "pre",
            "completed": false,
            "description": "Scheduled",
            "detail": "Tue, December 22nd at 8:30 PM EST",
            "shortDetail": "12/22 - 8:30 PM EST"
          }
        },
        "competitors": [
          {
            "homeAway": "home",
            "score": "0",
            "team": {
              "displayName": "Washington Huskies",
              "abbreviation": "WASH",
              "name": "Huskies"
            }
          },
          {
            "homeAway": "away",
            "score": "0",
            "team": {
              "displayName": "Arizona State Sun Devils",
              "abbreviation": "ASU",
              "name": "Sun Devils"
            }
          }
        ]
      }
    ]
  }
]
''')

def test_published_bowl_names_survive_normalization():
    assert [(g["game_id"], g["subtitle"]) for g in _normalize_team_events(EVENTS)] == [
        ("401874409", "Sanders Grossman Law Puerto Rico Bowl"),
        ("401874410", "StaffDNA Cure Bowl"),
        ("401874411", "Radiance Technologies Independence Bowl"),
    ]

def test_generic_bowl_type_is_not_a_name():
    game = {"competitions": [{"type": {"abbreviation": "Bowl Game"}}]}
    assert _normalize_team_events([game])[0]["subtitle"] is None


def test_finished_legacy_bowl_refreshes_once():
    import sqlite3
    import scoreboard_store
    con = sqlite3.connect(":memory:")
    con.row_factory = sqlite3.Row
    day = "2026-12-19"
    old = {"game_id": "401874409", "state": "post", "competition_type": "Bowl Game"}
    scoreboard_store.save("ncaaf", day, [old], con=con)
    assert scoreboard_store.needs_refresh("ncaaf", day, con=con)[0]
    # Explicit null means the new normalization checked for a publisher label.
    scoreboard_store.save("ncaaf", day, [{**old, "subtitle": None}], con=con)
    assert not scoreboard_store.needs_refresh("ncaaf", day, con=con)[0]
    scoreboard_store.save("ncaaf", day, [{**old, "subtitle": "Named Bowl"}], con=con)
    assert scoreboard_store.read("ncaaf", day, con=con)["games"][0]["subtitle"] == "Named Bowl"
    assert not scoreboard_store.needs_refresh("ncaaf", day, con=con)[0]
    con.close()


def test_football_summary_uses_drives_and_deduplicates_current():
    from espn_client.nfl import football_summary_plays
    first = {"id": "4018742963", "period": {"number": 1}, "clock": {"displayValue": "15:00"}}
    second = {"id": "4018742964", "period": {"number": 1}, "clock": {"displayValue": "14:56"}}
    summary = {"drives": {"previous": [{"plays": [first]}], "current": {"plays": [first, second]}}}
    assert football_summary_plays(summary) == [first, second]
    assert football_summary_plays({"plays": [second], **summary}) == [second]
    assert football_summary_plays({}) == []


def test_gameinfo_reads_the_summary_game_note(monkeypatch):
    # Real ESPN summary shape for 401874409 (Dec 22, 2026): no competition notes,
    # the bowl name is header.gameNote.
    from routers.games import game_detail
    summary = {
        "gameInfo": {"venue": {"fullName": "Juan Ram\u00f3n Loubriel Stadium"}},
        "header": {"gameNote": "Sanders Grossman Law Puerto Rico Bowl",
                   "competitions": [{"competitors": []}]},
    }
    monkeypatch.setattr(game_detail.espn, "summary", lambda league, game_id: summary)
    info = game_detail.get_game_gameinfo("ncaaf", "401874409")
    assert info["subtitle"] == "Sanders Grossman Law Puerto Rico Bowl"
    summary["header"].pop("gameNote")
    assert game_detail.get_game_gameinfo("ncaaf", "401874409")["subtitle"] is None
