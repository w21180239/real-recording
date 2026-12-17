"""Same seed, same plan: a changed hash means a changed look, which needs somebody's eye, not a new hash."""
import hashlib
import json
import random
import shutil
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "plugins/realrecording/skills/realrecording/scripts"))
import human_input as hi


def digest(value):
    return hashlib.sha256(json.dumps(value).encode()).hexdigest()[:16]


def motion(seed):
    rng = random.Random(seed)
    moves = [hi.plan_move(rng, 100, 100, 100 + dx, 100 + dy, size, scale, 1.0, loose)
             for dx, dy in ((40, 10), (300, -60), (900, 500), (-1200, 80)) for size in (14, 60) for scale in (1.0, 0.8) for loose in (False, True)]
    return [[[round(v, 3) for v in p] for p in m] for m in moves], [hi.plan_scroll(rng, n) for n in (1, 5, -12)], [
        round(hi.pause_before_click(rng), 5), round(hi.button_hold(rng), 5)]


class PlanTest(unittest.TestCase):
    def test_motion_is_the_accepted_one(self):
        self.assertEqual(digest(motion(7)), "22c2c492f3476692")

    def test_seeds_differ(self):
        self.assertNotEqual(digest(motion(7)), digest(motion(8)))

    def test_presets_are_the_accepted_ones(self):
        self.assertEqual(hi.SPEEDS, {"fast": {"wpm": 95, "mouse": 1.0}, "faster": {"wpm": 120, "mouse": 0.8}})
        self.assertEqual(hi.DEFAULT_SPEED, "fast")

    @unittest.skipUnless(shutil.which("node"), "needs node")
    def test_typing_repeats_with_its_seed(self):
        a, b, c = (hi.plan_typing("Two boxes were hidden", s) for s in (3, 3, 4))
        self.assertEqual(a, b)
        self.assertNotEqual(a, c)


if __name__ == "__main__":
    unittest.main()
