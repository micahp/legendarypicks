# Card image audit

Status: in progress on `feat/card-image-audit`. Not deployed.

For every card Legendary Picks builds, record which picture it got, or why it got none, and keep
that record unchanged for 90 days. Read it at `/admin/image-audit`.

## Storage

Each environment appends UTF-8 JSON Lines to `<picks file>.image-audit/YYYY-MM-DD.jsonl`
by UTC date. For example, `picks.dev.db.image-audit/` holds development logs. There is no
schema migration or audit database. Set `LP_IMAGE_AUDIT_ADMIN_IDS` to the comma-separated
account IDs allowed to read history. An empty list denies access. Set `LP_CARD_IMAGE_AUDIT=0`
to disable writes.

Each line has an `event` of `card`, `worker`, or `client`. Card fields include `built_at,
build_id, position, card_type, surface, league, game_id, matchup, game_start_at, player_id,
player_name, team, headline, body, image_query, image_url, source_url, image_provider,
image_player_id, image_type, fallback_level, failure_reason, card_json`. One card has one
line. For carousel and recap cards, `slots` keeps desktop and mobile decisions separately.
The default summary uses desktop when both slots exist. A slot filter counts only cards
with that slot, including cards whose selected URL is null.

## Outcomes (`image_type`)

| Value | Meaning |
|---|---|
| `action`, `portrait`, `headshot` | A photo of the card's player |
| `college_or_old_team` | The right player in another uniform |
| `team_photo` | A photo chosen for the team, not the card's player |
| `publisher`, `clip_poster` | Publisher picture or video thumbnail |
| `logo`, `score_graphic` | Drawn by the page; no photo was chosen |
| `missing_identity` | The card names no player, team or opponent the lookup can use |
| `none_eligible` | Candidates were searched and all were refused; reasons are listed |
| `pending` | The player's photo search has not finished |
| `unknown` | Saved edition has no URL and no historical reason |
| `pipeline_error` | The lookup failed |

`fallback_level`: 0 the card's player in this game or uniform, 1 the player elsewhere, 2 team photo,
3 score graphic, 4 logo or color only. A miss keeps its reason even when the page draws a fallback.
A mismatch is a photo whose `image_player_id` differs from the card's `player_id`.

## Write path

A rebuild appends its rows in one locked batch. Cache hits add nothing. Worker searches and
browser failures append separately. A failed append is logged and counted in the writing
process. Readers skip malformed lines and report their count. The first successful write each
UTC day removes whole files older than 90 days. The application never rewrites retained lines.
`card_image_capture.reconstruct_home` accepts a saved Home edition and writes the snapshot
with origin `reconstructed`. The default view excludes these rows.
Filesystem administrators can still edit files.

## Checklist

### 1. Record
- [ ] All requested fields in JSONL
- [ ] Append-only writes and whole-day expiry tested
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
- [ ] Read only files in the selected build date range
- [ ] 90-day retention
- [ ] Health shows API process write failures and unreadable lines in range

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
