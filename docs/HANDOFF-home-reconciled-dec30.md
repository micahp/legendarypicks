# Home verification before merge

Review branch `feat/home-reconciled-dec30` against current `dev`. Leave both source branches intact. Do not merge, deploy, restart services, install timers or write production data during this check. Report blocked checks explicitly.

The integration uses the web feed and dynamic news from `df6dee17` and `1026de8`, plus the native feed and league-aware editorial query from `5810496` and `dae6084`. It resolves overlapping web changes by keeping a single web feed and sharing the app's place directory. It excludes unrelated photo backfill history. Web uses /api/news/top, native uses /api/news/editorial?leagues=… and filters by interests. Compare both selections. Web preferences are local to that browser. Native uses onboarding.

Read [the Home spec](specifications/HOMEPAGE-LIVE-UPCOMING-PAST.md), [community brief](specifications/HOME-FOR-YOU-COMMUNITY.md), [mobile panels](design/homepage/LP-Home-Mobile.png) and [scroll](design/homepage/LP-Home-Scroll.png). The new spec takes precedence over the December 29 order.

## 1. Pin the candidate

Use the managed checkout only to fetch and create a fresh worktree. Follow AGENTS.md and CLAUDE.md. Check memory, free disk and inodes before running jobs. Use a unique directory and keep the live checkout untouched.

```bash
set -eu
cd /root/legendarypicks
uptime
free -h
df -h .
df -i .
git fetch origin dev feat/home-reconciled-dec30
sha=$(git rev-parse origin/feat/home-reconciled-dec30)
echo "$sha"
git diff --check "origin/dev...$sha"
git diff --stat "origin/dev...$sha"
git merge-tree --write-tree origin/dev "$sha" >/dev/null
work=/root/lp-home-check-$(git rev-parse --short "$sha")
git worktree add --detach "$work" "$sha"
cd "$work"
test -e node_modules || ln -s /root/legendarypicks/node_modules node_modules
bin=/root/legendarypicks/node_modules/.bin
out=$(mktemp -d /tmp/lp-home.XXXXXXXX)
echo "$out"
```

If dev advanced, inspect affected paths and rerun on the prospective merge in isolation. Never reset the managed checkout. Use the standard CI runner for an isolated build if the managed host lacks headroom.

## 2. Regression checks

```bash
cd "$work"
"$bin/jest" --runInBand --modulePathIgnorePatterns='<rootDir>/.next/' components/HomeEdition components/Game/NhlGoals lib/nhlGoals
"$bin/tsc" --noEmit --incremental false
node --test mobile/tests/*.test.cjs
(
  cd backend
  lp-python --version
  lp-python -m pytest -q test_home_media.py test_home_live.py test_nfl_highlights.py test_nhl_highlights.py tests/test_top_stories.py tests/test_news_editorial.py
)
NEXT_TELEMETRY_DISABLED=1 "$bin/next" build
```

Confirm the pinned Python runtime, locks and test isolation before pytest. Use a disposable database if a suite needs one. Test a production-mode build with the default NHL setting first. When the target is cleared for NHL embeds, also build with `NEXT_PUBLIC_LP_NHL_EMBEDS=1` set at build and runtime. The flag controls the web day feed and the game-detail player. Leave it unset on uncleared deployments. The official YouTube path works independently.

## 3. Real data and publisher checks

Use the normal isolated preview environment for **this SHA**, with a safe database snapshot and the corresponding API proxy. Record frontend, backend and compiled mobile API bases. The existing dev server and installed app may be running other code. Do not treat their responses as evidence for this SHA. Use the isolated backend's actual URL in LP_HOME_BASE. Set LP_HOME_REELS to the same absolute temporary path in both that backend and the collector before the backend reads it. Keep a captured baseline before collection.

```bash
export LP_HOME_REELS="$out/home_reels.json"
: "${LP_HOME_BASE:?set the isolated backend origin without /api}"
curl -fsS "$LP_HOME_BASE/api/home/edition" >"$out/edition.json"
curl -fsS "$LP_HOME_BASE/api/home/live" >"$out/before.json"
curl -fsS "$LP_HOME_BASE/api/news/top" >"$out/top.json"
curl -fsS "$LP_HOME_BASE/api/news/editorial?leagues=nfl,nba,nhl,ncaaf" >"$out/editorial.json"
(cd "$work/backend" && lp-python home_reels.py --base "$LP_HOME_BASE")
sleep 31
curl -fsS "$LP_HOME_BASE/api/home/live" >"$out/after.json"
jq '.clips[] | [.league,.game_id,.provider,.kind,.duration,.playback.kind,.play_score,.source_url]' "$out/after.json"
```

- Compare matched games to actual official NBA and NHL uploads. The auxiliary collector uses recent official uploads, both team names, exact Eastern game date and an oEmbed check. Validate publisher, date, poster, duration, game ID and actual content. Reject wrong games, duplicate matches and private or blocked videos. A missing upload, older upload outside the feed, parsing failure or absent eligible match is a coverage gap. A zero count does not prove playback. Try a saved recent real slate on the isolated preview if the current day lacks finals. Report matched / eligible finals by league.
- Verify a basketball final with a playable game reel ahead of individual plays, preferring 60–120 seconds when duration is supplied. Check that a link-only ESPN clip remains a labeled external link. Test arrival after the final, expired snapshot, absent video, unavailable media and delayed written recap. Confirm no duplicate final in the strip. No embedded video requests before Play.
- Prove actual inline playback with two increasing timestamps and changing footage on phone and desktop. Exercise retry, source link, one active audio source, refresh during playback, paused autoplay and navigation. In the default build an NHL publisher link alone is not proof. In the cleared build confirm /api/nhl-goals and actual Brightcove playback. Confirm Watch all stays hidden during live/upcoming or incomplete slates. After a complete slate, run three eligible clips across two games through automatic advance, Previous, Next, Stop and end. An individual game reel need not wait for the slate to finish.
- For an NFL game compare the NFL catalog playId with the full ESPN play ID, game and immediately preceding score in an already collected summary. Verify a fourth-quarter tie, one-possession score, turnover and separate conversion. Confirm the same score and clock in /api/home/live and For You. Test an absent or ambiguous match. It must stay unknown. Compare cold and warm summary reads and ESPN spend counters, with zero additional ESPN fetches for highlights. Local context relies on an existing game-detail worker cache, an enabled shared cache or a stored final. Report actual match rates and missing context. Check NHL goal chronology too.
- For news, save as-of time, source URLs, eligible articles, cluster and rank reasons, selected stories, duplicate counts and omissions versus the current editorial baseline. Replay the Dec 29 Anthony Davis and CFP window if retained. Test thin, empty, delayed and failed news. No story names should be pinned. Scores and props must remain usable.

## 4. UI and transitions

1. Capture 320, 390, 430 and 1360 px light and dark views. Check visual and keyboard order, fixed navigation, tap targets, no page overflow, rounded chips, 10px section breaks and unchanged prop controls and Last 5/10/20. Try mixed, live-only, upcoming-only, finals-only and empty slates.
2. Test guest, Free and Pro. Use disposable accounts or fixtures for picks. Advance pregame → live → final without remounting. Freeze lines at start. Verify pending, delayed win, loss, void, cards and a corrected score against the API. Never infer settlement from the scoreboard. Simulate an outage, older payload, postponed game, overtime and midnight rollover.
3. In Personalize save Texas, Alief and UT Austin. Verify persistence and that local and alumni filters find relevant games beyond the initial visible limit. Confirm All, league-only, no favorites and no matches. Check game Community, box score, history, pick submission and return navigation.
4. Test actual iOS and Android builds against the isolated backend. Repeat the order, news, filter, settled pick, player, background/foreground and navigation checks. Verify a second reel replaces the first, leaving Home stops it, and external links remain accessible. Native uses its existing Watch player. The web Watch all queue is separate.
5. Record request counts before and after, cache behavior, page errors and response times. Verify one scoreboard poll per visible interval, no per-card video fan-out, and no stale claims from earlier screenshots.

## 5. Decision

Return SHA, test totals, screenshots, playback recordings or exact provider errors, coverage counts, news audit, request deltas and all unverified checks. Keep the merge on hold for failed or blocked acceptance checks. A test fixture is not publisher playback evidence.

The collector is separate from the API. The optional service and timer under ops/systemd are uninstalled templates. For a later approved rollout, point the unit at the proper checkout, set LP_HOME_BASE and LP_HOME_REELS in /etc/legendarypicks/home-reels.env and share that snapshot path with the matching API process. Keep environments separate. Check visibility of the file under the service account and confirm periodic updates. Rollback removes the new schedule and disables optional embeds, preserving external links.
