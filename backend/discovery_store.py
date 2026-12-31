"""Discovery measurement and synced follows (docs/specifications/MOBILE-ONBOARDING.md).

Two things, both free of web-framework imports so they can be tested alone:

* Events: what a fan saw and did with introductions and follows, for the 7- and 30-day measure
  and the baseline-versus-activity comparison. Stored against a one-way hash of the device or
  account; idempotent by event id. Never a place, school, search text, stake or pick side: the
  allowed fields are listed below and everything else is dropped.
* Preferences: leagues, typed follows, hidden and muted suggestions and onboarding completion for
  a signed-in account, merged per key with the newest change winning (mobile/discovery.cjs
  mergeRemote is the same rule). Hometown, schools and activity stay on the device.
"""
from __future__ import annotations

import hashlib
import json
import re
import time
from typing import Any, Dict, Iterable, List, Optional, Tuple

EVENTS = frozenset((
    # onboarding
    "onboarding_start", "onboarding_screen", "fact_shown", "onboarding_complete",
    # introductions
    "intro_impression", "intro_open",
    # explicit choices
    "follow", "unfollow", "hide", "less", "mute", "unmute", "known",
    # engagement with an entity
    "open", "read", "watch", "research", "pick",
    # sessions, for returns
    "app_open",
))
SCREENS = frozenset(("Follow", "From", "Discover"))
EXITS = frozenset(("home", "skip"))
ARMS = frozenset(("baseline", "activity"))
VERSIONS = frozenset(("baseline-v1", "activity-v1"))
REASONS = frozenset(("place", "school", "season", "league", "related", "activity"))
SPORTS = frozenset(("football", "basketball", "hockey", "mma", "baseball", "soccer", "tennis", "esports"))
ENTITY = re.compile(r"^(athlete|team):[a-z]{2,8}:[\w .'’&-]{1,64}$|^league:[a-z]{2,8}$")
SAFE = re.compile(r"^[\w .:/@'’&-]{1,120}$")
FACT_OR_INTRO = re.compile(r"^[a-z0-9-]{1,40}$")
MAX_BATCH = 100


def owner_hash(device_id: Optional[str], account_id: Optional[str]) -> Optional[str]:
    """A signed-in account is one fan across phones; a guest is their device."""
    if account_id:
        return hashlib.sha256(("lp-discovery:account:" + str(account_id)).encode()).hexdigest()[:24]
    if device_id and 8 <= len(device_id) <= 128:
        return hashlib.sha256(("lp-discovery:device:" + device_id).encode()).hexdigest()[:24]
    return None


def _str(value: Any, pattern: re.Pattern, allowed: Optional[frozenset] = None) -> Optional[str]:
    if not isinstance(value, str) or not value:
        return None
    if allowed is not None:
        return value if value in allowed else None
    return value if pattern.match(value) else None


def _int(value: Any, low: int, high: int) -> Optional[int]:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    v = int(value)
    return v if low <= v <= high else None


def normalize(raw: Any, now_ms: int) -> Optional[Dict[str, Any]]:
    """One event with only the allowed fields, or None. Unknown names are refused, unknown fields
    are dropped, and a timestamp far from the server clock is replaced by the receive time."""
    if not isinstance(raw, dict):
        return None
    event = raw.get("action") if isinstance(raw.get("action"), str) else None
    if event not in EVENTS:
        return None
    event_id = _str(raw.get("id"), re.compile(r"^[\w-]{4,64}$"))
    if not event_id:
        return None
    at = _int(raw.get("at"), now_ms - 40 * 86400_000, now_ms + 3600_000) or now_ms
    intro = raw.get("intro")
    intro_id = intro.get("id") if isinstance(intro, dict) else intro
    reason = intro.get("reason") if isinstance(intro, dict) else raw.get("reason")
    rank = intro.get("rank") if isinstance(intro, dict) else raw.get("rank")
    version = intro.get("version") if isinstance(intro, dict) else raw.get("version")
    detail = {}
    screen = _str(raw.get("screen"), SAFE, SCREENS)
    if screen:
        detail["screen"] = screen
    exit_ = _str(raw.get("exit"), SAFE, EXITS)
    if exit_:
        detail["exit"] = exit_
    ms = _int(raw.get("ms"), 0, 86400_000)
    if ms is not None and event == "onboarding_complete":
        detail["ms"] = ms
    follows = _int(raw.get("follows"), 0, 500)
    if follows is not None and event == "onboarding_complete":
        detail["follows"] = follows
    fact = _str(raw.get("fact"), FACT_OR_INTRO)
    if fact and event == "fact_shown":
        detail["fact"] = fact
    return {
        "event_id": event_id,
        "event": event,
        "entity": _str(raw.get("entity"), ENTITY),
        "sport": _str(raw.get("sport"), SAFE, SPORTS),
        "surface": _str(raw.get("surface"), re.compile(r"^[a-z_]{1,32}$")),
        "content": _str(raw.get("content"), SAFE),
        "intro": _str(intro_id, FACT_OR_INTRO),
        "reason": _str(reason, SAFE, REASONS),
        "rank": _int(rank, 1, 100),
        "version": _str(version, SAFE, VERSIONS),
        "arm": _str(raw.get("arm"), SAFE, ARMS),
        "detail": json.dumps(detail, sort_keys=True) if detail else None,
        "occurred_at": at,
    }


COLUMNS = ("event_id", "owner_hash", "event", "entity", "sport", "surface", "content", "intro", "reason",
           "rank", "version", "arm", "detail", "occurred_at", "created_at")


def store(con, owner: str, events: Iterable[Any], now_ms: Optional[int] = None) -> Tuple[int, int]:
    """Insert what validates. Returns (stored, refused); a retried event id is not stored twice."""
    now_ms = now_ms or int(time.time() * 1000)
    stored = refused = 0
    for raw in list(events)[:MAX_BATCH]:
        row = normalize(raw, now_ms)
        if not row:
            refused += 1
            continue
        row["owner_hash"] = owner
        row["created_at"] = now_ms
        cur = con.execute(
            f"INSERT OR IGNORE INTO discovery_events({','.join(COLUMNS)}) VALUES({','.join('?' * len(COLUMNS))})",
            tuple(row[c] for c in COLUMNS))
        stored += cur.rowcount
    con.commit()
    return stored, refused


# ---- Preferences -------------------------------------------------------------------------------

LEAGUES = frozenset(("nfl", "nba", "nhl", "ufc", "mlb", "ncaaf", "mls", "ligamx", "tennis", "esports", "pwhl"))
SETS = ("followSet", "hideSet", "muteSet", "lessSet")
MAX_KEYS = 500


def _clean_set(value: Any, entity_keys: bool) -> Dict[str, Dict[str, Any]]:
    out: Dict[str, Dict[str, Any]] = {}
    if not isinstance(value, dict):
        return out
    for key, item in list(value.items())[:MAX_KEYS]:
        if not isinstance(key, str) or not isinstance(item, dict):
            continue
        if entity_keys and not ENTITY.match(key):
            continue
        if not entity_keys and not (FACT_OR_INTRO.match(key) or ENTITY.match(key)):
            continue
        at = _int(item.get("at"), 0, 10 ** 13)
        if at is None:
            continue
        row: Dict[str, Any] = {"on": bool(item.get("on")), "at": at}
        entity = item.get("entity")
        if entity_keys and isinstance(entity, dict):
            clean = {k: entity[k] for k in ("type", "league", "id", "name", "team", "detail", "teamId")
                     if isinstance(entity.get(k), str) and len(entity[k]) <= 80}
            if clean.get("type") in ("athlete", "team", "league") and clean.get("name"):
                row["entity"] = clean
        out[key] = row
    return out


def clean_preferences(value: Any) -> Dict[str, Any]:
    v = value if isinstance(value, dict) else {}
    leagues = [x for x in (v.get("leagues") or []) if x in LEAGUES] if isinstance(v.get("leagues"), list) else []
    return {
        "v": 2,
        "leagues": list(dict.fromkeys(leagues)),
        "leaguesAt": _int(v.get("leaguesAt"), 0, 10 ** 13) or 0,
        "completedAt": _int(v.get("completedAt"), 0, 10 ** 13) or 0,
        **{name: _clean_set(v.get(name), name == "followSet" or name == "muteSet") for name in SETS},
    }


def merge(old: Dict[str, Any], new: Dict[str, Any]) -> Dict[str, Any]:
    """Per key, the newest change wins; the newer league choice wins; completion keeps the first."""
    a, b = clean_preferences(old), clean_preferences(new)
    out = dict(a)
    for name in SETS:
        merged = dict(a[name])
        for key, item in b[name].items():
            if key not in merged or item["at"] > merged[key]["at"]:
                merged[key] = item
        out[name] = merged
    if b["leaguesAt"] > a["leaguesAt"] and b["leagues"]:
        out["leagues"], out["leaguesAt"] = b["leagues"], b["leaguesAt"]
    done = [t for t in (a["completedAt"], b["completedAt"]) if t > 0]
    out["completedAt"] = min(done) if done else 0
    return out


PREFERENCES_SQL = (
    "CREATE TABLE IF NOT EXISTS preferences(user_id TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE, "
    "payload TEXT NOT NULL, updated INTEGER NOT NULL)"
)


def read_preferences(c, user_id: str) -> Optional[Dict[str, Any]]:
    row = c.execute("SELECT payload FROM preferences WHERE user_id=?", (user_id,)).fetchone()
    return clean_preferences(json.loads(row[0])) if row else None


def save_preferences(c, user_id: str, incoming: Any, now: Optional[int] = None) -> Dict[str, Any]:
    merged = merge(read_preferences(c, user_id) or {}, incoming)
    c.execute("INSERT INTO preferences(user_id,payload,updated) VALUES(?,?,?) "
              "ON CONFLICT(user_id) DO UPDATE SET payload=excluded.payload, updated=excluded.updated",
              (user_id, json.dumps(merged, sort_keys=True), now or int(time.time())))
    return merged
