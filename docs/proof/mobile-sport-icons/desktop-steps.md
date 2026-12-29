# App sport icons: screenshot steps for the desktop agent

Branch `feat/mobile-sport-icons` (micahp/legendarypicks), off dev `3eabd1aa`. Adds the web's sport icons
(components/SportIcon.tsx) to the app screens that switch sports. Expo on Micah's desktop only, never the
server, and never while the RedZone stream is live. Point the app at the dev API as usual
(`EXPO_PUBLIC_LP_API_BASE=<dev https base>/api`). Show the images to Micah before pushing them anywhere public.

## Before and after

Take every shot twice: first on `dev` (before), then on `feat/mobile-sport-icons` (after), same screen, same
scroll position. Then repeat both in the other theme: More > Profile > Appearance, Dark and Light.
Put each before and after side by side, labelled.

1. **Scores:** the top of the screen with the sport pills (All, Basketball, ... Esports). Tap Football and shoot
   again. After: each pill has its icon before the name; the selected pill's icon matches its text.
2. **News:** the league tabs row (Home, NFL, MLB, ...). Tap NFL and shoot again. After: each tab has its icon;
   Home shows the grid icon, as on the web.
3. **Leagues > NFL**, then **Leagues > Tennis:** the page heading. After: the sport icon sits left of the league
   name, a little smaller than the title, like the web league page.
4. **Predict:** tap Football (tap it again if the menu doesn't open) and shoot the open menu. After: every row
   (All Football, NFL, NCAAF) has the football icon. Pick NCAAF and shoot the chip row: the chip reads NCAAF with
   its icon.
5. **Props:** tap Football and shoot the second chip row (All, NFL, NCAAF). After: each chip has the football icon.
   Repeat with Tennis (All, ATP, WTA).
6. **More > Profile > Favorite sports:** the sport picker (NFL, NBA, UFC, College Football, MLB, NHL, MLS, Tennis),
   with at least one picked. After: each button has its sport icon; a picked one keeps its check mark.

Unchanged, for reference only: the Leagues list and the Predict and Props sport chips already had icons.
