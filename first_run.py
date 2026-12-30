"""Run each logged mistake once in every shell. Does the command do its job the first time? Writes first-run-<name of the tests>.jsonl and ...-results.json.

python3 first_run.py tasks/work.json          runs everything
python3 first_run.py tasks/work.json score    counts the saved runs again"""
import json
import random
import re
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from causes import PATH, cause
from shell import GNU, note, passed, public, run

SHELLS = ["zsh", "bash", "no_nomatch", *(["gnu"] if Path(GNU).is_dir() or "score" in sys.argv else []), "guard"]  # GNU_TOOLS=<folder> adds the rival with the Linux tools


def interval(diffs: list[float], groups: list[str]) -> dict:
    """The mean and its 95% interval, drawing whole conversations 10,000 times: mistakes of one conversation are not independent."""
    rng, per = random.Random(7), {}
    for d, g in zip(diffs, groups, strict=True):
        n, total = per.get(g, (0, 0))
        per[g] = n + 1, total + d
    size, total = map(list, zip(*per.values()))
    s = sorted(sum(map(total.__getitem__, i)) / sum(map(size.__getitem__, i)) for i in (rng.choices(range(len(per)), k=len(per)) for _ in range(10_000)))
    return {"mean": round(sum(diffs) / len(diffs), 2), "interval": [round(s[249], 2), round(s[9749], 2)]}


SAYS_SO = re.compile(r"^\(eval\)|^\S*?\w+: .*(?:no such file|not found|illegal|invalid|unrecognized|error)", re.I | re.M)  # any error text at all, looked for the same way in every shell


def one(job: tuple[dict, str, str]) -> dict:
    t, shell, which = job
    runs = [run(t[which], t["files"], shell=shell) for _ in range(3)]  # a busy Mac can make one run late, so two of three decide
    ok = [passed(t, *x) for x in runs]
    out, code = runs[ok.index(sum(ok) > 1)]
    return {"id": t["id"], "cause": t["cause"], "command": which, "shell": shell, "passed": sum(ok) > 1, "exit": code, "mistake": cause(out, t[which]), "error_text": bool(SAYS_SO.search(out)), "note": shell == "guard" and bool(note(t[which], out, code)), "output": public(out)[:1000]}


def main(tests: str, again: str = "run") -> None:
    tasks, saved = json.loads(Path(tests).read_text()), f"first-run-{Path(tests).stem}.jsonl"
    if again == "score":  # count the saved runs again without running anything
        return score(tests, tasks, [json.loads(x) for x in Path(saved).read_text().splitlines()])
    with ThreadPoolExecutor(3) as pool:
        rows = list(pool.map(one, [(t, s, w) for t in tasks for w in ("wrong", "right") for s in SHELLS]))
    Path(saved).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
    score(tests, tasks, rows)


def score(tests: str, tasks: list[dict], rows: list[dict]) -> None:
    get = {(r["command"], r["shell"], r["id"]): r for r in rows}
    parts = {"all": tasks, "a tool missing from the PATH left out": [t for t in tasks if t["cause"] != PATH], "the real mistake did harm": [t for t in tasks if not t["harmless"]],
             "after December 24 only": [t for t in tasks if t["after_december_24"]], "normal work, without the benchmark jobs": [t for t in tasks if not t.get("benchmark_job")], "conversations that gave nothing to an earlier set": [t for t in tasks if t.get("fresh")], **{f"from {a}": [t for t in tasks if t.get("agent") == a] for a in ("Claude Code", "Codex")}}
    res = {name: summary(part, get) for name, part in parts.items() if part}
    if (often := Path(tests).with_name(Path(tests).stem + "-causes.json")).exists():
        # missing tools and timeout are about my own tool folders and an old macOS. Without them: what is left for someone else on a new Mac
        parts["without missing tools and timeout"] = [t for t in tasks if t["cause"] not in (PATH, "timeout is not on a Mac")]
        # each kind of mistake counts as often as it was in all logs, or in the logs of normal work only
        res["weighted"] = {logs: {name: weighted(parts[name], lambda s, i: 100 * get["wrong", s, i]["passed"], counts, SHELLS)
                                  for name in ("all", "without missing tools and timeout", "after December 24 only", "normal work, without the benchmark jobs")} for logs, counts in json.loads(often.read_text()).items()}
    Path(f"first-run-{Path(tests).stem}-results.json").write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps(res["all"], indent=1))


def weighted(tasks: list[dict], value, often: dict[str, int], shells: list[str]) -> dict:
    """The mean of value(shell, task id) per cause, put together in the proportions of all mistakes in the logs. The interval draws whole conversations."""
    groups = {}  # per conversation and cause: how many tasks, and the sum of the values of each shell
    for t in tasks:
        row = groups.setdefault(t["conversation"], {}).setdefault(t["cause"], [0] * (1 + len(shells)))
        for i, v in enumerate([1, *(value(s, t["id"]) for s in shells)]):
            row[i] += v

    def shares(drawn: list[dict]) -> dict:
        total = {}
        for g in drawn:
            for c, row in g.items():
                total[c] = [a + b for a, b in zip(total[c], row)] if c in total else row
        whole = sum(often[c] for c in total)
        return {s: sum(often[c] * row[i] / row[0] for c, row in total.items()) / whole for i, s in enumerate(shells, 1)}

    rng, real = random.Random(7), shares(groups.values())
    draws = [shares(rng.choices(list(groups.values()), k=len(groups))) for _ in range(10_000)]
    res = {s: round(v, 2) for s, v in real.items()}
    for s in shells[:-1]:
        d = sorted(x["guard"] - x[s] for x in draws)
        res[f"guard minus {s}"] = {"mean": round(real["guard"] - real[s], 2), "interval": [round(d[249], 2), round(d[9749], 2)]}
    return res


def summary(tasks: list[dict], get: dict) -> dict:
    groups = [t.get("conversation", t["id"]) for t in tasks]
    res = {"tasks": len(tasks), "conversations": len(set(groups)), "harmless": sum(t["harmless"] for t in tasks)}
    for s in SHELLS:
        mine = [get["wrong", s, t["id"]] for t in tasks]
        quiet = [r for r in mine if not r["passed"] and r["exit"] == 0]
        res[s] = {"did_the_job_first_time": sum(r["passed"] for r in mine), "failed_with_exit_code_0": len(quiet), "and_no_error_text_or_note_either": sum(not r["error_text"] and not r["note"] for r in quiet),
                  "good_commands_still_right": sum(get["right", s, t["id"]]["passed"] for t in tasks),
                  "by_cause": {c: f"{sum(r['passed'] for r in mine if r['cause'] == c)}/{sum(r['cause'] == c for r in mine)}" for c in sorted({t["cause"] for t in tasks})}}
    for s in SHELLS[:-1]:
        res[f"guard minus {s}, points"] = interval([100 * (get["wrong", "guard", t["id"]]["passed"] - get["wrong", s, t["id"]]["passed"]) for t in tasks], groups)
    return res


if __name__ == "__main__":
    main(*sys.argv[1:])
