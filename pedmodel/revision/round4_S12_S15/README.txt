Revision 04 | Curb-line and waiting diagnostics | Tables S12–S15

These exploratory checks were designed after examining Table S11. They use fixed parameters, the original scoring geometry and the same four arms and seeds. No additional model was fitted. These scripts and aggregate summaries contain no individual trajectories. A separate, authorised copy of the project and its original dependencies is needed to rerun the analysis. The public summaries alone are insufficient.

Working from a fresh private directory, use a copy of the original project. Set PEDMODEL_DIR to the absolute path of the copied pedmodel directory. Keep the neighbouring livetwin package and the trusted caches specified in Revision_03/README.txt. Use the Python environment for the original analysis, including NumPy and pandas. Leave assertions enabled. Never load untrusted pickle files.

1. Reproduce S11 in the Revision_03 subdirectory using its README, leaving SKIP_CURB unset. If you already have a private copy of curb_errors.csv, you may supply its path directly to the scoring script in step 3.
2. From the top-level working directory run
   python -B wait04.py --check
   python -B wait04.py
   PEDMODEL_WORKERS defaults to 14. The script refuses to overwrite wait04.csv. That file and curb_errors.csv contain individual records and must remain private.
3. Run
   python -B score04.py Revision_03/curb_errors.csv
   The optional argument defaults to curb_errors.csv in the current directory. The script checks the timing errors and missingness against S11 before writing summary04.json. A new run replaces that aggregate summary in the working directory. The supplied summary is the one used for the manuscript.

Tables and fields in summary04.json

S12 | site, offset (m), local minus published MAE with only recorded line shifted, only simulated line shifted, both shifted, and paired change in the latter relative to the mapped line. Times in seconds. All interval estimates use the same 2,000 resamples of crossing clusters per group, seed 2026, with matched seeds kept together. No adjustment for multiple comparisons.
S13 | site, path, offset (m), mean and median elapsed seconds, percent over 5 s, percent with a repeat forward crossing, percent in the wait state at the displaced crossing, mean seconds paused after first crossing and percent with any such time. The decision state is indexed by the integer part of time since start divided by simulation step, capped at the final step. A crossing exactly on a step boundary can be assigned to the following step.
S14 | site, path, n with a pause, percent with a pause, median distance of last pause (m), conditional percentages in the five distance bands [0,0.25), [0.25,0.50), [0.50,1), [1,2), [2,4]. In this analysis a pause is at least 1 s of slow movement. It does not identify intent. The diagnostic uses a common speed calculation on the recorded and simulated paths and does not change the waiting-time term in the model.
S15 | site, recorded approach group, n, local MAE and paired differences against published, constant rate and going on arrival at the mapped line. The groups use information after replay start. They are unsuitable as model inputs.
checks | site, path, number of short approaches, n with 2 s pause, median distance and percent below 0.25 m under the 2 s rule, n with at least 1.4 s on all paths and percent with a pause for that path, n with a 1 s pause on all paths and median distance and percent below 0.25 m among these, percent crossing the mapped line under a wait decision.
subsets | site, criterion, n, local minus published differences at the mapped, −0.25 m and −0.50 m lines. The neither-waiting subset uses simulator state at mapped entry and is descriptive only.

n counts crossing–seed pairs. Each recorded path receives the weight of the retained seeds. All four arms and the recorded path must cross all five lines. Times are interpolated at first forward crossing. Tables S12 and S13 retain the S11 timing sample. For pause measures including the last two S13 columns, S14 and S15, seven recorded approaches at Argonne (21 pairs) had non-increasing timestamps and were excluded across paths. No estimates locate the physical curb, identify the true Walk indication, or measure the effect of changing the simulation geometry.

The Revision_03 folder contains the previous scripts, instructions and summary for Tables S9–S11, with scripts for S7–S8 in its S7_S8 subfolder.
