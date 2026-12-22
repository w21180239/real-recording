"""RealRecording: a flow file in, a checked clip out. Lint, fast dry run, takes, checks, choice, contact sheet, in a container.

  realrec flow.py --out out            one clip: out/clip.mp4, out/sheet.png
  realrec flow.py --out out --look     out/look.png and the names of the controls, to write a flow from
  realrec flow.py --out out --dry      lint and dry run only, seconds
  realrec doctor                       what is missing on this machine, and builds the recorder image
  realrec learn                        off by default: learn how you move and type (realrec learn --help)
  realrec track|pair|measure --help    measure a finished clip, put two takes side by side, print the planners' numbers
A flow with BEFORE and AFTER (or --before, --after) gives before.mp4, after.mp4 and pair.png.

URL, BEFORE, AFTER: http://..., or the path of an HTML file; its folder is then copied and served.
verdict.json has every check of every take; clip.log the full log; take/<clip>/ the planned moves.
Exit codes: 0 PASS; 1 the flow needs an edit; 2 wrong call or lint; 3 no take was good enough (machine busy:
run it again); 4 Docker, image or app did not start; 5 recorded on the real desktop, not checked.
"""
import argparse
import io
import json
import subprocess
import sys
import tarfile
import time
import uuid
from pathlib import Path
from urllib.parse import urlsplit

import habits
import human_input as hi
import lint
import record_container as rc
import strokes

HERE = Path(__file__).resolve().parent
PARTS = *rc.PARTS, "studio.py", "qc.py", "pair.py"
STROKES = "rec/strokes.json.gz"  # in the container, which is deleted with it
HOW = "realrec"  # how this program was called, for the hints it prints
CODES = {"flow": 1, "take": 3, "machine": 4}


def options():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("flow")
    ap.add_argument("--out", required=True, help="folder for the results")
    ap.add_argument("--look", action="store_true", help="only show the app as perform() finds it")
    ap.add_argument("--dry", action="store_true", help="only lint and dry run")
    ap.add_argument("--seed", type=int, default=7, help="same seed, same planned motion and typing")
    ap.add_argument("--tries", type=int, default=5, help="takes at most, each with the next seed (default 5)")
    ap.add_argument("--speed", choices=[*hi.SPEEDS, hi.ME], help="me: like this machine's user, from realrec learn; the default once it has learned enough. fast: a planned hand")
    ap.add_argument("--profile", metavar="FILE", help="a profile from another machine, or the verdict.json of an earlier clip: plan with that one")
    ap.add_argument("--set", action="append", default=[], metavar="NAME=VALUE", help="change one of the flow's VALUES")
    ap.add_argument("--url", help="instead of the flow's URL")
    ap.add_argument("--before", help="the build with the bug")
    ap.add_argument("--after", help="the fixed build")
    ap.add_argument("--serve", help="command that starts the app in the container (flow: SERVE)")
    ap.add_argument("--with", dest="files", action="append", default=[], metavar="PATH", help="copy this to /work (flow: FILES)")
    ap.add_argument("--base", help="your app's image, Debian 12 or later (flow: BASE)")
    ap.add_argument("--network", help="host, or container:NAME (flow: NETWORK)")
    ap.add_argument("--size", default="1920x1080")
    ap.add_argument("--fps", type=int, default=60)
    ap.add_argument("--grab", type=int, help="screen grabs per second, default twice --fps")
    ap.add_argument("--pace", type=int, default=1, choices=(1, 2, 4, 8),
                    help="play and capture this many times slower, for heavy pages (WebGL) or a weak PC; the clip has normal speed. Raised by itself when frames get lost")
    ap.add_argument("--memory", default="2500m", help="limit for the container")
    ap.add_argument("--keep-raw", action="store_true", help="also keep every take and its raw capture, in takes/")
    ap.add_argument("--real-desktop", action="store_true",
                    help="record the real Windows desktop with record.py: waits until nobody has used the PC for 5 minutes, then TAKES OVER its mouse and keyboard")
    return ap


def fail(code, text):
    print(f"FAIL {text}", flush=True)
    sys.exit(code)


def find(path, flow):
    """A path as written in the flow: beside the flow file, or from here."""
    for place in (flow.parent, Path.cwd()):
        if (place / path).exists():
            return (place / path).resolve()
    fail(2, f"{path} does not exist beside {flow.name} or in {Path.cwd()}")


def speed_of(args):
    """(speed, profile, strokes). A machine that learned something uses it unless told otherwise."""
    if args.profile:
        if args.speed in hi.SPEEDS:
            fail(2, f"--profile is for --speed me, not {args.speed}")
        try:
            return hi.ME, habits.load(args.profile), None
        except (OSError, ValueError) as e:
            fail(2, f"no profile in {args.profile}: {e}")
    if args.speed in hi.SPEEDS:
        return args.speed, None, None
    try:
        mine = habits.current()
    except (OSError, ValueError) as e:
        fail(2, f"the profile of this machine cannot be read ({e})\n     -> {HOW} learn fit, or --speed fast")
    own = strokes.find()
    if not mine and not own and args.speed:
        fail(2, f"--speed me needs something learned, and this machine has none\n     -> {HOW} learn --help, or --speed fast")
    return (hi.ME, mine, own) if mine or own else (hi.DEFAULT_SPEED, None, None)


def served(url, flow, files):
    """(address, whether our own server is needed). Adds the page's folder to files."""
    if "://" in url:
        return url, False
    page, tail = find(url.split("?")[0].split("#")[0], flow), url[len(url.split("?")[0].split("#")[0]):]
    parts = Path(url).parts
    top = page.parents[len(parts) - 2] if len(parts) > 1 and ".." not in parts and not Path(url).is_absolute() else page.parent
    files[f"work/{top.name}"] = top
    return f"http://localhost:8000/{top.name}/{page.relative_to(top).as_posix()}{tail}", True


def play(docker, tag, args, network, files, log):
    """Run the studio in a container: files in through stdin, results out through stdout."""
    name = f"realrec-{uuid.uuid4().hex[:8]}"
    cmd = [*docker, "run", "-i", "--rm", "--name", name, "--init", "--memory", args.memory, "--shm-size", "512m", "--cap-add", "SYS_NICE",
           "--network", network, tag, "sh", "-c",
           "tar xf - -C / && exec /opt/real-recording/bin/python /rec/skill/scripts/studio.py"]
    import threading
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    got = []
    reader = threading.Thread(target=lambda: got.append(p.stdout.read()))
    reader.start()
    try:
        data = rc.pack(files)
        threading.Thread(target=lambda: (p.stdin.write(data), p.stdin.close()), daemon=True).start()
        for line in p.stderr:
            log.write(line)
            if line.startswith(b"> "):
                print(line[2:].decode(errors="replace").rstrip(), flush=True)
        reader.join()
        p.wait()
    finally:
        if p.poll() is None:
            subprocess.run([*docker, "rm", "-f", name], capture_output=True)
    return got[0] if got else b""


def main():
    args, t0 = options().parse_args(), time.time()
    flow, out = Path(args.flow).resolve(), Path(args.out).resolve()
    if not flow.is_file():
        fail(2, f"no flow file {flow}")
    told, problems = lint.check(flow, pair=bool(args.before))
    if problems and not args.look:
        fail(2, f"{flow.name}: " + "\n     ".join(problems))
    if not hasattr(tarfile, "data_filter"):
        fail(4, f"Python {sys.version.split()[0]} is too old: 3.10.12, 3.11.4, or 3.12 and later")
    args.speed, profile, own = speed_of(args)
    if args.speed == hi.ME:
        what = " and ".join([*(["with this user's recorded mouse strokes"] if own else []), *([f"modelled on the profile {profile['name']}"] if profile else [])])
        print(f"SPEED me: {what}, still a scripted recording (--speed fast for the preset)", flush=True)
    if args.real_desktop:
        cmd = [sys.executable, str(HERE / "record.py"), str(flow), "--out", str(out), "--seed", str(args.seed), "--speed", args.speed]
        cmd += ["--profile", str(args.profile or habits.folder() / "profile.json")] if profile else []
        cmd += ["--strokes", str(own)] if own else []
        if subprocess.run(cmd + (["--url", args.url] if args.url else [])).returncode:
            fail(1, "record.py stopped, see above")
        print(f"RECORDED, NOT CHECKED {out / 'take.mp4'}: run {HOW} track on it and look at the frames")
        sys.exit(5)
    files, ours = {f"work/{flow.name}": flow}, False
    files |= {f"rec/skill/scripts/{n}": HERE / n for n in PARTS}
    if own:
        files[STROKES] = own
    for p in [*told.get("FILES", []), *args.files]:
        found = find(p, flow)
        files[f"work/{found.name}"] = found
    before, after = args.before or told.get("BEFORE"), args.after or told.get("AFTER")
    if bool(before) != bool(after):
        fail(2, "a pair needs both BEFORE and AFTER")
    targets = [("before", before), ("after", after)] if before else [("clip", args.url or told.get("URL"))]
    for i, (name, url) in enumerate(targets):
        if url:
            address, mine = served(url, flow, files)
            targets[i], ours = (name, address), ours or mine
    serve = args.serve or told.get("SERVE")
    if ours and serve:
        fail(2, "with SERVE give URL as http://localhost:PORT/...")
    network = args.network or told.get("NETWORK") or "bridge"
    for _, url in targets:
        if url and "://" in url and not ours and not serve and network == "bridge" and urlsplit(url).hostname in ("localhost", "127.0.0.1"):
            fail(2, f"nothing answers {url} inside the container: give the path of the HTML file as URL, or SERVE, or NETWORK = \"host\"")
    job = {"flow": f"/work/{flow.name}", "targets": targets, "static": ours, "serve": serve, "user": "viewer", "seed": args.seed, "again": None, "habits": profile, "strokes": f"/{STROKES}" if own else None,
           **{k: getattr(args, k) for k in ("speed", "set", "size", "fps", "grab", "tries", "pace", "look", "dry", "keep_raw")}}
    files["rec/job.json"] = json.dumps(job).encode()
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "clip.log", "wb") as log:
        try:
            docker = rc.find_docker()
            tag = rc.build(docker, args.base or told.get("BASE"), told.get("PACKAGES", ()), out / "build.log")
        except SystemExit as e:
            fail(4, f"{e}\n     -> {HOW} doctor says what is missing")
        data = play(docker, tag, args, network, files, log)
    if not data:
        fail(4, f"the container stopped early, see {out / 'clip.log'}")
    for old in ("clip.mp4", "before.mp4", "after.mp4", "sheet.png", "pair.png", "look.png", "apps.log", "verdict.json"):
        (out / old).unlink(missing_ok=True)
    with tarfile.open(fileobj=io.BytesIO(data)) as tar:
        tar.extractall(out, filter="data")
    got = json.loads((out / "verdict.json").read_text(encoding="utf-8"))
    if got.get("look"):
        print(f"LOOK {out / 'look.png'}\n{got['controls']}")
        return
    for c in got.get("clips", {}).values():
        print(f"CLIP {out / c['file']} {c['seconds']} s, {args.size}, {args.fps} fps, H.264, {c['repeats']} repeated frames, result on screen for the last {c['held']} s")
    for picture in ("sheet.png", "pair.png"):
        if (out / picture).exists():
            print(f"LOOK ONCE AT {out / picture}" + (" (first picture whole, the others cut to where things change)" if picture == "sheet.png" else ""))
    if got["pass"]:
        print(f"PASS in {time.time() - t0:.0f} s")
        return
    if got.get("on_screen"):
        print(f"ON SCREEN {got['on_screen'][:700]}")
    then = {"flow": "edit the flow and run the same command", "take": "run the same command again with another --seed",
            "machine": f"see {out / 'clip.log'} and apps.log beside it"}[got["kind"]]
    fail(CODES[got["kind"]], f"{got['reason']}\n     -> {then}")


if __name__ == "__main__":
    main()
