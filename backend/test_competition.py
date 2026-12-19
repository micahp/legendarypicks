"""Account and competition integration tests using isolated databases."""
import datetime as dt
import os
import tempfile
import unittest
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

import bracket_challenge as bc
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


class PwhlTests(unittest.TestCase):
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
