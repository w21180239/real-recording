# Changelog

## 0.1.0

First public release.

- `realrec flow.py --out out`: lint, fast dry run, up to 5 takes, 13 checks, and a 1080p60 H.264 clip with a contact sheet and `verdict.json`.
- Records web pages, apps with a server, apps in their own image, Linux desktop programs, and 64-bit Windows programs under Wine (tried with PuTTY).
- Before/after pairs from one flow, with a side-by-side picture.
- Planned mouse motion and typing that repeat with their seed, at two speeds.
- `realrec doctor`, `track`, `pair` and `measure`.
- `realrec learn`, off by default: records on Windows how you move and type, without any key content, and fits a personal profile that clips then use (`--speed me`, `--profile`).
- An agent skill and a Claude Code plugin that use the same code.
- Optional recording of the real Windows desktop, which takes over the mouse and keyboard.
