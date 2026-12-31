"""Testbed sensor sites and the LiDAR frame -> CARLA (Campus_All) transform.

Chain:  LiDAR metres (centerX, centerY)  -> east/north metres of the sensor   (CAV team's convertPixelToGeo, utils.py)
        sensor lat/lon + east/north      -> xodr tmerc metres                 (+lat_0=39.341175 +lon_0=-76.5896)
        xodr metres                      -> CARLA                             (planView shifted (-0.51, -1.49) m, y = -north)

For the Hillen-Cold Spring sensor (rot -180): north = centerX, east = centerY, and the box heading in CARLA is
yaw = -rotation - 90 deg. Checked on the recorded CSV (2025-05-14): moving cars follow their lanes, and the CAV
team's static intersection box lands on the twin's Cold Spring Ln junction.
"""
import json
import math
import os
from dataclasses import dataclass, field

# Campus_All georeference
LAT0, LON0 = 39.341175, -76.5896
XODR_SHIFT = (-0.51, -1.49)                 # applied to the xodr planView to match the road mesh / splat
_A, _F = 6378137.0, 1 / 298.257223563
_E2 = _F * (2 - _F)

CALIBRATION_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "calibration.json")


def geo_to_carla(lat, lon):
    """WGS84 -> CARLA metres (ellipsoidal local projection about the xodr origin; cm-accurate within ~2 km)"""
    p = math.radians((lat + LAT0) / 2); s = math.sin(p) ** 2
    m = _A * (1 - _E2) / (1 - _E2 * s) ** 1.5; n = _A / math.sqrt(1 - _E2 * s)
    east = math.radians(lon - LON0) * n * math.cos(p); north = math.radians(lat - LAT0) * m
    return east + XODR_SHIFT[0], -(north + XODR_SHIFT[1])


def carla_to_geo(x, y):
    """inverse of geo_to_carla: CARLA metres -> WGS84 (lat, lon) in degrees"""
    east, north = x - XODR_SHIFT[0], -y - XODR_SHIFT[1]
    lat = LAT0
    for _ in range(3):                                   # radii depend on the mean latitude: refine
        p = math.radians((lat + LAT0) / 2); s = math.sin(p) ** 2
        m = _A * (1 - _E2) / (1 - _E2 * s) ** 1.5; n = _A / math.sqrt(1 - _E2 * s)
        lat = LAT0 + math.degrees(north / m)
    return lat, LON0 + math.degrees(east / (n * math.cos(p)))


def heading_from_yaw(yaw):
    """CARLA yaw (deg, 0 = east, clockwise because y points south) -> compass heading (deg clockwise from north)"""
    return (yaw + 90.0) % 360.0


@dataclass
class Site:
    key: str
    name: str
    udid: str                                # sensor id for the realtime API
    lat: float
    lon: float
    rot_deg: float                           # CAV team's sensor rotation
    off: tuple = (0.0, 0.0)
    view: tuple = (0.0, 0.0)                 # point the overview camera looks at (CARLA x, y)
    # fine alignment on top of the geo chain: rotate about the sensor (deg, + = clockwise seen from above), then shift (m)
    cal: dict = field(default_factory=lambda: {"rot_deg": 0.0, "dx": 0.0, "dy": 0.0})
    # traffic cameras (reachable from university IPs only); pose = twin camera placed to match the real view.
    # 720p/15 fps: the cameras, RSU and LiDAR edge box share one cellular uplink. The controlled trial of 16 Nov 2026
    # (paper/uplink_analysis.py, 20 camera-on and 20 camera-off blocks, 0.72 Mbit/s) found no effect of one camera
    # stream on the LiDAR delay (paired median difference -0.005 s); see paper/results/uplink.md.
    cameras: list = field(default_factory=list)
    box: list = field(default_factory=list)  # CAV team's intersection box, LiDAR metres (utils.lidar_info static_box_points)
    box_xy: list = None                      # edited box in CARLA metres (viewer "Edit box"); overrides `box` when set

    def box_carla(self):
        if self.box_xy:
            return [tuple(p) for p in self.box_xy]
        return [self.to_carla(x, y) for x, y in self.box]

    def __post_init__(self):
        self.ox, self.oy = geo_to_carla(self.lat, self.lon)
        self._t = math.radians(self.rot_deg)

    def _en(self, x, y):
        """LiDAR metres -> (east, north) metres from the sensor; same formula as the CAV utils.convertPixelToGeo"""
        cx, cy = -x + self.off[0], -y + self.off[1]
        dn = cx * math.cos(self._t) - cy * math.sin(self._t)
        de = cy * math.cos(self._t) + cx * math.sin(self._t)
        return de, dn

    def to_carla(self, x, y):
        e, n = self._en(x, y)
        dx, dy = e, -n                                            # CARLA y points south
        r = math.radians(self.cal.get("rot_deg", 0.0)); c, s = math.cos(r), math.sin(r)
        return (self.ox + c * dx - s * dy + self.cal.get("dx", 0.0),
                self.oy + s * dx + c * dy + self.cal.get("dy", 0.0))

    def yaw(self, x, y, rotation):
        """CARLA yaw (deg) of a box at (x, y) with the API's rotation (rad)"""
        x0, y0 = self.to_carla(x, y)
        x1, y1 = self.to_carla(x + math.cos(rotation), y - math.sin(rotation))
        return math.degrees(math.atan2(y1 - y0, x1 - x0))


SITES = {
    "hillen-coldspring": Site("hillen-coldspring", "Hillen Rd & Cold Spring Ln", "",   # udid: site_private.json
                              39.345839, -76.586084, -180, view=(306.0, -519.0),
                              box=[(-20, -25), (-25, 20), (28, 23), (32, -25)],
                              # poses fitted 2026-11-06 to crosswalk landmarks (_check/camera_fit.py, viewer_pose_variants.py;
                              # write-up _check/sync_check_2026-11-06.md): both cameras on the mast arm over the south
                              # approach, 6 m up, not on the south-west corner pole. The cameras have a fisheye-type lens:
                              # "fov" + "k1" describe it (livetwin/lens.py); the viewer renders the twin wider and warps it
                              # through this lens so both panels bend alike (fit 5.3 px RMS on the 1280 px frame).
                              # "roll" is in CARLA's convention (carla.Rotation), checked by rendering.
                              # Without "k1" a pose is an ordinary camera (pinhole fit: yaw -130.0 / -47.7, pitch -0.4 /
                              # -13.6, roll 7.9 / -1.8, fov 100.3 / 107.2). Old guesses: x 290, y -503, h 8, yaw -125 / -50.
                              cameras=[
                                  {"name": "North & West approaches", "url": None,
                                   "pose": {"x": 304.0, "y": -495.9, "h": 6.0, "yaw": -128.3, "pitch": -1.8, "roll": 7.7, "fov": 110.8, "k1": 0.30}},
                                  {"name": "North & East approaches", "url": None,
                                   "pose": {"x": 304.0, "y": -495.9, "h": 6.0, "yaw": -48.9, "pitch": -13.5, "roll": -2.5, "fov": 142.3, "k1": 0.16}},
                              ]),
}


# 2026-12-02 (paper plan 10): the sensor id (udid) and camera addresses live in site_private.json beside this file
# (untracked); the values were removed from the tracked code. Without that file the live stream and cameras cannot
# connect, and a warning says so; poses, calibration and everything the paper analyses use are unchanged.
PRIVATE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "site_private.json")


def private(field=None, default=None):
    """value from site_private.json (untracked): e.g. private("rsu_host"); the whole file when field is None"""
    try:
        priv = json.load(open(PRIVATE_FILE))
    except (OSError, ValueError):
        import sys
        print(f"[sites] {PRIVATE_FILE} missing or unreadable: no sensor id or camera address (live stream and cameras cannot connect)", file=sys.stderr)
        priv = {}
    return priv if field is None else priv.get(field, default)


def _load_private():
    priv = private()
    for key, site in SITES.items():
        p = priv.get(key) or {}
        site.udid = p.get("udid", site.udid)
        for cam, url in zip(site.cameras, p.get("camera_urls") or []):
            cam["url"] = url


_load_private()


def get_site(key):
    site = SITES[key]
    try:
        allc = json.load(open(CALIBRATION_FILE))
        cal = {k: v for k, v in (allc.get(key) or {}).items() if k in ("rot_deg", "dx", "dy")}
        site.cal.update(cal)
        for cam, pose in zip(site.cameras, allc.get(key + ":cameras") or []):     # poses tuned in the viewer
            cam["pose"].update(pose)
        if allc.get(key + ":box"):                                                  # box edited in the viewer
            site.box_xy = [tuple(p) for p in allc[key + ":box"]]
    except (OSError, ValueError):
        pass
    return site


# API class codes (RealtimeAPI documentation v2.3.0)
CLASS_NAMES = {"0": "pedestrian", "1": "vehicle", "2": "car", "3": "van", "4": "truck", "5": "bus", "6": "SUV",
               "7": "construction vehicle", "8": "trailer", "9": "tractor", "10": "pedestrian", "11": "person sitting",
               "12": "cyclist", "13": "bicycle", "14": "person", "15": "motorcycle", "16": "rollerblader", "17": "cyclist"}
VEHICLE = {"1", "2", "3", "4", "5", "6", "7", "8", "9", "15"}
PERSON = {"0", "10", "11", "12", "13", "14", "16", "17"}
