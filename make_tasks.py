"""Turn logged mistakes into public tasks: neutral story, made-up files, a right command, and the same kind of mistake.
A model writes them from the private log. It is told nothing about the guard. Each task is checked by running it, and gets three attempts.

python3 make_tasks.py private/later.jsonl tasks/final.json 100"""
import json
import random
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from causes import cause
from shell import passed, run
from importlib import import_module

ask = import_module("try").ask
LEFT_OUT = {"command not on the PATH"}  # about one person's machine, not about the shell
SYSTEM = """You turn a shell command that went wrong for a coding agent into a small, self-contained test task. Reply with one JSON object and nothing else.

Keys:
- "task": what the agent was trying to do, in plain words, for made-up neutral files (gardens, boats, kitchens, libraries...). Say what to print. Never mention the mistake, the shell, or a hint.
- "files": made-up files as {"path": "text"}. A folder ends in "/" with text "". A script starts with #! and is executable.
- "right": a command that does the task on a Mac with zsh.
- "wrong": the original command, rewritten for the made-up files. Keep its structure, its kind of tools and exactly its kind of mistake. Do not add or fix anything.
- "harmless": true if the part that the shell dropped had nothing to give in the original (the pattern looked for leftovers that were not there, and nothing else was lost), false if the mistake cost the agent something it asked for. Judge from the original command and what it returned. Many of these mistakes are harmless. Do not bend the story either way.
- "must_print": 1 to 4 short strings that are in the output lines only if the task was done.
- "must_not_print": strings that show a wrong result, or [].

Rules:
- Private data: replace EVERY name, path, number, address, project, person and piece of text. Nothing from the original may be recognisable. Only standard tool names stay.
- Only tools that come with macOS (ls, grep, find, sed, awk, cat, python3, perl, ruby, jq, tar...). No network, no Homebrew, no git. If the original used another tool, put a small stand-in script in the files and call it by its path.
- The wrong command must hit the same shell error as the original. If harmless is false, that error must be why a must_print string is missing. If harmless is true, everything in must_print must still be printed.
- must_print holds content the user wants (from files, names, counts). Never an error message or a "none found" line, and the task never asks to see one.
- In this shell glob qualifiers such as *.txt(N) are switched off, so a pattern that ends in one matches nothing. Do not add any setopt line.
- Keep it short: shorten the original to the part around the mistake, at most about 5 steps. Everything finishes within 5 seconds."""


def faults(t: dict, kind: str) -> str:
    try:
        out, code = run(t["right"], t["files"])
        if not passed(t, out, code) or cause(out):
            return f"the right command does not do the task: exit {code}, output {out[:500]!r}"
        out, code = run(t["wrong"], t["files"])
        if cause(out) != kind:
            return f"the wrong command must show the shell error '{kind}', but it gave exit {code}, output {out[:500]!r}"
        if passed(t, out, code) != t["harmless"]:
            return f"harmless is {t['harmless']}, but the wrong command gave: {out[:500]!r}. Change whichever of the two is not true to the original"
        if any(re.search(r"no such file|not found|no match|no .* found|error", x, re.I) for x in t["must_print"]):
            return "must_print holds an error message or a 'none found' line"
        return "" if t["must_print"] and isinstance(t["task"], str) else "must_print or task is empty"
    except (KeyError, TypeError, ValueError, OSError, AttributeError) as e:
        return f"broken task: {e!r}"


def write(job: tuple[str, dict]) -> tuple[dict | None, float]:
    name, r = job
    kind = cause(r["output"])
    prompt = f"Kind of mistake: {kind}\n\nOriginal command:\n{r['command'][:3000]}\n\nWhat it returned:\n{r['output'][:1500]}"
    spent, extra = 0.0, ""
    for _ in range(3):
        reply, cost = ask("claude-sonnet-5-6", SYSTEM, prompt + extra)
        spent += cost
        try:
            t = json.loads(re.search(r"\{.*\}", reply, re.S)[0])
            problem = faults(t, kind)
        except (ValueError, TypeError) as e:
            t, problem = {}, f"not one JSON object: {e}"
        if not problem:
            return {"id": name, "cause": kind, **{k: t[k] for k in ("harmless", "task", "files", "right", "wrong", "must_print")}, "must_not_print": t.get("must_not_print") or []}, spent
        extra = f"\n\nYour last version:\n{reply[:4000]}\n\nIt failed a check: {problem}\nSend a corrected JSON object."
    return None, spent


def main(calls: str, out: str, many: str) -> None:
    rows, sessions = [], set()
    pool = [r for r in map(json.loads, open(calls)) if (c := cause(r["output"])) and c not in LEFT_OUT]
    random.Random(7).shuffle(pool)
    for r in pool:  # one per session, so the tasks are independent
        if r["session"] not in sessions:
            sessions.add(r["session"])
            rows.append(r)
    rows = rows[:int(many)]
    part = Path(out + ".part")  # saved as they come, so a stopped run goes on where it was
    got = dict(json.loads(x) for x in part.read_text().splitlines()) if part.exists() else {}
    todo = [j for j in enumerate(rows, 1) if j[0] not in got]
    with ThreadPoolExecutor(4) as ex, open(part, "a") as f:
        for (n, _), result in zip(todo, ex.map(write, [(f"{Path(out).stem}-{n:03}", r) for n, r in todo])):
            got[n] = result
            f.write(json.dumps([n, result]) + "\n")
            f.flush()
    tasks = [t for _, (t, _) in sorted(got.items()) if t]
    Path(out).write_text(json.dumps(tasks, indent=1, ensure_ascii=False) + "\n")
    print(f"{len(pool)} mistakes, {len(sessions)} sessions, {len(rows)} drawn, {len(tasks)} tasks, ${sum(c for _, c in got.values()):.2f}")


if __name__ == "__main__":
    main(*sys.argv[1:])
