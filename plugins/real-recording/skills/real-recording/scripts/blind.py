"""Can a classifier tell a preset's moves from the ones `realrec learn` recorded here? 0.5: no, 1.0: always.

  realrec blind        needs numpy, scikit-learn and some hundred recorded clicks; about a minute

Every move is turned into what a 60 fps video shows of it: whole-pixel positions per frame. Half of the log's segments
make the library of `--speed me`, the other half are the real moves to be told apart from. "real, repeated" is the
floor for any method that draws from a library: the only thing to notice there is that some moves come twice.
Prints aggregates only.
"""
import json
import math
import gzip
import random
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))  # also in the worker processes
import habits
import human_input as hi
import strokes

FPS, MOST = 60, 700


def features(points, phase):
    """Speed and sideways profile, stops, turns and the figures of human_input.shape."""
    at, xs, ys = (np.array(c, float) for c in zip(*points))
    t = np.arange(phase / FPS, at[-1] + 1 / FPS, 1 / FPS)
    x, y = np.round(np.interp(t, at, xs)), np.round(np.interp(t, at, ys))
    dx, dy = xs[-1] - xs[0], ys[-1] - ys[0]
    far = math.hypot(dx, dy)
    along, side = ((x - xs[0]) * dx + (y - ys[0]) * dy) / far ** 2, ((y - ys[0]) * dx - (x - xs[0]) * dy) / far ** 2
    v = np.hypot(np.diff(x), np.diff(y))
    v = v if len(v) else np.zeros(1)
    a, top, n = np.diff(v, append=0), max(1, v.max()), len(v)
    turn = np.diff(np.unwrap(np.arctan2(np.diff(y), np.diff(x)))) if n > 2 else np.zeros(1)
    grid, k, m = np.linspace(0, len(along) - 1, 17), np.arange(len(along)), hi.shape(points) or {}
    return [far, math.atan2(dy, dx), n, v.max(), v.argmax() / n, (v == 0).mean(), (v < 2).mean(), np.abs(a).mean() / top,
            np.abs(np.diff(a, append=0)).mean() / top, np.abs(turn).mean(), (np.diff(np.sign(a)) != 0).sum() / n, along.max(),
            side.max(), side.min(), v.sum() / far, *np.interp(grid, k, along), *np.interp(grid, k, side),
            *(m.get(q, 0) for q in ("throw", "left", "corrections", "curve", "peak_at"))]


def told_apart(a, b):
    from sklearn.ensemble import HistGradientBoostingClassifier
    from sklearn.metrics import roc_auc_score
    from sklearn.model_selection import StratifiedKFold, cross_val_predict
    y = np.r_[np.zeros(len(a)), np.ones(len(b))]
    p = cross_val_predict(HistGradientBoostingClassifier(max_iter=120, learning_rate=0.08), np.array(a + b), y,
                          cv=StratifiedKFold(5, shuffle=True, random_state=0), method="predict_proba")[:, 1]
    return roc_auc_score(y, p)


def one(job):
    name, seed, test, library = job
    rng, own = random.Random(seed), strokes.Strokes(library)
    seconds = lambda s: [(t / 1000, x, y) for t, x, y in s["p"]]
    ends = [s["p"][-1][1:] for s in test]
    if name == "real, other half":
        made = [seconds(s) for s in rng.sample(own.click, min(len(own.click), len(test)))]
    elif name == "real, repeated":
        some = rng.sample(own.click, len(own.click) // 2)
        made = [seconds(rng.choice(some)) for _ in test]
    elif name == "me":
        made = []
        for x, y in ends:
            if len(made) % 12 == 0:
                own.used.clear()  # a take has about a dozen moves
            made.append(own.move(rng, 0, 0, x, y)[0])
    else:
        made = [hi.plan_move(rng, 0, 0, x, y, rng.uniform(20, 80), hi.SPEEDS[name]["mouse"]) for x, y in ends]
    show = lambda moves: [features(m, rng.random()) for m in moves]
    return name, told_apart(show([seconds(s) for s in test]), show(made))


def main():
    import learn_log as ml
    halves = [{"click": [], "free": [], "wheel": [], "double": []} for _ in range(2)]
    for i, (path, *_) in enumerate(ml.segments(habits.folder())):
        for kind, found in strokes.cut(ml.rows(ml.read_text(path))).items():
            halves[i % 2][kind] += found
    if min(len(h["click"]) for h in halves) < strokes.ENOUGH:
        sys.exit(f"{sum(len(h['click']) for h in halves)} recorded clicks; {2 * strokes.ENOUGH} are needed, in at least two segments: realrec learn status")
    test = [s for s in halves[1]["click"] if math.hypot(*s["p"][-1][1:]) >= 60]
    random.Random(3).shuffle(test)
    test = test[:MOST]
    with tempfile.TemporaryDirectory() as tmp:  # gone with this run: it holds the user's movements
        library = Path(tmp) / strokes.NAME
        library.write_bytes(gzip.compress(json.dumps({"id": "half", **halves[0]}).encode()))
        print(f"library {len(halves[0]['click'])} clicks, {len(test)} real moves to compare with")
        jobs = [(n, s, test, library) for n in ("real, other half", "real, repeated", "me", *hi.SPEEDS) for s in (1, 2, 3)]
        got = {}
        with ProcessPoolExecutor(6) as pool:
            for name, value in pool.map(one, jobs):
                got.setdefault(name, []).append(value)
    for name, values in got.items():
        print(f"{name:18} {np.mean(values):.3f}   ({min(values):.3f}-{max(values):.3f})")


if __name__ == "__main__":
    main()
