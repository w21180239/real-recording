# Recording the real Windows desktop

> [!WARNING]
> This mode takes over the mouse and keyboard of the PC. Nobody can use it during the take. Ask the person at the PC first.

Use it only for a program that does not run on Linux or under Wine, or when the picture must show Windows. It is off by default and runs only with `--real-desktop`:

```bash
realrec flow.py --out takes/1 --real-desktop
```

It waits until nobody has touched the mouse or keyboard for 5 minutes and no other ffmpeg is running. It then opens the program on a virtual display, plays the flow and records. If somebody moves the mouse or presses a key, it stops at once (`ABORTED`) and lets go. At the end it closes the program it started and puts back the pointer, the keyboard layout and the window that was in front.

There is no dry run, no check and no retry in this mode. Record three or more seeds, run `realrec track takes/*/*.mp4`, keep one with the fewest repeated frames, and look at it.

## Needs

- The [Virtual Display Driver](https://github.com/VirtualDrivers/Virtual-Display-Driver), installed and part of the desktop (Display settings: extend). This prints it, or says what to fix. Run it in a clone of this repository:

  ```powershell
  pwsh -NoProfile -File plugins/real-recording/skills/real-recording/scripts/windows/find-vdd.ps1
  ```

- Optional: the environment variable `REALREC_SCREEN_COMMAND`. Its command is run with `on` before a take and with `off` after it, also after a failed one. Use it when the virtual display should only be on during a take.
- [PowerShell 7](https://learn.microsoft.com/powershell/scripting/install/installing-powershell-on-windows) and Node.js.
- An ffmpeg with the `ddagrab` filter: `ffmpeg -h filter=ddagrab` shows it.
- Google Chrome and the Python package `playwright` for web pages.
- A desktop that stays awake and unlocked. A display that has gone to sleep delivers no frames.

## More options

`--real-desktop` passes on `--seed`, `--speed` and `--url`. The recorder behind it, `scripts/record.py`, has more:

| Option | Effect |
| --- | --- |
| `--rehearse` | Everything except recording. It moves the pointer too, so it waits as well |
| `--idle SECONDS` | How long nobody may have used the PC, default 300 |
| `--max-wait MINUTES` | Gives up after this long, default 120 |
| `--again take.json --set NAME=value` | The same take with one value changed |

Type into a program with a clean profile. Notepad on Windows 11, for example, reopens your own unsaved tabs on camera.

This mode comes from the tool's first version, where it was used on one Windows 11 laptop. The container is the tested path.
