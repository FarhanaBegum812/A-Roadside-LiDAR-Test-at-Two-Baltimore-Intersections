"""Detection sources: the live testbed stream, or a recorded CSV in the CAV team's format.

Both yield Frame(t, objs, phases): t in epoch seconds (UTC), objs in LiDAR metres as sent by the API,
phases = {phase number: "G" | "Y" | "R"} or None when the source has no signal data.
CSV columns: time,id,centerx,centery,width,length,rotation,classtype,green,yellow,red   (phases joined with "-")
"""
import csv
import os
import time
from collections import OrderedDict
from dataclasses import dataclass, field
from datetime import datetime, timezone

STATUS = {1: "G", 2: "Y", 3: "R"}


@dataclass
class Obj:
    id: str
    cls: str
    cx: float
    cy: float
    rot: float
    w: float
    l: float
    speed: float = None


@dataclass
class Frame:
    t: float
    objs: list
    phases: dict = None
    stamp: str = ""
    rx: float = None           # live: arrival time stamped in the stream thread (LiveSource clock), else None


def parse_time(s):
    d = datetime.fromisoformat(s.strip().replace("Z", "+00:00"))
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return d.timestamp()


def _phase_cols(row):
    ph = {}
    for col, st in (("green", "G"), ("yellow", "Y"), ("red", "R")):
        for p in (row.get(col) or "").split("-"):
            if p.strip():
                ph[p.strip()] = st
    return ph or None


def load_csv(path):
    """all frames of a recorded CSV, in time order"""
    frames = OrderedDict()
    with open(path, newline="") as f:
        for r in csv.DictReader(f):
            fr = frames.get(r["time"])
            if fr is None:
                fr = frames[r["time"]] = Frame(parse_time(r["time"]), [], _phase_cols(r), r["time"])
            if r.get("id"):
                fr.objs.append(Obj(r["id"], r["classtype"].strip(), float(r["centerx"]), float(r["centery"]),
                                   float(r["rotation"]), float(r["width"]), float(r["length"])))
    return sorted(frames.values(), key=lambda fr: fr.t)


class LiveSource:
    """testbed stream -> Frames (signal phases tracked from PhaseChange events)"""

    def __init__(self, site, phases=True, log=print, clock=None):
        from .bct import Stream
        self.stream = Stream(site.udid, phases=phases, log=log, clock=clock)
        self.phases = {}

    @property
    def status(self):
        return self.stream.status

    def poll(self, timeout=0.0):
        out = []; item = self.stream.get_stamped(timeout)
        while item is not None:
            rx, hp = item
            if hp.HasField("phaseChange") and (len(hp.phaseChange.phases) or hp.phaseChange.absolute):
                if hp.phaseChange.absolute:                                    # a full snapshot, even an empty one
                    self.phases = {}
                for p in hp.phaseChange.phases:
                    if p.status in STATUS:
                        self.phases[p.phaseNumber] = STATUS[p.status]
                    else:
                        self.phases.pop(p.phaseNumber, None)
            if hp.HasField("frame"):
                objs = [Obj(o.id, o.classType.strip(), o.centerX, o.centerY, o.rotation, o.width, o.length,
                            o.speed or None) for o in hp.frame.objects]          # speed is optional: 0 = not sent
                try:
                    t = parse_time(hp.timestamp)
                except ValueError:
                    t = time.time()
                out.append(Frame(t, objs, dict(self.phases) or None, hp.timestamp, rx))
            item = self.stream.get_stamped(0)
        return out

    def close(self):
        self.stream.close()


class Recorder:
    """append live frames to a CSV in the CAV team's format (replayable with --replay)"""

    COLS = ["time", "id", "centerx", "centery", "width", "length", "rotation", "classtype", "green", "yellow", "red"]

    def __init__(self, path):
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        new = not os.path.exists(path)
        self.f = open(path, "a", newline=""); self.w = csv.writer(self.f); self.path = path; self.last = time.time()
        if new:
            self.w.writerow(self.COLS)

    def write(self, fr):
        ph = fr.phases or {}
        cols = ["-".join(sorted((p for p, s in ph.items() if s == k), key=lambda v: (len(v), v))) for k in "GYR"]
        stamp = fr.stamp or datetime.fromtimestamp(fr.t, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")
        if not fr.objs:
            self.w.writerow([stamp, "", "", "", "", "", "", ""] + cols)
        for o in fr.objs:
            self.w.writerow([stamp, o.id, o.cx, o.cy, o.w, o.l, o.rot, o.cls] + cols)
        if time.time() - self.last > 1.0:
            self.f.flush(); self.last = time.time()

    def close(self):
        self.f.close()
