"""Run a command and watch this Windows desktop meanwhile: did anything touch the pointer, the focus or the screen?

  python tools/unnoticed.py -- realrec flow.py --out out

Samples every 20 ms: pointer position, foreground window, focused control, the time of the last input of any kind,
and the visible top-level windows. Meaningful while nobody uses the PC: a person's own input shows up too.
"""
import ctypes
import ctypes.wintypes as wt
import subprocess
import sys
import time

u = ctypes.WinDLL("user32")
u.GetForegroundWindow.restype = ctypes.c_void_p


class Last(ctypes.Structure):
    _fields_ = [("size", wt.UINT), ("time", wt.DWORD)]


class Gui(ctypes.Structure):
    _fields_ = [("size", wt.DWORD), ("flags", wt.DWORD), *((n, wt.HWND) for n in ("active", "focus", "capture", "menu", "move", "caret")), ("rect", wt.RECT)]


def windows():
    found = set()

    @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    def each(h, _):
        if u.IsWindowVisible(wt.HWND(h)):
            found.add(h)
        return True

    u.EnumWindows(each, 0)
    return found


def look():
    p, last, gui = wt.POINT(), Last(ctypes.sizeof(Last)), Gui(ctypes.sizeof(Gui))
    u.GetCursorPos(ctypes.byref(p))
    u.GetLastInputInfo(ctypes.byref(last))
    u.GetGUIThreadInfo(0, ctypes.byref(gui))
    return {"pointer": (p.x, p.y), "foreground": u.GetForegroundWindow(), "focus": gui.focus, "last input": last.time}


def main():
    t0, first, before, n, changes, new = time.time(), look(), windows(), 0, {}, set()
    p = subprocess.Popen(sys.argv[sys.argv.index("--") + 1:])
    while p.poll() is None:
        now, n = look(), n + 1
        for k, v in now.items():
            if v != first[k]:
                changes.setdefault(k, []).append(round(time.time() - t0, 2))
                first[k] = v
        if n % 5 == 0:
            new |= windows() - before
        time.sleep(0.02)
    print(f"WATCHED {time.time() - t0:.0f} s, {n} samples, exit code {p.returncode}")
    for k in first:
        print(f"{k}: " + (f"{len(changes[k])} changes, first at {changes[k][0]} s" if k in changes else "unchanged"))
    print(f"new visible windows: {len(new)}")
    sys.exit(bool(changes or new))


if __name__ == "__main__":
    main()
