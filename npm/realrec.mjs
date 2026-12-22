#!/usr/bin/env node
// Starts realrec.py with the first Python 3.10+ found. REALREC_PYTHON names another one.
import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";

const script = fileURLToPath(new URL("../plugins/real-recording/skills/real-recording/scripts/realrec.py", import.meta.url));
const named = process.env.REALREC_PYTHON;
const found = (named ? [[named]] : [["python3"], ["python"], ["py", "-3"]]).find(
  ([cmd, ...args]) => spawnSync(cmd, [...args, "-c", "import sys; sys.exit(sys.version_info < (3, 10))"], { stdio: "ignore", windowsHide: true }).status === 0,
);
if (!found) {
  console.error(named ? `REALREC_PYTHON=${named} is not Python 3.10 or later` : "realrec needs Python 3.10 or later: https://www.python.org/downloads/");
  process.exit(4);
}
const [cmd, ...args] = found;
process.on("SIGINT", () => {}); // Ctrl+C reaches Python too, which cleans up and ends
process.exit(spawnSync(cmd, [...args, script, ...process.argv.slice(2)], { stdio: "inherit" }).status ?? 1);
