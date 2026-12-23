"""REALREC_SCREEN_COMMAND: run with on and off, silent when unset, and a failure is reported."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "plugins/real-recording/skills/real-recording/scripts"))

if os.name == "nt":
    import record


@unittest.skipUnless(os.name == "nt", "the real desktop recorder runs on Windows")
class ScreenCommand(unittest.TestCase):
    def test_runs_with_the_word(self):
        with tempfile.TemporaryDirectory() as d:
            script, log = Path(d, "s.py"), Path(d, "log")
            script.write_text("import sys; open(sys.argv[1], 'a').write(sys.argv[2] + ' ')")
            with mock.patch.dict(os.environ, REALREC_SCREEN_COMMAND=f'"{sys.executable}" "{script}" "{log}"'):
                record.switch_screen("on")
                record.switch_screen("off")
            self.assertEqual(log.read_text(), "on off ")

    def test_empty_runs_nothing(self):
        with mock.patch.dict(os.environ, REALREC_SCREEN_COMMAND=""), mock.patch.object(record.subprocess, "run") as run:
            record.switch_screen("on")
        run.assert_not_called()

    def test_failure_is_reported(self):
        with mock.patch.dict(os.environ, REALREC_SCREEN_COMMAND=f'"{sys.executable}" -c "raise SystemExit(\'no screen\')"'):
            with self.assertRaisesRegex(RuntimeError, "no screen"):
                record.switch_screen("on")


if __name__ == "__main__":
    unittest.main()
