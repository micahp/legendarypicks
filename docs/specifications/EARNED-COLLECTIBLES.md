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

## Free welcome pack

Micah, 2026-12-28: "all users can pick one pack as a consolation prize for using our app".

- Every fan may claim **one** free pack. They pick the game: any NHL game that finished in the last
  `WELCOME_DAYS` (7) days, newest first, up to `WELCOME_GAMES` (20), listed from the stored scoreboard
  with no publisher request. The pack holds that game's real top performers, the same rule as earned packs.
- **Enforced by the database:** `collectible_welcome` has the device id as its primary key and a unique
  index on the account id, so a second claim fails even when two requests race. On sign-in, an account
  that already has a welcome pack keeps only that one; a second device's welcome pack stays on that device.
- **Labeled, never counted as earned:** the pack reads "Your welcome pack" / "Free welcome pack"; its
  cards' ribbon is "Welcome pack" and their back says "From your free welcome pack". It records 0 of 0
  picks and never counts toward anything earned.
- Routes: `GET /api/collectibles/welcome` (claimed? and the games to choose from),
  `POST /api/collectibles/welcome {gameId}`. The app offers it in More > Your collection.

## Art and rights

- **No NHL, team or league logos** on cards, packs or the share page. Team colors come from ESPN's
  summary (`color`, `alternateColor`), plus abbreviations and numbers.
- **Photos**: only `editorial_images.lookup()` rows that are usable, free (`cost_usd = 0`), not an
  illustration, and carry a license and attribution (in practice Wikimedia Commons). Cards never call
  `resolve()`, so they queue no image job and spend nothing. Credit prints on the card back.
  `LP_CARD_PHOTOS=0` turns photos off; the card then shows the number in outlined foil type.
- **Open question for the owner:** a Commons license covers the photographer's copyright, not the
  player's right of publicity, which trading-card makers license through the NHLPA.

## Data model (migrations `20261228_001`–`005`)

`live_picks`, `collectible_cards` (unique `code` for links, unique `source` so issuing is idempotent),
`collectible_packs` (one per device per game), `collectible_finals`, `collectible_welcome` (one free pack per device and per account). Owners are the device id plus an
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

- `legendarypicks-collectibles.timer` (dev): every 30 minutes at :14 and :44; `collectibles.py settle --has-open`
  skips the run with no request when no game has an open pick or a final to re-check. Runs under the
  ESPN host lock.
- `legendarypicks-collectibles-prod.timer` (prod): every 30 minutes at :12 and :42, the same cadence
  as `settle_sports_picks.py`. A fan can wait up to 30 minutes for the result, and cannot make a new
  pick in that game until then.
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

## Standard packs and achievements (branch preview)

Apply migration `20270102_001_pack_redemptions` with the existing schema runner
to enable rewards. Without the table, the collection response omits rewards and
redemption returns 503. No backfill or change to grading is needed.

- The unfiltered collection returns a device balance, including settled history
  from sports, UFC and esports. Ten $LGNDRY per point, rounded half up once on the
  total. Corrections recompute earnings. Spending never changes leaderboard points.
  Uncovered past spending offsets future earnings. The displayed floor is zero.
- Streaks use settlement order, breaking ties by lock time, league and match key.
  Losses break streaks. Pending and void picks are ignored. Heating Up adds ten
  once at three wins. On Fire offers one free Standard pack at five wins.
  Called It, First Rip and three leagues won on one Central lock date are badges.
  A winning day alone issues nothing.
- POST `/api/collectibles/standard` with integer `sequence` and `cost` from
  the offer (zero when free, otherwise 20). Replaying the same offer returns
  the original pack. A single transaction creates the sealed pack, cards and
  debit. Opening uses the existing endpoint. Welcome and Game Night stay separate.
- Three distinct winning teams come from recent stored finals in NBA, NFL,
  NCAAF, NHL, MLB or MLS. Skip Standard games already issued to this device.
  If fewer than three qualify in seven days, return 409 without a debit.
- This uses the existing guest device identifier. Keep it private. The esports
  leaderboard now returns rank instead of deviceId. Previously exposed identifiers
  remain a risk. Device balances do not sync across logins or devices. Resolve
  identity and recovery before introducing purchased or transferable balances.
