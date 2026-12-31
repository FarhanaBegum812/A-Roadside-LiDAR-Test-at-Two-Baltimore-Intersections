# Explanation of the audit's one signal discrepancy (written 2026-11-24, after the audit; audit.md left unchanged)

The audit (`audit.md`) is NOT CLEAN for one reason: one eligible crossing, `2026-01-22_17|north|668698816+732400480|65`
(curb entry Jan 22 17:36:46), has a signal history that "starts late" with one "missing" transition.

**Cause: a rounding edge of the frozen context window, not lost data.**
- The registered window starts at t_in - 155 s = 17:34:11.3444 (epoch 1769121251.3444).
- The controller's P-green start is logged at the frame 17:34:11.3448, 0.4 ms after the window start.
- The frozen context (`replay.context_hour`, unchanged) stores signal changes with times rounded to 0.01 s
  (`ped_tracks_archive.signal_changes`) and keeps those >= the window start. Rounded, that frame is 17:34:11.34, 4 ms
  before the start, so it was left out. The next stored entry is 17:34:44.54 (end of P green), which becomes the first
  entry. No frame is missing inside the window (the largest frame gap nearby is 1.2 s at 17:31:31, before the window).
- The same rounding rule applied to the development data.

**Effect on the replay: none.** The left-out entry was restored (state at that frame from the pooled phase events:
green 4-8, yellow none) and the crossing replayed with the restored history: 15 of 15 runs (5 arm/start combinations x
3 seeds) are identical to the runs as scored. The frozen reader cannot use a transition at or before its first stored
entry, and the crossing's simulated start (17:36, from the approach) and the times its scoring labels use come after the
first stored entry.

**Sensitivity (already in `audit.md`)**: without this crossing, every J1-J3 pass / fail decision is unchanged.

**Audit status**: the verdict as written stays NOT CLEAN. Under PROTOCOL "Post-run audit", the affected claims are held
until the discrepancy is explained. This file is that explanation; lifting the hold is the author's decision. The audit's
late-start check compares unrounded controller times with rounded stored times, so a transition within 5 ms of the window
start can be flagged this way; the check was not changed after the result.
