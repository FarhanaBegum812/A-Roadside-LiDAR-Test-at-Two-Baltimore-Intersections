"""Phase 6 freeze (PROTOCOL "Phase 6 rules"): writes output/frozen_model_<date>/frozen_model.json with the full
parameter set of every January arm (all-days development fits) and SHA-256 hashes of the code and parameter files.
Run once; the January run (Phase 7) refuses to start if a hashed file has changed.

  py -3.12 pedmodel/freeze_model.py
"""
import hashlib, json, os, sys
from dataclasses import asdict, replace
from datetime import datetime
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import zeng2017 as Z  # noqa: E402

O = os.path.join(HERE, "output")
SRC = {"curb": "phase5_curb_cues_2026-11-22_23-41/curb_params.json", "walk": "phase5_walk_2026-11-23_02-32/walk_params.json",
       "c2": "phase5_c2_2026-11-24_13-54/c2_alldays.json", "median_A3": "phase5_median_gap_2026-11-24/median_A3.json"}
CODE = ["zeng2017.py", "replay.py", "median_gap.py", "ped_crossings.py", "ped_crossings_archive.py", "ped_tracks_archive.py",
        "archive.py", "crosswalks_archive.py", "phase3_behavior.py", "crosswalks_archive.json", "freeze_model.py"]


def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


def main():
    J = {k: json.load(open(os.path.join(O, v))) for k, v in SRC.items()}
    base = Z.Params()
    curb = {k: v for k, v in J["curb"]["all_days"].items() if k in ("d0", "d1", "d3", "d4", "d5")}
    walk = {k: v for k, v in J["walk"]["all_days"].items() if k in base.__dataclass_fields__}
    c2 = {k: J["c2"][k] for k in ("sig_on", "sig_A", "sig_B")}
    a3 = {k: v for k, v in J["median_A3"]["all_days"].items() if k in base.__dataclass_fields__}
    frozen = replace(base, **curb, **walk, **c2)
    arms = {"L_frozen": asdict(frozen),
            "Z_published": asdict(base),                                      # Zeng 2017 published (Beijing), no extensions
            "L_plus_C4_A3": asdict(replace(frozen, **a3))}
    out = os.path.join(O, "frozen_model_" + datetime.now().strftime("%Y-%m-%d_%H-%M")); os.makedirs(out)
    rec = {"written": datetime.now().isoformat(timespec="seconds"), "rule": "PROTOCOL Phase 6 rules (2026-11-24)",
           "R_red_median_s": json.load(open(os.path.join(HERE, "_cache_archive", "red_median_north.json")))["R"],
           "harness": {"destination": "straight across, 2 m past the far curb (both arms)", "seeds": 3, "seeding": "crc32(episode_id|seed)",
                       "J1_start": "approach", "J2_J3_start": "entry"},
           "arms": arms, "sources": SRC,
           "sha256": {**{f: sha(os.path.join(HERE, f)) for f in CODE if os.path.exists(os.path.join(HERE, f))},
                      **{v: sha(os.path.join(O, v)) for v in SRC.values()}}}
    json.dump(rec, open(os.path.join(out, "frozen_model.json"), "w"), indent=1, default=float)
    print("->", out); print({k: {p: arms[k][p] for p in ("d3", "d4", "a2", "tau_mu", "sig_on", "sig_A", "sig_B", "med_on")} for k in arms})


if __name__ == "__main__":
    main()
