"""The personal profile: where it is kept, what may be in it, and the limits of every figure.

A profile is a small JSON file made by `realrec learn` (learn_fit.py). human_input.py plans with its
"mouse" and "typing" numbers; a part that is missing is planned as in the preset. Nothing here reads the log.
"""
import hashlib
import json
import math
import os
import sys
from pathlib import Path

KEPT = 5  # older profiles that rollback can return to

# What the planner takes: (lowest, highest). Outside them a clip gets hard to follow, or fails its checks.
MOUSE = {"near": (0.5, 1.9), "far": (0.5, 1.9), "spread": (0.5, 2.2), "throw": (0.6, 2.0), "miss": (0.35, 2.4), "hit": (0.05, 8.0),
         "two": (0.1, 2.2), "bend": (0.1, 1.8), "skew": (0.75, 1.35), "dwell": (0.55, 3.0), "dwell_spread": (0.4, 1.8), "hold": (0.65, 1.8),
         "hold_spread": (0.5, 2.5)}
TYPING = {"wpm": (45, 130), "fixes": (0, 4.5), "redo": (0, 0.8), "hold": (50, 160), "hold_spread": (0.1, 0.45), "overlap": (0, 60),
          "word_start": (0.8, 2.2), "rhythm": (0.2, 0.65)}


def folder():
    """Everything the learning part keeps is in here, and nothing else is."""
    if told := os.environ.get("REALREC_DATA"):
        return Path(told) / "learn"
    clone = Path(__file__).resolve().parents[5]  # a clone with a my-data folder keeps it there; git ignores that folder
    if (clone / "my-data").is_dir() and (clone / "pyproject.toml").is_file():
        return clone / "my-data/learn"
    if os.name == "nt":
        base = Path(os.environ["LOCALAPPDATA"])
    elif sys.platform == "darwin":
        base = Path.home() / "Library/Application Support"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
    return base / "real-recording/learn"


def checked(profile):
    """Only what the planner needs: {"name", "mouse", "typing"}, numbers inside their limits. ValueError if it is no profile."""
    out = {"name": str(profile.get("name", "")) if isinstance(profile, dict) else ""}
    if not (out["name"].startswith("me-") and out["name"][3:].isalnum() and len(out["name"]) < 20):
        raise ValueError("not a profile")
    for part, limits in (("mouse", MOUSE), ("typing", TYPING)):
        got = profile.get(part)
        if got is None:
            out[part] = None
            continue
        if not isinstance(got, dict) or set(got) != set(limits) or not all(isinstance(v, (int, float)) and math.isfinite(v) for v in got.values()):
            raise ValueError(f"the {part} part of the profile is damaged")
        out[part] = {k: min(max(got[k], lo), hi) for k, (lo, hi) in limits.items()}
    if not (out["mouse"] or out["typing"]):
        raise ValueError("the profile is empty")
    return out


def load(path):
    """The profile in a file: one that `learn` wrote, or a verdict.json of a clip made with one."""
    got = json.loads(Path(path).read_text(encoding="utf-8"))
    return checked(got.get("profile") or got if isinstance(got, dict) else got)


def current(home=None):
    """This machine's profile, or None."""
    path = (home or folder()) / "profile.json"
    return load(path) if path.exists() else None


def name_of(mouse, typing):
    return "me-" + hashlib.sha256(json.dumps([mouse, typing], sort_keys=True).encode()).hexdigest()[:8]


def older(home):
    """Earlier profiles, the latest last."""
    return sorted(home.glob("profile-*.json"))


def save(home, profile):
    """Put a new profile in place in one step; the one before stays for rollback."""
    now, tmp = home / "profile.json", home / "profile.tmp"
    if now.exists():
        last = older(home)
        n = int(last[-1].stem[len("profile-"):]) + 1 if last else 1
        tmp.write_bytes(now.read_bytes())
        os.replace(tmp, home / f"profile-{n:06d}.json")
        for p in older(home)[:-KEPT]:
            p.unlink()
    tmp.write_text(json.dumps(profile, indent=1), encoding="utf-8")
    os.replace(tmp, now)


def rollback(home):
    """Back to the profile before this one. Returns its content, or None when there is none."""
    last = older(home)
    if not last:
        return None
    os.replace(last[-1], home / "profile.json")
    return json.loads((home / "profile.json").read_text(encoding="utf-8"))
