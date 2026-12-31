"""Grouped cross-validation folds by day for Phase 5 (development data only; PROTOCOL.md).

  py -3.12 tools/pedmodel/folds.py        writes _cache_archive/folds.json (once; never rewritten if present)

5 folds of whole days. Days are stratified by period (term weekday / weekend / break, as in phase3_behavior.period):
within each period the days are shuffled with a fixed seed and dealt round-robin, so every fold holds term, weekend and
break days. Event days (Dec 19) are left out; event hours are left out by the callers.
"""
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import archive as A  # noqa: E402
import phase3_behavior as P3  # noqa: E402

PATH = os.path.join(HERE, "_cache_archive", "folds.json")
K, SEED = 5, 2026


def make():
    days = sorted({A.file_start_local(f).date().isoformat() for f in A.dev_files()} - P3.EVENT_DAYS)
    rng = np.random.default_rng(SEED); fold = {}
    for per in ("term weekday", "weekend", "break"):
        ds = [d for d in days if P3.period(d) == per]
        for i, d in enumerate(rng.permutation(ds)):
            fold[str(d)] = int(i % K)
    return {"k": K, "seed": SEED, "fold_of_day": dict(sorted(fold.items()))}


def load():
    return json.load(open(PATH))


if __name__ == "__main__":
    if os.path.exists(PATH):
        print("exists, not rewritten:", PATH)
    else:
        F = make(); json.dump(F, open(PATH, "w"), indent=1)
        from collections import Counter
        c = Counter((P3.period(d), f) for d, f in F["fold_of_day"].items())
        for f in range(K):
            print(f"fold {f}: " + ", ".join(f"{p} {c[(p, f)]}" for p in ("term weekday", "weekend", "break")))
