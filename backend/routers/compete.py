"""Passwordless accounts and shared CFP competitions."""
import json
import logging
import os
import sqlite3
import time
from contextlib import contextmanager
from typing import Literal

from fastapi import APIRouter, Header, HTTPException, Request, Response
from pydantic import BaseModel, Field

import bracket_challenge as bc
import discovery_store
import competition_delivery as delivery
import competition_store as store
from routers.brackets import db as bracket_db

router = APIRouter(prefix="/api/compete")
log = logging.getLogger("uvicorn.error")


@contextmanager
def transaction():
    try:
        with store.transaction() as c:
            yield c
    except (RuntimeError, sqlite3.Error) as exc:
        raise HTTPException(503, "Competition service unavailable") from exc


def user(c, authorization):
    token = authorization[7:] if authorization and authorization.startswith("Bearer ") else ""
    row = store.user_for(c, token, int(time.time()))
    if not row:
        raise HTTPException(401, "Sign in to continue")
    return row


def manifest():
    with bracket_db() as c:
        m = bc.load(c)
    if not m or m.get("state") != "official":
        raise HTTPException(409, "Official bracket unavailable")
    return m


def check_snapshot(c, m, freeze=False):
    fingerprint = store.digest("field:" + bc.dump({
        "id": m["id"], "lockAt": m["lockAt"],
        "teams": sorted((t["id"], t["seed"]) for t in m["teams"])
    }))
    row = c.execute("SELECT fingerprint FROM snapshots WHERE tournament=?", (m["id"],)).fetchone()
    if row and row["fingerprint"] != fingerprint:
        raise HTTPException(409, "Competition field changed. Contact the organizer.")
    if freeze and not row:
        c.execute("INSERT INTO snapshots VALUES (?,?)", (m["id"], fingerprint))


def display_name(value):
    value = value.strip()
    if not value or any(ord(ch) < 32 for ch in value) or value.casefold() == "legendary picks model":
        raise HTTPException(400, "Enter a valid display name")
    return value


class Start(BaseModel):
    kind: Literal["email", "phone"]
    value: str = Field(min_length=1, max_length=254)


class Verify(Start):
    challenge: str = Field(min_length=16, max_length=100)
    code: str = Field(pattern=r"^\d{6}$")


class Name(BaseModel):
    name: str = Field(min_length=1, max_length=40)


class GroupName(BaseModel):
    name: str = Field(min_length=1, max_length=60)


class Invite(BaseModel):
    token: str = Field(min_length=20, max_length=100)


class Entry(BaseModel):
    picks: dict[str, str] = Field(max_length=11)


def normalize(body):
    try:
        return store.identity(body.kind, body.value)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/auth/start")
def start(body: Start, request: Request, response: Response):
    response.headers["Cache-Control"] = "no-store"
    ident = normalize(body)
    if not delivery.available(body.kind):
        raise HTTPException(503, "Text codes are not available yet. Use email." if body.kind == "phone"
                            else "Email codes are not available yet.")
    now = int(time.time())
    ip = request.client.host if request.client else "unknown"
    with transaction() as c:
        allowed = store.rate(c, "ip:" + ip, 40, 600, now)
        if allowed:
            allowed = store.rate(c, "send:" + ident, 4, 600, now)
        if allowed:
            cid, code = store.challenge(c, ident, now)
    if not allowed:
        raise HTTPException(429, "Too many requests. Try again later.")
    sent_at = time.monotonic()
    try:
        delivery.send(ident, code)
    except Exception as exc:
        # The address is never logged; the method, error and time are enough to find the cause.
        log.warning("sign-in code delivery failed: kind=%s error=%s: %s after %.1fs",
                    body.kind, type(exc).__name__, exc, time.monotonic() - sent_at)
        with transaction() as c:
            c.execute("DELETE FROM challenges WHERE id=?", (cid,))
        raise HTTPException(503, "Code delivery unavailable. Try again later.") from exc
    return {"challenge": cid}


@router.post("/auth/verify")
def verify(body: Verify, request: Request, response: Response):
    response.headers["Cache-Control"] = "no-store"
    ident = normalize(body)
    now = int(time.time())
    ip = request.client.host if request.client else "unknown"
    with transaction() as c:
        allowed = store.rate(c, "verify:" + ip, 100, 600, now)
        result = store.verify(c, body.challenge, body.code, ident, now) if allowed else None
    if not allowed:
        raise HTTPException(429, "Too many attempts. Try again later.")
    if not result:
        raise HTTPException(400, "Invalid or expired code")
    return {"token": result[0]}


@router.get("/me")
def me(response: Response, authorization: str | None = Header(default=None)):
    response.headers["Cache-Control"] = "no-store"
    with transaction() as c:
        u = user(c, authorization)
        return {"id": u["id"], "name": u["display_name"]}


@router.patch("/me")
def rename(body: Name, authorization: str | None = Header(default=None)):
    name = display_name(body.name)
    with transaction() as c:
        u = user(c, authorization)
        c.execute("UPDATE users SET display_name=? WHERE id=?", (name, u["id"]))
    return {"name": name}


@router.post("/auth/logout")
def logout(authorization: str | None = Header(default=None)):
    with transaction() as c:
        user(c, authorization)
        c.execute("DELETE FROM sessions WHERE digest=?", (store.digest("session:" + authorization[7:]),))
    return {"ok": True}


@router.delete("/me")
def delete_account(authorization: str | None = Header(default=None)):
    with transaction() as c:
        u = user(c, authorization)
        # A renewing Legendary Pro subscription would keep charging an account that no longer
        # exists, so it has to be cancelled first (backend/billing_store.py).
        has_subs = c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='subscriptions'").fetchone()
        sub = c.execute("SELECT status, period_end, cancel_at_period_end FROM subscriptions WHERE user_id=?",
                        (u["id"],)).fetchone() if has_subs else None
        if sub and sub["status"] in ("active", "trialing", "past_due") and not sub["cancel_at_period_end"]:
            raise HTTPException(409, "Cancel Legendary Pro on the Pro page before deleting your account.")
        c.execute("DELETE FROM users WHERE id=?", (u["id"],))
    return {"ok": True}


# Leagues, follows, hidden and muted suggestions and onboarding completion for a signed-in fan,
# so they follow the account to another phone or the website (docs/specifications/MOBILE-ONBOARDING.md).
# Hometown, schools and activity history never leave the device. A PUT merges per key with the
# newest change winning, so two phones never undo each other's unfollow.
@router.get("/preferences")
def get_preferences(response: Response, authorization: str | None = Header(default=None)):
    response.headers["Cache-Control"] = "no-store"
    with transaction() as c:
        u = user(c, authorization)
        return {"preferences": discovery_store.read_preferences(c, u["id"])}


@router.put("/preferences")
async def put_preferences(request: Request, authorization: str | None = Header(default=None)):
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(400, "Preferences must be JSON")
    if not isinstance(body, dict) or body.get("v") != 2:
        raise HTTPException(400, "Unsupported preferences version")
    with transaction() as c:
        u = user(c, authorization)
        return {"preferences": discovery_store.save_preferences(c, u["id"], body)}


@router.get("/bracket")
def my_bracket(response: Response, authorization: str | None = Header(default=None)):
    response.headers["Cache-Control"] = "no-store"
    m = manifest()
    with transaction() as c:
        u = user(c, authorization)
        check_snapshot(c, m)
        row = c.execute("SELECT picks FROM entries WHERE tournament=? AND user_id=?",
                        (m["id"], u["id"])).fetchone()
        groups = [dict(r) for r in c.execute("""SELECT g.id,g.name,g.owner FROM groups g
          JOIN members m ON m.group_id=g.id WHERE m.user_id=? AND g.tournament=?""",
                                             (u["id"], m["id"]))]
        return {"picks": json.loads(row["picks"]) if row else None, "groups": groups,
                "open": bc.open_for_entries(m, bc.utcnow())}


@router.put("/bracket")
def save_bracket(body: Entry, authorization: str | None = Header(default=None)):
    m = manifest()
    with transaction() as c:
        u = user(c, authorization)
        if u["display_name"] == "Player":
            raise HTTPException(400, "Choose a display name first")
        if not bc.open_for_entries(m, bc.utcnow()):
            raise HTTPException(409, "Entries are locked")
        check_snapshot(c, m, freeze=True)
        try:
            bc.validate(bc.draw(m["teams"]), body.picks, True)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        c.execute("""INSERT INTO entries VALUES (?,?,?,?)
          ON CONFLICT(tournament,user_id) DO UPDATE SET picks=excluded.picks,updated=excluded.updated""",
                  (m["id"], u["id"], bc.dump(body.picks), int(time.time())))
    return {"ok": True}


@router.post("/groups", status_code=201)
def create_group(body: GroupName, authorization: str | None = Header(default=None)):
    m = manifest()
    name = body.name.strip()
    if not name or any(ord(ch) < 32 for ch in name):
        raise HTTPException(400, "Enter a valid group name")
    with transaction() as c:
        u = user(c, authorization)
        gid = os.urandom(18).hex()
        c.execute("INSERT INTO groups VALUES (?,?,?, ?,?)", (gid, m["id"], name, u["id"], gid))
        token = store.invite(c, gid)
        c.execute("INSERT INTO members VALUES (?,?)", (gid, u["id"]))
    return {"id": gid, "name": name, "invite": token}


@router.post("/groups/join")
def join_group(body: Invite, authorization: str | None = Header(default=None)):
    m = manifest()
    with transaction() as c:
        u = user(c, authorization)
        g = store.join(c, body.token, u["id"])
        if not g or g["tournament"] != m["id"]:
            raise HTTPException(404, "Invitation unavailable")
    return {"id": g["id"], "name": g["name"]}


@router.post("/groups/{gid}/invite")
def renew_invite(gid: str, authorization: str | None = Header(default=None)):
    with transaction() as c:
        u = user(c, authorization)
        g = c.execute("SELECT owner FROM groups WHERE id=?", (gid,)).fetchone()
        if not g or g["owner"] != u["id"]:
            raise HTTPException(404, "Group unavailable")
        token = store.invite(c, gid)
    return {"invite": token}


@router.get("/leaderboard")
def leaderboard(response: Response, group: str | None = None,
                authorization: str | None = Header(default=None)):
    response.headers["Cache-Control"] = "no-store"
    m = manifest()
    d, results = bc.draw(m["teams"]), m.get("results", {})
    locked = not bc.open_for_entries(m, bc.utcnow())
    with transaction() as c:
        u = user(c, authorization)
        check_snapshot(c, m)
        if group:
            member = c.execute("""SELECT 1 FROM members x JOIN groups g ON g.id=x.group_id
              WHERE x.user_id=? AND g.id=? AND g.tournament=?""", (u["id"], group, m["id"])).fetchone()
            if not member:
                raise HTTPException(404, "Group unavailable")
        rows = c.execute("""SELECT u.id,u.display_name,e.picks FROM entries e
           JOIN users u ON u.id=e.user_id WHERE e.tournament=? AND
           (? IS NULL OR EXISTS (SELECT 1 FROM members x WHERE x.user_id=u.id AND x.group_id=?))""",
                         (m["id"], group, group)).fetchall()
        scores = []
        for r in rows:
            picks = json.loads(r["picks"])
            scores.append({"id": r["id"], "name": r["display_name"], **bc.grade(d, picks, results),
                           "picks": picks if locked else None})
    if not group and m.get("model"):
        picks = bc.model_picks(d, m["model"]["probabilities"])
        scores.append({"id": "model", "name": "Legendary Picks model", **bc.grade(d, picks, results),
                       "picks": picks if locked else None})
    scores.sort(key=lambda x: (-x["score"], x["id"]))
    rank, last = 0, None
    for i, row in enumerate(scores):
        if row["score"] != last:
            rank, last = i+1, row["score"]
        row["rank"] = rank
    return {"locked": locked, "standings": scores}


class PushToken(BaseModel):
    token: str = Field(min_length=20, max_length=200, pattern=r"^(Expo|Exponent)PushToken\[[A-Za-z0-9_-]+\]$")


@router.put("/push")
def register_push(body: PushToken, authorization: str | None = Header(default=None)):
    with transaction() as c:
        u = user(c, authorization)
        c.execute("""DELETE FROM push_sent WHERE token=? AND EXISTS
          (SELECT 1 FROM push_devices WHERE token=? AND user_id!=?)""",
                  (body.token, body.token, u["id"]))
        c.execute("""INSERT INTO push_devices VALUES (?,?) ON CONFLICT(token)
          DO UPDATE SET user_id=excluded.user_id""", (body.token, u["id"]))
    return {"ok": True}


@router.delete("/push")
def unregister_push(body: PushToken, authorization: str | None = Header(default=None)):
    with transaction() as c:
        u = user(c, authorization)
        c.execute("DELETE FROM push_devices WHERE token=? AND user_id=?", (body.token, u["id"]))
    return {"ok": True}
