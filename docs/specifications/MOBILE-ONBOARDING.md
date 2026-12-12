# Legendary Picks mobile experience and onboarding

[Specifications](README.md) · [Project overview](../../README.md)

**Product direction · December 9, 2026 · Revised December 11, 2026 · Phase 1 design direction agreed; implementation not yet verified**  
This document describes the intended consumer experience. It does not establish that any screen, integration, partnership or retention result exists.

## Delivery order — owner decision, December 11

| Phase | Scope |
|---|---|
| 1 — Onboarding and daily sports feed | Personal inputs, verified athlete discovery, explicit follows, guest continuity, personalized return feed, and access to existing scores, athlete pages and research. |
| 2 — Fantasy | Begin after Phase 1 onboarding and feed work is complete. Alumni and other personalized lineups, competitions and fantasy participation; detailed mechanics require their own specification. |
| 3 — Beyond the Game | Defer watch parties, community, history/culture as a standalone destination, local event discovery and related integrations. Preserve the longer-term direction below, but do not implement these as Phase 1 features. |

The mobile front door is an athlete-centered sports experience, not a betting dashboard. This is not authorization to remove or redesign existing web tools, change the existing prediction pipeline, ship fantasy placeholders, or deploy production changes. The original six-panel product concept covers all three phases; the onboarding board and daily-feed comparison from December 11 guide Phase 1 only. Mockups are visual references, not verified rosters, player images, current news, or final implementation screenshots. Where their sample data or labels conflict with this specification, the specification controls.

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
| Start with a league, game or prop board | Open on people and stories chosen for this fan. Keep scores and research easy to reach. |
| Ask fans to tell us everyone they follow | Let them start with a place, school, era, team or person they remember. Help them discover the rest. |
| Fantasy must create the daily habit | Test whether following a newly discovered person brings fans back on its own. Fantasy adds a way to participate. |
| A season or roster defines the relationship | Preserve connections through transfers, retirement, coaching, team moves and changes of sport. |
| Success starts with a pick | A fan can discover, follow, return, share and meet other fans without ever betting. |

## Principles

**People matter more than organizations.** A Call of Duty fan may still care about a player after three roster changes and years away from watching tournaments. Following the player should survive all three moves. Keep the team and era that introduced them visible.

**A place keeps its history.** Think of Oakland supporters after a relocation, or a Houstonian who grew up hearing about the Oilers, the Astrodome and AstroWorld. A fan can feel connected to an era they barely remember. Preserve the city, name, venue and dates that belonged to each chapter. Following a historic Oakland team should never silently enroll someone in updates for its successor city.

**Digital discovery should make real participation easier.** A useful outcome might be finding people to watch the next game with. Innovative Hype can tell the long story of a place or person. Legendary Picks can put it in front of someone with a reason to care, then help them follow that person or find a gathering. Credit the hosts and send people to the existing community.

## First minute on mobile

Aim for a meaningful discovery within 60 seconds. These are logical steps. Show results as soon as there is a good match. Every question is optional, answers are editable, and a fan can skip directly to browsing.

| Step | What the fan sees | What the app does |
|---|---|---|
| 1. Welcome | **Sports are personal.** Discover athletes and stories connected to your story. **Find my people** / **Explore as a guest** | Start without registration. |
| 2. Places | **Where’s home?** Where did you grow up? Where do you live now? Anywhere else you’ve called home? | Accept neighborhood, city or state. Keep Alief, Houston distinct from Buda today. No GPS required. Preserve current-city information for future local features; event discovery is deferred. Offer **Show me people** now. |
| 3. Schools | **Which schools mean something to you?** High school, college, schools you support, optional years. | Distinguish attendance from support. For UT Austin, 2013–17, look for actual overlapping seasons. Let fans choose an era without claiming attendance. |
| 4. Interests | **What do you watch now? What did you used to watch?** | Put football, basketball, soccer and MMA alongside Call of Duty, fighting games and other esports. Offer a past roster or year for a returning fan. |
| 5. Familiar faces | **Who do you already root for?** | Suggest a few people, teams, clubs and organizations. Support search and skip. A recommendation is never an automatic follow. |
| 6. Reveal | **Here’s who we found.** | Lead with the strongest unexpected connection. Show the person's story, the reason, a source and one useful action. Offer **Follow**, **Already knew them**, **Less like this** and **Why this?** |
| 7. Save | **Keep these connections.** | After the first discovery, offer Apple, Google or email to sync. Preserve guest choices on this device and through sign-in. Ask about alerts only when someone requests updates. |

If the fan skips everything, offer a public place, school or team page. If a neighborhood has no verified matches, ask before widening to the city. Label a Houston result as Houston. Never invent an Alief tie. Keep school years and home history private by default, including on shared cards.

### Screen flow and interaction contract

The six core onboarding screens are Welcome, Places, Schools, Interests, Familiar faces and Reveal. Save is an optional post-reveal action, not a mandatory seventh questionnaire. After the reveal, the destination is Home / For You.

| Screen | Required layout and interactions |
|---|---|
| Welcome | LP mark, strong “Sports are personal.” headline, editorial image, Find my people, Explore as a guest, returning-user sign-in entry. No location or notification prompt. |
| Places | Search/add/remove places with distinct childhood, current and previous-home roles; allow neighborhood, city or state. Continue, Back, Skip and early Show me people when a verified match exists. |
| Schools | Search/add schools; record attended vs supports vs remembered era, optional years; allow high school and university, multiple schools, editing, skipping. Years must be valid and are not proof of attendance by an athlete. |
| Interests | Multi-select sports/esports with imagery and a visible selection check; offer current and past interests, more options and skip. Do not exclude unselected sports from all discoveries. |
| Familiar faces | Search and suggestions for athletes, teams and clubs; show verified identity/affiliation and explicit add/remove follow controls. No preselected follows. |
| Reveal | One high-quality connection at a time, with athlete name, meaningful story, reason, dated source, Follow and Read story; next discovery, Already knew them, Less like this, Why this?, and clear entry to Home. Use a sourced image or honest fallback. |
| Save (optional) | Offer supported account sign-in after value is demonstrated; allow Not now. Preserve guest choices across successful sign-in and handle errors without clearing progress. |

Use a consistent progress indicator on the questionnaire screens, not a mandatory fixed-length wizard. Back and resume preserve inputs; skips do not manufacture values. A returning guest with a completed setup opens Home rather than starting over. Profile provides the same editable inputs and follow management. If results are still loading, distinguish loading, no verified matches and request failure; offer retry and continue to public browsing. No fake recommendations, forced sign-up, or unrequested follows.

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

- Compact LP header, search and profile access; local date and a large **For You** heading.
- Horizontally scrollable scopes: **Today** (default), selected schools/places (e.g. Texas, Houston), and **Following** (explicit follows only). Distinguish school from state and hometown from current city in identifiers and accessible labels. The scopes reflect actual chosen affiliations; do not hardcode Texas or Houston for everyone.
- Lead with the most useful timely item: a featured athlete story, daily briefing, live game or recap. Use a large editorial image when available; text-only fallback is acceptable. A story headline is not a substitute for an actual event or update.
- **Your people**: horizontal athlete shelf of explicit follows, with names and a See all link to follow management. Suggested people are labeled separately and require confirmation. Tap an athlete to open their profile.
- **Discover someone new**: a distinct verified relationship with explanation and follow action; do not repeatedly surface a dismissed suggestion.
- Compact update rows below, grouped by relevance/time rather than individually boxed. Display a finite catch-up state; pull to refresh or equivalent updates content without losing scope.
- Phase 1 bottom navigation: **Home · Scores · Explore · Profile**. Add Fantasy only when Phase 2 is delivered. No Beyond the Game tab or empty future-feature tabs.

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
- Exercise all-skip, partial-answer, multiple-school/place, back/resume, zero matches, invalid year, stale/missing data, no network, retry and guest-to-account cases. No invented values or duplicate/lost follows.
- Exercise both full light and full dark flows at representative phone widths; verify color/contrast, large text, safe areas, keyboard/search, screen reader controls, theme persistence, and no layout overflow. Keep navigation and data identical.
- Verify feed state transitions from actual or explicitly labeled test fixtures (scheduled → live → final, delayed/postponed and missing/stale data), simultaneous games, local-date boundary, story/event deduplication, following filters, unfollow and dismissal propagation.
- Verify every visible action opens a working destination or an honest unavailable state, including returning from detail to the same feed context. Verify real data in the actual client, not only isolated mockups or unit tests.
- Measure the existing Houston pilot targets with the team/sport-only baseline, reporting sample counts, time to reveal, update availability and voluntary return. Do not treat completed onboarding screens or passing component tests as retention evidence.

Deliver in order: inventory and minimal data/identity contract; theme-aware screen and navigation prototype; connected onboarding, reveal and persistent follows; connected return feed and detail links; end-to-end verification and pilot measurement. Phase 2 follows completion of the Phase 1 experience, not merely its visual mockups. No new fantasy or Beyond the Game implementation in this change.

## Business and scope

Free discovery should stand on its own. Test paid historical research, comparisons and lineup tools separately with fans who already seek them. Sponsored competitions, ticket referrals and earned collectibles are later experiments. Disclose paid placements and keep them separate from personal relevance.

The first pilot can run without wagering, a prediction market, tradable assets, a new social network, nationwide ingestion, a full fantasy season or finished game animations. Existing model research has its own evaluation criteria. The mobile decision depends on whether someone discovers a person worth following and comes back to see what happened to them.
