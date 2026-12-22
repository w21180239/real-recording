"""Check what realrec needs and build the recorder image when it is missing.

  realrec doctor [--prune]      --prune also removes recorder images of earlier versions

One line per item, OK or MISSING with the next step. Exit code 0 when realrec can run.
"""
import argparse
import os
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

import record_container as rc

NEED_MB = 2500


def old_images(docker):
    """Recorder images built from another version of the Dockerfile, also those with BASE or PACKAGES."""
    rows = subprocess.run([*docker, "images", "--format", "{{.Repository}}", "--filter", f"label={rc.LABEL}"], capture_output=True, text=True).stdout.split()
    now = subprocess.run([*docker, "images", "--format", "{{.Repository}}", "--filter", f"label={rc.LABEL}={rc.recipe()}"], capture_output=True, text=True).stdout.split()
    return sorted({r for r in rows if r.startswith("real-recording-")} - set(now))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--prune", action="store_true")
    args = ap.parse_args()
    bad = 0

    def line(ok, what, then=""):
        nonlocal bad
        bad += not ok
        print(("OK       " if ok else "MISSING  ") + what + (f"\n         -> {then}" if not ok else ""), flush=True)

    line(hasattr(tarfile, "data_filter"), f"Python {sys.version.split()[0]}", "Python 3.10.12, 3.11.4, or 3.12 and later")
    try:
        docker = rc.find_docker()
    except SystemExit as e:
        hint = {"nt": "Docker Desktop, or in WSL: sudo apt install docker.io"}.get(os.name, "Docker Desktop" if sys.platform == "darwin" else "sudo apt install docker.io")
        line(False, "Docker", f"{e}. To install: {hint}. Then run this again")
        sys.exit(1)
    line(True, f"Docker: {' '.join(docker)}")
    try:
        with tempfile.TemporaryDirectory() as tmp:
            tag = rc.build(docker, None, log=Path(tmp) / "build.log")
    except SystemExit as e:
        line(False, "recorder image", str(e))
        sys.exit(1)
    line(True, f"recorder image {tag}")
    said = subprocess.run([*docker, "run", "--rm", tag, "sh", "-c", "awk '/MemAvailable/{print int($2/1024)}' /proc/meminfo; nproc"],
                          capture_output=True, text=True).stdout.split()
    free, cores = (int(v) for v in said) if len(said) == 2 else (0, 0)
    line(free >= NEED_MB, f"{free} MB free for containers", f"a take wants {NEED_MB} MB: stop other containers, or give Docker more memory")
    line(cores >= 4, f"{cores} cores", "with fewer than 4 frames are dropped")
    if old := old_images(docker):
        if args.prune:
            subprocess.run([*docker, "rmi", *old], capture_output=True)
        print(f"{'REMOVED' if args.prune else 'OLD'}      {' '.join(old)}" + ("" if args.prune else "  (--prune removes them)"))
    print("READY" if not bad else "NOT READY")
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()
