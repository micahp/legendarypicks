# Earned collectibles (built on `feat/earned-collectibles`, not deployed)

[Specifications](README.md)

**Source of intent.** Micah's two mockups of 2026-12-28: the called-it card flow (game page banner,
card front with holo frame, tap to flip, card back with timeline, rarity and signature) and the
game pack flow (pack earned, swipe to rip, reveal one by one). `docs/ROADMAP.md` has no collectibles
item; the only earlier mentions are [mobile onboarding](MOBILE-ONBOARDING.md) ("earned collectibles
are later experiments", no tradable assets) and the esports direction (prestige only, no cash-out).
So cards are **earned, free, off-chain and never tradable**. The legacy Flow/Cadence contracts in
`cadence/` are not used.

## What is earned

| Collectible | Earned when | Shows |
|---|---|---|
| Called-it card, next goal scorer | A next-goal pick is graded correct | Scorer, number, team colors, matchup, date; back: pick lock time, goal time, rarity, signature, Watch goal |
| Called-it card, game winner | A game-winner pick (`predictions`) is graded correct, any league | Team, final score, matchup, date, rarity |
| Game pack | At least 3 picks on one game (winner pick plus next-goal picks), every graded one correct | 3 Game Night cards of that game's top performers, sealed until opened |

## Next goal scorer pick (NHL, live)

- A fan picks one dressed skater (goalies excluded) on a live game. The pick **locks at the server
  time it was received** (`live_picks.locked_at_ms`). One open pick per device per game; a new one
  opens after the next goal grades it.
- **Grading.** The pick wins only when the first goal whose ESPN `wallclock` is later than the lock
  was scored by that athlete (ESPN `participants[type=scorer].athlete.id`). A goal scored before
  the lock never counts, even one not yet published when the fan picked. Shootout attempts are not
  goals. No goal after the lock: the pick is **void** at the final (neither right nor wrong).
- **Reviews.** A live goal is trusted only after standing `STAND_MS` (5 minutes of real time). The
  completed summary re-checks every grade; a goal taken off voids the pick's card with
  `void_reason=final_summary_changed_goal`, it is never deleted silently.
- **Rarity.** The crowd for a goal is every pick graded against that same goal. The card shows
  "N of M fans called it", plus a percent only from 20 fans (`RARITY_MIN_FANS`). One fan alone reads
  "The only fan who called it". Numbers are never padded.

## Packs

- Judged once at the final, after every pick on the game is graded (a pending winner pick keeps the
  game open; `collectible_finals` records that the final re-check ran).
- Cards: top performers from the completed box score, points first (goals break ties), a winning
  goalie with 30+ saves when he outranks the skaters left. A box score with fewer than 3 point-getters
  waits and logs an error; packs are never padded with players who did nothing.
- Title: a factual rivalry name when one exists (`RIVALRIES`, for example Battle of Alberta), else
  "Game Night".
- **Preview packs** exist only for recording the rip on dev (`LP_COLLECTIBLES_PREVIEW=1`,
  `POST /api/collectibles/preview-pack`): real cards from a real final, recorded as 0 of 0 picks and
  labeled "Preview, not earned" on the pack and every card. Never enabled in production.

## Art and rights

- **No NHL, team or league logos** on cards, packs or the share page. Team colors come from ESPN's
  summary (`color`, `alternateColor`), plus abbreviations and numbers.
- **Photos**: only `editorial_images.lookup()` rows that are usable, free (`cost_usd = 0`), not an
  illustration, and carry a license and attribution (in practice Wikimedia Commons). Cards never call
  `resolve()`, so they queue no image job and spend nothing. Credit prints on the card back.
  `LP_CARD_PHOTOS=0` turns photos off; the card then shows the number in outlined foil type.
- **Open question for the owner:** a Commons license covers the photographer's copyright, not the
  player's right of publicity, which trading-card makers license through the NHLPA.

## Data model (migrations `20261228_001`–`004`)

`live_picks`, `collectible_cards` (unique `code` for links, unique `source` so issuing is idempotent),
`collectible_packs` (one per device per game), `collectible_finals`. Owners are the device id plus an
optional account id; `POST /api/collectibles/claim` attaches a device's rows after sign-in.

## API

| Route | Purpose |
|---|---|
| `GET /api/sports/live-picks/options?league&gameId` | Rosters (by season goals), goals so far, this device's picks |
| `POST /api/sports/live-picks` `{league, gameId, athleteId}` | Lock a next-goal pick |
| `GET /api/collectibles/me[?league&gameId]` | Cards (sealed pack cards hidden) and packs |
| `POST /api/collectibles/packs/{code}/open` | Open a pack (owner only), returns its cards |
| `GET /api/collectibles/cards/{code}` | Public card for the share page; no device or account in it |
| `POST /api/collectibles/claim` | Attach this device's collectibles to the signed-in account |

Live reads use `espn_client.summary` (shared 20-second cache).

## Jobs

- `legendarypicks-collectibles.timer` (dev): every minute; `collectibles.py settle --has-open` skips
  the minute with no request when no game has an open pick or a final to re-check. Runs under the
  ESPN host lock.
- `settle_sports_picks.py` (existing 30-minute job) also issues winner cards.

## Screens

- Mobile game page (`GameCollectibles.js`): next-goal picker while an NHL game is live, the locked
  pick with its time, scoring timeline with the called goal marked, "You called it!" banner with the
  card, "Game pack earned" banner.
- `CollectibleCard.js`: card front and back, holo frame with a moving shine, 3D flip, full-screen
  viewer with Watch goal (the official clip matched to that goal by `nhl_highlights`) and Share.
- `PackOpening.js`: pack earned, swipe to rip, reveal 1 of 3 with Reveal all and Next card.
- `Collection.js`: More > Your collection.
- Web `pages/c/[code].tsx`: the shared card with the same design.
- Motion: React Native `Animated` (native driver), `PanResponder`, `react-native-svg`; no new packages.

## Verification

- `cd backend && python3 -m unittest -v test_collectibles` (stdlib; real VGK at MIN summary).
- `cd backend && python -m pytest -q test_collectibles_api.py test_migrate_schema.py` (app dependencies).
- `cd mobile && npm test`.
- Live proof: real picks placed before goals on real NHL games, graded by `collectibles.run()`, then
  screenshots on dev (web: server agent; app: desktop agent).
