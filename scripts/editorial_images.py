#!/usr/bin/env python3
"""Editorial image library tools: import, crop, preview and review. Nothing here generates.

The steps follow docs/research/editorial-images/README.md, in order of cost:

  import   Fetch a Wikimedia Commons original with its author, license, date and description
           from the Commons API, store it outside public/ (originals are not served), record a
           catalog row with rights "pending" and every slot "review".
  crop     A non-generative crop of a stored original or derivative: saves the crop box and the
           focal point, writes a separate derivative row with parent id and "changes".
  preview  Render a row as each homepage slot would show it (object-fit cover at the focal
           point) at real card widths, so a reviewer judges face, action, clipping and space.
  review   Record a person's decision: slot verdicts, rights, reviewer and date. Clearing needs a
           named reviewer, a credit and a source. Only then can the homepage reuse the asset.

  python scripts/editorial_images.py import --commons "File:Alexander_Ovechkin_in_2026.jpg" \
      --id ovechkin-2026-original --league nhl --player 25921 --team WSH --opponent PHI
  python scripts/editorial_images.py crop --parent ovechkin-2026-original --id ovechkin-2026-wide \
      --box 0,180,1200,675 --focal 52,30 --slot story --opponent '*'
  python scripts/editorial_images.py preview --id ovechkin-2026-wide
  python scripts/editorial_images.py review --id ovechkin-2026-wide --slot story=as-is \
      --rights cleared --reviewer "Micah"

Network: only `import` uses it (commons.wikimedia.org and upload.wikimedia.org). Run it where
those hosts are reachable (the managed host); the other commands are offline.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import html
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CATALOG = Path(os.environ.get("LP_EDITORIAL_CATALOG", ROOT / "data" / "editorial-images" / "catalog.json"))
MEDIA = Path(os.environ.get("LP_EDITORIAL_MEDIA", ROOT / "public" / "editorial"))
ORIGINALS = Path(os.environ.get("LP_EDITORIAL_ORIGINALS", ROOT / "backend" / "data" / "editorial-originals"))
PREVIEWS = Path(os.environ.get("LP_EDITORIAL_PREVIEWS", ROOT / "backend" / "data" / "editorial-previews"))
UA = "LegendaryPicks-editorial-import/1.0"
MAX_WIDTH = 1800  # published derivatives are resized down to this width

# The card shapes Home Edition draws (CSS px): name -> (width, height). Desktop at 1440 wide,
# phone at 390 wide.
SLOTS = {
    "hero": [("desktop", 780, 420), ("tablet", 720, 420)],
    "mobile": [("phone", 358, 340), ("phone, long headline", 358, 460)],
    "story": [("desktop", 340, 191), ("phone", 358, 201)],
}


def load():
    return json.loads(CATALOG.read_text()) if CATALOG.exists() else []


def save(rows):
    CATALOG.parent.mkdir(parents=True, exist_ok=True)
    CATALOG.write_text(json.dumps(rows, indent=2, ensure_ascii=False) + "\n")


def row_of(rows, rid):
    for r in rows:
        if r["id"] == rid:
            return r
    sys.exit(f"no catalog row {rid}")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def today():
    return dt.datetime.now(dt.timezone.utc).date().isoformat()


def file_path(row) -> Path:
    base = ORIGINALS if row.get("stored") == "originals" else MEDIA
    return base / row["file"]


def _get(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def _plain(value):
    return html.unescape(re.sub(r"<[^>]+>", "", value or "")).strip()


def cmd_import(a):
    from PIL import Image
    title = a.commons if a.commons.startswith("File:") else "File:" + a.commons
    api = ("https://commons.wikimedia.org/w/api.php?action=query&format=json&prop=imageinfo"
           "&iiprop=url|size|sha1|extmetadata&titles=" + urllib.parse.quote(title))
    pages = json.loads(_get(api))["query"]["pages"]
    info = next(iter(pages.values()))["imageinfo"][0]
    meta = {k: v.get("value") for k, v in (info.get("extmetadata") or {}).items()}
    license_url = meta.get("LicenseUrl") or ""
    short = meta.get("LicenseShortName") or ""
    if not license_url or "creativecommons.org" not in license_url and "publicdomain" not in license_url.lower():
        sys.exit(f"license not a Creative Commons or public-domain grant: {short or 'none'}; not imported")
    data = _get(info["url"])
    if hashlib.sha1(data).hexdigest() != info.get("sha1"):
        sys.exit("downloaded file does not match Commons' sha1; not imported")
    ORIGINALS.mkdir(parents=True, exist_ok=True)
    ext = Path(urllib.parse.urlparse(info["url"]).path).suffix.lower() or ".jpg"
    path = ORIGINALS / f"{a.id}{ext}"
    path.write_bytes(data)
    w, h = Image.open(path).size
    author = _plain(meta.get("Artist"))
    rows = [r for r in load() if r["id"] != a.id]
    rows.append({
        "id": a.id, "league": a.league, "player": str(a.player), "team": a.team, "opponent": a.opponent,
        "kind": "photo", "file": path.name, "stored": "originals", "sha256": sha256(path),
        "width": w, "height": h,
        "source": "https://commons.wikimedia.org/wiki/" + urllib.parse.quote(title.replace(" ", "_")),
        "author": author, "license": license_url, "license_name": short,
        "credit": f"{author}, {short}" if author else short,
        "original_date": _plain(meta.get("DateTimeOriginal")) or None,
        "description": _plain(meta.get("ImageDescription"))[:300] or None,
        "rights": "pending", "slots": {s: "review" for s in SLOTS},
        "imported": today(),
        "reason": "Imported original. Not served: crop a derivative or review it as-is.",
    })
    save(rows)
    print(json.dumps(rows[-1], indent=2, ensure_ascii=False))


def cmd_crop(a):
    from PIL import Image
    rows = load()
    parent = row_of(rows, a.parent)
    x, y, w, h = (int(v) for v in a.box.split(","))
    fx, fy = (float(v) for v in a.focal.split(","))
    img = Image.open(file_path(parent)).convert("RGB")
    if x < 0 or y < 0 or x + w > img.width or y + h > img.height:
        sys.exit(f"crop box outside the {img.width}x{img.height} image")
    out = img.crop((x, y, x + w, y + h))
    if out.width > MAX_WIDTH:
        out = out.resize((MAX_WIDTH, round(out.height * MAX_WIDTH / out.width)), Image.LANCZOS)
    MEDIA.mkdir(parents=True, exist_ok=True)
    path = MEDIA / f"{a.id}.jpg"
    out.save(path, "JPEG", quality=86, optimize=True, progressive=True)
    slot_list = a.slot.split(",")
    row = {k: parent[k] for k in ("league", "player", "team", "source", "author", "license",
                                   "license_name", "credit", "original_date", "description") if k in parent}
    row.update({
        "id": a.id, "parent": parent["id"], "kind": "photo", "file": path.name, "sha256": sha256(path),
        "width": out.width, "height": out.height,
        "opponent": a.opponent or parent["opponent"],
        "crop": {"x": x, "y": y, "w": w, "h": h, "of": [img.width, img.height]},
        "focal": {s: {"x": fx, "y": fy} for s in slot_list},
        "changes": f"Cropped from the original to {w}x{h} at ({x},{y})"
                   + (f", resized to {out.width} wide" if out.width != w else "") + ". No other edits.",
        "rights": "pending", "slots": {s: "review" for s in slot_list},
        "created": today(),
        "reason": a.reason or "Crop awaiting review in its slot.",
    })
    if a.opponent == "*":
        row["reason"] += " Proposed opponent-neutral: confirm no opponent is identifiable."
    rows = [r for r in rows if r["id"] != a.id] + [row]
    save(rows)
    print(json.dumps(row, indent=2, ensure_ascii=False))


def cmd_preview(a):
    from PIL import Image, ImageDraw
    rows = load()
    row = row_of(rows, a.id)
    img = Image.open(file_path(row)).convert("RGB")
    tiles = []
    for slot, sizes in SLOTS.items():
        f = (row.get("focal") or {}).get(slot) or {"x": 50, "y": 35}
        for label, cw, ch in sizes:
            scale = max(cw * 2 / img.width, ch * 2 / img.height)  # 2x, as on a phone screen
            rw, rh = round(img.width * scale), round(img.height * scale)
            big = img.resize((rw, rh), Image.LANCZOS)
            # object-position: x% y% places that point of the image at that point of the box
            left = round((rw - cw * 2) * f["x"] / 100)
            top = round((rh - ch * 2) * f["y"] / 100)
            tile = big.crop((left, top, left + cw * 2, top + ch * 2))
            tiles.append((f"{slot} · {label} {cw}x{ch} · verdict {row['slots'].get(slot, 'review')}", tile))
    pad, head = 24, 40
    W = max(t.width for _, t in tiles) + pad * 2
    H = sum(t.height + head + pad for _, t in tiles) + pad
    sheet = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(sheet)
    yy = pad
    for label, t in tiles:
        d.text((pad, yy + 12), label, fill="black")
        sheet.paste(t, (pad, yy + head))
        yy += t.height + head + pad
    PREVIEWS.mkdir(parents=True, exist_ok=True)
    out = PREVIEWS / f"{row['id']}-slots.png"
    sheet.save(out)
    print(out)


def cmd_review(a):
    rows = load()
    row = row_of(rows, a.id)
    for pair in a.slot or []:
        slot, verdict = pair.split("=")
        if verdict not in ("as-is", "crop", "background", "review", "reference-only", "reject"):
            sys.exit(f"unknown verdict {verdict}")
        row.setdefault("slots", {})[slot] = verdict
    for pair in a.focal or []:
        slot, xy = pair.split("=")
        x, y = (float(v) for v in xy.split(","))
        if not (0 <= x <= 100 and 0 <= y <= 100):
            sys.exit("a focal point is two percentages, x,y")
        row.setdefault("focal", {})[slot] = {"x": int(x) if x.is_integer() else x, "y": int(y) if y.is_integer() else y}
    if a.rights:
        if a.rights == "cleared" and not (a.reviewer and row.get("credit") and row.get("source")):
            sys.exit("clearing needs a named reviewer, a credit and a source")
        row["rights"] = a.rights
    if a.reviewer:
        row["reviewer"], row["reviewed"] = a.reviewer, today()
    if a.expires:
        row["expires"] = a.expires
    if a.publish and row.get("stored") == "originals":
        # Priority 2, the original unchanged: copy it byte for byte to the served folder.
        import shutil
        MEDIA.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ORIGINALS / row["file"], MEDIA / row["file"])
        row.pop("stored")
        row["changes"] = "None. Original file, unchanged."
    if a.reason:
        row["reason"] = a.reason
    if row.get("file") and file_path(row).is_file() and sha256(file_path(row)) != row.get("sha256"):
        sys.exit("the file changed since it was recorded: re-import or re-crop, then review")
    save(rows)
    print(json.dumps(row, indent=2, ensure_ascii=False))


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    i = sub.add_parser("import")
    i.add_argument("--commons", required=True)
    for k in ("id", "league", "player", "team", "opponent"):
        i.add_argument("--" + k, required=True)
    c = sub.add_parser("crop")
    for k in ("parent", "id", "box", "focal", "slot"):
        c.add_argument("--" + k, required=True)
    c.add_argument("--opponent")
    c.add_argument("--reason")
    v = sub.add_parser("preview")
    v.add_argument("--id", required=True)
    r = sub.add_parser("review")
    r.add_argument("--id", required=True)
    r.add_argument("--slot", action="append")
    r.add_argument("--rights", choices=("pending", "blocked", "test-only", "cleared"))
    r.add_argument("--reviewer")
    r.add_argument("--expires")
    r.add_argument("--reason")
    r.add_argument("--focal", action="append", help="slot=x,y: the point (percent) kept in view in that slot")
    r.add_argument("--publish", action="store_true", help="serve an imported original unchanged")
    a = p.parse_args(argv)
    {"import": cmd_import, "crop": cmd_crop, "preview": cmd_preview, "review": cmd_review}[a.cmd](a)


if __name__ == "__main__":
    main()
