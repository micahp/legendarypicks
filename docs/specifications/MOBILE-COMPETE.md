# Mobile competition release

The mobile app keeps browsing available without an account. The CFP challenge
uses passwordless email or SMS codes. A verified account owns one bracket per
tournament, editable until the server deadline. Private groups use revocable
invitation codes and filter the same entries shown in the global standings.
Picks are hidden from other users until lock. The frozen model appears on the
global leaderboard when a model is published.

## Server configuration

Use HTTPS for the API. Set `LP_COMPETITION_DB` to a writable, persistent SQLite
file in a restricted directory and `LP_AUTH_SECRET` to a randomly generated
secret of at least 32 characters. Back up the database. Rotating the secret
invalidates sessions and identity lookup, so plan a migration before rotation.
Set `LP_BRACKETS_DB` to the existing published bracket database. Official field
publication and results still use the existing bracket tooling. The new account
entries are separate from legacy anonymous entries and are not migrated.

Configure SMTP with `LP_SMTP_HOST`, `LP_SMTP_FROM`, optional `LP_SMTP_PORT`
(default 587), and `LP_SMTP_USER` / `LP_SMTP_PASSWORD` if required. SMTP uses
STARTTLS. For SMS configure `LP_TWILIO_SID`, `LP_TWILIO_TOKEN` and
`LP_TWILIO_FROM`. Delivery failures return an error and invalidate the code.
Phone numbers must include the country code. Codes expire after 10 minutes and
allow five attempts. Sending and verification are rate limited. Configure the
trusted reverse proxy to supply the correct client address to the API; do not
trust arbitrary forwarded headers.

Email and phone are separate identities in this release. There is no account
linking or contact change flow. Users recover an account by signing in with the
same address or number. Deleting an account deletes its entries and owned
groups, including group memberships.

## Notifications

Configure an EAS project and native push credentials for the app. Users opt in
from the competition screen. Run `python send_competition_notifications.py`
from the backend directory on the API host periodically with the same database
and secret environment. Run one worker at a time. It sends deadline reminders
and result updates through Expo and records accepted tickets. Delivery receipts
are not processed. Test actual push delivery on installed builds before release.

## PWHL

The API reads the public HockeyTech PWHL feeds for the current season. The
mobile Scores hockey filter includes PWHL, and More opens standings and team
rosters. The upstream feed is undocumented and may change. The server caches
responses and limits upstream requests. The Watch page redesign remains a web
branch and is outside this mobile release.

## Release checks

Run `python -m unittest test_competition` from backend and `npm test` plus
`npm run check:deps` from mobile. Verify two physical devices can sign in,
create and join a group, submit the same account-owned bracket to global and
group standings, and recover access after reinstall. Verify deadline enforcement,
result scoring, email and SMS delivery, deletion and push delivery using a
configured test environment. A successful JavaScript bundle does not verify
native permissions, store credentials or delivery.
