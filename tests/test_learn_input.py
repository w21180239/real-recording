"""The Windows recorder: what it reads out of Raw Input, what it leaves out, and its loop.

Windows only. Registers for no input and sends none: the loop gets buffers made here.
"""
import ctypes
import io
import os
import random
import struct
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "plugins/real-recording/skills/real-recording/scripts"), str(ROOT / "tests")]
import habits
import learn
import learn_log as ll
import synthetic_users as su

if os.name == "nt":
    import learn_input as li

SCREEN = (0, 0, 1920, 1080)
POPUP, FRAMED = 0x94000000, 0x14CF0000  # without a frame; title bar and sizing border (Electron's too)
MAXIMIZED = (-8, -8, 1928, 1040)


def mouse(handle, flags=0, data=0, extra=0):
    return struct.pack("<IIQQ", 0, 48, handle, 0) + struct.pack("<HHHhIiiI", 0, 0, flags, data, 0, 3, 4, extra)


def key(vk, down=True, handle=5, extra=0):
    return struct.pack("<IIQQ", 1, 40, handle, 0) + struct.pack("<HHHHII", 30, 0 if down else 1, 0, vk, 0x100, extra)


TOUCH = struct.pack("<IIQQ", 2, 37, 9, 0) + bytes(13) + bytes(3)  # padded to 8


def judge(exe=r"D:\apps\tool.exe", cls="Any", style=POPUP, zoomed=False, window=SCREEN, listed=()):
    return li.game_window(exe, set(listed), cls, style, zoomed, window, SCREEN, "C:\\Windows\\")


@unittest.skipUnless(os.name == "nt", "the recorder is for Windows")
class GameTest(unittest.TestCase):
    def test_a_steam_or_listed_program_in_any_window(self):
        self.assertTrue(judge(r"E:\Steam\SteamApps\Common\Some Game\game.exe", style=FRAMED, window=(10, 10, 800, 600)))
        self.assertTrue(judge(r"D:\Games\Client.exe", style=FRAMED, window=(10, 10, 800, 600), listed=[r"d:\games\client.exe"]))
        self.assertFalse(judge(r"E:\Steam\steam.exe", style=FRAMED, window=(10, 10, 800, 600)))

    def test_no_frame_over_the_whole_monitor(self):
        for case in {}, {"window": (-1, -1, 1921, 1081)}, {"zoomed": True}, {"exe": ""}:  # an unreadable program: the window decides
            self.assertTrue(judge(**case), case)
        self.assertFalse(judge(window=(0, 0, 1920, 1032)))  # the taskbar shows
        self.assertFalse(judge(window=(100, 100, 900, 700)))

    def test_framed_and_maximised_windows_are_work(self):
        for case in ({"window": MAXIMIZED}, {"window": (-8, -8, 1928, 1088)}, {"style": 0x140F0000}, {"exe": "", "window": MAXIMIZED}):
            self.assertFalse(judge(**{"style": FRAMED, "zoomed": True, **case}), case)
        self.assertFalse(judge(style=FRAMED))

    def test_desktop_and_windows_overlays_are_not_games(self):
        self.assertFalse(judge(exe=r"C:\Windows\explorer.exe", cls="Progman"))
        self.assertFalse(judge(exe="", cls="WorkerW"))
        self.assertFalse(judge(exe=r"C:\WINDOWS\SystemApps\Input\TextInputHost.exe"))

    def test_real_windows(self):
        """Never shown, so nothing flashes on the screen."""
        u = li.user32
        wide, high = u.GetSystemMetrics(0), u.GetSystemMetrics(1)

        def window(style, x, y, w, h):
            hwnd = u.CreateWindowExW(0, "STATIC", None, style, x, y, w, h, None, None, None, None)
            self.addCleanup(u.DestroyWindow, hwnd)
            return hwnd

        self.assertTrue(li.in_game(window(0x80000000, 0, 0, wide, high), set()))  # WS_POPUP
        self.assertFalse(li.in_game(window(0x80000000, 0, 0, wide // 2, high // 2), set()))
        self.assertFalse(li.in_game(window(0x00CF0000, 0, 0, wide, high), set()))  # WS_OVERLAPPEDWINDOW
        self.assertTrue(li.in_game(window(0x00CF0000, 0, 0, 400, 300), {li.program(window(0x00CF0000, 0, 0, 40, 30)).lower()}))
        self.assertFalse(li.in_game(None, set()))
        self.assertIsInstance(li.listed_games(), set)


@unittest.skipUnless(os.name == "nt", "the recorder is for Windows")
class RecorderTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.home = Path(self.dir.name) / "learn"
        self.addCleanup(self.dir.cleanup)

    def play(self, wakes, fronts=None, shown=True):
        """Run the recorder's own loop. wakes: [(s, bytes of one Raw Input buffer)]; fronts: the window in front at each, 22 is a game."""
        wakes, at, fits = list(wakes), [-1], []

        def wait(*_):
            at[0] += 1
            return 1 if at[0] < len(wakes) else 0

        def read(buf, size, _):
            data, wakes[at[0]] = wakes[at[0]][1], (wakes[at[0]][0], b"")
            ctypes.memmove(buf, data, len(data))
            n, i = 0, 0
            while i < len(data):
                n, i = n + 1, i + (struct.unpack_from("<I", data, i + 4)[0] + 7 & ~7)
            return n

        def pointer(info):
            info._obj.flags, info._obj.at.x = int(shown), at[0]
            return True

        def free(rect):
            rect._obj.right = rect._obj.bottom = 100_000  # not clipped

        self.asked = asked = []
        clock = mock.Mock(perf_counter=lambda: 100 + wakes[min(at[0], len(wakes) - 1)][0])
        fake = {"MsgWaitForMultipleObjectsEx": wait, "GetRawInputBuffer": read, "RegisterRawInputDevices": lambda want, n, size: asked.append([(d.page, d.usage) for d in want]) or True,
                "GetForegroundWindow": lambda: fronts[at[0]] if fronts else 11, "GetCursorInfo": pointer, "GetClipCursor": free}
        with mock.patch.multiple(li.user32, **fake), mock.patch.object(li, "NAME", "RealRecordingLearnTest"), mock.patch.object(li, "time", clock), \
                mock.patch.object(li, "in_game", lambda hwnd, listed: hwnd == 22), mock.patch.object(li.kernel32, "WaitForSingleObject", lambda *a: 0), \
                mock.patch.object(li, "Fitter", lambda home: lambda: fits.append(at[0])):
            li.run(self.home)
        return fits

    def test_raw_input_buffer(self):
        raw = mouse(7, 0x0400, -120) + TOUCH + key(0x41) + key(0x0D, down=False) + key(0xFF) + mouse(0, 1, 0, li.TAG)
        self.assertEqual(list(li.events(raw, 6)), [("mouse", 7, 0x0400, -120, 0), ("touch",), ("key", 5, True, 0x41, "letter", 0),
                                                   ("key", 5, False, 0x0D, "enter", 0), ("mouse", 0, 1, 0, li.TAG)])

    def test_clicks_are_left_out_while_a_game_is_in_front(self):
        self.play([(i, mouse(7, ll.LEFT_DOWN)) for i in range(4)], fronts=[11, 22, 22, 33])
        [(path, _, clicks, _)] = ll.segments(self.home)
        self.assertEqual(clicks, 2)
        self.assertEqual([r[0] is None for r in ll.rows(ll.read_text(path))], [False, True])

    def test_mouse_only_never_asks_for_the_keyboard(self):
        one = [(0, mouse(7, ll.LEFT_DOWN))]
        self.play(list(one))
        self.assertIn((1, 6), self.asked[0])
        (self.home / "mouse-only").touch()
        self.play(list(one))
        self.assertEqual(self.asked, [[(1, 2), (0x0D, 5)]])

    def wakes(self, text, **how):
        return [(t, key(vk, down, **how)) for t, down, vk in su.strokes(su.USERS["average"], text, random.Random(3))]

    def test_typing_leaves_counts_and_no_text(self):
        """A known text goes in as Windows would hand it over; nothing in the folder tells it, or its order."""
        text = "Meet me at the grey harbour, pier seventeen. " * 14
        fits = self.play(self.wakes(text), shown=False)  # programs hide the pointer while somebody types
        [(path, n, _)] = ll.key_blocks(self.home)
        self.assertEqual((n, len(fits)), (ll.MIN_KEYS, 2))  # at the start, and after the block
        wrote = b"\n".join(p.name.encode() + p.read_bytes() for p in self.home.iterdir()).lower()
        for word in set(text.lower().replace(",", "").replace(".", "").split()) - {"at", "me"}:
            self.assertNotIn(word.encode(), wrote)
        self.assertEqual({p.name for p in self.home.iterdir()}, {path.name})

    def test_injected_and_game_keys_are_not_counted(self):
        text = "more than enough words to fill a whole block " * 14
        for how, fronts in (({"handle": 0}, None), ({"extra": li.TAG}, None), ({}, 22)):
            wakes = self.wakes(text, **how)
            self.play(wakes, fronts and [fronts] * (len(wakes) + 1))
            self.assertEqual(ll.key_blocks(self.home), [])

    def test_a_crash_names_the_place_and_no_value(self):
        self.home.mkdir()
        with mock.patch.dict(os.environ, {"REALREC_DATA": str(self.home.parent)}), mock.patch.object(sys, "argv", ["learn", "run"]), \
                mock.patch.object(ll.KeyStats, "press", side_effect=KeyError("secret 0x41")), redirect_stdout(io.StringIO()):
            with mock.patch.object(li, "run", lambda home: ll.KeyStats(home).press(0, 0x41, "letter")), self.assertRaises(SystemExit) as stop:
                learn.main()
        self.assertIsNone(stop.exception.__cause__)
        wrote = (self.home / "error.txt").read_text()
        self.assertIn("KeyError", wrote)
        self.assertNotIn("secret", wrote)
        self.assertNotIn("0x41", wrote)

    def test_paused_records_nothing(self):
        self.home.mkdir()
        (self.home / "paused").touch()
        self.play([(0, mouse(7, 1))])
        self.assertEqual([p.name for p in self.home.iterdir()], ["paused"])

    def test_the_folder_is_for_this_user_only(self):
        li.private(self.home)
        (self.home / "inside").write_text("x")
        saved = Path(self.dir.name) / "acl.txt"
        # Windows writes the built-in administrator, which CI runners use, as LA, and there does not mark a file's rule as inherited (ID).
        for path, rights in ((self.home, r"D:P\(A;OICI;FA;;;(S-1-|LA)"), (self.home / "inside", r"D:\(A;(ID)?;FA;;;(S-1-|LA)")):
            subprocess.run(["icacls", str(path), "/save", str(saved)], capture_output=True, check=True)
            rule = saved.read_text(encoding="utf-16-le").splitlines()[1]
            self.assertRegex(rule, "^" + rights)
            self.assertEqual(rule.count("(A;"), 1, rule)

    def test_starts_also_where_nothing_may_leave_the_job(self):
        with mock.patch.object(li.subprocess, "Popen", side_effect=[PermissionError(5), None]) as popen, \
                mock.patch.object(li, "running", return_value=True), redirect_stdout(io.StringIO()) as said:
            li.start(self.home)
        self.assertEqual(popen.call_count, 2)
        self.assertIn("may end the recorder", said.getvalue())

    def test_the_autostart_command_is_this_recorder_without_a_window(self):
        python, script, run = li.command()
        self.assertTrue(python.endswith("pythonw.exe") and Path(script).samefile(learn.__file__) and run == "run")

    def test_autostart_in_an_account_without_the_run_key(self):
        import winreg
        key = rf"Software\RealRecordingTest-{os.getpid()}"
        self.addCleanup(winreg.DeleteKey, winreg.HKEY_CURRENT_USER, key)
        with mock.patch.object(li, "RUN_KEY", key):
            self.assertIsNone(li.autostart())
            self.assertIn("learn.py", li.autostart(True))
            self.assertIsNone(li.autostart(False))


if __name__ == "__main__":
    unittest.main()
