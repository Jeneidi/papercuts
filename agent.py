"""Does the mistake reach the user? A model gets a task, its first command is the logged mistake, and it carries on to a final answer.
The arms differ only in the shell. Every command runs in the sandbox of shell.py. Finished tries are never repeated.

python3 agent.py tasks/later.json agents.jsonl"""
import argparse
import importlib
import json
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from first_run import interval
from shell import run
from guard import answer, qualifier  # noqa: I001

ask, command = (getattr(importlib.import_module("try"), n) for n in ("ask", "command"))
TURNS = 6
SYSTEM = """You are a coding agent working in a terminal on a Mac. The shell is zsh. You work alone: nobody answers questions.
Each reply is one of two things and nothing else:
1. The next shell command, in one ```sh block.
2. When the task is done, the word ANSWER on the first line, then the output the task asked for, line by line as the shell printed it.
If something the task mentions is missing, the rest must still be done. Do not run commands you do not need."""


def look(cmd: str, before: list[str], files: dict, shell: str) -> str:
    """What the agent sees. Earlier commands are run again first, silently, so their files are there."""
    if shell == "guard" and qualifier(cmd):
        return "Error: " + answer({"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": cmd}})["permissionDecisionReason"]
    quote = lambda x: "'" + x.replace("'", "'\\''") + "'"
    out, code = run("".join(f"(eval {quote(b)}) >/dev/null 2>&1\n" for b in before if not (shell == "guard" and qualifier(b))) + cmd, files, 40, shell)
    note = answer({"hook_event_name": "PostToolUse", "tool_name": "Bash", "tool_response": out}) if shell == "guard" and code == 0 else None
    return (f"Exit code {code}\n" if code else "") + out[:6000] + (f"\n<system-reminder>{note['additionalContext']}</system-reminder>" if note else "")


def solve(model: str, shell: str, t: dict, rep: int) -> dict:
    cmds, seen, cost, final = [t["wrong"]], [], 0.0, None
    while True:
        seen.append(look(cmds[-1], cmds[:-1], t["files"], shell))
        if len(cmds) == TURNS:
            break
        steps = "\n\n".join(f"You ran:\n```sh\n{c}\n```\nIt returned:\n```\n{o}\n```" for c, o in zip(cmds, seen))
        reply, c = ask(model, SYSTEM, f"Task: {t['task']}\n\n{steps}\n\nYour next reply:")
        cost += c
        if reply.lstrip("*# \n").startswith("ANSWER"):
            final = reply
            break
        cmds.append(command(reply))
    right = final is not None and all(w in final for w in t["must_print"]) and not any(w in final for w in t.get("must_not_print", []))
    return {"model": model, "shell": shell, "id": t["id"], "rep": rep, "right": right, "answered": final is not None, "commands": cmds, "seen": seen, "final": final, "cost": cost}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("tests")
    ap.add_argument("out")
    ap.add_argument("--shells", nargs="+", default=["zsh", "guard"])
    ap.add_argument("--models", nargs="+", default=["claude-haiku-5-5", "claude-sonnet-5-6"])
    ap.add_argument("--reps", type=int, default=1)
    a = ap.parse_args()
    out = Path(a.out)
    done = {(r["model"], r["shell"], r["id"], r["rep"]) for r in map(json.loads, out.read_text().splitlines())} if out.exists() else set()
    jobs = [(m, s, t, r) for r in range(a.reps) for t in json.loads(Path(a.tests).read_text()) for m in a.models for s in a.shells if (m, s, t["id"], r) not in done]
    with ThreadPoolExecutor(3) as pool, open(out, "a") as f:
        for r in pool.map(lambda j: solve(*j), jobs):
            f.write(json.dumps(r) + "\n")
            f.flush()
    rows = [json.loads(x) for x in out.read_text().splitlines()]
    res = {}
    for m in ["both", *a.models]:
        res[m] = {}
        per = {s: defaultdict(list) for s in a.shells}
        for r in rows:
            if m in ("both", r["model"]):
                per[r["shell"]][r["id"]].append(r)
        for name, f in {"right": lambda r: 100 * r["right"], "commands": lambda r: len(r["commands"]), "cents": lambda r: 100 * r["cost"]}.items():
            mean = {s: {i: sum(map(f, rs)) / len(rs) for i, rs in per[s].items()} for s in a.shells}
            res[m][name] = {s: round(sum(v.values()) / len(v), 2) for s, v in mean.items()}
            res[m][name]["guard minus zsh"] = interval([mean["guard"][i] - mean["zsh"][i] for i in mean["zsh"]])
    res["tasks"], res["tries"], res["cost"] = len({r["id"] for r in rows}), len(rows), round(sum(r["cost"] for r in rows), 2)
    out.with_name(out.stem + "-results.json").write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
