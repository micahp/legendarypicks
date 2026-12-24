"""Sign-in code delivery: clear refusal when a method is not set up, one retry on a
dropped SMTP connection, and a log line that names the failure but never the address."""
import os
import smtplib
import tempfile
import unittest
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

import competition_delivery as delivery
from routers import compete

SMTP_ENV = {"LP_SMTP_HOST": "smtp.example.test", "LP_SMTP_FROM": "Legendary Picks <noreply@example.test>",
            "LP_SMTP_USER": "u", "LP_SMTP_PASSWORD": "p"}
NO_SMS = {"LP_TWILIO_SID": "", "LP_TWILIO_TOKEN": "", "LP_TWILIO_FROM": ""}


class Available(unittest.TestCase):
    def test_email_needs_host_and_sender(self):
        with patch.dict(os.environ, {**SMTP_ENV, **NO_SMS}):
            self.assertTrue(delivery.available("email"))
            self.assertFalse(delivery.available("phone"))
        with patch.dict(os.environ, {"LP_SMTP_HOST": "", "LP_SMTP_FROM": ""}):
            self.assertFalse(delivery.available("email"))


class Retry(unittest.TestCase):
    def test_one_retry_on_dropped_connection(self):
        calls = []
        def flaky(mail):
            calls.append(mail)
            if len(calls) == 1:
                raise smtplib.SMTPServerDisconnected("dropped")
        with patch.dict(os.environ, SMTP_ENV), patch.object(delivery, "_smtp_send", side_effect=flaky), \
                patch.object(delivery.time, "sleep"):
            delivery.send("email:a@b.co", "123456")
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[1]["To"], "a@b.co")
        self.assertIn("123456", calls[1].get_content())

    def test_timeout_fails_after_two_tries(self):
        with patch.dict(os.environ, SMTP_ENV), \
                patch.object(delivery, "_smtp_send", side_effect=TimeoutError("timed out")) as send, \
                patch.object(delivery.time, "sleep"):
            with self.assertRaises(TimeoutError):
                delivery.send("email:a@b.co", "123456")
        self.assertEqual(send.call_count, 2)

    def test_refusal_is_not_retried(self):
        refused = smtplib.SMTPSenderRefused(550, b"sender not valid", "noreply@example.test")
        with patch.dict(os.environ, SMTP_ENV), patch.object(delivery, "_smtp_send", side_effect=refused) as send:
            with self.assertRaises(smtplib.SMTPSenderRefused):
                delivery.send("email:a@b.co", "123456")
        self.assertEqual(send.call_count, 1)


class StartRoute(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.env = patch.dict(os.environ, {"LP_COMPETITION_DB": self.tmp.name + "/accounts.db",
                                          "LP_AUTH_SECRET": "test-secret-" * 4, **SMTP_ENV, **NO_SMS})
        self.env.start()
        app = FastAPI()
        app.include_router(compete.router)
        self.client = TestClient(app)

    def tearDown(self):
        self.client.close()
        self.env.stop()
        self.tmp.cleanup()

    def test_phone_without_sms_says_so_before_any_send(self):
        with patch.object(compete.delivery, "send") as send:
            r = self.client.post("/api/compete/auth/start", json={"kind": "phone", "value": "+15555550100"})
        self.assertEqual(r.status_code, 503)
        self.assertEqual(r.json()["detail"], "Text codes are not available yet. Use email.")
        send.assert_not_called()

    def test_failed_send_is_logged_without_the_address(self):
        with patch.object(compete.delivery, "send", side_effect=TimeoutError("timed out")), \
                self.assertLogs("uvicorn.error", level="WARNING") as logs:
            r = self.client.post("/api/compete/auth/start", json={"kind": "email", "value": "secret.person@b.co"})
        self.assertEqual(r.status_code, 503)
        line = "\n".join(logs.output)
        self.assertIn("kind=email error=TimeoutError: timed out", line)
        self.assertNotIn("secret.person", line)

    def test_email_send_works(self):
        with patch.object(compete.delivery, "send") as send:
            r = self.client.post("/api/compete/auth/start", json={"kind": "email", "value": "a@b.co"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(send.call_args[0][0], "email:a@b.co")


if __name__ == "__main__":
    unittest.main()
