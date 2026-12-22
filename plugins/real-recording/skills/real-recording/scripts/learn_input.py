"""The recorder behind `realrec learn`: Raw Input on Windows, and the autostart entry.

Raw Input with RIDEV_INPUTSINK hands over copies, so neither pointer nor keys ever wait for this process.
Left out: injected input, and times when a program has the full screen to itself or a game's window is in
front (a program under steamapps/common or on Windows' game list, or a window without a frame that covers its
monitor); for the mouse also while the pointer is hidden or clipped. To tell, the front program's path and
window shape are read; neither is logged, saved or printed.

A key is turned into its kind (letter, digit, ...) in events(), where it is read. Only a key that is down at
this moment is remembered as a number, to find its release.
"""
import ctypes
import ctypes.wintypes as wt
import hashlib
import json
import os
import struct
import subprocess
import sys
import time
import winreg
from pathlib import Path

import learn_log as ll

TAG = 0x52524543            # human_input.TAG: our own recordings
NAME = "RealRecordingLearn"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
GAMES_KEY = r"System\GameConfigStore\Children"
WS_CAPTION, WS_THICKFRAME = 0x00C00000, 0x00040000

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
P = ctypes.c_void_p
for lib, name, res, args in (
        (kernel32, "CreateMutexW", P, [P, wt.BOOL, wt.LPCWSTR]), (kernel32, "OpenMutexW", P, [wt.DWORD, wt.BOOL, wt.LPCWSTR]),
        (kernel32, "CreateEventW", P, [P, wt.BOOL, wt.BOOL, wt.LPCWSTR]), (kernel32, "SetEvent", wt.BOOL, [P]),
        (kernel32, "ResetEvent", wt.BOOL, [P]), (kernel32, "CloseHandle", wt.BOOL, [P]), (kernel32, "LocalFree", P, [P]),
        (kernel32, "WaitForSingleObject", wt.DWORD, [P, wt.DWORD]), (kernel32, "GetCurrentProcess", P, []),
        (kernel32, "CreateWaitableTimerExW", P, [P, wt.LPCWSTR, wt.DWORD, wt.DWORD]),
        (kernel32, "SetWaitableTimer", wt.BOOL, [P, P, wt.LONG, P, P, wt.BOOL]),
        (user32, "CreateWindowExW", P, [wt.DWORD, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD, *[ctypes.c_int] * 4, P, P, P, P]),
        (user32, "RegisterRawInputDevices", wt.BOOL, [P, wt.UINT, wt.UINT]),
        (user32, "GetRawInputBuffer", wt.UINT, [P, P, wt.UINT]), (user32, "GetRawInputDeviceInfoW", wt.UINT, [P, wt.UINT, P, P]),
        (user32, "MsgWaitForMultipleObjectsEx", wt.DWORD, [wt.DWORD, P, wt.DWORD, wt.DWORD, wt.DWORD]),
        (user32, "PeekMessageW", wt.BOOL, [P, P, wt.UINT, wt.UINT, wt.UINT]), (user32, "DispatchMessageW", ctypes.c_ssize_t, [P]),
        (user32, "EnumDisplayMonitors", wt.BOOL, [P, P, P, wt.LPARAM]), (user32, "GetCursorInfo", wt.BOOL, [P]),
        (user32, "GetClipCursor", wt.BOOL, [P]), (user32, "GetForegroundWindow", P, []),
        (user32, "GetWindowThreadProcessId", wt.DWORD, [P, P]), (user32, "GetClassNameW", ctypes.c_int, [P, wt.LPWSTR, ctypes.c_int]),
        (user32, "GetWindowLongW", wt.LONG, [P, ctypes.c_int]), (user32, "IsZoomed", wt.BOOL, [P]),
        (user32, "GetWindowRect", wt.BOOL, [P, P]), (user32, "MonitorFromWindow", P, [P, wt.DWORD]),
        (user32, "GetMonitorInfoW", wt.BOOL, [P, P]), (user32, "DestroyWindow", wt.BOOL, [P]),
        (kernel32, "OpenProcess", P, [wt.DWORD, wt.BOOL, wt.DWORD]),
        (kernel32, "QueryFullProcessImageNameW", wt.BOOL, [P, wt.DWORD, wt.LPWSTR, P]),
        (advapi32, "OpenProcessToken", wt.BOOL, [P, wt.DWORD, P]), (advapi32, "GetTokenInformation", wt.BOOL, [P, ctypes.c_int, P, wt.DWORD, P]),
        (advapi32, "ConvertSidToStringSidW", wt.BOOL, [P, P]), (advapi32, "SetFileSecurityW", wt.BOOL, [wt.LPCWSTR, wt.DWORD, P]),
        (advapi32, "ConvertStringSecurityDescriptorToSecurityDescriptorW", wt.BOOL, [wt.LPCWSTR, wt.DWORD, P, P])):
    fn = getattr(lib, name)
    fn.restype, fn.argtypes = res, args


class Device(ctypes.Structure):
    _fields_ = [("page", wt.USHORT), ("usage", wt.USHORT), ("flags", wt.DWORD), ("target", P)]


class CursorInfo(ctypes.Structure):
    _fields_ = [("size", wt.DWORD), ("flags", wt.DWORD), ("cursor", P), ("at", wt.POINT)]


class MonitorInfo(ctypes.Structure):
    _fields_ = [("size", wt.DWORD), ("monitor", wt.RECT), ("work", wt.RECT), ("flags", wt.DWORD)]


# --- what is left out -------------------------------------------------------------------------------

def game_window(exe, listed, cls, style, zoomed, window, monitor, system):
    """Is this a game's window? A Steam or Windows-listed game, or no frame and the whole monitor covered
    (taskbar included). Maximised windows keep a frame, Electron's too. `system`: the Windows folder, whose
    programs draw the desktop and full-screen overlays. exe "" (unreadable) leaves the window to decide."""
    exe = exe.lower()
    if "\\steamapps\\common\\" in exe or exe in listed:
        return True
    if cls in ("Progman", "WorkerW") or exe.startswith(system.lower()):
        return False
    framed = style & WS_CAPTION == WS_CAPTION or zoomed and style & WS_THICKFRAME
    covers = all(w <= m for w, m in zip(window[:2], monitor[:2])) and all(w >= m for w, m in zip(window[2:], monitor[2:]))
    return covers and not framed


def listed_games():
    """Programs Windows lists as games, lower case."""
    found = set()
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, GAMES_KEY) as root:
            for i in range(winreg.QueryInfoKey(root)[0]):
                try:
                    with winreg.OpenKey(root, winreg.EnumKey(root, i)) as child:
                        found.add(winreg.QueryValueEx(child, "MatchedExeFullPath")[0].lower())
                except OSError:
                    pass
    except OSError:
        pass
    return found


def program(hwnd):
    """Path of the window's program, "" when Windows will not say."""
    pid = wt.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    process = kernel32.OpenProcess(0x1000, False, pid.value)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not process:
        return ""
    path, n = ctypes.create_unicode_buffer(32768), wt.DWORD(32768)
    ok = kernel32.QueryFullProcessImageNameW(process, 0, path, ctypes.byref(n))
    kernel32.CloseHandle(process)
    return path.value if ok else ""


def in_game(hwnd, listed):
    """game_window() of a real window. What it reads goes no further."""
    if not hwnd:
        return False
    cls, window, info = ctypes.create_unicode_buffer(256), wt.RECT(), MonitorInfo(ctypes.sizeof(MonitorInfo))
    user32.GetClassNameW(hwnd, cls, 256)
    user32.GetWindowRect(hwnd, ctypes.byref(window))
    user32.GetMonitorInfoW(user32.MonitorFromWindow(hwnd, 2), ctypes.byref(info))  # the nearest monitor
    m = info.monitor
    return game_window(program(hwnd), listed, cls.value, user32.GetWindowLongW(hwnd, -16), user32.IsZoomed(hwnd),
                       (window.left, window.top, window.right, window.bottom), (m.left, m.top, m.right, m.bottom),
                       os.environ["SystemRoot"] + "\\")


# --- the machine ------------------------------------------------------------------------------------

def settings():
    """Screens as [x, y, width, height, scale %], pointer speed (1-20) and acceleration."""
    screens = []

    @ctypes.WINFUNCTYPE(wt.BOOL, P, P, ctypes.POINTER(wt.RECT), wt.LPARAM)
    def each(mon, _, r, __):
        dpi = wt.UINT()
        ctypes.windll.shcore.GetDpiForMonitor(P(mon), 0, ctypes.byref(dpi), ctypes.byref(wt.UINT()))
        c = r.contents
        screens.append([c.left, c.top, c.right - c.left, c.bottom - c.top, round(dpi.value / 0.96)])
        return True

    user32.EnumDisplayMonitors(None, None, each, 0)
    speed, accel = ctypes.c_int(), (ctypes.c_int * 3)()
    user32.SystemParametersInfoW(0x0070, 0, ctypes.byref(speed), 0)
    user32.SystemParametersInfoW(0x0003, 0, accel, 0)
    return {"screens": sorted(screens), "pointer_speed": speed.value, "acceleration": accel[2]}


class Devices:
    """Numbers devices by a salted hash, so the files say nothing about the hardware."""

    def __init__(self, home):
        self.path, self.seen = home / "devices.json", {}
        try:
            self.kept = json.loads(self.path.read_text())
        except (OSError, ValueError):
            self.kept = {"salt": os.urandom(8).hex(), "numbers": {}}

    def number(self, handle):
        if handle not in self.seen:
            name = "touchpad"
            if handle:
                buf, n = ctypes.create_unicode_buffer(512), wt.UINT(512)
                user32.GetRawInputDeviceInfoW(P(handle), 0x20000007, buf, ctypes.byref(n))
                name = buf.value
            key = hashlib.sha256((self.kept["salt"] + name).encode()).hexdigest()[:12]
            if key not in self.kept["numbers"]:
                self.kept["numbers"][key] = len(self.kept["numbers"]) + 1
                self.path.write_text(json.dumps(self.kept))
            self.seen[handle] = self.kept["numbers"][key]
        return self.seen[handle]


def private(home):
    """Make the folder, readable by this user only."""
    home.mkdir(parents=True, exist_ok=True)
    token, size, text, sd = P(), wt.DWORD(), wt.LPWSTR(), P()
    advapi32.OpenProcessToken(kernel32.GetCurrentProcess(), 0x0008, ctypes.byref(token))  # TOKEN_QUERY
    buf = ctypes.create_string_buffer(256)
    ok = advapi32.GetTokenInformation(token, 1, buf, 256, ctypes.byref(size))  # TokenUser
    ok = ok and advapi32.ConvertSidToStringSidW(P.from_buffer(buf), ctypes.byref(text))
    ok = ok and advapi32.ConvertStringSecurityDescriptorToSecurityDescriptorW(f"D:P(A;OICI;FA;;;{text.value})", 1, ctypes.byref(sd), None)
    ok = ok and advapi32.SetFileSecurityW(str(home), 0x80000004, sd)  # the access list, nothing inherited
    code = ctypes.get_last_error()
    kernel32.CloseHandle(token)
    kernel32.LocalFree(ctypes.cast(text, P))
    kernel32.LocalFree(sd)
    if not ok:
        raise ctypes.WinError(code)


# --- the recorder -----------------------------------------------------------------------------------

def events(buf, count):
    """Per RAWINPUT in the buffer: ("mouse", device handle, button flags, wheel, extra),
    ("key", handle, down, number, kind, extra) or ("touch",)."""
    at = 0
    for _ in range(count):
        kind, size, handle, _ = struct.unpack_from("<IIQQ", buf, at)
        if kind == 0:
            flags, data, extra = struct.unpack_from("<HhxxxxxxxxxxxxI", buf, at + 28)
            yield "mouse", handle, flags, data if flags & 0x0400 else 0, extra
        elif kind == 1:
            flags, vk, extra = struct.unpack_from("<HxxHxxxxI", buf, at + 26)
            if vk != 0xFF:  # part of a longer sequence
                yield "key", handle, not flags & 1, vk | (flags & 2) << 8, ll.kind_of(vk), extra
        else:
            yield ("touch",)
        at += size + 7 & ~7


class Fitter:
    """Starts `learn fit --auto` beside the recorder when new data was written, one at a time."""

    def __init__(self, home):
        self.home, self.child = home, None

    def __call__(self):
        if self.child and self.child.poll() is None:
            return
        self.child = subprocess.Popen([sys.executable, str(Path(__file__).with_name("learn.py")), "fit", "--auto"], stdin=subprocess.DEVNULL,
                                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=0x08000000 | 0x00004000)  # no window, below normal


def run(home):
    """Record until told to stop."""
    kernel32.SetErrorMode(0x0003)  # after a crash Windows must not make a dump: its memory holds input
    if (home / "paused").exists() or running():
        return
    mutex = kernel32.CreateMutexW(None, True, "Local\\" + NAME)
    if ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS: another one was faster
        return
    stop = kernel32.CreateEventW(None, True, False, f"Local\\{NAME}.stop")
    kernel32.ResetEvent(stop)
    nap = kernel32.CreateWaitableTimerExW(None, None, 2, 0x1F0003)  # high resolution, for this thread only
    hwnd = user32.CreateWindowExW(0, "STATIC", None, 0, 0, 0, 0, 0, P(-3), None, None, None)  # message only
    private(home)
    # A precision touchpad's pointer events carry no device, like injected ones; its own finger reports
    # (usage page 0x0D, usage 5) tell the two apart. Their content is not read.
    kinds = [(1, 2), (0x0D, 5)] + [(1, 6)] * (not (home / "mouse-only").exists())  # without (1, 6) Windows sends no key at all
    want = (Device * len(kinds))(*(Device(page, usage, 0x100, hwnd) for page, usage in kinds))  # RIDEV_INPUTSINK
    if not user32.RegisterRawInputDevices(want, len(kinds), ctypes.sizeof(Device)):
        raise ctypes.WinError(ctypes.get_last_error())
    log, keys, devices, fitter = ll.Log(home, settings), ll.KeyStats(home), Devices(home), Fitter(home)
    fitter()
    buf, room = ctypes.create_string_buffer(1 << 16), wt.UINT()
    info, clip, msg, full = CursorInfo(), wt.RECT(), wt.MSG(), ctypes.c_int()
    handles, due = (P * 1)(stop), ctypes.c_longlong(-ll.TICK_MS * 10000)
    touched = checked = -9.0
    last, dirty, alone = None, False, False
    front, game, judged, listed, relisted = None, False, -9.0, set(), -99.0
    try:
        while True:
            got = user32.MsgWaitForMultipleObjectsEx(1, handles, int(ll.IDLE * 1000) if dirty else 0xFFFFFFFF, 0x04FF, 4)
            if got == 0:
                return
            t = time.perf_counter()
            if got == 258:  # the burst is over
                log.flush(t)
                dirty = False
                continue
            acts, pressed, foreign, sealed = {}, [], False, log.sealed
            while True:
                room.value = len(buf)
                n = user32.GetRawInputBuffer(buf, ctypes.byref(room), 24)
                if n in (0, 0xFFFFFFFF):
                    break
                for what, *rest in events(buf, n):
                    if what == "touch":
                        touched = t
                    elif rest[-1] == TAG or not rest[0] and (what == "key" or t - touched > 0.15):
                        foreign = True
                    elif what == "key":
                        pressed.append(rest[1:4])
                    else:
                        a = acts.setdefault(rest[0], [0, 0])
                        a[0] |= rest[1] & 0x03FF
                        a[1] += rest[2]
                ctypes.memset(buf, 0, len(buf))
            while user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):
                user32.DispatchMessageW(ctypes.byref(msg))
            if t - checked > 1:
                ctypes.windll.shell32.SHQueryUserNotificationState(ctypes.byref(full))
                alone, checked = full.value == 3, t  # QUNS_RUNNING_D3D_FULL_SCREEN
                screen = [user32.GetSystemMetrics(i) for i in (76, 77, 78, 79)]
            if acts or pressed or foreign:
                top = user32.GetForegroundWindow()
                if top != front or t - judged > 1:  # a window can turn borderless without losing the front
                    if t - relisted > 60:
                        listed, relisted = listed_games(), t
                    front, judged, game = top, t, in_game(top, listed)
            if foreign or alone or game:
                keys.forget_held()
            else:
                for down, number, kind in pressed:
                    if not down:
                        keys.release(t, number)
                    elif keys.press(t, number, kind):
                        fitter()
            if acts or foreign:
                info.size = ctypes.sizeof(info)  # each call clears it
                seen = user32.GetCursorInfo(ctypes.byref(info)) and info.flags & 1
                user32.GetClipCursor(ctypes.byref(clip))
                clipped = clip.right - clip.left < screen[2] or clip.bottom - clip.top < screen[3]
                if foreign or alone or game or clipped or not seen:
                    log.skip()
                    last = None
                else:
                    for handle, (flags, wheel) in acts.items():
                        now = info.at.x, info.at.y, handle
                        if flags:
                            keys.skip()  # a click moves the caret
                        if now != last or flags or wheel:
                            log.add(t, info.at.x, info.at.y, devices.number(handle), "mouse" if handle else "touchpad", flags, wheel)
                            last, dirty = now, True
                if log.sealed != sealed:
                    fitter()
                kernel32.SetWaitableTimer(nap, ctypes.byref(due), 0, None, None, False)
                kernel32.WaitForSingleObject(nap, 100)
    finally:
        log.close()
        kernel32.CloseHandle(mutex)


# --- starting and stopping it -----------------------------------------------------------------------

def command():
    """The recorder's command line: without a console window."""
    python = Path(sys.executable).with_name("pythonw.exe")
    if not python.exists():
        sys.exit(f"{python} is missing: the recorder needs it to run without a window")
    return [str(python), str(Path(__file__).resolve().with_name("learn.py")), "run"]


def running():
    h = kernel32.OpenMutexW(0x00100000, False, "Local\\" + NAME)
    if h:
        kernel32.CloseHandle(h)
    return bool(h)


def start(home):
    detached, own_job = 0x00000008, 0x01000000
    try:
        subprocess.Popen(command(), creationflags=detached | own_job, close_fds=True)
    except PermissionError:  # some terminals, agents and CI runners keep what they start in their job
        subprocess.Popen(command(), creationflags=detached, close_fds=True)
        print("NOTE: the program you ran this from may end the recorder when it closes. After the next logon it runs on its own.")
    for _ in range(50):
        if running():
            return
        time.sleep(0.1)
    sys.exit(f"the recorder did not start; see {home / 'error.txt'}")


def halt():
    """Stop the recorder. True if it was running."""
    if running():
        kernel32.SetEvent(kernel32.CreateEventW(None, True, False, f"Local\\{NAME}.stop"))
        for _ in range(100):
            if not running():
                return True
            time.sleep(0.1)
        sys.exit("the recorder did not stop within 10 s")
    return False


def autostart(on=None):
    """The command Windows runs at logon, or None. on=True sets it, on=False removes it."""
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_ALL_ACCESS) as key:  # a new account has no such key
        try:
            if on:
                winreg.SetValueEx(key, NAME, 0, winreg.REG_SZ, subprocess.list2cmdline(command()))
            elif on is False:
                winreg.DeleteValue(key, NAME)
            return winreg.QueryValueEx(key, NAME)[0]
        except FileNotFoundError:
            return None
