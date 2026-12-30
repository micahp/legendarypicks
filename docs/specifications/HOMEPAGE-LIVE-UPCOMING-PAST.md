# Legendary Picks | Homepage game feed

**Build brief for the server agent · December 28, 2026**  
Repository [micahp/legendarypicks](https://github.com/micahp/legendarypicks) · Web route `/` · Baseline [dev at 7fb89019](https://github.com/micahp/legendarypicks/tree/7fb8901932f7088db2f92403123e7ec4ef705026)

## Product decision

December 30, 2026 · Web Home on mobile and desktop. Keep the existing shell and fixed mobile navigation. Use one continuous scroll in this order, skipping empty groups and their separators.

[Three mobile scroll positions](../design/homepage/LP-Home-Mobile.png) · [Continuous mobile view](../design/homepage/LP-Home-Scroll.png) · [Community interactions](HOME-FOR-YOU-COMMUNITY.md)

![Live games and featured props, stories and community, then completed games with inline video](../design/homepage/LP-Home-Mobile.png)

The three panels show successive parts of one 390 CSS px feed. They are not tabs or a desktop grid. Use these references for hierarchy and grouping. Preserve current carousel controls, buttons, Last 5/10/20 chart and percentages, navigation and access rules. All names, scores, clips, picks and stories are illustrative. Never ship the screenshots or fixture content as runtime data. This revision governs ordering over earlier prototypes and briefs. Scope excludes a native app rewrite, new rewards and production changes.

## What the fan sees

| Order | Content |
| --- | --- |
| 1. Live Games | Use the compact score strip as the first content. Show live matchups, scores, period and clock with game links. Prioritize active picks, followed teams and close games. Show verified progress where available. No duplicate scoreboard below props. If nothing is live, lead with featured props. Keep the complete schedule accessible through Scores. |
| 2. Featured Props | Retain the current prop carousel, editorial lead, provider, line, research and history actions. Keep large video below it. |
| 3. Top Stories | Put the strongest distinct developments directly below props. Show a compact headline, optional inset image, source and freshness with a link to coverage. |
| 4. For You | Show timely inline live moments with current score, relevant picks and community discussion. Include personalized discoveries and earned items. Preserve the connection to the game’s Community tab. |
| 5. Upcoming | Show matchup, local start time, pregame summary, implications, injuries and relevant news. Include eligible picks, preview, props and research links. |
| 6. Completed Games | Group the result, available video, written recap, standout performances, verified pick outcomes, earned rewards, box score and discussion by game. |
| 7. Around the Leagues | Continue with longer reads, other leagues, teams and athlete discovery. Keep research and other tools reachable. |

### News and personalization

Select Top Stories dynamically from available news. Filter stale, unavailable and irrelevant items before ranking. Cluster duplicate reporting by event, choose one representative per development and avoid repeating it lower down. Start with the existing news ranking and compare with recency, distinct source coverage and significance on the same saved corpus. Do not pin names, leagues, trades or a fixed story count. Show fewer stories when coverage is thin. News failure must not delay scores or props.

For the server check, capture an as-of time, eligible articles, source URLs, cluster membership, ranks and rejection reasons. Check whether the Anthony Davis trade and the relevant college football development were present in the original example window. Use them only as retrospective probes. Distinguish missing coverage from low rank or rendering loss. Report duplicate stories and relevant stories missed versus the baseline before adding ranking complexity.

In For You, use selected leagues, follows, hometown, school and interactions. Explain a surprising local or alumni connection when suggesting a team or athlete. No favorites required. Keep All and applicable community filters as rounded filled pills. Apply filters before limiting results. Keep images inset as appropriate. Use 10 CSS px black breaks between groups in dark mode, with the recessed theme color in light mode. Avoid nested panels, item borders and thin dividers in the feed.

### One result per completed game

Keep the final score, OT detail and best available inline video together. Do not repeat a standalone final in the opening strip or another finals list. For basketball, lead with a verified condensed game reel of roughly one to two minutes when available. Follow it with selected decisive plays. For football, prefer a game recap or decisive touchdown or turnover. For hockey and soccer, lead with match highlights when available, then key goals or saves. Use the best available relevant clip if the compilation is missing. Distinguish a single play from a full recap.

Show the result immediately even without video. Include the written recap when available. Add late media or text to the same game without resetting playback or scroll. A game reel may play as soon as that game ends while other games remain live. Only the slate-wide Watch all waits until the day is complete. Play inline at the thumbnail, without a modal or route change.

**Illustrative Sunday.** A fourth-quarter touchdown cuts a deficit to one. Publish the updated score and verified play immediately. When the exact clip arrives, add its poster and play button to that same item. On the next possession update the live score in place. Keep the original play's score and clock labeled “At the play” if available. After the live moment in For You, show the next kickoff's preview and featured prop, followed by the earlier finals and recaps. When the game goes final, move its existing content into Past even if the writer has not finished the recap.

### Fit this into the current page

- Preserve carousel controls, artwork, chart access and free-card eligibility. Open with upcoming props in editorial order, then frozen live and final research. Keep the compact live strip first and live video in For You. Never put video or a playlist control in a phase heading.
- Keep Today’s Stories, Discoveries, Free Research Today and Trending Research. Place game-specific entries with their game. Preserve full lists, charts, links, disclosures and controls. Keep general trending, discovery and research entry points accessible even on an empty slate. Use shared grouping for game-bound rows in the default research view. Preserve user-selected research filters, searches, sorts and pagination.
- Keep Today’s Games, Around the Leagues, Your Picks and the full Research Section. Preserve the desktop sidebar and existing phone equivalents. Retain unrelated news and tools in their existing relative order as far as possible. Do not push them behind an unbounded stream of clips. Use a compact initial set plus “Show more” inside each phase. Do not duplicate cards solely to preserve a section name.
- Preserve existing theme tokens, light and dark modes, spacing, focus treatment and mobile score readability. Use one shared game ordering function and one mounted player across responsive layouts. CSS-hidden duplicate trees must not start extra fetches, audio or video.

## Ordering and state

1. Build an index by **league + canonical LP detail game ID**. Reuse the edition's game ID mapping. Join stories, leads, props and clips to that key. Never join by team names alone. Keep provider IDs separate from LP identity. Retain unmatched editorial content in its existing section without inventing game state.
2. Use authoritative scoreboard state. `in` is Live including halftime, intermissions and OT. `pre` is Upcoming. `post` with a confirmed result is Past. A late start does not imply live. Respect explicit delay, suspension, cancellation and postponement flags before applying normal state. Show those statuses in the schedule, suppress invalid picks, and never label a cancellation Final. Retain games across Central midnight until resolved. Preserve recent recaps outside today's scoreboard via verified final records.
3. **Live** orders qualifying moments by newest verified play time first, falling back to publication time for unmatched game-level clips. Prioritize late ties, lead changes, scores that bring the margin within one possession, decisive turnovers and big touchdowns. Keep other highlights available. Use existing play classifications when available. For the NFL starting rule, treat fourth quarter or OT as late and 1–8 points as one possession. Compare scores immediately before and after the play. A touchdown and conversion can change the situation separately. Don't infer importance from today's score or a clip title. Use “The Witching Hour” as a Live subheading during overlapping late close NFL games. A single game can always surface a big play.
4. **Upcoming** sorts by start time ascending, then existing editorial rank. **Past** sorts by actual finish time descending, then verified recap time or scheduled time if unavailable. Break remaining ties by stable game and content IDs. New clip publication should not promote a completed game to Live. Hide empty phase headings. Keep the homepage useful when all three are empty.
5. Group a game's story and prop context once. Distinct plays can have separate Live cards. Deduplicate repeated provider versions by game and verified play ID, otherwise by source and clip ID. Keep a game-level compilation separate from individual plays. When a clip arrives late, update its existing item without duplicating the score announcement.
6. At kickoff freeze pregame context and stop showing stale actionable pregame lines. Preserve the captured line, provider and timestamp. Show live progress only with verified stats and distinguish progress from settlement. At final use existing grading including pushes, voids and pending corrections. Never infer a win from missing stats. Keep Free/Pro enforcement on the server. Do not expose protected history through the new payload.

## Inline video and Watch all

- Reserve the media area using the poster aspect ratio. Show duration and source when known. Clicking the poster or keyboard-activating Play mounts the player **in the same card** with native or provider controls, captions where supplied, volume, seek and optional user-initiated fullscreen. Use playsInline. Keep the score, headline and separate Game link visible. Do not make the whole card a navigation target.
- Only one clip plays at a time. Starting another stops the previous player and any conflicting LP game radio. No unrequested autoplay on page load. Standalone playback ends in place. **Watch all** appears only at the end of Completed Games after the current scoreboard confirms all non-canceled, non-postponed games are final. Hide it for an empty or incomplete slate, stale scores, missing scoreboards or no eligible clips. Exclude historical finals outside the current slate. It starts with the first eligible play and advances in the same inline player, updating the matchup, score, headline, timestamp and link with each clip. Provide Previous, Next and Stop. End after the last clip. Do not loop or scroll the user down the page.
- Snapshot the ordered queue on start. New arrivals show a count or refresh affordance without interrupting playback. Never replace a playing DOM node or reset the viewer's position on a routine score refresh. If the game ends during playback, update the badge to Final immediately, preserve playback in place, then reconcile placement on stop or completion. Remove dead entries, avoid duplicate playback, and stop cleanly after bounded failures. If the browser blocks advancement, offer one-tap resume.
- Use only supported playable sources. A publisher page URL does not establish embed capability. For a link-only source, show a clearly labeled publisher link and no false Play control. If a supported embed fails, keep the score and story, show Retry and source link, and let continuous mode skip the unavailable clip. Never substitute unrelated footage. Do not download or rehost video. No raw HTML from provider data.

## Implementation map

Read AGENTS.md, CLAUDE.md, docs/specifications/{HOME-EDITION,GAME-HIGHLIGHTS,PREGAME-STORY-LEAD,POSTGAME-STORIES}.md and docs/HANDOFF-highlights-recap-2026-12-28.md. Recheck the paths below against the current dev head before editing. Start from dev in an isolated worktree.

| Baseline source | Required change or constraint |
| --- | --- |
| [pages/index.tsx lines 15–26 and 75–114](https://github.com/micahp/legendarypicks/blob/7fb8901932f7088db2f92403123e7ec4ef705026/pages/index.tsx#L75-L114) | Replace the phone's “anything except post” live filter and divergent desktop/mobile story ordering. Feed both layouts from the same selector. Keep loading and error recovery. |
| [FeaturedGames.tsx lines 9–31](https://github.com/micahp/legendarypicks/blob/7fb8901932f7088db2f92403123e7ec4ef705026/components/HomeEdition/FeaturedGames.tsx#L9-L31) and [types.ts lines 4–69](https://github.com/micahp/legendarypicks/blob/7fb8901932f7088db2f92403123e7ec4ef705026/components/HomeEdition/types.ts#L4-L69) | Adapt existing slides and types. Keep editorial selection and free-card eligibility separate from display order. |
| [home_edition.py lines 384–452](https://github.com/micahp/legendarypicks/blob/7fb8901932f7088db2f92403123e7ec4ef705026/backend/home_edition.py#L384-L452) | Preserve canonical IDs, current vs frozen lead handling, free-card registration and per-source failure isolation. Group before display limits so one phase cannot crowd out another. Do not change which cards qualify as free. |
| [routers/home.py lines 402–421](https://github.com/micahp/legendarypicks/blob/7fb8901932f7088db2f92403123e7ec4ef705026/backend/routers/home.py#L402-L421) | Edition is cached for 60 seconds. Reuse the existing scoreboard refresh path for live changes and read cached clip metadata in bulk. Avoid rebuilding research on every tick. |
| [Highlights.tsx lines 7–71](https://github.com/micahp/legendarypicks/blob/7fb8901932f7088db2f92403123e7ec4ef705026/components/Game/Highlights.tsx#L7-L71) and [NhlGoals.tsx lines 93–173](https://github.com/micahp/legendarypicks/blob/7fb8901932f7088db2f92403123e7ec4ef705026/components/Game/NhlGoals.tsx#L93-L173) | Reuse catalog matching and NHL queue/disposal behavior. Verify NFL, NBA and NHL playback independently. The NFL clip URL can be link-only. Verify actual supported embeds or media before claiming inline coverage. |

Start with a pure selector over the edition and an optional list of clip metadata. Reuse existing server feeds where sufficient. If a bulk read is missing, add one small cached response for active games and recent finals. Include game key, clip ID, provider, verified play ID if known, headline, poster, duration, occurrence and publish times, playback kind and identifier, source link and freshness. Separate current score from optional play-time score. Add missing fields compatibly. Preserve previous good data on partial replies with a stale indicator. Ignore older responses that regress a confirmed state.

No per-card polling or upstream requests triggered by scrolling. Do not fetch play-by-play for every game on homepage load. Refresh once per visible page on the existing live cadence, pause hidden tabs, and refresh on return. Lazy-load posters and initialize video only on demand. Measure feed delay separately from publisher delay.

## Acceptance and handoff

Record the current desktop and phone section inventory before editing. Use a mixed slate containing a live game without video, a late scoring play, two upcoming starts, a final with recap and one awaiting recap. Compare the same fixture before and after.

- [ ] Verify visual and keyboard order on desktop and at 320, 390 and 430 CSS px. Live strip → Featured Props → Top Stories → For You → Upcoming → Completed Games → Around the Leagues. Compare the 390px view with both PNGs. Check live-only, upcoming-only, finals-only and empty slates.
- [ ] Verify a basketball final with a condensed reel and multiple plays, a final with only a decisive play and a final without video. Each score appears with its game once. Play the reel while a different game is live and verify Watch all remains hidden.
- [ ] Test duplicate news, thin or empty coverage, no favorites and a community filter with matches below the initial limit. Return the corpus comparison and screenshots. Confirm the carousel, Last 5/10/20, buttons and navigation remain intact.
- [ ] Replay pre → in → post without reloading. Verify delayed clip, delayed recap, overtime, midnight crossover, corrected score, partial response and a postponed game. No duplicates, lost items or false live labels.
- [ ] Test on mobile and desktop with real supported footage. Confirm playback time advances inline, route stays unchanged, no dialog opens, and only one audio source plays. Check that Watch all is absent with any live or upcoming game. On a completed slate let Watch all finish at least three clips across two games without manual Next. Verify end, blocked playback, failed source and refresh during playback.
- [ ] Verify pregame lines freeze correctly, pending results stay pending, and guest, Free and Pro views preserve access rules. Check research search, chart opens, news, carousel, picks and game links.
- [ ] Run applicable homepage, highlights, NHL goals and story tests plus frontend type checks and build. Check network traces for zero video streams before Play, no duplicate desktop/mobile requests and no request count proportional to card count. Confirm a new cached clip appears by the next successful visible refresh.
- [ ] Return branch and SHA, desktop and phone screenshots, playback recording, provider-by-provider results, before/after request counts and unresolved gaps. Distinguish fixture results from real server and browser evidence. A source link alone fails inline playback acceptance for that provider. Leave merge and deployment for separate approval.

## As built on `feat/home-dec30-mobile-web` (December 30, 2026)

Mobile first: the app's Home (`mobile/NativeHome.js`, `mobile/HomeEdition/Feed.js`, logic in
`mobile/homeFeed.cjs` with `mobile/tests/homeFeed.test.cjs`) and the web Home (`pages/index.tsx`,
`components/HomeEdition/{homeOrder.ts,NewsFeed.tsx,useHomeNews.ts,GameFeed.tsx}`) follow the same
order. Proof steps: `docs/proof/home-dec30/server-commands.md` (web) and `desktop-capture.md` (app).

- **Live strip** shows live games only: the fan's open picks first, then (app) followed and local
  teams, then close games (one possession, one goal, five points in basketball). With nothing live
  there is no strip and Featured Props leads. The full schedule stays under Scores and, on the web,
  Today's games in the sidebar. A row the refresh could not read says "Score not refreshed".
- **No Live or Live highlights section.** Live plays are For You's live moments.
- **Top Stories** is `GET /api/news/editorial?leagues=…` featured list (one representative per
  cluster, `backend/news_editorial.py`), ranked over Home's four leagues plus the fan's (app: the
  sports chosen at onboarding; web: leagues kept under Personalize), from the last 48 hours. No fixed
  count. It loads after the edition, so news never holds up scores or props. The `leagues` parameter
  is new (`editorial_feed(..., only=)`); an older server ignores it and the page filters by league.
- **Around the Leagues** is the rest of that feed plus the edition's injury, trade and staff items,
  newest first, minus anything Top Stories shows (by story or by any outlet's link to it).
- **Upcoming** carries the preview or lead, the featured prop with its windows, the winner question
  (moved here from For You, saved through the existing winner pick) and the preview and props links.
- **Completed Games** keeps score, best clip, recap, other plays, Box score, Game community, the
  prop's graded result, the fan's pick with "N of M other fans did too" (`/api/sports/crowd`, winner
  picks for that game) and a card earned on it, with Watch all at the end. The clip order is the game
  compilation first, then late decisive plays, newest first.
- **Clips.** LP stores NFL.com and ESPN clips as publisher pages only (`backend/home_live.py`), and
  no NBA or college clips at all, so there is no inline basketball reel: those show as a labeled
  publisher link, never a Play control. Inline playback stays limited to the hand-selected X posts
  and, on development, the NHL goal player.
- **Not available:** reply counts (no comment system), injuries and implications in Upcoming, read
  time in Around the Leagues, and on the web hometown, school and followed teams.
