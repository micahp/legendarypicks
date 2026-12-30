# Build log

Every screenshot, GIF and video taken while building Legendary Picks and the other Innovative Hype projects, in one place for build-in-public posts.

Layout: `docs/build-log/<project>/<YYYY-MM-DD>-<feature>/<file>`. The date is the day the capture was made (or the branch's commit date). File names keep the agent's own description; `before-`/`after-` and `phone`/`desktop` say what each one is.

## Adding more (server and desktop agents)

1. `git fetch origin dev && git checkout dev && git pull` in your clone.
2. Copy each capture you made that is not already in the repo into `docs/build-log/legendary-picks/<YYYY-MM-DD>-<feature>/` (date = the day you took it, feature = the branch or task in a few words, kebab-case). Keep your file names. Other projects go under `gridiron-physics/`, `democrips/` or `local-maps/`.
3. Skip anything already committed anywhere in the repo: `git hash-object <file>` and `git log --all --find-object=<hash> -1` prints nothing for new files.
4. Add one row per new folder to the table below.
5. Commit as micahp with a plain message (no Co-Authored-By or agent lines), `git pull --rebase origin dev`, `git push origin dev`. No PR.

## Index

| Folder | Files | From |
|---|---|---|
| [democrips/2026-12-16-character-kit](democrips/2026-12-16-character-kit/) | 8 | agent shared folder |
| [democrips/2026-12-17-character-kit-compare](democrips/2026-12-17-character-kit-compare/) | 6 | agent shared folder |
| [democrips/2026-12-17-character-kit-v2-vice-city](democrips/2026-12-17-character-kit-v2-vice-city/) | 6 | agent shared folder |
| [democrips/2026-12-17-from-micah](democrips/2026-12-17-from-micah/) | 1 | Micah |
| [democrips/2026-12-18-texas-circuit-after-386412a](democrips/2026-12-18-texas-circuit-after-386412a/) | 11 | agent shared folder |
| [democrips/2026-12-18-texas-circuit-after-841999a](democrips/2026-12-18-texas-circuit-after-841999a/) | 10 | agent shared folder |
| [democrips/2026-12-18-texas-circuit-before](democrips/2026-12-18-texas-circuit-before/) | 6 | agent shared folder |
| [democrips/2026-12-18-texas-circuit-browser](democrips/2026-12-18-texas-circuit-browser/) | 4 | agent shared folder |
| [democrips/2026-12-18-texas-circuit-review-dbdc891](democrips/2026-12-18-texas-circuit-review-dbdc891/) | 3 | agent shared folder |
| [gridiron-physics/2026-10-25-autonomous-playbook](gridiron-physics/2026-10-25-autonomous-playbook/) | 4 | server agent |
| [gridiron-physics/2026-10-25-codex-full-game-viewer](gridiron-physics/2026-10-25-codex-full-game-viewer/) | 1 | Codex, server |
| [gridiron-physics/2026-10-25-codex-inside-zone](gridiron-physics/2026-10-25-codex-inside-zone/) | 9 | Codex, server |
| [gridiron-physics/2026-11-01-codex-full-game-viewer](gridiron-physics/2026-11-01-codex-full-game-viewer/) | 7 | Codex, server |
| [gridiron-physics/2026-11-01-full-game-all-plays](gridiron-physics/2026-11-01-full-game-all-plays/) | 1 | server agent |
| [gridiron-physics/2026-11-01-speed-curves](gridiron-physics/2026-11-01-speed-curves/) | 1 | server agent |
| [gridiron-physics/2026-11-23-codex-retro-live-play](gridiron-physics/2026-11-23-codex-retro-live-play/) | 1 | Codex, server |
| [gridiron-physics/2026-12-10-codex-playbook-movement](gridiron-physics/2026-12-10-codex-playbook-movement/) | 3 | Codex, server |
| [gridiron-physics/2026-12-10-movement-audit](gridiron-physics/2026-12-10-movement-audit/) | 5 | server agent |
| [gridiron-physics/2026-12-12-mobile-release](gridiron-physics/2026-12-12-mobile-release/) | 3 | server agent |
| [gridiron-physics/2026-12-12-mobile-release-phone-idle](gridiron-physics/2026-12-12-mobile-release-phone-idle/) | 18 | server agent |
| [gridiron-physics/2026-12-12-mobile-release-phone-loaded](gridiron-physics/2026-12-12-mobile-release-phone-loaded/) | 15 | server agent |
| [gridiron-physics/2026-12-13-kick-motion](gridiron-physics/2026-12-13-kick-motion/) | 2 | agent shared folder |
| [gridiron-physics/2026-12-13-playable-browser](gridiron-physics/2026-12-13-playable-browser/) | 5 | server agent |
| [gridiron-physics/2026-12-13-saturday-hill-country](gridiron-physics/2026-12-13-saturday-hill-country/) | 10 | server agent |
| [gridiron-physics/2026-12-15-ball-ride](gridiron-physics/2026-12-15-ball-ride/) | 4 | agent shared folder |
| [gridiron-physics/2026-12-15-ball-ride-v2-ball-stays-in-qb-hands](gridiron-physics/2026-12-15-ball-ride-v2-ball-stays-in-qb-hands/) | 4 | agent shared folder |
| [gridiron-physics/2026-12-15-ball-ride-v3-qb-hands-on-ball](gridiron-physics/2026-12-15-ball-ride-v3-qb-hands-on-ball/) | 1 | agent shared folder |
| [gridiron-physics/2026-12-15-from-micah](gridiron-physics/2026-12-15-from-micah/) | 1 | Micah |
| [gridiron-physics/2026-12-15-reference](gridiron-physics/2026-12-15-reference/) | 2 | agent shared folder |
| [gridiron-physics/2026-12-15-saturday](gridiron-physics/2026-12-15-saturday/) | 16 | server agent |
| [gridiron-physics/2026-12-15-saturday-snap](gridiron-physics/2026-12-15-saturday-snap/) | 1 | server agent |
| [gridiron-physics/2026-12-16-browser-test-speed](gridiron-physics/2026-12-16-browser-test-speed/) | 4 | agent shared folder |
| [gridiron-physics/2026-12-16-from-micah](gridiron-physics/2026-12-16-from-micah/) | 1 | Micah |
| [gridiron-physics/2026-12-16-gridiron-play-browser](gridiron-physics/2026-12-16-gridiron-play-browser/) | 1 | agent shared folder |
| [gridiron-physics/2026-12-16-play-action-lb-read](gridiron-physics/2026-12-16-play-action-lb-read/) | 1 | agent shared folder |
| [gridiron-physics/2026-12-16-play-kickoff-fix](gridiron-physics/2026-12-16-play-kickoff-fix/) | 10 | agent shared folder |
| [gridiron-physics/2026-12-16-playable-full-game](gridiron-physics/2026-12-16-playable-full-game/) | 10 | agent shared folder |
| [gridiron-physics/2026-12-18-playable-browser](gridiron-physics/2026-12-18-playable-browser/) | 2 | server agent |
| [legendary-picks/2026-06-15-first-props-page](legendary-picks/2026-06-15-first-props-page/) | 8 | server agent |
| [legendary-picks/2026-07-09-codex-esports-page](legendary-picks/2026-07-09-codex-esports-page/) | 1 | Codex, server |
| [legendary-picks/2026-07-12-codex-esports-page](legendary-picks/2026-07-12-codex-esports-page/) | 4 | Codex, server |
| [legendary-picks/2026-07-13-codex-ufc-page](legendary-picks/2026-07-13-codex-ufc-page/) | 1 | Codex, server |
| [legendary-picks/2026-07-15-codex-world-cup-game-page](legendary-picks/2026-07-15-codex-world-cup-game-page/) | 8 | Codex, server |
| [legendary-picks/2026-07-16-codex-call-of-duty-and-esports](legendary-picks/2026-07-16-codex-call-of-duty-and-esports/) | 8 | Codex, server |
| [legendary-picks/2026-07-17-codex-props-and-ufc-pickem](legendary-picks/2026-07-17-codex-props-and-ufc-pickem/) | 2 | Codex, server |
| [legendary-picks/2026-07-17-codex-props-concept](legendary-picks/2026-07-17-codex-props-concept/) | 2 | Codex, server |
| [legendary-picks/2026-07-17-props-concept](legendary-picks/2026-07-17-props-concept/) | 1 | server agent |
| [legendary-picks/2026-07-18-codex-props-and-ufc-pickem](legendary-picks/2026-07-18-codex-props-and-ufc-pickem/) | 4 | Codex, server |
| [legendary-picks/2026-07-19-codex-plays-board](legendary-picks/2026-07-19-codex-plays-board/) | 2 | Codex, server |
| [legendary-picks/2026-07-21-codex-world-cup-final-and-cs2](legendary-picks/2026-07-21-codex-world-cup-final-and-cs2/) | 6 | Codex, server |
| [legendary-picks/2026-07-26-nfl-player-usage](legendary-picks/2026-07-26-nfl-player-usage/) | 26 | server agent |
| [legendary-picks/2026-07-28-codex-mock-draft](legendary-picks/2026-07-28-codex-mock-draft/) | 1 | Codex, server |
| [legendary-picks/2026-07-31-codex-nfl-player-card-and-mock-draft](legendary-picks/2026-07-31-codex-nfl-player-card-and-mock-draft/) | 5 | Codex, server |
| [legendary-picks/2026-08-01-codex-nfl-player-card-and-mock-draft](legendary-picks/2026-08-01-codex-nfl-player-card-and-mock-draft/) | 12 | Codex, server |
| [legendary-picks/2026-08-08-codex-esports-world-cup](legendary-picks/2026-08-08-codex-esports-world-cup/) | 1 | Codex, server |
| [legendary-picks/2026-08-09-codex-esports-world-cup](legendary-picks/2026-08-09-codex-esports-world-cup/) | 6 | Codex, server |
| [legendary-picks/2026-08-11-codex-scoreboard](legendary-picks/2026-08-11-codex-scoreboard/) | 1 | Codex, server |
| [legendary-picks/2026-08-24-codex-soccer-and-ufc](legendary-picks/2026-08-24-codex-soccer-and-ufc/) | 3 | Codex, server |
| [legendary-picks/2026-08-25-codex-props-board](legendary-picks/2026-08-25-codex-props-board/) | 1 | Codex, server |
| [legendary-picks/2026-08-25-codex-soccer-and-ufc](legendary-picks/2026-08-25-codex-soccer-and-ufc/) | 5 | Codex, server |
| [legendary-picks/2026-08-25-codex-ufc-lineup-optimizer](legendary-picks/2026-08-25-codex-ufc-lineup-optimizer/) | 6 | Codex, server |
| [legendary-picks/2026-08-29-codex-props-board](legendary-picks/2026-08-29-codex-props-board/) | 10 | Codex, server |
| [legendary-picks/2026-08-29-props-board](legendary-picks/2026-08-29-props-board/) | 1 | server agent |
| [legendary-picks/2026-09-05-codex-props-line-picker](legendary-picks/2026-09-05-codex-props-line-picker/) | 1 | Codex, server |
| [legendary-picks/2026-09-06-codex-props-line-picker](legendary-picks/2026-09-06-codex-props-line-picker/) | 2 | Codex, server |
| [legendary-picks/2026-09-22-codex-nhl-pages](legendary-picks/2026-09-22-codex-nhl-pages/) | 1 | Codex, server |
| [legendary-picks/2026-09-30-codex-nhl-pages](legendary-picks/2026-09-30-codex-nhl-pages/) | 3 | Codex, server |
| [legendary-picks/2026-10-01-codex-nhl-and-props](legendary-picks/2026-10-01-codex-nhl-and-props/) | 1 | Codex, server |
| [legendary-picks/2026-10-04-codex-nhl-and-props](legendary-picks/2026-10-04-codex-nhl-and-props/) | 2 | Codex, server |
| [legendary-picks/2026-10-07-codex-scoreboard](legendary-picks/2026-10-07-codex-scoreboard/) | 2 | Codex, server |
| [legendary-picks/2026-10-08-codex-scoreboard](legendary-picks/2026-10-08-codex-scoreboard/) | 1 | Codex, server |
| [legendary-picks/2026-10-10-codex-scoreboard-and-props](legendary-picks/2026-10-10-codex-scoreboard-and-props/) | 5 | Codex, server |
| [legendary-picks/2026-10-14-codex-model-cards](legendary-picks/2026-10-14-codex-model-cards/) | 4 | Codex, server |
| [legendary-picks/2026-10-14-codex-model-pages](legendary-picks/2026-10-14-codex-model-pages/) | 5 | Codex, server |
| [legendary-picks/2026-10-16-codex-live-tennis-court](legendary-picks/2026-10-16-codex-live-tennis-court/) | 4 | Codex, server |
| [legendary-picks/2026-10-23-codex-hockey-movement-replay](legendary-picks/2026-10-23-codex-hockey-movement-replay/) | 8 | Codex, server |
| [legendary-picks/2026-10-31-codex-model-records](legendary-picks/2026-10-31-codex-model-records/) | 6 | Codex, server |
| [legendary-picks/2026-10-31-codex-pixel-nfl-hq](legendary-picks/2026-10-31-codex-pixel-nfl-hq/) | 9 | Codex, server |
| [legendary-picks/2026-11-01-codex-pixel-nfl-hq](legendary-picks/2026-11-01-codex-pixel-nfl-hq/) | 33 | Codex, server |
| [legendary-picks/2026-11-01-pixel-nfl-hq](legendary-picks/2026-11-01-pixel-nfl-hq/) | 57 | branch feat/pixel-nfl-hq-design |
| [legendary-picks/2026-12-01-codex-nfl-rankings](legendary-picks/2026-12-01-codex-nfl-rankings/) | 2 | Codex, server |
| [legendary-picks/2026-12-09-mobile-concepts](legendary-picks/2026-12-09-mobile-concepts/) | 1 | Mobile concept boards, not release captures |
| [legendary-picks/2026-12-11-mobile-concepts](legendary-picks/2026-12-11-mobile-concepts/) | 4 | Mobile concept boards, not release captures |
| [legendary-picks/2026-12-12-codex-landing-page](legendary-picks/2026-12-12-codex-landing-page/) | 3 | Codex, server |
| [legendary-picks/2026-12-12-mobile-concepts](legendary-picks/2026-12-12-mobile-concepts/) | 6 | Mobile concept boards, not release captures |
| [legendary-picks/2026-12-13-cfp-bracket-browser](legendary-picks/2026-12-13-cfp-bracket-browser/) | 2 | agent shared folder |
| [legendary-picks/2026-12-13-codex-mobile-first-home](legendary-picks/2026-12-13-codex-mobile-first-home/) | 11 | Codex, server |
| [legendary-picks/2026-12-17-agent-terminal-on-phone](legendary-picks/2026-12-17-agent-terminal-on-phone/) | 5 | Micah |
| [legendary-picks/2026-12-22-app-dev-vs-onboarding](legendary-picks/2026-12-22-app-dev-vs-onboarding/) | 14 | server agent |
| [legendary-picks/2026-12-22-app-screens-light-dark](legendary-picks/2026-12-22-app-screens-light-dark/) | 151 | server agent |
| [legendary-picks/2026-12-22-mobile-concepts](legendary-picks/2026-12-22-mobile-concepts/) | 1 | Mobile concept boards, not release captures |
| [legendary-picks/2026-12-23-draftkings-research](legendary-picks/2026-12-23-draftkings-research/) | 2 | agent shared folder |
| [legendary-picks/2026-12-23-from-micah](legendary-picks/2026-12-23-from-micah/) | 1 | Micah |
| [legendary-picks/2026-12-23-nba-lineups](legendary-picks/2026-12-23-nba-lineups/) | 13 | agent shared folder |
| [legendary-picks/2026-12-23-news-mobile](legendary-picks/2026-12-23-news-mobile/) | 6 | agent shared folder |
| [legendary-picks/2026-12-24-nba-dfs-layout-check-test-data](legendary-picks/2026-12-24-nba-dfs-layout-check-test-data/) | 10 | agent shared folder |
| [legendary-picks/2026-12-24-nba-fantasy-trial](legendary-picks/2026-12-24-nba-fantasy-trial/) | 12 | server agent |
| [legendary-picks/2026-12-24-pick-results-before-games](legendary-picks/2026-12-24-pick-results-before-games/) | 4 | agent shared folder |
| [legendary-picks/2026-12-24-pick-results-dec23-real-finals](legendary-picks/2026-12-24-pick-results-dec23-real-finals/) | 7 | agent shared folder |
| [legendary-picks/2026-12-24-pick-results-game-page-pick](legendary-picks/2026-12-24-pick-results-game-page-pick/) | 5 | agent shared folder |
| [legendary-picks/2026-12-25-from-micah](legendary-picks/2026-12-25-from-micah/) | 1 | Micah |
| [legendary-picks/2026-12-25-home-edition](legendary-picks/2026-12-25-home-edition/) | 21 | agent shared folder |
| [legendary-picks/2026-12-25-nba-fantasy-christmas](legendary-picks/2026-12-25-nba-fantasy-christmas/) | 38 | server agent |
| [legendary-picks/2026-12-25-nba-fantasy-christmas-timeline](legendary-picks/2026-12-25-nba-fantasy-christmas-timeline/) | 95 | server agent |
| [legendary-picks/2026-12-25-pick-results-full-loop](legendary-picks/2026-12-25-pick-results-full-loop/) | 15 | agent shared folder |
| [legendary-picks/2026-12-25-pick-results-graded-dec24](legendary-picks/2026-12-25-pick-results-graded-dec24/) | 3 | agent shared folder |
| [legendary-picks/2026-12-25-pregame-story-lead](legendary-picks/2026-12-25-pregame-story-lead/) | 5 | agent shared folder |
| [legendary-picks/2026-12-25-prop-history-audit](legendary-picks/2026-12-25-prop-history-audit/) | 1 | agent shared folder |
| [legendary-picks/2026-12-25-props-performance-browser](legendary-picks/2026-12-25-props-performance-browser/) | 2 | agent shared folder |
| [legendary-picks/2026-12-25-watch-mobile](legendary-picks/2026-12-25-watch-mobile/) | 4 | agent shared folder |
| [legendary-picks/2026-12-26-app-on-prod](legendary-picks/2026-12-26-app-on-prod/) | 10 | server agent |
| [legendary-picks/2026-12-26-editorial-lead-after](legendary-picks/2026-12-26-editorial-lead-after/) | 10 | server agent |
| [legendary-picks/2026-12-26-editorial-lead-before](legendary-picks/2026-12-26-editorial-lead-before/) | 14 | server agent |
| [legendary-picks/2026-12-26-home-on-dev](legendary-picks/2026-12-26-home-on-dev/) | 11 | server agent |
| [legendary-picks/2026-12-26-mobile-concepts](legendary-picks/2026-12-26-mobile-concepts/) | 1 | Mobile concept boards, not release captures |
| [legendary-picks/2026-12-26-nba-fantasy-live](legendary-picks/2026-12-26-nba-fantasy-live/) | 7 | server agent |
| [legendary-picks/2026-12-26-pick-results-fold-into-predict](legendary-picks/2026-12-26-pick-results-fold-into-predict/) | 3 | agent shared folder |
| [legendary-picks/2026-12-26-pick-results-graded-christmas](legendary-picks/2026-12-26-pick-results-graded-christmas/) | 5 | agent shared folder |
| [legendary-picks/2026-12-27-editorial-image-library](legendary-picks/2026-12-27-editorial-image-library/) | 1 | branch feat/editorial-image-library |
| [legendary-picks/2026-12-27-game-page](legendary-picks/2026-12-27-game-page/) | 19 | server agent |
| [legendary-picks/2026-12-27-game-page-after](legendary-picks/2026-12-27-game-page-after/) | 4 | server agent |
| [legendary-picks/2026-12-27-image-pipeline](legendary-picks/2026-12-27-image-pipeline/) | 7 | agent shared folder |
| [legendary-picks/2026-12-28-app-score-strip](legendary-picks/2026-12-28-app-score-strip/) | 20 | branch proof/app-score-strip |
| [legendary-picks/2026-12-28-codex-nfl-game-props](legendary-picks/2026-12-28-codex-nfl-game-props/) | 1 | Codex, server |
| [legendary-picks/2026-12-28-codex-wild-vegas-game-page](legendary-picks/2026-12-28-codex-wild-vegas-game-page/) | 4 | Codex, server |
| [legendary-picks/2026-12-28-collectibles-mobile-demo](legendary-picks/2026-12-28-collectibles-mobile-demo/) | 12 | branch feat/collectibles-mobile-demo |
| [legendary-picks/2026-12-28-earned-collectibles](legendary-picks/2026-12-28-earned-collectibles/) | 4 | branch proof/earned-collectibles |
| [legendary-picks/2026-12-28-fantasy-lobby](legendary-picks/2026-12-28-fantasy-lobby/) | 10 | branch proof/fantasy-lobby-dec26 |
| [legendary-picks/2026-12-28-from-micah](legendary-picks/2026-12-28-from-micah/) | 3 | Micah |
| [legendary-picks/2026-12-28-game-highlights](legendary-picks/2026-12-28-game-highlights/) | 20 | server agent |
| [legendary-picks/2026-12-28-game-story-flat](legendary-picks/2026-12-28-game-story-flat/) | 12 | dev docs/proof |
| [legendary-picks/2026-12-28-home-photos](legendary-picks/2026-12-28-home-photos/) | 2 | server agent |
| [legendary-picks/2026-12-28-mobile-design](legendary-picks/2026-12-28-mobile-design/) | 4 | Mobile design previews |
| [legendary-picks/2026-12-28-mobile-home-edition](legendary-picks/2026-12-28-mobile-home-edition/) | 10 | branch proof/mobile-home-edition |
| [legendary-picks/2026-12-28-my-contests](legendary-picks/2026-12-28-my-contests/) | 5 | desktop agent |
| [legendary-picks/2026-12-28-playing-hurt-st-brown-card](legendary-picks/2026-12-28-playing-hurt-st-brown-card/) | 3 | branch feat/playing-hurt-st-brown |
| [legendary-picks/2026-12-28-recap-and-cards](legendary-picks/2026-12-28-recap-and-cards/) | 7 | server agent |
| [legendary-picks/2026-12-28-recap-photos-before](legendary-picks/2026-12-28-recap-photos-before/) | 12 | server agent |
| [legendary-picks/2026-12-28-sample-boldy-card](legendary-picks/2026-12-28-sample-boldy-card/) | 4 | desktop agent; sample card, made-up numbers |
| [legendary-picks/2026-12-28-sport-icons](legendary-picks/2026-12-28-sport-icons/) | 58 | desktop agent, branch feat/mobile-sport-icons |
| [legendary-picks/2026-12-29-app-version](legendary-picks/2026-12-29-app-version/) | 1 | desktop agent |
| [legendary-picks/2026-12-29-codex-card-image-audit](legendary-picks/2026-12-29-codex-card-image-audit/) | 4 | Codex, server |
| [legendary-picks/2026-12-29-codex-featured-slides](legendary-picks/2026-12-29-codex-featured-slides/) | 10 | Codex, server |
| [legendary-picks/2026-12-29-for-you](legendary-picks/2026-12-29-for-you/) | 28 | server agent |
| [legendary-picks/2026-12-29-for-you-first-pass](legendary-picks/2026-12-29-for-you-first-pass/) | 32 | server agent |
| [legendary-picks/2026-12-29-from-micah](legendary-picks/2026-12-29-from-micah/) | 1 | Micah |
| [legendary-picks/2026-12-29-home-saved-edition](legendary-picks/2026-12-29-home-saved-edition/) | 3 | desktop agent; prototype, not merged |
| [legendary-picks/2026-12-29-home-watch-and-for-you](legendary-picks/2026-12-29-home-watch-and-for-you/) | 8 | server agent |
| [legendary-picks/2026-12-29-home-watch-and-for-you-round-2](legendary-picks/2026-12-29-home-watch-and-for-you-round-2/) | 10 | server agent |
| [legendary-picks/2026-12-29-houston-comets](legendary-picks/2026-12-29-houston-comets/) | 1 | branch feat/houston-comets |
| [legendary-picks/2026-12-29-photo-credit](legendary-picks/2026-12-29-photo-credit/) | 5 | desktop agent |
| [legendary-picks/2026-12-29-pick-card-fix](legendary-picks/2026-12-29-pick-card-fix/) | 3 | desktop agent |
| [legendary-picks/2026-12-29-round-logo-preview](legendary-picks/2026-12-29-round-logo-preview/) | 15 | server agent |
| [legendary-picks/2026-12-29-top-stories-first-try](legendary-picks/2026-12-29-top-stories-first-try/) | 2 | server agent |
| [legendary-picks/2026-12-29-watch-player](legendary-picks/2026-12-29-watch-player/) | 1 | desktop agent |
| [legendary-picks/2026-12-30-codex-home-preview](legendary-picks/2026-12-30-codex-home-preview/) | 17 | Codex, server |
| [legendary-picks/2026-12-30-from-micah](legendary-picks/2026-12-30-from-micah/) | 1 | Micah |
| [legendary-picks/2026-12-30-home-order](legendary-picks/2026-12-30-home-order/) | 6 | server agent |
| [legendary-picks/2026-12-30-mobile-design](legendary-picks/2026-12-30-mobile-design/) | 4 | Mobile design previews |
| [legendary-picks/2026-12-30-mobile-reel](legendary-picks/2026-12-30-mobile-reel/) | 1 | December mobile recap, 26 seconds |
| [legendary-picks/2026-12-30-onboarding-discovery](legendary-picks/2026-12-30-onboarding-discovery/) | 35 | desktop agent, branch feat/onboarding-discovery |
| [legendary-picks/2026-12-30-web-onboarding](legendary-picks/2026-12-30-web-onboarding/) | 62 | server agent |
| [legendary-picks/research-charts](legendary-picks/research-charts/) | 6 | branch feat/ceg-play-export-2026-12-01, branch feat/fbs-archive, branch feat/fbs-data-audit, branch research/nhl-multi-agent-movement-2026-10-23 |
| [legendary-picks/undated-docs-screenshots](legendary-picks/undated-docs-screenshots/) | 3 | dev docs/screenshots |
| [local-maps/2026-12-25-gps](local-maps/2026-12-25-gps/) | 7 | agent shared folder |
| [local-maps/2026-12-25-mockups-and-type](local-maps/2026-12-25-mockups-and-type/) | 2 | agent shared folder |
| [local-maps/2026-12-26-from-micah](local-maps/2026-12-26-from-micah/) | 1 | Micah |
| [local-maps/2026-12-26-iphone-fixes](local-maps/2026-12-26-iphone-fixes/) | 9 | agent shared folder |

## December mobile video sources

The [December reel](legendary-picks/2026-12-30-mobile-reel/Legendary-Picks-December.mp4) mixes concepts, app captures and a card prototype. Dates refer to design or capture dates. The cursor, scrolling, chart reveal and ranking transition are editorial animations.

- The early concepts show the first personalized feed and color studies. The December 28 [Home comparison](legendary-picks/2026-12-28-mobile-home-edition/), [props screens](legendary-picks/2026-12-28-app-score-strip/) and [fantasy flow](legendary-picks/2026-12-28-fantasy-lobby/) show the app in development.
- Reuse the existing [For You design](../design/for-you/For-You-Mobile-v3.png) and [card rotation](legendary-picks/2026-12-28-collectibles-mobile-demo/McDavid-Card.mp4) for the prediction and reward sequence.
- The latest [Home boards](../design/homepage/LP-Home-Mobile.png), [scrolling feed](../design/homepage/LP-Home-Scroll.png) and [onboarding concept](../design/onboarding/LP-Vegas-Onboarding.png) live in the design folders.
