# Notes for coding agents

To record a clip for a user, follow [SKILL.md](./plugins/real-recording/skills/real-recording/SKILL.md). This page is for working on the repository.

## Layout

| Path | What |
| --- | --- |
| `plugins/real-recording/skills/real-recording/scripts/` | All the code. The Python package `realrecording` is the same folder under another name (`pyproject.toml`) |
| `.../scripts/realrec.py` | The command; hands over to `clip`, `doctor`, `learn`, `track`, `pair`, `measure` or `blind` |
| `.../scripts/clip.py` | Runs on the host: lint, image, container, results. Standard library only |
| `.../scripts/studio.py` | Runs in the container: dry run, takes, checks, choice, contact sheet |
| `.../scripts/record_x11.py`, `human_input.py` | Playing a flow on a virtual X display; the planners for mouse and typing |
| `.../scripts/finish.py`, `qc.py`, `track.py` | Even frames and encoding; the checks and their limits; finding the pointer |
| `.../scripts/humantype.mjs` | human-typing 0.2.0, unchanged, pinned by hash in `tests/test_package.py` |
| `.../scripts/learn.py`, `learn_input.py`, `learn_log.py`, `learn_fit.py`, `habits.py` | `realrec learn`: commands, the Windows recorder, what is written, the fit, the profile and its limits |
| `.../scripts/record.py`, `.../scripts/windows/` | The real Windows desktop mode |
| `.../scripts/strokes.py`, `blind.py` | Playing recorded strokes; the blind test |
| `.../container/Dockerfile`, `pace.c` | The recorder image, named by a hash of both; the slowed clocks |
| `.../SKILL.md`, `.../references/` | What the agent reads at run time |
| `docs/en/`, `docs/zh-cn/` | The documentation for people; both languages say the same |
| `examples/repair-desk/` | The sample page and flow behind `repo-assets/demo.webp` |
| `evals/` | Sample apps, reference flows, and a runner that lets an agent record them |
| `tools/unnoticed.py` | Watches a Windows desktop while a command runs |

## Checks

```sh
python -m unittest discover -s tests                                   # about 3 minutes; frame tests need real-recording[tools]
REALREC_E2E=1 python -m unittest discover -s tests -p "test_e2e.py"    # about 10 minutes, needs Docker
```

`tests/test_learn_live.py` starts the real recorder and sends input. It runs in CI on a Windows runner. Never set `REALREC_LIVE` on a computer that somebody uses.

Run one recording at a time: two at once slow each other down, and takes fail for it.

## Rules

- **Never run `--real-desktop` or `record.py` in a test or on your own initiative.** They take over the mouse and keyboard of the PC.
- **Never run `realrec learn start`, and never read a real data folder.** Tests feed made-up events and set `REALREC_DATA`. `tests/synthetic_users.py` has invented users.
- No key content in the learning code: no character, key name, scan code, virtual key or order of keys in a file, a message or an exception. Nothing in it may reach a network; `tests/test_learn.py` has the list of allowed imports.
- A clip is called a scripted recording, in the documents and in `verdict.json`. Nothing here may say that a person recorded it.
- `clip.py`, `doctor.py`, `lint.py`, `record_container.py` and the learning code stay free of dependencies.
- The plan for a seed is pinned by `tests/test_plan.py`. Change it only on purpose, after looking at clips.
- A limit in `qc.py` changes together with `docs/en/CHECKS.md` and `docs/zh-cn/CHECKS.md`. Loosening one needs a reason.
- `SKILL.md` stays under 500 words.
- Numbers in the documents are measured, with their conditions.
- Sample apps use invented data.
- The version is `VERSION` in `realrec.py`; `plugin.json` and both changelogs follow it.

## Remaking the pictures

```sh
realrec examples/repair-desk/flow.py --out out
ffmpeg -i out/clip.mp4 -vf scale=1200:-1:flags=lanczos -c:v libwebp_anim -q:v 70 -compression_level 6 -loop 0 -map_metadata -1 repo-assets/demo.webp
```

`repo-assets/social-preview.png` is `social-preview.svg` drawn by a browser at 1280x640.
