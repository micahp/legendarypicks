from __future__ import annotations

"""Device pick ledger. The shared schedule determines the deadline for every mutation."""

import os
import sqlite3
import time
from typing import Optional

from fastapi import APIRouter, Header, Query, Request
from fastapi.responses import JSONResponse

from .slate_state import open_pick_start
from .slate import esports_upcoming
from .results_store import _load_results_store

# Resolve the DB path exactly like the surrounding backend does.
_DB = os.environ.get("LP_DB_PATH") or os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "..", "..", "data", "picks.db"
)

# Settlement tunables.
# Points for a winning call: base 1 + a contrarian bonus that grows the FEWER people were on your
# (winning) side — difficulty from crowd disagreement, never a model probability. A lock pays ~1, a
# call almost nobody made pays ~2. Losing pays 0; a void pays nothing and doesn't touch the record.
_CONTRARIAN_K = 1.0
# A match that finished with no obtainable winner (ENDED_UNKNOWN / resultUnknown) is NOT voided
# immediately — a result can still land late (e.g. a delayed Kalshi settle). Only void past this
# grace window, so we never prematurely void a pick that was actually a win or loss.
_VOID_GRACE_MS = 2 * 86400 * 1000


def _conn():
    c = sqlite3.connect(_DB)
    c.row_factory = sqlite3.Row
    return c


def _init_db():
    """Create the ledger table + index once, never crashing the app on failure."""
    try:
        c = _conn()
        try:
            c.execute(
                """
                CREATE TABLE IF NOT EXISTS esports_picks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    device_id TEXT NOT NULL,
                    match_key TEXT NOT NULL,
                    side TEXT NOT NULL CHECK (side IN ('A','B')),
                    created_at INTEGER NOT NULL,
                    lock_at INTEGER,
                    settled_at INTEGER,
                    result TEXT,
                    points REAL,
                    crowd_share_at_lock REAL,
                    UNIQUE(device_id, match_key)
                )
                """
            )
            c.execute(
                "CREATE INDEX IF NOT EXISTS idx_esports_picks_match ON esports_picks(match_key)"
            )
            c.commit()
        finally:
            c.close()
    except Exception:
        # A failed ledger create must never bring down the whole app.
        pass


_init_db()

router = APIRouter()


def _json(payload, status: int = 200) -> JSONResponse:
    return JSONResponse(content=payload, status_code=status)


def _device_id(x_device_id: Optional[str]) -> Optional[str]:
    """Return a stripped device id, or None if missing/empty."""
    if not x_device_id:
        return None
    d = x_device_id.strip()
    return d or None


def _signed_streak(results):
    """Signed run length of the most recent consecutive same-result rows.

    `results` is an iterable of result strings ('win'|'loss'|'void') ordered by
    settled_at DESC. 'void' rows are ignored. E.g. 3 wins -> 3, 2 losses -> -2,
    none -> 0.
    """
    seq = [r for r in results if r in ("win", "loss")]
    if not seq:
        return 0
    first = seq[0]
    sign = 1 if first == "win" else -1
    n = 0
    for r in seq:
        if r == first:
            n += 1
        else:
            break
    return sign * n


def _tally(c, match_key):
    """(countA, countB, total) of ALL picks on a match — the crowd at settlement time."""
    counts = {"A": 0, "B": 0}
    for r in c.execute(
        "SELECT side, COUNT(*) AS n FROM esports_picks WHERE match_key=? GROUP BY side",
        (match_key,),
    ).fetchall():
        counts[r["side"]] = r["n"]
    a, b = counts["A"], counts["B"]
    return a, b, a + b


def settle_finished() -> int:
    """Settle unsettled picks whose match now has a definite winner in the durable results store.

    The pick `match_key` IS the slate identity key (teamA||teamB||title||league), which is also the
    results-store's top-level key — so this is a direct lookup, no reconstruction. Only a DEFINITE
    'a'/'b' winner settles a pick to win/loss; a finished-but-resultUnknown match is left OPEN until
    a real result lands, and only voided after `_VOID_GRACE_MS` (never prematurely). Idempotent
    (touches only `settled_at IS NULL` rows) and never raises. Returns the number of picks settled.
    """
    now = int(time.time() * 1000)
    settled = 0
    try:
        c = _conn()
        try:
            open_keys = [
                r["match_key"] for r in c.execute(
                    "SELECT DISTINCT match_key FROM esports_picks WHERE settled_at IS NULL"
                ).fetchall()
            ]
            if not open_keys:
                return 0
            store = _load_results_store()
            for mk in open_keys:
                v = store.get(mk)
                if not v or not v.get("finished"):
                    continue  # not finished yet
                winner = v.get("winner")
                if winner in ("a", "b"):
                    win_side = winner.upper()
                    a, b, total = _tally(c, mk)
                    share = {"A": (a / total if total else None), "B": (b / total if total else None)}
                    for r in c.execute(
                        "SELECT id, side FROM esports_picks WHERE match_key=? AND settled_at IS NULL",
                        (mk,),
                    ).fetchall():
                        won = r["side"] == win_side
                        s = share.get(r["side"])
                        pts = (1.0 + _CONTRARIAN_K * (1.0 - (s if s is not None else 1.0))) if won else 0.0
                        c.execute(
                            "UPDATE esports_picks SET settled_at=?, result=?, points=?, "
                            "crowd_share_at_lock=? WHERE id=?",
                            (now, "win" if won else "loss", pts, s, r["id"]),
                        )
                        settled += 1
                elif (v.get("resultUnknown") and v.get("finishedAt")
                      and (now - int(v["finishedAt"])) > _VOID_GRACE_MS):
                    for r in c.execute(
                        "SELECT id FROM esports_picks WHERE match_key=? AND settled_at IS NULL",
                        (mk,),
                    ).fetchall():
                        c.execute(
                            "UPDATE esports_picks SET settled_at=?, result='void', points=NULL, "
                            "crowd_share_at_lock=NULL WHERE id=?",
                            (now, r["id"]),
                        )
                        settled += 1
                # else: finished, winner not yet known, still within grace -> leave OPEN.
            c.commit()
        finally:
            c.close()
    except Exception:
        pass
    return settled


def _open_deadline(match_key, now):
    # The legacy key omits start time. Never guess between two rematches.
    rows = [m for m in esports_upcoming().get("matches", []) if m.get("matchKey") == match_key]
    return open_pick_start(rows[0], now) if len(rows) == 1 else None


@router.post("/api/esports/picks")
async def post_pick(request: Request, x_device_id: Optional[str] = Header(None)):
    device_id = _device_id(x_device_id)
    if not device_id:
        return _json({"error": "device id required"}, status=400)

    try:
        data = await request.json()
    except Exception:
        data = {}
    if not isinstance(data, dict):
        data = {}

    match_key = data.get("matchKey")
    side = data.get("side")

    if not match_key or not str(match_key).strip():
        return _json({"error": "matchKey required"}, status=400)
    if side not in ("A", "B"):
        return _json({"error": "side must be A or B"}, status=400)

    match_key = str(match_key).strip()
    c = _conn()
    try:
        c.execute("BEGIN IMMEDIATE")
        now = int(time.time() * 1000)
        lock_at = _open_deadline(match_key, now)
        if lock_at is None:
            return _json({"error": "picks closed"}, status=409)
        row = c.execute(
            "SELECT settled_at, lock_at FROM esports_picks WHERE device_id=? AND match_key=?",
            (device_id, match_key),
        ).fetchone()
        if row is not None and row["lock_at"] is not None and row["lock_at"] <= now:
            return _json({"error": "picks closed"}, status=409)
        if row is not None and row["settled_at"] is not None:
            return _json({"error": "already settled"}, status=409)

        # INSERT OR REPLACE so an unsettled existing pick is overwritten with the
        # new side/lock_at and a fresh created_at. A settled row never reaches
        # here (returned 409 above).
        c.execute(
            """INSERT OR REPLACE INTO esports_picks
               (device_id, match_key, side, created_at, lock_at,
                settled_at, result, points, crowd_share_at_lock)
               VALUES (?, ?, ?, ?, ?, NULL, NULL, NULL, NULL)""",
            (device_id, match_key, side, now, lock_at),
        )
        c.commit()
    finally:
        c.close()

    return _json({"matchKey": match_key, "side": side, "lockAt": lock_at, "createdAt": now})


@router.delete("/api/esports/picks")
async def delete_pick(
    matchKey: Optional[str] = Query(None),
    x_device_id: Optional[str] = Header(None),
):
    device_id = _device_id(x_device_id)
    if not device_id:
        return _json({"error": "device id required"}, status=400)
    if not matchKey or not str(matchKey).strip():
        return _json({"error": "matchKey required"}, status=400)
    match_key = str(matchKey).strip()

    c = _conn()
    try:
        c.execute("BEGIN IMMEDIATE")
        now = int(time.time() * 1000)
        if _open_deadline(match_key, now) is None:
            return _json({"error": "picks closed"}, status=409)
        res = c.execute(
            "DELETE FROM esports_picks WHERE device_id=? AND match_key=? AND settled_at IS NULL "
            "AND (lock_at IS NULL OR lock_at > ?)",
            (device_id, match_key, now),
        )
        c.commit()
        deleted = (res.rowcount or 0) > 0
    finally:
        c.close()

    return _json({"deleted": deleted})


@router.get("/api/esports/picks/me")
async def get_my_picks(x_device_id: Optional[str] = Header(None)):
    device_id = _device_id(x_device_id)
    if not device_id:
        return _json({"error": "device id required"}, status=400)

    settle_finished()  # lazy: settle anything newly finished before showing this device its record
    c = _conn()
    try:
        rows = c.execute(
            "SELECT match_key, side, created_at, lock_at, settled_at, result, points "
            "FROM esports_picks WHERE device_id=? ORDER BY created_at DESC",
            (device_id,),
        ).fetchall()
        picks = [
            {
                "matchKey": r["match_key"],
                "side": r["side"],
                "createdAt": r["created_at"],
                "lockAt": r["lock_at"],
                "settledAt": r["settled_at"],
                "result": r["result"],
                "points": r["points"],
            }
            for r in rows
        ]

        wins = losses = voids = 0
        for r in c.execute(
            "SELECT result FROM esports_picks WHERE device_id=? AND settled_at IS NOT NULL",
            (device_id,),
        ).fetchall():
            res = r["result"]
            if res == "win":
                wins += 1
            elif res == "loss":
                losses += 1
            elif res == "void":
                voids += 1

        seq = [
            r["result"]
            for r in c.execute(
                "SELECT result FROM esports_picks "
                "WHERE device_id=? AND settled_at IS NOT NULL AND result IN ('win','loss') "
                "ORDER BY settled_at DESC",
                (device_id,),
            ).fetchall()
        ]
        streak = _signed_streak(seq)
    finally:
        c.close()

    return _json(
        {
            "picks": picks,
            "record": {"wins": wins, "losses": losses, "voids": voids, "streak": streak},
        }
    )


@router.get("/api/esports/crowd")
async def get_crowd(matchKey: Optional[str] = Query(None)):
    if not matchKey or not str(matchKey).strip():
        return _json({"error": "matchKey required"}, status=400)
    match_key = str(matchKey).strip()

    c = _conn()
    try:
        counts = {"A": 0, "B": 0}
        for r in c.execute(
            "SELECT side, COUNT(*) AS n FROM esports_picks WHERE match_key=? GROUP BY side",
            (match_key,),
        ).fetchall():
            counts[r["side"]] = r["n"]
        a = counts["A"]
        b = counts["B"]
        total = a + b
        shareA = (a / total) if total else None
    finally:
        c.close()

    return _json({"countA": a, "countB": b, "total": total, "shareA": shareA})


@router.get("/api/esports/leaderboard")
async def get_leaderboard(window: str = Query("season")):
    settle_finished()  # lazy: keep the board current at read time
    c = _conn()
    try:
        rows = c.execute(
            """
            SELECT device_id,
                   COALESCE(SUM(CASE WHEN result='win' THEN 1 ELSE 0 END), 0) AS wins,
                   COALESCE(SUM(CASE WHEN result='loss' THEN 1 ELSE 0 END), 0) AS losses,
                   COALESCE(SUM(CASE WHEN result IN ('win','loss')
                                     THEN COALESCE(points, 0) ELSE 0 END), 0) AS points
            FROM esports_picks
            WHERE settled_at IS NOT NULL
            GROUP BY device_id
            ORDER BY wins DESC, COALESCE(points, 0) DESC
            LIMIT 50
            """
        ).fetchall()

        # Signed streak per device (most recent consecutive win/loss run).
        seq_by_device = {}
        for r in c.execute(
            "SELECT device_id, result FROM esports_picks "
            "WHERE settled_at IS NOT NULL AND result IN ('win','loss') ORDER BY settled_at DESC"
        ).fetchall():
            seq_by_device.setdefault(r["device_id"], []).append(r["result"])

        leaders = []
        for r in rows:
            seq = seq_by_device.get(r["device_id"], [])
            leaders.append(
                {
                    # A device identifier is also the guest collection credential.
                    "rank": len(leaders) + 1,
                    "wins": r["wins"],
                    "losses": r["losses"],
                    "streak": _signed_streak(seq),
                    "points": r["points"],
                }
            )
    finally:
        c.close()

    return _json({"leaders": leaders})


@router.post("/api/esports/picks/settle")
async def settle_endpoint():
    """Force a settlement pass (for a cron or manual trigger). Returns how many picks settled."""
    return _json({"settled": settle_finished()})
