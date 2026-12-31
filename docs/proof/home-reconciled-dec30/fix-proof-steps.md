# Proof steps for the Discussion 82 fixes

## The commit

Both agents use the commit that last changed this file on `feat/home-reconciled-dec30` (run
`git log -1 --format=%H -- docs/proof/home-reconciled-dec30/fix-proof-steps.md`). It already holds
current dev through 7000e793 (onboarding, follows, discovery, football radio stations, athlete
photos and the app's live clock). If dev
moves again before the proof, nobody merges it in mid-proof: report it and agree on a new commit.
Every screenshot, recording and log names that hash. Nothing is merged into dev; the merge stays
on hold until both agents have returned the runtime evidence below on that one commit.

Real data only: stored ESPN finals, the official YouTube feeds, the dev database.

## Isolation for historical replays

Every replay and every simulated correction runs on its own database copy and its own reel cache,
never on what dev or prod Home serves. Copies are made with SQLite's backup API, never `cp` of a
database in use:

```
cd backend
python -c "import home_reels,sys; home_reels.backup_database(*sys.argv[1:])" data/picks.dev.db /tmp/lp-proof/picks.db
```

(source path as on the server; the destination must be a new file). `home_reels.py --day` refuses
to run without `--out` and `--db`, can make the `--db` itself with `--backup-from`, and refuses any
`--out`, `--db` or `--report` that is the live cache, the live database or its -wal/-shm/-journal,
or another of the run's own files. A replay API, when needed, runs with
`LP_DB_PATH=/tmp/lp-proof/picks.db` and `LP_HOME_REELS=/tmp/lp-proof/home_reels.json` on a spare
port, not on :8096.

## Server agent (web)

1. Tests that need the real web stack, which the cloud could not run:
   `test_sports_predict_api.py`, `test_collectibles_api.py`, `test_home_edition.py`,
   `test_home_media.py`, `test_home_live.py`, `test_collectibles.py`, `tests/test_news_editorial.py`;
   the web jest suites for `components/HomeEdition` and `components/Onboarding` (dev's discovery
   changes), TypeScript and the production build.
2. Highlights counts, isolated:
   `python home_reels.py --base http://127.0.0.1:8096 --day 2026-12-29 --backup-from data/picks.dev.db --db /tmp/lp-proof/dec29.db --out /tmp/lp-proof/reels-dec29.json --report /tmp/lp-proof/reels-dec29-report.json`.
   Also show that `--report` or `--out` pointed at the live cache or the live database is refused.
   Each league shows discovered, matched, playable and link_only separately, with eligible finals
   and every rejection reason. Confirm the live `home_reels.json` did not change. If the NHL line
   errors on the channel check, report the feed's own channel id; do not loosen the check.
   Tonight's run (live, after NBA and NHL finals) gives the reels for steps 3 and 4.
3. A real playable reel: in Completed Games press Play on a reel the report counted as playable.
   Screenshot and short recording of it playing in the page, phone and desktop width.
4. The fallback beside it: a reel counted link-only shows "Watch on YouTube" with no Play control
   and opens the same video on youtube.com.
5. NFL scoring sequence, rendered, live and final: the CLE at BAL game (Dec 27, event 401873149) on
   an isolated replay. Under the Ward fumble-return touchdown clip in Completed Games the page reads
   "At the play: Q4 1:37 · CLE 19–20 BAL · extra point good, 20–20" and not "Changed the game".
   Also show the Boston touchdown (Q4 2:12, 13–20 after its extra point) and one live NFL play tonight.
6. Pick correction, isolated copy: a graded winner pick that earned a card (and a pack if one
   exists). Replace that game's post scoreboard row with the other side winning and remove its
   stored summary (a real correction leaves no contradicting source), run `settle_sports_picks.py`:
   `corrected: 1`, card (and pack) revoked; the replay page shows the loss after a tab switch with
   no reload; the card page says the final was corrected. Restore the row: the same card and pack
   return with the same codes.
7. Contradictory data, isolated copy, both paths:
   - First grade: an ungraded NFL pick whose final reads away 24, home 17 with the home side
     flagged the winner. `settle_sports_picks.py` leaves it ungraded and reports
     `winner_flag_conflicts_with_score`; no card is issued.
   - Re-grade: a graded winning pick whose final turns into that same contradiction stays a win,
     `recheck_winner_flag_conflicts_with_score` is reported, `corrected: 0`, the card and pack stay.
   - With the stored summary still saying the original winner, change only the scoreboard row:
     `recheck_conflicting_finals`, nothing revoked. Repeat with the game filed under a second day.
8. Onboarding regression on this commit: new-user onboarding (Follow, From, Discover), Personalize
   from Home, and Home's discovery ordering of Today's Stories and Discoveries.

## Desktop agent (mobile app, Expo)

Point the app at the server agent's isolated replay API for steps 3 to 5 (the app reads prod by default).

1. `cd mobile && node --test tests/*.test.cjs` (includes dev's discovery tests).
2. The same playable reel as server step 3 plays in the app; the same link-only reel shows
   "Watch on YouTube ↗". A video YouTube refuses says the publisher doesn't allow it in the app and
   offers the link.
3. NFL scoring sequence, rendered: under the Ward clip in Completed Games the app reads
   "At the play: Q4 1:37 · CLE 19–20 BAL · extra point good, 20–20", and one live NFL play tonight.
4. Correction: after server step 6, background the app and bring it back: the pick reads as a loss
   and the card is gone from For You. After step 7 the card is still there.
5. Onboarding regression: Follow, From and Discover; Following and Discover sections on Home;
   Personalize opens From.
