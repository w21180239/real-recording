# Recording the real Windows desktop

Only for programs that do not run on Linux, or when the picture must show Windows. **It takes over the mouse and keyboard of the PC**: it waits until nobody has used them for 5 minutes, and stops when somebody comes back. Ask the person at the PC first. A 64-bit program may well run under Wine, off screen: try `container.md` before this.

`python <skill folder>/scripts/realrec.py flow.py --out takes/1 --real-desktop` lints the flow and runs `scripts/record.py`, without dry run and checks. `record.py --help` has the rest.

## Needs

- The [Virtual Display Driver](https://github.com/VirtualDrivers/Virtual-Display-Driver), installed and part of the desktop: the window is recorded there. `pwsh -NoProfile -File scripts/windows/find-vdd.ps1` prints it, or what to fix.
- Optional: `REALREC_SCREEN_COMMAND`, a command that is run with `on` before a take and with `off` after it, for a virtual display that is otherwise off.
- PowerShell 7 (`pwsh`), and ffmpeg with `ddagrab` (`ffmpeg -h filter=ddagrab`).
- Python 3.10+, and `playwright` for browser flows (it connects to the installed Chrome). `numpy` and `opencv-python-headless` for `track` and `pair`. Node.js for typing.
- A desktop that stays awake and unlocked: a display that sleeps gives no frames.

## Steps

1. Run it in the background. `--rehearse` (record.py) does everything except record; it moves the pointer too, so it waits as well.
   - `RECORDED <mp4>`: done. `actions.json` beside it lists every move and typing run; `take.json` holds seed, window, values and marks. `--again takes/1/take.json --set NAME=value` records the same take with one value changed.
   - `ABORTED`: somebody used the machine, or another recording started. Run it again; leave `--idle` at 300.
   - Any other error: fix the flow. App, pointer, keyboard layout and foreground window are put back either way (`CLEANED UP`).
2. Record three or more seeds, run `realrec.py track takes/*/*.mp4`, and keep one with the fewest repeated frames.
3. Contact sheet: `ffmpeg -i take.mp4 -vf "fps=1,scale=640:-1,tile=5x8" sheet.png`. Pointer visible, nothing black, no stray popup.

Type into a program with a clean profile: Windows 11 Notepad reopens the user's own unsaved tabs on camera, and its font showed Chinese as boxes.

## Messages

| symptom | cause |
|---|---|
| `REC_NO_VDD`, `REC_VDD_INACTIVE` | the virtual display is missing or switched off; the message has the command |
| `... is already open` | close that program, or use one with its own profile |
| `the page did not see the mouse` | another window is in front on the virtual display |
| pointer missing while typing | another tool restored "hide pointer while typing" mid-take; `record.py` turns it off for the take |
| `ffmpeg did not finish` | the capture stopped early; run the take again |
| the same take twice | `--seed` was reused |
