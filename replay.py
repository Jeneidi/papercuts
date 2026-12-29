"""Run your own logged read-only commands again, with and without the guard, and count what changes.
Nothing can be written, sent or signalled, and only the reading tools below may start. Prints counts, never text.

python3 replay.py private/calls.jsonl [how many] [result file]"""
import json
import random
import re
import subprocess
import sys
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from causes import cause
from shell import GUARD, HARNESS  # puts guard/ on the path
from guard import QUOTED, qualifier  # noqa: I001

TOOLS = "ls cat head tail grep egrep fgrep sed awk find wc sort uniq cut tr basename dirname stat file du md5 shasum diff comm paste nl rev seq jq column expr tac cmp strings date test echo printf".split()
WORDS = set(TOOLS) | set("cd pwd true false [ [[ ]] for in do done if then else elif fi while read case esac : local export set unset typeset break continue".split())
PATHS = [str(p) for t in TOOLS for d in ("/bin", "/usr/bin") if (p := Path(d, t)).exists()]
PROFILE = f"""(version 1)(allow default)(deny network*)(deny mach-lookup)(deny signal)(deny file-write*)
(allow file-write* (literal "/dev/null") (subpath (param "TEMP")))
(deny process-exec*)(allow process-exec* {" ".join(f'(literal "{p}")' for p in [*PATHS, "/bin/zsh", "/bin/bash"])})"""
# plain zsh runs first and last, so a file that changes meanwhile is not blamed on the guard
SHELLS = {"zsh": HARNESS, "guard": f"export PAPERCUTS_BIN='{GUARD}/bin'; source '{GUARD}/guard.zsh'; " + HARNESS, "bash": "", "zsh again": HARNESS}


def reads_only(command: str) -> bool:
    """A quick filter, so few commands reach the sandbox in vain. The sandbox is what makes it safe."""
    text = QUOTED.sub(lambda q: "\n" if q[0].startswith("#") else "_", command)
    if "<<" in command or re.search(r"(?<!&)&(?![&>\d])|\d?>>?(?!\s*/dev/null|&\d)", re.sub(r"2>&1|&>\s*/dev/null", "", text)):
        return False
    starts = re.split(r"&&|\|\|?|[;\n({]|\$\(|\b(?:do|then|else|if|while|elif)\b", text)
    words = [w[0] for s in starts if (w := re.sub(r"^(?:\s*\w+=\S*)+", "", s).split())]
    return bool(words) and all(w in WORDS or w in ")}!" or w.startswith((")", "}")) for w in words)


def once(command: str, cwd: str, shell: str, temp: str) -> tuple[str, int] | None:
    if shell == "guard" and qualifier(command):
        return "told", 126
    start = ["/bin/bash", "--norc"] if shell == "bash" else ["/bin/zsh", "-f"]
    env = {"PATH": "/usr/bin:/bin", "HOME": str(Path.home()), "TMPDIR": temp, "TMPPREFIX": temp + "/zsh", "LANG": "en_US.UTF-8"}
    try:
        p = subprocess.run(["/usr/bin/sandbox-exec", "-D", f"TEMP={temp}", "-p", PROFILE, *start, "-c", "ulimit -t 20; " + SHELLS[shell] + 'eval "$1"', "zsh", command],
                           cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=20)
    except subprocess.TimeoutExpired:
        return None
    return p.stdout.decode(errors="replace"), p.returncode


def compare(r: dict) -> dict:
    with tempfile.TemporaryDirectory(dir="/private/tmp") as d:
        out = {}
        for s in SHELLS:
            out[s] = once(r["command"], r["cwd"], s, str(Path(d).resolve()))
            if out[s] is None or re.search("operation not permitted", out[s][0], re.I):
                return {"skip": "slow" if out[s] is None else "not read-only"}
    if out["zsh"] != out["zsh again"]:
        return {"skip": "changes by itself"}
    before = out["zsh"][0]
    found = cause(before)
    hidden = False
    if not found and "/dev/null" in r["command"]:  # the command threw its own error text away: look again with it kept
        with tempfile.TemporaryDirectory(dir="/private/tmp") as d:
            again = once(re.sub(r"(?:2|&)>\s*/dev/null", "", r["command"]), r["cwd"], "zsh", str(Path(d).resolve()))
        hidden = bool(again and cause(again[0]))
    noise = re.compile(r"^\(eval\)|No such file or directory|: not found|syntax error")
    real = lambda text: {x for x in text.splitlines() if x.strip() and not noise.search(x)}
    res = {"session": r["session"], "mistake": bool(found or hidden), "hidden": hidden, "silent": out["zsh"][1] == 0}
    for s in ("bash", "guard"):
        text = out[s][0]
        res[s] = {"same": out[s] == out["zsh"], "mistake": bool(cause(text)) or (s == "bash" and "syntax error" in text), "told": text == "told",
                  "lost": bool(real(before) - real(text)), "found": bool(real(text) - real(before))}
    return res


def share_and_interval(sessions: list[list[tuple[bool, bool]]]) -> dict:
    """Mistakes per 100 commands, guard minus plain. The 95% interval draws whole sessions."""
    rng = random.Random(7)
    sums = [(sum(b - a for a, b in s), len(s)) for s in sessions]
    rate = lambda x: 100 * sum(a for a, _ in x) / sum(n for _, n in x)
    draws = sorted(rate(rng.choices(sums, k=len(sums))) for _ in range(10_000))
    return {"points": round(rate(sums), 1), "interval": [round(draws[249], 1), round(draws[9749], 1)]}


def main(calls: str, limit: str = "3000", out: str = "") -> None:
    rows = [r for r in map(json.loads, open(calls)) if r.get("cwd") and Path(r["cwd"]).is_dir() and reads_only(r["command"])]
    total = len(rows)
    rows = random.Random(7).sample(rows, min(int(limit), total))
    with ThreadPoolExecutor(3) as pool:
        got = list(pool.map(compare, rows))
    skipped = Counter(g["skip"] for g in got if "skip" in g)
    got = [g for g in got if "skip" not in g]
    res = {"read_only_commands": total, "tried": len(rows), "left_out": dict(skipped), "compared": len(got), "sessions": len({g["session"] for g in got})}
    bad, good = [g for g in got if g["mistake"]], [g for g in got if not g["mistake"]]
    res["mistakes_in_plain_zsh"] = {"commands": len(bad), "exit_code_says_success": sum(g["silent"] for g in bad), "error_text_thrown_away_too": sum(g["hidden"] for g in bad)}
    res["normal_commands"] = len(good)
    for s in ("bash", "guard"):
        res[s] = {"mistakes_left": sum(g[s]["mistake"] for g in bad), "told_before_running": sum(g[s]["told"] for g in bad),
                  "mistakes_where_more_was_found": sum(g[s]["found"] for g in bad), "mistakes_where_a_line_was_lost": sum(g[s]["lost"] for g in bad),
                  "normal_commands_changed": sum(not g[s]["same"] for g in good), "normal_commands_that_lost_a_line": sum(g[s]["lost"] for g in good), "normal_commands_with_a_new_mistake": sum(g[s]["mistake"] for g in good)}
    per = {}
    for g in got:
        per.setdefault(g["session"], []).append((g["mistake"], g["mistake"] and (g["guard"]["mistake"] or g["guard"]["told"])))
    res["guard_minus_plain_mistakes_per_100"] = share_and_interval(list(per.values()))
    print(json.dumps(res, indent=1))
    if out:
        Path(out).write_text(json.dumps(res, indent=1) + "\n")


if __name__ == "__main__":
    main(*sys.argv[1:])
