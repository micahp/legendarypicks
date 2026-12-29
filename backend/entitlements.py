"""Who may read full prop history: Legendary Pro accounts, and everyone for today's free cards.

docs/STRATEGY-monetization.md: keep every player and market visible and searchable, unlock three
to five complete research cards a day for everyone, and sell the rest. The homepage edition
(home_edition.build) picks the free cards and records them here, so the cards the homepage shows
as free are exactly the ones the history API serves to a guest.

The gate is off unless LP_PRO_GATE=1. Until checkout is live, every surface keeps working as it
does today; turning the gate on is the switch that makes history a Pro feature.
Spec: docs/specifications/PRO-CHECKOUT.md.
"""
from __future__ import annotations

import datetime as dt
import os
import time
from typing import Iterable, Optional

try:
    from zoneinfo import ZoneInfo
    _CT = ZoneInfo("America/Chicago")
except Exception:  # pragma: no cover
    _CT = dt.timezone(dt.timedelta(hours=-6))


def gate_on() -> bool:
    return os.environ.get("LP_PRO_GATE", "").strip() == "1"


def ct_day(now: Optional[dt.datetime] = None) -> str:
    """The homepage's day (home_edition.ct_day): Central time."""
    return (now or dt.datetime.now(dt.timezone.utc)).astimezone(_CT).date().isoformat()


def _base(market: str) -> str:
    return (market or "").split("___")[0].lower()


def _ensure(con) -> None:
    con.execute("""CREATE TABLE IF NOT EXISTS free_research_cards(
        day TEXT NOT NULL, league TEXT NOT NULL, player_id INTEGER NOT NULL, market TEXT NOT NULL,
        line REAL, first_seen TEXT NOT NULL, PRIMARY KEY(day, league, player_id, market))""")


def record_free_cards(con, cards: Iterable[dict], now: dt.datetime) -> None:
    """Remember every card the homepage showed as free today. As games start the edition moves
    to other leads, so a day's set is the union of what was shown; a card once free stays free
    for the rest of that day, because a reader may have followed its link."""
    _ensure(con)
    day = ct_day(now)
    for c in cards:
        try:
            pid = int(c.get("player_id"))
        except (TypeError, ValueError):
            continue
        if not c.get("league") or not c.get("market"):
            continue
        con.execute("""INSERT OR IGNORE INTO free_research_cards(day, league, player_id, market, line, first_seen)
                       VALUES (?,?,?,?,?,?)""",
                    (day, str(c["league"]).lower(), pid, _base(c["market"]),
                     float(c["line"]) if c.get("line") is not None else None, now.isoformat()))
    con.commit()


def is_free(con, player_id: int, market: str, league: Optional[str] = None,
            now: Optional[dt.datetime] = None) -> bool:
    try:
        _ensure(con)
        # The last published day: yesterday's cards stay open until today's edition replaces them.
        sql = ("SELECT 1 FROM free_research_cards WHERE day=(SELECT MAX(day) FROM free_research_cards "
               "WHERE day<=?) AND player_id=? AND market=?")
        args = [ct_day(now), int(player_id), _base(market)]
        if league:
            sql += " AND league=?"
            args.append(league.lower())
        return bool(con.execute(sql, args).fetchone())
    except Exception:
        return False


def account_is_pro(authorization: Optional[str], now: Optional[int] = None) -> bool:
    """True when the Bearer session belongs to an account with an active Pro subscription.
    Accounts unconfigured, a missing or expired session, or any storage error: False."""
    token = authorization[7:] if authorization and authorization.startswith("Bearer ") else ""
    if not token:
        return False
    import billing_store
    import competition_store as store
    now = int(time.time()) if now is None else now
    try:
        with billing_store.transaction() as c:
            u = store.user_for(c, token, now)
            return bool(u) and billing_store.is_pro(billing_store.row(c, u["id"]), now)
    except Exception:
        return False


def may_read_history(con, authorization: Optional[str], player_id: int, market: str,
                     league: Optional[str] = None) -> bool:
    if not gate_on():
        return True
    return is_free(con, player_id, market, league) or account_is_pro(authorization)
