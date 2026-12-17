"""Record one flow with one seed against two builds and lay their key frames side by side.

  realrec pair flow.py --before http://... --after http://... --out pair [--seed 7] [recorder options]
  realrec pair --sheet before/take.json after/take.json --out sheet.png

Key frames are the flow's ui.mark(name) calls. A name present in both takes gives one row.
For a bug clip: the symptom shows on the left and is gone on the right.
One take per build, unchecked: a flow with BEFORE and AFTER given to realrec itself is checked and retried.
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np


def frame(video, t, width):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{max(0, t):.2f}", "-i", str(video), "-frames:v", "1",
                          "-vf", f"scale={width}:-2", "-f", "image2pipe", "-c:v", "png", "-"], capture_output=True).stdout
    if not raw:
        raise SystemExit(f"{video} has no frame at {t:.2f} s")
    return cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)


def sheet(left, right, out, names=("before", "after"), width=960):
    """left, right: (video, [[mark, seconds], ...])."""
    later, rows = dict(right[1]), []
    for mark, t in left[1]:
        if mark not in later:
            continue
        cells = []
        for who, video, at in (names[0], left[0], t), (names[1], right[0], later[mark]):
            img = frame(video, at, width)
            bar = np.full((34, img.shape[1], 3), 40, np.uint8)
            cv2.putText(bar, f"{who}: {mark[:60]}  {at:.1f} s", (8, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (255, 255, 255), 1, cv2.LINE_AA)
            cells.append(np.vstack([bar, img]))
        h = max(c.shape[0] for c in cells)
        rows.append(np.hstack([np.pad(c, ((0, h - c.shape[0]), (0, 8), (0, 0))) for c in cells]))
    if not rows:
        raise SystemExit("the takes share no mark: call ui.mark(name) in the flow")
    cv2.imencode(".png", np.vstack(rows))[1].tofile(str(out))
    print(f"SHEET {Path(out).resolve()} {len(rows)} rows")


def load(path):
    """(video, marks) of a take.json: the video is beside it, or it is in out/take/NAME and the video is out/NAME.mp4."""
    path = Path(path).resolve()
    video = path.with_name("take.mp4")
    if not video.exists():
        video = path.parents[2] / f"{path.parent.name}.mp4"
    return video, json.loads(path.read_text(encoding="utf-8"))["marks"]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("flow", nargs="?")
    ap.add_argument("--before")
    ap.add_argument("--after")
    ap.add_argument("--out", required=True)
    ap.add_argument("--seed", default="7")
    ap.add_argument("--sheet", nargs=2)
    ap.add_argument("--real-desktop", action="store_true", help="record with record.py, which TAKES OVER this PC's mouse and keyboard")
    args, rest = ap.parse_known_args()
    if args.sheet:
        return sheet(*map(load, args.sheet), args.out)
    if not (args.flow and args.before and args.after):
        ap.error("needs a flow, --before and --after")
    out = Path(args.out)
    recorder = "record.py" if args.real_desktop else "record_container.py"
    for name in "before", "after":
        cmd = [sys.executable, str(Path(__file__).with_name(recorder)), args.flow, "--out", str(out / name),
               "--seed", args.seed, "--url", getattr(args, name), *rest]
        if subprocess.run(cmd).returncode:
            raise SystemExit(f"the {name} take failed")
    sheet(load(out / "before/take.json"), load(out / "after/take.json"), out / "pair.png")


if __name__ == "__main__":
    main()
