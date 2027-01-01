# Transferability of a signalized-crosswalk pedestrian model: code and results

Code, frozen model, test protocol and summary results for the paper "Transferability of a Signalized-Crosswalk
Pedestrian Model: A Roadside LiDAR Test at Two Baltimore Intersections".

The model is the hybrid route + social force model of Zeng et al. (2017, Transp. Res. Part C 80, 37-70), coded from
its equations and parameter tables (`pedmodel/zeng2017.py`). Each recorded crossing is replayed with one simulated
pedestrian among the recorded road users (`pedmodel/replay.py`).

## Contents

| Folder | What it holds |
|---|---|
| `pedmodel/` | Pedestrian model, replay harness, calibration, test runners, audits, post hoc rounds, figure and supplement scripts, tests |
| `pedmodel/output/frozen_model_2026-11-24_14-33/` | The model as fixed before testing: `frozen_model.json` (every parameter set, with SHA-256 hashes) and the hashed code |
| `pedmodel/output/phase5_*/` | The hashed parameter files read by the frozen model |
| `livetwin/` | Helper modules the pedestrian code imports (site frames, archive reader, track building, signal plan) |
| `protocol/PROTOCOL.md` | The dated internal test protocol: every rule with the date it was written |
| `results/development/` | Development-period summary (Nov-Dec 2025, first site) |
| `results/test_first_site_january/` | Held-out test 1 (January 2026): report, results, run log, audit, release decision, diagnostics |
| `results/test_second_site_argonne/` | Held-out test 2 (8-30 November 2025, second site): report, results, run log, audit |
| `results/posthoc/` | Post hoc rounds (simple curb rules, Walk-timing scenarios, stage-length L), labelled post hoc |
| `pedmodel/revision/` | Later exploratory checks for the revision (Tables S7-S19): scripts and aggregate summaries by round, with their own READMEs, and `independent_check.py`, a separate recomputation of Tables S7, S8 and S17 |
| `pedmodel/paper_posthoc10_*.py`, `results/posthoc/posthoc10_2026-12-31/` | Tenth post hoc round: waiting target moved to 1.8 m (Table 9, Table S20), replayed versus unreplayed crossings at the second site and the reweighted estimate (Table S21, Methods S4.9) |
| `pedmodel/video_check/` | The planned pilot-video check (Methods S5): clock checks and sampling scripts. The check was stopped before any clip was labelled; see PROTOCOL.md |
| `pedmodel/paper_posthoc11_*.py`, `results/posthoc/posthoc11_2026-12-31/` | Eleventh post hoc round: the curb decision with only the published inputs refitted (Table 3, middle column) on the test crossings, splitting the curb-entry gain into re-estimation and stage terms |
| `supplement/` | Supplementary Materials (PDF) |
| `verify_hashes.py` | Checks the frozen files against their hashes |

Crosswalk labels: the paper's A1, A2, B1, B2 are `roadA_pos`, `roadA_neg`, `roadB_pos`, `roadB_neg` in the files.
The paper's local model is the arm `L_frozen`, the published model is `Z_published`, and the local model with the
median decision is `L_plus_C4_A3`. The labels J1, J2 and J3 in the code are the curb-entry, walking and
median-decision tests.

## Data

The LiDAR trajectories and signal records come from Morgan State University's connected-vehicle testbed and cannot be
shared. This repository therefore holds no trajectories, no per-crossing tables and no per-run tables. The scripts
expect the data in these folders (environment variables override the defaults):

| Data | Default location | Variable |
|---|---|---|
| Nov-Dec 2025 archive, first site | `~/Desktop/November & December Data` | `PEDMODEL_ARCHIVE` (in `livetwin/paper/january_pilot.py`) |
| January 2026 export, first site | `~/Desktop/Lidar Data_Processed` | `PEDMODEL_JAN_SRC` |
| November 2025, second site | `~/Desktop/Argonne/2025-11` | edit `ROOT` in `pedmodel/argonne_reader.py` |

Sensor identifiers have been replaced by placeholders (`SENSOR_A_ID` for the first-site archive sensor,
`SENSOR_B_ID` for the second site, `SENSOR_LIVE_ID` for the live sensor). Where a script builds a file name from an
identifier, replace the placeholder with the suffix of your own files.

## Requirements

Python 3.12 and the packages in `requirements.txt`. `livetwin/signals.py` imports the CARLA Python API (`carla`).

```
pip install -r requirements.txt
cd pedmodel
python -m pytest -q test_zeng2017.py test_replay.py test_c2.py
python test_median_gap.py
```

These tests run without the testbed data. `test_january_reader.py` needs the January export.

## Checking the frozen model

```
python verify_hashes.py
```

All files match their 2026-11-24 hashes except `archive.py` and `crosswalks_archive.py`. In those two, the first
docstring line named the sensor; the identifier was replaced by `SENSOR_A_ID` for publication, and nothing else
differs.

## Order of the analysis

1. Development (first site, Nov-Dec 2025): `folds.py`, `calibrate_curb.py`, `calibrate_walk.py`,
   `calibrate_median.py`, `step2_compare.py`, `step3_compare.py`, `c2_*.py`.
2. Freeze: `freeze_model.py` writes `output/frozen_model_<date>/frozen_model.json`.
3. Held-out test 1: `january_run.py`, then `january_audit.py` and `january_finalize.py`.
4. Held-out test 2: `argonne_setup.py` (geometry week only), `argonne_run.py`, `argonne_audit.py`.
5. Post hoc rounds: `paper_posthoc.py`, `paper_posthoc3.py`, `paper_posthoc4.py`, `paper_posthoc4_sens.py`,
   `paper_posthoc5.py`, `paper_posthoc5b.py`.
6. Figures and supplement: `paper_figdata.py`, `paper_figures.py`, `paper_supplement.py`.

Each held-out set was run once under its dated rules (`protocol/PROTOCOL.md`); the runners refuse a second run.
