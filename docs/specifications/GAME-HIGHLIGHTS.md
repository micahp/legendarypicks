# Game highlights: official video discovery and play-by-play enrichment

[Specifications](README.md) · [Handbook](../README.md) · [Existing game detail contract](../SPEC-game-detail-tabs.md) · [Data coverage contract](../DATA-COVERAGE-CONTRACT.md)

**NFL web pilot · 2026-12-26.** The remaining design below describes the wider proposal. The pilot supports NFL regular season games with public NFL.com links. It uses the NFL game tag and a single publisher play ID prefixed with the event ID. The client requires an exact match against the existing play list. Compilations and unmatched videos remain game-level only.

From `backend/`, run `python3 nfl_highlights.py --game-id 401873132` with an existing scoreboard snapshot containing season and week or a stored final with drives. Set `LP_DB_PATH` to the same database as the API. Check `/api/nfl/game/401873132/highlights`, then open Highlights and Play-by-Play → Video on `/game/nfl/401873132`. No raw video is stored. A failed publisher fetch retains the previous catalog. The optional systemd timer runs the collector for games within eight hours of kickoff, one NFL.com game page per eligible game per run. Deploy the service and timer separately. The browser can refresh catalog data without refreshing ESPN play-by-play.

Local replay of archived Dec 20 finals with real NFL.com listings yielded 19 clips and 16 play links for JAX–HOU, 25 and 21 for ATL–WAS. With the ESPN client instrumented, game detail plus plays and ten catalog reads used two ESPN fetch calls per game without a stored final (same as dev) and one with a stored final (dev used two). These checks cover completed games only. Live publication lag, future publisher markup changes and production traffic remain unverified.

### Finished-game recap · 2026-12-28

A finished NFL game page opens on the score, then a recap headline over a photo, the pregame featured prop with its result, four clips and the tabs. The game page is the postgame article: News recap cards link to it. Code: `backend/nfl_recap.py`, `components/Game/GameRecap.tsx`.

- **Headline.** Read from the stored final: the score after which the winner was never tied or behind, named only when it came in the fourth quarter or overtime. Everything else reads "Winner beat Loser, score". No generated text.
- **Photo.** A usable `hero` image from the [editorial library](../research/editorial-images/README.md) for the scorer or passer, matched by ESPN athlete ID. Without one the winner's team color is the background. Credit, source and license links sit below the photo. A recap only looks in the library. It never queues an image job.
- **Featured prop.** Graded against the line published before kickoff. Settled props supply the player's final stat only.
- **ESPN clips.** The stored summary already lists ESPN's videos for the game. LP shows the title, length and a link to ESPN's page, only between the stated embargo and expiry (about 48 hours). It adds no ESPN request, and it does not use the media files or thumbnails. ESPN names no play for these clips, so they never appear in play-by-play. After expiry the row falls back to the selected X posts.

**Playback test, JAX at DAL (401873154), desktop and phone, on the game page at the dev address, December 28:**

| Source | Result |
|---|---|
| X, `@dallascowboys` posts (Lamb 2137372922029248974, Spann-Ford 2137389178694291689) | Played inline. Player time and frames advanced |
| X, `@NFL` and `@Jaguars` posts (the other six) | No player. X shows "View video on X" |
| YouTube, NFL and Jaguars videos (luKJnmtCskI, fQNkD952T0o, 7UM1qQvDuxE, NedkF2zVDsE, TpudIeJO-lQ, n8lSxLPJGLU) | Blocked: "This video contains content from NFL, who has blocked it from display on this website or application". The watch link remains |

Do not build the page around NFL YouTube embeds. Opening the videos on YouTube itself was not verified: YouTube asked this server to sign in.

**Still photos.** Viewing, embedding, extracting and republishing are separate permissions. The [YouTube terms](https://www.youtube.com/static?template=terms) do not allow reproducing content without permission, and NFL Films requires a written contract for any use of NFL footage. No frame was captured. Shots to request from a licensed photo service, in order:

1. Ameer Abdullah's go-ahead touchdown and celebration, Q4 11:58. Matches the headline.
2. Montaric Brown's second interception, Q4 6:16. It set up the last field goal.
3. George Pickens high-pointing the ball, Q2 0:23. Better for a Dallas story than a Jacksonville win.
4. Bhayshul Tuten breaking free, Q1 12:04.

These are game-clock times. The frames themselves were not reviewed.

## Objective and source decision

Make Legendary Picks game detail useful during and after a game: a Highlights tab and a watch indicator on individual plays, backed by one relationship between official clips and existing canonical plays. The same relationship can later power athlete pages, personal feeds and key-moment recaps. Do not create a separate sports video network or require a new social dependency.

**Official publisher first. X is optional, not a prerequisite.** NFL.com publishes individual play highlights, not just full-game compilations. Start by measuring its own game/video listings and any documented or authorized metadata and links. A league-provided game or play identifier would be stronger than inference; inspect it before building a matcher. The same play may be available on a league website, team site and social media. Byte-equivalence across platforms has not been verified. Test direct publisher coverage, delay, playback permission, metadata completeness and costs before adding X; add social or other authorized sources only if they provide meaningful incremental coverage or timeliness. For college football investigate CFP, ESPN, Bowl Season and conferences; NBA, NHL and MLB official sites are later source candidates, not verified integrations. Avoid maintaining one account per bowl/team unless evidence warrants it.

### Evidence: NFL Week 15, ATL at WAS, December 20, 2026

- [NFL.com deep-ball interception clip](https://www.nfl.com/videos/jayden-daniels-dials-launch-codes-to-demarcco-hellams-for-deep-ball-int): directly opened and observed a 24-second player, with broadcast frame showing ATL 14–WAS 14, Q3, 0:51, 1st-and-10 and J. Daniels.
- [NFL.com distinct late-game interception clip](https://www.nfl.com/videos/demarcco-hellams-closes-the-show-with-int-of-jayden-daniels): same athletes and event type, different play. Page discovered, video frame not inspected.
- [CBS play-by-play](https://qa.img.cbssports.com/nfl/gametracker/playbyplay/NFL_20261220_ATL%40WAS/): Q3 0:53, 1st-and-10, Daniels intercepted by Hellams with a nine-yard return.
- [Falcons official game breakdown](https://www.atlantafalcons.com/news/game-breakdown-what-happened-in-falcons-vs-commanders) confirms two Hellams interceptions, one late in Q3 and another late in Q4. [Public play-by-play mirror](https://espntoday.pages.dev/nfl/playbyplay/_/gameId/401873127) gives the latter as Q4 0:14, 2nd-and-10. Treat the mirror as supporting evidence, not a canonical LP game-ID mapping.
- [Falcons Wire report](https://sports.yahoo.com/nfl/articles/falcons-score-two-tds-intercept-203248665.html) reproduces an @NFL post about the Q3 interception ([media link](https://pic.twitter.com/2krflIgHdb)). X media could not be opened in the research browser; exact social post ID, creation time and frame equivalence are unknown.

| Evidence | Q3 candidate | Q4 candidate |
|---|---|---|
| Same passer, defender, interception | yes | yes |
| Quarter matches captured frame | yes | no |
| Clock | 0:53 vs 0:51 (2 seconds elapsed) | 0:14 in a different quarter |
| Down and distance | 1st & 10, matches | 2nd & 10, contradicts |
| Manual decision | selected | rejected |

This supports the hypothesis that scoreboard evidence can resolve ambiguity which caption-only matching cannot. A broadcast clock can differ from the snap clock or show a replay's state; never require equality or treat this single case as a universal 2-second threshold. Evidence is a manual visual transcription, not OCR output. No original media or screenshot is persisted here. No measured automated precision, latency or LP database join yet.

## Follow-up source investigation — 2026-12-22

**Discovery is simpler than expected.** Opened the [official ATL/WAS game-center Highlights & Replays tab](https://www.nfl.com/games/falcons-at-commanders-2026-reg-15?tab=highlights-replays), expanded Load More until exhausted, and counted 25 highlight tiles: 22 labeled in-game, one game compilation, one team compilation, one player compilation. The premium replay list is separate and excluded. The visible tiles expose titles, duration, category, a slug-like test identifier and list-position data (e.g. 4:25); these are not proven stable API IDs. The game route itself includes season/week/home/away. Both interception clips are present. A video detail page's related-video carousel instead includes unrelated recent games, making it a poor source for game membership. The [league-wide game highlights channel](https://amp.nfl.com/videos/channel/game-highlights-vc) is a potential secondary discovery path.

**Publication metadata exists without X.** Both official clip pages expose public Schema.org NewsArticle JSON-LD with headline, description, datePublished, dateModified, url, embedUrl and articleSection. Open Graph metadata on the inspected compilation also exposed a thumbnail. No direct game/play ID was found in the inspected clip JSON-LD. embedUrl is the same ordinary NFL.com page, not proof of authorized third-party embedding. The official game center Recap > All Drives > Q3 > Washington interception exposes the actual play text, clock and down/distance; the expanded play did not visibly expose a video link. A canonical publisher-supported clip↔play association remains unverified.

| Clip | datePublished (UTC) | dateModified (UTC) | Duration | Actual sampled frame | Play clock |
|---|---|---|---|---|---|
| [Q3 deep interception](https://www.nfl.com/videos/jayden-daniels-dials-launch-codes-to-demarcco-hellams-for-deep-ball-int) | 2026-12-20T20:25:50.737Z | 2026-12-20T20:42:32.688Z | 24 s | Q3 0:51, 14–14, 1st & 10 | Q3 0:53 |
| [Q4 game-sealing interception](https://www.nfl.com/videos/demarcco-hellams-closes-the-show-with-int-of-jayden-daniels) | 2026-12-20T21:30:57.853Z | 2026-12-20T21:31:08.664Z | 30 s | Q4 0:11, 22–21, 2nd & 10 | Q4 0:14 |

Both video frames were visually observed on NFL.com. The later clip was observed after an ad. Publication times differ by 65m 7.116s; game elapsed seconds differ much less. The actual real-world snap timestamps have not been verified; neither clip's publication latency is known. Game-center ordering is a soft prior rather than chronology: the two-point conversion is listed before the preceding touchdown, with a sack tile between them. Another title describes a 58-yard fumble return while the NFL game's scoring summary reports 57 yards; do not hard-reject every title yardage mismatch. Publisher game book is a verification reference, not permission to republish its full PBP: its [front page](https://static.www.nfl.com/image/upload/v1797841520/gamecenter/ac605e66-4feb-11f1-abca-2c54536568a9.pdf#page=1) explicitly restricts reuse.

**Direct API/rights:** [NFL Cloud Video](https://nflcloudvideo.com/) advertises an API and requires access/application ID from its team for external customers. This is a lead for an authorized feed, not evidence we have credentials, that the API offers these public highlights, or that any particular license/cost is available. Public page observations do not establish bulk collection/embedding permission. For a low-risk pilot use verified official links, then seek documented access and permitted playback; do not use private endpoints or extract/rehost video streams.

### Cross-league extension: direct official discovery also exists outside NFL

- NBA: [OKC–ATL, 2026-12-20 game page](https://www.nba.com/game/0022600405-thunder-vs-hawks-atlanta-ga-12-20-2026?watch=) lists individual highlights and compilations. Two distinct Aday Mara alley-oop [clip A](https://www.nba.com/watch/video/aday-mara-rises-to-finish-the-alley-oop-5?game-highlights=0022600405&plsrc=nba) and [clip B](https://www.nba.com/watch/video/aday-mara-slams-home-the-alley-oop-9?game-highlights=0022600405&plsrc=nba) URLs explicitly carry the same NBA game ID, 0022600405. The exact play IDs, timestamps, frame extraction, NBA data rights and LP crosswalk remain untested. This suggests the same game-scoped adapter and ambiguity regression.
- College football: [Bowl Season's CFP Boise State–Texas game guide](https://media.bowlseason.com/bowls/cfp-first-round-49/?phase=postgame&tab=notes) indexes official CFP/ESPN videos; [ESPN's official first Wingo touchdown clip](https://www.youtube.com/watch?v=n6WEKgHQvZ0) is distinct from the 3-touchdown compilation. Check each source's date semantics, especially the guide's inconsistent displayed dates; do not treat a compilation as a single play. Coverage outside CFP and embed eligibility remain unmeasured.
- NHL: [official game recap channel](https://www.nhl.com/video/topic/game-recaps/) plus [official video listings](https://frontend.d3.nhle.com/video/) expose individual scoring clips and full-game recaps; game-specific event mapping is not tested. MLB remains a future investigation.

**Revised first implementation:** canonical LP schedule → official game-scoped catalog → allowed clip metadata → direct play association if available, else metadata/clock matcher → persistent link → native/web game detail. Hold X, generic social search, OCR for unambiguous joins, and full-video AI outside the first implementation. Unknown coverage and live discovery delay are blockers to claiming completeness. The game-level Highlights tab can be validated independently of play-level matching, clearly labeling clips whose specific play is not linked. No source adapter, production database write, benchmark automation or embed playback has been implemented or tested in LP.

## Live-game release gate and first live observation — 2026-12-22

**Owner requirement:** Highlights must work during games, not only after final. Do not treat retrospective matches or a game-level clip catalog as proof of live integration. Prefer existing game-scoped data before introducing a scraper or new provider.

### Live source observation: NCAAF Puerto Rico Bowl (Delaware at Miami Ohio)

The local managed-dev URL was unreachable from the remote environment (connection refused). Read-only public LP API queries succeeded; no production write, service change or new ingest was made.

- [LP scoreboard](https://legendarypicks.xyz/api/ncaaf/games?date=2026-12-22), HTTP 200 at 19:29:30 UTC, source scoreboard_snapshots, age 9 seconds. Game 401874409, 18:30 UTC kickoff, state in, Q2 7:33, score 0–0.
- [LP play-by-play](https://legendarypicks.xyz/api/ncaaf/game/401874409/playbyplay), HTTP 200 at 19:29:41 UTC: available=true, 39 Q1 and 23 Q2 rows (62 total), no source-age header. The interception below was already present in LP.
- [Existing ESPN summary source](https://site.api.espn.com/apis/site/v2/sports/football/college-football/summary?event=401874409), HTTP 200 at 19:29:57 UTC, state in, Q2 6:48. Raw summary includes drives, wallclockAvailable=true, and **videos** with one already-published clip. This is the same upstream source used by LP's summary helper; no X, NFL.com scraping, or separate source request is needed to obtain these fields when the summary has them.
- Clip [Toney Coleman Jr. interception](https://www.espn.com/video/clip/_/id/50860162/toney-coleman-jr-grabs-interception-vs-delaware-blue-hens), ESPN video ID 50860162, duration 22s, originalPublishDate 2026-12-22T18:52:27Z, lastModified 18:52:32Z at first observation; explicit device/time restrictions fields exist. Store permitted metadata and official page reference, honor stated restrictions; do not use media URLs to bypass authorization or assume embedding rights.
- Matching raw play ID 40187440975, Q1, text snap clock 7:36, structured display clock 7:28, down/distance 2nd & 10, pass interception by Coleman Jr., return 2 yards; wallclock 2026-12-22T18:47:52Z. Match manually identified using game scope + athlete + event type + timestamp; only one interception in captured PBP. Source play wallclock to original clip publication delta = 275 seconds (4m35s). This is not independently synchronized true event-to-publication delay or measured ingestion latency; first observer capture was much later.
- A second read at 19:30:44 UTC, Q2 6:45, still returned video ID 50860162 and identical originalPublishDate but revised headline (now says Coleman hauls in an INT for Miami Ohio). Therefore idempotent upserts must use provider video ID, not headline, URL slug or text hash; preserve publication time separately from modification/first-seen. No second video appeared in these two bounded observations. The clip was discovered during a live game; its playback and OCR were not tested in this observation.

### Existing LP code: use the data already being fetched

- [summary helper](../../backend/espn_client/soccer.py) calls ESPN summary with a 20-second in-process cache. [football_summary_plays](../../backend/espn_client/nfl.py) preserves raw IDs and fields while flattening previous/current drives, deduplicating IDs. The [play-by-play projection](../../backend/routers/games/game_detail.py#L454-L548) strips ID, numeric period, wallclock, down/distance and other fields before returning the public UI response. Add an additive stable-ID representation rather than reconstructing from display strings or using index keys.
- [ingest_game_summaries.py](../../backend/ingest_game_summaries.py) is **not a live collector**: its candidate query requires post state, unresolved props and no stored row; it verifies completed=true and inserts once. [stored_summary.py](../../backend/settlement/stored_summary.py) defines the existing persisted raw payload used for settlement. Do not mutate settlement final-only semantics or overwrite final evidence with live snapshots. Inventory other existing live writers; reuse a single authorized game-summary acquisition path with bounded TTL and normalized consumer-specific live clip/association storage. If none exists, add a focused ingest job using the existing ESPN client and LP scoreboard rather than a separate collector per app/user.
- Source metadata may already cover multiple leagues on one endpoint family; verify NFL/NBA/NHL/MLB separately against real live/final payloads prior to building publisher-specific adapters. Direct NFL/NBA catalog remains supplementary if it provides meaningful extra coverage.

### Live lifecycle and acceptance

1. Use LP schedule/scoreboard to select verified live games (state in, not merely start time passed); preserve canonical league/event identity and source age/status. Reuse existing acquisitions first. Only if the request-budget gate below demonstrates headroom and a coverage gap, poll authorized summaries through one shared ingestion path at a cadence derived from that measured headroom; pause/back off on rate limits, delays, errors and stale upstream data. Do not fetch a video or new upstream summary per mobile client request.
2. Apply idempotent game, play and video upserts using stable provider IDs, keep source publication/modified/wallclock, poll first_seen, matched_at, persisted_at, API_visible_at and device-visible time separately; handle clips arriving before and after their plays. Unmatched clips remain game-level with honest labels; reconcile when PBP or clip metadata changes. Numeric period + time interval (start vs end clock), team, athlete identity and event type support matching; publication delta is a prior, not a universal hard cutoff. Missing clock is unknown, not zero.
3. Real observed negative case: Q2 at 7:48 snap / 7:41 display clock LP text describes a J. Silver rush crossing the goal line nullified by holding; scoringPlay=false, score 0–0. A highlight may show an apparent touchdown even when a penalty, replay review or stat correction negates it. Never label it a valid scoring play from video/title alone. Preserve canonical corrected outcome, link with corrected description if valid, retract bad associations and update UI without duplicate tiles.
4. Continue a bounded post-final reconciliation until source completeness stabilizes or the agreed cutoff; do not treat a late-arriving clip as a different game. Preserve deleted/expired/restricted states and last-good data with age; do not assert zero highlights when source unavailable.
5. Release gate: at least one complete observed live NFL game and one NCAAF game (and each additional supported league before shipping its live support), captured from pregame through post-final. Use real publisher observations and LP API, verify clip discovery while state=in, exact game identity and at least one actual clip-to-play match appearing on native game detail during the game. Exercise new, revised, delayed, duplicate, reversed and unavailable records plus resumed polling; validate app renders and authorized playback/link fallback, correct backfill after final and no incorrect game association. Measure publisher delay (source play wallclock to publish), discovery delay (publish to first_seen), processing delay (first_seen to persisted), and end-to-end device delay, with medians/p95 and denominators. Initial controllable target: p95 publish-to-visible <=120s for clips exposed by the active authorized feed, with an explicit missing/ineligible denominator and source clock caveats; do not promise that an upstream clip is published within 120s of an on-field play. Keep the >=95% held-out exact-play precision pilot gate and false-match regression tests; disclose sample uncertainty and abstentions.
6. Stop if existing summary has adequate live coverage and stable IDs: no X, image OCR, separate publisher scraper, or mandatory multimodal model without measured gap. First verify whether using the minimally enriched existing ESPN summary ingestion path satisfies both discovery and exact-play linking.

**Status:** first live data availability and manual correlation proven for one NCAAF event, two live observations. Live ingestion, automatic matching, app/API integration, end-to-end latency, full-game live coverage and other leagues remain unverified. No production changes or continuous background monitoring were performed.

## ESPN request-budget gate — 2026-12-22

**Owner requirement: do not make existing scoreboard rate limiting worse.** Parsing `videos` from a summary already acquired for another purpose adds zero ESPN HTTP requests. That is not equivalent to zero incremental requests for unattended coverage of every live event. The existing scoreboard is a league/day endpoint, not an event-summary poller.

### Source audit (dev, 2026-12-22; no new ESPN calls for this audit)

- [Scoreboard ingest](../../backend/ingest_scoreboards.py#L295-L360) calls `espn.games(league,date)`, then `scoreboard_raw(league,date)` from the same 20s cache. The [live runner](../../backend/ingest_scoreboards.py#L675-L696) iterates league/date targets, not all games; [production live timer](../../ops/systemd/legendarypicks-scoreboards-live-prod.timer) is one tick/minute, and [schedule timer](../../ops/systemd/legendarypicks-scoreboards-prod.timer) is every ten minutes. Story warmup can spend additional requests. Inspect raw scoreboard payloads already in the existing disk cache for useful video fields before considering any separate acquisition; live scoreboard video/complete-PBP coverage has not been established. Do not add another scoreboard call to investigate or collect them.
- [Scoreboard serving](../../backend/routers/games/scoreboard.py#L208-L259) is snapshot-first but still calls ESPN on missing/stale/unavailable snapshots and uncaptured historical days. Do not extend that fallback pattern to highlights.
- [Play-by-play](../../backend/routers/games/game_detail.py#L454-L548) currently calls `espn.summary` on the request path. [Boxscore, lineups and other consumers](../../backend/espn_client/soccer.py#L19-L25) share a URL-keyed 20-second cache. [Client config](../../backend/espn_client/config.py#L37-L74) uses site.web.api.espn.com for both scoreboard and summary, and disk cache only when configured. [Fetcher cache](../../backend/paced_http.py#L537-L577) is per-process memory plus optional disk, not a cross-process single-flight coordinator. Concurrent cold misses and different workers/timers can duplicate calls; do not promise a strict one-call-per-TTL ceiling. Stale fallback is not proof of fresh publication.
- [Final-summary settlement job](../../backend/ingest_game_summaries.py) fetches completed unresolved-prop games once; it is not a live all-games collector. Extract permitted highlights from held final summaries without refetching; keep final settlement semantics intact.
- [Historical outbound-budget research](../DESIGN-request-budget.md) and [.claude/skills/espn-request-budget/SKILL.md](../../.claude/skills/espn-request-budget/SKILL.md): 27,801 requests in Aug 18–19, median preceding 60s traffic 63 for refusals versus 36 for successes; scoreboard ingestion 71% of traffic in that sample. These are historical empirical conditions, not current thresholds or contractual quotas. A separate Aug 24 burst also refused serving traffic for four minutes. No production spend log or current systemd runtime state was available in this investigation. No claim of current limit, usage, or available headroom.

### Marginal-cost model and ordering of work

| Option | Incremental upstream requests |
|---|---|
| Parse existing successful scoreboard/summary responses and held final summaries | 0 |
| Open Highlights tab against LP's stored clips | 0, regardless of users |
| Separate game-summary poller, N live games at T seconds | Up to 60N/T per minute before cache savings/retries; minus any proven replaced requests |
| Separate publisher collector or per-clip metadata/video download | Extra requests, not justified for initial version |

A 60s loop over 10 simultaneous games can add 10/min; 20 games at 30s can add 40/min. An individual league scoreboard fetch is not equivalent to those per-game requests. Never schedule a new fan-out from the previous proposed 30–60s cadence without measured headroom. The 20s summary TTL is not a safe global polling interval.

**Phase 0:** collect already-fetched payload evidence with no additional ESPN calls, use immutable video IDs, persist clip metadata and play identity on the existing acquisition/processing boundary. DB-only highlights serving. This saves requests and may yield useful coverage but on-demand-only summaries cannot guarantee live highlights for games nobody is viewing. Check raw scoreboard for video coverage from already acquired payloads; if insufficient, evaluate the next phase.

**Phase 1:** measure production history before authorizing any unattended live-summary collection: use existing [spend_report.py](../../backend/spend_report.py) and `backend/data/http-spend.jsonl` (or configured LP_HTTP_SPEND_LOG); filter genuine non-cached calls to the configured host(s); break down by route family, process, status, minute and league/game identity where available. Existing logging aggregates path families and does not preserve per-event query parameters; supplement IDs only if needed, without extra HTTP calls. Measure rolling 60s/5min peaks and p95, 403/429 rate, cache-hit rate, concurrent worker overlap, and scoreboard age; compare representative busy slates before/after. The current report has hourly/refusal diagnostics, so compute shorter rolling windows from the existing log rather than infer from hourly averages. Confirm actual deployed timers/worker count/cache config separately. Estimate deduplicated replaced traffic.

**Phase 2 (only after budget evidence):** if live coverage remains inadequate, replace duplicated request-time summary acquisition with one bounded shared game-summary owner feeding PBP, boxscore and highlights (and reuse fresh final data for settlement only after its finality/identity validation). Use existing scoreboard as lifecycle selector, not another scoreboard poller. Cache/persist across workers and timers with per-event single-flight; consume user-independent DB snapshots. Allocate spare budget to live summaries after core score freshness, pace across all active games and other jobs, degrade gracefully and postpone low priority work. On 403/429 or depleted budget, pause optional acquisition, respect Retry-After where supplied, retain last-good clips with age and avoid retry storms. No host rotation, per-clip requests, X, automatic historical backfill, or new overlapping scheduler in the baseline. Do not build a broad cross-process limiter until measurements show that it is needed; the existing per-process limits and scoreboard lock do not themselves enforce a global host budget.

**Release criteria:** zero incremental ESPN calls caused by adding highlights to an existing summary fetch or loading its API/UI; prove by comparing instrumented request counters under repeated/concurrent tab access and cache expiry. For unattended live coverage, require an explicitly approved bounded net request allowance backed by measured busy-slate headroom; no deterioration in scoreboard data age, 403/429 rate or serving latency versus the matched baseline, and measured highlight publication-to-visible delay/coverage from the live gate above. If rate limiting or scoreboard age worsens, disable optional summary acquisition first. Existing live scores take precedence over optional clips. No implementation, production changes, new ESPN requests, or current spend-log measurements performed for this audit.

## Existing LP integration and gap

At inspected dev search snapshot [f62380e1](https://github.com/micahp/legendarypicks/tree/f62380e1f9ed5ca37a73059c64d9d71dde374b1f), the web game-detail route has a [per-tab play-by-play endpoint](https://github.com/micahp/legendarypicks/blob/f62380e1f9ed5ca37a73059c64d9d71dde374b1f/backend/routers/games/game_detail.py#L454-L548). NFL/NCAAF use football_summary_plays; the output currently projects clock, text, away/home scores and scoringPlay, grouped into labeled periods. It does not expose a stable play ID, numeric period, participant IDs, down/distance or wall-clock timestamp. [PlayByPlay.tsx](https://github.com/micahp/legendarypicks/blob/f62380e1f9ed5ca37a73059c64d9d71dde374b1f/components/Game/PlayByPlay.tsx) also uses array indexes for rendered keys and defaults to scoring plays. An interception may not appear in that default filter.

Before implementation inspect the actual active mobile branch, raw publisher play identity/metadata, existing DB ingestion and ID crosswalks. Reuse them; do not infer that a stable identifier exists merely because a row is displayed. Resolve the external clip's game and play to stable canonical LP IDs; no name-only joins, invented IDs or duplicate athlete rows. Expose stable play references in the API and UI without regressing existing clients. Missing or unreliable identity goes to review. The existing tab fetches ESPN summary; do not extend this request-time source-fetch pattern for new highlight discovery. New ingestion is asynchronous and serving is DB-backed, per AGENTS.md.

## Proposed data flow

```mermaid
flowchart TD
  A[Official publisher discovery] --> B[Clip reference and metadata]
  B --> C[Resolve canonical game]
  D[Existing canonical play-by-play] --> E[Candidate plays]
  C --> E
  E --> F{Unique reliable match?}
  F -->|No| G[Authorized frame sampling and scoreboard extraction]
  G --> H{Evidence resolves ambiguity?}
  F -->|Yes| I[Persist verified clip-to-play link]
  H -->|Yes| I
  H -->|No| J[Review or abstain]
  I --> K[DB-backed game detail API]
  K --> L[Highlights tab and play watch indicator]
```

- Discovery: incremental cursor; deduplicate by provider and immutable external clip ID, not caption. Record source URL, author/publisher, title, publication time UTC when actually supplied, discovery time, access/playback status and provenance. If there is a documented match ID or play ID, verify it and prefer that join.
- Candidate matching: league, canonical game identity, normalized player aliases mapped to stable IDs, event type, official game ordering, yardage/score and period. Use publication time only as a soft prior against trustworthy real-world play time or bounded ingest observation; delayed/reposted clips and clock stoppages break naive timestamp comparisons. Do not confuse wall time with game clock.
- OCR/frame evidence: where authorized, sample a few frames before/during/after the play; extract scoreboard teams, period, clock, scores, down/distance or sport-specific equivalent, with raw readings and confidence. Compare plausible snap-to-end clock interval and pre/post-event score with canonical plays. Athlete recognition and full video model only if cheap evidence leaves unresolved cases. Missing/contradictory evidence does not force a match.
- Persistence: proposed clip source record and clip-to-play association with match evidence, match version, review state and valid/removed status. Many source clips may refer to one play; one compilation can refer to multiple plays or be game-level only. Choose one representative watchable clip per play while retaining alternate source references. Keep source provenance; distinguish unavailable, unmatched and no clip observed.
- Presentation: provide an attributed Highlights tab, chronological or key moments, and indicators on matching play rows including non-scoring plays. Avoid duplicates and fake media. Use official links or authorized embeds subject to source rights, availability and playback policies. If embedding is not supported, link out; no downloading/rehosting broadcasts or circumventing access controls. Confirm mobile iOS/Android and web playback, removal handling, loading and empty states before claiming a working feature. No broad media retention or model inference on API request paths.

## Baselines and stopping conditions

1. Start with one completed NFL game (ATL/WAS) and both interceptions; manually label the exact plays and verify direct-source playback. Inventory published IDs, official clip listings, and actual LP game/play records. If the publisher exposes a reliable play identifier, use it, and do not implement OCR for those clips.
2. Expand to a small labeled retrospective set of 30–50 official clips, including games with multiple similar events, replays, ambiguous captions, missing scoreboards, duplicates and unrelated posts. Then run one live game and record source discovery delay and coverage. Include negative examples. Keep a held-out set before selecting thresholds.
3. Compare on identical clips: direct ID join (where available), metadata/caption+game context, plus publication timestamp, plus scoreboard OCR, optional vision fallback. Measure exact play precision (correct published / all published), recall (correct matches / all labeled eligible clips), abstention, coverage of eligible publisher clips, median and p95 event-to-discovery/link delay where timestamps exist, and cost per valid link. Report counts and missing timestamp denominator. Proposed gate: >=95% observed exact-play precision on held-out pilot, no unresolved known wrong links; report uncertainty, and require larger representative evaluation before automatic rollout. Compare recall and latency against simpler baseline; remove expensive stages that do not improve them materially.
4. Run one direct official-source pilot first. Only add X if measured coverage or latency gaps justify its access/cost/dependency. Investigate documented access and licensing rather than assume visibility implies permission to redistribute. [X embed help](https://help.x.com/en/using-x/how-to-embed-a-post) and [recent-search documentation](https://docs.x.com/x-api/posts/search/introduction) are optional-source references, not required architecture.

**Next deliverable:** a bounded, read-only discovery/matching experiment using real LP play records and authorized official clip metadata, including the two-interception counterexample. Document source coverage and permissions before committing to automatic ingestion or mobile work. No production change, new service, runtime implementation, or deployment is implied by this specification.
