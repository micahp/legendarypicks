"""Run periodically on the API host to send opted-in competition notifications.

Requires LP_COMPETITION_DB, LP_AUTH_SECRET and LP_BRACKETS_DB. Run one worker
at a time. Expo acceptance and push-provider receipts are recorded separately.
"""
import hashlib
import json
import logging
import os
import time
from urllib.request import Request, urlopen

import bracket_challenge as bc
import competition_store as store
from routers.brackets import db

LOG = logging.getLogger(__name__)
EXPO = "https://exp.host/--/api/v2/push/"
RECEIPT_DELAY = 15 * 60
RECEIPT_EXPIRY = 24 * 60 * 60


def expo_post(endpoint, payload):
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    if access_token := os.environ.get("LP_EXPO_PUSH_ACCESS_TOKEN"):
        headers["Authorization"] = "Bearer " + access_token
    req = Request(EXPO + endpoint, data=json.dumps(payload).encode(), headers=headers)
    with urlopen(req, timeout=10) as response:
        result = json.load(response)
    if not isinstance(result, dict) or not isinstance(result.get("data"), dict):
        raise ValueError("Expo did not return the expected data object")
    return result["data"]


def delivery_error(result):
    details = result.get("details")
    return details.get("error", "UnknownError") if isinstance(details, dict) else "UnknownError"


def check_receipts(now):
    with store.transaction() as c:
        expired = c.execute("""UPDATE push_receipts SET outcome='ReceiptExpired'
          WHERE outcome IS NULL AND accepted<=?""", (now - RECEIPT_EXPIRY,)).rowcount
        pending = c.execute("""SELECT ticket FROM push_receipts
          WHERE outcome IS NULL AND accepted<=? ORDER BY accepted, ticket""",
                            (now - RECEIPT_DELAY,)).fetchall()
    if expired:
        LOG.warning("%d Expo receipts expired without a result", expired)
    for start in range(0, len(pending), 300):
        tickets = [row["ticket"] for row in pending[start:start + 300]]
        try:
            results = expo_post("getReceipts", {"ids": tickets})
        except (OSError, ValueError):
            LOG.warning("Could not check Expo receipts; will retry")
            continue
        with store.transaction() as c:
            for ticket in tickets:
                receipt = results.get(ticket)
                if not isinstance(receipt, dict) or receipt.get("status") not in ("ok", "error"):
                    continue
                outcome = "ok" if receipt["status"] == "ok" else delivery_error(receipt)
                if outcome == "DeviceNotRegistered":
                    c.execute("""DELETE FROM push_devices WHERE token=
                      (SELECT token FROM push_receipts WHERE ticket=?)""", (ticket,))
                else:
                    c.execute("UPDATE push_receipts SET outcome=? WHERE ticket=?", (outcome, ticket))
                if outcome != "ok":
                    LOG.warning("Expo receipt error: %s", outcome)


def send_event(row, event, title, body):
    token, account = row["token"], row["user_id"]
    try:
        ticket = expo_post("send", {"to": token, "title": title, "body": body,
                                    "channelId": "competitions",
                                    "data": {"screen": "brackets"}})
    except (OSError, ValueError):
        LOG.warning("Expo send failed for %s", event)
        return
    with store.transaction() as c:
        if ticket.get("status") == "ok" and isinstance(ticket.get("id"), str) and ticket["id"]:
            saved = c.execute("""INSERT OR IGNORE INTO push_sent(token,event)
              SELECT token,? FROM push_devices WHERE token=? AND user_id=?""",
                              (event, token, account)).rowcount
            if saved:
                c.execute("""INSERT INTO push_receipts(ticket,token,event,accepted)
                  VALUES (?,?,?,?)""", (ticket["id"], token, event, int(time.time())))
        else:
            outcome = delivery_error(ticket)
            if outcome == "DeviceNotRegistered":
                c.execute("DELETE FROM push_devices WHERE token=? AND user_id=?", (token, account))
            LOG.warning("Expo ticket error for %s: %s", event, outcome)


def main():
    check_receipts(int(time.time()))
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
            rows = c.execute("""SELECT d.token, d.user_id FROM push_devices d
              WHERE NOT EXISTS (SELECT 1 FROM push_sent s WHERE s.token=d.token AND s.event=?)
              AND ((?=1 AND NOT EXISTS (SELECT 1 FROM entries e WHERE e.user_id=d.user_id AND e.tournament=?))
              OR (?=0 AND EXISTS (SELECT 1 FROM entries e WHERE e.user_id=d.user_id AND e.tournament=?)))""",
                             (event, int(missing), m["id"], int(missing), m["id"])).fetchall()
        for row in rows:
            send_event(row, event, title, body)
            time.sleep(0.1)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    main()
