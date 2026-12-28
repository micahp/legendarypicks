"""Legendary Pro billing: Stripe Checkout, its signed webhooks and the account's Pro status.

Spec: docs/specifications/PRO-CHECKOUT.md. Prices are Stripe Price ids from the server's env,
so the browser never names an amount. Access is granted only from a signed webhook or from a
checkout this server read back from Stripe itself, never from a redirect alone.
"""
import logging
import re
import time
from typing import Literal, Optional

from fastapi import APIRouter, Header, HTTPException, Request, Response
from pydantic import BaseModel, Field

import billing_store
import competition_store as store
import stripe_api

router = APIRouter(prefix="/api/billing")
log = logging.getLogger("billing")

# Same-site paths only, so a checkout can never be pointed at another site afterwards.
_RETURN = re.compile(r"^/(?!/)[A-Za-z0-9/_\-?=&.%]{0,300}$")


def _safe_return(path: Optional[str]) -> str:
    return path if path and _RETURN.match(path) and "//" not in path and "\\" not in path else "/"


def _account(c, authorization):
    token = authorization[7:] if authorization and authorization.startswith("Bearer ") else ""
    u = store.user_for(c, token, int(time.time()))
    if not u:
        raise HTTPException(401, "Sign in to continue")
    return u


def _cfg():
    try:
        return stripe_api.config()
    except stripe_api.NotConfigured as exc:
        log.warning("billing not configured: %s", exc)
        raise HTTPException(503, "Checkout isn't open yet") from None


class Checkout(BaseModel):
    plan: Literal["monthly", "annual"]
    return_to: Optional[str] = Field(default=None, max_length=300)


@router.get("/config")
def billing_config(response: Response):
    """Whether checkout is open, and whether it is Stripe test mode (the page says so)."""
    response.headers["Cache-Control"] = "no-store"
    try:
        cfg = stripe_api.config()
        stripe_api.webhook_secret()
    except stripe_api.NotConfigured:
        return {"open": False, "test_mode": False}
    return {"open": True, "test_mode": not cfg["live"]}


@router.get("/status")
def status(response: Response, authorization: Optional[str] = Header(default=None)):
    response.headers["Cache-Control"] = "no-store"
    now = int(time.time())
    try:
        with billing_store.transaction() as c:
            u = _account(c, authorization)
            return {"signed_in": True, "name": u["display_name"], **billing_store.public(billing_store.row(c, u["id"]), now)}
    except RuntimeError:
        raise HTTPException(503, "Accounts are unavailable") from None


@router.post("/checkout")
def checkout(body: Checkout, response: Response, authorization: Optional[str] = Header(default=None)):
    response.headers["Cache-Control"] = "no-store"
    _cfg()
    now = int(time.time())
    with billing_store.transaction() as c:
        u = _account(c, authorization)
        sub = billing_store.row(c, u["id"])
        if billing_store.is_pro(sub, now):
            raise HTTPException(409, "This account already has Legendary Pro")
        if not store.rate(c, "checkout:" + u["id"], 10, 3600, now):
            raise HTTPException(429, "Too many checkout attempts. Try again later.")
    back = _safe_return(body.return_to)
    from urllib.parse import quote
    try:
        session = stripe_api.create_checkout(
            u["id"], body.plan, (sub or {}).get("customer"),
            success_path="/pro/welcome?session_id={CHECKOUT_SESSION_ID}&return_to=" + quote(back, safe=""),
            cancel_path="/pro?return_to=" + quote(back, safe=""))
    except stripe_api.StripeError as exc:
        log.error("checkout create failed: %s", exc)
        raise HTTPException(502, "Checkout couldn't start. Try again in a minute.") from None
    url = session.get("url") or ""
    if not url.startswith("https://checkout.stripe.com/"):
        raise HTTPException(502, "Checkout couldn't start. Try again in a minute.")
    return {"url": url}


@router.get("/confirm")
def confirm(session_id: str, response: Response, authorization: Optional[str] = Header(default=None)):
    """The welcome page asks this after Stripe redirects back. It reads the checkout from Stripe
    and, if it belongs to this account and is complete, records the subscription at once rather
    than waiting for the webhook."""
    response.headers["Cache-Control"] = "no-store"
    cfg = _cfg()
    now = int(time.time())
    with billing_store.transaction() as c:
        u = _account(c, authorization)
    try:
        cs = stripe_api.get_checkout(session_id)
    except ValueError:
        raise HTTPException(400, "Not a checkout") from None
    except stripe_api.StripeError as exc:
        if exc.status == 404:
            raise HTTPException(404, "Checkout not found") from None
        raise HTTPException(502, "Couldn't reach Stripe. Try again in a minute.") from None
    if cs.get("client_reference_id") != u["id"]:
        raise HTTPException(404, "Checkout not found")
    if bool(cs.get("livemode")) != cfg["live"]:
        raise HTTPException(409, "Checkout mode doesn't match this server")
    if cs.get("status") != "complete" or not cs.get("subscription"):
        return {"complete": False}
    plan = (cs.get("metadata") or {}).get("plan")
    sub_id = cs["subscription"] if isinstance(cs["subscription"], str) else cs["subscription"].get("id")
    try:
        sub = stripe_api.get_subscription(sub_id)
    except (ValueError, stripe_api.StripeError) as exc:
        log.error("subscription read failed: %s", exc)
        sub = None
    with billing_store.transaction() as c:
        billing_store.link_customer(c, u["id"], cs.get("customer"), sub_id, plan, cfg["live"], now)
        if sub:
            billing_store.apply_subscription(c, u["id"], sub, plan, 0, now)
        state = billing_store.public(billing_store.row(c, u["id"]), now)
    return {"complete": True, **state}


@router.post("/portal")
def portal(response: Response, authorization: Optional[str] = Header(default=None)):
    response.headers["Cache-Control"] = "no-store"
    _cfg()
    with billing_store.transaction() as c:
        u = _account(c, authorization)
        sub = billing_store.row(c, u["id"])
    if not sub or not sub.get("customer"):
        raise HTTPException(404, "No subscription on this account")
    try:
        p = stripe_api.create_portal(sub["customer"], "/pro")
    except stripe_api.StripeError as exc:
        log.error("portal failed: %s", exc)
        raise HTTPException(502, "Couldn't open subscription settings. Try again in a minute.") from None
    url = p.get("url") or ""
    if not url.startswith("https://billing.stripe.com/"):
        raise HTTPException(502, "Couldn't open subscription settings. Try again in a minute.")
    return {"url": url}


@router.post("/webhook")
async def webhook(request: Request):
    payload = await request.body()
    try:
        secret = stripe_api.webhook_secret()
        cfg = stripe_api.config()
    except stripe_api.NotConfigured:
        raise HTTPException(503, "not configured") from None
    try:
        event = stripe_api.verify_signature(payload, request.headers.get("stripe-signature"), secret)
    except ValueError as exc:
        log.warning("webhook rejected: %s", exc)
        raise HTTPException(400, "invalid signature") from None
    now = int(time.time())
    try:
        with billing_store.transaction() as c:
            outcome = billing_store.apply_event(c, event, cfg["live"], now)
    except RuntimeError:
        raise HTTPException(503, "accounts unavailable") from None  # Stripe retries
    log.info("webhook %s %s: %s", event.get("type"), event.get("id"), outcome)
    return {"received": True}
