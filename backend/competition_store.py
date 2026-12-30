"""Account-owned competitions. Configure a dedicated SQLite database and OTP secret."""
import contextlib
import hashlib
import hmac
import os
import re
import secrets
import sqlite3
import time

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(id TEXT PRIMARY KEY, identity TEXT UNIQUE NOT NULL,
 display_name TEXT NOT NULL, created INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS challenges(id TEXT PRIMARY KEY, identity TEXT NOT NULL,
 digest TEXT NOT NULL, expires INTEGER NOT NULL, attempts INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS rate_events(bucket TEXT NOT NULL, created INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS rate_bucket ON rate_events(bucket,created);
CREATE TABLE IF NOT EXISTS sessions(digest TEXT PRIMARY KEY, user_id TEXT NOT NULL
 REFERENCES users(id) ON DELETE CASCADE, expires INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS snapshots(tournament TEXT PRIMARY KEY, fingerprint TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS entries(tournament TEXT NOT NULL, user_id TEXT NOT NULL
 REFERENCES users(id) ON DELETE CASCADE, picks TEXT NOT NULL, updated INTEGER NOT NULL,
 PRIMARY KEY(tournament,user_id));
CREATE TABLE IF NOT EXISTS groups(id TEXT PRIMARY KEY, tournament TEXT NOT NULL,
 name TEXT NOT NULL, owner TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
 invite_digest TEXT UNIQUE NOT NULL);
CREATE TABLE IF NOT EXISTS push_devices(token TEXT PRIMARY KEY, user_id TEXT NOT NULL
 REFERENCES users(id) ON DELETE CASCADE);
CREATE TABLE IF NOT EXISTS push_sent(token TEXT NOT NULL REFERENCES push_devices(token) ON DELETE CASCADE,
 event TEXT NOT NULL, PRIMARY KEY(token,event));
CREATE TABLE IF NOT EXISTS push_receipts(ticket TEXT PRIMARY KEY, token TEXT NOT NULL,
 event TEXT NOT NULL, accepted INTEGER NOT NULL, outcome TEXT,
 FOREIGN KEY(token,event) REFERENCES push_sent(token,event) ON DELETE CASCADE);
CREATE INDEX IF NOT EXISTS push_receipts_pending ON push_receipts(accepted) WHERE outcome IS NULL;
CREATE TABLE IF NOT EXISTS members(group_id TEXT NOT NULL REFERENCES groups(id) ON DELETE CASCADE,
 user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE, PRIMARY KEY(group_id,user_id));
CREATE TABLE IF NOT EXISTS preferences(user_id TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
 payload TEXT NOT NULL, updated INTEGER NOT NULL);
"""


def config():
    path = os.environ.get("LP_COMPETITION_DB")
    secret = os.environ.get("LP_AUTH_SECRET", "")
    if not path or len(secret) < 32:
        raise RuntimeError("Competition storage is not configured")
    return path, secret.encode()


@contextlib.contextmanager
def transaction():
    path, _ = config()
    c = sqlite3.connect(path, timeout=10, isolation_level=None)
    c.row_factory = sqlite3.Row
    try:
        c.execute("PRAGMA foreign_keys=ON")
        c.executescript(SCHEMA)
        c.execute("BEGIN IMMEDIATE")
        yield c
        c.commit()
    except BaseException:
        c.rollback()
        raise
    finally:
        c.close()


def digest(value):
    return hmac.new(config()[1], value.encode(), hashlib.sha256).hexdigest()


def identity(kind, value):
    value = value.strip()
    if kind == "email":
        value = value.lower()
        if len(value) > 254 or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", value):
            raise ValueError("Enter a valid email address")
    elif kind == "phone":
        if not re.fullmatch(r"\+[1-9][0-9]{7,14}", value):
            raise ValueError("Enter a phone number with country code, such as +1")
    else:
        raise ValueError("Unsupported sign-in method")
    return kind + ":" + value


def rate(c, bucket, limit, window, now):
    key = digest("rate:" + bucket)
    c.execute("DELETE FROM rate_events WHERE created < ?", (now - 86400,))
    n = c.execute("SELECT COUNT(*) FROM rate_events WHERE bucket=? AND created>?",
                  (key, now-window)).fetchone()[0]
    if n >= limit:
        return False
    c.execute("INSERT INTO rate_events VALUES (?,?)", (key, now))
    return True


def challenge(c, ident, now):
    ident_key = digest("identity:" + ident)
    c.execute("DELETE FROM challenges WHERE identity=? OR expires<=?", (ident_key, now))
    cid, code = secrets.token_urlsafe(24), f"{secrets.randbelow(1000000):06d}"
    c.execute("INSERT INTO challenges(id,identity,digest,expires) VALUES (?,?,?,?)",
              (cid, ident_key, digest(cid + ":" + code), now+600))
    return cid, code


def verify(c, cid, code, ident, now):
    row = c.execute("SELECT * FROM challenges WHERE id=?", (cid,)).fetchone()
    if not row or row["expires"] <= now or row["attempts"] >= 5:
        return None
    if not hmac.compare_digest(row["identity"], digest("identity:" + ident)):
        return None
    c.execute("UPDATE challenges SET attempts=attempts+1 WHERE id=?", (cid,))
    if not hmac.compare_digest(row["digest"], digest(cid + ":" + code)):
        return None
    c.execute("DELETE FROM challenges WHERE id=?", (cid,))
    user = c.execute("SELECT * FROM users WHERE identity=?", (row["identity"],)).fetchone()
    if not user:
        uid = secrets.token_urlsafe(18)
        c.execute("INSERT INTO users VALUES (?,?,?,?)", (uid, row["identity"], "Player", now))
    else:
        uid = user["id"]
    token = secrets.token_urlsafe(32)
    c.execute("INSERT INTO sessions VALUES (?,?,?)", (digest("session:" + token), uid, now+2592000))
    return token, uid


def user_for(c, token, now):
    if not token:
        return None
    return c.execute("""SELECT u.* FROM users u JOIN sessions s ON s.user_id=u.id
        WHERE s.digest=? AND s.expires>?""", (digest("session:" + token), now)).fetchone()


def invite(c, gid):
    token = secrets.token_urlsafe(24)
    c.execute("UPDATE groups SET invite_digest=? WHERE id=?", (digest("invite:" + token), gid))
    return token


def join(c, token, uid):
    g = c.execute("SELECT * FROM groups WHERE invite_digest=?", (digest("invite:" + token),)).fetchone()
    if not g:
        return None
    c.execute("INSERT OR IGNORE INTO members VALUES (?,?)", (g["id"], uid))
    return dict(g)
