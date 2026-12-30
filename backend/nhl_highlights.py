"""Official ESPN page links from the same summary as the NHL scoring timeline."""
import datetime as dt
import json
import logging
import re
import sqlite3
import unicodedata

from espn_clips import _when, espn_clips

LOG = logging.getLogger(__name__)
GOAL = re.compile(r"^(.+?) (?:scores|nets|lights the lamp|buries|tallies)\b", re.I)


def _name(text):
    return "".join(c for c in unicodedata.normalize("NFKD", text.casefold()) if c.isalnum())


def goal_clips(summary, now=None):
    # No play id on ESPN videos. Require a scoring headline and an exact, unique
    # scorer in this game. Repeated scorers stay in the game strip only.
    goals = {}
    for play in summary.get("plays") or []:
        if not play.get("scoringPlay") or not play.get("id"):
            continue
        for person in play.get("participants") or []:
            if person.get("type") == "scorer":
                name = (person.get("athlete") or {}).get("displayName")
                if isinstance(name, str) and name:
                    goals.setdefault(_name(name), []).append(str(play["id"]))
    result = {}
    for clip in espn_clips(summary, now):
        title = clip["title"]
        if not isinstance(title, str) or re.search(r"\b(saves?|denies|disallowed|overturned|no goal)\b", title, re.I):
            continue
        match = GOAL.match(title)
        if not match and not re.search(r"\b(scores|nets|lights the lamp)\b", title, re.I):
            continue
        ids = goals.get(_name(match[1]), []) if match else []
        if len(ids) == 1:
            clip["playId"] = ids[0]
        result[clip["id"]] = clip
    from home_play_context import attach
    clips = list(result.values())
    attach(summary.get("plays") or [], clips)
    return clips


def save(con, game_id, summary):
    """Keep only normalized metadata across workers and 30-second detail refreshes."""
    try:
        clips = goal_clips(summary)
        if not clips and not summary.get("videos"):
            return
        con.execute("CREATE TABLE IF NOT EXISTS nhl_goal_clips "
                    "(game_id TEXT PRIMARY KEY, clips TEXT NOT NULL)")
        con.execute("INSERT OR REPLACE INTO nhl_goal_clips VALUES(?,?)",
                    (game_id, json.dumps(clips)))
    except (sqlite3.Error, ValueError, TypeError, AttributeError, KeyError):
        LOG.warning("Could not save NHL highlights for %s", game_id, exc_info=True)


def read(con, game_id, final):
    try:
        if con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='nhl_goal_clips'").fetchone():
            row = con.execute("SELECT clips FROM nhl_goal_clips WHERE game_id=?", (game_id,)).fetchone()
            if row:
                now = dt.datetime.now(dt.timezone.utc)
                return [c for c in json.loads(row[0]) if now < _when(c["expires"])]
        if final:
            from settlement import stored_summary
            return goal_clips(stored_summary.load(con, "nhl", game_id) or {})
    except (sqlite3.Error, ValueError, TypeError, AttributeError, KeyError):
        LOG.warning("Could not read NHL highlights for %s", game_id, exc_info=True)
    return []
