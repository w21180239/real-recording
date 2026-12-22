"""Lint, checks, choice of take and contact-sheet times. No packages needed."""
import copy
import random
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "plugins/real-recording/skills/real-recording/scripts"))
import human_input as hi
import lint
import qc

GOOD = '''URL = "app/index.html"
def perform(ui):
    ui.click(ui.page.locator("#a"))
    assert ui.page.locator("#b").count()
    ui.mark("done")
    ui.read(1.4, 1.9)
'''


class LintTest(unittest.TestCase):
    def problems(self, old="", new="", pair=False):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "flow.py"
            path.write_text(GOOD.replace(old, new) if old else GOOD, encoding="utf-8")
            return lint.check(path, pair)[1]

    def test_good_flow(self):
        self.assertEqual(self.problems(pair=True), [])

    def test_each_mistake_is_named(self):
        for old, new, said in (
                ('ui.click(ui.page.locator("#a"))', 'ui.page.locator("#a").click()', "without the pointer"),
                ('ui.click(ui.page.locator("#a"))', 'ui.page.fill("#a", "x")', "ui.type"),
                ('ui.click(ui.page.locator("#a"))', 'ui.press("a")', "does not exist"),
                ('ui.mark("done")', "time.sleep(1)", "time.sleep"),
                ('assert ui.page.locator("#b").count()', "pass", "checks nothing"),
                ("ui.read(1.4, 1.9)", "pass", "must end with ui.read"),
                ('URL = "app/index.html"', "", "needs URL"),
                ("def perform", "def play", "needs def perform"),
                ("ui.click(", "ui.click((", "line 3")):
            with self.subTest(new):
                self.assertIn(said, " ".join(self.problems(old, new)))

    def test_pair_needs_a_mark(self):
        self.assertIn("ui.mark", " ".join(self.problems('ui.mark("done")', "pass", pair=True)))

    def test_prepare_may_act_on_the_page(self):
        self.assertEqual(self.problems("def perform", 'def prepare(ui):\n    ui.page.click("#x")\ndef perform'), [])


def move(ms, corrections, px=400):
    return {"k": "move", "t": 1, "px": px, "ms": ms, "corrections": corrections, "late": 1}


FACTS = {"seconds": 12.0, "frames": 720, "black": 0, "repeats": [], "moving": 100, "unseen": 2, "hidden": 5,
         "changes": [(1.0, 900), (4.0, 30), (6.0, 2000), (10.0, 5000)], "grab": {"fps": 120, "median": 8, "p99": 9, "max": 9, "lost": 9}}
ACTIONS = [move(500, 1), move(640, 2), move(430, 0)]
MARKS = [["done", 10.0], ["end", 11.8]]


class CheckTest(unittest.TestCase):
    def bad(self, actions=ACTIONS, marks=MARKS, windows=(), **change):
        facts = {**copy.deepcopy(FACTS), **change}
        return [c[0] for c in qc.failed(qc.judge(facts, actions, marks, ["done", "end"], windows))]

    def test_good_take(self):
        self.assertEqual(self.bad(), [])

    def test_a_page_that_never_rests_is_judged_by_its_last_action(self):
        always = [(k / 60, 900) for k in range(720)]
        self.assertEqual(self.bad(changes=always), [])
        self.assertEqual(self.bad(changes=always, actions=ACTIONS + [{**move(500, 3), "t": 10.9}]), ["result stays"])

    def test_each_broken_take_fails_its_own_check(self):
        for want, change in (
                ("no black picture", {"black": 3}),
                ("no repeated frames", {"repeats": [(3.2, 1)]}),
                ("even capture", {"grab": {**FACTS["grab"], "max": 250, "lost": 250}}),
                ("pointer found", {"unseen": 60}),
                ("length", {"seconds": 75.0, "changes": [(t, 900) for t in range(1, 74)]}),
                ("not frozen", {"changes": [(1.0, 900), (10.0, 900)]}),
                ("result stays", {"changes": FACTS["changes"] + [(11.8, 900)]}),
                ("something happens", {"changes": [(t, 20) for t in range(1, 12)], "actions": [{**m, "t": 3 * i, "ms": 2500} for i, m in enumerate(ACTIONS + [move(800, 1)])]}),
                ("marks", {"marks": MARKS[1:]}),
                ("no other window", {"windows": ["Update available"]}),
                ("input on time", {"actions": ACTIONS + [{**move(700, 0), "late": 90}]}),
                ("moves differ", {"actions": [move(500, 1), move(505, 1), move(510, 1)]}),
                ("moves calm", {"actions": [move(500, 2), move(640, 3), move(800, 2)]})):
            with self.subTest(want):
                self.assertEqual(self.bad(**change), [want])

    def test_planner_seldom_fails_the_motion_checks(self):
        rng, bad = random.Random(5), 0
        for _ in range(400):
            log = []
            for _ in range(4):
                log.append({"k": "move", **hi.shape(hi.plan_move(rng, 0, 0, rng.uniform(200, 900), rng.uniform(-300, 300), rng.uniform(20, 80)))})
            bad += bool(qc.failed(qc.plan_checks(log)))
        self.assertLess(bad / 400, 0.1)

    def test_best_take(self):
        take = lambda repeats, *ok: {"repeats": repeats, "checks": [("c", o, "take", "") for o in ok]}
        self.assertEqual(qc.best([take(3, False, True), take(0, True, True), take(0, True, True)]), 1)
        self.assertEqual(qc.best([take(3, False), take(1, False), take(2, False)]), 1)


if __name__ == "__main__":
    unittest.main()
