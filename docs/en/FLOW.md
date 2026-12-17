# Flow file reference

A flow is a Python file with a few settings at the top and a function `perform(ui)` that plays the clip. It runs inside the container. Playwright (`ui.page`) finds things and checks them; `ui` moves the pointer and presses the keys.

```python
URL = "index.html"
SCALE = 1.5

def prepare(ui):                                # optional, not recorded
    ui.page.wait_for_selector("#rows tr")

def perform(ui):
    page = ui.page
    ui.read()
    ui.click(page.get_by_label("Note"))
    ui.type("Recounted the back shelf", fixes=(1, 1))
    ui.click(page.get_by_role("button", name="Save"))
    ui.wait_until(lambda: "Saved" in page.locator("#state").inner_text())
    ui.mark("saved")
    ui.read(1.4, 1.9)
```

Rules the lint step enforces before anything runs:

- The flow has `URL`, `LAUNCH` or `BEFORE`, and a `perform(ui)`.
- `perform` checks something: an `assert` or a `ui.wait_until`.
- It acts through `ui`. `page.click()` or `page.fill()` would act without the pointer, so they are refused in `perform`. They are fine in `prepare`.
- No `time.sleep`. Use `ui.read` for the viewer and `ui.wait_until` for the app.
- The last line is a `ui.read`, so that the result stays on screen. Any length will do that keeps it there for 0.8 s; `ui.read(1.4, 1.9)` is a good one.
- With `--before` and `--after`, at least one `ui.mark(name)`. A pair needs one to have a picture to compare.

## Settings

| Setting | Meaning |
| --- | --- |
| `URL` | An address, or the path of an HTML file, seen from the flow file or from the current folder: `"index.html"`, `"site/index.html"`. The top folder of that path is copied and served, so the flow can live outside your page's folder |
| `BEFORE`, `AFTER` | The two builds of a pair, each like `URL`. Both play the same flow, so assert only what holds in both |
| `LAUNCH` | Command of a Linux program, as a list, instead of a page. It runs as an ordinary user with an empty home folder, maximised |
| `SERVE` | Command that starts the app. It runs in `/work`, where the flow and `FILES` are, and is started again with clean files for every run |
| `FILES` | Files and folders to copy to `/work` |
| `PACKAGES` | Debian packages to install on top of the recorder image, once |
| `BASE` | Your app's image, Debian 12 or later. The recorder is added on top |
| `NETWORK` | `"host"`, or `"container:NAME"` to share a running container's network |
| `SCALE` | Zoom. Default 1.25 for pages and 1 for programs. 2 reads well in GTK and Qt |
| `START` | Where the pointer rests at the start, `(x, y)` |
| `VALUES` | `{"NAME": "text"}`: what `--set NAME=value` may change. The flow reads `VALUES["NAME"]` |
| `WINDOWS` | Titles of further windows that belong to the story. Any other window fails the take |
| `def prepare(ui)` | Runs before recording, for example to wait for the page or close a panel |
| `def reset()` | Runs before every run, for state that outlives the container, such as an app on another network |

The settings are read without running the file, so write them as plain constants.

The app starts afresh for the dry run and for every take. State outside the container does not; undo it in `reset()`.

## Calls

| Call | Does |
| --- | --- |
| `ui.click(target, times=1)` | Moves there and clicks. `times=2` double-clicks |
| `ui.move(target, loose=False)` | Moves there. `loose=True` when anywhere near will do: one unhurried stroke without a correction |
| `ui.drag(start, end, keys=())` | Press, move, release. Selects text, moves splitters. `keys=("alt",)` holds modifiers |
| `ui.type(text, fixes=None, park=None)` | Types. `fixes=(0, 1)` sets how many corrections the viewer sees. `park=target` first moves the pointer clear of the text. `"\n"` is Enter, `"\t"` is Tab |
| `ui.type(text, typo=0, retype=0)` | Types without mistakes, for numbers and codes |
| `ui.type(text, paste_code=True)` | Pastes code identifiers from the clipboard instead of typing them |
| `ui.scroll(notches)` | Turns the wheel in uneven bursts. Positive is down. Put the pointer over the pane first |
| `ui.read(lo, hi)` | Holds still so the viewer can read. 0.8-1.2 s by default |
| `ui.wait_until(condition, timeout=15)` | Waits until `condition()` is true, then settles briefly. The condition only reads state |
| `ui.mark(name)` | Names this moment. It gets a place on the contact sheet; in a pair, a row in `pair.png` |
| `ui.hand.hotkey("ctrl", "s")` | Key chord |
| `ui.widget(name, role, nth=0)` | A control of a Linux program, by accessible name and role. `.text()`, `.checked()` and `.count()` read it |

A target is a Playwright locator, a `ui.widget`, a point `(x, y)` or a box `(x, y, w, h)`. Numbers are CSS pixels on a page and window pixels in a program.

The dry run plays about 12 times faster than the take. Wait for the app with `wait_until`, never with the length of a `read`. The condition may use anything in Playwright that does not change the page, `evaluate` included:

```python
ui.click(page.get_by_role("button", name="New"))
ui.wait_until(lambda: page.get_by_role("dialog").is_visible())      # a dialog has opened
ui.wait_until(lambda: page.locator(".spinner").count() == 0)        # loading is over
```

## Linux programs

```python
LAUNCH = ["python3", "labels/labels.py"]
FILES = ["labels"]
PACKAGES = ["python3-gi", "python3-gi-cairo", "gir1.2-gtk-3.0"]

def perform(ui):
    name = ui.widget(role="text")
    ui.read()
    ui.click(name)
    ui.type("Dried apricots, 500 g")
    ui.click(ui.widget("Make label"))
    ui.wait_until(lambda: ui.widget("Dried apricots").count())
    ui.mark("label")
    ui.read(1.6, 2.0)
```

Names and roles come from the program's accessibility tree. A wrong guess is answered with the list of controls on screen, and `--look` prints the list without recording. A program without such a tree needs boxes in window pixels.

## Text

- Chinese arrives in chunks of one to three characters, the way an input method commits them. The candidate window is not shown.
- In an editor that indents by itself, leave the automatic indentation out of `text`. Closing brackets and quotes are typed over as usual. Assert the final text.
- `paste_code=True` waits about 2 s before the paste and puts the clipboard text back afterwards.

## Making it look right

- Hold according to how much is new: `ui.read(0.6, 0.9)` at the start, about 1 s after a line of output, `ui.read(1.4, 1.9)` after a chart, nothing after a click that only moves the focus.
- Keep the pointer off the text being typed: click the empty right side of the field, or pass `park`.
- Move for a reason: to a click, to the pane about to scroll, to the thing being read.
- 20 to 40 s suits most stories. Cut steps before you speed anything up.
- In a bug clip, the action that triggers the symptom must be visible.
- Use invented data.
