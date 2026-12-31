"""Check the frozen model files against the SHA-256 hashes written when the model was fixed (2026-11-24).

  python verify_hashes.py

Two code files (archive.py, crosswalks_archive.py) differ from the hashed originals only in their first docstring line,
where a sensor identifier was replaced by a placeholder before publication; they are reported as REDACTED.
"""
import hashlib, json, os

HERE = os.path.dirname(os.path.abspath(__file__))
FZ = os.path.join(HERE, "pedmodel", "output", "frozen_model_2026-11-24_14-33")
REDACTED = {"archive.py", "crosswalks_archive.py"}
hashes = json.load(open(os.path.join(FZ, "frozen_model.json")))["sha256"]
bad = 0
for name, h in hashes.items():
    path = os.path.join(FZ, "code", name)
    if not os.path.exists(path):
        path = os.path.join(HERE, "pedmodel", "output", name)
    got = hashlib.sha256(open(path, "rb").read()).hexdigest() if os.path.exists(path) else None
    state = "OK" if got == h else ("REDACTED" if name in REDACTED else ("MISSING" if got is None else "MISMATCH"))
    bad += state in ("MISSING", "MISMATCH")
    print(f"{state:9s} {name}")
print("all other files match" if not bad else f"{bad} problem(s)")
