# Recording in the container

| where the app is | how |
|---|---|
| an HTML file | `URL = "app/index.html"` |
| a server you can start | `SERVE = "npm start"`, `FILES = ["app"]`, `URL = "http://localhost:3000"`; the take waits until `URL` answers |
| your app's image | `BASE = "my-app"` with `SERVE`: the recorder goes on top of it. Debian 12 or later (`node:22`, `python:3.13` are; Ubuntu and Alpine are not) |
| running in a container | `NETWORK = "container:NAME"`, then `localhost` in `URL` is that container |
| running on the Docker host | `NETWORK = "host"`. With Docker inside WSL that means inside WSL, not Windows |
| a Linux program | `LAUNCH = ["mousepad"]`, `PACKAGES = ["mousepad"]` |
| a Windows program (64 bit) | under Wine, see below |

- Docker is found on PATH or in the default WSL distribution; else set `REALREC_DOCKER="wsl -d Ubuntu -u root -e docker"`. A take wants 2.5 GB of free memory and 4 cores.
- Files are copied in and out; the container sees nothing else of the machine and leaves nothing running.
- A change that lasts one frame (16 ms) is in the video in 82-100 of 100 cases. For a bug clip that hangs on one such frame, check that it was caught.
- Chrome on Linux scrolls 120 px per wheel notch. GTK programs hide the pointer while text is typed, as on a real desktop.
- Pages are drawn without a GPU, WebGL too (about 20 fps for a full-page shader). The clip still has 60: when frames get lost, the same take is played again with the clocks of page and display 2, 4, then 8 times slower and put together at normal speed. `--pace 2` starts there. Servers and network are not slowed; audio and video files were not tried.

## A Windows program under Wine

Tried with PuTTY 64 bit (one dialog, text fields, buttons, registry): a checked 1080p60 clip in 39 s. 18 s of that is the dry run, which makes the Wine prefix; building the image took about two minutes, once.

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

- `wineboot` without a display, then `wineserver -w`: otherwise the first window is Wine's "being updated" box, or none comes at all.
- The prefix lives from the dry run to the take. Remove what the dry run saved, as `reg delete` does here.
- `ui.widget()` finds nothing in a Wine program. Take boxes from `--look` (its picture is 1280 wide: times 1.5), and assert on a file or the registry.
- A dialog of fixed size stays small in the middle of a black screen.
- Not tried: 32-bit programs (the image has no wine32), installers, .NET (switched off here by `mscoree`), programs that draw with the GPU.

## Lower level

`scripts/record_container.py` records one take without dry run, checks or retries; `realrec.py pair` does two. Both take the same flow file with full `http://` addresses, and `--serve`, `--with`, `--base`, `--network` as options.
