#!/usr/bin/env python3
"""Load NHL forecast rows from a JSONL ledger into the nhl_forecasts table.

Used once to move the old JSONL ledger into the NHL model DB. Rows already in the
table with the same forecast_id and the same bytes are skipped. A row whose game and
model already have a different forecast is refused. Defaults to dry-run.
"""
from __future__ import annotations

import argparse
import json
import os
import sys

from nhl_model_store import (DEFAULT_DB, NHLModelError, ensure_schema, forecast_keys, forecast_records,
                             insert_forecasts, open_db)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ledger", help="JSONL forecast ledger to load")
    parser.add_argument("--db", default=os.environ.get("NHL_MODEL_DB_PATH", DEFAULT_DB))
    parser.add_argument("--apply", action="store_true", help="insert the rows")
    args = parser.parse_args(argv)
    if os.path.basename(os.path.realpath(args.db)) in {"picks.db", "picks.dev.db"}:
        raise SystemExit("refusing Legendary Picks database path: %s" % args.db)
    with open(args.ledger, encoding="utf-8") as handle:
        rows = [json.loads(line) for line in handle if line.strip()]
    con = open_db(args.db if args.apply else ":memory:")
    try:
        ensure_schema(con)
        if not args.apply:
            # A dry run checks against the live table read-only.
            live = open_db(args.db, readonly=True)
            try:
                stored = {r["forecast_id"]: r for r in forecast_records(live)}
            except Exception:
                stored = {}
            finally:
                live.close()
        else:
            stored = {r["forecast_id"]: r for r in forecast_records(con)}
        keys = {(int(r["game_id"]), str(r["model_name"])) for r in stored.values()}
        new, same = [], 0
        for row in rows:
            old = stored.get(row["forecast_id"])
            if old is not None:
                if old != row:
                    raise NHLModelError("forecast %s differs from the stored row" % row["forecast_id"])
                same += 1
                continue
            if (int(row["game_id"]), str(row["model_name"])) in keys:
                raise NHLModelError("game %s/%s already has a different forecast"
                                    % (row["game_id"], row["model_name"]))
            new.append(row)
        if args.apply:
            # One transaction per game keeps each three-model set whole.
            by_game: dict = {}
            for row in new:
                by_game.setdefault(str(row["game_id"]), []).append(row)
            for game_rows in by_game.values():
                insert_forecasts(con, game_rows)
            total = len(forecast_keys(con))
        else:
            total = len(keys) + len(new)
    except NHLModelError as exc:
        print("NHL forecast import failed: %s" % exc, file=sys.stderr)
        return 1
    finally:
        con.close()
    print("%s: %d ledger rows, %d already stored, %d new, %d forecasts in table after"
          % ("applied" if args.apply else "dry-run", len(rows), same, len(new), total))
    return 0


if __name__ == "__main__":
    sys.exit(main())
