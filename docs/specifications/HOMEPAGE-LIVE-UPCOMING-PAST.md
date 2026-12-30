# Legendary Picks | Homepage game feed

**Build brief for the server agent · December 28, 2026**  
Repository [micahp/legendarypicks](https://github.com/micahp/legendarypicks) · Web route `/` · Baseline [dev at 7fb89019](https://github.com/micahp/legendarypicks/tree/7fb8901932f7088db2f92403123e7ec4ef705026)

## Product decision

December 29 revision. On phone and desktop, show **Score strip → Featured props → Live scores → Live highlights → Upcoming → Final scores → End-of-day highlights**. Omit empty sections. Keep participation and prop research above video. A play tap starts the video exactly where its thumbnail was. No modal, separate Watch page, new tab, or navigation for playback.

The [interactive prototype](https://lp-witching-hour.sunnypath128.chatgpt.site) illustrates clip cards and continuous viewing. Its dialog, standalone header, browser polling of ESPN, and dated replay fallback are prototype shortcuts. Do not port them. This brief supersedes earlier homepage ordering and the prototype's player behavior. Keep existing LP styling, capabilities and access rules. The scope is the web homepage. No native app rewrite, new rewards system, or changes to production.

## What the fan sees

Keep the existing navigation and compact Score Strip. The prop carousel follows the strip and sits outside all game phases. Render one scrollable page. Fans should never have to switch tabs to see the next phase.

| Section | First thing visible | Additional content |
| --- | --- | --- |
| Featured props | Editorial prop headline and research chart when available | Carousel controls and research link |
| Live | Matchup, score, period and clock | Game link, verified prop progress and current game stories |
| Live highlights | Compact clip cards beneath the scores | Matchup, live score, play context and individual inline playback |
| Upcoming | Next start time, matchup, pregame lead and summary | Featured prop, line, provider, existing projection and history where available, preview and research links |
| Past | Final score, OT or other result detail, postgame headline and recap | Inline decisive plays or recap video, verified results of featured props and a link to the full game |

**Illustrative Sunday.** A fourth-quarter touchdown cuts a deficit to one. Publish the updated score and verified play immediately. When the exact clip arrives, add its poster and play button to that same item. On the next possession update the live score in place. Keep the original play's score and clock labeled “At the play” if available. Below live games, show the next kickoff's preview and featured prop, followed by the earlier finals and recaps. When the game goes final, move its existing content into Past even if the writer has not finished the recap.

### Fit this into the current page

- Preserve carousel controls, artwork, chart access and free-card eligibility. Open with upcoming props in editorial order, then frozen live and final research. Keep the Live heading below the carousel. Never put video or a playlist control in a phase heading.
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
- Only one clip plays at a time. Starting another stops the previous player and any conflicting LP game radio. No unrequested autoplay on page load. Standalone playback ends in place. **Watch all** appears only below Final scores in End-of-day highlights after the current scoreboard confirms all non-canceled, non-postponed games are final. Hide it for an empty or incomplete slate, stale scores, missing scoreboards or no eligible clips. Exclude historical finals outside the current slate. It starts with the first eligible play and advances in the same inline player, updating the matchup, score, headline, timestamp and link with each clip. Provide Previous, Next and Stop. End after the last clip. Do not loop or scroll the user down the page.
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

- [ ] Both layouts show featured props above live scores, compact highlights below scores, then Upcoming and Final scores in visual and keyboard order. All prior homepage functions remain reachable. Test live-only, upcoming-only, finals-only and empty slates.
- [ ] Replay pre → in → post without reloading. Verify delayed clip, delayed recap, overtime, midnight crossover, corrected score, partial response and a postponed game. No duplicates, lost items or false live labels.
- [ ] Test on mobile and desktop with real supported footage. Confirm playback time advances inline, route stays unchanged, no dialog opens, and only one audio source plays. Check that Watch all is absent with any live or upcoming game. On a completed slate let Watch all finish at least three clips across two games without manual Next. Verify end, blocked playback, failed source and refresh during playback.
- [ ] Verify pregame lines freeze correctly, pending results stay pending, and guest, Free and Pro views preserve access rules. Check research search, chart opens, news, carousel, picks and game links.
- [ ] Run applicable homepage, highlights, NHL goals and story tests plus frontend type checks and build. Check network traces for zero video streams before Play, no duplicate desktop/mobile requests and no request count proportional to card count. Confirm a new cached clip appears by the next successful visible refresh.
- [ ] Return branch and SHA, desktop and phone screenshots, playback recording, provider-by-provider results, before/after request counts and unresolved gaps. Distinguish fixture results from real server and browser evidence. A source link alone fails inline playback acceptance for that provider. Leave merge and deployment for separate approval.
