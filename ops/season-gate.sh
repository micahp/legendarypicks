#!/bin/sh
# Usage: lp-season-gate <league> <timer>...
# Start the timers while <league> plays in the next 3 days, stop them otherwise. The season windows come from the
# league_activity table (backend/league_activity.py), which the scoreboard ingest fills from each league's
# published calendar. No season dates are written here and no request is made. A league with no recorded
# calendar counts as playing: a missing calendar is not a no.
set -eu
LEAGUE=$1
shift
playing=$(cd /root/legendarypicks/backend && LP_DB_PATH=/root/legendarypicks/backend/data/picks.db \
    /root/envs/lp-py312/bin/python -c '
import datetime as dt, sys
import league_activity
today = dt.date.today()
days = [league_activity.plays_on(sys.argv[1], today + dt.timedelta(days=n)) for n in range(4)]
print("yes" if any(d is not False for d in days) else "no")
' "$LEAGUE")
for TIMER in "$@"; do
    if [ "$playing" = yes ]; then
        systemctl start "$TIMER"
    else
        systemctl stop "$TIMER"
    fi
    echo "$LEAGUE plays in the next 3 days: $playing; $TIMER $(systemctl is-active "$TIMER" || true)"
done
