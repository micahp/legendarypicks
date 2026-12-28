"""Library-first editorial images for the homepage (docs/research/editorial-images/README.md).

Order of preference, from the owner's image pipeline of 2026-12-26:
  1 reuse an approved image   2 an original photograph unchanged   3 a crop
  4 extend or replace the background   5 a new scene from authorized references   6 another source

This module serves step 1 only, from a reviewed catalog, and says which step comes next when
nothing is approved. It never generates, downloads or edits an image: no generator is called
during a page request, or anywhere in this module. Every lookup is logged with
generated = 0 so a second request can be shown to reuse the same asset.

The rules are the ones in docs/research/editorial-images/library.mjs, so the offline
prototype and the homepage make the same decision for the same catalog row:

  * the row must match league and player (the string form of Home Edition's player_id, never
    a name), team, and opponent ("*" only for a reviewed opponent-neutral asset);
  * rights must be "cleared" with a source, a credit and a named reviewer; test-only and
    blocked rows are excluded; an expired clearance is not reused;
  * the file must exist and match its sha256; a changed or missing file needs re-review;
  * only a slot verdict of "as-is" is reused. "crop", "background" and "reference-only" name
    the next step; anything else is "review". Missing approval is never permission to generate.

Catalog: data/editorial-images/catalog.json (reviewed metadata, one row per original or
derivative). Files: public/editorial/ (cleared, permitted files, served by the web app as
/editorial/<file>). LP_EDITORIAL_CATALOG and LP_EDITORIAL_MEDIA override both.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import logging
import os
import sqlite3
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parent.parent
CATALOG = Path(os.environ.get("LP_EDITORIAL_CATALOG", ROOT / "data" / "editorial-images" / "catalog.json"))
MEDIA = Path(os.environ.get("LP_EDITORIAL_MEDIA", ROOT / "public" / "editorial"))
URL_PREFIX = os.environ.get("LP_EDITORIAL_URL_PREFIX", "/editorial/")
# Sandbox proof only: render a test-only asset, labeled, to show the layout. Never set in
# production; the edition marks any such image test_only so the page says so.
ALLOW_TEST_ONLY = os.environ.get("LP_EDITORIAL_ALLOW_TEST_ONLY") == "1"

ORDER = ("reuse", "crop", "background", "review", "reference-only")
KEYS = ("league", "player", "team", "opponent", "slot")


log = logging.getLogger("editorial_images")


class CatalogUnavailable(RuntimeError):
    """The catalog file is missing or unreadable. Raised, never swallowed: an empty catalog
    would quietly show team logos in place of every approved photo."""


def load_catalog(path: Optional[Path] = None) -> List[Dict[str, Any]]:
    path = Path(CATALOG if path is None else path)
    try:
        items = json.loads(path.read_text())
    except FileNotFoundError:
        log.error("editorial image catalog missing at %s; no library image can be served", path)
        raise CatalogUnavailable(f"catalog missing at {path}")
    except (OSError, ValueError) as exc:
        log.error("editorial image catalog unreadable at %s: %s", path, exc)
        raise CatalogUnavailable(f"catalog unreadable at {path}: {type(exc).__name__}")
    if not isinstance(items, list):
        log.error("editorial image catalog at %s is not a list", path)
        raise CatalogUnavailable(f"catalog at {path} is not a list")
    return items


def catalog_status(path: Optional[Path] = None, media: Optional[Path] = None) -> Dict[str, Any]:
    """For /api/health: is the catalog there, how many rows, and does every approved row's
    file exist in the media folder? ok is False when the catalog is missing or a cleared
    image's file is absent, so a deployment that cannot serve approved photos says so."""
    path = Path(CATALOG if path is None else path)
    media = Path(MEDIA if media is None else media)
    out: Dict[str, Any] = {"ok": False, "catalog": str(path), "media": str(media),
                           "entries": 0, "cleared": 0, "missing_files": [], "error": None}
    try:
        items = load_catalog(path)
    except CatalogUnavailable as exc:
        out["error"] = str(exc)
        return out
    cleared = [i for i in items if i.get("rights") == "cleared"]
    out["entries"], out["cleared"] = len(items), len(cleared)
    out["missing_files"] = [i.get("id") for i in cleared
                            if not (i.get("file") and (media / i["file"]).is_file())]
    if out["missing_files"]:
        out["error"] = f"{len(out['missing_files'])} cleared image file(s) missing from {media}"
    out["ok"] = not out["error"]
    return out


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _expired(expires: Optional[str], now: dt.datetime) -> bool:
    if not expires:
        return False
    try:
        t = dt.datetime.fromisoformat(str(expires).replace("Z", "+00:00"))
    except ValueError:
        return True  # an unreadable expiry is treated as lapsed
    if t.tzinfo is None:
        t = t.replace(tzinfo=dt.timezone.utc)
    return not t > now


def assess(item: Dict[str, Any], request: Dict[str, str], now: dt.datetime,
           media: Path = MEDIA, allow_test_only: bool = False) -> str:
    fit = (item.get("slots") or {}).get(request["slot"], "review")
    if item.get("team") != request["team"] or (item.get("opponent") != "*" and item.get("opponent") != request["opponent"]):
        return "wrong-context"
    rights = item.get("rights")
    if rights == "test-only" and allow_test_only and fit == "as-is":
        pass  # sandbox proof path, labeled downstream
    elif rights in ("test-only", "blocked") or fit == "reject":
        return "excluded"
    elif rights != "cleared" or not item.get("credit") or not item.get("source") or not item.get("reviewer"):
        return "review"
    if _expired(item.get("expires"), now):
        return "expired"
    if not item.get("file") or not item.get("sha256"):
        return "missing"
    path = media / item["file"]
    if not path.is_file():
        return "missing"
    if sha256_of(path) != item["sha256"]:
        return "changed"
    if fit == "as-is" and item.get("kind") in ("photo", "illustration"):
        return "reuse"
    return fit if fit in ("crop", "background", "reference-only") else "review"


def lookup(request: Dict[str, str], items: Optional[List[Dict[str, Any]]] = None,
           now: Optional[dt.datetime] = None, media: Optional[Path] = None,
           allow_test_only: Optional[bool] = None) -> Dict[str, Any]:
    for key in KEYS:
        if not request.get(key) or request[key] == "*":
            raise ValueError(f"Specify {key}")
    items = load_catalog() if items is None else items
    now = now or dt.datetime.now(dt.timezone.utc)
    allow = ALLOW_TEST_ONLY if allow_test_only is None else allow_test_only
    media = MEDIA if media is None else media
    matches = [{**i, "action": assess(i, request, now, media, allow)} for i in items
               if i.get("league") == request["league"] and str(i.get("player")) == str(request["player"])]
    best = next((m for action in ORDER for m in matches if m["action"] == action), None)
    return {"action": best["action"] if best else "source-photo",
            "usable": bool(best and best["action"] == "reuse"),
            "selected": best["id"] if best else None, "matches": matches}


def image_for(result: Dict[str, Any], slot: str) -> Optional[Dict[str, Any]]:
    """What the page needs for a reusable asset: address, focal point, credit, disclosure."""
    if not result.get("usable"):
        return None
    item = next(m for m in result["matches"] if m["id"] == result["selected"])
    focal = (item.get("focal") or {}).get(slot) or item.get("focal_default") or {"x": 50, "y": 35}
    illustration = item.get("kind") == "illustration"
    return {
        "id": item["id"], "url": URL_PREFIX + item["file"], "focal": focal,
        "width": item.get("width"), "height": item.get("height"),
        "credit": item.get("credit"), "license": item.get("license"),
        "license_url": item.get("license_url"), "source": item.get("source"),
        "kind": item.get("kind"), "changes": item.get("changes"),
        "disclosure": "AI illustration" if illustration else item.get("disclosure"),
        "test_only": item.get("rights") == "test-only",
    }


# --------------------------------------------------------------------------- lookup log

def _ensure_log(con) -> None:
    con.execute("""CREATE TABLE IF NOT EXISTS editorial_image_lookups(
        at TEXT NOT NULL, league TEXT, player TEXT, team TEXT, opponent TEXT, slot TEXT,
        action TEXT, selected TEXT, generated INTEGER NOT NULL DEFAULT 0)""")


def log_lookup(con, request: Dict[str, str], result: Dict[str, Any], now: dt.datetime) -> None:
    """Record a resolution. generated is always 0: nothing here can generate an image."""
    try:
        _ensure_log(con)
        con.execute("INSERT INTO editorial_image_lookups VALUES (?,?,?,?,?,?,?,?,0)",
                    (now.isoformat(), request["league"], str(request["player"]), request["team"],
                     request["opponent"], request["slot"], result["action"], result["selected"]))
        con.commit()
    except sqlite3.Error:
        pass  # logging never blocks the page


def resolve(con, request: Dict[str, str], now: Optional[dt.datetime] = None,
            items: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    now = now or dt.datetime.now(dt.timezone.utc)
    result = lookup(request, items=items, now=now)
    if con is not None:
        log_lookup(con, request, result, now)
    return {"request": request, "action": result["action"], "selected": result["selected"],
            "image": image_for(result, request["slot"])}


def main(argv: List[str]) -> int:
    """python backend/editorial_images.py LEAGUE PLAYER TEAM OPPONENT SLOT [--log DB]"""
    db = argv[argv.index("--log") + 1] if "--log" in argv else None
    args = [a for a in argv if not a.startswith("--") and a != db]
    if len(args) != 5:
        print(main.__doc__)
        return 2
    request = dict(zip(KEYS, args))
    con = None
    if db:
        con = sqlite3.connect(db)
    out = resolve(con, request)
    if con is not None:
        row = con.execute("SELECT COUNT(*), COALESCE(SUM(generated), 0) FROM editorial_image_lookups "
                          "WHERE league=? AND player=? AND slot=?",
                          (request["league"], request["player"], request["slot"])).fetchone()
        out["log"] = {"lookups_for_this_key": row[0], "generated": row[1]}
    print(json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
