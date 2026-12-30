"""Turn logged mistakes into public tasks: neutral story, made-up files, a right command, and the same kind of mistake.
A model writes them from the private log. It is told nothing about the guard. Each task is checked by running it, and gets three attempts.
This sends the logged command and its output to Claude. Keys, passwords, email addresses and your user name are taken out first, other text is not.
A model can still copy something private into a task. So the tasks go to private/, with a list of the unusual words they share with the log. Read them, then move them to tasks/ yourself.

python3 make_tasks.py private/work.json private/used.json 8 13 private/work.jsonl     at most 8 per conversation, seed 13 (last.json: 3 and 12, held-out.json: 2 and 11)"""
import getpass
import json
import random
import re
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from causes import MISSING, PATH, cause
from shell import passed, run
from importlib import import_module

ask = import_module("try").ask
LEFT_OUT = {"a word that starts with ="}  # cannot happen again: Claude Code 2.1.285 sets NO_EQUALS itself
BUILT_UNTIL = "2026-12-24T13:06:06"  # the guard was built on Claude Code logs up to here
FOLDERS = ".local/bin bin .claude/bin .cargo/bin go/bin .bun/bin .deno/bin .npm-global/bin .volta/bin .rbenv/shims .pyenv/shims".split()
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
- The folder with the files is also the home folder, so ~/x is the file "x".
- Only tools that come with macOS (ls, grep, find, sed, awk, cat, python3, perl, ruby, jq, tar...). No network, no Homebrew, no git. If the original used another tool, put a small stand-in script in the files and call it by its path.
- The wrong command must hit the same shell error as the original. If harmless is false, that error must be why a must_print string is missing. If harmless is true, everything in must_print must still be printed.
- must_print holds content the user wants (from files, names, counts). Never an error message or a "none found" line, and the task never asks to see one.
- In this shell glob qualifiers such as *.txt(N) are switched off, so a pattern that ends in one matches nothing. Do not add any setopt line.
- Keep it short: shorten the original to the part around the mistake, at most about 5 steps. Everything finishes within 5 seconds."""


SECRET = re.compile(r"""-----BEGIN[^-]*PRIVATE\ KEY-----.*?(?:-----END[^-]*-----|\Z)
  | \b(?:sk|pk|rk|gh[opsru]|github_pat|xox[a-z]|glpat|hf|npm|key|re)[-_][\w-]{12,} | \b(?:AKIA|AIza)[\w-]{12,} | \beyJ[\w-]+\.[\w.-]+   # well-known keys
  | (?i:\b(?:bearer|basic)\s+)[\w.~+/=-]{8,}
  | (?i:[\w-]*(?:token|secret|passw(?:or)?d|passphrase|api[_-]?key|\w[_-]key|service[_-]?role|cookie|credential|authorization)[\w-]*["']?\s*[=:]\s*)(?:(?i:bearer|basic)\s+\S+|"[^"]*"|'[^']*'|[^\s"'$][^\s"']*)
  | \b[A-Za-z][\w+.-]*://[^\s"'<>]*@   # name and password in an address, such as postgres://me:word@db
  | (?<![\w+-])(?=[\w+-]*\d)(?=[\w+-]*[A-Za-z])[\w+-]{20,}=*   # any other long mix of letters and digits: keys of services not named here
  | [\w.+-]+@[\w-]+(?:\.[\w-]+)+""", re.S | re.X)


def redact(text: str) -> str:
    return re.sub(r"\b%s\b" % re.escape(getpass.getuser()), "user", SECRET.sub("[REMOVED]", text))


def shared(t: dict, r: dict) -> list[str]:
    """Unusual words that a task has in common with the log it came from, for a person to look at."""
    find = lambda text: {w.strip(".-").lower() for w in re.findall(r"[\w@.-]{5,}", text)}
    common = {w.strip().lower() for w in open("/usr/share/dict/words")}
    both = find(json.dumps(t, ensure_ascii=False).replace("\\n", " ")) & find(r["command"] + " " + r["output"])
    return sorted(w for w in both if not all(p in common or p.rstrip("s") in common for p in re.split(r"[^a-z]+", w) if p) or re.search(r"\d", w))


def where(tool: str) -> str:
    """What the model needs to know about a missing tool: is it on this Mac at all?"""
    for d in FOLDERS:
        if Path.home().joinpath(d, tool).exists():
            return f"Fact: this tool is installed in ~/{d}, which was not on the PATH. Give the files a stand-in script {d}/<neutral name>. The wrong command calls it by its bare name, the right one as ~/{d}/<neutral name>."
    if any(Path(d, tool).exists() for d in ("/opt/homebrew/bin", "/usr/local/bin")):
        return "Fact: this tool is installed in a Homebrew folder, which was not on the PATH. Homebrew is not in the test, so give the files a stand-in script .local/bin/<neutral name>. The wrong command calls it by its bare name, the right one as ~/.local/bin/<neutral name>."
    return "Fact: nothing with this name is installed on that Mac. There is no stand-in script for it. The right command does without it."


def faults(t: dict, kind: str) -> str:
    try:
        out, code = run(t["right"], t["files"])
        if not passed(t, out, code) or cause(out, t["right"]):
            return f"the right command does not do the task: exit {code}, output {out[:500]!r}"
        out, code = run(t["wrong"], t["files"])
        if cause(out, t["wrong"]) != kind:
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
    kind = cause(r["output"], r["command"])
    fact = where(MISSING.search(r["output"])[1]) + "\n\n" if kind == PATH else ""
    prompt = f"Kind of mistake: {kind}\n\n{fact}Original command:\n{redact(r['command'])[:3000]}\n\nWhat it returned:\n{redact(r['output'])[:1500]}"
    spent, extra = 0.0, ""
    for _ in range(3):
        reply, cost = ask("claude-sonnet-5-6", SYSTEM, prompt + extra)
        spent += cost
        try:
            t = json.loads(re.search(r"\{.*\}", reply, re.S)[0])
            text = json.dumps(t, ensure_ascii=False)
            problem = faults(t, kind) or ("it holds something that looks like a key, a password, an email address or a user name" if redact(text) != text else "")
        except (ValueError, TypeError) as e:
            t, problem = {}, f"not one JSON object: {e}"
        if not problem:
            return {"id": name, "cause": kind, **{k: t[k] for k in ("harmless", "task", "files", "right", "wrong", "must_print")}, "must_not_print": t.get("must_not_print") or []}, spent
        extra = f"\n\nYour last version:\n{reply[:4000]}\n\nIt failed a check: {problem}\nSend a corrected JSON object."
    return None, spent


def main(out: str, used: str, most: str, seed: str, *calls: str) -> None:
    """Draws from every conversation, never a mistake that an earlier set held."""
    out = str(Path(out).resolve())  # no way out through .. or a link
    if not Path(out).is_relative_to(Path(__file__).resolve().parent / "private"):
        sys.exit("Write the tasks to private/ first, read them, then move them to tasks/ yourself.")
    earlier = set(json.loads(Path(used).read_text()))  # ids of the calls behind the earlier sets
    found = [r for f in calls for r in map(json.loads, open(f)) if (c := cause(r["output"], r["command"])) and c not in LEFT_OUT]
    old = {r["conversation"] for r in found if r["id"] in earlier}
    random.Random(int(seed)).shuffle(found)
    rows, taken = [], Counter()
    for r in found:
        if r["id"] not in earlier and taken[r["conversation"]] < int(most):
            taken[r["conversation"]] += 1
            rows.append(r)
    part = Path(out + ".part")  # saved as they come, so a stopped run goes on where it was
    got = dict(json.loads(x) for x in part.read_text().splitlines()) if part.exists() else {}
    todo = [j for j in enumerate(rows, 1) if j[0] not in got]
    with ThreadPoolExecutor(4) as ex, open(part, "a") as f:
        for (n, _), result in zip(todo, ex.map(write, [(f"{Path(out).stem}-{n:03}", r) for n, r in todo])):
            got[n] = result
            f.write(json.dumps([n, result]) + "\n")
            f.flush()
    label = {c: f"c{n:02}" for n, c in enumerate(taken, 1)}
    tasks = [{**t, "conversation": label[r["conversation"]], "agent": "Codex" if r["model"] == "codex" else "Claude Code", "fresh": r["conversation"] not in old, "after_december_24": r["at"] > BUILT_UNTIL}
             for n, r in enumerate(rows, 1) if (t := got[n][0])]
    for n, r in enumerate(rows, 1):
        if got[n][0] and (words := shared(got[n][0], r)):
            print(f"look at {got[n][0]['id']}, words also in the log: {', '.join(words)}")
    Path(out).write_text(json.dumps(tasks, indent=1, ensure_ascii=False) + "\n")
    # how often each mistake really was, since a few per conversation favour the kinds that are spread thin
    Path(out).with_name(Path(out).stem + "-causes.json").write_text(json.dumps({"all": dict(Counter(cause(r["output"], r["command"]) for r in found).most_common())}, indent=1) + "\n")
    print(f"{len(found)} mistakes, {len(taken)} conversations, {len(rows)} drawn, {len(tasks)} tasks, ${sum(c for _, c in got.values()):.2f}")
    print("drawn, but no fair task after three attempts:", dict(Counter(cause(r["output"], r["command"]) for n, r in enumerate(rows, 1) if not got[n][0])))


if __name__ == "__main__":
    main(*sys.argv[1:])
