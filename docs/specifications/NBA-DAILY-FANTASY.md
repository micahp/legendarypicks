# NBA daily fantasy (DraftKings-style classic)

[Specifications](README.md) · [NBA weekly lineups (superseded)](NBA-WEEKLY-LINEUPS.md)

## Why

On 2026-12-23 the owner rejected the weekly lineup: the app should play like DraftKings daily fantasy, without a day-by-day chart, and players who are out should not go into a lineup. draftkings.com could not be opened from the build environment, so the rules and screens follow independent guides (sources at the end). On 2026-12-24 the owner approved building it with these defaults: one slate per Eastern day, DraftKings scoring, ESPN positions for PG/SG/SF/PF, salaries from recent fantasy points, Out players blocked.

## Rules (`backend/nba_dfs.py`, pure)

- **Slate:** every NBA game on one Eastern calendar day (`nba-dfs-YYYY-MM-DD`), from `nba_schedule`. Postponed and cancelled games are left out.
- **Lineup:** eight players in PG, SG, SF, PF, C, G (PG or SG), F (SF or PF), UTIL (any), $50,000 salary cap, players from at least two games, no player twice.
- **Positions:** ESPN's position (PG, SG, SF, PF, C; broad G and F become PG/SG and SF/PF). When nba.com's published roster lists a guard-forward or forward-center combo, the adjacent position across the combo is added (SG with G-F also plays SF; C with F-C also plays PF). With no ESPN position on file, nba.com's position decides (G is PG/SG, F is SF/PF, G-F is SG/SF, F-C is PF/C). ESPN positions are read off box scores the backend already fetches (`ingest_nba_logs.py` and the live summary reads write `nba_espn_positions`); no new request.
- **Scoring:** point +1, made three +0.5, rebound +1.25, assist +1.5, steal +2, block +2, turnover -0.5, double-double +1.5, triple-double +3 (a triple-double also earns the double-double bonus; double and triple count points, rebounds, assists, steals and blocks). Integer hundredths. `SCORING_VERSION = dk-nba-classic-v1`.
- **Locks:** a new lineup is accepted until the slate's first tip. After that the lineup can still be changed (late swap) in any slot whose player has not tipped, to a player who has not tipped; the cap and slot rules still apply. A locked player cannot move or leave. Server clock, inside the write transaction. Refusals answer HTTP 423 with a code (`entries_closed`, `slot_locked`, `player_locked`, `locked`).
- **Out players:** a player the NBA official injury report lists as Out for that slate's game (the newest report in which his team submitted a row for that date) cannot be added (HTTP 422, code `out`). One already in a slot may stay; the live screen shows him red with a Swap button until his game locks. A report for another date does not block.
- **Evidence:** points come only from stored ESPN summary reads (one per started game per refresh, through the shared cached fetcher; a completed summary in `game_summaries` is reused). A tipped game with no read, a live read older than 15 minutes, or a line without stats is never zero: ranks are withheld until it is in. A final complete box proves an absent rostered player inactive (zero).

## Salaries (`backend/nba_dfs_salaries.py`)

Set once when a slate is built (before its first tip) and frozen for that slate: DraftKings points per game over the player's last 10 games played this season before the slate day, from `player_game_logs` (games he did not play are left out), at $200 a point in $100 steps, from $3,000 to $11,000. No recent game: $3,000.

## Storage and jobs (`backend/nba_dfs_entries.py`, `backend/refresh_nba_dfs.py`)

Tables `nba_dfs_slates`, `nba_dfs_slate_players` (frozen pool: game, opponent, positions, salary, FPPG), `nba_dfs_entries` (one per device per slate; `account_id` empty until shared sign-in binds it), `nba_dfs_entry_history`, `nba_dfs_results` and `nba_dfs_result_history` (final standings with revisions after stat corrections). Box score stats stay in `nba_weekly_player_game_stats` (now with made threes, `fg3m`).

Registry job `nba_dfs_live_stats` (every 3 minutes, ESPN host lock) runs `refresh_nba_dfs.py --apply`: builds today's and tomorrow's slates if their first tip is ahead, reads each started unsettled game of yesterday and today once, then settles finished slates. The registry runner fires only twice an hour, so on dev `legendarypicks-nba-dfs-live.timer` (`ops/systemd/`) runs the same command every 3 minutes from a slate's first tip until its games are final (or postponed); `refresh_nba_dfs.py --games-on` decides, from the database only. It stops 6 hours after the last tip even if a game never reads final.

## API (`backend/routers/nba_dfs.py`, database only, device id in `X-Device-Id`)

| Route | Returns |
|---|---|
| `GET /api/nba/dfs/slates` | Lobby: today's and tomorrow's slates, games, start, entries, your entry, your drafted players who are Out |
| `GET /api/nba/dfs/slates/{day}/pool` | Players with positions, salary, FPPG, opponent, start, injury letter, addable, % drafted after first tip |
| `GET/PUT /api/nba/dfs/slates/{day}/entry` | Your lineup; enter or late swap |
| `GET /api/nba/dfs/slates/{day}/live` | Your lineup scored: per slot game, stat line, FPTS, % drafted, Out flag; total, rank, players left, players in a live game (an Out player who has not checked in is not counted) |
| `GET /api/nba/dfs/slates/{day}/leaderboard` | Names, points and ranks (no one's picks) |
| `GET /api/nba/dfs/my-contests` | Your entries: upcoming, live, completed |

## Screens (`mobile/NativeNbaDfs.js`, rules in `mobile/nbaDfsRules.cjs`)

Lobby (today and tomorrow, game strip, Draft team / Edit lineup / View live, a warning for each drafted player who is Out), My Contests (Upcoming, Live, Completed), Draft (position tabs PG to UTIL, search, rows with position, name and injury letter, matchup and time, FPPG, salary, add button; Out players greyed with no add button; Rem. Salary and Avg Rem./Player; Lineup panel; most specific open slot filled first), Late swap (locked slots fixed), Live (total FPTS, rank, per-player game score and clock, stat line, % drafted, Out player Swap), Leaderboard (your row highlighted), Scoring and rules. The weekly screens and their day-by-day chart were removed.

## Verification

`backend/test_nba_dfs.py` (rules by hand, salaries, slate freeze, cap, two games, Out refusal, late swap, live scoring on a real ESPN box, rank withholding, settlement and correction revision, refresh reads once, HTTP routes) and `mobile/tests/nbaDfsRules.test.cjs`. Proof on a real live slate needs the server's live ESPN and nba.com data.

## Sources (independent guides; draftkings.com was not reachable)

- Roster, cap, scoring: https://statz.ai/nba/news/nba-dfs-salaries-explained ; https://idfsdaily.wordpress.com/2026/10/24/draftkings-nba-dfs-rules-scoring-beginners/ ; https://www.dailyfantasysports101.com/real-money-fantasy-basketball/
- Per-player lock and late swap: https://www.stokastic.com/articles/dfs-strategy/dfs-late-swap ; https://dfs.tipofflab.com/nba-dfs-strategy/nba-dfs-glossary ; https://fantasysportsedge.com/guides/draftkings-upload-and-late-swap
- Injury letters in the player pool: https://dailyfantasyrookies.wordpress.com/2017/04/08/how-to-create-a-lineup-on-draftkings/
- Lobby, salary counter, live scoring: https://wageriq.ai/dfs-reviews/draftkings-daily-fantasy-sports-review/ ; https://www.topendsports.com/en-us/sports-betting/dfs/draftkings-dfs/
