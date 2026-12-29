"""Official NFL game-center links. No publisher traffic on the serving path.

Run from backend with python3 nfl_highlights.py [--game-id ESPN_EVENT_ID].
The collector uses existing LP game identity, never an ESPN schedule lookup.
"""
import argparse
import datetime as dt
import json
import logging
import os
from pathlib import Path
import re
import sqlite3
import tempfile
import time
from urllib.request import urlopen
from contextlib import closing

from espn_client.scoreboard import _normalize_team_events

LOG = logging.getLogger(__name__)
DB = Path(os.getenv("LP_DB_PATH") or Path(__file__).parent / "data/picks.db")
KINDS = {"Game Highlight", "Player Highlight", "Team Highlight", "In Game Highlight"}


def game_slug(game):
    """Only support verified NFL regular-season routes."""
    year, week = game.get("season_year"), game.get("season_week")
    if game.get("season_type") != 2 or not year or not week:
        raise ValueError("missing season/week or unsupported phase")
    teams = [game[side]["nickname"].lower().replace(" ", "-") for side in ("away", "home")]
    slug = f"{teams[0]}-at-{teams[1]}-{year}-reg-{week}"
    if not re.fullmatch(r"[a-z0-9-]+-at-[a-z0-9-]+-20[0-9]{2}-reg-(?:[1-9]|1[0-8])", slug):
        raise ValueError("invalid NFL route")
    return slug


def stored_final(con, event):
    from espn_client.nfl import football_summary_plays
    if not con.execute("SELECT 1 FROM sqlite_master WHERE name='game_summaries'").fetchone():
        return None
    row = con.execute("""SELECT payload FROM game_summaries WHERE league='nfl'
        AND espn_event_id=? AND completed=1 AND state='post'""", (event,)).fetchone()
    if row:
        try:
            summary = json.loads(row[0])
            if (str(summary["header"]["id"]) == event and football_summary_plays(summary)):
                return summary
        except (ValueError, KeyError, TypeError, AttributeError):
            LOG.warning("Malformed stored NFL final %s", event)
    return None


def game_from_db(con, event):
    row = con.execute("""SELECT payload FROM scoreboard_snapshots
        WHERE league='nfl' AND game_id=? ORDER BY fetched_at DESC LIMIT 1""", (event,)).fetchone()
    if row:
        game = json.loads(row[0])
        if str(game.get("game_id")) == event and game.get("season_week") and game.get("season_year"):
            return game
    # Older scoreboard snapshots predate week preservation.
    summary = stored_final(con, event)
    if summary:
        return _normalize_team_events([summary["header"]], include_week=True)[0]
    raise ValueError(f"{event}: no local NFL game with season/week")


def catalog(html, slug, event):
    """Read public game-center playlist metadata only. Never evaluate scripts."""
    clips = {}
    found = False
    game_ids = set()
    # Reuse the transformation published for this playlist, including lazy tiles.
    images = {u.rsplit("/", 1)[1]: u for u in re.findall(
        r'<img [^>]*src="(https://static\.www\.nfl\.com/image/upload/[a-z0-9_,.]+/league/[a-z0-9]+)"', html)}
    preview_base = next(iter(images.values()), "").rpartition("/")[0]
    nonempty = False
    for raw in re.findall(r'<script[^>]*>self\.__next_f\.push\((.*?)\)</script>', html, re.S):
        if "playlistProps" not in raw:
            continue
        frame = json.loads(raw)[1]
        queries = json.loads(frame.split(":", 1)[1])[3]["state"]["queries"]
        for query in queries:
            feed = query.get("state", {}).get("data", {}).get("data", {}).get("playlistProps", {})
            if not isinstance(feed.get("highlights"), list):
                continue
            found = True
            nonempty |= bool(feed["highlights"])
            for item in feed["highlights"]:
                video = item.get("mediaObject") or {}
                tags = [t for t in video.get("tags") or [] if t.get("externalSourceName") == "games"]
                if len(tags) != 1 or tags[0].get("slug") != slug or not tags[0].get("gameId"):
                    continue
                game_ids.add(tags[0]["gameId"])
                url, key = video.get("webLink") or "", video.get("id")
                if (not key or not video.get("title") or video.get("clipType") not in KINDS
                        or not (video.get("authorizations") or {}).get("free")
                        or video.get("entitlement") or video.get("expirationDate")
                        or not re.fullmatch(r"https://www\.nfl\.com/videos/[a-z0-9-]+", url)):
                    continue
                # NFL publishes game-relative IDs. Never infer a play from the
                # caption. Require an exact full ID in the actual PBP at display.
                ids = video.get("playIds") or []
                play = None
                if (video["clipType"] == "In Game Highlight" and len(ids) == 1
                        and re.fullmatch(r"[1-9][0-9]*", str(ids[0]))):
                    play = event + str(ids[0])
                image = (item.get("thumbnail") or "").rsplit("/", 1)[-1]
                thumbnail = images.get(image)
                if (not thumbnail and preview_base and re.fullmatch(r"[a-z0-9]+", image)
                        and item["thumbnail"] == "https://static.www.nfl.com/image/upload/{formatInstructions}/league/" + image):
                    thumbnail = f"{preview_base}/{image}"
                clips[key] = dict(id=key, title=video["title"], url=url, playId=play, type=video["clipType"],
                                  thumbnail=thumbnail, duration=video.get("duration"),
                                  published=video.get("publishDate"), updated=video.get("lastUpdated"))
    if not found or len(game_ids) > 1 or (nonempty and not game_ids):
        raise ValueError(f"{slug}: unrecognized or mismatched game playlist")
    return sorted(clips.values(), key=lambda c: c["published"] or "", reverse=True)


def location(event):
    if not re.fullmatch(r"[0-9]{1,15}", event):
        raise ValueError("invalid event id")
    return DB.parent / "nfl_highlights" / (event + ".json")


def read(event):
    empty = {"gameId": event, "clips": [], "checkedAt": None}
    try:
        data = json.loads(location(event).read_text())
        if data["gameId"] == event and isinstance(data["clips"], list):
            return data
    except FileNotFoundError:
        pass
    except (KeyError, ValueError, TypeError, OSError):
        LOG.warning("Unreadable NFL catalog for %r", event)
    return empty


def collect(con, event):
    target = location(event)
    game = game_from_db(con, event)
    if game.get("state") != "in" and not (game.get("state") == "post" and game.get("completed")):
        raise ValueError("game has not started or was postponed")
    slug = game_slug(game)
    url = f"https://www.nfl.com/games/{slug}?tab=highlights-replays"
    with urlopen(url, timeout=12) as response:
        if response.geturl().split("?")[0] != url.split("?")[0]:
            raise ValueError("unexpected game redirect")
        html = response.read(5_000_001)
    if len(html) > 5_000_000:
        raise ValueError("oversize game page")
    clips = catalog(html.decode(), slug, event)
    now = dt.datetime.now(dt.timezone.utc).isoformat()
    previous = {c["id"]: c for c in read(event)["clips"]}
    for clip in clips:
        clip["firstSeen"] = previous.get(clip["id"], {}).get("firstSeen", now)
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=target.parent, mode="w", delete=False) as f:
        json.dump(dict(gameId=event, source=url, checkedAt=now, clips=clips), f)
    os.chmod(f.name, 0o644)
    os.replace(f.name, target)
    print(event, slug, len(clips), "links", now)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--game-id")
    args = parser.parse_args()
    failed = False
    with closing(sqlite3.connect(DB.resolve().as_uri() + "?mode=ro", uri=True)) as con:
        events = [args.game_id] if args.game_id else [row[0] for row in con.execute("""
            SELECT DISTINCT game_id FROM scoreboard_snapshots WHERE league='nfl'
            AND state IN ('in','post') AND datetime(start_time) BETWEEN
            datetime('now','-8 hours') AND datetime('now') LIMIT 20""")]
        for i, event in enumerate(events):
            if i:
                time.sleep(1)
            try:
                collect(con, event)
            except Exception as exc:
                LOG.error("%s: %s (previous snapshot retained)", event, exc)
                failed = True
                if getattr(exc, "code", None) in (403, 429):
                    break
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
