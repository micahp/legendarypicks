# Legendary Picks monetization strategy

[Product roadmap](ROADMAP.md) · December 28, 2026 · Free retention and Pro sales experiments

**Next milestone — the first paying customer.** Then find out whether we can acquire
ten paying customers and whether they return to research another slate.

We made Legendary Picks free to attract users. We did little promotion, rarely watched
prospective customers use it and kept building. That leaves two questions unanswered.
Can we consistently reach people who research player props? Will they pay for the
research we already have? A quiet launch tells us little about either question.

## Earned moments — December 28, 2026

**What if you earned the moment by predicting it before it happened?** NBA Top Shot is the historical reference, not a licensing precedent or evidence of demand for this product. Legendary Free combines daily sports utility with participation: pregame discovery and picks, live progress and challenges, postgame highlights and earned collectibles. Free is free-to-play, not legally noncommercial once advertising is introduced. Pro sells research, never better reward eligibility.

The [December 27 Nightcap prototype](https://lp-nightcap-dec27-mp.sunnypath128.chatgpt.site) demonstrated inline ESPN playback and automatic queue advancement in local browser tests. It is a private prototype, not integrated dev functionality; clips expire and playback does not establish commercial reuse permission.

### One game, one continuous experience

- Pregame: offer a verified player market or scorer question; save account, canonical player/game identity, exact line/side, source quote, server acceptance time, lock time and rules version. Never reconstruct the original prediction from a changing line.
- Live: show progress and real available highlights. For next-goal challenges start with intermissions, lock before play resumes, reject stale/unknown state, use authoritative event order and timestamps, and void ambiguous or corrected outcomes as appropriate. Do not use clip arrival time as the scoring clock.
- Postgame: grade using authoritative final stats or confirmed scoring events. Issue one deterministic collectible per eligible winning prediction, transactionally and idempotently. Preserve pending, loss, push, void and correction states; never silently delete evidence. A card records player, game, date, original prediction, actual result and evidence link; it remains meaningful after footage expires.
- Nightcap: curated real playable clips, automatic next, skip/error handling and completion; no simulated durations for static stories. Use authorized embeds only; readable recap when footage is unavailable.
- Community: opt-in public earned-card feed, game-detail Community tab, account collection and shareable evidence page. No fabricated popularity or rarity; show actual denominators and complete prediction records.

### Reuse before adding infrastructure

At reviewed commit 82b8defffc4da402901e61e2c2b9d4f582590284, [sports predictions](https://github.com/micahp/legendarypicks/blob/82b8defffc4da402901e61e2c2b9d4f582590284/backend/routers/games/predictions.py) use device IDs and winner picks, not durable account-owned player challenges. [Prop settlement](https://github.com/micahp/legendarypicks/blob/82b8defffc4da402901e61e2c2b9d4f582590284/backend/settlement/settle_game.py) already grades stored player results; reuse verified settlement semantics rather than a competing grader. [NHL goal embeds](https://github.com/micahp/legendarypicks/blob/82b8defffc4da402901e61e2c2b9d4f582590284/pages/api/nhl-goals.ts) are development-only; [ESPN clip policy](https://github.com/micahp/legendarypicks/blob/82b8defffc4da402901e61e2c2b9d4f582590284/backend/espn_clips.py) currently permits page links, not direct media files. Verify current branch and managed-host behavior before implementation.

### Pilot and stopping conditions

Start with one NHL pregame scorer challenge, then intermission next-goal only after replay tests establish safe lock and event ordering. Compare ordinary predictions with earned-card predictions using comparable assigned users and games. Track first pick, subsequent game visits, seven-day return, shares and recipient opens; include all assigned users, not only winners. Establish baseline and sample requirements before interpreting lift. Stop expansion on incorrect awards, late acceptance, duplicate issuance, unresolved media rights or lack of meaningful retention improvement. Small samples are inconclusive. Recruit fans immediately; do not wait for an elaborate economy.

Cards are free, nontransferable and have no cash redemption or monetary prize. No blockchain, paid packs, marketplace or paid advantage in this pilot. Review athlete imagery, league marks, media permissions, ad policies and applicable contest rules before public rollout. Ads must not interrupt decisive moments or be required to claim earned cards. Advertising is a separate revenue hypothesis; no projected ad revenue is treated as validated.

## Two products, one place to discover players

Legendary Free gives fans reasons to visit every day and send something to a friend.
Legendary Pro helps someone evaluating a specific player and line decide what the
historical evidence supports. Lead the offer with prop history.

| Legendary Free | Legendary Pro |
| --- | --- |
| Live scores | Full props database |
| News and shareable game stories | Historical prop performance |
| Player profiles | Advanced matchup research |
| Standings | Multi-provider line comparisons |
| Game and player predictions; earned collectibles | Advanced statistical filters |
| Public competitions and live challenges | Model projections |
| Personalized athlete discovery | Additional research tools |
| Limited daily prop previews | Unlimited prop research |
| Authorized highlights, Nightcap, community; proposed ads | Proposed ad-free experience |

This is proposed packaging. Sell only capabilities verified for the advertised sports,
providers and dates. Future tools and projections can wait until buyers ask for them.

## Let people inspect the product before paying

- Keep every available player and market visible and searchable, including locked ones.
- Unlock three to five complete research cards daily. Let guests use the same interactive
  charts and filters a subscriber would see on those cards. Link directly to the daily
  examples from public posts.
- On other cards, show what is available, the history window, when it was updated and
  what subscribing unlocks. Distinguish missing coverage from a subscription restriction.
- Let a subscriber return directly to the player and market they selected after checkout.

Use the daily count for the pilot. The fraction locked varies with slate size. Treat
99% as a rough expression of how much research could be paid, never a quota that
eliminates the free examples.

## Use the game page to introduce paid research

Use the [pregame story pilot and Corum example](STRATEGY-pregame-stories.md) for
the daily post. Pair one free chart with the matchup story, then offer deeper
research on the same player. Compare story formats separately from the test of
historical lines below so we can tell which change affected customer behavior.

## Test the reason to pay first

Show both views for the same player, market and games. For example, suppose a player
scored 22 points when the offered line was 20.5 and today's line is 24.5.

| Question | Comparison | Example result |
| --- | --- | --- |
| How often did the player clear the line offered before each game? | Each result against that game's recorded pregame line | Over 20.5 |
| How often would the player have cleared today's line? | Each past result against the same current threshold | Under 24.5 |

Audit the underlying records against provider snapshots and final stats before publishing.
Choose a provider and consistent pregame cutoff in advance. Record capture times, age,
market and player matches, missing lines, duplicates, pushes, voids and corrections.
Report usable games over eligible games by provider and market. Never substitute today's
line for a missing historical quote. Use the same eligible games for the comparison.
If the original quotes cannot be verified, narrow the offer and disclose the gap.

Use existing charts or screenshots first. Alternate which view appears first. Ask fans
to research a real prop without telling them which view is distinctive. Record what
they use, whether they can explain the difference, which view they want for another
player and whether they buy. A purchase of the bundle alone cannot identify which
chart drove the sale. If the simpler chart serves them equally well, lead with it.

## Initial pricing experiment

| Plan | Proposed price |
| --- | ---: |
| Free | $0 |
| Pro monthly | $9.99 |
| Pro annual | $79.99 |

Willingness to pay is unknown. Keep the initial offer consistent and record which
plan each buyer chooses. The figures below assume monthly subscribers only, before
fees, refunds and expenses.

| Monthly subscribers | Gross monthly revenue |
| ---: | ---: |
| 10 | $99.90 |
| 50 | $499.50 |
| 100 | $999.00 |
| 101 | $1,008.99 |
| 500 | $4,995.00 |
| 1,000 | $9,990.00 |

At this price, 101 monthly subscribers clear $1,000 in gross monthly revenue.
Track annual payments separately so an upfront payment does not inflate monthly revenue.

How checkout, accounts, the paywall and its security work: [Pro checkout](specifications/PRO-CHECKOUT.md).

## Run the experiment for 30 days

Pause unrelated discretionary feature development during the pilot. The narrowly scoped earned-moments retention pilot is an explicit parallel track. Keep reliability, data
corrections, customer support and the minimum work needed to sell and deliver access
in scope. Begin recruiting on day one. Record the first day a working offer is available
so setup time cannot be mistaken for selling time.

1. **Establish a baseline.** Record existing traffic, research use, sharing and return
   visits under free access. Mark missing measurements as unknown. Audit accuracy,
   freshness and coverage before selecting the examples.
2. **Verify the sale.** Test guest discovery, a complete preview, locked research,
   checkout, restored access after signing back in, cancellation and expiry. Exclude
   test payments and complimentary access from customer counts.
3. **Every day**, personally recruit one new prospective customer who already researches
   props. Publish one useful screenshot and insight with a trackable link. Watch a fan
   research a player, ask for the sale when the offer is ready and record the outcome
   or objection in their words.
4. **Every week**, review the funnel by acquisition source. Compare personal outreach
   with public posts. Where traffic permits, retain a comparable free-access group to
   measure the effect on sharing and return visits. Flag small samples and changes in
   slate mix. Avoid changing price, preview size and messaging simultaneously.

Track unique people through visit → player or market search → research preview →
offer viewed → checkout started → payment confirmed → access granted → research on
another day. Allow direct links to skip search. Record counts and denominators at
each step, plus refunds, cancellations and failed access. Separate voluntary shares,
recipient visits and seven-day returns. Give recent buyers a full observation window.

## Day 30 decision

| Evidence | Next action |
| --- | --- |
| Few qualified visitors or few people saw a working offer | Fix recruitment or placement. Demand remains unknown. |
| Fans open previews but cannot answer their question | Repair coverage, clarity or trust before adding tools. |
| Repeat researchers decline a working offer | Use objections to test one change to packaging or price. |
| Checkout or access fails | Fix the failure and repeat the affected observations. |
| Customers pay but do not return | Investigate repeat value and cancellations before scaling acquisition. |
| Customers pay and return | Repeat the strongest acquisition channel toward ten paying customers. |

Report the number recruited, offers seen, first and total paying customers, gross
receipts, repeat use and losses in free sharing or retention. Reconsider the restriction
if it harms distribution without generating meaningful sales. One sale establishes
that someone paid. Repeatable acquisition and retention remain separate questions.

The broader Legendary Sports vision, athlete discovery, competitions and simulation
research remain on the roadmap. None needs to be finished to ask for the first sale.
