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

## Learning a user

Synthetic data: three invented users, not people. `tests/synthetic_users.py` makes their mouse logs and key counts. Their pointer strokes follow a lognormal velocity model and their keys are drawn one by one, so they do not come from the planner that is fitted to them. The data goes through the same files as on a real machine.

The table shows the mean difference, in %, between the figures of planned clips and those of data the fit had not seen. 0 is the preset. Each value is the median of three sets of data with fixed seeds. Noise is the difference between two large sets of the same user.

| clicks | 0 | 50 | 150 | 500 | 1500 | 5000 | noise |
| --- | --- | --- | --- | --- | --- | --- | --- |
| slow and careful | 30.1 | 18.6 | 12.0 | 5.7 | 4.1 | 3.9 | 1.1 |
| average | 16.1 | 9.6 | 9.0 | 4.4 | 4.2 | 2.6 | 1.1 |
| quick and sloppy | 28.5 | 16.8 | 8.5 | 4.7 | 3.0 | 2.6 | 1.5 |

| keys | 0 | 1000 | 3000 | 10000 | 30000 | 100000 | noise |
| --- | --- | --- | --- | --- | --- | --- | --- |
| slow and careful | 46.6 | 29.2 | 16.1 | 7.3 | 4.5 | 3.1 | 0.3 |
| average | 23.6 | 15.6 | 10.0 | 6.4 | 5.0 | 4.2 | 0.5 |
| quick and sloppy | 24.2 | 15.7 | 9.1 | 4.8 | 2.5 | 2.9 | 0.4 |

What is left at the end comes from the model, which cannot copy every figure at once, and from measuring the plans on a finite sample.

The example recorded with a profile of each user from 1500 clicks and 30000 keys, starting at seed 7: all three ended in `PASS`. The laptop had other work at the time.

| Profile | Clip | Takes needed | Typing in the clip |
| --- | --- | --- | --- |
| slow and careful | 17.65 s | 1 | 53 wpm |
| average | 14.72 s | 2 | 72 wpm |
| quick and sloppy | 11.37 s | 1 | 106 wpm |

Quick strokes cost takes. With the quick profile 5 of 8 single takes passed (seeds 11 to 18), with the `faster` preset 5 of 6 (seeds 11 to 16).

## Picture quality

The encoder is x264, preset slow, CRF 17. Against a lossless cut of the same capture the SSIM was 0.9997 on average and 0.9995 at worst.

## Run it yourself

```bash
realrec examples/repair-desk/flow.py --out out --seed 8
python tools/unnoticed.py -- realrec examples/repair-desk/flow.py --out out     # Windows
python tests/synthetic_users.py                                                  # about 10 minutes, needs Node.js
python evals/run.py --label mine --root ../realrec-runs --runs 2                # uses model quota
python evals/run.py --root ../realrec-runs --table mine
```
