# Game Night collectibles

Open [index.html](index.html) locally with the other files beside it, or serve this directory with `python3 -m http.server 8080`. The prototype uses simulated game data. Picks, rewards and collections stay in the demo and do not affect Legendary Picks accounts.

Tap **View card**, flip McDavid’s card, choose **View game pack**, then drag right across the wrapper. Tap through the three pulls to reach the collection.

| Reward | Front | Back |
|---|---|---|
| ![Goal notification](screenshots/01-reward.png) | ![McDavid](screenshots/02-front.png) | ![Pick history](screenshots/03-back.png) |
| ![Sealed pack](screenshots/04-pack.png) | ![Tearing foil](screenshots/05-rip.png) | ![Draisaitl](screenshots/06-reveal.png) |
| ![Goal](screenshots/07-goal.png) | ![Rivalry](screenshots/08-rivalry.png) | ![Collection](screenshots/09-collection.png) |

## Assets and reproduction

- [Card concept](game.png) and [pack concept](pack.png) are also the CSS image sources. Keep both files alongside the HTML. The imagery and team marks are for design review. Commercial permissions have not been verified.
- [McDavid-Card.mp4](McDavid-Card.mp4) is an eight-second 1080 × 1920 loop. Run `bash render.sh` with GCC, OpenMP and FFmpeg with libx264 to regenerate it from the card artwork. This replaces the local MP4.
- Run `python3 capture.py` with Python Playwright and Chromium to refresh the nine screenshots. Captured at 390 × 844 CSS pixels with 2× density and emulated touch.
- Barlow Condensed Bold Italic ships under the [SIL Open Font License](OFL.txt).
