"""The athlete image library behind the homepage and the app (docs/research/editorial-images/README.md).

A page request only ever READS here. It asks for an image for one player, team, opponent and
slot; the library answers with a usable asset or nothing (the page then shows the team logo).
On a miss it queues a job, a single cheap insert, so the background pipeline
(editorial_pipeline.py) finds or makes one. Nothing in this module downloads, edits or
generates an image, and no generator is ever called during a request: every lookup is logged
with generated = 0.

Library rows (table athlete_images) carry the athlete's league and LP player id, team, season,
an opponent code or "*" for an opponent-neutral image that serves every game, an operational
status, the file and its hashes, provenance and attribution, pose and action, focal points per
slot, the prompt and model when generated, the cost, and the validation result. Only status
"usable" is served. The pipeline decides that status automatically; there is no reviewer step.

Statuses: usable, needs_crop, needs_background_edit, reference_only, needs_generation,
rejected, expired.

Files live in the media folder (LP_EDITORIAL_MEDIA, default backend/data/editorial-media, the
writable data bind mount in Docker) and are served by the backend at /api/editorial/<file>,
so a newly published image shows without rebuilding the frontend.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from threading import BoundedSemaphore
import datetime as dt
import json
import logging
import os
import re
import sqlite3
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parent
MEDIA = Path(os.environ.get("LP_EDITORIAL_MEDIA", ROOT / "data" / "editorial-media"))
URL_PREFIX = os.environ.get("LP_EDITORIAL_URL_PREFIX", "/api/editorial/")
# Sandbox proof only: serve rows marked test_only (the Corum benchmark). Never set in production.
ALLOW_TEST_ONLY = os.environ.get("LP_EDITORIAL_ALLOW_TEST_ONLY") == "1"

STATUSES = ("usable", "needs_crop", "needs_background_edit", "reference_only",
            "needs_generation", "rejected", "expired")
SLOTS = ("hero", "mobile", "story")
# Card shapes in CSS px (width, height): desktop lead, phone lead (short and long headline), story.
SLOT_BOXES = {"hero": [(780, 420)], "mobile": [(358, 340), (358, 460)], "story": [(340, 191), (358, 201)]}
KEYS = ("league", "player", "team", "opponent", "slot")
# Real photographs: unchanged or plainly cropped (no generated or generatively extended pixels).
# Home previews and called-it cards ask for these only.
REAL_PHOTOS = ("photo", "crop")
# Paid collectible artwork made for pack cards (card_art.py), served only where asked for.
CARD_ART = ("card_art",)
SAFE_FILE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,120}\.(?:jpg|jpeg|png|webp)$")

log = logging.getLogger("editorial_images")

SCHEMA = """
CREATE TABLE IF NOT EXISTS athlete_images(
  id TEXT PRIMARY KEY,
  league TEXT NOT NULL, player_id TEXT NOT NULL, player TEXT, team TEXT NOT NULL, season TEXT,
  opponent TEXT NOT NULL DEFAULT '*',
  status TEXT NOT NULL, kind TEXT NOT NULL, treatment_level INTEGER,
  file TEXT, sha256 TEXT, width INTEGER, height INTEGER, parent_id TEXT,
  source_url TEXT, source_title TEXT, author TEXT, license_name TEXT, license_url TEXT,
  attribution TEXT, pose TEXT, action TEXT, focal_json TEXT, aspects_json TEXT,
  prompt TEXT, model TEXT, cost_usd REAL NOT NULL DEFAULT 0, validation_json TEXT,
  rejection TEXT, test_only INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL, expires_at TEXT);
CREATE INDEX IF NOT EXISTS athlete_images_key ON athlete_images(league, player_id, team, status);
CREATE TABLE IF NOT EXISTS image_references(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  league TEXT NOT NULL, player_id TEXT NOT NULL, purpose TEXT NOT NULL,
  source_url TEXT NOT NULL, source_title TEXT, author TEXT, license_name TEXT, license_url TEXT,
  sha1 TEXT, width INTEGER, height INTEGER, eligible INTEGER NOT NULL,
  ineligible_reason TEXT, evaluation_json TEXT, created_at TEXT NOT NULL,
  UNIQUE(league, player_id, purpose, source_url));
CREATE TABLE IF NOT EXISTS image_jobs(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  league TEXT NOT NULL, player_id TEXT NOT NULL, player TEXT, team TEXT NOT NULL,
  team_name TEXT, opponent TEXT NOT NULL DEFAULT '*', priority INTEGER NOT NULL DEFAULT 5,
  status TEXT NOT NULL DEFAULT 'queued', attempts INTEGER NOT NULL DEFAULT 0,
  next_attempt_at TEXT, cost_usd REAL NOT NULL DEFAULT 0, asset_id TEXT, last_error TEXT,
  created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
  UNIQUE(league, player_id, team, opponent));
CREATE TABLE IF NOT EXISTS image_attempts(
  id INTEGER PRIMARY KEY AUTOINCREMENT, job_id INTEGER, at TEXT NOT NULL, stage TEXT NOT NULL,
  candidate TEXT, treatment TEXT, model TEXT, cost_usd REAL NOT NULL DEFAULT 0,
  generated INTEGER NOT NULL DEFAULT 0, ok INTEGER, detail_json TEXT);
CREATE TABLE IF NOT EXISTS editorial_image_lookups(
  at TEXT NOT NULL, league TEXT, player TEXT, team TEXT, opponent TEXT, slot TEXT,
  action TEXT, selected TEXT, generated INTEGER NOT NULL DEFAULT 0);
"""


class LibraryUnavailable(RuntimeError):
    """The media folder is missing: raised, never swallowed, so a deployment that cannot
    serve its images says so instead of quietly showing team logos."""


def init(con) -> None:
    con.executescript(SCHEMA)
    con.commit()


def _now(now: Optional[dt.datetime] = None) -> dt.datetime:
    return now or dt.datetime.now(dt.timezone.utc)


def _expired(expires: Optional[str], now: dt.datetime) -> bool:
    if not expires:
        return False
    try:
        t = dt.datetime.fromisoformat(str(expires).replace("Z", "+00:00"))
    except ValueError:
        return True
    if t.tzinfo is None:
        t = t.replace(tzinfo=dt.timezone.utc)
    return not t > now


def _media(media: Optional[Path]) -> Path:
    media = Path(MEDIA if media is None else media)
    if not media.is_dir():
        log.error("editorial media folder missing at %s; no library image can be served", media)
        raise LibraryUnavailable(f"media folder missing at {media}")
    return media


def safe_file(name: str) -> bool:
    return bool(SAFE_FILE.match(name or "")) and ".." not in name


def _rows(con, sql: str, args=()) -> List[Dict[str, Any]]:
    cur = con.execute(sql, args)
    cols = [c[0] for c in cur.description]
    return [dict(zip(cols, r)) for r in cur.fetchall()]


def _validation(item: Dict[str, Any]) -> Dict[str, Any]:
    try:
        return json.loads(item.get("validation_json") or "{}") or {}
    except ValueError:
        return {}


def _rank(item: Dict[str, Any], opponent: str) -> tuple:
    """Opponent-specific first, then the free photo tier for this team (1 this game, 2 this team
    in game action, 3 another team or college, 4 practice, warmup or portrait; untiered rows sit
    with tier 2), then the newest."""
    v = _validation(item)
    tier = v.get("tier") if isinstance(v.get("tier"), int) else 2
    return (0 if item.get("opponent") == opponent else 1, tier,
            "".join(chr(0x10FFFF - ord(c)) for c in str(item.get("created_at") or "")))


def lookup(con, request: Dict[str, str], now: Optional[dt.datetime] = None,
           media: Optional[Path] = None, allow_test_only: Optional[bool] = None,
           kinds: Optional[tuple] = None, read_only: bool = False) -> Dict[str, Any]:
    """The usable asset for this request, preferring one made for this opponent, then an
    opponent-neutral one, then the best free photo tier. Rows that expired, lost their file, are
    test-only (outside the sandbox), are not one of `kinds` (when given) or failed this slot's
    crop check are skipped."""
    for key in KEYS:
        if not request.get(key):
            raise ValueError(f"Specify {key}")
    # Keep schema creation off the Home request, even on a cold library.
    if not read_only:
        init(con)
    elif not con.execute("SELECT 1 FROM sqlite_master WHERE name='athlete_images'").fetchone():
        _media(media)
        return {"action": "queued", "usable": False, "selected": None, "item": None}
    now = _now(now)
    media = _media(media)
    allow = ALLOW_TEST_ONLY if allow_test_only is None else allow_test_only
    rows = _rows(con, """SELECT * FROM athlete_images WHERE league=? AND player_id=? AND team=?
                         AND opponent IN (?, '*') AND status='usable'
                         ORDER BY opponent='*', created_at DESC""",
                 (request["league"], str(request["player"]), request["team"], request["opponent"]))
    if kinds:
        rows = [r for r in rows if r.get("kind") in kinds]
    rows.sort(key=lambda r: _rank(r, request["opponent"]))
    for item in rows:
        slots = _validation(item).get("slots")
        if isinstance(slots, dict) and slots.get(request["slot"]) is False:
            continue
        if item["test_only"] and not allow:
            continue
        if _expired(item.get("expires_at"), now):
            continue
        if not (item.get("file") and safe_file(item["file"]) and (media / item["file"]).is_file()):
            log.error("library image %s is usable but its file %s is missing", item["id"], item.get("file"))
            continue
        return {"action": "reuse", "usable": True, "selected": item["id"], "item": item}
    return {"action": "queued", "usable": False, "selected": None, "item": None}


def image_for(result: Dict[str, Any], slot: str) -> Optional[Dict[str, Any]]:
    """What the page needs: address, focal point for the slot, credit and disclosure."""
    item = result.get("item")
    if not result.get("usable") or not item:
        return None
    focal = (json.loads(item.get("focal_json") or "{}") or {}).get(slot) or {"x": 50, "y": 35}
    illustration = item.get("kind") == "illustration"
    v = _validation(item)
    disclosure = "AI illustration" if illustration else ("AI artwork" if item.get("kind") == "card_art" else None)
    return {
        "id": item["id"], "url": URL_PREFIX + item["file"], "focal": focal,
        "width": item.get("width"), "height": item.get("height"),
        "credit": item.get("attribution"), "license": item.get("license_url"),
        "source": item.get("source_url"), "kind": item.get("kind"),
        "disclosure": disclosure,
        "test_only": bool(item.get("test_only")),
        "caption": v.get("caption"), "archive_caption": v.get("caption"), "tier": v.get("tier"),
    }


def team_photo(con, league: str, teams, slot: str, now: Optional[dt.datetime] = None,
               media: Optional[Path] = None) -> Optional[Dict[str, Any]]:
    """For a story about a game, not a player: the best real photo of an active player on one of
    these teams, first team first at equal tier. The caption names him, so nobody has to guess who
    is shown. None when neither team has one; the page then draws its team graphic."""
    if not con.execute("SELECT 1 FROM sqlite_master WHERE name='athlete_images'").fetchone():
        return None
    found = []
    for order, team in enumerate(t for t in teams if t):
        for (pid,) in con.execute("""SELECT DISTINCT i.player_id FROM athlete_images i JOIN players p
                ON p.id = CAST(i.player_id AS INTEGER) AND p.league = i.league
                WHERE i.league=? AND i.team=? AND i.status='usable' AND i.kind='photo'
                AND p.team = i.team AND COALESCE(p.active, 1) = 1""", (league, team)):
            res = lookup(con, {"league": league, "player": pid, "team": team, "opponent": "*", "slot": slot},
                         now=now, media=media, kinds=REAL_PHOTOS, read_only=True)
            if res["usable"]:
                found.append(((_rank(res["item"], "*")[1], order, int(pid)), res))
    if not found:
        return None
    res = min(found, key=lambda f: f[0])[1]
    image, name = image_for(res, slot), res["item"].get("player")
    image["caption"] = image["archive_caption"] = " · ".join(x for x in (name, image.get("caption")) if x)
    return image


def enqueue(con, job: Dict[str, Any], now: Optional[dt.datetime] = None) -> None:
    """Queue a job for the background pipeline, or raise the priority of the one queued.
    Opponent-neutral first: a generic image serves every game this season."""
    init(con)
    t = _now(now).isoformat()
    con.execute(
        """INSERT INTO image_jobs(league, player_id, player, team, team_name, opponent, priority,
                                  status, created_at, updated_at)
           VALUES (?,?,?,?,?,?,?, 'queued', ?, ?)
           ON CONFLICT(league, player_id, team, opponent) DO UPDATE SET
             priority = MIN(priority, excluded.priority),
             player = COALESCE(image_jobs.player, excluded.player),
             team_name = COALESCE(image_jobs.team_name, excluded.team_name),
             updated_at = excluded.updated_at""",
        (job["league"], str(job["player_id"]), job.get("player"), job["team"], job.get("team_name"),
         job.get("opponent") or "*", int(job.get("priority") or 5), t, t))
    con.commit()


def log_lookup(con, request: Dict[str, str], result: Dict[str, Any], now: dt.datetime) -> None:
    try:
        con.execute("INSERT INTO editorial_image_lookups VALUES (?,?,?,?,?,?,?,?,0)",
                    (now.isoformat(), request["league"], str(request["player"]), request["team"],
                     request["opponent"], request["slot"], result["action"], result["selected"]))
        con.commit()
    except sqlite3.Error:
        log.exception("could not record editorial image lookup")


# Bound outstanding work during an ingest. Never pass the request connection
# across threads or let one busy database spawn a writer per slot.
_photo_writer = ThreadPoolExecutor(max_workers=1, thread_name_prefix="home-photos")
_photo_slots = BoundedSemaphore(256)


def _record_free(con, request, result, now):
    if not result["usable"]:
        import athlete_photo_worker
        athlete_photo_worker.try_enqueue(con, {
            "league": request["league"], "player_id": request["player"], "team": request["team"],
            "player": request.get("name"), "priority": request.get("priority") or 5,
            "reason": f"{request.get('slot')} slot miss"})
    log_lookup(con, request, result, now)


def _write_free(path, request, result, now):
    try:
        # mode=rw prevents recreating a database removed during deployment.
        with closing(sqlite3.connect(Path(path).as_uri() + "?mode=rw", uri=True, timeout=30)) as db:
            if not db.execute("SELECT 1 FROM sqlite_master WHERE name='editorial_image_lookups'").fetchone():
                init(db)
            _record_free(db, request, result, now)
    except Exception:
        log.exception("free photo write failed for %s/%s", request["league"], request["player"])
    finally:
        _photo_slots.release()


def _defer_free(con, request, result, now):
    path = next((row[2] for row in con.execute("PRAGMA database_list") if row[1] == "main"), None)
    if not path:  # In-memory databases cannot be reopened by the worker.
        init(con)
        _record_free(con, request, result, now)
    elif _photo_slots.acquire(blocking=False):
        try:
            _photo_writer.submit(_write_free, path, dict(request), dict(result), now)
        except RuntimeError:
            _photo_slots.release()
            log.exception("free photo writer unavailable")
    else:
        log.error("free photo queue full for %s/%s", request["league"], request["player"])


def resolve(con, request: Dict[str, str], now: Optional[dt.datetime] = None,
            kinds: Optional[tuple] = None, queue: str = "paid") -> Dict[str, Any]:
    """Serve a usable asset, or queue the athlete (opponent-neutral) and serve nothing. queue
    "free" puts a miss on the free photo queue (athlete_photo_worker.py), which never spends;
    "paid" keeps the original behaviour (editorial_pipeline.py's image_jobs)."""
    now = _now(now)
    result = lookup(con, request, now=now, kinds=kinds, read_only=queue == "free")
    if queue == "free":
        _defer_free(con, request, result, now)
    elif not result["usable"]:
        try:
            enqueue(con, {"league": request["league"], "player_id": request["player"],
                          "player": request.get("name"), "team": request["team"],
                          "team_name": request.get("team_name"), "opponent": "*",
                          "priority": request.get("priority") or 5}, now)
        except sqlite3.Error as exc:
            log.error("could not queue an image job: %s", exc)
    if queue != "free":
        log_lookup(con, request, result, now)
    return {"request": {k: request.get(k) for k in KEYS}, "action": result["action"],
            "selected": result["selected"], "image": image_for(result, request["slot"])}


def library_status(con, media: Optional[Path] = None) -> Dict[str, Any]:
    """For /api/health: is the media folder there, how many assets by status, how many usable
    assets lost their file, and the queue. ok is False when the folder is missing or a usable
    asset's file is gone."""
    media = Path(MEDIA if media is None else media)
    out: Dict[str, Any] = {"ok": False, "media": str(media), "assets": {}, "missing_files": [],
                           "jobs": {}, "error": None}
    if not media.is_dir():
        out["error"] = f"media folder missing at {media}"
        log.error("editorial media folder missing at %s", media)
        return out
    try:
        init(con)
        out["assets"] = dict(con.execute("SELECT status, COUNT(*) FROM athlete_images GROUP BY status").fetchall())
        out["jobs"] = dict(con.execute("SELECT status, COUNT(*) FROM image_jobs GROUP BY status").fetchall())
        usable = con.execute("SELECT id, file FROM athlete_images WHERE status='usable'").fetchall()
    except sqlite3.Error as exc:
        out["error"] = f"library tables unreadable: {exc}"
        return out
    out["missing_files"] = [i for i, f in usable if not (f and safe_file(f) and (media / f).is_file())]
    if out["missing_files"]:
        out["error"] = f"{len(out['missing_files'])} usable image file(s) missing from {media}"
    out["ok"] = not out["error"]
    return out


# ------------------------------------------------------------------- focal points

def focal_for(slot_box, image_size, point) -> Dict[str, float]:
    """object-position percentages that put `point` (fractions of the image, e.g. the face)
    centered across and a third of the way down the card, as far as the image allows. Pure
    arithmetic, shared by the pipeline and its tests."""
    (bw, bh), (iw, ih), (px, py) = slot_box, image_size, point
    scale = max(bw / iw, bh / ih)
    w, h = iw * scale, ih * scale

    def axis(full, box, p, want):
        if full - box < 1:
            return 50.0
        left = p * full - want * box
        return round(min(1.0, max(0.0, left / (full - box))) * 100, 1)
    return {"x": axis(w, bw, px, 0.5), "y": axis(h, bh, py, 0.3)}


def main(argv: List[str]) -> int:
    """python backend/editorial_images.py LEAGUE PLAYER TEAM OPPONENT SLOT [--db PATH]"""
    db = argv[argv.index("--db") + 1] if "--db" in argv else None
    args = [a for a in argv if not a.startswith("--") and a != db]
    if len(args) != 5:
        print(main.__doc__)
        return 2
    if db:
        con = sqlite3.connect(db)
    else:
        import _core
        con = _core._db()
    request = dict(zip(KEYS, args))
    out = resolve(con, request)
    row = con.execute("SELECT COUNT(*), COALESCE(SUM(generated), 0) FROM editorial_image_lookups "
                      "WHERE league=? AND player=? AND slot=?",
                      (request["league"], request["player"], request["slot"])).fetchone()
    out["log"] = {"lookups_for_this_key": row[0], "generated": row[1]}
    print(json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
