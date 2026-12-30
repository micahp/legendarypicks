"""Collect official game reels outside the request path. No video downloads or API key."""
import datetime as dt
import json
import os
import re
import tempfile
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen
from xml.etree import ElementTree
from zoneinfo import ZoneInfo

CHANNELS = {"nba": "UCWJ2lWNubArHWmf3FIHbfcQ", "nhl": "@NHL"}
EAST = ZoneInfo("America/New_York")


def location():
    db = Path(os.environ.get("LP_DB_PATH") or Path(__file__).parent / "data/picks.db")
    return Path(os.environ.get("LP_HOME_REELS") or db.parent / "home_reels.json")


def fetch(url):
    with urlopen(url, timeout=8) as response:
        data = response.read(5000001)
        if len(data) > 5000000:
            raise ValueError("oversize feed")
        return data


def matches(title, game):
    """Require both opponents, official game-reel wording and exact Eastern game date."""
    title = title.lower().replace(".", "")
    if game["league"] == "nba":
        if not re.search(r"\b(?:full game|condensed game|game) highlights\b", title):
            return False
    elif "nhl highlights" not in title:
        return False
    start = dt.datetime.fromisoformat(game["start_time"]).astimezone(EAST)
    dates = [f"{start:{fmt}} {start.day}, {start.year}" for fmt in ("%B", "%b")]
    if not any(re.search(r"\b" + re.escape(d.lower()) + r"\b", title) for d in dates):
        return False
    for side in ("home", "away"):
        team = game[side]
        name = team.get("nickname") or (team.get("name") or "").split(" ")[-1]
        if len(name) < 3 or not re.search(r"\b" + re.escape(name.lower()) + r"\b", title):
            return False
    return True


def duration(entry):
    # A missing runtime is not evidence for a condensed cut.
    for media in entry.iter():
        seconds = media.get("duration", "")
        if seconds.isdigit() and len(seconds) <= 5 and int(seconds):
            return int(seconds)
    return None


def collect(league, games, get=fetch):
    channel = CHANNELS[league]
    if channel.startswith("@"):
        # Read only the official channel metadata, never a related video's channel ID.
        page = get("https://www.youtube.com/" + channel)
        match = re.search(rb'"externalId"\s*:\s*"(UC[A-Za-z0-9_-]{22})"', page)
        if not match:
            raise ValueError("official channel ID unavailable")
        channel = match[1].decode()
    xml = get("https://www.youtube.com/feeds/videos.xml?channel_id=" + channel)
    feed = ElementTree.fromstring(xml)
    if feed.findtext("{*}channelId") not in (None, channel):
        raise ValueError("wrong official channel")
    for entry in feed.findall("{*}entry"):
        video = entry.findtext("{*}videoId") or ""
        title = entry.findtext("{*}title") or ""
        if entry.findtext("{*}channelId") != channel or not re.fullmatch(r"[A-Za-z0-9_-]{11}", video):
            continue
        matched = [g for g in games if g["league"] == league and g.get("start_time")
                   and g.get("state") == "post" and not g.get("flag") and matches(title, g)]
        if len(matched) != 1:
            continue
        url = "https://www.youtube.com/watch?v=" + video
        try:
            info = json.loads(get("https://www.youtube.com/oembed?" + urlencode({"url": url, "format": "json"})))
        except (ValueError, OSError) as exc:
            print(league, video, "embed unavailable", type(exc).__name__)
            continue
        if info.get("type") != "video" or info.get("author_name", "").upper() != league.upper():
            continue
        g = matched[0]
        yield dict(league=league, game_id=str(g["game_id"]), clip_id=video, provider="youtube",
                   play_id=None, headline=title, poster=info.get("thumbnail_url"), duration=duration(entry),
                   published_at=entry.findtext("{*}published"), occurred_at=None, kind="compilation",
                   playback={"kind": "youtube", "id": video}, source_url=url, play_score=None)


def read(slate, now):
    games = {(g["league"], str(g["game_id"])) for g in slate if g["state"] == "post" and not g.get("flag")}
    try:
        rows = json.loads(location().read_text())
        return [r for r in rows if (r["league"], r["game_id"]) in games
                and 0 <= (now - dt.datetime.fromisoformat(r["verified"])).total_seconds() < 86400
                and r["playback"] == {"kind": "youtube", "id": r["clip_id"]}
                and re.fullmatch(r"[A-Za-z0-9_-]{11}", r["clip_id"])
                and r["source_url"] == "https://www.youtube.com/watch?v=" + r["clip_id"]]
    except (OSError, ValueError, TypeError, KeyError):
        return []


def main():
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default="http://127.0.0.1:8096")
    args = parser.parse_args()
    slate = json.loads(fetch(args.base.rstrip("/") + "/api/home/live"))["scoreboard"]
    now = dt.datetime.now(dt.timezone.utc)
    out = {r["clip_id"]: r for r in read(slate, now)}
    failed = []
    for league in CHANNELS:
        if not any(g["league"] == league and g["state"] == "post" for g in slate):
            continue
        try:
            rows = list(collect(league, slate))
            print(league, "matched", len(rows))
            for row in rows:
                out[row["clip_id"]] = dict(row, verified=now.isoformat())
        except (ValueError, OSError, ElementTree.ParseError) as exc:
            failed.append((league, str(exc)))
    path = location()
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as f:
        json.dump(list(out.values()), f)
    os.replace(f.name, path)
    if failed:
        raise SystemExit(str(failed))


if __name__ == "__main__":
    main()
