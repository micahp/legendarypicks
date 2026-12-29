"""The free recap photo worker: finds, checks and stores photos for NFL recap stories at no cost.

Contract: docs/specifications/NFL-RECAP-PHOTO-FALLBACKS.md. This path never calls OpenRouter, a
vision model, an image editor or a generator, and never touches the paid queue (image_jobs) or
editorial_pipeline.resolve/process. Its transport has no way to make a model call. It runs in
the background after finals (ops/systemd/legendarypicks-recap-photos.*); page reads only read.

For each NFL final it derives the same subjects the readers use (game_story_feed.recap_story for
News and Home, nfl_recap.hero_story for the game page), then:
  1 inventories what the library already holds for that athlete (rights rechecked; a generated
    image can never win, and an illustration, portrait or practice shot never stops the search);
  2 searches Wikimedia Commons: the athlete's categories and subcategories and file search, each
    paged to the end through continuation, with name variants, team, season, college and the
    game's own gallery; descriptions, captions, categories and structured "depicts" are read;
    cursors are saved, so an interrupted or throttled search resumes where it stopped;
  3 gates every file: rights (recap_photos.license_gate), identity and event (recap_photos.classify),
    and crops at each card size (decode, resolution, sharpness, subject inside the crop and clear
    of the headline, headline contrast);
  4 publishes eligible files atomically to the media folder (recap-nfl-<hash>.jpg) before their metadata.

  python backend/recap_photo_worker.py run --days 2
  python backend/recap_photo_worker.py backfill --since 2026-12-27 --until 2026-12-27
  python backend/recap_photo_worker.py ledger --date 2026-12-27 --out /tmp/ledger
  python backend/recap_photo_worker.py freeze --date 2026-12-27 --out /tmp/freeze
  python backend/recap_photo_worker.py status
Add --record DIR to save every source response, or --replay DIR to run on saved responses only.
"""
from __future__ import annotations

import card_image_audit
import argparse
import base64
import datetime as dt
import hashlib
import html
import io
import json
import logging
import os
import re
import sqlite3
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

import editorial_images as lib
import recap_photos as rp

LOG = logging.getLogger("recap_photo_worker")
COMMONS = "https://commons.wikimedia.org/w/api.php"
WIKIDATA = "https://www.wikidata.org/w/api.php"
# Wikimedia's user-agent policy asks for a contact address. Without one it answers 429 at a very low rate.
UA = "LegendaryPicks-recap-photos/1.0 (https://legendarypicks.xyz; free sports photo library)"
PAGE = 50              # Commons' per-request maximum for anonymous clients
MAX_PAGES = 20         # per query per run; more is saved as a cursor and resumed next run
CATEGORY_DEPTH = 3
FOOTBALL_PLAYER = "Q19204627"
AMERICAN_FOOTBALL = "Q41323"
HUMAN = "Q5"


class Refused(RuntimeError):
    """A source answered with an error or a throttle: the search is incomplete, not empty."""


# ------------------------------------------------------------------------------ transport

class FreeTransport:
    """GET only. There is deliberately no chat() or POST here: a paid call cannot be made."""

    def __init__(self, record: Optional[Path] = None, replay: Optional[Path] = None, pause: float = 0.5):
        self.record, self.replay, self.pause = record, replay, pause
        self.requests = 0

    def _key(self, url: str) -> str:
        return hashlib.sha256(url.encode()).hexdigest()[:24]

    def _fetch(self, url: str, binary: bool):
        if self.replay:
            path = self.replay / (self._key(url) + (".bin" if binary else ".json"))
            if not path.is_file():
                raise Refused(f"no saved response for {url}")
            return path.read_bytes() if binary else json.loads(path.read_text())
        delay = 2.0
        for attempt in range(4):
            try:
                time.sleep(self.pause)
                self.requests += 1
                req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Encoding": "identity"})
                with urllib.request.urlopen(req, timeout=60) as r:
                    data = r.read()
                break
            except urllib.error.HTTPError as exc:
                if exc.code in (429, 500, 502, 503, 504) and attempt < 3:
                    time.sleep(float(exc.headers.get("Retry-After") or delay))
                    delay *= 2
                    continue
                raise Refused(f"HTTP {exc.code} for {url}") from exc
            except (urllib.error.URLError, TimeoutError) as exc:
                if attempt < 3:
                    time.sleep(delay)
                    delay *= 2
                    continue
                raise Refused(f"{type(exc).__name__} for {url}") from exc
        if self.record:
            self.record.mkdir(parents=True, exist_ok=True)
            (self.record / (self._key(url) + (".bin" if binary else ".json"))).write_bytes(data)
            with open(self.record / "index.tsv", "a") as fh:
                fh.write(f"{self._key(url)}\t{url}\n")
        return data if binary else json.loads(data)

    def get_json(self, url: str) -> Any:
        return self._fetch(url, False)

    def get_bytes(self, url: str) -> bytes:
        return self._fetch(url, True)


# "maxlag" means the site's copies are a few seconds behind: wait and ask again, as Wikimedia asks.
LAG_WAITS = (5, 10, 20, 40)


def api(t: FreeTransport, base: str, params: Dict[str, Any]) -> Dict[str, Any]:
    params = {"format": "json", "formatversion": "2", "maxlag": "5", **params}
    url = f"{base}?{urllib.parse.urlencode(params)}"
    for wait in LAG_WAITS + (None,):
        reply = t.get_json(url)
        error = reply.get("error") or {}
        if error.get("code") == "maxlag" and error.get("type") == "wikibase-queryservice":
            # Only Wikidata's query service is behind. That slows editors down; page reads like
            # ours do not use it.
            reply = t.get_json(f"{base}?{urllib.parse.urlencode({k: v for k, v in params.items() if k != 'maxlag'})}")
            error = reply.get("error") or {}
        code = error.get("code")
        if code != "maxlag" or wait is None:
            break
        time.sleep(wait)
    if code:
        raise Refused(f"{base.split('/')[2]} refused: {code}")
    return reply


# Commons switches its text search off for everyone when it is overloaded, while categories and
# file pages still answer. After that reply, searches wait this long instead of asking per player.
SEARCH_BUSY = "cirrussearch-too-busy-error"
SEARCH_PAUSE_SECONDS = 600


def paged(t, con, base, params, subject_key, query_key, list_key, max_pages=MAX_PAGES, league="nfl"):
    """Every page of one list query through `continue`, resuming from a saved cursor. Records
    the state as exhausted, incomplete (stopped at the page cap or a throttle) or failed."""
    row = con.execute("SELECT state, cursor_json FROM recap_photo_searches WHERE league=? AND subject_key=? AND query_key=?",
                      (league, subject_key, query_key)).fetchone()
    cursor = json.loads(row[1]) if row and row[0] == "incomplete" and row[1] else {}
    items, pages, state, error = [], 0, "exhausted", None
    while True:
        try:
            if list_key == "search" and time.monotonic() < getattr(t, "search_closed_until", 0):
                raise Refused(f"not asked: {SEARCH_BUSY} moments ago")
            reply = api(t, base, {**params, **cursor})
        except Refused as exc:
            if list_key == "search" and str(exc).endswith(SEARCH_BUSY):
                t.search_closed_until = time.monotonic() + SEARCH_PAUSE_SECONDS
            state, error = ("failed" if pages == 0 and not cursor else "incomplete"), str(exc)
            break
        found = (reply.get("query") or {}).get(list_key) or []
        items += found
        pages += 1
        cursor = reply.get("continue") or {}
        if not cursor:
            break
        if pages >= max_pages:
            state = "incomplete"
            break
    con.execute("""INSERT INTO recap_photo_searches(league, subject_key, query_key, state, cursor_json, pages, results,
                   error, updated_at) VALUES (?,?,?,?,?,?,?,?,?)
                   ON CONFLICT(league, subject_key, query_key) DO UPDATE SET state=excluded.state,
                   cursor_json=excluded.cursor_json, pages=recap_photo_searches.pages+excluded.pages,
                   results=recap_photo_searches.results+excluded.results, error=excluded.error, updated_at=excluded.updated_at""",
                (league, subject_key, query_key, state, json.dumps(cursor) if state == "incomplete" else None, pages, len(items),
                 error, dt.datetime.now(dt.timezone.utc).isoformat()))
    con.commit()
    card_image_audit.followup(con, league, subject_key, query=query_key, state=state, results=len(items), error=error)
    return items, state


# --------------------------------------------------------------------------- the athlete

# Wikidata occupation and sport items that make a name match an athlete of this league.
SPORT_ITEMS = {
    "nfl": ({FOOTBALL_PLAYER}, {AMERICAN_FOOTBALL}, "American football player"),
    "ncaaf": ({FOOTBALL_PLAYER}, {AMERICAN_FOOTBALL}, "American football player"),
    "nhl": ({"Q11774891"}, {"Q41466"}, "ice hockey player"),
    "nba": ({"Q3665646"}, {"Q5372"}, "basketball player"),
    "ncaab": ({"Q3665646"}, {"Q5372"}, "basketball player"),
    "mlb": ({"Q10871364"}, {"Q5369"}, "baseball player"),
}
# Wikidata properties that hold a publisher's own player id, by the LP players column with that id.
ID_PROPS = {"nba": {"P3685": "espn_id"}, "nfl": {"P3686": "espn_id"}, "mlb": {"P3541": "mlbam_id", "P3571": "espn_id"},
            "nhl": {"P3522": "nhl_id", "P3687": "espn_id"}}


def publisher_ids(con, lp_id, league: str) -> Dict[str, str]:
    """{Wikidata property: this player's id} for every publisher id LP holds for him."""
    out = {}
    for prop, column in ID_PROPS.get(league, {}).items():
        try:
            row = con.execute(f"SELECT {column} FROM players WHERE id=? AND league=?", (int(lp_id), league)).fetchone()
        except (sqlite3.Error, TypeError, ValueError):
            continue
        if row and row[0]:
            out[prop] = str(row[0])
    return out


def resolve_athlete(t, name: str, team_name: Optional[str], league: str = "nfl",
                    ids: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    """The athlete's Wikidata item (a player of this sport with this exact name), his Commons
    categories and colleges. Two players who share a name are told apart only by a publisher id
    (ids, from publisher_ids), and an item that carries another player's id is never his.
    Ambiguous or missing: qid None, and only category evidence counts."""
    out = {"name": name, "qid": None, "categories": [], "colleges": [], "images": [], "identity": None}
    if not name:
        out["identity"] = "no name for this player in LP"
        return out
    try:
        hits = api(t, WIKIDATA, {"action": "wbsearchentities", "search": name, "language": "en",
                                 "type": "item", "limit": 10}).get("search") or []
        qids = [h["id"] for h in hits]
        if not qids:
            out["identity"] = "no Wikidata item with this name"
            return out
        ents = api(t, WIKIDATA, {"action": "wbgetentities", "ids": "|".join(qids),
                                 "props": "claims|labels|aliases|sitelinks", "languages": "en|mul",
                                 "sitefilter": "commonswiki"}).get("entities") or {}
    except Refused as exc:
        out["identity"] = f"Wikidata unavailable: {exc}"
        return out
    want = {rp.fold(v) for v in rp.name_variants(name)}
    occupations, sport_items, kind = SPORT_ITEMS.get(league, SPORT_ITEMS["nfl"])

    def values(e, prop):
        return [((c.get("mainsnak") or {}).get("datavalue") or {}).get("value") for c in (e.get("claims") or {}).get(prop, [])]

    matches = []
    for qid, e in ents.items():
        # "mul" is Wikidata's name for every language; many athletes have no separate English label.
        labels = [((e.get("labels") or {}).get(lang) or {}).get("value", "") for lang in ("en", "mul")] + \
                 [a.get("value", "") for lang in ("en", "mul") for a in ((e.get("aliases") or {}).get(lang) or [])]
        if not any(rp.fold(lbl) in want for lbl in labels if lbl):
            continue
        jobs = {(v or {}).get("id") for v in values(e, "P106") if isinstance(v, dict)}
        sports = {(v or {}).get("id") for v in values(e, "P641") if isinstance(v, dict)}
        if jobs & occupations or sports & sport_items:
            matches.append((qid, e))
    def agrees(e):
        """True: an id is the same. False: only different ids. None: no id to compare."""
        checks = [str(ours) in map(str, theirs) for prop, ours in (ids or {}).items() if (theirs := values(e, prop))]
        return None if not checks else any(checks)

    proven = [m for m in matches if agrees(m[1])]
    others = [m for m in matches if agrees(m[1]) is False]
    if len(proven) == 1:
        matches = proven
    elif others and not proven:
        matches = [m for m in matches if m not in others]
        if len(matches) == 1:
            # The namesake was ruled out, but nothing shows that the one left over is this player.
            matches = []
    if len(matches) != 1:
        out["identity"] = f"no {kind} item with this name" if not matches else \
            f"{len(matches)} {kind}s share this name"
        return out
    qid, e = matches[0]
    out["qid"] = qid
    # Wikidata's direct image claim is a discovery lead, never a rights or identity exemption.
    out["images"] = [f"File:{v}" for v in values(e, "P18") if isinstance(v, str) and v]
    out["categories"] = [f"Category:{v}" for v in values(e, "P373") if isinstance(v, str)]
    linked = ((e.get("sitelinks") or {}).get("commonswiki") or {}).get("title") or ""
    if linked.startswith("Category:") and linked not in out["categories"]:
        out["categories"].append(linked)
    colleges = [(v or {}).get("id") for v in values(e, "P69") if isinstance(v, dict)]
    if colleges:
        try:
            labs = api(t, WIKIDATA, {"action": "wbgetentities", "ids": "|".join(colleges[:20]), "props": "labels",
                                     "languages": "en|mul"}).get("entities") or {}
            out["colleges"] = [((x.get("labels") or {}).get("en") or (x.get("labels") or {}).get("mul") or {}).get("value")
                               for x in labs.values()]
            out["colleges"] = [c for c in out["colleges"] if c]
        except Refused:
            pass
    out["identity"] = f"{kind} item with his publisher id" if proven else f"one {kind} item"
    return out


# ------------------------------------------------------------------------------ commons

def category_files(t, con, subject_key: str, roots: List[str], tokens: List[str],
                   league: str = "nfl") -> Tuple[List[str], Dict[str, str]]:
    """Files in the athlete's categories and the relevant subcategories, every page."""
    titles, states, seen = [], {}, set()
    frontier = [(c if c.startswith("Category:") else "Category:" + c, 0) for c in roots]
    while frontier:
        cat, depth = frontier.pop(0)
        if cat in seen:
            continue
        seen.add(cat)
        members, state = paged(t, con, COMMONS, {"action": "query", "list": "categorymembers", "cmtitle": cat,
                                                  "cmtype": "file|subcat", "cmlimit": PAGE},
                               subject_key, f"cat:{cat}", "categorymembers", league=league)
        states[f"cat:{cat}"] = state
        for m in members:
            if m.get("ns") == 14:
                if depth + 1 <= CATEGORY_DEPTH and any(tok in rp.fold(m["title"]) for tok in tokens):
                    frontier.append((m["title"], depth + 1))
            elif m.get("ns") == 6:
                titles.append(m["title"])
    return titles, states


def own_categories(athlete: Dict[str, Any], states: Dict[str, str]) -> List[str]:
    """His Wikidata-linked categories plus the walked ones named for one of them, such as "Josh
    Allen in 2021" under "Josh Allen". Another namesake's "Josh Allen (baseball)" is not his."""
    own = list(athlete["categories"])
    for cat in (k[4:] for k in states if k.startswith("cat:")):
        if any(cat.startswith(c + " in ") or cat.startswith(c + " by ") for c in athlete["categories"]) and cat not in own:
            own.append(cat)
    return own


def search_files(t, con, subject_key: str, queries: List[str], league: str = "nfl") -> Tuple[List[str], Dict[str, str]]:
    titles, states = [], {}
    for q in dict.fromkeys(queries):
        hits, state = paged(t, con, COMMONS, {"action": "query", "list": "search", "srnamespace": 6,
                                               "srsearch": f"{q} filetype:bitmap", "srlimit": PAGE, "srwhat": "text"},
                            subject_key, f"search:{q}", "search", league=league)
        states[f"search:{q}"] = state
        titles += [h["title"] for h in hits]
    return titles, states


def file_metadata(t, titles: List[str]) -> Tuple[List[Dict[str, Any]], List[str]]:
    """License metadata, a 1600 px rendition, captions, categories and structured "depicts" for each
    file, 50 at a time. Returns (files, titles that could not be read fully). A file whose
    structured data could not be read is listed as unreadable and still returned with depicts None."""
    files, missed = [], []
    titles = list(dict.fromkeys(titles))
    for i in range(0, len(titles), PAGE):
        chunk = titles[i:i + PAGE]
        params = {"action": "query", "prop": "imageinfo|categories", "iiprop": "url|size|sha1|extmetadata|mime",
                  "iiurlwidth": 1600, "clshow": "!hidden", "cllimit": "max", "titles": "|".join(chunk)}
        pages: Dict[int, Dict[str, Any]] = {}
        cont: Dict[str, Any] = {}
        try:
            while True:
                reply = api(t, COMMONS, {**params, **cont})
                for p in (reply.get("query") or {}).get("pages") or []:
                    have = pages.setdefault(p.get("pageid") or p["title"], {**p, "categories": []})
                    have["categories"] += [c["title"] for c in p.get("categories") or []]
                    if p.get("imageinfo") and not have.get("imageinfo"):
                        have["imageinfo"] = p["imageinfo"]
                cont = reply.get("continue") or {}
                if not cont:
                    break
        except Refused:
            missed += chunk
            continue
        ids = [f"M{pid}" for pid in pages if isinstance(pid, int)]
        depicts: Optional[Dict[str, List[str]]] = {}
        captions: Dict[str, str] = {}
        if ids:
            try:
                ents = api(t, COMMONS, {"action": "wbgetentities", "ids": "|".join(ids)}).get("entities") or {}
                for mid, ent in ents.items():
                    st = ent.get("statements") or {}
                    depicts[mid] = [(((c.get("mainsnak") or {}).get("datavalue") or {}).get("value") or {}).get("id")
                                    for c in st.get("P180", [])]
                    captions[mid] = ((ent.get("labels") or {}).get("en") or {}).get("value") or ""
            except Refused:
                depicts = None
                missed += [p["title"] for p in pages.values()]
        for pid, p in pages.items():
            info = (p.get("imageinfo") or [{}])[0]
            if not info or not str(info.get("mime", "")).startswith("image/") or p.get("missing"):
                continue
            meta = {k: (v or {}).get("value") for k, v in (info.get("extmetadata") or {}).items()}
            mid = f"M{pid}"
            files.append({"source_id": f"commons:{pid}", "title": p["title"], "page": info.get("descriptionurl"),
                          "url": info.get("thumburl") or info.get("url"), "width": info.get("thumbwidth") or info.get("width"),
                          "height": info.get("thumbheight") or info.get("height"), "sha1": info.get("sha1"),
                          "meta": meta, "categories": p.get("categories") or [],
                          "description": " ".join(x for x in (rp._plain(meta.get("ImageDescription")), captions.get(mid, "")) if x)[:1200],
                          "date": rp._plain(meta.get("DateTimeOriginal"))[:40],
                          "depicts": None if depicts is None else [d for d in depicts.get(mid, []) if d]})
    return files, missed


def humans(t, qids: Iterable[str]) -> Optional[set]:
    """Which of these Wikidata items are people (P31 = Q5), or None when any lookup failed:
    an unknown answer never counts as "nobody else is in the photo"."""
    qids = sorted(set(q for q in qids if q))
    out = set()
    for i in range(0, len(qids), PAGE):
        try:
            ents = api(t, WIKIDATA, {"action": "wbgetentities", "ids": "|".join(qids[i:i + PAGE]), "props": "claims"}).get("entities") or {}
        except Refused:
            return None
        for qid, e in ents.items():
            kinds = {(((c.get("mainsnak") or {}).get("datavalue") or {}).get("value") or {}).get("id")
                     for c in (e.get("claims") or {}).get("P31", [])}
            if HUMAN in kinds:
                out.add(qid)
    return out


# --------------------------------------------------------------------------------- crops

def _pil():
    from PIL import Image, ImageFilter, ImageStat
    return Image, ImageFilter, ImageStat


def subject_box(im) -> Tuple[List[float], str]:
    """Where the subject is, as fractions [x0, y0, x1, y1]: the tightest box holding the middle 70%
    of edge energy on a small grayscale copy. Local processing only; no model."""
    Image, ImageFilter, _ = _pil()
    g = im.convert("L")
    g.thumbnail((256, 256))
    e = g.filter(ImageFilter.FIND_EDGES)
    w, h = e.size
    # Column and row means of the edge map, by box-resizing to one row and one column.
    colimg, rowimg = e.resize((w, 1), Image.BOX), e.resize((1, h), Image.BOX)
    cols = [colimg.getpixel((x, 0)) for x in range(w)]
    rows = [rowimg.getpixel((0, y)) for y in range(h)]
    def span(v):
        total = sum(v) or 1
        acc, lo, hi = 0.0, 0, len(v) - 1
        for i, a in enumerate(v):
            acc += a
            if acc >= 0.15 * total:
                lo = i
                break
        acc = 0.0
        for i in range(len(v) - 1, -1, -1):
            acc += v[i]
            if acc >= 0.15 * total:
                hi = i
                break
        return lo / len(v), (hi + 1) / len(v)
    x0, x1 = span(cols)
    y0, y1 = span(rows)
    return [round(x0, 3), round(y0, 3), round(x1, 3), round(y1, 3)], "local edge energy"


def crop_checks(data: bytes, prior: Optional[Dict[str, Any]] = None) -> Dict[str, Dict[str, Any]]:
    """Each card size in editorial_images.SLOT_BOXES judged on the crop the card actually shows.
    A saved earlier vision result for this exact file (face point and subject box) is used when
    there is one; otherwise the subject box comes from local edge energy and the head is taken as
    the top fifth of that box. A slot fails when the image is too small, the crop is soft, the
    subject leaves the crop, the head sits under the headline, or white type would be unreadable."""
    import editorial_pipeline as ep
    Image, ImageFilter, ImageStat = _pil()
    try:
        im = Image.open(io.BytesIO(data))
        im.load()
        im = im.convert("RGB")
    except Exception as exc:
        return {s: {"ok": False, "reason": f"does not decode: {type(exc).__name__}"} for s in rp.SLOTS}
    W, H = im.size
    if prior and prior.get("subject_box") and prior.get("face_point"):
        box, face, method = prior["subject_box"], prior["face_point"], "saved vision evidence for this file"
    else:
        box, method = subject_box(im)
        face = [(box[0] + box[2]) / 2, box[1] + (box[3] - box[1]) * 0.2]
    out = {}
    for slot, boxes in lib.SLOT_BOXES.items():
        verdict = {"ok": True, "reason": None, "method": method, "cropped": True}
        worst_share = 1.0
        for (bw, bh) in boxes:
            focal = lib.focal_for((bw, bh), (W, H), face)
            scale = max(bw / W, bh / H)
            if scale > 2 / 3:  # the card would show fewer than 1.5 source pixels per CSS pixel
                verdict.update(ok=False, reason=f"too small for {bw}x{bh} at 1.5x ({W}x{H})")
                break
            sw, sh = bw / scale / W, bh / scale / H            # crop size as fractions of the image
            left = (1 - sw) * focal["x"] / 100
            top = (1 - sh) * focal["y"] / 100
            inside_x = max(0.0, min(box[2], left + sw) - max(box[0], left))
            inside_y = max(0.0, min(box[3], top + sh) - max(box[1], top))
            area = max(1e-6, (box[2] - box[0]) * (box[3] - box[1]))
            share = inside_x * inside_y / area
            worst_share = min(worst_share, share)
            head_y = (face[1] - top) / sh
            head_x = (face[0] - left) / sw
            if not (0.02 <= head_x <= 0.98 and 0.0 <= head_y <= 1.0):
                verdict.update(ok=False, reason=f"head or helmet outside the {bw}x{bh} crop")
                break
            if slot != "story" and head_y > 0.55:
                verdict.update(ok=False, reason=f"head or helmet under the headline at {bw}x{bh}")
                break
            if share < 0.6:
                verdict.update(ok=False, reason=f"only {share:.0%} of the subject inside the {bw}x{bh} crop")
                break
            crop = im.crop((int(left * W), int(top * H), int((left + sw) * W), int((top + sh) * H))).convert("L")
            crop.thumbnail((512, 512))
            sharp = ImageStat.Stat(crop.filter(ImageFilter.FIND_EDGES)).var[0]
            verdict["sharpness"] = round(min(verdict.get("sharpness", sharp), sharp), 1)
            if sharp < 120:
                verdict.update(ok=False, reason=f"soft at {bw}x{bh} (edge variance {sharp:.0f})")
                break
            verdict["focal"] = focal
        if verdict["ok"] and slot != "story":
            comps = ep.card_composites(data, {slot: verdict["focal"]}, "Justice Hill runs for 102 yards as Ravens beat Browns 23–20")
            contrast = min(ep.headline_contrast(v, slot) for k, v in comps.items() if k.startswith(slot))
            verdict["contrast"] = contrast
            if contrast < 4.5:
                verdict.update(ok=False, reason=f"headline contrast {contrast} below 4.5")
        verdict["subject_share"] = round(worst_share, 3)
        out[slot] = verdict
    return out


# --------------------------------------------------------------------------------- store

def _publish(media: Path, data: bytes, league: str = "nfl") -> Tuple[str, str, Tuple[int, int]]:
    """Write the file atomically (temp name, then rename) before any metadata points at it. Files
    are named recap-nfl-<hash>.jpg in the media folder, served at /api/editorial/, and never
    referenced by athlete_images, so preview lookups cannot pick them up."""
    Image, _, _ = _pil()
    im = Image.open(io.BytesIO(data)).convert("RGB")
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=90)
    raw = buf.getvalue()
    sha = hashlib.sha256(raw).hexdigest()
    media.mkdir(parents=True, exist_ok=True)
    name = f"recap-{league}-{sha[:16]}.jpg"
    final = media / name
    if not final.is_file():
        tmp = media / f".recap-{sha[:16]}.tmp"
        tmp.write_bytes(raw)
        os.replace(tmp, final)
    return name, sha, im.size


def _save(con, subject_key, ev, status, reason, league="nfl"):
    con.execute("""INSERT INTO recap_photo_candidates(league, subject_key, source_id, provider, policy_version, status,
                   reason, sha1, file, evidence_json, evidence_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)
                   ON CONFLICT(league, subject_key, source_id) DO UPDATE SET provider=excluded.provider,
                   policy_version=excluded.policy_version, status=excluded.status, reason=excluded.reason,
                   sha1=excluded.sha1, file=excluded.file, evidence_json=excluded.evidence_json, evidence_at=excluded.evidence_at""",
                (league, subject_key, ev["source_id"], ev.get("provider", "commons"), rp.POLICY, status, reason, ev.get("sha1"),
                 ev.get("file"), json.dumps(ev, default=str), ev["evidence_at"]))
    con.commit()  # never hold the write lock through the next download: live picks share this database
    if status == "rejected":
        card_image_audit.followup(con, league, subject_key, source=ev.get("source_id"), reason=reason, team=ev.get("team"))


def prior_evidence(con, lp_id: Optional[str], sha1: Optional[str]) -> Optional[Dict[str, Any]]:
    """A face point and subject box the paid pipeline already recorded for this exact file, if any."""
    if not sha1:
        return None
    try:
        row = con.execute("SELECT evaluation_json FROM image_references WHERE sha1=? AND evaluation_json IS NOT NULL "
                          "ORDER BY id DESC LIMIT 1", (sha1,)).fetchone()
    except sqlite3.Error:
        return None
    if not row:
        return None
    try:
        verdict = (json.loads(row[0]) or {}).get("verdict") or {}
    except ValueError:
        return None
    if verdict.get("face_point") and verdict.get("subject_box"):
        return {"face_point": verdict["face_point"], "subject_box": verdict["subject_box"]}
    return None


def inventory(con, lp_id: str, league: str = "nfl") -> Tuple[List[str], List[Dict[str, Any]]]:
    """What the library already holds for this athlete: Commons titles to recheck, and generated
    images recorded as ineligible so they can never suppress a search or win a tier."""
    titles, generated = [], []
    try:
        rows = con.execute("SELECT id, kind, treatment_level, source_url, source_title FROM athlete_images "
                           "WHERE league=? AND player_id=?", (league, str(lp_id))).fetchall()
        refs = con.execute("SELECT source_title FROM image_references WHERE league=? AND player_id=?",
                           (league, str(lp_id))).fetchall()
    except sqlite3.Error:
        return [], []
    for aid, kind, level, url, title in rows:
        if kind in ("illustration", "edit", "card_art") or (level or 0) >= 3:
            generated.append({"source_id": f"library:{aid}", "title": title, "generated": True, "kind": kind})
        elif title and title.startswith("File:"):
            titles.append(title)
    titles += [r[0] for r in refs if r[0] and r[0].startswith("File:")]
    return list(dict.fromkeys(titles)), generated


def evaluate(con, t, media: Path, subject_key: str, athlete: Optional[Dict[str, Any]], files: List[Dict[str, Any]],
             lp_id: Optional[str] = None, league: str = "nfl") -> Dict[str, int]:
    """Gate every file and store the verdict. A file that cannot be fetched keeps its last stored
    verdict, so an outage never removes a valid photo."""
    counts = {"eligible": 0, "rejected": 0, "kept": 0, "unchecked": 0}
    qid = (athlete or {}).get("qid")
    others = {d for f in files for d in (f.get("depicts") or []) if d != qid}
    known = humans(t, others) if others else set()
    if athlete is not None:
        athlete = {**athlete, "humans": known}
    now = dt.datetime.now(dt.timezone.utc).isoformat()
    for f in files:
        lic = rp.license_gate(f["meta"])
        if f.get("depicts") is None:  # structured data unreadable: identity cannot be checked this run
            who = {"verified": False, "scene": "unknown", "teams": [], "people": ["(could not check who it depicts)"],
                   "identity_reason": "could not check who it depicts"}
        else:
            who = rp.classify(f, athlete, league=league) if athlete is not None else \
                rp.classify(f, None, humans=known, league=league)
        ev = {k: f.get(k) for k in ("source_id", "title", "page", "url", "width", "height", "sha1", "date", "depicts",
                                    "description", "categories")}
        ev.update(provider="commons", league=league, license=lic, classification=who, evidence_at=now, lp_id=lp_id,
                  subject_kind="player" if athlete is not None else "team",
                  name=(athlete or {}).get("name"), alt=f["title"].replace("File:", "").rsplit(".", 1)[0])
        if not lic["ok"]:
            _save(con, subject_key, ev, "rejected", "rights: " + lic["reason"], league)
            counts["rejected"] += 1
            continue
        if athlete is not None and not who["verified"]:
            _save(con, subject_key, ev, "rejected", "identity: " + (who["identity_reason"] or "not verified"), league)
            counts["rejected"] += 1
            counts["unchecked"] += "could not check" in (who["identity_reason"] or "")
            continue
        if athlete is None and who.get("people"):
            _save(con, subject_key, ev, "rejected", f"team scene: shows {who['people'][0]}", league)
            counts["rejected"] += 1
            counts["unchecked"] += "could not check" in who["people"][0]
            continue
        if who["scene"] == "unknown" and athlete is not None:
            _save(con, subject_key, ev, "rejected", "scene: neither game action nor a clear portrait, practice or warmup", league)
            counts["rejected"] += 1
            continue
        try:
            data = t.get_bytes(f["url"])
        except Refused as exc:
            counts["kept"] += 1
            LOG.warning("could not fetch %s (%s); stored verdict kept", f["title"], exc)
            continue
        ev["crops"] = crop_checks(data, prior_evidence(con, lp_id, f.get("sha1")))
        if not any(c.get("ok") for c in ev["crops"].values()):
            _save(con, subject_key, ev, "rejected", "crop: " + "; ".join(f"{s}: {c.get('reason')}" for s, c in ev["crops"].items()), league)
            counts["rejected"] += 1
            continue
        ev["file"], ev["file_sha256"], size = _publish(media, data, league)
        ev["width"], ev["height"] = size
        _save(con, subject_key, ev, "eligible", None, league)
        counts["eligible"] += 1
    con.commit()
    return counts


# ------------------------------------------------------------------------------ subjects

def finals(con, since: str, until: str) -> List[Dict[str, Any]]:
    """NFL recap cards for finished games between two dates, built by the readers' own feed."""
    import game_story_feed as feed
    out = []
    start = dt.datetime.fromisoformat(since).replace(tzinfo=dt.timezone.utc)
    end = dt.datetime.fromisoformat(until).replace(tzinfo=dt.timezone.utc)
    day = start
    seen = set()
    while day <= end + dt.timedelta(days=1):
        for card in feed.game_story_feed(con, now=day + dt.timedelta(hours=23, minutes=59), league="nfl"):
            if card["kind"] == "recap" and card["id"] not in seen and since <= (rp.event_date(card["start_time"]) or "") <= until:
                seen.add(card["id"])
                out.append(card)
        day += dt.timedelta(days=1)
    return out


def subjects_for(con, card) -> List[Tuple[Dict[str, Any], str]]:
    """The News/Home subject and the game page subject for one recap, as the readers derive them."""
    import game_story_feed as feed
    import nfl_recap
    from nfl_highlights import stored_final
    import story_lead
    found = []
    lead = story_lead.stored_headlines(con, [("nfl", card["game_id"])]).get(("nfl", card["game_id"]))
    card2, game, angle = feed._final(con, card, lead)
    if game:
        story, _ = feed.recap_story(con, card2, game, angle)
        if story["team"]:
            found.append((story, "news"))
    summary = stored_final(con, card["game_id"])
    if summary:
        hero = nfl_recap.hero_story(con, summary)
        if hero:
            found.append((hero[0], "game page"))
    return found


def _team_name(team: str) -> str:
    return rp.nfl_teams().get(team, team)


def work_subject(con, t, media, story, force=False) -> Dict[str, Any]:
    rev = hashlib.sha1(json.dumps({k: story.get(k) for k in ("headline", "team", "opponent", "subject_id", "event_date")},
                                  sort_keys=True).encode()).hexdigest()[:12]
    keys = [rp.team_key(story["team"])] + ([rp.player_key(story["subject_id"])] if story.get("subject_id") else [])
    results = {}
    for key in keys:
        done = con.execute("""SELECT 1 FROM recap_photo_work WHERE league='nfl' AND game_id=? AND subject_key=? AND
                              evidence_rev=? AND policy_version=? AND status='complete'""",
                           (story["game_id"], key, rev, rp.POLICY)).fetchone()
        if done and not force:
            results[key] = {"status": "unchanged"}
            continue
        season = rp.nfl_season(story.get("event_date"))
        if key.startswith("player:"):
            name = story.get("name") or (con.execute("SELECT name FROM players WHERE id=?", (int(story["subject_id"]),)).fetchone() or [None])[0]
            athlete = resolve_athlete(t, name, _team_name(story["team"]), ids=publisher_ids(con, story["subject_id"], "nfl"))
            roots = athlete["categories"] + [f"Category:{v}" for v in rp.name_variants(name)] + \
                [f"Category:{v} (American football)" for v in rp.name_variants(name)]
            surname = rp.fold(rp.SUFFIX.sub("", name)).split()[-1]
            cat_titles, states = category_files(t, con, key, roots, [surname])
            queries = [f'"{v}"' for v in rp.name_variants(name)] + [f'"{name}" "{_team_name(story["team"])}"']
            if season:
                queries += [f'"{name}" {season}', f'"{_team_name(story["team"])}" "{_team_name(story["opponent"])}" {season}']
            queries += [f'"{name}" "{c}"' for c in athlete["colleges"][:3]]
            search_titles, s2 = search_files(t, con, key, queries)
            states.update(s2)
            library_titles, generated = inventory(con, story["subject_id"])
            for g in generated:
                g.update(provider="library", evidence_at=dt.datetime.now(dt.timezone.utc).isoformat(), lp_id=story["subject_id"])
                _save(con, key, g, "rejected", "generated or generatively extended pixels")
            files, missed = file_metadata(t, library_titles + cat_titles + search_titles)
            counts = evaluate(con, t, media, key, athlete, files, story["subject_id"])
            detail = {"athlete": {k: athlete[k] for k in ("qid", "categories", "colleges", "identity")},
                      "searches": states, "files": len(files), "unreadable": len(missed), **counts}
        else:
            team = _team_name(story["team"])
            queries = [f'"{team}" {season}' if season else f'"{team}"']
            if season and story.get("opponent"):
                queries.append(f'"{team}" "{_team_name(story["opponent"])}" {season}')
            search_titles, states = search_files(t, con, key, queries)
            files, missed = file_metadata(t, search_titles)
            counts = evaluate(con, t, media, key, None, files)
            detail = {"searches": states, "files": len(files), "unreadable": len(missed), **counts}
        # Complete only when every search ran to its end, every file was read and downloaded, and
        # every identity lookup answered. Anything else is retried on the next run.
        problems = []
        if any(v != "exhausted" for v in detail["searches"].values()):
            problems.append("search not exhausted")
        if detail["unreadable"]:
            problems.append(f"{detail['unreadable']} files not fully readable")
        if detail.get("kept"):
            problems.append(f"{detail['kept']} downloads failed")
        if detail.get("unchecked"):
            problems.append(f"{detail['unchecked']} files whose people could not be checked")
        if key.startswith("player:") and str(detail["athlete"].get("identity", "")).startswith("Wikidata unavailable"):
            problems.append("Wikidata unavailable")
        detail["problems"] = problems
        complete = not problems
        con.execute("""INSERT OR REPLACE INTO recap_photo_work(league, game_id, subject_key, evidence_rev, policy_version,
                       status, detail_json, done_at) VALUES ('nfl',?,?,?,?,?,?,?)""",
                    (story["game_id"], key, rev, rp.POLICY, "complete" if complete else "incomplete",
                     json.dumps(detail, default=str), dt.datetime.now(dt.timezone.utc).isoformat()))
        con.commit()
        results[key] = {"status": "complete" if complete else "incomplete", **detail}
    return results


def run(con, since: str, until: str, t: Optional[FreeTransport] = None, media: Optional[Path] = None,
        force: bool = False) -> List[Dict[str, Any]]:
    if rp.mode() == "off":
        LOG.info("LP_RECAP_PHOTOS=off; nothing done")
        return []
    rp.init(con)
    lib.init(con)
    media = Path(lib.MEDIA if media is None else media)
    media.mkdir(parents=True, exist_ok=True)
    t = t or FreeTransport()
    out, done = [], set()
    for card in finals(con, since, until):
        for story, route in subjects_for(con, card):
            key = (story["game_id"], story["team"], story.get("subject_id"))
            if key in done:
                out.append({"game_id": story["game_id"], "route": route, "same_subject_as": "news"})
                continue
            done.add(key)
            out.append({"game_id": story["game_id"], "route": route, "story": story,
                        "work": work_subject(con, t, media, story, force)})
    return out


# ------------------------------------------------------------------------------- ledger

def ledger(con, since: str, until: str, media: Optional[Path] = None) -> List[Dict[str, Any]]:
    """Per story and route: the winning tier and source per slot, every candidate considered with
    its reason, the search state, and cost (always $0 on this path)."""
    media = Path(lib.MEDIA if media is None else media)
    rows = []
    for card in finals(con, since, until):
        for story, route in subjects_for(con, card):
            keys = [rp.team_key(story["team"])] + ([rp.player_key(story["subject_id"])] if story.get("subject_id") else [])
            pool = rp.load_candidates(con, "nfl", keys)
            picks = rp.choose_for(story, rp.SLOTS, pool, media)
            rejected = con.execute(f"""SELECT source_id, reason, evidence_json FROM recap_photo_candidates WHERE league='nfl'
                                       AND status='rejected' AND subject_key IN ({','.join('?' * len(keys))})""", keys).fetchall()
            searches = con.execute(f"""SELECT query_key, state, pages, results, error FROM recap_photo_searches WHERE league='nfl'
                                       AND subject_key IN ({','.join('?' * len(keys))})""", keys).fetchall()
            rows.append({
                "game_id": story["game_id"], "route": route, "headline": story.get("headline"), "team": story["team"],
                "opponent": story.get("opponent"), "subject_id": story.get("subject_id"), "name": story.get("name"),
                "picks": {s: {"tier": p["tier"], "winner": p["winner"], "image": p["image"],
                              "considered": p["considered"]} for s, p in picks.items()},
                "rejected": [{"source_id": r[0], "reason": r[1],
                              "page": (json.loads(r[2]) or {}).get("page"),
                              "license": ((json.loads(r[2]) or {}).get("license") or {}).get("name")} for r in rejected],
                "searches": [{"query": s[0], "state": s[1], "pages": s[2], "results": s[3], "error": s[4]} for s in searches],
                "cost_usd": 0.0, "paid_calls": 0,
            })
    return rows


def summary(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Denominators and rates for the holdout report. Graphics are never counted as photo wins."""
    stories = [r for r in rows if r["route"] == "news"]
    n = len(stories)
    tiers = [r["picks"]["story"]["tier"] for r in stories]
    return {"stories": n,
            "real_action": sum(1 for x in tiers if x in (1, 2, 3)),
            "action_this_game": sum(1 for x in tiers if x == 1),
            "other_photo": sum(1 for x in tiers if x in (4, 5)),
            "graphic_only": sum(1 for x in tiers if x == 6),
            "incomplete_searches": sum(1 for r in rows for s in r["searches"] if s["state"] != "exhausted"),
            "paid_calls": 0, "cost_usd": 0.0}


def contact_sheet(rows: List[Dict[str, Any]], media: Path, before: Optional[Path] = None) -> str:
    """A self-contained HTML page: for each story, the before screenshots (if given) beside the
    selected photo per slot or the score graphic, with credit, license, tier and the rejected list."""
    def embed(path: Path) -> str:
        mime = "image/png" if path.suffix == ".png" else "image/jpeg"
        return f"data:{mime};base64,{base64.b64encode(path.read_bytes()).decode()}"
    parts = ["<!doctype html><meta charset=utf-8><title>NFL recap photos: before and after</title>",
             "<style>body{font:14px system-ui;margin:24px;background:#111;color:#eee}section{margin:0 0 40px}"
             "img{max-width:420px;border-radius:8px;display:block}.row{display:flex;gap:16px;flex-wrap:wrap}"
             "td,th{border-bottom:1px solid #333;padding:4px 8px;text-align:left;vertical-align:top}a{color:#8cf}"
             ".g{width:420px;height:200px;border-radius:8px;display:flex;align-items:center;justify-content:center;"
             "font-weight:900;font-size:40px;gap:24px}</style>",
             "<h1>NFL recap photos: before and after</h1>"]
    for r in rows:
        parts.append(f"<section><h2>{html.escape(r['headline'] or '')}</h2><p>{r['route']} · game {r['game_id']} · "
                     f"subject {html.escape(str(r.get('name') or r['team']))} · cost ${r['cost_usd']:.2f}</p><div class=row>")
        if before:
            for shot in sorted(before.glob(f"*{r['game_id']}*")) + sorted(before.glob(f"*{r['team'].lower()}*")):
                parts.append(f"<figure><img src='{embed(shot)}'><figcaption>before: {html.escape(shot.name)}</figcaption></figure>")
        for slot, p in r["picks"].items():
            img = p["image"]
            if img and (media / img["url"].split("/api/editorial/")[-1]).is_file():
                path = media / img["url"].split("/api/editorial/")[-1]
                cap = " · ".join(x for x in (f"tier {p['tier']}", img.get("archive_caption"), img.get("credit"),
                                            img.get("license_name"), img.get("changes")) if x)
                parts.append(f"<figure><img src='{embed(path)}' style='object-fit:cover;object-position:{img['focal']['x']}% "
                             f"{img['focal']['y']}%;aspect-ratio:{ {'hero': '780/420', 'mobile': '358/340', 'story': '340/191'}[slot] }'>"
                             f"<figcaption>after, {slot}: {html.escape(cap)} · <a href='{html.escape(img.get('source') or '')}'>source</a></figcaption></figure>")
            else:
                parts.append(f"<figure><div class=g style='background:#333'>{html.escape(r['team'])} · "
                             f"{html.escape(str(r.get('opponent')))}</div><figcaption>after, {slot}: tier 6 score graphic</figcaption></figure>")
        parts.append("</div><table><tr><th>Rejected source</th><th>Reason</th><th>License</th></tr>")
        for x in r["rejected"][:40]:
            parts.append(f"<tr><td><a href='{html.escape(x['page'] or '')}'>{html.escape(x['source_id'])}</a></td>"
                         f"<td>{html.escape(x['reason'] or '')}</td><td>{html.escape(str(x['license'] or ''))}</td></tr>")
        parts.append("</table><table><tr><th>Search</th><th>State</th><th>Pages</th><th>Results</th></tr>")
        for s in r["searches"]:
            parts.append(f"<tr><td>{html.escape(s['query'])}</td><td>{s['state']}</td><td>{s['pages']}</td><td>{s['results']}</td></tr>")
        parts.append("</table></section>")
    return "\n".join(parts)


# ------------------------------------------------------------------------------- freeze

def freeze(con, date: str, out: Path) -> Dict[str, Any]:
    """Read-only copy of the inputs for one day: stored finals, scoreboard rows, settled prop actuals
    the headlines use, stored leads and the library rows for the subjects."""
    out.mkdir(parents=True, exist_ok=True)
    cards = finals(con, date, date)
    ids = [c["game_id"] for c in cards]
    dump: Dict[str, Any] = {"date": date, "cards": cards, "finals": {}, "scoreboard": {}, "leads": {}, "library": {}}
    from nfl_highlights import stored_final
    import story_lead
    for gid in ids:
        dump["finals"][gid] = stored_final(con, gid)
        dump["scoreboard"][gid] = story_lead.load_game(con, "nfl", gid)
    dump["leads"] = {f"{k[0]}:{k[1]}": v for k, v in story_lead.stored_headlines(con, [("nfl", g) for g in ids]).items()}
    import game_angle
    dump["actuals"] = {gid: game_angle.actuals(con, "nfl", gid) for gid in ids}
    for card in cards:
        for story, route in subjects_for(con, card):
            dump.setdefault("subjects", []).append({"route": route, **story})
            if story.get("subject_id"):
                dump["library"][story["subject_id"]] = lib._rows(con, "SELECT * FROM athlete_images WHERE league='nfl' AND player_id=?",
                                                                 (story["subject_id"],))
    (out / f"freeze-{date}.json").write_text(json.dumps(dump, indent=1, default=str))
    return {"games": len(ids), "subjects": len(dump.get("subjects", [])), "file": str(out / f"freeze-{date}.json")}


# --------------------------------------------------------------------------------- main

def main(argv: List[str]) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--db")
    p.add_argument("--media")
    p.add_argument("--record")
    p.add_argument("--replay")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--days", type=int, default=2)
    r.add_argument("--force", action="store_true")
    b = sub.add_parser("backfill")
    b.add_argument("--since", required=True)
    b.add_argument("--until")
    b.add_argument("--force", action="store_true")
    led = sub.add_parser("ledger")
    led.add_argument("--date", required=True)
    led.add_argument("--until")
    led.add_argument("--out", required=True)
    led.add_argument("--before")
    f = sub.add_parser("freeze")
    f.add_argument("--date", required=True)
    f.add_argument("--out", required=True)
    sub.add_parser("status")
    a = p.parse_args(argv)
    if a.db:
        con = sqlite3.connect(a.db)
    else:
        import _core
        con = _core._db()
    con.row_factory = sqlite3.Row
    rp.init(con)
    media = Path(a.media) if a.media else None
    t = FreeTransport(record=Path(a.record) if a.record else None, replay=Path(a.replay) if a.replay else None)
    if a.cmd in ("run", "backfill"):
        today = dt.datetime.now(dt.timezone.utc).date()
        since = a.since if a.cmd == "backfill" else (today - dt.timedelta(days=a.days)).isoformat()
        until = (a.until if a.cmd == "backfill" else None) or today.isoformat()
        out: Any = {"mode": rp.mode(), "results": run(con, since, until, t, media, a.force),
                    "requests": t.requests, "paid_calls": 0, "cost_usd": 0.0}
    elif a.cmd == "ledger":
        rows = ledger(con, a.date, a.until or a.date, media)
        folder = Path(a.out)
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "ledger.json").write_text(json.dumps({"summary": summary(rows), "stories": rows}, indent=1, default=str))
        (folder / "contact-sheet.html").write_text(contact_sheet(rows, Path(lib.MEDIA if media is None else media),
                                                                 Path(a.before) if a.before else None))
        out = {"summary": summary(rows), "files": [str(folder / "ledger.json"), str(folder / "contact-sheet.html")]}
    elif a.cmd == "freeze":
        out = freeze(con, a.date, Path(a.out))
    else:
        out = {"mode": rp.mode(), "candidates": [dict(r) for r in con.execute(
            "SELECT status, COUNT(*) n FROM recap_photo_candidates GROUP BY status")],
            "searches": [dict(r) for r in con.execute("SELECT state, COUNT(*) n FROM recap_photo_searches GROUP BY state")],
            "work": [dict(r) for r in con.execute("SELECT status, COUNT(*) n FROM recap_photo_work GROUP BY status")]}
    print(json.dumps(out, indent=2, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
