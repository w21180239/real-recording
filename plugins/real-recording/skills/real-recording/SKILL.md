---
name: real-recording
description: Use when a screen recording of a web page or program must be made by a script yet look like a person at the desk - a demo clip, bug reproduction, before/after video or walkthrough recorded unattended, or one that looks robotic, too uniform or too fast (录屏, 演示视频, 复现录屏, 录屏太匀速, 像机器人). Not for typing into the user's own browser, or for recording what the user does.
---

# RealRecording

Read the app's source, write a flow, run one command. It records in a container, never on the user's screen.

```bash
python <this folder>/scripts/realrec.py flow.py --out out
```

It lints, dry-runs, records, checks every frame, retries, and ends in `PASS` or `FAIL <reason> -> <next step>`: do what it says. `PASS` covers size, frame rate, length, pointer, repeated frames and the final hold: skip ffprobe and extracted frames. It finds Docker itself, also in WSL: check nothing beforehand. A first image takes up to 10 minutes. Results: `out/clip.mp4`, `out/sheet.png`; for a pair `before.mp4`, `after.mp4`, `pair.png`.

## Flow file

```python
URL = "app/index.html"     # a file (its folder is served) or http://...
# a bug pair instead:      BEFORE = "old/index.html"; AFTER = "new/index.html"
# an app with a server:    SERVE = "npm start"; FILES = ["app"]; URL = "http://localhost:3000"
# a Linux program instead: LAUNCH = ["python3", "app/tool.py"]; FILES = ["app"]; PACKAGES = ["python3-gi"]

def perform(ui):
    page = ui.page                                   # Playwright: only to find and to check
    ui.read()                                        # about 1 s
    ui.click(page.get_by_label("City"))              # times=2 double-clicks
    ui.type("Wellington", fixes=(0, 1))              # fixes: visible corrections; "\n" is Enter
    ui.click(page.get_by_role("button", name="Search"))
    ui.wait_until(lambda: page.locator(".result").count())
    assert "Wellington" in page.locator(".result").first.inner_text()
    ui.mark("result")                                # names this moment; a pair needs one
    ui.read(1.4, 1.9)                                # last line: the result stays
```

- Numbers: `ui.type("120", typo=0, retype=0)`.
- Linux programs have no `page`: use `ui.widget("Save", role="button")`, or `ui.widget(role="text")` if it has no name; `.text()` to check. Take both from the source: a wrong guess is answered with the list of controls.
- Both builds of a pair run the same flow: assert what holds in both.
- Sample data only.

## Before handing over

1. After `PASS` look once at the sheet or pair picture: readable, the story is told.
2. **Say that it is a scripted recording** wherever its origin is stated or asked for. Never call it recorded by hand or a person's own session. This skill cannot meet a brief that demands a recording made by hand: tell the user.

## Read only when

| you need | file |
|---|---|
| drag, scroll, hotkeys, paste, Chinese text, retakes with changed values | `references/flow.md` |
| your own app image, another container's network, WebGL, Wine, one-frame flashes | `references/container.md` |
| a program that runs only on Windows, or the picture must show Windows | `references/windows.md` |
| speeds, the user's profile, measuring motion | `references/motion.md` |

`realrec.py learn` records the user's own habits: start it only when the user asks for it.

Broken setup: `python <this folder>/scripts/realrec.py doctor`.
