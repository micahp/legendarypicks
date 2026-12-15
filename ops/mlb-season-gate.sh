#!/bin/sh
# Run the Bovada MLB capture timer only while MLB has games: start it when the MLB schedule lists any game
# (spring training included) in the next 3 days, stop it when it lists none. No season dates are written here.
# One statsapi request a day. A failed request exits non-zero and leaves the timer as it was.
# Installed as /usr/local/bin/lp-mlb-season-gate.
set -eu
TIMER=legendarypicks-mlb-capture.timer
url="https://statsapi.mlb.com/api/v1/schedule?sportId=1&startDate=$(date +%F)&endDate=$(date -d '+3 days' +%F)"
games=$(curl -fsS --max-time 30 "$url" | /root/envs/lp-py312/bin/python -c 'import json, sys; print(int(json.load(sys.stdin)["totalGames"]))')
if [ "$games" -gt 0 ]; then
    systemctl start "$TIMER"
else
    systemctl stop "$TIMER"
fi
echo "MLB games in the next 3 days: $games; $TIMER $(systemctl is-active "$TIMER")"
