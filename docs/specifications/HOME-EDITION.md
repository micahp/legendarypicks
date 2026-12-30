# Homepage edition: pregame stories and prop research

[Roadmap](../ROADMAP.md) · [Pregame stories](../STRATEGY-pregame-stories.md) · [Legendary Free and Pro](../STRATEGY-monetization.md) · December 25, 2026 · Built on `feat/home-stories-research`, not deployed

Owner direction, December 25: bring the homepage back as the meeting point of the pilot's two
priorities, pregame storytelling for acquisition and historical prop research for Legendary Pro.
Legendary Picks should read like a sports publication where every interesting statistic is
interactive. This branch combines `feat/prop-history-audit` and `feat/pregame-story-lead` and
builds the homepage on both.

## Data

`GET /api/home/edition` (`backend/home_edition.py`) returns every piece the page draws. Nothing
there writes a sentence or computes a comparison of its own.

| Piece | Source and rule |
| --- | --- |
| `scoreboard` | Today's games (Central time) for NFL, NBA, NHL and college football, as `/api/{league}/games` serves them |
| `lead` | The highest-scoring story lead (`story_lead.get_lead`, score stored in the lead) among today's games that have not started. When every game has started, the best frozen pregame lead, marked `frozen` |
| `discoveries` | The other games' leads, upcoming first (at most 4) |
| `free_research` | Up to 5 complete research cards: the featured props of the lead and the discoveries |
| `stories` | News game-story cards (`game_story_feed.list_cards`), titled by their leads |
| `around` | Injury, trade and staff items from `news_items`, last 48 hours |
| `research` | Every pregame main line on today's board (`story_lead._main_lines`, the audit rule below). The line is always shown; L5/L10/L20 only on the free cards. `GET /api/home/research?q=&league=` searches it |
| `trending` | Players and markets whose prop chart was opened most today (`research_opens`, counted by `POST /api/home/research-open` when a chart opens on the player page). Empty until someone opens one |

A piece that cannot be computed is empty and `absent` names it. `publish_home_edition.py` evaluates
the leads, ranks the research board, and records image demand and free-card access in the background.
It replaces the edition and research board together after a successful build. There is one edition
a Central day. The API serves the last published edition until the next one replaces it, so Home
never waits for a build. A provider excluded during the day takes down only the leads, cards,
stories and rows that quote it. `/api/home/live` refreshes scores and clips every minute, and the
page marks a lead as started or finished from those scores.

Seed the provider-health job and publish the first edition for each target database before switching
its API to the published response. The API returns 503 with Retry-After only when no edition was ever
published. The `legendarypicks-home-edition@dev` and `@prod` timers run the publisher at 4 AM
America/Chicago, after the last West Coast games. A failed build retries at five-minute intervals up
to three times, reports through the systemd alert service, and is tried again every hour. A run that
finds today's edition does nothing; `--force` rebuilds it. A missed run catches up after boot.
Opening or refreshing Home never starts a build.
The separate `legendarypicks-game-leads@` timer checks upcoming games every ten minutes for News
and game detail within the 15-minute freshness window. It never publishes an edition or processes photos.
Editorial content, including recaps, injury items, research and trending, reflects the daily
publication time.

**Line rule (prop history audit).** Each provider is judged alone. Its main line comes from its
last pregame capture: the only line, or the two-sided line closest to even money. A provider
family whose recent rows for the league were last seen after the start more than 20% of the
time is left out (Bovada NBA and NFL in December). See [PREGAME-STORY-LEAD.md](PREGAME-STORY-LEAD.md).

## Page

Header on every page: LEGENDARY PICKS, Home, Scores, Props, Compete, News, More (Leagues,
Esports, Predict, Watch), search, Go Pro and a profile menu.

**Featured games on the web.** Below the score strip, show the top lead followed by up to four distinct games from discoveries in edition order. Swipe across either panel, use the dots, or press the previous and next arrows. The controls disappear with one game. Each slide pairs the headline and game link with the free chart matching league, game, player, market and line. Omit an unmatched chart. Preserve the frozen pregame label for started games. The edition omits same-game alternatives.

**Featured games in the native app.** Home uses that same edition order and research match below its native score strip. Each slide uses the game's mobile photo and focal point or its team logo when the photo is unavailable. Swipe across the photo or chart, tap a dot, or use the arrows. The photo opens the native game screen. The research card opens player history.

**Props first (2026-12-29, [brief](HOMEPAGE-LIVE-UPCOMING-PAST.md)).** This supersedes the desktop and phone orders below. Both layouts show the score strip, independent featured prop carousel, live scores, compact inline highlights, Upcoming with game news and previews, then Final scores. Watch all belongs exclusively to End-of-day highlights below Final scores after the current slate finishes. The carousel opens with upcoming props in editorial order, then frozen research. `components/HomeEdition/gameFeed.ts` joins leads, stories, free cards and clips by league and LP game id and applies schedule exceptions before normal state. Pieces the feed cannot place stay in Today's stories, Statistical discoveries and Free research today. Then 65/35: those sections and Around the leagues | Today's games, Free research today, Trending research, Your picks; then Research today's props, grouped by game in the feed's order when no search or league filter is set. The page refreshes `GET /api/home/live` (`backend/home_live.py`: scoreboard plus stored clip metadata) once a minute while visible. Inline playback (`HomePlayer.tsx`) plays one clip at a time in its card. NFL.com and ESPN clips are publisher links with no Play control. The selected X posts open in X's widget inside the card under "Show post", not Play: for most accounts X sends the video itself to x.com (server test, Dec 29). The NHL goal player runs on development only, as on the game page; it is the only source with a Play control and the only one Watch all can advance. Discoveries and free charts sit in an Upcoming card; once the game is live or final they return to Statistical discoveries and Free research today.

**Desktop, before 2026-12-28 (`pages/index.tsx`, `components/HomeEdition/`).** Scoreboard strip; the lead beside its
free research card (last five against tonight's line, L5/L10/L20, Explore prop history); then
65/35: Today's stories, Statistical discoveries, Around the leagues | Today's games, Free research
today, Trending research, Your picks; then Research today's props (search, league tabs, locked
rows, the $9.99 Pro offer).

**Phone, before 2026-12-28.** One feed: scoreboard, lead, free research card and list, research table, previews,
discoveries, trending, live games, around the leagues, final scores, your picks. Tab bar: Home,
Scores, Props, Compete, Profile. News is part of Home.

**Themes.** No new palette. Dark is the site's existing two-tone (`#0F0F11` page, `#18181B`
cards, `#27272A` borders, `#E5E5E5` text, green `#22C55E` brand and actions with dark text). Light
is the approved light palette the mobile app already uses (`mobile/ui.js` `palette(false)`:
`#FFFFFF` page, `#F5F6F8` surface, `#E3E3E6` lines, `#0B0B0C` text, `#535D6C` muted, `#1677FF`
brand, `#0959C8` action, `#B01838` live), with the mockup's white bordered cards. The choice is the
app's System / Light / Dark, in the profile menu, kept on the device. Tokens are CSS variables
(`styles/globals.css`, Tailwind `lp-*`). Other pages stay dark until they are converted. Inter,
self-hosted, site-wide; 900-weight headings.

**Removed from Home.** The old promotional carousel, welcome copy, the models slide, equal-weight league
cards and engine explanations (`components/Home/`).

## Spec checklist

| Part of the direction | Status |
| --- | --- |
| Top navigation: Home, Scores, Props, Compete, News, search, Go Pro, Profile | Built. Profile is a menu (theme, picks, Pro); there are no web accounts |
| Horizontal scoreboard under the navigation | Built |
| Lead story: headline, matchup, pregame time, chart, provider line, L5/L10/L20, Explore prop history, Read game preview, Share | Built. No editorial photograph: team color panel instead |
| Lead free of charge | Built (the lead's card is a free card) |
| Below the fold 65/35 | Built |
| Today's stories with timestamps and supporting evidence | Built from News game stories; no photographs |
| Statistical discoveries with embedded charts | Built from the other games' leads |
| Around the leagues: injuries, trades, lineup changes | Built from injury, trade and staff news items; no lineup feed |
| Your athletes | Not built: no follows on the web |
| Sidebar: Today's games | Built |
| Sidebar: Free research today (three to five) | Built (up to five, as many as there are leads) |
| Sidebar: Trending research | Built on real chart opens; hidden until there are any |
| Sidebar: Your picks | Built from this device's Predict picks |
| Research section: search, league tabs, table with locked rows, $9.99 offer, reachable from Home | Built. Go Pro and Explore Legendary Pro open `/pro`; checkout is not built |
| Removals | Done |
| Mobile feed in order and bottom navigation with News folded into Home | Built for the web at phone width |
| Light and dark themes with a toggle | Built for Home, Compete and Pro |

## Images (library first, automated)

Card images come from the athlete image library (`backend/editorial_images.py`), filled by the background pipeline (`backend/editorial_pipeline.py`); see [the image library README](../research/editorial-images/README.md#automated-pipeline-built-december-27). Every featured game uses the `hero` slot on desktop and the `mobile` slot on phones. Discovery tiles and story cards use `story`. Each asset has a focal point per slot, computed from the face the validator finds. A miss shows the team logo and queues the athlete (lead first, then discoveries, free cards and stories). Nothing is generated during a request. The backend serves images at `/api/editorial/<file>` from `backend/data/editorial-media` (`/app/data/editorial-media` in Docker), so a new image shows without a frontend rebuild. A missing media folder is logged, named in the edition's `absent.images`, and turns `/api/health` to `degraded`; health also lists any usable image whose file is gone and the queue by status. Generated images show "AI illustration". The app's Home lead (`mobile/LeadStory.js`) draws the same image from the same edition.

## Top stories (built December 29)

One to three stories directly below the featured carousel and above the live feed, on the web. `GET /api/news/top` (`backend/top_stories.py`) ranks them from `news_items` and the stored scoreboard. No headline, athlete, team, league or day is named in the code, and no model is called.

| Signal | How it is measured |
|---|---|
| Coverage | Independent outlets in the last 30 hours. A syndicated headline counts once. An outlet we rarely collect counts .6 |
| Surprise | That coverage against the same name's normal coverage in the 10 days before |
| Event size | Share of the outlets reporting a trade, title, injury, firing and so on. A quarterfinal or later round within 48 hours, as the scoreboard names it, counts as the largest event |
| Freshness | Age of the middle report, 24-hour half-life |

Names that appear together are one story. One story per league, at most three, and none below `MIN_SCORE`. The `layer` label is not used, because a completed trade is mostly filed as `speculation`.

Benchmark on the real dev corpus, December 29, 10 PM CT: the Anthony Davis trade (12.8) and the College Football Playoff quarterfinals (11.6) cleared the 9.5 bar and nothing else did. The weights and the bar were adjusted while looking at this day, so it is not an independent test. A replay of the 24 days before, every three hours, showed the NBA's Las Vegas expansion vote, one earlier story on that expansion, one MLS coaching hire for part of December 29, and otherwise nothing. News collection grew about fourfold on December 26, so earlier days are a weaker test.

Not built: ranking by what a reader follows, our own long articles, polls, and the section in the mobile app.

## Team logos

Wherever the homepage names a team (scoreboard, chips, Today's games, research rows) it shows the team's logo from the mobile app's bundle (`mobile/assets/team-logos`, 1,229 files). `scripts/sync-team-logos.mjs` copies them to `public/team-logos` before `next dev` and `next build`, and `lib/teamLogos.ts` resolves a team the same way `mobile/teamLogos.cjs` does (a test checks every name). Where a card has no approved image, the lead shows the team logo on the team color, and story and discovery cards show both teams' logos. A team without a logo keeps its colored abbreviation chip; a card never shows a bare color block.

## Not built

- Checkout, the paywall and returning a subscriber to the selected player (needs a payment account).
- Cleared photographs. The catalog holds Commons leads still awaiting import and review. No headshots yet.
- Follows ("Your athletes") and web accounts.
- The box-score lag check and stakes lines in the sandbox proof (they run in the real backend).
