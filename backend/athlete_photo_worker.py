"""Free athlete photos for every league, into the shared athlete image library, at no cost.

Contract: docs/specifications/ATHLETE-PHOTO-LIBRARY.md. This is the NFL recap photo worker's
search (recap_photo_worker.py) and gates (recap_photos.py) applied to any athlete in any
supported league, with the results written to the one library every surface reads
(athlete_images, editorial_images.py): Home previews, game pages, News, profiles and collectible
cards. Like the recap worker it has no way to make a paid call: its transport is GET only, and it
never touches the paid queue (image_jobs) or editorial_pipeline.

For each queued athlete (table athlete_photo_jobs):
  1 resolves the athlete's Wikidata item for this sport, his Commons categories and colleges;
  2 searches Commons (categories, file search, team and season), every page, resumably;
  3 gates every file: rights (recap_photos.license_gate), identity (structured "depicts", or his
    personal category plus a caption naming him alone), scene, and each card crop;
  4 publishes every eligible photo to athlete_images as a real photo (kind "photo", cost 0),
    with its credit, license, tier for his current team, caption and per-slot verdicts.

A player whose identity cannot be verified is never dropped: his job stays in the queue with the
reason and is searched again later (new uploads, new Wikidata statements), and the coverage report
lists him by name.

  python backend/athlete_photo_worker.py enqueue --league nhl --player-id 123 --team MIN --priority 1
  python backend/athlete_photo_worker.py warm --days 2                  # rosters of today's and upcoming games
  python backend/athlete_photo_worker.py --db PATH --media DIR backfill --days 7  # read-only plan
  python backend/athlete_photo_worker.py --db PATH --media DIR backfill --days 7 --apply
  python backend/athlete_photo_worker.py work --max-jobs 40 [--league nhl]
  python backend/athlete_photo_worker.py coverage --league nhl --date 2026-12-28 [--csv out.csv]
  python backend/athlete_photo_worker.py report --league nhl --player-id 123
  python backend/athlete_photo_worker.py status
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import fcntl
import hashlib
import json
import logging
import os
import sqlite3
import shutil
import time
import sys
import urllib.parse
from zoneinfo import ZoneInfo
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

import card_image_capture
import editorial_images as lib
import recap_photo_worker as rw
import recap_photos as rp

LOG = logging.getLogger("athlete_photo_worker")
POLICY = "athlete-photos-v1"
LEAGUES = ("nhl", "nba", "nfl", "mlb", "ncaaf")
# Commons disambiguates athletes' categories with the sport, e.g. "Category:Matt Boldy (ice hockey)".
CATEGORY_SUFFIX = {"nfl": "American football", "ncaaf": "American football", "nhl": "ice hockey",
                   "nba": "basketball", "mlb": "baseball"}
LP_API = os.environ.get("LP_ATHLETE_PHOTOS_API_BASE", os.environ.get("LP_EDITORIAL_API_BASE", "http://127.0.0.1:8100/api"))
# A complete search that found nothing is asked again after this long (new uploads appear).
NONE_FOUND_RETRY_DAYS = float(os.environ.get("LP_ATHLETE_PHOTOS_RETRY_DAYS", "7"))
# A search that stopped early (throttle, page cap, unreadable files) is resumed after this long.
INCOMPLETE_RETRY_HOURS = float(os.environ.get("LP_ATHLETE_PHOTOS_INCOMPLETE_HOURS", "2"))
# When only the Commons text search is missing, his categories were already read to the end.
SEARCH_RETRY_HOURS = float(os.environ.get("LP_ATHLETE_PHOTOS_SEARCH_RETRY_HOURS", "12"))
SEARCH_UNFINISHED = "text search not exhausted"

SCHEMA = """
CREATE TABLE IF NOT EXISTS athlete_photo_jobs(
  league TEXT NOT NULL, player_id TEXT NOT NULL, team TEXT NOT NULL, player TEXT,
  priority INTEGER NOT NULL DEFAULT 5, reason TEXT,
  status TEXT NOT NULL DEFAULT 'queued', attempts INTEGER NOT NULL DEFAULT 0,
  photos INTEGER NOT NULL DEFAULT 0, next_attempt_at TEXT, last_error TEXT, detail_json TEXT,
  created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
  PRIMARY KEY(league, player_id, team));
CREATE INDEX IF NOT EXISTS athlete_photo_jobs_queue ON athlete_photo_jobs(status, priority, next_attempt_at);
"""
# Job statuses: queued (never searched or asked again), running, complete (photos published),
# none_found (searched to the end, nothing passed; asked again in a week), incomplete (the search
# stopped early or an identity lookup failed; resumed soon). Nothing ever deletes a job.


def init(con) -> None:
    con.executescript(SCHEMA)
    lib.init(con)
    rp.init(con)
    con.commit()


def _now(now: Optional[dt.datetime] = None) -> dt.datetime:
    return now or dt.datetime.now(dt.timezone.utc)


def enqueue(con, job: Dict[str, Any], now: Optional[dt.datetime] = None) -> None:
    """Queue an athlete, or raise the priority of his job. A job already complete is not
    re-searched by this (a page miss on a complete job means no photo fits that slot), except
    when the caller says force."""
    init(con)
    t = _now(now).isoformat()
    con.execute(
        """INSERT INTO athlete_photo_jobs(league, player_id, team, player, priority, reason, status,
                                          created_at, updated_at)
           VALUES (?,?,?,?,?,?, 'queued', ?, ?)
           ON CONFLICT(league, player_id, team) DO UPDATE SET
             priority = MIN(priority, excluded.priority),
             player = COALESCE(athlete_photo_jobs.player, excluded.player),
             reason = COALESCE(athlete_photo_jobs.reason, excluded.reason),
             status = CASE WHEN ? AND athlete_photo_jobs.status <> 'running' THEN 'queued'
                           ELSE athlete_photo_jobs.status END,
             next_attempt_at = CASE WHEN ? THEN NULL ELSE athlete_photo_jobs.next_attempt_at END,
             updated_at = excluded.updated_at""",
        (job["league"], str(job["player_id"]), job["team"], job.get("player"), int(job.get("priority") or 5),
         job.get("reason"), t, t, bool(job.get("force")), bool(job.get("force"))))
    con.commit()


def try_enqueue(con, job: Dict[str, Any]) -> None:
    """For page and card reads: one cheap insert, and a failure never breaks the read."""
    try:
        enqueue(con, job)
    except sqlite3.Error as exc:
        LOG.error("could not queue a free photo job: %s", exc)


# ------------------------------------------------------------------------------ the athlete

def _name(con, league: str, player_id: str, fallback: Optional[str]) -> Optional[str]:
    try:
        row = con.execute("SELECT name FROM players WHERE id=? AND league=?", (int(player_id), league)).fetchone()
    except (sqlite3.Error, ValueError):
        row = None
    return (row and row[0]) or fallback


def _row_id(league: str, player_id: str, team: str, source_id: str) -> str:
    return f"free-{league}-{player_id}-{team.lower()}-{hashlib.sha1(source_id.encode()).hexdigest()[:10]}"


def _season_now(league: str, now: dt.datetime) -> Optional[int]:
    return rp.season_of(league, now.date().isoformat())


def search_athlete(con, t, media: Path, job: Dict[str, Any], now: dt.datetime) -> Dict[str, Any]:
    """Search and gate every candidate photo of one athlete. Returns the search detail."""
    league, pid, team = job["league"], str(job["player_id"]), job["team"]
    key = rp.player_key(pid)
    name = _name(con, league, pid, job.get("player"))
    team_name = rp.league_teams(league).get(team, team)
    if not name:
        return {"problems": ["no name for this player in LP"], "files": 0, "eligible": 0, "unreadable": 0,
                "searches": {}, "athlete": {"identity": "no name for this player in LP"}}
    athlete = rw.resolve_athlete(t, name, team_name, league, rw.publisher_ids(con, pid, league))
    suffix = CATEGORY_SUFFIX.get(league)
    roots = athlete["categories"] + [f"Category:{v}" for v in rp.name_variants(name)] + \
        ([f"Category:{v} ({suffix})" for v in rp.name_variants(name)] if suffix else [])
    surname = rp.fold(rp.SUFFIX.sub("", name)).split()[-1]
    cat_titles, states = rw.category_files(t, con, key, roots, [surname], league=league)
    athlete["categories"] = rw.own_categories(athlete, states)
    season = _season_now(league, now)
    queries = [f'"{v}"' for v in rp.name_variants(name)] + [f'"{name}" "{team_name}"']
    if season:
        queries.append(f'"{name}" {season}')
    queries += [f'"{name}" "{c}"' for c in athlete["colleges"][:3]]
    search_titles, s2 = rw.search_files(t, con, key, queries, league=league)
    states.update(s2)
    library_titles, generated = rw.inventory(con, pid, league)
    for g in generated:
        g.update(provider="library", evidence_at=now.isoformat(), lp_id=pid)
        rw._save(con, key, g, "rejected", "generated or generatively extended pixels", league)
    files, missed = rw.file_metadata(t, library_titles + athlete.get("images", []) + cat_titles + search_titles)
    counts = rw.evaluate(con, t, media, key, athlete, files, pid, league)
    detail = {"athlete": {k: athlete[k] for k in ("qid", "categories", "colleges", "identity")},
              "searches": states, "files": len(files), "unreadable": len(missed), **counts}
    problems = []
    if any(v != "exhausted" for k, v in states.items() if not k.startswith("search:")):
        problems.append("categories not exhausted")
    if any(v != "exhausted" for k, v in states.items() if k.startswith("search:")):
        problems.append(SEARCH_UNFINISHED)
    if missed:
        problems.append(f"{len(missed)} files not fully readable")
    if counts.get("kept"):
        problems.append(f"{counts['kept']} downloads failed")
    if counts.get("unchecked"):
        problems.append(f"{counts['unchecked']} files whose people could not be checked")
    if str(athlete.get("identity", "")).startswith("Wikidata unavailable"):
        problems.append("Wikidata unavailable")
    detail["problems"] = problems
    return detail


# ------------------------------------------------------------------------------ the library

def _other_team_game(ev: Dict[str, Any], name: Optional[str]) -> bool:
    """A verified, dated game photo with a national, minor league or school team that we cannot
    name (Filip Hronek with Grand Rapids). Its own file title must carry his surname, because a
    game album shot can show him as a speck at the far end of the ice."""
    who = ev.get("classification") or {}
    words = [w for w in rp.fold(name or "").split() if w not in ("jr", "sr", "ii", "iii", "iv")]
    return bool(ev.get("subject_kind") != "team" and not ev.get("generated") and who.get("verified")
                and who.get("scene") == "game" and who.get("date") and not who.get("teams")
                and words and words[-1] in rp.fold(ev.get("title") or ""))


def publish(con, league: str, player_id: str, team: str, name: Optional[str], media: Optional[Path],
            now: Optional[dt.datetime] = None) -> List[Dict[str, Any]]:
    """Write every eligible free photo of this athlete to athlete_images, ranked for his current
    team, and withdraw free rows whose source is no longer eligible. Returns the rows written."""
    now = _now(now)
    key = rp.player_key(player_id)
    pool = rp.load_candidates(con, league, [key]).get(key, [])
    story = {"league": league, "game_id": "", "event_date": None, "team": team, "opponent": None,
             "subject_id": str(player_id), "role": None}
    season = _season_now(league, now)
    written, keep = [], set()
    for ev in pool:
        tier, why = rp.tier_of(ev, story)
        lic = ev.get("license") or {}
        dated_only = tier is None and _other_team_game(ev, name or ev.get("name"))
        if dated_only:
            tier, why = 4, "dated game photo with a team outside this league"
        if tier is None or not lic.get("ok") or not rp._file_ok(ev, media):
            continue
        crops = ev.get("crops") or {}
        slots = {s: bool((crops.get(s) or {}).get("ok")) for s in lib.SLOTS}
        if not any(slots.values()):
            continue
        focal = {s: (crops.get(s) or {}).get("focal") or {"x": 50, "y": 35} for s in lib.SLOTS}
        who = ev.get("classification") or {}
        # Tier 2 words are the plain "File photo · date": no team is claimed for these photos.
        caption = rp._caption(ev, 2 if dated_only else tier, story)
        validation = {"policy": POLICY, "free": True, "tier": tier, "tier_reason": why, "scene": who.get("scene"),
                      "photo_date": who.get("date"), "photo_season": who.get("season"), "caption": caption,
                      "slots": slots, "identity": who.get("method"), "teams_in_photo": who.get("teams"),
                      "share_alike": bool(lic.get("share_alike")), "license_kind": lic.get("kind"),
                      "cropped": any((crops.get(s) or {}).get("cropped") for s in lib.SLOTS)}
        rid = _row_id(league, player_id, team, ev["source_id"])
        keep.add(rid)
        con.execute(
            """INSERT INTO athlete_images(id, league, player_id, player, team, season, opponent, status, kind,
                   treatment_level, file, sha256, width, height, source_url, source_title, author, license_name,
                   license_url, attribution, pose, action, focal_json, aspects_json, cost_usd, validation_json,
                   test_only, created_at)
               VALUES (?,?,?,?,?,?, '*', 'usable', 'photo', 1, ?,?,?,?,?,?,?,?,?,?,?,?,?,?, 0, ?, 0, ?)
               ON CONFLICT(id) DO UPDATE SET status='usable', file=excluded.file, sha256=excluded.sha256,
                   width=excluded.width, height=excluded.height, license_name=excluded.license_name,
                   license_url=excluded.license_url, attribution=excluded.attribution,
                   focal_json=CASE WHEN athlete_images.sha256=excluded.sha256
                       AND json_extract(athlete_images.validation_json, '$.reviewed_focal')
                       THEN athlete_images.focal_json ELSE excluded.focal_json END,
                   validation_json=CASE WHEN athlete_images.sha256=excluded.sha256
                       AND json_extract(athlete_images.validation_json, '$.reviewed_focal')
                       THEN json_set(excluded.validation_json, '$.reviewed_focal', 1)
                       ELSE excluded.validation_json END, rejection=NULL""",
            (rid, league, str(player_id), name or ev.get("name"), team, str(season or ""), ev["file"],
             ev.get("file_sha256"), ev.get("width"), ev.get("height"), ev.get("page"), ev.get("title"),
             lic.get("creator"), lic.get("name"), lic.get("url"), lic.get("attribution"), who.get("scene"),
             who.get("scene"), json.dumps(focal), json.dumps(sorted(lib.SLOT_BOXES)),
             json.dumps(validation, default=str), now.isoformat()))
        written.append({"id": rid, "tier": tier, "caption": caption, "slots": slots, "source": ev.get("page")})
    # A free row whose source stopped passing (rights changed, file withdrawn) is never served again.
    for (rid,) in con.execute("SELECT id FROM athlete_images WHERE league=? AND player_id=? AND team=? "
                              "AND id LIKE 'free-%' AND status='usable'", (league, str(player_id), team)).fetchall():
        if rid not in keep:
            con.execute("UPDATE athlete_images SET status='rejected', rejection=? WHERE id=?",
                        ("source no longer passes the free photo gates", rid))
    con.commit()
    return sorted(written, key=lambda r: r["tier"])


def work_job(con, t, media: Path, job: Dict[str, Any], now: Optional[dt.datetime] = None) -> Dict[str, Any]:
    now = _now(now)
    detail = search_athlete(con, t, media, job, now)
    rows = publish(con, job["league"], str(job["player_id"]), job["team"],
                   _name(con, job["league"], str(job["player_id"]), job.get("player")), media, now)
    if detail["problems"]:
        # A search-only outage is less urgent if both featured slots already work.
        missing_featured_slot = not all(any(row["slots"].get(slot) for row in rows)
                                        for slot in ("hero", "mobile"))
        urgent = job["priority"] <= 2 and missing_featured_slot
        hours = (SEARCH_RETRY_HOURS if detail["problems"] == [SEARCH_UNFINISHED] and not urgent
                 else INCOMPLETE_RETRY_HOURS)
        status, retry = "incomplete", now + dt.timedelta(hours=hours)
    elif rows:
        if job.get("carousel_priority") and not all(any(r["slots"].get(slot) for r in rows)
                                                   for slot in ("hero", "mobile")):
            status, retry = "incomplete", now + dt.timedelta(days=NONE_FOUND_RETRY_DAYS)
            detail["problems"] = ["eligible photos found, but no photo fits every carousel slot"]
        else:
            status, retry = "complete", None
    else:
        status, retry = "none_found", now + dt.timedelta(days=NONE_FOUND_RETRY_DAYS)
    err = "; ".join(detail["problems"]) or (None if rows else _why_none(con, job))
    con.execute("""UPDATE athlete_photo_jobs SET status=?, photos=?, next_attempt_at=?, last_error=?, detail_json=?,
                   updated_at=? WHERE league=? AND player_id=? AND team=?""",
                (status, len(rows), retry.isoformat() if retry else None, err, json.dumps(detail, default=str)[:20000],
                 now.isoformat(), job["league"], str(job["player_id"]), job["team"]))
    con.commit()
    return {"league": job["league"], "player_id": job["player_id"], "team": job["team"], "status": status,
            "photos": len(rows), "best": rows[0] if rows else None, "reason": err,
            "identity": detail["athlete"].get("identity")}


def _why_none(con, job) -> str:
    """The commonest rejection reasons for this athlete, so the queue says what to resolve."""
    rows = con.execute("""SELECT reason, COUNT(*) FROM recap_photo_candidates WHERE league=? AND subject_key=?
                          AND status='rejected' GROUP BY reason ORDER BY COUNT(*) DESC LIMIT 3""",
                       (job["league"], rp.player_key(job["player_id"]))).fetchall()
    if not rows:
        return "no Commons file found for this athlete"
    return "nothing passed: " + "; ".join(f"{n} × {r}" for r, n in rows)


def due_jobs(con, now: dt.datetime, limit: int, league: Optional[str] = None) -> List[Dict[str, Any]]:
    sql = """SELECT * FROM athlete_photo_jobs WHERE (status='queued'
             OR (status IN ('incomplete','none_found') AND (next_attempt_at IS NULL OR next_attempt_at <= ?))
             OR (status='running' AND updated_at <= ?))"""
    args: List[Any] = [now.isoformat(), (now - dt.timedelta(hours=3)).isoformat()]
    if league:
        sql += " AND league=?"
        args.append(league)
    # Due featured requests precede speculative roster and board warming.
    sql += (" ORDER BY CASE WHEN priority <= 2 THEN 0 ELSE 1 END, "
            "CASE WHEN priority <= 2 THEN priority ELSE 0 END, "
            "CASE status WHEN 'queued' THEN 0 ELSE 1 END, priority, updated_at LIMIT ?")
    args.append(limit)
    return lib._rows(con, sql, args)


def load_carousel(api: str) -> Tuple[dict, dict]:
    """Read the exact published Home response, not the warm/backfill queue."""
    t = rw.FreeTransport(pause=0)
    return (t.get_json(f"{api.rstrip('/')}/home/edition"),
            t.get_json(f"{api.rstrip('/')}/home/live"))


def _game_key(card):
    return card["league"], str(card["game_id"])


def _job_key(job):
    return job["league"], str(job["player_id"]), job["team"]


def carousel_missing(edition, live, media):
    """Missing desktop OR mobile slot on any published, still-visible editorial slide."""
    if (edition.get("contract") != "home-edition-v1" or live.get("contract") != "home-live-v1"
            or not edition.get("day") or edition["day"] != live.get("day")
            or "lead" not in edition or not isinstance(edition.get("discoveries"), list)
            or not isinstance(edition.get("scoreboard"), list)
            or not isinstance(live.get("scoreboard"), list)):
        raise ValueError("Home edition/live response missing or incompatible")
    original = {_game_key(g): g for g in edition["scoreboard"]}
    games = {_game_key(g): g for g in [*live["scoreboard"], *edition.get("recent_finals", [])]}
    live_games = {_game_key(g): g for g in live["scoreboard"]}
    for card in ([edition["lead"]] if edition["lead"] else []) + edition["discoveries"]:
        key = _game_key(card)
        game = live_games.get(key) or games.get(key)
        fallback = original.get(key) or {}
        def off(g):
            status = " ".join(str(g.get(k) or "") for k in ("flag", "status", "status_detail")).lower()
            return any(x in status for x in ("cancel", "postpon", "suspend"))
        if (game and (off(game) or (game.get("stale") and game.get("state") == "pre")
                      or game.get("state") not in ("pre", "in", "post")
                      or (game.get("state") == "post" and not all(
                          isinstance((game.get(side) or {}).get("score"), (int, float))
                          for side in ("home", "away"))))) or (not game and off(fallback)):
            continue
        missing = []
        for slot in ("hero", "mobile"):
            image = (card.get("images") or {}).get(slot) or {}
            url = image.get("url") or ""
            file = url[len(lib.URL_PREFIX):] if url.startswith(lib.URL_PREFIX) else ""
            if (image.get("kind") not in lib.REAL_PHOTOS or image.get("test_only") or not lib.safe_file(file)
                    or not (media / file).is_file()):
                missing.append(slot)
        if not missing:
            continue
        current = card.get("current") or {}
        who = current.get("subject") or {} if current else card.get("featured") or {}
        pid = who.get("lp_id") if current else who.get("player_id")
        team = who.get("team") or current.get("team")
        teams = game_teams(game or fallback)
        opponent = next((code for code in teams if code != team), None) if team in teams else None
        yield {"league": key[0], "game_id": key[1], "player_id": str(pid) if pid else None,
               "player": who.get("name") if current else who.get("player"),
               "team": team, "opponent": opponent, "slots": missing, "priority": 1,
               "reason": "published Home carousel", "card": card}


def _busy_until(con):
    # Actual provider refusals, NOT locally skipped searches: a skip must not extend cooldown.
    row = con.execute("SELECT MAX(updated_at) FROM recap_photo_searches "
                      "WHERE query_key LIKE 'search:%' AND error LIKE ?",
                      ("%refused: " + rw.SEARCH_BUSY,)).fetchone()
    return (dt.datetime.fromisoformat(row[0]) + dt.timedelta(seconds=rw.SEARCH_PAUSE_SECONDS)
            if row and row[0] else None)


def _carousel_jobs(con, misses, now):
    """Reserve current slide athletes. Reopen only text-search throttling delays, not genuine
    exhausted searches or other provider failures. Never reset an active job."""
    for miss in misses:
        if not (miss["player_id"] and miss["team"] and miss["league"] in LEAGUES):
            continue
        key = _job_key(miss)
        con.execute("""INSERT INTO athlete_photo_jobs(league,player_id,team,player,priority,reason,
                       status,created_at,updated_at) VALUES (?,?,?,?,1,'published Home carousel','queued',?,?)
                       ON CONFLICT(league,player_id,team) DO UPDATE SET priority=MIN(priority,1),
                       player=COALESCE(athlete_photo_jobs.player,excluded.player)""",
                    (*key, miss["player"], now.isoformat(), now.isoformat()))
        # A background search marked complete can have only a story crop, or have lost its
        # file. Give the newly visible miss one immediate recovery pass. If still exhausted,
        # work_job records a bounded retry instead of marking that pass complete again.
        con.execute("""UPDATE athlete_photo_jobs SET status='queued',next_attempt_at=NULL,
                       last_error='published carousel slot missing after completed search'
                       WHERE league=? AND player_id=? AND team=? AND status='complete'""", key)
        # Only a known Commons busy failure is shortened. Other errors keep their retry date.
        evidence = con.execute("""SELECT error FROM recap_photo_searches WHERE league=? AND subject_key=?
                                  AND query_key LIKE 'search:%' AND state!='exhausted'""",
                               (key[0], rp.player_key(key[1]))).fetchall()
        if evidence and all(e[0] and rw.SEARCH_BUSY in e[0] for e in evidence):
            until = _busy_until(con)
            if until:
                con.execute("""UPDATE athlete_photo_jobs SET next_attempt_at=MIN(next_attempt_at,?)
                               WHERE league=? AND player_id=? AND team=? AND status='incomplete'
                               AND last_error=?""", (until.isoformat(), *key, SEARCH_UNFINISHED))
    con.commit()


@card_image_capture.capture("home")
def _audit_refreshed_carousel(con, edition):
    return edition


def _refresh_carousel(con, edition, misses, media, now):
    """Reuse already-approved photos before any more Commons calls. The publisher snapshot
    is changed only when it matches the API response and under its existing publisher lock."""
    updates = {}
    for m in misses:
        if not (m["player_id"] and m["team"] and m["opponent"]):
            continue
        for slot in m["slots"]:
            result = lib.lookup(con, {"league": m["league"], "player": m["player_id"],
                                    "team": m["team"], "opponent": m["opponent"], "slot": slot},
                                now, media, allow_test_only=False, kinds=lib.REAL_PHOTOS)
            image = lib.image_for(result, slot)
            if image:
                updates.setdefault(_game_key(m["card"]), {})[slot] = image
    if not updates:
        return False
    db_path = next((row[2] for row in con.execute("PRAGMA database_list") if row[1] == "main"), "")
    if not db_path:
        raise RuntimeError("carousel photo ready locally; no disk-backed Home snapshot to refresh")
    import home_edition_store
    if not home_edition_store.refresh_carousel_images(db_path, edition, updates):
        raise RuntimeError("carousel photo ready locally; edition snapshot changed or publisher busy")
    return True


def work(con, max_jobs: int = 40, t=None, media: Optional[Path] = None, league: Optional[str] = None,
         now: Optional[dt.datetime] = None, min_free_bytes: int = 0, api: str = LP_API) -> List[Dict[str, Any]]:
    """Process due jobs in priority order. One worker at a time (a lock file in the media folder)."""
    init(con)
    media = Path(lib.MEDIA if media is None else media)
    media.mkdir(parents=True, exist_ok=True)
    t = t or rw.FreeTransport()
    lock = open(media / ".athlete-photos.lock", "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        LOG.warning("another free photo worker is running; nothing done")
        lock.close()
        return []
    out = []
    attempted = set()
    try:
        # Reconcile before every player, including after the final job to publish its result.
        while True:
            stamp_now = _now(now)
            try:
                edition, live = load_carousel(api)
                misses = list(carousel_missing(edition, live, media))
                if _refresh_carousel(con, edition, misses, media, stamp_now):
                    # Verify the actual published response, not just the local write.
                    before_refresh = edition
                    edition, live = load_carousel(api)
                    if edition == before_refresh:
                        raise RuntimeError("photo refresh not visible at the target API")
                    misses = list(carousel_missing(edition, live, media))
                    _audit_refreshed_carousel(con, edition)
                _carousel_jobs(con, misses, stamp_now)
            except Exception as exc:
                raise RuntimeError("carousel unavailable or refresh failed; backfill paused") from exc
            if len(out) >= max_jobs:
                break
            if misses:
                keys = {_job_key(m) for m in misses if m["player_id"] and m["team"]}
                # League filters apply only to lower-priority work. A visible miss in another
                # league must never be skipped. Fetch all due rows before selecting only P0.
                candidates = [j for j in due_jobs(con, stamp_now, -1) if _job_key(j) in keys]
                candidates.sort(key=lambda j: next(i for i, m in enumerate(misses)
                                                   if m["player_id"] and m["team"] and _job_key(m) == _job_key(j)))
            else:
                candidates = due_jobs(con, stamp_now, -1, league)
            job = next((j for j in candidates if _job_key(j) not in attempted), None)
            if not job:
                if misses:
                    blocked = []
                    for m in misses:
                        row = con.execute("SELECT status,next_attempt_at,last_error FROM athlete_photo_jobs "
                                          "WHERE league=? AND player_id=? AND team=?", _job_key(m)).fetchone()
                        blocked.append({"player": m["player"], "league": m["league"], "id": m["player_id"],
                                        "slots": m["slots"], "job": list(row) if row else None})
                    LOG.warning("backfill paused: published carousel still missing; no eligible priority job: %s",
                                json.dumps(blocked))
                break
            # Provider cooldown survives consecutive CLI batches and process restarts. Local
            # categories/direct files can still be tried; the shared text search remains closed.
            until = _busy_until(con)
            if until and until > stamp_now:
                t.search_closed_until = max(getattr(t, "search_closed_until", 0),
                                            time.monotonic() + (until - stamp_now).total_seconds())
            attempted.add(_job_key(job))
            job["carousel_priority"] = bool(misses)
            LOG.info("%s photo job: %s %s %s", "carousel" if misses else "background",
                     job["league"], job["player_id"], job["team"])
            if min_free_bytes and shutil.disk_usage(media).free < min_free_bytes:
                LOG.warning("photo worker stopped before the next job: disk reserve reached")
                break
            stamp = _now(now).isoformat()
            con.execute("""UPDATE athlete_photo_jobs SET status='running', attempts=attempts+1, updated_at=?
                           WHERE league=? AND player_id=? AND team=?""", (stamp, job["league"], job["player_id"], job["team"]))
            con.commit()
            try:
                out.append(work_job(con, t, media, job, now))
            except Exception as exc:  # one athlete's failure never stops the queue, and is recorded
                LOG.exception("free photo job failed for %s %s", job["league"], job["player_id"])
                con.execute("""UPDATE athlete_photo_jobs SET status='incomplete', last_error=?, next_attempt_at=?,
                               updated_at=? WHERE league=? AND player_id=? AND team=?""",
                            (f"{type(exc).__name__}: {exc}"[:500],
                             (_now(now) + dt.timedelta(hours=INCOMPLETE_RETRY_HOURS)).isoformat(), stamp,
                             job["league"], job["player_id"], job["team"]))
                con.commit()
                out.append({"league": job["league"], "player_id": job["player_id"], "status": "incomplete",
                            "reason": f"{type(exc).__name__}: {exc}"})
    finally:
        fcntl.flock(lock, fcntl.LOCK_UN)
        lock.close()
    return out


# ------------------------------------------------------------------------------- rosters

def games_on(league: str, day: str, api: str = LP_API, t=None) -> List[Dict[str, Any]]:
    """The day's games from LP's own API (AGENTS.md: Legendary Picks first). Raises on failure,
    so a warm run that could not read the slate says so instead of warming nothing."""
    t = t or rw.FreeTransport(pause=0)
    reply = t.get_json(f"{api.rstrip('/')}/{league}/games?{urllib.parse.urlencode({'date': day})}")
    games = reply.get("games") if isinstance(reply, dict) else reply
    return [g for g in games or [] if isinstance(g, dict)]


def _abbrev(side: Any) -> Optional[str]:
    if isinstance(side, dict):
        return side.get("abbrev") or side.get("abbreviation") or side.get("team")
    return side if isinstance(side, str) else None


def game_teams(game: Dict[str, Any]) -> List[str]:
    out = []
    for side in ("away", "home"):
        code = _abbrev(game.get(side)) or game.get(f"{side}_team") or game.get(f"{side}_abbrev")
        if code:
            out.append(str(code))
    return out


def roster(con, league: str, team: str) -> List[Dict[str, Any]]:
    """The team's current players: the newest published roster snapshot for the league when
    there is one, else LP's active players on the team. Ids are LP player ids."""
    try:
        snap = con.execute("SELECT MAX(id) FROM roster_snapshots WHERE league=? AND status='published'",
                           (league,)).fetchone()
        if snap and snap[0]:
            rows = lib._rows(con, """SELECT m.player_id AS id, COALESCE(p.name, m.display_name) AS name
                                     FROM roster_memberships m LEFT JOIN players p ON p.id = m.player_id
                                     WHERE m.snapshot_id=? AND m.team=? AND m.roster_status='active'""",
                             (snap[0], team))
            if rows:
                return rows
    except sqlite3.Error:
        pass
    return lib._rows(con, "SELECT id, name FROM players WHERE league=? AND team=? AND COALESCE(active,1)=1",
                     (league, team))


def warm(con, days: int = 2, leagues: Iterable[str] = LEAGUES, now: Optional[dt.datetime] = None,
         api: str = LP_API, t=None, back: int = 0) -> Dict[str, Any]:
    """Queue every rostered player on today's and the next days' games (and, with back, the last
    days' finals, whose top performers fill packs), so a photo is ready before a card is earned
    or a preview is built. Always after the players a page or a card
    is asking for now (priorities 1 to 5): today's games in every league, then the next days', then
    the last days' finals."""
    init(con)
    now = _now(now)
    central = now - dt.timedelta(hours=6)
    out: Dict[str, Any] = {"queued": 0, "games": 0, "errors": {}}
    for league in leagues:
        for d in range(-back, days):
            day = (central + dt.timedelta(days=d)).date().isoformat()
            try:
                games = games_on(league, day, api, t)
            except Exception as exc:
                out["errors"][f"{league} {day}"] = f"{type(exc).__name__}: {exc}"
                continue
            for g in games:
                out["games"] += 1
                for team in game_teams(g):
                    for p in roster(con, league, team):
                        enqueue(con, {"league": league, "player_id": p["id"], "team": team, "player": p.get("name"),
                                      "priority": 6 + d if d >= 0 else 9,
                                      "reason": f"roster for {day}"}, now)
                        out["queued"] += 1
    return out


# ------------------------------------------------------------------------------ backfill

def backfill(con, days: int = 7, leagues: Iterable[str] = LEAGUES, *,
             media: Optional[Path] = None, now: Optional[dt.datetime] = None,
             apply: bool = False) -> Dict[str, Any]:
    """Seed recent game-dated prop-board athletes into the existing free queue.

    Use the target database's LP identity spine, not ids from a different environment.
    Dry run is read-only. Existing incomplete/none_found retry dates are preserved.
    The worker, not this command, performs any network requests or writes media.
    """
    leagues = tuple(dict.fromkeys(leagues))
    if not 1 <= days <= 31 or not leagues or not set(leagues).issubset(LEAGUES):
        raise ValueError("choose 1–31 days and supported leagues")
    now = _now(now)
    today = now.astimezone(ZoneInfo("America/Chicago")).date()
    first = today - dt.timedelta(days=days - 1)
    # Refuse a wrong/missing media directory rather than counting valid rows as misses.
    media = lib._media(media)
    placeholders = ",".join("?" for _ in leagues)
    rows = lib._rows(con, f"""SELECT g.league, p.player_id, pl.name AS player, pl.team,
                             COUNT(DISTINCT g.date) AS board_days, COUNT(*) AS prop_rows
                              FROM props p JOIN prop_games g ON g.id=p.game_id
                              LEFT JOIN players pl ON pl.id=p.player_id AND pl.league=g.league
                              WHERE g.date BETWEEN ? AND ? AND g.league IN ({placeholders})
                              GROUP BY g.league, p.player_id, pl.name, pl.team
                              ORDER BY board_days DESC, prop_rows DESC, g.league, p.player_id""",
                     (first.isoformat(), today.isoformat(), *leagues))
    has_jobs = con.execute("SELECT 1 FROM sqlite_master WHERE name='athlete_photo_jobs'").fetchone()
    counts = {}
    missing = []
    skipped = []
    for row in rows:
        league = row["league"]
        count = counts.setdefault(league, dict(players=0, covered=0, missing=0, unresolved=0,
                                              already_queued=0, complete_missing=0, new=0))
        count["players"] += 1
        if not row["player_id"] or not row["team"] or not row["player"]:
            count["unresolved"] += 1
            skipped.append({**row, "reason": "missing verified league/player/team in target DB"})
            continue
        covered = {slot: bool(has_photo(con, league, row["player_id"], row["team"], slot, media))
                   for slot in ("hero", "mobile")}
        if all(covered.values()):
            count["covered"] += 1
            continue
        count["missing"] += 1
        job = con.execute("SELECT status, priority FROM athlete_photo_jobs WHERE league=? AND player_id=? AND team=?",
                          (league, str(row["player_id"]), row["team"])).fetchone() if has_jobs else None
        status = job[0] if job else None
        if status == "complete":
            count["complete_missing"] += 1
        elif status is not None:
            count["already_queued"] += 1
        else:
            count["new"] += 1
        missing.append({**row, "covered": covered, "status": status, "priority": 5,
                        "needs_enqueue": job is None or (status != "complete" and job[1] > 5),
                        "reason": "recent prop board backfill"})
    if apply:
        init(con)
        for row in missing:
            if row["needs_enqueue"]:
                enqueue(con, row, now)
    return {"from": first.isoformat(), "through": today.isoformat(), "apply": apply,
            "by_league": counts, "missing": missing, "unresolved": skipped,
            "enqueued_or_reprioritized": sum(row["needs_enqueue"] for row in missing) if apply else 0}


# ------------------------------------------------------------------------------ coverage

def has_photo(con, league: str, player_id: str, team: str, slot: str = "mobile",
              media: Optional[Path] = None) -> Optional[Dict[str, Any]]:
    try:
        res = lib.lookup(con, {"league": league, "player": str(player_id), "team": team, "opponent": "*", "slot": slot},
                         media=media, kinds=lib.REAL_PHOTOS)
    except lib.LibraryUnavailable:
        raise
    return lib.image_for(res, slot)


def coverage(con, league: str, day: Optional[str], media: Optional[Path] = None, api: str = LP_API,
             t=None) -> Dict[str, Any]:
    """How many players have a real photo: on the day's rosters (when a day is given) and across
    every active player in the league. Lists each player without one with his job's status and
    reason, so nothing is hidden."""
    init(con)
    def summarize(players: List[Tuple[str, str, Optional[str]]]) -> Dict[str, Any]:
        rows, have = [], 0
        for pid, team, name in players:
            img = has_photo(con, league, pid, team, "mobile", media)
            job = con.execute("SELECT status, last_error FROM athlete_photo_jobs WHERE league=? AND player_id=? AND team=?",
                              (league, str(pid), team)).fetchone()
            have += bool(img)
            rows.append({"player_id": str(pid), "player": name, "team": team, "photo": bool(img),
                         "tier": (img or {}).get("tier"), "caption": (img or {}).get("caption"),
                         "job": job[0] if job else "not queued", "reason": job[1] if job else None})
        return {"players": len(players), "with_photo": have,
                "percent": round(100 * have / len(players), 1) if players else None, "rows": rows}
    out: Dict[str, Any] = {"league": league}
    if day:
        teams = []
        for g in games_on(league, day, api, t):
            teams += game_teams(g)
        tonight = [(str(p["id"]), team, p.get("name")) for team in dict.fromkeys(teams) for p in roster(con, league, team)]
        out["day"] = day
        out["teams"] = list(dict.fromkeys(teams))
        out["tonight"] = summarize(tonight)
    everyone = [(str(r[0]), r[1], r[2]) for r in con.execute(
        "SELECT id, team, name FROM players WHERE league=? AND COALESCE(active,1)=1 AND team IS NOT NULL AND team<>''",
        (league,)).fetchall()]
    out["league_wide"] = summarize(everyone)
    return out


def write_csv(path: str, result: Dict[str, Any]) -> None:
    with open(path, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["scope", "league", "team", "player_id", "player", "photo", "tier", "caption", "job", "reason"])
        for scope in ("tonight", "league_wide"):
            for r in (result.get(scope) or {}).get("rows", []):
                w.writerow([scope, result["league"], r["team"], r["player_id"], r["player"], int(r["photo"]),
                            r["tier"] or "", r["caption"] or "", r["job"], r["reason"] or ""])


def report(con, league: str, player_id: str) -> Dict[str, Any]:
    init(con)
    key = rp.player_key(player_id)
    return {
        "jobs": lib._rows(con, "SELECT * FROM athlete_photo_jobs WHERE league=? AND player_id=?", (league, str(player_id))),
        "photos": lib._rows(con, """SELECT id, status, team, source_title, attribution, validation_json FROM athlete_images
                                    WHERE league=? AND player_id=? AND id LIKE 'free-%'""", (league, str(player_id))),
        "candidates": lib._rows(con, """SELECT source_id, status, reason FROM recap_photo_candidates
                                        WHERE league=? AND subject_key=? ORDER BY status""", (league, key)),
        "searches": lib._rows(con, """SELECT query_key, state, pages, results, error FROM recap_photo_searches
                                      WHERE league=? AND subject_key=?""", (league, key)),
    }


def main(argv: List[str]) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--db")
    p.add_argument("--media")
    p.add_argument("--api", default=LP_API)
    p.add_argument("--record")
    p.add_argument("--replay")
    sub = p.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("enqueue")
    e.add_argument("--league", required=True)
    e.add_argument("--player-id", required=True)
    e.add_argument("--team", required=True)
    e.add_argument("--player")
    e.add_argument("--priority", type=int, default=1)
    e.add_argument("--force", action="store_true")
    w = sub.add_parser("warm")
    w.add_argument("--days", type=int, default=2)
    w.add_argument("--leagues", default=",".join(LEAGUES))
    w.add_argument("--back", type=int, default=0, help="also queue rosters of the last N days' games")
    b = sub.add_parser("backfill", help="seed the recent prop-board cohort into the free queue")
    b.add_argument("--days", type=int, default=7)
    b.add_argument("--leagues", default=",".join(LEAGUES))
    b.add_argument("--apply", action="store_true")
    k = sub.add_parser("work")
    k.add_argument("--max-jobs", type=int, default=40)
    k.add_argument("--league")
    k.add_argument("--min-free-gib", type=float, default=0, help="stop before next player below this free disk reserve")
    c = sub.add_parser("coverage")
    c.add_argument("--league", required=True)
    c.add_argument("--date")
    c.add_argument("--csv")
    c.add_argument("--full", action="store_true", help="print every player row, not only those missing a photo")
    r = sub.add_parser("report")
    r.add_argument("--league", required=True)
    r.add_argument("--player-id", required=True)
    sub.add_parser("status")
    a = p.parse_args(argv)
    if a.cmd == "backfill":
        if not a.db or not a.media:
            p.error("backfill requires explicit --db and --media")
        mode = "rw" if a.apply else "ro"
        with sqlite3.connect(Path(a.db).resolve().as_uri() + f"?mode={mode}", uri=True, timeout=60) as con:
            out = backfill(con, a.days, a.leagues.split(","), media=Path(a.media), apply=a.apply)
        print(json.dumps(out, indent=2, default=str))
        return 0
    if a.cmd == "work" and (a.min_free_gib < 0 or a.max_jobs < 1):
        p.error("--min-free-gib cannot be negative and --max-jobs must be positive")
    if a.db:
        con = sqlite3.connect(a.db, timeout=60)
    else:
        import _core
        con = _core._db()
    init(con)
    media = Path(a.media) if a.media else None
    t = rw.FreeTransport(record=Path(a.record) if a.record else None, replay=Path(a.replay) if a.replay else None)
    if a.cmd == "enqueue":
        enqueue(con, {"league": a.league, "player_id": a.player_id, "team": a.team, "player": a.player,
                      "priority": a.priority, "reason": "by hand", "force": a.force})
        out: Any = {"queued": 1}
    elif a.cmd == "warm":
        out = warm(con, a.days, [x for x in a.leagues.split(",") if x], api=a.api, back=a.back)
    elif a.cmd == "work":
        out = {"results": work(con, a.max_jobs, t, media, a.league, min_free_bytes=int(a.min_free_gib * 1024**3), api=a.api), "requests": t.requests, "paid_calls": 0,
               "cost_usd": 0.0}
    elif a.cmd == "coverage":
        out = coverage(con, a.league, a.date, media, a.api)
        if a.csv:
            write_csv(a.csv, out)
        if not a.full:
            for scope in ("tonight", "league_wide"):
                if scope in out:
                    out[scope]["missing"] = [r for r in out[scope].pop("rows") if not r["photo"]]
    elif a.cmd == "report":
        out = report(con, a.league, a.player_id)
    else:
        out = {"jobs": dict(con.execute("SELECT status, COUNT(*) FROM athlete_photo_jobs GROUP BY status").fetchall()),
               "by_league": [dict(zip(("league", "status", "n"), r)) for r in con.execute(
                   "SELECT league, status, COUNT(*) FROM athlete_photo_jobs GROUP BY league, status")],
               "free_photos": dict(con.execute("""SELECT league, COUNT(DISTINCT player_id) FROM athlete_images
                                                  WHERE id LIKE 'free-%' AND status='usable' GROUP BY league""").fetchall())}
    print(json.dumps(out, indent=2, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
