Revision 03 • Post hoc checks of curb-entry timing and vehicle stages

Use only in a private working folder with a copy of the project. No raw tracks or individual results are included here. The public summary repository does not contain the inputs required to run these scripts. Use the original project environment and dependencies, including NumPy and pandas. Use a trusted copy of the cached Python pickle files. Do not run Python with optimisation enabled, because the consistency checks use assertions.

Set PEDMODEL_DIR to the absolute path of the copied pedmodel directory with the neighbouring livetwin package and the same site geometry files. Required within pedmodel are the frozen model in output/frozen_model_2026-11-24_14-33, the January and Argonne phase7 directories with eligibility and per-run files, the output/paper/posthoc/posthoc4 rules (B_arrive, B_const and B_wait), and the caches in _jan2026/_cache/ctx and _argonne/_cache/ctx. The first two analyses can be scored without the trajectory caches.

From a fresh working directory containing the scripts, run

  python -B curb.py --check
  python -B curb.py
  python -B score03.py

The replay script uses PEDMODEL_WORKERS processes (default 14). The check option exercises one small hour per crosswalk. A CARLA server is unnecessary. An empty module namespace satisfies an unused map import if the CARLA module is absent. curb.py generates private curb_errors.csv and refuses to overwrite it. The replay loop uses the study's scene, signal, motion and decision functions and stops once the simulated path has passed the furthest scoring line or reached the original time limit. For each approach the reference is the first forward crossing from the replay start. We require the start to be strictly upstream of the scoring line. Repositioning the scoring line does not reposition the curb used by the simulator.

score03.py checks the alignment of arms and seeds, verifies the original-line errors against the archived errors, then writes only aggregate results to summary03.json and prints counts. If no curb_errors.csv is present, or SKIP_CURB is set, the S11 check is skipped. For the full analysis, leave SKIP_CURB unset. Tables S9 and S11 list local minus comparator differences. Negative values favour the local model. S10 compares each rule with the recorded vehicle stages. The observed stage is repeated three times only to match seed weights. The analysis resamples whole crossings, keeping seeds and models together (2,000 replicates, percentile intervals, random seed 2026).

The summary JSON supplied in this archive contains the formatted values used in Revision 03. To preserve the reference file, run the scripts in a fresh directory. Earlier checks for S7 and S8 are in the separate S7_S8 subfolder with their own README. No changes to the original model or test protocol are required.
