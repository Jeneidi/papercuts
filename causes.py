"""Sort shell mistakes by cause. Writes counts to private/causes.json, and private/failures.jsonl for building tests.
The causes.json beside this file holds the published counts and is not touched."""
import json
import re
from collections import Counter, defaultdict

SHELL = re.compile(r"^\(eval\):(?:\d+:)? ?(.+)$", re.M)  # how zsh prefixes its own complaints, so quoted text does not count
PATH = "command not on the PATH"
MISSING = re.compile(r"command not found: (\S+)")
RULES = [
    ("quote the pattern: --include=*.py", re.compile(r"no matches found: --?\w")),
    ("quote the address: ?a=b", re.compile(r"no matches found: (?:https?:|\S*\?\w+=)")),
    ("a file pattern that matches nothing", re.compile(r"no matches found: ")),
    ("a word that starts with =", re.compile(r"^=\S* not found")),
    ("a whole command kept in a variable", re.compile(r"^(?:command not found|no such file or directory): \S+ +\S")),
    ("timeout is not on a Mac", re.compile(r"command not found: g?timeout$")),
    (PATH, MISSING),
    ("quoting or syntax", re.compile(r"parse error|unmatched|bad substitution|bad pattern|unknown file attribute|read-only variable")),
]


GNU = "an option the Mac's own tool does not have"
# Agents know the GNU tools of Linux. The Mac's have the same names but fewer options. Not grep and find: Claude Code brings its own.
TOOL = re.compile(r"^(head|tail|cat|ls|sed|stat|date|du|df|cut|mktemp|split|cp|mv|sort|uniq|wc|touch|readlink|xargs|tar|base64|ps): "
                  r"(?:(?:illegal|invalid|unrecognized|unknown) (?:option|line count)|-\w+: unknown primary|-I or -i may not be used|\d+: \")", re.M)


def cause(output: str, command: str) -> str | None:
    for line in SHELL.findall(output):
        for name, rule in RULES:
            if rule.search(line):
                return name
    for tool in TOOL.findall(output):  # the command must name the tool, so an old log that is only printed does not count
        if re.search(rf"\b{tool}\b", command) and (tool != "sed" or re.search(r"\bsed\b[^|;\n]*\s-[Enrsu]*i", command)):
            return GNU
    return None


def main() -> None:
    n, quiet, sessions, tools, models, total = Counter(), Counter(), defaultdict(set), Counter(), Counter(), Counter()
    days, flagged, everyone = [], 0, set()
    with open("private/calls.jsonl") as f, open("private/failures.jsonl", "w") as out:
        for line in f:
            r = json.loads(line)
            total[r["model"]] += 1
            flagged += r["error"]
            days.append(r["at"][:10])
            everyone.add(r["session"])
            if not (c := cause(r["output"], r["command"])):
                continue
            n[c] += 1
            quiet[c] += not r["error"]
            models[r["model"]] += 1
            sessions[c].add(r["session"])
            if c == PATH:
                tools[MISSING.search(r["output"])[1]] += 1
            out.write(json.dumps({**r, "cause": c}) + "\n")
    print("private, tool names:", tools.most_common(8))
    d = {"calls": sum(total.values()), "sessions": len(everyone), "first_day": min(days), "last_day": max(days), "reported_as_errors": flagged,
         "shell_mistakes": sum(n.values()), "of_which_reported_success": sum(quiet.values()),
         "causes": [{"cause": c, "times": k, "reported_success": quiet[c], "sessions": len(sessions[c])} for c, k in n.most_common()],
         "per_1000_calls": {m: round(1000 * models[m] / k, 1) for m, k in total.most_common() if k >= 1000}}
    json.dump(d, open("private/causes.json", "w"), indent=1)
    print(json.dumps(d, indent=1))


if __name__ == "__main__":
    main()
