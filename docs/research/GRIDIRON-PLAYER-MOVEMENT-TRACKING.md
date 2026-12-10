# Tracking player movement during a simulated play

Start with one saved Week 13 inside run. Restore its original call, seed, player IDs and ratings, then replay it on Gridiron revision `2fdf146c` with frame recording enabled. Verify that the replay result digest matches the saved play before interpreting the paths.

Use the roster to map each frame slot to a player ID. Follow all 22 players and the ball from snap to whistle at 30 frames per simulated second. Read positions in field yards and keep the field orientation consistent. Use consecutive positions to measure distance traveled and changes in direction. Keep heading, possession and event timestamps alongside the positions.

In the existing viewer, overlay the paths of the runner, the assigned blocker and the pursuing defender. Mark the snap, handoff, block engagement, release and first tackle attempt on the same timeline. Pause at the handoff to see which gap the runner enters. Follow the defender through first contact to see how they reached the runner.

When two paths cross, compare both players’ positions at the same time. Check the frames immediately before and after the crossing alongside the engine’s contact events. A crossing on a static plot can mean the players passed through the same spot at different times. If frame spacing leaves the contact order ambiguous, inspect the physics steps around that instant.

This procedure describes a replay inspection. It records no finding about a particular play.
