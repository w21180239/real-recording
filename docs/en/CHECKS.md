# What is checked

Every take is judged from numbers measured on the capture and the finished frames. `PASS` means all 13 checks held. The limits are constants at the top of `scripts/qc.py`.

There are two kinds of failure. **Bad luck** means another take may pass, so one is made, up to `--tries`. If the machine did not keep up (repeated frames, uneven capture, late input), the same take is played slower, see [CONTAINER.md](./CONTAINER.md#when-the-machine-cannot-keep-up); otherwise the next seed is used. **The flow** means every take would fail the same way, so the program stops and says what to edit.

| Check | Limit | Kind | Why |
| --- | --- | --- | --- |
| No black picture | 0 black or empty frames | bad luck | A window that is redrawn late, or a capture that lost the screen |
| No repeated frames | 0 in fast strokes | bad luck | A frame that stands still between two steps of more than 6 px shows as a stutter |
| Even capture | at most 60 ms between two grabs when the second shows something new | bad luck | A longer gap swallows motion. A gap with the same picture on both sides costs nothing and is ignored |
| Input on time | at most 40 ms late | bad luck | The machine was busy and the pointer hesitated |
| Pointer found | in at least 80% of the frames in which it moves | bad luck | Catches a page that hides the cursor. Some frames are allowed to miss, because the pointer is hard to find over text |
| Moves differ (planned moves only) | not all the same corrections and within 10% of the same duration, for 3 or more moves | bad luck | Equal moves look like a machine. Known from the plan, before recording |
| Moves calm (planned moves only) | two corrections in at most 60% of the moves, for 3 or more moves | bad luck | More looks unsure. Known from the plan too |
| Length | 5 to 60 s | flow | Shorter is hard to follow, and a longer story is better cut in two |
| Not frozen | nothing but a resting pointer for at most 6 s | flow | A wait the viewer should not sit through |
| Something happens | more than the pointer changes | flow | Otherwise the click did nothing visible |
| Result stays | the last change is on screen for at least 0.8 s | flow | The viewer has to see how it ends. On a page where something always moves, the last action counts instead of the last change |
| Marks | the same as in the dry run | flow | The story took another path than the one tested |
| No other window | none, unless named in `WINDOWS` | flow | Update notices, crash dialogs, pop-ups |

Before that, the lint step reads the flow, and the dry run plays it unrecorded and stops at the first selector, wait or `assert` that fails. A dry run that fails is played once more with more time, since some pages need it. During the take your `assert` and `wait_until` lines run again.

## What the checks cannot see

- Whether the clip tells the story. Look at the contact sheet.
- A change that lasts one frame (16 ms). It was in the video in 82 to 100 of 100 cases, because the screen is grabbed at 120 fps and a flash between two frames is kept when it is noticed. If your bug is such a flash, look for it in the clip.
- Private data on screen.

## How the checks are tested

`tests/test_e2e.py` breaks real takes on purpose while they are recorded. It blanks the screen, stops the capture or the input for a moment, hides the cursor, opens another window, changes the page at the end, and makes an assertion fail. Each broken take must be refused for the right reason.
