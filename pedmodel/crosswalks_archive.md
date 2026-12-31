# Crosswalks for the Nov-Dec 2025 archive

Archive calibration {'rot_deg': 0.01, 'dx': -2.75, 'dy': 3.25}. Sample: every 3rd day, 07:00-19:00 local; 2025-11: 1439 files, 2442924 walking points, 8297511 moving-vehicle points, 2025-12: 1584 files, 1566968 walking points, 8643563 moving-vehicle points.

| crosswalk | length (m) | roadway s (m) | medians s (m) | angle (deg) | Nov vs Dec: angle / offset / length | vs live-sensor fit: angle / offset |
|---|---|---|---|---|---|---|
| north | 32.0 | 2.5-29.5 | [[10.5, 17.5]] | -177.3 | +0.0 / +0.04 m / -0.5 m | -0.6 / +0.12 m |
| south | 31.0 | 2.5-28.5 | [[10.0, 17.0]] | 4.5 | +0.2 / -0.04 m / -0.5 m | -0.9 / -0.28 m |
| west | 28.0 | 2.5-25.5 | [[14.0, 18.5]] | -78.9 | -0.2 / -0.04 m / +0.0 m | -0.7 / +0.97 m |
| east | 27.5 | 2.5-24.5 | [] | 101.3 | -0.1 / -0.17 m / +0.5 m | -1.7 / -1.34 m |

Month rows (roadway s, medians):
- 2025-11: north 2.5-29.0 [[10.0, 17.0]]; south 2.5-28.5 [[10.0, 17.0]]; west 2.5-25.5 [[14.0, 18.5]]; east 2.5-24.5 []
- 2025-12: north 2.5-29.5 [[10.0, 17.5]]; south 2.5-29.0 [[10.0, 17.0]]; west 2.5-25.5 [[14.0, 18.5]]; east 2.5-24.0 [[9.5, 12.5]]

Pedestrian points (every 5th) inside each band, by half-width: north 220541/261219/275719; south 147399/158783/163023; west 69484/78925/83649; east 87268/115067/129387 (+-1.5 / 2.5 / 3.5 m).
