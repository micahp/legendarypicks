# Proof steps for the Discussion 82 fixes

Both agents check out the same commit of `feat/home-reconciled-dec30` (the commit that adds this
file, or a later one if both agree on it) and report its hash with every screenshot. Real data
only: live or stored ESPN finals, the official YouTube feeds, the dev database. Nothing is merged
into dev; the merge stays on hold until both agents have shown everything below on that one commit.

## Server agent (web, dev site :3096 / API :8096)

1. Deploy the commit to dev and run the backend tests that need the real web stack, which the
   cloud could not run: `test_sports_predict_api.py`, `test_collectibles_api.py`,
   `test_home_edition.py`, plus `test_home_media.py`, `test_home_live.py`, `test_collectibles.py`.
   Run the web jest suite for `components/HomeEdition` (includes the new correction render test).
2. Highlights counts. Run the collector twice and keep both JSON reports:
   - `python home_reels.py --base http://127.0.0.1:8096 --day 2026-12-29 --report /tmp/reels-dec29.json`
   - tonight, after NBA and NHL finals: `python home_reels.py --base http://127.0.0.1:8096 --report /tmp/reels-tonight.json`
   Each league line must show discovered, matched, playable and link_only separately, with
   eligible finals and every rejection reason. If the NHL line errors on the channel check, the
   pinned NHL channel id is wrong: report the feed's own channel id, do not loosen the check.
3. A real playable reel: on the dev homepage, Completed Games, press Play on one reel the report
   counted as playable. Screenshot and short recording of it playing in the page.
4. The fallback: screenshot one reel the report counted as link-only. It must show "Watch on
   YouTube" with no Play control, and the link must open the same video on youtube.com.
5. NFL score: screenshot the CLE at BAL (Dec 27, event 401873149) Ward fumble-return touchdown
   clip, or the API row for it. The play reads Q4 1:37, CLE 19–20 BAL, then "extra point good,
   20–20", and it does not say "Changed the game".
6. Pick correction, on a copy of the dev database (never prod): take a graded winner pick that
   earned a called-it card (and, if one exists, a game pack). Insert a newer post snapshot for that
   game with the other side winning, run `settle_sports_picks.py`, and show:
   - its output: `corrected: 1` and `reward_corrections` revoking the card (and the pack);
   - the homepage for that device showing the pick as a loss without a reload (switch tabs and back);
   - the card page saying the card was voided because the final was corrected; the pack gone from
     the collection.
   Then insert a snapshot restoring the original winner, run it again, and show the same card and
   pack back with the same codes.

## Desktop agent (mobile app, Expo)

Point the app at the dev API for this check (the app reads prod by default) and use the same commit.

1. `cd mobile && node --test tests/*.test.cjs`.
2. Home, Completed Games: the same playable reel as the server agent's step 3 plays in the app;
   screenshot or recording.
3. The same link-only reel shows "Watch on YouTube ↗" and opens YouTube. If a video refuses
   playback in the app, the card says the publisher doesn't allow it in the app and offers the link.
4. With the server agent's corrected copy of the database: open Home, background the app, bring it
   back, and show the pick now reads as a loss and the called-it card is gone from For You.
5. Onboarding from dev still works on this branch: the From step from Personalize, Following and
   Discover sections on Home.
