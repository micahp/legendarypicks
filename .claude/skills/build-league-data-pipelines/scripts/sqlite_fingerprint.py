#!/usr/bin/env python3
"""Compute deterministic, read-only content fingerprints for SQLite tables."""

from __future__ import annotations

import argparse
import hashlib
import sqlite3
import sys
from pathlib import Path
from urllib.parse import quote


def _identifier(value: str) -> str:
    return '"' + value.replace('"', '""') + '"'


def _feed(hasher: "hashlib._Hash", value: object) -> None:
    if value is None:
        payload = b"N"
    elif isinstance(value, bytes):
        payload = b"B" + value
    else:
        payload = (
            type(value).__name__.encode("ascii")
            + b":"
            + str(value).encode("utf-8")
        )
    hasher.update(len(payload).to_bytes(8, "big"))
    hasher.update(payload)


def fingerprint(
    connection: sqlite3.Connection, table: str
) -> tuple[int, str]:
    exists = connection.execute(
        """SELECT 1 FROM sqlite_master
           WHERE type='table' AND name=?""",
        (table,),
    ).fetchone()
    if exists is None:
        raise ValueError(f"table does not exist: {table}")
    columns = [
        str(row[1])
        for row in connection.execute(
            f"PRAGMA table_info({_identifier(table)})"
        )
    ]
    if not columns:
        raise ValueError(f"table has no columns: {table}")
    selected = ",".join(_identifier(column) for column in columns)
    quoted_table = _identifier(table)
    try:
        rows = connection.execute(
            f"SELECT {selected} FROM {quoted_table} ORDER BY rowid"
        )
    except sqlite3.OperationalError:
        order = ",".join(_identifier(column) for column in columns)
        rows = connection.execute(
            f"SELECT {selected} FROM {quoted_table} ORDER BY {order}"
        )
    hasher = hashlib.sha256()
    count = 0
    for row in rows:
        count += 1
        for value in row:
            _feed(hasher, value)
    return count, hasher.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Print row counts and SHA-256 content fingerprints without "
            "opening a writable SQLite connection."
        )
    )
    parser.add_argument("database")
    parser.add_argument("tables", nargs="+")
    arguments = parser.parse_args()

    database = Path(arguments.database)
    if not database.is_absolute() or not database.is_file():
        parser.error("database must be an existing absolute file")
    uri = "file:" + quote(str(database), safe="/") + "?mode=ro"
    try:
        connection = sqlite3.connect(uri, uri=True)
        connection.execute("PRAGMA query_only=ON")
        try:
            for table in arguments.tables:
                count, digest = fingerprint(connection, table)
                print(f"{table}\t{count}\t{digest}")
        finally:
            connection.close()
    except (sqlite3.Error, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
