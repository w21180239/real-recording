# Motion: presets and measuring

## Speed

`--speed` sets mouse and typing together. Typing speed is effective: first to last key, pauses and corrections included.

| speed | typing | 350-700 px move |
|---|---|---|
| `fast` | 95 wpm | about 0.56 s, usually 0.41-0.73 s |
| `me` | the user's | the user's own strokes |

`me` is the default once `learn` has 200 clicks or a profile; otherwise `fast`, a planned hand:

A longer move is one very fast curved throw (about 0.21 s at any distance; far targets are reached by going faster) that lands beside the target, then slower corrections: usually one, sometimes two, and none mostly at short or medium distance. When a correction turns off to the side it starts before the throw has ended, so the path bends instead of making a corner. The landing error grows with distance, and a small target takes longer. Moves under 120 px are one stroke. There is no tremor or per-point noise: at 60 fps it only shows as jitter. Change or add presets in `SPEEDS` in `human_input.py`. The speeds were set by eye and from a small log of real desktop mouse use; published figures are slower. `tests/test_plan.py` pins the plans, so a changed look is a deliberate one.

## The user's own timing

`realrec.py learn` (Windows) records how the user moves and types, never which keys, and cuts the mouse part into strokes. Never start it on your own initiative: it needs the user's explicit wish, then `learn start --yes`. `--mouse-only` leaves the keyboard out. With enough data, clips play the user's own strokes, type like their profile and print `SPEED me`; `--speed fast` gives the preset. Such a clip shows the user's real strokes: say so before it is published. To repeat such a clip use `--profile out/verdict.json` with its seed. It stays a scripted recording: say that it plays the user's strokes, never that the user recorded it. `learn show` tells how close it is, `learn --help` the rest.

## Checking the motion

- `realrec.py track out/clip.mp4` finds the pointer in every frame of the finished video and prints, per move, duration, throw time, distance left after the throw, corrections, curve and peak speed. `actions.json` has the planned values under the same names. Over text and selections the pointer is hard to find; missing frames are filled in between, so check such a move against `actions.json`. `--text X,Y,W,H --chars N --from S --to S` adds the typing speed seen on screen. Needs ffmpeg, `numpy` and `opencv-python-headless`.
- `realrec.py track takes/*/*.mp4` ends with one `REPEATED FRAMES <n> <file>` line per take, best first. A repeated frame inside a fast stroke shows as a stutter. `realrec.py` counts them the same way and keeps a take only at 0.
- `realrec.py measure [--texts sentences.json]` prints the planners' numbers for each preset. Run it after any change to them.

Thresholds of the automatic checks, with the reason for each, are the constants at the top of `scripts/qc.py`.
