## What and why

## How it was checked

- [ ] `python -m unittest discover -s tests`
- [ ] `REALREC_E2E=1 python -m unittest discover -s tests -p "test_e2e.py"` when anything that runs in the container changed
- [ ] Test added or updated for the behaviour change (assertion flipped once to confirm it fails)
- [ ] User-visible change noted in `docs/en/CHANGELOG.md` and `docs/zh-cn/CHANGELOG.md`
