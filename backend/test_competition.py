"""Account and competition integration tests using isolated databases."""
import datetime as dt
import io
import json
import os
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

import bracket_challenge as bc
import send_competition_notifications as push
from routers import compete, pwhl


class CompetitionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.env = patch.dict(os.environ, {"LP_COMPETITION_DB": self.tmp.name + "/accounts.db",
                                          "LP_AUTH_SECRET": "test-secret-" * 4})
        self.env.start()
        self.m = {"id": "cfp-2026", "state": "official",
                  "lockAt": (bc.utcnow()+dt.timedelta(hours=4)).isoformat(),
                  "teams": [{"id": str(i), "seed": i} for i in range(1, 13)], "results": {}}
        self.codes = {}
        self.delivery = patch.object(compete.delivery, "send", side_effect=lambda ident, code: self.codes.update({ident: code}))
        self.manifest = patch.object(compete, "manifest", side_effect=lambda: self.m)
        self.available = patch.object(compete.delivery, "available", return_value=True)
        self.available.start()
        self.delivery.start()
        self.manifest.start()
        app = FastAPI()
        app.include_router(compete.router)
        self.client = TestClient(app)
        self.picks = {}
        for g, _, slots in bc.draw(self.m["teams"]):
            self.picks[g] = bc.pair(slots, self.picks)[0]

    def tearDown(self):
        self.client.close()
        self.manifest.stop()
        self.delivery.stop()
        self.available.stop()
        self.env.stop()
        self.tmp.cleanup()

    def login(self, email):
        body = {"kind": "email", "value": email}
        r = self.client.post("/api/compete/auth/start", json=body)
        self.assertEqual(r.status_code, 200)
        verify = {**body, "challenge": r.json()["challenge"], "code": self.codes["email:"+email]}
        r = self.client.post("/api/compete/auth/verify", json=verify)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.client.post("/api/compete/auth/verify", json=verify).status_code, 400)
        return {"Authorization": "Bearer " + r.json()["token"]}

    def test_full_competition(self):
        a, b, outsider = [self.login(x+"@example.com") for x in ("a", "b", "c")]
        for h, name in ((a, "Alice"), (b, "Bob")):
            self.assertEqual(self.client.patch("/api/compete/me", headers=h, json={"name": name}).status_code, 200)
            self.assertEqual(self.client.put("/api/compete/bracket", headers=h, json={"picks": self.picks}).status_code, 200)
        other_session = self.login("a@example.com")
        self.assertNotEqual(a, other_session)
        with TestClient(self.client.app) as other_client:
            self.assertEqual(other_client.get("/api/compete/bracket", headers=other_session).json()["picks"], self.picks)
        g = self.client.post("/api/compete/groups", headers=a, json={"name": "Friends"}).json()
        self.assertEqual(self.client.get("/api/compete/leaderboard", headers=outsider, params={"group": g["id"]}).status_code, 404)
        self.assertEqual(self.client.post("/api/compete/groups/join", headers=b, json={"token": g["invite"]}).status_code, 200)
        board = self.client.get("/api/compete/leaderboard", headers=b, params={"group": g["id"]}).json()
        self.assertEqual(len(board["standings"]), 2)
        self.assertTrue(all(r["picks"] is None for r in board["standings"]))
        with patch.object(bc, "utcnow", return_value=bc.instant(self.m["lockAt"])+dt.timedelta(seconds=1)):
            self.m["results"] = {"r1-0": self.picks["r1-0"]}
            self.assertEqual(self.client.put("/api/compete/bracket", headers=a, json={"picks": self.picks}).status_code, 409)
            board = self.client.get("/api/compete/leaderboard", headers=b).json()
            self.assertTrue(board["locked"])
            self.assertEqual(board["standings"][0]["score"], 10)
            self.assertIsNotNone(board["standings"][0]["picks"])

    def test_invalid_code_and_session_recovery(self):
        body = {"kind": "phone", "value": "+15125550123"}
        r = self.client.post("/api/compete/auth/start", json=body)
        challenge = r.json()["challenge"]
        code = self.codes["phone:+15125550123"]
        for _ in range(5):
            wrong = "000000" if code != "000000" else "111111"
            self.assertEqual(self.client.post("/api/compete/auth/verify",
                json={**body, "challenge": challenge, "code": wrong}).status_code, 400)
        self.assertEqual(self.client.post("/api/compete/auth/verify",
            json={**body, "challenge": challenge, "code": code}).status_code, 400)
        a = self.login("a@example.com")
        uid = self.client.get("/api/compete/me", headers=a).json()["id"]
        self.client.post("/api/compete/auth/logout", headers=a)
        self.assertEqual(self.client.get("/api/compete/me", headers=a).status_code, 401)
        b = self.login("a@example.com")
        self.assertEqual(self.client.get("/api/compete/me", headers=b).json()["id"], uid)
        self.assertEqual(self.client.delete("/api/compete/me", headers=b).status_code, 200)
        self.assertEqual(self.client.get("/api/compete/me", headers=b).status_code, 401)

    def test_invalid_bracket_and_changed_field(self):
        a = self.login("a@example.com")
        self.client.patch("/api/compete/me", headers=a, json={"name": "Alice"})
        self.assertEqual(self.client.put("/api/compete/bracket", headers=a, json={"picks": {}}).status_code, 400)
        self.assertEqual(self.client.put("/api/compete/bracket", headers=a, json={"picks": self.picks}).status_code, 200)
        self.m["teams"][0]["id"] = "replacement"
        self.assertEqual(self.client.get("/api/compete/leaderboard", headers=a).status_code, 409)


    def test_push_receipts_survive_registration_and_revoke_invalid_device(self):
        account = self.login("a@example.com")
        uid = self.client.get("/api/compete/me", headers=account).json()["id"]
        token = "ExpoPushToken[test_device_token]"
        body = {"token": token}
        self.assertEqual(self.client.put("/api/compete/push", headers=account, json=body).status_code, 200)
        tickets = ["first-ticket", "second-ticket"]
        for ticket in tickets:
            with patch.object(push, "expo_post", return_value={"id": ticket, "status": "ok"}) as send:
                push.send_event({"token": token, "user_id": uid}, ticket, "Title", "Body")
                self.assertEqual(send.call_args.args[1]["data"], {"screen": "brackets"})
        self.assertEqual(self.client.put("/api/compete/push", headers=account, json=body).status_code, 200)
        with patch.object(push, "expo_post") as poll:
            push.check_receipts(int(time.time()))
            poll.assert_not_called()
        now = int(time.time()) + push.RECEIPT_DELAY
        with patch.object(push, "expo_post", return_value={tickets[0]: {"status": "ok"}}) as poll:
            push.check_receipts(now)
            self.assertEqual(set(poll.call_args.args[1]["ids"]), set(tickets))
        with compete.store.transaction() as c:
            self.assertEqual(c.execute("SELECT outcome FROM push_receipts WHERE ticket=?", (tickets[0],)).fetchone()[0], "ok")
        with patch.object(push, "expo_post", return_value={tickets[1]: {
            "status": "error", "details": {"error": "DeviceNotRegistered"}
        }}) as poll:
            push.check_receipts(now)
            poll.assert_called_once_with("getReceipts", {"ids": [tickets[1]]})
        with compete.store.transaction() as c:
            self.assertIsNone(c.execute("SELECT token FROM push_devices WHERE token=?", (token,)).fetchone())


class PwhlTests(unittest.TestCase):
    def setUp(self):
        for state in (pwhl._cache, pwhl._failed):
            state.clear()
        pwhl._last = 0.0

    def read(self, ttl=30):
        return pwhl.feed({"view": "x"}, ttl, lambda data: data["ok"], "test")

    def test_roster_skips_nested_staff(self):
        # Shape of the live feed on 2026-12-22: players, then one list of staff.
        data = {"SiteKit": {"Roster": [
            {"player_id": "336", "name": "Grace Dwyer", "position": "LD", "tp_jersey_number": "4"},
            [{"id": "2474", "name": "Danielle Marmer", "role": "General Manager"}]]}}
        self.assertEqual(pwhl.read_roster(data),
                         [{"id": "336", "name": "Grace Dwyer", "position": "LD", "number": "4"}])

    def test_bad_payload_is_not_cached_or_hammered(self):
        with patch.object(pwhl, "urlopen", side_effect=lambda *a, **k: io.BytesIO(b'{"error":"x"}')) as call:
            for _ in range(3):
                with self.assertRaises(HTTPException) as caught:
                    self.read()
                self.assertEqual(caught.exception.status_code, 503)
            self.assertEqual(call.call_count, 1)
        pwhl._failed.clear()
        with patch.object(pwhl, "urlopen", return_value=io.BytesIO(json.dumps({"ok": 7}).encode())):
            self.assertEqual(self.read(), 7)

    def test_failure_serves_recent_value_then_stops(self):
        key = next(iter(self._seed()))
        with patch.object(pwhl, "urlopen", side_effect=OSError("down")):
            pwhl._cache[key] = (time.monotonic() - 60, 7)
            self.assertEqual(self.read(), 7)
            pwhl._cache[key] = (time.monotonic() - 30 - pwhl.STALE_FOR - 1, 7)
            with self.assertRaises(HTTPException):
                self.read()

    def _seed(self):
        with patch.object(pwhl, "urlopen", return_value=io.BytesIO(b'{"ok":7}')):
            self.read()
        return dict(pwhl._cache)

    def test_slow_feed_does_not_hold_other_requests(self):
        release = threading.Event()

        def slow(*args, **kwargs):
            release.wait(5)
            return io.BytesIO(b'{"ok":7}')

        with patch.object(pwhl, "urlopen", side_effect=slow), patch.object(pwhl, "MAX_WAIT", 0.1):
            first = threading.Thread(target=self.read)
            first.start()
            while not pwhl._lock.locked():
                time.sleep(0.01)
            began = time.monotonic()
            with self.assertRaises(HTTPException):
                self.read()
            self.assertLess(time.monotonic() - began, 2)
            release.set()
            first.join()
        self.assertEqual(self.read(), 7)

    def test_busy_feed_serves_recent_value_at_once(self):
        key = next(iter(self._seed()))
        pwhl._cache[key] = (time.monotonic() - 60, 7)
        with pwhl._lock:
            began = time.monotonic()
            self.assertEqual(self.read(), 7)
            self.assertLess(time.monotonic() - began, 1)

    def test_host_failure_backs_off_every_key(self):
        with patch.object(pwhl, "urlopen", side_effect=OSError("down")) as call:
            for view in ("x", "y", "z"):
                with self.assertRaises(HTTPException):
                    pwhl.feed({"view": view}, 30, dict, "test")
            self.assertEqual(call.call_count, 1)

    def test_trickling_feed_is_cut_off(self):
        class Trickle(io.BytesIO):
            def read1(self, size=-1):
                time.sleep(0.05)
                return b"x"

        with patch.object(pwhl, "urlopen", return_value=Trickle()), patch.object(pwhl, "MAX_FETCH", 0.2):
            with self.assertRaises(TimeoutError):
                pwhl.download("https://example.com")

    def test_app_serves_pwhl_before_the_generic_league_routes(self):
        import sports_service
        client = TestClient(sports_service.app)
        with patch.object(pwhl, "schedule", return_value=[]), patch.object(pwhl, "standings", return_value=[]):
            self.assertEqual(client.get("/api/pwhl/games?date=2026-12-22").json(), [])
            self.assertEqual(client.get("/api/pwhl/schedule-dates?anchor=2026-12-22").json(),
                             {"past_event_starts": [], "future_event_starts": []})
            self.assertEqual(client.get("/api/pwhl/teams/1/roster").status_code, 404)

    def test_tbd_days_and_overtime_label(self):
        row = {"game_id": "1", "time_tbd": "1", "date_played": "2027-04-16", "game_status": "TBD",
               "GameDateISO8601": "2027-04-16T00:00:00-04:00"}
        with patch.object(pwhl, "schedule", return_value=[row]):
            self.assertEqual(pwhl.schedule_dates("2027-04-15")["future_event_starts"], ["2027-04-16"])
        self.assertEqual(pwhl.game({"game_id": "1", "final": "1", "game_status": "Final OT"})["status_detail"], "Final/OT")

    def test_unknown_team_is_not_requested(self):
        with patch.object(pwhl, "standings", return_value=[{"team_id": "8"}]), \
                patch.object(pwhl, "urlopen") as call:
            with self.assertRaises(HTTPException) as caught:
                pwhl.roster(999)
        self.assertEqual(caught.exception.status_code, 404)
        call.assert_not_called()

    def test_game_states_and_tbd(self):
        row = {"game_id": "1", "started": "0", "final": "0", "time_tbd": "1",
               "date_played": "2026-12-19", "home_team_name": "Home", "visiting_team_name": "Away"}
        self.assertEqual(pwhl.game(row)["date_precision"], "day")
        self.assertIsNone(pwhl.game(row)["home"]["score"])
        row.update(started="1", final="1", home_goal_count="3", visiting_goal_count="2")
        self.assertEqual(pwhl.game(row)["state"], "post")
        self.assertEqual(pwhl.game(row)["home"]["score"], "3")


if __name__ == "__main__":
    unittest.main()
