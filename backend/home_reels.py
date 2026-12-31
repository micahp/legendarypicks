"""Collect official game reels outside the request path. No video downloads or API key.

A reel is the league's own upload on its official YouTube channel (NBA full game highlights,
NHL highlights), matched to one final by both team names and the exact Eastern game date.

  playable   YouTube says the owner allows playback on other websites (the watch page's
             playabilityStatus is OK and playableInEmbed is true). Home plays it in place.
  link-only  Matched, but embedding is off or could not be confirmed. Home shows it as a
             labeled "Watch on YouTube" link with no Play control, never a false player.

Each run prints discovered (official uploads read from the feed), matched (one final, one
upload), playable and link-only counts per league, plus eligible finals and every rejection
reason, so a coverage gap is told apart from a parsing failure.
"""
import datetime as dt
import json
import os
import re
import tempfile
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from xml.etree import ElementTree
from zoneinfo import ZoneInfo

# Pinned official channel IDs. Discovery by scraping the channel page failed intermittently.
CHANNELS = {"nba": "UCWJ2lWNubArHWmf3FIHbfcQ", "nhl": "UCqFMzb-4AUf6WAIbl132QKA"}
AUTHORS = {"nba": "NBA", "nhl": "NHL"}
EAST = ZoneInfo("America/New_York")
VIDEO = re.compile(r"[A-Za-z0-9_-]{11}")


def location():
    db = Path(os.environ.get("LP_DB_PATH") or Path(__file__).parent / "data/picks.db")
    return Path(os.environ.get("LP_HOME_REELS") or db.parent / "home_reels.json")


def fetch(url):
    request = Request(url, headers={"User-Agent": "Mozilla/5.0 (LegendaryPicks reel check)", "Accept-Language": "en-US"})
    with urlopen(request, timeout=8) as response:
        data = response.read(5000001)
        if len(data) > 5000000:
            raise ValueError("oversize response")
        return data


def same_channel(a, b):
    """YouTube's feed root now lists the channel without its "UC" prefix; entries keep it."""
    strip = lambda v: re.sub(r"^UC", "", (v or "").strip())
    return bool(a) and bool(b) and strip(a) == strip(b)


def _start(game):
    value = game.get("start_time") or ""
    if "T" not in value:
        return None  # a calendar day is not an exact start: the date check cannot be trusted
    try:
        return dt.datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(EAST)
    except ValueError:
        return None


def _nickname(team):
    return team.get("nickname") or (team.get("name") or "").split(" ")[-1]


def matches(title, game):
    """Require both opponents, official game-reel wording and exact Eastern game date."""
    title = title.lower().replace(".", "")
    if game["league"] == "nba":
        if not re.search(r"\b(?:full game|condensed game|game) highlights\b", title):
            return False
    elif "nhl highlights" not in title:
        return False
    start = _start(game)
    if start is None:
        return False
    dates = [f"{start:{fmt}} {start.day}, {start.year}" for fmt in ("%B", "%b")]
    if not any(re.search(r"\b" + re.escape(d.lower()) + r"\b", title) for d in dates):
        return False
    for side in ("home", "away"):
        name = _nickname(game.get(side) or {})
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


def embeddable(video, get=fetch):
    """True only when the watch page's player response says the owner allows embedding and the
    video plays (status OK). YouTube's error 150 in a page means exactly this flag was off."""
    try:
        page = get("https://www.youtube.com/watch?" + urlencode({"v": video, "hl": "en"}))
    except (OSError, ValueError):
        return False
    status = re.search(rb'"playabilityStatus"\s*:\s*\{\s*"status"\s*:\s*"([A-Z_]+)"', page)
    flag = re.search(rb'"playableInEmbed"\s*:\s*(true|false)', page)
    return bool(status and status[1] == b"OK" and flag and flag[1] == b"true")


def collect(league, games, get=fetch, report=None):
    """Yield one reel per matched final. `report` collects counts and rejection reasons."""
    report = report if report is not None else {}
    report.update(discovered=0, matched=0, playable=0, link_only=0, rejected={})

    def reject(why):
        report["rejected"][why] = report["rejected"].get(why, 0) + 1

    channel = CHANNELS[league]
    feed = ElementTree.fromstring(get("https://www.youtube.com/feeds/videos.xml?channel_id=" + channel))
    root = feed.findtext("{*}channelId")
    author = (feed.findtext("{*}author/{*}name") or "").strip()
    if (root and not same_channel(root, channel)) or (author and author.upper() != AUTHORS[league]):
        raise ValueError(f"wrong official channel: {root or '?'} {author or '?'}")
    finals = [g for g in games if g["league"] == league and g.get("state") == "post" and not g.get("flag")]
    report["eligible"] = len(finals)
    report["unmatchable"] = sum(1 for g in finals if _start(g) is None
                                or not all(len(_nickname(g.get(s) or {})) >= 3 for s in ("home", "away")))
    used = set()
    for entry in feed.findall("{*}entry"):
        video = entry.findtext("{*}videoId") or ""
        title = entry.findtext("{*}title") or ""
        if not same_channel(entry.findtext("{*}channelId"), channel) or not VIDEO.fullmatch(video):
            reject("not the official channel or bad id")
            continue
        report["discovered"] += 1
        matched = [g for g in finals if matches(title, g)]
        if not matched:
            continue  # most uploads are not game reels: not a rejection
        if len(matched) != 1:
            reject("title fits more than one final")
            continue
        g = matched[0]
        if (league, str(g["game_id"])) in used:
            reject("second reel for the same final")
            continue
        url = "https://www.youtube.com/watch?v=" + video
        try:
            info = json.loads(get("https://www.youtube.com/oembed?" + urlencode({"url": url, "format": "json"})))
        except (ValueError, OSError):
            reject("private, removed or blocked")
            continue
        if info.get("type") != "video" or (info.get("author_name") or "").upper() != AUTHORS[league]:
            reject("not published by the league")
            continue
        used.add((league, str(g["game_id"])))
        report["matched"] += 1
        playable = embeddable(video, get)
        report["playable" if playable else "link_only"] += 1
        yield dict(league=league, game_id=str(g["game_id"]), clip_id=video, provider="youtube",
                   play_id=None, headline=title, poster=info.get("thumbnail_url"), duration=duration(entry),
                   published_at=entry.findtext("{*}published"), occurred_at=None, kind="compilation",
                   playback={"kind": "youtube", "id": video} if playable else {"kind": "link"},
                   source_url=url, play_score=None)


def _valid(row):
    if not VIDEO.fullmatch(str(row.get("clip_id") or "")):
        return False
    if row.get("source_url") != "https://www.youtube.com/watch?v=" + row["clip_id"]:
        return False
    return row.get("playback") in ({"kind": "youtube", "id": row["clip_id"]}, {"kind": "link"})


def read(slate, now, path=None):
    """Reels for finals on the slate verified in the last day: playable ones and link-only ones
    (the page draws a link-only reel as a labeled publisher link)."""
    games = {(g["league"], str(g["game_id"])) for g in slate if g["state"] == "post" and not g.get("flag")}
    try:
        rows = json.loads(Path(path or location()).read_text())
        return [r for r in rows if (r["league"], r["game_id"]) in games
                and 0 <= (now - dt.datetime.fromisoformat(r["verified"])).total_seconds() < 86400 and _valid(r)]
    except (OSError, ValueError, TypeError, KeyError):
        return []


def finals_for(base, day, get=fetch):
    """One day's games from LP's API (a replay), keyed by the ESPN id Home uses."""
    rows = []
    for league in CHANNELS:
        for g in json.loads(get(f"{base}/api/{league}/games?date={day}")) or []:
            gid = g.get("detail_game_id") or g.get("game_id")
            rows.append({"league": league, "game_id": str(gid), "state": (g.get("state") or "").lower(),
                         "start_time": g.get("date"), "home": dict(g.get("home") or {}),
                         "away": dict(g.get("away") or {}), "flag": None})
    return rows


def fill_from_db(rows, db=None):
    """Names and exact start from stored ESPN summaries, read only, for rows that lack them
    (home_edition._fill_teams, the rule Home's own slate uses)."""
    import sqlite3
    import home_edition
    db = db or os.environ.get("LP_DB_PATH") or str(Path(__file__).parent / "data/picks.db")
    try:
        con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    except sqlite3.Error:
        return rows
    L = {"summary": home_edition.load_summary}
    try:
        for r in rows:
            g = {**r, "date": r.get("start_time")}
            home_edition._fill_teams(con, L, r["league"], g)
            r.update(home=g["home"], away=g["away"], start_time=g["date"])
    finally:
        con.close()
    return rows


def live_db():
    return Path(os.environ.get("LP_DB_PATH") or Path(__file__).parent / "data/picks.db")


def replay_paths(out, db):
    """A historical replay (--day) must not touch what Home serves: it writes its own reel cache
    and reads its own copy of the database. Returns (out, db) as Paths or raises ValueError."""
    if not out or not db:
        raise ValueError("--day needs --out (its own reel cache) and --db (a copy of the database)")
    out, db = Path(out).resolve(), Path(db).resolve()
    if out == location().resolve():
        raise ValueError(f"--out {out} is the reel cache Home serves; give the replay its own file")
    if db == live_db().resolve():
        raise ValueError(f"--db {db} is the live database; replay against a copy")
    if not db.is_file():
        raise ValueError(f"--db {db} does not exist")
    return out, db


def main():
    import argparse
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--base", default="http://127.0.0.1:8096")
    parser.add_argument("--day", help="replay one past day's finals (YYYY-MM-DD); needs --out and --db")
    parser.add_argument("--out", help="reel cache to write (required with --day; defaults to the live cache)")
    parser.add_argument("--db", help="database copy to read summaries from (required with --day)")
    parser.add_argument("--report", help="write the per-league counts and rejections here as JSON")
    args = parser.parse_args()
    base = args.base.rstrip("/")
    now = dt.datetime.now(dt.timezone.utc)
    if args.day:
        try:
            path, db = replay_paths(args.out, args.db)
        except ValueError as exc:
            raise SystemExit(str(exc))
        slate = fill_from_db(finals_for(base, args.day), str(db))
        out = {}  # A replay starts empty: nothing from the live cache is carried into it.
    else:
        path = Path(args.out) if args.out else location()
        slate = fill_from_db(json.loads(fetch(base + "/api/home/live"))["scoreboard"], args.db)
        out = {r["clip_id"]: r for r in read(slate, now, path)}
    failed, reports = [], {}
    for league in CHANNELS:
        if not any(g["league"] == league and g["state"] == "post" for g in slate):
            continue
        report = {}
        try:
            for row in collect(league, slate, report=report):
                out[row["clip_id"]] = dict(row, verified=now.isoformat())
        except (ValueError, OSError, ElementTree.ParseError) as exc:
            report["error"] = str(exc)
            failed.append((league, str(exc)))
        reports[league] = report
        print(league, json.dumps(report, sort_keys=True))
    if args.report:
        Path(args.report).write_text(json.dumps({"as_of": now.isoformat(), "day": args.day, "cache": str(path),
                                                 "leagues": reports}, indent=1))
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as f:
        json.dump(list(out.values()), f)
    os.replace(f.name, path)
    if failed:
        raise SystemExit(str(failed))


if __name__ == "__main__":
    main()
