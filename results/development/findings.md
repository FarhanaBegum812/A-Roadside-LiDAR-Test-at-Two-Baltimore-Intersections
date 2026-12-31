# Phase 2 findings: Nov-Dec 2025 archive (development data)

Run: `ped_crossings_archive.py`, 1464 clock hours (61 days), none skipped, 16 min on 20 workers. Archive calibration
rot 0.01 deg / dx -2.75 m / dy 3.25 m; crosswalks from `crosswalks_archive.py`.

## Volume
- 20,225 complete crossings (north 7,517, west 4,509, east 4,122, south 4,077); 217,638 tracked persons.
- Term weekdays ~430-750 complete crossings a day; Saturdays ~200, Sundays ~130; Thanksgiving break and winter break
  (from ~Dec 20) 28-90 a day.
- Data quality: 10 Hz frames, 82 % of 0.1 s ticks observed (p10 71 %), signal data in every frame.
- Event hours (PROTOCOL.md amendment): Nov 1 11-15 h (unexplained), Nov 7 22 h and Nov 22 14 h (home games), Dec 19
  (commencement), plus four evening hours.

## Signal cycle (from the phase columns, 8 term weekdays)
Lead-left sequence every cycle: 1-5 (Hillen lefts, 11 s) -> 2-6 (Hillen through, 37 s) -> 3-7 (Cold Spring lefts,
11 s) -> 4-8 (Cold Spring through, 34 s), with clearance intervals between.

## Pedestrians start when the conflicting through traffic stops, not with the parallel through phase
| crosswalk (assumed parallel) | entries per green-hour, top stages | median s after stage onset |
|---|---|---|
| north (4-8) | 3-7: 46, 4: 17, 7: 13, 4-8: 9 | 3-7: 4.2 s; 4-8: 13.4 s |
| south (4-8) | 3-7: 16, 7: 15, 4: 11, 4-8: 6 | 3-7: 4.9 s |
| west (2-6) | 1: 32, 6: 23, 1-5: 14, 5: 13, 2-6: 7 | 1-5: 5.4 s |
| east (2-6) | 6: 20, 2: 12, 2-6: 9, 1-5: 6 | |

Across all four crosswalks the highest entry rate is in the leading-left interval that begins right after the
conflicting through movement turns red, ahead of the assumed parallel through phase.

## These early starts carry the near misses
| north, stage at entry | n | min PET < 3 s | < 1.5 s |
|---|---|---|---|
| 3-7 (Cold Spring lefts) | 2,859 | 68 % | 30 % |
| 4-8 (assumed walk) | 2,275 | 41 % | 9 % |

South: 3-7 37 % / 10 % vs 4-8 18 % / 5 %. During 3-7 the eastbound left turn goes into the north leg across the north
crosswalk (westbound left -> south crosswalk).

## Caveats
- Pedestrian signal timing is unknown. If the Walk interval is not concurrent with 4-8 (for example a leading
  pedestrian interval, or Walk running with 3-7), the "red" labels are wrong. This is the single open fact that
  decides how the stop/go model is defined.
- PET uses the vehicle footprint + 0.5 m and does not tell a yielding driver from a near miss; compare rates across
  stages, not as absolute risk.
- "Complete" needs both curbs inside the band; turn-backs and lost tracks (29,340 one-curb episodes) are kept
  separately.
