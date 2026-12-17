"""From the log to a profile: measure the user, move each figure from the preset towards them, find planner numbers that give it.

Everything here is arithmetic on files; it runs on any system. Log and planner are measured by the same
code, so a bias of the measuring is in both and cancels out.

How far a figure moves: n / (n + K) of the way, n being what was seen of it. K is the number of moves or keys at
which the user's own value and the preset count the same.
"""
import json
import math
import random
import statistics
from pathlib import Path

import habits
import human_input as hi
import learn_log as ll

REST = 220                # ms without movement that separates two moves
NEAR = 450                # px; shorter moves are near, longer ones far
K_MOVES, K_KEYS = 60, 1500
MIN_MOVES, MIN_TYPED = 30, 1000   # less than this makes no profile
DRAWS = 500, 1500         # planned moves per round while searching, and at the end
BAND = 10                 # moves a distance band needs
# Figure: (what it is called, what is added before the logarithm, lowest, highest). Added: small shares differ in points, not in times.
MOVING = {"near": ("move under 450 px, ms", 0, 330, 1100), "far": ("move over 450 px, ms", 0, 370, 1300),
          "spread": ("spread of the move time, %", 5, 8, 50), "throw": ("first throw, % of the move", 0, 26, 90),
          "left": ("left after the throw, %", 3, 1, 30), "hit": ("moves without correction, %", 10, 5, 80),
          "two": ("moves with 2 or more, %", 10, 0, 35), "curve": ("largest deviation, %", 1, 1, 14),
          "peak_at": ("fastest at, % of the move", 0, 8, 55), "dwell": ("pause before a click, ms", 0, 60, 350),
          "dwell_spread": ("spread of that pause, %", 5, 12, 70), "hold": ("button held, ms", 0, 55, 150),
          "hold_spread": ("spread of that hold, %", 5, 7, 40)}
TYPING = {"wpm": ("typing, words per minute", 0), "fixes": ("slips fixed per 100 keys", 1), "redo": ("words deleted per 100 keys", 0.5),
          "hold": ("key held, ms", 0), "hold_spread": ("spread of that hold", 0.05), "overlap": ("keys that overlap, %", 10),
          "word_start": ("word start / inside a word", 0), "rhythm": ("unevenness inside a word", 0.05)}
# Which planner factor makes a figure, and how it reacts: 1 in proportion, -1 the other way, "odds" for shares.
REACTS = {"near": ("near", 1), "far": ("far", 1), "spread": ("spread", 1), "throw": ("throw", 1), "left": ("miss", 1), "hit": ("hit", "odds"),
          "two": ("two", "odds"), "curve": ("bend", 1), "peak_at": ("skew", 1), "dwell": ("dwell", 1), "dwell_spread": ("dwell_spread", 1),
          "hold": ("hold", 1), "hold_spread": ("hold_spread", 1)}


def spread(values):
    """Robust standard deviation, from the quartiles."""
    q = statistics.quantiles(values, n=4)
    return (q[2] - q[0]) / 1.349


# --- mouse ------------------------------------------------------------------------------------------

def aimed(text):
    """{mouse|touchpad: [move]} of one segment. An aimed move ends in a left click and starts after the last rest."""
    kinds = {int(line[1:].split()[0]): line.split()[1] for line in text.splitlines() if line[0] == "@"}
    out, t, track, pressed = {k: [] for k in kinds.values()}, 0, [], None
    for gap, x, y, dev, buttons, _ in ll.rows(text):
        t += gap or 0
        if gap is None or gap > 2000 or track and track[-1][3] != dev:
            track, pressed = [], None
        if pressed and buttons & 2:  # released: a click, unless it became a drag
            if math.dist(pressed[0][1:3], (x, y)) < 4 and (m := measure(pressed[1], pressed[0][0])):
                out[kinds[dev]].append({**m, "hold": t - pressed[0][0]})
            track, pressed = [], None
        if not track or (x, y) != track[-1][1:3]:
            track.append((t, x, y, dev))
        if buttons & ll.LEFT_DOWN:
            pressed = (t, x, y), track[:]
    return out


def measure(track, click):
    """human_input.shape() of the last move in the track, and the pause until the click; None if it was no direct move."""
    i = len(track) - 1
    while i > 0 and track[i][0] - track[i - 1][0] < REST:
        i -= 1
    pts = [track[i][:3]] if track else []
    for a, b in zip(track[i:], track[i + 1:]):
        if b[0] - a[0] > 24:
            pts.append((b[0] - ll.TICK_MS, *a[1:3]))  # it stood still, then moved
        if b[0] <= pts[-1][0]:
            continue
        pts.append(b[:3])
    if len(pts) < 8 or math.dist(pts[0][1:], pts[-1][1:]) < 150:
        return None
    got = hi.shape([(p[0] / 1000, *p[1:]) for p in pts])
    direct = got and got["path"] < 1.35 and got["ms"] < 3000  # no search or change of mind on the way
    return {**got, "dwell": click - pts[-1][0]} if direct else None


def planned(distances, factors=hi.PLAIN, n=1500, seed=1):
    """The same distances through the planner, seen as the recorder would see them: whole pixels, every 8 ms."""
    rng, out = random.Random(seed), []
    for _ in range(n):
        one = random.Random(rng.random())  # a factor that draws more numbers must not change the moves after it
        d, a = one.choice(distances), one.uniform(0, 2 * math.pi)
        track = []
        for t, x, y in hi.plan_move(one, 0, 0, d * math.cos(a), d * math.sin(a), one.uniform(20, 80), habits=factors):
            if not track or (round(x), round(y)) != track[-1][1:3]:
                track.append((round(t * 1000), round(x), round(y)))
        rests = random.Random(rng.random())
        dwell, hold = hi.pause_before_click(rests, habits=factors) * 1000, hi.button_hold(rests, factors) * 1000
        if m := measure(track, track[-1][0] + dwell):
            out.append({**m, "hold": hold})
    return out


def moving(moves):
    """The figures of a list of moves; None for a distance band with too few."""
    col = lambda k: [m[k] for m in moves]
    bands = [[m["ms"] for m in moves if (m["px"] >= NEAR) == far] for far in (False, True)]
    mid = [statistics.median(b) if len(b) >= BAND else None for b in bands]
    off = [math.log(v / m) for b, m in zip(bands, mid) if m for v in b]
    log = lambda k: [math.log(max(1, v)) for v in col(k)]
    return {"near": mid[0], "far": mid[1], "spread": 100 * spread(off), "throw": statistics.median(100 * m["throw"] / m["ms"] for m in moves),
            "left": statistics.fmean(sorted(col("left"))[len(moves) // 4:len(moves) - len(moves) // 4]),  # whole numbers: the middle half's mean
            "hit": 100 * statistics.fmean(c == 0 for c in col("corrections")), "two": 100 * statistics.fmean(c >= 2 for c in col("corrections")),
            "curve": statistics.median(col("curve")), "peak_at": statistics.median(col("peak_at")),
            "dwell": statistics.median(col("dwell")), "dwell_spread": 100 * spread(log("dwell")),
            "hold": statistics.median(col("hold")), "hold_spread": 100 * spread(log("hold"))}


def factors_for(want, distances, rounds=10):
    """Planner factors whose moves have the figures `want`. Same draws every round, so it converges."""
    now, best = dict(hi.PLAIN), None
    for i in range(rounds):
        last = i >= rounds - 3
        got = moving(planned(distances, now, DRAWS[last]))
        off = apart(got, want, MOVING)
        if last and (best is None or off < best[0]):
            best = off, dict(now), got
        for figure, (factor, how) in REACTS.items():
            if want[figure] is None or got[figure] is None:
                continue
            lo, up = habits.MOUSE[factor]
            if how == "odds":
                odds = lambda p: max(p, 0.5) / (100 - min(p, 99.5))
                step = (odds(want[figure]) / odds(got[figure])) ** 0.7
            else:
                add = MOVING[figure][1]
                step = ((want[figure] + add) / (got[figure] + add)) ** 0.8
            now[factor] = round(min(max(now[factor] * step, lo), up), 4)
        for one, other in (("near", "far"), ("far", "near")):
            if want[one] is None:
                now[one] = now[other]
    return best[1], best[2]


# --- keys -------------------------------------------------------------------------------------------

def typing(counts, squeeze=True):
    """The figures of counted keys. squeeze: shorten long pauses as human_input.set_pace does, so that the speed
    is the one the user would have in a clip."""
    every, cells = {}, counts.gaps
    for c in cells.values():
        for i, n in c.items():
            every[i] = every.get(i, 0) + n
    inside, start, held = cells.get("letter>letter"), cells.get("space>letter"), {}
    for c in counts.holds.values():
        for i, n in c.items():
            held[i] = held.get(i, 0) + n
    if not (inside and start and held):
        return None
    cap, total, ms = 2 * ll.quantile(every, 0.5), sum(every.values()), 0
    for i, n in every.items():
        gap = ll.middle(i)
        ms += n * (cap + (gap - cap) * 0.25 if squeeze and gap > cap else gap)
    backs = sum(n for pair, c in cells.items() if pair.endswith(">backspace") for n in c.values())
    wide = lambda c: math.log(ll.quantile(c, 0.75) / ll.quantile(c, 0.25)) / 1.349
    short = sum(n for size, n in counts.bursts.items() if int(size) < ll.LONG)
    return {"wpm": (total - 2 * backs) / 5 / (ms / 60000), "fixes": 100 * short / counts.keys, "redo": 100 * counts.bursts.get(str(ll.LONG), 0) / counts.keys,
            "hold": ll.quantile(held, 0.5), "hold_spread": wide(held), "overlap": 100 * sum(counts.overlaps.values()) / total,
            "word_start": ll.quantile(start, 0.5) / ll.quantile(inside, 0.5), "rhythm": wide(inside)}


def counted(plans):
    """Counts of planned typing, through the code that counts the user's."""
    stats, t = ll.KeyStats(min_keys=math.inf), 0.0
    for events in plans:
        acts = []
        for n, e in enumerate(events):
            t += e["gap"] / 1000
            ch = "\b" if e["k"] == "back" else e["ch"]
            kind = {"\b": "backspace", "\n": "enter", " ": "space"}.get(ch) or ("letter" if ch.isalpha() else "digit" if ch.isdigit() else "punctuation")
            acts += [(t, 1, n, kind), (t + e["hold"] / 1000, 0, n, kind)]
        for when, down, n, kind in sorted(acts):
            stats.press(when, n, kind) if down else stats.release(when, n)
        stats.forget_held()
        t += 10
    return stats.now


# --- profile ----------------------------------------------------------------------------------------

def apart(a, b, figures):
    """Mean difference of two sets of figures, in %: 100 * |ln(a / b)|."""
    off = [abs(math.log((a[k] + figures[k][1]) / (b[k] + figures[k][1]))) for k in figures if a.get(k) is not None and b.get(k) is not None]
    return 100 * statistics.fmean(off)


def between(preset, user, weight, figures, limits):
    """The value `weight` of the way from the preset to the user, inside its limits."""
    out = {}
    for k in figures:
        add = figures[k][1]
        if user[k] is None or preset[k] is None:
            out[k] = None
            continue
        a, b = math.log(preset[k] + add), math.log(user[k] + add)
        out[k] = min(max(math.exp(a + weight * (b - a)) - add, limits[k][0]), limits[k][1])
    return out


def rounded(figures):
    return figures and {k: v if v is None else round(v, 3 if abs(v) < 10 else 1) for k, v in figures.items()}


def fit_mouse(moves):
    """One part of a profile from the aimed moves of one device."""
    distances = [min(m["px"], 1800) for m in moves]
    user, preset = moving(moves), moving(planned(distances))
    weight = len(moves) / (len(moves) + K_MOVES)
    want = between(preset, user, weight, MOVING, {k: v[2:] for k, v in MOVING.items()})
    factors, got = factors_for(want, distances)
    return factors, {"seen": len(moves), "weight": round(weight, 3), "preset": rounded(preset), "user": rounded(user), "profile": rounded(got),
                     "apart": {"preset": round(apart(preset, user, MOVING), 1), "profile": round(apart(got, user, MOVING), 1)}}


def fit_typing(counts):
    user, preset = typing(counts), hi.TYPED
    weight = counts.keys / (counts.keys + K_KEYS)
    want = rounded(between(preset, user, weight, TYPING, habits.TYPING))
    return want, {"seen": counts.keys, "weight": round(weight, 3), "preset": dict(preset), "user": rounded(user), "profile": want,
                  "apart": {"preset": round(apart(preset, user, TYPING), 1), "profile": round(apart(want, user, TYPING), 1)}}


def fit(home):
    """The profile that the data in `home` gives, or None when there is too little of both kinds."""
    moves, counts, newest = {}, ll.Counts(), ""
    for path, *_ in ll.segments(home):
        try:
            for kind, found in aimed(ll.read_text(path)).items():
                moves.setdefault(kind, []).extend(found)
        except FileNotFoundError:  # rolled over meanwhile
            continue
        newest = max(newest, path.name[4:20])
    for path, *_ in ll.key_blocks(home):
        try:
            block = json.loads(path.read_text())
        except FileNotFoundError:
            continue
        counts.add(block)
        newest = max(newest, path.name[5:21])
    device = max(moves, key=lambda k: len(moves[k]), default=None)
    mouse = fit_mouse(moves[device]) if device and len(moves[device]) >= MIN_MOVES else (None, None)
    keys = fit_typing(counts) if counts.keys >= MIN_TYPED and typing(counts) else (None, None)
    if not (mouse[0] or keys[0]):
        return None
    if mouse[1]:
        mouse[1]["device"] = device
    return {"name": habits.name_of(mouse[0], keys[0]), "made": ll.stamp(), "until": newest, "mouse": mouse[0], "typing": keys[0],
            "about": {"mouse": mouse[1], "typing": keys[1]}}


def distance(profile, which="profile"):
    """One number for the whole profile: the mean of its two parts; a part without data counts as the preset."""
    got = [a["apart"][which] for a in profile["about"].values() if a]
    return statistics.fmean(got)


def told(profile):
    """The profile in plain words."""
    out = []
    for part, figures in (("mouse", MOVING), ("typing", TYPING)):
        about = profile["about"][part]
        if not about:
            out.append(f"{part}: too little data yet, planned as in the preset\n")
            continue
        what = f"{about['seen']} aimed moves with the {about['device']}" if part == "mouse" else f"{about['seen']} keys"
        out.append(f"{part}: from {what}; {about['weight']:.0%} of the way from the preset to you")
        out.append(f"  {'':30}{'preset':>9}{'you':>9}{'profile':>9}")
        for k, (label, *_) in figures.items():
            row = [about[c][k] for c in ("preset", "user", "profile")]
            small = min((v for v in row if v is not None), default=0) < 10
            out.append(f"  {label:30}" + "".join(f"{'-' if v is None else format(v, '.2f' if small else '.0f'):>9}" for v in row))
        out.append(f"  mean difference from you: preset {about['apart']['preset']:.0f}%, profile {about['apart']['profile']:.0f}%\n")
    out.append(f"overall: clips are {distance(profile):.0f}% away from you; the preset is {distance(profile, 'preset'):.0f}% away")
    return "\n".join(out)


def needed(home, profile):
    """Has enough come in since the last fit? (a tenth more than it knew, at least MIN_MOVES clicks or MIN_TYPED keys)"""
    until = profile["until"] if profile else ""
    about = (profile or {}).get("about") or {}
    clicks = sum(s[2] for s in ll.segments(home) if s[0].name[4:20] > until)
    keys = sum(b[1] for b in ll.key_blocks(home) if b[0].name[5:21] > until)
    known = lambda part: (about.get(part) or {}).get("seen", 0)
    return clicks >= max(MIN_MOVES, known("mouse") / 10) or keys >= max(MIN_TYPED, known("typing") / 10)


def refit(home, force=False):
    """Fit and put the profile in place. None when there is nothing to do."""
    path = Path(home) / "profile.json"
    old = json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
    if not force and ((home / "pinned").exists() or not needed(home, old)):
        return None
    new = fit(home)
    if new and old and not force:
        for part in "mouse", "typing":  # after a purge the part that knew more stays until as much has come in again
            if old[part] and (new["about"][part] or {}).get("seen", 0) < old["about"][part]["seen"] / 2:
                new[part], new["about"][part] = old[part], old["about"][part]
        new["name"] = habits.name_of(new["mouse"], new["typing"])
    if new and not (old and old["name"] == new["name"]):
        habits.save(home, new)
    return new
