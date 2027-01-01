Revision checks for Tables S7 and S8

This archive contains the analysis scripts with configurable paths and no individual records. Use a separate working directory and a private copy of the original pedmodel project with the frozen parameter file, phase7 and posthoc4 run tables, eligibility records and trusted Argonne episode caches. The public summary repository alone does not contain these records. Keep the neighbouring livetwin package in place.

In PowerShell, from a new directory containing the two scripts, set $env:PEDMODEL_DIR to the full path of the copied pedmodel directory. Select a Python environment with the project dependencies. Run the following commands in order.

python -B replay_length.py
python -B score_tables.py

The first script creates sensitivity.csv in the working directory and refuses to overwrite it. It contains individual replay results. Keep it private. PEDMODEL_WORKERS defaults to 14. The runner uses the existing recorded traffic, without a CARLA server. If the CARLA module is absent, a blank namespace satisfies the unused road-map import. The second script also reports the track counts and median times from replay start to observed curb entry for Table S7, once per crossing. It checks all original-setting errors and stage labels against the saved local runs and prints the table rows in manuscript order. To compute S7 alone, use python -B -c "from score_tables import group; print(group())".

S7 columns are site, track group, crossings, published pairs and paired differences in absolute curb-entry error for local minus published, constant and go on arrival. S8 columns are crosswalk, length coefficient, mean absolute error, median signed error, percentage over 5 seconds early, percentage on X green and paired change from the original coefficient. Timing outcomes are in seconds. Intervals use 2,000 percentile resamples of complete crossing clusters, seed 2026. The two analyses are exploratory. The bootstrap random seed is 2026. The replay seeds are 0, 1 and 2. Run Python without the -O option to retain the data checks.