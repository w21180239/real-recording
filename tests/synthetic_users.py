"""Invented users for the learning tests, and a table of how fast a profile gets close to them.

  python tests/synthetic_users.py      about 10 minutes; needs Node.js

They do not come from the planner they are fitted with: a pointer stroke here is a lognormal velocity
pulse (the kinematic theory of rapid movements), and the keys are drawn one by one from their own distributions.
"""
import math
import os
import random
import statistics
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "plugins/real-recording/skills/real-recording/scripts"))
import human_input as hi
import learn_fit as lf
import learn_log as ll

USERS = {
    # stroke: s of the first stroke; miss: share of the way; fixes: chances of 0, 1, 2 corrections; bend: share of the way
    "slow and careful": dict(stroke=0.46, vary=0.16, miss=0.05, fixes=(0.18, 0.57, 0.25), bend=0.035, dwell=0.25, hold=0.115,
                             gap=0.205, uneven=0.26, start=1.7, down=0.118, down_vary=0.18, slips=0.006, words=0.0012),
    "average": dict(stroke=0.31, vary=0.2, miss=0.08, fixes=(0.3, 0.55, 0.15), bend=0.05, dwell=0.15, hold=0.09,
                    gap=0.15, uneven=0.35, start=1.3, down=0.095, down_vary=0.25, slips=0.016, words=0.0025),
    "quick and sloppy": dict(stroke=0.2, vary=0.3, miss=0.17, fixes=(0.12, 0.62, 0.26), bend=0.085, dwell=0.075, hold=0.065,
                             gap=0.098, uneven=0.48, start=1.12, down=0.082, down_vary=0.33, slips=0.034, words=0.004)}
WORDS = """the people at a small office record what they sell each day and then compare notes with every other branch before they send
reports to regional managers who check stock prices returns delivery dates customer questions warranty details shipping labels invoice numbers""".split()


def _cdf(z):
    return 0.5 * (1 + math.erf(z / math.sqrt(2)))


def path(user, rng, dist):
    """[(s, x, y)] of one aimed move, 125 times a second."""
    angle, size = rng.uniform(0, 2 * math.pi), rng.uniform(20, 80)
    n = rng.choices((0, 1, 2), user["fixes"])[0]
    left, at, legs = dist, 0.0, []
    for i in range(n + 1):
        last = i == n
        off = 0 if last else (user["miss"] * dist * rng.lognormvariate(0, 0.4) if i == 0 else left * rng.uniform(0.15, 0.4))
        off = min(off, 0.35 * dist)
        went = left - off * (1 if rng.random() < 0.85 else -0.6)
        took = user["stroke"] * rng.lognormvariate(0, user["vary"]) * (1 if i == 0 else 0.62) * (0.85 + 0.15 * math.log2(1 + abs(left) / size) / 3.5)
        legs.append((at, took * (1.35 if last and i == 0 else 1), went, rng.gauss(0, user["bend"]) * went))
        at += took * rng.uniform(1.05, 1.5)
        left -= went
    out, sigma, t = [], 0.42, 0.0
    end = max(a + 2.2 * took for a, took, *_ in legs)
    while t <= end:
        along = across = 0.0
        for a, took, went, bow in legs:
            done = _cdf(math.log((t - a) / (0.42 * took)) / sigma) if t > a else 0.0
            along += went * done
            across += bow * math.sin(math.pi * done)
        out.append((t, along * math.cos(angle) - across * math.sin(angle), along * math.sin(angle) + across * math.cos(angle)))
        t += 0.008
    return out


def moves(user, log, n, seed):
    """n clicks with the moves before them, given to the recorder's log. Returns the time after them."""
    rng, t, x, y = random.Random(seed), 0.0, 5000.0, 5000.0
    for _ in range(n):
        at = None
        for dt, dx, dy in path(user, rng, min(1500, max(90, rng.lognormvariate(math.log(420), 0.7)))):
            now = round(x + dx), round(y + dy)
            if now != at:
                log.add(t + dt, *now, 1, "mouse")
                moved, at = t + dt, now
        x, y = at
        t = moved + user["dwell"] * rng.lognormvariate(0, 0.35)
        log.add(t, x, y, 1, "mouse", 1)
        t += user["hold"] * rng.lognormvariate(0, 0.18)
        log.add(t, x, y, 1, "mouse", 2)
        t += rng.uniform(0.5, 3)
    return t


def strokes(user, text, rng, t=0.0):
    """[(s, down, virtual key)] for a text, with slips and deleted words."""
    out, before, i, word = [], " ", 0, 0
    code = lambda ch: {" ": 0x20, "\n": 0x0D, "\b": 0x08, ",": 0xBC, ".": 0xBE}.get(ch) or ord(ch.upper())

    def key(ch, gap):
        nonlocal t
        t += gap
        hold, vk = min(0.5, user["down"] * rng.lognormvariate(0, user["down_vary"])), code(ch)
        if out and out[-1][2] == vk and out[-1][0] >= t:
            out[-1] = (t - gap * 0.3, False, vk)  # one finger lets go before it presses again
        out.extend([(t, True, vk), (t + hold, False, vk)])

    def gap(ch):
        g = user["gap"] * rng.lognormvariate(0, user["uneven"])
        return g * user["start"] if before == " " and ch.isalpha() else g * (0.85 if ch == " " else 1)

    while i < len(text):
        ch = text[i]
        word = word + 1 if ch.isalpha() else 0
        if ch.isalpha() and rng.random() < user["slips"]:
            key(rng.choice("etaoinsr"), gap(ch))
            for _ in range(extra := rng.choice((0, 0, 1))):
                key(rng.choice("etaoinsr"), user["gap"])
            for k in range(extra + 1):
                key("\b", user["gap"] * (2.2 if k == 0 else 0.9))
        key(ch, gap(ch) + (rng.uniform(0.2, 0.9) if before in ",." else 0))
        before = ch
        if word >= 4 and rng.random() < user["words"] * word:
            for _ in range(word):
                key("\b", user["gap"] * 0.8)
            for c in text[i - word + 1:i + 1]:
                key(c, user["gap"])
        i += 1
    return sorted(out)


def text(rng):
    words = [rng.choice(WORDS) for _ in range(rng.randint(5, 14))]
    if rng.random() < 0.3:
        words[rng.randrange(len(words))] = str(rng.randint(2, 999))
    if rng.random() < 0.4:
        words[len(words) // 2] += ","
    return " ".join(words) + ". "


def keys(user, stats, n, seed):
    """At least n keys through the recorder's counting."""
    rng, t, done = random.Random(seed), 0.0, 0
    while done < n:
        acts = strokes(user, text(rng), rng, t)
        for when, down, vk in acts:
            stats.press(when, vk, ll.kind_of(vk)) if down else stats.release(when, vk)
        done += len(acts) // 2
        t = acts[-1][0] + rng.uniform(0.3, 5)


def seen_moves(user, n, seed):
    """The aimed moves of a user, through files as on a real machine."""
    with tempfile.TemporaryDirectory() as tmp:
        log = ll.Log(Path(tmp), max_active=math.inf)
        moves(user, log, n, seed)
        log.close()
        return [m for p, *_ in ll.segments(Path(tmp)) for m in lf.aimed(ll.read_text(p)).get("mouse", [])]


def seen_keys(user, n, seed):
    """The counts of a user's keys, read back from the blocks on disk."""
    counts = ll.Counts()
    with tempfile.TemporaryDirectory() as tmp:
        keys(user, ll.KeyStats(Path(tmp), max_keys=math.inf), n, seed)
        for p, *_ in ll.key_blocks(Path(tmp)):
            counts.add(lf.json.loads(p.read_text()))
    return counts


def planned_typing(habits, seed, n=160):
    """Figures of texts planned with a profile's typing part (None: the preset)."""
    rng = random.Random(seed)
    own = {"habits": habits, "wpm": habits["wpm"]} if habits else {}
    with ThreadPoolExecutor(min(8, os.cpu_count() or 2)) as pool:
        plans = list(pool.map(lambda job: hi.plan_typing(job[1], job[0], **own), enumerate(text(rng).strip() for _ in range(n))))
    return lf.typing(lf.counted(plans), squeeze=False)


def mouse_off(user, n, truth, seed):
    """How far planned moves are from the held-out ones, in %, with a profile from n moves."""
    factors = lf.fit_mouse(seen_moves(user, n, seed))[0] if n else hi.PLAIN
    return lf.apart(lf.moving(lf.planned([m["px"] for m in truth], factors, 1500, seed=99)), lf.moving(truth), lf.MOVING)


def keys_off(user, n, truth, seed, texts=160):
    own = lf.fit_typing(seen_keys(user, n, seed))[0] if n else None
    return lf.apart(planned_typing(own, 99, texts), lf.typing(truth), lf.TYPING)


KINDS = {"clicks": ((0, 50, 150, 500, 1500, 5000), mouse_off, seen_moves, lf.moving, lf.MOVING),
         "keys": ((0, 1000, 3000, 10_000, 30_000, 100_000), keys_off, seen_keys, lf.typing, lf.TYPING)}


def row(job):
    """One line of the table: a user, and the distance after each amount of data."""
    kind, name = job
    sizes, off, sample, figures, values = KINDS[kind]
    user = USERS[name]
    truth = sample(user, sizes[-1], 1000)
    got = [statistics.median(off(user, n, truth, seed) for seed in ((1, 2, 3) if n else (1,))) for n in sizes]
    noise = lf.apart(figures(sample(user, sizes[-1], 2000)), figures(truth), values)
    return f"| {name} | " + " | ".join(f"{v:.1f}" for v in (*got, noise)) + " |"


def main():
    print("Mean difference between planned and held-out figures, %. Median of 3 sets of data (seeds 1-3).")
    with ProcessPoolExecutor(3) as pool:
        for kind, (sizes, *_) in KINDS.items():
            print(f"\n| {kind} | " + " | ".join(map(str, sizes)) + " | noise |\n|" + " --- |" * (len(sizes) + 2), flush=True)
            for line in pool.map(row, [(kind, name) for name in USERS]):
                print(line, flush=True)


if __name__ == "__main__":
    main()
