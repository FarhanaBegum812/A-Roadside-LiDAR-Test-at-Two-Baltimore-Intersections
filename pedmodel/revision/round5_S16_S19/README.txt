Revision 05 | Constrained waiting and signal audit | Tables S16–S19

This post hoc analysis uses the same 713 and 3,132 recorded approaches, three simulation seeds (0, 1, 2) and frozen coefficients. The original pre-specified estimates remain those in the paper. Only scripts and aggregate summaries are included. No trajectories, individual runs, credentials or signal records are included.

Reproduction
Use a fresh, private working directory with a trusted copy of the study project. The public summary files alone do not include the necessary inputs. The private pickled episode caches must come from a trusted source. Use the original Python environment with NumPy, pandas and study dependencies, with assertions enabled. Set PEDMODEL_DIR to the absolute path of the copied pedmodel directory. Keep the neighbouring livetwin package and the same site files. Revision_04/Revision_03/README.txt describes the project subdirectories. The six versions use the same dynamic model and traffic context. A CARLA server is unnecessary.

1. Obtain a private copy of wait04.csv or recreate it in the Revision_04 subfolder following its instructions. That script needs the same project. For the current analysis only wait04.py from that round is required. No CSV in this workflow should be posted publicly.
2. From the top level run
   python -B gate05.py --check
   python -B gate05.py
   python -B score05.py Revision_04/wait04.csv
   python -B audit05.py
   The first command tests a small hour per crosswalk. gate05.py uses PEDMODEL_WORKERS processes (default 17), writes private gate05.csv and refuses to overwrite it. score05.py can take another path to wait04.csv. It prints aggregate results and writes summary05.json in the working directory. An existing summary there will be replaced. The supplied summary is the one used to prepare the tables.
3. Check the assertions and the signal audit. Each wait-for-green version should have zero constrained entries preceding the first observed P green since replay start. Entry can occur after P green has ended. The audit separately counts instantaneous X green. The original Wait (L) counts before first P are 276 and 1,632. The model was still in its wait step at one further entry in Argonne when P green switched on during the step.

Method
The decision model is unchanged. For each of 69,210 model–crossing–seed combinations the original and constrained solutions share every step until a proposed wait step first crosses the mapped near line. The unconstrained first-passage outcome is then known. Only the constrained solution needs further integration. A crossing under wait is projected to 0.001 m behind the line, removing only the positive normal component of velocity. No new decision, time shift, change to the mapped curb, change of target or extra random draw is introduced. The restriction continues at subsequent contacts until the decision changes or the original horizon is reached. Identical original runs across five archived versions are checked to one microsecond, including non-entry and stage labels. The sixth (wait with published walking) was rebuilt from the published walking coefficients and decision intercept −20. Its original statistics can be checked against Table S6a. The archived local and published tests were not rerun as new confirmatory studies.

Timing intervals are pointwise 95% percentile intervals from 2,000 resamples of whole crossings within group, with seeds and model versions together. Random seed 2026. For the change in a contrast, each resample uses only pairs in which both models completed both versions. The end-time check assigns the scheduled horizon to non-entries. The window check drops completed entries beyond recorded signal coverage. All times are seconds, all shares are percentages and TV is total variation distance expressed in percentage points.

Aggregate summary column order
audit | site, model, original completed runs, count and % of entries under wait, completed close starts (≤0.50 m) and % under wait there, wait on X / all on X, count and % before P originally, constrained count before P.
timing | site, model, original misses, original MAE, constrained misses, constrained MAE, paired change, constrained entries outside the signal window.
contrasts | site, first model, comparator, constrained n, original difference, constrained difference, paired change in difference. Negative differences favour the first model.
stages | site, model, constrained P, X–P, P–X, X, non-entry, TV, original X, constrained X minus recorded X in percentage points.
crosswalk | crosswalk, recorded N, X shares recorded/local/published/go/constant/wait (local walking), TV local/constant, local minus published/constant/go MAE, constrained.
pauses | site, recorded group, version, matched n, local MAE, median signed error, % over 5 s early, % within 2 s, % with simulated pause, mean simulated and observed pause durations including zeros, distinct recorded approaches. S15 selection and the original seed weights were retained.
checks | site, Wait (L) before P, number with next P known, median lead, count over 5 s before next P, constrained count before P, short-distance pairs and % originally in wait at entry for local/published, original pairs with neither waiting and corresponding published minus local MAE, constrained median pause distance (m) for local and published.
offsets | site, line (m50 = −0.50 m, m25 = −0.25 m, err = mapped line), common n, original and constrained published minus local MAE. Fixed S11 pairs with both constrained entries.
subsets | site, recorded approach group, constrained local minus published/go/constant MAE using available pairs within the S15 groups.
sensitivity | site, first model, comparator, constrained difference assigning missed entries the run horizon, constrained difference inside signal windows, number of in-window pairs.

The Revision_04 folder retains the prior scripts and aggregate summaries. No project code is overwritten by the new scripts. Use a private project copy throughout.
