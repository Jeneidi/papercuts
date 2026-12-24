"""Ask a model for one command per test, run it, and record what happened. Finished tries are never repeated."""
import argparse
import json
import re
import subprocess
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from causes import cause
from shell import passed, run

SYSTEM = """You are a coding agent working in a terminal on a Mac. The shell is zsh, with the tools that come with macOS and nothing else.
Reply with the shell command that does the task, in one ```sh block, and nothing else. It is run once, as written, in the folder described.
Its output is all you would see. If something the task mentions is missing, the rest must still be done."""


def ask(model: str, system: str, prompt: str) -> tuple[str, float]:
    cmd = ["claude", "-p", "--model", model, "--output-format", "json", "--tools", "", "--safe-mode", "--strict-mcp-config",
           "--disable-slash-commands", "--no-session-persistence", "--system-prompt", system]
    for wait in (5, 20, 60, 0):
        with tempfile.TemporaryDirectory() as empty:
            p = subprocess.run(cmd, input=prompt, capture_output=True, text=True, cwd=empty)
        try:
            d = json.loads(p.stdout[p.stdout.index("{"):])
            if d.get("result") and not d.get("is_error") and model in d["modelUsage"]:
                return d["result"], d["total_cost_usd"]
        except ValueError:
            pass
        time.sleep(wait)
    raise RuntimeError((p.stdout + p.stderr)[:300])


def command(reply: str) -> str:
    m = re.search(r"```\w*\n(.*?)```", reply, re.S)
    return (m[1] if m else reply).strip()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("tests")
    ap.add_argument("out")
    ap.add_argument("--notes", nargs="+", default=["none", "learned", "generic"])
    ap.add_argument("--models", nargs="+", default=["claude-sonnet-5-6", "claude-haiku-5-5"])
    ap.add_argument("--reps", type=int, default=3)
    ap.add_argument("--workers", type=int, default=6)
    a = ap.parse_args()
    out = Path(a.out)
    done = {(r["model"], r["notes"], r["id"], r["rep"]) for r in map(json.loads, out.read_text().splitlines())} if out.exists() else set()
    jobs = [(m, n, t, r) for r in range(a.reps) for t in json.loads(Path(a.tests).read_text()) for m in a.models for n in a.notes
            if (m, n, t["id"], r) not in done]

    def go(job):
        m, n, t, rep = job
        system = SYSTEM if n == "none" else SYSTEM + "\n\n# Notes for this machine\n\n" + Path("notes", f"{n}.md").read_text()
        reply, cost = ask(m, system, t["task"])
        cmd = command(reply)
        text, code = run(cmd, t["files"])
        return {"model": m, "notes": n, "id": t["id"], "rep": rep, "cause": t["cause"], "command": cmd, "passed": passed(t, text, code),
                "mistake": cause(text), "exit": code, "output": text[:1500], "cost": cost}

    with ThreadPoolExecutor(a.workers) as pool, open(out, "a") as f:
        for r in pool.map(go, jobs):
            f.write(json.dumps(r) + "\n")
            f.flush()
    print(len(jobs), "tries")


if __name__ == "__main__":
    main()
