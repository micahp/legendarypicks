"""Discovery measurement events (docs/specifications/MOBILE-ONBOARDING.md, "Server agent verification").

POST /api/discovery/events takes {"events": [...]} from the app and website. Events are stored
against a one-way hash of the signed-in account, or of the device for guests. A failed write
answers 202 and never breaks browsing. Field rules are in discovery_store.normalize.
"""
import sqlite3
import time
from contextlib import closing
from typing import Optional

from fastapi import APIRouter, Header, Request
from fastapi.responses import JSONResponse

import competition_store
import discovery_store
from _core import _db

router = APIRouter()


def _json(payload, status=200):
    return JSONResponse(payload, status_code=status, headers={"Cache-Control": "no-store"})


def _account(authorization: Optional[str]) -> Optional[str]:
    token = authorization[7:] if isinstance(authorization, str) and authorization.startswith("Bearer ") else ""
    if not token:
        return None
    try:
        with competition_store.transaction() as c:
            row = competition_store.user_for(c, token, int(time.time()))
            return row["id"] if row else None
    except (RuntimeError, sqlite3.Error):
        return None


@router.post("/api/discovery/events")
async def post_events(request: Request, x_device_id: Optional[str] = Header(None),
                      authorization: Optional[str] = Header(None)):
    device = x_device_id.strip() if isinstance(x_device_id, str) else None
    owner = discovery_store.owner_hash(device, _account(authorization))
    if not owner:
        return _json({"error": "device id required"}, 400)
    try:
        body = await request.json()
    except Exception:
        body = {}
    events = body.get("events") if isinstance(body, dict) else None
    if not isinstance(events, list):
        return _json({"error": "events list required"}, 400)
    try:
        with closing(_db()) as con:
            stored, refused = discovery_store.store(con, owner, events)
    except sqlite3.OperationalError:
        # Not migrated yet: measurement must never break the app.
        return _json({"stored": 0, "refused": 0, "pending": True}, 202)
    return _json({"stored": stored, "refused": refused})
