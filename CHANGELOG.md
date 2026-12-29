## v10.5.3

### Today’s Edition

- Home serves the last published edition while the next daily edition builds in the background. Scores refresh separately.
- The production API uses the Home changes isolated in `f5262a4f` on the production backend baseline. The scheduled publisher runs on the host from `3017dee9`. This release leaves NFL settlement and the web frontend unchanged.

## v10.5.2

### Game Info

- Game Info shows the bowl name. ESPN's game summary puts it in header.gameNote, not in the competition notes that v10.5.1 read.

## v10.5.1

### Mobile news feed

- The news feed shows game previews and recaps. A preview shows before the game starts. A recap shows after the game is final. Each story stays in the feed for 48 hours.
- New routes: /api/news/game-stories and /api/news/game-stories/{league}/{game_id}/{kind}.
- Postponed, cancelled and suspended games get no story.

### Bowl games and game pages

- Bowl games show ESPN's published bowl name on the scoreboard, the game page and Game Info.
- College football and NFL play-by-play reads plays from ESPN's drive list. College football play-by-play was empty before.
- The scoreboard ingest revisits a bowl date once when its saved games have no bowl name.

### NHL forecasts

- NHL forecasts write to the nhl_forecasts table in the NHL model DB. The old JSONL ledger stays as a read-only archive outside git.

## v10.5.0

### College football model

- The model refits each week. A Monday job downloads the season's newest SportsDataverse files, rebuilds the play coverage table, checks the fit and runs parity before it uses them.
- The 2026-10-17 schedule pin is gone. The model now trains through the latest published week.
- The slate comes from site.web.api.espn.com. site.api.espn.com has refused this host since 2026-12-02, which stopped every forecast and lock for two weeks.
- Bowl and CFP games get forecasts and T-90 locks again.

### News

- Player pages show ESPN news again. Player search, league news and MLB team schedules read site.web.api.espn.com.

### CFP Bracket Challenge

- The bracket never shows a raw game id such as R1-0.

### Timers

- League timers stop by themselves when a league is out of season. The season dates come from the league_activity table, not from dates in code.
- The NFL lock timers run Thursday to Monday, 06:00 to 20:55 Central. The NBA and NHL lock timers run 07:00 to 23:59 Central.

## v10.4.1

### NFL fantasy rankings

- Team rosters come from site.web.api.espn.com. site.api.espn.com refuses this host.
- A short first name matches its long form when the last names match (Drew and Andrew Ogletree).
- An ESPN roster row that is not a current player is skipped by its ESPN id and recorded in the slate. One row so far: Billy Kilmer (born 1939) on WAS. Any other unknown id still stops the build.

### CFP Bracket Challenge

- The prod backend reads the bracket store (LP_BRACKETS_DB). Before this, /brackets showed "Bracket store not configured". Entries stay closed.

## v10.4.0

All work merged to dev since v10.3.0 (525 commits).

### Props board

- The game slate is now part of the Props board. There is one page for lines and games.
- More props load by themselves when you scroll down.
- Game details open on the Props tab.

### College football

- The NCAAF playoff tabs show the shared postseason view: field, results and bracket.
- Verified CFP final scores and the official field records.
- Team scouting articles for the CFP field, with editorial capsules and links to the evidence.
- NCAAF radio links on game pages.
- The CFP Bracket Challenge (/brackets) is in this build. It is still exploratory, so it is not in the top navigation. The CFP league page links to it.

### NFL projections

- Opportunity V1 weekly projections and the fantasy projection routes (/api/nfl/projections, /api/nfl/fantasy-projections).
- The weekly forecast lifecycle checks the cutoff and the rank composition.

### Tennis

- The v1 and v2 tennis models each have their own route. v2 is active and v1 is kept.
- v1 forecasts are stored, locked and graded next to v2.

### Fixes

- A UFC fighter no longer shows the stored opponent as their team.
- Mobile shell navigation layout.

### Runtime and research

- The backend image runs Python 3.12.13 and installs from a hashed lock file.
- NFL model work: V1 Complete candidate, V1.7 launch gate, official current rosters, cutoff elevations, the family runner and the Oracle snapshot builders.
- Expo internal preview of the app (not deployed).

## v10.3.0

### NFL box score

- One table per stat group, stacked. Columns line up and nothing runs out of the card.
- Each name sits next to its numbers on desktop. On phones, the name column stays in place while wide tables scroll.
- Group names come from ESPN. Interceptions no longer show under Passing. Kicking, punting, kick returns and punt returns each get their own table.
- Each team gets its own total. Counts add, LONG is the longest, C/ATT and SACKS add both parts. Averages and ratings stay blank.

### Oracle

- The oracle is on dev: the next NFL slate, its projection status and the last simulation run.
- Snapshot, snap-count and streak builders. Snapshots record their input checks.
- Forward-Platt prop rows use the canonical sportsbook line.

### NFL rosters

- Roster resolution V2: one resolver for SLC rosters, plus the batch converter.
- A retrospective tool reads official gamebook rosters. It treats them as postgame evidence only.

### Research tools

- A reusable SLC model-family runner, driven by a JSON config.
- A read-only props-vs-simulation report. It refuses a run with no complete games.
- The forward-Platt prop model stays a research candidate only.

## v10.2.0

### NBA player identities

- Roster sync sends every NBA identity decision through one resolver. It reuses, attaches or holds a player. It never creates a duplicate player.
- Gate G reads reviewed nba.com IDs and checks them against nba.com's published names. Gate B uses the canonical G/F/C positions and holds non-NBA clubs.
- The daily job now runs the NFL roster sync.

### NFL injury recovery, weeks 2 to 9

- Recovers availability from the nflverse schedule and official Sunday inactive reports.
- Uses pregame source timing. A player missing from the inactive list is never treated as active.
- Source files are pinned under `docs/research`.

### Fixes

- Receiving stats stay when a player has zero targets.
- The settlement boxscore import runs under the Python 3.8 dev venv.
- The UFC current-card run takes one lock. Its two timers can no longer run at the same time.

### Docs

- Props forecast discovery spec, and the backup and orderflow notes.

## v10.1.5

### Breaking change: database schema

- `players.nba_id` is now `players.hoopr_id`, on dev and prod. The HTTP API and the frontend are not affected: no route or page used the old name.
- The column always held hoopR (ESPN) athlete IDs, not official NBA.com IDs. Official NBA.com IDs stay in `player_source_ids` (source `nba.com`).
- Values, hash and row count are unchanged (541 values).
- Who is affected: any outside script or query that reads `players.nba_id`. Change it to `players.hoopr_id`.
- Migration: `backend/migrate_players_hoopr_id.py` (dry run by default, `--apply`, `--rollback`). It is idempotent. Rollback restores the old name.
- Code that must still open an old database reads either name.

## v10.1.4

### League navigation

- Make the league directory open each league's active model or established default tab, while preserving saved tab choices.

## v10.1.3

### NBA model

- Remove routine lock-status labels from Projections and use the brand green for win probability.

## v10.1.2

### NBA model

- Add NBA Almanac team ratings and simplify accuracy to one held-out benchmark row per model.
- Show the NBA model's W-L-P record instead of lock-status counts, and stack team scores in Record and Projections for easier scanning.
- Make NBA record scores easier to scan with final-winner highlighting, no per-game times, and matching section spacing when rows wrap.
- Simplify the Team Ratings heading and remove Almanac source-page text.

### League navigation

- Put Model first on league pages and open leagues with an active model on that model by default, while preserving saved tab choices.

### NHL model

- Paginate Record by complete local game-date groups from the single-model API, show stacked projected and final team scores with matching section spacing, and remove per-game times plus lock and line-capture timestamps from list items.
- Add prospective forecasts for WPG @ CAR on Nov 1 to the NHL research feed.

## v10.1.1

### NBA model

- Group the record by game date and load older results in date-based pages.
- Settle NBA projections from stored game results and allow corrected grades to update cleanly.

## v10.1.0

### NBA model

- Make the NBA research model page available from the production leagues hub, with its benchmark and model-store status.
- Mark NBA as live in the homepage Models hero.

### Homepage prop history

- Show the latest 20 NFL receiving-yard games in season and week order, filling missing game dates from the published NFL schedule.
- Label the chart's date range and clarify that each bar represents one game.

## v10.0.11

### Product highlights

- Added NHL, tennis, and NCAAF model pages; expanded NFL and NBA forecasts with locked picks, record views, accuracy metrics, and clearer game results.
- Added the NFL projections surface and teammate-out prop filtering; improved prop history, grading, and settlement across leagues.
- Expanded league and scores UI with persistent league tabs, NBA standings and box scores, soccer and esports hubs, and richer tennis results.

### Build reliability

- Remove retired Flow/Top Shot contest files that still imported dependencies removed from the app.
- Fix TypeScript iterator errors in the scores and props screens.

## v10.0.10

### Models and league pages

- Enable NFL forecast locking and grading for production, and show NCAAF team names with adjacent final scores and winner highlighting.
- Preserve each league's selected tab when navigating between leagues; add NBA standings, stakes, and player box scores.

### Data reliability

- Add an opt-in MLS membership-based identity cutover with historical membership resolution and holds for ambiguous identities.
- Bound story warming, restore shared ESPN pacing after batch jobs, and keep backend integration checks offline.
- Align NHL team codes to native tricodes and use completed NFL seasons for draft reference stats.

## v10.0.9

### NCAAF schedule

- The week view is built from stored slates, one day at a time. It no longer uses ESPN's date-range request, which now fails for NCAAF, so weeks no longer show "Unable to load games."
- Days we have not read yet are listed as not loaded yet, instead of showing as empty days.

### Scores

- A scheduled game's start time sits in the live pill's slot.
- Tennis and soccer league scores use the Scores page's tinted league panel, and tournament headings have more space above them.

### Tennis

- ATP and WTA 250 singles are tracked, and every athlete on a tracked slate is added to the player spine.
- A player a bookmaker writes family name first resolves to their existing row instead of a duplicate.

### NBA model

- Unlocked previews are graded apart from the locked record, and late-preview locks come from stored pregame previews.
- Benchmark intervals are date-clustered.

## v10.0.8

### NCAAF model

- Group the projections and the record by day, drop the kickoff column, and show Won and Lost results in green and red on the record tab.
- Add a Model accuracy button beside the tabs, with Brier score, winner accuracy and graded games for each model.

### Homepage

- Show NCAAF as live on the Models slide in place of MLB, and update the intro sentence to match.

## v10.0.7

### NCAAF model

- Freeze one projection per game and model at 90 minutes before kickoff, then grade it from ESPN finals or from the stored scoreboard snapshot, so grading no longer depends on ESPN alone.
- Count the legacy forecasts in the record, add each team's record and the real kickoff time to the cards, and show the projection the same way before and after it is frozen.
- Gate runs on a parity certificate, migrate the model database with a backup before each run, and hold postseason previews out of locks.
- Match the other model pages: pill tabs for Projections, Record and Team Ratings, the model picker beside the title, and no venue line.

### Models

- Load the coming-soon icon font in the page head on the MLB, NBA, UFC and MLS model tabs, so the icon shows instead of its name.

## v10.0.6

### NFL model

- Make one Model Pick per game and model version, chosen by a fixed rule order (favourite to cover, favourite moneyline, underdog to cover, then team strength), frozen at lock and graded once. This replaces the separate Winner, Spread and Total picks.
- Preview v1 points, v2 EPA and v1 + Elo before their games lock, so the model page lists all three each week.
- Put the spread and total on separate rows of each game card, enlarge the Model Pick, and drop the line capture text.

### NCAAF model

- Show each team's record on projections and in the record.
- Grade finished games from scoreboard finals, count every stored forecast in the record, and show real kickoff times.
- Drop the status labels and the header notes, and refresh and grade the model every 30 minutes.

### Tennis model

- Lock the V2 forecast ledger for the Ningbo Open, count unmapped surfaces apart from identity failures, and fail the job when a match is skipped.
- Stop a page view from making a lock: the timer locks and freezes forecasts, and writes count and total-games distributions on the dev database only.
- Add the CP4 prospective grader, the daily match-stats collector and the provider match-stat ingests (research only).
- Bind a rankings ESPN id to one unbound same-name row.

### NBA

- Fold total_made_3_points_shots rows into threes, add recent logs and prop settlement, and leave DNP games out of the history chart.
- Pause batch ingests at the ESPN per-host window instead of refusing, which restores the NBA game-log refresh.

### NHL model

- Remove the projection status labels.

### Data and operations

- Fetch prop pages in parallel batches of six, and join the history provider view through its index.
- Take one ingest run lock per registry and database, and prune database backups daily without letting sidecars take a retention slot.

## v10.0.5

### NFL model

- Lock and grade one Winner, Spread and Total pick per game on the model page, with the pick shown below the line at the bottom of each card.
- Split the prediction, the lean and the qualifying wager on the model page, and drop the PREVIEW and unlocked labels from picks.

### NFL projections and props

- Add the NFL projections page with a projection record panel, plus player projection, slate and record endpoints.
- Add the Without control to the prop chart: filter a player's history by teammates out, with chips and a shareable URL.
- Grade passing prop markets on the pregame lead passer, and add forward Platt calibration as its own props model.

### NFL data

- Repair NFL player identities: 679 GSIS IDs corrected or cleared, two duplicate players merged, and the ESPN/GSIS identity audit back to 0 failures.

### NCAAF model

- Add the FBS model page with the G2h model by default, and separate previews from locks taken 90 minutes before kickoff.
- Remove fabricated spread hints and preserve full kickoff times.

### NHL model

- Pick by the leeway hierarchy instead of maximum EV, show graded lean results separately from wager qualification, and fix settlement records.

### Tennis model

- Store every complete 500 and 1000 draw per tournament, give every tracked event a surface, and show only upcoming matches in projections.
- Reject sportsbook quotes captured after a forecast lock, and label legacy and missing quotes by their provenance.

### Leagues and scores

- Offer soccer and esports hubs in the league switcher, and keep a scoreboard day open when a game is suspended.

## v10.0.4

### NHL model

- Grade spread and total forecasts independently from frozen odds and report per-market Brier scores.

### Tennis model

- Grade only publisher-confirmed completed matches, retain the result snapshot provenance, and prevent saved grades from being rewritten.
- Refresh stored projections when a player's canonical tennis identity mapping changes.

### NFL model and homepage

- Harden lock and grading writes, ignore unsuccessful model runs on the homepage, and show PREVIEW or LOCKED on projection cards.
- Publish the featured prop preview through the weekly ingest registry job and serve the stored result.
- Add 261,850 missing NFL player-game logs for seasons 2010–2025 to production with stable-identity matching.

### Scores

- Add 72 Varsity Network direct audio feeds for NCAAF teams.

## v10.0.3

### UFC props

- Settlement retries continue for 96 hours after a fight, including reopening manual records still inside that window.
- DWCS props can settle supported method markets from the cached scoreboard, and significant-strike totals from UFCalendar when available.
- Release coverage measures settlement only for confirmed finished games and matches.

### Esports

- The esports hub opens on Live & Upcoming, with the EWC tournament center on its own tab.
- EWC title match results support status filters and pagination.

### Tennis model

- Keep actual aces and total games on Record cards; Projections shows forecasts without actual results.

### Props

- Use Material icons for props tabs, including the performance tab.

## v10.0.2

### Tennis model

- The projections view includes available upcoming ATP and WTA forecasts across the next three UTC days.
- Record cards show the score, actual aces and total games alongside the model and Vegas lines.
- The backend stores grades for locked pre-match forecasts after scoreboard results go final. A 30-minute job handles both dev and prod, and scheduled projection jobs serialize per database.

### UFC props

- DWCS fight-time props can settle from ESPN's completed round and clock when UFCStats has no fighter log; other missing stats remain pending.

## v10.0.1

Items already listed under v10.0.0 are not repeated here.

### NHL model

- The model pick follows a spread gate. If the underdog's spread edge shows over 1.0 on the card, the pick is that underdog +1.5 to cover. Otherwise, if Vegas has the model's favorite favored by 1.5, the pick is that favorite to win. Otherwise the pick is a total on the 5.5 or 6.5 line, chosen by the model's projected total.
- The spread edge names the team it is on, for example "1.2 pts (UTA)".
- Graded results grade the pick's own side.
- Graded games leave the projections page and stay on the record.
- The forecast pipeline runs every 30 minutes, and the lock timer every 15 minutes.

### Tennis

- Tennis model tab with Bovada moneyline and total beside each match.
- Daily tennis projections are precomputed every six hours and stored per day.

### NFL model

- Previews default to the upcoming week.

### Homepage

- The Watch tab is hidden from the site navigation.

### UFC

- A published fight with no strike counts is unknown, not a failed plan.
- Temporary: the settled-grading baseline for UFC props on picks.db is 73.0, down from 74.4. 559 fight-log rows for September and October 2026 events are not graded yet. Restore 74.4 once grading catches up.

### Backend

- pytz added to the backend image.
- The backend image skips host data and mounts the research feed.

# Changelog

## v10.0.0

### NHL model

- New NHL model page with three views: Projections, Record and Team Ratings. Models are labelled Elo, xG Poisson and Elo + xG.
- Per-model forecasts lock 90 minutes before puck drop, one immutable row per game, model and model version. A missed lock window is recorded and never backfilled.
- Games are graded daily against official NHL results after a four-hour finality grace period. The official winner and score are kept separately from the goal target, which excludes the shootout-deciding goal.
- Unlocked games appear as previews. They are rebuilt from the forecast feed on each daily grading run, are never graded, and never enter the lock tables.
- Projection cards show the Bovada puck line and total next to the model's margin and total, with edges measured as model minus Vegas.
- The model pick suggests the moneyline side or the over or under at 5.5 or 6.5 with the largest edge against the no-vig Bovada price.
- Bovada lines refresh when the page loads if the newest snapshot is more than 15 minutes old.
- The record lists graded games only.
- Team record and points show under each team name, from the NHL standings. The daily grade run refreshes them.

### NFL model

- Projections are game cards with the model pick on the right, and team records under team names.
- The record tab lists graded weeks only.
- Playoff odds is a tab on the NFL hub. The page says the ratings trail the market.
- Models: v1 points, v2 EPA and v1 plus Elo, each locked no earlier than 90 minutes before kickoff.
- Every locked projection per model version, with the line it was locked against and its grade once final.
- Locks refuse to run unless every earlier game has its final result.

### Homepage

- Hero carousel with a prop preview and a models slide.
- The featured prop comes only from games that have not started.

### Scoreboard

- Live status labels for soccer and NHL are fixed.
- NBA live clock order is restored.
- Scoreboard cards are two columns again, with a center divider and a calmer row hover.
- The radio row layout is adjusted.

### Props

- Prop history hit rate uses the newest 20 settled props, not the oldest 20.
- The Props Slate columns are restored.

### Tennis

- A daily tennis model tab.
- A Kalshi live points reader for ATP and WTA. The backend reads it; no points panel ships in this release.
- Tennis identities resolve from publisher data, and the tennis ingest fails on an incomplete roster or an empty ESPN spine instead of discarding props.

### MLS

- MLS radio uses a play button, as MLB and NHL do. The station page links are removed, and verified radio directory links are added.

### Navigation and Watch

- The Predict link moves to the end of the header nav.
- A Watch page lists verified broadcasts and a registry of free stream sources. The Watch tab is hidden from navigation in this release.

### Data

- NFL xpass and pass_oe backfill for 2010 to 2025, kept in the daily ingest.
- NFL play-by-play adds qb_hit, qb_scramble, qb_dropback and no_huddle, with a dry-run-by-default backfill.
- NFL game lines are captured from Bovada and The Odds API before kickoff. Each capture is dry run by default.
- NFL playoff seeding follows the NFL's published tiebreaking procedure. It matches the playoff bracket actually played in 32 of 32 conference-seasons from 2010 to 2025.
- UFC fight stats: a published fight with no strike counts is stored as unknown instead of failing the whole run. September and October 2026 UFC fight logs are backfilled for the current props board.
- NHL ingests resolve a published player's NHL ID owner themselves instead of refusing the run.
- Tennis identities resolve from publisher data when names don't match.
- MLS radio uses a play button, as MLB and NHL do.

### Operations

- The backend Docker image no longer includes host data. The compose file mounts the NHL research feed read-only.
- The daily NHL grade timer refreshes the NHL previews and standings.

## v0.9.9

### Scoreboard

- Live football clocks use a padded `MM:SS` countdown and ordinal quarter; overtime is labeled
  `OT`, `2OT`, and so on. NHL periods after the third are labeled as overtime.
- Soccer live rows show the match minute without repeating the half, and completed matches read
  Full Time. Break and delay wording remains visible.
- Game detail headers show scheduled kickoff time and keep refreshing through kickoff and final.
- The live control now sits with the league filters. Scoreboard filters scroll horizontally and
  game rows use the full card width.

### Props

- Refined slate player rows and made the props tabs scroll horizontally without a visible
  scrollbar.
- Added desktop scroll controls to the Choose a market rail when its options overflow.

## v0.9.6

### The NBA comes from the NBA

- **Rosters from nba.com.** All 30 team pages are read and validated as one population before
  anything is written, then published as one snapshot (620 players). Every player now carries
  the league's own player id in the crosswalk. Identity never rests on a name alone: team,
  the transfer nba.com records, a move dated after our last roster, our own logged team, or a
  reviewed birth date. Nothing is asked of ESPN.
- **The schedule, with the league's game ids.** `nba_schedule` holds every 2026-27 game as
  nba.com publishes it: 66 preseason games, 1,206 regular-season games and the Cup final.
  The 24 Cup games nba.com has not created yet, and the six Cup knockout slots whose teams are
  undecided, are recorded as exactly that.

### Previews say only what is true of the game

- No preview is written more than 48 hours before tip, and one written earlier is not shown.
- When the standings belong to another season, or nobody has played yet, or they cannot be
  read, no record, rank or recent form is given to the writer. A preseason game is written as
  an exhibition. A game with nothing to say gets no preview rather than a paragraph about
  having nothing to say.

### Scores

- Every preseason game carries a quiet preseason label, in every league that publishes one.
- A postponed match reads as postponed, not as a 0-0 final.

### Fixes

- Soccer game logs fetch the box score once the scoreboard says the match is over, and a match
  that has not kicked off no longer holds settlement.
- Underdog props are read from the pick'em search; the bulk book now answers 426.

### Data

- NCAAF: the 2026 FBS roster snapshot (137 teams, 15,672 players, from CFBD) is published.
  The code that will read it is not in this release.

## v0.9.5

### Fixes

- Frontend images exclude workstation-only report symlinks from `public/`. Absolute
  links into a sibling repository previously entered the image as broken links and made
  the standalone Next.js server crash while scanning public routes.

## v0.9.4

### The current NHL season is published, and the year is selectable

- **NHL rolled over.** The 2026-27 roster, season totals, game logs and standings are
  published from the league's own endpoints rather than carried over or rebuilt from the
  games we happen to hold. `ingest_nhl_roster.py` validates the whole 32-team population
  before it opens a write, resolves by NHL id first, and publishes one atomic snapshot.
  `ingest_nhl_logs.py` is game-oriented: it reads a completed game's official boxscore and
  publishes that game's appearances and both teams' stats in one transaction, replacing a
  per-player path that issued 1,240 requests and could leave a partial write behind.
- **Standings carry their season, and you can switch it.** `league_standings_snapshots`
  stores a validated 32-team table per season. The league publishes every season's own
  `standingsEnd` date, so a completed season's final table is fetched from it rather than
  rolled up locally. The NHL standings tab now offers 2026-27 and 2025-26.
- **Goalies read as goalies.** The profile serializer was choosing the skater stat shape
  for every NHL player, so saves and save percentage rendered under skater labels.
- **Readiness says what it measured** (`league-readiness-v3`). The check named `schedule`
  was counting `team_game_results`, which holds completed games, so its preseason zero read
  as "the publisher has no schedule" when the publisher has a full one. It is now
  `completed_team_results`, and NHL gains a `roster_snapshot` check carrying source, season,
  capture time and age. Current-season staleness warnings arrive before a season starts,
  rather than after the opportunity is gone.

### The DraftKings MMA pool captures itself

- **The optimizer no longer depends on someone opening the page.** `ingest_ufc_dk_pool.py`
  captures the pool twice a day on its own timer and stores it; the board reads that and only
  fetches live when nothing is stored or what is stored is over four hours old. A publisher
  outage now degrades to a pool captured earlier rather than to an empty tab, and the
  response answers in milliseconds off the database.
- **A publisher disagreement is not a dead pool.** RotoWire's event list and its salary feed
  disagree during fight week: a replaced fighter stays priced after losing his bout and his
  replacement is in the bout before he is priced. Every such case was a 502 that emptied the
  whole board. Each is now excluded with a count, the whole bouts are served, and the board
  says what was left out. Only genuine ambiguity still fails closed.

### Fixes

- NHL season reports page in stable player-ID order, so live stat changes cannot move a
  player across a page boundary and silently replace another player with a duplicate.
- The NCAAF position backfill resolves ESPN's `AF` team code to the stored `AFA` code,
  allowing Air Force roster positions to publish with the rest of the league.
- NHL projections match every source their history was written under. Pointing the market map
  at the new boxscore source alone cut the projection window off from 51,143 legacy log rows.
- The UFC optimizer permits both fighters of a bout in one lineup, and reads the contest's own
  lock time rather than inferring one from fighter start times.
- Bovada player props are no longer filtered on the display group's name.

## v0.9.3

### Identity, and the work that was already done

- **The player-identity merge has one path again.** `spine_merge.py` replaced five per-league
  dedupers on 2026-08-24, but all five stayed runnable and `AGENTS.md` still named two of
  them. They touch 5, 3 and 1 of the 14 tables carrying a `player_id`, of which only 5 declare
  a foreign key, so an orphaned reference raises nowhere and the row just stops joining.
  Measured: 129 orphaned references on prod, 98 on dev. The superseded scripts now refuse and
  name their replacement.
- **`prior_art.py` asks what is already here.** A replaced script can refuse; a measurement
  that was already taken cannot. This searches module docstrings first, because that is where
  this repo records its measurements, then skills, `AGENTS.md` and `docs/`.
- **A schema guard that was already firing has been re-armed.** `test_spine_merge`'s column
  pin is, by its own docstring, the thing that fails when the schema grows. It was failing,
  red among suite failures nobody re-read. Prod has since gained two `player_id` tables.
- **Published rosters now own MLS identity creation.** FotMob and MLSsoccer roster rows are
  collapsed by publisher spelling plus club, retain both native IDs, and publish one canonical
  player before props ingestion runs. The request path now resolves that durable binding or
  queues the miss; it never creates a player from a sportsbook spelling.
- **Ambiguous roster identities stay visible.** Same-name players at different clubs and
  publisher transfer disagreements are counted and refused instead of guessed. Publisher
  spellings replaced five manual MLS aliases; only the reviewed Saba transliteration remains.

### Fixtures belong to the league claiming them

- **A game can only be created under a league both its clubs belong to**, enforced where games
  are created rather than in one ingest. Club membership is published by FotMob, not by ESPN,
  whose per-minute budget is shared with the serving path.
- **A cross-league cup must actually cross.** Six of ten Leagues Cup fixtures were not Leagues
  Cup: four Liga MX league games and two MLS games, one of them a duplicate of a fixture
  already held correctly. Relabelled and folded without losing settled results.
- **An unverifiable fixture cannot mint a game.** When the club vocabulary cannot be built,
  existing fixtures still refresh and new ones are refused, instead of admitting whatever a
  relay published.

### Data that had stopped arriving

- **The ingest registry.** Adding a job and scheduling it are now one act: an entry declares
  its cadence, the host budget it shares, and how an outsider can tell it ran. Adopted the
  ingests that had no timer, including one that had never run on a schedule at all while MLS
  appearances went 28 days stale.
- **Settlement runs all day.** It was scheduled only between 19:23 and 03:53 and capped at
  300s, which killed 14% of runs mid-backlog.
- **MLS appearances no longer depend on ESPN**, and the FotMob ingest no longer re-fetches
  the whole season on every run.
- **NCAAF rosters cost 2 requests instead of 149**, from CFBD rather than ESPN.
- **The MLS log migration is unblocked.** One orphan log aborted it entirely; 8,334 rows have
  since reached prod.

### Props board

- Over and under stay together when a row wraps, and prices appear in one place and only when
  they are real: the pick'em conversion constant is no longer shown as sportsbook odds.
- The line selector picks a line, not a provider.
- The match form no longer names the data provider.

## v0.9.2

### Identity and fixture integrity

- **NCAAF boxscores no longer create player identities.** CFBD roster
  publication owns the spine, while game logs resolve positive athlete IDs
  onto it, queue misses visibly, and reject negative-ID team aggregates without
  deleting the legacy rows that already reference them.
- **Soccer fixtures must belong to the league claiming them.** The shared
  creation guard requires both clubs to match the stored league membership,
  and Leagues Cup additionally requires one MLS side and one Liga MX side.
  Club membership is published from FotMob rather than consuming ESPN's
  constrained request budget.
- **Previously mislabelled soccer fixtures were relabelled and folded without
  losing settled results.** The four remaining Leagues Cup games are genuine
  MLS-versus-Liga-MX fixtures; unsupported Serie A stays refused rather than
  being filed under MLS.

### Props board clarity

- **Over and under stay together when a market row wraps.** Alternate lines
  remain behind one selector, and selecting a line no longer silently changes
  the provider.
- **Prices appear in one consistent place and only when they are real.** The
  pick'em conversion constant is no longer presented as sportsbook odds.
- **Source and settlement failures are visible.** Fixture verification fails
  closed when its membership evidence is unavailable, soccer appearance
  matching covers the publisher's UTC date boundary, and registry scheduling
  keeps freshness gaps measurable.

## v0.9.1

### Props history and slate integrity

- **UFC recent form now comes from UFCStats and opens automatically.** The
  active DraftKings optimizer selects the next unlocked Classic pool, removes
  publisher-cancelled fights, handles previously unseen fighters by stable
  source identity, and shows an explicit unavailable state instead of a card
  whose lock time has passed.
- **Alternate prop lines are consolidated into one readable question.** Over
  and under share one row, alternate lines live in the same dropdown pattern
  used by the Props board, and the public-tunnel browser check discovers and
  verifies a real multi-line offer rather than relying on a fixture.
- **Tennis total-games and match-winner history is now published from official
  US Open results.** Every completed singles match contributes two player logs,
  one winner and one shared game total, with unresolved records reported rather
  than guessed.
- **Soccer form is DB-first and source-honest.** The request path reads persisted
  FotMob logs and no longer performs a hidden ESPN fallback or invents missing
  stat fields.

### Tennis, boards and navigation

- **ATP and WTA now share one Tennis destination and searchable ranked-player
  experience.** News and scores retain tour context without duplicating the
  top-level league surface.
- **Underdog tennis props are charted from official US Open point histories.**
  Six tennis markets are registered, and markets without support remain
  explicitly no-history instead of displaying fabricated values.
- **The Plays, Upcoming and Live Discounts boards expose the state needed to
  act.** Set-watch context, serve floors, collapsed parlay rows, series filters,
  match-not-playing warnings, seed mismatches and explicit sorting are visible
  where decisions are made.

### Pipeline and verification

- **Props provenance and coverage are repeatable release gates.** UFCStats
  history acquisition, current-board coverage, stale-pool handling and the
  public Props/UFC optimizer journey are exercised end to end.
- **NCAAF zero-stat appearances settle from proven completed games,** and
  Leagues Cup/Liga MX slate props are live-backfilled while preserving honest
  no-history states.

## v0.9.0

### NCAAF props are published, charted and settlement-ready

- **RotoWire's college-football board now reaches the product through one
  fixture-linked ingest.** The provider payload is fetched once and reused for
  NFL, MLS and NCAAF; each NCAAF offer must match an independently persisted
  scoreboard fixture by both teams and kickoff before it can create a game.
  The first live publication covers all eight Aug. 29 games and five providers:
  PrizePicks, Sleeper, Underdog, FanDuel and Caesars.
- **The pre-kickoff archive recovered the game the live feed had already
  removed.** UNC at TCU was restored from the 2:32 AM capture without allowing
  the older archive to overwrite newer live lines. Exact archive replay is
  idempotent, and unresolved FCS identities remain queued rather than guessed.
- **NCAAF is selectable on the Props board and its existing game logs now power
  honest history charts.** The public DEV board was verified at desktop width
  with all eight games, alternate providers and lines, and no browser or network
  errors. Markets absent from historical logs still say no history instead of
  drawing fabricated zeroes.
- **All 17 accepted NCAAF market shapes can settle from ESPN's completed
  boxscore.** This includes the two halves of C/ATT, FG and XP made/attempted
  pairs, passing/rushing and rushing/receiving compounds, and total touchdowns.
  Stable ESPN athlete IDs own the join when canonical school abbreviations
  differ from the boxscore.

### Leagues Cup player props, from the one source that publishes them

- **Twelve stat markets on all four fixtures, where every reachable source had
  zero.** Shots 477, shots on target 301, goals 234, goal+assist 199, assists
  157, tackles 140, fouls 129, and single-figure counts on passes attempted,
  clearances, dribbles, crosses and shots assisted. 1,723 props served across
  Monterrey/Chicago, Leon/Salt Lake, Toluca/Austin and America/Columbus.
- **The audit that preceded it is in `docs/PROPS-SOURCE-AUDIT-2026-08-25.md`,
  and its first conclusion was wrong.** It read the relay's empty soccer board
  as "not posted yet" and predicted the fixtures would arrive near kickoff.
  Falsified by direct comparison: PrizePicks had Leon vs Real Salt Lake priced
  while the live relay payload contained none of those players and none of the
  eight clubs in 6.6MB. The relay is a curated subset of PrizePicks, not a
  mirror of it -- its entire soccer board was 22 props on Real Madrid vs Real
  Sociedad. `lines.php` listing `prizepicks` as a book means we reach what
  RotoWire republishes, not what PrizePicks prices.
- **PrizePicks blocks this datacenter estate-wide**, measured: `api`,
  `partner-api`, `app` and `www` all return 403 with a byte-identical error id,
  and a path that does not exist returns 403 rather than 404, so the block fires
  ahead of routing. `backend/tools/pull_prizepicks.py` fetches the payload from
  a machine PrizePicks answers; `ingest_prizepicks_props.py` reads that file and
  does not fetch.
- **Only 16 of 1,653 lines are standard.** The rest are demon and goblin --
  boosted alternates offering More only -- and the variant is carried in
  `source` rather than flattened, because a demon read as a plain over/under is
  a different bet than the one the book is taking.
- **Kalshi and Bovada are closed by measurement, not assumption.** All 3,511
  Kalshi sports series enumerated: eleven Leagues Cup series, every one
  team-level, and no soccer player-stat series anywhere on the platform. All
  2,213 Bovada outcomes across the four fixtures scanned through the per-event
  path with `marketFilterId` dropped, which returns 64 market groups instead of
  the coupon's 3: the only stat vocabulary present is assists and shots, almost
  entirely inside combo parlays.

### Settlement, closed end to end

- **Grading now reaches these props at all.** `settle_game` dispatched on
  `league == "mls"` alone, so a Leagues Cup fixture fell through to the boxscore
  path -- which soccer summaries never populate, since their `boxscore` carries
  only `teams` and per-player stats live under `rosters`.
- **The soccer market map knew goals and assists and nothing else.** Shots,
  shots on target and fouls -- 907 of the priced props -- had no mapping. Added
  using ESPN's own field names, verified against a real completed fixture.
  Tackles, clearances, crosses, dribbles and passes attempted are deliberately
  left out: ESPN publishes none of them for this competition, measured at 0 of
  1,640 rows, so they stay ungraded rather than being mapped to a near-miss
  field and graded wrong.
- **1,640 game logs across all 52 completed fixtures**, 740 players, none
  unlinked. `players WHERE league='lcup'` has always held zero rows, so every
  Leagues Cup athlete had resolved against an empty roster; they route to the
  `mls` and `ligamx` spines that own them, failing closed where a club code
  names both.
- **Three of four fixtures had no `espn_event_id`,** and settlement returns
  early without one. The linker compares club names by exact containment and we
  store `CF Monterrey`, `Club Leon` and `Club America` where ESPN publishes
  `Monterrey`, `Leon` and `America`, so it matched Toluca and nothing else. It
  now reuses the published-spelling generator the RotoWire ingest relies on
  rather than adding a fourth club-name matcher.

### The board reads as one board

- **One question, one row.** Bovada's anytime goal scorer and PrizePicks'
  `goals 0.5` are the same bet, and the slate listed both -- 146 duplicate rows.
  The priced row wins, which is not a preference between books: a line carrying
  odds answers strictly more than the same line without them.
- **The card header counts the way the card counts.** It used `COUNT(p.id)`
  while the card dedupes per player, so the header said 495 and the card listed
  454.
- **One competition, one name.** The day-group heading uppercased the league
  key, rendering a "Leagues Cup" pill directly above an "LCUP" heading over the
  same two games.

### Data

- **The relay publishes twelve soccer markets and we mapped eight.** Tackles,
  Passes and Fouls Committed were counted as UNMAPPED and discarded on every
  run; 44 props recovered across five archived days. Both Fantasy Score markets
  stay unmapped on purpose, as the MLB ones do: a composite of a scoring formula
  the publisher does not send cannot be settled.

### Navigation, radio and the props odds rule

- **Sport-first navigation shipped**: the leagues hub is organized by sport
  with a tennis hub (major draws, ATP/WTA rankings) and a multi-sport Predict
  page. The wrong dev push that dropped them was reverted; the feature branch
  was reconciled against dev conflict-by-conflict and merged back with the
  full suite green (2,025 backend, 56 frontend).
- **Eighteen MLB/NFL/soccer clubs carry verified per-team English radio on
  game detail**, sourced from `data/radio-mls.json` (live HTTP-200 audio
  probes; the meta rule holds — no fabricated callsigns or URLs). The relay
  transcodes each to MP3; uncovered clubs render no player at all.
- **The props odds taxonomy is documented** (`docs/PROPS-ODDS-TAXONOMY.md`):
  real sportsbook odds vs the pick'em -137 placeholders, measured per source;
  which league+market combinations have real coverage and which survive only
  through the placeholders (MLS depth, NFL specials).
- **Schema-discovery gate updated for the new appearance tables**: dev's
  spine covers 18 player_id tables after `player_game_logs_ufcstats` and
  `tennis_ranking_snapshots` joined; the pin documents why, prod follows on
  migration.

## v0.8.14

### Scoreboards and game tabs survive normal production uptime

- **Scheduled and completed slates no longer disappear when an upstream refresh
  fails.** Interactive scoreboard readers may use the last persisted response
  after its normal freshness window, while live games and batch ingestion still
  fail closed instead of presenting stale state as current.
- **Game-detail tabs no longer stop working after 100 lifetime ESPN requests.**
  The obsolete process-lifetime counter is gone; the measured sliding request
  budget and shared cache remain in force.
- **Liga MX is now a first-class stored scoreboard and game-detail league.** Its
  fixtures are normalized, persisted, exposed in score filters, and routed to
  the soccer summary, play-by-play, and information tabs.
- **The production MLS 2026 FotMob provider season is complete.** All 314
  finished fixtures produced 9,679 provider rows; 8,954 resolve to canonical
  players and 725 remain explicitly unresolved rather than guessed. The
  importer now waits through normal short SQLite writer windows and reports
  duplicate re-ingestion as unchanged.

## v0.8.13

### The news pipeline stops burning the shared nitter fleet, and game detail stops asking ESPN for what we store

- **`ingest_league_news` was sending ~130 nitter requests a day against a
  fleet that died the week of Aug 24** (nitter.net 410 Gone, xcancel served
  an X Corp cease-and-desist dated Aug 24, tiekoetter 429ing every account
  surface). Two timers daily x a three-mirror probe ladder x 15 timelines,
  all refusal traffic, on hosts that rate-limit by IP — which this box
  shares with the newsletter's corpus poller. **One attempt per mirror per
  run now**, privacyredirect dropped from the list entirely, and a dead
  fleet prints its per-host statuses and skips the run loudly instead of
  returning empty as if it were a quiet day. Worst case with every mirror
  down drops from ~130 refusals/day to under 8.
- **Game detail reads state, period, clock, status detail and live score
  from the scoreboard snapshots before it considers ESPN.** Every page load
  spent two publisher calls on values the minute-by-minute ingest already
  had on disk, and because those calls sit behind bare excepts, a routine
  403 silently rendered no score on a live game — reported on Leagues Cup
  America/Columbus, snapshot 2-0 Halftime, page blank. Tests cover both
  paths (`test_game_detail_db_first.py`, `test_game_detail_live_status.py`).
- **Crew radio relay switched to 97.1 The Fan** (WBNS-FM) after the previous
  stream dropped mid-fixture.

## v0.8.9

### Two scoreboard defects reported from real use, both diagnosed rather than guessed

- **Going back from a game detail no longer loses your place.** Browsing back a
  few days, opening a game and pressing back landed on today with no league
  filter. `pages/scores.tsx` read `?date=` and `?league=` into state and never
  wrote either back; there was no `router.push` or `router.replace` anywhere in
  the file, so changing the day or the chip left the URL at a bare `/scores`,
  and back restored exactly that. Every state change now writes the query
  shallowly, because the board loads from its own effect and a route change must
  not refetch the page. Defaults stay out of the URL so `/scores` keeps meaning
  today and all leagues, and `?live=1` survives a day or league change since it
  is read from the same query.
- **A game detail tab that failed once no longer stays empty forever.** Two
  defects, both of which render an EMPTY tab instead of raising, which is why
  this read as missing data rather than a failed request. The load latch was
  keyed on the tab name alone, and Next.js reuses the page component across
  `/game/[league]/[gameId]` navigations, so moving between games kept the
  previous game's latch and the new game never fetched. The latch was also set
  before the await resolved with nothing catching a rejection. The key now
  carries the game identity, and a failure un-latches so returning to the tab is
  a real retry.
- **The backend was never at fault**, measured against production for
  2026-08-20 game `401816603`: `boxscore` returns 2 teams and 4 player groups,
  `playbyplay` returns 9 periods, `gameinfo` returns the venue and attendance.

### Docs

- **`docs/ROADMAP-2.md`**, a staging file with an expiry date, holding new work
  while `ROADMAP.md` is being rewritten in two places at once. It merges into the
  roadmap and is deleted once the sport-first navigation branch lands.
- **The NFL prop markets we receive and cannot grade**, measured against one day
  of the RotoWire relay rather than listed from memory, including which of them
  need a sum rather than a stat key and which need a parse.

## v0.8.8

### Props scheduling has one owner, and the pipeline is graded at every stage

- **All props providers run through one registry** rather than a unit per
  publisher. Scheduling is single-owner and observable, cadence state is
  committed with its audit row, and the timing contract is written down. Every
  timer the runner installs is `OnCalendar`, never monotonic: the previous
  `OnBootSec`/`OnUnitActiveSec` pair sat in `SubState=elapsed` with no next
  elapse from 2026-08-21 while reporting `enabled` and `active`, and Bovada props
  went three days stale with nothing saying so.
- **A coverage gate grades the props pipeline at every stage and blocks a release
  that regresses it**, with the baseline held per DATABASE rather than as one
  number for both, since dev and prod legitimately differ in volume.
- **A quiet run is no longer read as a red run**, and source errors are named
  instead of only counted.

### The spine repairs itself generically, and duplicates cannot grow silently

- **`spine_merge.py` replaces five one-off dedupe scripts** (`dedupe_mlb`,
  `dedupe_nfl`, `dedupe_prop_games`, `merge_mls_prop_players`,
  `apply_ufc_history_merge`), none of which were gated or scheduled. It
  discovers referencing columns from the schema every run, because 14 tables
  carry a `player_id` and only 5 declare a foreign key, so 9 were unenforced.
  The old scripts touched 3, 5 and 1 table respectively; `dedupe_nfl` missed all
  eight `nfl_*` tables.
- **A gate blocks the duplicate backlog from growing**, proved to fail rather
  than assumed to: `FAIL nfl: suspected spine duplicates rose 500 -> 536`,
  exit 1, and clean again on restore. A duplicate never raises on its own, it
  just splits one person's props across two rows.
- **UFC spine harvested from the published card**, with a fighter ESPN holds but
  no card carries now resolved off the roster set rather than a search rank, and
  ESPN's spelling adopted as canonical with ours kept as an alias.

### ESPN traffic: the largest saving of the release, and two self-inflicted blocks closed

- **We polled tomorrow forever. 8 requests per run down to 1.** `needs_refresh`
  asked "is every game final?", and on a future date nothing is final because
  nothing has started, so the answer was always ask again, every 10 minutes, for
  a schedule that cannot change. The asymmetry is what made it a defect: a league
  that published NOTHING for tomorrow was backed off 3h, while a league that
  published a schedule was asked 144 times a day. Measured live at ~1,440
  requests/day across both environments, roughly 19% of scoreboard traffic and
  13% of all ESPN traffic, and it grows with the season. Tomorrow's board is
  unchanged, simply no longer re-fetched.
- **This also removes an ESPN call from the serving path.**
  `routers/games/scoreboard.py` reads `needs_refresh` to decide whether a page
  load falls through to the publisher, and that path took 13 of the day's
  refusals.
- **Four batch fan-outs are now paced** (`link_prop_games`, `settle_props`,
  `pregenerate_game_stories`, the UFC harvest), with the four knobs a batch ESPN
  caller has to set living in one place. `link_prop_games` stayed unpaced because
  its own docstring stated the superseded count model, so a function that said
  pacing buys nothing was left unpaced; the old claim is kept quoted beside what
  replaced it.
- **Jobs no longer share a minute.** Every claimed minute was mapped before
  restaggering rather than picking a free-looking number. Staggering changes when
  jobs run and never how much any one may spend, which is why the pacing above
  matters more than the schedule.
- **The disk cache was configured and never enabled on the pollers.** It is now.

### Honesty fixes in the instruments themselves

- **The spend log recorded 8 refusals that never happened.** They were mocked
  requests written to `data/http-spend.jsonl` as real, which is how a gated
  endpoint was diagnosed from traffic that did not exist.
- **A Bovada team market is not a player prop.** Team totals filed under a
  display group called "Score Props" split on `" - "` exactly like a player
  market, so the club landed in `player_name` and all 120 NBA outcomes were
  rejected. Fixed at the parser, where the fixture's competitors are known.
  Bovada publishes no NBA player props at present.
- **An MLS board carrying another competition's rows is not a failure**, and MLS
  2026 game logs exist, so the staleness expectation that asserted otherwise was
  asserting history.

### Docs

- **Sport-first navigation design** (`docs/DESIGN-sport-first-navigation.md`):
  the top-level entity on `/props` and `/leagues` becomes the sport, with a
  competition row only where we carry more than one competition in that sport.
- **The roadmap's production section was three releases stale** while a section
  below it carried same-day entries. It is now re-measured against the running
  containers, with the open items and the tennis rankings work recorded.

## v0.8.7

### RotoWire NFL props now publish on a schedule, in both environments

- **RotoWire was collecting but never publishing.** The archive job captured
  the relay every day and the probe logged live offers, but nothing anywhere
  ran `ingest_rotowire_props.py`, so both databases sat frozen at the
  2026-08-19 backfill while the relay moved on. The probe writes only to DEV's
  `source_probe_log`, which is why DEV looked alive and PROD looked off; that
  difference was accidental, not a setting.
- **NFL props are current in DEV and PROD.** From one relay fetch: 293 of 1,036
  published props are Game category, ingesting as 410 new and 730 refreshed
  across 16 games and 151 players, with **zero players queued as unresolved**.
  Coverage moved from 5 days stale to same-day across all three relay labels:
  `rotowire:underdog` 384 to 510 rows and 12 to 13 markets,
  `rotowire:prizepicks` 438 to 596 and 9 to 12, `rotowire:sleeper` 260 to 386
  and 6 to 7. Fourteen NFL markets are live, led by receiving yards, rushing
  yards and passing yards.
- **NFL had no other source.** Bovada publishes no NFL at all, so before this
  the league's props could not refresh from anywhere.
- **Scheduled every 6h against both DBs**, matching the existing RotoWire probe
  cadence so no new request rate is added to the publisher; the relay is one
  request per run. The units take a per-environment `flock` and treat a missed
  lock as success, the pattern the UnderDog unit already uses.
- **Soccer is deliberately not scheduled.** The MLS leg failed loud on its
  first run: a non-empty board produced zero props because 236 rows sit under
  the soccer label without being MLS fixtures. The ingest refuses rather than
  writing garbage, and soccer gets its own look before it gets a timer.
- **Kambi removed.** No timer, no capture since 2026-08-17, zero rows in
  production. The ingest script is deleted; its DEV rows and their 1,324 graded
  results stay as settled history.

## v0.8.6

### UFC UnderDog props now fail closed without leaving known fights behind

- **Repaired all four August 22 UFC fights that UnderDog published but the
  identity spine rejected.** ESPN card `600060493` independently confirms the
  authoritative display names: `Reinier de Ridder`, `Serghei Spivac`, `Wes
  Schultz`, and `Chris Padilla`. The reviewed migration preserves the prior
  and UnderDog variants as aliases and binds only their immutable UnderDog
  fighter keys; it never fuzzy-matches or creates a new player.
- **Made the review set reproducible and atomic.** The repair now validates
  unique candidates and refuses conflicting native keys before committing the
  full set. Its focused fixture covers all four fights alongside existing
  source-key, alias, and duplicate-game protections.
- **Verified current DEV coverage from one source fetch:** 13 scheduled UFC
  fights, 26 fighters, 170 balanced UnderDog props; all 13/13 games resolved,
  with zero rejected games or queued fighters. Production remains unchanged;
  its current props database has no UnderDog rows.
- **Stopped the MLB full-refresh job from erasing MLB's published counting
  line.** Statcast rebuilds a player’s display row, so the production pipeline
  now runs the two-request MLB StatsAPI enrichment immediately afterwards.
  Production’s 2026 repair restored pitching innings on 785 rows and ERA/WHIP
  on 784 rows from the publisher; 29 published pitchers without a canonical
  identity remain explicitly unlinked rather than guessed.

## v0.8.5 (unreleased)

**Already running on prod.** The backend container was rebuilt 2026-08-19 23:13 carrying
these four commits, because the SQLite fix could not reach production as data. Prod has been
serving untagged code since; cutting this release is what gives the running image a name.

### One database was in a mode the other was not, and only prod paid for it

- **Prod served HTTP 500s because SQLite gave up on the lock after 5 seconds.**
  `legendarypicks-props-prod` exited 3 with "2 of 14 mlb games failed to POST" every 30
  minutes, and underneath was `sqlite3.OperationalError: database is locked` coming back out
  of the API as a 500. **Prod was `journal_mode=delete` while dev was `wal`.** Under `delete`
  a writer takes an exclusive lock on the whole database and every reader waits, so prod's
  API reads, the per-minute `scoreboard_snapshots` writer and the 30-minute props ingest all
  serialised against each other. **Dev could never reproduce it**, so this survived as a
  property neither database was measured on. Prod is now WAL and `_init_db` re-applies it on
  startup, because WAL is state on a FILE and a restore from an older backup would silently
  undo it with no diff to point at. `_core._db` (the API's helper, imported by 61 non-test
  modules) and `scoreboard_store._db` (the per-minute writer) take a 30s busy timeout instead
  of the 5s default. **Two scheduled scripts had to be fixed first or the flip would have
  killed the nightly history refresh:** `apply_ufc_history_merge` and
  `run_mlb_daily_history_ingest` both asserted `journal_mode == "delete"` before
  `BEGIN IMMEDIATE`. That was never a durability property, since `BEGIN IMMEDIATE` behaves
  identically in WAL; it was "am I really pointed at production?", true only because prod
  happened to be `delete` and dev happened to be `wal`. Now checked against a set that still
  refuses `off`, the mode that genuinely cannot be rolled back. Verified end to end: the
  23:20 history refresh applied 2 identity rows through that exact path.
- **The props ingest filed a game on the UTC day, not the day it is played.**
  `bovada_scraper/direct.py` `_wc_event_date` returned the UTC date of kickoff, and its own
  docstring said so. It ran every 30 minutes and `cli.py` routed **every** league through it,
  so a backfill alone would have been undone inside the half hour. **150 rows on dev and 77
  on prod** across MLB, MLS and UFC, plus 29 prod MLB rows matching neither convention. The
  real cost was the compensation built around it: `link_prop_games` searching neighbour
  slates, `settlement/mlb_api.py` trying three candidate days,
  `ingest_underdog_props.py` matching `BETWEEN date-1 AND date+1`. `_wc_event_date` now
  returns `_slate_day(league, ...)` with `league` required rather than defaulted, because
  tennis buckets by UTC on purpose. Shipped as one commit with its migration, since a fixed
  ingest against unmigrated rows mints a duplicate for every game.
- **Two more places compared a local slate day against a UTC today.** Same defect, two more
  sites, both visible only between UTC midnight and local midnight.
  `scoreboard_store.needs_refresh` compared a New York `game_date` against the UTC date; the
  UTC date rolls over at 20:00 ET, so from 8pm to midnight Eastern an empty slate was told
  "day is over and published no games" and the backoff that exists to catch a late addition
  was skipped, during the four hours a late addition is most likely.
  `routers/props._KICKOFF` fell back to `pg.date || 'T23:59:59Z'` for a row with no
  `start_time`, which after the convention fix meant **7:59pm Eastern**, so such a row
  dropped off the board mid-evening and only looked roughly right because the 3-hour grace
  pushed it to about 11pm. Both now use the code's own idea of today.
- **A caller that is not an import is a caller a split cannot see.** The 2026-08-18 package
  split left `/etc/cron.d/legendarypicks-pipeline` running `bovada_scraper.py mlb --ingest`,
  dead for 7 consecutive runs. The repo copy of that same cron had already been fixed to
  `-m bovada_scraper` and never reinstalled, so **git was right and the file that actually
  runs was wrong**, which no code review could have caught. Removed rather than repaired:
  the props timer already runs `-m bovada_scraper all --ingest` every 30 minutes and `all`
  covers MLB, so repairing it would have restored a second concurrent Bovada writer on one
  database. `espn_client` and `ingest_ufc_fight_stats` both kept an
  `if __name__ == "__main__"` block in `__init__.py`, which `-m` never fires, so neither
  package was runnable at all; both now have a `__main__.py`. New guard:
  `scripts/check_command_targets.py` reads **installed** host config rather than the repo
  copy, expands shell variables, honours systemd `WorkingDirectory`, skips disabled lines,
  and exits 1 on any dead target.

### Data repaired in place

- **Duplicate `prop_games` folded and props deduped.** Three pairs were one game stored
  twice (prod 357 into 341, dev 563 into 560 and 608 into 594). `dedupe_props.py` then
  reconciled both databases: prod props **62,835 to 58,480** with 250 redundant results
  dropped and 1,452 odds snapshots repointed, dev **69,069 to 68,697**. Both now hold zero
  duplicate prop groups, which they did not before: 670 groups existed on prod and 170 on dev
  independently of the folds.
- **A doubleheader and a duplicate are still indistinguishable to the ingest's match key**,
  but no longer invisible. `prop_game_merge.shared_match_keys` states the rule nothing in the
  codebase could: the published final separates them and nothing else does. An **unsettled**
  pair is called a duplicate deliberately, because guessing "doubleheader" lets a real
  duplicate serve the same prop twice. Prod: 0 shared keys. Dev: 1, and it is the real
  2026-07-27 Reds/Guardians doubleheader that ESPN confirms was postponed and replayed as two
  games on 07-28. **The underlying fix is a schema change and has not been made.**
- **UFC rankings were seven weeks stale in production.** `GET /api/ufc/rankings` is live and
  had been serving a **2026-06-30** scrape as current; **81 of 208 ranked slots were wrong**,
  though no champion had changed. The weekly ingest existed in the repo cron and had never
  been installed. Prod refreshed, cron installed, copies in sync. Note the endpoint still
  returns no `captured_at`, which is how this hid.

## v0.8.4 (2026-08-19)

### A second props publisher, and the gate that was not looking

- **NFL and MLS props from the RotoWire relay, which we were archiving and never reading.**
  NFL: **1,080 props across 29 games**, all 29 linked to their ESPN event id, 0 players
  queued, three books (underdog, prizepicks, sleeper). MLS: **362 props across 15 games**,
  86 of 87 players resolved. Only the publisher's `Game` category is taken; the ~750 NFL
  Season futures have no fixture to key on, so they are counted and reported every run
  rather than dropped silently. Soccer is five competitions under one label, so resolving
  **both** clubs against the MLS roster is the competition filter: 56 rows from La Liga,
  Ligue 1, Serie A and the EPL were correctly left alone. Identity binds the publisher's
  own player id, with fallbacks scoped to one club, because a looser name rule across a
  whole league is how a prop lands on the wrong athlete with nothing raising.
- **The board placed a game by a column that carried two conventions.** `prop_games.date`
  held the UTC date of kickoff on Bovada-created rows and the local slate day on ours, and
  the slate did `ORDER BY pg.date`. Identical 9:30pm kickoffs landed on two different board
  days. The slate now orders by the kickoff **instant**, pinned by a test that fails against
  the old ordering. Separately, **17 of 30 upcoming MLS rows had no `start_time` at all**
  (against 0 of 30 NFL, 0 of 10 MLB), so they could not be placed and fell back to the date.
  Every one already carried an ESPN event id. Both halves fixed: the ingest stops discarding
  the kickoff the relay hands it, and the stored rows were repaired from ESPN.
- **The prod stats audit had not run since the 08-18 split, and neither caller said so.**
  `audit_league_stats.py` became a package; `scripts/release.sh` guarded the whole audit
  behind `[ -f ...py ]` and skipped it in silence, while `verify-gates.sh` read python's
  exit 2 as *2 failures against a known 21* and printed that as progress. **v0.8.2 and
  v0.8.3 were both cut with it never running.** Both callers now use the package runner and
  an audit that cannot run fails loud.
- **MLB pitching was empty in production.** With the audit running again it reported the
  one thing it exists to catch: `innings`, `era` and `whip` present as columns with **0 of
  1,118 rows populated** on prod, against 735 of 1,075 on dev. A promotion that never
  happened, invisible to the schema diff because the columns were on both sides. Filled from
  MLB's own API: 784 pitching rows and 697 batting rows updated, 0 rejected. Blocking
  leagues now audit **80 passed, 0 FAIL**.

### Stories and spend

- **The LLM call is a provider chain, not a hardcoded vendor.** DeepSeek returning 402 took
  previews, recaps and narratives dark across 2,334 failures.
- **We were paying for hidden reasoning that ate the whole answer**, and the spend log was
  writing fake refusals into itself.
- **MLB stakes pointed at the walled host**, so every MLB story had none.
- **`paced_http` holds a per-host rate**, which is what the publisher actually counts. The
  measured limit is a burst rate, not a request count: 27,801 requests show the 1 hour
  window flat (1238 vs 1266) while the 60 second window separates cleanly.

### Board and scoreboard

- **The homepage leads with props and their history.**
- **The live section sits above the date control and ignores it**, because a game in
  progress is not a property of the day you are browsing.
- **A fight still being fought was labelled "Decision".** Every final now says how it ended.
- **The 08-18 split broke jobs living outside the repo**, including the props refresh, which
  was dead for a day. Closed the pyflakes blind spot that hid it, and the defect underneath.

## v0.8.3 — 2026-08-19

### The morning window, which nobody had looked at

- **The next-day button did nothing.** `_cap_schedule_candidates` only truncated a list and
  never filtered by direction, and the local rung feeds it a window that deliberately
  overruns the anchor by a day to catch timezone boundaries. So past instants shipped inside
  `future_event_starts`. Measured on prod: MLB offered **9 future starts of which 0 were
  usable**, ATP 0 of 16, UFC 0 of 1. Three leagues of four had a dead forward arrow. A field
  named for a direction now contains only that direction, keeping one day of slack on the
  near side because a 00:30Z start is the previous evening in the Americas.
- **The prod scoreboard timers had never been installed.** v0.8.2 shipped the code that reads
  `scoreboard_snapshots` and nothing filled it, so prod served an empty store and fell back
  to the publisher on every past day. Installed; the store went from 0 to 112 rows across
  five days on the first run.
- **"Cheap Quality, Live" was showing last night as live.** At 09:50 ET, before any first
  pitch, nine cards sat above the scoreboard: every one yesterday's game, every price 1 cent,
  including Tampa Bay at 1c after winning 6-0, captioned "touched the 19c level set pregame,
  stabilizing". The scoreboard directly below correctly said `pre` for all of them. Two
  causes, both fixed: it read the undated board, which in the morning is still last night, so
  it now reads the same date-keyed store `/scores` serves; and its failure path served the
  expired cache entry with **no age limit**, so once the build began failing it froze on its
  last good answer permanently. Bounded at 10 minutes, and past that it reports the failure.
- **The widget is off `/scores`.** It already lives on `/plays`. A trading signal does not
  belong above the scoreboard on a page called Scoreboard. It was added on 2026-07-04 and
  verified that evening mid-slate, the one condition in which it works.

## v0.8.2 — 2026-08-18

### The scoreboard stops calling a publisher to draw a page

- **The board stalled itself for 60 seconds at a time, and it was never ESPN.**
  `paced_http` answers an exhausted per-host count with `time.sleep(60)`, which is a batch
  job's behaviour running inside the serving process. Measured on prod: 46 minutes of uptime
  with almost no traffic produced **46 sixty-second pauses**, 38 of them inside a seven
  second window, because the budget check is unguarded and every caller in flight sleeps its
  own minute once the process crosses the ceiling. A cold board cost 22 ESPN requests, so the
  ceiling arrived about every five page loads. A request handler now **refuses** a spent
  budget and degrades down the ladder it already had; only a batch job waits.
- **Page loads no longer call a publisher at all.** `scoreboard_snapshots` holds the slate,
  fed by two timers: a schedule run every ten minutes and a live run every minute that
  refreshes only the leagues holding a game that has started and is not final. Nothing under
  way costs nothing. Measured through the handler: 22 calls, 355ms, 85 games, **zero**
  upstream requests, against 22 upstream requests and a stall before.
- **We only ask about leagues that are playing.** `league_activity` reads
  `leagues[0].calendar` out of payloads we already fetch, so it costs no extra request.
  Today that took 22 league/date pairs to 8. Nothing is hand-written: Leagues Cup looks
  finished on its league phase and is still asked, because ESPN publishes quarterfinals
  through Sep 1. And a `day` calendar can never say no, so day leagues gate on the season
  window only, MLB's own calendar omits a day it played 15 games.
- **Past days work.** `team_game_results` holds NFL only, so every other league had no
  finished-day rung and served a blank board. A finished day we have never captured is now
  fetched once and stored, so the second view is a SQLite read. One request per league-day
  for the life of that day, not one per viewer.
- **The day arrows work.** They asked ESPN on every click, so a refusal froze the board
  silently and the board would not step back past Sunday while UFC 330 sat in our own
  database. They answer from the store first. Arrow latency **0.7 to 3.1 seconds down to
  0.33 to 0.71**, after two more defects: `cod` was in the schedule-dates fan-out and 404s
  because it is not an ESPN league, and the click awaited `Promise.all` so the slowest league
  decided when the day changed.
- **A UFC card is named, not just its segment.** ESPN publishes the week on `name` and drops
  it from `shortName`, and the row's `card_segment` was beating its `event`, so three
  different Contender Series cards in one month all read "MAIN CARD" and the board never said
  which one. Now `Dana White's Contender Series: Season 10, Week 2 · Main Card`.
- **Call of Duty is reachable.** It is breakingpoint.gg, not ESPN, so nothing captured it and
  `schedule-dates` 404'd it: the board could never navigate to a COD day even when one
  existed. The ingest captures breakingpoint's whole schedule in one request. First capture
  found 15 matches across Aug 6 to 9, the Esports World Cup grand finals.
- **A backfill fetches a date range**, one request for a run of consecutive missing days
  instead of one per day, chunked below ESPN's measured 100-event response cap and split when
  a chunk comes back at the ceiling.

### Two ingests could spend one budget

- `paced_http._host_spend` is per process, so a declared ceiling of 60 means 120 across two
  runs. Two concurrent backfills, each stopping politely short of its own limit, took
  `site.web.api`, `site.api` and `sports.core.api` from answering to refusing. The scoreboard
  ingest now takes an exclusive lock; the live run waits briefly for it rather than losing a
  poll to a schedule run that takes seven seconds.
- **Outbound requests are now logged**, one line per request with host, endpoint, status,
  process and whether it was served from cache. No policy, no behaviour change. Every figure
  we have about ESPN's limit except the response cap is inferred from behaviour, and
  `spend_report.py` exists to replace that with data before any more machinery is built.

### Package splits, and the names they dropped

Eleven files over 1,000 lines became packages. Each split promised to keep the original
external surface and four did not, all the same shape: **a rebindable module global became an
import-time copy.** `nfl_mock_draft`'s `_DB` was copied, so 36 tests that thought they were
pointed at a fixture were **silently reading the real database**. `_availability_aggregates`
and `settlement._mlb_schedule` were not re-exported at all. Four data paths kept a single
`dirname` while moving a directory deeper, and `sqlite3.connect` creates a missing file rather
than failing, so those jobs would have run against an empty database and reported success.
Thirty dropped names restored, `settlement.DB` among them, which no submodule defined.

### Also

- Leagues Cup fixtures are filed under `lcup`, not `mls`, so a tournament goal cannot inflate
  an MLS regular-season denominator.
- A walkover renders as `WALKOVER`, not `FINAL`.
- An empty day that is over is final: the three-hour backoff exists for a postponement, and a
  finished day can have neither a postponement nor a late addition.

## v0.8.1 — 2026-08-18

### League hubs: a year on every standings table, and filters that look like filters

- **Standings named no season anywhere.** `/api/{league}/standings` served `team_strength`'s
  bare row list for NFL/NBA/MLB/NHL, so the table on screen had nothing saying which season it
  was (`0057f81`). It now serves an envelope carrying the season, the selectable years and the
  rows. `/api/{league}/strength` keeps the list shape: it is the selection prior, it has its
  own DB fallback, and several callers index it directly.
- **The season is not read from `season.year` on a default request.** Measured against the
  live publisher on 2026-08-17: NBA, MLB and NHL each reported **2027** while returning the
  **2026** table (Brewers 77-48 through 125 games, a season in progress), and 2027 is absent
  from their own `seasons[]` because it has no standings table yet. That field points at the
  NEXT season, not the served one. NFL and MLS agreed with their payloads. Trusting it would
  have labelled a live 2026 table "2027". A default request is corrected down to the newest
  year the publisher itself lists; an explicitly requested season is copied untouched, because
  that one is accurate (`?season=2015` returns STL 100-62, GS 67-15, CAR 15-1, NYR 53-29).
- **The year picker offers only seasons we hold** (`f880cef`). ESPN serves 24 to 25 years of
  standings per league; measured on `picks.db` we hold one to three (NFL `player_stats` 2025;
  NBA 2026+2025; MLB/NHL/MLS one each). Picking 2003 gave a standings table the rest of the
  site knows nothing about. Options now come from `player_stats`, `player_game_logs` and
  `team_game_results`, plus whatever season is actually being served, so the pill never names
  a year missing from its own option list. A table we cannot read is skipped, not counted as
  zero.
- **MLS standings switch year** (`f7121e0`), 25 published seasons read from the payload's own
  `seasons[]` filtered on `hasStandings`, never a generated range.
- **Filters are pills** (`563c525`, `3cd687f`, `a2d438e`). The standings season control was a
  captioned `<select>` and the stats tab had three separate button rows; both are now one row
  of `FilterPill`. Season leads everywhere, so the year sits in the same position on every
  league. With one option it renders as a static pill: the value still has to be on screen,
  but a control offering one choice invites a click that can do nothing. The visible caption
  is gone and the accessible name is not, it moved to `aria-label`.
- **The season stayed on screen when switching to Teams** (`8547502`). It lived on the players
  filter bar only, so the Teams sub-view dropped the year off the page while the table stayed
  season-scoped.
- **Every column of both stats tables sorts** (`79fe345`), and the two sort in different
  places on purpose. Team aggregates ARE the whole population (32 NFL teams, 137 in NCAAF), so
  sorting them in the browser is complete. The player leaders rows are the top N for the
  current stat, so sorting those client-side would answer "who played most among the scoring
  leaders" while the header says "who played most". A team with no value for the sorted column
  sorts last in either direction: ordering it as a zero is a claim about the team.

### League news on every hub

- **A News tab on all six league hubs, on UFC, and on the esports page** (`83dd359`,
  `244d052`, `f1732e8`). `/api/news/{league}` was already serving every league and nothing
  rendered it; measured 2026-08-18 each league carries 1 to 2 conversations, 0 to 6 narratives
  and 12 granular items.
- **It renders the News page's own component** (`35b297c`). `pages/news.tsx`'s `LeagueSection`
  moved to `components/News/LeagueSection.tsx` unchanged and both surfaces import it, so the
  hub tab and `/news` cannot drift. A test asserts the tab's markup is byte-identical to the
  News page's for the same data. The first cut of this was a second design of the same thing,
  with its own sections, labels and copy; none of it was asked for and all of it rendered.
- The hook reads `leagues[league]` rather than the whole payload: the endpoint keys every
  league in its response and populates only the one asked for, so a missing entry is an empty
  feed, never another league's news. Fetched only while the tab is open.

### The ESPN request budget, and what to do when it runs out

- **Production had no response cache at all.** `LP_ESPN_CACHE_DIR` was never set in the
  container, so `paced_http` ran with `cache_dir=""` and only its in-memory cache was live:
  per process, gone on every restart (`3984a20`). Every deploy cold-started every ESPN
  surface. The cache had been correctly removed from the IMAGE, a 96MB response cache in a
  layer is what made it 7.45GB, but nothing replaced it with a runtime home.
- **It now lives on an isolated, capped volume** (`823ee3d`). Docker-managed and disk-backed,
  outside the repo tree and outside any host path the app also reads, so a poisoned write
  cannot land somewhere else and it can never be swept into git or baked into a layer.
  Deliberately not tmpfs, which is RAM-backed and cleared on restart, the exact failure this
  prevents. Two things had to be fixed before switching it on: `_read_disk` compared against
  `cache_ttl` (12h) rather than the caller's ttl, so a scoreboard asking for 20s would have
  been served a half-day-old score; and there was no eviction anywhere (0 unlink calls, the
  two host directories had reached 100MB and 134MB). Entries older than `cache_ttl` are now
  swept every 500 writes, and the directory is held under `LP_ESPN_CACHE_MAX_BYTES` by
  dropping oldest first.
- **The scores page polled 11 leagues to refresh 1** (`f880cef`). The live poll re-fetched
  every league across two local dates every 30s whether or not it had a game in progress: 22
  upstream requests a tick, roughly 44 a minute, against a ceiling that is a request COUNT of
  about 100 per host. One open tab spent the budget in about two and a half minutes and
  blanked the board for every league. It now polls only the leagues with a game actually
  running and merges those rows in, leaving the rest of the board untouched.
- **Bovada is a third rung under ESPN and the DB** (`7fc8b43`). We persist finished games, so
  on the day itself `_games_from_db` has nothing and the board goes blank, which is exactly
  when the ESPN budget runs out. Bovada is a different host with the same slate, and its
  per-event endpoint carries `latestScore`, `currentPeriodScore`, `clock` and `gameStatus`.
  That endpoint is easy to miss: the coupon listing has no score on it anywhere, and
  concluding from the listing alone that Bovada has no scores is a statement about which
  endpoint was asked. It never invents a score: a PRE_GAME event returns `latestScore` 0-0
  with a `lastUpdated` days old, indistinguishable from a real 0-0, so a score is only read
  from a game Bovada says is running and everything else carries `score: None`. A live game
  whose score is refused still shows as live. Verified with ESPN forced to 403 and the DB
  empty: the board served games instead of nothing.

### Failures that read as 500s

- **A bare-shell deploy emptied every API key** (`b24d7b8`). compose passes PANDASCORE, GRID,
  YOUTUBE, DEEPSEEK and KICK through from the host shell as `${VAR:-}`, so any
  `docker compose up -d` run without sourcing `/root/.hermes/.env` replaced all six with empty
  strings. PandaScore then returned 0 matches, the team-logo index built to size 0, and every
  scheduled esports match and the whole predict page rendered with no crest: 59 scheduled
  matches, 0 logos. `.env` is now a symlink to the host env file, which compose reads for
  interpolation, so there is no second copy of a secret and only the six vars named in the
  compose file reach the container. Verified with `env -i`: a deploy from a completely bare
  shell carries 6 of 6. `.gitignore` covered `.env*.local` but not the plain name, so the
  symlink could have been committed; ignored first, created second.
- **Standings degrade to the published snapshot instead of 500ing** (`abb9ba9`). The tab used
  to read `/strength`, which falls back to `strength_snap` when the publisher is unreachable;
  pointing it at `/standings` for the season envelope did not carry that across, so a routine
  ESPN 403 became a 500. The snapshot cannot say which season it is, so it is served with
  `season: null` and no selectable years, and it is never substituted for an explicitly
  requested season.
- **NCAAF standings say why they are unavailable** (`b6b7621`) instead of surfacing "Internal
  Server Error". There is no conference-standings snapshot to degrade to, so it stays
  fail-closed, it just carries a reason now.

### Release tooling

- **`scripts/release.sh` publishes the GitHub release** on a major or minor tag. It had no
  `gh` step at all, so every tag since v0.6.0 in July was correct and pushed while the
  releases page showed nothing. v0.7.0 and v0.8.0 had to be created by hand.
- **`scripts/release_notes.py` slices CHANGELOG.md for a version**, spanning back to the
  previous MINOR rather than the previous tag. Only major and minor tags get a release, so a
  patch's notes have to ride into the next minor or they are published nowhere: v0.7.1 through
  v0.7.10 and v0.6.1 through v0.6.14 were in exactly that state.
- **`scripts/tag.sh` marks a build without cutting a release.** Version tags carry a
  package.json bump, a CHANGELOG entry and the prod audits, which is right for a version and
  far too much for "mark where this build was". It writes into a `build/` namespace and
  refuses to write a `vX.Y.Z` tag, because hand-tagging versions is the drift release.sh
  exists to stop.

### MLS standings served last season's final table in mid-August

- **`/api/mls/standings` served the 2025 FINAL table** — 34 games played, every team — with
  nothing on the surface naming the season (`230624b`). The arithmetic was never wrong: the
  rollup it replaces reproduced ESPN's published 2025 table for **30 of 30 teams with zero
  disagreements** on P/W/D/L/Pts *and* rank. The bug was season *selection* —
  `_mls_standings_season()` returned `MAX(season)` of what our tables hold, and
  `team_game_results` only ever holds a season that has **finished**, so the surface was
  structurally incapable of showing a season in progress.
- **Read the publisher's table instead of deriving one.** `points` and `rank` are copied, not
  recomputed — MLS's tiebreakers past points/wins/GD are a spec we would be forking. The
  season, phase and whether it is still being played come from ESPN's published season-type
  calendar (`Regular Season` → 2026-11-09, `hasStandings: true`); a schedule is published,
  never inferred.
- **An upstream failure is a 503 with a reason**, never a fall-through to the table we already
  hold. That fall-through *is* the defect.
- Reverses the DB-first change of 2026-08-16, whose test asserted MLS "touches no ESPN host at
  all" — the assertion that guaranteed staleness. What it was protecting, no request per
  *pageview*, is preserved by the 900s TTL: one request per 15 minutes for the whole league.
- Retires the "ingest MLS 2026 first" plan, which had been scoped as an ESPN-budget problem at
  511 events. The standings endpoint is the bulk endpoint: one request, whatever the date.

### Build

- **The backend image context was carrying 230MB of HTTP cache** (`f4aabf6`).
  `backend/.dockerignore` named `data/cache`, a directory that does not exist, while the two
  caches that do — `backend/.espn-cache` (96MB) and `backend/data/espn-cache` (134MB) —
  matched no pattern and were baked in by `COPY . .`. The second was unreachable at runtime
  regardless: compose bind-mounts `./backend/data` over that exact path. Backend image
  481MB → 246MB. Same shape as the 7.45GB image (08-04) and the 0.93GB context (08-11) — a
  rule protects the path it names and nothing near it.

## v0.8.0 — 2026-08-17

### Every league the release ships is now audited

- **The release preflight ran four leagues** — nfl/mlb/nba/nhl — while the release shipped ufc,
  mls and ncaaf data with nothing grading it. It now runs in two tiers: **BLOCKING**
  (nfl mlb nba nhl ufc ncaaf), where a FAIL stops the release, and **REPORTED** (mls), which
  prints its count on every cut so "how close is MLS?" always has a number in front of it.
  Promotion between tiers is one word of diff and visible in git.
- Also names what is **not** audited: esports has no MANIFEST entry, and an unasked league is a
  gap rather than a pass.

### The position vocabulary had two levels in one column

- **mls and ncaaf both failed `C/vocabulary[position]`** — `CD` beside its own parent `D`, `CB`
  beside `DB`. Those pairs describe the same players at two levels and never join, so a filter on
  `D` silently missed every centre-back stored as `CD`. ESPN publishes the hierarchy, so the
  parent now lives in `position_group`, the same way MLB and NFL already do it. The rule was
  verified before it was used: re-deriving the rows that already carried a group reproduced
  **1,256 of 1,256 (mls) and 21,489 of 21,489 (ncaaf)**, zero disagreements.
- **ncaaf reached 0 FAIL and moved to BLOCKING.** Behind the vocabulary defect sat 17 players
  flagged `active` whom neither publisher rosters — ESPN does not list them and CFBD's own roster
  (30,072 rows for 2025) does not either. The false claim was `active`, not the blank position, so
  the mint now sets that flag from the roster map it actually read instead of hardcoding 1.
- **mls: 15 shadow prop players merged into their published identity.** The sportsbook and ESPN
  disagree on the form of the given name — `Will`/`William Sands`, `Chris`/`Christopher Durkin` —
  never on the surname or the club. A variant is only allowed to close the gap when the surname
  matches exactly, the club matches through the alias map, and there is exactly one candidate.
  Zero ambiguous on either database.

### Known and deliberately not fixed here

- **MLS still reports 1 FAIL: 38 rows that are not MLS players.** They carry `AME`, `GDL`, `PUE`,
  `TOL`, `NFO` — Club América, Chivas, Puebla, Toluca, Nottingham Forest — filed under
  `league='mls'` because the props feed covered Leagues Cup fixtures. A tournament is not a
  league, and modelling it as one is what makes them unresolvable. Scheduled post-release.

### The props board stopped showing yesterday

- **Games that had already finished were served as upcoming** (`7292522`). The board filtered
  `pg.date >= date('now')` — a UTC calendar date — while the client groups and labels every game by
  the LOCAL date derived from `start_time`. Two rulers on one board: a match at 00:30Z was stored
  under today and rendered under yesterday's header, so the first thing on the board was four
  finished games. It shipped in v0.4.3 on 2026-07-17 and was invisible for a month, because until
  the display was fixed both halves were wrong in the same direction — a finished Sunday match read
  as "today, 7:30 PM". Now filtered on the instant with a three-hour grace, falling back to
  end-of-date for rows carrying no `start_time`. Both slate query paths share one predicate.
- **Tennis has filter pills** (`750416f`). `LEAGUES` is both the pill row and the within-day
  ordering, and atp/wta were in neither — so tennis was unfilterable and sorted last while it was
  32 of the 71 games on the board.
- **A publisher revising first pitch now propagates** (`3641992`). All three ingest paths guarded on
  "write only if empty", freezing the first instant we ever saw. Replaced with overwrite-on-
  disagreement, comparing instants rather than strings so an unchanged game is not rewritten on
  every 30-minute scrape.
- **New gate, `BOARD-stale`** — asks whether anything the API serves as upcoming has already been
  played, graded on dev and prod separately because they are different code.

### Tennis props exist

- **The ATP/WTA spine landed** — 150 per tour from ESPN's rankings, every row carrying a publisher
  id, two requests. `props-prod` went from rejecting all 384 tennis props to resolving 347, and
  `props-freshness` went green with it: it had only ever failed because it kept trying to self-heal
  a service that could not succeed.
- **Known limit:** a top-150 ranking list is a proxy for a tournament field, not the field itself.
  Qualifiers, wildcards and returning players are absent by construction; the scoreboard source that
  fixes it is scoped for the next release.

### /api/health names the database it is serving

- `{"status": "ok"}` was the entire response, and it was true of prod, dev, and a worktree serving a
  frozen snapshot from `/tmp` — all three at once. It now reports `db_path`, `db_mtime`,
  `newest_prop_captured` and `newest_game_date`, and is registered under `/api/health` because Next
  proxies only `/api/*`, so the bare path hit the frontend's 404 and the endpoint was unreachable
  from the URL anyone would actually be looking at.

### Bluesky search is live

- The credential was present the whole time under a spelling the code did not read. A single-spelling
  lookup reported "no credential" with the value sitting in the file. `_bsky_credential()` now takes
  an ordered list of accepted names and prints which one matched. First real run: 91 of 91 queries,
  406 posts, 0 errors — against 0 posts and 300 wasted requests an hour earlier.

## Earlier in the v0.8.0 cycle — 2026-08-11

### Kick viewer counts, silently null since the keys were never hydrated

- **`KICK_CLIENT_ID` / `KICK_CLIENT_SECRET`** (`83bf00d`). `_hydrate_esports_keys()`
  self-hydrates missing esports keys from the dev secrets file at startup, but its
  allowlist omitted both Kick OAuth credentials. Liveness kept working, so nothing looked
  broken — the official viewer-count lookup just had no token and degraded to null with
  `token_unavailable`. Both keys are now on the allowlist. The shape is the familiar one:
  the surface answered, so the absence never surfaced.

### League news engine

The engine went from a POC to something that serves cards, and most of the work was
learning what it is allowed to say.

- **What it reads** — ESPN league feeds plus the story bodies the `www` host refuses
  (`71b094c`), RSS, Bluesky, 13 X accounts where the handle supplies the league
  (`54096e8`, `b87acb0`), and topic-matched Google News articles (`2c15559`). The
  sport-wide soccer rollup is collected but deliberately kept out of the nightly run
  (`e3b6433`) — it poisons the corpus with leagues and players we do not cover.
- **What a card is** — one topic, not a league roundup (`efcd60a`). Cards are organized by
  conversation (`e037bd5`), and the pool is ranked rather than gated (`c1e790e`): chatter
  ranked on the seed, anchors ranked on the seed plus the entities the best chatter
  actually mentions. Ranking cannot rescue an item that was never a candidate, so anything
  carrying a seed word is a candidate at any age.
- **Topic discovery** (`c8c956d`, `323545b`) — the seeds became training data rather than a
  fixed list, and each league is also sampled un-seeded so discovery is not anchored to
  topics we thought of first.
- **The trust model, after it failed in public.** A card asserted that Inter Miami had
  suspended Messi and Suárez over a racial-harassment probe. Suárez's six-game Leagues Cup
  ban is real and published; the cause is published nowhere; the Messi suspension is false
  — he was in Argentina after his father's death, which publisher items *in the same pool*
  reported. Not unsupported: contradicted. Fixes, in code rather than instruction:
  `x-search` unwired and its 1,056 unattributable rows purged (`d3d6ab6`), since Google
  hands over a post's words and a redirect and nothing else — no author, no handle, no
  permalink; `unsupported_allegation()` refuses to serve an allegation about a person with
  no publisher receipt; `had_publisher_material()` refuses a card whose pool holds no
  published reporting (`c7d13e4`). Where a publisher and a social post disagree, the
  publisher wins.
- **And the correction to that fix** (`6ae85e8`). Requiring the *model* to cite a publisher
  dropped 11 of 14 otherwise-good cards over a missing JSON field — trusting model output
  as a control, the same mistake in a new place. What is checked is whether a publisher
  item was in the pool, which we can verify ourselves. The safety wording in the prompt was
  then trimmed 1,536 → 585 characters after the long incident narrative pushed the desk to
  decline 10 of 14 conversations that each had 12 chatter items and 6 publisher anchors.
  Declining is not safety when there is real reporting to write from. Declines: 10 → 2.
- **Editor feedback loop** (`8dc19cf`) — run-level good/bad verdicts steer generation.
- Timestamps served as real UTC (`fe132cc`), publisher text and dates normalized at ingest
  (`114c914`), whole-word matching in the layer rules (`c63add6`), and a wide batch that
  will not parse now retries in chunks (`7f4a155`).

### Soccer: Leagues Cup and MLS

- **On the scoreboard** (`b0179d5`), with game-detail tabs (`61c87c6`), the live stream and
  From the Booth on the right feed (`5101dd7`, `2ccc59b`), the live minute on game detail
  (`f8620d4`), and suspended matches labelled SUSPENDED rather than FINAL (`e69188e`).
- **MLS on the hub** (`ad7a9df`). Standings, schedule-dates and coverage have vouched MLS
  for a while — it simply had no card on `/leagues`, so the only way in was to type the
  URL. It now carries its own name and crest rather than falling back to a generic trophy.
  Which tabs appear is still the coverage registry's call: team-stats is nba/nhl/nfl only.
- **NCAAF is deliberately absent** — see its own section below. The reason changed during
  this release and the earlier one is no longer true: the backend now answers for ncaaf
  (`/api/ncaaf/standings` and `/api/ncaaf/team-aggregates` both 200 on dev, 137 teams).
  It stays hidden by decision, not by absence.

### NCAAF: built, banked, and not shipped

College football was built end to end this cycle and **does not ship in this release**. It
is recorded here rather than left out, because the work is real and the next person needs
to know it exists and why it is dark.

- **What landed on dev** (`2d6ab86` and the league-ncaaf task): 20,926 players, 56,577
  player game logs across 888 games and 137 canonical FBS teams, 1,776 team results and
  1,776 team stat rows, and 4,267 season stat rows sourced from CFBD. Logs carry defensive
  stats — tackles, sacks, INTs — and every log has a non-NULL `game_type`.
- **FBS is a published group, not a filter.** ESPN's college-football `teams` collection is
  807; FBS is `types/2/groups/80/teams` = 146. Checking 911 games against 807 teams invents
  a 660-team gap. The group id is recorded as data in the league registry rather than
  sprinkled through queries. There is also no games-per-team constant — schedules are
  uneven, so any "N of M team games" line takes M from that team's own published count or
  does not render.
- **Conference standings** read the published sub-groups rather than a hand-maintained
  conference map, and omit the soccer-only fields instead of fabricating zeros.
- **Why it is dark** (Micah, 2026-08-11). Not a data verdict — the remaining work is in the
  surfaces and the schema, and other features outrank it. Narrowing to three conferences
  was considered and rejected: we already hold all 137 FBS teams, so a smaller scope saves
  nothing on the ingest and does not shrink what is actually left.
- **Known open, recorded so it is not rediscovered.** `league_stats.py`'s ncaaf contract
  never landed in main, so dev holds 4,267 rows its own code calls unsupported and
  `COV-identity` fails there. `player_stats` grew a second column family (`att`/`rec`
  duplicating `attempts`/`receptions`; `pass_yds` is a season total and is *not* a
  duplicate of the per-game `pass_yds_g`). `ncaaf_conference_standings()` lives only in the
  worktree and derives rank from array position. `C/vocabulary[position]` holds two levels
  of one vocabulary in one column.
- **Production is not empty of NCAAF, and search was serving it.** Measured 2026-08-11:
  prod holds **11,914 ncaaf players and 56,577 ncaaf game logs** (`player_stats`,
  `team_game_results`, `team_game_stats` and `team_stats_coverage` are all zero there).
  With no coverage row the hub correctly hid the league — and `/api/players/search`
  returned it anyway: `?q=Bates` gave 4 NFL players and **7 NCAAF**, each linking to a
  working player page. Having data for a league is not the same as offering it, and until
  now only the client asked which. `backend/league_offering.py` answers it on the server
  from `team_stats_coverage`, and search filters on it (UFC and WC are named as shape,
  since they are not team-stats leagues and will never have a row). It is derived, never a
  league list: a league turns on when its coverage row is promoted and off when it is not
  vouched. Prod now offers mlb/nba/nfl/nhl/ufc/wc; dev additionally offers mls and ncaaf,
  so development is unaffected. A database with no registry fails closed.

### Esports and EWC 2026

- The Esports league destination at `/leagues/esports` (`668a160`, `78eb91b`) with tabs, an
  inline all-esports board and interactive title filtering; `GET /api/esports/titles`
  (`ccbc866`); the EWC center moved out of the `/esports` page and into the hub
  (`0c74089`, `1dab7f7`).
- Club Championship standings from the Liquipedia MediaWiki API (`4d19ef0`) with club logos
  on every row — HTTPS-normalized publisher logos, local index reconciliation and a crest
  fallback (`2ce6c62`), loaded without hotlink referrers (`ba422ca`).
- Verified EWC title schedules and history from PandaScore and Lichess (`d6591ee`,
  `12ceef9`), data-derived title coverage (`ec70cd1`), and qualifier series excluded from
  event focus (`c64f6df`).
- **Logo index** (`8864af9`): 265 → 288 entries, append-only. Seven of the new teams
  resolve to a crest; the other sixteen are recorded as an empty string, which means
  "asked, none published" rather than "not asked yet".

### Backend and database, everything since v0.7.0

343 commits. Grouped by what actually changed underneath, because most of these are
invisible from the UI right up until they are not.

**Schema and migrations.** A migration *runner* replaced hand-application: one invocation
migrates both databases and adopts the 20 legacy scripts (`322b5e9`), each recorded in
`app_schema_migrations` with a hash and an explicit `applied` / `not_applicable` verdict —
"dev is the source; the script only writes the prod target" is now a recorded state rather
than a thing someone remembered. The app **refuses to serve an un-migrated database at
startup** (`758c82d`) instead of answering 200 over a missing column. Dev→prod copy scripts
are probed on the prod side of the ledger (`5924ab9`), after a run of fixes that landed on
dev and never reached prod.

New columns and tables across the cycle: `news_items` and the whole news store (`7dbf63c`),
`news_items.conv_id` and `team_game_results.result` (`597033b` — prod never got what dev
added), NFL TD columns (`047496b`, zero rows in prod through three releases), NHL goalie
columns, MLB counting stats (`pa/ab/hits/runs/rbi/era/innings/whip`), player injury columns,
player entity type, fantasy positions, and NFL/NBA `position_group` (`836083e`).

**team_game_stats moved to JSON** (`b227781`), matching `player_game_logs`. It was one wide
table encoding NBA's and NHL's idea of a game — NCAAF filled 5 of ~45 columns, MLS filled 2
by borrowing NHL's `shots`/`blocked_shots`. Additive and two-sided: writers fill the blob
and the frozen columns, readers prefer the blob and fall back, so a database migrated at a
different time from its code is redundant rather than wrong. 8,452 of 8,468 rows migrated;
the 16 mlb rows are skipped as UNVERIFIED rather than emptied. Verified by comparing the
pre-migration backup against the migrated file with the same code — every team's every
aggregate identical across all six leagues — then by proving the blob is the live source,
since identical numbers would also be what "the blob is ignored" looks like.

**Identity, which is where the real bugs were.** Props landing on the wrong same-named
player (`674f178`, `4edb64f`); MLB rows holding a same-named person's `mlbam_id` (`4f405db`,
one of them a man who debuted in 1945); publisher-sourced MLB team refresh with identity
invariant tests (`03d906b`); a promotion tool that matched on publisher id and then vetoed
on a raw name string, so Pedro Ramírez and Pedro Ramirez — one man, same ids in both
databases — refused an entire league's promotion (`7cb9fbd`). `player_stats` is keyed by
`player_id`. The shape repeats: **an ambiguous key never raises, it misses.**

**Settlement and grading.** MLB was skipping the finality gate and grading against live box
scores (`e20b736`); every MLB prop re-graded against a final (`53021ae`); a game matched by
its teams rather than the calendar day it was filed under (`651176e`); the final keyed on
`gamePk` rather than `(date, home, away)` (`989153e`); box-score athletes matched by ESPN id
rather than surname (`7c44f06`); an absent stat voids a prop instead of grading it 0.0
(`fb0927b`); a game is final when the publisher says `completed`, not `"post"` (`cbacc7a`);
home/away read off ESPN's own flag instead of matching names (`dac9fbf`). The player name
was stripped out of **561,543 market keys** and everything re-graded (`5bee747`).

**ESPN request budget.** The limit is a request *count* per host (~100), not a rate, so
pacing does not buy budget — only issuing fewer requests does. The relink repair obeys it
and fails loud (`c59e9b6`); `link_prop_games` now states its spend before issuing any of it
and refuses over 50 requests to one host, including on `--dry-run`, which skips the write
but not the HTTP (`b8886e9`). An unscoped run was 189 requests against a ~100 ceiling.

**Fail-closed reads, after a night of walled hosts.** Game detail had two independent
single-source dependencies on ESPN — `is_final` came only from a live call, and the final
score read only `scoring_plays`, which holds zero rows for ncaaf, nfl and mls. Both now ask
our own database first (`405ebe8`). `prop_games.start_time` backfilled from the published
scoreboard (`e634890`) and settlement allows for two publishers' clock drift (`f6fed51`).

### The Scores page stopped depending on ESPN being up

*Added 2026-08-17, after the tag: this shipped in v0.8.0 and these notes did not mention it.
Roughly 960 lines across six commits, all of it user-facing, and the omission is worth naming
because the release notes are how anyone answers "when did this change?" later.*

- **Past scores are DB-primary** (`2e014b7`). A finished game is a fact we already hold; it
  was being re-fetched from ESPN on every view, so a walled host emptied a page about games
  that finished days ago.
- **Navigation survives a publisher outage** (`ec5872e`, 570 lines). The date arrows and the
  day's card list were both built from a live scoreboard response, so one refusal did not
  degrade the page — it removed the means to navigate away from it.
- **The arrows step to neighbouring game DAYS** (`d8c64db`), read from schedule-dates rather
  than stepping one calendar day at a time into empty pages.
- **Live phase display** (`b01b9d3`), and **the word LIVE is dropped once we can name the
  period** (`a205544`). "LIVE" beside a period we can actually name is the less specific of
  two true labels; showing "3rd Quarter" says the same thing and says more.
- **Game detail: the outer frame is gone from "What decided it"** (`f1af1b3`).

**Build and gates.** Databases excluded from the Docker context **by name**, gated with a
test (`ad90392`) — `*.bak` never matched `data/*.bak`, which baked 7GB of backups into the
production image. The release preflight blocks on schema/season divergence and the data
audit (`f82bdd1`). `verify-gates.sh` refuses to run when `LP_DB_PATH` is set but `LP_GATE_D`
is not (`271534b`): it never read `LP_DB_PATH`, and its own default is **prod**, so pointing
the wrong knob produced a confident number about a database you did not mean to grade.

### Audit and contract

- **NHL qualifier was published all along** (`4ff583a`) — re-asked the right endpoint, now
  PASS. A gap is a statement about which endpoint we asked.
- Leagues with no leaderboard surface are UNVERIFIED rather than FAIL (`84cefac`);
  `B/position-content` declared for mlb/nba/ufc/wc (`01e6986`); section 7 of the coverage
  contract rewritten so adding a league is a declared, checkable path (`c0ca67d`).

### Docs

- **`docs/BROADCAST-CAPTURE-ECONOMICS.md`** (`58c0eb0`) — what it would cost to capture
  every audio feed and pay for the video subscriptions, plus the cross-league tournament
  gap: Leagues Cup and EWC do not sit inside one league's news section.
- **Roadmap: who is actually playing** (`13e031a`) — soccer availability before kickoff.
  The engine reports absences after the fact; the game detail page should say who is out
  before the match. Deferred to its own session.
- **The X account list, documented** (`3bfc32b`) — `docs/PLAN-league-news-engine.md` now
  records which accounts we cover and why each one is on the list.

### From the Booth is dev-only

`NEXT_PUBLIC_SHOW_BOOTH` (`bf36fcf`). Production does not run the broadcast capture the
feed reads from, so the tab opened onto nothing there. Off unless explicitly `true` —
absence must read as hidden, since a missing var is exactly what production looks like.
Dev sets it in `.env.local`, which is gitignored *and* excluded from the Docker build
context by `.dockerignore`, so the production bundle is built without it and the feature
compiles out. The render is gated as well as the tab list: hiding a tab does not unreach
it.

### MLS props reached the database but not the page

`b8886e9`. MLS game detail said "props aren't available" while the database held 714 props
across 15 games. The page joins on `prop_games.espn_event_id` and 13 of 15 MLS rows had
none, so the props existed and were unreachable. Two independent reasons the crosswalk
never matched:

- The name fallback read `displayName`, which the scoreboard payload does not publish —
  its team objects carry `abbrev`/`name`/`nickname` and no `displayName`. The branch
  compared against `None` for every game and was dead code.
- `_norm_team` has no MLS map and fell through to "first three letters", which for MLS
  manufactures collisions: "San Diego FC" and "San Jose Earthquakes" both become `SAN`.
  That is worse than a miss — a wrong link is invisible, hides the props from the game that
  was played, and settlement can never resolve it. Unmapped leagues now return "unknown"
  and match on the published name instead.

The rows are not linked yet: `site.web.api.espn.com` is refusing, and a spent host is not
restored by waiting. Re-run `link_prop_games.py --league mls` when it recovers.

### Version note

The version line had forked four ways: `package.json` read 0.7.7, `git describe` from dev
said v0.7.8, the tags at v0.7.9 and v0.7.10 sat on `release/ewc-v0.7.10` — not an ancestor
of dev — and this file already carried an untagged v0.7.11 section. `release/ewc-v0.7.10`
is now merged back, so dev's history contains every shipped tag and goes 0.7.10 → 0.8.0.

Two numbers had to be untangled. The position-vocabulary work above was written up as
"v0.7.9 — 2026-08-05" but `836083e` is in no tag at all, and the EWC CoD hotfix later took
the real v0.7.9 on 08-09; those notes are now a section of this release rather than a
number already spoken for. The esports files conflicted add/add because dev had
re-developed them further — `routers/esports/ewc.py` is 669 lines on dev against 321 on
the branch — so dev's versions were kept and the branch supplied only its release notes.

### Two players with one name: props landed on the wrong man

- **The resolver refuses to guess** (`674f178`). `_resolve_player_for_ingest` opened with
  `SELECT id FROM players WHERE name=? AND league=?` and `fetchone()`. Two men named Max
  Muncy play in MLB, so every Muncy prop collapsed onto whichever row the database yielded
  first — row 96, the Athletics one. Nothing raised; an ambiguous key never raises, it
  misses. A name matching more than one row is no longer a match: it is separated by the
  source's team, else by which candidate's team is actually in the game (`game_id` is now
  threaded through from the ingest and folded through the same published team map the ESPN
  crosswalk uses, because `prop_games` holds both `"Los Angeles Dodgers"` and `"LAD"`), and
  failing both it goes to `unresolved_players` instead of onto the wrong player. Step 2's
  `LIMIT 1` got the same treatment.
- **The repair** (`4edb64f`). `repair_mislinked_same_name_props.py` moves props off a
  same-named player who was not in the game, and deletes their results rather than
  rewriting them — they were graded against a box score the man never appeared in, and the
  grader decides the new value. On prod: **438 props** moved from the Athletics Muncy to
  the Dodgers Muncy across five Dodgers-only games, **276 wrong results dropped** and
  re-settled correctly against his real box score. Row 96 now holds 329 props and not one
  of them is on a game the Athletics did not play.
- **What it refuses to touch.** A row with no publisher id is a stub someone's ingest
  minted, not a second man; repointing props across it would hide a duplicate that wants
  deduping. Three same-name collisions are named by the script and still open: James
  Outman (row 29097, 584 props, no `mlbam_id`), Luis Castillo (row 27342, 266 props, none
  of them grading) and Jared Jones (row 27809, no team).

### Position vocabulary: the release gate is fully green

- **NFL/NBA `position_group`** (`836083e`). The last two release-blocking FAILs
  were `C/vocabulary[position]` — "two levels of one vocabulary in the same
  column: FB under RB" (NFL) and "PF under F" (NBA). Same shape MLB solved with
  `position_group`; this extends it. `migrate_league_position_groups.py` fills
  the column from the committed publisher vocabulary (the top-level ancestor's
  name: WR→Offense, CB→Defense, PK→Special Teams, PF→Forward, SG→Guard,
  C→Center). Additive, idempotent, VACUUM INTO backup first. Applied to both
  DBs: dev 27,274 rows, prod 27,652 rows, quick_check ok.
- **Gate scope** (`836083e`): NFL/NBA specs declare `position_group`; the
  fantasy-construct blank exemption extends to it (a D/ST has no position and
  no group, and entity_type keeps the populations distinct).
- **Ledger** (`836083e`): the migration is recorded in the both-DB runner.

**Audit vs prod: 0 FAIL, 40 passed, 3 UNVERIFIED (non-blocking).** The
release preflight now passes end-to-end.

## v0.7.10 — 2026-08-09

### The full EWC tournament center is live

- The Esports league destination now carries the EWC 2026 tournament center: live and upcoming
  matches across titles, results, title discovery, and the published Club Championship table with
  explicit source, freshness, stale, and unavailable states.
- EWC Call of Duty bracket slots are reconciled against the PandaScore bracket graph. Undecided
  participants render structurally as `Winner of ...` or `Loser of ...`, while completed clubs use
  their canonical identities; raw `TBD` values no longer reach the CoD scoreboard.
- `/esports` remains the broadcast-first live board, while `/leagues/esports` owns the EWC
  tournament-center experience and `/leagues` provides its entry point.
- This release is intentionally isolated from the unfinished news engine and the MLS/NCAAF work.

## v0.7.9 — 2026-08-09

### EWC CoD finals show the clubs that actually played

- Breaking Point's EWC match rows carry authoritative `team1` and `team2` objects even
  when those clubs are absent from its page-level `allTeams` dictionary. The CoD
  scoreboard now uses those embedded participants as its fallback, so completed EWC
  series render club names and scores instead of `TBD` versus `TBD`.
- This production hotfix is intentionally limited to the CoD scoreboard normalizer; the
  news engine and the broader new-leagues work are not included.

## v0.7.8 — 2026-08-05

### Migration ledger: one invocation, both databases

- **`backend/migrate_all.py`** (`322b5e9`). Six of the seven 2026-08-05 defects were
  "verified on dev, never shipped to prod" — two manual actions with nothing coupling
  them. The runner removes the second action: `--check` / `--apply` target **both**
  databases by default, apply every numbered migration through the ledger
  (`app_schema_migrations`), and record the 20 legacy hand-run migration scripts with
  an honest per-database status (applied / not_applicable / explicit unknown — never
  guessed). Re-running is a no-op.
- **Startup guard** (`758c82d`): the app refuses to serve an un-migrated database —
  `no such column: pa` is now impossible to reach in production. Tests opt out via
  `LP_SKIP_MIGRATION_CHECK=1`.
- **Backup policy** (`b0bffae`): every backup is `VACUUM INTO`, never `cp` (a plain
  copy of a live DB races writers — proved malformed 2026-08-05). `prune_backups.py`
  keeps the 10 most recent per prefix; doc-referenced baselines are never pruned.
  Applied: 98 files / 16GB → 24 files / 4.1GB.
- **diff_databases** (`089a014`): feature-not-deployed tables classify as advisory
  FEATURE drift; migration-owned SCHEMA/SEASONS is the only blocker. Zero SCHEMA and
  zero SEASONS differences between prod and dev.

### Identity: nickname aliases + consolidation artifact

- **NBA identity merge applied to prod** (`c177ff3`): 269 split pairs → 0 (was the
  F/identity-crosswalk FAIL), NBA players 1140 → 871 matching dev.
- **NFL team vocabulary promoted** (`73f4396`): nfl 2024 team-game-results window
  (570 rows) + the earlier 2,495 nflverse→ESPN code rewrites. `team_game_results` now
  serves all six league/season windows on prod.
- **`G/published-identity` nickname aliases** (`90e3bdd`): 16 rows across NBA/NFL/NHL
  were the same human under a different published name form (Kenny vs Kenneth
  Gainwell, Nate vs Jeenathan Williams). Decision: the market-facing nickname is
  canonical (ESPN fantasy and Yahoo both publish Kenny Gainwell) — rows stay, the gate
  learns accepted alternates from `data/name-aliases.json`. The gate stays strict
  about people; an id absent from the file has no alternates. G now PASSes on all four
  leagues on prod and dev (NBA 541 / NFL 24,344 / NHL 840 / MLB 1,346 ids checked).
- **Consolidation artifact** (`90e3bdd`): `data/identity-consolidations.jsonl`,
  append-only. Every merge path (merge_nba_identities, dedupe_mlb, MLB repair copy)
  logs what got consolidated — from/to names, repointed counts. A consolidation
  without a log line is a defect.

## v0.7.7 — 2026-08-05

### The v0.7.6 known regression is fixed — MLB leaders serves again

- **`repair_mlb_identity_names.py --exact`** (`7b571c3`). The prod dedupe repointed
  duplicate `player_stats` rows to their canonical `player_id` while keeping the
  duplicate's spelling, so 242 rows disagreed byte-for-byte with `players.name` and
  the leaders endpoint's raw-string guard **503'd in production**. Neither table was
  the authority — the spine held `Heriberto Hernandez`, the stats row held the
  published `Heriberto Hernández` — so `--exact` writes **both from the publisher**
  rather than copying one into the other. 310 renames + 65 display-copy re-syncs,
  remaining disagreements **0**, gate G still PASS. `/api/mlb/leaders` back to 200.

### `position` keeps what the publisher published

- **The `OF` → NULL rule from v0.7.6 was wrong and is reverted** (`5844413`). ESPN and
  MLB *both* publish `OF` for Cristian Pache; that is a fact about him, not a gap. The
  data had been bent to satisfy `C/vocabulary[position]`, which is backwards — **a gate
  is a check, not a spec.** `position` now holds the published abbreviation verbatim,
  `position_group` carries the parent, and **check C learned the parent/child model**:
  a published parent beside its children is legitimate when the league declares a group
  column, and still a defect when it does not.

### Identity maps for all four leagues, each from the id's own issuer

- `fetch_identity_names.py` fetches NFL (nflverse `players.parquet`, `gsis_id`), NHL
  (`api.nhle.com` skater **and** goalie summaries — separate reports, separate name
  keys), NBA (hoopR, newest published season) alongside MLB (`3267fb5`). A league whose
  fetch fails is omitted with the reason recorded in `_provenance.errors`, so it reports
  UNVERIFIED rather than silently shrinking the map.
- **Measured, and this is the point of the exercise:** MLB PASS (1346), NBA PASS (541),
  NFL 4 of 24344, NHL 11 of 840. **All 15 are the same human under a different published
  name form** — `Kenny`/`Kenneth Gainwell`, `Josh`/`Joshua Dunne`. The gate is strict,
  not wrong, and MLB's corruption was singular rather than systemic. Newly found in the
  same family: `Kenneth Piper` is MLB's `Kenny Piper` (`700652`) — recorded by two of us
  as "MLB does not publish him" when the truth was "our exact-key match could not see
  him."

### Docs — the five defect shapes

- `DATA-COVERAGE-CONTRACT.md` §7b (`983b633`). Every defect found across this work was
  one of **five shapes**: an id naming the wrong person; two publishers' vocabularies in
  one column; two rows for one person; a display copy diverged from its source; a value
  in the logs but not the season table. None of them raise. Ordered per league, with the
  rule that **shape 1 precedes shape 3** — a dedupe's "same id = same person" is false
  while identities are unverified — and the note that **diagnosis generalises and repair
  does not**, so audit every league and repair only what the product needs.
- Recorded as unmeasured, not passing: `atp`, `ufc`, `wc`, `wnba`, `wta` have no MANIFEST
  entry.

### Live in prod data (no code change)

- **The NFL board can now actually sort by touchdowns.** v0.7.3 shipped the columns and
  the ingest was never run against prod: `rush_td` and `rec_td` sat at **0 rows** through
  three releases. Republished 608 rows from the same nflverse artifact dev used —
  `rush_td` 137, `rec_td` 258, `attempts` 76, Jonathan Taylor 18 / Derrick Henry 16 /
  Josh Allen 14. `A/required-stats[season]` and `E/qualifier[season]` FAIL → PASS.
- MLB closed out on both databases: `C/vocabulary[position]`,
  `C/vocabulary[position_group]`, `C/vocabulary[team]` and `G/published-identity` all
  **PASS on prod and dev**.

## v0.7.6 — 2026-08-05

### MLB position now carries one publisher's vocabulary, one level per column

- **`players.position` held two publishers' vocabularies split by the `active`
  flag, plus two levels of one vocabulary** (`d68d3d2`, `da63c5a`). `roster_sync`
  wrote ESPN's `SP`/`RP` on active rows; `ingest_mlb_spine_identity.py` wrote
  MLB's `P` on the rest, so `WHERE position='P'` returned players who are all
  retired and `WHERE position IN ('SP','RP')` returned players who are all
  current — and MLB's group-level `OF` lived in the same column as `LF/CF/RF`,
  so `WHERE position='OF'` returned 1 of 129 outfielders. Nothing raised.
- **Fix: three columns, each exactly one level from exactly one publisher.**
  `position` = MLB `primaryPosition.abbreviation` (specific spots only; the
  group-level `OF` is written as NULL), `position_group` = MLB
  `primaryPosition.type` (Pitcher / Catcher / Infielder / Outfielder / Hitter /
  Two-Way Player), `pitcher_role` = ESPN's `SP`/`RP`, active MLB rows only.
  `migrate_mlb_position_vocabulary.py` is purely additive (ADD COLUMN only,
  idempotent, backup-first) and the two writers fill the columns.
- **`roster_sync` stopped overwriting MLB's published position with ESPN's role
  vocabulary** (`405a41e`); **ESPN-only rows are now resolved against MLB's
  published roster in both directions** (`920eed3`); **middle-initial homonyms
  are bucketed so team-narrowing can separate them** (`401a8e0`).

### Identity maps exist for all four leagues, each from the publisher that issued the id

- `fetch_identity_names.py` now fetches NFL (nflverse `players.parquet`,
  `gsis_id`), NHL (api.nhle.com skater **and** goalie summaries — goalies are a
  separate report with a separate name key) and NBA (hoopR, newest published
  season) on top of the existing MLB map (`9ec78e4`). The fetcher landed in this
  release; it has not yet been run against the served databases, so
  `G/published-identity` reports UNVERIFIED for NFL/NHL/NBA until it is.

### Dedupe no longer aborts on `player_stats` key collisions

- 188 of 317 duplicate-mlbam groups had **both** rows carrying a `player_stats`
  row for the same `UNIQUE(player_id, league, season, stat_type)` key — the
  repoint UPDATE would have raised. `dedupe_mlb.py` now keeps one row whole per
  key before repointing (higher `games`, else more non-NULL stat columns, else
  lower id), deletes the loser in the same transaction, drops `predictions`
  from `REF_TABLES` (game-level, no `player_id`), and lets a missing table
  raise instead of reporting a reassuring zero (`d869fa4`).

### Docs

- The identity-pairing defect (right id, stranger's name — Statcast's
  `player_name` is the pitcher's on every pitch row) and its measured
  fingerprint, recorded with the gate that would have caught it (`83c9588`);
  the dedupe's "identity-safe" claim corrected from property to verified state
  (`72b7ab4`).

### Known regression — MLB leaders 503 on prod after the dedupe run

- The prod MLB dedupe run (2026-08-04/05) repointed duplicate `player_stats`
  rows to their canonical `player_id` but kept each row's `player_name` — the
  duplicate's placeholder spelling (`max muncy`, `salvador pérez`), which the
  v0.7.5 identity repair deliberately left alone because its normalized key
  already matched. 242 canonical 2026 rows (214 batting, 28 pitching) now
  disagree byte-for-byte with `players.name` (215 case-only, 27 real: accents,
  middle-initial, `Jr.`), and the leaders endpoint's raw-string guard 503s:
  "canonical player stats disagree with the player index for mlb season 2026;
  rebuild required". Dev is clean. Regenerating the display copy from the spine
  is its own repair task.

## v0.7.5 — 2026-08-04

### An external id now has to name the right person

- **223 MLB players carried another player's `mlbam_id`, and nothing had ever
  checked** (`2947199`, `a53bb93`). `players` holds one id per publisher and
  every join runs through them, but no test asserted that the id and the name on
  a row describe the same human. `id=26551` read `Eiberson Castellano` against
  `mlbam_id=703607`, which MLB publishes as Henry Bolte. A wrong id does not
  raise — it mis-joins, silently. `COV-statset` check `G/published-identity`
  now fails on that state, against a committed snapshot of each publisher's own
  id → name map (`fetch_identity_names.py`, 1,358 MLB pairs). Leagues with no
  snapshot report UNVERIFIED, never PASS.
- **Root cause: Statcast's `player_name` column is the pitcher's name.** The
  pre-`b03b9c9` batter fallback took `player_name.iloc[0]` — whoever threw the
  first pitch of that batter's group — while `player_id` came correctly from
  `batter_id`. Right id, stranger's name. The fingerprint is unambiguous: 201 of
  203 resolvable wrong names belong to a pitcher, and 203 of 203 true owners are
  position players. Not a positional shift — offset 0 scores 1072 correct and
  every offset from −5 to +5 scores 0.
- **Repaired id-first, never by name match** (`1df987c`). Name matching is what
  produced this. `repair_mlb_identity_names.py` takes the published name for each
  `mlbam_id` and writes nothing else: 223 prod / 167 dev names changed, **0**
  `mlbam_id` writes, every row count in `players`, `player_game_logs`, `props`,
  `player_stats` and `predictions` identical before and after. Gate G green on
  both databases.
- **This is what was blocking the MLB dedupe.** `dedupe_mlb.py` documents a
  shared `mlbam_id` as "provably the same person"; 124 of 317 duplicate groups
  were in fact two different people, and a merge would have repointed 408,610
  prop rows and 26,491 game logs onto the wrong players before deleting the
  originals. A `player_stats` UNIQUE constraint aborted that run by luck, not by
  design. The count is now 0.

### The backend image is 292MB instead of 7.45GB

- **`.dockerignore` never excluded the database backups it named** (`c6b2728`).
  A bare `*.bak` does not cross a `/`, so it matched nothing under `data/`, and
  every build baked 7.7GB of DB backups into the image. `/app/data` is now 52MB
  and no backup ships. Docker reads `.dockerignore` only — `.gitignore` has no
  bearing on the build context, which is why the entries looked correct.

### Fixes

- **`roster_sync`'s pacing and disk cache applied only to `main()`** (`408b7b2`).
  Anything entering through `import roster_sync; sync_league(...)` — which is how
  the prod run gets in — got neither, and paid 128 requests over 188s against a
  cache that was right there. `sync_league` now configures them itself:
  0 requests, 1.7s over 124 rosters.
- **`dedupe_mlb.py` repoints `roster_memberships` and `roster_snap`** (`e7315a1`).
  Both carry a `player_id` and neither was in `REF_TABLES`. They hold 0 rows for
  duplicate-group players only because MLB `roster_sync` has never applied; the
  loop swallows `sqlite3.OperationalError`, so the omission would have orphaned
  them without a word.

## v0.7.4 — 2026-08-04

### One HTTP client instead of six copies

- **`paced_http.py` is now the single home for pacing, the per-host budget and
  the retry ladder.** Six modules each carried their own
  `_throttle` / `RETRY_WAITS` / `_RETRYABLE` block, and `espn_client.py` — the
  one every serving path and the heaviest batch job go through — had none at
  all. That asymmetry is what let `roster_sync.py` fire 128 requests back to
  back and trip ESPN's wall: the discipline existed in the repo, just not where
  the requests were. All five ingests, the NHL backfill and the vocabulary
  fetch now import it instead of writing their own.
- **A serving-path refusal no longer blocks a user for 155 seconds.** The retry
  ladder belongs to batch jobs; a caller with a stale payload in hand falls
  straight through to it. Measured: `test_espn_client_degradation` runs in
  0.006s with this, ~465s without.

## v0.7.3 — 2026-08-04

### The NFL board can be sorted by touchdowns

- **`rush_td`, `rec_td` and `attempts` were in a file we already download**
  (`c424c5f`). `stats_player_reg_2025.parquet` publishes 143 columns and the
  ingest's whitelist read 19 of them; these three were among the 124 discarded,
  on every run, before anyone looked. 608 rows filled — Jonathan Taylor 18
  rushing TD, Davante Adams 14 receiving, Josh Allen 460 attempts. Nothing new
  is fetched. `A/required-stats[season]` and `E/qualifier[season]` both go
  FAIL → PASS.

### Every league knows what team its players are on

- **`roster_sync` had never once been able to run** (`627a213`).
  `migrate_roster_snapshots.py` existed and had never been applied to either
  database, so the job died on a missing table before reaching a roster. That,
  not the matching logic, is why `team` was blank league-wide.
- **One unidentifiable player no longer blocks a league.** Any single identity
  failure applied nothing: one Connor Ungar, carried on two rosters, blocked all
  32 NHL teams, and one Max Muncy — there are two of them — blocked all 30 MLB
  ones. Systemic breakage still blocks, on the signals that indicate it: a team
  that produced no usable entry, and an unresolvable share above 2% where real
  rosters sit at 0.00–0.08%. Below that the odd player is queued for review,
  inside the apply transaction so a review row cannot outlive a rollback.
- Active players are now **100% populated for `espn_id`, `team` and `position`
  in all four leagues** — the MLB/NHL spine gap in `DATA-SPINE.md`.

### A defenceman is measured on blocks and hits again

- **The boxscore has been publishing them all along.** `ingest_nhl_logs.py`
  reads `player/{id}/game-log`, which carries ten skater keys and neither
  `blockedShots` nor `hits`. The same publisher's
  `gamecenter/{gameId}/boxscore` carries both for every skater, plus
  `takeaways`, `giveaways` and `sog`, and for goalies publishes `saves`
  directly — replacing a subtraction the log ingest's own comment marked
  INTERIM. One request per game rather than one per player per game type.

### Positions are judged against the vocabulary ESPN publishes

- **The gate was measuring string length** (`0afa1fa`). It called a
  one-character code coarse and a two-character code granular and failed any
  league holding both — wrong in three of four, since hockey's `C/D/G/LW/RW` is
  one vocabulary and football's `S/G/C/P` belong with `WR/LB/CB`. ESPN
  publishes `leaf` and `parent` per position, so the real question is now
  asked: a position and one of its own descendants both in use. NHL goes
  FAIL → PASS because it was never broken; MLB gains the check and fails it on
  `CF/LF/RF under OF`, which a length rule could not see.

### ESPN's limit is a request count per host, not a rate

- **Pacing, a per-host budget and a disk cache now live in the shared client**
  (`1c9e77c`, `9484908`), where five ingests had each written their own copy or
  none. At identical 1s spacing, `site.web.api` served 128 requests clean while
  `sports.core` refused at ~119 — both ~60/minute, so no rate ceiling explains
  either. The budget is 100 per host, then a cooldown; cache hits do not charge
  it, so a refused run resumes for free.
- `_CACHE` was per-process, so its TTLs had never survived a single run. A
  repeated job now costs **0 requests** instead of re-paying for bytes it
  already had, and because `backend/data` is bind-mounted into the container, a
  dev run and a prod run the same night share it.
- Two superseded ingests refuse to run rather than silently clobbering their
  replacements (`4865105`, `4970960`).

## v0.7.2 — 2026-08-04

### Three leagues were describing their players with the wrong stats

- **Hockey has three player types and `player_stats` had columns for one**
  (`76556d1`). Every goaltender in the database read `0 goals, 0 assists,
  0 shots` — a goalie described entirely by things goalies do not do — and a
  defenceman had nowhere to record a block or a hit. This was carried in
  `LEAGUE-STAT-GAPS.md` as a missing publisher. It never was: nhle.com
  publishes goalie and defensive stats league-wide and always has.
  `ingest_nhl_season_stats.py` reads the report that describes each type
  (`goalie/summary`, `skater/summary`, `skater/realtime`) — ~20 requests for
  the league against ~800 for the per-player endpoint. 78 goalies, 63,525
  saves. `A/required-stats[season]` and `B/position-content[G]` both go
  FAIL → PASS.
- **A season was being served that was actually the playoffs.** `ingest_nhl.py`
  took `seasonTotals[-1]` with no filter on which competition the row belonged
  to. Measured on Frederik Andersen, that row was the postseason (16 GP) while
  his published regular season was 35 GP, 16-14, .874; other players' last rows
  are AHL, Olympic or Swedish league lines. The new ingest asks for
  `gameTypeId=2` and fails closed on a short page.
- **MLB's counting stats were published the whole time** (`f07c841`). PA, hits,
  runs, RBI, ERA, innings and WHIP were recorded as absent, both published
  qualifier rules as unmeasurable, and AB and ERA as "published nowhere we
  hold". All wrong: we were reading Statcast, which publishes exit velocity and
  xwOBA and was never going to carry an RBI, and had never asked MLB.
  `statsapi.mlb.com` publishes both full lines in one request each. Statcast
  keeps the row — only columns it never had are written, and `counting_source`
  records which publisher filled which half, so nothing on the props page
  moved. Four gates go FAIL → PASS.
- **MLB team and position never needed an ESPN crosswalk** (`70a1dee`).
  `players.position` was 100% blank across every MLB player, blamed on the
  spine carrying no `espn_id`. MLB publishes both itself. On active players
  both are now 0% blank, in one vocabulary. Team codes are normalised, not
  copied — MLB publishes `AZ` and `CWS` where this database is `ARI` and `CHW`.

### The NBA leaderboard is current for the first time

- **The ESPN 403 was a request-count problem, not a rate problem** (`6098c2a`).
  `ingest_nba_stats.py` asked for one athlete at a time: 643 requests per
  refresh. That is what tripped ESPN — 143 athletes in at 1s spacing, 21 at 2s,
  and slowing down made it worse — which is why `espn_core` had published zero
  rows ever, for any league, and why this leaderboard served the 2022-23
  season. Pacing was never going to fix a total. ESPN publishes the same season
  in bulk: 578 athletes over 6 pages, same publisher, ~1% of the requests.
  `D/leaders-reach-logs` goes from *season 2023, 53 of 525 (10%)* to
  **season 2026, 576 of 576 (100%)**.
- The bulk payload is positional, with the stat names delivered once at the top
  level. One column inserted upstream would shift every stat after it, and
  every number would be someone else's while every row count stayed healthy. So
  values are zipped by name, never indexed by position, and a category whose
  name count disagrees with its value count raises rather than being read.

### Scores and standings stop blaming our data for ESPN's outage

- **Both surfaces moved off the host that was refusing us** (`7dc3b05`).
  `_SITE` and `_CORE` pointed at `site.api.espn.com`, which 403'd this box for
  a full day and took the live scores page and every standings tab with it —
  rendering "No data available for NBA", which reads as *we have no standings*.
  `site.web.api.espn.com` serves the identical paths: verified across all four
  leagues and both shapes, 8 of 8 return 200 for requests the old host refuses.
- **An upstream refusal no longer becomes a 500.** `_get` keeps the last good
  payload past its expiry and re-serves it when a refresh fails, retrying
  within the minute. With nothing cached it still raises — serving invented
  emptiness would be worse, since an empty standings table is
  indistinguishable from a real one with no rows.

### Gates and groundwork

- **COV-statset check F, identity-crosswalk** (`d4daffc`): can every publisher
  we depend on actually reach this league's players? It distinguishes `split`
  (one athlete on two `players.id` rows — the damage) from `disjoint` (two id
  columns populated, no row carrying both — the condition immediately before
  it).
- **`C/vocabulary` stops calling retired players a defect** (`70a1dee`). It
  counted a blank `team` against every player including those who stopped
  playing years ago, which asserts they should be on a roster. Now scoped to
  active players, with inactive blanks reported in the PASS note rather than
  dropped. Not a way to pass by marking rows inactive — a test fails if an
  active player has no team.
- **The MLB identity rebuild runs** (`7051d4b`, `1cce908`). Rescued from a
  worktree that was about to be deleted, it could not even import — its
  dependency was tracked on four `codex/*` branches. Both documented test
  failures were one gap in the fixture, not two bugs. Verified against a copy
  of prod: 317 duplicate MLBAM groups to 0, 517,008 props preserved. **Not in
  this release** — it archives all 2,653 MLB `player_stats` rows for
  regeneration, so it ships with its regeneration pass.

### Known, and deliberately not fixed here

- Everything above is verified **on dev**. Prod needs its own migration pass
  and a container rebuild for the host fix; there is no systematic dev → prod
  upgrade path yet, and that is the next release.
- `B/position-content[D]` is red on purpose. Blocks, hits and goaltender
  `saves` are all published per game — by `gamecenter/{gameId}/boxscore`, not
  by the endpoint the log ingest reads. Until that pass lands,
  `ingest_nhl_logs.py` derives `saves` and stamps every such row
  `saves_derived` so they can be found and replaced. A game can have two
  goalies, which is exactly where a derivation earns its mistakes.
- `mlb` and `nhl F/identity-crosswalk` cannot be brought to prod parity by
  running these scripts. They need `espn_id` on the spine, which only
  `roster_sync.py` produces, and against a copy of prod it fills zero: it is
  fail-closed on ambiguous names and prod has 420 ambiguous normalized names.
  Deduping removes most, but the survivors are genuinely different people who
  share a name.

## v0.7.1 — 2026-08-03

### A league can now be offered while its season is still being played

- **`in_progress` is a fourth coverage status** (`1973ed5`), and MLB 2026 is the
  first row to carry it: 1,682 of 1,682 published games, checked through
  2026-08-02. The three-value vocabulary had no way to say "complete so far" —
  a season five months from its last game measured against the full-season
  total reads as `partial`, and `partial` is not offerable, so a league nobody
  had any doubt about disappeared from `/leagues` every morning until the next
  ingest ran. `in_progress` says what is actually true, and carries a
  `checked_through` date so the claim can be falsified.
- **The rule is league-agnostic** (`reconcile_totals.py:869`): a season whose
  published end date has not passed is `in_progress` rather than `complete`.
  Nothing in it names a league. NFL 2026 will land there the first time
  reconcile runs against it after kickoff.
- **`in_progress` pays for itself** (`8523557`). COV-honest went red the moment
  the status existed — the gate doing its job — and now holds it to both of
  `complete`'s assertions (no ingestion failures, expected == fetched) plus one
  of its own: a row claiming `in_progress` without a `checked_through` is
  rejected, because a claim with no horizon cannot be checked.

### Reconciling a live season stops costing an hour

- **776 per-event fetches became 0** (`88d1811`). Classification fetched one
  event document per differing event, and a season still being played differs
  by its entire remaining schedule. Two runs died proving it: the first into a
  403 of its own making, the second into a 54-minute timeout with nothing to
  show. The site API publishes the same three fields the classifier reads —
  date, status, competition type — for a whole month at once. Seven requests
  return all 2,458 published MLB 2026 events and reconcile exactly against the
  core API's own `count`, including the single All-Star game hiding inside
  season type 2. Over an hour became 13 seconds.
- Best-effort by contract: anything the index misses falls back to its own
  fetch, so it can change how long a run takes and never what it concludes. A
  test asserts exactly that — same publisher, both paths, identical `Gap`, zero
  per-event fetches on the indexed one.

### MLB had no game-type boundary at all

- **`ingest_mlb_logs.py` now stamps `game_type` at the ingest** (`604d39d`).
  MLB was the one league whose logs went in unphased: 45,551 prod rows NULL,
  and dev's PRE/REG typed in by a human — correct, and reproducible by nothing.
  `AND game_type='REG'` over NULL does not raise, it returns zero, which reads
  as "this player did not play."
- The phase was always one column away: statcast publishes `game_type` on every
  pitch. The letters are mapped from two **finished** seasons rather than
  guessed (`S`/`E` → PRE, `R` → REG, `F`/`D`/`L`/`W` → POST, `A` → ALLSTAR), an
  unmeasured letter raises instead of defaulting to REG, and the cross-check is
  that this publisher's 2026 `R` count is 2,458 — the same number ESPN publishes
  for its own season type 2. Two independent publishers, one number.
- `backfill_mlb_game_types.py` re-derives the stamp for rows already written and
  is idempotent; `promote_mlb_to_prod.py` copies team results additively and
  refuses to copy a coverage verdict, which has to be earned by a reconcile run
  against the target.

### Fixed

- **The oracle stopped 403ing** (`c6f3bbd`): the ESPN core API rejects a
  default urllib user-agent from this host, and an unreachable oracle is a FAIL,
  not a skip — so every check went red for the wrong reason.
- `/api/coverage` stopped leaking `run_id` and any future column into the API;
  the explicit column list is back.

## v0.7.0 — 2026-08-03

### The mock-draft pool leads with the two numbers a drafter acts on

- **`Exp PPR/G` is back, immediately right of `Proj`.** `6ee27fc` replaced
  opportunity with outcome; the pool now ships both — `# · PLAYER · PROJ ·
  EXP PPR/G · BYE · ADP · AVAILABLE` — because a back who scored 21.8 on 19.3
  of opportunity beat his usage, and one column alone cannot tell you that.
- **Player names and subtitles never wrap**, and the subtitle stops repeating
  itself: `BUF · RB · RB1` is now `BUF · RB1`, matching the overlay's
  long-standing rule. The shared cell was lifted into `columns.tsx` so two
  private copies cannot disagree again.
- **REG-render is green for the first time since `6ee27fc`.** Three separate
  defects, all fixed: the missing column (above), `StatRankCard` claiming a
  heading level (`h2`) it does not own inside the overlay, and an xFP
  threshold (`>= 150`) that a virtualized pool table could never meet — now
  `rows >= 20` with a `populated/rows >= 0.6` ratio that catches the real
  regression (the boundary nulling the column) at any window size.

### The NFL data spine is complete and provenance is recorded

- **NFL 2025 is a full 285 games** — the postseason (13 games) was never
  ingested, and ESPN files the Pro Bowl inside postseason type 3 with no
  competition marker; its only tell is AFC/NFC competitors not in the 32-team
  list. New `backend/backfill_nfl_postseason.py` writes any past phase and
  refuses to duplicate a season.
- **Every row now says which publisher wrote it.** `team_game_results` gained
  `source` + `run_id`; `stamp_team_result_source.py` attributed 5,630
  historical rows from recorded evidence only, and the rows with no evidence
  (MLB 16, NFL 2024 + 2026) stay NULL on purpose — `COV-source` is red
  honestly until those are re-ingested under a recorded run.
- **NBA 2026 and NHL 2026 are `complete`.** Both backfills closed their gaps
  (NBA's was 216 games, not 121, plus a postponed game written as played);
  `game_type` is stamped at the boundary from the publisher's own phase
  fields, and `COV-gametype` gates it. A postponed game is no longer a
  played game in any league.
- **MLB `team_game_results.season` is populated** — the season was never
  missing from the source; ESPN publishes it on every event and the ingest
  was dropping it. 3,364 rows / 1,682 games / 0 one-sided / 0 missing.

### The gates measure the real surface

- `verify-gates.sh` runs end to end again (24 verdicts, 17 pass / 7 fail,
  all accounted for): the defaults pointed at a deleted worktree and a named
  gate that emitted no verdict exited 0 — a dead backend could ship. Both
  fixed.
- `REG-pool`'s 4,507 check was unsatisfiable, not red (11,515 total vs six
  counts summing to 4,506); it now asserts `len == sum(counts)`.
- `B4` asked the right question of a file that stopped answering it; it now
  names all four surfaces that render a fraction.
- `OVL-width` is new: the player overlay is measured at the width a phone
  gives it. The game log fits exactly at both widths; the Overview SEASON
  STATS table (10 columns / 560px) is still red pending a product decision.

### Player surfaces

- **The NFL game log renders one narrow table per tab** (Wk|Opp|PPR anchor,
  ≤5 stat fields), and `max-w-[520px]` is restored — the sideways scroll was
  the width, not the column list. Rushing columns read YDS and TD like the
  receiving tab.
- **The rankings card says the season once, in title case** — `2025 Regular
  Season` — with the sample size (`n=16 games`) on the hover instead of
  shouting beside the ranks.
- **The research board stops printing the position twice** and names/subtitles
  never wrap, measured on the live board at 390px and 1280px.

### Data notes for the prod promotion

- The projection snapshot is per database: publish the pinned
  `espn_2026_snapshot_page1.json` into the target DB before calling the 2026
  projections live.
- NFL 2024's `team_game_results` rows carry no `run_id` to attribute them
  from; they need a re-ingest under a recorded run (or a vocabulary
  migration), deferred past this release. `COV-source` stays red honestly.

## v0.6.14 — 2026-08-01

### Draft boards show the 2026 decisions

- **Published ESPN PPR rank and the 2026 LP PPR projection are first-class
  columns.** The pre-draft pool, in-draft Players tab, and NFL Player Rankings
  now share `RK | PLAYER | BYE | ADP | PROJ 2026 PPR | AVAILABLE`, with rank as
  the default order and projection as an explicit sort.
- **Projection nulls remain honest.** The API and UI preserve a missing ESPN
  source projection as `—`; they never turn missing data into a `0.0` season.
- **The full ESPN player universe is virtualized without widening the fantasy
  product.** The API can retain the source population while user-facing pools
  stay restricted to QB, RB, WR, TE, K, and D/ST, with no TQB or IDP leakage.
- **Prior-season PPR and xFP remain research evidence, not headline draft
  columns.** They remain available as secondary sorts and in player detail.

### Player context is available at the decision point

- **Injury status is visible wherever a player is evaluated.** Compact Q, D,
  O, and IR tags appear in pools and rankings without converting status into a
  score or hiding availability history.
- **Fantasy news is separated from general NFL news.** The player overlay has a
  dedicated RotoWire-backed News tab; fantasy blurbs no longer leak into the
  general-news surface, and external article links are not presented when the
  licensed payload does not publish one.
- **The overlay keeps research in Overview.** League Rankings sits inside the
  Overview tab, while Game log and News remain focused on their own evidence.
  Missed weeks render a centered, single-line `did not play` state.

### Projection and Team Stats publication stay guarded

- **The ESPN projection publisher is pinned, checksum-backed, identity-safe,
  and atomic.** It validates the complete snapshot and all 32 D/ST before one
  transaction, with position-aware PPR scoring and explicit null rows.
- **Existing databases have a scoped Team Stats migration path.** Approved
  NBA, NFL, and NHL windows are copied fail-closed without treating a proof DB
  or a code tag as evidence that a live database was migrated.

### Deployment note

- **The projection snapshot is per database.** This code release does not by
  itself populate another environment's `nfl_player_projections` table; publish
  and verify the pinned snapshot against that database before calling its 2026
  projections live.

## v0.6.13 — 2026-07-29

### The draft room reads like a draft

- **Players, Queue, Board, and Rosters are distinct tabs.** The room keeps one
  dense player table for decisions, a teams-by-rounds board for draft flow, and
  roster views that show every manager without making the pool carry three jobs.
- **Rows have one action.** On the clock they say Draft; off the clock they say
  Queue. The player card retains both actions because it is the only place a
  manager can deliberately pre-rank while the synchronous bot engine is between
  turns.
- **The clock survives tab changes and still autopicks.** Switching away from
  Players no longer remounts or deadlocks the countdown.
- **Draft labels use football vocabulary at the UI boundary.** Kicker renders
  as `K`, defense renders as `D/ST`, and both draft surfaces share one position
  ordering and label map while the database retains `PK` and `DEF`.

### The draft data path is promotion-safe

- **Published artifacts own published measurements.** Weekly box scores, team
  defense, snaps, expected points, depth charts, receiving metrics, schedule,
  and ESPN ADP each keep separate source contracts instead of being reconstructed
  from whichever table happens to contain a nearby field.
- **NFL refreshes fail closed and commit atomically.** Complete source data is
  materialized and validated before a short write transaction; partial D/ST,
  roster, ADP, snap, depth-chart, or transaction refreshes leave the prior data
  intact.
- **SQLite schema changes are explicit and versioned.** Release migrations are
  checksummed, backed up, transactional, independently checkable, and separate
  from the guarded NFL-only data copy.
- **Production prop data is protected during NFL promotion.** The migration
  names copied columns, preserves existing enrichment, and verifies count plus
  content hashes for `props`, `prop_results`, and `prop_games`.

### Known gap

- **Rashid Shaheed can render `18/17` availability.** His 2025 NO-to-SEA trade
  crosses two different bye weeks, while the denominator follows only his
  current roster. The data is real; the denominator must eventually follow the
  player across teams.

## v0.6.12 — 2026-07-28

### Defenses are draftable, at the ADP someone else published

- **All 32 D/ST are in the pool**, with a starting roster slot. The mock draft shipped
  without them, which meant it could not complete a real lineup.
- **Their draft position is ESPN's published ADP, not our arithmetic** — DEN 90.0, HOU 91.8,
  LAR 98.2, SEA 106.5. An earlier build ranked defenses by a `dst_rank` we derived ourselves
  and interleaved into the board; that is deleted, not corrected. Where a definition is
  published, we read it.
- **A defense with no published ADP shows `—`, not a number.** The pool used to map missing
  ADP to `999`, and because that same array feeds the draft board, all 32 defenses rendered
  a literal `999.0` as their draft position. A fabricated sentinel that reaches a user is a
  false measurement, not a default.
- **The ingest fails closed.** It resolves all 32 defenses through ESPN's published
  `proTeams` map or it writes nothing, because a missing row does not raise — it silently
  goes missing.

### The draft room is a draft room

Everything v0.6.11 listed as missing:

- **Position, team and bye-week filters** on the pool.
- **A queue** — pre-rank players, reorder them, and draft off the list when you are on
  the clock.
- **A board grid** showing teams × rounds, so you can read the picks that have already gone.
- **A 30-second clock** with tabular figures that bolds under ten seconds and never turns
  red, plus **autopick when it expires** so a draft cannot deadlock waiting on you.
- **A next-pick counter** in the status bar.
- **A Draft button on each row**, replacing a whole-row click target.
- **A player detail overlay** — click any row, from the pool or the rankings, for the full
  card.

### Player Rankings shows the stats the position actually has

- **Columns and sorts are position-aware.** A kicker and a wide receiver no longer share a
  column set, so the table stops printing blanks where a stat was never going to exist.
- **Kickers have scoring.** v0.6.11 shipped with one game-log row across 42 kickers, because
  `player_game_logs` is built from passing, rushing and receiving. Kicking lines are now read
  from the published weekly box score, and points-per-game is computed from the scoring
  buckets rather than left empty.
- **Team QBs rank by games played**, so a team's card shows the quarterback who actually
  played rather than a third-stringer.

### Both surfaces now agree about who played

- **`/mock-draft` and Player Rankings gave different answers about the same player** — Josh
  Allen 16 games on one and 17 on the other, CeeDee Lamb 13 against 14, and every D/ST 0
  against 17. 49 of 237 shared players disagreed on at least one availability figure.
- **The cause was reading the wrong table.** `player_game_logs` records touches, not presence:
  a player who dressed but recorded no pass, rush or reception has no row. The rankings board
  had always merged `nfl_snap_counts` and took team weeks from the published schedule; a
  hand-resolved merge silently reverted the pool to game logs alone.
- **Both surfaces now share one availability function**, rather than two implementations that
  agreed until they didn't. Measured after the change: 0 disagreements of 298.
- **Games-missed denominators come from the published schedule**, not a hardcoded 17. The
  constant was live in three files and rendered to the user in two of them; it was correct
  only because every team happened to play 17 games this season.

### Known gaps in this release

- **The mock draft has no completion state.** No route completes a draft, `status` is written
  as `active` at insert and never updated, and the backend's `status != 'active'` guard
  therefore cannot fire — while the results screen tells you "Draft complete" off a
  client-only flag.
- **The em-dash path for an unpublished ADP is currently unexercised.** All 32 defenses carry
  ESPN's published figure today, so the `—` fallback is correct but untested by real data.
- **The share URL still does not restore a draft.** Unchanged from v0.6.11: the picks are
  saved and the API returns them, but the page renders a fresh pool.
- **Kicking and weekly stats are a per-database ingest.** The data lives in the published
  nflverse weekly box score and has been loaded into dev; any other database needs the same
  ingest run against it, and needs the `game_type` column present before it will.

## v0.6.11 — 2026-07-27

### Mock draft: draft a roster off the availability board

- **A 12-team, 15-round PPR snake draft against ADP bots**, at `/mock-draft`. QB/RB/WR/TE/K
  plus FLEX and a bench, solo — no lobby to fill, no waiting on anyone.
- **You draft from the availability board, not from a name list.** Every player in the pool
  carries the same amber strip the board uses, so while you are on the clock you can see
  that the guy you are about to take played 8 of 17 last season. That is the whole reason
  to draft here rather than somewhere else.
- **The results screen states history, not a forecast** — "your picks missed N of a possible
  M games last season", with the same figure for the 12-team field so the number has
  something to sit against. Players with no NFL sample are excluded from the denominator and
  the count of exclusions is printed rather than hidden.
- **Best and worst value are shown as the two numbers** — picked at 81, ADP 92.1 — not as a
  computed score that hides its arithmetic.
- **Every draft is persisted server-side** and has its own URL.
- **The mock draft is reachable from the NFL hub.** It shipped as a route that nothing linked
  to; there is now a card above Recent Trades on `/leagues/nfl`.

### Draft notes tell you when a save fails

- **A failed save used to revert your input silently.** Ranking a player wrote to the server,
  and when that write failed the rank rolled back with nothing on screen to say so. The
  board now says so, in one quiet line under the sort controls.

### Known gaps in this release

- **Kickers have no game data.** `player_game_logs` holds one row across all 42 active
  kickers. Kickers therefore read "Kicker games not tracked" — except Brandon Aubrey, who
  reads "1/17, missed 16" because a fake-field-goal carry put a single row in a table built
  from passing, rushing and receiving stats. That figure is wrong and the fix is to ingest
  kicking data, not to relabel him.
- **The draft room has no position filter, no queue, no board grid and no clock.** The pool
  is a single scrolling list.
- **The share URL does not restore a draft yet.** The picks are saved and the API returns
  them, but the page discards them and renders a fresh pool, so `?id=` currently leads
  nowhere. The results screen offers the link regardless.

## v0.6.10 — 2026-07-27

### You can look up a player instead of paging to him

- **Search the draft board by name.** The board shipped with a position filter, a sort and
  prev/next across 522 players at 50 a page — but draft research is name-driven. You arrive
  wanting to know about one guy. Now you type him.
- **Every token has to appear in the name, in any order**, because people type fragments in
  whatever order they remember them: `ja gibbs` finds Jahmyr Gibbs, `rice` finds Rashee Rice.
- **Narrowing happens in SQL, not in the browser.** Searching for one player costs one
  player, not 522 rows filtered client-side. The input waits 250ms before asking, so typing
  a name is one request rather than one per keystroke.
- **A search that finds nothing says which search found nothing** — "No player named
  "…" on the board" — instead of rendering an empty table and leaving you to guess whether
  it broke.
- Typed `%` and `_` match themselves. LIKE wildcards are escaped, so a stray `%` finds
  nothing rather than returning the entire board.

## v0.6.9 — 2026-07-27

### The draft board is about availability now, not about who scored well when healthy

- **The board ranked on an average conditioned on the thing you were trying to predict.**
  `fantasy_ppr_g` is points per game *played* — it only counts the days a player was
  healthy enough to appear, which makes injury-prone players look safer than they are.
  Every fantasy site shows that column. Joe Burrow's 2025 reads **16.8 per game played and
  7.9 per team game** off the same season; Tyreek Hill's reads 13.4 and 3.2. Both numbers
  now ship together, always, because the gap between them *is* the information.
- **Availability is the headline: games played out of the team's 17.** A missed game has no
  row in `player_game_logs`, so absence is invisible unless you deliberately go get it. The
  denominator is a constant, verified as 32 teams × exactly 17 games in both 2024 and 2025
  — which sidesteps the `team_game_results` key-scheme problems entirely. Deriving it from
  that table is what made Joe Flacco read **13/34**; he now correctly reads 13/17.
- **Postseason weeks are excluded.** Weeks 19–22 are playoffs; counting them let a deep run
  report 21/17 and inflated both averages.
- **Expected fantasy points (xFP), from ffverse/ffopportunity.** A per-game average over a
  short sample is mostly touchdown variance; xFP prices the opportunity a player was given.
  Measured 2024 → 2025 on our own data, xFP/g predicts next season's actual PPR/g better
  than actual PPR/g does, and the margin is widest where the sample is thinnest — r=0.424
  vs 0.374 at ≤4 games, against r=0.778 vs 0.775 at 10+. Stated honestly: that makes a
  three-game sample *less misleading*, not reliable, so sample size stays on the surface.
- **Target share and the 2026 depth chart join snap share**, so a healthy player in a
  timeshare reads differently from an injured starter. Both are published values copied in,
  not derived here — nflverse already publishes `target_share` at 100% coverage.
- **Rookies read "No NFL sample" and never a zero.** A zero is a claim about the player;
  absence is a claim about us, and only the second one is true. They stay on the board on
  ADP and depth-chart rank. Jeremiyah Love — going 17th overall, 98% owned, Arizona's RB1 —
  was invisible under the old `games > 0` filter, along with 147 other ADP-ranked players.
- **ESPN's undrafted sentinel is no longer treated as a ranking.** 1,392 of 2,511 ADP rows
  sit at exactly 170.0; only 248 players carry a real ADP.
- **The accent colour marks absence, not achievement.** Every game played renders quiet;
  the one saturated colour on a row is the games missed. The availability strip shows one
  cell per game the team actually played — 17, not 18, because a bye is not an absence.
- **Nothing is labelled a projection any more**, because nothing on the board is one.
  `season_proj_pts` and its "games assumed" caption are gone.
- Three draft-board tests had been red long enough that nobody read them; they were a
  missing `nfl_adp` fixture. The suite goes from 249 passed / 4 failed to 256 passed / 1.

### Known

- `players.nfl_gsis_id` mixes two id schemes: 651 active players carry an ESPN-style
  synthetic key (`LOV121782`) in a column named for gsis, and all 651 have zero game logs.
  The depth-chart ingest works around it via `espn_id`; the spine itself is unrepaired.
  Recorded as ROADMAP B7 with the measured fix.

## v0.6.8 — 2026-07-27

### NFL: the numbers now come from the published source, and the calendar exists

- **Per-game NFL stats are copied from nflverse's maintained weekly box score instead of
  re-derived from play-by-play.** `ingest_nfl_pbp_logs.py` aggregated a 372-column
  play-by-play feed into per-player-game lines, justified by a docstring claiming the
  weekly summary "404s for 2025". It does not — the release was renamed `player_stats` →
  `stats_player`, returns 200 for both 2024 and 2025, and carries 145 columns including
  `passing_epa` and `passing_cpoe`. Every defect fixed in the previous release was a bug in
  a reimplementation of arithmetic nflverse already does correctly. Verification against a
  copied source is tautological; against a derivation it is a permanent project.
- **The 2025 postseason exists for the first time — 258 player-games.** Weeks 19–22 had
  zero rows. The play-by-play path had never produced playoff data at all, so no amount of
  fixing it would have surfaced Stafford's wk19–21 run or Rodgers' wk19.
- **Fantasy points are correct.** The hand-rolled scorer omitted fumbles lost (184 rows),
  two-point conversions (83) and special-teams touchdowns (15). All 5,635 stored rows now
  reconcile against the published artifact with zero mismatches.
- **The 2026 schedule is ingested** — 272 regular-season games from nflverse's `games.csv`,
  opener 2026-09-09, into a new `nfl_schedule` table plus reciprocal `team_game_results`
  rows at `status='scheduled'`. Nothing in the database previously held an NFL schedule:
  the only writer accepted games whose ESPN status was already `post`, so by construction
  it could never record a fixture that had not been played. With the season 44 days out,
  "who does this player face in week 1" was unanswerable.
- Schedule rows carry kickoff time, rest days, roof and surface, spread and total lines,
  coaches and starting-QB ids — the inputs a draft or sit/start board needs.
- **Play retention is unaffected.** `nfl_pbp` keeps its 46,452 plays; only the rollup half
  of that ingest was retired. Raw plays are additive, the derived summary was not.
- Guards on the schedule ingest, both mutation-tested: empty source cells read as NULL
  rather than 0, so an unplayed fixture is never stored as a completed 0–0 tie; and scores
  upsert through `COALESCE`, so re-running a season in progress cannot blank a result.
  No `team_stats_coverage` manifest is written for 2026 — the NFL aggregate is bounded by
  the newest manifest, and one would have pulled 272 unplayed games into season totals.
- Ingests print their artifact's sha256 on every run. nflverse rewrites files in place, so
  the digest is the only thing that makes a run reproducible.
- **+23 tests**, each assertion checked against a deliberately broken implementation rather
  than only a passing one.

### UFC: the fight-stats ingest can no longer lose data

- **Rebuilt as a planned, additive write.** The whole plan is fetched and validated before a
  writable connection is opened, then applied in one short transaction, with typed plan
  structures so what will be written is inspectable first.
- The only log write is `INSERT OR IGNORE`. There is no `DELETE`, no `DROP` and no
  `INSERT OR REPLACE` in the module, so a re-run cannot erase another ingest's enrichment —
  the failure mode that cost the NFL 2024 season its snap and Next Gen keys twice over.
- `--dry-run` and `--apply` are mutually exclusive with no default write, and `--apply`
  requires an integrity-checked pre-write backup path. Identity and game-link updates only
  fill blanks and raise rather than overwrite an existing link.
- A distinct `SourceUnavailable` error keeps an upstream failure from being recorded as
  "this fighter had no stats."

### World Cup

- **Clipped-nickname player names resolve.** Feeds can combine a nickname with a shortened
  surname while ESPN uses the formal first name ("Alex Grimald" vs "Alejandro Grimaldo").
  The new last-resort match requires same team, matching first initial and a five-character
  surname prefix identifying exactly one player, and declines rather than guessing.

> Data-layer release. The corrected numbers, the postseason and the 2026 schedule reach
> users on the next production deploy; prod continues to serve the previous data until then.

## v0.6.7 — 2026-07-26

### NFL player page: usage is now its own tab

- **Player page restructured into Overview │ Usage │ Game Log.** The usage card is role-driven —
  it reads the player's position first and picks columns off that, because the underlying feeds
  do not cover every position equally.
- **Four positional tile sets.** QB Snap%/Att-g/CPOE/EPA-per-dropback · RB Snap%/Car%/Tgt%/PPR
  (Rushing sorts before Receiving) · WR/TE Snap%/Tgt%/WOPR/Separation, plus the full Next Gen
  band. Share columns carry a magnitude bar.
- **Seven ingested-but-unrendered keys exposed** on `/api/nfl/usage`, plus a derived
  `epa_per_db` — `pass_epa` is stored as a game total, so a 40-attempt game and a 20-attempt
  game were not otherwise comparable.
- **Rushing usage added** (carries / carry share). Without it an RB's usage table was almost
  entirely dashes.
- **Two sparkline bugs fixed:** shares were forced onto a 0–100% axis, so a 21%→37% climb
  rendered as eight identical stubs; and a negative CPOE drew a short bar growing *upward*.
  Diverging metrics now hang below a zero line.
- **Season Stats zero wall removed.** Stat blocks are selected by position before values are
  pruned. Rendered zero/None tiles across all 1,217 NFL rows: **7,255 → 408**, with no player
  losing a section.
- **Performance:** the usage endpoint's team-wide target/carry sums had no covering index and
  scanned every NFL row twice per request. Two indexes on `player_game_logs`
  (`league,game_id,team` and `league,season,game_no,team` — the 2024 rows carry no `game_id`).
  Team-sum query 70–100ms → 0.5ms; full request **~180ms → ~13ms**. A response cache was
  considered and rejected: it would have hidden the scan rather than removed it.
- **`usage_trend_viewed`** (defined but unwired in v0.6.5) now fires on entry into the Usage tab.
- Verified at 1280px and 390px; the week column is pinned so a scrolled 14-column table keeps
  row identity.
- **+16 tests**, each assertion checked against a mutated implementation rather than only a
  passing one.
- **Test isolation fix:** `LP_DB_PATH` leaked between suites, so three real-DB tests failed in a
  whole-suite run but passed file-by-file. The full suite is usable as a gate again.
- New reference docs: `docs/NFL-DATA-INVENTORY.md`, `docs/NFL-CHART-CONTENT-RESEARCH.md`.

## v0.6.6 — 2026-07-26

### Esports: broadcast source reliability

- **Official simulcast siblings.** When a real per-match source attests a known official Twitch
  broadcaster whose organizer also simulcasts on YouTube, the backend adds that organizer's
  official YouTube channel as a candidate. The mapping is broadcaster-level and case-insensitive
  (VCT EMEA and BLAST Premier today), so it covers every event from that broadcaster rather than
  a single match or league label. Rule-only Twitch guesses cannot trigger it.
- The resolver checks YouTube's `/streams` page first at zero Data API quota; the budget-capped
  Data API search is only a fallback, and ambiguity still fails closed to Twitch/Kick.
- **Viewer counts persist between matches** instead of blanking during the gap.
- **Missing Kick viewer counts are retried** rather than left empty for the rest of the session.
- `docs/ESPORTS-EXPECTED-BEHAVIOR.md` updated in step, per the rule at the top of that file.

## v0.6.5 — 2026-07-26

### Analytics: GA4 instrumentation

- **The app had no analytics of any kind** — no dependency, no calls, no tags. The NFL season is
  the only large traffic event on the calendar, so arriving uninstrumented would have spent the
  one annual spike and learned nothing from it.
- **GA4 wired for the pages router**: `send_page_view` is off and `page_view` fires explicitly on
  `routeChangeComplete`. LP's nav is client-side, so `config` alone would only count hard loads.
  GA4 Enhanced measurement can pick up history events, but it double-counts against a manual
  handler — the "Page changes based on browser history events" toggle is turned off on the
  property to match.
- **Five custom events**, each fired on a confirmed action rather than on render or click:
  `pick_made` (both flows — esports pick'em and UFC — only after the POST succeeds),
  `player_viewed` (resolved profile only, so 404s aren't views), `prop_chart_opened` (keyed on
  series identity, since callers swap the chart's data without remounting), `stream_watched` (the
  deliberate open, not iframe render). `usage_trend_viewed` is defined but not yet wired.
- `NEXT_PUBLIC_GA_TRACKING_ID` threaded through the Dockerfile and compose build args.
  `NEXT_PUBLIC_*` is inlined at build time, so a runtime-only variable would have produced a
  build that looked instrumented but recorded nothing.
- Verified against a production build in a throwaway worktree: the id is inlined into the `_app`
  chunk, the loader requests it, and a client-side nav produces exactly one additional
  `page_view` with no duplicate.

### Housekeeping

- **Version reconciliation.** v0.6.1 through v0.6.4 were written to this changelog and to
  `package.json` but never tagged or released — the last real tag was `v0.6.0`, so four version
  numbers were burned without a release. `package.json` and the tag are now aligned at `0.6.5`.
  The 0.6.1–0.6.4 entries are left in place as the record of what shipped; they are deliberately
  not tagged retroactively, since choosing commits for them after the fact would invent a history
  that did not happen.

## v0.6.4 — 2026-07-24

### UFC: fight_time prop chart

- **New chartable market**: `fight_time` (Underdog's Over/Under total-fight-duration prop,
  lines in minutes e.g. 2.5/7.5/12.5/14.99) now has a real per-fighter history chart. The
  underlying data — round the fight ended in, and elapsed clock within that round — was already
  being fetched from ESPN's per-fight `/status` endpoint for the result/method fields, just never
  read. Total fight time = `(round-1)*300 + clock_seconds` (UFC rounds are a fixed 5 minutes).
- Backfilled all 49 tracked UFC fighters (77/78 fight rows now carry `fight_time`; the one gap is
  a pre-existing ESPN data hole, same class as fights that were already skipped for missing stats).
- Verified against the real `/api/props/history` endpoint with an actual Underdog prop line, not
  just a database read — correct hit/miss against the line.

## v0.6.3 — 2026-07-24

### MLB: hits_runs_rbis compound prop chart, full season

- **New compound chart** (`total_hits,_runs_and_rbis`, MLB's H+R+RBI prop): `_MARKET_STAT_KEY`
  now supports list-valued stat keys that sum across multiple `player_game_logs` fields, not just
  a single stat. R and RBI aren't derivable from Statcast's pitch-level event stream (they need
  whole-game baserunner tracking), so they're pulled separately from the MLB Stats API boxscore
  (same source `settlement.py` already uses) and merged onto the existing per-game rows.
- **R/RBI backfilled across the full 2026 season** (2026-03-15 → 07-23, ~44k game-logs) — verified
  day-by-day with zero real gaps (the only 3 empty days are the actual All-Star break).
- **Real fix**: the compound chart was wired under a clean `hits_runs_rbis` key, but the real
  Bovada market string normalizes to `total_hits,_runs_and_rbis` (comma + `total_` prefix) — so it
  never actually fired from the real UI despite testing clean via a hand-typed API param. Fixed by
  mapping the real market string too, verified against a live prop row through the actual
  `/api/props/history` endpoint the frontend calls.
- **Backfill script hardened**: `ingest_mlb_logs.py` now pulls one day at a time
  (`pybaseball.statcast(day, day, parallel=False)`) instead of a whole date range in one call —
  the library's default threaded parallelism across days in a range was blowing memory/load on
  this box regardless of how the caller chunked `--start`/`--end`.

## v0.6.2 — 2026-07-23

### EV/CLV: extended to NBA + NHL

Same generalization as NFL in v0.6.1, extended to the two other leagues with real per-game data
already sitting in `player_game_logs`: NBA (points, rebounds, assists, threes, blocks, steals,
turnovers) and NHL (goals, shots, assists — goalie stats like saves aren't ingested at all yet, so
left unmapped rather than guessed). Both leagues are off-season right now with zero live props, so
same caveat as NFL: verified against real historical game logs (LeBron James, Nikola Jokic,
Connor McDavid, Nathan MacKinnon), not provable end-to-end until their seasons resume.

### UFC: fighter detail + per-fight stats

- **Per-fight stats backfill** (`backend/ingest_ufc_fight_stats.py`): pulls ESPN's per-competitor
  statistics (sig strikes by target/position, takedowns, knockdowns, submissions, control time —
  43 fields) into `player_game_logs` for every UFC fighter we track. Fixes a real search bug as a
  side effect: UFC fighters only showed up in player search when they had a currently-live prop
  (search requires game_logs/props/stats, and UFC had zero game_logs rows ever); now permanent.
- **Fighter detail page**: UFC-specific Recent Fights table (opponent, date, W/L, sig strikes,
  takedowns) on the player detail page, replacing the generic per-league stats sections that don't
  apply to MMA.
- Curated the UFC stat list in the Props page's Model and Matchups tabs — those tabs generically
  iterate every stat key present, which for other leagues is a small curated set but for UFC is
  ESPN's full 43-field raw blob; restricted to the handful of headline stats (sig strikes,
  takedowns, knockdowns, submissions) instead of dumping everything.

### Props page

- Performance/Matchups/Model tabs now share one search — picking a player on one tab keeps it
  selected when you switch to another, instead of resetting the search box each time.

### Fixes

- Kick.com viewer counts were missing from the esports board on both dev and prod —
  `KICK_CLIENT_ID`/`KICK_CLIENT_SECRET` existed but were never forwarded through
  `docker-compose.yml`'s environment block (same class of gap as the PANDASCORE/GRID/YOUTUBE keys
  before it).
- `scripts/hermes-worktree.sh down` killed processes by hardcoded port instead of verifying they
  actually belonged to that task's worktree — took down the live dev tunnel's backend/frontend
  twice in one session as collateral damage. Now checks each candidate process's actual working
  directory first.

### Docs

- `docs/UNDERDOG-API-RECON-2026-07-23.md` / `docs/UNDERDOG-PROPS-BOARD-AND-SETTLEMENT-2026-07-23.md`:
  Underdog Fantasy's `over_under_lines` API is real and unauthenticated (PrizePicks' equivalent
  403'd). Confirms live UFC/MLB/tennis/esports markets and a new MLB 1st-inning market category we
  don't ingest today; what settlement would take per sport (MLB/NBA/NHL/UFC already have durable
  actuals, esports has live-only data with nothing persisted, tennis has no actuals pipeline at
  all yet).

## v0.6.1 — 2026-07-23

### EV/CLV: extended from MLB to NFL

The MLB EV/CLV fix (real per-game stats as an independent fair-probability source, landed
2026-07-22) only covered MLB — the market→stat mapping and game-log query were hardcoded to it.
Generalized to a per-league lookup and added the NFL mapping (passing/rushing/receiving
yards+TDs, receptions — matched exactly against `bovada_scraper.py`'s own market names and real
`nflverse` per-game data, not guessed). NFL has zero live props right now (off-season, Bovada
hasn't posted any) so this is verified against real historical game logs, not provable end-to-end
until props exist again in August.

### NFL: ADP ingest + data-freshness

- Fixed a real infinite-loop bug in `ingest_nfl_adp.py`: ESPN's fantasy-players endpoint ignores
  `limit`/`offset` and returns the full player pool on every call, so the old pagination
  termination check never tripped.
- `docs/DATA-FRESHNESS-SPLIT-2026-07-23.md`: catalogued the three data-freshness strategies
  already in the codebase (systemd timer, in-process lazy warmer, manual one-off script) and put
  NFL ADP + transactions on new daily timers as a result — closing the same class of gap that let
  Recent Trades ship empty to prod.
- Cached the Recent Trades significance lookup (was rebuilding ~9.6k players + ~2.5k ADP rows into
  fresh dicts on every request; that data now only changes once a day).

## v0.6.0 — 2026-07-23

### NFL: Draft Room → Player Rankings

- **Real ADP** (`backend/ingest_nfl_adp.py`): ingests ESPN's own fantasy API (free, unauthenticated) for real 2026 average-draft-position data, joined on the existing `players.espn_id` spine. Always-visible column next to whatever stat you're sorted by, with owned% as a sanity check.
- **Season-projected fantasy points**: recency-weighted per-game projection (`analytics/projections.py`) × games assumed (capped at 17), surfaced as its own always-visible column. Fixed a bug where it was silently built from stale 2024 data only (2024/2025 ingests use different stat key names for the same stat).
- Sort row now leads with ADP + Season Proj (ADP is the default sort), instead of trailing after last-season per-game stats.
- Renamed "Draft Room" → "Player Rankings" and dropped the card wrapper — it's a ranked cheat-sheet, not an interactive draft experience.
- Training Camp countdown card reworked into a scoreboard-style readout (milestone name, countdown, and a month/day date tile) instead of a generic status-pill widget.
- **Recent Trades** (`components/Leagues/NflOffseasonMovers.tsx`, replacing the old unfiltered "Offseason Movers" feed): shows trades only instead of every roster move (signings/waives/IR noise). Bundled multi-sentence transactions are split so each trade gets its own line; mirrored entries (ESPN logs one row per team in a deal) are deduped by player names, keeping whichever side gave up the more significant player (real ADP as the significance signal). Player names bolded.
- NFL sub-tabs: renamed the camp tab to "Home," dropped hardcoded years from tab labels, added a season toggle to the Stats tab (generic across all leagues, not NFL-only).

### MLB props: EV/CLV fix landed and verified

- `analytics/projections.py`'s `prob_over()` wired in as an independent fair-probability source for EV (previously fell back to a tautological single-side implied-vs-own-odds comparison that was always zero). CLV now derives "close" from real captured-odds timestamps instead of a never-set flag. Verified against real data: 72 props flipped from zero EV to positive, projection-backed.

### Esports

- Hid the esports card on the Leagues page — it linked straight into a sub-tab (Call of Duty) that can be empty, and there's no content-aware default yet.
- Added a "Make Picks" button on the esports page, linking directly to the pick desk (`/predict`).

### Fixes

- **Live Discounts widget**: stopped matching a live game's Kalshi price to a settled/finalized market from an earlier game the same day (doubleheader mismatch) — was showing a dead 1¢ "live" price on an actual 60¢+ market.
- Schedule nav: dropped a redundant loading spinner in favor of the existing skeleton state (two competing loading indicators doing the same job).
- Copy cleanup: removed em dashes from the Leagues page card descriptions.

### Docs / infra

- NFL product-direction spec (moat-adjacency framework: sit-start/waiver as props-as-fantasy, ranked feature priority) + the technical build-sequence spec, plus specs for a possible NFL mock draft simulator and a UFC lineup generator.
- `docs/RUNBOOK-parallel-dev-servers-and-hmr.md`: resource limits and gotchas running multiple delegated-task dev-server stacks on this box (port collisions, inotify exhaustion, live-editing under a running server).
- `hermes-worktree.sh`: documented that worktree isolation doesn't cover host-level config (`/etc`, systemd, cron).

## v0.5.10 — 2026-07-22

- **LiveNow** (`pages/scores.tsx`): Reverted featured game to horizontal two-row layout (team name + score per row) — cleaner, closer to original.

## v0.5.9 — 2026-07-22

### Design — Broadcast Rail live cards

- **LiveNow** (`pages/scores.tsx`): Replaced red-bordered opacity-hack card with solid zinc-900 surface + emerald left edge. All live games shown as compact inline chips — no toggle. Esports link demoted to quiet right-aligned text.
- **LiveDiscounts** (`components/LiveDiscounts.tsx`): Replaced amber-bordered opacity-hack wrapper with solid zinc-900 + amber static left edge. DiscountCards use subtle `border-zinc-800/40` instead of heavy card frames.
- **CSS** (`styles/globals.css`): Added `.live-edge` (emerald) and `.amber-edge` (amber) utility classes for the edge-bar design vocabulary.
- **Docs** (`docs/DESIGN-live-card-rail.md`): Design rationale and before/after.

## v0.5.8
