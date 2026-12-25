"""Participation measurement for the participatory-sports experiment.

Spec: docs/specifications/PARTICIPATORY-SPORTS-EXPERIENCE.md (Measurement and falsification).
Stores what happened (a fixed list of events), when, the surface, the competition window and
the cohort, against a one-way hash of the device id. No names, emails, accounts or picks.

The feed-only vs feed-plus-competition split is assigned from that hash, but only when
LP_PARTICIPATION_EXPERIMENT=1: the decision gate needs the owner's approval, so by default
every device is "off" and sees the full app.
"""
import hashlib
import os
import sqlite3
import time
from contextlib import closing
from typing import Optional

from fastapi import APIRouter, Header, Request
from fastapi.responses import JSONResponse

from _core import _db

router = APIRouter()

EVENTS = frozenset((
    "home_seen",            # the Home feed was shown
    "competition_seen",     # a competition invitation or lead card was shown
    "pick_made",            # a game pick was saved
    "entry_submitted",      # a contest lineup was saved
    "result_seen",          # a graded result or final standing was shown
    "record_seen",          # Your record was opened
))
COHORTS = ("feed_only", "feed_competition")


def device_hash(device_id: str) -> str:
    return hashlib.sha256(("lp-participation:" + device_id).encode()).hexdigest()[:24]


def cohort_for(device_id: str, enabled: Optional[bool] = None) -> str:
    if enabled is None:
        enabled = os.environ.get("LP_PARTICIPATION_EXPERIMENT") == "1"
    if not enabled:
        return "off"
    return COHORTS[int(device_hash(device_id), 16) % 2]


def _json(payload, status=200):
    return JSONResponse(payload, status_code=status, headers={"Cache-Control": "no-store"})


def _device(x_device_id):
    value = (x_device_id or "").strip() if isinstance(x_device_id, str) else ""
    return value if 8 <= len(value) <= 128 else None


@router.get("/api/participation/cohort")
def get_cohort(x_device_id: Optional[str] = Header(None)):
    device_id = _device(x_device_id)
    if not device_id:
        return _json({"error": "device id required"}, 400)
    return _json({"cohort": cohort_for(device_id)})


@router.post("/api/participation/events")
async def post_event(request: Request, x_device_id: Optional[str] = Header(None)):
    device_id = _device(x_device_id)
    if not device_id:
        return _json({"error": "device id required"}, 400)
    try:
        body = await request.json()
    except Exception:
        body = {}
    event = str(body.get("event") or "")
    if event not in EVENTS:
        return _json({"error": "unknown event"}, 400)
    surface = str(body.get("surface") or "")[:32] or None
    window = str(body.get("window") or "")[:32] or None
    try:
        with closing(_db()) as con:
            con.execute(
                "INSERT INTO participation_events(device_hash,event,cohort,surface,competition_window,created_at)"
                " VALUES(?,?,?,?,?,?)",
                (device_hash(device_id), event, cohort_for(device_id), surface, window, int(time.time() * 1000)),
            )
            con.commit()
    except sqlite3.OperationalError:
        # Not migrated yet: measurement must never break the app.
        return _json({"stored": False}, 202)
    return _json({"stored": True})
