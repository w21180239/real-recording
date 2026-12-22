"""The user's own recorded hand movements, played again: what `--speed me` moves with.

A planner that is fitted to somebody still draws the same smooth curves every time, and a classifier tells
them from the real hand at once (realrec blind). So a move is not computed here. One recorded move of
about the same length and direction is taken, mirrored where that brings it closer, and the few pixels that are
missing at its end are spread along the way. Timing, corrections, tremor and the click stay as they were made.

`build` cuts what `realrec learn` recorded into strokes: relative positions and times only, no place on the screen, no date.
The file stays beside the log. A recording container gets a copy and is deleted with it.
"""
import gzip
import hashlib
import json
import math
import os
from pathlib import Path

NAME = "strokes.json.gz"
REST = 160            # ms without movement that separates two moves
LEFT_DOWN, LEFT_UP = 1, 2
ENOUGH = 200          # clicks from which a take of one minute does not repeat a stroke
POOL = 12             # the closest strokes, of which one is drawn
LENGTH, ANGLE = 0.12, 0.35  # log of the length ratio, and rad, that count as equally far off
FLIPS = (1, 1), (1, -1), (-1, 1), (-1, -1)


# --- cutting the log ----------------------------------------------------------------------------

def _stroke(track):
    """[[ms, dx, dy], ...] from the last rest on; None for a search or a change of mind."""
    i = len(track) - 1
    while i > 0 and track[i][0] - track[i - 1][0] < REST:
        i -= 1
    track = track[i:]
    if len(track) < 4:
        return None
    t0, x0, y0 = track[0]
    pts = [[0, 0, 0]]
    for a, b in zip(track, track[1:]):
        if b[0] - a[0] > 24:  # it stood still, then moved
            pts.append([b[0] - 8 - t0, a[1] - x0, a[2] - y0])
        if b[0] - t0 <= pts[-1][0]:
            pts.pop()  # imported logs can hold several samples in one ms
        pts.append([b[0] - t0, b[1] - x0, b[2] - y0])
    far, way = math.hypot(*pts[-1][1:]), sum(math.dist(a[1:], b[1:]) for a, b in zip(pts, pts[1:]))
    return pts if pts[0][0] == 0 and far >= 20 and way < 1.35 * far and pts[-1][0] < 2000 else None


def cut(rows):
    """Strokes of one segment. rows: (gap ms or None, x, y, device, button flags, wheel), as learn_log.rows gives."""
    got = {"click": [], "free": [], "wheel": [], "double": []}
    t, track, down, up, dev0, wheel = 0, [], None, None, None, None
    for gap, x, y, dev, buttons, notch in rows:
        t += gap or 0
        if gap and gap > 2000 and track and not down and (pts := _stroke(track)):
            got["free"].append({"p": pts})  # moved, then rested long
        if gap is None or gap > 2000 or dev != dev0:
            track, down, up, wheel, dev0 = [], None, None, None, dev
        if notch:
            way = 1 if notch < 32768 else -1
            if wheel and wheel[0] == way and t - wheel[1] < 3000:
                since = t - wheel[1]
                if since < 200:
                    wheel[2].append(since)
                else:
                    got["wheel"].append(wheel[2])
                    wheel[2] = [since]
            else:
                if wheel and wheel[2]:
                    got["wheel"].append(wheel[2])
                wheel = [way, t, [0]]
            wheel[1] = t
        if down and buttons & LEFT_UP:
            if math.dist(down[1:3], (x, y)) < 4:
                if down[3]:
                    got["click"].append({"p": down[3], "dwell": down[0] - down[4], "hold": t - down[0]})
                up = t
            else:
                up = None  # a drag
            track, down = [], None
        if track and (x, y) != track[-1][1:] and t - track[-1][0] >= 300:
            if pts := _stroke(track):
                got["free"].append({"p": pts})
            track = []
        if not down and (not track or (x, y) != track[-1][1:]):
            track.append((t, x, y))
        if buttons & LEFT_DOWN:
            if up is not None and 30 <= t - up < 200:
                got["double"].append(t - up)
            down = t, x, y, _stroke(track), track[-1][0] if track else t
    if wheel and wheel[2]:
        got["wheel"].append(wheel[2])
    return got


def build(home, out=None):
    """Path of the strokes file of a mouse log, made again only when the log has new segments. None without a log."""
    import learn_log as ml
    home, paths = Path(home), [s[0] for s in ml.segments(Path(home))]
    if not paths:
        return None
    out = Path(out or home / NAME)
    ident = hashlib.sha256(("2 " + " ".join(p.name for p in paths)).encode()).hexdigest()[:12]
    try:
        if json.loads(gzip.decompress(out.read_bytes()))["id"] == ident:
            return out
    except (OSError, ValueError, KeyError, EOFError):
        pass
    all_ = {"click": [], "free": [], "wheel": [], "double": []}
    for p in paths:
        for kind, found in cut(ml.rows(ml.read_text(p))).items():
            all_[kind] += found
    tmp = out.with_suffix(".tmp")
    tmp.write_bytes(gzip.compress(json.dumps({"id": ident, **all_}, separators=(",", ":")).encode(), 6))
    os.replace(tmp, out)
    return out


def find():
    """This machine's strokes, up to date, or None: nothing recorded, or too little."""
    import habits
    path = build(habits.folder()) if habits.folder().is_dir() else None
    try:
        return path and Strokes(path) and path
    except RuntimeError:
        return None


# --- playing them -------------------------------------------------------------------------------

def fit(pts, flip, dx, dy):
    """The stroke in seconds, ending exactly at (dx, dy). Nearly the same way: the difference is spread along it,
    which leaves every wobble as it was. Otherwise it is turned and scaled as a whole."""
    fx, fy = flip
    ex, ey = pts[-1][1] * fx, pts[-1][2] * fy
    far = ex * ex + ey * ey
    k, turn = math.hypot(dx, dy) / math.sqrt(far), math.remainder(math.atan2(dy, dx) - math.atan2(ey, ex), 2 * math.pi)
    if abs(turn) < 0.5 and 0.7 < k < 1.4:
        def place(x, y):
            u = max(0.0, min(1.2, (x * ex + y * ey) / far))
            return x + (dx - ex) * u, y + (dy - ey) * u
    else:
        c, s = k * math.cos(turn), k * math.sin(turn)

        def place(x, y):
            return c * x - s * y, s * x + c * y
    out = [(t / 1000, *place(x * fx, y * fy)) for t, x, y in pts]
    return out[:-1] + [(out[-1][0], dx, dy)]


class Strokes:
    """Draws from the file. A stroke comes once per take, as long as there are others."""

    def __init__(self, path):
        got = json.loads(gzip.decompress(Path(path).read_bytes()))
        self.id, self.click, self.free, self.wheel, self.double = (got[k] for k in ("id", "click", "free", "wheel", "double"))
        if len(self.click) < ENOUGH:
            raise RuntimeError(f"only {len(self.click)} recorded clicks, {ENOUGH} are needed")
        self.used = set()
        for s in (*self.click, *self.free):
            s["far"], s["to"] = math.hypot(*s["p"][-1][1:]), s["p"][-1][1:]

    def move(self, rng, x0, y0, x1, y1, bounds=None, loose=False):
        """([(seconds, x, y), ...], the recorded stroke), or None: too short, or nothing alike fits on the screen."""
        dx, dy = x1 - x0, y1 - y0
        far = math.hypot(dx, dy)
        if far < 15:
            return None
        way, near = math.atan2(dy, dx), []
        for s in self.free if loose else self.click:
            off = abs(math.log(s["far"] / far)) / LENGTH
            if off > 6 or id(s) in self.used:
                continue
            near += [(off + abs(math.remainder(math.atan2(s["to"][1] * f[1], s["to"][0] * f[0]) - way, 2 * math.pi)) / ANGLE, i, s, f)
                     for i, f in enumerate(FLIPS)]
        near.sort(key=lambda n: n[:2])
        near = near[:POOL * 3]
        while near:
            _, _, s, flip = near.pop(rng.randrange(min(POOL, len(near))))
            plan = [(t, x0 + x, y0 + y) for t, x, y in fit(s["p"], flip, dx, dy)]
            if not bounds or all(bounds[0] <= x < bounds[2] and bounds[1] <= y < bounds[3] for _, x, y in plan):
                self.used.add(id(s))
                return plan, s
        return None

    def fidget(self, rng, x0, y0, bounds, reach=(20, 130)):
        """A small move without a purpose, as recorded, or None."""
        small = [s for s in self.free if reach[0] <= s["far"] <= reach[1] and id(s) not in self.used]
        for s in rng.sample(small, min(6, len(small))):
            plan = [(t / 1000, x0 + x, y0 + y) for t, x, y in s["p"]]
            if all(bounds[0] <= x < bounds[2] and bounds[1] <= y < bounds[3] for _, x, y in plan):
                self.used.add(id(s))
                return plan
        return None

    def scroll(self, rng, notches):
        """[(seconds to wait, 1), ...], recorded wheel strokes one after the other. Like human_input.plan_scroll."""
        out, left = [], abs(notches)
        while left:
            stroke = rng.choice(self.wheel)[:left]
            first = 0.0 if not out else (stroke[0] or rng.uniform(300, 900)) / 1000
            out += [(min(first, 1.4), 1), *((gap / 1000, 1) for gap in stroke[1:])]
            left -= len(stroke)
        return out

    def again(self, rng):
        """Seconds between the two clicks of a double click."""
        return rng.choice(self.double) / 1000 if len(self.double) >= 10 else rng.uniform(0.06, 0.1)
