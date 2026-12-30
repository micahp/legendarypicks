# Onboarding and discovery: what was built and how to verify it

[Mobile experience and onboarding](MOBILE-ONBOARDING.md) · [Specifications](README.md)

**Branch `feat/onboarding-discovery`, December 30, 2026. Built and unit-tested; not yet verified on a device, in a browser or with real visitors.**
This records the selected approach the spec asks for ("record the selected approach and gaps") and the steps the desktop and server agents run to show it working. Passing tests are not retention evidence.

## Approach

- **One set of rules for the app and the website.** [`mobile/discovery.cjs`](../../mobile/discovery.cjs) holds the league choices, typed follows, hometown search, the curated facts and introductions, the ranker, Home ordering and the account merge. [`mobile/activity.cjs`](../../mobile/activity.cjs) holds activity scoring. The website imports both.
- **Curated records and simple rules**, as the spec says. Facts and introductions are sourced records. Anything date-sensitive carries an end date. Anything that depends on live coverage (the Vegas Vanguards and Tessa Janecke) is shown only after a live check against Legendary Picks' own `/api/pwhl/standings` and `/api/pwhl/teams/12/roster` passes. A failed or slow check (4 seconds) hides the record and leaves league-based discovery.
- **Typed follows.** Every follow is `athlete:<league>:<id>`, `team:<league>:<id>` or `league:<id>`, kept as a last-writer-wins record. Old untyped follows (`lp/<id>`, team names, `nba:4066328`) are migrated by meaning, and pilot stories become saved stories. Follow is offered only where `destination()` (app) or `webPath()` (website) returns a page.
- **Guest and account.** Choices are saved on the device. A signed-in fan's leagues, follows, hidden, muted and "less like this" choices, and onboarding completion, merge into `/api/compete/preferences`. Per key, the newest change wins, so an unfollow on one phone is not undone by another. Hometown, schools and activity history stay on the device.
- **Activity.** The log stays on the device, one per guest or account. Signals come from the real handlers: app screen opens (player, game, league, PWHL roster), prop history (research), 15 seconds of active reading, a deliberate Watch broadcast tap, saved picks (sport only) and follows. Each entity counts once per session, weight halves every 14 days, and inferred interest adds at most +3.5 against +3 to +7 for explicit ties. Ranking is assigned per device (`armFor`: `baseline-v1` or `activity-v1`). "Use my activity" off, or a cleared history, falls back to the baseline.
- **Measurement.** `POST /api/discovery/events` ([router](../../backend/routers/discovery.py), [store](../../backend/discovery_store.py)) keeps listed fields only, against a hashed device or account, once per event id. [`discovery_report.py`](../../backend/discovery_report.py) prints the funnel. Migration `20261230_001_discovery_events` adds the table. The app keeps unsent events in an outbox until the endpoint exists on the API it reads.

## Spec checklist

| Spec part | App | Website |
|---|---|---|
| Screen 1: every covered league on one page, icons, visible checks, at least one, Continue disabled, no Skip, leagues apart from sports | `mobile/Onboarding.js` Leagues | `pages/start.tsx` |
| Screen 2: one city-and-state search, optional schools (several), confirm before using location, Skip and Continue always available | `mobile/Onboarding.js` From | `pages/start.tsx` (no device location on the web) |
| Did you know?: sourced, appears on a confirmed place or school, re-ranked on every change, cleared when its input goes, stale responses ignored, hidden on timeout or offline, carried into screen 3 | `factFor`, `useVerified` | same |
| Screen 3: lead introduction with image when verified, reason, source, own Follow, More to follow, search, popular choices from chosen leagues, Skip or Go to Home keeps follows | `mobile/Onboarding.js` Discover | `pages/start.tsx` |
| Vegas example: NHL + Las Vegas → fact → Vanguards, Janecke, PWHL | `FACTS`/`INTROS`, live check | same |
| Follow only with a typed identity, page and update path | `destination()` | `webPath()`; new `pages/pwhl.tsx` gives PWHL follows a page |
| Back, resume, Profile editing keep answers; old drafts migrated; finished users go to Home | `upgrade()`, `Mobile.js` | `pages/start.tsx` and `?manage=1` |
| Optional sign-in, guest merge with no duplicates, follows across devices | `AccountSync` in `Mobile.js` | `mergeAccount()` in `lib/discoveryClient.ts` |
| Home: Following with manage links; recurring Discover something new with Why this?, Less like this (with undo) and Don't suggest (mute); items ordered inside existing sections; no new tabs | `mobile/Following.js`, `personalizeFeed` in `NativeHome.js` | `components/Onboarding/HomeDiscovery.tsx`, `pages/index.tsx` (score strip, stories, discoveries) |
| Activity signals, session caps, decay, explicit choices win, plain reason, Profile off and clear | `activity.cjs`, `discoveryEvents.js`, Profile | `lib/discoveryClient.ts`, `/start?manage=1` |
| Events: idempotent id, scoped guest or account, typed entity, surface, introduction id, reason, rank and version; impressions apart from engagement; no places, schools, search text or stakes | `discoveryEvents.js` | `lib/discoveryClient.ts` |
| 7- and 30-day measurement and pilot report | — | `backend/discovery_report.py` |
| Server agent verification steps | below | below |

**Not built, by the spec's own scope:** Phase 2 fantasy, Phase 3 events and watch parties, place and school entity pages beyond the existing local sections, and running the pilot itself. Sample size and the lift that counts are set by the owner before a trial.

**Known gaps:** league marks use the app's sport glyphs, not league logos, and the mockup's marks are illustrative. Highlight playback progress cannot be read from the embedded player, so a deliberate tap counts as a watch start. Account sync, events and the report need the backend on the API the client reads: the app reads prod, so they collect only after a prod release.

## Desktop agent: the app (mobile screenshots belong to the desktop agent)

Build `feat/onboarding-discovery`. The onboarding, live PWHL checks and Home work against prod (`https://legendarypicks.xyz/api`, the default). Until the backend is released, events wait in the app's outbox.

1. `cd mobile && node --test tests/*.test.cjs` (220 tests).
2. Clear app data. Screen 1 in light and in dark: Continue is disabled, then choose NHL. Capture both.
3. Screen 2: search "Las Vegas" and choose Las Vegas, NV. Capture the Did you know? fact.
4. Throttle the network (for example `adb emu network delay gprs`) and clear app data again. Choose NHL, then Las Vegas, then change to Houston, TX before the fact appears. The Vegas fact must never appear. The Houston (Alief, Jordy Reyes) fact does. Add UT Austin, then remove it. Continue stays available and nothing steals focus. Record a GIF.
5. Go Back to screen 1 and forward again, then force-quit and reopen. Answers and screen are kept.
6. Screen 3: the Vegas Vanguards lead with "Shown because you’re from Las Vegas." Follow the Vanguards and Tessa Janecke, then Go to Home. Capture.
7. Home: Following lists both. The Vanguards row shows their latest real PWHL game (prod had New York Sirens 2 at Vegas Vanguards 4 on December 29). Discover something new: tap Why this?, then Less like this, then Undo. Capture.
8. Force-quit and reopen. Both follows survive. In Profile, unfollow the Vanguards: Janecke stays.
9. Airplane mode before screen 2: no fact, and screen 3 still offers league follows and search. A fresh league-only setup (NFL, skip, skip) reaches a Home with NFL suggestions.
10. Profile: turn Use my activity off, then Clear activity history. Follows are unchanged.

## Server agent: the website and the backend

1. Check `uptime` and `free -h` first. Create a worktree of the branch (`git worktree add /root/lp-onboarding feat/onboarding-discovery`). Do not run npm in it.
2. Backend tests with the managed interpreter: `test_discovery.py`, `test_discovery_routes.py` and `test_migrate_schema.py`. Run `migrate_schema.py --check` against a copy of the dev database: the new migration shows as pending, and nothing else changes.
3. Web: if there is headroom, build the worktree with `/root/legendarypicks/node_modules/.bin/next build`. Serve it once on a free `127.0.0.1` port with `API_PROXY_TARGET` at the dev backend, capture with Playwright (load the `playwright-install` skill), then stop it. Capture at 375 px and 1440 px, light and dark: `/start` screens 1 to 3 with NHL + Las Vegas, the Houston switch, Home's Following and Discover something new after following the Vanguards, `/pwhl?team=12`, and `/start?manage=1`. Check zero page errors.
4. Events and account sync need the branch backend running. With the owner's go to merge into dev, apply the migration to the dev database. Then post a follow from the website and see one row in `discovery_events`, and run `discovery_report.py` against dev.
5. Two-profile activity check (the spec's replay): use two fresh browser profiles with the same leagues, both pinned to the activity arm with `localStorage.setItem('lp.discovery.arm', '"activity"')`. Profile A opens `/pwhl?team=12` and two NHL game pages in each of two sessions an hour apart; profile B does nothing. Reload Home: only A's Discover order moves toward hockey, and neither gains a follow. Turning activity off in A returns the baseline order.
