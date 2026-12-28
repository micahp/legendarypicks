"""NBA daily fantasy API (DraftKings-style classic). Database only; no provider request happens here.

No sign-in: the app's device id (X-Device-Id) owns an entry. Days are Eastern calendar dates.

    GET  /api/nba/dfs/slates                     lobby: today's and tomorrow's slates
    GET  /api/nba/dfs/slates/{day}/pool          player pool with salary, positions, FPPG, injury, opponent
    GET  /api/nba/dfs/slates/{day}/entry         this device's lineup
    PUT  /api/nba/dfs/slates/{day}/entry         enter (before first tip) or late swap; 423 when locked
    GET  /api/nba/dfs/slates/{day}/live          this device's lineup scored now
    GET  /api/nba/dfs/slates/{day}/leaderboard   standings (names and points only)
    GET  /api/nba/dfs/my-contests                this device's entries: upcoming, live, completed
"""
from __future__ import annotations

from contextlib import closing
from datetime import date, datetime, timezone

from fastapi import APIRouter, Body, Header, HTTPException, Query

from _core import _db
import nba_dfs_entries as entries

router = APIRouter()


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _refuse(exc: entries.EntryError):
    raise HTTPException(status_code=exc.status, detail={"message": str(exc), "code": exc.code})


def _owner(device: str | None, required: bool = True):
    if not device and not required:
        return None
    try:
        return entries.owner_key(device)
    except entries.EntryError as exc:
        if required:
            _refuse(exc)
        return None


@router.get("/api/nba/dfs/slates")
def nba_dfs_slates(x_device_id: str | None = Header(None)):
    now = _now()
    owner = _owner(x_device_id, required=False)
    try:
        with closing(_db()) as connection:
            return entries.lobby(connection, now, owner)
    except entries.EntryError as exc:
        _refuse(exc)


@router.get("/api/nba/dfs/slates/{day}/pool")
def nba_dfs_pool(day: date):
    now = _now()
    try:
        with closing(_db()) as connection:
            return entries.pool_view(connection, day, now)
    except entries.EntryError as exc:
        _refuse(exc)


@router.get("/api/nba/dfs/slates/{day}/entry")
def nba_dfs_entry(day: date, x_device_id: str | None = Header(None)):
    owner = _owner(x_device_id)
    with closing(_db()) as connection:
        entries.ensure_schema(connection)
        entry = entries.get_entry(connection, day, owner, _now())
    if entry is None:
        raise HTTPException(status_code=404, detail={"message": "No lineup for this slate", "code": "no_entry"})
    return entry


@router.put("/api/nba/dfs/slates/{day}/entry")
def nba_dfs_save(day: date, payload: dict = Body(...), x_device_id: str | None = Header(None)):
    owner = _owner(x_device_id)
    try:
        with closing(_db()) as connection:
            return entries.save_entry(connection, day, owner, payload.get("picks"), now=_now(),
                                      display_name=payload.get("display_name"))
    except entries.EntryError as exc:
        _refuse(exc)


@router.get("/api/nba/dfs/slates/{day}/live")
def nba_dfs_live(day: date, x_device_id: str | None = Header(None)):
    owner = _owner(x_device_id)
    try:
        with closing(_db()) as connection:
            return entries.live_entry(connection, day, owner, _now())
    except entries.EntryError as exc:
        _refuse(exc)


@router.get("/api/nba/dfs/slates/{day}/leaderboard")
def nba_dfs_leaderboard(day: date, limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0),
                        x_device_id: str | None = Header(None)):
    owner = _owner(x_device_id, required=False)
    try:
        with closing(_db()) as connection:
            return entries.leaderboard_view(connection, day, _now(), owner=owner, limit=limit, offset=offset)
    except entries.EntryError as exc:
        _refuse(exc)


@router.get("/api/nba/dfs/my-contests")
def nba_dfs_my_contests(x_device_id: str | None = Header(None)):
    owner = _owner(x_device_id)
    with closing(_db()) as connection:
        return entries.my_contests(connection, owner, _now())
