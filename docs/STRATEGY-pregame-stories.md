# Pregame stories that lead fans into prop research

[Roadmap](ROADMAP.md) · [Legendary Free and Pro](STRATEGY-monetization.md) · December 25, 2026

**Recommendation.** Start with the preview already on each game page. Give readers
one reason to care about the matchup, show the evidence beside the relevant prop,
and let them explore the rest of the board. Use the same story in News and in a
shareable preview. Test that path manually before investing in a separate discovery feed.

The December review found summaries and props on the same page, but the summary
was a single paragraph. A reader had to spot the interesting number, find the player
and reconstruct the comparison. Here is what putting those pieces together could look like.

## Example for the game page

### Rams at Seahawks · Christmas Day · 7:15 p.m. CT

**Blake Corum ran for 633 yards in five games. Tonight’s line is 72.5.**

Corum averaged 126.6 rushing yards over his last five games. Even his lowest total,
93 against San Francisco, cleared tonight’s line by 20.5 yards. Rams quarterback
Matthew Stafford finished below 200 passing yards in three of his last five appearances.

**How far back you look matters.** Corum cleared 72.5 in all five recent games,
but only eight of his last 20. That means he cleared it just three times in the
preceding 15 games.

| Opponent | Rushing yards | Difference from 72.5 |
| --- | ---: | ---: |
| Dallas | 149 | +76.5 |
| San Francisco | 93 | +20.5 |
| Kansas City | 107 | +34.5 |
| Green Bay | 184 | +111.5 |
| Arizona | 100 | +27.5 |

**PrizePicks · Rushing yards · 72.5**

| Last 5 | Last 10 | Last 20 |
| ---: | ---: | ---: |
| 5/5 · 100% | 7/10 · 70% | 8/20 · 40% |

Each result uses the same 72.5 threshold. These figures describe past performances.
They do not show the lines offered in those games or the probability of clearing tonight’s line.

**What’s at stake?** Seattle enters Christmas at 9–5 on a three-game winning streak.
The Rams arrive at 8–6 with postseason positioning on the line.

**Explore Corum’s history** · **View all game props** · **Share**

---

*Editorial mockup using the supplied December snapshot. The final row represents
proposed actions. The 10- and 20-game rates come from the review. The preceding
15-game comparison assumes nested windows of eligible games. Verify those rows,
the provider quote, standings and timestamps before publication.*

## What Kalshi’s previews teach us

The comparison covers two user-supplied Kalshi screenshots and four LP production
excerpts captured in the December 25 review. Kalshi’s public event pages did not
independently reproduce the original digests. LP had already replaced previews of
those two matchups with recaps. These are different games and a small sample.
The observations below describe that snapshot, not current service behavior.

**Jaguars vs. Texans.** The headline concerned Houston expecting Henry To’oTo’o
to play. One section connected missed practice and availability to the running
backs Houston would face. Another connected a quarterback change and a returning
receiver to recent results and divisional stakes.

**Blues vs. Capitals.** The headline focused on Boone Jenner’s absence after finger
surgery. The first section explained Sourdif’s move to center. The second described
how returning Blues forwards could match up against a depleted defense.

Both give a casual reader three answers in about 30 seconds. What happened recently?
What changed for this game? Why should I care? LP can add a fourth question.
**What does the player’s history tell me about the line on the board?**

| Editorial feature | Kalshi screenshots | LP previews |
| --- | --- | --- |
| Headline and layout | Specific headline, short named sections | Single paragraph |
| Availability and roles | Injuries, lineup changes and replacements | Absent from these examples |
| Team form and stakes | Recent results and playoff context | Recent results and playoff context |
| Player trends | Limited | Detailed game logs and averages |
| Matchup implications | Explains who is affected | Often left to the reader |
| Historical props in the story | Absent | Absent |
| Visible update time and feedback | Visible | Not observed on the game page |
| Likely appeal in a group chat | Moderate | Low |

The last row is an editorial judgment. Only observed sharing and recipient behavior
can establish whether a new format improves distribution.

## Fix the evidence before rewriting the copy

### Check the units

All four excerpts use “run differential.” Trace the source field and confirm the
scoring unit, sign, time window and denominator. Recompute it from final scores
before naming it. Use **point differential** for NFL and NBA and **goal differential**
for NHL. Distinguish season totals from per-game averages. If the field is a rating
or its definition is unknown, explain the rating or omit it.

### Check the clock

The review recorded a Lakers preview generated December 24 at 12:10 a.m. CST.
Game detail and News still served identical copy after the underlying records changed.

| Field | Preview | LP data at review |
| --- | ---: | ---: |
| Lakers record | 22–6 | 23–7 |
| 76ers record | 19–10 | 19–11 |
| Luka Dončić points per game | 36.5 | 36.0 |
| Dončić latest points | 39 | 24 |

Matching stale text shows the reader-facing problem. It does not identify whether
ingestion, generation or caching caused it. Trace one game from the latest completed
box score through both endpoints and the rendered page.

- Record the source and observation time for each material claim. Show the story’s
  update time and the line’s provider and capture time separately.
- Test a newly final game, a corrected stat, a late scratch and a moved line. Refresh
  affected claims and recompute comparisons together. Withhold stale claims when
  the new evidence is unavailable. Never update the timestamp alone.
- At game start, preserve the pregame version and line used for any shared comparison.
  Link to live coverage and the recap so recipients can see what happened afterward.

## From a free story to paid research

1. **News or a shared link** opens the same game and featured finding for a guest.
2. **Game detail** leads with a verified change or a surprising comparison. Explain
   who benefits or loses playing time only when supported. Add the competitive stakes.
3. **The featured chart** sits beside the claim. Include the player, opponent,
   date, provider, threshold and contrasting time windows in the shared view.
4. **The reader chooses** to share, explore that player’s interactive history or
   browse every available market for the game. Preserve the selection through sign-in.
5. **Offer Pro** when the reader asks for deeper research. Return paying users to
   the exact player, market and filters they selected.

| Free and shareable | Pro research, subject to verified coverage |
| --- | --- |
| Pregame stories and lineup implications | Complete prop history |
| Selected statistical discoveries | Advanced situational filters |
| Featured interactive charts | Teammate absence analysis |
| Articles and links to the game board | Full matchup research across available props |

Use the daily three to five unlocked cards for featured interactive examples during
the pilot. Keep the published evidence readable when the daily selection rotates.
A reader should always be able to check the claim a friend sent.

## Test the story before building a feed

During the [30-day sales pilot](STRATEGY-monetization.md), manually turn one verified
finding into the daily research post. Compare a conventional summary and a story
with a featured prop using the same matchup, offer and distribution channel. Split
visitors randomly if practical. Otherwise report differences as directional and record
audience and game differences. Keep the separate historical-line test fixed here.

- **Primary measure** — unique readers who open interactive player research divided
  by unique story viewers in each group. Count actual opens, excluding automatic renders.
- **Commercial outcome** — track offer views, confirmed payments and repeat research
  per group. A higher chart-open rate alone cannot validate the subscription.
- **Distribution** — observe voluntary sends, distinct recipient opens and return visits.
  Check whether readers can explain the longer sample and identify the line being used.
- **Decision** — set a worthwhile lift and sample size from the baseline before comparing.
  Correct misleading or stale claims immediately. If readers engage and buy, improve
  the existing summary engine first. If they open research but decline, investigate
  the offer. If the sample is small, report uncertainty and continue manual testing.

## Appendix · LP preview excerpts from the December review

Reproduced as supplied, including the original terminology and potentially stale values.

**Buffalo Bills vs. Denver Broncos**

> Buffalo has already clinched the AFC East and a playoff spot, but the No. 2 quality rank and a plus-8.21 run differential are what the 12-2 Bills bring into Denver against an 11-3 Broncos team riding a three-game win streak. James Cook III has run for 115, 96 and 117 yards in three of his last four, while Bo Nix has thrown for 326 and 314 in his last two.

**Los Angeles Rams vs. Seattle Seahawks**

> Neither team can win the NFC West, so Seattle’s 9-5 home finish and the Rams’ 8-6 wild-card positioning are what’s left to play for. Blake Corum has run for 149, 93, 107, 184 and 100 yards over his last five, while Matthew Stafford has thrown for 126, 140 and 180 in three of his last five. The Seahawks ride a three-game win streak and a 7.64 run differential into hosting a Rams side that has dropped two of four.

**Philadelphia 76ers vs. Los Angeles Lakers**

> The No. 2 Lakers (22-6) host a No. 8 76ers side (19-10) that has dropped two straight and four of ten, with a -1.59 run differential against Los Angeles’s +4.96. Luka Doncic arrives scoring 36.5 a night and has poured in 39, 42, 42 and 45 across his last five, while Philadelphia’s Tyrese Maxey leads the 76ers at 24.3 points but has alternated 18, 31, 15, 29, 19 over the same span.

**Columbus Blue Jackets vs. Washington Capitals**

> Washington sits ninth of 32 and hosts a Columbus team riding a four-game win streak into a .500 record. The Capitals’ 7-3-0 last-10 and plus-9.0 run differential outclass the Blue Jackets’ minus-16.0, but Columbus has won three of those four in overtime or a shootout. Alex Tuch leads Washington with 16 goals; Cole Hutson’s 19 assists pace the club.
