# Troubleshooting

`realrec` ends in `PASS` or in `FAIL <reason>` with the next step. Start with `realrec doctor` when nothing runs at all. This page lists the messages and what is behind them.

## Nothing runs

| Message | Cause and fix |
| --- | --- |
| `no running Docker found` | Start Docker Desktop, or the Docker service. If Docker runs in a WSL distribution that is not the default, set `REALREC_DOCKER="wsl -d NAME -u root -e docker"`. On Linux, add yourself to the `docker` group |
| `the image did not build` | The lines above it are the end of the build; `out/build.log` has the rest. Usually no network, a `BASE` that is not Debian 12 or later, or a wrong name in `PACKAGES` |
| `Python ... is too old` | Use Python 3.10.12, 3.11.4, or 3.12 and later. `uv` brings its own |
| `the container stopped early` | See `clip.log`. Most often memory: close other containers, or raise `--memory` |
| `MISSING ... MB free for containers` | A take wants 2.5 GB. Stop other containers, or give Docker Desktop or WSL more memory |

## The flow needs an edit

| Message | Cause and fix |
| --- | --- |
| `... does not exist beside flow.py` | Paths are looked up beside the flow file, then in the current folder |
| `nothing answers http://localhost... inside the container` | `localhost` is the container itself. Give the HTML file as `URL`, start the app with `SERVE`, or use `NETWORK = "host"` |
| `line N: .click() acts on the page without the pointer` | Use `ui.click(locator)` and `ui.type(text)` |
| `perform() checks nothing` | Add `ui.wait_until(lambda: ...)` or an `assert` on the result |
| `perform() must end with ui.read(1.4, 1.9)` | The last line must be a `ui.read`, of any length, that holds the result on screen |
| `dry run: line N: ...` with a timeout | The locator found nothing. The `ON SCREEN` line lists what is there; `--look` gives a picture too |
| `dry run: line N: does not hold: assert ...` | The app's state differs from what you expected. Remember that the dry run is fast: wait with `ui.wait_until` before the assertion |
| `no widget(...); on screen: ...` | Take the name and role from that list |
| `this program shows no accessibility tree` | Use `(x, y, w, h)` boxes instead of `ui.widget` |
| `another window came up` | A dialog or pop-up. Close it in `prepare`, or name its title in `WINDOWS` if it belongs to the story |
| `nothing but the pointer changes for N s` | A wait the viewer would have to sit through. Shorten the `read`, or cut the step |
| `nothing but the pointer changes` | The flow clicked, and nothing visible happened |
| `the last change is on screen too briefly` | End with a longer `ui.read`, or wait for a late animation first |
| `the clip is N s long, not 5-60 s` | Cut steps, or split the story |
| `marks ... differ from the dry run's` | The flow took another path. State left over outside the container? Undo it in `reset()` |

## No take was good enough

| Message | Cause and fix |
| --- | --- |
| `N repeated frames in fast strokes` | The machine was busy, or the page repaints everything on each move. Close other work and run it again with another `--seed` |
| `the capture stood still for N ms` | The same. Video calls, builds and other containers are the usual reason |
| `input came N ms late` | The same |
| `the pointer is visible in N% of the frames` | The page hides the cursor (`cursor: none`) or draws its own |
| `N black or empty frames` | Something covered the screen, or the page flashed black |

## The app did not start

| Message | Cause and fix |
| --- | --- |
| `no answer from http://... after 120 s` | The server did not come up. `apps.log` has what it printed. It must listen on the port in `URL` |
| `no window after 60 s` | The program ended at once. See `apps.log`; often a missing package |

If the message is not here, open an [issue](https://github.com/w21180239/realrecording/issues) with the flow and everything that was printed.
