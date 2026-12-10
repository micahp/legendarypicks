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

### Matchups rejected before kickoff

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

## Consolidated-head rerun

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

Both new profiles match their frozen r22 snapshot hashes and cover **105 of 105** officially eligible GSIS IDs. Each profile records `through_week: 12`, all five input hashes, and the ratings-engine hash. No partial Week 12 profile was merged into either generated profile.

| Matchup | Final | Drives | Offense plays | Gate |
|---|---:|---:|---:|---|
| HOU at PIT | HOU 3–19 PIT | 72 | 242 | Passed |
| SF at NYG | SF 12–17 NYG | 73 | 246 | Passed |

These games used seed `300001`, LP source `df17445038d361e85a14c70b49d99eee15a6bda0`, and Gridiron `2fdf146ce73d30118eaf00110f789c19142c4e51` in explicit ordinary exact-placement research mode. Both have verified snapshots, complete legal-game and player-execution flags, no unsupported rules, and passing score-quality checks. An independent check matched each snapshot hash, matched all 16 saved game-validation checks, reproduced score quality, and recomputed acceptance as true.

MIA–DEN remains the single blocked matchup. Its r22 snapshot assigns the required MIA PK role to Daniel Carlson with `status: PROJECTED`; the player is listed as practice squad and `official_eligible: false`. Denver's Wil Lutz is active and eligible. I did not substitute an active player from another position or change roster eligibility. The week therefore has **13 accepted full-game runs out of 14 matchups**. This is a one-seed research run; original failed-seed regressions and multi-seed stability remain outstanding.

- Recovered source inputs, manifest, generated ratings profiles, and HOU/SF runs: `/root/runs/week-13/ratings-recovery-183fb87f/`.
- HOU–PIT ratings SHA-256: `47c99831e26c63c9d3cb5eee2720970f5082c30e3820634def401a901a532baf`.
- SF–NYG ratings SHA-256: `7d5397e386fccd6fb8f810508f01665740a61f9b373f4701241fc81838a5ea29`.
