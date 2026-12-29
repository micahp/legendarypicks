"""Legendary Pro billing: webhook signatures, restricted keys, subscription state and the gate.

Standard library only (no FastAPI, no network): Stripe is never called. The HTTP routes are
thin wrappers over what is tested here; the end-to-end checkout runs in Stripe test mode
(docs/specifications/PRO-CHECKOUT.md, How it is shown working).
"""
import hashlib
import hmac
import json
import os
import sqlite3
import tempfile
import time
import unittest
from unittest.mock import patch

import billing_store
import competition_store as store
import entitlements
import stripe_api

SECRET = "whsec_test_secret"
ENV = {"LP_STRIPE_KEY": "rk_test_abc123", "LP_STRIPE_PRICE_MONTHLY": "price_m",
       "LP_STRIPE_PRICE_ANNUAL": "price_a", "LP_SITE_URL": "https://example.test",
       "LP_STRIPE_WEBHOOK_SECRET": SECRET}


def sign(payload: bytes, ts: int, secret: str = SECRET) -> str:
    sig = hmac.new(secret.encode(), f"{ts}.".encode() + payload, hashlib.sha256).hexdigest()
    return f"t={ts},v1={sig}"


class Signature(unittest.TestCase):
    def setUp(self):
        self.body = json.dumps({"id": "evt_1", "type": "customer.subscription.updated"}).encode()
        self.now = 1_800_000_000

    def test_valid(self):
        ev = stripe_api.verify_signature(self.body, sign(self.body, self.now), SECRET, now=self.now)
        self.assertEqual(ev["id"], "evt_1")

    def test_rolled_secret_second_signature(self):
        header = f"t={self.now},v1={'0' * 64}," + sign(self.body, self.now).split(",")[1]
        self.assertEqual(stripe_api.verify_signature(self.body, header, SECRET, now=self.now)["id"], "evt_1")

    def test_rejections(self):
        cases = {
            "missing": None,
            "wrong secret": sign(self.body, self.now, "whsec_other"),
            "tampered body": sign(self.body + b" ", self.now),
            "replayed": sign(self.body, self.now - 301),
            "future": sign(self.body, self.now + 301),
            "v0 only": f"t={self.now},v0=" + sign(self.body, self.now).split("v1=")[1],
            "no timestamp": "v1=" + sign(self.body, self.now).split("v1=")[1],
        }
        for name, header in cases.items():
            with self.subTest(name), self.assertRaises(ValueError):
                stripe_api.verify_signature(self.body, header, SECRET, now=self.now)

    def test_signed_non_event_refused(self):
        body = b'{"hello": "world"}'
        with self.assertRaises(ValueError):
            stripe_api.verify_signature(body, sign(body, self.now), SECRET, now=self.now)


class Config(unittest.TestCase):
    def test_full_secret_key_refused(self):
        with patch.dict(os.environ, {**ENV, "LP_STRIPE_KEY": "sk_live_abc"}):
            with self.assertRaises(stripe_api.NotConfigured) as cm:
                stripe_api.config()
            self.assertIn("restricted", str(cm.exception))
            self.assertNotIn("sk_live_abc", str(cm.exception))

    def test_missing_and_publishable_refused(self):
        for key in ("", "pk_test_x", "whatever"):
            with self.subTest(key), patch.dict(os.environ, {**ENV, "LP_STRIPE_KEY": key}):
                with self.assertRaises(stripe_api.NotConfigured):
                    stripe_api.config()

    def test_site_must_be_https(self):
        with patch.dict(os.environ, {**ENV, "LP_SITE_URL": "http://evil.test"}):
            with self.assertRaises(stripe_api.NotConfigured):
                stripe_api.config()

    def test_restricted_test_key(self):
        with patch.dict(os.environ, ENV):
            cfg = stripe_api.config()
        self.assertFalse(cfg["live"])
        self.assertEqual(cfg["prices"], {"monthly": "price_m", "annual": "price_a"})

    def test_encode_nested(self):
        pairs = stripe_api.encode({"line_items": [{"price": "price_m", "quantity": 1}],
                                   "subscription_data": {"metadata": {"lp_user": "u1"}}, "skip": None})
        self.assertEqual(pairs, [("line_items[0][price]", "price_m"), ("line_items[0][quantity]", "1"),
                                 ("subscription_data[metadata][lp_user]", "u1")])

    def test_checkout_request_names_price_not_amount(self):
        seen = {}

        class Resp:
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def read(self): return b'{"id": "cs_test_1", "url": "https://checkout.stripe.com/c/pay/cs_test_1"}'

        def opener(req, timeout):
            seen["url"], seen["body"], seen["auth"] = req.full_url, req.data.decode(), req.headers["Authorization"]
            return Resp()

        with patch.dict(os.environ, ENV):
            out = stripe_api.create_checkout("u1", "annual", None, "/pro/welcome", "/pro", opener=opener)
        self.assertEqual(out["id"], "cs_test_1")
        self.assertEqual(seen["url"], "https://api.stripe.com/v1/checkout/sessions")
        self.assertIn("line_items%5B0%5D%5Bprice%5D=price_a", seen["body"])
        self.assertIn("client_reference_id=u1", seen["body"])
        self.assertNotIn("amount", seen["body"])
        self.assertEqual(seen["auth"], "Bearer rk_test_abc123")

    def test_ids_validated_before_any_request(self):
        with patch.dict(os.environ, ENV):
            for bad in ("../v1/balance", "cs_1/../../x", "sub_1?x=1"):
                with self.subTest(bad), self.assertRaises(ValueError):
                    (stripe_api.get_checkout if bad.startswith("cs") or bad.startswith(".") else stripe_api.get_subscription)(bad)


class Store(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.env = patch.dict(os.environ, {"LP_COMPETITION_DB": self.tmp.name + "/accounts.db",
                                          "LP_AUTH_SECRET": "test-secret-" * 4})
        self.env.start()
        self.now = int(time.time())
        with billing_store.transaction() as c:
            cid, code = store.challenge(c, "email:a@example.com", self.now)
            self.token, self.uid = store.verify(c, cid, code, "email:a@example.com", self.now)

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def sub(self, status="active", end_in=86400, sid="sub_1", **kw):
        return {"id": sid, "customer": "cus_1", "status": status, "livemode": False,
                "items": {"data": [{"current_period_end": self.now + end_in}]},
                "metadata": {"lp_user": self.uid, "plan": "monthly"}, **kw}

    def event(self, eid, kind, obj, created=None, live=False):
        return {"id": eid, "type": kind, "livemode": live, "created": created or self.now,
                "data": {"object": obj}}

    def apply(self, ev):
        with billing_store.transaction() as c:
            return billing_store.apply_event(c, ev, False, self.now)

    def state(self, now=None):
        with billing_store.transaction() as c:
            return billing_store.public(billing_store.row(c, self.uid), now or self.now)

    def test_checkout_then_subscription_grants_pro(self):
        cs = {"mode": "subscription", "client_reference_id": self.uid, "customer": "cus_1",
              "subscription": "sub_1", "metadata": {"plan": "monthly"}}
        self.assertEqual(self.apply(self.event("evt_1", "checkout.session.completed", cs)), "linked")
        self.assertFalse(self.state()["pro"])  # linked is not paid: status waits for the subscription
        self.assertEqual(self.apply(self.event("evt_2", "customer.subscription.created", self.sub())), "applied")
        st = self.state()
        self.assertTrue(st["pro"])
        self.assertEqual(st["plan"], "monthly")
        self.assertTrue(st["can_manage"])
        self.assertNotIn("cus_1", json.dumps(st))  # no Stripe ids reach the browser
        self.assertTrue(entitlements.account_is_pro("Bearer " + self.token, self.now))

    def test_duplicate_event_applied_once(self):
        ev = self.event("evt_3", "customer.subscription.created", self.sub())
        self.assertEqual(self.apply(ev), "applied")
        self.assertEqual(self.apply(ev), "duplicate")

    def test_out_of_order_older_event_ignored(self):
        self.apply(self.event("evt_new", "customer.subscription.deleted", self.sub(), created=self.now))
        self.assertEqual(self.apply(self.event("evt_old", "customer.subscription.updated", self.sub(),
                                               created=self.now - 60)), "stale")
        self.assertFalse(self.state()["pro"])

    def test_cancel_at_period_end_keeps_access_until_the_end(self):
        self.apply(self.event("evt_4", "customer.subscription.updated",
                              self.sub(cancel_at_period_end=True, end_in=3600)))
        st = self.state()
        self.assertTrue(st["pro"])
        self.assertTrue(st["cancel_at_period_end"])
        self.assertFalse(self.state(now=self.now + 3601)["pro"])

    def test_deleted_and_failed_payment_states_lock(self):
        for i, status in enumerate(("past_due", "unpaid", "incomplete", "paused")):
            with self.subTest(status):
                self.apply(self.event(f"evt_s{i}", "customer.subscription.updated", self.sub(status=status),
                                      created=self.now + i))
                self.assertFalse(self.state()["pro"])
        self.apply(self.event("evt_d", "customer.subscription.deleted", self.sub(status="active"),
                              created=self.now + 10))
        self.assertFalse(self.state()["pro"])

    def test_old_subscription_ending_does_not_cancel_new_one(self):
        self.apply(self.event("evt_a", "customer.subscription.created", self.sub(sid="sub_2"), created=self.now))
        self.apply(self.event("evt_b", "customer.subscription.deleted", self.sub(sid="sub_1"), created=self.now + 5))
        self.assertTrue(self.state()["pro"])

    def test_live_event_ignored_by_test_server(self):
        ev = self.event("evt_live", "customer.subscription.created", self.sub(), live=True)
        self.assertEqual(self.apply(ev), "ignored: mode")
        self.assertFalse(self.state()["pro"])

    def test_unknown_account_and_types_ignored(self):
        other = self.sub()
        other["metadata"] = {"lp_user": "not-a-user"}
        other["id"], other["customer"] = "sub_x", "cus_x"
        self.assertEqual(self.apply(self.event("evt_u", "customer.subscription.created", other)), "ignored: no account")
        self.assertEqual(self.apply(self.event("evt_t", "charge.refunded", {})), "ignored: type")

    def test_period_end_on_subscription_or_items(self):
        self.assertEqual(billing_store.period_end_of({"current_period_end": 5}), 5)
        self.assertEqual(billing_store.period_end_of({"items": {"data": [{"current_period_end": 7}]}}), 7)
        self.assertIsNone(billing_store.period_end_of({}))

    def test_bad_session_is_not_pro(self):
        self.assertFalse(entitlements.account_is_pro("Bearer nope", self.now))
        self.assertFalse(entitlements.account_is_pro(None, self.now))


class Gate(unittest.TestCase):
    def setUp(self):
        self.con = sqlite3.connect(":memory:")
        import datetime as dt
        self.now = dt.datetime(2026, 12, 26, 18, 0, tzinfo=dt.timezone.utc)
        entitlements.record_free_cards(self.con, [
            {"league": "nfl", "player_id": 15007, "market": "rushing_yards", "line": 72.5},
            {"league": "nba", "player_id": "bad"},
        ], self.now)

    def test_free_card_open_other_lines_not(self):
        self.assertTrue(entitlements.is_free(self.con, 15007, "rushing_yards", "nfl", now=self.now))
        self.assertTrue(entitlements.is_free(self.con, 15007, "rushing_yards___alt", now=self.now))
        self.assertFalse(entitlements.is_free(self.con, 15007, "receiving_yards", "nfl", now=self.now))
        self.assertFalse(entitlements.is_free(self.con, 15008, "rushing_yards", "nfl", now=self.now))

    def test_free_cards_last_until_the_next_edition(self):
        import datetime as dt
        tomorrow = self.now + dt.timedelta(days=1)
        self.assertTrue(entitlements.is_free(self.con, 15007, "rushing_yards", "nfl", now=tomorrow))
        entitlements.record_free_cards(self.con, [{"league": "nfl", "player_id": 15008, "market": "receptions"}], tomorrow)
        self.assertTrue(entitlements.is_free(self.con, 15008, "receptions", "nfl", now=tomorrow))
        self.assertFalse(entitlements.is_free(self.con, 15007, "rushing_yards", "nfl", now=tomorrow))

    def test_gate_off_lets_everything_through(self):
        with patch.dict(os.environ, {"LP_PRO_GATE": ""}):
            self.assertTrue(entitlements.may_read_history(self.con, None, 1, "points", "nba"))
        with patch.dict(os.environ, {"LP_PRO_GATE": "1"}):
            self.assertFalse(entitlements.may_read_history(self.con, None, 1, "points", "nba"))


if __name__ == "__main__":
    unittest.main()
