"""Argonne (sensor SENSOR_B_ID, Nov 2025) reader for the locked test between sites (PROTOCOL "Argonne: locked test between
sites"). No frozen file is edited; the frozen workers are pointed at Argonne through module globals in Pool
initializers, as january_reader does for January.

Data roles: Nov 1-7 = geometry week (crosswalk geometry and phase mapping only); Nov 8-30 = the test. Anything else raises.
Frame: the sensor's own metres (identity transform). The LiDAR frame has the same handedness as CARLA's (the Hillen
transform is a proper rotation), so headings, approach and turn labels keep their meaning.
"""
import json
import math
import os
import sys
from datetime import date

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import archive as A  # noqa: E402
import january_reader as JR  # noqa: E402
import ped_crossings_archive as PCA  # noqa: E402
import replay as R  # noqa: E402

ROOT = os.path.join(os.path.expanduser("~"), "Desktop", "Argonne", "2025-11")
BASE = os.path.join(HERE, "_argonne"); os.makedirs(BASE, exist_ok=True)
SITE_FILE, CW_FILE = os.path.join(BASE, "site.json"), os.path.join(BASE, "crosswalks_argonne.json")
GEOM = (date(2025, 11, 1), date(2025, 11, 7)); TEST = (date(2025, 11, 8), date(2025, 11, 30))
UNKNOWN = os.path.join(BASE, "signal_unknown.json")


def files(role):
    lo, hi = {"geometry": GEOM, "test": TEST}[role]
    out = []
    for f in sorted(os.listdir(ROOT)):
        st = A.file_start_local(f)
        if f.endswith(".csv") and st is not None and lo <= st.date() <= hi:
            out.append(os.path.join(ROOT, f))
    if not out:
        raise ValueError(f"no {role} files")
    return out


def test_jobs():
    """hour units of the test days; padding may reach one file into Nov 7 (tracks kept whole, crossings belong to the core hour)"""
    allf = files("geometry")[-1:] + files("test")
    return [j for j in JR.jobs_from(allf) if TEST[0].isoformat() <= j[0][:10] <= TEST[1].isoformat()]


class SensorSite:
    """sensor frame, identity transform; the attributes build_tracks and the crossing code use"""

    def __init__(self, center, key="argonne"):
        self.key = key; self.view = tuple(center); self.cal = {"rot_deg": 0.0, "dx": 0.0, "dy": 0.0}

    def to_carla(self, x, y):
        return float(x), float(y)

    def yaw(self, x, y, rotation):                      # same construction as livetwin.sites.Site.yaw
        x1, y1 = x + math.cos(rotation), y - math.sin(rotation)
        return math.degrees(math.atan2(y1 - y, x1 - x))


def site():
    return SensorSite(json.load(open(SITE_FILE))["center"])


def crosswalks():
    return json.load(open(CW_FILE))


class _NoRoad:
    """the Hillen road map does not apply here; the outside-roadway listing is skipped (PROTOCOL)"""

    def __getattr__(self, name):
        raise AttributeError(name)


def init_win(key, win_dir):
    os.makedirs(win_dir, exist_ok=True); PCA.WIN = win_dir; PCA._init(key)
    cw = crosswalks()
    PCA._G["site"] = site(); PCA._G["cws"] = cw["crosswalks"]
    PCA._G["par"] = {k: list(cw["mapping"][k]["P"]) for k in cw["crosswalks"]}
    import ped_crossings as PC
    PC.outside_episodes = lambda pe, cws, road: []      # skipped (no road map); affects no crossing row


def init_ctx(key, ctx_dir, side):
    os.makedirs(ctx_dir, exist_ok=True); cw = crosswalks()
    R.CTX = ctx_dir; R.CWS = cw["crosswalks"]; R.SIDE = side
    R._init(key); R._G["site"] = site()


def set_side(side):
    """module globals the replay reads for one crosswalk (call before R.code_key / simulate in this process)"""
    cw = crosswalks()
    R.CWS = cw["crosswalks"]; R.SIDE = side
    R.P_PH = set(cw["mapping"][side]["P"]); R.X_PH = set(cw["mapping"][side]["X"])


def init_run(side, prm, Rr, seeds, start, dest):
    set_side(side); R._init_run(prm, Rr, seeds, None, None, start, None, dest)
