"""The few Stripe calls Legendary Pro makes, over HTTPS with the standard library.

No Stripe SDK: billing adds no new package to the backend, so it adds nothing new to the
supply chain that the May 2026 npm/PyPI worm went through (docs/specifications/PRO-CHECKOUT.md,
Security). Only these endpoints are called:

  POST /v1/checkout/sessions          start a subscription checkout      (Checkout Sessions: write)
  GET  /v1/checkout/sessions/{id}     confirm one after the redirect     (Checkout Sessions: read)
  GET  /v1/subscriptions/{id}         read its status and period end     (Subscriptions: read)
  POST /v1/billing_portal/sessions    open the self-serve portal         (Customer portal: write)

The key must be a RESTRICTED key (rk_test_ / rk_live_) carrying only those permissions. A full
secret key (sk_) is refused, so a leaked key cannot refund, pay out, transfer or read the
balance. Webhooks are authenticated by their signature, not by any API key.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional, Tuple

API = "https://api.stripe.com"
SIGNATURE_TOLERANCE = 300   # seconds: Stripe's own default for replayed webhooks
TIMEOUT = 15


class NotConfigured(RuntimeError):
    """Billing env is missing or unsafe; the API answers 503 and sells nothing."""


class StripeError(RuntimeError):
    def __init__(self, status: int, message: str):
        super().__init__(f"Stripe {status}: {message}")
        self.status = status


def config() -> Dict[str, Any]:
    key = os.environ.get("LP_STRIPE_KEY", "").strip()
    if key.startswith("sk_"):
        raise NotConfigured("LP_STRIPE_KEY is a full secret key; use a restricted key (rk_...)")
    if not key.startswith(("rk_test_", "rk_live_")):
        raise NotConfigured("LP_STRIPE_KEY is not set to a restricted key")
    prices = {"monthly": os.environ.get("LP_STRIPE_PRICE_MONTHLY", "").strip(),
              "annual": os.environ.get("LP_STRIPE_PRICE_ANNUAL", "").strip()}
    if not all(p.startswith("price_") for p in prices.values()):
        raise NotConfigured("LP_STRIPE_PRICE_MONTHLY / LP_STRIPE_PRICE_ANNUAL are not set")
    site = os.environ.get("LP_SITE_URL", "").strip().rstrip("/")
    if not site.startswith("https://") and not site.startswith("http://localhost"):
        raise NotConfigured("LP_SITE_URL must be the site's https address")
    return {"key": key, "live": key.startswith("rk_live_"), "prices": prices, "site": site}


def webhook_secret() -> str:
    secret = os.environ.get("LP_STRIPE_WEBHOOK_SECRET", "").strip()
    if not secret.startswith("whsec_"):
        raise NotConfigured("LP_STRIPE_WEBHOOK_SECRET is not set")
    return secret


def encode(params: Dict[str, Any], prefix: str = "") -> List[Tuple[str, str]]:
    """Stripe's form encoding: nested dicts and lists become a[b][0]=c."""
    out: List[Tuple[str, str]] = []
    for k, v in params.items():
        name = f"{prefix}[{k}]" if prefix else str(k)
        if v is None:
            continue
        if isinstance(v, dict):
            out += encode(v, name)
        elif isinstance(v, (list, tuple)):
            for i, item in enumerate(v):
                if isinstance(item, dict):
                    out += encode(item, f"{name}[{i}]")
                else:
                    out.append((f"{name}[{i}]", str(item)))
        elif isinstance(v, bool):
            out.append((name, "true" if v else "false"))
        else:
            out.append((name, str(v)))
    return out


def _request(method: str, path: str, params: Optional[Dict[str, Any]] = None,
             idempotency_key: Optional[str] = None, opener=urllib.request.urlopen) -> Dict[str, Any]:
    cfg = config()
    data = None
    url = API + path
    if params and method == "POST":
        data = urllib.parse.urlencode(encode(params)).encode()
    elif params:
        url += "?" + urllib.parse.urlencode(encode(params))
    headers = {"Authorization": "Bearer " + cfg["key"],
               "Content-Type": "application/x-www-form-urlencoded"}
    if idempotency_key:
        headers["Idempotency-Key"] = idempotency_key
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with opener(req, timeout=TIMEOUT) as resp:
            return json.loads(resp.read().decode())
    except urllib.error.HTTPError as exc:
        try:
            msg = json.loads(exc.read().decode()).get("error", {}).get("message", "")
        except Exception:
            msg = ""
        # Stripe's message, never the key or the request body.
        raise StripeError(exc.code, msg or exc.reason) from None


def create_checkout(user_id: str, plan: str, customer: Optional[str], success_path: str,
                    cancel_path: str, **kw) -> Dict[str, Any]:
    cfg = config()
    if plan not in cfg["prices"]:
        raise ValueError("unknown plan")
    params: Dict[str, Any] = {
        "mode": "subscription",
        "line_items": [{"price": cfg["prices"][plan], "quantity": 1}],
        "client_reference_id": user_id,
        "metadata": {"lp_user": user_id, "plan": plan},
        "subscription_data": {"metadata": {"lp_user": user_id, "plan": plan}},
        "success_url": cfg["site"] + success_path,
        "cancel_url": cfg["site"] + cancel_path,
    }
    if customer:
        params["customer"] = customer
    return _request("POST", "/v1/checkout/sessions", params, **kw)


def get_checkout(session_id: str, **kw) -> Dict[str, Any]:
    if not session_id.startswith("cs_") or not session_id.replace("_", "").isalnum():
        raise ValueError("not a checkout session id")
    return _request("GET", f"/v1/checkout/sessions/{session_id}", None, **kw)


def get_subscription(sub_id: str, **kw) -> Dict[str, Any]:
    if not sub_id.startswith("sub_") or not sub_id.replace("_", "").isalnum():
        raise ValueError("not a subscription id")
    return _request("GET", f"/v1/subscriptions/{sub_id}", None, **kw)


def create_portal(customer: str, return_path: str, **kw) -> Dict[str, Any]:
    cfg = config()
    if not customer.startswith("cus_"):
        raise ValueError("not a customer id")
    return _request("POST", "/v1/billing_portal/sessions",
                    {"customer": customer, "return_url": cfg["site"] + return_path}, **kw)


def verify_signature(payload: bytes, header: Optional[str], secret: str,
                     now: Optional[float] = None, tolerance: int = SIGNATURE_TOLERANCE) -> Dict[str, Any]:
    """Return the event if `header` is a valid Stripe-Signature for `payload`, else raise ValueError.

    Stripe signs `{timestamp}.{raw body}` with HMAC-SHA256 under the endpoint's whsec_ secret and
    may send several v1 signatures while a secret is being rolled. A stale timestamp is refused so
    a captured request cannot be replayed later."""
    if not header:
        raise ValueError("missing signature")
    parts: Dict[str, List[str]] = {}
    for item in header.split(","):
        k, _, v = item.strip().partition("=")
        parts.setdefault(k, []).append(v)
    try:
        ts = int(parts.get("t", [""])[0])
    except ValueError:
        raise ValueError("bad timestamp") from None
    now = time.time() if now is None else now
    if abs(now - ts) > tolerance:
        raise ValueError("timestamp outside tolerance")
    expected = hmac.new(secret.encode(), f"{ts}.".encode() + payload, hashlib.sha256).hexdigest()
    if not any(hmac.compare_digest(expected, sig) for sig in parts.get("v1", [])):
        raise ValueError("signature mismatch")
    event = json.loads(payload.decode())
    if not isinstance(event, dict) or not str(event.get("id", "")).startswith("evt_"):
        raise ValueError("not an event")
    return event
