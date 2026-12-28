"""Legendary Pro subscriptions, kept beside the accounts in the competition database.

One row per account. Stripe is the source of truth; this table is what its signed webhooks and
confirmed checkouts last said, so a request can answer "is this account Pro?" without calling
Stripe. Spec: docs/specifications/PRO-CHECKOUT.md.
"""
from __future__ import annotations

import contextlib
from typing import Any, Dict, Optional

import competition_store as store

SCHEMA = """
CREATE TABLE IF NOT EXISTS subscriptions(user_id TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
 customer TEXT, subscription TEXT, plan TEXT, status TEXT NOT NULL, period_end INTEGER,
 cancel_at_period_end INTEGER NOT NULL DEFAULT 0, livemode INTEGER NOT NULL DEFAULT 0,
 event_created INTEGER NOT NULL DEFAULT 0, updated INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS subscriptions_customer ON subscriptions(customer);
CREATE INDEX IF NOT EXISTS subscriptions_subscription ON subscriptions(subscription);
CREATE TABLE IF NOT EXISTS billing_events(id TEXT PRIMARY KEY, type TEXT NOT NULL, received INTEGER NOT NULL);
"""

HANDLED = {"checkout.session.completed", "customer.subscription.created",
           "customer.subscription.updated", "customer.subscription.deleted",
           "invoice.payment_failed"}

# Stripe statuses that carry access. past_due, unpaid, incomplete, canceled and paused do not.
ACTIVE = ("active", "trialing")


@contextlib.contextmanager
def transaction():
    with store.transaction() as c:
        # Statement by statement: executescript() would COMMIT the transaction store opened.
        for stmt in [s for s in SCHEMA.split(";") if s.strip()]:
            c.execute(stmt)
        yield c


def row(c, user_id: str) -> Optional[Dict[str, Any]]:
    r = c.execute("SELECT * FROM subscriptions WHERE user_id=?", (user_id,)).fetchone()
    return dict(r) if r else None


def is_pro(sub: Optional[Dict[str, Any]], now: int) -> bool:
    if not sub or sub.get("status") not in ACTIVE:
        return False
    end = sub.get("period_end")
    return end is None or int(end) > now


def seen(c, event_id: str, event_type: str, now: int) -> bool:
    """Record an event id; True when it was already applied (Stripe retries and may resend)."""
    if c.execute("SELECT 1 FROM billing_events WHERE id=?", (event_id,)).fetchone():
        return True
    c.execute("INSERT INTO billing_events VALUES (?,?,?)", (event_id, event_type, now))
    return False


def user_exists(c, user_id: str) -> bool:
    return bool(c.execute("SELECT 1 FROM users WHERE id=?", (user_id,)).fetchone())


def link_customer(c, user_id: str, customer: Optional[str], subscription: Optional[str],
                  plan: Optional[str], livemode: bool, now: int) -> None:
    """A completed checkout ties the Stripe customer and subscription to the account. Status
    stays as it is (or 'incomplete') until the subscription itself is read or announced."""
    c.execute("""INSERT INTO subscriptions(user_id, customer, subscription, plan, status, livemode, updated)
                 VALUES (?,?,?,?, 'incomplete', ?, ?)
                 ON CONFLICT(user_id) DO UPDATE SET customer=COALESCE(excluded.customer, customer),
                   subscription=COALESCE(excluded.subscription, subscription),
                   plan=COALESCE(excluded.plan, plan), livemode=excluded.livemode, updated=excluded.updated""",
              (user_id, customer, subscription, plan, int(livemode), now))


def period_end_of(sub: Dict[str, Any]) -> Optional[int]:
    """Stripe moved current_period_end from the subscription to its items (API 2025-03-31).
    Read either."""
    end = sub.get("current_period_end")
    if end is None:
        items = ((sub.get("items") or {}).get("data") or [])
        ends = [i.get("current_period_end") for i in items if i.get("current_period_end")]
        end = max(ends) if ends else None
    return int(end) if end is not None else None


def apply_subscription(c, user_id: str, sub: Dict[str, Any], plan: Optional[str],
                       event_created: int, now: int) -> bool:
    """Write a subscription object's state. An event older than the last one applied for this
    account is ignored, because Stripe does not promise delivery order. Returns True if written."""
    cur = row(c, user_id)
    if cur and event_created and int(cur.get("event_created") or 0) > event_created:
        return False
    if (cur and cur.get("subscription") and sub.get("id") != cur["subscription"]
            and cur.get("status") in ACTIVE and sub.get("status") not in ACTIVE):
        return False  # an old subscription ending never overwrites the account's current one
    c.execute("""INSERT INTO subscriptions(user_id, customer, subscription, plan, status, period_end,
                   cancel_at_period_end, livemode, event_created, updated)
                 VALUES (?,?,?,?,?,?,?,?,?,?)
                 ON CONFLICT(user_id) DO UPDATE SET customer=excluded.customer,
                   subscription=excluded.subscription, plan=COALESCE(excluded.plan, plan),
                   status=excluded.status, period_end=excluded.period_end,
                   cancel_at_period_end=excluded.cancel_at_period_end, livemode=excluded.livemode,
                   event_created=MAX(event_created, excluded.event_created), updated=excluded.updated""",
              (user_id, sub.get("customer"), sub.get("id"), plan, str(sub.get("status") or "incomplete"),
               period_end_of(sub), int(bool(sub.get("cancel_at_period_end"))), int(bool(sub.get("livemode"))),
               int(event_created or 0), now))
    return True


def public(sub: Optional[Dict[str, Any]], now: int) -> Dict[str, Any]:
    """What /api/billing/status shows the account owner. No Stripe ids leave the server."""
    pro = is_pro(sub, now)
    return {"pro": pro,
            "plan": (sub or {}).get("plan") if sub else None,
            "status": (sub or {}).get("status") if sub else None,
            "renews_at": (sub or {}).get("period_end") if pro else None,
            "cancel_at_period_end": bool((sub or {}).get("cancel_at_period_end")) if pro else False,
            "can_manage": bool((sub or {}).get("customer"))}


def _user_for_subscription(c, sub: dict) -> Optional[str]:
    uid = (sub.get("metadata") or {}).get("lp_user")
    if uid and user_exists(c, uid):
        return uid
    r = c.execute("SELECT user_id FROM subscriptions WHERE subscription=? OR customer=?",
                  (sub.get("id"), sub.get("customer"))).fetchone()
    return r["user_id"] if r else None


def apply_event(c, event: dict, live: bool, now: int) -> str:
    """Apply one verified Stripe event. Returns what happened, for the log and the tests."""
    if bool(event.get("livemode")) != live:
        return "ignored: mode"
    kind = event.get("type")
    if kind not in HANDLED:
        return "ignored: type"
    if seen(c, event["id"], kind, now):
        return "duplicate"
    obj = (event.get("data") or {}).get("object") or {}
    created = int(event.get("created") or 0)
    if kind == "checkout.session.completed":
        uid = obj.get("client_reference_id")
        if obj.get("mode") != "subscription" or not uid or not user_exists(c, uid):
            return "ignored: no account"
        link_customer(c, uid, obj.get("customer"), obj.get("subscription"),
                      (obj.get("metadata") or {}).get("plan"), live, now)
        return "linked"
    if kind.startswith("customer.subscription."):
        uid = _user_for_subscription(c, obj)
        if not uid:
            return "ignored: no account"
        plan = (obj.get("metadata") or {}).get("plan")
        if kind == "customer.subscription.deleted":
            obj = {**obj, "status": "canceled"}
        return "applied" if apply_subscription(c, uid, obj, plan, created, now) else "stale"
    if kind == "invoice.payment_failed":
        # Access follows the subscription's status (past_due arrives as subscription.updated).
        return "noted"
    return "ignored"
