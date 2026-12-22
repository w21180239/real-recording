# Command reference

`realrec` is a Python program without dependencies (Python 3.10.12, 3.11.4, or 3.12 and later). Install it with `uv tool install` or `pipx install`, or run the copy inside the skill:

```bash
python plugins/real-recording/skills/real-recording/scripts/realrec.py flow.py --out out
```

| Command | Does |
| --- | --- |
| `realrec flow.py --out out` | Lint, dry run, takes, checks: one finished clip |
| `realrec flow.py --out out --look` | Only shows the app as `perform` finds it: `look.png` and the names of the controls |
| `realrec flow.py --out out --dry` | Lint and dry run only |
| `realrec doctor [--prune]` | Checks Docker, memory and cores, and builds the recorder image. `--prune` removes images of earlier versions |
| `realrec learn start`, `stop`, `show`, ... | Learns how you move and type. Off until you start it; all its commands are in [LEARNING.md](./LEARNING.md) |
| `realrec track out/clip.mp4` | Finds the pointer in every frame and prints each move: duration, corrections, curve, peak speed, repeated frames |
| `realrec pair flow.py --before URL --after URL --out pair` | One unchecked take per build and their pictures side by side. A flow with `BEFORE` and `AFTER` is the checked way |
| `realrec pair --sheet a/take.json b/take.json --out sheet.png` | Puts the marks of two takes side by side |
| `realrec measure [--texts sentences.json]` | Prints what the mouse and typing planners do at each speed. Sends no input |
| `realrec blind` | How well a classifier tells each speed from the moves you recorded, see [MOTION.md](./MOTION.md) |
| `realrec --version` | Version |

`track`, `pair`, `measure` and `blind` need packages on your machine (numpy, OpenCV, scikit-learn): install `real-recording[tools]`, as in `uv tool install "real-recording[tools] @ git+https://github.com/w21180239/real-recording"`. `track` and `pair` also need ffmpeg, and `measure --texts` needs Node.js.

## Options

| Option | Default | Effect |
| --- | --- | --- |
| `--out` | required | Folder for the results |
| `--seed` | 7 | Same seed, same planned motion and typing |
| `--tries` | 5 | Takes at most. When the machine was too busy, the same take is played again slower; other bad luck gets the next seed, and a pair keeps its seed |
| `--speed` | `me` once `realrec learn` has enough, otherwise `fast` | `me` plays your own recorded strokes, or uses your profile; `fast` is the preset. See [MOTION.md](./MOTION.md) |
| `--pace` | 1 | Plays and captures 2, 4 or 8 times slower; the clip has normal speed. For heavy pages and weak machines. Raised by itself when frames get lost, see [CONTAINER.md](./CONTAINER.md) |
| `--profile FILE` | this machine's | A profile from elsewhere, or the `verdict.json` of an earlier clip |
| `--set NAME=VALUE` | none | Changes one of the flow's `VALUES`. Repeatable |
| `--url`, `--before`, `--after`, `--serve`, `--base`, `--network` | from the flow | Replace the setting of the same name |
| `--with PATH` | none | Copies this to `/work`, in addition to `FILES`. Repeatable |
| `--size` | `1920x1080` | Size of the screen and the video |
| `--fps` | 60 | Frames per second of the video |
| `--grab` | twice `--fps` | Screen grabs per second |
| `--memory` | `2500m` | Memory limit of the container |
| `--keep-raw` | off | Also keeps every take and its raw capture in `takes/` |
| `--real-desktop` | off | Records the real Windows desktop and **takes over its mouse and keyboard**, see [WINDOWS-DESKTOP.md](./WINDOWS-DESKTOP.md) |

`--size` and `--fps` exist, but everything here was tuned and measured at 1920x1080 and 60 fps.

## Output files

| File | Holds |
| --- | --- |
| `clip.mp4` | The clip: H.264, yuv420p, plays in browsers. For a pair, `before.mp4` and `after.mp4` |
| `sheet.png` | Contact sheet: the first picture whole, the others cut to where things change. For a pair, `pair.png` |
| `verdict.json` | Every check of every take, the seeds, the marks, the speed, the numbers of the profile if one was used, and an `origin` line that says the recording is scripted |
| `take/clip/` | The planned moves (`actions.json`), settings and marks (`take.json`), and the cursor pictures (`cursors.npz`) |
| `clip.log`, `apps.log`, `build.log` | Full log; what the programs printed, kept when the run failed; the last image build |

## Exit codes

| Code | Meaning | What to do |
| --- | --- | --- |
| 0 | `PASS` | Look at the contact sheet once |
| 1 | The flow needs an edit | The message names the line or the check |
| 2 | Wrong call, or the lint step found a mistake | Fix what it names |
| 3 | No take was good enough | The machine was busy: run it again with another `--seed` |
| 4 | Docker, the image or the app did not start | `realrec doctor`, then `clip.log` and `apps.log` |
| 5 | Recorded on the real desktop | That mode has no checks: look at the result yourself |

## Environment

`REALREC_DOCKER` sets the Docker command, for example `wsl -d Ubuntu -u root -e docker`. Without it, `docker` on the PATH is used, then Docker in the default WSL distribution.

`REALREC_DATA` sets the folder in which `realrec learn` keeps its data. A clone that has a folder `my-data` uses that one, and git ignores it, see [LEARNING.md](./LEARNING.md).

## The same clip with one value changed

```bash
realrec flow.py --out out2 --seed 7 --set NAME=value
```

Take the seed from `verdict.json`. If the clip was made with a profile, add `--profile out/verdict.json`: yours may have been refitted since.
