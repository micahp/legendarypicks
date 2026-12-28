# Participatory sports experience

[Specifications](README.md) · [Onboarding](MOBILE-ONBOARDING.md) · [Mobile competition](MOBILE-COMPETE.md) · [Bracket Challenge](BRACKET-CHALLENGE.md) · [Highlights](GAME-HIGHLIGHTS.md)

**2026-12-22 — Proposed product contract.** Owner direction: make Legendary Picks a compelling recurring sports experience. This document specifies the product hypothesis, not verified implementation or retention. Existing onboarding phase gates and competition rules remain authoritative.

## Objective

ESPN tells fans what happened; analytics help explain it; Legendary Picks gives fans a way to participate. Combine an athlete-centered personal sports universe with the visual simplicity of Cash App. The product should be worth returning to even without betting, winning, or receiving notifications. Optimize for meaningful voluntary participation, not time spent or compulsive use.

## Core loop

| Sports lifecycle | Fan action | Product response |
|---|---|---|
| Discovery / morning | Follow athletes, read relevant stories | Finite personal edition, verified connections, overnight results and upcoming games |
| Pregame | Research and optionally submit a lineup or prediction | Explain matchup, rules, eligibility, deadline and confirmation |
| Live | Follow games and chosen athletes | Scores, matched highlights, performance and provisional competition standings |
| Postgame | Review outcomes | Settled results, rank, personal record and evidence-backed recap |
| Next competition | Choose whether to participate again | New real sporting opportunity; previous history remains intact |

The sporting calendar supplies the cadence. No artificial events, fabricated social activity, punitive streaks, randomized rewards, loss-chasing prompts, wagering upsells after losses, or pressure to stay online. Users may skip any cycle without penalty.

## Product surfaces

- **Home / For You:** one leading relevant story or actionable competition update, followed by athlete/team stories, upcoming games and results. Rank by actual relevance, editorial significance and freshness; do not bury major league news. Deduplicate by event and entity. Include source, timestamp and clear destination. Show a caught-up state.
- **Scores and game detail:** existing scores remain independently useful; connect to relevant athlete performance, previews, recaps, official highlights and the user's competition entry when applicable. No duplicate scoreboard polling for competition cards.
- **Play / Compete:** current eligible competitions, rules, draft/edit/submit, server lock, provisional and final standings, results and history. Start with the existing weekly NBA lineup work; CFP bracket remains a separate competition with its own rules. Navigation labels are provisional.
- **Profile:** explicit follows, personal prediction history and competition record. Later, optional trophies, friend comparisons and rankings by chosen affiliations. Do not infer or expose private hometown/school history. No fabricated rankings or public disclosure by default.
- **News:** use existing ingestion and editorial work; pregame and postgame summaries become sourced feed items with canonical game links. Publisher image metadata is retained at ingestion where permitted, with honest fallback. Distinguish original analysis from publisher reporting.

Preserve onboarding's blue/light and green/dark palettes, accessible typography, reduced motion, guest browsing and existing web research surfaces. Avoid nested cards and competing primary actions.

## P0: prove the weekly NBA loop

Do not create a new game engine, currency, generalized tournament platform or social network. Reuse the existing NBA lineup contract, account/auth infrastructure, athlete IDs, scoreboard, box scores and settlement mechanisms after auditing their actual integration on the target mobile branch. The exact scoring, slots, lock and eligibility rules must come from the existing NBA contract, not this strategy document. If that contract is absent or inconsistent, resolve it before implementation.

1. Discover the current competition from Home and Compete.
2. Inspect rules, choose eligible players, validate and submit using the existing account system. Guest browsing remains available; preserve drafts through sign-in where supported.
3. Reopen the app and see the same authoritative entry, lock state and relevant game updates.
4. See provisional standings during play and final standings only after validated settlement.
5. Review a durable personal result and optionally enter the next week.

No monetary entry fees or prizes in this experiment. Private groups, public profiles, cross-sport ratings and trophies are subsequent hypotheses, not P0 dependencies. Do not block discovery/feed delivery on fantasy.

## Integration contract

Reuse canonical league/game/player identifiers and existing account ownership. Server is authoritative for eligibility, deadlines, scoring and settlement. Writes are authenticated, authorized, transactional and idempotent; retries cannot create duplicate entries. Preserve versioned rules and entry snapshots. Distinguish draft, submitted, locked, provisional, final, corrected, canceled and unavailable states where supported; define transitions in the competition-specific contract before coding. Never substitute missing player data with zero without a rule. Corrections must update standings and history consistently and retain provenance.

Use existing ingestion jobs and persisted data; request handlers must not fetch ESPN or invoke generation providers. Compose feed items from existing stored facts and published content. Measure incremental requests, payload size, latency and upstream rate limits against the current app. No new polling loop or vendor without demonstrated need. Handle stale data, empty feeds, postponements, offline/retry, expired sessions and partial coverage explicitly.

Notifications are optional, granular, user-controlled and limited to meaningful events (e.g. requested deadline or result updates). Deduplicate, respect quiet hours and disable controls; never require push permissions to participate. No misleading urgency.

## Measurement and falsification

Hypothesis: adding a complete weekly participation loop to a useful personalized feed improves voluntary next-week return versus the same feed without competition promotion.

First establish baseline instrumentation and run a small observed usability pilot. Compare a feed-only control with a feed-plus-competition invitation cohort, using randomized assignment where feasible; retain access to existing features. Analyze by assignment, not only self-selected entrants. Record cohort dates, eligible users, sample sizes, missing events and uncertainty. No invented baseline or claimed uplift.

Primary endpoint: proportion of eligible assigned users returning in the next weekly competition window. Secondary endpoints: discovery-to-entry conversion, submitted-to-result-view conversion, next-week entry among prior entrants, voluntary sharing, and discovery/follow engagement. Report denominators separately. Guardrails: opt-outs, complaints, failed submissions, incorrect settlements, privacy incidents, feed usefulness, request volume and latency. Do not optimize session length, notification opens or wagering volume.

Proposed decision gate (requires owner approval): four completed weekly cycles, with a predeclared minimum detectable effect and sample size based on measured baseline; target at least +5 percentage points absolute next-week return without material guardrail regression. If sample is too small, report inconclusive rather than success. If no meaningful improvement at adequate power, investigate observed friction and reconsider competition emphasis before adding progression or social complexity. Stop immediately for material integrity/privacy defects.

Daily founder practice: observe at least one real user session or meaningful product interaction when feasible; record task, friction, evidence, hypothesis and next decision. Do not treat feature output as validation.

## Acceptance and release

- Trace real mobile Home → competition → authentication → submission → live data → settlement → history → next week on the target integrated branch.
- Verify two accounts, guest continuity, reinstall recovery where supported, concurrent submission, deadline boundary, duplicate retry, unauthorized access, combo-position eligibility, postponed games, missing stats and corrected results.
- Compare settlement and ranks against independent official box scores and hand-calculated fixtures. Verify ties and full eligible population, not only selected examples.
- Verify both themes, physical-device navigation, accessibility, opt-in/out and actual notification delivery if enabled.
- Compare request counts and payloads with baseline; confirm no new per-user upstream requests. Verify instrumentation without collecting unnecessary personal information.
- Record exact commits, environment, test results, deployment status and unverified paths. Component tests or a successful bundle do not establish the loop works.

## Open decisions and non-goals

Target mobile integration branch, current NBA implementation readiness, baseline retention, experiment sample size and exact navigation labels remain unverified. No change to model architecture, forecast claims, scoring rules, production services or release authorization. No standalone loyalty economy, infinite feed, manipulative engagement mechanics or real-money competition in P0. Expand only after evidence supports it.

This is a documentation-only proposal based on the existing product specifications and owner discussion; source execution and device behavior have not been audited for this document.
