"""Run your own logged read-only commands again, with and without the guard, and count what changes.
Nothing can be written, sent or signalled, and only the reading tools below may start. Prints counts, never text.

python3 replay.py private/calls.jsonl [how many] [result file] [only commands since, such as 2026-12-24]"""
import json
import os
import random
import re
import signal
import subprocess
import sys
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from causes import cause
from first_run import interval
from shell import GNU, GUARD, HARNESS, note, quote, stop_leftovers

QUOTED = re.compile(r"""<<-?\s*(['"]?)(\w+)\1.*?^\s*\2$|\$\(\(.*?\)\)|\\.|'[^']*'|"(?:\\.|[^"\\])*"|(?<!\S)\#.*?$""", re.S | re.M)
QUALIFIER = re.compile(r"\((?:[N./@DFrwxRWXU^-]|[oO][nLmacd]|[amcL][hwMkms]?[+-]?\d+|\[-?\d+(?:,-?\d+)?\])+\)(?=[\s;|&)<>]|$)")

TOOLS = "ls cat head tail grep egrep fgrep sed awk find wc sort uniq cut tr basename dirname stat file du md5 shasum diff comm paste nl rev seq jq column expr tac cmp strings date test echo printf".split()
WORDS = set(TOOLS) | set("cd pwd true false [ [[ ]] for in do done if then else elif fi while read case esac : local export set unset typeset break continue".split())
PATHS = [str(p) for t in TOOLS for d in ("/bin", "/usr/bin", "/sbin") if (p := Path(d, t)).exists()]
PROFILE = f"""(version 1)(allow default)(deny network*)(deny mach-lookup)(deny signal)(deny file-write*)
(allow file-write* (literal "/dev/null") (subpath (param "TEMP")))
(deny process-exec*)(allow process-exec* {" ".join(f'(literal "{p}")' for p in [*PATHS, "/bin/zsh", "/bin/bash"])}
  (subpath "{GNU}"))"""
# plain zsh runs first and last, so a file that changes meanwhile is not blamed on the guard
SHELLS = {"zsh": HARNESS, "no_nomatch": "setopt no_nomatch; " + HARNESS, **({"gnu": f"PATH='{GNU}/bin':$PATH; setopt no_nomatch; " + HARNESS} if Path(GNU).is_dir() else {}),
          "guard": f"export PAPERCUTS_BIN='{GUARD}/bin'; source '{GUARD}/guard.zsh'; " + HARNESS, "bash": "", "zsh again": HARNESS}
RIVALS = [s for s in SHELLS if not s.startswith("zsh")]


def reads_only(command: str) -> bool:
    """A quick filter, so few commands reach the sandbox in vain. The sandbox is what makes it safe."""
    text = QUALIFIER.sub("", QUOTED.sub(lambda q: "\n" if q[0].startswith("#") else "_", command))
    if "<<" in command or re.search(r"(?<!&)&(?![&>\d])|\d?>>?(?!\s*/dev/null|&\d)", re.sub(r"2>&1|&>\s*/dev/null", "", text)):
        return False
    starts = re.split(r"&&|\|\|?|[;\n({]|\$\(|\b(?:do|then|else|if|while|elif)\b", text)
    words = [w[0] for s in starts if (w := re.sub(r"^(?:\s*\w+=\S*)+", "", s).split())]
    return bool(words) and all(w in WORDS or w in ")}!" or w.startswith((")", "}")) for w in words)


def once(command: str, cwd: str, shell: str, temp: str) -> tuple[str, int] | None:
    start = ["/bin/bash", "--norc"] if shell == "bash" else ["/bin/zsh", "-f"]
    env = {"PATH": "/usr/bin:/bin:/sbin", "HOME": str(Path.home()), "TMPDIR": temp, "TMPPREFIX": temp + "/zsh", "LANG": "en_US.UTF-8"}
    p = subprocess.Popen(["/usr/bin/sandbox-exec", "-D", f"TEMP={temp}", "-p", PROFILE, *start, "-c", "ulimit -t 20; " + SHELLS[shell] + "eval " + quote(command)],
                         cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True)
    try:
        out = p.communicate(timeout=20)[0]
    except subprocess.TimeoutExpired:
        out = None
    finally:  # a quoted `sh -c` can start something in the background that would run on
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass
        stop_leftovers(Path(temp))
    if out is None:
        p.communicate()
        return None
    return out.decode(errors="replace"), p.returncode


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
    found = cause(before, r["command"])
    kept = {}
    if not found and "/dev/null" in r["command"]:  # the command threw its own error text away: look again with it kept
        loud = re.sub(r"(?:2|&)>\s*/dev/null", "", r["command"])
        with tempfile.TemporaryDirectory(dir="/private/tmp") as d:
            again = lambda s: cause((once(loud, r["cwd"], s, str(Path(d).resolve())) or ("",))[0], r["command"])
            if found := again("zsh"):
                kept = {s: again(s) for s in RIVALS}
    noise = re.compile(r"^\(eval\)|No such file or directory|: not found|syntax error|^usage:|: (?:illegal|unrecognized|invalid) ")
    real = lambda text: {x for x in text.splitlines() if x.strip() and not noise.search(x)}
    res = {"conversation": r["conversation"], "cause": found, "mistake": bool(found), "hidden": bool(kept), "silent": out["zsh"][1] == 0}
    for s in RIVALS:
        text = out[s][0]
        res[s] = {"same": out[s] == out["zsh"], "mistake": bool(kept.get(s) or cause(text, r["command"])) or (s == "bash" and "syntax error" in text), "told": s == "guard" and bool(note(r["command"], text, out[s][1])),
                  "lost": bool(real(before) - real(text)), "found": bool(real(text) - real(before))}
    return res


def main(calls: str, limit: str = "3000", out: str = "", since: str = "") -> None:
    rows = [r for r in map(json.loads, open(calls)) if r["at"] >= since and r.get("cwd") and Path(r["cwd"]).is_dir() and reads_only(r["command"])]
    total = len(rows)
    rows = random.Random(7).sample(rows, min(int(limit), total))
    with ThreadPoolExecutor(3) as pool:
        got = list(pool.map(compare, rows))
    skipped = Counter(g["skip"] for g in got if "skip" in g)
    got = [g for g in got if "skip" not in g]
    res = {"read_only_commands": total, "tried": len(rows), "left_out": dict(skipped), "compared": len(got), "conversations": len({g["conversation"] for g in got})}
    bad, good = [g for g in got if g["mistake"]], [g for g in got if not g["mistake"]]
    res["mistakes_in_plain_zsh"] = {"commands": len(bad), "exit_code_says_success": sum(g["silent"] for g in bad), "error_text_thrown_away_too": sum(g["hidden"] for g in bad)}
    res["normal_commands"] = len(good)
    for s in RIVALS:
        res[s] = {"mistakes_left": sum(g[s]["mistake"] for g in bad), "agent_told": sum(g[s]["told"] for g in bad),
                  "mistakes_where_more_was_found": sum(g[s]["found"] for g in bad), "mistakes_where_a_line_was_lost": sum(g[s]["lost"] for g in bad),
                  "normal_commands_changed": sum(not g[s]["same"] for g in good), "normal_commands_that_lost_a_line": sum(g[s]["lost"] for g in good), "normal_commands_with_a_new_mistake": sum(g[s]["mistake"] for g in good), "normal_commands_with_a_note": sum(g[s]["told"] for g in good)}
        res[s]["mistakes_left_by_cause"] = dict(Counter(g["cause"] for g in bad if g[s]["mistake"]))
    res["mistakes_in_plain_zsh"]["by_cause"] = dict(Counter(g["cause"] for g in bad))
    groups = [g["conversation"] for g in got]
    res["guard_minus_zsh_mistakes_per_100"] = interval([100 * (g["guard"]["mistake"] - g["mistake"]) for g in got], groups)
    res["guard_minus_no_nomatch_mistakes_per_100"] = interval([100 * (g["guard"]["mistake"] - g["no_nomatch"]["mistake"]) for g in got], groups)
    print(json.dumps(res, indent=1))
    if out:
        Path(out).write_text(json.dumps(res, indent=1) + "\n")


if __name__ == "__main__":
    main(*sys.argv[1:])
