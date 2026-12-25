# Third-party software

## Included in this repository

| What | Licence |
| --- | --- |
| `scripts/humantype.mjs` from [human-typing](https://github.com/PettingFishV/human-typing) 0.2.0, commit `09e73fa`, unchanged | MIT or Apache-2.0, by the same author |
| The mouse pointer visible in `repo-assets/demo.webp` and the stills: DMZ-White, © 2007-2010 Novell, Inc. | [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/) |

## Downloaded on your machine

`realrec` builds a Docker image on your computer. The build fetches these from Debian and PyPI; this project does not redistribute them.

| What | Used for | Licence |
| --- | --- | --- |
| [Debian](https://www.debian.org/) 13 (slim) | Base of the image | Various free licences |
| Xvfb, Openbox, xclip | Virtual screen, window manager, clipboard | MIT; GPL-2.0-or-later; GPL-2.0-or-later |
| [FFmpeg](https://ffmpeg.org/legal.html) with x264 | Capture and encoding | GPL-2.0-or-later in Debian's build |
| [Chromium](https://www.chromium.org/) | Shows web pages | BSD-3-Clause and others |
| Node.js | Runs the typing planner | MIT and others |
| AT-SPI, D-Bus, PyGObject | Finding the controls of Linux programs | LGPL-2.1-or-later; AFL-2.1 or GPL-2.0-or-later; LGPL-2.1-or-later |
| DMZ cursor theme | The pointer in your clips | CC BY-SA 3.0 |
| DejaVu, Liberation and Noto CJK fonts | Text | Bitstream Vera and public domain; OFL-1.1; OFL-1.1 |
| Python packages: playwright, python-xlib, numpy, opencv-python-headless, av | Finding elements, input, checks, encoding | Apache-2.0; LGPL-2.1-or-later; BSD-3-Clause; Apache-2.0 and others; BSD-3-Clause |
| Wine, only when a flow asks for it | Windows programs | LGPL-2.1-or-later |

Your clips show the pointer and the fonts. If the CC BY-SA terms of the cursor theme matter for your use, choose another one: `PACKAGES` can install a cursor theme, and a `BASE` image or a changed `Dockerfile` can set `XCURSOR_THEME`.

The real Windows desktop mode uses software you install yourself: the [Virtual Display Driver](https://github.com/VirtualDrivers/Virtual-Display-Driver) (MIT), Google Chrome, FFmpeg and PowerShell.
