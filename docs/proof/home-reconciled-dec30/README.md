# Home review · December 30, 2026

**Hold for review.** Tested [a12a90b4](https://github.com/micahp/legendarypicks/commit/a12a90b4ec833fb6054eb3a3d6e0ff85013a3ad1) against dev at 02356c93. The web screenshots use Chromium and a frozen December 30 slate with two live games, eleven upcoming and one final.

<img src="opening.png" width="340" alt="Mobile Home with live scores and featured prop">

## Full page screenshots

| Width | Dark | Light |
|---|---|---|
| 320 | [Dark](320dark.png) | [Light](320light.png) |
| 390 | [Dark](390dark.png) | [Light](390light.png) |
| 430 | [Dark](430dark.png) | [Light](430light.png) |
| 1360 | [Dark](1360dark.png) | [Light](1360light.png) |

[Personalization](places.png) · [Alumni filter](alumni.png) · [Bottom navigation](bottom.png)

All eight captures fit the viewport. Each had five 10px section breaks. Vertical margins measured 20px against the requested 16px. Personalize measured 24px high. The alumni filter returned Washington–Toronto without explaining the connection. Swipe advanced the carousel. Last 5, 10 and 20 showed 0/5, 4/10 and 12/20.

## Playback and coverage

The December 30 slate had no NBA or NHL finals. The December 29 replay had external clips on all 9 NBA and 11 NHL finals. The official collector found **0/9 NBA and 0/11 NHL reels**. Both feeds omitted UC at the channel root but included it on the entries. NHL channel discovery also failed intermittently. Stored NHL finals lacked team names and exact start times.

For a separate player test, normalizing the feed root in memory yielded two NBA matches with poster URLs and no duration. Both passed oEmbed. Both returned YouTube error 150 on Play and Retry. No advancing video or changing footage was observed. No iframe API requests occurred before Play.

| Diagnostic replay | Poster | Phone fallback | Desktop fallback |
|---|---|---|---|
| Rockets–Lakers | [Before](provider390-before.png) | [390](provider390-1.png) | [1360](provider1360-1.png) |
| Heat–Mavericks | [Before](heat390-before.png) | [390](heat390-1.png) | [1360](heat1360-1.png) |

[Provider events](playback.json). A simulated three-clip queue across two games advanced, stepped backward and forward, stopped and ended. Actual audio and uninterrupted playback remain unverified.

## Other findings

- A disposable guest pick moved from pending to win. After a simulated correction to loss it still showed win until reload. Void displayed on reload.
- December 27 NFL replay matched 187/220 clips to stored play context across nine games. All 187 with IDs matched the preceding score, period and clock. The other 33 lacked IDs. Of 29 touchdown records, 26 included seven points. [For You replay](nfl-replay.png) shows a 20–19 headline beside a 20–20 score at 1:37 in the fourth quarter. The game state was simulated using real archived clips. NHL matched 23/31 clips to stored play context on December 27.
- At 17:09 Central on December 30, 1,211 eligible articles yielded 29 clusters and two selections, Fiesta Bowl and Atlanta United. Anthony Davis placed fifth below threshold. A December 29 replay at 22:00 Central ranked Anthony Davis and the CFP first and second. The four-league editorial endpoint shared no selected cluster members with web. Native rendering remains unverified.
- A visible 64-second session added one scoreboard poll and one live-options request to 11 initial API responses. No per-card video requests. One editorial image returned 404 and live NHL options returned 503 in the isolated preview. Box score and player history lacked complete data.

## Tests and open checks

102 web tests, 47 backend tests and 205 mobile logic tests passed. TypeScript and the default production build passed. The first Jest invocation ran beyond its intended scope. Four other suites showed failures before that run was stopped. No full-suite pass was established.

Still open are iOS and Android device checks, the cleared NHL embed build and Brightcove playback, signed-in Free and Pro sessions, scorer submission and lock enforcement, awards and sharing, delayed recap, midnight rollover, crowd failure, deeper filter checks and full keyboard access.
