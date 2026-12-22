"""Choosing frames. Needs numpy, opencv-python-headless and av."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "plugins/real-recording/skills/real-recording/scripts"))
try:
    import numpy as np
    import finish
except ImportError as e:
    raise unittest.SkipTest(f"runs where the recorder runs: {e}")


class UnseenRepeatTest(unittest.TestCase):
    def test_only_a_stale_picture_in_a_fast_stroke_counts(self):
        played = [((10 * k, 0), k != 5) for k in range(9)]
        self.assertEqual(finish.unseen_repeats(played, [5 / 60, 6 / 60], 60), [5])
        rest = [((0, 0), k != 5) for k in range(9)]
        self.assertEqual(finish.unseen_repeats(rest, [5 / 60], 60), [])


class ChooseTest(unittest.TestCase):
    at = np.arange(240) / 120 + 5  # two seconds of grabs at 120 a second

    def picks(self, at, flashes=(), fps=60):
        """Number of the grab chosen for each frame of one second from 5.5 on."""
        plain, lit = np.zeros((20, 20), np.uint8), np.full((20, 20), 200, np.uint8)
        stream = ((t, i, False) for i, t in enumerate(at))
        return [i for i, _ in finish.picked(stream, 5.5, fps, 1.0, lambda i: lit if i in flashes else plain)]

    def test_even_frames(self):
        self.assertEqual(self.picks(self.at), list(range(60, 180, 2)))

    def test_flash_between_two_frames_is_kept_once(self):
        for grab in (91, 92):
            picks = self.picks(self.at, [grab])
            self.assertEqual(picks.count(grab), 1)
            self.assertEqual(len(picks), 60)
            self.assertEqual(picks, sorted(picks))

    def test_a_change_that_stays_is_no_flash(self):
        self.assertEqual(self.picks(self.at, range(91, 240)), list(range(60, 180, 2)))

    def test_gap_repeats_the_nearest_grab(self):
        at = np.delete(self.at, range(100, 106))
        picks = self.picks(at)
        self.assertEqual(len(picks), 60)
        self.assertEqual(picks, sorted(picks))


if __name__ == "__main__":
    unittest.main()
