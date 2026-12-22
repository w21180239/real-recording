# Container and Wine

The recorder runs in a Debian container with Xvfb (a screen that exists only in memory), the Openbox window manager, Chromium and ffmpeg. Nothing is mounted: files are copied in and results are copied out, so the container sees nothing else of your machine and nothing keeps running afterwards.

## Reaching your app

| Where the app is | What to write |
| --- | --- |
| An HTML file | `URL = "app/index.html"` |
| A server you can start | `SERVE = "npm start"`, `FILES = ["app"]`, `URL = "http://localhost:3000"`. The take waits until `URL` answers |
| Your app's image | `BASE = "my-app"` with `SERVE`. The recorder goes on top of it. Debian 12 or later works (`node:22` and `python:3.13` are); Ubuntu and Alpine do not |
| A running container | `NETWORK = "container:NAME"`. Then `localhost` in `URL` is that container |
| The Docker host | `NETWORK = "host"`. With Docker inside WSL that means inside WSL; with Docker Desktop, host networking has to be switched on in its settings |
| A public address | `URL = "https://..."` |
| A Linux program | `LAUNCH = ["mousepad"]`, `PACKAGES = ["mousepad"]` |
| A 64-bit Windows program | Wine, see below |

## Images

`realrec doctor` builds the recorder image, about 2.6 GB on disk. `BASE` and `PACKAGES` each add one, the first time they are used. They are named `real-recording-` and a hash. After an update, `realrec doctor --prune` removes the old ones.

## What a take needs

2.5 GB of free memory and 4 cores. Record one clip at a time. A busy or weaker machine still gives a clean clip, only later, see below.

## When the machine cannot keep up

A take that loses frames is played again with slowed clocks. A small library ([pace.c](../../plugins/real-recording/skills/real-recording/container/pace.c)) makes the page and the display live 2, 4, then 8 times slower. The input is played and the screen is captured at that pace, and the frames are put together at normal speed. Animations, timers and the page's own clock match the clip. `--pace 2` starts there.

A server in the container and the network are not slowed, so their answers arrive sooner in the clip than in life. Audio and video files were not tried.

## What looks different from a desktop PC

- Pages are drawn without a GPU. WebGL works, but a full-page shader reaches about 20 fps on the CPU; such pages are recorded with slowed clocks and come out at 60 fps.
- Chromium scrolls 120 px per wheel notch on Linux.
- GTK programs hide the pointer while you type, as on a real Linux desktop.
- The fonts are DejaVu, Liberation and Noto CJK. A page that needs another font must bring it, or name its package in `PACKAGES`.

## A Windows program under Wine

Tried once, with PuTTY 64-bit: one dialog with text fields, buttons and the registry. It gave a checked 1080p60 clip in 39 s, of which the dry run took 18 s because it creates the Wine prefix. The image with Wine took about two minutes to build.

```python
import subprocess

ENV = "export WINEDEBUG=-all WINEDLLOVERRIDES=mscoree,mshtml= WINEPREFIX=/tmp/w/prefix; "
KEY = r"HKCU\Software\SimonTatham\PuTTY\Sessions"
LAUNCH = ["sh", "-c", "mkdir -p /tmp/w; " + ENV + "[ -d $WINEPREFIX ] || { DISPLAY= wine wineboot -i; wineserver -w; }; "
          f"wine reg delete '{KEY}' /f; exec wine /work/putty.exe"]
FILES = ["putty.exe"]
PACKAGES = ["wine"]


def saved():
    return subprocess.run(["runuser", "-u", "viewer", "--", "sh", "-c", ENV + f"wine reg query '{KEY}\\backup' /v HostName"],
                          capture_output=True, text=True).stdout


def perform(ui):
    ui.read()
    ui.click((903, 438, 192, 16))  # Host Name
    ui.type("backup.example.com")
    ui.click((903, 538, 192, 16))  # Saved Sessions
    ui.type("backup", typo=0, retype=0)
    ui.click((1106, 586, 57, 20))  # Save
    ui.mark("saved")
    assert "backup.example.com" in saved()
    ui.read(1.6, 2.0)
```

- Run `wineboot` without a display first, then `wineserver -w`. Otherwise the first window is Wine's own update box, or none comes at all.
- The prefix lives from the dry run to the take. Remove what the dry run saved, as `reg delete` does here.
- `ui.widget()` finds nothing in a Wine program. Read boxes off `look.png`, which is 1280 px wide, and multiply by 1.5. Assert on a file or the registry.
- A dialog of fixed size stays small in the middle of a black screen.
- Not tried: 32-bit programs (the image has no wine32), installers, .NET (switched off above by `mscoree`), and programs that draw with the GPU.
