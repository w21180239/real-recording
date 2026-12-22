"""One version everywhere, the pinned planner, the command line, and links in the documents."""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "plugins/real-recording/skills/real-recording/scripts"
HUMANTYPE = "13d6dc8479d71f3fba31c328a4381c8bb1a533da4dd3a94802e33180a50cf8ea"  # human-typing 0.2.0, commit 2312450


def realrec(*args):
    return subprocess.run([sys.executable, str(SCRIPTS / "realrec.py"), *args], capture_output=True, text=True, encoding="utf-8")


class PackageTest(unittest.TestCase):
    def test_versions_agree(self):
        version = realrec("--version").stdout.strip()
        plugin = json.loads((ROOT / "plugins/real-recording/.claude-plugin/plugin.json").read_text(encoding="utf-8"))
        npm = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))
        self.assertEqual((plugin["version"], npm["version"]), (version, version))
        for lang in "en", "zh-cn":
            log = (ROOT / f"docs/{lang}/CHANGELOG.md").read_text(encoding="utf-8")
            self.assertIn(f"## {version}", log)

    def test_planner_is_the_pinned_one(self):
        data = (SCRIPTS / "humantype.mjs").read_bytes().replace(b"\r\n", b"\n")
        self.assertEqual(hashlib.sha256(data).hexdigest(), HUMANTYPE)

    def test_commands(self):
        self.assertIn("realrec flow.py --out out", realrec().stdout)
        self.assertIn("--prune", realrec("doctor", "--help").stdout)
        with self.subTest("a missing flow is named"):
            r = realrec("nowhere.py", "--out", "out")
            self.assertEqual(r.returncode, 2)
            self.assertIn("no flow file", r.stdout)
        with self.subTest("a path in any language comes out as UTF-8"):
            self.assertIn("\u5f55\u5c4f \u00e9.py", realrec("\u5f55\u5c4f \u00e9.py", "--out", "out").stdout)

    @unittest.skipUnless(shutil.which("node"), "needs Node.js")
    def test_npm_command(self):
        def run(python):
            return subprocess.run(["node", str(ROOT / "npm/realrec.mjs"), "nowhere.py", "--out", "out"], capture_output=True, text=True,
                                  encoding="utf-8", env={**os.environ, "REALREC_PYTHON": python})
        r = run(sys.executable)
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn("no flow file", r.stdout)
        self.assertEqual(run("no-such-python").returncode, 4)

    def test_nothing_recorded_is_in_the_repository(self):
        """What `learn` writes, wherever it lies, is ignored and not tracked."""
        def git(*args):
            return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True, encoding="utf-8")
        if git("rev-parse").returncode:
            self.skipTest("not a clone")
        names = ["my-data/learn/anything.txt", *(f"somewhere/{n}" for n in (
            "seg-20260101T000000Z-a60-c9.csv.gz", "seg-20260101T000000Z.part", "keys-20260101T000000Z-n500.json", "strokes.json.gz",
            "profile.json", "profile-000001.json", "devices.json"))]
        self.assertEqual(git("check-ignore", *names).stdout.split(), names)
        self.assertEqual(git("ls-files", "-ci", "--exclude-standard").stdout, "", "an ignored file was added by force")

    def test_skill_stays_short(self):
        text = (SCRIPTS.parent / "SKILL.md").read_text(encoding="utf-8")
        self.assertLess(len(text.split()), 500)
        self.assertIn("scripted recording", text)

    def test_links_lead_somewhere(self):
        for page in [p for p in ROOT.rglob("*.md") if not {"node_modules", ".git", "out"} & set(p.relative_to(ROOT).parts)]:
            text = re.sub(r"```.*?```", "", page.read_text(encoding="utf-8"), flags=re.S)
            for link in re.findall(r"\]\(([^)\s]+)\)|(?:src|href)=\"([^\"]+)\"", text):
                link = link[0] or link[1]
                if "://" in link or link.startswith("#"):
                    continue
                with self.subTest(page=page.relative_to(ROOT).as_posix(), link=link):
                    self.assertTrue((page.parent / link.split("#")[0]).exists())


if __name__ == "__main__":
    unittest.main()
