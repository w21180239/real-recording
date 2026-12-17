"""Print what the planners do at each speed. No input is sent.

  realrec measure                       mouse planner, 4000 moves per distance band
  realrec measure --texts sents.json    also the typing planner, on a JSON list of sentences
"""
import argparse
import json
import math
import random

import numpy as np

import human_input as hi


def spread(v):
    return "{1:.0f} [{0:.0f}-{2:.0f}]".format(*np.percentile(v, [10, 50, 90]))


def mouse(speed, lo, hi_, n=4000):
    rng, scale = random.Random(1), hi.SPEEDS[speed]["mouse"]
    rows = []
    for _ in range(n):
        d, a = rng.uniform(lo, hi_), rng.uniform(0, 2 * math.pi)
        rows.append(hi.shape(hi.plan_move(rng, 0, 0, d * math.cos(a), d * math.sin(a), rng.uniform(20, 80), scale)))
    col = lambda k: [r[k] for r in rows]
    fixes = col("corrections")
    return {"whole move ms": spread(col("ms")), "throw ms": spread(col("throw")), "left after throw %": spread(col("left")),
            "corrections 0/1/2+ %": "/".join(f"{100 * np.mean(np.clip(fixes, 0, 2) == k):.0f}" for k in range(3)),
            "largest deviation %": spread(col("curve")), "path / distance": "{:.2f}".format(np.median(col("path"))),
            "peak px/ms": "{:.1f}".format(np.median(col("peak")) / 1000), "peak at % of move": spread(col("peak_at")),
            "pause before click ms": spread([hi.pause_before_click(rng, scale) * 1000 for _ in range(n)]),
            "button hold ms": spread([hi.button_hold(rng) * 1000 for _ in range(n)])}


def typing(speed, texts):
    gaps, inside, after, before, holds, roll, long, wpm = [], [], [], [], [], [], [], []
    backs = keys = 0
    for i, text in enumerate(texts):
        ev = hi.plan_typing(text, seed=i + 1, wpm=hi.SPEEDS[speed]["wpm"])
        keys += len(ev)
        backs += sum(e["k"] == "back" for e in ev)
        holds += [e["hold"] for e in ev if "hold" in e]
        g = [b["gap"] for b in ev[1:]]
        wpm.append((len(text) - 1) / 5 / (sum(g) / 60000))
        long.append(np.mean(np.array(g) > 2.5 * np.median(g)))
        gaps += g
        for a, b in zip(ev, ev[1:]):
            if "hold" in a:
                roll.append(a["hold"] > b["gap"])
            if a["k"] == b["k"] == "char":
                if a["ch"] == " ":
                    after.append(b["gap"])
                elif b["ch"] == " ":
                    before.append(b["gap"])
                elif a["ch"].isalpha() and b["ch"].isalpha():
                    inside.append(b["gap"])
    m = np.median
    return {"effective wpm": spread(wpm), "interval median ms": f"{m(gaps):.0f}",
            "after space / in word": f"{m(after) / m(inside):.2f}",
            "before space / in word": f"{m(before) / m(inside):.2f}",
            "long pauses (>2.5x median)": f"{100 * np.mean(long):.1f}%",
            "backspace share": f"{100 * backs / keys:.1f}%", "key hold median ms": f"{m(holds):.0f}",
            "rollover": f"{100 * np.mean(roll):.0f}%"}


def table(title, make):
    cols = {s: make(s) for s in hi.SPEEDS}
    print(f"\n{title:30}" + "".join(f"{s:>18}" for s in cols))
    for k in next(iter(cols.values())):
        print(f"{k:30}" + "".join(f"{c[k]:>18}" for c in cols.values()))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--texts", help="JSON list of sentences; needs Node.js")
    ap.add_argument("--limit", type=int, default=300)
    args = ap.parse_args()
    for lo, up in (150, 350), (350, 700), (700, 1200):
        table(f"mouse, {lo}-{up} px", lambda s: mouse(s, lo, up))
    if args.texts:
        with open(args.texts, encoding="utf-8") as f:
            sentences = json.load(f)[:args.limit]
        table("typing", lambda s: typing(s, sentences))


if __name__ == "__main__":
    main()
