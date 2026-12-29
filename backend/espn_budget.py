"""Short-window ESPN admission shared by the API and host-side workers."""

import email.utils
import os
import sqlite3
import time
from contextlib import closing, contextmanager
from pathlib import Path


RATE = 30
RESERVED = 8
WINDOW = 60
COOLDOWN = 60
REFUSAL_WINDOW = 30

_picks = os.environ.get("LP_DB_PATH")
_data = Path(_picks).resolve().parent if _picks else Path(__file__).resolve().parent / "data"
DEFAULT_DB = _data / ".espn-request-budget.sqlite3"
DB = os.environ.get("LP_ESPN_BUDGET_DB") or DEFAULT_DB


def is_espn(host):
    return bool(host and (host == "espn.com" or host.endswith(".espn.com")))


@contextmanager
def _transaction(path):
    # Check and reserve under one lock, with no network work or sleep inside it.
    with closing(sqlite3.connect(path, timeout=0.05)) as conn, conn:
        conn.execute("""CREATE TABLE IF NOT EXISTS espn_requests (
            host TEXT NOT NULL, sent_at REAL NOT NULL)""")
        conn.execute("CREATE INDEX IF NOT EXISTS espn_requests_window ON espn_requests(host, sent_at)")
        conn.execute("""CREATE TABLE IF NOT EXISTS espn_refusals (
            host TEXT NOT NULL, path TEXT NOT NULL, refused_at REAL NOT NULL,
            PRIMARY KEY(host, path))""")
        conn.execute("""CREATE TABLE IF NOT EXISTS espn_cooldowns (
            host TEXT PRIMARY KEY, until_at REAL NOT NULL)""")
        conn.execute("BEGIN IMMEDIATE")
        yield conn


def reserve(path, host, interactive):
    """Return (seconds until next admission, reason), or zero for a reserved request."""
    with _transaction(path) as conn:
        now = time.time()
        cooldown = conn.execute("SELECT until_at FROM espn_cooldowns WHERE host=?", (host,)).fetchone()
        if cooldown and cooldown[0] > now:
            return cooldown[0] - now, "upstream cooldown"
        conn.execute("DELETE FROM espn_requests WHERE host=? AND sent_at<=?", (host, now - WINDOW))
        requests = conn.execute("SELECT sent_at FROM espn_requests WHERE host=? ORDER BY sent_at", (host,)).fetchall()
        limit = RATE if interactive else RATE - RESERVED
        if len(requests) >= limit:
            return requests[len(requests) - limit][0] + WINDOW - now, "shared request limit"
        conn.execute("INSERT INTO espn_requests VALUES(?, ?)", (host, now))
        return 0, None


def _retry_seconds(raw, now):
    if raw and raw.isascii() and raw.isdecimal() and len(raw) <= 10:
        return int(raw)
    if raw:
        try:
            return max(0, email.utils.parsedate_to_datetime(raw).timestamp() - now)
        except (TypeError, ValueError, OverflowError):
            pass
    return 0


def record_refusal(path, host, endpoint, status, retry_after):
    with _transaction(path) as conn:
        now = time.time()
        conn.execute("DELETE FROM espn_refusals WHERE host=? AND refused_at<=?", (host, now - REFUSAL_WINDOW))
        conn.execute("""INSERT INTO espn_refusals VALUES (?, ?, ?)
            ON CONFLICT(host, path) DO UPDATE SET refused_at=excluded.refused_at""", (host, endpoint, now))
        distinct_paths = conn.execute("SELECT count(*) FROM espn_refusals WHERE host=?", (host,)).fetchone()[0]
        retry_seconds = _retry_seconds(retry_after, now)
        if status == 429 or retry_seconds or distinct_paths >= 2:
            until = now + max(COOLDOWN, retry_seconds)
            conn.execute("""INSERT INTO espn_cooldowns VALUES (?, ?)
                ON CONFLICT(host) DO UPDATE SET until_at=max(until_at, excluded.until_at)""", (host, until))
