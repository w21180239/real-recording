"""Record one take of a flow in a Linux container on a virtual display. The host needs only Docker.

  python record_container.py flow.py --out takes/1 --seed 7 [--base my-app:latest --serve "npm start"]
  python record_container.py flow.py --out takes/1 --seed 7 --network host --url http://localhost:3000

--base puts the recorder on top of your app's image (Debian 12 or later); --serve starts the app in it.
--network joins another network: host, or container:NAME for an app that runs in a container.
Other options go to record_x11.py: --speed, --again, --set, --url, --size, --fps, --grab, --rehearse.
Files are copied in and out, so the container sees nothing else of this machine.
"""
import argparse
import hashlib
import io
import json
import os
import shlex
import shutil
import subprocess
import sys
import tarfile
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
DOCKERFILE = HERE.parent / "container/Dockerfile"
LABEL = "real-recording.recipe"
PARTS = "human_input.py", "habits.py", "record.py", "record_x11.py", "finish.py", "track.py", "widgets.py", "strokes.py", "humantype.mjs"


def find_docker():
    """REALREC_DOCKER, docker on PATH, or the one inside the default WSL distribution."""
    if told := os.environ.get("REALREC_DOCKER"):
        return shlex.split(told)
    for cmd in (["docker"], ["wsl", "-u", "root", "-e", "docker"]):
        if shutil.which(cmd[0]) and subprocess.run([*cmd, "version"], capture_output=True).returncode == 0:
            return cmd
    sys.exit('no running Docker found; start Docker, or set REALREC_DOCKER, e.g. "wsl -d Ubuntu -u root -e docker"')


def dockerfile():
    """The recipe with container/pace.c inside: the build gets no other files."""
    return DOCKERFILE.read_bytes().replace(b"@pace.c@", DOCKERFILE.with_name("pace.c").read_bytes().strip()).replace(b"\r\n", b"\n")


def recipe():
    """Names this version of the Dockerfile; every image built from it carries it as a label."""
    return hashlib.sha256(dockerfile()).hexdigest()[:12]


def have(docker, image):
    """The image's id, or ''."""
    return subprocess.run([*docker, "image", "inspect", "-f", "{{.Id}}", image], capture_output=True, text=True).stdout.strip()


def make(docker, tag, text, args, log, note):
    """Build an image quietly; on failure the end of the log is shown."""
    print(f"BUILDING {tag} ({note})", flush=True)
    got = subprocess.run([*docker, "build", "--progress", "plain", "-t", tag, *args, "-"], input=text, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if log:
        Path(log).write_bytes(got.stdout)
    if got.returncode:
        tail = b"\n".join(got.stdout.splitlines()[-6:]).decode(errors="replace")
        sys.exit(f"{tail}\nthe image did not build; the base must be Debian 12 or later, packages must be Debian names")


def build(docker, base, packages=(), log=None):
    """Image with the recorder on top of base, built once per base image and Dockerfile. packages go on top of that."""
    text = dockerfile()
    ident = have(docker, base) if base else ""
    if base and not ident:
        if subprocess.run([*docker, "pull", "-q", base], stdout=subprocess.DEVNULL).returncode:
            sys.exit(f"no image {base}")
        ident = have(docker, base)
    label = ["--label", f"{LABEL}={recipe()}"]
    tag = "real-recording-" + hashlib.sha256(text + ident.encode()).hexdigest()[:12]
    more = "real-recording-" + hashlib.sha256((tag + " ".join(sorted(packages))).encode()).hexdigest()[:12]
    if packages and have(docker, more):
        return more
    if not have(docker, tag):
        make(docker, tag, text, label + (["--build-arg", f"BASE={base}"] if base else []), log, "once, some minutes")
    if not packages:
        return tag
    layer = (f"FROM {tag}\nRUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends "
             f"{' '.join(shlex.quote(p) for p in sorted(packages))} && rm -rf /var/lib/apt/lists/*\n")
    make(docker, more, layer.encode(), [], log, "once, for " + " ".join(packages))
    return more


def pack(files):
    """Tar of {name in the container: path or bytes}."""
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as tar:
        for name, what in files.items():
            if isinstance(what, bytes):
                info = tarfile.TarInfo(name)
                info.size = len(what)
                tar.addfile(info, io.BytesIO(what))
            else:
                tar.add(what, name)
    return buf.getvalue()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("flow")
    ap.add_argument("--out", required=True)
    ap.add_argument("--base", help="your app's image; default is plain Debian")
    ap.add_argument("--network", default="bridge")
    ap.add_argument("--with", dest="extra", action="append", default=[], metavar="PATH", help="also copy this beside the flow")
    ap.add_argument("--again")
    ap.add_argument("--strokes")
    ap.add_argument("--memory", default="2500m")
    args, rest = ap.parse_known_args()
    flow, out = Path(args.flow).resolve(), Path(args.out).resolve()
    files = {f"work/{flow.name}": flow}
    files |= {f"rec/skill/scripts/{n}": HERE / n for n in PARTS}
    files |= {f"work/{Path(p).resolve().name}": Path(p).resolve() for p in args.extra}
    if args.strokes:
        files["rec/strokes.json.gz"] = Path(args.strokes)
        rest += ["--strokes", "/rec/strokes.json.gz"]
    if args.again:
        files["rec/again.json"] = Path(args.again)
        rest += ["--again", "/rec/again.json"]
    files["rec/args"] = "\n".join([f"/work/{flow.name}", "--out", "/out", "--user", "viewer", *rest]).encode()
    docker = find_docker()
    tag, name = build(docker, args.base), f"realrec-{uuid.uuid4().hex[:8]}"
    out.mkdir(parents=True, exist_ok=True)
    try:
        subprocess.run([*docker, "create", "--name", name, "--init", "--memory", args.memory, "--shm-size", "512m", "--cap-add", "SYS_NICE", "--network", args.network,
                        tag, "/opt/real-recording/bin/python", "/rec/skill/scripts/record_x11.py", "@/rec/args"],
                       check=True, stdout=subprocess.DEVNULL)
        subprocess.run([*docker, "cp", "-", f"{name}:/"], input=pack(files), check=True, stdout=subprocess.DEVNULL)
        failed = subprocess.run([*docker, "start", "-a", name]).returncode
        got = subprocess.run([*docker, "cp", f"{name}:/out/.", "-"], capture_output=True).stdout
        if got:
            with tarfile.open(fileobj=io.BytesIO(got)) as tar:
                tar.extractall(out, filter="data")
    finally:
        subprocess.run([*docker, "rm", "-f", name], capture_output=True)
        print("CLEANED UP", flush=True)
    if failed:
        sys.exit("the take failed" + (f"; what the apps printed is in {out / 'apps.log'}" if (out / "apps.log").exists() else ""))
    note = out / "take.json"
    note.write_text(json.dumps({**json.loads(note.read_text(encoding="utf-8")), "flow": str(flow)}, indent=1, ensure_ascii=False), encoding="utf-8")
    if (out / "take.mp4").exists():
        print(f"COPIED {out / 'take.mp4'}", flush=True)


if __name__ == "__main__":
    main()
