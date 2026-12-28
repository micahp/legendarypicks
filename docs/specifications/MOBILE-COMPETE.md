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

Link the owner’s EAS project and configure APNs credentials for iOS and FCM v1
credentials for Android. Users opt in from the competition screen of a signed
build. If push security is enabled in Expo, set `LP_EXPO_PUSH_ACCESS_TOKEN` in
the backend deployment environment.

After an approved deployment, install the
[notification timer](../../ops/systemd/legendarypicks-competition-notifications.timer)
and [service](../../ops/systemd/legendarypicks-competition-notifications.service).
The service runs in the backend container to use its account database, secrets
and bracket configuration. The worker sends deadline reminders and result
updates, records Expo ticket IDs, and checks provider receipts after 15 minutes.
The first use adds the receipt table to the existing competition database.
Successful provider receipts still require confirmation on the device. For the
acceptance test, target only an authorized test device, capture the Expo ticket
and receipt, confirm the notification appears, and tap it to open the bracket.
See [Expo push setup](https://docs.expo.dev/push-notifications/push-notifications-setup/)
and [Expo delivery receipts](https://docs.expo.dev/push-notifications/sending-notifications/).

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
