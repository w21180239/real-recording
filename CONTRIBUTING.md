# Contributing

The most useful reports are a flow that should pass and fails, and a clip that passed and looks wrong. Include the flow, what `realrec` printed, and `verdict.json`. If you cannot share the app, a small page that shows the same thing is enough.

Reports from machines we have not tried are welcome too, above all macOS with Docker Desktop: what `realrec doctor` says, and whether the example records.

## Pull requests

1. Fork, branch from `main`, keep the change to one topic.
2. Run the checks:

   ```sh
   python -m unittest discover -s tests
   REALREC_E2E=1 python -m unittest discover -s tests -p "test_e2e.py"   # needs Docker, about 9 minutes
   ```

   Leave `tests/test_learn_live.py` to CI. It starts the real recorder, which would record you, so it is skipped unless `REALREC_LIVE=1`.

3. Add or update a test for any behaviour change. A new check needs a take that it refuses.
4. Note user-visible changes in `docs/en/CHANGELOG.md` and `docs/zh-cn/CHANGELOG.md`. A change to one language of the documentation goes into the other as well; say so in the pull request if you cannot write it.

## Scope

- Plain recordings of real programs, made unattended. Zooms, captions, voice and editing belong to other tools.
- Input goes through the system, never through the page.
- The host needs Docker and Python, nothing else.
- A clip is a scripted recording and is called one.

## Licence

Contributions are dual-licensed under MIT and Apache-2.0, the same as the project.
