"""The realrec command: realrec flow.py --out out, or realrec doctor|learn|track|pair|measure|blind.

Needs no installation: python realrec.py flow.py --out out does the same.
"""
import importlib
import os
import sys
from pathlib import Path

VERSION = "0.1.1"
COMMANDS = "doctor", "learn", "track", "pair", "measure", "blind"


def main(how="realrec"):
    sys.path.insert(0, str(Path(__file__).resolve().parent))  # the scripts import each other by name
    # Into a pipe Windows would write its old code page, which garbles or refuses a path like C:/Users/<a name in Chinese>.
    os.environ["PYTHONIOENCODING"] = "utf-8"  # for the scripts this one starts
    for stream in sys.stdout, sys.stderr:
        if stream:
            stream.reconfigure(encoding="utf-8")
    args = sys.argv[1:]
    if args == ["--version"]:
        return print(VERSION)
    name = args.pop(0) if args and args[0] in COMMANDS else "clip"
    sys.argv = ["realrec" if name == "clip" else f"realrec {name}", *(args or ["--help"] * (name == "clip"))]
    try:
        tool = importlib.import_module(name)
    except ModuleNotFoundError as e:
        sys.exit(f"realrec {name} needs the package {e.name}: pip install numpy opencv-python-headless scikit-learn, or install real-recording[tools]")
    if name == "clip":
        tool.HOW = how
    tool.main()


if __name__ == "__main__":
    main(f'python "{Path(__file__).resolve()}"')
