"""Cut a capture to even frames in one pass: choose the grabs, encode them, and note what qc.py judges.

The capture is decoded once, and grabs equal to the one before are only compared. Doing this while the take
still runs would save its 7 s, but then the capture gets uneven and fast strokes lose frames (docs/en/BENCHMARKS.md).
"""
import math
import time
from collections import deque
from fractions import Fraction

import av
import cv2
import numpy as np

import track

SMALL = 480, 270
FULL = np.clip((np.arange(256) - 16) * 255 / 219, 0, 255).round().astype(np.uint8)  # video levels to full range
ENCODER = {"preset": "slow", "crf": "17"}


def flash(back, now, after, least=40):
    """Whether `now` shows something that the pictures on both sides do not, larger than a pointer."""
    if back is None or after is None or back is now or after is now:
        return False
    apart = (cv2.absdiff(now, back) > 16) & (cv2.absdiff(now, after) > 16) & (cv2.absdiff(after, back) < 8)
    return np.count_nonzero(apart) >= least


def picked(stream, start, fps, length, shrink):
    """(item, small picture) for each video frame: its nearest grab, or one since the frame before that caught
    a flash, which would be lost otherwise. stream gives (time, item, same as the one before) per grab."""
    window, back, small, before, k = deque(), None, None, None, 0  # window: the grab of the last frame and all since, with their flash

    def frames(until):
        nonlocal k
        while start + k / fps <= until and k < round(length * fps):
            lost = next((g for g in list(window)[1:-1] if g[2]), None) if k else None
            yield (lost or window[-1])[:2]
            while len(window) > 1:
                window.popleft()
            k += 1

    for t, item, same in stream:
        if before is not None:
            yield from frames((before + t) / 2)
        if not same:
            small = shrink(item)
        if window:  # whether the grab before is a flash is known only now
            window[-1][2] = flash(back, window[-1][1], small)
            back = window[-1][1]
        window.append([item, small, False])
        if not k and len(window) > 2:
            window.popleft()
        before = t
    if window:
        yield from frames(math.inf)


def planes(frame):
    """Y, U and V as arrays, without copying."""
    return [np.frombuffer(p, np.uint8).reshape(p.height, p.line_size)[:, :p.width] for p in frame.planes]


def equal(a, b):
    """Whether two planes are the same; eight pixels at a time where the width allows."""
    if a.shape[1] % 8 == 0:
        a, b = a.view(np.int64), b.view(np.int64)
    return np.array_equal(a, b)


def grabs(raw):
    """(time.time(), frame, same as the one before) for every grab. An equal grab comes as the earlier frame object."""
    last = offset = None
    with av.open(str(raw)) as box:
        box.streams.video[0].thread_type = "AUTO"
        for frame in box.decode(video=0):
            at = float(frame.pts * frame.time_base)
            if offset is None:  # ffmpeg stamps grabs with either clock, depending on its version
                offset = time.time() - time.monotonic() if at < 1e9 else 0.0
            same = last is not None and all(map(equal, planes(frame), planes(last)))
            if not same:
                last = frame
            yield at + offset, last, same


class Encoder:
    def __init__(self, path, w, h, fps):
        self.box = av.open(str(path), "w", options={"movflags": "+faststart"})
        self.stream = self.box.add_stream("libx264", rate=fps, options=ENCODER)
        self.stream.width, self.stream.height, self.stream.pix_fmt = w, h, "yuv420p"
        self.stream.codec_context.thread_type = "FRAME"  # the default, slices, is four times slower and twice as large
        self.base, self.n = Fraction(1, fps), 0

    def add(self, frame):
        frame.pts, frame.time_base, frame.pict_type = self.n, self.base, 0  # 0: the encoder decides
        self.n += 1
        self.box.mux(self.stream.encode(frame))

    def close(self):
        self.box.mux(self.stream.encode(None))
        self.box.close()


def doomed(raw, start, length, fps, trail, pace=1):
    """Seconds at which the capture paused for more than two frames while the pointer went on by more than 12 px: such
    a take has repeated frames for certain. Reads only the time stamps, so a lost take costs no cut."""
    with av.open(str(raw)) as box:
        at = sorted(float(p.pts * p.time_base) for p in box.demux(video=0) if p.pts is not None)
    offset = time.time() - time.monotonic() if at and at[0] < 1e9 else 0.0
    bad = []
    for a, b in zip(at, at[1:]):
        a, b = a + offset, b + offset
        if b - a > 2.2 / fps * pace and start <= a and b <= start + length * pace:
            way = [p[1:] for p in trail if a <= p[0] <= b]
            if len(way) > 1 and math.dist(way[0], way[-1]) > 12:
                bad.append(round((a - start) / pace, 2))
    return bad


def finish(raw, mp4, start, length, fps, w, h, shapes=None, trail=(), stills=(), pace=1):
    """Write mp4 and return the facts for qc.judge. start: time.time() of the first frame. shapes: cursor
    pictures, to follow the pointer. trail: (time, x, y) of its moves. stills: seconds at which a picture is kept.
    pace: how many times slower than the video it was played and captured."""
    trail = [(start + (t - start) / pace, *p) for t, *p in trail]
    save, at, gray = Encoder(mp4, w, h, fps), [], {}
    path = track.Follower(shapes) if shapes else None
    want = {min(round(t * fps), round(length * fps) - 1): t for t in stills}
    kept, changes, area, black, last, i, played = {}, [], np.zeros(SMALL[::-1], bool), 0, (None, None), 0, []
    alike = []  # per grab: nothing changed since the one before

    def gray_of(frame):
        if gray.get("of") is not frame:
            gray.update(of=frame, img=cv2.LUT(np.ascontiguousarray(planes(frame)[0]), FULL))
        return gray["img"]

    def noted():
        for t, *rest in grabs(raw):
            got = start + (t - start) / pace, *rest
            at.append(got[0])
            alike.append(got[2])
            yield got

    for k, (frame, small) in enumerate(picked(noted(), start, fps, length, lambda f: cv2.resize(gray_of(f), SMALL, interpolation=cv2.INTER_AREA))):
        save.add(frame)
        fresh = frame is not last[0]
        if fresh:
            black += bool(small.max() < 50 or small.std() < 2)
            if last[0] is not None:
                other = cv2.absdiff(small, last[1]) > 12
                area |= other
                changes.append((round(k / fps, 3), int(np.count_nonzero(other))))
        if path:
            while i < len(trail) and trail[i][0] <= start + k / fps:
                i += 1
            hint = tuple(trail[max(i - 1, 0)][1:]) if trail else None
            path.add(k / fps, gray_of(frame) if fresh else None, hint)
            played.append((hint, fresh))
        if k in want:
            kept[want[k]] = picture(frame)
        last = frame, small
    save.close()
    if not at or start < at[0]:
        raise RuntimeError("the capture does not hold the start of the take")
    at = np.array(at)
    inside = (at >= start) & (at <= start + length)
    gap = np.diff(at[inside]) * 1000
    lost = gap[~np.array(alike)[inside][1:]]  # a pause with the same picture on both sides cost nothing
    facts = {"seconds": round((k + 1) / fps, 2), "frames": k + 1, "black": int(black), "stills": kept, "changes": changes, "area": box_of(area, w, h),
             "grab": {"fps": round(1000 / float(gap.mean()), 1), "median": round(float(np.median(gap))),
                      "p99": round(float(np.percentile(gap, 99))), "max": round(float(gap.max())), "lost": round(float(lost.max())) if len(lost) else 0}}
    if path:
        points, hidden = path.done()
        facts.update(pointer_facts(points, hidden, np.array(trail, float) if trail else None, start, fps))
        facts["repeats"] += [(round(k / fps, 2), 1) for k in unseen_repeats(played, hidden, fps)]
    else:  # no cursor picture was ever on screen
        facts.update(repeats=[], moving=0, unseen=0, hidden=0)
    return facts


def unseen_repeats(played, hidden, fps):
    """Repeated frames that the tracker filled in, because it did not know the pointer's picture: the hand
    went on by more than 6 px around a frame that shows nothing new. played: (place of the hand, fresh) per frame."""
    def step(k):
        return math.dist(played[k][0], played[k - 1][0])
    return [k for k in (round(t * fps) for t in hidden)
            if 2 <= k < len(played) - 1 and played[k][0] and not played[k][1] and min(step(k - 1), step(k), step(k + 1)) > 6]


def picture(frame):
    y, u, v = map(np.ascontiguousarray, planes(frame))
    return cv2.cvtColor(np.vstack([y, u.reshape(-1, y.shape[1]), v.reshape(-1, y.shape[1])]), cv2.COLOR_YUV2BGR_I420)


def box_of(area, w, h):
    """(x, y, w, h) in full pixels around everything that changed."""
    if not area.any():
        return 0, 0, w, h
    ys, xs = np.flatnonzero(area.any(axis=1)), np.flatnonzero(area.any(axis=0))
    s = w / SMALL[0]
    return int(xs[0] * s), int(ys[0] * s), int((xs[-1] - xs[0] + 1) * s), int((ys[-1] - ys[0] + 1) * s)


def pointer_facts(points, hidden, trail, start, fps):
    """Repeated frames as track.py counts them, and in how many frames of a planned move the pointer was seen."""
    moving = set()
    live = [] if trail is None else trail[:, 0] - start
    for a, b in zip(range(len(live)), range(1, len(live))):
        if live[b] - live[a] < 0.05:  # the events of one move are 8 ms apart
            moving.add(round(live[b] * fps))
    missing = {round(t * fps) for t in hidden} & moving
    return {"repeats": [(round(m[0][0], 2), n) for m in track.moves(points) if (n := track.repeats(m))] if points else [],
            "moving": len(moving), "unseen": len(missing), "hidden": len(hidden),
            "travel": round(sum(math.dist(a[1:], b[1:]) for a, b in zip(points, points[1:]))) if points else 0}
