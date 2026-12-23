"""The learning part: what it writes, that no key can be found in it, that a profile gets close to a user, and that nothing reaches a network.

Sends no input and reads none: everything is fed by the test.
"""
import ast
import io
import json
import math
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "plugins/real-recording/skills/real-recording/scripts"
sys.path[:0] = [str(SCRIPTS), str(ROOT / "tests")]
import clip
import habits
import human_input as hi
import learn
import learn_fit as lf
import learn_log as ll
import qc
import synthetic_users as su


class Folder(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.home = Path(self.dir.name)
        self.addCleanup(self.dir.cleanup)


# --- the mouse log ----------------------------------------------------------------------------------

def move(log, t, seconds, hz=125):
    """Steady movement; returns the time after it."""
    for i in range(int(seconds * hz)):
        log.add(t + i / hz, i % 1900, 500, 1, "mouse")
    return t + seconds


class LogTest(Folder):
    def test_idle_writes_nothing_and_is_not_active_time(self):
        log = ll.Log(self.home)
        t = move(log, 100.0, 10)
        move(log, t + 3600, 10)
        log.close()
        [(path, active, _, _)] = ll.segments(self.home)
        self.assertAlmostEqual(active, 20, delta=1)
        got = list(ll.rows(ll.read_text(path)))
        self.assertEqual(len(got), 2500)
        self.assertGreater(max(r[0] for r in got), 3_599_000)

    def test_segments_close_at_ten_active_minutes_and_after_a_day(self):
        log = ll.Log(self.home)
        t = move(log, 0.0, 1300, hz=20)
        self.assertEqual([round(s[1], -1) for s in ll.segments(self.home)], [600, 600])
        move(log, t + ll.SEG_AGE, 5, hz=20)
        self.assertEqual(len(ll.segments(self.home)), 3)
        log.close()

    def test_the_oldest_goes_at_either_cap(self):
        for caps, total, limit in (({"max_active": 1250}, 1, 1250), ({"max_bytes": 20_000}, 3, 20_000)):
            with self.subTest(caps), tempfile.TemporaryDirectory() as tmp:
                log = ll.Log(Path(tmp), **caps)
                move(log, 0.0, 3100, hz=20)
                log.close()
                segs = ll.segments(Path(tmp))
                self.assertTrue(0 < sum(s[total] for s in segs) <= limit)
                first = next(ll.rows(ll.read_text(segs[-1][0])))
                self.assertGreater(first[1], 0)  # the newest is still there

    def test_crash_loses_at_most_the_last_half_minute(self):
        log = ll.Log(self.home)
        move(log, 0.0, 100)
        log.f.close()  # the process dies: nothing flushed, sealed or renamed
        with open(log.part, "ab") as f:
            f.write(b"\x93half a block")
        ll.Log(self.home)
        [(path, active, _, _)] = ll.segments(self.home)
        self.assertGreater(active, 100 - ll.FLUSH - 1)
        self.assertFalse(list(self.home.glob("*.part")))
        self.assertTrue(all(len(r) == 6 for r in ll.rows(ll.read_text(path))))

    def test_left_out_input_breaks_the_track(self):
        log = ll.Log(self.home)
        log.add(0.0, 1, 1, 1, "mouse")
        log.skip()
        log.skip()
        log.add(0.5, 900, 1, 1, "mouse", ll.LEFT_DOWN)
        log.close()
        [(path, active, clicks, _)] = ll.segments(self.home)
        self.assertEqual((active, clicks), (0, 1))
        self.assertEqual([r[0] for r in ll.rows(ll.read_text(path))], [0, None])

    def test_changed_settings_start_a_segment(self):
        now = {"pointer_speed": 10}
        log = ll.Log(self.home, lambda: dict(now))
        t = move(log, 0.0, 5)
        now["pointer_speed"] = 12
        move(log, t + 10, 5)
        log.close()
        self.assertEqual(len(ll.segments(self.home)), 2)


STAMP = "20261216T000000Z"
BEGUN = ll.epoch(STAMP)
# at 0, 1, 2, 3, 4 and 4.5 s, clicks at 1 and 3 s
ROWS = ["@1 mouse", "0,1,1,1", "1000,2,2,1,1,0", "1000,3,3,1", "1000,4,4,1,1,0", "1000,5,5,1", "500,6,6,1"]


class DropTest(Folder):
    def setUp(self):
        super().setUp()
        ll.store(self.home, "seg-" + STAMP, "\n".join([json.dumps({"start": STAMP}), *ROWS]) + "\n")
        for n, (start, end) in enumerate((("20261216T000001Z", "20261216T000100Z"), ("20261216T000200Z", "20261216T000300Z"))):
            (self.home / f"keys-{start}-n50{n}.json").write_text(json.dumps({"start": start, "end": end}))

    def test_a_hole_is_marked_and_later_samples_keep_their_time(self):
        self.assertEqual(ll.drop(self.home, BEGUN + 2, BEGUN + 3), (2, 3.0, 1, 500))
        [(path, *_)] = ll.segments(self.home)
        self.assertEqual(path.name, f"seg-{STAMP}-a2-c1.csv.gz")
        self.assertEqual(ll.read_text(path).splitlines()[1:], ["@1 mouse", "0,1,1,1", "1000,2,2,1,1,0", "-", "3000,5,5,1", "500,6,6,1"])
        self.assertEqual([b[1] for b in ll.key_blocks(self.home)], [501])  # a block that touches the range goes whole
        self.assertFalse(list(self.home.glob("*.tmp")))

    def test_outside_the_range_nothing_is_rewritten(self):
        before = {p.name: p.read_bytes() for p in self.home.iterdir()}
        self.assertEqual(ll.drop(self.home, BEGUN + 1000, BEGUN + 2000), (0, 0, 0, 0))
        self.assertEqual({p.name: p.read_bytes() for p in self.home.iterdir()}, before)


# --- keys -------------------------------------------------------------------------------------------

SECRET = "Correct Horse 7 battery, staple 4921.\n"


def everything(folder):
    """All bytes in a folder, names included, packed files unpacked."""
    return b"\n".join(p.name.encode() + b"\n" + p.read_bytes() for p in sorted(Path(folder).rglob("*")) if p.is_file())


class KeyTest(Folder):
    def play(self, acts, **options):
        stats = ll.KeyStats(self.home, clock=lambda: STAMP, **options)
        for t, down, vk in acts:
            stats.press(t, vk, ll.kind_of(vk)) if down else stats.release(t, vk)
        return stats

    def typed(self, text, seed=1):
        return su.strokes({**su.USERS["average"], "slips": 0, "words": 0}, text, random.Random(seed))

    def test_fewer_keys_than_a_block_leave_nothing(self):
        stats = self.play(self.typed(SECRET * 13))
        self.assertGreater(stats.now.keys, 450)
        self.assertEqual(list(self.home.iterdir()), [])

    def test_neither_text_nor_order_is_written(self):
        """Two texts with the same keys in another order and the same rhythm per pair leave the same file."""
        self.play(self.typed(SECRET * 20))
        wrote = everything(self.home)
        self.assertEqual(len(ll.key_blocks(self.home)), 1)
        for word in SECRET.split() + [SECRET[::-1]]:
            for form in (word, word.lower(), word.upper(), ",".join(str(ord(c.upper())) for c in word), ",".join(hex(ord(c.upper())) for c in word)):
                if len(form) > 1 and not form.strip(".,").isdigit():
                    self.assertNotIn(form.encode(), wrote)
        self.assertNotIn(b"4921", wrote)
        block = json.loads(ll.key_blocks(self.home)[0][0].read_text())
        self.assertEqual(set(block), {"start", "end", "keys", "gaps", "holds", "overlaps", "bursts"})
        for cells in (*block["gaps"].values(), *block["holds"].values()):
            self.assertGreaterEqual(sum(cells.values()), ll.MIN_CELL)  # no entry stands alone
            self.assertEqual(list(cells), sorted(cells, key=int))  # sorted by length, not by time

    def test_other_letters_give_the_same_file(self):
        files = []
        for swap in (lambda c: c, lambda c: "zyxwvutsrqponmlkjihgfedcba"[ord(c.lower()) - 97] if c.isalpha() else str(9 - int(c)) if c.isdigit() else c):
            self.play([(t, down, ord(swap(chr(vk))) if chr(vk).isdigit() else ord(swap(chr(vk)).upper()) if 65 <= vk <= 90 else vk)
                       for t, down, vk in self.typed(SECRET * 20)])
            # The name holds the second it was written; the two may fall in different ones.
            files.append(re.sub(rb"keys-\d{8}T\d{6}Z", b"keys-TIME", everything(self.home)))
            for p in self.home.iterdir():
                p.unlink()
        self.assertEqual(*files)

    def test_rare_kinds_are_not_written(self):
        self.play(self.typed("plain words again and again " * 18 + "pin 4921 " + "and more plain words " * 4))
        block = json.loads(ll.key_blocks(self.home)[0][0].read_text())
        self.assertNotIn("digit", json.dumps(block))

    def test_what_is_left_out(self):
        a, ctrl, shift, left = 0x41, 0x11, 0x10, 0x25
        for name, acts, keys, gaps in (
                ("auto-repeat", [(0, 1, a), (0.5, 1, a), (0.53, 1, a), (0.56, 1, a), (0.6, 0, a), (0.7, 1, 0x42)], 2, 1),
                ("shortcut", [(0, 1, a), (0.1, 0, a), (0.2, 1, ctrl), (0.3, 1, 0x43), (0.4, 0, 0x43), (0.5, 0, ctrl), (0.6, 1, a)], 2, 0),
                ("arrow key", [(0, 1, a), (0.1, 0, a), (0.2, 1, left), (0.3, 0, left), (0.4, 1, a)], 2, 0),
                ("long pause", [(0, 1, a), (0.1, 0, a), (9, 1, a)], 2, 0),
                ("Shift keeps the rhythm", [(0, 1, a), (0.1, 0, a), (0.2, 1, shift), (0.3, 1, 0x42), (0.35, 0, shift)], 2, 1),
                ("a Ctrl that never came up", [(0, 1, ctrl), (60, 1, a), (60.1, 0, a), (60.2, 1, a)], 2, 1)):
            with self.subTest(name):
                now = self.play(acts).now
                self.assertEqual((now.keys, sum(sum(c.values()) for c in now.gaps.values())), (keys, gaps))

    def test_backspaces_are_counted_in_runs(self):
        back, acts, t = 0x08, [], 0.0
        for run in (1, 2, 6):
            for vk in [0x41] * 8 + [back] * run:
                acts += [(t, 1, vk), (t + 0.05, 0, vk)]
                t += 0.1
        acts += [(t, 1, 0x41), (t + 0.05, 0, 0x41), (t + 0.1, 1, back), (t + 0.6, 1, back), (t + 0.9, 0, back), (t + 1, 1, 0x41)]
        self.assertEqual(self.play(acts).now.bursts, {"1": 1, "2": 1, "4": 2})  # held down counts as many

    def test_an_overlap_is_seen(self):
        now = self.play([(0, 1, 0x41), (0.1, 1, 0x42), (0.12, 0, 0x41), (0.2, 0, 0x42), (0.3, 1, 0x43)]).now
        self.assertEqual(now.overlaps, {"letter>letter": 1})

    def test_the_oldest_blocks_go(self):
        self.play(self.typed(SECRET * 100), max_keys=1500)
        self.assertEqual(len(ll.key_blocks(self.home)), 3)


# --- profiles ---------------------------------------------------------------------------------------

PART = {"mouse": {k: 1 for k in habits.MOUSE}, "typing": dict(hi.TYPED)}


def profile(wpm=90, name="me-0123abcd"):
    return {"name": name, "mouse": dict(PART["mouse"]), "typing": {**PART["typing"], "wpm": wpm}}


class ProfileTest(Folder):
    def test_names_agree(self):
        self.assertEqual(set(habits.MOUSE), set(hi.PLAIN))
        self.assertEqual(set(habits.TYPING), set(hi.TYPED))
        self.assertEqual({v[0] for v in lf.REACTS.values()}, set(habits.MOUSE))
        for limits, preset in ((habits.MOUSE, hi.PLAIN), (habits.TYPING, hi.TYPED)):
            self.assertTrue(all(lo < preset[k] < up for k, (lo, up) in limits.items()))

    def test_save_keeps_five_and_rollback_goes_back(self):
        for wpm in range(80, 90):
            habits.save(self.home, profile(wpm))
        self.assertEqual(habits.current(self.home)["typing"]["wpm"], 89)
        self.assertEqual([habits.rollback(self.home)["typing"]["wpm"] for _ in range(5)], [88, 87, 86, 85, 84])
        self.assertIsNone(habits.rollback(self.home))
        self.assertEqual(habits.current(self.home)["typing"]["wpm"], 84)

    def test_only_numbers_inside_the_limits_get_through(self):
        got = habits.checked({**profile(500), "about": {"anything": 1}})
        self.assertEqual(set(got), {"name", "mouse", "typing"})
        self.assertEqual(got["typing"]["wpm"], habits.TYPING["wpm"][1])
        for bad in ([], {}, {"name": "C:/secret"}, {**profile(), "mouse": {"near": 1}}, {**profile(), "typing": {**PART["typing"], "wpm": "fast"}},
                    {**profile(), "mouse": None, "typing": None}, {**profile(), "mouse": {**PART["mouse"], "far": math.nan}}):
            with self.subTest(bad), self.assertRaises(ValueError):
                habits.checked(bad)

    def test_a_verdict_is_a_profile_too(self):
        (self.home / "verdict.json").write_text(json.dumps({"pass": True, "profile": profile()}))
        self.assertEqual(habits.load(self.home / "verdict.json"), profile())

    def test_which_speed_a_clip_gets(self):
        def ask(*args):
            return clip.speed_of(clip.options().parse_args(["flow.py", "--out", "o", *args]))
        with mock.patch.dict(os.environ, {"REALREC_DATA": str(self.home)}):
            self.assertEqual(ask(), ("fast", None, None))
            with redirect_stdout(io.StringIO()) as out, self.assertRaises(SystemExit) as stop:
                ask("--speed", "me")
            self.assertEqual(stop.exception.code, 2)
            self.assertIn("this machine has none", out.getvalue())
            (self.home / "learn").mkdir()
            habits.save(self.home / "learn", profile())
            self.assertEqual(ask(), ("me", profile(), None))
            self.assertEqual(ask("--speed", "fast"), ("fast", None, None))
            with mock.patch.object(clip.strokes, "find", lambda: "own"):  # recorded strokes, with a profile and without
                self.assertEqual(ask(), ("me", profile(), "own"))
                self.assertEqual(ask("--speed", "fast"), ("fast", None, None))
                (self.home / "learn/profile.json").rename(self.home / "kept.json")
                self.assertEqual(ask(), ("me", None, "own"))
                (self.home / "kept.json").rename(self.home / "learn/profile.json")
            other = self.home / "other.json"
            other.write_text(json.dumps(profile(70)))
            self.assertEqual(ask("--profile", str(other))[1]["typing"]["wpm"], 70)
            with mock.patch.object(clip.strokes, "find", lambda: "own"):
                self.assertIsNone(ask("--profile", str(other))[2], "another profile must not play this user's strokes")

    def test_extreme_profiles_keep_the_motion_checks(self):
        """Every factor alone at each limit, and all that make moves alike or nervous together."""
        low, high = ({k: v[i] for k, v in habits.MOUSE.items()} for i in (0, 1))
        cases = [{**hi.PLAIN, k: v} for side in (low, high) for k, v in side.items()]
        cases += [{**hi.PLAIN, "hit": low["hit"], "two": high["two"]}, {**hi.PLAIN, "hit": low["hit"], "two": low["two"], "spread": low["spread"]}]
        for own in cases:
            rng, bad = random.Random(5), 0
            for _ in range(60):
                log = []
                for _ in range(4):
                    log.append({"k": "move", **hi.shape(hi.plan_move(rng, 0, 0, rng.uniform(200, 900), rng.uniform(-300, 300), rng.uniform(20, 80), habits=own))})
                bad += bool(qc.failed(qc.plan_checks(log)))
            with self.subTest({k: v for k, v in own.items() if v != 1}):
                self.assertLess(bad / 60, 0.25)

    def test_same_seed_and_profile_same_plan(self):
        own = {**hi.PLAIN, "near": 1.3, "spread": 1.5}
        plan = lambda seed, h: hi.plan_move(random.Random(seed), 0, 0, 600, 200, habits=h)
        self.assertEqual(plan(7, own), plan(7, dict(own)))
        self.assertNotEqual(plan(7, own), plan(7, hi.PLAIN))


# --- learning ---------------------------------------------------------------------------------------

class FitTest(Folder):
    def test_more_moves_get_closer(self):
        for name, user in su.USERS.items():
            truth = su.seen_moves(user, 500, 1000)
            off = [su.mouse_off(user, n, truth, 1) for n in (0, 60, 500)]
            with self.subTest(name, off=off):
                self.assertTrue(off[0] > off[1] > off[2])
                self.assertLess(off[2], 0.5 * off[0])

    @unittest.skipUnless(shutil.which("node"), "needs node")
    def test_more_keys_get_closer(self):
        for name, user in su.USERS.items():
            truth = su.seen_keys(user, 10_000, 1000)
            off = [su.keys_off(user, n, truth, 1, 80) for n in (0, 1500, 10_000)]
            with self.subTest(name, off=off):
                self.assertTrue(off[0] > off[1] > off[2])
                self.assertLess(off[2], 0.5 * off[0])

    @unittest.skipUnless(shutil.which("node"), "needs node")
    def test_typing_preset_figures_are_the_planned_ones(self):
        self.assertLess(lf.apart(su.planned_typing(None, 5, 200), hi.TYPED, lf.TYPING), 5)

    def setUp(self):
        super().setUp()
        if "closer" not in self.id():  # the others need a profile, not a good one
            quick = mock.patch.object(lf, "DRAWS", (100, 150))
            quick.start()
            self.addCleanup(quick.stop)

    def fill(self, home, user, n_moves, n_keys, seed=1):
        log = ll.Log(home)
        su.moves(su.USERS[user], log, n_moves, seed)
        log.close()
        su.keys(su.USERS[user], ll.KeyStats(home), n_keys, seed)

    def test_a_fit_by_itself_when_enough_is_new(self):
        self.assertIsNone(lf.refit(self.home))
        self.fill(self.home, "slow and careful", 60, 1500)
        first = lf.refit(self.home)
        self.assertEqual(habits.current(self.home)["name"], first["name"])
        self.assertIsNone(lf.refit(self.home))  # nothing new
        self.assertGreater(first["mouse"]["near"], 1)
        self.assertLess(first["typing"]["wpm"], 95)
        said = lf.told(first)
        self.assertIn("words per minute", said)
        self.assertIn("overall: clips are", said)
        with self.subTest("after rollback it waits to be asked"):
            (self.home / "pinned").touch()
            with mock.patch.object(lf, "needed", lambda *a: True):
                self.assertIsNone(lf.refit(self.home))
                self.assertIsNotNone(lf.refit(self.home, force=True))

    def test_little_new_data_after_a_purge_does_not_undo_the_profile(self):
        self.fill(self.home, "slow and careful", 120, 0)
        first = lf.refit(self.home)
        learn.clean(self.home, learn.RECORDED)
        self.fill(self.home, "slow and careful", 40, 0)
        with mock.patch.object(lf, "needed", lambda *a: True):
            self.assertEqual(lf.refit(self.home)["mouse"], first["mouse"])

    def test_the_device_used_most_is_fitted(self):
        for kind, n, seed in (("mouse", 40, 1), ("touchpad", 90, 2)):
            log = ll.Log(self.home)
            add = log.add
            log.add = lambda t, x, y, dev, _, *more, kind=kind: add(t, x, y, dev, kind, *more)
            su.moves(su.USERS["average"], log, n, seed)
            log.close()
        self.assertEqual(lf.fit(self.home)["about"]["mouse"]["device"], "touchpad")


# --- promises ---------------------------------------------------------------------------------------

LEARNING = "learn.py", "strokes.py", "learn_log.py", "learn_fit.py", "learn_input.py", "habits.py", "human_input.py"
# Nothing of these opens a connection by itself.
ALLOWED = {"ast", "bisect", "ctypes", "datetime", "gzip", "hashlib", "json", "math", "os", "pathlib", "random", "re", "statistics", "struct", "subprocess",
           "sys", "tempfile", "threading", "time", "traceback", "winreg", "zlib"}


class PromiseTest(Folder):
    def test_learning_code_imports_nothing_that_reaches_a_network(self):
        own = {Path(n).stem for n in LEARNING}
        for name in LEARNING:
            for node in ast.walk(ast.parse((SCRIPTS / name).read_text(encoding="utf-8"))):
                names = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module] if isinstance(node, ast.ImportFrom) else []
                for module in names:
                    with self.subTest(file=name, module=module):
                        self.assertIn(module.split(".")[0], ALLOWED | own)
                if isinstance(node, ast.Call) and getattr(node.func, "attr", "") == "WinDLL" or isinstance(node, ast.Attribute) and getattr(node.value, "attr", "") == "windll":
                    lib = node.args[0].value if isinstance(node, ast.Call) else node.attr
                    with self.subTest(file=name, library=lib):
                        self.assertIn(lib, ("user32", "kernel32", "advapi32", "shcore", "shell32", "winmm"))
                if isinstance(node, ast.Call) and getattr(node.func, "id", "") in ("__import__", "eval", "exec"):
                    self.fail(f"{name} line {node.lineno}")

    def test_a_fit_runs_without_any_socket(self):
        (self.home / "learn").mkdir()
        FitTest.fill(self, self.home / "learn", "average", 60, 1500)
        code = "import sys; sys.modules['socket'] = sys.modules['_socket'] = None; sys.argv = ['learn', 'fit']; import learn; learn.main()"
        r = subprocess.run([sys.executable, "-c", code], cwd=SCRIPTS, env={**os.environ, "REALREC_DATA": str(self.home)}, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("PROFILE me-", r.stdout)

    def test_nothing_else_starts_the_recorder(self):
        for path in SCRIPTS.glob("*.py"):
            text = path.read_text(encoding="utf-8")
            with self.subTest(path.name):
                if path.name != "learn.py":
                    self.assertNotIn("import learn_input", text)
                if path.name not in ("learn.py", "learn_input.py"):
                    self.assertNotIn("learn.py", text)

    def run_learn(self, *args, **patches):
        with mock.patch.dict(os.environ, {"REALREC_DATA": str(self.home)}), mock.patch.object(sys, "argv", ["learn", *args]), \
                redirect_stdout(io.StringIO()) as out:
            learn.main()
        return out.getvalue()

    def test_start_wants_a_person(self):
        fake = mock.Mock()
        with mock.patch.object(learn, "recorder", lambda: fake), mock.patch.object(sys, "stdin", io.StringIO("yes\n")):
            with self.assertRaises(SystemExit) as stop:
                self.run_learn("start")
            self.assertIn("NOT STARTED", str(stop.exception))
            fake.start.assert_not_called()
            fake.autostart.assert_not_called()
            with mock.patch.object(sys, "stdin", mock.Mock(isatty=lambda: True)), mock.patch("builtins.input", side_effect=EOFError), \
                    self.assertRaises(SystemExit):
                self.run_learn("start")  # NUL on Windows: a terminal that answers nothing
            fake.autostart.assert_not_called()
            said = self.run_learn("start", "--yes")
        for word in ("Stored", "Never", str(self.home / "learn"), "learn stop", "learn forget"):
            self.assertIn(word, said)
        fake.autostart.assert_called_once_with(True)

    @unittest.skipIf(os.name == "nt", "the recorder exists here")
    def test_start_elsewhere_says_so(self):
        with self.assertRaises(SystemExit) as stop:
            self.run_learn("start", "--yes")
        self.assertIn("only on Windows", str(stop.exception))

    def test_commands(self):
        home, fake = self.home / "learn", mock.Mock()
        home.mkdir()
        fake.halt.return_value, fake.autostart.return_value = False, str(SCRIPTS / "learn.py")
        with mock.patch.object(learn, "recorder", lambda: fake), mock.patch.object(lf, "DRAWS", (100, 150)):
            FitTest.fill(self, home, "average", 60, 1500)
            self.assertIn("PROFILE me-", self.run_learn("fit"))
            self.assertIn("the preset is", self.run_learn("show"))
            self.assertIn("1500 counted", self.run_learn("status"))
            (home / "notes.txt").write_text("not ours")
            self.assertIn("DELETED", self.run_learn("purge"))
            self.assertEqual({p.name for p in home.iterdir()}, {"profile.json", "notes.txt"})
            self.run_learn("forget")
            self.assertEqual({p.name for p in home.iterdir()}, {"notes.txt"})
            fake.start.assert_not_called()  # it was not running


if __name__ == "__main__":
    unittest.main()
