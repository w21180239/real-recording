"""Mouse and keyboard input for Windows that moves like a person at the desk.

Planners (plan_move, plan_typing, ...) are pure and seedable. Hand plays plans through SendInput,
so the real system pointer moves and the app sees ordinary input.
"""
import ctypes
import ctypes.wintypes as wt
import json
import math
import os
import random
import subprocess
import tempfile
import threading
import time
from pathlib import Path

WINDOWS = os.name == "nt"  # elsewhere record_x11.py plays the plans
user32 = kernel32 = None
if WINDOWS:
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32")
    user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    ctypes.WinDLL("winmm").timeBeginPeriod(1)

TAG = 0x52524543  # dwExtraInfo on everything we send; input without it belongs to somebody else
TICK = 0.008
SHORT_MOVE = 120  # px; a shorter move is one stroke

# wpm is effective: first to last key, pauses and corrections included. mouse scales move durations.
SPEEDS = {"fast": {"wpm": 95, "mouse": 1.0}}
DEFAULT_SPEED = "fast"
ME = "me"  # like this machine's user: their recorded mouse strokes (strokes.py) and their profile

# What a personal profile changes (habits.py, learn_fit.py). For the mouse factors on the model below; this is the preset.
PLAIN = dict.fromkeys(("near", "far", "spread", "throw", "miss", "hit", "two", "bend", "skew", "dwell", "dwell_spread", "hold", "hold_spread"), 1)
# For typing the figures themselves: learn_fit.TYPING says what they are. These are the preset's, measured on 400 plans.
TYPED = {"wpm": 95, "fixes": 1.9, "redo": 0.11, "hold": 75, "hold_spread": 0.28, "overlap": 23, "word_start": 1.35, "rhythm": 0.4}


# --- planners ---------------------------------------------------------------------------------

def _clip(v, lo, hi):
    return max(lo, min(hi, v))


def _ease(u):
    """Minimum-jerk progress: still at both ends, fastest in the middle."""
    u = _clip(u, 0.0, 1.0)
    return u * u * u * (10 - 15 * u + 6 * u * u)


def _turn(a, b):
    """Angle from b to a, -pi to pi."""
    return math.remainder(a - b, 2 * math.pi)


def _odds(p, k):
    """The share p with its odds times k."""
    return p if k == 1 else k * p / (1 - p + k * p)


def plan_move(rng, x0, y0, x1, y1, size=40, scale=1.0, care=1.0, loose=False, habits=PLAIN):
    """[(seconds, x, y), ...]: one fast curved throw that lands beside the target, then none to two
    slower corrections. size: px across the target; small ones take longer and more corrections.
    scale multiplies durations, care divides the misses and the curve. loose: anywhere near (x1, y1) will do, so one
    unhurried stroke, now and then with a small drift at its end. habits: a profile's mouse part."""
    dx, dy = x1 - x0, y1 - y0
    dist = math.hypot(dx, dy)
    if dist < 2:
        return [(0.0, x0, y0), (TICK, x1, y1)]
    size, own = _clip(size, 12, 200), habits
    reach = _clip(math.log(dist / 250) / math.log(2.8), 0, 1)  # from 250 to 700 px the far factor takes over
    pace = own["near"] ** (1 - reach) * own["far"] ** reach
    if own["spread"] > 1:
        pace = max(min(pace, 0.5), pace * _clip(rng.lognormvariate(0, 0.3 * (own["spread"] - 1)), 0.75, 1.7))
    scale *= pace  # never under half the preset: the recorder then drops frames, and an eye loses the pointer
    # Distance is covered by going faster: past 500 px the throw takes no longer.
    first = 0.23 * min(1, dist / 500) ** 0.2 * _clip(rng.lognormvariate(0, 0.13 * min(1, own["spread"])), 0.75, 1.35) * own["throw"]
    small = _clip(1 - (size - 20) / 60, 0, 1)
    draw = rng.random()
    far = _clip((dist - 450) / 250, 0, 1)
    if loose or dist < SHORT_MOVE or draw < _odds((0.14 - 0.08 * small) * (1 - 0.85 * far), own["hit"]):
        fixes = 0  # a long throw seldom hits at once
    else:
        most = 0.80 - 0.14 * small
        fixes = 1 if draw < (most if own["two"] == 1 else 1 - _odds(1 - most, own["two"])) else 2
    ends, legs, t = [], [], 0.0
    if fixes:
        # The miss scatters around the target and grows with distance; most throws fall short.
        miss = _clip(0.14 * own["miss"] * rng.lognormvariate(0, 0.55) * dist / care, 8, min(0.3 * dist, 170 * max(1, own["miss"])))
        past = rng.random() < 0.15
        miss *= 0.5 if past else 1  # running past costs the way back, so it is kept smaller
        turn = math.atan2(dy, dx) + (0 if past else math.pi) + _clip(rng.gauss(0, 0.35), -0.6, 0.6)
        ends.append((x1 + miss * math.cos(turn), y1 + miss * math.sin(turn)))
        if fixes == 2:
            rest = _clip(rng.uniform(0.15, 0.35) * miss, 4, 40)
            turn += rng.gauss(0, 0.9) + (math.pi if rng.random() < 0.35 else 0)
            ends.append((x1 + rest * math.cos(turn), y1 + rest * math.sin(turn)))
    elif dist >= SHORT_MOVE:
        first *= 1.8 + 0.5 * far  # straight onto the target: the same throw with a longer brake
        if loose and rng.random() < 0.4:
            drift, turn = rng.uniform(8, 24), math.atan2(dy, dx) + rng.gauss(0, 0.7)
            ends.append((x1 - drift * math.cos(turn), y1 - drift * math.sin(turn)))
    ends.append((x1, y1))
    ax, ay, heading = x0, y0, 0.0
    for i, (bx, by) in enumerate(ends):
        span = math.hypot(bx - ax, by - ay)
        if i == 0:
            a, b = 0.0, first
            wide = max(1, own["bend"])
            bend = _clip(rng.gauss(0, 0.1 * own["bend"]), -0.19 * wide, 0.19 * wide) / care if dist >= SHORT_MOVE else rng.gauss(0, 0.02)
            skew = (rng.uniform(0.72, 0.92) if fixes else rng.uniform(0.56, 0.7)) * own["skew"]
            if len(ends) > 1:
                # Arc towards the side from which the correction continues, not away from it.
                swing = _turn(math.atan2(y1 - by, x1 - bx), math.atan2(by - ay, bx - ax))
                if abs(swing) < math.pi / 2 and bend * swing > 0:
                    bend = -bend
            heading = math.atan2(by - ay, bx - ax) - math.atan(math.pi * bend)
        else:
            # From overlapping the end of the stroke before to a short hesitation.
            a = t + (rng.uniform(-0.05, 0.16) if i == 1 else rng.uniform(-0.03, 0.06))
            corner = abs(_turn(math.atan2(by - ay, bx - ax), heading))
            # Somebody who seldom hits at once (hit under 1) also stops more clearly before correcting.
            stops = max(0, 1 - own["hit"])
            a += 0.06 * stops
            if i == 1 and (loose or 0.35 < corner < 2.4) and not (stops and rng.random() < stops):
                a = t - rng.uniform(0.3, 0.45) * first  # still moving: round the corner, do not stop in it
            b = a + (0.27 if i == 1 else 0.14) * rng.uniform(0.8, 1.25) + 0.022 * math.log2(1 + span / size)
            bend, skew = _clip(rng.gauss(0, 0.08), -0.16, 0.16), rng.uniform(0.75, 1.0)
        legs.append((a * scale, b * scale, bx - ax, by - ay, bend, skew, rng.uniform(0.75, 1.35)))
        ax, ay, t = bx, by, b
    total = legs[-1][1]
    out, n = [], max(2, math.ceil(total / TICK))
    for i in range(n + 1):
        t, x, y = total * i / n, x0, y0
        for a, b, lx, ly, bend, skew, apex in legs:
            s = _ease(_clip((t - a) / (b - a), 0, 1) ** skew)
            off = bend * math.sin(math.pi * s ** apex)
            x, y = x + lx * s - ly * off, y + ly * s + lx * off
        out.append((t, x, y))
    return out


def shape(points, still=40):
    """What a move looks like, from [(seconds, x, y), ...]: planned, logged or tracked in a video.
    ms, throw (ms until the speed falls under 12% of its peak), left (% of the distance still to go
    then), corrections, curve (largest sideways deviation, % of the distance), path (length /
    distance), peak (px/s), peak_at (% of the move)."""
    t0, t1, dt, j, pts = points[0][0], points[-1][0], 0.008, 0, []
    for i in range(int((t1 - t0) / dt) + 1):
        t = t0 + i * dt
        while j < len(points) - 2 and points[j + 1][0] < t:
            j += 1
        (ta, ax, ay), (tb, bx, by) = points[j], points[j + 1]
        u = _clip((t - ta) / (tb - ta), 0, 1)
        pts.append((ax + (bx - ax) * u, ay + (by - ay) * u))
    v = [math.dist(a, b) / dt for a, b in zip(pts, pts[1:])]
    for _ in range(2):  # single repeated frames and whole pixels are not pauses
        v = [(v[max(0, i - 1)] + 2 * v[i] + v[min(len(v) - 1, i + 1)]) / 4 for i in range(len(v))]
    live = [i for i, s in enumerate(v) if s >= still]
    if not live:
        return None
    a, b = live[0], live[-1] + 1
    v, pts = v[a:b], pts[a:b + 1]
    (ax, ay), (bx, by) = pts[0], pts[-1]
    dist = max(1.0, math.dist(pts[0], pts[-1]))
    top = max(range(len(v)), key=v.__getitem__)
    end = next((i for i in range(top, len(v)) if v[i] < 0.12 * v[top]), len(v))
    cuts = [0] + [i for i in range(1, len(v) - 1) if v[i - 1] >= v[i] < v[i + 1]] + [len(v)]
    i = 1
    while i < len(cuts) - 1:  # a stroke starts where the speed dips under 40% of both neighbours
        near = min(max(v[cuts[i - 1]:cuts[i] + 1]), max(v[cuts[i]:cuts[i + 1]]))
        if near < 80 or v[cuts[i]] > 0.4 * near:
            del cuts[i]
            i = 1
        else:
            i += 1
    side = max(abs((x - ax) * (by - ay) - (y - ay) * (bx - ax)) for x, y in pts) / dist
    return {"px": round(dist), "ms": round(len(v) * dt * 1000), "throw": round(end * dt * 1000),
            "left": round(100 * math.dist(pts[end], pts[-1]) / dist), "corrections": len(cuts) - 2,
            "curve": round(100 * side / dist, 1), "path": round(sum(map(math.dist, pts, pts[1:])) / dist, 2),
            "peak": round(v[top]), "peak_at": round(100 * top / len(v))}


def _about(rng, middle, sigma, lo, hi, wide):
    """Lognormal around middle, its spread and limits widened together."""
    if wide != 1:
        lo, hi = middle * (lo / middle) ** max(1, wide), middle * (hi / middle) ** max(1, wide)
    return _clip(rng.lognormvariate(math.log(middle), sigma * wide), lo, hi)


def pause_before_click(rng, scale=1.0, habits=PLAIN):
    return _about(rng, 0.11, 0.4, 0.055, 0.22, habits["dwell_spread"]) * scale * habits["dwell"]


def button_hold(rng, habits=PLAIN):
    return _about(rng, 0.083, 0.15, 0.055, 0.14, habits["hold_spread"]) * habits["hold"]


def plan_scroll(rng, notches):
    """[(seconds to wait, 1), ...] wheel notches in finger strokes: quick start, slower end, then a
    pause while the finger goes back. The last notches come singly, as the eye checks the place."""
    out, left, first = [], abs(notches), True
    while left:
        settle = not first and left <= 2
        burst = left if left <= 2 else min(left - 1, rng.choice((2, 3, 3, 4, 4, 5)))
        gap = rng.uniform(0.11, 0.2) if settle else rng.uniform(0.014, 0.026)
        for i in range(burst):
            out.append((gap if i else (0.0 if first else rng.uniform(0.3, 0.78)), 1))
            gap *= rng.uniform(1.05, 1.6)
        left, first = left - burst, False
    return out


def humantype_script():
    """human-typing 0.2.0, kept beside this file unchanged: the typing plans depend on its exact version."""
    return str(Path(__file__).resolve().with_name("humantype.mjs"))


def _one_finger(a, b):
    """The next key waits until this one is up: the same key again, or after Backspace."""
    return a["k"] == "back" or a["k"] == b["k"] and a.get("ch", "").lower() == b.get("ch", "").lower()


def set_pace(events, text, wpm, rng, habits=None):
    """Shorten the long pauses, then scale gaps and holds together until the text takes the time
    `wpm` says. One factor for both keeps the word rhythm and the rollover. habits: a profile's typing part."""
    mid = sorted(e["gap"] for e in events)[len(events) // 2]
    for e in events:
        if e["k"] in ("char", "back") and e["gap"] > 2 * mid:
            e["gap"] = 2 * mid + (e["gap"] - 2 * mid) * 0.25
    if habits:
        _own_rhythm(events, habits)
    typed = [e for e in events if e["k"] in ("char", "back")]
    if len(typed) == len(events) > 1:
        # Corrections count against the time of prose, and take extra time in a short value.
        keys = len(text) if len(text) >= 20 else len(events)
        want = (keys - 1) / 5 / (wpm * rng.uniform(0.97, 1.03)) * 60000
        factor = want / sum(e["gap"] for e in events[1:])
    else:
        factor = 72 / wpm  # one key, or with pastes: the usual factor for prose
    for e in typed:
        e["gap"] = max(22, e["gap"] * factor)
        e["hold"] = max(28, e["hold"] * factor if not habits else
                        habits["hold"] * (e["hold"] / MODEL_HOLD) ** (habits["hold_spread"] / TYPED["hold_spread"]))
    if habits:
        _own_overlap(events, habits, rng)
    for a, b in zip(events, events[1:]):
        if "hold" in a and _one_finger(a, b):
            a["hold"] = min(a["hold"], b["gap"] * 0.75)
    return events


# Of humantype.mjs at its own speed: median key hold and gap inside a word, and how its two error settings
# turn into corrections per 100 keys.
MODEL_HOLD, MODEL_GAP = 100, 140
SLIPS, WORDS = 94, 10.5


def _own_rhythm(events, habits):
    """The user's unevenness inside words and their wait at the start of one."""
    before = ""
    for e in events:
        ch = e.get("ch", "") if e["k"] == "char" else ""
        if before.isalpha() and ch.isalpha():
            e["gap"] = MODEL_GAP * (e["gap"] / MODEL_GAP) ** (habits["rhythm"] / TYPED["rhythm"])
        elif before == " " and ch.isalpha():
            e["gap"] *= habits["word_start"] / TYPED["word_start"]
        before = ch


def _own_overlap(events, habits, rng):
    """Let as many keys overlap the next one as the user does; those that nearly do come first."""
    pairs = [(a, b) for a, b in zip(events, events[1:]) if a["k"] == "char" and b["k"] == "char" and not _one_finger(a, b)]
    want = int(habits["overlap"] / 100 * (len(events) - 1) + rng.random())
    for i, (a, b) in enumerate(sorted(pairs, key=lambda p: p[1]["gap"] / p[0]["hold"])):
        if i < want and a["hold"] <= b["gap"]:
            a["hold"] = min(b["gap"] * rng.uniform(1.03, 1.3), 2 * habits["hold"])
        elif i >= want and a["hold"] > b["gap"]:
            a["hold"] = b["gap"] * rng.uniform(0.8, 0.98)


def plan_typing(text, seed, paste_code=False, wpm=SPEEDS[DEFAULT_SPEED]["wpm"], habits=None, **knobs):
    """Key events from human-typing, paced to an effective wpm: {k, ch|text, gap, hold}. Other knobs
    are its flags (typo, retype, think)."""
    own = {"typo": habits["fixes"] / SLIPS, "retype": habits["redo"] / WORDS} if habits else {}
    knobs = {"think": 0.01, **own, **knobs}
    body = text.rstrip("\n")  # the planner drops newlines at the end
    fd, name = tempfile.mkstemp(suffix=".txt")
    try:
        with open(fd, "w", encoding="utf-8", newline="") as f:
            f.write(body)
        cmd = ["node", humantype_script(), "plan", "--text-file", name, "--target", "browsermcp",
               "--newline", "enter", "--timeline", "--seed", str(seed), "--mode", "light" if paste_code else "off"]
        for k, v in knobs.items():
            cmd += [f"--{k}", str(v)]
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
    finally:
        os.unlink(name)
    if r.returncode:
        raise RuntimeError(f"humantype plan failed: {r.stderr.strip()}")
    events = json.loads(r.stdout)
    events = events["events"] if isinstance(events, dict) else events
    rng = random.Random(seed)
    events += [{"k": "char", "ch": "\n", "gap": rng.uniform(120, 260), "hold": rng.uniform(60, 100)} for _ in text[len(body):]]
    return set_pace(events, text, wpm, rng, habits)


# --- system input -----------------------------------------------------------------------------

class _Mouse(ctypes.Structure):
    _fields_ = [("dx", wt.LONG), ("dy", wt.LONG), ("data", wt.DWORD),
                ("flags", wt.DWORD), ("time", wt.DWORD), ("extra", ctypes.c_size_t)]


class _Key(ctypes.Structure):
    _fields_ = [("vk", wt.WORD), ("scan", wt.WORD), ("flags", wt.DWORD),
                ("time", wt.DWORD), ("extra", ctypes.c_size_t)]


class _Either(ctypes.Union):
    _fields_ = [("mi", _Mouse), ("ki", _Key)]


class _Input(ctypes.Structure):
    _fields_ = [("type", wt.DWORD), ("u", _Either)]


class _MouseHook(ctypes.Structure):
    _fields_ = [("pt", wt.POINT), ("data", wt.DWORD), ("flags", wt.DWORD),
                ("time", wt.DWORD), ("extra", ctypes.c_size_t)]


class _KeyHook(ctypes.Structure):
    _fields_ = [("vk", wt.DWORD), ("scan", wt.DWORD), ("flags", wt.DWORD),
                ("time", wt.DWORD), ("extra", ctypes.c_size_t)]


class _LastInput(ctypes.Structure):
    _fields_ = [("size", wt.UINT), ("time", wt.DWORD)]


if WINDOWS:
    _HOOKPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, wt.WPARAM, wt.LPARAM)
    user32.SetWindowsHookExW.argtypes = [ctypes.c_int, _HOOKPROC, ctypes.c_void_p, wt.DWORD]
    user32.SetWindowsHookExW.restype = ctypes.c_void_p
    user32.CallNextHookEx.argtypes = [ctypes.c_void_p, ctypes.c_int, wt.WPARAM, wt.LPARAM]
    user32.CallNextHookEx.restype = ctypes.c_ssize_t
    user32.UnhookWindowsHookEx.argtypes = [ctypes.c_void_p]
    user32.LoadKeyboardLayoutW.restype = ctypes.c_void_p
    user32.VkKeyScanExW.argtypes = [wt.WCHAR, ctypes.c_void_p]
    user32.VkKeyScanExW.restype = ctypes.c_short
    kernel32.GetModuleHandleW.restype = ctypes.c_void_p

LEFT_DOWN, LEFT_UP, WHEEL = 0x0002, 0x0004, 0x0800
KEY_UP, KEY_UNICODE = 0x0002, 0x0004
VK = {"shift": 0x10, "ctrl": 0x11, "alt": 0x12, "enter": 0x0D, "esc": 0x1B, "tab": 0x09, "back": 0x08,
      "end": 0x23, "home": 0x24, "left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28, "delete": 0x2E}
EXTENDED = {0x23, 0x24, 0x25, 0x26, 0x27, 0x28, 0x2E}


class SomebodyElse(RuntimeError):
    """A person or another program used the mouse or keyboard during the take."""


def idle_seconds():
    li = _LastInput(size=ctypes.sizeof(_LastInput))
    user32.GetLastInputInfo(ctypes.byref(li))
    return ((kernel32.GetTickCount() - li.time) & 0xFFFFFFFF) / 1000


def cursor():
    p = wt.POINT()
    user32.GetCursorPos(ctypes.byref(p))
    return p.x, p.y


def _sleep_until(t):
    while (left := t - time.perf_counter()) > 0:
        time.sleep(left if left < 0.002 else left - 0.001)


class Hand:
    """Plays plans. Use as a context manager: it watches for input that is not ours and releases
    every key and button on the way out."""
    vk = VK

    def __init__(self, seed=None, speed=DEFAULT_SPEED, habits=None, strokes=None):
        """For the speed "me". habits: a checked profile (habits.py); a part it lacks is the preset's. strokes: a
        file of recorded strokes (strokes.py), played instead of planning moves."""
        self.strokes = None
        if speed == ME and strokes:
            from strokes import Strokes
            self.strokes = Strokes(strokes)
        self.speed, self.t0 = SPEEDS[DEFAULT_SPEED if speed == ME else speed], time.perf_counter()
        habits = (speed == ME and habits) or {}
        self.mouse_habits, self.typing_habits = habits.get("mouse") or PLAIN, habits.get("typing")
        if self.typing_habits:
            self.speed = {**self.speed, "wpm": self.typing_habits["wpm"]}
        self.seed = random.SystemRandom().randrange(1 << 30) if seed is None else seed
        self.rng = random.Random(self.seed)
        self.down, self.button, self.at, self.foreign = {}, False, None, None
        self.bounds = None  # (left, top, right, bottom): a stray throw must not leave this screen
        self.us = user32.LoadKeyboardLayoutW("00000409", 0) if WINDOWS else None
        self.log = []  # what was played, for the take's report

    def __enter__(self):
        ready = threading.Event()
        self._thread = threading.Thread(target=self._watch, args=(ready,), daemon=True)
        self._thread.start()
        ready.wait(5)
        if not getattr(self, "_hooks", None) or not all(self._hooks):
            raise RuntimeError("could not install the input guard")
        return self

    def __exit__(self, *exc):
        for vk in list(self.down):
            self._key(vk, up=True)
        if self.button:
            self._mouse(LEFT_UP)
        user32.PostThreadMessageW(self._tid, 0x0012, 0, 0)  # WM_QUIT
        self._thread.join(2)

    def _watch(self, ready):
        def proc(struct, what):
            def call(code, w, l):
                if code >= 0 and ctypes.cast(l, ctypes.POINTER(struct)).contents.extra != TAG and not self.foreign:
                    self.foreign = what
                return user32.CallNextHookEx(None, code, w, l)
            return _HOOKPROC(call)

        procs = proc(_MouseHook, "mouse"), proc(_KeyHook, "keyboard")
        mod = kernel32.GetModuleHandleW(None)
        self._tid = kernel32.GetCurrentThreadId()
        self._hooks = [user32.SetWindowsHookExW(i, p, mod, 0) for i, p in zip((14, 13), procs)]
        ready.set()
        msg = wt.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            pass
        for h in self._hooks:
            if h:
                user32.UnhookWindowsHookEx(h)

    def check(self):
        if self.foreign:
            raise SomebodyElse(f"somebody else used the {self.foreign}; aborting the take")
        if self.at:
            x, y = cursor()
            if abs(x - self.at[0]) > 4 or abs(y - self.at[1]) > 4:
                raise SomebodyElse("the pointer is not where this script left it; aborting the take")

    def _send(self, inp):
        if user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(_Input)) != 1:
            raise RuntimeError("SendInput was blocked (locked desktop or an elevated window in front)")

    def _mouse(self, flags, x=0, y=0, data=0):
        self._send(_Input(0, _Either(mi=_Mouse(x, y, data & 0xFFFFFFFF, flags, 0, TAG))))
        if flags & (LEFT_DOWN | LEFT_UP):
            self.button = bool(flags & LEFT_DOWN)

    def put(self, x, y):
        x, y = round(x), round(y)
        if self.bounds:
            x, y = _clip(x, self.bounds[0], self.bounds[2] - 1), _clip(y, self.bounds[1], self.bounds[3] - 1)
        vx, vy, vw, vh = (user32.GetSystemMetrics(i) for i in (76, 77, 78, 79))
        self._mouse(0x0001 | 0x8000 | 0x4000, int(((x - vx) * 65536 + 32768) / vw),
                    int(((y - vy) * 65536 + 32768) / vh))
        self.at = (x, y)

    def _key(self, vk, up=False):
        scan = user32.MapVirtualKeyW(vk, 0)
        flags = (KEY_UP if up else 0) | (1 if vk in EXTENDED else 0)
        self._send(_Input(1, _Either(ki=_Key(vk, scan, flags, 0, TAG))))
        if up:
            self.down.pop(vk, None)
        else:
            self.down[vk] = True

    # --- mouse ---

    def wait(self, lo, hi=None):
        """Stay still for a while, still watching for other input."""
        end = time.perf_counter() + (lo if hi is None else self.rng.uniform(lo, hi))
        while time.perf_counter() < end:
            self.check()
            _sleep_until(min(end, time.perf_counter() + 0.05))

    def now(self):
        return time.perf_counter()  # this module's clock: a dry run swaps it for a faster one

    def note(self, k, **what):
        self.log.append({"k": k, "t": round(time.perf_counter() - self.t0, 3), **what})

    def move(self, x, y, size=40, slow=1.0, care=1.0, loose=False):
        self.check()
        x0, y0 = self.at or cursor()
        # With the button down people steer; that is planned. Everything else is a stroke once made by hand.
        real = self.strokes and care == 1 and self.strokes.move(self.rng, x0, y0, x, y, self.bounds, loose)
        plan = real[0] if real else plan_move(self.rng, x0, y0, x, y, size, self.speed["mouse"] * slow, care, loose, self.mouse_habits)
        self.follow(plan, **({"real": True} if real else {}))
        return real[1] if real else None

    def follow(self, plan, **what):
        self.note("move", **(shape(plan) or {}), **what)
        t0, late = time.perf_counter(), 0.0
        for t, px, py in plan:
            _sleep_until(t0 + t)
            self.check()
            if (round(px), round(py)) != self.at:
                self.put(px, py)
            late = max(late, time.perf_counter() - t0 - t)
        self.log[-1]["late"] = round(late * 1000)  # ms; the pointer stutters when the machine is busy

    def press(self):
        self.check()
        self._mouse(LEFT_DOWN)

    def release(self):
        self._mouse(LEFT_UP)

    def click(self, x, y, size=40, times=1):
        real = self.move(x, y, size)
        if real:
            self.wait(min(real["dwell"], 400) / 1000)
        else:
            self.wait(pause_before_click(self.rng, self.speed["mouse"], self.mouse_habits))
        self.note("click")
        for i in range(times):
            if i and self.strokes:
                self.wait(self.strokes.again(self.rng))
            elif i:
                self.wait(0.08, 0.14)
            self.press()
            time.sleep(_clip(real["hold"] / 1000, 0.04, 0.2) if real else button_hold(self.rng, self.mouse_habits))
            self.release()
        self.wait(0.08, 0.18)  # the hand does not leave in the same instant

    def drag(self, x0, y0, x1, y1, size=40, keys=()):
        """keys: modifiers held from before the press until after the release."""
        self.move(x0, y0, size)
        for name in keys:
            self._key(self.vk[name])
            self.wait(0.04, 0.1)
        self.wait(pause_before_click(self.rng, self.speed["mouse"], self.mouse_habits))
        self.press()
        self.wait(0.06, 0.12)
        self.move(x1, y1, size, slow=1.7, care=5)  # with the button down people steer: a wide curve would select other lines
        self.wait(0.1, 0.2)
        self.release()
        for name in reversed(keys):
            self.wait(0.03, 0.08)
            self._key(self.vk[name], up=True)
        self.wait(0.08, 0.18)

    def scroll(self, notches):
        """Positive scrolls down."""
        for gap, n in (self.strokes.scroll if self.strokes else plan_scroll)(self.rng, notches):
            self.wait(gap)
            self.check()
            self._mouse(WHEEL, data=-120 if notches > 0 else 120)
        self.wait(0.3, 0.5)  # the page glides to a stop

    # --- keyboard ---

    def _scan(self, ch):
        """Key code of a character on the US layout, plus 256 with Shift; -1 if it has no key."""
        return user32.VkKeyScanExW(ch, self.us)

    def _text(self, text):
        """Enter characters that have no key."""
        data = text.encode("utf-16-le")
        for i in range(0, len(data), 2):
            unit = int.from_bytes(data[i:i + 2], "little")
            for f in (KEY_UNICODE, KEY_UNICODE | KEY_UP):
                self._send(_Input(1, _Either(ki=_Key(0, unit, f, 0, TAG))))

    def hotkey(self, *names):
        """hotkey('ctrl', 's'): modifiers down first, up last."""
        vks = [self.vk.get(n) or self._scan(n) & 0xFF for n in names]
        self.check()
        for vk in vks:
            self._key(vk)
            time.sleep(self.rng.uniform(0.04, 0.1))
        for vk in reversed(vks):
            time.sleep(self.rng.uniform(0.02, 0.06))
            self._key(vk, up=True)

    def type(self, text, paste_code=False, fixes=None, **knobs):
        """Type text at the speed setting (wpm=... overrides it). fixes=(lo, hi) picks a plan whose number of corrections is in that range.
        The window must use the US layout (the recorder sets it)."""
        knobs = {"wpm": self.speed["wpm"], **knobs}
        for i in range(200):
            own = self.typing_habits
            if own and fixes and i > 20:  # the flow wants fewer slips than this user makes
                own = {**own, **{k: own[k] * 0.9 ** (i - 20) for k in ("fixes", "redo")}}
            events = plan_typing(text, self.rng.randrange(1 << 30), paste_code, habits=own, **knobs)
            n = sum(a["k"] != "back" and b["k"] == "back" for a, b in zip(events, events[1:]))
            if not fixes or fixes[0] <= n <= fixes[1]:
                break
        else:
            raise RuntimeError(f"no plan with {fixes} corrections in 200 tries")
        span = sum(e["gap"] for e in events[1:])
        self.note("type", chars=len(text), keys=len(events), fixes=n, ms=round(span),
                  wpm=round((len(text) - 1) / 5 / (span / 60000)) if span else 0)
        saved = None
        if any(e["k"] == "paste" for e in events):
            saved = _clipboard()
        try:
            self._play(self._strokes(events))
        finally:
            if saved is not None:
                _clipboard(saved)
        # The hand travels back to the mouse and shifts it a little on landing. After seconds of a
        # still pointer it also gives the capture a lead-in: without one the next throw often loses frames.
        self.wait(0.12, 0.22)
        if self.at:
            (x, y), turn, far = self.at, self.rng.uniform(0, 2 * math.pi), self.rng.uniform(4, 9)
            t0, span = time.perf_counter(), self.rng.uniform(0.22, 0.3)
            for i in range(1, 41):
                _sleep_until(t0 + span * i / 40)
                self.check()
                s = _ease(i / 40)
                to = round(x + far * math.cos(turn) * s), round(y + far * math.sin(turn) * s)
                if to != self.at:
                    self.put(*to)
        self.wait(0.03, 0.08)

    def _strokes(self, events):
        """Flatten events to [(ms, order, action, arg)] with Shift wrapped around capitals."""
        acts, t, shift_up = [], 0, None
        for i, e in enumerate(events):
            t += e["gap"]
            nxt = t + events[i + 1]["gap"] if i + 1 < len(events) else t + 10000
            if e["k"] == "paste":
                acts += [(t - min(1200, e["gap"] * 0.7), "clip", e["text"]), (t, "paste", None)]
                continue
            if e["k"] == "chunk":
                acts.append((t, "text", e["text"]))
                continue
            ch = {"back": "\b"}.get(e["k"]) or e["ch"]
            scan = -1 if ch in "\b\n" else self._scan(ch)
            vk = {"\b": self.vk["back"], "\n": self.vk["enter"]}.get(ch, scan & 0xFF)
            if ch not in "\b\n" and (scan == -1 or scan >> 8 not in (0, 1)):
                acts.append((t, "text", ch))
                continue
            acts += [(t, "down", vk), (t + e["hold"], "up", vk)]
            # Shift stays down across a run of capitals and is up before the next plain key.
            if scan != -1 and scan >> 8 == 1:
                if shift_up is None:
                    acts.append((t - min(e["gap"] * 0.55, self.rng.uniform(45, 110)), "down", self.vk["shift"]))
                shift_up = min(t + e["hold"] * self.rng.uniform(0.75, 1.15), nxt - 12)
                after = events[i + 1].get("ch", "") if i + 1 < len(events) else ""
                s = self._scan(after) if after and after != "\n" else 0
                if s == -1 or s >> 8 != 1:
                    acts.append((max(t + 8, shift_up), "up", self.vk["shift"]))
                    shift_up = None
        return sorted(acts, key=lambda a: a[0])

    def _play(self, acts):
        self.check()
        start = time.perf_counter() - min(0, acts[0][0] if acts else 0) / 1000
        for ms, act, arg in acts:
            due = start + ms / 1000
            while due - time.perf_counter() > 0.06:
                self.check()
                time.sleep(0.04)
            _sleep_until(due)
            self.check()
            if act == "down":
                if arg in self.down:  # same key again: let it go first
                    self._key(arg, up=True)
                self._key(arg)
            elif act == "up":
                if arg in self.down:
                    self._key(arg, up=True)
            elif act == "clip":
                _clipboard(arg)
            elif act == "paste":
                self.hotkey("ctrl", "v")
            else:
                self._text(arg)


def _clipboard(text=None):
    """Read the clipboard text, or replace it."""
    if not WINDOWS:
        cmd = ["xclip", "-selection", "clipboard", *(["-o"] if text is None else [])]
        # xclip stays behind to serve the text; with a pipe on stdout this call would wait for it.
        return subprocess.run(cmd, input=text, stdout=subprocess.PIPE if text is None else subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL, text=True, encoding="utf-8").stdout
    if text is None:
        cmd, data = "[Console]::OutputEncoding=[Text.Encoding]::UTF8; [Console]::Write((Get-Clipboard -Raw))", None
    else:
        cmd, data = "[Console]::InputEncoding=[Text.Encoding]::UTF8; Set-Clipboard -Value ([Console]::In.ReadToEnd())", text
    return subprocess.run(["pwsh", "-NoProfile", "-Command", cmd], input=data, capture_output=True,
                          text=True, encoding="utf-8", check=True).stdout
