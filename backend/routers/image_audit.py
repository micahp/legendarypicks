"""Authenticated read-only card history and anonymous browser load failures."""
import csv
import hashlib
import heapq
import io
import os
import threading
import time
from collections import defaultdict
from typing import Literal

from fastapi import APIRouter, Header, HTTPException, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse
from pydantic import BaseModel, Field

import card_image_audit as audit
from _core import DB
from routers.collectibles import _account

router = APIRouter()
HEADERS = {"Cache-Control": "private, no-store"}
_lock = threading.Lock()
_minute = _count = 0


class Failure(BaseModel):
    component: Literal["EditorialPhoto", "InsetPhoto", "RecapPhoto", "StoryImage", "TeamLogo", "ClipPoster"]
    url: str = Field(min_length=1, max_length=2048)


@router.post("/api/image-audit/failure", status_code=204)
def failure(report: Failure):
    global _minute, _count
    with _lock:
        minute = int(time.monotonic() // 60)
        if _minute != minute:
            _minute, _count = minute, 0
        if _count >= 120:
            raise HTTPException(429)
        _count += 1
    audit.append(audit.directory(DB), [dict(event="client", component=report.component,
                                             url=report.url.split("?")[0].split("#")[0])])
    return Response(status_code=204)


def matches(row, params):
    for key in ("league", "game_id", "card_type", "image_provider", "build_id"):
        if params.get(key) and str(row.get(key) or "") != params[key]:
            return False
    date = str(row.get("game_start_at") or "")[:10]
    if params.get("game_start_at_from") and date < params["game_start_at_from"]:
        return False
    if params.get("game_start_at_to") and (not date or date > params["game_start_at_to"]):
        return False
    player = params.get("player", "")
    if player and player != str(row.get("player_id")) and player.casefold() not in (row.get("player_name") or "").casefold():
        return False
    if params.get("missing") == "1" and row.get("image_url"):
        return False
    if params.get("fallback") == "1" and not row.get("fallback_level"):
        return False
    if params.get("mismatch") == "1":
        a, b = row.get("player_id"), row.get("image_player_id")
        return bool(a and b and str(a) != str(b))
    return True


def filtered(folder, params, daily, workers, health):
    seen = set()
    slot = params.get("slot")
    for row in audit.events(folder, params.get("built_at_from", ""), params.get("built_at_to", ""), health):
        day = row["built_at"][:10]
        if row["event"] == "client":
            if params.get("origin") != "reconstructed":
                daily[day]["browser"] += 1
            continue
        if row["event"] == "worker":
            if workers is not None:
                key = (row["league"], str(row["player_id"]), None if row["player_id"] else row["team"])
                items = workers[key]
                items.append(row)
                items.sort(key=lambda item: item["built_at"], reverse=True)
                del items[10:]
            continue
        if row["origin"] != params.get("origin", "recorded"):
            continue
        if slot:
            if slot not in row.get("slots", {}):
                continue
            row.update(row["slots"][slot])
        if not matches(row, params):
            continue
        if params.get("distinct") == "1":
            key = (day, row["surface"], row["card_type"], hashlib.sha256(row["card_json"].encode()).digest())
            if key in seen:
                continue
            seen.add(key)
        daily[day]["cards"] += 1
        daily[day]["pictures"] += bool(row.get("image_url"))
        yield row


def csv_cell(value):
    if isinstance(value, (dict, list)):
        return audit.encode(value)
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def export(rows, fmt):
    if fmt == "json":
        yield "["
        for i, row in enumerate(rows):
            yield ("," if i else "") + audit.encode(row)
        yield "]"
    else:
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(audit.FIELDS)
        yield buf.getvalue()
        for row in rows:
            buf.seek(0)
            buf.truncate()
            writer.writerow([csv_cell(row.get(k)) for k in audit.FIELDS])
            yield buf.getvalue()


def query(folder, params):
    browser = None if params.get("origin") == "reconstructed" else 0
    daily = defaultdict(lambda: dict(browser=browser, cards=0, pictures=0))
    health = dict(failed=audit.failed_writes, bad=0)
    fmt = params.get("format")
    workers = defaultdict(list) if fmt not in ("csv", "json") and browser is not None else None
    rows = filtered(folder, params, daily, workers, health)
    if fmt in ("csv", "json"):
        return StreamingResponse(export(rows, fmt), media_type="text/csv" if fmt == "csv" else "application/json",
                                 headers=HEADERS)
    page = params.get("page", "0")
    offset = int(page) * 40 if page.isdecimal() and len(page) < 8 else 0
    shown = heapq.nlargest(offset + 40, rows, key=lambda r: (r["built_at"], r["build_id"], -r["position"]))[offset:]
    for row in shown:
        player = (row["league"], str(row["player_id"]), None)
        team = (row["league"], "None", row["team"])
        related = workers.get(player, []) + workers.get(team, []) if workers else []
        row["followups"] = sorted([r for r in related if r["built_at"] >= row["built_at"]],
                                  key=lambda r: r["built_at"], reverse=True)[:10]
    summary = [dict(day=day, **d, coverage=round(100*d["pictures"]/d["cards"], 1) if d["cards"] else None)
               for day, d in sorted(daily.items(), reverse=True)]
    return JSONResponse(dict(rows=shown, daily=summary, health=health), headers=HEADERS)


@router.get("/api/admin/image-audit")
def history(request: Request, authorization: str = Header(default="")):
    admins = set(os.getenv("LP_IMAGE_AUDIT_ADMIN_IDS", "").replace(",", " ").split())
    if not admins or _account(authorization) not in admins:
        raise HTTPException(403, "Admin access required")
    return query(audit.directory(DB), request.query_params)
