# Benchmarks

All numbers come from one laptop: AMD Ryzen 7 4800H (8 cores, 16 threads), 16 GB of memory, Windows 11, Docker 29 in WSL 2 with about 5 GB for containers. They are small samples. Expect other values on your machine.

## One command

The example in this repository (`examples/repair-desk`), seeds 7 to 11, one run each, image already built, 17 December 2026:

| Seed | Takes needed | Clip | Command to finished file |
| --- | --- | --- | --- |
| 7 | 1 | 13.6 s | 34 s |
| 8 | 1 | 12.2 s | 32 s |
| 9 | 1 | 14.9 s | 41 s |
| 10 | 1 | 13.0 s | 34 s |
| 11 | 1 | 12.2 s | 30 s |

A clip is recorded in real time. The rest is the dry run (5 to 6 s), starting the app twice, and cutting, encoding and checking.

Building the recorder image without a cache took 9 min 22 s on the same day. The image takes 2.6 GB on disk.

## Does anything touch the desktop?

`tools/unnoticed.py` runs a command and samples the Windows desktop every 20 ms: pointer position, foreground window, keyboard focus, the time of the last input, and the visible windows. During one recording of the example (42 s, 1965 samples) none of them changed and no window appeared.

## With an agent writing the flow

Claude Sonnet 5.5 at medium effort, headless, with only the skill, a sample app and a one-paragraph task (`evals/`). Two runs per scenario with the same code before it was renamed and packaged, so treat them as a guide:

| Scenario | Correct | Model calls | Output tokens | API price | Start to finished clips |
| --- | --- | --- | --- | --- | --- |
| A table and a form on a page | 2 of 2 | 6 | 1966 | $0.08 | 58 s |
| The same flow on two builds, before and after a fix | 1 of 2 | 7 | 3352 | $0.11 | 94 s |
| A GTK desktop program | 2 of 2 | 6 | 2078 | $0.09 | 53 s |

Means of the two runs. The failed run had the right story in both videos; the sample page also wants 20 mouse events before the click, and the pointer's way to the button was too short for that.

The skill was developed against these three scenarios. On a to-do page it had never seen, two runs were both correct, in 54 s and 52 s.

## Picture quality

The encoder is x264, preset slow, CRF 17. Against a lossless cut of the same capture the SSIM was 0.9997 on average and 0.9995 at worst.

## Run it yourself

```bash
realrec examples/repair-desk/flow.py --out out --seed 8
python tools/unnoticed.py -- realrec examples/repair-desk/flow.py --out out     # Windows
python evals/run.py --label mine --root ../realrec-runs --runs 2                # uses model quota
python evals/run.py --root ../realrec-runs --table mine
```
