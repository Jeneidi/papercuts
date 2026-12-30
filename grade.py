"""Run every saved command in the sandbox and score the arms. Writes grades.jsonl and results.json."""
import json
import random
import sys
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from causes import cause
from shell import passed, run

ARMS = ["none", "learned", "generic"]


def grade(job) -> dict:
    r, t = job
    runs = [run(r["command"], t["files"], shell="old") for _ in range(3)]  # tasks with a 4 second limit depend on how busy the machine is
    ok = [passed(t, *x) for x in runs]
    out, code = runs[ok.index(sum(ok) > 1)]  # the majority decides
    return {**r, "cause": t["cause"], "passed": sum(ok) > 1, "runs_passed": sum(ok), "mistake": cause(out, r["command"]), "exit": code, "output": out[:1000]}


def interval(diffs: list[float]) -> list[float]:
    rng = random.Random(7)
    s = sorted(sum(rng.choices(diffs, k=len(diffs))) / len(diffs) for _ in range(10_000))
    return [round(100 * s[249], 1), round(100 * s[9749], 1)]


def summary(rows: list[dict]) -> dict:
    by = {a: [r for r in rows if r["notes"] == a] for a in ARMS}
    share = lambda rs, f: round(100 * sum(map(f, rs)) / len(rs), 1)
    out = {a: {"tries": len(rs), "passed": share(rs, lambda r: r["passed"]), "shell_mistake": share(rs, lambda r: bool(r["mistake"])),
               "mistake_but_success_code": share(rs, lambda r: bool(r["mistake"]) and r["exit"] == 0)} for a, rs in by.items()}
    rate = {a: defaultdict(list) for a in ARMS}
    for r in rows:
        rate[r["notes"]][r["id"]].append(r["passed"])
    mean = lambda x: sum(x) / len(x)
    for a, b in (("learned", "generic"), ("learned", "none"), ("generic", "none")):
        d = [mean(rate[a][i]) - mean(rate[b][i]) for i in rate[a]]
        out[f"{a} minus {b}"] = {"points": round(100 * mean(d), 1), "interval": interval(d)}
    return out


def main(tests: str, tries: str) -> None:
    key = {t["id"]: t for t in json.loads(Path(tests).read_text())}
    rows = [json.loads(line) for line in Path(tries).read_text().splitlines()]
    with ThreadPoolExecutor(2) as pool:
        rows = list(pool.map(grade, [(r, key[r["id"]]) for r in rows]))
    Path("grades.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    res = {"all": summary(rows), "by_model": {m: summary([r for r in rows if r["model"] == m]) for m in sorted({r["model"] for r in rows})},
           "by_cause": {c: summary([r for r in rows if r["cause"] == c]) for c in sorted({r["cause"] for r in rows})}, "cost": round(sum(r["cost"] for r in rows), 2)}
    Path("results.json").write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps(res["all"], indent=1))


if __name__ == "__main__":
    main(*sys.argv[1:3])
