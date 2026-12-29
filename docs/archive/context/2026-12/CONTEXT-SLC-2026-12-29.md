# 2026-12-29 — NFL prop repair in production and daily Home delivery

[December index](README.md)

## Production outcome

The [original audit](../../../evaluation/open-nfl-props/2026-12-29/REPORT.md) found 23,346 open NFL prop rows on games dated before December 29. The owner approved production deployment and historical repair after the copy replay. The live transaction resolved **18,604 original rows**. The estimate of 20,718 included possible live prices and repeated lines. Do not count a merged price as a new grade.

| Original cause | Numeric results | Voids | Merged prices | Still open |
|---|---:|---:|---:|---:|
| Missing availability | 0 | 12,268 | 0 | 74 |
| Wrong player | 5,386 | 188 | 0 | 198 |
| Duplicate fixture | 36 | 0 | 274 | 2,318 |
| Missing participation record | 0 | 398 | 0 | 1,402 |
| Missing statistical value | 0 | 0 | 0 | 550 |
| Preseason | 46 | 0 | 0 | 160 |
| Split identity | 8 | 0 | 0 | 40 |
| **Total** | **5,476** | **12,854** | **274** | **4,742** |

## What changed

[a5a48328](https://github.com/micahp/legendarypicks/commit/a5a48328) validates NFL names, suffixes, active roster membership and scheduled fixtures before ingest. Both providers use the scheduled kickoff. All 13 reviewed RotoWire keys were corrected. The fresh production backup contained 180 upcoming rows to move, including 10 more Ted Hurst lines than the initial replay. Greg Desrosiers Jr. now has one record, player 30072, carrying ESPN 4691889 and GSIS 00-0041376. The roster evidence agreed on birth date, position, college, club and jersey.

The weekly job rebuilds the existing availability table after successful input refreshes. The live rebuild produced 38,732 rows for 2026. Official gamebooks supplied 250 previously unsupported voids and inactive lists supplied 148. Weekly roster membership alone leaves participation unknown. The installed inputs cover weekly rosters through Week 16 and official game records for Weeks 2–9. Later official evidence still needs collection. Two conflicting official records stayed unknown.

Seven duplicate fixtures remain isolated with 2,318 possible live lines. The eighth had 310 pregame rows. Its 36 distinct lines moved to the scheduled game, and 274 repeated prices became timestamped odds snapshots. Another 324 rows outside the duplicate group were held by the capture-time check.

## Owner decisions and remaining review

Keep the 262 special-teams-only exceptions open pending the applicable book rules. Special teams does not establish offensive eligibility. The 288 longest-play exceptions require reconciled play-by-play. A missing value alone supports neither zero nor void. These two groups stayed separate throughout the repair.

The existing-results audit checked team and game identity using snaps, weekly rosters and preseason ESPN summaries. Six Tahj Brooks rushing grades in ESPN event 401873301 recorded 22 yards against 19 in the current summary. Changing to 19 would reverse the two 20.5 verdicts. All six remain unchanged pending stat review. The wider timing screen flagged 67,123 existing results captured at or after stored kickoff. A later refresh can change the timestamp, so this count alone cannot identify live wagers.

## Verification and deployment boundary

The focused suite passed 240 tests. A second settlement pass on the copy added no results. The live comparison against the pre-repair backup found zero changes to 815,415 prior grades and zero losses among 1,008,604 prior snapshots. The new snapshot total was 1,008,878. The public NFL slate returned 16 games and showed Ted Hurst III under 10742. His receiving-yards history returned 14 games.

The NFL backend update was built on the running [f5262a4f](https://github.com/micahp/legendarypicks/commit/f5262a4f) production baseline with the NFL changes and settlement dependencies. The frontend stayed in place. The production image ID begins `0e4665f35bbf`. The protected rollback backup is `before.db` in the host’s `lp-release-artifacts/nfl-props-20261229` directory. Preserve subsequent live writes during any recovery. The service’s 2026 evidence configuration reads the retained CSV files there.

## Other development

Home gained independent daily publication and serving, retention of the last edition and live score refreshes ([73b9114b](https://github.com/micahp/legendarypicks/commit/73b9114b), [2f6f5372](https://github.com/micahp/legendarypicks/commit/2f6f5372), [c36ee1c7](https://github.com/micahp/legendarypicks/commit/c36ee1c7)). [00d82391](https://github.com/micahp/legendarypicks/commit/00d82391) recorded v10.5.3. Other dev changes included the dark default, separate NFL and college filters, history for alternate lines and an audit trail for card images ([9f84217e](https://github.com/micahp/legendarypicks/commit/9f84217e), [acf036a8](https://github.com/micahp/legendarypicks/commit/acf036a8), [aafe73a3](https://github.com/micahp/legendarypicks/commit/aafe73a3), [ddb984a3](https://github.com/micahp/legendarypicks/commit/ddb984a3)). Those dev changes were outside the NFL backend update.
