#!/usr/bin/env python3
"""audit_nfl_prop_markets.py -- can every NFL prop line we show be researched and graded?

Read-only. For each distinct NFL market it reports, across every provider: lines, players,
player-market pairs, how many pairs chart and how many games they chart, why a pair has
none, and whether settlement has a field for it. It asks the same function the site asks
(`routers.props.prop_history`), so a pass here means the chart draws.

    LP_DB_PATH=data/picks.db python3 audit_nfl_prop_markets.py [--since 2026-12-01]
    python3 audit_nfl_prop_markets.py --db data/picks.db --event 401873155 --pairs
    python3 audit_nfl_prop_markets.py --db data/picks.db --check      # exit 1 on a finding

--check fails on:
  * a market with no chart field or no settlement field, unless UNSUPPORTED names it and
    says why. This is what catches a market a book added yesterday;
  * a mapped market nobody has any history in: the map names a key the logs do not hold;
  * a pair with no history although the player's stat rows hold the market's field;
  * a game listed twice in one history, or a game in it that has not been played.
"""
import argparse
import collections
import datetime as dt
import json
import os
import sqlite3
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
# market -> why it cannot chart or settle. The reason must be about the statistic.
UNSUPPORTED = {}
EMPTY_SCOPE = "no NFL props in range: nothing was checked"


def _bare(name):
    """A name without punctuation or a generation suffix."""
    words = "".join(c for c in name.lower() if c.isalnum() or c == " ").split()
    return " ".join(w for w in words if w not in ("jr", "sr", "ii", "iii", "iv"))


def measure(db, since=None, event=None, *, allow_empty_offseason=False):
    os.environ["LP_DB_PATH"] = db
    import routers.props as reader
    from core_markets import _MARKET_STAT_KEY, _base_market
    from settlement.market_mapping import NFL_LOG_MARKETS, normalize_market, resolve_market

    def connect():
        con = sqlite3.connect("file:{}?mode=ro".format(db), uri=True, timeout=60)
        con.row_factory = sqlite3.Row
        return con

    con = connect()
    where, args = "g.league='nfl'", []
    if since:
        where, args = where + " AND g.date>=?", args + [since]
    if event:
        where, args = where + " AND g.espn_event_id=?", args + [event]
    rows = con.execute(
        "SELECT p.market, p.source, p.player_id, MIN(p.line) line, COUNT(*) n, "
        "SUM(g.final_home IS NOT NULL) finished, SUM(r.prop_id IS NOT NULL) graded "
        "FROM props p JOIN prop_games g ON g.id=p.game_id LEFT JOIN prop_results r ON r.prop_id=p.id "
        "WHERE " + where + " GROUP BY p.market, p.source, p.player_id", args).fetchall()
    players = {r["id"]: r for r in con.execute("SELECT id, name, espn_id, nfl_gsis_id FROM players")}
    held = collections.defaultdict(set)
    ids = {r["player_id"] for r in rows}
    for r in con.execute("SELECT player_id, stats FROM player_game_logs WHERE league='nfl'"):
        if r["player_id"] in ids:
            held[r["player_id"]].update(json.loads(r["stats"]))
    # A second row for one person: the props sit on "Omar Cooper", the stats on "Omar Cooper Jr.".
    with_stats = collections.defaultdict(set)
    for r in con.execute("SELECT DISTINCT p.id, p.name FROM players p JOIN player_game_logs l "
                         "ON l.player_id=p.id AND l.league='nfl' WHERE p.league='nfl' AND l.season>=?",
                         (dt.date.today().year - 1,)):
        with_stats[_bare(r["name"])].add(r["id"])
    con.close()

    chart_map = _MARKET_STAT_KEY["nfl"]
    today = dt.date.today().isoformat()
    markets, pairs = {}, {}
    for r in rows:
        name = _base_market(r["market"])
        m = markets.setdefault(name, dict(
            market=name, lines=0, providers=set(), finished=0, graded=0, chart=name in chart_map,
            settles=normalize_market(r["market"]) in NFL_LOG_MARKETS
            or resolve_market("nfl", r["market"]) is not None))
        m["lines"] += r["n"]
        m["finished"] += r["finished"] or 0
        m["graded"] += r["graded"] or 0
        m["providers"].add(r["source"])
        pairs.setdefault((name, r["player_id"]), (r["market"], r["line"]))

    problems, detail = [], []
    old_db, reader._db = reader._db, connect
    try:
        for (name, pid), (raw, line) in sorted(pairs.items()):
            games = reader.prop_history(
                player_id=pid, market=raw, line=line, side="over", league="nfl",
                season=None, without=None, with_=None).get("games") or []
            dates = [g["date"] for g in games]
            who, why = players.get(pid), None
            if not games:
                keys = chart_map.get(name) or []
                keys = {keys} if isinstance(keys, str) else set(keys)
                why = ("unmapped market" if name not in chart_map else
                       "field stored but not charted" if keys & held[pid] else
                       "has stat rows, none for this market" if held[pid] else
                       "stats are on another row for this name" if who is not None
                       and with_stats[_bare(who["name"])] else
                       "no publisher id for the player" if who is None or not (
                           who["espn_id"] or who["nfl_gsis_id"]) else
                       "no NFL stat row at all")
                if why == "field stored but not charted":
                    problems.append("{}: player {} has {} in his logs and no chart".format(
                        name, pid, sorted(keys & held[pid])))
            if len(set(dates)) != len(dates):
                problems.append("{}: player {} has a game twice".format(name, pid))
            if any(d >= today for d in dates):
                problems.append("{}: player {} has a game dated {}".format(name, pid, max(dates)))
            detail.append(dict(market=name, player_id=pid, player=who["name"] if who else None,
                               games=len(games), why=why))
    finally:
        reader._db = old_db

    for name, m in markets.items():
        mine = [d for d in detail if d["market"] == name]
        m.update(providers=sorted(m["providers"]), pairs=len(mine),
                 charted=sum(d["games"] > 0 for d in mine),
                 ten_games=sum(d["games"] >= 10 for d in mine),
                 median_games=sorted(d["games"] for d in mine)[len(mine) // 2],
                 no_history=dict(collections.Counter(d["why"] for d in mine if d["why"])))
        if name in UNSUPPORTED:
            continue
        if not m["chart"]:
            problems.append("{}: no chart field ({} lines, {} players)".format(name, m["lines"], len(mine)))
        elif not m["charted"]:
            problems.append("{}: mapped, and not one of {} players has history".format(name, len(mine)))
        if not m["settles"]:
            problems.append("{}: no settlement field ({} lines)".format(name, m["lines"]))
    if not markets:
        # Only the scheduled recent-window check can accept expected offseason
        # silence. An explicit event or an empty historical audit still fails.
        date = dt.date.fromisoformat(today)
        start = dt.date.fromisoformat(since) if since and allow_empty_offseason else None
        offseason = (start is not None and not event and start.year == date.year
                     and 3 <= start.month <= date.month <= 7)
        if not offseason:
            problems.append(EMPTY_SCOPE)
    return dict(db=db, markets=sorted(markets.values(), key=lambda m: -m["lines"]), pairs=detail,
                problems=sorted(problems))


def render(result):
    ms = result["markets"]
    print("NFL prop markets in {}".format(result["db"]))
    row = "  {:<34}{:>8}{:>5}{:>7}{:>9}{:>6}{:>8}{:>10}{:>9}{}"
    print(row.format("market", "lines", "src", "pairs", "charted", "10+", "median", "finished", "graded", ""))
    for m in ms:
        flags = [w for w, ok in (("NO-CHART", m["chart"]), ("NO-SETTLEMENT", m["settles"])) if not ok]
        print(row.format(m["market"], m["lines"], len(m["providers"]), m["pairs"], m["charted"],
                         m["ten_games"], m["median_games"], m["finished"], m["graded"],
                         "".join("  " + f for f in flags)))
    print("  {} markets, {} lines, {} of {} player-market pairs charted".format(
        len(ms), sum(m["lines"] for m in ms), sum(m["charted"] for m in ms), sum(m["pairs"] for m in ms)))
    why = collections.Counter()
    for m in ms:
        why.update(m["no_history"])
    for reason, n in why.most_common():
        print("    {:>5}  {}".format(n, reason))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--db", default=os.environ.get("LP_DB_PATH") or os.path.join(HERE, "data", "picks.db"))
    ap.add_argument("--since", help="only games on or after this date")
    ap.add_argument("--event", help="only this ESPN event id")
    ap.add_argument("--pairs", action="store_true", help="list every pair with no history")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--check", action="store_true", help="exit 1 if anything is wrong")
    ap.add_argument("--allow-empty-offseason", action="store_true",
                    help="accept an empty recent window inside the March–July offseason")
    args = ap.parse_args(argv)
    if not os.path.isfile(args.db):
        print("no database at {}".format(args.db), file=sys.stderr)
        return 2
    result = measure(os.path.abspath(args.db), args.since, args.event,
                     allow_empty_offseason=args.allow_empty_offseason)
    if args.json:
        print(json.dumps(result, indent=1))
    else:
        render(result)
        for d in result["pairs"] if args.pairs else ():
            if d["why"]:
                print("    {:<34}{:<28}{}".format(d["market"], d["player"] or d["player_id"], d["why"]))
        print("  {} problem(s)".format(len(result["problems"])))
        for problem in result["problems"][:60]:
            print("    " + problem)
    return 1 if args.check and result["problems"] else 0


if __name__ == "__main__":
    sys.exit(main())
