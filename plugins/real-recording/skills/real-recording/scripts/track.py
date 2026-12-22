"""Measure a finished take from its frames: every pointer move and, on request, the typing speed.

  realrec track take.mp4 [more.mp4 ...] [--text X,Y,W,H --chars N --from S --to S]

Finds the system arrow, I-beam or hand in every frame. Per move it prints what human_input.shape
measures, how many frames show the pointer moving, and how many repeat the one before in
the middle of a fast stroke (seen as a stutter). --text is the box
(video px) where N characters were typed between two times; the speed counts first to last key.
Needs ffmpeg, opencv-python and numpy, and the take's cursors.npz: beside the video, or in take/ of the output folder.
Without that file it looks for the cursors of this Windows machine.
"""
import argparse
import ctypes
import math
import subprocess
from pathlib import Path

import cv2
import numpy as np

from human_input import shape

SHAPES = {"arrow": 32512, "beam": 32513, "hand": 32649}
SIZE = 32


def cursor_shapes():
    """{name: (gray image, mask, hotspot)} drawn by Windows itself over white and over black."""
    u, g = ctypes.WinDLL("user32"), ctypes.WinDLL("gdi32")
    P = ctypes.c_void_p
    for lib, name, args in ((u, "LoadCursorW", [P, P]), (u, "GetDC", [P]), (g, "CreateCompatibleDC", [P]),
                            (g, "CreateDIBSection", [P, P, ctypes.c_uint, P, P, ctypes.c_uint]), (g, "SelectObject", [P, P])):
        getattr(lib, name).restype, getattr(lib, name).argtypes = P, args
    u.DrawIconEx.argtypes = [P, ctypes.c_int, ctypes.c_int, P, ctypes.c_int, ctypes.c_int, ctypes.c_uint, P, ctypes.c_uint]
    u.GetIconInfo.argtypes = [P, P]
    u.LoadImageW.restype, u.LoadImageW.argtypes = P, [P, P, ctypes.c_uint, ctypes.c_int, ctypes.c_int, ctypes.c_uint]
    u.SetThreadDpiAwarenessContext.argtypes = [P]
    u.SetThreadDpiAwarenessContext(-1)  # the virtual display runs at 100%: 32 px cursors

    class Info(ctypes.Structure):
        _fields_ = [("icon", ctypes.c_int), ("x", ctypes.c_uint), ("y", ctypes.c_uint), ("mask", P), ("color", P)]

    head = np.array([40, SIZE, -SIZE, 1 | 32 << 16, 0, 0, 0, 0, 0, 0], np.int32)
    out = {}
    for name, ident in SHAPES.items():
        cur, shots = u.LoadCursorW(None, ident), []
        for fill in (255, 0):
            dc, bits = g.CreateCompatibleDC(None), P()
            bmp = g.CreateDIBSection(dc, head.ctypes.data, 0, ctypes.byref(bits), None, 0)
            g.SelectObject(dc, bmp)
            px = np.ctypeslib.as_array(ctypes.cast(bits, ctypes.POINTER(ctypes.c_uint8)), (SIZE, SIZE, 4))
            px[:] = fill
            u.DrawIconEx(dc, 0, 0, cur, 0, 0, 0, None, 3)
            g.GdiFlush()
            shots.append(px[:, :, :3].mean(axis=2))
        info = Info()
        u.GetIconInfo(cur, ctypes.byref(info))
        white, black = shots
        # Solid pixels look the same on both; the I-beam inverts, so there take what changed on white.
        mask = (white < 200) | (np.abs(white - black) < 40)
        mask = cv2.dilate(mask.astype(np.uint8), np.ones((3, 3), np.uint8))
        out[name] = (white.astype(np.uint8), mask.astype(np.float32), (info.x, info.y))
    return out


def saved_shapes(path):
    """The cursors a Linux take left in cursors.npz beside it, in the same form."""
    return shapes_of(np.load(path))


def shapes_of(pictures):
    out = {}
    for name, argb in pictures.items():
        hx, hy, _ = name.split(",")
        argb = argb[:SIZE, :SIZE]
        alpha = (argb >> 24).astype(np.float32) / 255
        gray = sum((argb >> s & 255).astype(np.float32) for s in (0, 8, 16)) / 3
        img, mask = np.zeros((SIZE, SIZE), np.uint8), np.zeros((SIZE, SIZE), np.float32)
        h, w = argb.shape
        img[:h, :w], mask[:h, :w] = gray.clip(0, 255), alpha > 0.9
        if mask.sum() > 20:
            out[name] = (img, mask, (int(hx), int(hy)))
    return out


def frames(path, crop=None, start=0.0, length=None):
    probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries",
                            "stream=width,height,r_frame_rate", "-of", "csv=p=0", path], capture_output=True, text=True).stdout
    w, h, rate = probe.strip().split(",")[:3]
    w, h, fps = int(w), int(h), float(rate.split("/")[0]) / float(rate.split("/")[1])
    vf = []
    if crop:
        x, y, w, h = crop
        vf = ["-vf", f"crop={w}:{h}:{x}:{y}"]
    cmd = ["ffmpeg", "-v", "error", "-ss", str(start), "-i", path, *(["-t", str(length)] if length else []), *vf,
           "-f", "rawvideo", "-pix_fmt", "gray", "-"]
    with subprocess.Popen(cmd, stdout=subprocess.PIPE) as p:
        i = 0
        while len(buf := p.stdout.read(w * h)) == w * h:
            yield start + i / fps, np.frombuffer(buf, np.uint8).reshape(h, w)
            i += 1


def find(img, shapes, near, reach):
    """Best match (error, x, y) of any cursor shape, inside `reach` px of `near` or anywhere."""
    best = (1e9, 0, 0)
    pad = cv2.copyMakeBorder(img, SIZE, SIZE, SIZE, SIZE, cv2.BORDER_REPLICATE)
    for tmpl, mask, (hx, hy) in shapes.values():
        ox = oy = 0
        part = pad
        if near:
            ox = max(0, int(near[0]) + SIZE - hx - reach)
            oy = max(0, int(near[1]) + SIZE - hy - reach)
            part = pad[oy:oy + 2 * reach + SIZE, ox:ox + 2 * reach + SIZE]
        if min(part.shape) < SIZE:
            continue
        err = cv2.matchTemplate(part, tmpl, cv2.TM_SQDIFF, mask=mask) / (mask.sum() * 255 * 255)
        low, _, at, _ = cv2.minMaxLoc(np.nan_to_num(err, nan=1e9, posinf=1e9))
        if low < best[0]:
            best = (low, at[0] + ox - SIZE + hx, at[1] + oy - SIZE + hy)
    return best


class Follower:
    """Where the pointer is, picture by picture. done() fills the frames that hid it with a place in between."""

    def __init__(self, shapes, limit=0.03):
        self.shapes, self.limit, self.at, self.out, self.shape = shapes, limit, None, [], None

    def add(self, t, img, hint=None):
        """img None: same picture as before. hint: (x, y) where the pointer should be, tried first."""
        limit = self.limit
        if img is None and self.out:
            self.out.append((t, *self.out[-1][1:]))
            return
        best = (1e9, 0, 0)
        if hint is not None:  # the picture that fitted last mostly fits again, then the others need no look
            for name in sorted(self.shapes, key=lambda n: n != self.shape):
                got = find(img, {name: self.shapes[name]}, hint, 40)
                if got[0] < best[0]:
                    best, self.shape = got, name
                if best[0] <= limit / 2:
                    break
        if best[0] > limit / 2:
            other = find(img, self.shapes, self.at, 12) if self.at else (1e9, 0, 0)
            best = min(best, other)
        if best[0] > limit / 2:
            far = find(img, self.shapes, self.at, 220) if self.at else best
            best = far if far[0] <= limit else best
        # Over text the I-beam matches less well: near the last place accept more.
        ok = 2.5 * limit if self.at else limit
        if best[0] > ok and hint is None:
            best, ok = find(img, self.shapes, None, 0), limit
        if best[0] <= ok:
            self.at = best[1:]
        self.out.append((t, *self.at) if best[0] <= ok else (t, None, None))

    def done(self):
        """([(seconds, x, y)], seconds of the frames without a pointer)."""
        out, hidden = self.out, [p[0] for p in self.out if p[1] is None]
        seen = [i for i, p in enumerate(out) if p[1] is not None]
        if not seen:
            return [], hidden
        for a, b in zip([seen[0], *seen], [*seen, seen[-1]]):
            for i in range(a + 1, b):
                u = (i - a) / (b - a)
                out[i] = (out[i][0], *(out[a][k] + (out[b][k] - out[a][k]) * u for k in (1, 2)))
        return out[seen[0]:seen[-1] + 1], hidden


def track(path, limit=0.03):
    """[(seconds, x, y)] and how many frames hid the pointer; those get a place in between."""
    at = Path(path)
    kept = next((p for p in (at.with_name("cursors.npz"), at.parent / "take" / at.stem / "cursors.npz") if p.exists()), None)
    if not kept and not hasattr(ctypes, "WinDLL"):
        raise SystemExit(f"no cursors.npz for {path}: keep the clip in its output folder, beside take/")
    follower, last = Follower(saved_shapes(kept) if kept else cursor_shapes(), limit), None
    for t, img in frames(path):
        follower.add(t, None if last is not None and np.array_equal(img, last) else img)
        last = img
    points, hidden = follower.done()
    if not points:
        raise SystemExit("no pointer found: was the take recorded with this cursor scheme?")
    return points, len(hidden)


def moves(points, quiet=0.15, least=12):
    """Split a track where the pointer rests longer than a stop inside a move."""
    cuts, cur, still = [], [], 0.0
    for a, b in zip(points, points[1:]):
        if math.hypot(b[1] - a[1], b[2] - a[2]) >= 1:
            cur = cur or [a]
            cur.append(b)
            still = 0.0
        elif cur:
            cur.append(b)
            still += b[0] - a[0]
            if still > quiet:
                cuts.append(cur)
                cur, still = [], 0.0
    cuts += [cur] if cur else []
    return [c for c in cuts if math.hypot(c[-1][1] - c[0][1], c[-1][2] - c[0][2]) >= least]


def repeats(move):
    """Frames that stand still between two steps of more than 6 px: the capture missed an update."""
    s = [math.hypot(b[1] - a[1], b[2] - a[2]) for a, b in zip(move, move[1:])]
    return sum(s[i] < 1 and s[i - 1] > 6 and s[i + 1] > 6 for i in range(1, len(s) - 1))


def typing(path, box, t0, t1):
    """Times of the frames where text changed in the box; a blinking caret is too narrow to count."""
    prev, hits = None, []
    for t, img in frames(path, box, t0, t1 - t0):
        img = img.astype(np.int16)
        if prev is not None:
            cols = np.flatnonzero((np.abs(img - prev) > 60).any(axis=0))
            if len(cols) > 3 and cols[-1] - cols[0] < 200:
                hits.append(t)
        prev = img
    return hits


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video", nargs="+")
    ap.add_argument("--text")
    ap.add_argument("--chars", type=int)
    ap.add_argument("--from", dest="t0", type=float, default=0)
    ap.add_argument("--to", dest="t1", type=float, default=1e4)
    args = ap.parse_args()
    if args.text and len(args.video) > 1:
        ap.error("--text takes one video")
    names = ("px", "ms", "throw", "left", "corrections", "curve", "path", "peak", "peak_at")
    totals = []
    for video in args.video:
        points, lost = track(video)
        found = moves(points)
        print(f"{video}: frames {len(points)}, pointer not found in {lost}")
        print("  at s frames repeats" + "".join(f"{n:>{len(n) + 3}}" for n in names))
        for m in found:
            if got := shape(m):
                seen = sum(a[1:] != b[1:] for a, b in zip(m, m[1:]))
                print(f"{m[0][0]:6.2f}{seen:7}{repeats(m):8}" + "".join(f"{got[n]:>{len(n) + 3}}" for n in names))
        totals.append((sum(map(repeats, found)), video))
    for n, video in sorted(totals):
        print(f"REPEATED FRAMES {n}  {video}")
    if args.text:
        hits = typing(args.video[0], [int(v) for v in args.text.split(",")], args.t0, args.t1)
        span = hits[-1] - hits[0]
        print(f"typing {hits[0]:.2f}-{hits[-1]:.2f} s, {args.chars} characters, "
              f"{(args.chars - 1) / 5 / (span / 60):.0f} wpm effective")


if __name__ == "__main__":
    main()
