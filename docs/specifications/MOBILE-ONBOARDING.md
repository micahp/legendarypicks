# Legendary Picks mobile experience and onboarding

[Specifications](README.md) · [Project overview](../../README.md)

**Phase 1 build brief · Revised December 30, 2026 · Implementation and outcomes unverified**
This document describes the intended consumer experience. It does not establish that any screen, integration, partnership or retention result exists.

## Delivery order — owner decision, December 11

| Phase | Scope |
|---|---|
| 1 — Onboarding and daily sports feed | Personal inputs, verified athlete, team and league discovery, explicit follows, guest continuity, personalized return feed, and access to existing scores, athlete pages and research. |
| 2 — Fantasy | Begin after Phase 1 onboarding and feed work is complete. Alumni and other personalized lineups, competitions and fantasy participation; detailed mechanics require their own specification. |
| 3 — Beyond the Game | Defer watch parties, community, history/culture as a standalone destination, local event discovery and related integrations. Preserve the longer-term direction below, but do not implement these as Phase 1 features. |

This revision replaces the December 11 six-screen concept. Preserve guest access, both themes and the existing sports tools. No production deployment, prediction changes or fantasy work is included.

## Visual system — owner decision, December 11

Retain **two intentionally different theme palettes** for the proof of concept and potentially longer. The blue/light and existing green/dark mockups were accepted as light and dark mode respectively, not competing rebrand proposals. Do not normalize them into one brand accent or change the existing web palette. The layout, features, content and navigation must remain equivalent across modes.

| Semantic role | Light mode — blue POC | Dark mode — existing Legendary Picks |
|---|---|---|
| Page | `#FFFFFF` | `#0F0F11` |
| Surface | `#F5F6F8` | `#18181B` |
| Text | `#0B0B0C` | `#E5E5E5` |
| Muted text | `#6B7280` | `#9CA3AF` |
| Primary brand | `#1677FF` | `#22C55E` |
| Secondary expressive accent | Use blue sparingly | `#84FF00` |
| Punch accent | No default use required | `#FF3D71` |
| Border / separator | Quiet neutral, proposed `#E3E3E6` | `#27272A` |

Dark tokens are taken from [tailwind.config.js](../../tailwind.config.js) and [globals.css](../../styles/globals.css). Light values are the approved concept palette; the light separator is a proposed detail. Use the same LP mark, rendered in the corresponding theme accent. Green remains the dark primary brand; neon is a secondary accent. Team/school colors belong to content, not app navigation. Preserve semantic status colors independently of brand colors. Select accessible foreground/background pairs: do not assume white text on every accent passes contrast (dark primary text on emerald; verify light-mode primary button combinations and adjust the functional shade if necessary). Use labels/icons as well as color for state.

Design references: Apple's content-first presentation and native-feeling navigation; [gppls daily](https://micahp.github.io/gppls-daily/) ([source stylesheet](https://github.com/micahp/micahp.github.io/blob/master/gppls-daily/app.css)) for bold typography, neutral surfaces, pill actions, compact lists, horizontal shelves and immersive content transitions; [Danger Testing](https://dangertesting.com/) for expressive editorial personality. Follow the existing [container and hierarchy rules](../DESIGN-PRINCIPLES-containers-and-hierarchy.md): group related items, do not wrap every item in a card, avoid nested panels, preserve one primary action and left-aligned hierarchy.

Use generous whitespace, strong type hierarchy, rounded imagery, quiet navigation and short copy. Use cinematic photography selectively for welcome, discoveries and editorial features, not every form. Both themes must support the complete flow, not switch from blue to green midway through onboarding as the concept board does for illustration. Proposed default is system appearance, with an explicit Light / Dark / System override in Profile persisted locally. Theme changes must not reset onboarding, filters, scroll or follows. Validate safe areas, readable type at larger system sizes, touch targets, screen reader labels, contrast and reduced-motion behavior before claiming visual readiness.

## What changed

The question behind the existing scores, prop research and projection work was “What will this player do next?” The mobile app starts one step earlier.

**Who would I care about if I knew their story?**

A fan from Alief can name musicians who came out of Southwest Houston and still struggle to name a professional athlete from the same neighborhood. Consider Jordy Reyes. He grew up going to Dynamo games with his parents at Robertson Stadium. Years later, Houston signed him to represent the club in eMLS. A person who skips every esports headline might open that story because they remember going to the same stadium.

That is the opening demo. Ask where someone grew up, introduce a person they might never have searched for, explain the connection and give them a way to stay in touch with that person's career.

| Earlier assumption | Mobile decision |
|---|---|
| Require a favorite team to personalize Home | Start with one league or sport. Offer a connection worth following. |
| Ask fans to name every favorite | Use optional hometown and school ties to introduce athletes, teams and leagues. |
| Fantasy must create the daily habit | Test whether following a newly discovered person brings fans back on its own. Fantasy adds a way to participate. |
| A season or roster defines the relationship | Preserve connections through transfers, retirement, coaching, team moves and changes of sport. |
| Success starts with a pick | A fan can discover, follow, return, share and meet other fans without ever betting. |

## Principles

**Follow each entity independently.** A Call of Duty fan may still care about a player after three roster changes and years away from watching tournaments. Following the player should survive all three moves. Keep the team and era that introduced them visible.

**A place keeps its history.** Think of Oakland supporters after a relocation, or a Houstonian who grew up hearing about the Oilers, the Astrodome and AstroWorld. A fan can feel connected to an era they barely remember. Preserve the city, name, venue and dates that belonged to each chapter. Following a historic Oakland team should never silently enroll someone in updates for its successor city.

**Digital discovery should make real participation easier.** A useful outcome might be finding people to watch the next game with. Innovative Hype can tell the long story of a place or person. Legendary Picks can put it in front of someone with a reason to care, then help them follow that person or find a gathering. Credit the hosts and send people to the existing community.

## First minute on mobile

Aim for a meaningful discovery within 60 seconds. Use three screens, no separate welcome or account gate. The flow works without choosing a favorite team.

![League selection, Las Vegas hometown fact and Vanguards discovery](../design/onboarding/LP-Vegas-Onboarding.png)

**Mockup correction:** the middle button always reads **Continue**, including when the example says “Meet the team.” The fact appears on the hometown and college screen. All imagery, logos and league availability in the [mockup](../design/onboarding/LP-Vegas-Onboarding.png) are illustrative. Use verified assets and current coverage.

### Screen flow and interaction contract

1. **What do you follow?** Show all supported leagues and sports together on one page with recognizable icons, compact multi-select controls and visible checks. Require at least one, including for new guests. Disable Continue until selected. No Skip, minimum of three or forced sign-in. Store league IDs separately from parent sports. NHL suggests hockey interest without selecting PWHL.
2. **Where are you from?** Combine optional hometown (city and state in one search) and optional college or university. Retain multiple schools and manual search. Confirm before using device location as hometown. Skip goes to discovery without adding defaults. Keep Continue available even with both fields empty.
3. **Discover something new**. Lead with the best verified introduction and why it fits. Include an image when available, a short story, source/detail link and independent Follow control. Offer related athletes, teams and leagues under **More to follow**, plus search. Keep popular choices from selected leagues available. Skip or Go to Home finishes with zero or more follows. Preserve deliberate follows on either exit.

### Did you know?

- On screen 2, show one short sourced fact inline below the fields as soon as a confirmed place or school matches. Selecting either alone is sufficient. Re-rank after every addition, edit or removal. Prefer a shared connection when verified. Keep other relevant matches for screen 3.
- Invalidate stale responses by input revision. Clear a fact immediately when its supporting input disappears. Never interrupt typing, steal focus, auto-advance or block Continue. Hide the fact gracefully on timeout, no match or offline. Keep a usable league-based discovery screen even if both fields are skipped.
- Carry the displayed fact into the lead introduction on screen 3 when still valid. Label city, neighborhood, school, participation and era precisely. Never infer overlapping years without both dates. Ask before broadening a neighborhood. Keep personal inputs private on shared cards.

**Vegas example.** NHL + Las Vegas → “Did you know? The Golden Knights share T-Mobile Arena with a new pro hockey team.” Reveal the [Vegas Vanguards](https://www.thepwhl.com/en/teams/vegas-vanguards/news/2026/november/10/pwhl-unveils-vegas-vanguards-in-expansion-team-identity-launch), then [Tessa Janecke](https://www.thepwhl.com/en/teams/vegas-vanguards/vegas-vanguards-first-round-draft-picks-are-already-leading-the-way) and the [PWHL](https://www.thepwhl.com/en/news/2026/may/13/professional-women-s-hockey-league-expands-to-las-vegas-and-hamilton-ontario-with-2026-27-season-debut). Verify arena, identity and date-sensitive copy before display. This is a coverage test, not a claim of live PWHL integration.

Support discovery with a maintained profile and sourced updates even without props or full stats. Offer Follow only for a stable typed identity with a working destination, persistent follow state and a real update path to Home. Otherwise offer a verified story or another eligible introduction. Never show dead controls.

Back, resume and Profile editing preserve answers. Migrate existing Places, Schools and Interests drafts by meaning. Completed users go straight to Home. Keep supported sign-in optional and merge guest choices without duplicates. Preserve independent athlete, team and league follows across devices for signed-in users.

## The reveal, using Alief and UT Austin

Show one story at a time. Each example earns its place for a different reason.

> **Jordy Reyes · From Alief to the Dynamo**  
> He went to Dynamo games with his parents. Years later he wore the club’s colors in esports.  
> *Shown because you grew up in Alief.*  
> **Read [his story](https://www.houstondynamofc.com/news/houston-dynamo-football-club-signs-h-town-native-jordy-reyes-emls-athlete)** · **Follow Jordy** · **More from Alief**

| Next discovery | Why it belongs | Action |
|---|---|---|
| [Tony Hills](https://texaslonghorns.com/news/2008/4/17/041708aaa_863) went from Elsik High School to Texas football. | Alief and UT connect two parts of this fan's life, even though he played earlier. | Explore the route from Alief to UT. |
| [Michael and Martellus Bennett](https://www.pro-football-reference.com/schools/high_schools.cgi?id=93bf2b31) both attended Alief Taylor and played in the NFL. | A shared neighborhood can introduce a family story. | See other Taylor alumni. |
| [Jarrett Allen](https://texaslonghorns.com/sports/mens-basketball/roster/jarrett-allen/7040) played at Texas in 2016–17. | His season overlaps the selected years. | Revisit that roster and follow his career. |
| [Blake Gideon](https://texaslonghorns.com/news/2026/1/16/football-blake-gideon-returns-to-texas-as-defensive-passing-game-coordinator-and-secondary-coach) returned to Texas as a coach in 2026. | A school connection can become relevant again long after a playing career. | Read the announcement or follow staff changes. |

Historical examples describe dated events. Check current affiliation separately before showing a next match, live status or current team.

## Daily sports feed — Phase 1

Home is a personalized, finite, useful daily edition of sports rather than a generic league dashboard or infinite scroll requirement. The first visit after discovery should reflect choices immediately; subsequent visits prioritize meaningful changes about followed athletes, including team changes, retirement and coaching. On quiet days show a truthful caught-up state and relevant evergreen discovery labeled as such.

### Home layout

- Preserve the existing mobile shell. Apply the [Home content hierarchy](HOMEPAGE-LIVE-UPCOMING-PAST.md) within the native experience. Keep live games first, then featured props, then news and discovery. Pair finals with available inline highlights. Personalization orders eligible items within each section, including the initial viewport.
- Reflect saved choices on first Home even if the fan follows nobody. Keep explicit Following separate from recommendations.

- **Following** includes athletes, teams and leagues with links to manage each follow.
- **Discover something new** can recur with a fresh, sourced reason. Suppress stale introductions and already followed targets.
- Compact update rows below, grouped by relevance/time rather than individually boxed. Display a finite catch-up state; pull to refresh or equivalent updates content without losing scope.
- Retain existing navigation. No new tabs are required.

### Event-driven feed states

| State | Content |
|---|---|
| Morning / catch-up | Overnight results and changes involving follows, today's scheduled appearances, one relevant discovery. |
| Pregame | Upcoming appearances, matchup context, existing timestamped projections if available. |
| Live | Verified live score, individual stats and game detail entry; authorized highlight links only if available. |
| Postgame | Final result, athlete performance, verified recap, next appearance if known. |

These are content states, **not four mutually exclusive global modes**. A live basketball game and an upcoming football game may coexist. Order according to relevance, actual event state and time; use a local date for display and offset-aware timestamps for ordering. Distinguish delayed/postponed/canceled, stale, unknown, final and scheduled states. Reuse LP's canonical scores and player identity data, resolve source-specific IDs, show source/age where relevant, and never infer live status solely from wall-clock time. Do not publish fabricated recaps, affiliations or images. If a data source is unavailable, show a truthful fallback or omit the item rather than inventing values.

### Navigation and data boundaries

| Action | Destination / behavior |
|---|---|
| Athlete or shelf item | Existing athlete profile where supported; career/affiliations, stats, recent updates and next appearance with verified data. |
| Story | Reader or attributed source link; preserve return position in feed. |
| Game | Existing game detail and Scores experience; show followed participants where verified. |
| School / place | Corresponding entity view with verified athletes, relevant teams and available content; pilot coverage only. |
| Following | Explicit followed-entity updates; empty state links to discovery/search. |
| Follow / unfollow | Update one canonical preference state across onboarding, Home, Explore and Profile. Follow athlete identity, not current roster membership. |
| Why this? / Less like this | Explain sourced connection and store correction/dismissal without silently changing unrelated follows. |

Reuse existing backend/identity/score services and routes where possible; audit actual availability before committing to a native stack or new endpoint. For the pilot, curated relationship records and a simple deterministic ranker are the baseline. Each surfaced item needs a stable identity, type, subject IDs, timestamps (event and publication/update as applicable), provenance, relevance explanation and valid destination. Deduplicate by underlying event/story, not title alone. Keep explicit follows separate from inferred interests. Keep private place history and school years out of shared cards and raw analytics payloads. Store onboarding completion and preferences durably for guests and authenticated users; determine guest/account merge behavior before implementation and test against duplicate/lost follows. No new social graph, ingestion system, advanced ranking, or fantasy engine is a prerequisite for this slice.

## The second visit

A follow creates a promise. If a player changes teams, tell the fan where they went, what changed and when they can see them again. If the fan missed a tournament, give them a short recap and a link to the next appearance. If the athlete retired, surface meaningful milestones such as a return to coaching. On quiet days, let the fan catch up and leave. Never pass off an old story as news.

**Example walkthrough.** A fan remembers a Call of Duty lineup but has missed several seasons. They choose the era, recognize a player and follow them. Next time they open the app, they see that player's new roster, one result they missed and the next match. They can explore another squad under the same organization, a university esports program or a soccer club's gaming team. Explain the shared organization and let the fan choose whether to cross over. A short “how to watch your first match” explainer gives a newcomer a way in where verified viewing information is available.

### Where things live

| Destination | Fan experience |
|---|---|
| For You | A short feed of overnight results, roster changes, discoveries and original reporting; local invitations are Phase 3. Explain why each item appears. |
| Scores | Today's games, live stats and recaps, with followed players called out even on unfamiliar teams. |
| Fantasy | Weekly lineups, event challenges, standings and past rosters. A past championship can explain why a retirement matters years later. |
| Explore | People, teams, historical rosters, schools, states, cities, fan groups, projections and prop history. |
| Profile | Edit places, years and interests. Manage follows, muted suggestions, alerts, saved stories and achievements. |

These are destinations for the full product. Phase 1 navigation and behavior are defined above; Fantasy and community features are deferred.

### From public pages to personal stories

A Texas page answers “What’s happening across the state?” Group local teams and today's games separately from athletes raised in Texas who now play elsewhere. Drill into Houston, then Alief, a high school or a player. A UT page can show current teams, alumni across sports, former players now coaching and **Who played while I was there?** Save a filtered view or follow an individual.

A fan can enter through a shared “Where are the 2016 Longhorns now?” story and reach the same reveal without repeating onboarding. A later alumni fantasy challenge could let fans field a lineup of former Longhorns against Oklahoma alumni. A UFC fan might enter through an event lineup optimizer. Neither path requires building a full league manager first.

### From the feed to a room full of fans (Phase 3 — deferred)

Two Houston examples supplied during planning illustrate different matching rules. Neither implies a partnership.

* **Texas Exes Houston.** A chapter announcement for Rockets vs. Magic on January 29, 2027 advertised a mixer and shootaround viewing. Show the invitation to fans with a UT tie who choose Houston for events. Explain any special ticket requirement and link to the organizer for current details. A Houston hometown alone does not make the event nearby for someone living in Buda.
* **Space City Skoldiers.** A Vikings supporter in Houston may want to discover the local fan club. Show the group's public description and a request-to-join link. Keep private posts and member details out of the feed. Only show a watch party when the host confirms it.

Store the organizer, source, city, event time, last verification and expiry. Remove expired invitations from upcoming results. A saved event or organizer click measures interest. It cannot establish attendance.

## How to choose recommendations

### Learn from activity across the app

The first ranking uses selected leagues, explicit follows, verified connections and timely content. Keep this deterministic baseline available when activity is empty, cleared, disabled or unavailable. Compare it with the same candidates ranked using recent activity. Start with simple rules.

| Signal | Effect |
|---|---|
| Follow, unfollow, change interests | Persist the explicit choice immediately. Remove the follow boost on unfollow. Only a deliberate Follow creates membership. |
| Open a game, player, team or article | One deliberate open is weak evidence. Repeated visits across sessions matter more. |
| Watch a highlight or read a story | Count intentional playback progress or active reading when measurable. Exclude autoplay, preloading, background time and passive impressions. |
| Research a prop or submit a pick | Infer interest in the matchup or athlete. Neither side of a pick establishes loyalty. Keep stakes and pick details out of recommendation events. |
| Less like this, hide, mute | Reduce similar suggestions, suppress the dismissed item or exclude the muted entity respectively. Explicit exclusions win over activity. Offer undo. Skipping setup is neutral. |

1. Instrument the actual open, reader, player, research, pick and follow handlers across screens. Record an idempotent event ID, scoped guest/account ID, timestamp, action, typed entity ID, surface and content ID where applicable. For recommendations attach introduction ID, reason, rank and ranking version to visible impressions and later actions. Deduplicate retries and repeated renders. Record an impression separately from engagement.
2. Group by entity and session. Cap repeat signals within a session and decay older evidence. Keep inferred interest weaker than explicit preferences. Apply only a modest related-sport boost and retain space for unfamiliar subjects. Do not turn a team view into a follow of its entire league. Document initial weights and decay, with before/after examples.
3. Recompute on the next refresh and subsequent visits. Keep the shared edition cache independent of private rankings. Show a plain-language reason such as “You’ve watched several hockey highlights.” Use verified facts for personal connections. Never infer hometown, school attendance or a declared favorite from clicks.
4. Explain activity use in Profile. Allow disabling activity personalization and clearing history and derived scores while retaining explicit follows. Scope guest history to the device profile, isolate accounts on sign-out, and avoid raw locations, search text and school names in event logs. Document retention and deletion. A failed event write must never block browsing.

### Server agent verification

- Trace [onboarding](../../mobile/Onboarding.js), [navigation and follows](../../mobile/Mobile.js), [league choices](../../mobile/directory.cjs), [Home](../../mobile/NativeHome.js) and [local sections](../../mobile/Boards.js) through persistence, APIs and rendered results. Check current coverage before adding services. Confirm the API environment used by the mobile build.
- Run the Vegas case above in the app. Change Las Vegas to Houston while the first request is pending, add and clear UT Austin, then go back and resume. Verify no stale fact, no forced permission, unchanged Continue, correct reveal and independent follows that survive restart. Test missing PWHL coverage and league-only setup.
- Replay two identical profiles against a fixed slate. Only one intentionally watches and revisits hockey across sessions. Show actual events, persisted scores and changed recommendation order after refresh and relaunch. Neither profile should gain a follow. Confirm no effect from autoplay, duplicated requests or the other account. Verify mute, decay, reset and disabled mode against baseline.
- Compare activity ranking against the baseline with the same content and a stable user assignment. Track first exposure → profile/story open → explicit follow → voluntary engagement with that entity on a different day within 7 and 30 days. Break down athlete, team, league and reason. Separate self-reported new discoveries from first observed interactions. Count each fan–entity pair once per window.
- Report onboarding completion, time to Home, hides, recommendation diversity and seven-day return across **all starts**, including abandonment. Predefine sample size and meaningful lift before the trial. Keep the simpler baseline if activity fails to improve seven-day repeat engagement or harms guardrails. Report inconclusive samples honestly. Attach builds, fixtures, screenshots, event traces, counts and outstanding gaps separately from component tests.


Start with curated records and simple rules. Reuse existing player identities where verified. Record each connection with its type, source, dates when known, and role. Keep birthplace, childhood home, high school, college and employment distinct. A player can transfer, coach or represent several organizations. Keep each period separately.

1. For the reveal, favor specific, independently supported connections. A shared neighborhood plus a shared school is a strong candidate. Exact season overlap is stronger than school alone for a “while you were there” story.
2. Reserve room for discovery across sports. Mix one familiar anchor with a surprise. Avoid five versions of the same story.
3. For subsequent visits, put timely changes involving explicit follows ahead of speculative suggestions. Deduplicate the same event across feeds.
4. Explain each match in plain language. Let the fan correct an affiliation, hide a suggestion or remove an input. “Already knew them” changes novelty, not interest.
5. Begin with existing data and reviewed stories. Consider more complex ranking only if it improves discovery and return rates over simple rules.

## Houston pilot and decision criteria

**Question:** Does discovering a previously unknown athlete through a personal connection lead to a voluntary return for that athlete?

Start with Alief, Houston and UT Austin, including the 2013–17 example. Curate a small initial set covering football, basketball and a soccer-to-esports connection. Expand toward 50–100 stories only if coverage gaps warrant it. Include a verified story source and an example update for each demo path. Community link coverage is not a Phase 1 gate. Label simulated updates clearly during demonstrations and use real updates for retention measurement.

Compare the same story pool ordered by explicit team and sport interests alone against the version that also uses place, school and era. Keep the number of cards and signup prompts comparable. Record raw counts alongside rates. Ask “Did you know about this person before today?” and “What would you want to hear about next?”

**Primary measure:** Among first-time visitors who see results, how many identify someone as new, follow them and return on a different day within seven days to open an update about that person? Report organic and notification-driven visits separately. Check whether an update was available before interpreting a missed return.

| Supporting measure | Starting hypothesis | Denominator |
|---|---:|---|
| Reach the reveal | 70% | Onboarding starts |
| Identify someone new | 50% | Visitors who see results |
| Follow at least three people | 40% | Visitors who see results |
| Share a discovery | 15% | Visitors who see results |
| Return on another day within seven days | 25% | Visitors who see results with seven days of observation |
| Open an organizer or event link (Phase 3 only; not a Phase 1 gate) | 10% | Visitors shown a relevant invitation |

These are proposed pilot targets, not industry benchmarks or observed results. Track time to first discovery and missed matches by area. Count visitors once per measure. Avoid putting raw hometown or school histories in analytics events.

If fans abandon the questions, reveal a match earlier. If they recognize everyone, improve local depth. If they follow but never return despite available updates, investigate usefulness and timing. If personal connections do not improve meaningful returns over team interests alone, pause geographic expansion and revisit the premise.

## Phase 1 acceptance and handoff

These are proposed implementation acceptance checks, not results. Before production implementation, inspect existing mobile/web entry points, navigation, authentication, APIs, identity mappings, data availability and deployment constraints; record the selected approach and gaps. Avoid rebuilding working components. Exact stack, endpoint contracts, content sourcing/rights and account merge details remain to be decided based on that inspection.

- End-to-end first launch with the Houston/Alief/UT example: choose inputs, reveal a correctly sourced unexpected athlete, follow, arrive at a personalized feed, open a real destination, close/reopen and see the saved choice and a relevant update when available.
- Exercise required selection and optional skips, partial-answer, multiple-school/place, back/resume, zero matches, invalid year, stale/missing data, no network, retry and guest-to-account cases. No invented values or duplicate/lost follows.
- Exercise both full light and full dark flows at representative phone widths; verify color/contrast, large text, safe areas, keyboard/search, screen reader controls, theme persistence, and no layout overflow. Keep navigation and data identical.
- Verify feed state transitions from actual or explicitly labeled test fixtures (scheduled → live → final, delayed/postponed and missing/stale data), simultaneous games, local-date boundary, story/event deduplication, following filters, unfollow and dismissal propagation.
- Verify every visible action opens a working destination or an honest unavailable state, including returning from detail to the same feed context. Verify real data in the actual client, not only isolated mockups or unit tests.
- Measure the existing Houston pilot targets with the team/sport-only baseline, reporting sample counts, time to reveal, update availability and voluntary return. Do not treat completed onboarding screens or passing component tests as retention evidence.

Deliver in order: inventory and minimal data/identity contract; theme-aware screen and navigation prototype; connected onboarding, reveal and persistent follows; connected return feed and detail links; end-to-end verification and pilot measurement. Phase 2 follows completion of the Phase 1 experience, not merely its visual mockups. No new fantasy or Beyond the Game implementation in this change.

## Business and scope

Free discovery should stand on its own. Test paid historical research, comparisons and lineup tools separately with fans who already seek them. Sponsored competitions, ticket referrals and earned collectibles are later experiments. Disclose paid placements and keep them separate from personal relevance.

The first pilot can run without wagering, a prediction market, tradable assets, a new social network, nationwide ingestion, a full fantasy season or finished game animations. Existing model research has its own evaluation criteria. The mobile decision depends on whether someone discovers an athlete, team or league worth following and comes back to see what happened to them.
