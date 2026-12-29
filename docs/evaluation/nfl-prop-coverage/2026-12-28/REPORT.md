# NFL prop history: market coverage, 2026-12-28

Every NFL prop market we hold now has a chart field and a settlement field. On a copy of prod, 4,122 of 4,193 player-market pairs chart (98%). Before, 2,283 of 4,212 did (54%).

Nothing here is merged or deployed. Prod and dev were only read. All writes went to copies of both databases.

## The regression game: Giants at Lions, 401873155

| | Before | After |
|---|---|---|
| Prod copy, player-market pairs with history | 75 of 133 | 133 of 133 |
| Dev copy | 75 of 132 | 141 of 141 |

The original audit counted 28 of 132 pairs with no history. Those 28 are sacks 11, longest reception 9, longest rush 4, longest completion 2 and kicking points 2. The other 30 were name mappings that were an unsaved edit in the dev checkout at the time. This branch includes that edit.

In a browser, against the prod copy, all 266 prop buttons on the game page (133 Over, 133 Under) drew a chart with no page errors.

## What was wrong

| Market | Cause | Fix |
|---|---|---|
| Sacks, tackles | The weekly nflverse file has them. The ingest dropped them | Stored as published, half sacks kept |
| Longest catch, run, completion | No publisher column in the weekly file | New `ingest_nfl_longest_plays.py`, from the published play-by-play |
| Kicking points | Parts were stored, never mapped | 3 per field goal, 1 per extra point |
| Solo and assisted tackles, tackles + assists, fumbles lost | RotoWire sends them. The ingest threw them away | Now ingested, charted and settled |
| 8 market names | No settlement field, so never graded | Mapped, NFL only |

## Rules for the longest play

- Two-point tries do not count. Plays wiped out by a penalty have no yards in the file.
- Overtime counts. A lone catch for a loss is a negative number.
- A lateral gives each player his own part. The passer gets the whole gain.
- Each player's plays must add up to his published total and count. If not, the value is left out and counted. This happened 68 times in about 121,000 values from 2010 to 2026, all in plays with laterals.

## Zero, inactive and missing

- **Zero:** the player had a chance and got nothing, or a snap count shows he was on the field.
- **Inactive:** no row and no snaps. The game is not in the chart.
- **Missing:** the value is left out, never written as zero.

nflverse gives no weekly row to a player with an empty line. Of 3,563 games played by pass rushers with sack lines this season, 257 had no row. Those zeros were missing, so over rates read too high. **The same fault affected receptions, targets, yards, attempts and touchdowns, so those charts gain zero games too.** Settlement already graded those games as 0.

Snap counts are stored from 2024 (dev) and 2025 (prod). Before that, a game with no target stays out.

## Pushes and season

- A result exactly on the line was counted as a hit for Over and for Under. For NFL it is now a push: gray, and out of the rate.
- The season rate used every game we hold, up to 100. For NFL it now uses this season.
- Other leagues except NBA still count a push as a hit and still use every game for season. That was not changed.

## Checks against independent box scores

191 stored ESPN box scores from 2026. No new requests.

| Stat | Matches |
|---|---|
| Longest rush | 1,534 of 1,534 |
| Longest reception | 3,043 of 3,045 (2 are double laterals, left out) |
| Sacks | 8,115 of 8,118 (3 have no nflverse row) |
| Extra points | 381 of 381 |
| Kicking points | 374 of 381 (ESPN's total contradicts its own field goals and extra points in the other 7) |
| Fumbles lost | 12,467 of 12,467 |
| Total tackles | 8,083 of 8,118 |

Chart values were also compared with every graded NFL result. Prod copy: the only differences are those 7 kicker games and one target count (Luther Burden III, Nov 8, 9 against 10).

ESPN has no longest completion. It is checked only by the rule that a passer's plays add up to his published yards.

## Every market, prod copy

| Market | Lines (prod) | Books | Pairs | Charted before | Charted after | Median games | Settled before |
|---|---|---|---|---|---|---|---|
| `receiving_yards` | 285,841 | 12 | 464 | 434 | 445 | 37 | yes |
| `rushing_yards` | 136,478 | 12 | 239 | 221 | 225 | 35 | yes |
| `passing_yards` | 92,108 | 12 | 93 | 86 | 86 | 25 | yes |
| `receptions` | 73,269 | 11 | 413 | 404 | 405 | 45 | yes |
| `rushing_receiving_yards` | 61,378 | 11 | 174 | 172 | 172 | 48 | yes |
| `passing_rushing_yards` | 49,962 | 10 | 62 | 64 | 62 | 62 | yes |
| `rush_attempts` | 25,490 | 9 | 188 | 189 | 187 | 48 | yes |
| `pass_attempts` | 16,394 | 10 | 62 | 64 | 62 | 60 | yes |
| `pass_completions` | 13,880 | 9 | 62 | 64 | 62 | 60 | yes |
| `longest_reception` | 10,674 | 1 | 310 | 0 | 308 | 49 | yes |
| `sacks` | 10,294 | 5 | 296 | 0 | 292 | 70 | yes |
| `targets` | 9,568 | 2 | 303 | 296 | 297 | 52 | yes |
| `passing_touchdowns` | 8,732 | 11 | 62 | 0 | 62 | 60 | yes |
| `interceptions_thrown` | 7,760 | 11 | 62 | 0 | 62 | 60 | yes |
| `kicking_points` | 7,636 | 7 | 39 | 0 | 39 | 80 | yes |
| `total_rush_attempts` | 6,646 | 1 | 187 | 0 | 187 | 48 | yes |
| `total_touchdowns` | 4,002 | 2 | 267 | 262 | 263 | 59 | yes |
| `longest_rushing_attempt` | 3,290 | 1 | 147 | 0 | 147 | 48 | yes |
| `field_goals_made` | 3,082 | 5 | 39 | 0 | 39 | 80 | yes |
| `total_passing_attempts` | 2,628 | 1 | 63 | 0 | 63 | 51 | yes |
| `total_completions` | 2,266 | 1 | 63 | 0 | 63 | 51 | no |
| `rushing_receiving_touchdowns` | 1,956 | 3 | 230 | 0 | 226 | 49 | no |
| `longest_pass_completion` | 1,894 | 1 | 61 | 0 | 61 | 51 | no |
| `total_passing_touchdowns` | 1,687 | 1 | 62 | 0 | 62 | 51 | yes |
| `extra_points_made` | 1,672 | 3 | 39 | 0 | 39 | 80 | no |
| `total_interceptions_thrown` | 1,150 | 1 | 63 | 0 | 63 | 51 | no |
| `total_kicking_points` | 780 | 1 | 31 | 0 | 31 | 100 | yes |
| `total_longest_rushing_attempt_o/u` | 234 | 1 | 74 | 0 | 74 | 67 | no |
| `rushing_touchdowns` | 172 | 2 | 27 | 27 | 27 | 81 | no |
| `tackles` | 14 | 1 | 7 | 0 | 7 | 78 | yes |
| `total_rushing_attempts` | 8 | 1 | 4 | 0 | 4 | 65 | no |

Pairs with no history after the change: 71 on prod.

- **32: the stats are on another row for the same person.** See below.
- **33:** no NFL regular season or playoff stat row, mostly preseason players.
- **6:** the player has rows, but none for that market.

Not available: Completion Percentage. RotoWire sends it. It is a ratio, and no stored field answers it. Fantasy Score stays out because the book does not publish its formula.

## Row counts and unrelated data

303,384 NFL log rows on each copy. None lost, none added. **No stored value changed.** On prod, 5,340 rows from 2024 had no game id or date, so they charted without a date. They now have both. Row counts and stat sizes in the nine other leagues are the same.

One dev game gained data: Jahmyr Gibbs, 2024-09-22, a 20-yard lateral touchdown.

## Settlement on the copies

| | Prod copy | Dev copy |
|---|---|---|
| Lines newly graded | 8,392 | 9,754 |
| Old results changed | 0 | 0 |

ESPN lists some return touchdowns twice (3 of 5 this season). That would grade one score as two. Fixed. No stored line was affected.

## Daily job on the copies

10 min 45 s for both databases. The new steps take 5 s (longest plays) and 43 s (market check) per database. `TimeoutStartSec` goes from 5400 to 6600.

`roster_sync.py` failed on both copies. ESPN refused the calls (403). It passed at 04:10 and 17:03 the same day on the real databases. This branch does not change it.

The market check exits 1 when a book adds a market nobody has mapped. That fails the daily job, so the existing alert fires.

## Open problems

1. **Player identity.** RotoWire ids point at the wrong row for ten players: Marvin Harrison and Oronde Gadsden (the lines are on the retired fathers), Omar Cooper, Ted Hurst, Kevin Coleman, Harrison Wallace, Rueben Bain, Anthony Hill, Harold Perkins, Jeremiah Trotter. The fix moves stored and graded lines, so it needs its own review.
2. **7 kicker games are graded on ESPN's wrong total.** 108 prod lines carry that total. Not every one has a wrong result. They were not regraded.
3. **Timing.** nflverse publishes a day or so after a game. Snap counts come on Tuesday. Until then a zero game with no row is missing.
4. **Home and Away filters** are empty for NFL. The logs do not store the venue. This is not new.

## Production deployment

Not done. Needs the owner's go.

**Read first.** `/root/legendarypicks` is the checkout that the daily job runs from, for dev and prod. When this branch reaches that folder, the next 04:10 run writes the new fields to the prod database, even with no prod release. The RotoWire ingest code is in the same folder, so the four new markets can start to arrive then too.

1. Back up prod with `/root/lp-data/backups/backup_prod.py`.
2. Backfill, from `backend/`. It only adds fields. Prod's current code ignores them, so it is safe before the release.

```bash
export LP_DB_PATH=/root/legendarypicks/backend/data/picks.db
for y in $(seq 2010 2026); do
  python3 ingest_nfl_weekly_stats.py --year $y --all-positions --add-missing-keys
done
python3 ingest_nfl_longest_plays.py --from-year 2010 --year 2026
```

It took under 2 minutes with the files already downloaded. The files are 359 MB. They go to `/tmp` unless `--cache-dir` is set. The database file does not grow by a measurable amount.

3. Release the backend and the frontend. The chart needs both.
   - From dev: prod also needs six schema updates that belong to other work (predictions, participation, collectibles). `migrate_schema.py --apply` took 15 minutes on the prod copy while the server was busy, and needs 4.7 GB free for its own backup.
   - Alone: cherry-pick this branch onto the prod revision. This route was not tested.
4. Install `ops/systemd/legendarypicks-nfl-daily.service` and reload systemd.
5. Check: `python3 audit_nfl_prop_markets.py --db data/picks.db --check` must exit 0. Then open the Props tab of an NFL game.
6. The next settlement run grades about 8,400 old prod lines that had no field before.

Rollback: put back the old image. The added fields can stay.
