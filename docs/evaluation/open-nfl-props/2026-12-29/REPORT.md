# Open NFL props on production, 2026-12-29

23,346 NFL props on games before December 29 have no result on production. This report gives one cause for each prop, and the player and game IDs behind it. Nothing was changed. Production and dev were only read.

"Open" means the prop has no row in `prop_results`. One prop is one side of one line from one book, so a single bet can appear many times. There are 838,761 NFL props on those games, so 2.8% are open.

## Causes

| Cause | Props | Players | Games | What the current rules would do after a fix |
|---|---:|---:|---:|---|
| Player did not play, and production does not know it | 12,342 | 140 | 126 | 12,342 voids |
| Prop is stored on the wrong player | 5,772 | 13 | 78 | 5,580 grades, 128 voids, 64 still open |
| Prop is stored on a duplicate game | 2,628 | 110 | 8 | 2,612 grades, 8 voids, 8 still open |
| No record that the player was in the game | 1,800 | 39 | 35 | Still open |
| Player played, but the value is not published in our tables | 550 | 64 | 60 | Still open |
| August preseason game | 206 | 62 | 18 | Still open |
| One player split over two records | 48 | 1 | 2 | 48 grades |
| **Total** | **23,346** | | | **8,240 grades, 12,478 voids, 2,628 still open** |

The two totals of 2,628 are a coincidence. They are different props.

"After a fix" was worked out in memory with the current grading functions. It is not a promise that every one of these should be graded. See the duplicate games below.

## 1. Did not play: 12,342 props

Production's `player_game_availability` table was last built on October 12. It has no confirmed inactive players for these games. Dev's table was rebuilt on December 29 and covers weeks 1 to 16.

`scripts/nfl-availability.sh` skips the build on production on purpose. Its comment says the table does not exist there. It does exist now, so the comment is out of date.

| Evidence on dev | Props |
|---|---:|
| Listed out or doubtful on the injury report (`injury_out`) | 4,818 |
| No snaps, with no "out" report (`inactive_no_report`) | 7,524 |

Checks on the 190 player and game pairs: none has a snap or a stat line on production. 181 have a saved ESPN box score, and the player is in none of them. 9 have no saved box score.

An earlier estimate in chat was about 11,300. That came from an older dev table. 12,342 replaces it.

## 2. Wrong player: 5,772 props

The IDs are in [player-ids.csv](player-ids.csv). It has 15 rows: the 13 players in this group, Frank Gore (August only) and the split record in section 7. The table below includes the August props.

| Stored ID | Stored player | Right ID | Right player | RotoWire key | Open props | Open on later games |
|---:|---|---:|---|---:|---:|---:|
| 58272 | Ted Hurst, TB | 10742 | Ted Hurst III, TB | 19320 | 1,768 | 74 |
| 9420 | Marvin Harrison, IND, retired | 9421 | Marvin Harrison Jr., HOU | 17674 | 1,360 | 50 |
| 58268 | Omar Cooper, NYJ | 4712 | Omar Cooper Jr., NYJ | 19314 | 798 | 28 |
| 7655 | Oronde Gadsden, MIA, retired | 7656 | Oronde Gadsden II, LAC | 18481 | 724 | 0 |
| 58265 | Kevin Coleman, MIA | 4441 | Kevin Coleman Jr., MIA | 19322 | 516 | 8 |
| 32833 | Harrison Wallace, ARI | 23180 | Harrison Wallace III, ARI | 19331 | 420 | 10 |
| 16129 | Byron Murphy, MIN cornerback | 16130 | Byron Murphy II, SEA tackle | 17736 | 74 | 0 |
| 23849 | Cody Whitehair, LV guard | 23764 | Cody White, receiver | none | 56 | 0 |
| 58269 | Rueben Bain, TB | 1036 | Rueben Bain Jr., TB | 19395 | 50 | 0 |
| 24438 | Cedrick Wilson, PIT, retired | 24439 | Cedrick Wilson Jr., DET | 12773 | 10 | 0 |
| 8285 | Frank Gore, NYJ, retired | 8286 | Frank Gore Jr., BUF | 17853 | 8 | 0 |
| 58280 | Harold Perkins, ATL | 17442 | Harold Perkins Jr., ATL | 19280 | 2 | 0 |
| 22510 | Jeremiah Trotter, PHI, retired | 22511 | Jeremiah Trotter Jr., PHI | 17755 | 2 | 0 |
| 58263 | Anthony Hill, TEN | 9993 | Anthony Hill Jr., TEN | 19418 | 2 | 0 |

None of these stored IDs has a graded or voided prop. The error left props open. It did not produce wrong results on these IDs.

Byron Murphy and Cody Whitehair are new. The December 28 report listed neither. All 74 Byron Murphy props are sack lines on Seattle games, and the stored player is a Minnesota cornerback.

### Two kinds of bad row

- **Retired or different player with the plain name.** Marvin Harrison, Oronde Gadsden, Cedrick Wilson, Jeremiah Trotter, Frank Gore and Byron Murphy.
- **Duplicate record of the same person.** Ted Hurst, Omar Cooper, Kevin Coleman, Harrison Wallace, Rueben Bain, Harold Perkins and Anthony Hill. Each has an ESPN ID that starts with 539, no GSIS ID, and is inactive. The full record has both IDs. Stats and snaps are on the full record.

### Why it happens

1. RotoWire sends the name without "Jr.", "II" or "III".
2. `ingest_rotowire_props.resolve_player` first looks for the same name across the whole league. The rule that ignores a suffix runs only if that finds nobody.
3. `_pick_one` accepts a single match without a team check. The team check is on for college football only.
4. The result is saved in `player_source_ids`. For the NFL, every later run uses the saved ID and does not check it again.

So a correct player record does not repair a saved key. The 13 RotoWire keys above must be pointed at the right IDs as well.

Bovada sent most of these names with the suffix, and those props went to the right player. Two cases came from Bovada:

- **Ted Hurst:** 448 of the 1,768 props.
- **Cody White:** all 56 props. `_core._resolve_player_for_ingest` has a step that matches part of a name on one team. "Cody White" is part of "Cody Whitehair". This is the likely path. The raw name is not stored, so it is not proven.

## 3. Duplicate games: 2,628 props

Bovada props for eight games are on a second `prop_games` row with full team names and no ESPN ID. The real row exists for each. All eight are in [duplicate-games.csv](duplicate-games.csv).

| Duplicate ID | Real ID | Game | ESPN ID | Props | Same line already on the real game |
|---:|---:|---|---|---:|---:|
| 14262 | 12213 | Ravens at Falcons, Oct 11 | 401872993 | 222 | 50 |
| 41995 | 39591 | Vikings at 49ers, Nov 22 | 401873077 | 358 | 122 |
| 42623 | 40216 | Packers at Rams, Nov 25 | 401873079 | 492 | 300 |
| 42853 | 42005 | Chiefs at Bills, Nov 26 | 401873082 | 136 | 26 |
| 55316 | 53351 | Packers at Bears, Dec 25 | 401873141 | 202 | 50 |
| 55373 | 53349 | Bills at Broncos, Dec 25 | 401873142 | 600 | 324 |
| 55480 | 53350 | Rams at Seahawks, Dec 25 | 401873143 | 308 | 94 |
| 55943 | 53497 | Bengals at Colts, Dec 26 | 401873145 | 310 | 274 |

**Why it happens:** each duplicate has a start time 2 to 15 minutes later than the real game. `link_prop_games.link_prop_game` needs the exact same start time, so it refuses the match.

**Caution:** 2,318 of these props were captured after the published kickoff. They can be live lines. Only the 310 props for Bengals at Colts were captured before kickoff. Do not grade the other 2,318 as pregame props without a decision. 1,240 of the 2,628 repeat a line that the real game already has.

## 4. No record of the player: 1,800 props

These 39 players have no snap, no stat line and no availability row for the game. Nothing confirms that they were inactive, so the rules leave the props open.

The largest are Darius Slayton (334 in three games), Jawhar Jordan (322), Jalon Daniels (238), Kendre Miller (162), David Montgomery (94), Jaydon Blue (90) and Brandon Aiyuk (80). The full list is in [player-games.csv](player-games.csv), with the weeks in which each player had snaps.

Kirk Cousins (32) had snaps that week for another team, not for either team in the stored game.

A published weekly roster or inactive list would settle these. The dev availability table does not.

## 5. Played, but no value: 550 props

- **Longest play, 288 props.** The player was on the field, but there is no published longest catch, run or completion for him. The rules do not turn that into a zero.
- **Special teams only, 262 props.** Nine players had special teams snaps and no snap on offense or defense. The zero rule needs a snap on offense or defense for these markets. Emanuel Wilson and Brashard Smith are the largest. These need a rules decision: grade as zero, or void.

## 6. Preseason: 206 props

These are 18 August games. `nfl_schedule` has no row for them, so there is no stats file to grade from.

## 7. One player, two records: 48 props

Greg Desrosiers Jr. is split over two IDs. The two halves need to be merged.

| ID | Name | ESPN ID | GSIS ID | Has 2026 stats |
|---:|---|---|---|---|
| 5731 | Gregory Desrosiers | none | 00-0041376 | Yes |
| 30072 | Greg Desrosiers Jr. | 4691889 | none | No |

His 48 Bovada props are on 5731. They stay open because that record has no ESPN ID. His RotoWire props are on 30072, and 34 of them were already graded from the ESPN box score.

## Suggested order of work

Nothing here has been started.

1. Point the 13 RotoWire keys at the right players and add a team check for the NFL. Until then, new props keep going to the wrong IDs. 170 are already on later games.
2. Move the open props to the right IDs, then grade them.
3. Build the availability table on production, and let the weekly job keep it current.
4. Merge the two Desrosiers records.
5. Decide what to do with lines captured after kickoff. Then deal with the eight duplicate games and the start time rule.
6. Decide the rule for special teams only.

## What this does not show

- It covers open props only. It does not check that the 815,415 existing NFL results are right. The [December 28 report](../../nfl-prop-coverage/2026-12-28/REPORT.md) covers that, including seven kicker games that are still in question.
- The player match uses names, then checks that the right player's team was in that game. A wrong match with no similar name would show up under "no record" and not under "wrong player".
- Props that were dropped because no player matched are not in the database, so they are not counted.
- "Captured after kickoff" compares our capture time with the published start time. Bovada does not mark these rows as live.

## Files

| File | Contents |
|---|---|
| [player-ids.csv](player-ids.csv) | Each wrong or split player ID, the right ID, and the ESPN, GSIS and RotoWire IDs |
| [player-games.csv](player-games.csv) | One row per cause, player and game, with all IDs and counts |
| [duplicate-games.csv](duplicate-games.csv) | The eight duplicate games and the real ones |
| [open-props.csv](open-props.csv) | All 23,346 prop IDs with the cause. Lines and odds are left out because this repo is public |
| [audit_open_nfl_props.py](audit_open_nfl_props.py) | The script that made the four files |

To repeat the audit, run this from the repo root. The script opens both databases read only. The grading code needs `LP_DB_PATH` set to a scratch file.

```bash
LP_BACKEND=backend LP_DB_PATH=/tmp/unused.db python \
  docs/evaluation/open-nfl-props/2026-12-29/audit_open_nfl_props.py \
  --db backend/data/picks.db --evidence-db backend/data/picks.dev.db \
  --before 2026-12-29 --out docs/evaluation/open-nfl-props/2026-12-29
```

A second version of the sorting, written first, gave the same cause and the same result for all 23,346 props. A repeat run will differ once any of these props is graded.
