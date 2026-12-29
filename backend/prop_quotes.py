"""prop_quotes.py -- the one rule for "the line" a prop history counts.

Every surface that shows how a player did against a line (the Performance tab, player
history, the prop history audit) reads its line through here, so they cannot disagree
about which line was on offer.

THE RULE (docs/evaluation/prop-history-audit/2026-12-25/REPORT.md):

  * One unit is (game, player, base market, provider). A provider is a `props.source`.
  * The cutoff is the game's start. A line counts only if it was last seen before it.
  * If the provider's board was scraped again after the start, every still-posted line
    had its `captured_at` moved past the cutoff (the ingest refreshes rows in place), so
    the rows left before it are only lines pulled earlier. Such a unit does not count.
  * The main line is the two-sided line in the provider's LAST pregame capture whose
    de-vigged over probability is closest to 50%. Alternate-ladder rungs lose to it by
    construction. With no odds the capture must hold exactly one line.
  * The result is the settled result already stored for that exact line.

`player_quotes` then keeps ONE unit per game and market, taking providers in a fixed
order so the choice never depends on what the result turned out to be.
"""
from __future__ import annotations

import collections
import datetime as dt
from typing import Dict, Iterable, List, Optional, Tuple

UTC = dt.timezone.utc
USABLE = ("usable", "usable_push")

# Sportsbooks with two-sided prices first, then the DFS apps (one price, fixed lines),
# then Bovada, whose stored history is mostly unusable before 2026-12-26 (see client.py).
PROVIDER_ORDER = (
    "rotowire:draftkings-sb", "rotowire:fanduel-sb", "rotowire:betmgm-sb",
    "rotowire:caesars-sb",
)


def provider_rank(source: Optional[str]) -> Tuple[int, str]:
    source = source or ""
    if source in PROVIDER_ORDER:
        return (PROVIDER_ORDER.index(source), source)
    if source.startswith("rotowire:") and source.endswith("-sb"):
        return (10, source)
    if source.startswith("rotowire:"):
        return (20, source)
    if source == "bovada":
        return (30, source)
    return (40, source)


def parse_ts(value) -> Optional[dt.datetime]:
    if not value:
        return None
    text = str(value).strip().replace("Z", "+00:00")
    try:
        out = dt.datetime.fromisoformat(text)
    except ValueError:
        return None
    return out if out.tzinfo else out.replace(tzinfo=UTC)


def base_market(market: str) -> str:
    """`total_bases___player_slug` -> `total_bases`, the key the board groups by."""
    return str(market or "").split("___", 1)[0]


def implied(odds) -> Optional[float]:
    if odds is None:
        return None
    try:
        o = float(odds)
    except (TypeError, ValueError):
        return None
    if o == 0:
        return None
    return -o / (-o + 100.0) if o < 0 else 100.0 / (o + 100.0)


def devig_over(over_odds, under_odds) -> Optional[float]:
    io, iu = implied(over_odds), implied(under_odds)
    if io is None or iu is None or io + iu <= 0:
        return None
    return io / (io + iu)


def result_status(actual_value, hit, settled_at) -> str:
    """Same four states /api/props returns, so --db and --api agree row for row."""
    if hit is not None:
        return "graded"
    if actual_value is not None:
        return "push"
    if settled_at is not None:
        return "void"
    return "pending"


def choose_main_line(pregame: List[Dict]) -> Tuple[Optional[float], str, Dict]:
    """(line, reason, detail) from one unit's pregame rows. Line None means no main line.

    Only the provider's LAST pregame capture is considered: earlier lines were pulled
    before tip, so they were not on offer at the cutoff.
    """
    by_line = collections.defaultdict(dict)  # line -> side -> row
    for row in pregame:
        prior = by_line[row["line"]].get(row["side"])
        if prior is None or parse_ts(row["captured_at"]) > parse_ts(prior["captured_at"]):
            by_line[row["line"]][row["side"]] = row
    last_seen = {line: max(parse_ts(r["captured_at"]) for r in sides.values())
                 for line, sides in by_line.items()}
    newest = max(last_seen.values())
    final = [line for line, seen in last_seen.items() if seen == newest]
    detail = {"lines_pregame": len(by_line), "lines_in_last_capture": len(final),
              "last_capture": newest.isoformat()}
    if len(final) == 1:
        sides = by_line[final[0]]
        reason = "single_line" if len(sides) == 2 else "single_line_one_sided"
        return final[0], reason, detail
    two_sided = [line for line in final if {"over", "under"} <= set(by_line[line])]
    scored = []
    for line in two_sided:
        p = devig_over(by_line[line]["over"].get("odds"), by_line[line]["under"].get("odds"))
        if p is not None:
            scored.append((abs(p - 0.5), line))
    if not scored:
        return None, "several_lines_no_odds", detail
    scored.sort()
    if len(scored) > 1 and scored[0][0] == scored[1][0]:
        return None, "tie_for_main_line", detail
    detail["main_line_over_prob"] = round(0.5 + scored[0][0], 3)
    return scored[0][1], "closest_to_even", detail


def evaluate_unit(unit_rows: List[Dict], start: Optional[dt.datetime],
                  now: dt.datetime) -> Dict:
    """Verdict and quote for one unit's rows. Rows carry line, side, captured_at, odds,
    actual_value, result_status and optionally first_seen."""
    unit = {}
    if start is None:
        unit["verdict"] = "no_start_time"
        return unit
    unit["started"] = start <= now
    pregame = [r for r in unit_rows if parse_ts(r["captured_at"]) <= start]
    post = [r for r in unit_rows if parse_ts(r["captured_at"]) > start]
    pregame_lines = {r["line"] for r in pregame}
    unit["rows_after_cutoff"] = len(post)
    unit["rows_after_cutoff_settled"] = sum(
        1 for r in post if r["result_status"] in ("graded", "push"))
    # Bovada's first scrape after tip still carries much of the pregame board, so a
    # row last seen minutes after the start is not proof of an in-game line. Report
    # the split; neither half counts as a pregame quote.
    unit["rows_after_cutoff_over_30m"] = sum(
        1 for r in post if parse_ts(r["captured_at"]) > start + dt.timedelta(minutes=30))
    unit["lines_only_after_cutoff"] = len({r["line"] for r in post} - pregame_lines)
    if not pregame:
        unit["verdict"] = "after_cutoff_only"
        return unit
    if post:
        # The post-tip scrape overwrote captured_at on every line still posted, so the
        # rows left before the cutoff are a biased remnant (lines pulled earlier), and
        # the main line chosen from them would be wrong. Measured 2026-12-25: Tatum
        # points on 12-23 kept only 36.5 and 30.5 "before" tip while DraftKings had 26.5.
        unit["verdict"] = "overwritten_after_start"
        unit["lines_pregame"] = len(pregame_lines)
        return unit
    line, reason, detail = choose_main_line(pregame)
    unit.update(detail)
    unit["line_reason"] = reason
    if line is None:
        unit["verdict"] = "ambiguous_line"
        return unit
    chosen = [r for r in pregame if r["line"] == line]
    over = next((r for r in chosen if r["side"] == "over"), chosen[0])
    under = next((r for r in chosen if r["side"] == "under"), None)
    seen = max(parse_ts(r["captured_at"]) for r in chosen)
    firsts = [parse_ts(r["first_seen"]) for r in chosen if r.get("first_seen")]
    unit.update({
        "line": line, "over_odds": over.get("odds") if over["side"] == "over" else None,
        "under_odds": under.get("odds") if under else None,
        "last_seen": seen.isoformat(),
        "age_minutes": round((start - seen).total_seconds() / 60.0, 1),
        "first_seen": min(firsts).isoformat() if firsts else None,
        "actual_value": over.get("actual_value"),
    })
    statuses = {r["result_status"] for r in chosen}
    if "graded" in statuses:
        unit["verdict"] = "usable"
    elif "push" in statuses:
        unit["verdict"] = "usable_push"
    elif "void" in statuses:
        unit["verdict"] = "void"
    else:
        unit["verdict"] = "unsettled" if unit["started"] else "not_started"
    if unit["verdict"] in USABLE:
        graded = [r for r in chosen if r["result_status"] in ("graded", "push")]
        values = {r["actual_value"] for r in graded}
        unit["actual_value"] = graded[0]["actual_value"]
        unit["sides_disagree"] = len(values) > 1
        av = unit["actual_value"]
        unit["outcome"] = ("push" if av == line else "over" if av > line else "under")
    return unit


def player_quotes(con, player_id: int, market: Optional[str] = None,
                  now: Optional[dt.datetime] = None) -> List[Dict]:
    """One usable pregame quote per (game, base market) for a player, newest game first.

    A game where no provider has a usable quote is left out, never filled from a later or
    in-game line.
    """
    now = now or dt.datetime.now(UTC)
    # The cutoff is the real start where it is known (UFC/tennis, see actual_starts).
    from actual_starts import start_expr
    sql = """SELECT p.id, p.game_id, g.league, """ + start_expr(con) + """ AS start_time,
                    g.date AS game_date, p.market, p.line,
                    p.side, p.source, p.captured_at, p.odds,
                    r.actual_value, r.hit, r.settled_at
               FROM props p
               JOIN prop_games g ON g.id = p.game_id
               LEFT JOIN prop_results r ON r.prop_id = p.id
              WHERE p.player_id = ?"""
    params: list = [player_id]
    if market:
        sql += " AND (p.market = ? OR instr(p.market, ? || '___') = 1)"
        params.extend((market, market))
    units = collections.defaultdict(list)
    for r in con.execute(sql, params):
        row = dict(r)
        row["result_status"] = result_status(row["actual_value"], row["hit"], row["settled_at"])
        units[(row["game_id"], base_market(row["market"]), row["source"])].append(row)

    best: Dict[Tuple, Dict] = {}
    for (game_id, mkt, source), rows in units.items():
        start = parse_ts(rows[0]["start_time"])
        quote = evaluate_unit(rows, start, now)
        if quote.get("verdict") not in USABLE:
            continue
        quote.update({"game_id": game_id, "league": rows[0]["league"], "game_date": rows[0]["game_date"],
                      "start_time": rows[0]["start_time"], "market": mkt,
                      "provider": source,
                      "prop_ids": sorted(r["id"] for r in rows if r["line"] == quote["line"])})
        key = (game_id, mkt)
        if key not in best or provider_rank(source) < provider_rank(best[key]["provider"]):
            best[key] = quote
    return sorted(best.values(), key=lambda q: (q["start_time"] or "", q["game_id"]),
                  reverse=True)
