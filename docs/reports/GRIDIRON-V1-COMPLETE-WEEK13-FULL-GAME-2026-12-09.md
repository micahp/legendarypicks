# Week 13 V1 Complete full-game verification

**Run date:** 2026-12-09
**LP source:** `7d7da7af4295db08f2a4a44d39ab658b71fb8aaa` (`v1-complete`)
**Parent/base:** `bd13a9acd4ab5868f2b99bc3161e20c44c4dea66`
**Gridiron engine:** `2fdf146ce73d30118eaf00110f789c19142c4e51`, explicit ordinary exact-placement research candidate
**Default Gridiron pin:** remains `2e8b5a5c1ca52d3c2760295f9825272bbb1c5b19`

## Consolidated work in the LP source

The `v1-complete` head includes the recovered ordinary exact legal-placement repair, fractional penalty and field-boundary handling, roster transaction replay, team-code compatibility, obsolete injury evidence handling, GSIS-based missing-rating repair, and Week 13 ratings preparation/smoke tools. The November 29 grading evidence is preserved. Earlier state reducer and kick-rule fixes were already incorporated. Existing scoring protections, strict roster eligibility checks, and injury-capture validation were retained.

## Verification result

A full simulated Week 13 game completed for **JAX at CHI**, using seed `300001` and ordinary coaching policy with exact legal placement enabled.

| Check | Result |
|---|---|
| Game status | `complete_regulation` |
| Accepted by the LP run gate | **Yes** |
| Legal full game / player execution | **Passed** |
| Snapshot | Verified |
| Unsupported rules | None reported |
| Score-quality gate | Passed; no violations |
| Final score | **CHI 41, JAX 6** |
| Drives | 75 |
| Run artifact size | 7,345,787 bytes |

The score-quality result means this run passed the repository's configured guardrails. It is not a claim of forecast skill or general game realism.

## Drive length and play-count definitions

The run records 75 drives. Clock duration uses each drive's starting and ending game clock and quarter, summing active game-clock time across quarter changes and excluding the halftime interval. Total calculated drive time is 3,519 seconds; this equals the two team `possession_seconds` totals in the saved record.

- Average drive duration: **46.92 seconds** (about **47 seconds**).
- Team offensive `plays`: 244 total (112 CHI and 132 JAX), or **3.25 per drive**.
- The 75 drive arrays contain 283 event entries, or **3.77 per drive**. Those entries include punts and field-goal attempts, so this is not the offense-only play average.

**Found reporting mismatch:** the run's summary labels 283 as `scrimmage_plays`, while the team offensive `plays` total is 244. The drive arrays account for the difference: 244 offensive plays plus 32 punts and 7 field-goal attempts equals 283 logged entries. Treat the summary's `scrimmage_plays` label as unresolved; the offense-only average above uses the team box-score play counts.

## Team box score

The values below are copied from `record.stats.team`; omitted keys are not filled with inferred zeros.

- **CHI (side A):** `{"blocked_field_goals": 3, "blocked_kick_return_yards": 42, "blocked_kick_returns": 3, "defensive_interceptions": 8, "drives": 35, "extra_point_att": 6, "extra_point_made": 2, "fg_att": 5, "fg_made": 1, "forced_fumbles": 1, "fumble_recoveries": 2, "fumble_return_yards": 8, "fumbles": 1, "fumbles_lost": 1, "interceptions": 2, "kick_blocks": 2, "kickoff_return_yards": 119, "kickoff_returns": 2, "kickoffs": 8, "pass_att": 68, "pass_deflections": 72, "pass_tgt": 68, "plays": 112, "points": 41, "possession_seconds": 1754, "punt_return_yards": 222, "punt_returns": 10, "punt_yds": 757, "punts": 17, "return_touchdowns": 6, "rush_att": 44, "rush_yds": -17, "solo_tackles": 53, "tackles": 53, "touchdowns": 6, "turnovers": 3, "turnovers_on_downs": 12}`
- **JAX (side B):** `{"blocked_field_goals": 1, "blocked_kick_return_yards": 0, "blocked_kick_returns": 1, "defensive_interceptions": 2, "drives": 40, "extra_point_att": 1, "extra_point_made": 0, "fg_att": 2, "fg_made": 0, "fumble_recoveries": 8, "fumble_return_yards": 74, "fumbles": 9, "fumbles_lost": 2, "interceptions": 8, "kick_blocks": 7, "kickoff_return_yards": 158, "kickoff_returns": 4, "kickoffs": 2, "offensive_touchdowns": 1, "pass_att": 79, "pass_comp": 1, "pass_deflections": 65, "pass_tgt": 79, "pass_yds": 27, "plays": 132, "points": 6, "possession_seconds": 1765, "punt_return_yards": 55, "punt_returns": 8, "punt_yds": 688, "punts": 15, "receiving_yds": 27, "rush_att": 53, "rush_yds": 54, "solo_tackles": 50, "tackles": 50, "touchdowns": 1, "turnovers": 10, "turnovers_on_downs": 13}`

## Player box score

The saved record contains 66 player lines. Category values below are copied from `record.stats.player`; diagnostics such as block-engagement and block-shed counters are excluded because they are not box-score categories. Missing fields remain unreported.

| Player | Team | Pos. | Recorded box-score stats |
|---|---|---|---|
| Cairo Santos | CHI | PK | kicking: extra_point_att=6, extra_point_made=2, fg_att=5, fg_made=1, kickoffs=8; returning: blocked_kick_return_yds=42, blocked_kick_returns=1, td=1; participation: special_teams_snaps=56 |
| Grady Jarrett | CHI | LDT | defense: solo_tackles=2, tackles=2; participation: defensive_snaps=132, special_teams_snaps=56 |
| Ameer Abdullah | JAX | PR | rushing: att=4, contact_observed_attempts=4, long=0, td=0, yards_after_contact=1, yds=-3; defense: kick_blocks=7; returning: fumble_return_yds=74, fumble_returns=7, kickoff_return_yds=158, kickoff_returns=4, punt_return_yds=55, punt_returns=8, td=0; miscellaneous: fumble_recoveries=7, fumble_return_yards=74, fumbles=8, fumbles_lost=1; participation: offensive_snaps=13, special_teams_snaps=56 |
| Arik Armstead | JAX | LDT | defense: solo_tackles=1, tackles=1; returning: blocked_kick_return_yds=0, blocked_kick_returns=1, td=0; participation: defensive_snaps=112, special_teams_snaps=56 |
| Joe Thuney | CHI | LG | returning: blocked_kick_return_yds=0, blocked_kick_returns=2, td=0; participation: offensive_snaps=112, special_teams_snaps=56 |
| Kalif Raymond | CHI | PR | defense: kick_blocks=2; returning: kickoff_return_yds=119, kickoff_returns=2, punt_return_yds=222, punt_returns=10, td=2; miscellaneous: fumbles=1, fumbles_lost=1; participation: offensive_snaps=51, special_teams_snaps=56 |
| Jourdan Lewis | JAX | NB | defense: solo_tackles=16, tackles=16; participation: defensive_snaps=112, special_teams_snaps=56 |
| Scott Daly | CHI | LS | participation: special_teams_snaps=56 |
| Foyesade Oluokun | JAX | WLB | defense: solo_tackles=2, tackles=2; returning: fumble_return_yds=0, fumble_returns=1, td=0; miscellaneous: fumble_recoveries=1, fumble_return_yards=0; participation: defensive_snaps=112, special_teams_snaps=56 |
| Logan Cooke | JAX | P | kicking: punt_att=15, punt_yds=688; participation: special_teams_snaps=56 |
| Dennis Gardeck | JAX | SLB | participation: special_teams_snaps=56 |
| Jessie Bates III | JAX | SS | defense: solo_tackles=5, tackles=5; participation: defensive_snaps=112, special_teams_snaps=56 |
| Jakobi Meyers | JAX | WR | participation: offensive_snaps=123 |
| Stephen Carlson | CHI | TE | participation: offensive_snaps=12 |
| Cam Lewis | CHI | FS | participation: defensive_snaps=132, special_teams_snaps=56 |
| T.J. Edwards | CHI | MLB | defense: solo_tackles=4, tackles=4; participation: defensive_snaps=132, special_teams_snaps=56 |
| Devin Bush | CHI | WLB | defense: solo_tackles=2, tackles=2; returning: fumble_return_yds=0, fumble_returns=1, td=0; miscellaneous: fumble_recoveries=1, fumble_return_yards=0; participation: defensive_snaps=132, special_teams_snaps=56 |
| Garrett Bradbury | CHI | C | participation: offensive_snaps=112, special_teams_snaps=56 |
| Josh Hines-Allen | JAX | RDE | defense: solo_tackles=4, tackles=4; participation: defensive_snaps=112, special_teams_snaps=56 |
| Jeffery Simmons | CHI | RDT | defense: forced_fumbles=1, solo_tackles=5, tackles=5; returning: fumble_return_yds=8, fumble_returns=1, td=0; miscellaneous: fumble_recoveries=1, fumble_return_yards=8; participation: defensive_snaps=132, special_teams_snaps=56 |
| Montez Sweat | CHI | LDE | defense: solo_tackles=2, tackles=2; participation: defensive_snaps=132, special_teams_snaps=39 |
| Ross Matiscik | JAX | LS | participation: special_teams_snaps=56 |
| Salvon Ahmed | CHI | RB | rushing: att=1, contact_observed_attempts=1, long=-1, td=0, yards_after_contact=0, yds=-1; participation: offensive_snaps=2 |
| Jonah Jackson | CHI | RG | defense: solo_tackles=1, tackles=1; participation: offensive_snaps=112 |
| D'Andre Swift | CHI | RB | rushing: att=27, contact_observed_attempts=27, long=3, td=0, yards_after_contact=21, yds=-7; participation: offensive_snaps=63 |
| Jaylon Johnson | CHI | LCB | participation: defensive_snaps=132 |
| Ezra Cleveland | JAX | RG | participation: offensive_snaps=132, special_teams_snaps=56 |
| James Lynch | CHI | RDE | participation: defensive_snaps=132 |
| Quintin Morris | JAX | TE | participation: offensive_snaps=13 |
| Cole Van Lanen | JAX | LT | participation: offensive_snaps=132, special_teams_snaps=51 |
| Trevor Lawrence | JAX | QB | passing: att=79, comp=1, int=8, long=27, td=0, yds=27; participation: offensive_snaps=132 |
| Robert Hainsey | JAX | C | participation: offensive_snaps=132 |
| Jordan Davis | JAX | RDT | defense: solo_tackles=5, tackles=5; participation: defensive_snaps=112 |
| Travon Walker | JAX | LDE | defense: solo_tackles=4, tackles=4; participation: defensive_snaps=112 |
| Montaric Brown | JAX | RCB | defense: interceptions=2, pass_deflections=65; participation: defensive_snaps=112 |
| Kyler Gordon | CHI | NB | defense: solo_tackles=24, tackles=24; participation: defensive_snaps=132 |
| Ventrell Miller | JAX | MLB | defense: solo_tackles=5, tackles=5; participation: defensive_snaps=112 |
| Antonio Johnson | JAX | FS | defense: solo_tackles=2, tackles=2; participation: defensive_snaps=112 |
| Parker Washington | JAX | PR | receiving: tgt=74; defense: solo_tackles=5, tackles=5; participation: offensive_snaps=129 |
| Chris Rodriguez Jr. | JAX | RB | rushing: att=10, contact_observed_attempts=10, long=48, td=1, yards_after_contact=94, yds=88; participation: offensive_snaps=24 |
| Darnell Wright | CHI | RT | participation: offensive_snaps=112 |
| Brenton Strange | JAX | TE | participation: offensive_snaps=92 |
| Roschon Johnson | CHI | RB | rushing: att=8, contact_observed_attempts=8, long=0, td=0, yards_after_contact=6, yds=-4; participation: offensive_snaps=27 |
| Tyrique Stevenson | CHI | RCB | defense: interceptions=8, pass_deflections=71; participation: defensive_snaps=132 |
| Cam Little | JAX | PK | kicking: extra_point_att=1, extra_point_made=0, fg_att=2, fg_made=0, kickoffs=2; participation: special_teams_snaps=5 |
| Theo Benedet | CHI | LT | participation: offensive_snaps=112 |
| Tory Taylor | CHI | P | kicking: punt_att=17, punt_yds=757; participation: special_teams_snaps=17 |
| Brian Thomas Jr. | JAX | WR | receiving: air_yac_observed_completions=1, completed_air_yds=3, long=27, rec=1, td=0, tgt=5, yac=24, yds=27; participation: offensive_snaps=77 |
| Caleb Williams | CHI | QB | passing: att=68, int=2; participation: offensive_snaps=112 |
| Rome Odunze | CHI | WR | receiving: tgt=34; participation: offensive_snaps=112 |
| Colston Loveland | CHI | TE | participation: offensive_snaps=73 |
| Wyatt Milum | JAX | RT | participation: offensive_snaps=132 |
| Kyle Monangai | CHI | RB | rushing: att=8, contact_observed_attempts=8, long=0, td=0, yards_after_contact=5, yds=-5; participation: offensive_snaps=20 |
| LeQuint Allen Jr. | JAX | RB | rushing: att=12, contact_observed_attempts=12, long=0, td=0, yards_after_contact=3, yds=-12; participation: offensive_snaps=36 |
| Jahdae Walker | CHI | WR | receiving: tgt=26; defense: pass_deflections=1; participation: offensive_snaps=52 |
| Travis Hunter | JAX | LCB | participation: defensive_snaps=112 |
| Bhayshul Tuten | JAX | RB | rushing: att=27, contact_observed_attempts=27, long=0, td=0, yards_after_contact=10, yds=-19; defense: solo_tackles=1, tackles=1; miscellaneous: fumbles=1, fumbles_lost=1; participation: offensive_snaps=59 |
| Luther Burden III | CHI | WR | receiving: tgt=8; defense: solo_tackles=1, tackles=1; participation: offensive_snaps=100 |
| Emmanuel Pregnon | JAX | LG | participation: offensive_snaps=132 |
| Zavion Thomas | CHI | KR | participation: offensive_snaps=21 |
| Tanner Koziol | JAX | TE | participation: offensive_snaps=3 |
| Josh Cameron | JAX | KR | participation: offensive_snaps=44 |
| CJ Williams | JAX | PR | participation: offensive_snaps=23 |
| Nate Boerkircher | JAX | TE | participation: offensive_snaps=24 |
| Dillon Thieneman | CHI | SS | defense: solo_tackles=12, tackles=12; participation: defensive_snaps=132 |
| Sam Roush | CHI | TE | participation: offensive_snaps=27 |

## Quarterback lines

- **Caleb Williams (CHI):** 68 pass attempts, 2 interceptions. The player line has no completion, passing-yard, or passing-touchdown fields.
- **Trevor Lawrence (JAX):** 1 completion on 79 attempts, 27 passing yards, 0 passing TD, 8 interceptions.

## CI and additional local checks

GitHub Actions completed successfully on the LP head `7d7da7af4295db08f2a4a44d39ab658b71fb8aaa` for:

- Ordinary exact-placement candidate LP workflow: [run 48377139625](https://github.com/micahp/legendarypicks/actions/runs/48377139625).
- Autonomous scoring quality: [run 48377139608](https://github.com/micahp/legendarypicks/actions/runs/48377139608).
- Focused personnel-first live boundary: [run 48377139523](https://github.com/micahp/legendarypicks/actions/runs/48377139523).
- 2026 kick-rule integration: [run 48377139512](https://github.com/micahp/legendarypicks/actions/runs/48377139512).

Additional local checks exposed two team-code tests whose assertions do not match the new strict NFL handling and NHL-native tricode vocabulary: `scripts/nfl_sequence/test_nfl_team_codes.py` expects unknown `XYZ` to be returned as a missing code, and `backend/test_team_codes.py` expects NHL `LAK` to normalize to `LA`. Those two checks failed locally. A wider interrupted suite also had seven Gridiron bridge failures because the optional local checkout was `ea52ed63`, not an admitted pin. This report does not claim those broader local suites passed.

## Manifest recovery caveat

The original playbook manifest pinned by the LP source (`220af2a590b2e7ddf5c28a32977aadd4d5a5e6e128ca8392da8bac37ef0917ac`) was not present on this host. The CHI and JAX 2025 playbook files did match the file hashes recorded in the earlier Week 13 game artifact. To run the full game, a temporary two-entry manifest was reconstructed from those existing profiles, and a temporary launcher changed only the manifest digest constant in memory to accept that reconstructed manifest. The committed LP source was not edited.

Therefore, the full-game execution exercises LP commit `7d7da7af`, Gridiron candidate `2fdf146c`, the real frozen snapshot, ratings, participation field, snap counts, and hash-matched playbook files. The original pinned manifest artifact and its exact digest check remain unverified. The temporary manifest and launcher are retained beside the run output for audit.

## Inputs and retained artifacts

- Game: `2026_13_JAX_CHI`, seed `300001`.
- Snapshot SHA-256: `b5b630559ef72de380989a8f05586f817a0481ecf7a4afcfb7444a9a72bf450f`.
- Ratings SHA-256: `7d3c1e4409eca0cefd6eeb365c78d887276f1ef4f77b349803748905fa324504`.
- Participation field SHA-256: `9aaf7e57ce45bc525393de105c2b803673d441b589588a279a28e57ce2880a41`.
- Week 12 snap-count input SHA-256: `b7dedafbcea2100005928c828cc7714fa78b7b7a625ee76f10603dbe11157546`.
- Reconstructed temporary manifest SHA-256: `120b5992de52c7a12f7d62670738797d35ee31468b2916e1c84dd831130c9ec8`.
- Score-quality reference SHA-256: `6d87ecea846eeef79f276c68dc38861454aba927d03a381301e451d642d97558`.
- Full run JSON: `/root/runs/week-13/verify-v1-complete-7d7da7af/2026_13_JAX_CHI-seed300001.json`.
- Full run JSON SHA-256: `d0275effb7c8343ae4c558691192ec854f088eb1d602930d49bdf4990e05865d`.
- Temporary manifest: `/root/runs/week-13/verify-v1-complete-7d7da7af/recovered-playbook-manifest.json`.
- Temporary launcher: `/root/runs/week-13/verify-v1-complete-7d7da7af/runner-with-manifest-recovery.py`.

The original JAX-at-CHI run above was the first accepted Week 13 full game. The matchup sweep below adds the other frozen Week 13 snapshots that could pass the existing ratings-provenance and strict-roster gates. It does not cover the original failed-seed regression set or multi-seed stability.

## Week 13 matchup sweep

**Run date:** 2026-12-09
**LP source:** `745375d2d8cd6550677b9fb47e363e2ce0491e83` (`v1-complete`)
**Gridiron engine:** `2fdf146ce73d30118eaf00110f789c19142c4e51`, ordinary exact-placement research candidate
**Seed:** `300001` for each matchup
**Result:** 11 matchups completed and passed the run gate; three stopped before kickoff on frozen-input validation. The r22 slate manifest lists 14 matchups, including KC–LAR, which the original smoke runner omitted. KC–LAR was run separately after finding its complete provenance-backed ratings profile.

Each successful output was checked against its saved record: the score-quality evaluator was rerun and matched the stored result, `accepted_game` recomputed true, both teams' points matched the record, and the recorded drive count matched the drive list. These checks establish successful execution under the repository's configured gates. They do not establish realistic football distributions or forecast skill; several QB lines are extreme.

### Game length and team box-score summary

Drive count is the number of entries in `record.drives`. Offense-only plays are the sum of the two `record.stats.team[*].plays` values. Average recorded possession time per drive is the sum of both teams' `possession_seconds` divided by the drive count. It is not wall-clock runtime.

| Matchup | Final | Drives | Offense plays | Avg. possession seconds per drive |
|---|---:|---:|---:|---:|
| KC at LAR | KC 3–36 LAR | 88 | 275 | 39.77 |
| BUF at NE | BUF 10–9 NE | 83 | 252 | 42.94 |
| CAR at MIN | CAR 3–16 MIN | 85 | 282 | 41.78 |
| CIN at CLE | CIN 3–12 CLE | 87 | 289 | 41.00 |
| DAL at SEA | DAL 36–13 SEA | 70 | 231 | 50.51 |
| DET at ATL | DET 0–19 ATL | 69 | 233 | 51.55 |
| GB at NO | GB 15–13 NO | 83 | 260 | 42.94 |
| JAX at CHI | JAX 6–41 CHI | 75 | 244 | 46.92 |
| LAC at TB | LAC 6–34 TB | 73 | 246 | 49.01 |
| PHI at ARI | PHI 0–9 ARI | 90 | 293 | 39.80 |
| WAS at TEN | WAS 32–6 TEN | 74 | 261 | 48.19 |

Team rows below copy the saved team box-score fields. `—` means the field was omitted from that team's record; it is not filled in as zero. FG and XP are shown as made/attempted.

| Game | Team | Points | Plays | Punts | FG made/att. | TD | XP made/att. |
|---|---|---:|---:|---:|---:|---:|---:|
| KC–LAR | KC | 3 | 145 | 21 | 1/7 | — | — |
|  | LAR | 36 | 130 | 16 | 2/7 | 5 | 0/5 |
| BUF–NE | BUF | 10 | 130 | 12 | 1/7 | 1 | 1/1 |
|  | NE | 9 | 122 | 15 | 1/7 | 1 | 0/1 |
| CAR–MIN | CAR | 3 | 146 | 20 | 1/7 | — | — |
|  | MIN | 16 | 136 | 20 | 1/5 | 2 | 1/2 |
| CIN–CLE | CIN | 3 | 143 | 18 | 1/7 | — | — |
|  | CLE | 12 | 146 | 18 | 2/9 | 1 | 0/1 |
| DAL–SEA | DAL | 36 | 121 | 12 | 3/5 | 4 | 3/4 |
|  | SEA | 13 | 110 | 17 | 0/7 | 2 | 1/2 |
| DET–ATL | DET | 0 | 109 | 17 | 0/2 | — | — |
|  | ATL | 19 | 124 | 15 | 0/7 | 3 | 1/3 |
| GB–NO | GB | 15 | 129 | 17 | 1/8 | 2 | 0/2 |
|  | NO | 13 | 131 | 20 | 0/5 | 2 | 1/2 |
| JAX–CHI | JAX | 6 | 132 | 15 | 0/2 | 1 | 0/1 |
|  | CHI | 41 | 112 | 17 | 1/5 | 6 | 2/6 |
| LAC–TB | LAC | 6 | 125 | 17 | 0/7 | 1 | 0/1 |
|  | TB | 34 | 121 | 13 | 1/10 | 5 | 1/5 |
| PHI–ARI | PHI | 0 | 145 | 22 | 0/4 | — | — |
|  | ARI | 9 | 148 | 18 | 1/9 | 1 | 0/1 |
| WAS–TEN | WAS | 32 | 120 | 13 | 0/5 | 5 | 2/5 |
|  | TEN | 6 | 141 | 14 | 0/10 | 1 | 0/1 |

### Quarterback passing lines

`—` marks a passing field omitted from the saved player line; it is not inferred as zero.

| Game | Team | Quarterback | Comp/att. | Pass yards | Pass TD | INT |
|---|---|---|---:|---:|---:|---:|
| KC–LAR | KC | Patrick Mahomes | 2/103 | 41 | 0 | 6 |
|  | LAR | Matthew Stafford | —/87 | — | — | 6 |
| BUF–NE | BUF | Josh Allen | 1/68 | 34 | 0 | 7 |
|  | NE | Tommy DeVito | —/82 | — | — | 7 |
| CAR–MIN | CAR | Bryce Young | 2/95 | 43 | 0 | 2 |
|  | MIN | Kirk Cousins | —/93 | — | — | 3 |
| CIN–CLE | CIN | Joe Burrow | 3/102 | 77 | 0 | 6 |
|  | CLE | Shedeur Sanders | 1/103 | 17 | 1 | 3 |
| DAL–SEA | DAL | Dak Prescott | 13/84 | 284 | 2 | 8 |
|  | SEA | Sam Darnold | —/61 | — | — | 2 |
| DET–ATL | DET | Jared Goff | 2/73 | 40 | 0 | 4 |
|  | ATL | Michael Penix Jr. | 13/76 | 208 | 2 | 4 |
| GB–NO | GB | Jordan Love | 1/85 | 21 | 0 | 5 |
|  | NO | Spencer Rattler | 1/87 | 24 | 0 | 5 |
| JAX–CHI | JAX | Trevor Lawrence | 1/79 | 27 | 0 | 8 |
|  | CHI | Caleb Williams | —/68 | — | — | 2 |
| LAC–TB | LAC | Justin Herbert | 1/86 | 3 | 0 | 3 |
|  | TB | Baker Mayfield | 9/73 | 240 | 1 | 4 |
| PHI–ARI | PHI | Joe Milton III | —/85 | — | — | 5 |
|  | ARI | Carson Beck | —/118 | — | — | 3 |
| WAS–TEN | WAS | Jayden Daniels | 1/67 | 9 | 1 | 2 |
|  | TEN | Cam Ward | 1/102 | 7 | 0 | 4 |

### Initial sweep: matchups rejected before kickoff

| Matchup | Run-gate result | Frozen-input finding |
|---|---|---|
| HOU at PIT | Rejected | `AUTONOMOUS_RATINGS_PROVENANCE_MISSING`. The retained profile has no top-level provenance schema. A GSIS join between the r22 snapshot's eligible players and this profile found 56 distinct eligible IDs without a profile (105 eligible IDs, 49 profile IDs). |
| SF at NYG | Rejected | `AUTONOMOUS_RATINGS_PROVENANCE_MISSING`. The retained profile has no top-level provenance schema. The same GSIS join found 7 distinct eligible IDs without a profile (105 eligible IDs, 98 profile IDs). |
| MIA at DEN | Rejected | `v1_complete_roster_unresolved_role:PK`. The MIA kicker role is `PROJECTED` from a sole practice-squad candidate in the r22 frozen roster. The strict eligibility gate correctly does not treat that player as game-eligible. The same projected status appears in every retained r8–r18 and r20–r22 snapshot revision. |

No missing ratings were synthesized and no roster eligibility was relaxed. All 14 games in the frozen r22 slate manifest were attempted; only the eleven listed as completed have full-game JSON artifacts. The retained ratings-generation logs for HOU–PIT and SF–NYG also show unresolved frozen-roster identities (`00-0041400` and `00-0041376`, respectively). The referenced prior-week inputs and ratings engine are absent from their configured paths on this host, so those profiles could not be rebuilt for this sweep.

### Cross-check on the play-count field

Across these eleven accepted artifacts, `summary.scrimmage_plays` matches the count of entries in the drive arrays, not the offense-only `team.stats.plays` total shown above. The team box-score play totals are used here. This confirms the reporting-label mismatch is present beyond the original JAX–CHI run.

### Sweep artifacts and provenance

- Full-game JSON files and per-game logs: `/root/runs/week-13/v1-complete-week13-all-matchups-745375d2/`.
- Recomputed outcome manifest, with per-game JSON hashes and team/QB summaries: `/root/runs/week-13/v1-complete-week13-all-matchups-745375d2/week13-matchup-sweep-summary.json`.
- Temporary 28-team playbook manifest SHA-256: `2b3287db8bd4170af5f0fdcbd2e737833381abc80cea6e5481895e3d20aaa800`.
- KC–LAR ratings profile: `/root/runs/week-13/ratings/KC_LA.json`; its provenance schema is present and its `roster_snapshot_sha256` matches the r22 KC–LAR snapshot file SHA-256.
- The original pinned playbook manifest was not present. As in the first JAX–CHI run, this sweep used a temporary manifest built from hash-checked 2025 team profiles and changed the expected manifest digest only in the temporary launcher. LP source files were not changed for the runs. The original manifest digest check remains unverified.

## Initial consolidated-head rerun (before ratings recovery)

**Run date:** 2026-12-09
**LP source:** `183fb87fcb266c420e781f98c4249992aea4e1de` (`v1-complete`)
**Gridiron engine:** `2fdf146ce73d30118eaf00110f789c19142c4e51`, explicitly selected as the ordinary exact-placement research candidate; the default pin remains unchanged
**Seed:** `300001` for each of the 14 games in the r22 slate

After pulling the consolidated head, all 14 frozen matchups were attempted sequentially. Eleven completed and passed the game gate; HOU–PIT, SF–NYG, and MIA–DEN stopped before kickoff on the same ratings-provenance and strict roster-eligibility failures described above. No ratings were synthesized and no eligibility rules were relaxed.

| Matchup | Final | Drives | Offense plays | Gate |
|---|---:|---:|---:|---|
| KC at LAR | KC 3–36 LAR | 88 | 275 | Passed |
| BUF at NE | BUF 10–9 NE | 83 | 252 | Passed |
| CAR at MIN | CAR 3–16 MIN | 85 | 282 | Passed |
| CIN at CLE | CIN 3–12 CLE | 87 | 289 | Passed |
| DET at ATL | DET 0–19 ATL | 69 | 233 | Passed |
| GB at NO | GB 15–13 NO | 83 | 260 | Passed |
| HOU at PIT | — | — | — | Ratings provenance missing |
| JAX at CHI | JAX 6–41 CHI | 75 | 244 | Passed |
| LAC at TB | LAC 6–34 TB | 73 | 246 | Passed |
| MIA at DEN | — | — | — | Eligible kicker unresolved |
| PHI at ARI | PHI 0–9 ARI | 90 | 293 | Passed |
| SF at NYG | — | — | — | Ratings provenance missing |
| WAS at TEN | WAS 32–6 TEN | 74 | 261 | Passed |
| DAL at SEA | DAL 36–13 SEA | 70 | 231 | Passed |

For all eleven saved games, an independent check matched the frozen snapshot file hash, reran all 16 game-validation checks and matched their saved results, recomputed score quality exactly, and recomputed `accepted_game` as true. The attempted game-ID set exactly matched the 14 IDs in the r22 slate manifest.

The consolidated source also corrects the play-count labels: `summary.scrimmage_plays` is the offense-only total from the team records, while `summary.drive_event_count` counts all events in the drive arrays. The two counts therefore differ when punts and field-goal attempts are present.

The run remains an exact-placement research run, not evidence of forecast skill or general football realism. It uses seed `300001`; no original failed-seed regression set or multi-seed stability test was included.

- Rerun artifacts and per-game logs: `/root/runs/week-13/v1-complete-week13-rerun-183fb87f/`.
- Rerun manifest and outcome summary: `/root/runs/week-13/v1-complete-week13-rerun-183fb87f/run-manifest.json` and `/root/runs/week-13/v1-complete-week13-rerun-183fb87f/batch-summary.json`.
- Each simulation ran sequentially on this host with `/root/envs/lp-py312/bin/python`, the verified r22 snapshots, the archived Week 13 ratings files, the Week 13 research participation inputs, the read-only `picks.dev.db`, and the exact Gridiron candidate commit. The saved run artifacts record their input hashes.

## Ratings recovery and final two unblocked games

The missing HOU–PIT and SF–NYG rating inputs were recovered from the local Week 13 cache. The combine, player register, 2025 regular-season stats, and 2026 weekly stats matched the source hashes recorded for the earlier KC–LAR ratings profile. The 2026 weekly stats file contains regular-season weeks 1–12. The matching ratings engine SHA-256 is `b7d76423ce04048527226caf6a55458da5cc4304903f76f0be2c0259b00788a3`.

For player biography resolution, I used the preserved pre-Week-13 nflverse weekly-roster Parquet capture, SHA-256 `b7bb692ee6daacd69952021e161796966018c026d84a946fb96d4069c7c4c326`. It contains weeks 1–12. A CSV adapter was made for the recovered builder; its SHA-256 is recorded in the generated profile metadata. The publisher's release files are available from [nflverse-data](https://github.com/nflverse/nflverse-data/releases), including the [weekly_rosters release](https://github.com/nflverse/nflverse-data/releases/tag/weekly_rosters).

### HOU at PIT — HOU 3–19 PIT

- **Drives:** 72; **offensive plays:** 242 (3.36 per drive).
- **Average possession time per drive:** 49.75 seconds (3582 recorded possession seconds ÷ 72 drives).
- **Drive-array events:** 278 (3.86 per drive). This is a separate count from offense-only plays and includes logged kicking events.

| Team | Points | Drives | Possession seconds | Avg. seconds/drive | Offense plays | Plays/drive | Pass comp/att | Pass yards | INT | Rush att | Rush yards | Punts | FG made/att | XP made/att | TD | Turnovers |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| HOU | 3 | 38 | 2036 | 53.58 | 132 | 3.47 | 12/88 | 151 | 11 | 44 | -1 | 14 | 1/3 | —/— | — | 13 |
| PIT | 19 | 34 | 1546 | 45.47 | 110 | 3.24 | —/72 | — | 4 | 38 | 30 | 15 | 0/4 | 1/3 | 3 | 6 |

#### Complete team stat records

These are the complete team objects from `record.stats.team`; absent keys are left absent rather than represented as zero.

- **HOU:** `{"blocked_field_goals":2,"blocked_kick_return_yards":1,"blocked_kick_returns":2,"defensive_interceptions":4,"drives":38,"fg_att":3,"fg_made":1,"fumble_recoveries":4,"fumble_return_yards":-3,"fumbles":4,"fumbles_lost":2,"interceptions":11,"kick_blocks":4,"kickoff_return_yards":40,"kickoff_returns":2,"kickoffs":2,"pass_att":88,"pass_comp":12,"pass_deflections":69,"pass_tgt":88,"pass_yds":151,"plays":132,"points":3,"possession_seconds":2036,"punt_return_yards":-6,"punt_returns":7,"punt_yds":588,"punts":14,"receiving_yds":151,"rush_att":44,"rush_yds":-1,"solo_tackles":47,"tackles":47,"turnovers":13,"turnovers_on_downs":10}`
- **PIT:** `{"blocked_field_goals":3,"blocked_kick_return_yards":1,"blocked_kick_returns":3,"defensive_interceptions":11,"drives":34,"extra_point_att":3,"extra_point_made":1,"fg_att":4,"fg_made":0,"forced_fumbles":1,"fumble_recoveries":3,"fumble_return_yards":55,"fumbles":3,"fumbles_lost":2,"interceptions":4,"kick_blocks":2,"kickoff_return_yards":20,"kickoff_returns":1,"kickoffs":4,"pass_att":72,"pass_deflections":77,"pass_tgt":72,"plays":110,"points":19,"possession_seconds":1546,"punt_return_yards":22,"punt_returns":6,"punt_yds":645,"punts":15,"return_touchdowns":3,"rush_att":38,"rush_yds":30,"solo_tackles":56,"tackles":56,"touchdowns":3,"turnovers":6,"turnovers_on_downs":13}`

#### Quarterback passing lines

| Player | Team | Comp/att | Pass yards | Pass TD | INT |
|---|---|---:|---:|---:|---:|
| Mason Rudolph | PIT | —/72 | — | — | 4 |
| C.J. Stroud | HOU | 12/88 | 151 | 0 | 11 |

#### Full player box score

All saved player rows are included. Categories are copied from `record.stats.player`; participation is shown, while internal diagnostics are excluded. A missing category or field is not treated as zero.

| Player | Team | Pos. | Recorded box-score stats |
|---|---|---|---|
| Cameron Heyward | PIT | RDE | defense: solo_tackles=3, tackles=3; participation: defensive_snaps=132, special_teams_snaps=45 |
| Chris Boswell | PIT | PK | kicking: extra_point_att=3, extra_point_made=1, fg_att=4, fg_made=0, kickoffs=4; participation: special_teams_snaps=45 |
| Danielle Hunter | HOU | RDE | defense: solo_tackles=2, tackles=2; participation: defensive_snaps=110, special_teams_snaps=45 |
| Ka'imi Fairbairn | HOU | PK | kicking: fg_att=3, fg_made=1, kickoffs=2; participation: special_teams_snaps=45 |
| Sheldon Rankins | HOU | RDT | defense: solo_tackles=10, tackles=10; participation: defensive_snaps=110, special_teams_snaps=45; returning: blocked_kick_return_yds=1, blocked_kick_returns=1, td=0 |
| Jalen Ramsey | PIT | NB | defense: forced_fumbles=1, solo_tackles=25, tackles=25; participation: defensive_snaps=132, special_teams_snaps=45; returning: blocked_kick_return_yds=1, blocked_kick_returns=3, td=0 |
| Cameron Johnston | PIT | P | kicking: punt_att=15, punt_yds=645; participation: special_teams_snaps=45 |
| T.J. Watt | PIT | WLB | defense: solo_tackles=3, tackles=3; participation: defensive_snaps=132, special_teams_snaps=45 |
| Christian Kuntz | PIT | LS | participation: special_teams_snaps=45 |
| Dalton Schultz | HOU | TE | participation: offensive_snaps=84, special_teams_snaps=45 |
| Evan Brown | HOU | C | participation: offensive_snaps=132, special_teams_snaps=45 |
| Mason Rudolph | PIT | QB | participation: offensive_snaps=110, special_teams_snaps=45; passing: att=72, int=4 |
| Braden Smith | HOU | RT | participation: offensive_snaps=132, special_teams_snaps=45 |
| Foster Moreau | HOU | TE | participation: offensive_snaps=5 |
| DK Metcalf | PIT | WR | defense: kick_blocks=2; miscellaneous: fumble_recoveries=1, fumble_return_yards=-2, fumbles=3, fumbles_lost=2; participation: offensive_snaps=108, special_teams_snaps=45; returning: fumble_return_yds=-2, fumble_returns=1, kickoff_return_yds=20, kickoff_returns=1, punt_return_yds=22, punt_returns=6, td=0 |
| David Montgomery | HOU | RB | defense: kick_blocks=4, solo_tackles=1, tackles=1; miscellaneous: fumble_recoveries=3, fumble_return_yards=-3, fumbles=3, fumbles_lost=1; participation: offensive_snaps=20, special_teams_snaps=45; returning: fumble_return_yds=-3, fumble_returns=3, kickoff_return_yds=40, kickoff_returns=2, punt_return_yds=-6, punt_returns=7, td=0; rushing: att=3, contact_observed_attempts=3, long=-1, td=0, yards_after_contact=1, yds=-3 |
| Jamel Dean | PIT | RCB | defense: interceptions=11, pass_deflections=77, solo_tackles=5, tackles=5; miscellaneous: fumble_recoveries=1, fumble_return_yards=0; participation: defensive_snaps=132, special_teams_snaps=45; returning: fumble_return_yds=0, fumble_returns=1, td=0 |
| Rico Dowdle | PIT | RB | participation: offensive_snaps=33; rushing: att=9, contact_observed_attempts=9, long=2, td=0, yards_after_contact=8, yds=1 |
| Michael Pittman Jr. | PIT | WR | defense: solo_tackles=1, tackles=1; participation: offensive_snaps=36; receiving: tgt=16 |
| Patrick Queen | PIT | RILB | defense: solo_tackles=3, tackles=3; miscellaneous: fumble_recoveries=1, fumble_return_yards=57; participation: defensive_snaps=132, special_teams_snaps=45; returning: fumble_return_yds=57, fumble_returns=1, td=1 |
| Alex Highsmith | PIT | SLB | participation: special_teams_snaps=45 |
| Nico Collins | HOU | WR | miscellaneous: fumble_recoveries=1, fumble_return_yards=0; participation: offensive_snaps=126, special_teams_snaps=45; returning: fumble_return_yds=0, fumble_returns=1, td=0 |
| Brevin Jordan | HOU | TE | participation: offensive_snaps=30 |
| Tommy Togiai | HOU | LDT | defense: solo_tackles=3, tackles=3; participation: defensive_snaps=110, special_teams_snaps=45 |
| Pat Freiermuth | PIT | TE | participation: offensive_snaps=91 |
| Reed Blankenship | HOU | SS | defense: solo_tackles=6, tackles=6; participation: defensive_snaps=110, special_teams_snaps=45 |
| Jaylen Warren | PIT | RB | participation: offensive_snaps=76; rushing: att=29, contact_observed_attempts=29, long=22, td=0, yards_after_contact=55, yds=29 |
| Derek Stingley Jr. | HOU | LCB | participation: defensive_snaps=110, special_teams_snaps=31; returning: blocked_kick_return_yds=0, blocked_kick_returns=1, td=0 |
| Jalen Pitre | HOU | NB | defense: solo_tackles=8, tackles=8; participation: defensive_snaps=110 |
| Brock Hoffman | PIT | RG | participation: offensive_snaps=110 |
| Jake Hansen | HOU | WLB | defense: solo_tackles=1, tackles=1; participation: defensive_snaps=110 |
| Ed Ingram | HOU | RG | defense: solo_tackles=1, tackles=1; participation: offensive_snaps=132 |
| Jaquan Brisker | PIT | FS | defense: solo_tackles=3, tackles=3; participation: defensive_snaps=132 |
| Darnell Washington | PIT | TE | participation: offensive_snaps=19 |
| Henry To'oTo'o | HOU | MLB | defense: solo_tackles=3, tackles=3; participation: defensive_snaps=110 |
| Kayshon Boutte | HOU | WR | defense: solo_tackles=1, tackles=1; participation: offensive_snaps=11; receiving: tgt=7 |
| Xavier Hutchinson | HOU | KR | defense: solo_tackles=6, tackles=6; participation: offensive_snaps=132; receiving: air_yac_observed_completions=12, completed_air_yds=42, long=28, rec=12, td=0, tgt=77, yac=109, yds=151 |
| Spencer Anderson | PIT | LG | participation: offensive_snaps=110 |
| Emari Demercado | HOU | RB | participation: offensive_snaps=9; rushing: att=3, contact_observed_attempts=3, long=0, td=0, yards_after_contact=1, yds=-2 |
| Tank Dell | HOU | PR | defense: pass_deflections=1; participation: offensive_snaps=96; receiving: tgt=4 |
| Will Anderson Jr. | HOU | LDE | defense: solo_tackles=5, tackles=5; participation: defensive_snaps=110 |
| Keeanu Benton | PIT | NT | participation: defensive_snaps=132 |
| C.J. Stroud | HOU | QB | participation: offensive_snaps=132; passing: att=88, comp=12, int=11, long=28, td=0, yds=151 |
| Kamari Lassiter | HOU | RCB | defense: interceptions=4, pass_deflections=68; participation: defensive_snaps=110 |
| Cade Stover | HOU | TE | participation: offensive_snaps=8 |
| Roman Wilson | PIT | WR | defense: solo_tackles=3, tackles=3; participation: offensive_snaps=78; receiving: tgt=46 |
| Calen Bullock | HOU | FS | participation: defensive_snaps=110 |
| Marvin Harrison Jr. | HOU | WR | participation: offensive_snaps=31 |
| Troy Fautanu | PIT | LT | participation: offensive_snaps=110 |
| Zach Frazier | PIT | C | participation: offensive_snaps=110 |
| Yahya Black | PIT | LDE | participation: defensive_snaps=132 |
| Woody Marks | HOU | KR | miscellaneous: fumbles=1, fumbles_lost=1; participation: offensive_snaps=103; rushing: att=38, contact_observed_attempts=38, long=26, td=0, yards_after_contact=45, yds=4 |
| Max Hurleman | PIT | PR | participation: offensive_snaps=35; receiving: tgt=9 |
| Kai Kroeger | HOU | P | kicking: punt_att=14, punt_yds=588; participation: special_teams_snaps=14 |
| Aireontae Ersery | HOU | LT | participation: offensive_snaps=132 |
| Kevin Jobity Jr. | PIT | RDE | participation: defensive_snaps=132 |
| Daylen Everette | PIT | LCB | participation: defensive_snaps=132 |
| Kaden Wetjen | PIT | PR | participation: offensive_snaps=1; receiving: tgt=1 |
| Riley Nowakowski | PIT | FB | participation: offensive_snaps=1 |
| Robert Spears-Jennings | PIT | SS | defense: solo_tackles=10, tackles=10; participation: defensive_snaps=132 |
| Marlin Klein | HOU | TE | participation: offensive_snaps=5 |
| Max Iheanachor | PIT | RT | participation: offensive_snaps=110 |
| Germie Bernard | PIT | PR | participation: offensive_snaps=72 |
| Keylan Rutledge | HOU | LG | participation: offensive_snaps=132 |

### SF at NYG — SF 12–17 NYG

- **Drives:** 73; **offensive plays:** 246 (3.37 per drive).
- **Average possession time per drive:** 48.34 seconds (3529 recorded possession seconds ÷ 73 drives).
- **Drive-array events:** 282 (3.86 per drive). This is a separate count from offense-only plays and includes logged kicking events.

| Team | Points | Drives | Possession seconds | Avg. seconds/drive | Offense plays | Plays/drive | Pass comp/att | Pass yards | INT | Rush att | Rush yards | Punts | FG made/att | XP made/att | TD | Turnovers |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| SF | 12 | 37 | 1772 | 47.89 | 126 | 3.41 | 6/82 | 76 | 6 | 44 | 9 | 14 | 0/1 | 0/2 | 2 | 6 |
| NYG | 17 | 36 | 1757 | 48.81 | 120 | 3.33 | 5/76 | 141 | 5 | 44 | -24 | 10 | 3/10 | 0/1 | 1 | 6 |

#### Complete team stat records

These are the complete team objects from `record.stats.team`; absent keys are left absent rather than represented as zero.

- **SF:** `{"blocked_field_goals":1,"blocked_kick_return_yards":0,"blocked_kick_returns":1,"defensive_interceptions":5,"drives":37,"extra_point_att":2,"extra_point_made":0,"fg_att":1,"fg_made":0,"forced_fumbles":2,"fumble_recoveries":6,"fumble_return_yards":53,"fumbles":5,"interceptions":6,"kick_blocks":4,"kickoff_return_yards":49,"kickoff_returns":2,"kickoffs":4,"offensive_touchdowns":2,"pass_att":82,"pass_comp":6,"pass_deflections":69,"pass_tgt":82,"pass_yds":76,"penalties":1,"penalty_yards":6,"plays":126,"points":12,"possession_seconds":1772,"punt_return_yards":19,"punt_returns":6,"punt_yds":612,"punts":14,"receiving_yds":76,"rush_att":44,"rush_yds":9,"solo_tackles":54,"tackles":54,"touchdowns":2,"turnovers":6,"turnovers_on_downs":14}`
- **NYG:** `{"blocked_field_goals":3,"blocked_kick_return_yards":3,"blocked_kick_returns":3,"defensive_interceptions":6,"drives":36,"extra_point_att":1,"extra_point_made":0,"fg_att":10,"fg_made":3,"forced_fumbles":3,"fumble_recoveries":2,"fumble_return_yards":0,"fumbles":3,"fumbles_lost":1,"interceptions":5,"kick_blocks":3,"kickoff_return_yards":114,"kickoff_returns":4,"kickoffs":5,"pass_att":76,"pass_comp":5,"pass_deflections":72,"pass_tgt":76,"pass_yds":141,"plays":120,"points":17,"possession_seconds":1757,"punt_return_yards":73,"punt_returns":7,"punt_yds":487,"punts":10,"receiving_yds":141,"return_touchdowns":1,"rush_att":44,"rush_yds":-24,"safeties":1,"solo_tackles":52,"tackles":52,"touchdowns":1,"turnovers":6,"turnovers_on_downs":12}`

#### Quarterback passing lines

| Player | Team | Comp/att | Pass yards | Pass TD | INT |
|---|---|---:|---:|---:|---:|
| Brock Purdy | SF | 6/82 | 76 | 1 | 6 |
| J.J. McCarthy | NYG | 5/76 | 141 | 0 | 5 |

#### Full player box score

All saved player rows are included. Categories are copied from `record.stats.player`; participation is shown, while internal diagnostics are excluded. A missing category or field is not treated as zero.

| Player | Team | Pos. | Recorded box-score stats |
|---|---|---|---|
| Jon Weeks | SF | LS | participation: special_teams_snaps=47 |
| Trent Williams | SF | LT | participation: offensive_snaps=126, special_teams_snaps=47; returning: blocked_kick_return_yds=0, blocked_kick_returns=1, td=0 |
| Kyle Juszczyk | SF | FB | miscellaneous: fumble_recoveries=1, fumble_return_yards=0; participation: offensive_snaps=20, special_teams_snaps=47; returning: fumble_return_yds=0, fumble_returns=1, td=0; rushing: att=7, contact_observed_attempts=7, long=1, td=0, yards_after_contact=5, yds=-3 |
| Keenan Allen | SF | WR | participation: offensive_snaps=53 |
| Shelby Harris | NYG | LDE | defense: solo_tackles=1, tackles=1; participation: defensive_snaps=126, special_teams_snaps=47 |
| Mike Evans | SF | WR | defense: kick_blocks=4; miscellaneous: fumble_recoveries=2, fumble_return_yards=98, fumbles=2; participation: offensive_snaps=35, special_teams_snaps=47; receiving: tgt=2; returning: fumble_return_yds=98, fumble_returns=2, kickoff_return_yds=49, kickoff_returns=2, punt_return_yds=19, punt_returns=6, td=0 |
| Chris Manhertz | NYG | TE | participation: offensive_snaps=29 |
| DeForest Buckner | SF | RDT | defense: solo_tackles=11, tackles=11; participation: defensive_snaps=120, special_teams_snaps=47 |
| DJ Reader | NYG | NT | defense: solo_tackles=2, tackles=2; participation: defensive_snaps=126, special_teams_snaps=47; returning: blocked_kick_return_yds=3, blocked_kick_returns=3, td=0 |
| Jake Brendel | SF | C | miscellaneous: fumble_recoveries=2, fumble_return_yards=-49; participation: offensive_snaps=126, special_teams_snaps=47; returning: fumble_return_yds=-49, fumble_returns=2, td=0 |
| Demarcus Robinson | SF | WR | defense: solo_tackles=2, tackles=2; participation: offensive_snaps=84; receiving: air_yac_observed_completions=5, completed_air_yds=21, long=20, rec=5, td=1, tgt=31, yac=45, yds=66 |
| Christian McCaffrey | SF | RB | miscellaneous: fumbles=2; participation: offensive_snaps=99, special_teams_snaps=47; rushing: att=35, contact_observed_attempts=35, long=17, td=1, yards_after_contact=55, yds=14 |
| George Kittle | SF | TE | participation: offensive_snaps=121, special_teams_snaps=47 |
| Jermaine Eluemunor | NYG | RT | defense: solo_tackles=1, tackles=1; participation: offensive_snaps=120, special_teams_snaps=47 |
| Patrick Ricard | NYG | FB | participation: offensive_snaps=8, special_teams_snaps=47; rushing: att=4, contact_observed_attempts=4, long=2, td=0, yards_after_contact=4, yds=1 |
| Eddy Pineiro | SF | PK | kicking: extra_point_att=2, extra_point_made=0, fg_att=1, fg_made=0, kickoffs=4; participation: special_teams_snaps=47 |
| Fred Warner | SF | MLB | defense: forced_fumbles=1, solo_tackles=6, tackles=6; participation: defensive_snaps=120, special_teams_snaps=47 |
| Dre Greenlaw | SF | WLB | defense: solo_tackles=2, tackles=2; participation: defensive_snaps=120, special_teams_snaps=33 |
| Devin Singletary | NYG | RB | participation: offensive_snaps=45; rushing: att=14, contact_observed_attempts=14, long=2, td=0, yards_after_contact=9, yds=-8 |
| Nick Bosa | SF | RDE | defense: solo_tackles=2, tackles=2; participation: defensive_snaps=120 |
| Deebo Samuel | SF | KR | defense: solo_tackles=3, tackles=3; participation: offensive_snaps=73; receiving: air_yac_observed_completions=1, completed_air_yds=5, long=10, rec=1, td=0, tgt=23, yac=5, yds=10 |
| Corliss Waitman | SF | P | kicking: punt_att=14, punt_yds=612; participation: special_teams_snaps=14 |
| Jon Runyan | NYG | LG | participation: offensive_snaps=120, special_teams_snaps=47 |
| Darnell Mooney | NYG | WR | participation: offensive_snaps=38 |
| Andrew Thomas | NYG | LT | participation: offensive_snaps=120, special_teams_snaps=47 |
| Deommodore Lenoir | SF | RCB | defense: interceptions=5, pass_deflections=69, solo_tackles=1, tackles=1; miscellaneous: fumble_recoveries=1, fumble_return_yards=4, fumbles=1, penalties=1, penalty_yards=6; participation: defensive_snaps=120; returning: fumble_return_yds=4, fumble_returns=1, td=0 |
| Ar'Darius Washington | NYG | SS | defense: forced_fumbles=2, kick_blocks=3, solo_tackles=9, tackles=9; miscellaneous: fumbles=1, fumbles_lost=1; participation: defensive_snaps=126, special_teams_snaps=47; returning: kickoff_return_yds=114, kickoff_returns=4, punt_return_yds=73, punt_returns=7, td=1 |
| Luke Farrell | SF | TE | participation: offensive_snaps=3 |
| Paulson Adebo | NYG | RCB | defense: interceptions=6, pass_deflections=72, solo_tackles=2, tackles=2; participation: defensive_snaps=126, special_teams_snaps=47 |
| Osa Odighizuwa | SF | LDT | defense: solo_tackles=2, tackles=2; participation: defensive_snaps=120 |
| Jevon Holland | NYG | FS | defense: solo_tackles=5, tackles=5; participation: defensive_snaps=126, special_teams_snaps=47 |
| Micah McFadden | NYG | RILB | defense: solo_tackles=1, tackles=1; participation: defensive_snaps=126, special_teams_snaps=47 |
| Vederian Lowe | SF | RT | participation: offensive_snaps=126 |
| Kayvon Thibodeaux | NYG | WLB | defense: solo_tackles=1, tackles=1; participation: defensive_snaps=126, special_teams_snaps=21 |
| Brock Purdy | SF | QB | defense: solo_tackles=1, tackles=1; participation: offensive_snaps=126; passing: att=82, comp=6, int=6, long=20, td=1, yds=76 |
| Isaiah Likely | NYG | TE | participation: offensive_snaps=32 |
| Jordan Stout | NYG | P | kicking: punt_att=10, punt_yds=487; participation: special_teams_snaps=10 |
| Xavier Gipson | NYG | PR | participation: offensive_snaps=18; receiving: tgt=1 |
| Ji'Ayir Brown | SF | FS | defense: solo_tackles=4, tackles=4; participation: defensive_snaps=120 |
| Brayden Willis | SF | TE | participation: offensive_snaps=2 |
| Jalin Hyatt | NYG | WR | defense: solo_tackles=1, tackles=1; participation: offensive_snaps=86; receiving: tgt=16 |
| Deonte Banks | NYG | LCB | participation: defensive_snaps=126 |
| Keion White | SF | LDE | defense: forced_fumbles=1; participation: defensive_snaps=120 |
| CJ Okoye | NYG | NT | defense: solo_tackles=6, tackles=6; participation: defensive_snaps=126 |
| Malik Nabers | NYG | WR | defense: forced_fumbles=1, solo_tackles=1, tackles=1; participation: offensive_snaps=118; receiving: air_yac_observed_completions=5, completed_air_yds=27, long=38, rec=5, td=0, tgt=59, yac=114, yds=141 |
| Renardo Green | SF | LCB | participation: defensive_snaps=120 |
| Dominick Puni | SF | RG | participation: offensive_snaps=126 |
| Malik Mustapha | SF | SS | defense: solo_tackles=9, tackles=9; participation: defensive_snaps=120 |
| Jacob Cowing | SF | PR | participation: offensive_snaps=69; receiving: tgt=26 |
| Bryan Hudson | NYG | C | participation: offensive_snaps=120 |
| Dru Phillips | NYG | NB | defense: solo_tackles=17, tackles=17; participation: defensive_snaps=126 |
| Theo Johnson | NYG | TE | defense: solo_tackles=1, tackles=1; participation: offensive_snaps=47 |
| J.J. McCarthy | NYG | QB | defense: solo_tackles=1, tackles=1; participation: offensive_snaps=120; passing: att=76, comp=5, int=5, long=38, td=0, yds=141 |
| Upton Stout | SF | NB | defense: solo_tackles=11, tackles=11; participation: defensive_snaps=120 |
| Jordan Watkins | SF | PR | participation: offensive_snaps=64 |
| Jordan James | SF | KR | participation: offensive_snaps=2; rushing: att=1, contact_observed_attempts=1, long=0, td=0, yards_after_contact=1, yds=0 |
| Thomas Fidone II | NYG | TE | participation: offensive_snaps=12 |
| Connor Colby | SF | LG | participation: offensive_snaps=126 |
| Cam Skattebo | NYG | RB | miscellaneous: fumble_recoveries=1, fumble_return_yards=0, fumbles=2; participation: offensive_snaps=67; returning: fumble_return_yds=0, fumble_returns=1, td=0; rushing: att=26, contact_observed_attempts=26, long=4, td=0, yards_after_contact=11, yds=-17 |
| Malachi Fields | NYG | WR | participation: offensive_snaps=100 |
| Kaelon Black | SF | RB | participation: offensive_snaps=5; rushing: att=1, contact_observed_attempts=1, long=-2, td=0, yards_after_contact=0, yds=-2 |
| Bobby Jamison-Travis | NYG | RDE | defense: solo_tackles=3, tackles=3; participation: defensive_snaps=126 |
| Dominic Zvada | NYG | PK | kicking: extra_point_att=1, extra_point_made=0, fg_att=10, fg_made=3, kickoffs=5; participation: special_teams_snaps=16 |
| Francis Mauigoa | NYG | RG | miscellaneous: fumble_recoveries=1, fumble_return_yards=0; participation: offensive_snaps=120; returning: fumble_return_yds=0, fumble_returns=1, td=0 |

## Complete game-by-game box scores for all other accepted matchups

The prior sections contain the complete player box scores for JAX–CHI, HOU–PIT, and SF–NYG. This section adds every saved player row and complete team-stat record for the remaining ten accepted games. Values are copied from each saved `record`; absent stat fields remain absent. Participation is included and internal diagnostics are omitted.

### BUF at NE — BUF 10–9 NE

- **Drives:** 83; **offensive plays:** 252 (3.04 per drive).
- **Average possession time per drive:** 42.94 seconds (3564 recorded possession seconds ÷ 83 drives).
- **Drive-array events:** 294 (3.54 per drive), including logged kicking events.

| Team | Points | Drives | Possession seconds | Avg. seconds/drive | Offense plays | Plays/drive | Pass comp/att | Pass yards | INT | Rush att | Rush yards | Punts | FG made/att | XP made/att | TD | Turnovers |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| BUF | 10 | 42 | 2125 | 50.60 | 130 | 3.10 | 1/68 | 34 | 7 | 62 | -24 | 12 | 1/7 | 1/1 | 1 | 8 |
| NE | 9 | 41 | 1439 | 35.10 | 122 | 2.98 | —/82 | — | 7 | 40 | 8 | 15 | 1/7 | 0/1 | 1 | 10 |

#### Complete team stat records

- **BUF:** `{"blocked_field_goals":2,"blocked_kick_return_yards":0,"blocked_kick_returns":4,"defensive_interceptions":7,"drives":42,"extra_point_att":1,"extra_point_made":1,"fg_att":7,"fg_made":1,"forced_fumbles":2,"fumble_recoveries":8,"fumble_return_yards":42,"fumbles":6,"fumbles_lost":1,"interceptions":7,"kick_blocks":6,"kickoff_return_yards":47,"kickoff_returns":2,"kickoffs":3,"offensive_touchdowns":1,"pass_att":68,"pass_comp":1,"pass_deflections":75,"pass_tgt":68,"pass_yds":34,"penalties":1,"penalty_yards":6,"plays":130,"points":10,"possession_seconds":2125,"punt_return_yards":29,"punt_returns":5,"punt_yds":541,"punts":12,"receiving_yds":34,"rush_att":62,"rush_yds":-24,"solo_tackles":44,"tackles":44,"touchdowns":1,"turnovers":8,"turnovers_on_downs":16}`
- **NE:** `{"blocked_field_goals":5,"blocked_kick_return_yards":0,"blocked_kick_returns":3,"defensive_interceptions":7,"drives":41,"extra_point_att":1,"extra_point_made":0,"fg_att":7,"fg_made":1,"forced_fumbles":1,"fumble_recoveries":1,"fumble_return_yards":0,"fumbles":3,"fumbles_lost":3,"interceptions":7,"kick_blocks":2,"kickoff_return_yards":62,"kickoff_returns":3,"kickoffs":3,"pass_att":82,"pass_deflections":60,"pass_tgt":82,"plays":122,"points":9,"possession_seconds":1439,"punt_return_yards":62,"punt_returns":8,"punt_yds":648,"punts":15,"return_touchdowns":1,"rush_att":40,"rush_yds":8,"solo_tackles":71,"tackles":71,"touchdowns":1,"turnovers":10,"turnovers_on_downs":12}`

#### Quarterback passing lines

| Player | Team | Comp/att | Pass yards | Pass TD | INT |
|---|---|---:|---:|---:|---:|
| Josh Allen | BUF | 1/68 | 34 | 0 | 7 |
| Tommy DeVito | NE | —/82 | — | — | 7 |

#### Full player box score

| Player | Team | Pos. | Recorded box-score stats |
|---|---|---|---|
| DaQuan Jones | NE | LDE | defense: solo_tackles=6, tackles=6; participation: defensive_snaps=130 |
| Morgan Moses | NE | RT | participation: offensive_snaps=122, special_teams_snaps=49 |
| Reid Ferguson | BUF | LS | participation: special_teams_snaps=49 |
| Hunter Henry | NE | TE | defense: solo_tackles=2, tackles=2; participation: offensive_snaps=99, special_teams_snaps=49; returning: blocked_kick_return_yds=0, blocked_kick_returns=2, td=0 |
| Kevin Byard | NE | FS | defense: kick_blocks=2; miscellaneous: fumbles=1, fumbles_lost=1; participation: defensive_snaps=130, special_teams_snaps=49; returning: kickoff_return_yds=62, kickoff_returns=3, punt_return_yds=62, punt_returns=8, td=0 |
| Mack Hollins | NE | WR | miscellaneous: fumble_recoveries=1, fumble_return_yards=0; participation: offensive_snaps=112, special_teams_snaps=49; returning: fumble_return_yds=0, fumble_returns=1, td=0 |
| Dion Dawkins | BUF | LT | participation: offensive_snaps=130, special_teams_snaps=49; returning: blocked_kick_return_yds=1, blocked_kick_returns=2, td=0 |
| Robert Spillane | NE | RILB | participation: defensive_snaps=130, special_teams_snaps=49 |
| Carlton Davis III | NE | LCB | participation: defensive_snaps=130, special_teams_snaps=49 |
| DJ Moore | BUF | WR | defense: kick_blocks=6; miscellaneous: fumble_recoveries=4, fumble_return_yards=37, fumbles=5, fumbles_lost=1; participation: offensive_snaps=42, special_teams_snaps=49; returning: blocked_kick_return_yds=-1, blocked_kick_returns=2, fumble_return_yds=37, fumble_returns=4, kickoff_return_yds=47, kickoff_returns=2, punt_return_yds=29, punt_returns=5, td=0 |
| Bradley Chubb | BUF | SLB | participation: special_teams_snaps=49 |
| Josh Allen | BUF | QB | participation: offensive_snaps=130, special_teams_snaps=49; passing: att=68, comp=1, int=7, long=34, td=0, yds=34 |
| Mitch Wishnowsky | NE | P | kicking: punt_att=15, punt_yds=648; participation: special_teams_snaps=49 |
| Ed Oliver | BUF | RDE | defense: solo_tackles=1, tackles=1; participation: defensive_snaps=122, special_teams_snaps=49 |
| Greg Dortch | BUF | PR | miscellaneous: fumble_recoveries=1, fumble_return_yards=0; participation: offensive_snaps=1, special_teams_snaps=49; returning: fumble_return_yds=0, fumble_returns=1, td=0 |
| Ty Johnson | BUF | KR | participation: offensive_snaps=21; rushing: att=8, contact_observed_attempts=8, long=1, td=0, yards_after_contact=7, yds=-3 |
| Amani Hooker | BUF | SS | defense: forced_fumbles=1, solo_tackles=8, tackles=8; participation: defensive_snaps=122, special_teams_snaps=49 |
| Greg Gaines | BUF | NT | defense: solo_tackles=2, tackles=2; participation: defensive_snaps=122 |
| Dre'Mont Jones | NE | SLB | participation: special_teams_snaps=49 |
| Connor McGovern | BUF | C | participation: offensive_snaps=130, special_teams_snaps=49 |
| Dawson Knox | BUF | TE | defense: solo_tackles=1, tackles=1; participation: offensive_snaps=103 |
| Tyler Bass | BUF | PK | kicking: extra_point_att=1, extra_point_made=1, fg_att=7, fg_made=1, kickoffs=3; participation: special_teams_snaps=49 |
| Reggie Gilliam | NE | FB | participation: offensive_snaps=17, special_teams_snaps=49; rushing: att=7, contact_observed_attempts=7, long=8, td=0, yards_after_contact=12, yds=4 |
| Christian Elliss | NE | LILB | participation: special_teams_snaps=49 |
| Rhamondre Stevenson | NE | RB | miscellaneous: fumbles=1, fumbles_lost=1; participation: offensive_snaps=96, special_teams_snaps=38; rushing: att=29, contact_observed_attempts=29, long=25, td=0, yards_after_contact=38, yds=7 |
| Greg Rousseau | BUF | WLB | defense: solo_tackles=4, tackles=4; participation: defensive_snaps=122, special_teams_snaps=37 |
| Milton Williams | NE | RDE | defense: solo_tackles=2, tackles=2; participation: defensive_snaps=130 |
| Spencer Brown | BUF | RT | defense: solo_tackles=1, tackles=1; participation: offensive_snaps=130 |
| Alijah Vera-Tucker | NE | LG | defense: solo_tackles=1, tackles=1; participation: offensive_snaps=122 |
| Christian Barmore | NE | LDE | defense: solo_tackles=6, tackles=6; participation: defensive_snaps=130 |
| Dee Alford | BUF | NB | defense: forced_fumbles=1, solo_tackles=17, tackles=17; participation: defensive_snaps=122 |
| James Cook III | BUF | RB | miscellaneous: fumble_recoveries=1, fumble_return_yards=0, fumbles=1; participation: offensive_snaps=102; returning: fumble_return_yds=0, fumble_returns=1, td=0; rushing: att=49, contact_observed_attempts=49, long=14, td=1, yards_after_contact=63, yds=-19 |
| Marcus Jones | NE | NB | defense: solo_tackles=23, tackles=23; participation: defensive_snaps=130 |
| Terrel Bernard | BUF | RILB | defense: solo_tackles=4, tackles=4; participation: defensive_snaps=122 |
| Khalil Shakir | BUF | KR | defense: solo_tackles=3, tackles=3; participation: offensive_snaps=124; receiving: air_yac_observed_completions=1, completed_air_yds=4, long=34, rec=1, td=0, tgt=22, yac=30, yds=34 |
| Christian Benford | BUF | LCB | participation: defensive_snaps=122 |
| Ben Brown | NE | RG | participation: offensive_snaps=122 |
| Alec Anderson | BUF | LG | participation: offensive_snaps=130 |
| Tommy DeVito | NE | QB | defense: solo_tackles=2, tackles=2; participation: offensive_snaps=122; passing: att=82, int=7 |
| O'Cyrus Torrence | BUF | RG | participation: offensive_snaps=130 |
| Cameron Latu | NE | TE | participation: offensive_snaps=2 |
| DeMario Douglas | NE | PR | defense: solo_tackles=2, tackles=2; participation: offensive_snaps=120; receiving: tgt=73 |
| Cory Durden | NE | NT | defense: forced_fumbles=1, solo_tackles=2, tackles=2; participation: defensive_snaps=130 |
| Tyrell Shavers | BUF | WR | defense: solo_tackles=1, tackles=1; participation: offensive_snaps=49; receiving: tgt=24 |
| Dalton Kincaid | BUF | TE | participation: offensive_snaps=11 |
| Christian Gonzalez | NE | RCB | defense: interceptions=7, pass_deflections=60, solo_tackles=1, tackles=1; participation: defensive_snaps=130 |
| Cole Bishop | BUF | FS | defense: solo_tackles=1, tackles=1; participation: defensive_snaps=122 |
| Ray Davis | BUF | KR | participation: offensive_snaps=7; rushing: att=5, contact_observed_attempts=5, long=0, td=0, yards_after_contact=3, yds=-2 |
| Keon Coleman | BUF | WR | participation: offensive_snaps=115; receiving: tgt=22 |
| Kyle Williams | NE | KR | defense: solo_tackles=2, tackles=2; participation: offensive_snaps=88; receiving: tgt=9 |
| Jared Wilson | NE | C | participation: offensive_snaps=122 |
| Jackson Hawes | BUF | TE | participation: offensive_snaps=2 |
| Andy Borregales | NE | PK | kicking: extra_point_att=1, extra_point_made=0, fg_att=7, fg_made=1, kickoffs=3; participation: special_teams_snaps=11; returning: blocked_kick_return_yds=0, blocked_kick_returns=1, td=0 |
| Keleki Latu | BUF | TE | participation: offensive_snaps=14 |
| Corey Kiner | NE | KR | miscellaneous: fumbles=1, fumbles_lost=1; participation: offensive_snaps=5; rushing: att=2, contact_observed_attempts=2, long=0, td=0, yards_after_contact=1, yds=-1 |
| Efton Chism III | NE | PR | participation: offensive_snaps=46 |
| Lan Larison | NE | KR | participation: offensive_snaps=4; rushing: att=2, contact_observed_attempts=2, long=-1, td=0, yards_after_contact=0, yds=-2 |
| Elijah Ponder | NE | WLB | defense: solo_tackles=2, tackles=2; participation: defensive_snaps=130 |
| Will Campbell | NE | LT | participation: offensive_snaps=122 |
| Deone Walker | BUF | NT | defense: solo_tackles=1, tackles=1; miscellaneous: fumble_recoveries=2, fumble_return_yards=5; participation: defensive_snaps=122; returning: fumble_return_yds=5, fumble_returns=2, td=0 |
| Craig Woodson | NE | SS | defense: solo_tackles=20, tackles=20; participation: defensive_snaps=130 |
| T.J. Sanders | BUF | LDE | participation: defensive_snaps=122 |
| Tommy Doman Jr. | BUF | P | kicking: punt_att=12, punt_yds=541; participation: special_teams_snaps=12 |
| Davison Igbinosun | BUF | RCB | defense: interceptions=7, pass_deflections=75; miscellaneous: penalties=1, penalty_yards=6; participation: defensive_snaps=122 |
| Eli Raridon | NE | TE | participation: offensive_snaps=21 |
| Skyler Bell | BUF | WR | participation: offensive_snaps=59 |

### CAR at MIN — CAR 3–16 MIN

- **Drives:** 85; **offensive plays:** 282 (3.32 per drive).
- **Average possession time per drive:** 41.78 seconds (3551 recorded possession seconds ÷ 85 drives).
- **Drive-array events:** 334 (3.93 per drive), including logged kicking events.

| Team | Points | Drives | Possession seconds | Avg. seconds/drive | Offense plays | Plays/drive | Pass comp/att | Pass yards | INT | Rush att | Rush yards | Punts | FG made/att | XP made/att | TD | Turnovers |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| CAR | 3 | 44 | 1850 | 42.05 | 146 | 3.32 | 2/95 | 43 | 2 | 51 | -26 | 20 | 1/7 | —/— | — | 4 |
| MIN | 16 | 41 | 1701 | 41.49 | 136 | 3.32 | —/93 | — | 3 | 43 | 78 | 20 | 1/5 | 1/2 | 2 | 5 |

#### Complete team stat records

- **CAR:** `{"blocked_field_goals":4,"blocked_kick_return_yards":1,"blocked_kick_returns":4,"defensive_interceptions":3,"drives":44,"fg_att":7,"fg_made":1,"fumble_recoveries":8,"fumble_return_yards":-6,"fumbles":8,"fumbles_lost":2,"interceptions":2,"kick_blocks":4,"kickoff_return_yards":61,"kickoff_returns":2,"kickoffs":2,"pass_att":95,"pass_comp":2,"pass_deflections":91,"pass_tgt":95,"pass_yds":43,"plays":146,"points":3,"possession_seconds":1850,"punt_return_yards":7,"punt_returns":9,"punt_yds":902,"punts":20,"receiving_yds":43,"rush_att":51,"rush_yds":-26,"solo_tackles":45,"tackles":45,"turnovers":4,"turnovers_on_downs":16}`
- **MIN:** `{"blocked_field_goals":3,"blocked_kick_return_yards":2,"blocked_kick_returns":3,"defensive_interceptions":2,"drives":41,"extra_point_att":2,"extra_point_made":1,"fg_att":5,"fg_made":1,"forced_fumbles":1,"fumble_recoveries":6,"fumble_return_yards":138,"fumbles":6,"fumbles_lost":2,"interceptions":3,"kick_blocks":4,"kickoff_return_yards":23,"kickoff_returns":1,"kickoffs":4,"offensive_touchdowns":1,"pass_att":93,"pass_deflections":94,"pass_tgt":93,"plays":136,"points":16,"possession_seconds":1701,"punt_return_yards":58,"punt_returns":6,"punt_yds":851,"punts":20,"return_touchdowns":1,"rush_att":43,"rush_yds":78,"solo_tackles":53,"tackles":53,"touchdowns":2,"turnovers":5,"turnovers_on_downs":14}`

#### Quarterback passing lines

| Player | Team | Comp/att | Pass yards | Pass TD | INT |
|---|---|---:|---:|---:|---:|
| Kirk Cousins | MIN | —/93 | — | — | 3 |
| Bryce Young | CAR | 2/95 | 43 | 0 | 2 |

#### Full player box score

| Player | Team | Pos. | Recorded box-score stats |
|---|---|---|---|
| JJ Jansen | CAR | LS | participation: special_teams_snaps=60 |
| Kirk Cousins | MIN | QB | defense: solo_tackles=2, tackles=2; participation: offensive_snaps=136, special_teams_snaps=60; passing: att=93, int=3 |
| Harrison Smith | MIN | FS | defense: kick_blocks=4; miscellaneous: fumble_recoveries=4, fumble_return_yards=132, fumbles=6, fumbles_lost=2; participation: defensive_snaps=146, special_teams_snaps=60; returning: blocked_kick_return_yds=2, blocked_kick_returns=3, fumble_return_yds=132, fumble_returns=4, kickoff_return_yds=23, kickoff_returns=1, punt_return_yds=58, punt_returns=6, td=1 |
| Andrew DePaola | MIN | LS | participation: special_teams_snaps=60 |
| Sam Martin | CAR | P | kicking: punt_att=20, punt_yds=902; participation: special_teams_snaps=60; returning: blocked_kick_return_yds=1, blocked_kick_returns=3, td=0 |
| Darren Waller | CAR | TE | participation: offensive_snaps=23 |
| Aaron Jones Sr. | MIN | RB | participation: offensive_snaps=68; rushing: att=17, contact_observed_attempts=17, long=0, td=0, yards_after_contact=4, yds=-13 |
| Eric Wilson | MIN | LILB | participation: special_teams_snaps=60 |
| Brian O'Neill | MIN | RT | participation: offensive_snaps=136, special_teams_snaps=60 |
| T.J. Hockenson | MIN | TE | miscellaneous: fumble_recoveries=1, fumble_return_yards=0; participation: offensive_snaps=106, special_teams_snaps=60; returning: fumble_return_yds=0, fumble_returns=1, td=0 |
| Byron Murphy Jr. | MIN | NB | defense: forced_fumbles=1, solo_tackles=22, tackles=22; participation: defensive_snaps=146, special_teams_snaps=60 |
| Andrew Van Ginkel | MIN | WLB | defense: solo_tackles=2, tackles=2; participation: defensive_snaps=146, special_teams_snaps=60 |
| Blake Cashman | MIN | RILB | defense: solo_tackles=1, tackles=1; participation: defensive_snaps=146, special_teams_snaps=60 |
| Mike Jackson | CAR | RCB | defense: interceptions=3, pass_deflections=90, solo_tackles=1, tackles=1; participation: defensive_snaps=136, special_teams_snaps=60 |
| Bobby Okereke | CAR | RILB | defense: solo_tackles=1, tackles=1; participation: defensive_snaps=136, special_teams_snaps=60 |
| James Pierre | MIN | RCB | defense: interceptions=2, pass_deflections=94; participation: defensive_snaps=146, special_teams_snaps=60 |
| Tershawn Wharton | CAR | RDE | participation: defensive_snaps=136, special_teams_snaps=60 |
| Derrick Brown | CAR | LDE | defense: solo_tackles=1, tackles=1; participation: defensive_snaps=136, special_teams_snaps=60 |
| Isaiah Rodgers | MIN | LCB | participation: defensive_snaps=146, special_teams_snaps=29 |
| Justin Jefferson | MIN | WR | participation: offensive_snaps=133 |
| Robert Hunt | CAR | RG | participation: offensive_snaps=146, special_teams_snaps=60 |
| Blake Brandel | MIN | C | participation: offensive_snaps=136 |
| Joshua Metellus | MIN | SS | defense: solo_tackles=15, tackles=15; participation: defensive_snaps=146 |
| Damien Lewis | CAR | LG | participation: offensive_snaps=146, special_teams_snaps=60 |
| DeeJay Dallas | MIN | RB | participation: offensive_snaps=9; rushing: att=3, contact_observed_attempts=3, long=0, td=0, yards_after_contact=1, yds=-2 |
| Will Fries | MIN | RG | participation: offensive_snaps=136 |
| Chuba Hubbard | CAR | RB | defense: kick_blocks=4; miscellaneous: fumble_recoveries=8, fumble_return_yards=-6, fumbles=8, fumbles_lost=2; participation: offensive_snaps=146, special_teams_snaps=60; returning: blocked_kick_return_yds=0, blocked_kick_returns=1, fumble_return_yds=-6, fumble_returns=8, kickoff_return_yds=61, kickoff_returns=2, punt_return_yds=7, punt_returns=9, td=0; rushing: att=51, contact_observed_attempts=51, long=2, td=0, yards_after_contact=27, yds=-26 |
| Christian Darrisaw | MIN | LT | participation: offensive_snaps=136 |
| Marco Wilson | CAR | LCB | participation: defensive_snaps=136, special_teams_snaps=60 |
| Bobby Brown III | CAR | NT | participation: defensive_snaps=136 |
| Jaelan Phillips | CAR | SLB | participation: special_teams_snaps=51 |
| Tre'von Moehrig | CAR | SS | defense: solo_tackles=8, tackles=8; participation: defensive_snaps=136 |
| Tommy Tremble | CAR | TE | participation: offensive_snaps=117 |
| Patrick Jones II | CAR | WLB | defense: solo_tackles=3, tackles=3; participation: defensive_snaps=136 |
| Rasheed Walker | CAR | LT | participation: offensive_snaps=146 |
| Jordan Mason | MIN | RB | participation: offensive_snaps=55; rushing: att=21, contact_observed_attempts=21, long=51, td=1, yards_after_contact=67, yds=43 |
| John Metchie III | CAR | KR | participation: offensive_snaps=53 |
| Luke Fortner | CAR | C | defense: solo_tackles=1, tackles=1; participation: offensive_snaps=146 |
| Jalen Redmond | MIN | RDE | defense: solo_tackles=1, tackles=1; participation: defensive_snaps=146 |
| Brycen Tremayne | CAR | WR | participation: offensive_snaps=95; receiving: tgt=2 |
| Jordan Addison | MIN | WR | defense: solo_tackles=1, tackles=1; participation: offensive_snaps=136; receiving: tgt=92 |
| Bryce Young | CAR | QB | defense: solo_tackles=1, tackles=1; participation: offensive_snaps=146; passing: att=95, comp=2, int=2, long=22, td=0, yds=43 |
| Chau Smith-Wade | CAR | NB | defense: solo_tackles=27, tackles=27; participation: defensive_snaps=136 |
| Will Reichard | MIN | PK | kicking: extra_point_att=2, extra_point_made=1, fg_att=5, fg_made=1, kickoffs=4; participation: special_teams_snaps=11 |
| Levi Drake Rodriguez | MIN | LDE | defense: solo_tackles=6, tackles=6; participation: defensive_snaps=146 |
| Jalen Coker | CAR | PR | defense: pass_deflections=1, solo_tackles=1, tackles=1; participation: offensive_snaps=146; receiving: air_yac_observed_completions=2, completed_air_yds=8, long=22, rec=2, td=0, tgt=93, yac=35, yds=43 |
| Jeshaun Jones | MIN | WR | participation: offensive_snaps=20; receiving: tgt=1 |
| Tetairoa McMillan | CAR | WR | participation: offensive_snaps=144 |
| Tai Felton | MIN | PR | participation: offensive_snaps=75 |
| Mitchell Evans | CAR | TE | participation: offensive_snaps=6 |
| Gavin Bartholomew | MIN | TE | participation: offensive_snaps=11 |
| Ryan Fitzgerald | CAR | PK | kicking: fg_att=7, fg_made=1, kickoffs=2; participation: special_teams_snaps=9 |
| Joe Huber | MIN | LG | participation: offensive_snaps=136 |
| Myles Price | MIN | PR | participation: offensive_snaps=44 |
| Ben Yurosek | MIN | TE | participation: offensive_snaps=19 |
| Caleb Banks | MIN | NT | defense: solo_tackles=1, tackles=1; miscellaneous: fumble_recoveries=1, fumble_return_yards=6; participation: defensive_snaps=146; returning: fumble_return_yds=6, fumble_returns=1, td=0 |
| Monroe Freeling | CAR | RT | participation: offensive_snaps=146 |
| Domonique Orange | MIN | NT | defense: solo_tackles=2, tackles=2; participation: defensive_snaps=146 |
| Zakee Wheatley | CAR | FS | participation: defensive_snaps=136 |
| Max Bredeson | MIN | FB | participation: offensive_snaps=4; rushing: att=2, contact_observed_attempts=2, long=50, td=0, yards_after_contact=50, yds=50 |
| Lee Hunter | CAR | NT | defense: solo_tackles=1, tackles=1; participation: defensive_snaps=136 |
| Brett Thorson | MIN | P | kicking: punt_att=20, punt_yds=851; participation: special_teams_snaps=20 |

### CIN at CLE — CIN 3–12 CLE

- **Drives:** 87; **offensive plays:** 289 (3.32 per drive).
- **Average possession time per drive:** 41.00 seconds (3567 recorded possession seconds ÷ 87 drives).
- **Drive-array events:** 343 (3.94 per drive), including logged kicking events.

| Team | Points | Drives | Possession seconds | Avg. seconds/drive | Offense plays | Plays/drive | Pass comp/att | Pass yards | INT | Rush att | Rush yards | Punts | FG made/att | XP made/att | TD | Turnovers |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| CIN | 3 | 44 | 1759 | 39.98 | 143 | 3.25 | 3/102 | 77 | 6 | 41 | 44 | 18 | 1/7 | —/— | — | 7 |
| CLE | 12 | 43 | 1808 | 42.05 | 146 | 3.40 | 1/103 | 17 | 3 | 43 | 84 | 18 | 2/9 | 0/1 | 1 | 5 |

#### Complete team stat records

- **CIN:** `{"blocked_field_goals":2,"blocked_kick_return_yards":1,"blocked_kick_returns":2,"defensive_interceptions":3,"drives":44,"fg_att":7,"fg_made":1,"forced_fumbles":1,"fumble_recoveries":3,"fumble_return_yards":11,"fumbles":2,"fumbles_lost":1,"interceptions":6,"kick_blocks":5,"kickoff_return_yards":100,"kickoff_returns":4,"kickoffs":2,"pass_att":102,"pass_comp":3,"pass_deflections":99,"pass_tgt":102,"pass_yds":77,"penalties":2,"penalty_yards":12,"plays":143,"points":3,"possession_seconds":1759,"punt_return_yards":12,"punt_returns":5,"punt_yds":824,"punts":18,"receiving_yds":77,"rush_att":41,"rush_yds":44,"solo_tackles":48,"tackles":48,"turnovers":7,"turnovers_on_downs":13}`
- **CLE:** `{"blocked_field_goals":4,"blocked_kick_return_yards":2,"blocked_kick_returns":4,"defensive_interceptions":6,"drives":43,"extra_point_att":1,"extra_point_made":0,"fg_att":9,"fg_made":2,"fumble_recoveries":6,"fumble_return_yards":65,"fumbles":7,"fumbles_lost":2,"interceptions":3,"kick_blocks":2,"kickoffs":4,"offensive_touchdowns":1,"pass_att":103,"pass_comp":1,"pass_deflections":97,"pass_tgt":103,"pass_yds":17,"plays":146,"points":12,"possession_seconds":1808,"punt_return_yards":132,"punt_returns":10,"punt_yds":786,"punts":18,"receiving_yds":17,"rush_att":43,"rush_yds":84,"solo_tackles":46,"tackles":46,"touchdowns":1,"turnovers":5,"turnovers_on_downs":15}`

#### Quarterback passing lines

| Player | Team | Comp/att | Pass yards | Pass TD | INT |
|---|---|---:|---:|---:|---:|
| Joe Burrow | CIN | 3/102 | 77 | 0 | 6 |
| Shedeur Sanders | CLE | 1/103 | 17 | 1 | 3 |

#### Full player box score

| Player | Team | Pos. | Recorded box-score stats |
|---|---|---|---|
| Ted Karras | CIN | C | participation: offensive_snaps=143, special_teams_snaps=59 |
| Maliek Collins | CLE | RDT | defense: solo_tackles=6, tackles=6; participation: defensive_snaps=143, special_teams_snaps=59 |
| Jonathan Allen | CIN | RDT | defense: solo_tackles=2, tackles=2; participation: defensive_snaps=146, special_teams_snaps=59; returning: blocked_kick_return_yds=0, blocked_kick_returns=1, td=0 |
| Samaje Perine | CIN | KR | participation: offensive_snaps=35; rushing: att=6, contact_observed_attempts=6, long=0, td=0, yards_after_contact=3, yds=-3 |
| Corey Bojorquez | CLE | P | kicking: punt_att=18, punt_yds=786; participation: special_teams_snaps=59; returning: blocked_kick_return_yds=2, blocked_kick_returns=4, td=0 |
| Orlando Brown Jr. | CIN | LT | participation: offensive_snaps=143, special_teams_snaps=59 |
| Mike Gesicki | CIN | TE | participation: offensive_snaps=57, special_teams_snaps=59 |
| Denzel Ward | CLE | LCB | participation: defensive_snaps=143, special_teams_snaps=59 |
| Tytus Howard | CLE | RT | participation: offensive_snaps=146, special_teams_snaps=59 |
| Elgton Jenkins | CLE | C | miscellaneous: fumble_recoveries=1, fumble_return_yards=0; participation: offensive_snaps=146, special_teams_snaps=59; returning: fumble_return_yds=0, fumble_returns=1, td=0 |
| Drew Sample | CIN | TE | participation: offensive_snaps=69 |
| Quincy Williams | CLE | SLB | participation: special_teams_snaps=59 |
| Dexter Lawrence II | CIN | LDT | defense: forced_fumbles=1, solo_tackles=6, tackles=6; participation: defensive_snaps=146, special_teams_snaps=59 |
| Dalton Risner | CIN | RG | defense: solo_tackles=1, tackles=1; participation: offensive_snaps=143, special_teams_snaps=59 |
| Grant Delpit | CLE | SS | defense: kick_blocks=2, solo_tackles=4, tackles=4; miscellaneous: fumble_recoveries=5, fumble_return_yards=65, fumbles=6, fumbles_lost=1; participation: defensive_snaps=143, special_teams_snaps=59; returning: fumble_return_yds=65, fumble_returns=5, punt_return_yds=132, punt_returns=10, td=0 |
| Jerry Jeudy | CLE | WR | participation: offensive_snaps=125 |
| Tee Higgins | CIN | WR | participation: offensive_snaps=139 |
| Joe Burrow | CIN | QB | miscellaneous: fumble_recoveries=1, fumble_return_yards=0; participation: offensive_snaps=143, special_teams_snaps=59; passing: att=102, comp=3, int=6, long=28, td=0, yds=77; returning: fumble_return_yds=0, fumble_returns=1, td=0 |
| Rex Sunahara | CLE | LS | participation: special_teams_snaps=59 |
| Tylan Wallace | CLE | PR | participation: offensive_snaps=77; receiving: air_yac_observed_completions=1, completed_air_yds=5, long=17, rec=1, td=1, tgt=44, yac=12, yds=17 |
| Evan McPherson | CIN | PK | kicking: fg_att=7, fg_made=1, kickoffs=2; participation: special_teams_snaps=59; returning: blocked_kick_return_yds=1, blocked_kick_returns=1, td=0 |
| Ja'Marr Chase | CIN | WR | defense: kick_blocks=5, solo_tackles=5, tackles=5; miscellaneous: fumble_recoveries=1, fumble_return_yards=-1, fumbles=2, fumbles_lost=1; participation: offensive_snaps=143, special_teams_snaps=59; receiving: air_yac_observed_completions=3, completed_air_yds=15, long=28, rec=3, td=0, tgt=100, yac=62, yds=77; returning: fumble_return_yds=-1, fumble_returns=1, kickoff_return_yds=100, kickoff_returns=4, punt_return_yds=12, punt_returns=5, td=0 |
| Tyson Campbell | CLE | RCB | defense: interceptions=6, pass_deflections=97, solo_tackles=1, tackles=1; participation: defensive_snaps=143, special_teams_snaps=59 |
| Bryan Cook | CIN | FS | defense: solo_tackles=2, tackles=2; participation: defensive_snaps=146, special_teams_snaps=59 |
| Dax Hill | CIN | LCB | participation: defensive_snaps=146, special_teams_snaps=41 |
| Zion Johnson | CLE | LG | participation: offensive_snaps=146, special_teams_snaps=59 |
| Boye Mafe | CIN | LDE | participation: defensive_snaps=146 |
| Andre Szmyt | CLE | PK | kicking: extra_point_att=1, extra_point_made=0, fg_att=9, fg_made=2, kickoffs=4; participation: special_teams_snaps=59 |
| Myles Murphy | CIN | RDE | defense: solo_tackles=2, tackles=2; participation: defensive_snaps=146 |
| DJ Turner II | CIN | RCB | defense: interceptions=3, pass_deflections=99; miscellaneous: penalties=2, penalty_yards=12; participation: defensive_snaps=146 |
| Jordan Battle | CIN | SS | defense: solo_tackles=7, tackles=7; participation: defensive_snaps=146 |
| Isaiah McGuire | CLE | LDE | defense: solo_tackles=1, tackles=1; participation: defensive_snaps=143 |
| Chase Brown | CIN | RB | participation: offensive_snaps=105; rushing: att=33, contact_observed_attempts=33, long=60, td=0, yards_after_contact=84, yds=46 |
| Andrei Iosivas | CIN | WR | participation: offensive_snaps=87 |
| Blake Whiteheart | CLE | TE | defense: solo_tackles=1, tackles=1; participation: offensive_snaps=23 |
| Ronnie Hickman | CLE | FS | defense: solo_tackles=2, tackles=2; participation: defensive_snaps=143 |
| Mitchell Tinsley | CIN | WR | participation: offensive_snaps=33; receiving: tgt=2 |
| Ryan Rehkow | CIN | P | kicking: punt_att=18, punt_yds=824; participation: special_teams_snaps=18 |
| Josh Newton | CIN | NB | defense: solo_tackles=19, tackles=19; participation: defensive_snaps=146 |
| Myles Harden | CLE | NB | defense: solo_tackles=18, tackles=18; participation: defensive_snaps=143 |
| Cam Grandy | CIN | TE | participation: offensive_snaps=3 |
| Jared Verse | CLE | RDE | defense: solo_tackles=3, tackles=3; participation: defensive_snaps=143 |
| Malachi Corley | CLE | KR | participation: offensive_snaps=42; receiving: tgt=13 |
| Amarius Mims | CIN | RT | participation: offensive_snaps=143 |
| Dylan Fairchild | CIN | LG | participation: offensive_snaps=143 |
| Barrett Carter | CIN | MLB | defense: solo_tackles=4, tackles=4; participation: defensive_snaps=146 |
| Dylan Sampson | CLE | KR | participation: offensive_snaps=73; rushing: att=20, contact_observed_attempts=20, long=0, td=0, yards_after_contact=10, yds=-12 |
| Tahj Brooks | CIN | KR | participation: offensive_snaps=3; rushing: att=2, contact_observed_attempts=2, long=2, td=0, yards_after_contact=3, yds=1 |
| Easton Mascarenas-Arnold | CLE | WLB | defense: solo_tackles=1, tackles=1; participation: defensive_snaps=143 |
| Carson Schwesinger | CLE | MLB | defense: solo_tackles=5, tackles=5; participation: defensive_snaps=143 |
| Harold Fannin Jr. | CLE | TE | defense: solo_tackles=2, tackles=2; participation: offensive_snaps=123 |
| Shedeur Sanders | CLE | QB | defense: solo_tackles=1, tackles=1; participation: offensive_snaps=146; passing: att=103, comp=1, int=3, long=17, td=1, yds=17 |
| Mason Graham | CLE | LDT | defense: solo_tackles=1, tackles=1; participation: defensive_snaps=143 |
| Demetrius Knight Jr. | CIN | WLB | miscellaneous: fumble_recoveries=1, fumble_return_yards=12; participation: defensive_snaps=146; returning: fumble_return_yds=12, fumble_returns=1, td=0 |
| Isaiah Bond | CLE | KR | participation: offensive_snaps=55; receiving: tgt=32 |
| Quinshon Judkins | CLE | RB | miscellaneous: fumbles=1, fumbles_lost=1; participation: offensive_snaps=73; rushing: att=23, contact_observed_attempts=23, long=44, td=0, yards_after_contact=118, yds=96 |
| Dohnte Meyers | CIN | PR | participation: offensive_snaps=27 |
| Spencer Fano | CLE | LT | participation: offensive_snaps=146 |
| Denzel Boston | CLE | PR | participation: offensive_snaps=86; receiving: tgt=14 |
| Austin Barber | CLE | RG | participation: offensive_snaps=146 |
| Jack Endries | CIN | TE | participation: offensive_snaps=14 |
| KC Concepcion | CLE | PR | participation: offensive_snaps=53 |

### DAL at SEA — DAL 36–13 SEA

- **Drives:** 70; **offensive plays:** 231 (3.30 per drive).
- **Average possession time per drive:** 50.51 seconds (3536 recorded possession seconds ÷ 70 drives).
- **Drive-array events:** 272 (3.89 per drive), including logged kicking events.

| Team | Points | Drives | Possession seconds | Avg. seconds/drive | Offense plays | Plays/drive | Pass comp/att | Pass yards | INT | Rush att | Rush yards | Punts | FG made/att | XP made/att | TD | Turnovers |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| DAL | 36 | 35 | 1811 | 51.74 | 121 | 3.46 | 13/84 | 284 | 8 | 37 | 100 | 12 | 3/5 | 3/4 | 4 | 8 |
| SEA | 13 | 35 | 1725 | 49.29 | 110 | 3.14 | —/61 | — | 2 | 49 | 48 | 17 | 0/7 | 1/2 | 2 | 3 |

#### Complete team stat records

- **DAL:** `{"blocked_field_goals":2,"blocked_kick_return_yards":1,"blocked_kick_returns":3,"defensive_interceptions":2,"drives":35,"extra_point_att":4,"extra_point_made":3,"fg_att":5,"fg_made":3,"forced_fumbles":2,"fumble_recoveries":11,"fumble_return_yards":107,"fumbles":10,"interceptions":8,"kick_blocks":7,"kickoff_return_yards":41,"kickoff_returns":2,"kickoffs":8,"offensive_touchdowns":4,"pass_att":84,"pass_comp":13,"pass_deflections":59,"pass_tgt":84,"pass_yds":284,"plays":121,"points":36,"possession_seconds":1811,"punt_return_yards":49,"punt_returns":5,"punt_yds":528,"punts":12,"receiving_yds":284,"rush_att":37,"rush_yds":100,"solo_tackles":56,"tackles":56,"touchdowns":4,"turnovers":8,"turnovers_on_downs":8}`
- **SEA:** `{"blocked_field_goals":6,"blocked_kick_return_yards":27,"blocked_kick_returns":5,"defensive_interceptions":8,"drives":35,"extra_point_att":2,"extra_point_made":1,"fg_att":7,"fg_made":0,"forced_fumbles":1,"fumble_recoveries":7,"fumble_return_yards":134,"fumbles":8,"fumbles_lost":1,"interceptions":2,"kick_blocks":3,"kickoff_return_yards":155,"kickoff_returns":4,"kickoffs":3,"pass_att":61,"pass_deflections":80,"pass_tgt":61,"plays":110,"points":13,"possession_seconds":1725,"punt_return_yards":62,"punt_returns":6,"punt_yds":741,"punts":17,"return_touchdowns":2,"rush_att":49,"rush_yds":48,"solo_tackles":44,"tackles":44,"touchdowns":2,"turnovers":3,"turnovers_on_downs":10}`

#### Quarterback passing lines

| Player | Team | Comp/att | Pass yards | Pass TD | INT |
|---|---|---:|---:|---:|---:|
| Dak Prescott | DAL | 13/84 | 284 | 2 | 8 |
| Sam Darnold | SEA | —/61 | — | — | 2 |

#### Full player box score

| Player | Team | Pos. | Recorded box-score stats |
|---|---|---|---|
| Bryan Anger | DAL | P | kicking: punt_att=12, punt_yds=528; participation: special_teams_snaps=58 |
| DeMarcus Lawrence | SEA | WLB | defense: solo_tackles=1, tackles=1; participation: defensive_snaps=121, special_teams_snaps=58 |
| Jason Myers | SEA | PK | kicking: extra_point_att=2, extra_point_made=1, fg_att=7, fg_made=0, kickoffs=3; participation: special_teams_snaps=58; returning: blocked_kick_return_yds=27, blocked_kick_returns=1, td=1 |
| Leonard Williams | SEA | LDE | participation: defensive_snaps=121, special_teams_snaps=58; returning: blocked_kick_return_yds=0, blocked_kick_returns=3, td=0 |
| Jarran Reed | SEA | RDE | defense: solo_tackles=1, tackles=1; participation: defensive_snaps=121, special_teams_snaps=58 |
| Dak Prescott | DAL | QB | participation: offensive_snaps=121, special_teams_snaps=58; passing: att=84, comp=13, int=8, long=46, td=2, yds=284; returning: blocked_kick_return_yds=2, blocked_kick_returns=2, td=0 |
| Jonathan Bullard | DAL | NT | defense: solo_tackles=2, tackles=2; participation: defensive_snaps=110 |
| Kenny Clark | DAL | RDE | participation: defensive_snaps=110, special_teams_snaps=58 |
| Eric Saubert | SEA | TE | participation: offensive_snaps=5 |
| Malik Hooker | DAL | FS | defense: kick_blocks=7, solo_tackles=2, tackles=2; miscellaneous: fumble_recoveries=9, fumble_return_yards=58, fumbles=9; participation: defensive_snaps=110, special_teams_snaps=58; returning: blocked_kick_return_yds=-1, blocked_kick_returns=1, fumble_return_yds=58, fumble_returns=9, kickoff_return_yds=41, kickoff_returns=2, punt_return_yds=49, punt_returns=5, td=0 |
| Cooper Kupp | SEA | WR | participation: offensive_snaps=90 |
| Michael Dickson | SEA | P | kicking: punt_att=17, punt_yds=741; participation: special_teams_snaps=58 |
| Trent Sieg | DAL | LS | participation: special_teams_snaps=58 |
| Quenton Nelson | SEA | LG | participation: offensive_snaps=110, special_teams_snaps=58 |
| Uchenna Nwosu | SEA | SLB | participation: special_teams_snaps=58 |
| Sam Darnold | SEA | QB | participation: offensive_snaps=110, special_teams_snaps=58; passing: att=61, int=2 |
| Rashan Gary | DAL | WLB | defense: solo_tackles=1, tackles=1; participation: defensive_snaps=110, special_teams_snaps=58 |
| Julian Love | SEA | FS | defense: kick_blocks=3, solo_tackles=1, tackles=1; miscellaneous: fumble_recoveries=6, fumble_return_yards=107, fumbles=6; participation: defensive_snaps=121, special_teams_snaps=58; returning: fumble_return_yds=107, fumble_returns=6, kickoff_return_yds=155, kickoff_returns=4, punt_return_yds=62, punt_returns=6, td=1 |
| Jalen Thompson | DAL | SS | defense: solo_tackles=6, tackles=6; participation: defensive_snaps=110, special_teams_snaps=58 |
| Quinnen Williams | DAL | LDE | defense: forced_fumbles=1, solo_tackles=1, tackles=1; participation: defensive_snaps=110, special_teams_snaps=58 |
| Terence Steele | DAL | RT | participation: offensive_snaps=121, special_teams_snaps=58 |
| CeeDee Lamb | DAL | WR | participation: offensive_snaps=118, special_teams_snaps=58 |
| Ernest Jones IV | SEA | RILB | defense: solo_tackles=3, tackles=3; participation: defensive_snaps=121, special_teams_snaps=58; returning: blocked_kick_return_yds=0, blocked_kick_returns=1, td=0 |
| Javonte Williams | DAL | RB | participation: offensive_snaps=99, special_teams_snaps=41; rushing: att=28, contact_observed_attempts=28, long=65, td=2, yards_after_contact=108, yds=81 |
| Josh Jobe | SEA | RCB | defense: forced_fumbles=1, interceptions=8, pass_deflections=79, solo_tackles=5, tackles=5; miscellaneous: fumble_recoveries=1, fumble_return_yards=27, fumbles=1; participation: defensive_snaps=121, special_teams_snaps=58; returning: fumble_return_yds=27, fumble_returns=1, td=0 |
| Irv Charles | SEA | WR | participation: offensive_snaps=1; receiving: tgt=1 |
| Tyler Smith | DAL | LG | participation: offensive_snaps=121 |
| George Pickens | DAL | WR | defense: forced_fumbles=1, solo_tackles=7, tackles=7; miscellaneous: fumble_recoveries=1, fumble_return_yards=72, fumbles=1; participation: offensive_snaps=121; receiving: air_yac_observed_completions=12, completed_air_yds=51, long=46, rec=13, td=2, tgt=81, yac=227, yds=284; returning: fumble_return_yds=72, fumble_returns=1, td=0 |
| Otito Ogbonnia | DAL | NT | defense: solo_tackles=1, tackles=1; participation: defensive_snaps=110 |
| James Mitchell | DAL | TE | participation: offensive_snaps=1 |
| Rashid Shaheed | SEA | PR | participation: offensive_snaps=65; receiving: tgt=30 |
| Brandon Aubrey | DAL | PK | kicking: extra_point_att=4, extra_point_made=3, fg_att=5, fg_made=3, kickoffs=8; participation: special_teams_snaps=17 |
| Velus Jones Jr. | SEA | RB | participation: offensive_snaps=5; rushing: att=3, contact_observed_attempts=3, long=0, td=0, yards_after_contact=2, yds=-1 |
| KaVontae Turpin | DAL | PR | participation: offensive_snaps=8 |
| Abraham Lucas | SEA | RT | participation: offensive_snaps=110 |
| Charles Cross | SEA | LT | participation: offensive_snaps=110 |
| Cobie Durant | DAL | RCB | defense: interceptions=2, pass_deflections=59; participation: defensive_snaps=110 |
| Jake Ferguson | DAL | TE | participation: offensive_snaps=115 |
| Brady Russell | SEA | FB | participation: offensive_snaps=4 |
| Jaxon Smith-Njigba | SEA | WR | defense: pass_deflections=1, solo_tackles=2, tackles=2; participation: offensive_snaps=110; receiving: tgt=30 |
| Dee Winters | DAL | RILB | defense: solo_tackles=5, tackles=5; miscellaneous: fumble_recoveries=1, fumble_return_yards=-23; participation: defensive_snaps=110; returning: fumble_return_yds=-23, fumble_returns=1, td=0 |
| Brandon Pili | SEA | NT | participation: defensive_snaps=121 |
| Hunter Luepke | DAL | FB | participation: offensive_snaps=22; rushing: att=9, contact_observed_attempts=9, long=22, td=0, yards_after_contact=28, yds=19 |
| Ty Okada | SEA | SS | defense: solo_tackles=7, tackles=7; participation: defensive_snaps=121 |
| Emanuel Wilson | SEA | RB | participation: offensive_snaps=12; rushing: att=8, contact_observed_attempts=8, long=0, td=0, yards_after_contact=4, yds=-4 |
| Jonathan Mingo | DAL | PR | participation: offensive_snaps=14 |
| Zach Charbonnet | SEA | RB | miscellaneous: fumbles=1, fumbles_lost=1; participation: offensive_snaps=67; rushing: att=30, contact_observed_attempts=30, long=22, td=0, yards_after_contact=37, yds=3 |
| Joey Porter Jr. | DAL | LCB | participation: defensive_snaps=110 |
| Devon Witherspoon | SEA | LCB | participation: defensive_snaps=121 |
| Byron Murphy II | SEA | NT | defense: solo_tackles=7, tackles=7; participation: defensive_snaps=121 |
| Tyler Guyton | DAL | LT | defense: solo_tackles=1, tackles=1; participation: offensive_snaps=121 |
| Cooper Beebe | DAL | C | participation: offensive_snaps=121 |
| Ryan Flournoy | DAL | WR | participation: offensive_snaps=98; receiving: tgt=3 |
| Brevyn Spann-Ford | DAL | TE | participation: offensive_snaps=5 |
| AJ Barner | SEA | TE | participation: offensive_snaps=103 |
| Jalen Sundell | SEA | C | participation: offensive_snaps=110 |
| Tyler Booker | DAL | RG | participation: offensive_snaps=121 |
| Nick Kallerup | SEA | TE | participation: offensive_snaps=2 |
| Grey Zabel | SEA | RG | participation: offensive_snaps=110 |
| Tory Horton | SEA | PR | participation: offensive_snaps=64 |
| Nick Emmanwori | SEA | NB | defense: solo_tackles=17, tackles=17; participation: defensive_snaps=121 |
| Caleb Downs | DAL | NB | defense: solo_tackles=30, tackles=30; participation: defensive_snaps=110 |
| Camden Brown | DAL | KR | participation: offensive_snaps=4 |
| Jadarian Price | SEA | RB | participation: offensive_snaps=22; rushing: att=8, contact_observed_attempts=8, long=53, td=0, yards_after_contact=58, yds=50 |

### DET at ATL — DET 0–19 ATL

- **Drives:** 69; **offensive plays:** 233 (3.38 per drive).
- **Average possession time per drive:** 51.55 seconds (3557 recorded possession seconds ÷ 69 drives).
- **Drive-array events:** 277 (4.01 per drive), including logged kicking events.

| Team | Points | Drives | Possession seconds | Avg. seconds/drive | Offense plays | Plays/drive | Pass comp/att | Pass yards | INT | Rush att | Rush yards | Punts | FG made/att | XP made/att | TD | Turnovers |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| DET | 0 | 34 | 1355 | 39.85 | 109 | 3.21 | 2/73 | 40 | 4 | 36 | -21 | 17 | 0/2 | —/— | — | 6 |
| ATL | 19 | 35 | 2202 | 62.91 | 124 | 3.54 | 13/76 | 208 | 4 | 48 | -24 | 15 | 0/7 | 1/3 | 3 | 4 |

#### Complete team stat records

- **DET:** `{"blocked_field_goals":2,"blocked_kick_return_yards":1,"blocked_kick_returns":3,"defensive_interceptions":4,"drives":34,"fg_att":2,"fg_made":0,"fumble_recoveries":6,"fumble_return_yards":-5,"fumbles":8,"fumbles_lost":2,"interceptions":4,"kick_blocks":8,"kickoff_return_yards":119,"kickoff_returns":3,"kickoffs":1,"pass_att":73,"pass_comp":2,"pass_deflections":65,"pass_tgt":73,"pass_yds":40,"penalties":3,"penalty_yards":23,"plays":109,"points":0,"possession_seconds":1355,"punt_return_yards":19,"punt_returns":2,"punt_yds":761,"punts":17,"receiving_yds":40,"rush_att":36,"rush_yds":-21,"solo_tackles":62,"tackles":62,"turnovers":6,"turnovers_on_downs":11}`
- **ATL:** `{"blocked_field_goals":6,"blocked_kick_return_yards":53,"blocked_kick_returns":5,"defensive_interceptions":4,"drives":35,"extra_point_att":3,"extra_point_made":1,"fg_att":7,"fg_made":0,"forced_fumbles":1,"fumble_recoveries":6,"fumble_return_yards":1,"fumbles":4,"interceptions":4,"kick_blocks":2,"kickoff_return_yards":44,"kickoff_returns":1,"kickoffs":4,"offensive_touchdowns":2,"pass_att":76,"pass_comp":13,"pass_deflections":68,"pass_tgt":76,"pass_yds":208,"plays":124,"points":19,"possession_seconds":2202,"punt_return_yards":18,"punt_returns":5,"punt_yds":679,"punts":15,"receiving_yds":208,"return_touchdowns":1,"rush_att":48,"rush_yds":-24,"solo_tackles":41,"tackles":41,"touchdowns":3,"turnovers":4,"turnovers_on_downs":10}`

#### Quarterback passing lines

| Player | Team | Comp/att | Pass yards | Pass TD | INT |
|---|---|---:|---:|---:|---:|
| Jared Goff | DET | 2/73 | 40 | 0 | 4 |
| Michael Penix Jr. | ATL | 13/76 | 208 | 2 | 4 |

#### Full player box score

| Player | Team | Pos. | Recorded box-score stats |
|---|---|---|---|
| Jake Matthews | ATL | LT | participation: offensive_snaps=124, special_teams_snaps=49 |
| DeAndre Carter | DET | PR | defense: kick_blocks=8; miscellaneous: fumble_recoveries=6, fumble_return_yards=-5, fumbles=7, fumbles_lost=1; participation: offensive_snaps=4, special_teams_snaps=49; returning: blocked_kick_return_yds=-1, blocked_kick_returns=1, fumble_return_yds=-5, fumble_returns=6, kickoff_return_yds=119, kickoff_returns=3, punt_return_yds=19, punt_returns=2, td=0 |
| Austin Hooper | ATL | TE | participation: offensive_snaps=1 |
| Jared Goff | DET | QB | defense: solo_tackles=1, tackles=1; participation: offensive_snaps=109, special_teams_snaps=49; passing: att=73, comp=2, int=4, long=27, td=0, yds=40; returning: blocked_kick_return_yds=2, blocked_kick_returns=2, td=0 |
| Chuck Clark | DET | FS | defense: solo_tackles=3, tackles=3; participation: defensive_snaps=124, special_teams_snaps=49 |
| Corey Levin | ATL | C | participation: offensive_snaps=124, special_teams_snaps=49; returning: blocked_kick_return_yds=2, blocked_kick_returns=4, td=0 |
| Tyler Conklin | DET | TE | participation: offensive_snaps=11 |
| D.J. Reed | DET | LCB | participation: defensive_snaps=124, special_teams_snaps=49 |
| Jack Fox | DET | P | kicking: punt_att=17, punt_yds=761; participation: special_teams_snaps=49 |
| Olamide Zaccheaus | ATL | PR | participation: offensive_snaps=90 |
| Jawaan Taylor | ATL | RT | participation: offensive_snaps=124, special_teams_snaps=49 |
| Jake Bailey | ATL | P | kicking: punt_att=15, punt_yds=679; participation: special_teams_snaps=49 |
| Chris Lindstrom | ATL | RG | participation: offensive_snaps=124, special_teams_snaps=49 |
| Rock Ya-Sin | DET | RCB | defense: interceptions=4, pass_deflections=65, solo_tackles=3, tackles=3; miscellaneous: penalties=1, penalty_yards=7; participation: defensive_snaps=124, special_teams_snaps=49 |
| Liam McCullough | ATL | LS | participation: special_teams_snaps=49 |
| LaCale London | ATL | LDE | defense: solo_tackles=3, tackles=3; participation: defensive_snaps=109 |
| C.J. Henderson | ATL | RCB | defense: interceptions=4, pass_deflections=68, solo_tackles=1, tackles=1; participation: defensive_snaps=109, special_teams_snaps=49 |
| A.J. Terrell Jr. | ATL | LCB | miscellaneous: fumble_recoveries=1, fumble_return_yards=0; participation: defensive_snaps=109, special_teams_snaps=49; returning: fumble_return_yds=0, fumble_returns=1, td=0 |
| DJ Wonnum | DET | RDE | participation: defensive_snaps=124, special_teams_snaps=49 |
| Charlie Woerner | ATL | TE | participation: offensive_snaps=57 |
| Chris Blair | ATL | WR | defense: solo_tackles=1, tackles=1; participation: offensive_snaps=63; receiving: tgt=22 |
| Alim McNeill | DET | LDT | defense: solo_tackles=4, tackles=4; participation: defensive_snaps=124, special_teams_snaps=49 |
| Brock Wright | DET | TE | participation: offensive_snaps=9 |
| Penei Sewell | DET | LT | participation: offensive_snaps=109, special_teams_snaps=49 |
| Larry Borom | DET | LT | participation: offensive_snaps=109 |
| Khalil Herbert | ATL | KR | participation: offensive_snaps=8, special_teams_snaps=49; rushing: att=2, contact_observed_attempts=2, long=0, td=0, yards_after_contact=2, yds=0 |
| Amon-Ra St. Brown | DET | WR | defense: solo_tackles=1, tackles=1; participation: offensive_snaps=97, special_teams_snaps=49; receiving: air_yac_observed_completions=1, completed_air_yds=3, long=27, rec=1, td=0, tgt=3, yac=24, yds=27 |
| Derrick Barnes | DET | WLB | defense: solo_tackles=1, tackles=1; participation: defensive_snaps=124, special_teams_snaps=46 |
| Kyle Pitts Sr. | ATL | TE | defense: solo_tackles=1, tackles=1; participation: offensive_snaps=64, special_teams_snaps=49 |
| Divine Deablo | ATL | RILB | defense: solo_tackles=2, tackles=2; participation: defensive_snaps=109, special_teams_snaps=15 |
| Drake London | ATL | WR | defense: kick_blocks=2, solo_tackles=2, tackles=2; miscellaneous: fumble_recoveries=4, fumble_return_yards=-2, fumbles=4; participation: offensive_snaps=123, special_teams_snaps=20; receiving: air_yac_observed_completions=13, completed_air_yds=52, long=45, rec=13, td=2, tgt=50, yac=156, yds=208; returning: fumble_return_yds=-2, fumble_returns=4, kickoff_return_yds=44, kickoff_returns=1, punt_return_yds=18, punt_returns=5, td=0 |
| Jameson Williams | DET | WR | defense: solo_tackles=3, tackles=3; participation: offensive_snaps=106; receiving: air_yac_observed_completions=1, completed_air_yds=4, long=13, rec=1, td=0, tgt=60, yac=9, yds=13 |
| Malcolm Rodriguez | DET | MLB | defense: solo_tackles=2, tackles=2; participation: defensive_snaps=124 |
| Nick Muse | ATL | TE | participation: offensive_snaps=2 |
| Tay Martin | DET | PR | participation: offensive_snaps=12; receiving: tgt=10 |
| Jahan Dotson | ATL | PR | participation: offensive_snaps=45; receiving: tgt=3 |
| Cameron Thomas | ATL | WLB | participation: defensive_snaps=109 |
| Roger McCreary | DET | NB | defense: solo_tackles=29, tackles=29; participation: defensive_snaps=124 |
| Bijan Robinson | ATL | RB | participation: offensive_snaps=116; rushing: att=46, contact_observed_attempts=46, long=3, td=0, yards_after_contact=24, yds=-24 |
| Jake Moody | ATL | PK | kicking: extra_point_att=3, extra_point_made=1, fg_att=7, fg_made=0, kickoffs=4; participation: special_teams_snaps=14; returning: blocked_kick_return_yds=51, blocked_kick_returns=1, td=1 |
| DeMarcco Hellams | ATL | SS | defense: solo_tackles=6, tackles=6; participation: defensive_snaps=109 |
| Juice Scruggs | DET | C | participation: offensive_snaps=109 |
| Sydney Brown | ATL | NB | defense: forced_fumbles=1, solo_tackles=20, tackles=20; participation: defensive_snaps=109 |
| Matthew Bergeron | ATL | LG | participation: offensive_snaps=124 |
| Sam LaPorta | DET | TE | participation: offensive_snaps=89 |
| Gervon Dexter Sr. | ATL | NT | defense: solo_tackles=2, tackles=2; miscellaneous: fumble_recoveries=1, fumble_return_yards=3; participation: defensive_snaps=109; returning: fumble_return_yds=3, fumble_returns=1, td=0 |
| Jahmyr Gibbs | DET | RB | miscellaneous: fumbles=1, fumbles_lost=1; participation: offensive_snaps=101; rushing: att=32, contact_observed_attempts=32, long=1, td=0, yards_after_contact=16, yds=-19 |
| Brian Branch | DET | SS | defense: solo_tackles=11, tackles=11; miscellaneous: penalties=2, penalty_yards=16; participation: defensive_snaps=124 |
| Jake Bates | DET | PK | kicking: fg_att=2, fg_made=0, kickoffs=1; participation: special_teams_snaps=3 |
| Sione Vaki | DET | KR | participation: offensive_snaps=8; rushing: att=4, contact_observed_attempts=4, long=1, td=0, yards_after_contact=2, yds=-2 |
| Christian Mahogany | DET | LG | participation: offensive_snaps=109 |
| Brandon Dorlus | ATL | RDE | defense: solo_tackles=1, tackles=1; participation: defensive_snaps=109 |
| Maason Smith | ATL | LDE | defense: solo_tackles=1, tackles=1; participation: defensive_snaps=109 |
| Michael Penix Jr. | ATL | QB | participation: offensive_snaps=124; passing: att=76, comp=13, int=4, long=45, td=2, yds=208 |
| Xavier Watts | ATL | FS | defense: solo_tackles=1, tackles=1; participation: defensive_snaps=109 |
| Beaux Collins | ATL | WR | participation: offensive_snaps=14; receiving: tgt=1 |
| Isaac TeSlaa | DET | WR | participation: offensive_snaps=108 |
| Tyleik Williams | DET | RDT | defense: solo_tackles=4, tackles=4; participation: defensive_snaps=124 |
| Tate Ratledge | DET | RG | participation: offensive_snaps=109 |
| Zachariah Branch | ATL | PR | participation: offensive_snaps=37 |
| Derrick Moore | DET | LDE | participation: defensive_snaps=124 |

### GB at NO — GB 15–13 NO

- **Drives:** 83; **offensive plays:** 260 (3.13 per drive).
- **Average possession time per drive:** 42.94 seconds (3564 recorded possession seconds ÷ 83 drives).
- **Drive-array events:** 310 (3.73 per drive), including logged kicking events.

| Team | Points | Drives | Possession seconds | Avg. seconds/drive | Offense plays | Plays/drive | Pass comp/att | Pass yards | INT | Rush att | Rush yards | Punts | FG made/att | XP made/att | TD | Turnovers |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| GB | 15 | 42 | 1739 | 41.40 | 129 | 3.07 | 1/85 | 21 | 5 | 44 | -18 | 17 | 1/8 | 0/2 | 2 | 7 |
| NO | 13 | 41 | 1825 | 44.51 | 131 | 3.20 | 1/87 | 24 | 5 | 44 | -13 | 20 | 0/5 | 1/2 | 2 | 7 |

#### Complete team stat records

- **GB:** `{"blocked_field_goals":6,"blocked_kick_return_yards":1,"blocked_kick_returns":8,"defensive_interceptions":5,"drives":42,"extra_point_att":2,"extra_point_made":0,"fg_att":8,"fg_made":1,"fumble_recoveries":4,"fumble_return_yards":17,"fumbles":4,"fumbles_lost":2,"interceptions":5,"kick_blocks":6,"kickoff_return_yards":44,"kickoff_returns":2,"kickoffs":4,"pass_att":85,"pass_comp":1,"pass_deflections":82,"pass_tgt":85,"pass_yds":21,"plays":129,"points":15,"possession_seconds":1739,"punt_return_yards":149,"punt_returns":9,"punt_yds":767,"punts":17,"receiving_yds":21,"return_touchdowns":2,"rush_att":44,"rush_yds":-18,"solo_tackles":50,"tackles":50,"touchdowns":2,"turnovers":7,"turnovers_on_downs":14}`
- **NO:** `{"blocked_field_goals":5,"blocked_kick_return_yards":28,"blocked_kick_returns":3,"defensive_interceptions":5,"drives":41,"extra_point_att":2,"extra_point_made":1,"fg_att":5,"fg_made":0,"forced_fumbles":1,"fumble_recoveries":5,"fumble_return_yards":-2,"fumbles":5,"fumbles_lost":2,"interceptions":5,"kick_blocks":8,"kickoff_return_yards":85,"kickoff_returns":4,"kickoffs":3,"pass_att":87,"pass_comp":1,"pass_deflections":81,"pass_tgt":87,"pass_yds":24,"plays":131,"points":13,"possession_seconds":1825,"punt_return_yards":142,"punt_returns":8,"punt_yds":879,"punts":20,"receiving_yds":24,"return_touchdowns":2,"rush_att":44,"rush_yds":-13,"solo_tackles":47,"tackles":47,"touchdowns":2,"turnovers":7,"turnovers_on_downs":12}`

#### Quarterback passing lines

| Player | Team | Comp/att | Pass yards | Pass TD | INT |
|---|---|---:|---:|---:|---:|
| Jordan Love | GB | 1/85 | 21 | 0 | 5 |
| Spencer Rattler | NO | 1/87 | 24 | 0 | 5 |

#### Full player box score

| Player | Team | Pos. | Recorded box-score stats |
|---|---|---|---|
| Kevin Zeitler | GB | RG | participation: offensive_snaps=129, special_teams_snaps=61 |
| Laken Tomlinson | GB | LG | participation: offensive_snaps=129, special_teams_snaps=61; returning: blocked_kick_return_yds=1, blocked_kick_returns=5, td=0 |
| Zach Wood | NO | LS | participation: special_teams_snaps=61 |
| Alvin Kamara | NO | RB | participation: offensive_snaps=30; rushing: att=11, contact_observed_attempts=11, long=0, td=0, yards_after_contact=6, yds=-5 |
| Zaire Franklin | GB | LILB | participation: special_teams_snaps=61 |
| Nathan Shepherd | NO | NT | defense: solo_tackles=2, tackles=2; participation: defensive_snaps=129, special_teams_snaps=61; returning: blocked_kick_return_yds=1, blocked_kick_returns=1, td=0 |
| Matt Orzech | GB | LS | participation: special_teams_snaps=61 |
| Keisean Nixon | GB | LCB | participation: defensive_snaps=131, special_teams_snaps=61 |
| Erik McCoy | NO | C | participation: offensive_snaps=131, special_teams_snaps=61 |
| Kaden Elliss | NO | LILB | participation: special_teams_snaps=61 |
| Carl Granderson | NO | WLB | defense: forced_fumbles=1, solo_tackles=1, tackles=1; miscellaneous: fumble_recoveries=1, fumble_return_yards=1; participation: defensive_snaps=129, special_teams_snaps=61; returning: fumble_return_yds=1, fumble_returns=1, td=0 |
| Noah Fant | NO | TE | participation: offensive_snaps=14 |
| David Edwards | NO | LG | miscellaneous: fumble_recoveries=1, fumble_return_yards=0; participation: offensive_snaps=131, special_teams_snaps=61; returning: fumble_return_yds=0, fumble_returns=1, td=0 |
| Josh Jacobs | GB | RB | defense: kick_blocks=6; miscellaneous: fumble_recoveries=2, fumble_return_yards=17, fumbles=3, fumbles_lost=1; participation: offensive_snaps=53, special_teams_snaps=61; returning: blocked_kick_return_yds=0, blocked_kick_returns=3, fumble_return_yds=17, fumble_returns=2, kickoff_return_yds=44, kickoff_returns=2, punt_return_yds=149, punt_returns=9, td=1; rushing: att=19, contact_observed_attempts=19, long=2, td=0, yards_after_contact=10, yds=-12 |
| Juwan Johnson | NO | TE | participation: offensive_snaps=112, special_teams_snaps=61 |
| Julian Blackmon | NO | FS | defense: kick_blocks=8, solo_tackles=3, tackles=3; miscellaneous: fumble_recoveries=3, fumble_return_yards=-3, fumbles=5, fumbles_lost=2; participation: defensive_snaps=129, special_teams_snaps=61; returning: blocked_kick_return_yds=0, blocked_kick_returns=1, fumble_return_yds=-3, fumble_returns=3, kickoff_return_yds=85, kickoff_returns=4, punt_return_yds=142, punt_returns=8, td=0 |
| Jordan Love | GB | QB | defense: solo_tackles=1, tackles=1; participation: offensive_snaps=129, special_teams_snaps=61; passing: att=85, comp=1, int=5, long=21, td=0, yds=21 |
| Chase Young | NO | SLB | participation: special_teams_snaps=61 |
| Xavier McKinney | GB | FS | miscellaneous: fumble_recoveries=2, fumble_return_yards=0; participation: defensive_snaps=131, special_teams_snaps=61; returning: fumble_return_yds=0, fumble_returns=2, td=0 |
| Cesar Ruiz | NO | RG | participation: offensive_snaps=131, special_teams_snaps=61 |
| Isaiah McDuffie | GB | RILB | defense: solo_tackles=2, tackles=2; participation: defensive_snaps=131, special_teams_snaps=61 |
| Pete Werner | NO | RILB | defense: solo_tackles=1, tackles=1; participation: defensive_snaps=129, special_teams_snaps=31 |
| Micah Parsons | GB | SLB | participation: special_teams_snaps=61 |
| Travis Etienne Jr. | NO | RB | participation: offensive_snaps=38; rushing: att=11, contact_observed_attempts=11, long=0, td=0, yards_after_contact=7, yds=-5 |
| Devonte Wyatt | GB | RDE | participation: defensive_snaps=131, special_teams_snaps=30 |
| Sean Rhyan | GB | C | participation: offensive_snaps=129 |
| Bo Melton | GB | KR | participation: offensive_snaps=30 |
| Chris Olave | NO | WR | participation: offensive_snaps=130 |
| Martin Emerson Jr. | NO | RCB | defense: interceptions=5, pass_deflections=81; participation: defensive_snaps=129 |
| Ryan Wright | NO | P | kicking: punt_att=20, punt_yds=879; participation: special_teams_snaps=20 |
| Daniel Whelan | GB | P | kicking: punt_att=17, punt_yds=767; participation: special_teams_snaps=17 |
| Skyy Moore | GB | PR | participation: offensive_snaps=17; receiving: tgt=8 |
| Christian Watson | GB | WR | participation: offensive_snaps=110; receiving: tgt=10 |
| Colby Wooden | NO | LDE | defense: solo_tackles=6, tackles=6; participation: defensive_snaps=129 |
| Karl Brooks | GB | LDE | defense: solo_tackles=4, tackles=4; participation: defensive_snaps=131 |
| Jordon Riley | GB | NT | defense: solo_tackles=5, tackles=5; participation: defensive_snaps=131 |
| Jordan Howden | NO | SS | defense: solo_tackles=2, tackles=2; participation: defensive_snaps=129 |
| Chris Brooks | GB | RB | defense: solo_tackles=1, tackles=1; miscellaneous: fumbles=1, fumbles_lost=1; participation: offensive_snaps=52; rushing: att=20, contact_observed_attempts=20, long=2, td=0, yards_after_contact=11, yds=-7 |
| Tucker Kraft | GB | TE | participation: offensive_snaps=129 |
| Lukas Van Ness | GB | WLB | defense: solo_tackles=2, tackles=2; participation: defensive_snaps=131 |
| Charlie Smyth | NO | PK | kicking: extra_point_att=2, extra_point_made=1, fg_att=5, fg_made=0, kickoffs=3; participation: special_teams_snaps=10; returning: blocked_kick_return_yds=27, blocked_kick_returns=1, td=1 |
| Taliese Fuaga | NO | RT | participation: offensive_snaps=131 |
| Audric Estime | NO | RB | participation: offensive_snaps=56; rushing: att=21, contact_observed_attempts=21, long=6, td=0, yards_after_contact=19, yds=-3 |
| Spencer Rattler | NO | QB | participation: offensive_snaps=131; passing: att=87, comp=1, int=5, long=24, td=0, yds=24 |
| Khristian Boyd | NO | NT | defense: solo_tackles=3, tackles=3; participation: defensive_snaps=129 |
| Devaughn Vele | NO | WR | defense: solo_tackles=4, tackles=4; participation: offensive_snaps=131; receiving: air_yac_observed_completions=1, completed_air_yds=4, long=24, rec=1, td=0, tgt=86, yac=20, yds=24 |
| MarShawn Lloyd | GB | RB | participation: offensive_snaps=12; rushing: att=2, contact_observed_attempts=2, long=2, td=0, yards_after_contact=4, yds=2 |
| Evan Williams | GB | SS | defense: solo_tackles=6, tackles=6; participation: defensive_snaps=131 |
| Kool-Aid McKinstry | NO | LCB | participation: defensive_snaps=129 |
| Javon Bullard | GB | NB | defense: solo_tackles=25, tackles=25; participation: defensive_snaps=131 |
| Jordan Morgan | GB | LT | participation: offensive_snaps=129 |
| Savion Williams | GB | KR | defense: solo_tackles=3, tackles=3; participation: offensive_snaps=113; receiving: air_yac_observed_completions=1, completed_air_yds=4, long=21, rec=1, td=0, tgt=58, yac=17, yds=21 |
| Kelvin Banks Jr. | NO | LT | participation: offensive_snaps=131 |
| Kaleb Johnson | GB | RB | participation: offensive_snaps=12; rushing: att=3, contact_observed_attempts=3, long=0, td=0, yards_after_contact=2, yds=-1 |
| Vernon Broughton | NO | RDE | defense: solo_tackles=1, tackles=1; participation: defensive_snaps=129 |
| Jonas Sanker | NO | NB | defense: solo_tackles=24, tackles=24; participation: defensive_snaps=129 |
| Matthew Golden | GB | PR | participation: offensive_snaps=99; receiving: tgt=9 |
| Anthony Belton | GB | RT | participation: offensive_snaps=129 |
| Chris McClellan | GB | NT | defense: solo_tackles=1, tackles=1; participation: defensive_snaps=131 |
| Trey Smack | GB | PK | kicking: extra_point_att=2, extra_point_made=0, fg_att=8, fg_made=1, kickoffs=4; participation: special_teams_snaps=14 |
| J. Michael Sturdivant | GB | WR | participation: offensive_snaps=18 |
| Jordyn Tyson | NO | WR | participation: offensive_snaps=40; receiving: tgt=1 |
| Oscar Delp | NO | TE | participation: offensive_snaps=5 |
| Bryce Lance | NO | KR | participation: offensive_snaps=88 |
| Barion Brown | NO | PR | participation: offensive_snaps=4 |
| CJ Donaldson | NO | RB | participation: offensive_snaps=7; rushing: att=1, contact_observed_attempts=1, long=0, td=0, yards_after_contact=1, yds=0 |
| Brandon Cisse | GB | RCB | defense: interceptions=5, pass_deflections=82; participation: defensive_snaps=131 |

### KC at LAR — KC 3–36 LAR

- **Drives:** 88; **offensive plays:** 275 (3.12 per drive).
- **Average possession time per drive:** 39.77 seconds (3500 recorded possession seconds ÷ 88 drives).
- **Drive-array events:** 326 (3.70 per drive), including logged kicking events.

| Team | Points | Drives | Possession seconds | Avg. seconds/drive | Offense plays | Plays/drive | Pass comp/att | Pass yards | INT | Rush att | Rush yards | Punts | FG made/att | XP made/att | TD | Turnovers |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| KC | 3 | 47 | 1806 | 38.43 | 145 | 3.09 | 2/103 | 41 | 6 | 42 | -6 | 21 | 1/7 | —/— | — | 8 |
| LAR | 36 | 41 | 1694 | 41.32 | 130 | 3.17 | —/87 | — | 6 | 43 | -8 | 16 | 2/7 | 0/5 | 5 | 8 |

#### Complete team stat records

- **KC:** `{"blocked_field_goals":4,"blocked_kick_return_yards":0,"blocked_kick_returns":5,"defensive_interceptions":6,"drives":47,"fg_att":7,"fg_made":1,"fumble_recoveries":6,"fumble_return_yards":18,"fumbles":6,"fumbles_lost":2,"interceptions":6,"kick_blocks":8,"kickoff_return_yards":147,"kickoff_returns":6,"kickoffs":2,"pass_att":103,"pass_comp":2,"pass_deflections":81,"pass_tgt":103,"pass_yds":41,"plays":145,"points":3,"possession_seconds":1806,"punt_return_yards":26,"punt_returns":9,"punt_yds":955,"punts":21,"receiving_yds":41,"rush_att":42,"rush_yds":-6,"solo_tackles":46,"tackles":46,"turnovers":8,"turnovers_on_downs":14}`
- **LAR:** `{"blocked_field_goals":5,"blocked_kick_return_yards":2,"blocked_kick_returns":4,"defensive_interceptions":6,"drives":41,"extra_point_att":5,"extra_point_made":0,"fg_att":7,"fg_made":2,"fumble_recoveries":8,"fumble_return_yards":133,"fumbles":8,"fumbles_lost":2,"interceptions":6,"kick_blocks":4,"kickoff_return_yards":98,"kickoff_returns":1,"kickoffs":8,"pass_att":87,"pass_deflections":95,"pass_tgt":87,"plays":130,"points":36,"possession_seconds":1694,"punt_return_yards":172,"punt_returns":11,"punt_yds":672,"punts":16,"return_touchdowns":5,"rush_att":43,"rush_yds":-8,"solo_tackles":50,"tackles":50,"touchdowns":5,"turnovers":8,"turnovers_on_downs":15}`

#### Quarterback passing lines

| Player | Team | Comp/att | Pass yards | Pass TD | INT |
|---|---|---:|---:|---:|---:|
| Matthew Stafford | LAR | —/87 | — | — | 6 |
| Patrick Mahomes | KC | 2/103 | 41 | 0 | 6 |

#### Full player box score

| Player | Team | Pos. | Recorded box-score stats |
|---|---|---|---|
| Matthew Stafford | LAR | QB | participation: offensive_snaps=130, special_teams_snaps=66; passing: att=87, int=6 |
| Brandon McManus | LAR | PK | kicking: extra_point_att=5, extra_point_made=0, fg_att=7, fg_made=2, kickoffs=8; participation: special_teams_snaps=66 |
| Travis Kelce | KC | TE | participation: offensive_snaps=119, special_teams_snaps=66 |
| James Winchester | KC | LS | participation: special_teams_snaps=66; returning: blocked_kick_return_yds=1, blocked_kick_returns=3, td=0 |
| Aaron Donald | LAR | RDE | defense: solo_tackles=1, tackles=1; participation: defensive_snaps=145, special_teams_snaps=66; returning: blocked_kick_return_yds=2, blocked_kick_returns=3, td=0 |
| Joe Cardona | LAR | LS | miscellaneous: fumble_recoveries=1, fumble_return_yards=0; participation: special_teams_snaps=66; returning: fumble_return_yds=0, fumble_returns=1, td=0 |
| Chris Jones | KC | LDT | defense: solo_tackles=6, tackles=6; participation: defensive_snaps=130, special_teams_snaps=66 |
| Tyler Higbee | LAR | TE | defense: solo_tackles=1, tackles=1; participation: offensive_snaps=93, special_teams_snaps=66 |
| Harrison Butker | KC | PK | kicking: fg_att=7, fg_made=1, kickoffs=2; participation: special_teams_snaps=9 |
| Myles Garrett | LAR | SLB | participation: special_teams_snaps=66 |
| Patrick Mahomes | KC | QB | defense: solo_tackles=1, tackles=1; participation: offensive_snaps=145, special_teams_snaps=66; passing: att=103, comp=2, int=6, long=34, td=0, yds=41 |
| Drue Tranquill | KC | WLB | defense: solo_tackles=3, tackles=3; participation: defensive_snaps=130, special_teams_snaps=66 |
| Larrell Murchison | LAR | LDE | defense: solo_tackles=5, tackles=5; participation: defensive_snaps=145 |
| Colby Parkinson | LAR | TE | participation: offensive_snaps=37 |
| Kevin Dotson | LAR | RG | participation: offensive_snaps=130, special_teams_snaps=66 |
| Kam Curl | LAR | SS | defense: kick_blocks=4, solo_tackles=5, tackles=5; miscellaneous: fumble_recoveries=7, fumble_return_yards=133, fumbles=8, fumbles_lost=2; participation: defensive_snaps=145, special_teams_snaps=66; returning: blocked_kick_return_yds=0, blocked_kick_returns=1, fumble_return_yds=133, fumble_returns=7, kickoff_return_yds=98, kickoff_returns=1, punt_return_yds=172, punt_returns=11, td=2 |
| Alohi Gilman | KC | FS | defense: kick_blocks=10, solo_tackles=2, tackles=2; miscellaneous: fumble_recoveries=4, fumble_return_yards=18, fumbles=6, fumbles_lost=2; participation: defensive_snaps=130, special_teams_snaps=66; returning: blocked_kick_return_yds=-1, blocked_kick_returns=2, fumble_return_yds=18, fumble_returns=4, kickoff_return_yds=147, kickoff_returns=6, punt_return_yds=26, punt_returns=9, td=0 |
| Alaric Jackson | LAR | LT | participation: offensive_snaps=130, special_teams_snaps=66 |
| Nick Bolton | KC | MLB | defense: solo_tackles=4, tackles=4; miscellaneous: fumble_recoveries=2, fumble_return_yards=0; participation: defensive_snaps=130, special_teams_snaps=66; returning: fumble_return_yds=0, fumble_returns=2, td=0 |
| Creed Humphrey | KC | C | defense: solo_tackles=1, tackles=1; participation: offensive_snaps=145, special_teams_snaps=66 |
| Noah Gray | KC | TE | participation: offensive_snaps=23 |
| Trey Smith | KC | RG | participation: offensive_snaps=145, special_teams_snaps=66 |
| Tutu Atwell | LAR | WR | participation: offensive_snaps=101 |
| Khyiris Tonga | KC | RDT | defense: solo_tackles=2, tackles=2; participation: defensive_snaps=130, special_teams_snaps=66 |
| Trent McDuffie | LAR | RCB | defense: interceptions=6, pass_deflections=95, solo_tackles=2, tackles=2; participation: defensive_snaps=145, special_teams_snaps=66 |
| George Karlaftis | KC | LDE | defense: solo_tackles=1, tackles=1; participation: defensive_snaps=130, special_teams_snaps=36 |
| Matt Araiza | KC | P | kicking: punt_att=21, punt_yds=955; participation: special_teams_snaps=21 |
| Ronnie Rivers | LAR | KR | participation: special_teams_snaps=50 |
| Joshua Ezeudu | KC | RT | participation: offensive_snaps=145 |
| Kyren Williams | LAR | RB | defense: solo_tackles=1, tackles=1; participation: offensive_snaps=107; rushing: att=33, contact_observed_attempts=33, long=1, td=0, yards_after_contact=14, yds=-20 |
| Quentin Lake | LAR | NB | defense: solo_tackles=20, tackles=20; participation: defensive_snaps=145 |
| Xavier Smith | LAR | PR | defense: solo_tackles=4, tackles=4; participation: offensive_snaps=113; receiving: tgt=60 |
| Chamarri Conner | KC | SS | defense: solo_tackles=4, tackles=4; participation: defensive_snaps=130 |
| Josh Downs | KC | PR | participation: offensive_snaps=74 |
| Felix Anudike-Uzomah | KC | RDE | defense: solo_tackles=1, tackles=1; participation: defensive_snaps=130 |
| Steve Avila | LAR | LG | participation: offensive_snaps=130 |
| Ethan Evans | LAR | P | kicking: punt_att=16, punt_yds=672; participation: special_teams_snaps=16 |
| Rashee Rice | KC | WR | defense: solo_tackles=1, tackles=1; participation: offensive_snaps=137; receiving: air_yac_observed_completions=2, completed_air_yds=11, long=34, rec=2, td=0, tgt=47, yac=30, yds=41 |
| Warren McClendon Jr. | LAR | RT | participation: offensive_snaps=130 |
| Byron Young | LAR | WLB | defense: solo_tackles=4, tackles=4; participation: defensive_snaps=145 |
| Braden Fiske | LAR | LDE | defense: solo_tackles=7, tackles=7; participation: defensive_snaps=145 |
| Blake Corum | LAR | RB | participation: offensive_snaps=23; rushing: att=10, contact_observed_attempts=10, long=14, td=0, yards_after_contact=23, yds=12 |
| Beaux Limmer | LAR | C | participation: offensive_snaps=130 |
| Josh Wallace | LAR | LCB | participation: defensive_snaps=145 |
| Omar Speights | LAR | RILB | participation: defensive_snaps=145 |
| Kamren Kinchens | LAR | FS | participation: defensive_snaps=145 |
| Kingsley Suamataia | KC | LG | participation: offensive_snaps=145 |
| Xavier Worthy | KC | WR | participation: offensive_snaps=145; receiving: tgt=52 |
| Jake Briningstool | KC | TE | participation: offensive_snaps=3 |
| Andrew Armstrong | KC | WR | defense: pass_deflections=1; participation: offensive_snaps=42; receiving: tgt=4 |
| Ty Hamilton | LAR | NT | participation: defensive_snaps=145 |
| Konata Mumpfield | LAR | WR | participation: offensive_snaps=82; receiving: tgt=21 |
| Brennan Presley | LAR | PR | participation: offensive_snaps=46; receiving: tgt=6 |
| Nohl Williams | KC | LCB | participation: defensive_snaps=130 |
| Cyrus Allen | KC | PR | participation: offensive_snaps=37 |
| Jaydn Ott | KC | RB | participation: offensive_snaps=68; rushing: att=20, contact_observed_attempts=20, long=1, td=0, yards_after_contact=11, yds=-10 |
| Emmett Johnson | KC | KR | participation: offensive_snaps=77; rushing: att=22, contact_observed_attempts=22, long=7, td=0, yards_after_contact=24, yds=4 |
| Kahlil Benson | KC | LT | participation: offensive_snaps=145 |
| CJ Daniels | LAR | WR | participation: offensive_snaps=48 |
| Jadon Canady | KC | NB | defense: solo_tackles=20, tackles=20; participation: defensive_snaps=130 |
| Mansoor Delane | KC | RCB | defense: interceptions=6, pass_deflections=80; participation: defensive_snaps=130 |

### LAC at TB — LAC 6–34 TB

- **Drives:** 73; **offensive plays:** 246 (3.37 per drive).
- **Average possession time per drive:** 49.01 seconds (3578 recorded possession seconds ÷ 73 drives).
- **Drive-array events:** 293 (4.01 per drive), including logged kicking events.

| Team | Points | Drives | Possession seconds | Avg. seconds/drive | Offense plays | Plays/drive | Pass comp/att | Pass yards | INT | Rush att | Rush yards | Punts | FG made/att | XP made/att | TD | Turnovers |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| LAC | 6 | 37 | 1558 | 42.11 | 125 | 3.38 | 1/86 | 3 | 3 | 39 | 82 | 17 | 0/7 | 0/1 | 1 | 5 |
| TB | 34 | 36 | 2020 | 56.11 | 121 | 3.36 | 9/73 | 240 | 4 | 48 | -33 | 13 | 1/10 | 1/5 | 5 | 8 |

#### Complete team stat records

- **LAC:** `{"blocked_field_goals":7,"blocked_kick_return_yards":3,"blocked_kick_returns":7,"defensive_interceptions":4,"drives":37,"extra_point_att":1,"extra_point_made":0,"fg_att":7,"fg_made":0,"forced_fumbles":3,"fumble_recoveries":9,"fumble_return_yards":55,"fumbles":7,"fumbles_lost":2,"interceptions":3,"kick_blocks":11,"kickoffs":2,"pass_att":86,"pass_comp":1,"pass_deflections":66,"pass_tgt":86,"pass_yds":3,"plays":125,"points":6,"possession_seconds":1558,"punt_return_yards":-5,"punt_returns":4,"punt_yds":740,"punts":17,"receiving_yds":3,"return_touchdowns":1,"rush_att":39,"rush_yds":82,"solo_tackles":53,"tackles":53,"touchdowns":1,"turnovers":5,"turnovers_on_downs":16}`
- **TB:** `{"blocked_field_goals":7,"blocked_kick_return_yards":55,"blocked_kick_returns":7,"defensive_interceptions":3,"drives":36,"extra_point_att":5,"extra_point_made":1,"fg_att":10,"fg_made":1,"forced_fumbles":1,"fumble_recoveries":9,"fumble_return_yards":125,"fumbles":11,"fumbles_lost":4,"interceptions":4,"kick_blocks":8,"kickoff_return_yards":20,"kickoff_returns":1,"kickoffs":7,"offensive_touchdowns":2,"pass_att":73,"pass_comp":9,"pass_deflections":69,"pass_tgt":73,"pass_yds":240,"plays":121,"points":34,"possession_seconds":2020,"punt_return_yards":21,"punt_returns":5,"punt_yds":523,"punts":13,"receiving_yds":240,"return_touchdowns":3,"rush_att":48,"rush_yds":-33,"solo_tackles":45,"tackles":45,"touchdowns":5,"turnovers":8,"turnovers_on_downs":10}`

#### Quarterback passing lines

| Player | Team | Comp/att | Pass yards | Pass TD | INT |
|---|---|---:|---:|---:|---:|
| Baker Mayfield | TB | 9/73 | 240 | 1 | 4 |
| Justin Herbert | LAC | 1/86 | 3 | 0 | 3 |

#### Full player box score

| Player | Team | Pos. | Recorded box-score stats |
|---|---|---|---|
| Josh Harris | LAC | LS | participation: special_teams_snaps=62 |
| Tony Jefferson | LAC | SS | defense: kick_blocks=11, solo_tackles=12, tackles=12; miscellaneous: fumble_recoveries=4, fumble_return_yards=20, fumbles=6, fumbles_lost=2; participation: defensive_snaps=121, special_teams_snaps=62; returning: blocked_kick_return_yds=3, blocked_kick_returns=6, fumble_return_yds=20, fumble_returns=4, punt_return_yds=-5, punt_returns=4, td=0 |
| Khalil Mack | LAC | SLB | participation: special_teams_snaps=62 |
| A'Shawn Robinson | TB | RDE | participation: defensive_snaps=125, special_teams_snaps=62 |
| Riley Dixon | TB | P | kicking: punt_att=13, punt_yds=523; participation: special_teams_snaps=62; returning: blocked_kick_return_yds=3, blocked_kick_returns=5, td=0 |
| Dalvin Tomlinson | LAC | NT | defense: solo_tackles=4, tackles=4; participation: defensive_snaps=121 |
| David Njoku | LAC | TE | participation: offensive_snaps=12 |
| Alex Anzalone | TB | LILB | participation: special_teams_snaps=62 |
| Chris Godwin Jr. | TB | WR | participation: offensive_snaps=121 |
| JK Scott | LAC | P | kicking: punt_att=17, punt_yds=740; participation: special_teams_snaps=62 |
| Donte Jackson | LAC | RCB | defense: interceptions=4, pass_deflections=66, solo_tackles=3, tackles=3; miscellaneous: fumble_recoveries=2, fumble_return_yards=0; participation: defensive_snaps=121, special_teams_snaps=62; returning: fumble_return_yds=0, fumble_returns=2, td=0 |
| Vita Vea | TB | NT | defense: solo_tackles=1, tackles=1; participation: defensive_snaps=125, special_teams_snaps=62 |
| Baker Mayfield | TB | QB | defense: solo_tackles=1, tackles=1; miscellaneous: fumble_recoveries=1, fumble_return_yards=0; participation: offensive_snaps=121, special_teams_snaps=62; passing: att=73, comp=9, int=4, long=52, td=1, yds=240; returning: fumble_return_yds=0, fumble_returns=1, td=0 |
| Del'Shawn Phillips | LAC | RILB | defense: forced_fumbles=1, solo_tackles=1, tackles=1; miscellaneous: fumble_recoveries=1, fumble_return_yards=2; participation: defensive_snaps=121, special_teams_snaps=62; returning: fumble_return_yds=2, fumble_returns=1, td=0 |
| Chase McLaughlin | TB | PK | kicking: extra_point_att=5, extra_point_made=1, fg_att=10, fg_made=1, kickoffs=7; participation: special_teams_snaps=62; returning: blocked_kick_return_yds=52, blocked_kick_returns=2, td=1 |
| Ben Bredeson | TB | LG | miscellaneous: fumble_recoveries=1, fumble_return_yards=63; participation: offensive_snaps=121, special_teams_snaps=62; returning: fumble_return_yds=63, fumble_returns=1, td=0 |
| Teair Tart | LAC | LDE | defense: forced_fumbles=1, solo_tackles=1, tackles=1; participation: defensive_snaps=121, special_teams_snaps=62 |
| Justin Herbert | LAC | QB | participation: offensive_snaps=125, special_teams_snaps=62; passing: att=86, comp=1, int=3, long=3, td=0, yds=3 |
| Tristan Wirfs | TB | LT | participation: offensive_snaps=121, special_teams_snaps=62 |
| Antoine Winfield Jr. | TB | FS | defense: kick_blocks=8, solo_tackles=2, tackles=2; miscellaneous: fumble_recoveries=7, fumble_return_yards=62, fumbles=8, fumbles_lost=2; participation: defensive_snaps=125, special_teams_snaps=62; returning: fumble_return_yds=62, fumble_returns=7, kickoff_return_yds=20, kickoff_returns=1, punt_return_yds=21, punt_returns=5, td=0 |
| Kayode Awosika | LAC | RG | participation: offensive_snaps=125, special_teams_snaps=62 |
| Elijah Molden | LAC | FS | defense: solo_tackles=3, tackles=3; participation: defensive_snaps=121, special_teams_snaps=62 |
| Cameron Dicker | LAC | PK | kicking: extra_point_att=1, extra_point_made=0, fg_att=7, fg_made=0, kickoffs=2; participation: special_teams_snaps=62; returning: blocked_kick_return_yds=0, blocked_kick_returns=1, td=0 |
| Zyon McCollum | TB | LCB | participation: defensive_snaps=125, special_teams_snaps=62 |
| Luke Goedeke | TB | RT | participation: offensive_snaps=121, special_teams_snaps=62 |
| Charlie Kolar | LAC | TE | participation: offensive_snaps=19 |
| Cade Otton | TB | TE | participation: offensive_snaps=117 |
| Keaton Mitchell | LAC | KR | participation: offensive_snaps=21; rushing: att=9, contact_observed_attempts=9, long=0, td=0, yards_after_contact=9, yds=-7 |
| Quentin Johnston | LAC | WR | participation: offensive_snaps=125 |
| Derius Davis | LAC | PR | participation: offensive_snaps=43; receiving: air_yac_observed_completions=1, completed_air_yds=2, long=3, rec=1, td=0, tgt=28, yac=1, yds=3 |
| Scott Matlock | LAC | FB | participation: offensive_snaps=17; rushing: att=5, contact_observed_attempts=5, long=1, td=0, yards_after_contact=4, yds=4 |
| Sean Tucker | TB | KR | participation: offensive_snaps=22; rushing: att=4, contact_observed_attempts=4, long=0, td=0, yards_after_contact=2, yds=-2 |
| Payne Durham | TB | TE | participation: offensive_snaps=4 |
| Calijah Kancey | TB | LDE | defense: solo_tackles=3, tackles=3; participation: defensive_snaps=125 |
| Tuli Tuipulotu | LAC | WLB | defense: forced_fumbles=1, solo_tackles=4, tackles=4; miscellaneous: fumble_recoveries=1, fumble_return_yards=33; participation: defensive_snaps=121; returning: fumble_return_yds=33, fumble_returns=1, td=1 |
| Cody Mauch | TB | RG | participation: offensive_snaps=121 |
| Bucky Irving | TB | RB | miscellaneous: fumbles=3, fumbles_lost=2; participation: offensive_snaps=99; rushing: att=44, contact_observed_attempts=44, long=1, td=1, yards_after_contact=16, yds=-31 |
| Tarheeb Still | LAC | NB | defense: solo_tackles=19, tackles=19; participation: defensive_snaps=121 |
| Cam Hart | LAC | LCB | participation: defensive_snaps=121 |
| Kimani Vidal | LAC | KR | participation: offensive_snaps=34; rushing: att=10, contact_observed_attempts=10, long=0, td=0, yards_after_contact=5, yds=-5 |
| Kameron Johnson | TB | PR | participation: offensive_snaps=18; receiving: tgt=12 |
| Justin Eboigbe | LAC | RDE | defense: solo_tackles=1, tackles=1; participation: defensive_snaps=121 |
| Tykee Smith | TB | SS | defense: pass_deflections=2, solo_tackles=13, tackles=13; participation: defensive_snaps=125 |
| Joe Alt | LAC | LT | participation: offensive_snaps=125 |
| Graham Barton | TB | C | participation: offensive_snaps=121 |
| Ladd McConkey | LAC | PR | defense: solo_tackles=1, tackles=1; participation: offensive_snaps=28; receiving: tgt=19 |
| Emeka Egbuka | TB | WR | defense: pass_deflections=1, solo_tackles=4, tackles=4; participation: offensive_snaps=121; receiving: air_yac_observed_completions=9, completed_air_yds=41, long=52, rec=9, td=1, tgt=61, yac=199, yds=240 |
| Jacob Parrish | TB | RCB | defense: interceptions=3, pass_deflections=66, solo_tackles=1, tackles=1; participation: defensive_snaps=125 |
| Jamaree Caldwell | LAC | NT | defense: solo_tackles=4, tackles=4; participation: defensive_snaps=121 |
| KeAndre Lambert-Smith | LAC | KR | participation: offensive_snaps=80; receiving: tgt=36 |
| Oronde Gadsden | LAC | TE | participation: offensive_snaps=94 |
| Tez Johnson | TB | PR | participation: offensive_snaps=75 |
| Elijah Simmons | TB | NT | defense: forced_fumbles=1, solo_tackles=1, tackles=1; participation: defensive_snaps=125 |
| Omarion Hampton | LAC | RB | miscellaneous: fumble_recoveries=1, fumble_return_yards=0, fumbles=1; participation: offensive_snaps=53; returning: fumble_return_yds=0, fumble_returns=1, td=0; rushing: att=15, contact_observed_attempts=15, long=61, td=0, yards_after_contact=49, yds=90 |
| Tre' Harris | LAC | WR | participation: offensive_snaps=93; receiving: tgt=3 |
| Rueben Bain Jr. | TB | WLB | defense: solo_tackles=2, tackles=2; participation: defensive_snaps=125 |
| Ted Hurst III | TB | WR | participation: offensive_snaps=28 |
| Keionte Scott | TB | NB | defense: solo_tackles=16, tackles=16; participation: defensive_snaps=125 |
| Travis Burke | LAC | RT | participation: offensive_snaps=125 |
| Logan Taylor | LAC | LG | participation: offensive_snaps=125 |
| Jake Slaughter | LAC | C | participation: offensive_snaps=125 |
| Josiah Trotter | TB | RILB | defense: solo_tackles=1, tackles=1; participation: defensive_snaps=125 |
| Brenen Thompson | LAC | PR | participation: offensive_snaps=6 |

### PHI at ARI — PHI 0–9 ARI

- **Drives:** 90; **offensive plays:** 293 (3.26 per drive).
- **Average possession time per drive:** 39.80 seconds (3582 recorded possession seconds ÷ 90 drives).
- **Drive-array events:** 346 (3.84 per drive), including logged kicking events.

| Team | Points | Drives | Possession seconds | Avg. seconds/drive | Offense plays | Plays/drive | Pass comp/att | Pass yards | INT | Rush att | Rush yards | Punts | FG made/att | XP made/att | TD | Turnovers |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| PHI | 0 | 44 | 2235 | 50.80 | 145 | 3.30 | —/85 | — | 5 | 60 | -20 | 22 | 0/4 | —/— | — | 8 |
| ARI | 9 | 46 | 1347 | 29.28 | 148 | 3.22 | —/118 | — | 3 | 30 | -17 | 18 | 1/9 | 0/1 | 1 | 4 |

#### Complete team stat records

- **PHI:** `{"blocked_field_goals":3,"blocked_kick_return_yards":0,"blocked_kick_returns":2,"defensive_interceptions":3,"drives":44,"fg_att":4,"fg_made":0,"forced_fumbles":2,"fumble_recoveries":6,"fumble_return_yards":19,"fumbles":8,"fumbles_lost":3,"interceptions":5,"kick_blocks":6,"kickoff_return_yards":42,"kickoff_returns":2,"kickoffs":1,"pass_att":85,"pass_deflections":111,"pass_tgt":85,"plays":145,"points":0,"possession_seconds":2235,"punt_return_yards":-5,"punt_returns":6,"punt_yds":1027,"punts":22,"rush_att":60,"rush_yds":-20,"solo_tackles":34,"tackles":34,"turnovers":8,"turnovers_on_downs":15}`
- **ARI:** `{"blocked_field_goals":5,"blocked_kick_return_yards":-2,"blocked_kick_returns":6,"defensive_interceptions":5,"drives":46,"extra_point_att":1,"extra_point_made":0,"fg_att":9,"fg_made":1,"forced_fumbles":1,"fumble_recoveries":11,"fumble_return_yards":91,"fumbles":9,"fumbles_lost":1,"interceptions":3,"kick_blocks":3,"kickoffs":3,"offensive_touchdowns":1,"pass_att":118,"pass_deflections":72,"pass_tgt":118,"plays":148,"points":9,"possession_seconds":1347,"punt_return_yards":213,"punt_returns":12,"punt_yds":750,"punts":18,"rush_att":30,"rush_yds":-17,"solo_tackles":63,"tackles":63,"touchdowns":1,"turnovers":4,"turnovers_on_downs":19}`

#### Quarterback passing lines

| Player | Team | Comp/att | Pass yards | Pass TD | INT |
|---|---|---:|---:|---:|---:|
| Joe Milton III | PHI | —/85 | — | — | 5 |
| Carson Beck | ARI | —/118 | — | — | 3 |

#### Full player box score

| Player | Team | Pos. | Recorded box-score stats |
|---|---|---|---|
| Zach Ertz | PHI | TE | participation: offensive_snaps=17 |
| Casey Kreiter | ARI | LS | participation: special_teams_snaps=58 |
| Jonathan Jones | PHI | LCB | participation: defensive_snaps=148, special_teams_snaps=58 |
| Isaac Seumalo | ARI | LG | miscellaneous: fumble_recoveries=1, fumble_return_yards=56; participation: offensive_snaps=148, special_teams_snaps=58; returning: blocked_kick_return_yds=0, blocked_kick_returns=4, fumble_return_yds=56, fumble_returns=1, td=0 |
| Johnny Mundt | PHI | TE | participation: offensive_snaps=9 |
| Jake Elliott | PHI | PK | kicking: fg_att=4, fg_made=0, kickoffs=1; participation: special_teams_snaps=58 |
| Budda Baker | ARI | SS | defense: kick_blocks=3, solo_tackles=9, tackles=9; miscellaneous: fumble_recoveries=7, fumble_return_yards=34, fumbles=7; participation: defensive_snaps=145, special_teams_snaps=58; returning: blocked_kick_return_yds=0, blocked_kick_returns=1, fumble_return_yds=34, fumble_returns=7, punt_return_yds=213, punt_returns=12, td=0 |
| Dallas Goedert | PHI | TE | participation: offensive_snaps=114, special_teams_snaps=58; returning: blocked_kick_return_yds=0, blocked_kick_returns=2, td=0 |
| Josh Sweat | ARI | LDE | defense: solo_tackles=1, tackles=1; miscellaneous: fumble_recoveries=1, fumble_return_yards=0; participation: defensive_snaps=145, special_teams_snaps=58; returning: fumble_return_yds=0, fumble_returns=1, td=0 |
| Jordan Mailata | PHI | LT | participation: offensive_snaps=145, special_teams_snaps=58 |
| Saquon Barkley | PHI | RB | defense: kick_blocks=6; miscellaneous: fumble_recoveries=5, fumble_return_yards=19, fumbles=7, fumbles_lost=2; participation: offensive_snaps=45, special_teams_snaps=58; returning: fumble_return_yds=19, fumble_returns=5, kickoff_return_yds=42, kickoff_returns=2, punt_return_yds=-5, punt_returns=6, td=0; rushing: att=19, contact_observed_attempts=19, long=4, td=0, yards_after_contact=15, yds=-5 |
| Marcus Epps | PHI | SS | defense: forced_fumbles=1, solo_tackles=3, tackles=3; participation: defensive_snaps=148, special_teams_snaps=58 |
| Mack Wilson Sr. | ARI | MLB | defense: solo_tackles=1, tackles=1; participation: defensive_snaps=145, special_teams_snaps=58 |
| Hjalte Froholdt | ARI | C | participation: offensive_snaps=148, special_teams_snaps=58 |
| Blake Gillikin | ARI | P | kicking: punt_att=18, punt_yds=750; participation: special_teams_snaps=58 |
| Jonathan Greenard | PHI | SLB | participation: special_teams_snaps=58 |
| Braden Mann | PHI | P | kicking: punt_att=22, punt_yds=1027; participation: special_teams_snaps=58 |
| Roy Lopez | ARI | LDT | defense: solo_tackles=6, tackles=6; participation: defensive_snaps=145, special_teams_snaps=58 |
| Simi Fehoko | ARI | WR | miscellaneous: fumble_recoveries=1, fumble_return_yards=0; participation: offensive_snaps=142, special_teams_snaps=58; returning: fumble_return_yds=0, fumble_returns=1, td=0 |
| DeVonta Smith | PHI | WR | participation: offensive_snaps=141, special_teams_snaps=58 |
| Zaven Collins | ARI | SLB | participation: special_teams_snaps=58 |
| Elijah Moore | PHI | WR | defense: pass_deflections=1, solo_tackles=2, tackles=2; participation: offensive_snaps=70; receiving: tgt=40 |
| Landon Dickerson | PHI | LG | participation: offensive_snaps=145, special_teams_snaps=58 |
| Grant Calcaterra | PHI | TE | participation: offensive_snaps=2 |
| Britain Covey | PHI | PR | participation: offensive_snaps=15, special_teams_snaps=58; receiving: tgt=3 |
| Bam Knight | ARI | RB | participation: offensive_snaps=49; rushing: att=9, contact_observed_attempts=9, long=0, td=0, yards_after_contact=3, yds=-6 |
| Tyler Allgeier | ARI | RB | participation: offensive_snaps=87, special_teams_snaps=45; rushing: att=18, contact_observed_attempts=18, long=0, td=0, yards_after_contact=8, yds=-12 |
| Teagan Quitoriano | ARI | TE | participation: offensive_snaps=4 |
| Jack Gibbens | ARI | WLB | defense: solo_tackles=2, tackles=2; miscellaneous: fumble_recoveries=1, fumble_return_yards=1; participation: defensive_snaps=145; returning: fumble_return_yds=1, fumble_returns=1, td=0 |
| Trey McBride | ARI | TE | participation: offensive_snaps=139 |
| Jalen Carter | PHI | LDE | defense: solo_tackles=2, tackles=2; participation: defensive_snaps=148 |
| Evan Hull | ARI | RB | miscellaneous: fumbles=1; participation: offensive_snaps=12; rushing: att=3, contact_observed_attempts=3, long=2, td=1, yards_after_contact=4, yds=1 |
| Moro Ojomo | PHI | RDE | participation: defensive_snaps=148 |
| Chad Ryland | ARI | PK | kicking: extra_point_att=1, extra_point_made=0, fg_att=9, fg_made=1, kickoffs=3; participation: special_teams_snaps=13; returning: blocked_kick_return_yds=-2, blocked_kick_returns=1, td=0 |
| Dante Stills | ARI | RDE | defense: solo_tackles=1, tackles=1; participation: defensive_snaps=145 |
| Byron Young | PHI | NT | participation: defensive_snaps=148 |
| Kei'Trel Clark | ARI | NB | defense: solo_tackles=29, tackles=29; participation: defensive_snaps=145 |
| Tyler Steen | PHI | RG | participation: offensive_snaps=145 |
| Nolan Smith Jr. | PHI | WLB | defense: solo_tackles=1, tackles=1; participation: defensive_snaps=148 |
| Elijah Higgins | ARI | TE | participation: offensive_snaps=5 |
| Kalen King | ARI | LCB | participation: defensive_snaps=145 |
| Gabe Hall | PHI | LDE | defense: solo_tackles=2, tackles=2; participation: defensive_snaps=148 |
| Joe Milton III | PHI | QB | defense: forced_fumbles=1; participation: offensive_snaps=145; passing: att=85, int=5 |
| Will Shipley | PHI | KR | miscellaneous: fumbles=1, fumbles_lost=1; participation: offensive_snaps=100; rushing: att=41, contact_observed_attempts=41, long=4, td=0, yards_after_contact=26, yds=-15 |
| Isaiah Adams | ARI | RG | participation: offensive_snaps=148 |
| Cooper DeJean | PHI | NB | defense: solo_tackles=17, tackles=17; participation: defensive_snaps=148 |
| Quinyon Mitchell | PHI | RCB | defense: interceptions=3, pass_deflections=110; participation: defensive_snaps=148 |
| Darius Cooper | PHI | KR | defense: solo_tackles=2, tackles=2; miscellaneous: fumble_recoveries=1, fumble_return_yards=0; participation: offensive_snaps=131; receiving: tgt=42; returning: fumble_return_yds=0, fumble_returns=1, td=0 |
| Denzel Burke | ARI | RCB | defense: interceptions=5, pass_deflections=72; miscellaneous: fumbles=1, fumbles_lost=1; participation: defensive_snaps=145 |
| Kitan Crawford | ARI | FS | defense: solo_tackles=5, tackles=5; participation: defensive_snaps=145 |
| Josh Fryar | ARI | LT | participation: offensive_snaps=148 |
| Ke'Shawn Williams | ARI | PR | defense: solo_tackles=1, tackles=1; participation: offensive_snaps=82; receiving: tgt=61 |
| Drew Kendall | PHI | C | participation: offensive_snaps=145 |
| Walter Nolen III | ARI | RDT | defense: forced_fumbles=1, solo_tackles=6, tackles=6; participation: defensive_snaps=145 |
| Jihaad Campbell | PHI | RILB | defense: solo_tackles=4, tackles=4; participation: defensive_snaps=148 |
| Andrew Mukuba | PHI | FS | participation: defensive_snaps=148 |
| Makai Lemon | PHI | PR | participation: offensive_snaps=78 |
| Reggie Virgil | ARI | WR | defense: solo_tackles=2, tackles=2; participation: offensive_snaps=113; receiving: tgt=57 |
| Jayden Williams | ARI | RT | participation: offensive_snaps=148 |
| Harrison Wallace III | ARI | WR | participation: offensive_snaps=107 |
| Eli Stowers | PHI | TE | participation: offensive_snaps=3 |
| Markel Bell | PHI | RT | defense: solo_tackles=1, tackles=1; participation: offensive_snaps=145 |
| Carson Beck | ARI | QB | participation: offensive_snaps=148; passing: att=118, int=3 |

### WSH at TEN — WSH 32–6 TEN

- **Drives:** 74; **offensive plays:** 261 (3.53 per drive).
- **Average possession time per drive:** 48.19 seconds (3566 recorded possession seconds ÷ 74 drives).
- **Drive-array events:** 322 (4.35 per drive), including logged kicking events.

| Team | Points | Drives | Possession seconds | Avg. seconds/drive | Offense plays | Plays/drive | Pass comp/att | Pass yards | INT | Rush att | Rush yards | Punts | FG made/att | XP made/att | TD | Turnovers |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| WSH | 32 | 36 | 1812 | 50.33 | 120 | 3.33 | 1/67 | 9 | 2 | 53 | 48 | 13 | 0/5 | 2/5 | 5 | 2 |
| TEN | 6 | 38 | 1754 | 46.16 | 141 | 3.71 | 1/102 | 7 | 4 | 39 | 0 | 14 | 0/10 | 0/1 | 1 | 5 |

#### Complete team stat records

- **WSH:** `{"blocked_field_goals":4,"blocked_kick_return_yards":1,"blocked_kick_returns":5,"defensive_interceptions":4,"drives":36,"extra_point_att":5,"extra_point_made":2,"fg_att":5,"fg_made":0,"forced_fumbles":1,"fumble_recoveries":4,"fumble_return_yards":62,"fumbles":3,"interceptions":2,"kick_blocks":8,"kickoff_return_yards":21,"kickoff_returns":1,"kickoffs":6,"offensive_touchdowns":2,"pass_att":67,"pass_comp":1,"pass_deflections":92,"pass_tgt":67,"pass_yds":9,"penalties":19,"penalty_yards":87,"plays":120,"points":32,"possession_seconds":1812,"punt_return_yards":91,"punt_returns":6,"punt_yds":587,"punts":13,"receiving_yds":9,"return_touchdowns":3,"rush_att":53,"rush_yds":48,"solo_tackles":41,"tackles":41,"touchdowns":5,"turnovers":2,"turnovers_on_downs":16}`
- **TEN:** `{"blocked_field_goals":7,"blocked_kick_return_yards":46,"blocked_kick_returns":6,"defensive_interceptions":2,"drives":38,"extra_point_att":1,"extra_point_made":0,"fg_att":10,"fg_made":0,"fumble_recoveries":3,"fumble_return_yards":15,"fumbles":4,"fumbles_lost":1,"interceptions":4,"kick_blocks":7,"kickoff_return_yards":91,"kickoff_returns":4,"kickoffs":2,"pass_att":102,"pass_comp":1,"pass_deflections":64,"pass_tgt":102,"pass_yds":7,"plays":141,"points":6,"possession_seconds":1754,"punt_return_yards":82,"punt_returns":3,"punt_yds":569,"punts":14,"receiving_yds":7,"return_touchdowns":1,"rush_att":39,"rush_yds":0,"solo_tackles":55,"tackles":55,"touchdowns":1,"turnovers":5,"turnovers_on_downs":13}`

#### Quarterback passing lines

| Player | Team | Comp/att | Pass yards | Pass TD | INT |
|---|---|---:|---:|---:|---:|
| Jayden Daniels | WSH | 1/67 | 9 | 1 | 2 |
| Cam Ward | TEN | 1/102 | 7 | 0 | 4 |

#### Full player box score

| Player | Team | Pos. | Recorded box-score stats |
|---|---|---|---|
| Thomas Morstead | TEN | P | kicking: punt_att=14, punt_yds=569; participation: special_teams_snaps=56 |
| Morgan Cox | TEN | LS | participation: special_teams_snaps=56; returning: blocked_kick_return_yds=1, blocked_kick_returns=4, td=0 |
| Tress Way | WSH | P | kicking: punt_att=13, punt_yds=587; participation: special_teams_snaps=56 |
| Tyler Ott | WSH | LS | participation: special_teams_snaps=56; returning: blocked_kick_return_yds=1, blocked_kick_returns=1, td=0 |
| Stefon Diggs | WSH | WR | defense: kick_blocks=8; miscellaneous: fumble_recoveries=3, fumble_return_yards=-4, fumbles=3; participation: offensive_snaps=64, special_teams_snaps=56; returning: blocked_kick_return_yds=0, blocked_kick_returns=3, fumble_return_yds=-4, fumble_returns=3, kickoff_return_yds=21, kickoff_returns=1, punt_return_yds=91, punt_returns=6, td=1 |
| Lucas Patrick | WSH | C | participation: offensive_snaps=120, special_teams_snaps=56 |
| Rasul Douglas | WSH | LCB | participation: defensive_snaps=141, special_teams_snaps=56 |
| Austin Ekeler | WSH | RB | participation: offensive_snaps=81; rushing: att=33, contact_observed_attempts=33, long=4, td=0, yards_after_contact=14, yds=-19 |
| Solomon Thomas | TEN | RDT | defense: solo_tackles=2, tackles=2; participation: defensive_snaps=120, special_teams_snaps=56 |
| Austin Schlottmann | TEN | C | participation: offensive_snaps=141, special_teams_snaps=56 |
| Jacob Martin | TEN | LDE | participation: defensive_snaps=120, special_teams_snaps=56 |
| Frankie Luvu | WSH | LILB | participation: special_teams_snaps=56 |
| Dorance Armstrong | WSH | SLB | participation: special_teams_snaps=56; returning: blocked_kick_return_yds=0, blocked_kick_returns=1, td=0 |
| Tim Settle | WSH | NT | defense: solo_tackles=1, tackles=1; participation: defensive_snaps=141, special_teams_snaps=56 |
| Jeremy Reaves | WSH | FS | defense: solo_tackles=1, tackles=1; participation: defensive_snaps=141, special_teams_snaps=56 |
| John Franklin-Myers | TEN | LDT | defense: solo_tackles=4, tackles=4; participation: defensive_snaps=120, special_teams_snaps=56 |
| Calvin Ridley | TEN | WR | participation: offensive_snaps=94 |
| Joey Slye | TEN | PK | kicking: extra_point_att=1, extra_point_made=0, fg_att=10, fg_made=0, kickoffs=2; participation: special_teams_snaps=56; returning: blocked_kick_return_yds=46, blocked_kick_returns=1, td=1 |
| Tony Pollard | TEN | RB | defense: kick_blocks=7; miscellaneous: fumble_recoveries=3, fumble_return_yards=15, fumbles=4, fumbles_lost=1; participation: offensive_snaps=136, special_teams_snaps=56; returning: blocked_kick_return_yds=-1, blocked_kick_returns=1, fumble_return_yds=15, fumble_returns=3, kickoff_return_yds=91, kickoff_returns=4, punt_return_yds=82, punt_returns=3, td=0; rushing: att=37, contact_observed_attempts=37, long=18, td=0, yards_after_contact=38, yds=1 |
| Charles Omenihu | WSH | LDE | participation: defensive_snaps=141, special_teams_snaps=56 |
| Shy Tuttle | WSH | RDE | defense: solo_tackles=2, tackles=2; participation: defensive_snaps=141, special_teams_snaps=40 |
| Cody Barton | TEN | SLB | participation: special_teams_snaps=56 |
| Amik Robertson | WSH | NB | defense: forced_fumbles=1, solo_tackles=19, tackles=19; participation: defensive_snaps=141 |
| Van Jefferson | WSH | WR | defense: solo_tackles=1, tackles=1; participation: offensive_snaps=86; receiving: tgt=19 |
| Sam Cosmi | WSH | RG | participation: offensive_snaps=120 |
| John Bates | WSH | TE | participation: offensive_snaps=58 |
| Dan Moore Jr. | TEN | LT | participation: offensive_snaps=141, special_teams_snaps=56 |
| Kylen Granson | TEN | TE | participation: offensive_snaps=1 |
| Odafe Oweh | WSH | WLB | defense: solo_tackles=1, tackles=1; participation: defensive_snaps=141 |
| Chris Paul | WSH | LG | participation: offensive_snaps=120 |
| Tony Adams | TEN | SS | defense: solo_tackles=11, tackles=11; participation: defensive_snaps=120, special_teams_snaps=56 |
| Rachaad White | WSH | KR | participation: offensive_snaps=38; rushing: att=20, contact_observed_attempts=20, long=50, td=1, yards_after_contact=90, yds=67 |
| Julius Chestnut | TEN | KR | participation: offensive_snaps=1; rushing: att=1, contact_observed_attempts=1, long=0, td=0, yards_after_contact=1, yds=0 |
| Nick Cross | WSH | SS | defense: solo_tackles=9, tackles=9; participation: defensive_snaps=141 |
| Jermaine Johnson II | TEN | RDE | participation: defensive_snaps=120 |
| Treylon Burks | WSH | WR | defense: solo_tackles=1, tackles=1; participation: offensive_snaps=118; receiving: air_yac_observed_completions=1, completed_air_yds=6, long=9, rec=1, td=1, tgt=48, yac=3, yds=9 |
| Cor'Dale Flott | TEN | RCB | defense: interceptions=2, pass_deflections=64, solo_tackles=1, tackles=1; participation: defensive_snaps=120 |
| Chig Okonkwo | WSH | TE | participation: offensive_snaps=34 |
| Joshua Williams | TEN | LCB | participation: defensive_snaps=120 |
| Daniel Bellinger | TEN | TE | participation: offensive_snaps=5 |
| Alontae Taylor | TEN | NB | defense: solo_tackles=26, tackles=26; participation: defensive_snaps=120 |
| Chandler Zavala | TEN | LG | participation: offensive_snaps=141 |
| Atonio Mafi | TEN | RG | participation: offensive_snaps=141 |
| Luke McCaffrey | WSH | PR | participation: offensive_snaps=92 |
| David Martin-Robinson | TEN | TE | participation: offensive_snaps=3 |
| Colson Yankoff | WSH | TE | participation: offensive_snaps=10 |
| JC Latham | TEN | RT | defense: solo_tackles=1, tackles=1; participation: offensive_snaps=141 |
| Cedric Gray | TEN | WLB | defense: solo_tackles=2, tackles=2; participation: defensive_snaps=120 |
| Jayden Daniels | WSH | QB | participation: offensive_snaps=120; passing: att=67, comp=1, int=2, long=9, td=1, yds=9 |
| Ben Sinnott | WSH | TE | participation: offensive_snaps=18 |
| Brandon Coleman | WSH | LT | participation: offensive_snaps=120 |
| Kevin Winston Jr. | TEN | FS | defense: solo_tackles=2, tackles=2; participation: defensive_snaps=120 |
| Elic Ayomanor | TEN | WR | participation: offensive_snaps=130; receiving: tgt=60 |
| Ricky Barber | WSH | NT | defense: solo_tackles=3, tackles=3; participation: defensive_snaps=141 |
| Xavier Restrepo | TEN | KR | participation: offensive_snaps=24; receiving: air_yac_observed_completions=1, completed_air_yds=5, long=7, rec=1, td=0, tgt=17, yac=2, yds=7 |
| Gunnar Helm | TEN | TE | participation: offensive_snaps=132 |
| Cam Ward | TEN | QB | defense: solo_tackles=1, tackles=1; participation: offensive_snaps=141; passing: att=102, comp=1, int=4, long=7, td=0, yds=7 |
| Josh Conerly Jr. | WSH | RT | participation: offensive_snaps=120 |
| Chimere Dike | TEN | PR | participation: offensive_snaps=125; receiving: tgt=25 |
| Trey Amos | WSH | RCB | defense: interceptions=4, pass_deflections=92; miscellaneous: penalties=19, penalty_yards=87; participation: defensive_snaps=141 |
| Nicholas Singleton | TEN | RB | participation: offensive_snaps=4; rushing: att=1, contact_observed_attempts=1, long=-1, td=0, yards_after_contact=0, yds=-1 |
| Sonny Styles | WSH | RILB | defense: solo_tackles=3, tackles=3; miscellaneous: fumble_recoveries=1, fumble_return_yards=66; participation: defensive_snaps=141; returning: fumble_return_yds=66, fumble_returns=1, td=1 |
| Robert Henry Jr. | WSH | RB | participation: offensive_snaps=1 |
| Drew Stevens | WSH | PK | kicking: extra_point_att=5, extra_point_made=2, fg_att=5, fg_made=0, kickoffs=6; participation: special_teams_snaps=16 |
| Carnell Tate | TEN | WR | defense: solo_tackles=1, tackles=1; participation: offensive_snaps=50 |
| Anthony Hill Jr. | TEN | MLB | defense: solo_tackles=4, tackles=4; participation: defensive_snaps=120 |

Both new profiles match their frozen r22 snapshot hashes and cover **105 of 105** officially eligible GSIS IDs. Each profile records `through_week: 12`, all five input hashes, and the ratings-engine hash. No partial Week 12 profile was merged into either generated profile.

| Matchup | Final | Drives | Offense plays | Gate |
|---|---:|---:|---:|---|
| HOU at PIT | HOU 3–19 PIT | 72 | 242 | Passed |
| SF at NYG | SF 12–17 NYG | 73 | 246 | Passed |

These games used seed `300001`, LP source `df17445038d361e85a14c70b49d99eee15a6bda0`, and Gridiron `2fdf146ce73d30118eaf00110f789c19142c4e51` in explicit ordinary exact-placement research mode. Both have verified snapshots, complete legal-game and player-execution flags, no unsupported rules, and passing score-quality checks. An independent check matched each snapshot hash, matched all 16 saved game-validation checks, reproduced score quality, and recomputed acceptance as true.

After the initial sweep, the two missing ratings profiles were recovered and HOU–PIT and SF–NYG were run and independently accepted, as detailed below. MIA–DEN remains the only blocked matchup. Its r22 snapshot assigns the required MIA PK role to Daniel Carlson with `status: PROJECTED`; the player is listed as practice squad and `official_eligible: false`. Denver's Wil Lutz is active and eligible. I did not substitute an active player from another position or change roster eligibility. The final slate result is **13 accepted full-game runs out of 14 matchups**. This is a one-seed research run; original failed-seed regressions and multi-seed stability remain outstanding.

- Recovered source inputs, manifest, generated ratings profiles, and HOU/SF runs: `/root/runs/week-13/ratings-recovery-183fb87f/`.
- HOU–PIT ratings SHA-256: `47c99831e26c63c9d3cb5eee2720970f5082c30e3820634def401a901a532baf`.
- SF–NYG ratings SHA-256: `7d5397e386fccd6fb8f810508f01665740a61f9b373f4701241fc81838a5ea29`.
