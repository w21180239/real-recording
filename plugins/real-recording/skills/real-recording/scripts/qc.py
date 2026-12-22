"""Judge a take from numbers: every rule that decides whether a clip is good enough. No pictures, no packages.

Each check gives (name, ok, kind, what to say). kind: "take" is bad luck, another take helps; "flow" needs an edit.
"""
import statistics

LENGTH = 5, 60       # s
FROZEN = 6.0         # s in which nothing but a resting pointer changes
LEAD = 0.4           # s of video before the flow's clock starts (record_x11.LEAD)
HOLD = 0.8           # s the last change stays on screen
GAP = 60             # ms between two grabs of which the second shows something new
RESTLESS = 0.25      # share of frames with something new from which a page counts as always moving
POINTER = 150        # changed pixels of a 480x270 picture: more than a moved pointer
LATE = 40            # ms an input event came after its plan
BUSY = "no repeated frames", "even capture", "input on time"  # failures of a machine that did not keep up


def moves_of(actions):
    return [a for a in actions if a["k"] == "move" and a.get("px", 0) >= 120]


def alike(moves):
    """Three or more moves that all take the same time and the same corrections look like a machine."""
    if len(moves) < 3:
        return False
    ms = [m["ms"] for m in moves]
    return len({m["corrections"] for m in moves}) == 1 and (max(ms) - min(ms)) / statistics.mean(ms) < 0.10


def nervous(moves):
    """Two corrections in most moves look unsure."""
    return len(moves) >= 3 and sum(m["corrections"] >= 2 for m in moves) / len(moves) > 0.6


def plan_checks(actions):
    """What the seed alone decides: known after the dry run, before anything is recorded."""
    m = [a for a in moves_of(actions) if not a.get("real")]  # a recorded stroke is a person's as it is
    return [("moves differ", not alike(m), "take", "the moves are too alike"),
            ("moves calm", not nervous(m), "take", "two corrections in most moves")]


def still(changes, seconds, actions=()):
    """(longest stretch without a change, when it starts). A small change counts only during an action: a resting hand drifts."""
    busy = [(a["t"] + LEAD - 0.1, a["t"] + LEAD + a.get("ms", 0) / 1000 + 1) for a in actions]
    at = [0.0, *(t for t, n in changes if n > POINTER or any(a <= t <= b for a, b in busy)), seconds]
    return max((b - a, a) for a, b in zip(at, at[1:]))


def judge(facts, actions, marks, expected_marks, windows=()):
    """facts: from finish.finish(). windows: titles that came up beside the program's own."""
    repeats = sum(n for _, n in facts["repeats"])
    seen = 1 - facts["unseen"] / facts["moving"] if facts["moving"] else 0
    frozen, since = still(facts["changes"], facts["seconds"], actions)
    big = [t for t, n in facts["changes"] if n > POINTER]
    last = big[-1] if big else 0
    if len(big) > RESTLESS * facts["frames"]:  # an animation never ends: what stays is the state after the last action
        last = max((a["t"] + LEAD + a.get("ms", 0) / 1000 for a in actions), default=0)
    late = max((a.get("late", 0) for a in actions), default=0)
    names = [n for n, _ in marks]
    return [
        ("no black picture", not facts["black"], "take", f"{facts['black']} black or empty frames"),
        ("no repeated frames", not repeats, "take", f"{repeats} repeated frames in fast strokes at " + ", ".join(f"{t} s" for t, _ in facts["repeats"])),
        ("even capture", facts["grab"]["lost"] <= GAP, "take", f"the capture stood still for {facts['grab']['lost']} ms while the picture changed"),
        ("input on time", late <= LATE, "take", f"input came {late} ms late: the machine was busy"),
        ("pointer found", facts["moving"] > 0 and seen >= 0.8, "take", f"the pointer is visible in {seen:.0%} of the frames in which it moves"),
        ("length", LENGTH[0] <= facts["seconds"] <= LENGTH[1], "flow", f"the clip is {facts['seconds']} s long, not {LENGTH[0]}-{LENGTH[1]} s"),
        ("not frozen", frozen <= FROZEN, "flow", f"nothing but the pointer changes for {frozen:.1f} s from {since:.1f} s on: cut or shorten that wait"),
        ("something happens", bool(big), "flow", "nothing but the pointer changes"),
        ("result stays", not big or facts["seconds"] - last >= HOLD, "flow", "the last change is on screen too briefly: end with ui.read(1.4, 1.9)"),
        ("marks", names == list(expected_marks) and all(0 <= t <= facts["seconds"] for _, t in marks), "flow",
         f"marks {names} differ from the dry run's {list(expected_marks)}"),
        ("no other window", not windows, "flow", f"another window came up: {', '.join(windows)}; name it in WINDOWS if it belongs to the story"),
        *plan_checks(actions)]


def failed(checks):
    return [c for c in checks if not c[1]]


def best(takes):
    """Index of the take to keep: fewest failed checks, then fewest repeated frames, then the earliest."""
    return min(range(len(takes)), key=lambda i: (len(failed(takes[i]["checks"])), takes[i]["repeats"], i))
