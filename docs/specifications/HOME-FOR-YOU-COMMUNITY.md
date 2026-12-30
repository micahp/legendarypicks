# For You on mobile Home

**Server implementation brief · December 28, 2026 · Web route `/`**

[Open the approved mobile mockup](../design/for-you/For-You-Mobile-v3.png) · 390 × 888 CSS px at 2×. This is a scrolled section of Home. The names, scores, avatars and picks are examples.

<img src="../design/for-you/For-You-Mobile-v3.png" width="390" alt="For You with rounded community filters, an inset McDavid photo and earned collectible, a live pick and an upcoming scorer question separated by black bands" />

## Which reference to use

Use the [December 30 homepage spec](HOMEPAGE-LIVE-UPCOMING-PAST.md) and [mobile scroll](../design/homepage/LP-Home-Scroll.png) for section order and game grouping. Use **v3** for detailed community interactions. It supersedes the boxed layout in `docs/design/for-you/index.html`, `components/HomeEdition/ForYouPreview.tsx` and the early branch UI. The old interactive demo illustrates actions only. Do not serve its sample content or use the screenshot as an application asset.

Start from current `dev`. Apply this documentation commit independently. The earlier feature branch predates the featured carousel. Preserve the current Home layout, score strip, featured carousel, stories, research, picks and navigation. Keep the existing header and fixed bottom navigation from `components/Layout.tsx`. Place For You after Featured Props and Top Stories, before Upcoming. Keep live scores first. Avoid a second copy of the same pick or game story.

## Visual contract

| Element | Mobile treatment |
| --- | --- |
| Feed | One continuous page surface with the shell’s 16px side gutters. No enclosing panels, nested cards, shadows, item outlines, thin rules or vertical rails. Use alignment, type and space. |
| Section breaks | One **10 CSS px** solid black band in dark mode between adjacent content groups. Extend across both gutters to the viewport edges. Leave 16px of page space above and below. No band around individual rows, after the last item or beside an empty group. In the 2× PNG each band measures 20 physical pixels. Use the theme’s recessed neutral in light mode. |
| Heading | For You at 30px, weight 900, tight tracking. Personalize sits right on the same baseline in the action color. |
| Filters | One horizontally scrollable row, 12px below the title, 8px gaps. Fully rounded filled pills with 12px horizontal and 8px vertical padding, 13px bold text. Active uses the accent with on-accent text. Inactive uses the recessed surface and primary text. No underline, border or surrounding tray. |
| Earned moment | Start 20px below the filters. Align a 32px avatar, name, community and relative time with the earned status at right. Use a 24px heavy headline. The photo aligns with the text gutters, about 358 × 163px at the reference width, with 12px corners. Overlay the actual collectible at the right edge, slightly above and below the photo, keeping the athlete visible. Only the collectible gets card styling. |
| Result | Align score and game state left, Game community right. Put the relevant count and denominator on the next line in muted text. Wrap when necessary. |
| Live pick | Live state and clock left, score right. Below, show a 48px athlete image, name, original pick and progress, then a link to the game. |
| Upcoming | Matchup and local start time above a direct question. Show eligible players as plain tappable names and portraits. Allow wrapping on small phones. No outlined option boxes. |

Use the existing Inter typography and theme tokens. Keep player and fan images distinct. Avoid duplicating these gutters inside the shell. The only full-width black elements in the feed are the section breaks.

## Behavior and data

- **All** combines available activity. Personalize manages the user's chosen communities. Houston, Alief and Texas Longhorns are examples. Keep the selected pill visible and expose selection to assistive technology. If affiliations are unavailable, show supported filters only. League-wide totals must never be labeled as local activity.
- The mockup demonstrates the three treatments. For game-related content, follow the [Live → Upcoming → Past homepage brief](https://github.com/micahp/legendarypicks/blob/docs/homepage-live-upcoming-past/docs/specifications/HOMEPAGE-LIVE-UPCOMING-PAST.md). A recently earned card is personal activity. Keep a finished game in Past when it appears in the game feed. Play authorized highlights inline only when playable.
- Reuse the current edition and device picks. The branch's `components/HomeEdition/ForYou.tsx` and `components/Game/Community.tsx` show the existing picks and crowd contracts. `/api/sports/crowd` describes team outcomes for a game. It cannot establish a player scorer pick, a neighborhood, a unique fan count or a card award. Omit unsupported claims. Distinguish an empty result from a failed request.
- Game community opens the matching game’s Community tab at `/game/{league}/{gameId}#community` when supported. Preserve the league, game ID and existing tabs. If unavailable, link to game detail with an accurate label. A public earned moment requires opt-in sharing and a settled pick with the original timestamp, game, player and outcome. Show the underlying record when opened.
- Offer scorer choices only when the market is open and the server can save the pick. Show confirmation after persistence, respect the server lock and read back the result. Otherwise retain the existing supported prediction flow. Never substitute a team selection for a scorer pick.
- Use authorized production media. Fall back to an existing team treatment or text when assets are unavailable. When community activity is sparse, retain the user's real picks, upcoming games and editorial coverage. Hide empty sections and their separators.

## Acceptance on the server

1. Capture the integrated Home at 320, 390 and 430 CSS px plus desktop, in light and dark themes. Compare the 390px dark view to v3. Check computed band height, edge-to-edge width, inset photo, pill states, text wrapping and bottom navigation clearance. Only the filter row may scroll horizontally within For You.
2. Exercise filter changes, returning from game detail, direct Community links and normal game tabs. Verify the score strip, carousel swipe, research and story links still work. Check the browser console.
3. Check a real picked game, a zero-count game, failed crowd loading, missing media and a signed-out visitor. Verify private activity stays private. Report which scorer, sharing and award paths remain unavailable separately from the layout checks.
4. Record the tested commit, screenshots, data sources and observed results. The attached PNG is design evidence only.

## As built on `feat/home-for-you-v3` (December 29, 2026)

Code: `components/HomeEdition/ForYou.tsx` (drawing), `forYouFeed.ts` (what shows, pure and tested),
`useForYou.ts` (reads and saves), `components/Collectibles/MiniCard.tsx` (the overlaid card) and
`.lp-for-you-band` in `styles/globals.css`. Proof steps: `docs/proof/home-for-you/server-commands.md`.

- **Earned moment** is the visitor's own newest called-it card from the last 3 days
  (`/api/collectibles/me`). It is private to that device or account. No public sharing feed exists,
  so no other fan's moment is shown. The count line is LP picks graded against the same goal (or the
  same game, for a winner card), never a local audience.
- **Filters** are All plus leagues. LP has no neighborhood or team-community data, so Houston-style
  pills are unavailable. Personalize keeps a league list on the device.
- **Scorer picks** are offered only as "Who scores next?" during a live NHL game, through the existing
  next-goal pick (`/api/sports/live-picks`). The server takes no pregame scorer pick, so upcoming games
  ask "Who wins?" through the existing winner pick (`/api/sports/picks`), never a team pick in a scorer's place.
- **Game community** goes to the game page's Community tab (`#community`, commit aea28bdc), or to game
  details for leagues without it.
- **Photos**: the inset photo is the game's library story photo, else the card's library photo, else
  the team colors. Skater portraits come from the library through `/api/sports/live-picks/options`
  (`photo`, top two skaters per team and the fan's picks), else the team logo.

## As built on `feat/home-dec30-mobile-web` (December 30, 2026)

For You sits after Top Stories and before Upcoming on the app and the web.

- **Live moments:** a stored play from a game under way (web: `forYouFeed` `moments`; app:
  `homeFeed.cjs forYou`), with the current score, the fan's winner pick in that game folded in, and
  Game community with the game's pick count. The app also shows a close game in one of the fan's
  places. Up to three.
- **The winner question** for an upcoming game moved to the Upcoming section (`upcoming: false`).
- **App filters** are All plus the fan's hometown, home state and schools from onboarding, each
  with the teams that belong to it (`mobile/coverage.cjs` region); a place with no team on any board
  gets no pill. The app names an alumni connection from its directory ("Bijan Robinson played at
  Texas", NFL and NBA athletes only). Web filters stay All plus leagues.
- **Earned card** shows in For You unless its game is in Completed Games, which shows it there.
