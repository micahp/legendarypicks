"""Append daily UTF-8 JSON Lines beside the configured picks file. No audit database."""
import datetime as dt
import fcntl
import json
import logging
import os
import sqlite3
import uuid
from pathlib import Path

log = logging.getLogger(__name__)
FIELDS = """built_at build_id position origin surface card_type league game_id matchup game_start_at
player_id player_name team headline body image_query image_url source_url image_provider image_player_id
image_type fallback_level failure_reason slots card_json""".split()
_last_cleanup = {}
failed_writes = 0


def timestamp():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def encode(value):
    return json.dumps(value, default=str, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def directory(path):
    return Path(str(path) + ".image-audit")


def destination(con):
    if os.getenv("LP_CARD_IMAGE_AUDIT") == "0" or not isinstance(con, sqlite3.Connection):
        return None
    # Workers can run with an explicit --db. Follow the open connection, including dev/prod.
    path = con.execute("PRAGMA database_list").fetchone()[2]
    return directory(path) if path else None


def expire(folder, today):
    if _last_cleanup.get(folder) == today:
        return
    cutoff = today - dt.timedelta(days=90)
    for file in folder.glob("????-??-??.jsonl"):
        try:
            day = dt.date.fromisoformat(file.stem)
        except ValueError:
            continue
        if day.isoformat() == file.stem and day < cutoff:
            file.unlink(missing_ok=True)
    _last_cleanup[folder] = today


def append(folder, events, at=None):
    global failed_writes
    if not folder or not events or os.getenv("LP_CARD_IMAGE_AUDIT") == "0":
        return
    try:
        at = at or timestamp()
        day = dt.date.fromisoformat(at[:10])
        block = ''.join(encode(dict(event, built_at=at)) + '\n' for event in events).encode()
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        with (folder / f"{day}.jsonl").open("a+b") as file:
            fcntl.flock(file, fcntl.LOCK_EX)
            # Isolate an interrupted last line without rewriting history.
            if file.seek(0, os.SEEK_END):
                file.seek(-1, os.SEEK_END)
                if file.read(1) != b"\n":
                    file.write(b"\n")
            file.write(block)
            file.flush()
    except Exception:
        failed_writes += 1
        log.exception("Image audit append failed")
        return
    try:
        expire(folder, dt.datetime.now(dt.timezone.utc).date())
    except OSError:
        log.exception("Image audit retention failed")


def record(folder, surface, rows, at, *, origin="recorded"):
    build_id = uuid.uuid4().hex
    append(folder, [dict(row, event="card", origin=origin, surface=surface, build_id=build_id,
                         position=i) for i, row in enumerate(rows)], at)


def followup(con, league, subject, **detail):
    try:
        kind, _, value = subject.partition(":")
        append(destination(con), [dict(event="worker", league=league, detail=detail,
                                       player_id=value if kind == "player" else None,
                                       team=value if kind == "team" else detail.get("team"))])
    except Exception:
        log.exception("Image worker audit failed")


def events(folder, start="", end="", errors=None):
    for file in sorted(folder.glob("????-??-??.jsonl"), reverse=True):
        if file.stem < start or (end and file.stem > end):
            continue
        try:
            stream = file.open("rb")
        except FileNotFoundError:
            continue
        with stream:
            # Snapshot the committed length, then release the writer while scanning.
            fcntl.flock(stream, fcntl.LOCK_SH)
            size = os.fstat(stream.fileno()).st_size
            fcntl.flock(stream, fcntl.LOCK_UN)
            while stream.tell() < size:
                try:
                    row = json.loads(stream.readline())
                    if not isinstance(row, dict) or row.get("event") not in ("card", "client", "worker"):
                        raise ValueError("Unknown audit event")
                    if not isinstance(row.get("built_at"), str):
                        raise ValueError("Missing timestamp")
                    if row["event"] == "card" and not all(k in row for k in FIELDS):
                        raise ValueError("Incomplete card")
                    if row["event"] == "worker" and not {"league", "player_id", "team"} <= row.keys():
                        raise ValueError("Incomplete worker event")
                    yield row
                except (ValueError, UnicodeError):
                    if errors is not None:
                        errors["bad"] += 1
                    log.warning("Unreadable image audit line in %s at %s", file.name, stream.tell())
