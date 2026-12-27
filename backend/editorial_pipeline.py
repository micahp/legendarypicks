"""Automated editorial image pipeline: find, make, check and store athlete images, with nobody
in the loop. It runs in the background (ops/systemd/legendarypicks-editorial-images.*), never
during a page request. Pages read the results through editorial_images.py.

For each queued athlete (table image_jobs, filled by page misses, today's edition and the
player list), the cheapest treatment that passes validation wins:

  0 an existing library asset          (reuse, no work at all)
  1 an eligible photograph unchanged   (focal points only)
  2 a smart crop                       (subject too small in the frame)
  3 background extension               (subject too close to the edge for the wide card)
  4 generative edit                    (right athlete and uniform, unusable surroundings)
  5 a new editorial illustration       (no usable current-team photograph, but an identity
                                        reference exists, e.g. Nesmith as a Celtic in 2021)
  6 the team logo                      (nothing passed within the budget; retried later)

Steps: discover references on Wikimedia Commons; keep only machine-readable Creative Commons
or public-domain grants without NC or ND terms (a source with no readable license is skipped,
never assumed); score each reference with deterministic checks and a vision model; pick the
treatment; validate the result in an independent pass on the actual card crops (desktop lead,
phone lead, story card) with the headline overlay drawn; store the asset with its provenance,
prompt, model, cost and verdict, or record why it was rejected and try the next candidate.

Models run through OpenRouter (OPENROUTER_API_KEY, read from the environment, never stored).
Spending stops at LP_EDITORIAL_RUN_BUDGET_USD per run and LP_EDITORIAL_DAILY_BUDGET_USD per
day, and at LP_EDITORIAL_MAX_GENERATIONS image calls per athlete.

  python backend/editorial_pipeline.py enqueue --league nba --player-id 25160 --team IND \\
      --player "Aaron Nesmith" --team-name "Indiana Pacers" --priority 1
  python backend/editorial_pipeline.py enqueue-edition        # today's lead, discoveries, free cards
  python backend/editorial_pipeline.py enqueue-csv docs/research/editorial-images/players-needing-images.csv --limit 50
  python backend/editorial_pipeline.py work --max-jobs 4 --budget-usd 1.00
  python backend/editorial_pipeline.py report --league nba --player-id 25160
  python backend/editorial_pipeline.py status
"""
from __future__ import annotations

import argparse
import base64
import datetime as dt
import fcntl
import hashlib
import io
import json
import logging
import os
import re
import sqlite3
import sys
import time
import unicodedata
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import editorial_images as lib

log = logging.getLogger("editorial_pipeline")

OPENROUTER = os.environ.get("LP_OPENROUTER_URL", "https://openrouter.ai/api/v1/chat/completions")
IMAGE_MODEL = os.environ.get("LP_EDITORIAL_IMAGE_MODEL", "google/gemini-2.5-flash-image")
VISION_MODEL = os.environ.get("LP_EDITORIAL_VISION_MODEL", "google/gemini-2.5-flash")
VALIDATOR_MODEL = os.environ.get("LP_EDITORIAL_VALIDATOR_MODEL", "openai/gpt-4.1-mini")
# Used only when a response carries no cost; the recorded cost is OpenRouter's own figure.
EST_COST = {"image": float(os.environ.get("LP_EDITORIAL_EST_IMAGE_USD", "0.04")),
            "vision": float(os.environ.get("LP_EDITORIAL_EST_VISION_USD", "0.003")),
            "validate": float(os.environ.get("LP_EDITORIAL_EST_VALIDATE_USD", "0.01"))}
RUN_BUDGET = float(os.environ.get("LP_EDITORIAL_RUN_BUDGET_USD", "1.00"))
DAILY_BUDGET = float(os.environ.get("LP_EDITORIAL_DAILY_BUDGET_USD", "2.00"))
MAX_GENERATIONS = int(os.environ.get("LP_EDITORIAL_MAX_GENERATIONS", "3"))
RETRY_HOURS = float(os.environ.get("LP_EDITORIAL_RETRY_HOURS", "24"))
LP_API = os.environ.get("LP_EDITORIAL_API_BASE", "http://127.0.0.1:8100/api")
COMMONS = "https://commons.wikimedia.org/w/api.php"
UA = "LegendaryPicks-editorial-pipeline/2.0 (automated sports image library)"
ROOT = Path(__file__).resolve().parent.parent

# A reference must look like the athlete before it is used for anything.
IDENTITY_MIN = 0.85
# Balls or pucks the action shows, by league. Two independent counts (the face call and the full
# verdict) must both match: the Dec 26 Corum image passed with a football in each arm.
BALLS = {"nba": 1, "nfl": 1, "ncaaf": 1, "nhl": 1, "mlb": None}
TEAM_SEARCH_LIMIT = 10  # team-and-season photos checked for the athlete and for a uniform reference
# A finished image must pass every one of these (see validate()).
LIKENESS_MIN = 0.75
CONFIDENCE_MIN = 0.7
MIN_WIDTH = 1000


class BudgetExhausted(RuntimeError):
    pass


# ------------------------------------------------------------------------- transport

class Transport:
    """Network access, replaceable in tests. Every outside call in this module goes through it."""

    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key if api_key is not None else os.environ.get("OPENROUTER_API_KEY", "")

    def get_json(self, url: str) -> Any:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)

    def get_bytes(self, url: str) -> bytes:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=120) as r:
            return r.read()

    def chat(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        if not self.api_key:
            raise RuntimeError("OPENROUTER_API_KEY is not set; no model call made")
        req = urllib.request.Request(OPENROUTER, data=json.dumps(payload).encode(), method="POST",
                                     headers={"Authorization": f"Bearer {self.api_key}",
                                              "Content-Type": "application/json", "User-Agent": UA,
                                              "X-Title": "Legendary Picks editorial images"})
        with urllib.request.urlopen(req, timeout=300) as r:
            return json.load(r)


# --------------------------------------------------------------------------- budget

class Budget:
    def __init__(self, con, run_limit: float = RUN_BUDGET, daily_limit: float = DAILY_BUDGET,
                 now: Optional[dt.datetime] = None):
        self.con, self.run_limit, self.daily_limit = con, run_limit, daily_limit
        self.spent = 0.0
        day = (now or dt.datetime.now(dt.timezone.utc)).date().isoformat()
        lib.init(con)
        self.today = con.execute("SELECT COALESCE(SUM(cost_usd),0) FROM image_attempts WHERE at >= ?",
                                 (day,)).fetchone()[0]

    def check(self, kind: str) -> None:
        need = EST_COST[kind]
        if self.spent + need > self.run_limit + 1e-9:
            raise BudgetExhausted(f"run budget ${self.run_limit:.2f} reached (spent ${self.spent:.3f})")
        if self.today + self.spent + need > self.daily_limit + 1e-9:
            raise BudgetExhausted(f"daily budget ${self.daily_limit:.2f} reached")

    def add(self, cost: float) -> None:
        self.spent += cost


# ---------------------------------------------------------------------------- images

def _pil():
    try:
        from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageStat
    except ImportError as exc:  # the host runtime venv has Pillow (requirements-runtime.lock)
        raise RuntimeError("Pillow is required for the image pipeline; run it with backend/venv") from exc
    return Image, ImageDraw, ImageFilter, ImageFont, ImageStat


def analyse(data: bytes) -> Dict[str, Any]:
    """Deterministic checks: size, sharpness (edge variance on a 512 px grayscale copy) and
    brightness."""
    Image, _, ImageFilter, _, ImageStat = _pil()
    im = Image.open(io.BytesIO(data))
    im.load()
    w, h = im.size
    g = im.convert("L")
    g.thumbnail((512, 512))
    edges = g.filter(ImageFilter.FIND_EDGES)
    sharp = ImageStat.Stat(edges).var[0]
    return {"width": w, "height": h, "aspect": round(w / h, 3), "sharpness": round(sharp, 1),
            "brightness": round(ImageStat.Stat(g).mean[0], 1),
            "sharp_ok": sharp >= 150, "resolution_ok": w >= MIN_WIDTH}


def data_url(data: bytes, max_side: int = 1280) -> str:
    Image = _pil()[0]
    im = Image.open(io.BytesIO(data)).convert("RGB")
    im.thumbnail((max_side, max_side))
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=88)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def _decode_data_url(url: str) -> bytes:
    m = re.match(r"^data:image/[a-z+]+;base64,(.+)$", url or "", re.S)
    if not m:
        raise ValueError("model returned no inline image")
    return base64.b64decode(m.group(1))


# Where the desktop lead's headline block sits, as fractions of the card: from the left edge to
# HEADLINE_WIDTH across, and from HEADLINE_TOP down. A face inside it is covered by type.
HEADLINE_WIDTH, HEADLINE_TOP = 0.62, 0.55


def face_in_window(box: Tuple[int, int], size: Tuple[int, int], focal: Dict[str, float],
                   face: List[float]) -> Tuple[float, float]:
    """Where the face lands in a card window (fractions of the window), after the cover crop
    at `focal`. Pure arithmetic, the inverse of editorial_images.focal_for."""
    (bw, bh), (iw, ih) = box, size
    scale = max(bw / iw, bh / ih)
    w, h = iw * scale, ih * scale
    left = (w - bw) * focal.get("x", 50) / 100
    top = (h - bh) * focal.get("y", 35) / 100
    return ((face[0] * w - left) / bw, (face[1] * h - top) / bh)


def face_clear(size: Tuple[int, int], focal: Dict[str, Dict[str, float]], face: List[float]) -> Dict[str, bool]:
    """Deterministic face check per card window: the face is well inside the window, and on
    the desktop lead it is not under the headline block. Free, so it runs before any model
    is trusted with it."""
    out = {}
    for slot, boxes in lib.SLOT_BOXES.items():
        for box in boxes:
            x, y = face_in_window(box, size, focal.get(slot) or {}, face)
            ok = 0.08 <= x <= 0.92 and 0.06 <= y <= 0.8
            if slot == "hero" and x <= HEADLINE_WIDTH + 0.05 and y >= HEADLINE_TOP - 0.1:
                ok = False
            out[f"{slot}-{box[0]}x{box[1]}"] = ok
    return out


def card_composites(data: bytes, focal: Dict[str, Dict[str, float]], headline: str) -> Dict[str, bytes]:
    """The image as each card shows it: cover-crop at the slot's focal point, the card's dark
    gradient, and a white headline block bottom-left, at 2x. The validator judges these, not
    the bare image, so a face under the headline or unreadable type fails."""
    Image, ImageDraw, _, ImageFont, _ = _pil()
    src = Image.open(io.BytesIO(data)).convert("RGB")
    out = {}
    for slot, boxes in lib.SLOT_BOXES.items():
        for (bw, bh) in boxes:
            W, H = bw * 2, bh * 2
            f = focal.get(slot) or {"x": 50, "y": 35}
            s = max(W / src.width, H / src.height)
            big = src.resize((round(src.width * s), round(src.height * s)))
            left = round((big.width - W) * f["x"] / 100)
            top = round((big.height - H) * f["y"] / 100)
            tile = big.crop((left, top, left + W, top + H))
            if slot == "mobile":
                # The phone band fades into the dark card at its foot; the headline sits below it.
                shade = Image.new("L", (1, H))
                for y in range(H):
                    shade.putpixel((0, y), int(max(0, (y / H - 0.7)) / 0.3 * 255))
                tile = Image.composite(Image.new("RGB", (W, H), (11, 11, 13)), tile, shade.resize((W, H)))
            if slot == "hero":
                shade = Image.new("L", (1, H))
                for y in range(H):
                    shade.putpixel((0, y), int(max(0, (y / H - 0.25)) / 0.75 * 0.85 * 255))
                tile = Image.composite(Image.new("RGB", (W, H), (0, 0, 0)), tile, shade.resize((W, H)))
                d = ImageDraw.Draw(tile)
                try:
                    font = ImageFont.truetype("DejaVuSans-Bold.ttf", 56)
                except OSError:
                    font = ImageFont.load_default()
                words, lines, line = headline.split(), [], ""
                for word in words:
                    trial = (line + " " + word).strip()
                    if d.textlength(trial, font=font) > W * HEADLINE_WIDTH:
                        lines.append(line)
                        line = word
                    else:
                        line = trial
                lines.append(line)
                y = H - 60 - len(lines) * 64 - 90
                for ln in lines:
                    d.text((40, y), ln, font=font, fill=(255, 255, 255))
                    y += 64
            buf = io.BytesIO()
            tile.save(buf, "JPEG", quality=85)
            out[f"{slot}-{bw}x{bh}"] = buf.getvalue()
    return out


def headline_contrast(composite: bytes, slot: str) -> float:
    """Contrast ratio of white type against the headline region's mean luminance."""
    Image, _, _, _, ImageStat = _pil()
    im = Image.open(io.BytesIO(composite)).convert("L")
    W, H = im.size
    region = im.crop((40, int(H * HEADLINE_TOP), int(W * HEADLINE_WIDTH), H - 60))
    lum = ImageStat.Stat(region).mean[0] / 255
    lin = lum / 12.92 if lum <= 0.03928 else ((lum + 0.055) / 1.055) ** 2.4
    return round(1.05 / (lin + 0.05), 2)


# ------------------------------------------------------------------------- licensing

def eligibility(meta: Dict[str, str]) -> Tuple[bool, str, Optional[str]]:
    """From Commons' machine-readable extmetadata only. Returns (eligible, reason, attribution).
    Creative Commons BY / BY-SA and public-domain dedications qualify; NC (commercial site) and
    ND (we crop, extend and adapt) do not; a missing or unreadable license is skipped."""
    url = (meta.get("LicenseUrl") or "").lower()
    short = (meta.get("LicenseShortName") or "").strip()
    author = re.sub(r"<[^>]+>", "", meta.get("Artist") or "").strip()
    low = short.lower()
    if "-nc" in url or " nc" in low or "noncommercial" in low:
        return False, f"non-commercial license ({short})", None
    if "-nd" in url or " nd" in low or "noderiv" in low:
        return False, f"no-derivatives license ({short})", None
    pd = "publicdomain" in url or low in ("public domain", "cc0", "cc0 1.0", "pdm") or low.startswith("pd-")
    cc = re.search(r"creativecommons\.org/licenses/by(-sa)?/", url) is not None
    if not (pd or cc):
        return False, f"no machine-readable CC BY, BY-SA or public-domain grant ({short or 'none'})", None
    if cc and not author:
        return False, "license needs attribution but no author is recorded", None
    attribution = ", ".join(x for x in (author or None, "Wikimedia Commons", short) if x)
    return True, "eligible", attribution


# --------------------------------------------------------------------------- commons

def _commons(t: Transport, params: Dict[str, Any]) -> Dict[str, Any]:
    """One Commons query. A refusal arrives as HTTP 200 with an "error" key and no results;
    it is raised, so it never reads as "Commons has no photo of this athlete"."""
    reply = t.get_json(f"{COMMONS}?{urllib.parse.urlencode(params)}")
    if reply.get("error"):
        raise RuntimeError(f"Commons refused the query: {reply['error'].get('code')}")
    return reply.get("query", {})


def discover(t: Transport, query: str, category: Optional[str] = None, limit: int = 12) -> List[Dict[str, Any]]:
    """File pages on Commons for a query (and a category, if it exists), with license metadata
    and a 1600 px rendition URL."""
    titles: List[str] = []
    if category:
        titles += [m["title"] for m in _commons(t, {
            "action": "query", "format": "json", "list": "categorymembers", "cmtitle": "Category:" + category,
            "cmtype": "file", "cmlimit": limit}).get("categorymembers", [])]
    # Commons refuses some accented searches as "too busy" and answers the plain spelling
    # ("Dončić" and "Doncic", 2026-12-26), so a refusal is asked again without accents.
    plain = "".join(c for c in unicodedata.normalize("NFKD", query) if not unicodedata.combining(c))
    search = {"action": "query", "format": "json", "list": "search", "srnamespace": 6, "srlimit": limit}
    try:
        found = _commons(t, {**search, "srsearch": f"{query} filetype:bitmap"})
    except RuntimeError:
        if plain == query:
            raise
        found = _commons(t, {**search, "srsearch": f"{plain} filetype:bitmap"})
    titles += [s["title"] for s in found.get("search", [])]
    titles = list(dict.fromkeys(titles))[:limit]
    if not titles:
        return []
    pages = _commons(t, {"action": "query", "format": "json", "prop": "imageinfo",
                         "iiprop": "url|size|sha1|extmetadata|mime", "iiurlwidth": 1600,
                         "titles": "|".join(titles)}).get("pages", {})
    out = []
    for page in pages.values():
        info = (page.get("imageinfo") or [{}])[0]
        if not info or not str(info.get("mime", "")).startswith("image/"):
            continue
        meta = {k: (v or {}).get("value") for k, v in (info.get("extmetadata") or {}).items()}
        out.append({"title": page["title"], "page": info.get("descriptionurl"),
                    "url": info.get("thumburl") or info.get("url"), "width": info.get("width"),
                    "height": info.get("height"), "sha1": info.get("sha1"), "meta": meta,
                    "description": re.sub(r"<[^>]+>", "", meta.get("ImageDescription") or "")[:400],
                    "date": re.sub(r"<[^>]+>", "", meta.get("DateTimeOriginal") or "")[:40]})
    return out


# ------------------------------------------------------------------------ model calls

def _content(text: str, images: List[str]) -> List[Dict[str, Any]]:
    return [{"type": "text", "text": text}] + [{"type": "image_url", "image_url": {"url": u}} for u in images]


def _cost(resp: Dict[str, Any], kind: str) -> float:
    """OpenRouter's charge, plus the provider's own when the call ran on our provider key
    (is_byok): OpenRouter reports that call as cost 0 and the money goes to the provider."""
    usage = resp.get("usage") or {}
    c = usage.get("cost")
    if not isinstance(c, (int, float)):
        return EST_COST[kind]
    if usage.get("is_byok"):
        up = (usage.get("cost_details") or {}).get("upstream_inference_cost")
        return float(c) + (float(up) if isinstance(up, (int, float)) else EST_COST[kind])
    return float(c)


def _json_reply(resp: Dict[str, Any]) -> Dict[str, Any]:
    text = (((resp.get("choices") or [{}])[0].get("message") or {}).get("content")) or ""
    if isinstance(text, list):
        text = "".join(p.get("text", "") for p in text if isinstance(p, dict))
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("model returned no JSON")
    return json.loads(m.group(0))


def ask_json(t: Transport, budget: Budget, model: str, kind: str, prompt: str, images: List[str]) -> Tuple[Dict[str, Any], float]:
    budget.check(kind)
    resp = t.chat({"model": model, "messages": [{"role": "user", "content": _content(prompt, images)}],
                   "response_format": {"type": "json_object"}, "temperature": 0, "usage": {"include": True}})
    cost = _cost(resp, kind)
    budget.add(cost)
    return _json_reply(resp), cost


def make_image(t: Transport, budget: Budget, prompt: str, images: List[str]) -> Tuple[bytes, float]:
    budget.check("image")
    resp = t.chat({"model": IMAGE_MODEL, "modalities": ["image", "text"],
                   "image_config": {"aspect_ratio": "16:9"},
                   "messages": [{"role": "user", "content": _content(prompt, images)}],
                   "usage": {"include": True}})
    cost = _cost(resp, "image")
    budget.add(cost)
    msg = (resp.get("choices") or [{}])[0].get("message") or {}
    imgs = msg.get("images") or []
    if not imgs:
        raise ValueError("image model returned no image")
    return _decode_data_url(imgs[0]["image_url"]["url"]), cost


EVALUATE = """You evaluate a photograph for a sports site's athlete image library.
Athlete: {name} ({league}, {team_name}, current jersey number {number}). Season {season}.
Purpose of this image: {purpose}.
Return ONLY a JSON object with these keys:
 identity_confidence (0-1, is this {name}? use face, build, name or number on the jersey, caption context: {context}),
 is_single_main_subject (bool), correct_team (bool: wearing the {team_name} uniform), correct_uniform (bool: the
 current-season {team_name} uniform), jersey_number_seen (string or null), face_visible (bool),
 face_point ([x,y] fractions of the image), subject_box ([x0,y0,x1,y1] fractions), pose (short),
 action (short, e.g. "three-point jump shot"), background_quality (0-1), watermark_or_text_overlay (bool),
 obstructions (short or null), sharp (bool), headline_space (bool: room for a headline over the lower left
 without covering the face), identity_reference_usable (bool: clear enough to preserve the face in an
 illustration), uniform_reference_usable (bool: shows the current {team_name} uniform clearly),
 directly_publishable (bool), recommended_action (one of "use","crop","background","edit","generate",
 "reference_only","reject"), reason (one sentence)."""

VALIDATE = """You are an independent checker for an AI editorial illustration on a sports site.
It must show {name} of the {team_name} ({uniform_note}) {action}, opponent-neutral (no other team's logos,
names or recognisable players). The second image is a reference photo of {name}'s face. The remaining images
are the illustration cropped exactly as the site's desktop lead (headline drawn over it), phone lead picture
band (the headline sits below it) and story cards show it.
Return ONLY a JSON object: likeness (0-1, same person as the reference), uniform_team_correct (bool),
jersey_number_correct (bool or null when no number is required), anatomy_ok (hands, fingers, limbs, face),
ball_ok (exactly one correct ball or puck, plausible position, or null if none belongs), ball_count (integer:
count every ball or puck visible anywhere in the FIRST image, held, loose, in the air or in the background;
look for a second ball in the other hand or tucked under an arm), equipment_ok, artifacts_ok
(no garbled text, melted shapes or extra limbs), opponent_neutral_ok, face_clipped (object: slot name -> bool, true when the face is cut off or covered by type),
headline_readable (object: slot name -> bool), face_point ([x,y] fractions of the FIRST image),
confidence (0-1), pass (bool), reasons (list of short strings for every failure)."""


# ------------------------------------------------------------------------- the athlete

def athlete_facts(con, job: Dict[str, Any], now: dt.datetime) -> Dict[str, Any]:
    """Name, jersey number and season from LP's own data (players, published rosters)."""
    name, number = job.get("player"), None
    try:
        row = con.execute("SELECT name FROM players WHERE id=?", (int(job["player_id"]),)).fetchone()
        name = name or (row and row[0])
    except (sqlite3.Error, ValueError):
        pass
    try:
        row = con.execute(
            """SELECT m.jersey FROM roster_memberships m JOIN roster_snapshots s ON s.id = m.snapshot_id
               WHERE s.league=? AND s.status='published' AND m.player_id=? ORDER BY s.id DESC LIMIT 1""",
            (job["league"], str(job["player_id"]))).fetchone()
        number = row and row[0]
    except sqlite3.Error:
        pass
    y = now.year
    season = str(y if job["league"] in ("nfl", "ncaaf", "mlb") else
                 (f"{y}-{str(y + 1)[2:]}" if now.month >= 8 else f"{y - 1}-{str(y)[2:]}"))
    action = {"nba": "shooting a contested three-point jump shot", "nfl": "running with the ball in open field",
              "nhl": "skating with the puck at full speed", "ncaaf": "running with the ball in open field"
              }.get(job["league"], "in game action")
    return {"name": name or f"player {job['player_id']}", "number": str(number) if number else None,
            "season": season, "team_name": job.get("team_name") or job["team"], "action": action,
            "league": job["league"]}


# ---------------------------------------------------------------------------- pipeline

def _attempt(con, job_id, stage, *, candidate=None, treatment=None, model=None, cost=0.0,
             generated=0, ok=None, detail=None) -> None:
    con.execute("""INSERT INTO image_attempts(job_id, at, stage, candidate, treatment, model, cost_usd,
                   generated, ok, detail_json) VALUES (?,?,?,?,?,?,?,?,?,?)""",
                (job_id, dt.datetime.now(dt.timezone.utc).isoformat(), stage, candidate, treatment, model,
                 round(cost, 5), generated, None if ok is None else int(ok),
                 json.dumps(detail, default=str)[:20000] if detail is not None else None))
    con.commit()


def evaluate_references(con, t, budget, job, facts, candidates, purpose) -> List[Dict[str, Any]]:
    """License first (free), then deterministic checks, then the vision model, for each candidate."""
    out = []
    for c in candidates:
        ok, reason, attribution = eligibility(c["meta"])
        row = {**c, "eligible": ok, "reason": reason, "attribution": attribution, "purpose": purpose}
        if ok:
            try:
                row["bytes"] = t.get_bytes(c["url"])
                row["analysis"] = analyse(row["bytes"])
                verdict, cost = ask_json(t, budget, VISION_MODEL, "vision", EVALUATE.format(
                    name=facts["name"], league=job["league"].upper(), team_name=facts["team_name"],
                    number=facts["number"] or "unknown", season=facts["season"],
                    purpose="identity of the athlete" if purpose == "identity" else
                    f"current team uniform, and whether this is {facts['name']}",
                    context=(c["title"] + " — " + c["description"] + " " + c["date"])[:500]),
                    [data_url(row["bytes"])])
                verdict.update({"player_id": int(job["player_id"]) if str(job["player_id"]).isdigit() else job["player_id"],
                                "league": job["league"], "team": job["team"]})
                row["verdict"] = verdict
                _attempt(con, job["id"], "evaluate", candidate=c["title"], model=VISION_MODEL, cost=cost,
                         ok=True, detail={"analysis": row["analysis"], "verdict": verdict})
            except BudgetExhausted:
                raise
            except Exception as exc:
                row.update(eligible=False, reason=f"evaluation failed: {type(exc).__name__}: {exc}")
                _attempt(con, job["id"], "evaluate", candidate=c["title"], ok=False, detail={"error": row["reason"]})
        else:
            _attempt(con, job["id"], "license", candidate=c["title"], ok=False, detail={"reason": reason})
        con.execute("""INSERT INTO image_references(league, player_id, purpose, source_url, source_title, author,
                       license_name, license_url, sha1, width, height, eligible, ineligible_reason,
                       evaluation_json, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                       ON CONFLICT(league, player_id, purpose, source_url) DO UPDATE SET
                       eligible=excluded.eligible, ineligible_reason=excluded.ineligible_reason,
                       evaluation_json=excluded.evaluation_json""",
                    (job["league"], str(job["player_id"]), purpose, c.get("page") or c["url"], c["title"],
                     re.sub(r"<[^>]+>", "", c["meta"].get("Artist") or "")[:200], c["meta"].get("LicenseShortName"),
                     c["meta"].get("LicenseUrl"), c.get("sha1"), c.get("width"), c.get("height"), int(row["eligible"]),
                     None if row["eligible"] else row["reason"],
                     json.dumps({"analysis": row.get("analysis"), "verdict": row.get("verdict")}),
                     dt.datetime.now(dt.timezone.utc).isoformat()))
        con.commit()
        out.append(row)
    return out


def treatment_for(ref: Dict[str, Any]) -> Optional[int]:
    """The cheapest level that can publish this reference, or None when it cannot be published."""
    v, a = ref.get("verdict") or {}, ref.get("analysis") or {}
    if not (ref.get("eligible") and v.get("identity_confidence", 0) >= IDENTITY_MIN and v.get("correct_team")
            and v.get("correct_uniform") and v.get("face_visible") and not v.get("watermark_or_text_overlay")
            and v.get("is_single_main_subject", True) and a.get("resolution_ok") and a.get("sharp_ok")):
        return None
    box = v.get("subject_box") or [0, 0, 1, 1]
    bw = max(0.01, box[2] - box[0])
    if v.get("background_quality", 1) < 0.4:
        return 4
    if bw < 0.25:
        return 2
    wide = a.get("aspect", 1.5) >= 1.5
    face_x = (v.get("face_point") or [0.5, 0.3])[0]
    if not wide or face_x < 0.12 or face_x > 0.88 or not v.get("headline_space", True):
        return 3
    return 1


def ball_count_ok(expected: Optional[int], *counts: Any) -> bool:
    """Every count given must be a number equal to `expected`; a missing or unreadable count
    fails, because a validator that did not count has not checked. No expectation passes."""
    if expected is None:
        return True
    for c in counts:
        try:
            if int(c) != expected:
                return False
        except (TypeError, ValueError):
            return False
    return True


def focal_points(size: Tuple[int, int], face: List[float]) -> Dict[str, Dict[str, float]]:
    return {slot: lib.focal_for(boxes[-1], size, face) for slot, boxes in lib.SLOT_BOXES.items()}


def validate(con, t, budget, job, facts, data: bytes, identity: Optional[bytes], headline: str,
             require_number: bool) -> Tuple[bool, Dict[str, Any], Dict[str, Dict[str, float]], float]:
    """Independent pass on the finished image: a different model from the evaluator, given the
    card crops with the headline drawn, plus deterministic contrast and face-in-window checks."""
    Image = _pil()[0]
    size = Image.open(io.BytesIO(data)).size
    first, cost1 = ask_json(t, budget, VALIDATOR_MODEL, "validate",
                            "Return ONLY JSON {\"face_point\": [x, y], \"ball_count\": n} giving the main athlete's "
                            "face centre as fractions of the image, and the number of balls or pucks visible anywhere "
                            "in it (count each one: held, tucked under an arm, loose, in the air, in the background).",
                            [data_url(data)])
    face = first.get("face_point") or [0.5, 0.3]
    expected = BALLS.get(job["league"])
    focal = focal_points(size, face)
    comps = card_composites(data, focal, headline)
    note = f"No. {facts['number']}" if require_number and facts["number"] else "jersey number not checked"
    images = [data_url(data)] + ([data_url(identity)] if identity else []) + [data_url(v, 900) for v in comps.values()]
    verdict, cost2 = ask_json(t, budget, VALIDATOR_MODEL, "validate", VALIDATE.format(
        name=facts["name"], team_name=facts["team_name"], uniform_note=note, action=facts["action"]), images)
    contrast = {k: headline_contrast(v, k.split("-")[0]) for k, v in comps.items() if k.startswith("hero")}
    clear = face_clear(size, focal, face)
    reasons = list(verdict.get("reasons") or [])
    checks = {
        "likeness": verdict.get("likeness", 0) >= LIKENESS_MIN if identity else True,
        "uniform": bool(verdict.get("uniform_team_correct")),
        "number": verdict.get("jersey_number_correct") is not False if require_number else True,
        "anatomy": bool(verdict.get("anatomy_ok")), "ball": verdict.get("ball_ok") is not False
        and ball_count_ok(expected, first.get("ball_count"), verdict.get("ball_count")),
        "equipment": verdict.get("equipment_ok") is not False, "artifacts": bool(verdict.get("artifacts_ok")),
        "opponent": verdict.get("opponent_neutral_ok") is not False,
        "faces": not any((verdict.get("face_clipped") or {}).values()) and all(clear.values()),
        "readable": all((verdict.get("headline_readable") or {"x": True}).values()) and all(c >= 4.5 for c in contrast.values()),
        "confidence": verdict.get("confidence", 0) >= CONFIDENCE_MIN,
    }
    reasons += [f"failed {k}" for k, ok in checks.items() if not ok]
    passed = all(checks.values())
    reasons += [f"face covered or cut off in {k}" for k, ok in clear.items() if not ok]
    return passed, {**verdict, "face_point": face, "checks": checks, "contrast": contrast, "face_clear": clear,
                    "reasons": reasons}, focal, cost1 + cost2


def _save(media: Path, job, data: bytes, rejected: bool = False) -> Tuple[str, str, Tuple[int, int]]:
    Image = _pil()[0]
    im = Image.open(io.BytesIO(data)).convert("RGB")
    if im.width > 2000:
        im.thumbnail((2000, 2000))
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=90)
    raw = buf.getvalue()
    sha = hashlib.sha256(raw).hexdigest()
    name = f"{job['league']}-{job['player_id']}-{sha[:12]}.jpg"
    folder = media / "rejected" if rejected else media
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_bytes(raw)
    return (f"rejected/{name}" if rejected else name), sha, im.size


def _store(con, job, facts, *, status, kind, level, file, sha, size, ref=None, prompt=None, model=None,
           cost=0.0, validation=None, focal=None, rejection=None, parent=None) -> str:
    asset_id = f"{job['league']}-{job['player_id']}-{(sha or 'none')[:12]}" + ("-rejected" if status == "rejected" else "")
    v = (ref or {}).get("verdict") or {}
    con.execute("""INSERT OR REPLACE INTO athlete_images(id, league, player_id, player, team, season, opponent,
                   status, kind, treatment_level, file, sha256, width, height, parent_id, source_url, source_title,
                   author, license_name, license_url, attribution, pose, action, focal_json, aspects_json, prompt,
                   model, cost_usd, validation_json, rejection, test_only, created_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,0,?)""",
                (asset_id, job["league"], str(job["player_id"]), facts["name"], job["team"], facts["season"],
                 job.get("opponent") or "*", status, kind, level, file, sha, size[0] if size else None,
                 size[1] if size else None, parent, (ref or {}).get("page"), (ref or {}).get("title"),
                 re.sub(r"<[^>]+>", "", ((ref or {}).get("meta") or {}).get("Artist") or "")[:200] or None,
                 ((ref or {}).get("meta") or {}).get("LicenseShortName"), ((ref or {}).get("meta") or {}).get("LicenseUrl"),
                 (ref or {}).get("attribution") if kind != "illustration" else
                 ("AI illustration" + (f"; reference: {ref['attribution']}" if ref and ref.get("attribution") else "")),
                 v.get("pose"), facts["action"] if kind == "illustration" else v.get("action"),
                 json.dumps(focal or {}), json.dumps(sorted(lib.SLOT_BOXES)), prompt, model, round(cost, 5),
                 json.dumps(validation, default=str) if validation else None, rejection,
                 dt.datetime.now(dt.timezone.utc).isoformat()))
    con.commit()
    return asset_id


VENUE = {"nba": "courtside", "nfl": "sideline", "ncaaf": "sideline", "nhl": "rinkside", "mlb": "field-level"}


def generation_prompt(facts, identity_titles: List[str], uniform: bool) -> str:
    number = f"No. {facts['number']} " if facts["number"] else ""
    refs = ("The first reference image shows the athlete's face, hairline, skin tone and build: keep his "
            "likeness exactly, but ignore that photo's uniform and team. ")
    uni = ("The last reference image shows the current uniform design to follow. " if uniform else "")
    return (
        f"Create a realistic editorial sports photograph of {facts['name']} in the {facts['team_name']} "
        f"{facts['season']} game uniform {number}{facts['action']}. " + refs + uni +
        f"Professional {VENUE.get(facts.get('league'), 'game')} sports photography: telephoto lens, shallow depth of field, crisp focus on the "
        "athlete, natural arena lighting, motion frozen. Opponent-neutral: any defender wears a plain dark "
        "uniform with no logos, names or numbers and is partly out of focus. Background signs, boards and banners "
        "are soft blurred shapes with no letters at all. Landscape "
        "16:9 framing with the athlete right of centre, face in the upper half, and calm, darker space in the "
        "lower left for a headline. Correct anatomy (five fingers per hand). Exactly one ball or puck in the whole "
        "picture, in the athlete's hands or stick, never a second one under an arm or in the air. No text or watermark "
        "added to the image other than the uniform's own lettering and number.")


def process(con, job: Dict[str, Any], t: Transport, budget: Budget, media: Optional[Path] = None,
            now: Optional[dt.datetime] = None) -> Dict[str, Any]:
    """One athlete, end to end. Returns {"status": done|fallback, "asset_id", "level", "cost"}."""
    media = Path(lib.MEDIA if media is None else media)
    media.mkdir(parents=True, exist_ok=True)
    now = now or dt.datetime.now(dt.timezone.utc)
    start = budget.spent
    req = {"league": job["league"], "player": job["player_id"], "team": job["team"],
           "opponent": job.get("opponent") if job.get("opponent") not in (None, "*") else "__neutral__", "slot": "hero"}
    have = lib.lookup(con, req, now=now, media=media)
    if have["usable"]:
        _attempt(con, job["id"], "reuse", candidate=have["selected"], ok=True, detail={"level": 0})
        return {"status": "done", "asset_id": have["selected"], "level": 0, "cost": 0.0}
    facts = athlete_facts(con, job, now)
    # A headline as long as the edition's, so the overlay check covers real lengths.
    headline = f"{facts['name']} cleared tonight's line in four of his last five games."
    found = discover(t, f'"{facts["name"]}"', category=facts["name"])
    _attempt(con, job["id"], "discover", detail={"query": facts["name"], "found": [c["title"] for c in found]}, ok=bool(found))
    refs = evaluate_references(con, t, budget, job, facts, found, "identity")
    # Levels 1-4: a real photograph of the athlete in the current uniform. Real photos always
    # come before an illustration: first those from the athlete's own search, then any of the
    # athlete in the team-and-season search (Commons often files a current photo under the
    # team, not the name: Doncic and Ovechkin, Dec 26).
    def try_photos(candidates):
        ranked = sorted(((treatment_for(r), r) for r in candidates if treatment_for(r) is not None),
                        key=lambda x: x[0])
        for level, ref in ranked:
            try:
                if level == 1:
                    data, model, cost, prompt = ref["bytes"], None, 0.0, None
                elif level == 2:
                    Image = _pil()[0]
                    im = Image.open(io.BytesIO(ref["bytes"])).convert("RGB")
                    x0, y0, x1, y1 = ref["verdict"]["subject_box"]
                    cx, cy = (x0 + x1) / 2 * im.width, (y0 + y1) / 2 * im.height
                    ch = min(im.height, (y1 - y0) * im.height * 1.6)
                    cw = min(im.width, ch * 16 / 9)
                    left = max(0, min(im.width - cw, cx - cw / 2))
                    top = max(0, min(im.height - ch, cy - ch * 0.45))
                    buf = io.BytesIO()
                    im.crop((int(left), int(top), int(left + cw), int(top + ch))).save(buf, "JPEG", quality=92)
                    data, model, cost, prompt = buf.getvalue(), None, 0.0, None
                else:
                    prompt = ("Extend this photograph's background to a 16:9 landscape frame so the athlete sits right of "
                              "centre with calm space on the left. Do not change the athlete, the uniform or the ball."
                              if level == 3 else
                              "Keep this athlete, pose, uniform and ball exactly; replace only the surroundings with a "
                              "realistic, softly lit professional arena background, 16:9, calm space lower left.")
                    data, cost = make_image(t, budget, prompt, [data_url(ref["bytes"], 1600)])
                    model = IMAGE_MODEL
                    _attempt(con, job["id"], "edit", candidate=ref["title"], treatment=f"level {level}", model=model,
                             cost=cost, generated=1, ok=True)
                ok, verdict, focal, vcost = validate(con, t, budget, job, facts, data, ref["bytes"], headline, False)
                _attempt(con, job["id"], "validate", candidate=ref["title"], treatment=f"level {level}",
                         model=VALIDATOR_MODEL, cost=vcost, ok=ok, detail=verdict)
                file, sha, size = _save(media, job, data, rejected=not ok)
                asset = _store(con, job, facts, status="usable" if ok else "rejected",
                               kind={1: "photo", 2: "crop"}.get(level, "edit"), level=level, file=file, sha=sha,
                               size=size, ref=ref, prompt=prompt, model=model, cost=cost + vcost, validation=verdict,
                               focal=focal, rejection=None if ok else "; ".join(verdict["reasons"])[:500])
                if ok:
                    return {"status": "done", "asset_id": asset, "level": level, "cost": budget.spent - start,
                            "source": ref.get("purpose")}
            except BudgetExhausted:
                raise
            except Exception as exc:
                _attempt(con, job["id"], "treat", candidate=ref["title"], treatment=f"level {level}", ok=False,
                         detail={"error": f"{type(exc).__name__}: {exc}"})
        return None

    usable_refs = [r for r in refs if (r.get("verdict") or {}).get("identity_confidence", 0) >= IDENTITY_MIN]
    done = try_photos(usable_refs)
    if done:
        return done
    seen = {r["url"] for r in refs}
    try:
        team_found = [c for c in discover(t, f'"{facts["team_name"]}" {facts["season"][:4]}', limit=TEAM_SEARCH_LIMIT)
                      if c["url"] not in seen]
    except Exception as exc:  # the team search is optional; the identity checks are already paid for
        team_found = []
        _attempt(con, job["id"], "discover", ok=False, detail={"error": f"team search: {exc}"})
    _attempt(con, job["id"], "discover", detail={"query": f"{facts['team_name']} {facts['season'][:4]}",
                                                 "found": [c["title"] for c in team_found]}, ok=bool(team_found))
    team_refs = evaluate_references(con, t, budget, job, facts, team_found, "uniform")
    athlete_in_team = [r for r in team_refs if (r.get("verdict") or {}).get("identity_confidence", 0) >= IDENTITY_MIN]
    done = try_photos(athlete_in_team)
    if done:
        return done
    usable_refs += athlete_in_team
    # Level 5: a new illustration from an identity reference and, if found, a current-uniform reference.
    identity = sorted((r for r in usable_refs if (r.get("verdict") or {}).get("identity_reference_usable")),
                      key=lambda r: -(r["verdict"].get("identity_confidence") or 0))
    if not identity:
        _attempt(con, job["id"], "decide", ok=False, detail={"reason": "no usable identity reference; logo kept"})
        return {"status": "fallback", "asset_id": None, "level": 6, "cost": budget.spent - start,
                "reason": "no usable identity reference"}
    uniform_refs = [r for r in team_refs + refs
                    if (r.get("verdict") or {}).get("uniform_reference_usable") and (r.get("verdict") or {}).get("correct_uniform")]
    prompt = generation_prompt(facts, [identity[0]["title"]], bool(uniform_refs))
    images = [data_url(identity[0]["bytes"], 1600)] + ([data_url(uniform_refs[0]["bytes"], 1280)] if uniform_refs else [])
    last = "no generation attempted"
    for n in range(MAX_GENERATIONS):
        try:
            data, cost = make_image(t, budget, prompt, images)
        except BudgetExhausted:
            raise
        except Exception as exc:
            last = f"generation failed: {type(exc).__name__}: {exc}"
            _attempt(con, job["id"], "generate", treatment="level 5", model=IMAGE_MODEL, generated=1, ok=False,
                     detail={"error": last, "try": n + 1})
            continue
        _attempt(con, job["id"], "generate", candidate=identity[0]["title"], treatment="level 5", model=IMAGE_MODEL,
                 cost=cost, generated=1, ok=True, detail={"try": n + 1, "prompt": prompt})
        ok, verdict, focal, vcost = validate(con, t, budget, job, facts, data, identity[0]["bytes"], headline, True)
        _attempt(con, job["id"], "validate", treatment="level 5", model=VALIDATOR_MODEL, cost=vcost, ok=ok, detail=verdict)
        file, sha, size = _save(media, job, data, rejected=not ok)
        asset = _store(con, job, facts, status="usable" if ok else "rejected", kind="illustration", level=5,
                       file=file, sha=sha, size=size, ref=identity[0], prompt=prompt, model=IMAGE_MODEL,
                       cost=cost + vcost, validation=verdict, focal=focal,
                       rejection=None if ok else "; ".join(verdict["reasons"])[:500])
        if ok:
            return {"status": "done", "asset_id": asset, "level": 5, "cost": budget.spent - start}
        last = "; ".join(verdict["reasons"])[:300]
        prompt += " Fix these problems from the last attempt: " + last
    return {"status": "fallback", "asset_id": None, "level": 6, "cost": budget.spent - start, "reason": last}


# ------------------------------------------------------------------------------ queue

def _jobs(con, now: dt.datetime, limit: int) -> List[Dict[str, Any]]:
    return lib._rows(con, """SELECT * FROM image_jobs WHERE status='queued'
                             OR (status='fallback' AND (next_attempt_at IS NULL OR next_attempt_at <= ?))
                             ORDER BY priority, created_at LIMIT ?""", (now.isoformat(), limit))


def work(con, max_jobs: int = 4, t: Optional[Transport] = None, budget: Optional[Budget] = None,
         media: Optional[Path] = None, now: Optional[dt.datetime] = None) -> List[Dict[str, Any]]:
    """Process queued athletes in priority order until max_jobs or the budget runs out. One worker
    at a time (a lock file in the media folder), so jobs are never processed twice."""
    lib.init(con)
    media = Path(lib.MEDIA if media is None else media)
    media.mkdir(parents=True, exist_ok=True)
    now = now or dt.datetime.now(dt.timezone.utc)
    t = t or Transport()
    budget = budget or Budget(con, now=now)
    lock = open(media / ".worker.lock", "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        log.warning("another image worker is running; nothing done")
        return []
    results = []
    try:
        for job in _jobs(con, now, max_jobs):
            con.execute("UPDATE image_jobs SET status='running', attempts=attempts+1, updated_at=? WHERE id=?",
                        (now.isoformat(), job["id"]))
            con.commit()
            try:
                out = process(con, job, t, budget, media=media, now=now)
            except BudgetExhausted as exc:
                con.execute("UPDATE image_jobs SET status='queued', updated_at=? WHERE id=?", (now.isoformat(), job["id"]))
                con.commit()
                results.append({"job": job["id"], "player_id": job["player_id"], "status": "stopped", "reason": str(exc)})
                break
            except Exception as exc:
                out = {"status": "fallback", "asset_id": None, "level": 6, "cost": 0.0,
                       "reason": f"{type(exc).__name__}: {exc}"}
            retry = (now + dt.timedelta(hours=RETRY_HOURS)).isoformat() if out["status"] == "fallback" else None
            con.execute("""UPDATE image_jobs SET status=?, asset_id=?, cost_usd=cost_usd+?, last_error=?,
                           next_attempt_at=?, updated_at=? WHERE id=?""",
                        (out["status"], out.get("asset_id"), out.get("cost", 0.0), out.get("reason"), retry,
                         now.isoformat(), job["id"]))
            con.commit()
            results.append({"job": job["id"], "player_id": job["player_id"], **out})
    finally:
        fcntl.flock(lock, fcntl.LOCK_UN)
        lock.close()
    return results


def enqueue_edition(con, t: Optional[Transport] = None, api: str = LP_API) -> int:
    """Today's homepage lead (priority 1), discoveries (2) and free research cards (3)."""
    t = t or Transport()
    ed = t.get_json(api.rstrip("/") + "/home/edition")
    names = {}
    for g in ed.get("scoreboard") or []:
        for side in ("home", "away"):
            tm = g.get(side) or {}
            names[(g.get("league"), tm.get("abbrev"))] = tm.get("name")
    n = 0
    for priority, items in ((1, [ed.get("lead")]), (2, ed.get("discoveries") or []), (3, ed.get("free_research") or [])):
        for it in items:
            if not it:
                continue
            f = it.get("featured") or it
            if not (f.get("player_id") and f.get("team")):
                continue
            lib.enqueue(con, {"league": it["league"], "player_id": f["player_id"], "player": f.get("player"),
                              "team": f["team"], "team_name": names.get((it["league"], f["team"])),
                              "opponent": "*", "priority": priority})
            n += 1
    return n


def enqueue_csv(con, path: str, limit: int = 50) -> int:
    """The player list (scripts/editorial_image_needs.py): frequently featured athletes first."""
    import csv
    rows = list(csv.DictReader(open(path)))
    rows.sort(key=lambda r: (-int(r["lead_or_discovery_today"] or 0), -int(r["free_card_today"] or 0),
                             -int(r["days_on_prop_board_last_7"] or 0), -int(r["prop_lines_last_7"] or 0)))
    n = 0
    for r in rows[:limit]:
        if "usable" not in r.get("library_status", ""):
            lib.enqueue(con, {"league": r["league"], "player_id": r["lp_player_id"], "player": r["player"],
                              "team": r["team"], "priority": 4 if int(r["days_on_prop_board_last_7"] or 0) >= 3 else 5})
            n += 1
    return n


def report(con, league: str, player_id: str) -> Dict[str, Any]:
    """Everything the pipeline did for one athlete: references, decisions, assets, cost, generations."""
    lib.init(con)
    jobs = lib._rows(con, "SELECT * FROM image_jobs WHERE league=? AND player_id=?", (league, str(player_id)))
    ids = [j["id"] for j in jobs] or [-1]
    q = ",".join("?" * len(ids))
    return {
        "jobs": jobs,
        "references": lib._rows(con, """SELECT purpose, source_title, source_url, author, license_name, eligible,
                                        ineligible_reason, evaluation_json FROM image_references
                                        WHERE league=? AND player_id=?""", (league, str(player_id))),
        "attempts": lib._rows(con, f"""SELECT at, stage, candidate, treatment, model, cost_usd, generated, ok
                                       FROM image_attempts WHERE job_id IN ({q}) ORDER BY id""", ids),
        "assets": lib._rows(con, """SELECT id, status, kind, treatment_level, file, attribution, model, cost_usd,
                                    focal_json, rejection FROM athlete_images WHERE league=? AND player_id=?""",
                            (league, str(player_id))),
        "totals": dict(zip(("cost_usd", "generation_calls"), con.execute(
            f"SELECT COALESCE(SUM(cost_usd),0), COALESCE(SUM(generated),0) FROM image_attempts WHERE job_id IN ({q})",
            ids).fetchone())),
    }


def recheck(con, t: Optional[Transport] = None, budget: Optional[Budget] = None,
            media: Optional[Path] = None) -> List[Dict[str, Any]]:
    """Run the newer checks on images already marked usable: a ball count from the validator
    (one small call each) and the free face-in-window check. A failure becomes `rejected` with
    its reasons, and the athlete is queued again, so the next run makes a better image."""
    t = t or Transport()
    budget = budget or Budget(con)
    media = Path(lib.MEDIA if media is None else media)
    Image = _pil()[0]
    out = []
    for row in lib._rows(con, "SELECT * FROM athlete_images WHERE status = 'usable' AND test_only = 0"):
        path = media / row["file"]
        if not path.is_file():
            out.append({"id": row["id"], "checked": False, "why": "file missing"})
            continue
        data = path.read_bytes()
        first, cost = ask_json(t, budget, VALIDATOR_MODEL, "validate",
                               "Return ONLY JSON {\"face_point\": [x, y], \"ball_count\": n} giving the main "
                               "athlete's face centre as fractions of the image, and the number of balls or pucks "
                               "visible anywhere in it (count each one: held, tucked under an arm, loose, in the "
                               "air, in the background).", [data_url(data)])
        face = first.get("face_point") or [0.5, 0.3]
        size = Image.open(io.BytesIO(data)).size
        focal = focal_points(size, face)
        clear = face_clear(size, focal, face)
        reasons = ([] if ball_count_ok(BALLS.get(row["league"]), first.get("ball_count"))
                   else [f"failed ball: counted {first.get('ball_count')}"])
        reasons += [f"face covered or cut off in {k}" for k, ok in clear.items() if not ok]
        _attempt(con, None, "recheck", candidate=row["id"], model=VALIDATOR_MODEL, cost=cost, ok=not reasons,
                 detail={"ball_count": first.get("ball_count"), "face_point": face, "face_clear": clear})
        if reasons:
            con.execute("UPDATE athlete_images SET status = 'rejected', rejection = ? WHERE id = ?",
                        ("recheck: " + "; ".join(reasons), row["id"]))
            con.execute("UPDATE image_jobs SET status = 'queued', next_attempt_at = NULL "
                        "WHERE league = ? AND player_id = ?", (row["league"], str(row["player_id"])))
        con.commit()
        out.append({"id": row["id"], "player": row["player"], "passed": not reasons, "reasons": reasons,
                    "ball_count": first.get("ball_count"), "cost_usd": cost})
    return out


def retire(con, asset_id: str, reason: str) -> Dict[str, Any]:
    """Take one usable image out of service (kept on disk and in the table as `rejected`) and
    queue its athlete again. For an illustration made while a real photo was missed."""
    row = (lib._rows(con, "SELECT league, player_id FROM athlete_images WHERE id = ? AND status = 'usable'",
                     (asset_id,)) or [None])[0]
    if not row:
        return {"id": asset_id, "retired": False, "why": "no usable image with that id"}
    con.execute("UPDATE athlete_images SET status = 'rejected', rejection = ? WHERE id = ?",
                ("retired: " + reason, asset_id))
    con.execute("UPDATE image_jobs SET status = 'queued', next_attempt_at = NULL WHERE league = ? AND player_id = ?",
                (row["league"], str(row["player_id"])))
    con.commit()
    return {"id": asset_id, "retired": True}


def refocus(con) -> List[Dict[str, Any]]:
    """Recompute stored focal points for the current card windows from each image's recorded
    face point, at no cost (no model calls). Run after SLOT_BOXES change. An image with no
    recorded face point is left as it is and listed."""
    out = []
    for row in lib._rows(con, "SELECT id, width, height, focal_json, validation_json FROM athlete_images "
                       "WHERE status = 'usable'"):
        face = (json.loads(row["validation_json"] or "{}") or {}).get("face_point")
        if not (isinstance(face, list) and len(face) == 2 and row["width"] and row["height"]):
            out.append({"id": row["id"], "refocused": False, "why": "no recorded face point"})
            continue
        focal = focal_points((row["width"], row["height"]), face)
        con.execute("UPDATE athlete_images SET focal_json = ? WHERE id = ?", (json.dumps(focal), row["id"]))
        out.append({"id": row["id"], "refocused": True, "before": json.loads(row["focal_json"] or "{}"), "after": focal})
    con.commit()
    return out


def main(argv: List[str]) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--db", default=None)
    sub = p.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("enqueue")
    for k in ("league", "player-id", "team"):
        e.add_argument("--" + k, required=True)
    e.add_argument("--player")
    e.add_argument("--team-name")
    e.add_argument("--priority", type=int, default=1)
    sub.add_parser("enqueue-edition")
    c = sub.add_parser("enqueue-csv")
    c.add_argument("path")
    c.add_argument("--limit", type=int, default=50)
    w = sub.add_parser("work")
    w.add_argument("--max-jobs", type=int, default=4)
    w.add_argument("--budget-usd", type=float, default=RUN_BUDGET)
    r = sub.add_parser("report")
    r.add_argument("--league", required=True)
    r.add_argument("--player-id", required=True)
    sub.add_parser("status")
    sub.add_parser("refocus")
    rc = sub.add_parser("recheck")
    rc.add_argument("--budget-usd", type=float, default=0.10)
    rt = sub.add_parser("retire")
    rt.add_argument("asset_id")
    rt.add_argument("--reason", required=True)
    a = p.parse_args(argv)
    if a.db:
        con = sqlite3.connect(a.db)
    else:
        import _core
        con = _core._db()
    lib.init(con)
    if a.cmd == "enqueue":
        lib.enqueue(con, {"league": a.league, "player_id": a.player_id, "player": a.player, "team": a.team,
                          "team_name": a.team_name, "opponent": "*", "priority": a.priority})
        out: Any = {"queued": 1}
    elif a.cmd == "enqueue-edition":
        out = {"queued": enqueue_edition(con)}
    elif a.cmd == "enqueue-csv":
        out = {"queued": enqueue_csv(con, a.path, a.limit)}
    elif a.cmd == "work":
        budget = Budget(con, run_limit=a.budget_usd)
        out = {"results": work(con, a.max_jobs, budget=budget), "spent_usd": round(budget.spent, 4)}
    elif a.cmd == "report":
        out = report(con, a.league, a.player_id)
    elif a.cmd == "refocus":
        out = refocus(con)
    elif a.cmd == "recheck":
        budget = Budget(con, run_limit=a.budget_usd)
        out = {"results": recheck(con, budget=budget), "spent_usd": round(budget.spent, 4)}
    elif a.cmd == "retire":
        out = retire(con, a.asset_id, a.reason)
    else:
        out = lib.library_status(con)
    print(json.dumps(out, indent=2, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
