"""Run periodically on the API host to send opted-in competition notifications.

Requires LP_COMPETITION_DB, LP_AUTH_SECRET and LP_BRACKETS_DB. Run one worker
at a time. Expo push acceptance is recorded; delivery receipts are not tracked.
"""
import hashlib
import json
import time
from urllib.request import Request, urlopen

import bracket_challenge as bc
import competition_store as store
from routers.brackets import db


def main():
    with db() as c:
        m = bc.load(c)
    if not m or m.get("state") != "official":
        return
    now = bc.utcnow()
    events = []
    seconds = (bc.instant(m["lockAt"]) - now).total_seconds()
    if 0 < seconds <= 86400 and bc.open_for_entries(m, now):
        events.append(("reminder:" + m["id"], "Bracket deadline", "Your college football bracket locks within 24 hours.", True))
    if m.get("results"):
        version = hashlib.sha256(bc.dump(m["results"]).encode()).hexdigest()[:16]
        events.append(("results:" + m["id"] + ":" + version, "Bracket scores updated", "See your competition standings.", False))
    for event, title, body, missing in events:
        with store.transaction() as c:
            rows = c.execute("""SELECT d.token FROM push_devices d
              WHERE NOT EXISTS (SELECT 1 FROM push_sent s WHERE s.token=d.token AND s.event=?)
              AND ((?=1 AND NOT EXISTS (SELECT 1 FROM entries e WHERE e.user_id=d.user_id AND e.tournament=?))
              OR (?=0 AND EXISTS (SELECT 1 FROM entries e WHERE e.user_id=d.user_id AND e.tournament=?)))""",
                             (event, int(missing), m["id"], int(missing), m["id"])).fetchall()
        for row in rows:
            token = row["token"]
            req = Request("https://exp.host/--/api/v2/push/send",
                          data=json.dumps({"to": token, "title": title, "body": body,
                                           "data": {"screen": "brackets"}}).encode(),
                          headers={"Content-Type": "application/json", "Accept": "application/json"})
            try:
                with urlopen(req, timeout=10) as response:
                    ticket = json.load(response).get("data", {})
                if ticket.get("status") == "ok":
                    with store.transaction() as c:
                        c.execute("INSERT OR IGNORE INTO push_sent VALUES (?,?)", (token, event))
                elif ticket.get("details", {}).get("error") == "DeviceNotRegistered":
                    with store.transaction() as c:
                        c.execute("DELETE FROM push_devices WHERE token=?", (token,))
            except (OSError, ValueError):
                pass
            time.sleep(0.1)


if __name__ == "__main__":
    main()
