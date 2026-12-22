"""The recorder of `realrec learn` as a live process, through the real commands. For a CI runner only.

DO NOT RUN THIS ON A COMPUTER THAT SOMEBODY USES. It starts the real recorder, which records whoever is at the
machine, writes the autostart entry of the current account, and sends mouse clicks and keys to whatever is in front.
It is skipped unless REALREC_LIVE=1 and the system is Windows.

  python -m unittest discover -s tests -p "test_learn_live.py" -v
"""
import ctypes
import os
import re
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "plugins/real-recording/skills/real-recording/scripts"
sys.path.insert(0, str(SCRIPTS))
LIVE = os.environ.get("REALREC_LIVE") == "1" and os.name == "nt"
if LIVE:
    import human_input as hi
    import learn_input as li
    import learn_log as ll


def recorders():
    """Process numbers of every `learn.py run`, also one that has not got its lock yet."""
    r = subprocess.run(["pwsh", "-NoProfile", "-Command", "Get-CimInstance Win32_Process -Filter \"Name like 'python%'\" | "
                        "ForEach-Object { \"$($_.ProcessId) $($_.CommandLine)\" }"], capture_output=True, text=True, encoding="utf-8", check=True, timeout=60)
    return [int(line.split()[0]) for line in r.stdout.splitlines() if re.search(r'learn\.py"?\s+run\b', line)]


def send(kind, **part):
    """One event through SendInput without our tag, as another program would send it."""
    if hi.user32.SendInput(1, ctypes.byref(hi._Input(kind, hi._Either(**part))), ctypes.sizeof(hi._Input)) != 1:
        raise RuntimeError("SendInput was blocked")


def press(vk, up=False):
    send(1, ki=hi._Key(vk, hi.user32.MapVirtualKeyW(vk, 0), hi.KEY_UP if up else 0, 0, 0))


@unittest.skipUnless(LIVE, "records whoever uses this machine: only for a CI runner, with REALREC_LIVE=1 on Windows")
class LiveTest(unittest.TestCase):
    def setUp(self):
        # Before anything can be cleaned up: somebody's own recorder must not be touched.
        if li.autostart() or li.running() or recorders():
            self.fail("a recorder is already set up on this machine: not touching it")
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.env = {**os.environ, "REALREC_DATA": self.dir.name}
        self.home = Path(self.dir.name) / "learn"

    def learn(self, *args, code=0, **how):
        r = subprocess.run([sys.executable, str(SCRIPTS / "realrec.py"), "learn", *args], env=self.env, capture_output=True, text=True,
                           encoding="utf-8", timeout=120, **(how or {"stdin": subprocess.DEVNULL}))
        self.assertEqual(r.returncode, code, r.stdout + r.stderr)
        return r.stdout + r.stderr

    def is_now(self, state):
        """The process, the autostart entry, `status` and the error file all agree with `state`."""
        self.assertFalse((self.home / "error.txt").exists() and (self.home / "error.txt").read_text())
        self.assertEqual(li.running(), state == "running")
        end = time.time() + 10
        while bool(recorders()) != (state == "running") and time.time() < end:  # it gives up its lock just before it ends
            time.sleep(0.3)
        self.assertEqual(bool(recorders()), state == "running")
        self.assertEqual(bool(li.autostart()), state != "off")
        said = self.learn("status")
        self.assertRegex(said, rf"(?m)^recorder\s+{state}\s*$")
        self.assertNotIn("another copy", said)
        self.assertRegex(said, r"(?m)^mouse\s+0\.00 h .* 0 clicks")
        self.assertRegex(said, r"(?m)^keys\s+0 counted")

    def test_the_whole_life_of_a_recorder(self):
        try:
            self.refuses()
            self.starts()
            self.leaves_out_what_programs_send()
            self.pauses_and_stops()
            self.forgets()
        finally:
            try:
                self.learn("forget")
            finally:
                li.autostart(False)
                li.halt()
                for pid in recorders():
                    subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True)

    def refuses(self):
        for stdin in {"stdin": subprocess.DEVNULL}, {"input": ""}, {"input": "yes\n"}:  # an answer through a pipe is no person
            self.assertIn("NOT STARTED", self.learn("start", code=1, **stdin))
            self.is_now("off")
        self.assertFalse(self.home.exists())

    def starts(self):
        self.assertIn("STARTED", self.learn("start", "--yes"))
        self.is_now("running")
        entry = li.autostart()
        self.assertIn(str(SCRIPTS / "learn.py").lower(), entry.lower())
        self.assertIn("pythonw.exe", entry.lower())
        saved = Path(self.dir.name) / "acl.txt"
        subprocess.run(["icacls", str(self.home), "/save", str(saved)], capture_output=True, check=True)
        rule = saved.read_text(encoding="utf-16-le").splitlines()[1]
        me = subprocess.run(["whoami", "/user", "/fo", "csv", "/nh"], capture_output=True, text=True, check=True).stdout.strip().split('"')[-2]
        self.assertEqual(rule.split("(", 1)[0], "D:P")  # nothing inherited
        me = "LA" if me.endswith("-500") and ";;;LA)" in rule else me  # how Windows writes the built-in administrator
        self.assertEqual(re.findall(r"\(.*?\)", rule), [f"(A;OICI;FA;;;{me})"])

    def leaves_out_what_programs_send(self):
        """More keys than a block needs, so that counted ones would be on disk."""
        before, idle = hi.cursor(), hi._LastInput(size=ctypes.sizeof(hi._LastInput))
        hi.user32.GetLastInputInfo(ctypes.byref(idle))
        since = idle.time
        for i in range(60):
            send(0, mi=hi._Mouse(3 if i < 40 else -1, 2, 0, 0x0001, 0, 0))
            time.sleep(0.01)
        self.assertNotEqual(hi.cursor(), before, "the pointer did not move, so this shows nothing")
        for flag in hi.LEFT_DOWN, hi.LEFT_UP:
            send(0, mi=hi._Mouse(0, 0, 0, flag, 0, 0))
            time.sleep(0.05)
        for i in range(ll.MIN_KEYS + 50):
            for up in False, True:
                press(0x41 + i % 2, up)
                time.sleep(0.004)
        hi.user32.GetLastInputInfo(ctypes.byref(idle))
        self.assertNotEqual(idle.time, since, "Windows saw no input, so this shows nothing")
        time.sleep(ll.IDLE + 1)  # the recorder writes when a burst is over
        self.is_now("running")
        self.assertEqual(list(self.home.iterdir()), [])

    def pauses_and_stops(self):
        self.learn("pause")
        self.is_now("paused")
        subprocess.run(li.autostart(), env=self.env, timeout=60)  # what Windows does at logon; it must end by itself
        self.is_now("paused")
        self.learn("resume")
        self.is_now("running")
        self.learn("stop")
        self.is_now("off")
        self.assertIn("off", self.learn("resume", code=1))
        self.is_now("off")
        self.assertEqual(list(self.home.iterdir()), [])  # also nothing that was held back until the end

    def forgets(self):
        self.learn("start", "--yes")
        self.is_now("running")
        self.assertIn("FORGOTTEN", self.learn("forget"))
        self.is_now("off")
        self.assertFalse(self.home.exists())


if __name__ == "__main__":
    unittest.main()
