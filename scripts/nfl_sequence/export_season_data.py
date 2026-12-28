#!/usr/bin/env python3
"""Export the current-season rows a game-independent pack needs, so the run host needs no database.

A game-independent pack holds the model fitted on prior seasons only. At run time it blends in the
current season for the target game's cutoff (season_layers), and that blend reads these tables. The
export copies their current-season rows, plus the NFL player table the loaders join to, from a frozen
database into one small read-only SQLite file. Every game of the season reads the same export; each
game's cutoff is applied by the model's own loaders, so the export may hold games played after it.

    python3 scripts/nfl_sequence/export_season_data.py --db FROZEN.sqlite --season 2026 --out season-2026.sqlite
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import tempfile

# (table, row filter): the tables season_layers and its loaders read, in every current model commit.
TABLES = (
    ("nfl_schedule", "season = :season"),
    ("nfl_pbp", "season = :season"),
    ("nfl_hist_ftn_charting", "season = :season"),
    ("players", "league = 'nfl'"),
)
SCHEMA = "lp-slc-season-data-1"


def sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def export(db, season, out):
    out = Path(out)
    if out.exists():
        raise FileExistsError(out)
    source = sqlite3.connect(Path(db).resolve(strict=True).as_uri() + "?mode=ro", uri=True)
    counts = {}
    with tempfile.TemporaryDirectory(dir=out.parent) as temp:
        candidate = Path(temp) / out.name
        target = sqlite3.connect(candidate)
        try:
            for table, where in TABLES:
                ddl = source.execute("SELECT sql FROM sqlite_master WHERE type = 'table' AND name = ?",
                                     (table,)).fetchone()
                if ddl is None:
                    raise ValueError("SOURCE_TABLE_MISSING: " + table)
                target.execute(ddl[0])
                columns = [row[1] for row in source.execute(f"PRAGMA table_info({table})")]
                rows = source.execute(f"SELECT {', '.join(columns)} FROM {table} WHERE {where} ORDER BY rowid",
                                      {"season": int(season)})
                marks = ", ".join("?" for _ in columns)
                target.executemany(f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({marks})", rows)
                counts[table] = target.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            if not counts["nfl_schedule"] or not counts["nfl_pbp"]:
                raise ValueError("SEASON_HAS_NO_ROWS: %s" % season)
            target.commit()
            target.execute("VACUUM")
        finally:
            target.close()
            source.close()
        os.link(candidate, out)
    manifest = {"schema": SCHEMA, "season": int(season), "source_db": str(Path(db).resolve()),
                "tables": {table: {"filter": where, "rows": counts[table]} for table, where in TABLES},
                "path": out.name, "sha256": sha256(out)}
    Path(str(out) + ".json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    return manifest


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--db", required=True, type=Path, help="frozen source database")
    ap.add_argument("--season", required=True, type=int)
    ap.add_argument("--out", required=True, type=Path, help="new SQLite path; never overwritten")
    args = ap.parse_args(argv)
    print(json.dumps(export(args.db, args.season, args.out), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
