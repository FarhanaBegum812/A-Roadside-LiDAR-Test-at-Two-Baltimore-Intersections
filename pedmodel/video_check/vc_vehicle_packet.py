"""Manual vehicle clock rule, step 2 (PROTOCOL 2026-12-31): clips, forms and instructions for the two labellers.

  py -3.12 tools/pedmodel/video_check/vc_vehicle_packet.py

Reads out/vehicle_manual/vehicle_key.csv (private). For each drawn vehicle: one 20 s clip of its camera, frame numbers
burned in (cut() of vc_sample_sheets.py: frame count checked, private time of every frame). The packet holds no LiDAR time,
no offset and no AI output. Output: vehicle_packet/ (clips, forms, INSTRUCTIONS.txt); out/vehicle_manual/frame_times.json
"""
import json
import os

import pandas as pd

import vc_sample_sheets as VS

HERE = os.path.dirname(os.path.abspath(__file__))
KEY = os.path.join(HERE, "out", "vehicle_manual", "vehicle_key.csv")
PACK = os.path.join(HERE, "vehicle_packet")
WHAT = {"cam1": "Camera 1 (North and West Approaches). Line: the near edge of the WEST crosswalk, bottom left of the "
                "picture - the end of the white stripes that a car driving toward the intersection reaches first. "
                "Vehicle: the one car driving EASTBOUND (toward the intersection, left to right) in the lanes nearest "
                "the camera that crosses this line at speed during the clip.",
        "cam2": "Camera 2 (North and East Approaches). Line: the near edge of the EAST crosswalk, bottom right of the "
                "picture - the end of the white stripes that a car leaving the intersection reaches first. Vehicle: the "
                "one car driving EASTBOUND (leaving the intersection, away to the right) in the lanes nearest the camera "
                "that crosses this line at speed during the clip."}

INSTR = """VEHICLE TIMING TASK  |  LABELLER COPY

Work alone. Do not discuss your answers with the other labeller until both forms are returned. Use only the files in this
folder. You will not be given, and should not look for, any other timing information.

The clips show people and vehicles. Keep them private: do not upload, share or screenshot them.

Tools: any video player that can step one frame at a time (for example VLC: press E to step forward one frame; or the
Windows Photos/Films app). The frame number is printed in the lower right corner of every frame. Always record that
printed number.

For each row of your form, open the clip named in clip_id. The column what_to_look_for says which camera, which painted
line and which vehicle. In every clip, exactly one car of that kind crosses that line at speed.

1. Find the vehicle. Play the clip. If you cannot tell which car it is (none, or more than one fits), write "no" under
   identifiable, explain in notes, and go to the next row.
2. Find the frame. Step frame by frame. Record under crossing_frame the FIRST frame in which the front bumper of the car is
   over the line (the front of the car has reached the end of the stripes). Check the frame before: there the bumper
   should still be short of the line.
3. If the picture freezes, jumps or is blurred at that moment, say so in notes.
4. Fill notes for anything unusual. Leave no row without an answer under identifiable.

Return your form to the study coordinator privately.
"""


def main():
    K = pd.read_csv(KEY)
    os.makedirs(os.path.join(PACK, "clips"), exist_ok=True)
    tls = {c: VS.cam_timeline(c) for c in ("cam1", "cam2")}
    ft = {}
    for _, r in K.iterrows():
        dst = os.path.join(PACK, "clips", f"{r.clip_id}.mp4")
        ft[r.clip_id] = VS.cut(r.camera, tls[r.camera], r.w0, r.w1, dst).tolist()
        print(r.order, r.clip_id, flush=True)
    json.dump(ft, open(os.path.join(HERE, "out", "vehicle_manual", "frame_times.json"), "w"))
    form = pd.DataFrame({"order": K.order, "clip_id": K.clip_id, "what_to_look_for": K.camera.map(WHAT),
                         "identifiable (yes/no)": "", "crossing_frame": "", "notes": ""})
    for L in ("Labeller1", "Labeller2"):
        form.to_csv(os.path.join(PACK, f"vehicle_form_{L}.csv"), index=False, encoding="utf-8-sig")
    open(os.path.join(PACK, "INSTRUCTIONS.txt"), "w", encoding="utf-8").write(INSTR)
    print("packet done:", len(K), "clips")


if __name__ == "__main__":
    main()
