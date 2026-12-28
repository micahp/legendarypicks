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
| `research` | Every pregame main line on today's board (`story_lead._main_lines`, the audit rule below). The line and `odds` are always shown; L5/L10/L20 and `ev` only on the free cards (every row for Pro). `GET /api/home/research?q=&league=&sort=&dir=` searches and sorts it |
| `trending` | Players and markets whose prop chart was opened most today (`research_opens`, counted by `POST /api/home/research-open` when a chart opens on the player page). Empty until someone opens one |

A piece that cannot be computed is empty and `absent` names it. The response is cached 60 seconds.

**Line rule (prop history audit).** Each provider is judged alone. Its main line comes from its
last pregame capture: the only line, or the two-sided line closest to even money. A provider
family whose recent rows for the league were last seen after the start more than 20% of the
time is left out (Bovada NBA and NFL in December). See [PREGAME-STORY-LEAD.md](PREGAME-STORY-LEAD.md).

## Page

Header on every page: LEGENDARY PICKS, Home, Scores, Props, Compete, News, More (Leagues,
Esports, Predict, Watch), search, Go Pro and a profile menu.

**Desktop (`pages/index.tsx`, `components/HomeEdition/`).** Scoreboard strip; the lead beside its
free research card (last five against tonight's line, L5/L10/L20, Explore prop history); then
65/35: Today's stories, Statistical discoveries, Around the leagues | Today's games, Free research
today, Trending research, Your picks; then Research today's props (search, league tabs, locked
rows, the $9.99 Pro offer).

**Phone.** One feed: scoreboard, lead, free research card and list, research table, previews,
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

**Removed from Home.** The hero carousel, welcome copy, the models slide, equal-weight league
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
| Research table: Odds and EV columns after L20, every number column sortable (Micah, December 28) | Built on `feat/research-odds-ev`; see [Odds and EV](#odds-and-ev-in-research-todays-props) |
| Removals | Done |
| Mobile feed in order and bottom navigation with News folded into Home | Built for the web at phone width |
| Light and dark themes with a toggle | Built for Home, Compete and Pro |

## Images (library first, automated)

Card images come from the athlete image library (`backend/editorial_images.py`), filled by the background pipeline (`backend/editorial_pipeline.py`); see [the image library README](../research/editorial-images/README.md#automated-pipeline-built-december-27). The lead uses the `hero` slot on desktop and the `mobile` slot on phones; discoveries and story cards use `story`. Each asset has a focal point per slot, computed from the face the validator finds. A miss shows the team logo and queues the athlete (lead first, then discoveries, free cards and stories). Nothing is generated during a request. The backend serves images at `/api/editorial/<file>` from `backend/data/editorial-media` (`/app/data/editorial-media` in Docker), so a new image shows without a frontend rebuild. A missing media folder is logged, named in the edition's `absent.images`, and turns `/api/health` to `degraded`; health also lists any usable image whose file is gone and the queue by status. Generated images show "AI illustration". The app's Home lead (`mobile/LeadStory.js`) draws the same image from the same edition.

## Team logos

Wherever the homepage names a team (scoreboard, chips, Today's games, research rows) it shows the team's logo from the mobile app's bundle (`mobile/assets/team-logos`, 1,229 files). `scripts/sync-team-logos.mjs` copies them to `public/team-logos` before `next dev` and `next build`, and `lib/teamLogos.ts` resolves a team the same way `mobile/teamLogos.cjs` does (a test checks every name). Where a card has no approved image, the lead shows the team logo on the team color, and story and discovery cards show both teams' logos. A team without a logo keeps its colored abbreviation chip; a card never shows a bare color block.

## Not built

- Checkout, the paywall and returning a subscriber to the selected player (needs a payment account).
- Cleared photographs. The catalog holds Commons leads still awaiting import and review. No headshots yet.
- Follows ("Your athletes") and web accounts.
- The box-score lag check and stakes lines in the sandbox proof (they run in the real backend).

## Odds and EV in Research today's props

Micah's direction of December 28, 2026. Columns: Player, Market, Line, L5, L10, L20, Odds, EV. Odds and EV sit after L20, so the hit-rate history a reader knows comes first and the price after.

**Odds** (`home_edition.best_prices`) is the best over price and the best under price on the row's exact line across sportsbooks (`rotowire:*-sb` and `bovada`). Each book counts only from its last capture before the game, the rule `prop_quotes` uses for the line: a line the book moved off earlier was not on offer. The DFS apps RotoWire relays (PrizePicks, Underdog, Pick6, Sleeper, Betr, RT Sports) store fixed nominal prices (PrizePicks −137 on both sides, Underdog −115) and are never odds. A provider family the audit rule leaves out is left out here too. No sportsbook price on that line: the cell shows a dash ("No sportsbook price at this line"). On December 28, 543 of 895 board lines had a price on both sides; most of the rest were DFS-only markets (plus-minus, time on ice, hits).

**EV** (`home_edition.ev_of`) is one value per row: the side to take and its expected return per $1 at that side's best price, `win × (decimal odds − 1) − loss`, with a push returning the stake. Win and loss come from the row's own results against today's line over the last 20 games (last 10 when there are fewer than 20; fewer than 10 shows a dash). The better side is shown, as "Under +17.1%", green when it pays and gray when both sides lose. No vig is removed: EV is about the price someone can actually bet. Small samples drive large values on long-shot prices.

**Locks.** Odds show on every row (public prices). EV is locked wherever L5/L10/L20 are, because EV and the price give the hit rate away. A Legendary Pro account gets EV on every priced row.

**Sorting.** Line, L5, L10, L20, Odds and EV sort on a header click: high to low, then low to high, then back to the board's order. Blanks sort last in both directions; ties by player, then market. Odds sorts by the over price, longest payout first. The sort runs on the server over every matching row (`/api/home/research?sort=ev&dir=desc`), not only the page on screen; for a Pro sort by EV or a window, each row's windows are computed once per day and cached (`home_edition._windows_cache`).

