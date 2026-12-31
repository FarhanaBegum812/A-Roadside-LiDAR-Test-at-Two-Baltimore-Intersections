"""Checks for median_gap.far_lane_gap (north crosswalk geometry)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import median_gap as G  # noqa: E402
import replay as RP  # noqa: E402
import zeng2017 as Z  # noqa: E402


def main():
    cw = Z.Crosswalk.from_json(RP.CWS[RP.SIDE], "p0->p1"); cw2 = Z.Crosswalk.from_json(RP.CWS[RP.SIDE], "p1->p0")
    P = lambda s, l: cw.p0 + cw.d * s + cw.n * l    # noqa: E731
    V = lambda vs, vl: cw.d * vs + cw.n * vl         # noqa: E731
    T = [("approach", G.far_lane_gap([P(23, -23.5)], [V(0, 10)], cw), 2.0),
         ("near lanes only", G.far_lane_gap([P(5, -23.5)], [V(0, 10)], cw), 10.0),
         ("inside", G.far_lane_gap([P(23, 0)], [V(0, 10)], cw), 0.0),
         ("moving away", G.far_lane_gap([P(23, -23.5)], [V(0, -10)], cw), 10.0),
         ("slow", G.far_lane_gap([P(23, -5)], [V(0, 1)], cw), 10.0),
         ("two vehicles", G.far_lane_gap([P(23, -23.5), P(25, 13.5)], [V(0, 10), V(0, -10)], cw), 1.0),
         ("beyond horizon", G.far_lane_gap([P(23, -203.5)], [V(0, 10)], cw), 10.0),
         ("reverse direction, its far lanes", G.far_lane_gap([P(6, -23.5)], [V(0, 10)], cw2), 2.0),
         ("reverse direction, its near lanes", G.far_lane_gap([P(23, -23.5)], [V(0, 10)], cw2), 10.0),
         ("diagonal", G.far_lane_gap([P(35, -10)], [V(-6, 6)], cw), 6.5 / 6),
         ("no vehicles", G.far_lane_gap([], [], cw), 10.0)]
    bad = [(n, g, e) for n, g, e in T if abs(g - e) > 1e-6]
    assert not bad, bad
    print(f"{len(T)} gap checks pass")


if __name__ == "__main__":
    main()
