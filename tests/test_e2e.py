"""End to end in the container: REALREC_E2E=1 python -m unittest discover -s tests -p "test_e2e.py"

About ten minutes; needs Docker and the recorder image. Uses the sample apps and flows of evals/.
Each broken flow or take must be refused for the right reason.
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
REALREC = ROOT / "plugins/real-recording/skills/real-recording/scripts/realrec.py"
sys.path[:0] = [str(REALREC.parent), str(ROOT / "tests")]
APPS, FLOWS = ROOT / "evals/apps", ROOT / "evals/flows"


BLACK = '''
def black():
    """Cover the whole screen for a moment."""
    from Xlib import X, display
    d = display.Display()
    s = d.screen()
    w = s.root.create_window(0, 0, s.width_in_pixels, s.height_in_pixels, 0, s.root_depth, X.InputOutput, background_pixel=s.black_pixel, override_redirect=1)
    w.map()
    d.sync()
    threading.Event().wait(0.2)
    w.destroy()
    d.sync()


import threading
'''
STALL = '''
def stall(ui, program, seconds, times=1):
    """Stop a program in the middle of strokes."""
    import os, subprocess, threading
    who = f"$(pgrep {program})" if program else os.getpid()
    cmd = f"sleep 0.15; for i in $(seq {times}); do kill -STOP {who}; sleep {seconds}; kill -CONT {who}; sleep 0.15; done"
    threading.Thread(target=subprocess.run, args=(["sh", "-c", cmd],)).start()
    for spot in ((300, 200), (1500, 900), (300, 900), (1500, 200)):
        ui.hand.move(*spot)
'''
HIDDEN = '''
_prepare = prepare


def prepare(ui):
    _prepare(ui)
    ui.page.add_style_tag(content="* { cursor: none !important }")
'''
SECOND = '''
def second():
    """False in the dry run, True in the take."""
    from pathlib import Path
    flag = Path("/tmp/played")
    seen = flag.exists()
    flag.touch()
    return seen
'''


@unittest.skipUnless(os.environ.get("REALREC_E2E"), "set REALREC_E2E=1")
class EndToEndTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.out = Path(self.tmp.name) / "out"
        self.addCleanup(self.tmp.cleanup)

    def clip(self, flow, *args):
        """(exit code, printed lines, verdict)."""
        r = subprocess.run([sys.executable, str(REALREC), str(flow), "--out", str(self.out), *args],
                           capture_output=True, text=True, encoding="utf-8",
                           env={**os.environ, "REALREC_DATA": self.tmp.name})  # not this machine's own profile
        lines = r.stdout.strip().splitlines()
        self.assertLessEqual(len(lines), 10, r.stdout)
        note = self.out / "verdict.json"
        return r.returncode, lines, json.loads(note.read_text(encoding="utf-8")) if note.exists() else None

    def flow(self, name, old="", new="", more=""):
        text = (FLOWS / name).read_text(encoding="utf-8")
        self.assertIn(old, text)
        path = Path(self.tmp.name) / name
        path.write_text(text.replace(old, new) + more, encoding="utf-8")
        return path

    def test_page(self):
        code, lines, verdict = self.clip(FLOWS / "stock.py", "--with", str(APPS / "stock"), "--url", str(APPS / "stock/index.html"))
        self.assertEqual((code, lines[-1][:4]), (0, "PASS"), lines)
        self.assertEqual(verdict["takes"][-1]["repeats"], [])
        self.assertTrue((self.out / "clip.mp4").stat().st_size and (self.out / "sheet.png").stat().st_size)

    def test_pair(self):
        code, lines, _ = self.clip(FLOWS / "cart.py", "--before", str(APPS / "cart/before/index.html"), "--after", str(APPS / "cart/after/index.html"))
        self.assertEqual(code, 0, lines)
        self.assertTrue(all((self.out / n).exists() for n in ("before.mp4", "after.mp4", "pair.png")))

    def test_linux_program(self):
        code, lines, _ = self.clip(FLOWS / "labels.py")
        self.assertEqual(code, 0, lines)

    def test_own_strokes(self):
        """A clip that plays recorded strokes, from an invented recording, and leaves none of them in the results."""
        import test_strokes
        data = Path(self.tmp.name) / "data"
        (data / "learn").mkdir(parents=True)
        test_strokes.recording(data / "learn")
        with mock.patch.dict(os.environ, REALREC_DATA=str(data)):
            code, lines, verdict = self.clip(FLOWS / "stock.py", "--with", str(APPS / "stock"), "--url", str(APPS / "stock/index.html"))
        self.assertEqual((code, lines[-1][:4]), (0, "PASS"), lines)
        self.assertIn("still a scripted recording", lines[0])
        self.assertEqual((verdict["speed"], verdict["own_strokes"]), ("me", True))
        moves = [a for a in json.loads((self.out / "take/clip/actions.json").read_text())["actions"] if a["k"] == "move"]
        self.assertTrue(moves and all(m.get("real") for m in moves), moves)
        self.assertEqual([p.name for p in self.out.rglob("*strokes*")], [])

    def test_webgl_page_played_slowly(self):
        """The clocks of the page run at half speed; the clip must not show it."""
        code, lines, verdict = self.clip(FLOWS / "webgl.py", "--pace", "2")
        self.assertEqual(code, 0, lines)
        self.assertEqual(verdict["takes"][0]["pace"], 2)
        self.assertLess(verdict["takes"][0]["seconds"], 15)

    def test_profile(self):
        """A clip that moves and types like an invented user."""
        import habits
        import learn_fit
        import synthetic_users as su
        user = su.USERS["quick and sloppy"]
        mouse, typing = learn_fit.fit_mouse(su.seen_moves(user, 300, 1))[0], learn_fit.fit_typing(su.seen_keys(user, 6000, 1))[0]
        profile = {"name": habits.name_of(mouse, typing), "mouse": mouse, "typing": typing}
        path = Path(self.tmp.name) / "profile.json"
        path.write_text(json.dumps(profile))
        code, lines, verdict = self.clip(FLOWS / "stock.py", "--with", str(APPS / "stock"), "--url", str(APPS / "stock/index.html"), "--profile", str(path))
        self.assertEqual((code, lines[-1][:4]), (0, "PASS"), lines)
        self.assertIn("still a scripted recording", lines[0])
        self.assertEqual((verdict["speed"], verdict["profile"]), ("me", habits.checked(profile)))
        self.assertTrue(verdict["origin"].startswith("Scripted recording"))
        wpm = [a["wpm"] for a in json.loads((self.out / "take/clip/actions.json").read_text())["actions"] if a["k"] == "type" and a["chars"] >= 20]
        self.assertTrue(all(abs(v - typing["wpm"]) < 0.05 * typing["wpm"] for v in wpm), wpm)

    def test_wrong_selector_is_found_before_recording(self):
        code, lines, _ = self.clip(self.flow("stock.py", '"#save"', '"#store"'), "--url", str(APPS / "stock/index.html"))
        self.assertEqual(code, 1, lines)
        self.assertTrue(any("#store" in s for s in lines) and any("button#save" in s for s in lines), lines)
        self.assertFalse(any(s.startswith("TAKE") for s in lines))

    def test_failed_assert(self):
        code, lines, _ = self.clip(self.flow("stock.py", 'assert page.locator("#note").input_value() == "Re', 'assert page.locator("#note").input_value() == "XX'),
                                   "--url", str(APPS / "stock/index.html"), "--dry")
        self.assertEqual(code, 1, lines)
        self.assertIn("does not hold", " ".join(lines))

    def test_frozen_screen(self):
        code, lines, _ = self.clip(self.flow("cart.py", "ui.read(1.2, 1.6)", "ui.read(7.5, 7.6)"), "--url", str(APPS / "cart/after/index.html"))
        self.assertEqual(code, 1, lines)
        self.assertIn("nothing but the pointer changes for", " ".join(lines))

    def test_second_window(self):
        self.refused("another window", 'ui.page.evaluate("window.open(\'about:blank\', \'other\', \'width=300,height=200\')")')

    def refused(self, said, act, more="", last="ui.read(2.0, 2.4)"):
        """cart.py with `act` before its last rest must be refused with `said`."""
        flow = self.flow("cart.py", "ui.read(2.0, 2.4)", f"{act}\n    {last}", more)
        code, lines, verdict = self.clip(flow, "--url", str(APPS / "cart/after/index.html"), "--tries", "1")
        self.assertIn(code, (1, 3), lines)
        self.assertIn(said, " ".join(lines))
        return verdict

    def test_sabotaged_takes(self):
        """Real takes, each broken on purpose while it is recorded."""
        for said, act, last, more in (
                ("black or empty", "black()", "ui.read(2.0, 2.4)", BLACK),
                ("repeated frames in fast strokes", "stall(ui, 'ffmpeg', 0.05, 12)", "ui.read(2.0, 2.4)", STALL),
                ("the capture stood still", "stall(ui, 'ffmpeg', 0.5)", "ui.read(2.0, 2.4)", STALL),
                ("late: the machine was busy", "stall(ui, None, 0.2, 4)", "ui.read(2.0, 2.4)", STALL),
                ("the pointer is visible in", "pass", "ui.read(2.0, 2.4)", HIDDEN),
                ("the last change is on screen too briefly", "ui.page.evaluate(\"setTimeout(() => document.body.style.background = 'red', 1800)\")", "ui.read(2.0, 2.0)", ""),
                ("differ from the dry run's", "ui.mark(os.urandom(3).hex())", "ui.read(2.0, 2.4)", "\nimport os\n"),
                ("another window", "second() and ui.page.evaluate(\"window.open('about:blank', 'other', 'width=300,height=200')\")", "ui.read(2.0, 2.4)", SECOND),
                ("does not hold", "assert not second()", "ui.read(2.0, 2.4)", SECOND)):
            with self.subTest(said):
                verdict = self.refused(said, act, more, last)
                self.assertTrue(verdict["takes"], "refused before it was recorded")


if __name__ == "__main__":
    unittest.main()
