"""Run each logged mistake once in every shell. Does the command do its job the first time? Writes first-run.jsonl and first-run-results.json.

python3 first_run.py tasks/final.json"""
import json
import random
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from causes import cause
from shell import note, passed, run

SHELLS = ["zsh", "no_nomatch", "timeout_only", "bash", "guard"]


def interval(diffs: list[float]) -> dict:
    """The mean and its 95% interval, drawing whole tasks 10,000 times."""
    rng = random.Random(7)
    s = sorted(sum(rng.choices(diffs, k=len(diffs))) / len(diffs) for _ in range(10_000))
    return {"mean": round(sum(diffs) / len(diffs), 2), "interval": [round(s[249], 2), round(s[9749], 2)]}


def one(job: tuple[dict, str, str]) -> dict:
    t, shell, which = job
    runs = [run(t[which], t["files"], shell=shell) for _ in range(3)]  # a busy Mac can make one run late, so two of three decide
    ok = [passed(t, *x) for x in runs]
    out, code = runs[ok.index(sum(ok) > 1)]
    return {"id": t["id"], "cause": t["cause"], "command": which, "shell": shell, "passed": sum(ok) > 1, "exit": code, "mistake": cause(out), "told": shell == "guard" and bool(note(t[which], out, code)), "output": out[:1000]}


def main(tests: str) -> None:
    tasks = json.loads(Path(tests).read_text())
    with ThreadPoolExecutor(3) as pool:
        rows = list(pool.map(one, [(t, s, w) for t in tasks for w in ("wrong", "right") for s in SHELLS]))
    Path("first-run.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
    get = {(r["command"], r["shell"], r["id"]): r for r in rows}
    ids = [t["id"] for t in tasks]
    res = {"tasks": len(tasks), "harmless": sum(t["harmless"] for t in tasks)}
    for s in SHELLS:
        mine = [get["wrong", s, i] for i in ids]
        res[s] = {"did_the_job_first_time": sum(r["passed"] for r in mine), "failed_with_exit_code_0": sum(not r["passed"] and r["exit"] == 0 for r in mine),
                  "and_no_note_from_the_guard": sum(not r["passed"] and r["exit"] == 0 and not r["told"] for r in mine),
                  "good_commands_still_right": sum(get["right", s, i]["passed"] for i in ids),
                  "by_cause": {c: f"{sum(r['passed'] for r in mine if r['cause'] == c)}/{sum(r['cause'] == c for r in mine)}" for c in sorted({t["cause"] for t in tasks})}}
    for s in SHELLS[:-1]:
        res[f"guard minus {s}, points"] = interval([100 * (get["wrong", "guard", i]["passed"] - get["wrong", s, i]["passed"]) for i in ids])
    Path("first-run-results.json").write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main(sys.argv[1])
