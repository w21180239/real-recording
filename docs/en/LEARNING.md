# Learning how you move and type

`realrec learn` records how you use mouse and keyboard, works out a personal profile from it, and from then on clips made on this machine are timed more like you. The more it has seen, the closer the profile gets. It is off until you start it.

From 200 recorded clicks on, clips play your own mouse strokes instead of computed ones ([how](./MOTION.md#like-you---speed-me)). Typing follows the profile.

Such a clip is still a scripted recording: a script played it. **It also shows your real pointer strokes.** Publishing the clip publishes those few strokes, without the places and times they were made at. `--speed fast` shows none.

## Using it

```bash
realrec learn start      # says what is stored and where, then asks; records from now on and after each logon
realrec learn status     # running or not, how much there is
realrec learn show       # how close the profile is to you, figure by figure
```

| Command | Does |
| --- | --- |
| `start [--yes] [--mouse-only]` | Starts the recorder and the autostart. `--mouse-only` leaves the keyboard out: Windows then hands the recorder no keys at all. Asks in a terminal; elsewhere it needs `--yes` from somebody who may say so |
| `stop` | Stops it and removes the autostart. What was learned stays |
| `pause`, `resume` | Not for now. A pause holds across logons |
| `status` | State, amount, age, size, folder |
| `show` | Each figure for the preset, for you and for the profile, and the distance between them |
| `fit` | Makes a new profile now instead of waiting |
| `rollback` | Back to the profile before. The last five are kept. It then stays until the next `fit` |
| `drop FROM TO` | Removes what was recorded between two local times, such as `2026-12-16T20:00 2026-12-16T22:00`. Key counts have no times inside, so a block that touches the range goes whole. An existing profile keeps what it learned until the next `fit` |
| `purge` | Deletes everything recorded. The profile stays |
| `forget` | Stops, and deletes recordings, profiles and settings |

Once there is a profile, `realrec flow.py` uses it. `--speed fast` gives the plain preset. `--speed me` asks for the profile and fails if there is none. `--profile FILE` uses a profile from another machine, or the one noted in the `verdict.json` of an earlier clip. Same seed and same profile give the same plan.

The recorder runs only on Windows in this version. Making and using a profile works on every system.

## What is recorded

**Mouse.** Time, position, buttons and wheel, at most 125 times a second and only while something moves. Also an anonymous number per device, the size and scale of the screens, and the pointer speed setting.

**Keyboard.** How keys are pressed, never which. The moment a key arrives it is turned into its kind: letter, digit, space, punctuation, Enter, Backspace, modifier or other. Then it is only counted:

- the time from one press to the next, per pair of kinds
- how long keys are held, per kind
- how often a key goes down before the one before it is up
- how many Backspaces come in a row

**Never stored, in any file:** a character, a key name, a scan code, a virtual key, the order of keys, or the times of single keys. Also no program names, window titles or anything from the screen.

**Left out:**

- input that a program sends, including the recordings of this tool
- key repeats, and everything pressed together with Ctrl, Alt or Win
- games: a program under `steamapps\common` or on Windows' own game list, a window without a frame that covers its whole monitor, or a program that has the screen to itself
- mouse movement while the pointer is hidden or held inside an area

To recognise a game, the recorder reads the path and window shape of the program in front. It stores neither.

### Why at least 500 keys at a time

Counts are written only when 500 keys have come together. A password of 8 to 30 keys is then at most 6% of what it is mixed with. Each block is written once, so there is no earlier state to compare it with. A pair of kinds with fewer than 20 entries in a block is thrown away, because a single entry could stand out. What has not reached 500 when the recorder stops is lost.

### What the files could still tell

- The counts show when you typed and roughly how much, and which share of it was digits or punctuation.
- The mouse log has positions and clicks. Somebody who knows what was on the screen at that time could work out what you clicked, such as the keys of an on-screen keyboard. Use `pause` before something like that, or `drop` afterwards.
- While a key is down, the recorder's memory holds its number, to recognise the release. Windows is told not to write a crash dump, and the error file has only the kind of error and the line of code.

## Where it is

| System | Folder |
| --- | --- |
| A clone with a folder `my-data` | `my-data/learn` in the clone |
| Windows | `%LOCALAPPDATA%\real-recording\learn` |
| macOS | `~/Library/Application Support/real-recording/learn` |
| Linux | `~/.local/share/real-recording/learn`, or under `XDG_DATA_HOME` |

On Windows only your account may read the folder. Administrators can always take that right, and the files are not encrypted. `REALREC_DATA` sets another place.

To keep everything in one folder you can see, make `my-data` in your clone before the first `learn start`. Git ignores it, and ignores the recorder's files wherever they lie; a test fails if one is added by force. An installed command or plugin uses the folder of the system, because an update replaces its own.

It keeps the newest 10 hours of movement or 100 MB, and the newest 100000 keys. Older data goes first.

The learning code has no network access: it imports nothing that can open a connection, and a test checks that. The container that records a clip gets the profile's numbers and the strokes, never the log, and is deleted afterwards. `verdict.json` and `take.json` hold the profile's name, such as `me-1a2b3c4d`, and its 21 numbers.

### Files

| File | Holds |
| --- | --- |
| `seg-<start>-a<seconds>-c<clicks>.csv.gz` | Mouse. First line: settings as JSON. `@1 mouse` names a device, `-` marks left-out input, `8,512,300,1` is ms since the row before, x, y, device, and for buttons and wheel two more numbers |
| `keys-<start>-n<keys>.json` | One block of counts. `"gaps": {"letter>letter": {"31": 57}}` says that 57 of those gaps fell into bin 31. Bins are 9% wide, from 10 ms to 2 s |
| `profile.json`, `profile-00000N.json` | The profile in use and earlier ones |
| `strokes.json.gz` | The mouse log cut into strokes: relative positions and times, no place on the screen, no date. Made again when the log grows |
| `devices.json` | Salted hashes that give a device the same number every time |
| `paused`, `pinned`, `mouse-only`, `error.txt` | Switches, and where the recorder failed if it did |

### Deleting everything

`realrec learn forget` stops the recorder, removes the autostart entry and deletes all of these files. To check: the folder is gone, and the registry key `HKCU\Software\Microsoft\Windows\CurrentVersion\Run` has no `RealRecordingLearn`.

Uninstalling RealRecording does not do this for you. Run `forget` first.

## How the fit works

A new fit starts by itself when a tenth more data has come in than the last one knew, and for the first one after 30 clicks or 1000 keys. It runs beside the recorder at low priority.

1. It measures you. From the mouse log it takes direct moves of 150 px or more that end in a click: 13 figures, such as duration, first throw, distance left after it, corrections, curve, pause before the click, and how much these vary. From the counts it takes 8 figures for typing. Medians and quartiles are used, so a few odd moves change little. Mouse and touchpad are kept apart, and the one with more moves is used.
2. It goes part of the way. Each figure moves from the preset towards yours by `n / (n + K)`, where `n` is what was seen and `K` is 60 moves or 1500 keys. With 60 moves a figure is half way, with 540 it is 90% there.
3. It keeps the clip watchable. Every figure has a lowest and highest value. Typing stays between 45 and 130 words per minute, for example. If you are outside a limit, the profile stops at it and `show` still names your own value. Very quick users cost more takes: fast strokes lose a frame more often, and such a take is recorded again.
4. It looks for the planner's numbers. The planner is run with trial numbers, its moves are measured by the code that measured yours, and the numbers are corrected until the figures agree.

Not learned: how you drag, long pauses for thinking, and which words you get wrong. Those come from the preset.

After `purge`, the profile waits until half as much data as before has come in. Until then little new data would pull it back to the preset.

## How fast it gets close

With invented users, planned and real figures were this far apart (mean difference in %, lower is closer):

| clicks | 0 | 50 | 150 | 500 | 1500 | 5000 | noise |
| --- | --- | --- | --- | --- | --- | --- | --- |
| slow and careful | 30.1 | 18.6 | 12.0 | 5.7 | 4.1 | 3.9 | 1.1 |
| average | 16.1 | 9.6 | 9.0 | 4.4 | 4.2 | 2.6 | 1.1 |
| quick and sloppy | 28.5 | 16.8 | 8.5 | 4.7 | 3.0 | 2.6 | 1.5 |

| keys | 0 | 1000 | 3000 | 10000 | 30000 | 100000 | noise |
| --- | --- | --- | --- | --- | --- | --- | --- |
| slow and careful | 46.6 | 29.2 | 16.1 | 7.3 | 4.5 | 3.1 | 0.3 |
| average | 23.6 | 15.6 | 10.0 | 6.4 | 5.0 | 4.2 | 0.5 |
| quick and sloppy | 24.2 | 15.7 | 9.1 | 4.8 | 2.5 | 2.9 | 0.4 |

How this was measured: [benchmarks](./BENCHMARKS.md). Real people vary more from day to day than an invented user does. We have no numbers for them yet.

## Security software

A program that listens to keyboard input in the background is what a keylogger does too, so antivirus software may warn about the recorder or block it. Read [learn_input.py](../../plugins/real-recording/skills/real-recording/scripts/learn_input.py) and [learn_log.py](../../plugins/real-recording/skills/real-recording/scripts/learn_log.py) before you allow it. On a work machine, ask first. If you find a way to get a key, an order or a text out of what is stored, [report it](../../SECURITY.md).
