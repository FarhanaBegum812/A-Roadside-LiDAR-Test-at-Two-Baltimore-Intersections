# Explanation of the Argonne audit's signal finding (2026-11-25; audit.md left unchanged)

The audit is NOT CLEAN for one reason: 7 of 82,780 stored signal times were reported as not matching the signal columns.

Cause: the audit's lookup, not the data. The stored times are frame times rounded with Python's round(); the audit
rounded the column times with numpy's round(). All 7 frames lie exactly on a 0.005 s boundary (e.g. 1762866161.325),
where the two roundings differ, so the lookup found no frame. Compared with the nearest frame within 0.011 s, all 7
stored states equal the signal columns at that frame. No stored state differs from the data. Everything else passed:
population (552 calendar hours, caches, Phase 2 vs contexts, eligibility, event hours), keys (every crosswalk and arm:
one row per expected crossing and seed), no conflicting or empty signal histories, no eligible window overlapping an
unknown interval, and all 23 comparisons reproduced independently.

Lifting the hold is the author's decision (PROTOCOL release rule). The audit check is not changed after the result.

## Addendum after review (2026-11-25)

- Correction: the audit reproduced 16 main comparison rows (three of them, J2 at the crosswalks without a median, have no
  applicable outcome), not "23".
- All 82,780 distinct stored signal times match a source state under the replay's rounding convention; the 7 lookup
  failures involve 10 crossings.
- A second rounding effect: stored change times are rounded to 0.01 s before the window filter, so at the window edges
  51 eligible crossings differ from an exact-time window (42 gained an entry, 9 lost one); every disputed entry lies
  within 3.7 ms of a window boundary. Checked independently (window-edge count 51: 42 gained, 9 lost).
- Sensitivity, excluding the affected crossings (61 in the review; 51 window-edge crossings in the re-check): J1 -8.69 s
  [-9.22, -8.15] (re-check -8.70 [-9.25, -8.15]); J2 -1.64 [-1.83, -1.44] (re-check -1.64 [-1.83, -1.43]); J3 +0.38
  [+0.24, +0.52] (re-check identical). No decision changes. The verdict stays NOT CLEAN; this sensitivity is reported
  beside the registered result.
- The signal check establishes agreement with the archive's own columns; Argonne has no independent controller log.
- Missing curb crossings are directional: roadA_pos 1,270 of 1,312 (p0->p1) vs 276 of 1,337 (p1->p0); roadB_pos 598 of
  846 vs 25 of 855. The pooled estimate describes crossings whose curb crossings could be recovered; J2 and J3 rest on
  roadA_pos alone.
- roadB_neg geometry: the review found the peak of the geometry-week walking traces about 3 m from the fitted centreline
  at its midpoint (outside the 2.5 m half-width; not re-checked here). J1 without roadB_neg: -8.67 s [-9.21, -8.17],
  3,015 crossings (re-checked). The registered four-band result stays primary.
