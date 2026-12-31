# Author's release decision (2026-11-24)

**Decision: the hold on J1-J3 is lifted.** The January results are cited with the audit exception disclosed. The formal
audit verdict stays NOT CLEAN (`audit.md`, unchanged); its single discrepancy is explained in `explanation.md`.

Basis (PROTOCOL "Post-run audit": an affected claim is held until the discrepancy is explained):
- Cause verified on the original frame and controller record: the parallel green began 0.429 ms after the crossing's
  signal-history window opened; rounded to 0.01 s the frame time fell 4.355 ms before the opening, so the frozen reader
  left it out.
- Effect verified directly, independently of the timing explanation: with the entry restored, all 15 trajectories and
  output rows (5 model/start combinations x 3 seeds) are identical, and match the saved run.
- The registered estimates were reproduced independently (all 16 main and flagged-hour comparisons); without the
  flagged crossing no decision changes.

Kept and reported together: the registered results and the one-crossing sensitivity.

| Test (event-flagged hours out) | Crossings | Registered, 95 % CI | Without the flagged crossing |
|---|---:|---:|---:|
| J1 curb entry, local vs published Zeng | 712 | -10.07 s [-11.43, -8.80] | -10.09 s [-11.46, -8.74] |
| J2 far-lane entry from the curb entry, local vs published Zeng | 603 | -1.50 s [-1.81, -1.20] | -1.49 s [-1.78, -1.20] |
| J3 median decision added (C4) vs local | 603 | +0.05 s [-0.14, +0.23] | +0.05 s [-0.14, +0.24] |

Qualifications stated with the claims:
- Timing comparisons use runs in which both models reached the outcome; failures are reported beside them (main entry
  starts: no far-curb crossing in 6 of 1,809 local runs vs 97 of 1,809 published Zeng runs).
- 183 of the 1,161 signal-eligible crossings have a vehicle tracking gap over 0.5 s; the effect of interpolating through
  those gaps is unmeasured.
- January supports a claim about timing prediction at this crosswalk; absolute safety risk remains open.
- The 21 hours left out of the main result are "hours flagged by the pre-specified volume rule". They coincide with the
  first three days of spring classes (Morgan State spring classes began Wednesday, January 21, 2026); their cause is not
  established. Analysed separately they give the same three decisions.
