# Card image audit

Status: in progress on `feat/card-image-audit`. Not deployed.

For every card Legendary Picks builds, record which picture it got, or why it got none, and keep
that record unchanged for 90 days. Read it at `/admin/image-audit`.

## Storage

The audit has its own SQLite file, `card_image_audit.db`, beside the served database
(`picks.db` gives `picks.card-image-audit.db`; dev and prod never share one). Reasons:

- `ingest_props` holds the served database's write lock for minutes. An audit write there would
  bring back the Home stall this work must not cause.
- Nothing in the served schema changes, so there is no migration to order before a release.

| Table | One row per | Changes later |
|---|---|---|
| `card_builds` | real rebuild of a surface | never |
| `card_contents` | distinct card (sha256 of its fields and JSON) | never |
| `card_image_audit` | card in a build: build, position, content | never |
| `card_image_followups` | later worker search, query or rejection for a player or team | never |
| `card_image_client_failures` | browser report that a picture did not load | never |

The view `card_image_audit_rows` joins the first three and has every requested column: `built_at,
build_id, card_type, surface, league, game_id, matchup, game_start_at, player_id, player_name, team,
headline, body, image_query, image_url, source_url, image_provider, image_player_id, image_type,
fallback_level, failure_reason, card_json`. Text is stored once per distinct card because Home may
rebuild every minute and the server disk is nearly full.

Triggers refuse every UPDATE, and every DELETE of a row younger than 90 days.

## Outcomes (`image_type`)

| Value | Meaning |
|---|---|
| `action`, `portrait`, `headshot` | A photo of the card's player |
| `college_or_old_team` | The right player in another uniform |
| `team_photo` | A photo chosen for the team, not the card's player |
| `logo`, `score_graphic` | Drawn by the page; no photo was chosen |
| `missing_identity` | The card names no player, team or opponent the lookup can use |
| `none_eligible` | Candidates were searched and all were refused; reasons are listed |
| `pending` | The player's photo search has not finished |
| `pipeline_error` | The lookup failed |

`fallback_level`: 0 the card's player in this game or uniform, 1 the player elsewhere, 2 team photo,
3 score graphic, 4 logo or color only. A miss keeps its reason even when the page draws a fallback.
A mismatch is a photo whose `image_player_id` differs from the card's `player_id`.

## Write path

1. A builder collects its cards in memory and, once per build, writes one file into the spool
   directory (temporary name, then rename). No database write, commit or network call happens
   during assembly. A failed write is counted and logged, and the page is served.
2. A drainer holds a file lock, inserts many files in one transaction, commits, then removes them.
   Keys make a repeat harmless, so a crash loses nothing and duplicates nothing. An unreadable file
   moves to `bad/` and is counted.
3. Only real rebuilds are recorded. Payloads served from a cache write nothing.

## Checklist

### 1. Record
- [ ] All requested columns, in the view
- [ ] UPDATE refused, early DELETE refused, by triggers and by test
- [ ] Regenerating an edition leaves earlier rows byte-identical

### 2. Coverage and outcomes
- [ ] Every card in a payload has one row, with or without a picture
- [ ] Each outcome above has a test
- [ ] Library and recap rejections are stored with the card
- [ ] Worker queries and rejections are stored as followups, linked by league, player and team

### 3. Builders
- [ ] `home_edition.build`: lead, discoveries, stories, free research, around, games
- [ ] `editorial_images.lookup` and `resolve`: refusal reasons
- [ ] `game_story_feed.enrich`: News list, News detail
- [ ] `nfl_recap.recap`: game page hero, desktop and phone
- [ ] `news_editorial`: publisher story pictures
- [ ] `collectibles.card_photo`: called-it, pack and next-goal cards
- [ ] `home_live`: clip posters
- [ ] Browser failures: EditorialPhoto, RecapPhoto, StoryImage, InsetPhoto, TeamLogo, clip poster
- [ ] Server selection and browser failures reported as separate numbers

### 4. Page `/admin/image-audit`
- [ ] Only listed admin accounts; closed when no list is set
- [ ] Filters: build or game date range, league, game, player, card type, provider, missing, fallback, mismatch
- [ ] Real cards, thumbnails, source links, reasons
- [ ] Daily summary with coverage percent; distinct cards or every build
- [ ] CSV and JSON export of the filtered rows

### 5. Operation
- [ ] No per-card commit; no outside request during assembly
- [ ] Indexes on build time, game, player, outcome
- [ ] 90-day retention
- [ ] Health: failed writes, spool backlog, oldest waiting file, last drain

### 6. Proof, on copies of the dev and prod databases
- [ ] Rows equal cards; misses recorded
- [ ] Yesterday still readable after today's edition; finals searchable
- [ ] History unchanged after a rebuild; cache hits add nothing
- [ ] Home build and read times with and without auditing, idle and with the write lock held
- [ ] Page at desktop and phone widths, with screenshots
- [ ] Older history imported from existing tables, labeled `reconstructed`, never counted as recorded

## Relation to the Home publisher

`fix/publish-prop-provider-health` moves `home_edition.build` out of the API into a scheduled
publisher. The audit hooks the build itself, so it records either path. Both branches edit
`editorial_images.py` and `home_edition.py`; the later one to merge must reconcile them.
