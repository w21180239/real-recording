"""Learn how you move and type, so that clips made on this machine do it more like you. Off until you start it.

  realrec learn start [--mouse-only]
                                 record in the background from now on, and after each logon (Windows)
  realrec learn stop             stop, and no longer start at logon; what was learned stays
  realrec learn status           running or not, how much there is, where it is
  realrec learn pause | resume   not for now, also across logons
  realrec learn show             how close the profile is to you, figure by figure
  realrec learn fit              make a new profile now; otherwise it happens by itself when enough is new
  realrec learn rollback         back to the profile before; it then stays until the next `fit`
  realrec learn drop FROM TO     remove what was recorded between two local times, like 2026-12-16T20:00
  realrec learn purge            delete everything recorded; the profile stays
  realrec learn forget           stop, and delete everything: the recordings, the profiles, the settings

Mouse: movements, clicks and wheel. Keyboard: how you press keys, never which. Nothing leaves this machine.
"""
import datetime as dt
import os
import sys
import traceback
from pathlib import Path

import habits
import learn_log as ll

START = """This records how you use mouse and keyboard, in the background, from now on and after each logon.

  Stored   mouse: time, position, buttons and wheel, a number for the device, screen sizes and pointer settings
           keyboard: how many, how long and how far apart, counted by kind of key (letter, digit, space,
           punctuation, Enter, Backspace), at least {min} keys at a time
  Never    which key it was, any text, the order of the keys; programs, window titles, the screen
  Left out games, shortcuts with Ctrl, Alt or Win, input that a program sends
  Where    {home}
           on this machine only, readable by your account only; the newest {hours} hours of movement and {keys} keys

  realrec learn pause    before typing or clicking something that nothing should count
  realrec learn stop     to end it
  realrec learn forget   to end it and delete everything
"""


def recorder():
    """The Windows part, or a plain refusal."""
    if os.name != "nt":
        sys.exit("The recorder runs only on Windows in this version. A profile made there works here too: --profile FILE")
    if sys.maxsize < 2 ** 32:
        sys.exit("The recorder needs a 64-bit Python.")
    import learn_input
    return learn_input


def size(home):
    segs, blocks = ll.segments(home), ll.key_blocks(home)
    parts = [(p, *ll.totals(ll.read_text(p)), p.stat().st_size) for p in home.glob("seg-*.part")]
    every = segs + parts
    print(f"mouse      {sum(s[1] for s in every) / 3600:.2f} h of movement (newest {ll.MAX_ACTIVE // 3600} h are kept), {sum(s[2] for s in every)} clicks")
    print(f"keys       {sum(b[1] for b in blocks)} counted (newest {ll.MAX_KEYS} are kept); fewer than {ll.MIN_KEYS} new ones are not written yet")
    print(f"size       {(sum(s[3] for s in every) + sum(b[2] for b in blocks)) / 2 ** 20:.2f} MB")
    first = sorted([s[0].name[4:12] for s in every] + [b[0].name[5:13] for b in blocks])
    print(f"oldest     {first[0] if first else '-'}")


def status(home):
    if os.name == "nt":
        li = recorder()
        entry, paused = li.autostart(), (home / "paused").exists()
        print("recorder  ", "off" if not entry else "paused" if paused else "running" if li.running() else "NOT RUNNING: realrec learn start")
        if entry and str(Path(__file__).resolve()).lower() not in entry.lower():
            print("           it starts from another copy of RealRecording; `realrec learn start` here moves it")
    else:
        print("recorder   only on Windows")
    if (home / "mouse-only").exists():
        print("           the mouse only, no keyboard")
    size(home)
    import strokes
    print("strokes   ", "clips play your own recorded moves" if home.is_dir() and strokes.find() else f"not yet: {strokes.ENOUGH} clicks are needed for clips to play your own moves")
    profile = current(home)
    print(f"profile    {profile['name'] if profile else 'none yet'}" + (" (kept by rollback)" if (home / "pinned").exists() else ""))
    print(f"data       {home}")


def current(home):
    import json
    path = home / "profile.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def start(home, args):
    li = recorder()
    if "--mouse-only" in args:
        print("--mouse-only: the keyboard is left out, whatever is said about it below.\n")
    print(START.format(min=ll.MIN_KEYS, home=home, hours=ll.MAX_ACTIVE // 3600, keys=ll.MAX_KEYS))
    if "--yes" not in args:
        if not sys.stdin or not sys.stdin.isatty():
            sys.exit("NOT STARTED. Only the person whose input it is can agree to this: run it in a terminal, or with --yes once they have.")
        try:
            agreed = input("Start? Type yes: ").strip().lower() == "yes"
        except EOFError:  # Windows calls NUL a terminal too
            agreed = False
        if not agreed:
            sys.exit("NOT STARTED")
    li.private(home)
    (home / "mouse-only").touch() if "--mouse-only" in args else (home / "mouse-only").unlink(missing_ok=True)
    (home / "paused").unlink(missing_ok=True)
    li.halt()
    li.autostart(True)
    li.start(home)
    print("STARTED. realrec learn status says how far it is.")


def clean(home, patterns):
    """Delete our own files, by name."""
    gone = [p for pattern in patterns for p in home.glob(pattern)]
    for p in gone:
        p.unlink()
    return len(gone)


RECORDED = "seg-*", "keys-*", "keys.tmp", "strokes.json.gz", "strokes.json.tmp"


def with_recorder_stopped(home, work):
    """Do the work, then go on recording if it was."""
    li = recorder() if os.name == "nt" else None
    again = li and li.halt()  # this also finishes the open segment
    try:
        return work()
    finally:
        if again:
            li.start(home)


def main():
    what, args, home = (sys.argv[1:2] or ["--help"])[0], sys.argv[2:], habits.folder()
    if what == "run":
        try:
            recorder().run(home)
        except Exception as e:  # the kind and the place only: a message could quote a value
            at = [f"{Path(f.filename).name}:{f.lineno} {f.name}" for f in traceback.extract_tb(e.__traceback__)]
            (home / "error.txt").write_text("\n".join([ll.stamp(), type(e).__name__, *at]) + "\n")
            sys.exit(1)
    elif what == "start":
        start(home, args)
    elif what == "stop":
        li = recorder()
        li.autostart(False)
        li.halt()
        print(f"STOPPED. What was recorded and learned stays in {home}; realrec learn forget deletes it.")
    elif what == "pause":
        li = recorder()
        if not li.autostart():
            sys.exit("The recorder is off.")
        (home / "paused").touch()
        li.halt()
        print("PAUSED, also after the next logon, until realrec learn resume")
    elif what == "resume":
        li = recorder()
        if not li.autostart():
            sys.exit("The recorder is off: realrec learn start")
        (home / "paused").unlink(missing_ok=True)
        if not li.running():
            li.start(home)
        print("RUNNING")
    elif what == "status":
        status(home)
    elif what == "show":
        import learn_fit
        profile = current(home)
        if not profile:
            sys.exit(f"No profile yet: it takes {learn_fit.MIN_MOVES} aimed moves of 150 px or more, or {learn_fit.MIN_TYPED} keys. realrec learn status says what there is.")
        print(f"{profile['name']}, made {profile['made']}\n\n{learn_fit.told(profile)}")
    elif what == "fit":
        import learn_fit
        if "--auto" not in args:
            (home / "pinned").unlink(missing_ok=True)
        profile = learn_fit.refit(home, force="--auto" not in args)
        print(f"PROFILE {profile['name']}\n\n{learn_fit.told(profile)}" if profile else "No new profile: too little data.")
    elif what == "rollback":
        profile = habits.rollback(home)
        if not profile:
            sys.exit("There is no earlier profile.")
        (home / "pinned").touch()
        print(f"PROFILE {profile['name']}, made {profile['made']}. It stays until realrec learn fit.")
    elif what == "drop" and len(args) == 2:
        try:
            lo, hi = (dt.datetime.fromisoformat(a).timestamp() for a in args)
        except ValueError:
            sys.exit("Give two local times like 2026-12-16T20:00")
        if hi < lo:
            sys.exit("TO is before FROM")
        samples, active, clicks, keys = with_recorder_stopped(home, lambda: ll.drop(home, lo, hi))
        clean(home, ("strokes.json.gz",))  # made again from what is left
        print(f"REMOVED {samples} mouse samples ({active:.0f} s of movement, {clicks} clicks) and {keys} counted keys")
        if current(home):
            print("The profile was made with them: realrec learn fit makes a new one, realrec learn forget deletes it too.")
    elif what == "purge":
        gone = with_recorder_stopped(home, lambda: clean(home, RECORDED))
        print(f"DELETED {gone} files. The profile stays; realrec learn forget deletes it too.")
    elif what == "forget":
        if os.name == "nt":
            li = recorder()
            li.autostart(False)
            li.halt()
        gone = clean(home, (*RECORDED, "profile*.json", "profile.tmp", "devices.json", "paused", "pinned", "mouse-only", "error.txt")) if home.exists() else 0
        if home.exists() and not any(home.iterdir()):
            home.rmdir()
        print(f"FORGOTTEN: the recorder is off and {gone} files are deleted")
    else:
        print(__doc__)
        sys.exit(0 if what in ("--help", "-h") else 2)


if __name__ == "__main__":
    main()
