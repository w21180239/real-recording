"""Record one take of a flow on a virtual X display: Linux, usually inside record_container.py's container.

  python record_x11.py flow.py --out takes/1 --seed 7 [--speed fast|me] [--serve "CMD"] [--size 1920x1080]

Same flow files, planners and output as record.py. Nobody else uses the display, so there is no idle
wait and no input guard. --serve starts the app first and waits until the flow's URL answers.
Needs Xvfb, openbox, ffmpeg, chromium, xclip, node, a cursor theme; Python: playwright, python-xlib, numpy.
"""
import json
import os
import shutil
import signal
import subprocess
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from types import SimpleNamespace

import numpy as np
from Xlib import X, XK, display
from Xlib.ext import xfixes, xtest  # noqa: F401  (xfixes adds the xfixes_* calls)
from Xlib.protocol import event

import human_input as hi
import record

NAMES = {"shift": "Shift_L", "ctrl": "Control_L", "alt": "Alt_L", "enter": "Return", "esc": "Escape", "tab": "Tab",
         "back": "BackSpace", "end": "End", "home": "Home", "left": "Left", "up": "Up", "right": "Right", "down": "Down",
         "delete": "Delete"}
LEAD = 0.4  # s of video before the flow starts
PACE_LIBRARY = "/opt/real-recording/pace.so"


class X11Hand(hi.Hand):
    """The Hand with XTest behind it. Key codes are X key codes."""

    def __enter__(self):
        self.d = display.Display()
        self.d.xfixes_query_version()
        self.root = self.d.screen().root
        self.vk = {k: self.d.keysym_to_keycode(XK.string_to_keysym(n)) for k, n in NAMES.items()}
        low, high = self.d.display.info.min_keycode, self.d.display.info.max_keycode
        table = self.d.get_keyboard_mapping(low, high - low + 1)
        self.spare = [low + i for i, syms in enumerate(table) if not any(syms)]
        self.lent = {}
        self.cursors, self.trail = {}, []  # cursor pictures seen; (clock, x, y) of every move event
        return self

    def __exit__(self, *exc):
        for code in list(self.down):
            self._key(code, up=True)
        if self.button:
            self._mouse(hi.LEFT_UP)
        self.d.close()

    def check(self):
        pass

    def _fake(self, kind, detail=0, **at):
        xtest.fake_input(self.d, kind, detail, **at)
        self.d.flush()  # waiting for the answer would hold the motion up while the server is grabbed

    def put(self, x, y):
        x, y = round(x), round(y)
        if self.bounds:
            x, y = hi._clip(x, self.bounds[0], self.bounds[2] - 1), hi._clip(y, self.bounds[1], self.bounds[3] - 1)
        self._fake(X.MotionNotify, x=x, y=y)
        self.at = (x, y)
        self.trail.append((time.time(), x, y))

    def _mouse(self, flags, x=0, y=0, data=0):
        if flags == hi.WHEEL:
            for kind in X.ButtonPress, X.ButtonRelease:
                self._fake(kind, 4 if data > 0 else 5)
            return
        self.button = flags == hi.LEFT_DOWN
        self._fake(X.ButtonPress if self.button else X.ButtonRelease, 1)

    def wait(self, lo, hi=None):
        self.snap()
        super().wait(lo, hi)
        self.snap()

    def snap(self):
        """Keep each cursor picture seen, so that track.py can find it in the video."""
        c = self.d.xfixes_get_cursor_image(self.root)
        img = np.array(c.cursor_image, np.uint32).reshape(c.height, c.width)
        self.cursors[f"{c.xhot},{c.yhot},{hash(img.tobytes()) & 0xFFFF}"] = img

    def _key(self, code, up=False):
        self._fake(X.KeyRelease if up else X.KeyPress, code)
        if up:
            self.down.pop(code, None)
        else:
            self.down[code] = True

    def _scan(self, ch):
        if ch == "\t":
            return self.vk["tab"]
        if not " " <= ch <= "~":
            return -1
        for code, index in self.d.keysym_to_keycodes(ord(ch)):
            if index < 2:
                return code | index << 8
        return -1

    def _text(self, text):
        """Characters without a key borrow unused ones. All of a chunk are mapped first, so that the
        app reads the new mapping once and the chunk arrives together."""
        for ch in dict.fromkeys(text):
            if ch not in self.lent:
                code = self.spare.pop(0)
                self.lent = {c: k for c, k in self.lent.items() if k != code}
                self.spare.append(code)
                self.lent[ch] = code
                sym = ord(ch) if ord(ch) < 256 else 0x1000000 | ord(ch)
                self.d.change_keyboard_mapping(code, [[sym, sym]])
        self.d.sync()
        time.sleep(0.03)
        for ch in text:
            self._fake(X.KeyPress, self.lent[ch])
            self._fake(X.KeyRelease, self.lent[ch])


def wait_for(what, get, timeout):
    """First true value of get(), which may raise meanwhile."""
    end, last = time.time() + timeout, None
    while time.time() < end:
        try:
            if got := get():
                return got
        except Exception as e:
            last = e
        time.sleep(0.2)
    raise RuntimeError(f"no {what} after {timeout} s" + (f": {last}" if last else ""))


def answers(url):
    try:
        urllib.request.urlopen(url, timeout=5).close()
    except urllib.error.HTTPError:
        pass  # an error page is an answer too
    return True


def maximise(d, timeout=60):  # Wine takes 22 s for its first window
    """Wait for the app's window, maximise it and give it the focus. Returns its title."""
    root, atom = d.screen().root, d.intern_atom

    def newest():
        got = root.get_full_property(atom("_NET_CLIENT_LIST"), X.AnyPropertyType)
        return got and len(got.value) and d.create_resource_object("window", got.value[-1])

    win = wait_for("window", newest, timeout)
    for kind, data in (("_NET_WM_STATE", [1, atom("_NET_WM_STATE_MAXIMIZED_VERT"), atom("_NET_WM_STATE_MAXIMIZED_HORZ"), 1, 0]),
                       ("_NET_ACTIVE_WINDOW", [2, X.CurrentTime, 0, 0, 0])):
        root.send_event(event.ClientMessage(window=win, client_type=atom(kind), data=(32, data)),
                        event_mask=X.SubstructureRedirectMask | X.SubstructureNotifyMask)
    d.sync()
    time.sleep(0.8)
    return win.get_wm_name()


class Screen:
    """A virtual X display with a window manager, and the programs started on it."""

    def __init__(self, size, logs, pace=1):
        """pace: how many times slower the clocks of all programs on it run (container/pace.c)."""
        self.w, self.h = map(int, size.split("x"))
        self.pace, self.env = pace, dict(os.environ)
        if pace != 1:
            self.env.update(LD_PRELOAD=PACE_LIBRARY, PACE=str(pace), PACE_MONO=str(time.monotonic_ns()), PACE_REAL=str(time.time_ns()))
        self.logs, self.running = logs, []
        r, put = os.pipe()
        # Input and the X server go before the app and the encoder. Without the right to do so nice only warns.
        self.run("nice", "-n", "-10", "Xvfb", "-displayfd", str(put), "-screen", "0", f"{self.w}x{self.h}x24", "-nolisten", "tcp", pass_fds=[put], env=self.env)
        os.close(put)
        with os.fdopen(r) as f:
            number = f.readline().strip()
        if not number:
            raise RuntimeError("Xvfb did not start, see apps.log")
        os.environ["DISPLAY"] = self.env["DISPLAY"] = f":{number}"
        self.run("openbox", env=self.env)
        d = display.Display()
        wait_for("window manager", lambda: d.screen().root.get_full_property(d.intern_atom("_NET_SUPPORTING_WM_CHECK"), X.AnyPropertyType), 15)
        d.close()  # an app that starts before it may never be listed

    def run(self, *cmd, **kw):
        self.running.append(subprocess.Popen(cmd, start_new_session=True, **{"stdout": self.logs, "stderr": self.logs, **kw}))
        return self.running[-1]

    def stop(self, programs=None):
        """End these programs, or all of them and the display."""
        programs = list(self.running if programs is None else programs)
        for p in programs:
            if p.poll() is None:
                os.killpg(p.pid, signal.SIGKILL)  # nothing of theirs is kept, and a polite end takes seconds
        for p in programs:
            p.wait()
            self.running.remove(p)


class App:
    """The flow's program on a Screen: starts at once, open() waits until it can be used."""
    BEHIND = "nice", "-n", "10"  # a repaint of the whole page can block the X server for a frame, less so from behind

    def __init__(self, screen, flow, serve=None, user=None, playwright=None):
        self.screen, self.flow, self.mine, self.widgets = screen, flow, [], None
        self.pw, self.browser, self.lent = playwright, None, bool(playwright)
        self.web, self.scale = getattr(flow, "URL", None), getattr(flow, "SCALE", 1.25)
        self.profile = tempfile.mkdtemp(prefix="realrec-")
        if serve:
            self._run("sh", "-c", serve)
        if self.web:
            wait_for(f"answer from {self.web}", lambda: answers(self.web), 120)
            browser = shutil.which("chromium") or shutil.which("google-chrome")
            self._run(browser, env=screen.env, *[f"--user-data-dir={self.profile}", "--remote-debugging-port=0", "--no-first-run", "--no-default-browser-check",
                      "--no-sandbox", "--test-type", "--lang=en-US", "--start-maximized", "--password-store=basic", "--disable-gpu", "--enable-unsafe-swiftshader",  # WebGL, drawn by the CPU
                      "--disable-extensions", "--allow-browser-signin=false", f"--force-device-scale-factor={self.scale}",
                      "--disable-features=Translate", self.web])
        elif hasattr(flow, "LAUNCH"):
            # Some programs show a warning when root runs them. Its own home: no settings from an earlier run.
            who, env = [], dict(screen.env)
            if user:
                who = ["runuser", "-u", user, "--"]
                shutil.chown(self.profile, user)
                env["HOME"] = self.profile
            if getattr(flow, "SCALE", 1) != 1:  # whole numbers only in GTK
                env.update(GDK_SCALE=str(round(flow.SCALE)), QT_SCALE_FACTOR=str(flow.SCALE))
            if shutil.which("dbus-daemon"):
                import widgets  # the accessibility tree of this program, for ui.widget()
                self.widgets = widgets.Tree(who, env, self.mine, screen)
            self._run(*who, *flow.LAUNCH, env=env)

    def _run(self, *cmd, **kw):
        self.mine.append(self.screen.run(*self.BEHIND, *cmd, **kw))

    def open(self, hand, out, patience=None):
        """Wait for the window, lay the page out, and return the Ui."""
        w, h = self.screen.w, self.screen.h
        self.title = maximise(hand.d)
        page = None
        if self.web:
            if not self.pw:
                from playwright.sync_api import sync_playwright
                self.pw = sync_playwright().start()
            port = wait_for("DevTools port", lambda: (Path(self.profile) / "DevToolsActivePort").read_text().split()[0], 40)
            self.browser = self.pw.chromium.connect_over_cdp(f"http://127.0.0.1:{port}")
            context = self.browser.contexts[0]
            page = wait_for("page", lambda: next((p for p in context.pages if p.url.startswith("http")), None), 40)
            if patience:
                page.set_default_timeout(patience * 1000)
        ui = X11Ui(hand, page, SimpleNamespace(left=0, top=0, right=w, bottom=h), out)
        ui.widgets = self.widgets
        hand.put(w // 2, h // 2)
        if hasattr(self.flow, "prepare"):
            self.flow.prepare(ui)
        hand.bounds = 0, 0, w, h
        ui.calibrate()
        if hasattr(self.flow, "START"):
            hand.put(*ui.aim(self.flow.START)[:2])
        return ui

    def close(self):
        if self.browser:
            self.browser.close()
        if self.pw and not self.lent:
            self.pw.stop()
        if self.widgets:
            self.widgets.close()
        self.screen.stop(self.mine)
        shutil.rmtree(self.profile, ignore_errors=True)


class X11Ui(record.Ui):
    widgets = None

    def calibrate(self):
        """As on Windows, but go on as soon as the page has seen the move."""
        if not self.page:
            return
        self.dpr = self.page.evaluate("devicePixelRatio")
        self.page.evaluate("addEventListener('mousemove', e => window.__hi = [e.clientX, e.clientY], true)")
        x, y = (self.area.left + self.area.right) // 2, (self.area.top + self.area.bottom) // 2
        seen = last = None
        for i in range(60):
            self.hand.put(x - 9 * (i % 2 == 0), y - 9 * (i % 2 == 0))
            time.sleep(0.05)
            seen = self.page.evaluate("window.__hi")
            # The answer for the place itself, twice the same: the window has stopped moving.
            if i % 2 and seen and seen == last:
                break
            last = seen if i % 2 else last
        else:
            raise RuntimeError("the page did not see the mouse: is its window in front?")
        self.ox, self.oy = x - seen[0] * self.dpr, y - seen[1] * self.dpr

    def widget(self, name=None, role=None, nth=0):
        """A control of a native program, by its accessible name, role or both."""
        if not self.widgets:
            raise RuntimeError("ui.widget is for LAUNCH programs; on a page use ui.page")
        return self.widgets.find(name, role, nth)


def grabber(screen, raw, rate):
    """ffmpeg that stamps every grab with the clock (-copyts), so the cut and the marks are exact."""
    return screen.run("ffmpeg", "-hide_banner", "-loglevel", "warning", "-y", "-copyts", "-f", "x11grab", "-framerate", str(rate),
                      "-draw_mouse", "1", "-thread_queue_size", "64", "-video_size", f"{screen.w}x{screen.h}", "-i", os.environ["DISPLAY"],
                      "-fps_mode", "passthrough", "-enc_time_base", "1:1000", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "12", "-threads", "4",
                      "-pix_fmt", "yuv420p", "-flush_packets", "1", str(raw), stdin=subprocess.DEVNULL)


def _nice(level):
    try:
        os.nice(level - os.nice(0))
    except PermissionError:
        pass


class CursorWatch(threading.Thread):
    """Keeps every cursor picture of the take, also one that shows only while the pointer crosses a text."""

    def __init__(self, hand):
        super().__init__(daemon=True)
        self.going, self.eye = True, SimpleNamespace(d=display.Display(), cursors=hand.cursors)
        self.eye.d.xfixes_query_version()
        self.eye.root = self.eye.d.screen().root
        self.start()

    def run(self):
        while self.going:
            X11Hand.snap(self.eye)
            time.sleep(0.012)
        self.eye.d.close()

    def stop(self):
        self.going = False
        self.join(2)


def perform(screen, ui, flow, args, out, capture=True):
    """Play the flow and record it. Writes actions.json, take.json and cursors.npz; returns what finish() needs."""
    hand, raw, ff, pace = ui.hand, out / "raw.mkv", None, screen.pace
    raw.unlink(missing_ok=True)
    time.sleep(0.4)
    _nice(-10)
    if capture:
        ff = grabber(screen, raw, (args.grab or 2 * args.fps) / pace)
        wait_for("video", lambda: raw.exists() and raw.stat().st_size, 15)
        time.sleep((LEAD + 0.5) * pace)  # the encoder has settled
    ui.t0, hand.t0 = record.time.perf_counter(), hi.time.perf_counter()  # with a pace both are slow clocks
    wall = time.time()
    watch = CursorWatch(hand)
    try:
        flow.perform(ui)
    finally:
        watch.stop()
    ui.mark("end")
    length = ui.marks[-1][1]
    time.sleep(0.3 * pace)
    hand.snap()
    _nice(0)
    if ff:
        if ff.poll() is not None:
            raise RuntimeError("ffmpeg stopped early, see apps.log")
        ff.send_signal(signal.SIGINT)
        ff.wait(30)
        screen.running.remove(ff)
    web = getattr(flow, "URL", None)
    note = {"flow": str(Path(args.flow).resolve()), "url": web, "seed": hand.seed, "speed": args.speed, "habits": args.habits, "strokes": hand.strokes and hand.strokes.id, "fps": args.fps, "pace": pace,
            "window": [screen.w, screen.h], "scale": getattr(flow, "SCALE", 1.25) if web else None, "values": getattr(flow, "VALUES", {}),
            "marks": [[n, round(LEAD + t, 2)] for n, t in ui.marks]}
    (out / "actions.json").write_text(json.dumps({"seed": hand.seed, "speed": args.speed, "seconds": round(length, 1),
                                                  "actions": hand.log}, indent=1))
    (out / "take.json").write_text(json.dumps(note, indent=1, ensure_ascii=False), encoding="utf-8")
    np.savez(out / "cursors.npz", **hand.cursors)
    return SimpleNamespace(raw=raw, start=wall - LEAD * pace, length=length + LEAD + 0.1, marks=note["marks"])


def take(flow, args, out):
    logs, screen, app = open(out / "apps.log", "wb"), None, None
    try:
        screen = Screen(args.size, logs)
        app = App(screen, flow, args.serve, args.user)
        with X11Hand(args.seed, args.speed, args.habits, args.strokes) as hand:
            print(f"SEED {hand.seed}", flush=True)
            ui = app.open(hand, out)
            print(f"WINDOW {app.title}", flush=True)
            got = perform(screen, ui, flow, args, out, capture=not args.rehearse)
        if not args.rehearse:
            import finish
            facts = finish.finish(got.raw, out / "take.mp4", got.start, got.length, args.fps, screen.w, screen.h)
            print("GRABBED {fps} fps, gap ms median {median} p99 {p99} max {max}".format(**facts["grab"]), flush=True)
            print(f"RECORDED {out / 'take.mp4'}", flush=True)
    finally:
        if app:
            app.close()
        if screen:
            screen.stop()
        logs.close()


def main():
    ap = record.common_arguments(__doc__)
    ap.fromfile_prefix_chars = "@"
    ap.add_argument("--serve", help="shell command that starts the app; runs beside the flow file")
    ap.add_argument("--user", help="run the flow's LAUNCH program as this user")
    ap.add_argument("--size", default="1920x1080")
    ap.add_argument("--grab", type=int, help="screen grabs per second; default twice --fps, which catches most one-frame changes")
    args = ap.parse_args()
    flow, out = record.load_settings(args), Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    os.chdir(Path(args.flow).resolve().parent)
    take(flow, args, out)


if __name__ == "__main__":
    main()
