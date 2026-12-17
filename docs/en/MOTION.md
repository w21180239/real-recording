# Mouse and typing model

Every move and every key is planned before it is played. The plan depends only on the flow, the seed and the speed setting or profile, so the same seed repeats it.

## The pointer

A longer move has two parts, like a person's:

1. A fast, slightly curved throw that lands beside the target. It takes about 0.2 s at any distance, because far targets are reached by going faster. The landing error grows with the distance, and most throws fall short.
2. Slower corrections: usually one, sometimes two, sometimes none. A small target takes longer. When the correction turns off to the side, it starts before the throw has ended, so the path bends instead of making a corner.

Moves under 120 px are one stroke. A click comes after a short pause, on a point near the middle of the target and rarely on its exact centre. While dragging, the pointer moves slower and straighter, because a wide curve would select other text.

There is no added tremor. At 60 fps it only shows as jitter.

## The speeds

`--speed` sets the mouse and the typing together.

| | `fast` (default) | `faster` |
| --- | --- | --- |
| Move of 150-350 px | 504 ms (336-680) | 408 ms (280-544) |
| Move of 350-700 px | 560 ms (408-728) | 456 ms (328-585) |
| Move of 700-1200 px | 592 ms (440-760) | 480 ms (360-616) |
| Moves of 350-700 px with 0 / 1 / 2 or more corrections | 25 / 60 / 16 % | 25 / 59 / 16 % |
| Pause before a click | 109 ms (67-183) | 87 ms (53-147) |
| Typing, first to last key | 95 wpm | 120 wpm |

Median and, in brackets, the 10th to 90th percentile of 4000 planned moves per row. `realrec measure` prints the whole table.

The speeds were set by eye and from a small log of real desktop mouse use. They are quicker than most published averages. The typing is too: a study of 136 million keystrokes found a mean of 52 wpm ([Dhakal et al., CHI 2018](https://doi.org/10.1145/3173574.3174220)). A slower clip reads as hesitant on video, so the default is a practised user.

### Your own speed

With a profile from `realrec learn`, `--speed me` takes the place of a preset. The model stays the same and 21 of its numbers change: 13 factors for the mouse, such as the duration of near and far moves, the size of the miss, the chance of corrections, the curve and the pause before a click, and 8 for typing. Each has limits, so that the clip stays easy to follow. A part without enough data is planned as in `fast`. See [LEARNING.md](./LEARNING.md).

## Typing

The key plan comes from [human-typing](https://github.com/w21180239/human-typing) 0.2.0, which is included, unchanged, as one file. It gives each key its own delay and hold time. Keys overlap, words start slower than they continue, and some letters go wrong and are fixed with Backspace. RealRecording then shortens the long thinking pauses and scales the whole plan to the speed above, corrections included. Over 60 plans of 12 different sentences, 4.4% of the keys were Backspace and 24% of the key pairs overlapped.

`fixes=(lo, hi)` picks a plan with that many corrections, so that a clip does not show three typos by chance. `wpm`, `typo`, `retype` and `think` can be set per call.

## From plan to input

In the container the plan is played through XTEST, the X server's own input extension. The window manager and the program receive ordinary pointer and key events, and a web page sees them as trusted. Each step waits for its exact time. If a step comes more than 40 ms late, the take fails its check.

## Measuring a clip

```bash
realrec track out/clip.mp4
```

This finds the pointer in every frame of the finished video and prints for each move: distance, duration, the throw, what was left after it, corrections, curve, path length and peak speed. `take/clip/actions.json` has the planned values under the same names. Over text and selections the pointer is hard to find; missing frames are filled in from both sides, so compare such a move with the plan.

## Changing it

The presets are `SPEEDS` in `human_input.py`; the limits of a profile are in `habits.py`. `tests/test_plan.py` pins the plan for a seed: if you change the model, that test fails until you have looked at a few clips and updated it on purpose.
