---
name: measurement-is-a-claim
description: MUST load before writing down any number, count, zero, percentage or coverage statement as a fact about a publisher, a league, a source or the data — and before saying "X does not have Y", "only Z publishes this", "there are none", "N% of the board", or "it stops at". Encodes the repeated failure where the measurement described the INSTRUMENT — the query, the sample, the day, the endpoint, the league list — and got written down as a property of the world, then read as settled by everyone after. Triggers on any count, any zero, any "no rows", any "not available", any coverage table, any claim in a comment or docstring about what a source publishes, and any moment you are about to generalise from one payload.
---

# A measurement is a claim about the instrument

Load this before any sentence of the form *"X doesn't have Y."*

It exists because on 2026-08-26 a single session wrote down **eight** false facts about
publishers, every one of them a correct measurement of the wrong thing, and each one
would have read as settled to the next person.

## 1. The shape

You run something. It returns a number. You write the number down as a fact about the
world. But the number is always a fact about **what you asked**, and the gap between
those two is where every one of these lives.

| written down | what was actually measured |
|---|---|
| "`sot` has 0 MLS log rows" | a lookup through the *ligamx* map, which has no `sot` entry — 0 by construction. The key is on 21,177 rows |
| "607 projections have no game link" | team-abbreviation matching. The games were linked; the abbreviations were absent |
| "RotoWire's soccer stops at MLS" | our own `LEAGUES` dict, which asks for four leagues |
| "no source outside PrizePicks prices goalie saves" | one day's relay. Saves appear on all 8 archived days, 142 props |
| "tackles/clearances/crosses are FotMob-only" | which provider we had looked at |
| "59% of the board dashes" | a 500-row API page. Over the whole board it is 66.6% |
| "87% of Liga MX props are chartable" | SQL. The endpoint refuses on the market map *before* rows matter |
| "the relay republishes almost none of it" | 22 props on one fixture, one day |

The seventh is the sharpest: **the SQL was right and irrelevant**, because the code path
that runs answers earlier and differently.

## 2. The rules

**Name the instrument in the sentence.** Not "Liga MX has no tackles" but "the *summary
endpoint* publishes no tackles for Liga MX." If the sentence cannot name what was asked,
it is not yet a finding. A claim without its instrument is the thing that ossifies.

**A zero is a property of your query until you have tried to falsify the query.** Before
writing a zero down, ask it a second way. `sot` returned 0 through one map and 21,177
through a direct key check. If two ways disagree, *that disagreement is the finding.*

**Classify a disagreement before calling it an error.** Two instruments measuring the
same quantity can differ because they count different things: a shootout attempt is an
event in the play-by-play feed and a single bonus goal in the published score; a blocked
shot is a shot event but not a shot on goal. A **definitional** difference reconciles
100% of cases under a stated rule and becomes a requirement the downstream model must
implement; a **true defect** reconciles nothing and needs a detector — every value
uniformly ~2x published is a duplicated payload, not a tolerance to widen. Writing
either one down as "the source is noisy" buries the rule the next person needs, and
reporting a definitional difference as a defect overstates the failure rate by an order
of magnitude.

**One sample is not a series.** Daily soccer volume in the RotoWire relay ran 183, 23,
112, 229, 246, 113, 32, 41 across eight days. Any single day supports a confident,
wrong sentence. `backend/data/rotowire-archive` exists precisely so this question is
answered from a series — and it was already on disk every time.

**Measure through the path that runs.** The chart refuses on `_MARKET_STAT_KEY` before
it ever queries logs, so a coverage number computed in SQL cannot describe what the page
shows. Replay the endpoint's own requests. If the user is looking at a page, the page is
the instrument.

**An aggregate score is a fact about the row mix, not the model.** A proper-score
average over every item is dominated by whichever subpopulation supplies the most rows.
A prop model "beat" its baseline on CRPS across all 9,059 scored rows while *losing* on
every row where the athlete actually recorded the stat -- 72% of the rows were zero-usage,
where predicting near-zero is an easy win that swamped the active rows' loss. Before you
quote a metric as a verdict, recompute it inside the cohort the user cares about
(`observed > 0`, regular participants, top-volume players) and report which cohort
contributes the sign of the total. If the cohort-of-interest delta is positive while the
aggregate is negative, the number describes the row mix and the verdict is false for the
people who will read it.

**A pre-registered rule is not editable after the result.** The pre-registration is the only
evidence that the gate preceded the number; edit it and every later claim loses its footing.
When someone asks to soften or remove a conclusion, change the human-facing decision memo
only, leave the pre-registration commit and the measured artifact byte-identical, and say
explicitly which file you changed and which you preserved. Also keep the distinction sharp:
"the test could not be run on this dataset" is a fact about the instrument; "the question is
closed permanently" is a conclusion the data does not license.

**Write the reason, not just the fix.** `first_goal_scorer` was mapped to `None` with
"it is an ORDER market and no per-game stat answers it." The mapping was defensible; the
reason was false, and a false reason reads as settled and stops the next person looking.
That one cost 1,249 board rows.

**A note that has gone stale is worse than no note.** `LEAGUE-STAT-GAPS.md` recorded GK
saves as "published, unmapped" long after the ingest started writing them. The gap had
moved to the read side, where nothing was tracking it, while the doc pointed at a
problem that was already fixed.

## 3. Before you write the number down

- Can I name the endpoint, the query, the day, and the league list it came from?
- Did I ask a second way, and did the two agree?
- Is this one sample, when a series is on disk?
- Is this the path that actually runs, or a path that resembles it?
- Where two instruments disagree, have I proven whether it is definitional (a stated
  rule reconciles all cases) or a defect (nothing reconciles it)?
- If this turns out to be wrong later, what will have made it *look* settled?
- Did the measuring PROCESS load the code I just changed? A long-lived kernel/REPL caches imported modules — a measurement after an edit runs the OLD code and looks like the edit did nothing. `importlib.reload` or a fresh process before trusting a delta.

## 4. Related

`answer-is-already-here` — the data is on the box. This skill is about what happens
*after* you find it. `falsify-before-merge` — a green suite is the same failure wearing a
test's clothes. `published-first` — do not derive what a publisher already sends.
