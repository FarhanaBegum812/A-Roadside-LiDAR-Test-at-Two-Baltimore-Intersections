"""Signal plan of the intersection and a red-light-running monitor.

Phase plan (Baltimore City signal 1239, Mead & Hunt phase diagram):
  Hillen Rd       2 SB through   5 SB left (protected only)   6 NB through   1 NB left (protected only)
  Cold Spring Ln  4 EB through   7 EB left (prot./permissive) 8 WB through   3 WB left (prot./permissive)
  right turns run with their through phase.

The monitor uses the CAV team's intersection box (sites.py `box`) and works on raw detection frames, so positions and
signal state carry the same timestamp. The edge a vehicle enters through gives its approach, the edge it leaves through
gives its movement, and the signal state at entry decides:
  through: through phase red                left, protected only: left phase red
  left, protected/permissive: left and through phases both red
"Red" means red for at least GRACE seconds before entry (clock offsets, clearance), and the governing phase must be
reported as red in the frame of entry: a phase missing from a frame (or a frame without signal data) is unknown, which
clears its red timer, so an unknown state is never judged. Right turns on red are logged separately (legal after a
full stop), with whether the vehicle stopped first. Track history of ids not seen for HIST_EXPIRE_S is dropped.
A gap of more than OUTAGE_S between frames (feed outage) also clears every red timer: nobody knows the light stayed
red. An id that returns after more than ID_GAP_S without detections starts a fresh history (a new track).
Signal state only moves forward in capture time: a frame older than the newest one seen (delivered late) still updates
vehicle tracks but never changes the signal timers. For sparse recordings (frame_interval, e.g. one frame every 5 s)
the gap rules scale with the frame interval (GAP_FACTOR x interval, at least the 10 Hz values); red is then timed from
the first frame that shows it, which can only under-state the red duration.
"""
import math
from collections import deque, defaultdict

import carla

from .sites import VEHICLE

PLAN = {
    "hillen-coldspring": {
        "approaches": {"NB": {"through": "6", "left": "1"}, "SB": {"through": "2", "left": "5"},
                       "EB": {"through": "4", "left": "7"}, "WB": {"through": "8", "left": "3"}},
        "protected_only": {"1", "5"},
        "junctions": (1968, 1504),
    },
}
HEADING = {"EB": 0.0, "SB": 90.0, "WB": 180.0, "NB": -90.0}         # CARLA yaw of travel (y points south)
GRACE = 0.5            # s of red before an entry is reported at all (clock offsets between detections and phases)
CLEAR_RED = 2.0        # red-light running: entered the box at least this long after red ...
CLEAR_KMH = 15.0       # ... and at least this fast (slower entries are creeping queues)
MIN_ENTRY_SPEED = 0.8  # m/s; slower 'entries' are a stationary car's box jittering across the edge
MAX_ENTRY_SPEED = 25.0 # m/s (90 km/h): faster 'entries' are track jumps, not vehicles (posted limit ~56 km/h)
LATE_KMH = 8.0         # 'late entry on red' long after red only above this speed (slower = queue creeping in)
HIST_EXPIRE_S = 60.0   # s without a detection before an id's track history is dropped (bounded memory)
OUTAGE_S = 2.0         # s between frames above which the signal timers are reset (state unknown during the gap)
ID_GAP_S = 3.0         # s without detections after which a returning id is treated as a new track
LOST_S = 3.0           # s without detections after which a vehicle inside the box counts as lost
GAP_FACTOR = 2.5       # sparse recordings: gap rules = max(10 Hz value, GAP_FACTOR x frame interval)


def _wrap(a):
    return (a + 180.0) % 360.0 - 180.0


def stop_bars(cmap, site, radius=40.0):
    """per approach: point on the stop bar, unit travel direction, half width; from the twin's junction entries.
    Entries that come from the median between the two junction boxes are not stop bars and are skipped."""
    plan = PLAN[site.key]; vx, vy = site.view; pts = defaultdict(list); junctions = {}
    for w in cmap.generate_waypoints(2.0):
        if w.is_junction and w.get_junction().id in plan["junctions"]:
            junctions[w.get_junction().id] = w.get_junction()
    for j in junctions.values():
        for a, _b in j.get_waypoints(carla.LaneType.Driving):
            l = a.transform.location
            if math.hypot(l.x - vx, l.y - vy) > radius:
                continue
            back = a.previous(10.0)
            if back and any(b.is_junction for b in back):                 # comes from the median link
                continue
            yaw = a.transform.rotation.yaw
            ap = min(HEADING, key=lambda k: abs(_wrap(yaw - HEADING[k])))
            pts[ap].append((l.x, l.y))
    bars = {}
    for ap, ps in pts.items():
        ps = sorted(set((round(x, 1), round(y, 1)) for x, y in ps))
        r = math.radians(HEADING[ap]); ux, uy = math.cos(r), math.sin(r); nx, ny = -uy, ux
        s = min((x - vx) * ux + (y - vy) * uy for x, y in ps)                   # the bar is where the first entry starts
        lat = [(x - vx) * nx + (y - vy) * ny for x, y in ps]
        c = (min(lat) + max(lat)) / 2
        bars[ap] = {"x": vx + s * ux + c * nx, "y": vy + s * uy + c * ny, "ux": ux, "uy": uy,
                    "half": max(7.0, (max(lat) - min(lat)) / 2 + 2.5)}     # the xodr lumps some approaches into one entry lane
    return bars


def movement_state(plan, phases, approach):
    """'G' / 'Y' / 'R' / None for each movement of an approach"""
    ph = phases or {}; m = plan["approaches"][approach]
    thr, left = ph.get(m["through"]), ph.get(m["left"])
    if m["left"] not in plan["protected_only"] and left != "G" and thr in ("G", "Y"):
        left = "g" if thr == "G" else "Y"                                       # permissive (yield) left on the through green
    return {"through": thr, "left": left, "right": thr}




def _cross(p, q, a, b):
    """parameter along p->q where it crosses segment a-b, or None"""
    d1 = (q[0] - p[0], q[1] - p[1]); d2 = (b[0] - a[0], b[1] - a[1])
    den = d1[0] * d2[1] - d1[1] * d2[0]
    if abs(den) < 1e-9:
        return None
    t = ((a[0] - p[0]) * d2[1] - (a[1] - p[1]) * d2[0]) / den
    u = ((a[0] - p[0]) * d1[1] - (a[1] - p[1]) * d1[0]) / den
    return t if 0 <= t <= 1 and 0 <= u <= 1 else None


class IntersectionBox:
    """the CAV team's intersection box in CARLA coordinates; each edge labelled with the approach entering through it"""

    def __init__(self, site):
        self.pts = site.box_carla(); n = len(self.pts)
        cx = sum(p[0] for p in self.pts) / n; cy = sum(p[1] for p in self.pts) / n
        self.edges = []
        for i in range(n):
            a, b = self.pts[i], self.pts[(i + 1) % n]
            mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
            inward = math.degrees(math.atan2(cy - my, cx - mx))               # travel direction of entering traffic
            ap = min(HEADING, key=lambda k: abs(_wrap(inward - HEADING[k])))
            self.edges.append({"a": a, "b": b, "approach": ap, "inward": inward})

    def inside(self, x, y):
        c = False; n = len(self.pts)
        for i in range(n):
            (x1, y1), (x2, y2) = self.pts[i], self.pts[(i + 1) % n]
            if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
                c = not c
        return c

    def crossed(self, p, q):
        best = None
        for e in self.edges:
            t = _cross(p, q, e["a"], e["b"])
            if t is not None and (best is None or t < best[0]):
                best = (t, e)
        return best[1] if best else None


class RedLightMonitor:
    def __init__(self, site, log=print, frame_interval=None):
        self.site = site; self.plan = PLAN[site.key]; self.box = IntersectionBox(site); self.log = log
        self.hist = defaultdict(lambda: deque(maxlen=150))                     # id -> (t, x, y)
        self.inbox = {}; self.events = []; self.red_since = {}; self.last_ph = {}
        self.entries = defaultdict(int); self.movements = defaultdict(int); self.last_purge = None; self.last_t = None
        self.rejected_speed = 0; self.never_completed = 0                       # counters only (2026-12-02): no effect on behaviour
        self.known = {p for m in self.plan["approaches"].values() for p in m.values()}
        k = GAP_FACTOR * frame_interval if frame_interval else 0.0
        self.outage_s, self.id_gap_s, self.lost_s = max(OUTAGE_S, k), max(ID_GAP_S, k), max(LOST_S, k)

    def _phase_clock(self, t, phases):
        ph = phases or {}
        for p in self.known | set(ph):
            s = ph.get(p)
            if s is None:                                                       # unknown now: forget the red timer
                self.last_ph.pop(p, None); self.red_since.pop(p, None); continue
            if s == "R" and self.last_ph.get(p) != "R":
                self.red_since[p] = t
            self.last_ph[p] = s

    def _red_for(self, p, t):
        """seconds the phase has been red (0 if it is not red)"""
        return t - self.red_since.get(p, t) if self.last_ph.get(p) == "R" else 0.0

    def add(self, fr):
        late = self.last_t is not None and fr.t < self.last_t                  # delivered after a newer frame
        if not late:
            if self.last_t is not None and fr.t - self.last_t > self.outage_s:  # feed outage: signal history unknown
                self.red_since.clear(); self.last_ph.clear()
            self.last_t = fr.t
            self._phase_clock(fr.t, fr.phases)                                  # signal state only moves forward
        for o in fr.objs:
            if o.cls not in VEHICLE:
                continue
            x, y = self.site.to_carla(o.cx, o.cy); h = self.hist[o.id]
            if h and fr.t <= h[-1][0]:
                continue
            if h and fr.t - h[-1][0] > self.id_gap_s:                          # returned after a gap: a new track
                h.clear(); self.inbox.pop(o.id, None)
            prev = h[-1] if h else None; h.append((fr.t, x, y))
            if prev is None:
                continue
            was, now_in = self.box.inside(prev[1], prev[2]), self.box.inside(x, y)
            if not was and now_in:                                              # entered the intersection
                e = self.box.crossed(prev[1:], (x, y))
                if e is None:
                    continue
                ap = e["approach"]; m = self.plan["approaches"][ap]
                dt = fr.t - prev[0]; v = math.hypot(x - prev[1], y - prev[2]) / dt if dt > 0 else 0.0
                if v < MIN_ENTRY_SPEED or v > MAX_ENTRY_SPEED:                   # edge jitter / tracking glitch (e.g. 139 km/h)
                    self.rejected_speed += 1
                    continue
                slow = min((math.hypot(h[i][1] - h[i - 1][1], h[i][2] - h[i - 1][2]) / max(1e-3, h[i][0] - h[i - 1][0])
                            for i in range(1, len(h)) if fr.t - h[i][0] < 8.0), default=v)
                self.entries[ap] += 1                                           # counted even before phases are known
                if fr.phases is None:
                    continue                                                     # no signal state yet: nothing to judge
                ph_now = {p: self.last_ph[p] for p in m.values() if p in self.last_ph} if late else dict(fr.phases)
                self.inbox[o.id] = {"t": fr.t, "ap": ap, "x": x, "y": y, "speed": v, "stopped": slow < 0.5,
                                    "red": {p: max(0.0, self._red_for(p, fr.t)) for p in m.values()}, "phases": ph_now}
            elif was and not now_in and o.id in self.inbox:                     # left it: movement known
                c = self.inbox.pop(o.id); e = self.box.crossed(prev[1:], (x, y))
                if e is not None:
                    self._judge(o.id, c, _wrap(e["inward"] + 180.0))
        for oid, c in list(self.inbox.items()):                                # lost inside the box (tracker id change)
            if fr.t - self.hist[oid][-1][0] > self.lost_s or fr.t - c["t"] > 60.0:
                del self.inbox[oid]; self.never_completed += 1
        if self.last_purge is None or fr.t - self.last_purge > 10.0:            # drop history of ids long gone
            self.last_purge = fr.t
            for oid in [k for k, h in self.hist.items() if (not h or fr.t - h[-1][0] > HIST_EXPIRE_S) and k not in self.inbox]:
                del self.hist[oid]

    def _judge(self, oid, c, out_heading):
        turn = _wrap(out_heading - HEADING[c["ap"]])
        mv = "left" if -135 < turn < -45 else "right" if 45 < turn < 135 else "through" if abs(turn) <= 45 else "u-turn"
        self.movements[(c["ap"], mv)] += 1
        m = self.plan["approaches"][c["ap"]]; ph = c["phases"] or {}
        red = {p: (r if ph.get(p) == "R" else 0.0) for p, r in c["red"].items()}   # only a KNOWN red counts
        if mv == "through":
            age = red[m["through"]]
        elif mv == "left":
            age = red[m["left"]] if m["left"] in self.plan["protected_only"] else min(red[m["left"]], red[m["through"]])
        else:
            age = 0.0
            if mv == "right" and red[m["through"]] >= GRACE:
                self._event(c, oid, mv, "right turn on red" + (" after stopping" if c["stopped"] else " without stopping"),
                            "info" if c["stopped"] else "warn", red[m["through"]])
        if age >= CLEAR_RED and c["speed"] * 3.6 >= CLEAR_KMH:
            self._event(c, oid, mv, "red-light running", "bad", age)
        elif age >= GRACE and (c["speed"] * 3.6 >= LATE_KMH or age < 3.0):
            self._event(c, oid, mv, "late entry on red", "warn", age)          # creeping queue or end-of-phase squeeze: check video

    def _event(self, c, oid, mv, kind, level, red_s):
        ev = {"t": c["t"], "id": oid, "approach": c["ap"], "movement": mv, "kind": kind, "level": level,
              "speed_kmh": c["speed"] * 3.6, "red_s": red_s, "x": c["x"], "y": c["y"], "phases": c["phases"]}
        self.events.append(ev)
        self.log(f"{kind}: {c['ap']} {mv} at {ev['speed_kmh']:.0f} km/h, {red_s:.1f} s after red (track {oid})")
