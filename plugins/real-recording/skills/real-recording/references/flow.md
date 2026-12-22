# Flow files in full

Settings are constants at the top of the file; `realrec.py --help` has the matching options.

| setting | meaning |
|---|---|
| `URL` | address, or path of an HTML file beside the flow: its folder is copied and served |
| `BEFORE`, `AFTER` | the two builds of a pair, each like `URL` |
| `LAUNCH` | command of a Linux program instead of a page. It runs as an ordinary user with an empty home, maximised |
| `SERVE` | command that starts the app; runs in `/work`, where the flow and `FILES` are. Restarted with clean files for every run |
| `FILES`, `PACKAGES`, `BASE`, `NETWORK` | paths to copy to `/work`; Debian packages; your app's image; network to join |
| `SCALE`, `START` | zoom: 1.25 for pages, 1 for programs, where 2 reads well in GTK and Qt; where the pointer rests at the start |
| `VALUES = {"NAME": "text"}` | what `--set NAME=value` may change; the flow reads `VALUES["NAME"]` |
| `WINDOWS = ["Save As"]` | titles of further windows that belong to the story; any other fails the take |
| `def prepare(ui)` | before recording, acts through `ui.page`: wait for load, close panels |
| `def reset()` | before every run, for state that outlives the container (an app on another network) |

The app is started afresh for the dry run and for every take. State outside the container is not: undo it in `reset()`.

## Calls

| call | does |
|---|---|
| `ui.click(target, times=1)`, `ui.move(target, loose=False)` | target = Playwright locator, or `(x, y)` / `(x, y, w, h)` in page CSS px (window px without a browser). `loose=True` when anywhere near will do (before a scroll, out of the way): one unhurried stroke, no correction |
| `ui.drag(start, end, keys=())` | press, move, release: selects text, moves splitters. Straighter than a move. `keys=("alt",)` holds modifiers |
| `ui.wait_until(lambda: ..., timeout=15)` | poll the app's state, then a short settle. Use it instead of a fixed wait whenever the app is working; `read` is only for the viewer |
| `ui.mark(name)` | name this moment in `take.json`; it gets a place on the contact sheet, and a row in the picture of a pair |
| `ui.type(text, fixes=(1, 2), ...)` | `fixes` = how many corrections the viewer sees. `park=target` first moves the pointer clear of the text, loosely. `wpm` overrides the preset; `typo`, `retype`, `think` go to human-typing |
| `ui.type(text, paste_code=True)` | pastes code identifiers from the clipboard instead of typing them. Off by default: on video a paste looks like a jump |
| `ui.scroll(notches)` | wheel in uneven bursts that end in single notches; positive goes down. Assert afterwards that what the viewer should see is inside the pane. Move the pointer over the pane first |
| `ui.read(lo, hi)` | pointer still while the viewer reads; 0.8-1.2 s by default |
| `ui.hand.hotkey("ctrl", "s")` | key chord, modifiers down first and up last |
| `ui.widget(name, role, nth=0)` | a control of a Linux program by accessible name and role, usable as a target; `.text()`, `.checked()`, `.count()` read it. A program without an accessibility tree: `(x, y, w, h)` in window px |

A condition in `wait_until` only reads state. The dry run plays about 12 times faster than a person, so wait for the app with `wait_until`, never by the length of a `read`.

## Text

- Chinese arrives in chunks of one to three characters, as a person commits them from an input method; the candidate window is not shown. The speed preset does not scale it.
- Editors that indent or close brackets by themselves: leave the automatic indentation out of `text`; closing brackets and quotes are typed over as usual. Assert the final text.
- `paste_code=True` needs about 2 s before the paste and puts the clipboard text back afterwards.

## Making it look right

- Hold by how much is new: `ui.read(0.6, 0.9)` at the start, about 1 s after a line of output, `ui.read(1.4, 1.9)` after a chart, nothing after a click that only moves focus.
- Keep the pointer off the text being typed: click the empty right side of the field, or pass `park`.
- Move for a reason: to a click, to the pane about to scroll, to the thing being read. Idle wandering looks fake.
- 20-40 s suits most stories. Cut steps before speeding anything up.
- In a bug clip the action that triggers the symptom must be visible.

## The same take with one value changed

`realrec.py flow.py --out out2 --seed <seed in verdict.json> --set NAME=value`
