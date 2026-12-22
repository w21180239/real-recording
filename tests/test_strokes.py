"""Playing recorded strokes. Invented ones only, never a real folder."""
import gzip
import json
import math
import os
import random
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "plugins/real-recording/skills/real-recording/scripts"))
import human_input as hi
import qc
import strokes

LEFT, UP = 1, 2


def line(dx, dy, n=30, bend=0.1):
    """[[ms, x, y], ...] of an uneven curve."""
    out = []
    for i in range(n + 1):
        s = (i / n) ** 0.6
        off = bend * math.sin(math.pi * s)
        out.append([i * 8, round(dx * s - dy * off), round(dy * s + dx * off)])
    return out


def library(folder, clicks=260, **more):
    rng = random.Random(5)
    click = []
    for _ in range(clicks):
        far, way = 60 * 20 ** rng.random(), rng.uniform(-math.pi, math.pi)
        click.append({"p": line(far * math.cos(way), far * math.sin(way), rng.randint(20, 70)), "dwell": 50, "hold": 80})
    free = [{"p": line(rng.uniform(25, 90), rng.uniform(-60, 60), 20)} for _ in range(60)]
    path = Path(folder) / strokes.NAME
    path.write_bytes(gzip.compress(json.dumps({"id": "test", "click": click, "free": free, "wheel": [[0, 20, 30], [400, 15]], "double": [70] * 12, **more}).encode()))
    return path


def recording(home, clicks=strokes.ENOUGH + 60):
    """Write a segment as the recorder would, of an invented hand."""
    import learn_log as ll
    rng, rows = random.Random(3), ["{}", "@1 mouse"]
    for _ in range(clicks):
        last, way, far = 0, rng.uniform(-math.pi, math.pi), 40 * 30 ** rng.random()
        for ms, x, y in line(far * math.cos(way), far * math.sin(way), rng.randint(20, 60)):
            rows.append(f"{ms - last or 400},{900 + x},{500 + y},1")
            last = ms
        at = rows[-1].split(",")[1:3]
        rows += [f"50,{at[0]},{at[1]},1,{LEFT},0", f"80,{at[0]},{at[1]},1,{UP},0"]
    return ll.store(home, "seg-20260101T000000Z", "\n".join(rows) + "\n")


class CutTest(unittest.TestCase):
    def rows(self, points, press=True):
        """A move, a rest of 60 ms and a click of 80 ms."""
        out, t = [], 0
        for ms, x, y in points:
            out.append((ms - t, 500 + x, 400 + y, 1, 0, 0))
            t = ms
        x, y = out[-1][1:3]
        return out + ([(60, x, y, 1, LEFT, 0), (80, x, y, 1, UP, 0)] if press else [])

    def test_a_click_keeps_its_way_and_times_but_no_place(self):
        got = strokes.cut(self.rows(line(300, 90)))
        (s,) = got["click"]
        self.assertEqual((s["dwell"], s["hold"]), (60, 80))
        self.assertEqual(s["p"][0], [0, 0, 0])
        self.assertEqual(s["p"][-1][1:], [300, 90])
        self.assertEqual(got["free"], [])

    def test_a_move_without_a_click_is_free(self):
        for rest in 400, 5000:
            got = strokes.cut(self.rows(line(300, 90), press=False) + [(rest, 801, 490, 1, 0, 0)])
            self.assertEqual((len(got["click"]), len(got["free"])), (0, 1), rest)

    def test_drag_and_left_out_input_give_nothing(self):
        move = self.rows(line(300, 90), press=False)
        drag = move + [(50, 800, 490, 1, LEFT, 0), (90, 900, 490, 1, 0, 0), (90, 900, 490, 1, UP, 0)]
        self.assertEqual(strokes.cut(drag)["click"], [])
        cut = self.rows(line(300, 90))
        cut[-2] = (None, *cut[-2][1:])
        self.assertEqual(strokes.cut(cut)["click"], [])

    def test_double_click_and_wheel(self):
        rows = self.rows(line(300, 90)) + [(70, 800, 490, 1, LEFT, 0), (80, 800, 490, 1, UP, 0)]
        rows += [(gap, 800, 490, 1, 0x400, 120) for gap in (3500, 20, 25, 600, 18)]
        got = strokes.cut(rows)
        self.assertEqual(got["double"], [70])
        self.assertEqual(got["wheel"], [[0, 20, 25], [600, 18]])


class PlayTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.own = strokes.Strokes(library(self.tmp.name))

    def test_ends_on_the_target_inside_the_screen_and_not_twice_the_same(self):
        rng, box, seen = random.Random(1), (0, 0, 1920, 1080), set()
        x, y = 960, 540
        for _ in range(40):
            to = rng.uniform(30, 1890), rng.uniform(30, 1050)
            got = self.own.move(rng, x, y, *to, box)
            if not got:
                continue
            plan, stroke = got
            self.assertEqual(plan[0], (0, x, y))
            self.assertAlmostEqual(math.dist(plan[-1][1:], to), 0)
            self.assertTrue(all(0 <= a < 1920 and 0 <= b < 1080 for _, a, b in plan))
            self.assertNotIn(id(stroke), seen)
            seen.add(id(stroke))
            x, y = to
        self.assertGreater(len(seen), 30)

    def test_the_same_seed_plays_the_same(self):
        plans = [strokes.Strokes(library(self.tmp.name)).move(random.Random(4), 0, 0, 400, 100)[0] for _ in range(2)]
        self.assertEqual(*plans)

    def test_fit_turns_when_the_way_is_another(self):
        for to in ((300, 90), (-300, 90), (0, -500)):
            out = strokes.fit(line(300, 90), (1, 1), *to)
            self.assertAlmostEqual(math.dist(out[-1][1:], to), 0)

    def test_scroll_gives_every_notch(self):
        for n in (1, 4, -9):
            self.assertEqual(len(self.own.scroll(random.Random(2), n)), abs(n))

    def test_a_small_log_is_refused(self):
        with self.assertRaisesRegex(RuntimeError, "only 20 recorded clicks"):
            strokes.Strokes(library(self.tmp.name, clicks=20))

    def test_recorded_strokes_are_not_judged_as_plans(self):
        same = [{"k": "move", "px": 400, "ms": 500, "corrections": 2} for _ in range(4)]
        self.assertTrue(qc.failed(qc.plan_checks(same)))
        self.assertFalse(qc.failed(qc.plan_checks([{**a, "real": True} for a in same])))


class FindTest(unittest.TestCase):
    def test_made_from_the_recordings_and_gone_with_them(self):
        """The whole way: a recorded segment, the strokes from it, `forget`."""
        import habits
        import learn
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, REALREC_DATA=tmp):
            home = habits.folder()
            self.assertIsNone(strokes.find())
            home.mkdir(parents=True)
            recording(home)
            path = strokes.find()
            self.assertEqual(path, home / strokes.NAME)
            self.assertGreaterEqual(len(strokes.Strokes(path).click), strokes.ENOUGH)
            self.assertEqual(learn.clean(home, learn.RECORDED), 2)
            self.assertIsNone(strokes.find())


class HandTest(unittest.TestCase):
    def test_me_plays_strokes_and_the_preset_does_not(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = library(tmp)
            mine, plain = hi.Hand(3, hi.ME, None, path), hi.Hand(3, "fast", None, path)
        self.assertIsNone(plain.strokes)
        for hand in mine, plain:
            put = []
            hand.put = lambda x, y: (put.append((x, y)), setattr(hand, "at", (round(x), round(y))))
            hand.check, hand.at = lambda: None, (100, 100)
            hand.move(500, 300)
            self.assertLess(math.dist(put[-1], (500, 300)), 1)  # whole pixels
            self.assertEqual(hand.log[-1].get("real", False), hand is mine)


if __name__ == "__main__":
    unittest.main()
