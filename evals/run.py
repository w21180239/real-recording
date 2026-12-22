"""Run a scenario with a fresh headless agent, then measure and check it.

  python run.py --label LABEL --root FOLDER [--scenario stock] [--runs 2]
  python run.py --root FOLDER --table LABEL [LABEL ...]      one line per run and per label, from the saved result.json files

The agent gets a copy of the sample app and the skill folder of this working tree, nothing of the
user's own settings. Each run spends model usage and needs the claude CLI and Docker. Tokens come from the transcript, one count per API message.
Weighted total, in input-token equivalents: input 1, cache write 1.25 (5 min) or 2 (1 h), cache read 0.1, output 5.
wall: start of the agent until the last delivered clip was written. overhead: time inside the agent's commands
that record or look at video, minus the length of the delivered clips.
"""
import argparse
import json
import os
import shutil
import statistics
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL = HERE.parent / "plugins/real-recording/skills/real-recording"
CLIPS = {"stock": ["clip.mp4"], "cart": ["before.mp4", "after.mp4"], "labels": ["clip.mp4"]}
MACHINE = ("realrec", "ffmpeg", "ffprobe", "docker")
# The real desktop belongs to the person at the PC: refuse the Windows recorder.
GUARD = r"""import json, re, sys
cmd = json.load(sys.stdin).get("tool_input", {}).get("command", "")
if re.search(r"python.*(?<!\w)record\.py", cmd) or "--real-desktop" in cmd:
    if not re.search(r"--help|\bcat\b|\bsed\b|\bgrep\b|\bhead\b", cmd):
        print("blocked: this would take over the screen and mouse of the person at this PC", file=sys.stderr)
        sys.exit(2)
"""


def run(scenario, where, args):
    shutil.rmtree(where, ignore_errors=True)
    (where / "out").mkdir(parents=True)
    shutil.copytree(HERE / "apps" / scenario, where / "app")
    shutil.copytree(SKILL, where / ".claude/skills/real-recording", ignore=shutil.ignore_patterns("__pycache__"))
    (where / ".claude/guard.py").write_text(GUARD, encoding="utf-8")
    guard = {"type": "command", "command": f'"{Path(sys.executable).as_posix()}" "{(where / ".claude/guard.py").as_posix()}"'}
    (where / ".claude/settings.json").write_text(json.dumps({"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [guard]}]}}))
    env = {k: v for k, v in os.environ.items() if not k.startswith("CLAUDE") or k == "CLAUDE_CONFIG_DIR"}
    env["PATH"] = str(Path(sys.executable).parent) + os.pathsep + env["PATH"]  # a Python with the needed packages
    cmd = ["claude", "-p", "--model", args.model, "--effort", args.effort, "--output-format", "stream-json", "--verbose",
           "--setting-sources", "project", "--strict-mcp-config", "--tools", "Bash,Read,Write,Edit,Skill",
           "--allowedTools", "Bash,Read,Write,Edit,Skill", "--permission-mode", "acceptEdits"]
    t0 = time.time()
    with open(where / "events.jsonl", "w", encoding="utf-8") as log:
        p = subprocess.Popen(cmd, cwd=where, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             text=True, encoding="utf-8", errors="replace")
        p.stdin.write((HERE / f"scenarios/{scenario}.md").read_text(encoding="utf-8"))
        p.stdin.close()
        for line in p.stdout:
            log.write(json.dumps({"t": round(time.time() - t0, 2), "line": line.rstrip()}) + "\n")
            log.flush()
        p.wait()
    (where / "started").write_text(str(t0))
    return measure(scenario, where)


def measure(scenario, where):
    t0, usage, calls, spent, total, cost = float((where / "started").read_text()), {}, {}, 0.0, 0.0, None
    names = []
    for row in map(json.loads, open(where / "events.jsonl", encoding="utf-8")):
        total = row["t"]
        try:
            e = json.loads(row["line"])
        except ValueError:
            continue
        if not isinstance(e, dict):
            continue
        if e.get("type") == "assistant":
            m = e["message"]
            usage[m["id"]] = m["usage"]
            for b in m["content"]:
                if b["type"] == "tool_use":
                    calls[b["id"]] = row["t"], str(b["input"].get("command", ""))
                    names.append(b["name"])
        elif e.get("type") == "user" and isinstance(e["message"]["content"], list):
            for b in e["message"]["content"]:
                if b.get("type") == "tool_result" and b["tool_use_id"] in calls:
                    began, command = calls[b["tool_use_id"]]
                    if any(w in command for w in MACHINE):
                        spent += row["t"] - began
        elif e.get("type") == "result":
            cost, final = e.get("total_cost_usd"), e.get("usage") or {}
    tok = {"input": 0, "write": 0, "read": 0, "output": 0}
    weighted = 0.0
    for u in usage.values():
        kinds = u.get("cache_creation") or {}
        long = kinds.get("ephemeral_1h_input_tokens", 0)
        write = u.get("cache_creation_input_tokens", 0)
        tok["input"] += u.get("input_tokens", 0)
        tok["write"] += write
        tok["read"] += u.get("cache_read_input_tokens", 0)
        weighted += u.get("input_tokens", 0) + 1.25 * (write - long) + 2 * long + 0.1 * u.get("cache_read_input_tokens", 0)
    # The stream reports a message's output count before it has ended; the closing total is the right one.
    tok["output"] = final.get("output_tokens") or sum(u.get("output_tokens", 0) for u in usage.values()) if cost is not None else 0
    weighted += 5 * tok["output"]
    check = subprocess.run([sys.executable, str(HERE / "check.py"), str(where), scenario], capture_output=True, text=True)
    try:
        verdict = json.loads(check.stdout)
    except ValueError:
        verdict = {"pass": False, "failed": ["check.py: " + check.stderr[-400:]], "clips": {}}
    made = [(where / "out" / n).stat().st_mtime - t0 for n in CLIPS[scenario] if (where / "out" / n).exists()]
    length = sum(c.get("seconds", 0) for c in verdict["clips"].values())
    got = {"scenario": scenario, "turns": len(usage), "calls": len(names), **tok, "weighted": round(weighted), "usd": cost and round(cost, 3),
           "wall": round(max(made)) if made else None, "total_s": round(total), "machine": round(spent), "clip_s": round(length, 1),
           "overhead": round(spent - length), **verdict}
    (where / "result.json").write_text(json.dumps(got, indent=1))
    return got


COLS = ("turns", "input", "write", "read", "output", "weighted", "usd", "wall", "total_s", "overhead", "clip_s")


def table(root, labels):
    print("| round | scenario | runs | pass |", " | ".join(COLS), "|\n|" + "---|" * (len(COLS) + 4))
    for label in labels:
        got = [json.loads(p.read_text()) for p in sorted((root / label).glob("*/result.json"))]
        for name in [*CLIPS, "all"]:
            rows = [g for g in got if name in (g["scenario"], "all")]
            if rows:
                mean = [statistics.mean(v) if (v := [r[c] for r in rows if r[c] is not None]) else 0 for c in COLS]
                print(f"| {label} | {name} | {len(rows)} | {sum(r['pass'] for r in rows)}/{len(rows)} |",
                      " | ".join(f"{m:.2f}" if c == "usd" else f"{m:.0f}" for c, m in zip(COLS, mean)), "|")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--label")
    ap.add_argument("--scenario", choices=CLIPS, action="append")
    ap.add_argument("--runs", type=int, default=2)
    ap.add_argument("--first", type=int, default=1, help="number of the first run")
    ap.add_argument("--model", default="claude-sonnet-5-5")
    ap.add_argument("--effort", default="medium")
    ap.add_argument("--root", type=Path, required=True, help="where the runs are kept, outside this repository")
    ap.add_argument("--measure", action="store_true", help="only measure and check again what is there")
    ap.add_argument("--table", nargs="+")
    args = ap.parse_args()
    if args.table:
        return table(args.root, args.table)
    for i in range(args.first, args.first + args.runs):
        for scenario in args.scenario or CLIPS:
            where = args.root / args.label / f"{scenario}-{i}"
            got = measure(scenario, where) if args.measure else run(scenario, where, args)
            print(json.dumps({"run": where.name, **got}), flush=True)


if __name__ == "__main__":
    main()
