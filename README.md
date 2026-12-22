<div align="center">

<img src="./repo-assets/logo.svg" width="96" alt="RealRecording logo">

# RealRecording

**Scripted screen recordings with a real cursor, in real apps. Your mouse stays yours.**

[Quick start](#quick-start) · [How it works](#how-it-works) · [What is checked](#what-is-checked) · [Limits](#limits) · [Docs](./docs/README.md) · English | [简体中文](./README.zh-cn.md)

[![License](https://img.shields.io/badge/license-MIT%20OR%20Apache--2.0-blue.svg?style=flat)](#license)
[![CI](https://img.shields.io/github/actions/workflow/status/w21180239/real-recording/ci.yml?branch=main&style=flat&label=CI)](https://github.com/w21180239/real-recording/actions/workflows/ci.yml)
[![Stars](https://img.shields.io/github/stars/w21180239/real-recording.svg?style=flat)](https://github.com/w21180239/real-recording/stargazers)

</div>

You describe a clip in a short Python file: click this, type that, wait for the result. One command plays it in a container with system mouse and keyboard input, records it at 1080p60, checks every frame, and retries a bad take. You get an MP4 and keep working while it records.

<p align="center">
  <img src="./repo-assets/demo.webp" width="900" alt="A browser window: the pointer moves to a text field, a repair job is typed with one typo corrected, a time is picked, and the booking appears in the day's list">
</p>

<p align="center"><sub>Made by the tool itself, from <a href="./examples/repair-desk/flow.py">this flow file</a> and <a href="./examples/repair-desk/index.html">this sample page</a>. It is a scripted recording.</sub></p>

It comes as a command line tool, `realrec`, and as a skill, so a coding agent can write the flow and record the clip for you. If you switch it on, it can also [learn how you move and type](#it-can-learn-how-you-move-and-type), and its clips get closer to your own timing.

**Use it for** demo clips, bug reproductions, before/after videos of a fix, and recordings you want to make again after the interface changes.

**Use something else** to record yourself, to add zooms, captions or a voice, or to record a macOS app.

## Why

A browser automation video usually has no pointer, or one drawn into the page afterwards. Text appears in a block and the timing is even. Recording by hand looks natural, but you have to do it again after every change, and it takes your screen while you do.

RealRecording moves the real system cursor, so hover states, the text cursor and native menus look the way they do on a desktop. The pointer speeds up, misses a little and corrects. Typing has rhythm and, if you ask for it, a typo that gets fixed. The screen it uses is a virtual one inside a container.

## Quick start

You need [Docker](https://docs.docker.com/get-started/get-docker/) running, with 2.5 GB of free memory and 4 cores, plus Git and Python 3.12 or later (3.10.12 and 3.11.4 work too). Nothing else goes on your machine.

On Windows, Docker Desktop and Docker inside WSL both work, and `realrec` finds either by itself. In PowerShell, macOS and Linux shells alike:

```bash
git clone https://github.com/w21180239/real-recording.git
cd real-recording
python plugins/real-recording/skills/real-recording/scripts/realrec.py doctor
python plugins/real-recording/skills/real-recording/scripts/realrec.py examples/repair-desk/flow.py --out out
```

If `python` is not found, use `python3`. `doctor` builds the recorder image the first time, which takes up to 10 minutes, and only checks after that. The second command then prints something like this and leaves the clip in `out/clip.mp4`:

```text
DRY RUN ok in 7 s
TAKE seed 7: 14.03 s, all 13 checks ok
CLIP out/clip.mp4 14.03 s, 1920x1080, 60 fps, H.264, 0 repeated frames, result on screen for the last 2.7 s
LOOK ONCE AT out/sheet.png (first picture whole, the others cut to where things change)
PASS in 43 s
```

### Install the command

With [uv](https://docs.astral.sh/uv/) or [pipx](https://pipx.pypa.io/), so that `realrec flow.py --out out` works everywhere:

```bash
uv tool install git+https://github.com/w21180239/real-recording
# or
pipx install git+https://github.com/w21180239/real-recording
# or, where Node.js is at hand (Python 3.10+ is still needed)
npm install -g real-recording
```

If the shell does not find `realrec` afterwards, run `uv tool update-shell` or `pipx ensurepath` and open a new one. From a clone, give its path instead of the address: `uv tool install ./real-recording`.

### Install the skill

```text
# Claude Code
/plugin marketplace add w21180239/real-recording
/plugin install real-recording@real-recording
```

```bash
# the same from a shell; a local clone works too: marketplace add ./real-recording
claude plugin marketplace add w21180239/real-recording
claude plugin install real-recording@real-recording

# Codex, Cursor, Gemini CLI, OpenCode and other agents that read skills
npx skills add w21180239/real-recording
```

Then ask for a clip: "Record a short demo of adding a customer in this app", or "Make a before/after video of this bug fix". The skill runs its own copy of the code, so it works without the command.

## A flow file

Save this as `flow.py` next to your page:

```python
URL = "index.html"          # a file, or http://...

def perform(ui):
    page = ui.page                                  # Playwright, only to find and to check
    ui.read()                                       # hold still for about a second
    ui.click(page.get_by_label("City"))
    ui.type("Wellington", fixes=(0, 1))             # at most one typo, corrected on screen
    ui.click(page.get_by_role("button", name="Search"))
    ui.wait_until(lambda: page.locator(".result").count())
    ui.mark("result")                               # this moment goes on the contact sheet
    ui.read(1.4, 1.9)                               # the result stays on screen
```

| To record | Write |
| --- | --- |
| An app with a server | `SERVE = "npm start"`, `FILES = ["app"]`, `URL = "http://localhost:3000"` |
| An app that has its own image | `BASE = "my-app"` as well (Debian 12 or later) |
| A bug and its fix, side by side | `BEFORE = "old/index.html"`, `AFTER = "new/index.html"` |
| A Linux desktop program | `LAUNCH = ["mousepad"]`, `PACKAGES = ["mousepad"]`, and `ui.widget("Save")` to find controls |
| A 64-bit Windows program | The same, started through Wine: [container and Wine](./docs/en/CONTAINER.md) |

`realrec flow.py --out out --look` shows the app as the flow finds it, with the names of its controls. All settings and calls: [flow file reference](./docs/en/FLOW.md).

## How it works

```mermaid
flowchart LR
    F[flow.py] --> L[Lint]
    subgraph C[Container with its own virtual screen]
        D[Dry run<br/>about 12x speed, not recorded] --> T[Take<br/>system cursor and keys,<br/>grabbed at 120 fps]
        T --> Q[Cut to 60 fps<br/>and check every frame]
        Q -- "bad luck: again, slower if the machine was busy" --> T
    end
    L --> D
    Q -- pass --> O[clip.mp4, sheet.png,<br/>verdict.json]
    L -- mistake in the flow --> X[FAIL: reason and next step]
    D -- mistake in the flow --> X
    Q -- mistake in the flow --> X
```

The dry run finds a wrong selector or a failed assertion in seconds, before anything is recorded. A take that loses frames because the machine is busy is played again with slowed clocks, and the clip still has normal speed. A mistake in the flow stops at once and names the line.

The same seed gives the same planned mouse path and the same typing. How the paths and rhythms are made: [motion model](./docs/en/MOTION.md).

## It can learn how you move and type

This is off until you start it, and the recorder for it runs only on Windows in this version.

```bash
realrec learn start      # says what is stored and where, then asks
realrec learn show       # how close it is to you by now
realrec learn forget     # ends it and deletes everything
```

While it runs, it records your mouse movements and counts how you press keys. From 200 clicks on, clips on this machine play your own recorded strokes instead of computed curves, and they type at your rhythm. In a blind test a classifier told the preset from a person's real moves nearly every time (0.998, where 0.5 is a coin toss); with that person's own strokes it fell to 0.61 to 0.67. `realrec blind` runs the test on you. `--speed fast` still gives the plain preset.

| | |
| --- | --- |
| Stored, on your machine only | Mouse positions, clicks and wheel with their times. For keys, counts of gaps and hold times by kind of key (letter, digit, space and so on), at least 500 keys at a time |
| Never stored | Which key it was, any text, or the order of the keys. The learning code has no network access |
| Left out | Games, shortcuts, and input that programs send |

Antivirus software may warn about a program that listens to input. The mouse log could show what you clicked to somebody who knows what was on your screen. A clip that plays your strokes shows them to whoever sees it, and it is still a scripted recording. In a clone you can keep everything in a folder `my-data`, which git ignores. Details, file format and the way to delete it all: [learning](./docs/en/LEARNING.md).

## What is checked

A clip gets `PASS` only when all 13 checks hold. The main ones:

| Check | Limit |
| --- | --- |
| Repeated frames inside a fast pointer stroke | 0 |
| Longest gap in the capture while the picture changes | 60 ms |
| Input later than planned | 40 ms at most |
| Pointer found in the frames where it moves | 80% or more |
| Black or empty frames | 0 |
| Stretch where nothing but a resting pointer changes | 6 s at most |
| Last change stays on screen | 0.8 s or more |
| Other windows | none, unless the flow names them |

Your own `assert` and `ui.wait_until` lines count too. The full list with reasons: [checks](./docs/en/CHECKS.md). The program also writes a contact sheet. Look at it once: the checks cannot tell whether the clip tells your story.

## Measured

On one laptop (AMD Ryzen 7 4800H, 16 GB of memory, Windows 11, Docker in WSL 2):

- The example above, five runs with seeds 7 to 11: all passed on the first take. Clips of 12 to 15 s took 30 to 41 s from command to file.
- The recorder image: 9 min 22 s to build with an empty cache, 2.6 GB on disk.
- During one recording a monitor sampled the Windows desktop every 20 ms. The pointer, the foreground window and the keyboard focus did not change, and no window appeared.
- Learning, with three invented users: the preset was 16 to 47% away from their figures. After 500 clicks and 10000 keys the plans were 4 to 7% away, after ten times as much 3 to 4%.

More, including runs where an agent wrote the flow: [benchmarks](./docs/en/BENCHMARKS.md).

## Limits

- Pages are drawn without a GPU. WebGL, video and heavy animation do not reach 60 fps.
- Under Wine only PuTTY (64-bit) has been tried.
- We have not tried it on macOS. On Apple silicon the image is built for ARM, and Wine will not run ordinary Windows programs there.
- There is no sound, zoom, caption or editing. Use a video editor on the MP4.
- The pointer and typing imitate a person's timing. A clip is still a scripted recording: `verdict.json` says so, and you should too when somebody asks how it was made.
- Learning your habits needs Windows for the recorder. A profile can be made and used on any system. It has been tested with invented users only, not yet with real people.
- The [real Windows desktop mode](./docs/en/WINDOWS-DESKTOP.md) takes over the PC's mouse and keyboard, and its takes are not checked. It is off unless you pass `--real-desktop`.

## How it compares

Checked on the projects' own pages on 17 December 2026.

| | RealRecording | Screen recorders with an editor: [Screen Studio](https://screen.studio), [OpenScreen](https://github.com/getopenscreen/openscreen), [Cap](https://github.com/CapSoftware/Cap) | Agent tools for web demos: [CueTake](https://github.com/levyxdev/cuetake), [playwright-demo-video](https://github.com/dxdleady/playwright-demo-video) | [demo skill](https://github.com/tech-leads-club/agent-skills/tree/main/packages/skills-catalog/skills/(web-automation)/demo) by Tech Leads Club |
| --- | --- | --- | --- | --- |
| Who plays the app | A script | You | A script | A script |
| Cursor | The system's own | Yours; Screen Studio and OpenScreen can restyle it afterwards | Drawn by the tool | The system's own |
| Records | Web pages, Linux programs, some Windows programs | Anything on your screen | Web pages | Web pages |
| Zoom, backgrounds | No | Yes | Zoom in both, backgrounds in CueTake | No |
| Output | 1080p60 | Up to the editor | Up to 4K60 (CueTake) | 1440x900 at 30 fps |
| When a take is bad | Retried after a frame check | You see it and record again | Differs; CueTake verifies the result | A script error fails the run |

Pick a screen recorder when you want to present something yourself and polish it. Pick CueTake or playwright-demo-video when you want camera moves over a web app. For terminal sessions use [VHS](https://github.com/charmbracelet/vhs). RealRecording fits when the clip should look like a plain recording of the real app and has to be made unattended.

## Documentation

| Topic | Where |
| --- | --- |
| Flow file: settings, calls, text, pacing | [FLOW.md](./docs/en/FLOW.md) |
| Commands, options, output files, exit codes | [CLI.md](./docs/en/CLI.md) |
| Mouse and typing model | [MOTION.md](./docs/en/MOTION.md) |
| What `realrec learn` records, how it learns, how to delete it | [LEARNING.md](./docs/en/LEARNING.md) |
| All checks with their limits and reasons | [CHECKS.md](./docs/en/CHECKS.md) |
| Container, networks, your own image, Wine | [CONTAINER.md](./docs/en/CONTAINER.md) |
| Recording the real Windows desktop | [WINDOWS-DESKTOP.md](./docs/en/WINDOWS-DESKTOP.md) |
| What a `FAIL` line means | [TROUBLESHOOTING.md](./docs/en/TROUBLESHOOTING.md) |
| Benchmarks | [BENCHMARKS.md](./docs/en/BENCHMARKS.md) |
| Third-party software it installs | [THIRD-PARTY.md](./docs/en/THIRD-PARTY.md) |
| Changelog | [CHANGELOG.md](./docs/en/CHANGELOG.md) |

## Contributing

Issues and pull requests are welcome; see [CONTRIBUTING.md](./CONTRIBUTING.md). The most useful report is a flow that should pass and fails, or a clip that passed and looks wrong.

## License

Licensed under either of [Apache License 2.0](./LICENSE-APACHE) or [MIT](./LICENSE-MIT) at your option.

## Credits

Typing plans come from [human-typing](https://github.com/w21180239/human-typing), included at version 0.2.0. The recorder stands on [Xvfb](https://www.x.org/), [FFmpeg](https://ffmpeg.org/), [Chromium](https://www.chromium.org/), [Playwright](https://playwright.dev/) and [Openbox](http://openbox.org/).
