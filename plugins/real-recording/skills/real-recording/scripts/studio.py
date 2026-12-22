"""Runs in the container for clip.py: dry run, takes, checks, choice, contact sheet. Not for calling by hand.

Lines for the caller start with "> " on stderr; the rest of stderr is the log. stdout is a tar of /out.
"""
import json
import os
import shutil
import sys
import tarfile
import threading
import time
import traceback
from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np
from Xlib import X, display

import finish
import human_input as hi
import pair
import qc
import record
import record_x11 as rx
import track

WORK, CLEAN, OUT = Path("/work"), Path("/work.clean"), Path("/out")
TILE = 640, 360
SLOWEST = 8
T0 = time.time()


def say(text):
    print(f"> {text}", file=sys.stderr, flush=True)


def stage(text):
    print(f"[{time.time() - T0:6.2f}] {text}", file=sys.stderr, flush=True)


class FastClock:
    """The hand's clock in a dry run: same plans and order of events, a fraction of the time."""

    def __init__(self, times):
        self.times, self.zero = times, time.perf_counter()

    def perf_counter(self):
        return self.zero + (time.perf_counter() - self.zero) * self.times

    def sleep(self, seconds):
        time.sleep(seconds / self.times)


class WindowWatch(threading.Thread):
    """Titles of windows that come up beside the first one."""

    def __init__(self, expected):
        super().__init__(daemon=True)
        self.expected, self.titles, self.going = expected, [], True
        self.d = display.Display()
        self.start()

    def run(self):
        root, atom = self.d.screen().root, self.d.intern_atom("_NET_CLIENT_LIST")
        while self.going:
            try:
                got = root.get_full_property(atom, X.AnyPropertyType)
                for w in list(got.value)[1:] if got else ():
                    title = str(self.d.create_resource_object("window", w).get_wm_name())
                    if title not in self.titles and not any(e in title for e in self.expected):
                        self.titles.append(title)
            except Exception:  # a window that closed meanwhile
                pass
            time.sleep(0.25)

    def stop(self):
        self.going = False
        self.join(2)
        return self.titles


def where(error, flow):
    """The flow's own line that failed, and the first line of the message."""
    lines = [f.lineno for f in traceback.extract_tb(error.__traceback__) if Path(f.filename).name == Path(flow).name]
    said, _, calls = str(error).partition("Call log:")
    said = " ".join(said.split()) or type(error).__name__
    if calls.strip():  # Playwright names the selector only there
        said += f" ({' '.join(calls.strip().splitlines()[0].split()).lstrip('- ')})"
    if isinstance(error, AssertionError):
        source = Path(flow).read_text(encoding="utf-8").splitlines()[lines[-1] - 1].strip() if lines else ""
        said = f"does not hold: {source}" + (f" ({error})" if str(error) else "")
    return (f"line {lines[-1]}: " if lines else "") + said


def on_screen(ui):
    """What a wrong selector could have meant, in one line."""
    try:
        if ui.page:
            got = ui.page.evaluate("""() => [...document.querySelectorAll('button,a,input,textarea,select,[role],[contenteditable],label')]
                .filter(e => e.getClientRects().length).slice(0, 25)
                .map(e => e.tagName.toLowerCase() + (e.id ? '#' + e.id : '') + ' ' + JSON.stringify((e.ariaLabel || e.innerText || e.placeholder || '').trim().slice(0, 30)))""")
        else:
            got = ui.widgets.inventory()[:25]
        return "; ".join(got)
    except Exception:
        return ""


class Studio:
    def __init__(self, job):
        self.job, self.logs, self.screen = job, open(OUT / "apps.log", "wb"), None
        self.set_pace(1)
        stage("screen up")
        self.pw = None
        if any(url for _, url in job.targets):
            from playwright.sync_api import sync_playwright
            self.pw = sync_playwright().start()  # once: starting it takes longer than starting the browser
        stage("playwright up")

    def set_pace(self, pace):
        """A new screen whose programs live `pace` times slower."""
        if self.screen:
            self.screen.stop()
        self.screen = rx.Screen(self.job.size, self.logs, pace)
        if self.job.static:
            self.screen.run(*rx.App.BEHIND, "python3", "-m", "http.server", "8000", "-d", str(WORK))

    def flow(self, url, seed):
        args = SimpleNamespace(**{**vars(self.job), "seed": seed, "url": url})
        flow = record.load_settings(args)
        if url:
            flow.URL = url  # also for a flow that names only BEFORE and AFTER
        return flow, args

    def begin(self, url, seed, fresh):
        """Start the app in a clean state."""
        if fresh and not self.job.static:
            for p in WORK.iterdir():
                shutil.rmtree(p) if p.is_dir() and not p.is_symlink() else p.unlink()
            shutil.copytree(CLEAN, WORK, symlinks=True, dirs_exist_ok=True)
        flow, args = self.flow(url, seed)
        if hasattr(flow, "reset"):
            flow.reset()
        return flow, args, rx.App(self.screen, flow, self.job.serve, self.job.user, self.pw)

    def dry(self, url, seed, times, patience):
        """Play the flow fast and unrecorded. Returns (marks, actions, problem)."""
        flow, args, app = self.begin(url, seed, times < 12)
        stage("dry: app started")
        hi.time, ui = FastClock(times), None
        try:
            with rx.X11Hand(seed, args.speed, args.habits, args.strokes) as hand:
                watch = WindowWatch(getattr(flow, "WINDOWS", []))
                try:
                    ui = app.open(hand, OUT, patience)
                    stage("dry: page ready")
                    wait_until = ui.wait_until
                    ui.wait_until = lambda condition, timeout=15, **kw: wait_until(condition, min(timeout, patience), **kw)
                    ui.t0, hand.t0 = time.perf_counter(), hi.time.perf_counter()
                    flow.perform(ui)
                    ui.mark("end")
                except Exception as e:
                    traceback.print_exc()
                    beside = f"; another window is up: {', '.join(watch.titles)}" if watch.titles else ""
                    return [], [], where(e, args.flow) + beside, type(e), on_screen(ui) if ui else ""
                finally:
                    extra = watch.stop()
                if extra:
                    return [], [], f"another window came up: {', '.join(extra)}; name it in WINDOWS if it belongs to the story", None, ""
                return [n for n, _ in ui.marks], hand.log, None, None, ""
        finally:
            hi.time = time
            app.close()
            stage("dry: closed")

    def rehearse(self, url, seed):
        """A dry run that fails is played again with more time, as some pages need it."""
        sure = NameError, AttributeError, TypeError, SyntaxError, KeyError, IndexError
        got = self.dry(url, seed, 12, 4)
        if got[2] and not (got[3] and issubclass(got[3], sure)):
            stage(f"dry run failed, once more with time: {got[2]}")
            got = self.dry(url, seed, 3, 10)
        return got

    def take(self, name, url, seed, expected, last=True):
        out = OUT / "takes" / f"{name}-{seed}"
        shutil.rmtree(out, ignore_errors=True)
        out.mkdir(parents=True)
        pace = self.screen.pace
        flow, args, app = self.begin(url, seed, True)
        stage(f"take: app started, pace {pace}")
        if pace != 1:
            hi.time = record.time = FastClock(1 / pace)
        try:
            with rx.X11Hand(seed, args.speed, args.habits, args.strokes) as hand:
                ui = app.open(hand, out, 10)
                stage("take: page ready")
                watch = WindowWatch(getattr(flow, "WINDOWS", []))
                try:
                    got = rx.perform(self.screen, ui, flow, args, out)
                except Exception as e:
                    traceback.print_exc()
                    return {"name": name, "seed": seed, "out": out, "repeats": 999, "checks": [("flow held", False, "flow", where(e, args.flow))]}
                finally:
                    extra = watch.stop()
                stage("take: played")
                log, trail, shapes = hand.log, hand.trail, track.shapes_of(hand.cursors)
        finally:
            hi.time = record.time = time
            app.close()
        stage("take: closed")
        if not last and (at := finish.doomed(got.raw, got.start, got.length, args.fps, trail, pace)):
            return {"name": name, "seed": seed, "pace": pace, "out": out, "repeats": 999,
                    "checks": [("no repeated frames", False, "take", f"the capture stalled in a stroke at {', '.join(map(str, at[:4]))} s: the machine was busy")]}
        clicks = [a["t"] + rx.LEAD + 0.45 for a in log if a["k"] == "click"]
        stills = [0.3, *(t for _, t in got.marks[:-1]), *(t for t in clicks if t < got.length), got.length - 0.05]
        facts = finish.finish(got.raw, out / "take.mp4", got.start, got.length, args.fps, self.screen.w, self.screen.h, shapes, trail, stills, pace)
        stage("take: cut and checked")
        if not self.job.keep_raw:
            got.raw.unlink()
        pictures = facts.pop("stills")
        checks = qc.judge(facts, log, got.marks, expected, extra)
        facts["held"] = round(facts["seconds"] - max((t for t, n in facts["changes"] if n > qc.POINTER), default=0), 1)
        facts["changes"] = len(facts["changes"])
        return {"name": name, "seed": seed, "pace": pace, "out": out, "checks": checks, "repeats": sum(n for _, n in facts["repeats"]),
                "facts": facts, "marks": got.marks, "pictures": pictures}

    def close(self):
        if self.pw:
            self.pw.stop()
        self.screen.stop()
        self.logs.close()


def tiles(times, marks, most=6):
    """Which pictures go on the sheet: first, last and every mark, then others as far as there is room."""
    got = [times[0], times[-1], *(t for t in times[1:-1] if any(abs(t - m) < 0.02 for m in marks))][:most]
    for t in times[1:-1]:
        if len(got) < most and min(abs(t - g) for g in got) > 0.5:
            got.append(t)
    return sorted(got)


def part(area, w, h, margin=60):
    """The box around everything that changed, in the screen's proportions and at least half its width."""
    x, y, bw, bh = area
    k = min(1, max(0.5, (bw + 2 * margin) / w, (bh + 2 * margin) / h))
    cw, ch = round(w * k), round(h * k)
    x, y = round(x + bw / 2 - cw / 2), round(y + bh / 2 - ch / 2)
    return max(0, min(x, w - cw)), max(0, min(y, h - ch)), cw, ch


def sheet(pictures, marks, area, path):
    """The first picture whole, the others cut to where things change, so that text stays readable."""
    cells, times = [], sorted(pictures)
    for t in tiles(times, marks):
        img = pictures[t]
        if cells:
            x, y, w, h = part(area, img.shape[1], img.shape[0])
            img = img[y:y + h, x:x + w]
        cell = cv2.resize(img, TILE, interpolation=cv2.INTER_AREA)
        cv2.rectangle(cell, (0, TILE[1] - 22), (64, TILE[1]), (40, 40, 40), -1)
        cv2.putText(cell, f"{t:.1f} s", (6, TILE[1] - 6), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1, cv2.LINE_AA)
        cells.append(cv2.copyMakeBorder(cell, 2, 2, 2, 2, cv2.BORDER_CONSTANT, value=(40, 40, 40)))
    if len(cells) % 2:
        cells.append(np.full_like(cells[0], 40))
    cv2.imwrite(str(path), np.vstack([np.hstack(cells[i:i + 2]) for i in range(0, len(cells), 2)]))


def run(job):
    """The verdict as a dict."""
    studio = Studio(job)
    try:
        if job.look:
            return look(studio)
        expected = {}
        for name, url in job.targets:
            t = time.time()
            marks, actions, problem, _, seen = studio.rehearse(url, job.seed)
            if problem:
                return {"pass": False, "reason": f"dry run{'' if name == 'clip' else ' of ' + name}: {problem}", "kind": "flow", "on_screen": seen}
            expected[name] = marks
            say(f"DRY RUN {'' if name == 'clip' else name + ' '}ok in {time.time() - t:.0f} s")
        seed, taken = job.seed, {name: [] for name, _ in job.targets}
        if job.dry:
            return {"pass": True, "dry": True}
        if qc.failed(qc.plan_checks(actions)):
            stage(f"seed {seed} plans: {qc.failed(qc.plan_checks(actions))}; taking the next")
            seed += 1
        if job.pace != 1:
            studio.set_pace(job.pace)
        for attempt in range(job.tries):
            for name, url in job.targets:
                # One seed for both halves of a pair: keep a good half.
                if any(t["seed"] == seed and not qc.failed(t["checks"]) for t in taken[name]):
                    continue
                got = studio.take(name, url, seed, expected[name], attempt == job.tries - 1)
                taken[name].append(got)
                bad = qc.failed(got["checks"])
                say(f"TAKE {'' if name == 'clip' else name + ' '}seed {seed}{'' if got.get('pace', 1) == 1 else f" at 1/{got['pace']} speed"}: " + ("; ".join(c[3] for c in bad) if bad else f"{got['facts']['seconds']} s, all {len(got['checks'])} checks ok"))
                if any(c[2] == "flow" for c in bad):
                    return verdict(job, taken, False)
            if all(not qc.failed(t[-1]["checks"]) for t in taken.values()):
                return verdict(job, taken, True)
            busy = [c for t in taken.values() for c in qc.failed(t[-1]["checks"]) if c[0] in qc.BUSY]
            if busy and studio.screen.pace < SLOWEST:
                studio.set_pace(min(2 * studio.screen.pace, SLOWEST))  # the same take, played slower: a busy machine then keeps up
                continue
            if len(job.targets) == 1 or any(c[0].startswith("moves") for t in taken.values() for c in qc.failed(t[-1]["checks"])):
                seed += 1
        return verdict(job, taken, False)
    finally:
        studio.close()


def verdict(job, taken, good):
    """Copy the kept takes to their final names."""
    got, kept = {"pass": good, "takes": [], "clips": {}}, {}
    for name, takes in taken.items():
        for t in takes:
            got["takes"].append({"clip": name, "seed": t["seed"], "pace": t.get("pace", 1), "failed": [c[3] for c in qc.failed(t["checks"])], **t.get("facts", {})})
        usable = [t for t in takes if "facts" in t]
        if not usable:
            continue
        t = kept[name] = usable[qc.best(usable)]
        to = OUT / "take" / name
        to.mkdir(parents=True, exist_ok=True)
        for f in t["out"].iterdir():
            if f.name != "take.mp4":
                shutil.copy(f, to)
        shutil.copy(t["out"] / "take.mp4", OUT / f"{name}.mp4")
        got["clips"][name] = {"file": f"{name}.mp4", "seconds": t["facts"]["seconds"], "seed": t["seed"], "held": t["facts"]["held"], "repeats": t["repeats"], "marks": t["marks"],
                              "checks": {c[0]: "ok" if c[1] else c[3] for c in t["checks"]}}
    if len(kept) == 2:
        a, b = (kept[n] for n, _ in job.targets)
        pair.sheet((OUT / "before.mp4", a["marks"][:-1]), (OUT / "after.mp4", b["marks"][:-1]), OUT / "pair.png")
    elif "clip" in kept:
        t = kept["clip"]
        sheet(t["pictures"], [m[1] for m in t["marks"][:-1]], t["facts"]["area"], OUT / "sheet.png")
    if not good:
        last = [t for takes in taken.values() for t in takes if qc.failed(t["checks"])][-1]
        bad = qc.failed(last["checks"])
        got["kind"] = "flow" if any(c[2] == "flow" for c in bad) else "take"
        got["reason"] = "; ".join(c[3] for c in bad)
    got["origin"] = "Scripted recording: played by a script with system input, not recorded by hand."
    return got


def look(studio):
    """A picture of the app as the flow finds it, and the controls by name."""
    flow, args, app = studio.begin(studio.job.targets[0][1], studio.job.seed, True)
    try:
        with rx.X11Hand(args.seed, args.speed, args.habits, args.strokes) as hand:
            ui = app.open(hand, OUT, 10)
            time.sleep(0.3)
            img = hand.root.get_image(0, 0, studio.screen.w, studio.screen.h, X.ZPixmap, 0xFFFFFFFF)
            img = np.frombuffer(img.data, np.uint8).reshape(studio.screen.h, studio.screen.w, 4)[:, :, :3]
            cv2.imwrite(str(OUT / "look.png"), cv2.resize(img, (1280, 1280 * studio.screen.h // studio.screen.w), interpolation=cv2.INTER_AREA))
            return {"pass": True, "look": True, "controls": on_screen(ui)}
    finally:
        app.close()


def main():
    sys.stdout, real = sys.stderr, sys.stdout  # stdout carries the files
    OUT.mkdir(exist_ok=True)
    job = SimpleNamespace(**json.loads(Path("/rec/job.json").read_text()))
    shutil.copytree(WORK, CLEAN, symlinks=True, dirs_exist_ok=True)
    os.chdir(WORK)
    try:
        got = run(job)
    except Exception as e:
        traceback.print_exc()
        got = {"pass": False, "kind": "machine", "reason": " ".join(str(e).split())[:300]}
    got["speed"] = job.speed
    got["own_strokes"] = bool(job.strokes)
    if job.habits:
        got["profile"] = job.habits  # realrec --profile verdict.json plans the same again
    got["seconds_in_container"] = round(time.time() - T0, 1)
    (OUT / "verdict.json").write_text(json.dumps(got, indent=1, ensure_ascii=False), encoding="utf-8")
    if got["pass"]:
        (OUT / "apps.log").unlink()
    if not job.keep_raw:
        shutil.rmtree(OUT / "takes", ignore_errors=True)
    with tarfile.open(fileobj=real.buffer, mode="w|") as tar:
        tar.add(OUT, ".")
    real.buffer.flush()
    stage("sent")


if __name__ == "__main__":
    main()
