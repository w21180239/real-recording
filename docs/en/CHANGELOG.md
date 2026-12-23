# Changelog

## Unreleased

- `--real-desktop`: `REALREC_SCREEN_COMMAND` switches a virtual display on before a take and off after it.
- `--real-desktop`: records with the lid closed, when your own windows share the virtual display, and opens local `file:` pages.

## 0.1.1

- `npm install -g real-recording` installs the `realrec` command. It still needs Python 3.10 or later.

## 0.1.0

First public release.

- `realrec flow.py --out out`: lint, fast dry run, up to 5 takes, 13 checks, and a 1080p60 H.264 clip with a contact sheet and `verdict.json`.
- Records web pages, apps with a server, apps in their own image, Linux desktop programs, and 64-bit Windows programs under Wine (tried with PuTTY).
- Before/after pairs from one flow, with a side-by-side picture.
- Planned mouse motion and typing that repeat with their seed.
- Slowed clocks when a machine cannot keep up, so that busy or weak PCs and WebGL pages still give 60 fps (`--pace`).
- `realrec doctor`, `track`, `pair`, `measure` and `blind`.
- `realrec learn`, off by default: records on Windows how you move and type, without any key content. Clips then play your own mouse strokes and type at your rhythm (`--speed me`). Everything stays on your machine.
- An agent skill and a Claude Code plugin that use the same code.
- Optional recording of the real Windows desktop, which takes over the mouse and keyboard.
