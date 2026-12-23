"""Record one take of a flow on the real Windows desktop. IT TAKES OVER THE MOUSE AND KEYBOARD of this PC.

The window goes to a virtual display (docs/en/WINDOWS-DESKTOP.md); the input is the system's own.

  python record.py flow.py --out takes/1 --seed 7 [--speed fast|me] [--rehearse] [--idle 300] [--max-wait 120]
  python record.py flow.py --out takes/2 --again takes/1/take.json --set NAME=value

The flow is a Python file (see SKILL.md):
  URL = "http://..."            open this in a clean Chrome window, or
  LAUNCH = ["app.exe", ...]     start any other app
  SCALE = 1.25                  optional, Chrome device scale
  VALUES = {"NAME": "text"}     optional, what --set may change; use VALUES["NAME"] in the flow
  def prepare(ui): ...          optional, lay the page out before recording (DevTools, no system input)
  def perform(ui): ...          the take; ui.hand has the input, ui.page the Playwright page (Chrome)
"""
import argparse
import ctypes
import ctypes.wintypes as wt
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import human_input as hi
from human_input import user32

CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
CAPTURE = Path(__file__).resolve().parent / "windows"
VANISH_GET, VANISH_SET = 0x1020, 0x1021  # SPI_*MOUSEVANISH: hide the pointer while typing

if hi.WINDOWS:
    for f in ("GetForegroundWindow", "GetKeyboardLayout", "MonitorFromWindow"):
        getattr(user32, f).restype = ctypes.c_void_p


class MonitorInfo(ctypes.Structure):
    _fields_ = [("size", wt.DWORD), ("mon", wt.RECT), ("work", wt.RECT), ("flags", wt.DWORD)]


def capture_script(name, *args):
    r = subprocess.run(["pwsh", "-NoProfile", "-File", str(CAPTURE / name), *args],
                       capture_output=True, text=True, encoding="utf-8", timeout=120)
    print(r.stdout.strip(), flush=True)
    if r.returncode:
        raise RuntimeError(f"{name}: {r.stderr.strip()[-600:]}")
    return r.stdout


def screen_command():
    """REALREC_SCREEN_COMMAND, also from the user's settings: a program started before it was set does not have it."""
    command = os.environ.get("REALREC_SCREEN_COMMAND")
    if command is None and sys.platform == "win32":
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as key:
                command = winreg.QueryValueEx(key, "REALREC_SCREEN_COMMAND")[0]
        except OSError:
            pass
    return command


def switch_screen(word):
    """Run the user's command with "on" or "off", for a virtual display that is only on during a take."""
    command = screen_command()
    if not command:
        return
    r = subprocess.run(f"{command} {word}", capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    if r.returncode:
        raise RuntimeError(f"REALREC_SCREEN_COMMAND {word}: {(r.stderr or r.stdout).strip()[-600:]}")


def other_recording():
    r = subprocess.run(["tasklist", "/FI", "IMAGENAME eq ffmpeg.exe", "/NH"], capture_output=True)
    return b"ffmpeg.exe" in r.stdout


def wait_free(idle, limit):
    """Until nobody has used the machine for `idle` s and no other ffmpeg runs."""
    t0, said = time.time(), None
    while True:
        away, busy = hi.idle_seconds(), other_recording()
        if away >= idle and not busy:
            print(f"FREE idle={away:.0f}s", flush=True)
            return
        why = "another ffmpeg is running" if busy else f"last input under {idle} s ago"
        if why != said:
            print(f"WAIT {time.strftime('%H:%M:%S')} {why}", flush=True)
            said = why
        if time.time() - t0 > limit * 60:
            raise SystemExit(f"GAVE UP after {limit} min: {why}")
        time.sleep(3)


def windows():
    """{handle: process id} of the visible windows with a title."""
    found = {}

    @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    def each(h, _):
        owner = wt.DWORD()
        user32.GetWindowThreadProcessId(ctypes.c_void_p(h), ctypes.byref(owner))
        if user32.IsWindowVisible(ctypes.c_void_p(h)) and user32.GetWindowTextLengthW(ctypes.c_void_p(h)):
            found[h] = owner.value
        return True

    user32.EnumWindows(each, 0)
    return found


def image(pid):
    """Lower-case file name of a process."""
    kernel = ctypes.WinDLL("kernel32")
    kernel.OpenProcess.restype = ctypes.c_void_p
    h = ctypes.c_void_p(kernel.OpenProcess(0x1000, False, pid))
    buf, n = ctypes.create_unicode_buffer(1024), wt.DWORD(1024)
    kernel.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n))
    kernel.CloseHandle(h)
    return Path(buf.value).name.lower()


def main_window(app, name, before, timeout=20):
    """(window, process id). Store apps such as Notepad start a second process of the same name and
    leave. A name already running may hand over to the user's own session, so that is refused earlier."""
    end = time.time() + timeout
    while time.time() < end:
        for h, pid in windows().items():
            if pid == app.pid or before is not None and h not in before and image(pid) == name:
                return h, pid
        time.sleep(0.3)
    raise RuntimeError(f"process {app.pid} shows no window")


def bring_up(hwnd, x, y):
    """Put the window above the others and make sure a click at (x, y) lands on it. With the lid closed the
    virtual display is the only screen, so the user's own windows lie there too."""
    for after in (-1, -2):  # topmost, then normal again: needs no right to take the foreground
        user32.SetWindowPos(ctypes.c_void_p(hwnd), ctypes.c_void_p(after), 0, 0, 0, 0, 0x0013)
    time.sleep(0.3)
    user32.WindowFromPoint.argtypes, user32.WindowFromPoint.restype = [wt.POINT], ctypes.c_void_p
    user32.GetAncestor.argtypes, user32.GetAncestor.restype = [ctypes.c_void_p, wt.UINT], ctypes.c_void_p
    if user32.GetAncestor(user32.WindowFromPoint(wt.POINT(x, y)), 2) != hwnd:
        raise RuntimeError("another window covers the one to record")


class Ui:
    """Turns page elements into screen pixels and hands them to the Hand."""

    def __init__(self, hand, page, area, out):
        self.hand, self.page, self.area, self.out = hand, page, area, out
        self.ox, self.oy, self.dpr = area.left, area.top, 1.0
        self.t0, self.marks = time.perf_counter(), []

    def calibrate(self):
        """Find where the page's (0, 0) is on screen from one real mouse move."""
        if not self.page:
            return
        self.dpr = self.page.evaluate("devicePixelRatio")
        self.page.evaluate("addEventListener('mousemove', e => window.__hi = [e.clientX, e.clientY], true)")
        x, y = (self.area.left + self.area.right) // 2, (self.area.top + self.area.bottom) // 2
        for px, py in ((x - 9, y - 9), (x, y)):
            self.hand.put(px, py)
            time.sleep(0.3)
        seen = self.page.evaluate("window.__hi")
        if not seen:
            raise RuntimeError("the page did not see the mouse: is its window in front?")
        self.ox, self.oy = x - seen[0] * self.dpr, y - seen[1] * self.dpr

    def mark(self, name):
        """Name this moment: it goes to take.json, and pair.py shows the frame."""
        self.marks.append((name, time.perf_counter() - self.t0))
        print(f"T {self.marks[-1][1]:5.1f} {name}", flush=True)

    def wait_until(self, condition, timeout=15, settle=(0.25, 0.45)):
        """Poll condition() (read state only), then pause briefly. Returns its value."""
        end = time.perf_counter() + timeout
        while not (got := condition()):
            if time.perf_counter() > end:
                raise RuntimeError(f"still waiting after {timeout} s")
            self.hand.wait(0.05)
        self.hand.wait(*settle)
        return got

    def box(self, target):
        """Screen box (x, y, w, h) of a Playwright locator, or of (x, y) / (x, y, w, h): page CSS
        pixels in Chrome, pixels from the window's top left elsewhere."""
        if hasattr(target, "bounding_box"):
            b = target.bounding_box()
            if not b:
                raise RuntimeError(f"not visible: {target}")
            b = (b["x"], b["y"], b["width"], b["height"])
        else:
            b = (*target, 0, 0)[:4]
        return self.ox + b[0] * self.dpr, self.oy + b[1] * self.dpr, b[2] * self.dpr, b[3] * self.dpr

    def aim(self, target):
        """(x, y, size): a point people would hit, near the middle and rarely the exact centre, and
        how many px across the target is."""
        x, y, w, h = self.box(target)
        g = self.hand.rng.gauss
        fx, fy = (max(0.2, min(0.8, g(0.5, s))) for s in (0.11, 0.10))
        return x + w * fx, y + h * fy, min(w, h) or 40

    def move(self, target, loose=False):
        """loose: no exact target, as when the pointer only gets out of the way."""
        self.hand.move(*self.aim(target), loose=loose)

    def click(self, target, times=1):
        self.hand.click(*self.aim(target), times=times)

    def drag(self, start, end, keys=()):
        (x0, y0, size), (x1, y1, _) = self.aim(start), self.aim(end)
        self.hand.drag(x0, y0, x1, y1, size, keys)

    def type(self, text, park=None, **kw):
        """park: where to put the pointer first, so that it does not cover the text."""
        if park is not None:
            self.move(park, loose=True)
        self.hand.type(text, **kw)

    def scroll(self, notches):
        self.hand.scroll(notches)

    def read(self, lo=0.8, hi=1.2):
        """Give the viewer time to read. The pointer rests, or with --speed me sometimes shifts a little."""
        hand = self.hand
        if not hand.strokes:
            return hand.wait(lo, hi)
        end = hand.now() + hand.rng.uniform(lo, hi)  # the hand's clock: a dry run gives it a faster one
        hand.wait(0.3, 0.6)
        if hand.rng.random() < 0.5 and hand.at and hand.bounds and (plan := hand.strokes.fidget(hand.rng, *hand.at, hand.bounds)):
            if self.same_place(plan):
                hand.follow(plan, real=True)
        if (left := end - hand.now()) > 0:
            hand.wait(left)

    def same_place(self, plan):
        """Whether the pointer stays over one element all the way, so that the shift triggers nothing."""
        if not self.page:
            return False
        spots = [[(x - self.ox) / self.dpr, (y - self.oy) / self.dpr] for _, x, y in plan[::4] + plan[-1:]]
        return self.page.evaluate("s => { const e = s.map(p => document.elementFromPoint(...p)); return !!e[0] && e.every(x => x === e[0]) }", spots)


def load_flow(path):
    spec = importlib.util.spec_from_file_location("flow", path)
    flow = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(flow)
    return flow


def encoder():
    """NVENC when it works: software encoding drops frames at 1080p60, and the pointer stutters."""
    probe = ["ffmpeg", "-loglevel", "quiet", "-f", "lavfi", "-i", "color=s=640x360", "-frames:v", "5",
             "-c:v", "h264_nvenc", "-f", "null", "-"]
    if subprocess.run(probe).returncode == 0:
        return ["-c:v", "h264_nvenc", "-preset", "p4", "-cq", "14"]
    return ["-c:v", "libx264", "-preset", "ultrafast", "-crf", "12"]


def start_ffmpeg(raw, vdd, mon, area):
    """Grab a frame whenever the screen or the pointer changes. At framerate=60 ddagrab sleeps between
    frames, wakes unevenly, and a smooth pointer moves in jerks; asked for 1000 it never sleeps."""
    w, h = (area.right - area.left) // 2 * 2, (area.bottom - area.top) // 2 * 2
    return subprocess.Popen([
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
        "-init_hw_device", f"d3d11va=hc:{vdd[0]}", "-filter_hw_device", "hc", "-filter_complex",
        f"ddagrab=output_idx={vdd[1]}:framerate=1000:dup_frames=0:draw_mouse=1,hwdownload,format=bgra,"
        f"crop={w}:{h}:{area.left - mon.left}:{area.top - mon.top}[v]",
        "-map", "[v]", "-t", "600", *encoder(),
        "-pix_fmt", "yuv420p", str(raw)], stdin=subprocess.PIPE, creationflags=subprocess.HIGH_PRIORITY_CLASS)


def stop_ffmpeg(ff, hand):
    """A still screen gives no frames, and ffmpeg sees the quit key only at the next one: nudge the
    pointer until it goes. The nudges fall after the end of the cut."""
    if hand.foreign or not hand.at:
        ff.kill()  # somebody is at the machine: hands off, the take is lost anyway
        return
    ff.stdin.write(b"q")
    ff.stdin.close()
    x, y = hand.at
    for i in range(150):
        if ff.poll() is not None:
            return
        hand.put(x + i % 2, y)
        time.sleep(0.1)
    ff.kill()
    raise RuntimeError("ffmpeg did not finish; the recording is cut short")


def take(flow, args, out):
    home, front = hi.cursor(), user32.GetForegroundWindow()
    vanish, hwnd, old_layout = wt.BOOL(), None, None
    user32.SystemParametersInfoW(VANISH_GET, 0, ctypes.byref(vanish), 0)
    app = ff = pid = None
    before = windows()
    profile = tempfile.mkdtemp(prefix="realrec-")
    web = getattr(flow, "URL", None)
    name = None if web else Path(flow.LAUNCH[0]).name.lower()
    moved = switched = False
    try:
        with hi.Hand(args.seed, args.speed, args.habits, args.strokes) as hand:
            print(f"SEED {hand.seed}", flush=True)
            switched = True
            switch_screen("on")
            check = capture_script("find-vdd.ps1", "-Check")
            vdd = re.search(r"confirmed: adapter=(\d+) output_idx=(\d+)", check)
            if not vdd:
                raise RuntimeError("the virtual display did not pass its check")
            user32.SystemParametersInfoW(VANISH_SET, 0, None, 0)  # Chrome reads it when it starts
            if web:
                app = subprocess.Popen([
                    CHROME, f"--user-data-dir={profile}", f"--remote-debugging-port={args.port}", "--no-first-run",
                    "--no-default-browser-check", "--lang=en-US", "--disable-extensions",
                    "--allow-browser-signin=false",
                    f"--force-device-scale-factor={getattr(flow, 'SCALE', 1.25)}",
                    "--disable-features=Translate", "--new-window", web])
            else:
                if name in map(image, before.values()):
                    raise RuntimeError(f"{name} is already open: close it first, a new window could join it")
                app = subprocess.Popen(flow.LAUNCH)
            hwnd, pid = main_window(app, name, None if web else before)
            capture_script("place-window.ps1", "-Handle", str(hwnd))
            user32.ShowWindow(ctypes.c_void_p(hwnd), 3)  # maximised: clear of the taskbar
            time.sleep(1)
            mi = MonitorInfo(size=ctypes.sizeof(MonitorInfo))
            user32.GetMonitorInfoW(ctypes.c_void_p(user32.MonitorFromWindow(ctypes.c_void_p(hwnd), 2)), ctypes.byref(mi))

            pw = page = None
            if web:
                from playwright.sync_api import sync_playwright
                pw = sync_playwright().start()
            try:
                if pw:
                    pages = pw.chromium.connect_over_cdp(f"http://127.0.0.1:{args.port}").contexts[0].pages
                    page = next(p for p in pages if p.url.startswith(("http", "file:")))
                ui = Ui(hand, page, mi.work, out)
                if hasattr(flow, "prepare"):
                    flow.prepare(ui)
                # Preparing took a while: nobody may have come back, or started a recording, since.
                hand.check()
                if other_recording():
                    raise hi.SomebodyElse("another ffmpeg started meanwhile")

                moved = True
                hand.bounds = mi.work.left, mi.work.top, mi.work.right, mi.work.bottom
                # A click on the title bar brings the window to the front.
                title = (mi.work.left + mi.work.right) // 2, mi.work.top + 12
                bring_up(hwnd, *title)
                hand.put(*title)
                hand.press()
                time.sleep(0.08)
                hand.release()
                time.sleep(0.4)
                if user32.GetForegroundWindow() != hwnd:
                    raise RuntimeError("the window did not come to the front")
                # US keyboard, so keys mean what they say and no input-method bar shows.
                tid = user32.GetWindowThreadProcessId(ctypes.c_void_p(hwnd), None)
                old_layout = user32.GetKeyboardLayout(tid)
                user32.PostMessageW(ctypes.c_void_p(hwnd), 0x0050, None, ctypes.c_void_p(hand.us))
                time.sleep(0.8)
                ui.calibrate()
                if hasattr(flow, "START"):
                    hand.put(*ui.aim(flow.START)[:2])
                time.sleep(0.4)
                raw = out / "raw.mkv"
                if not args.rehearse:
                    ff = start_ffmpeg(raw, vdd.groups(), mi.mon, mi.work)
                    started = time.perf_counter()
                    time.sleep(1.5)
                    if ff.poll() is not None:
                        raise RuntimeError("ffmpeg did not start")
                ui.t0 = hand.t0 = time.perf_counter()
                flow.perform(ui)
                ui.mark("end")
                ended = time.perf_counter()
                length = ended - ui.t0
                lead = ui.t0 - started - 1.1 if ff else 0  # from the start of the clip to t0
                (out / "take.json").write_text(json.dumps({
                    "flow": str(Path(args.flow).resolve()), "url": web, "seed": hand.seed, "speed": args.speed, "habits": args.habits, "fps": args.fps,
                    "window": [mi.work.right - mi.work.left, mi.work.bottom - mi.work.top],
                    "scale": getattr(flow, "SCALE", 1.25) if web else None, "values": getattr(flow, "VALUES", {}),
                    "marks": [[name, round(lead + t, 2)] for name, t in ui.marks]}, indent=1, ensure_ascii=False), encoding="utf-8")
                (out / "actions.json").write_text(json.dumps({"seed": hand.seed, "speed": args.speed, "seconds": round(length, 1),
                                                              "actions": hand.log}, indent=1))
            finally:
                if ff and ff.poll() is None:
                    stop_ffmpeg(ff, hand)
                if pw:
                    pw.stop()
        if ff:
            mp4 = out / "take.mp4"
            # Even frames; skip most of the lead-in; hold the last picture, as a still screen gave no frames.
            subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(raw),
                            "-vf", f"fps={args.fps},tpad=stop_mode=clone:stop_duration=60,trim=start=0.8,setpts=PTS-STARTPTS",
                            "-t", f"{ended - started - 1.1:.2f}", "-c:v", "libx264", "-preset", "slow", "-crf", "17", "-pix_fmt", "yuv420p",
                            "-movflags", "+faststart", str(mp4)], check=True)
            print(f"RECORDED {mp4.resolve()}", flush=True)
    finally:
        if ff and ff.poll() is None:
            ff.kill()
        if old_layout:
            user32.PostMessageW(ctypes.c_void_p(hwnd), 0x0050, None, ctypes.c_void_p(old_layout))
            time.sleep(0.3)
        for p in {pid, app.pid if app and app.poll() is None else None} - {None}:
            subprocess.run(["taskkill", "/PID", str(p), "/T", "/F"], capture_output=True)
        user32.SystemParametersInfoW(VANISH_SET, 0, ctypes.c_void_p(vanish.value), 0)
        if moved:
            user32.SetCursorPos(*home)
        if front:
            user32.SetForegroundWindow(ctypes.c_void_p(front))
        time.sleep(1)
        shutil.rmtree(profile, ignore_errors=True)
        if switched:
            try:
                switch_screen("off")
            except (RuntimeError, OSError, subprocess.SubprocessError) as e:
                print(f"the display may still be on: {e}", flush=True)  # the take itself is fine
        print("CLEANED UP", flush=True)


def common_arguments(doc):
    """What this recorder and record_x11.py share."""
    ap = argparse.ArgumentParser(description=doc, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("flow")
    ap.add_argument("--out", required=True)
    ap.add_argument("--seed", type=int, help="same seed, same planned motion and typing")
    ap.add_argument("--speed", choices=[*hi.SPEEDS, hi.ME], default=hi.DEFAULT_SPEED, help="mouse and typing speed; me needs --strokes or --profile")
    ap.add_argument("--profile", help="a profile made by realrec learn, for --speed me")
    ap.add_argument("--strokes", help="recorded mouse strokes (strokes.py), for --speed me")
    ap.add_argument("--again", help="take.json of an earlier take: same seed, speed, fps, url and values")
    ap.add_argument("--set", action="append", default=[], metavar="NAME=VALUE", help="change one of the flow's VALUES")
    ap.add_argument("--url", help="open this instead of the flow's URL")
    ap.add_argument("--rehearse", action="store_true", help="do everything except record")
    ap.add_argument("--fps", type=int, default=60)
    return ap


def load_settings(args):
    """The flow with --again, --set and --url applied; --again also fills seed, speed, profile and fps."""
    flow = load_flow(args.flow)
    values, old = getattr(flow, "VALUES", {}), {}
    args.habits = getattr(args, "habits", None)  # the studio hands it over ready
    if getattr(args, "profile", None):
        import habits
        args.habits, args.speed = habits.load(args.profile), hi.ME
    if args.again:
        old = json.loads(Path(args.again).read_text(encoding="utf-8"))
        args.seed, args.speed, args.habits, args.fps = old["seed"], old["speed"], old.get("habits"), old["fps"]
        values.update(old["values"])
    if args.speed not in (*hi.SPEEDS, hi.ME):
        sys.exit(f"there is no speed {args.speed!r} any more: use me or fast")
    for item in args.set:
        name, _, value = item.partition("=")
        if name not in values:
            sys.exit(f"the flow has no VALUES[{name!r}]")
        values[name] = value
    if args.speed not in (*hi.SPEEDS, hi.ME):
        sys.exit(f"there is no speed {args.speed!r}: use {' or '.join((*hi.SPEEDS, hi.ME))}")
    if args.speed == hi.ME and not (args.habits or args.strokes):
        sys.exit("--speed me needs --strokes FILE or --profile FILE")
    if hasattr(flow, "URL"):
        flow.URL = args.url or old.get("url") or flow.URL
    return flow


def main():
    ap = common_arguments(__doc__)
    ap.add_argument("--idle", type=int, default=300, help="seconds without input before a take")
    ap.add_argument("--max-wait", type=int, default=120, help="minutes to wait for the machine to be free")
    ap.add_argument("--port", type=int, default=9388)
    args = ap.parse_args()
    flow, out = load_settings(args), Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    wait_free(args.idle, args.max_wait)
    try:
        take(flow, args, out)
    except hi.SomebodyElse as e:
        sys.exit(f"ABORTED: {e}. Run it again; it waits until the machine is free.")


if __name__ == "__main__":
    main()
