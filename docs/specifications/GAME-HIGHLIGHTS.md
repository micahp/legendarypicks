# Game highlights: official video discovery and play-by-play enrichment

[Specifications](README.md) · [Handbook](../README.md) · [Existing game detail contract](../SPEC-game-detail-tabs.md) · [Data coverage contract](../DATA-COVERAGE-CONTRACT.md)

**Status:** proposed product/engineering specification, 2026-12-22. One manually verified video-to-play example, not an implemented ingestion pipeline or a validated automated matcher.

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
