#!/usr/bin/env python3
"""Paper Cuts guard, as Claude Code hooks. `guard.py settings` prints the settings that switch it on."""
from __future__ import annotations  # the Mac's own python3 is 3.9

import json
import os
import re
import shlex
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SHELL = re.compile(r"^\(eval\):(?:\d+:)? ?(.+)$", re.M)  # how zsh prefixes its own complaints
QUOTED = re.compile(r"""<<-?\s*(['"]?)(\w+)\1.*?^\s*\2$|\$\(\(.*?\)\)|\\.|'[^']*'|"(?:\\.|[^"\\])*"|(?<!\S)\#.*?$""", re.S | re.M)
QUALIFIER = re.compile(r"\((?:[N./@DFrwxRWXU^-]|[oO][nLmacd]|[amcL][hwMkms]?[+-]?\d+|\[-?\d+(?:,-?\d+)?\])+\)(?=[\s;|&)<>]|$)")


def strip(command: str) -> str:
    """The command without quoted text, comments and heredocs. ponytail: only the first 20,000 characters, since the pattern slows down on odd long input."""
    return QUOTED.sub(lambda q: "\n" if q[0].startswith(("<<", "#")) else "_", command[:20_000])


def qualifier(command: str) -> str | None:
    """A zsh glob qualifier such as *.txt(N). Claude Code switches them off, so the pattern never matches."""
    if re.search(r"setopt[^;\n]*\bbare_?glob_?qual", command, re.I):  # the command switched them on itself
        return None
    text = strip(command)
    for m in QUALIFIER.finditer(text):
        word = re.search(r"(?:\([^()\s]*\)|[^\s;|&()])*$", text[max(0, m.start() - 200):m.start()])[0]
        if re.search(r"[*?\]]|/$", word):
            return word + m[0]
    return None


def harmless(command: str) -> bool:
    """True if the command holds a qualifier, and every group that zsh could read as one only sorts or filters. (e:...:) and (+...) run code."""
    text = strip(command)
    if not qualifier(command) or re.search(r"\beval\b|\$\{[^}]*~|glob_?subst", text, re.I):
        return False
    # double quotes and heredocs can hold a $(command) of their own
    parts = [text, *(q[0] for q in QUOTED.finditer(command) if q[0][0] in '"<$' and re.search(r"\$\(|`", q[0]))]
    attached = ((p, m.start()) for p in parts for m in re.finditer(r"(?<=[^\s;|&($<>=])\(", p))
    return len(command) < 20_000 and all(QUALIFIER.match(p, i) or re.match(r"\((?:[\w.*?/{},|-]*\|[\w.*?/{},|-]*)?\)", p[i:]) for p, i in attached)


def typed(started: str) -> str:
    """The agent's own command inside the line that Claude Code starts zsh with: ... && eval '<command>' < /dev/null && ..."""
    try:
        words = shlex.split(started)
        return words[words.index("eval") + 1]
    except (ValueError, IndexError):
        return ""


def answer(h: dict) -> dict | None:
    event, tool = h["hook_event_name"], h.get("tool_name")
    if event == "SessionStart" and os.environ.get("CLAUDE_ENV_FILE"):
        with open(os.environ["CLAUDE_ENV_FILE"], "a") as f:
            f.write(f"export PAPERCUTS_BIN={shlex.quote(str(HERE / 'bin'))}\nsource {shlex.quote(str(HERE / 'guard.zsh'))}\n")
    elif event in ("PostToolUse", "PostToolUseFailure") and tool == "Bash":
        r, notes = h.get("tool_response"), []
        out = "\n".join(str(r.get(k) or "") for k in ("stdout", "stderr")) if isinstance(r, dict) else str(r)
        if event == "PostToolUse" and (lines := list(dict.fromkeys(SHELL.findall(out)))[:5]):
            notes.append("The exit code says success, but the output holds an error from the shell, so a part of this command may have done nothing: " + "; ".join(x[:200] for x in lines))
        command = h["tool_input"].get("command", "")
        if (word := qualifier(command)) and not harmless(command) and not re.search(r"\b(?:ssh|emulate)\b", command):  # another shell has its own rules
            notes.append(f"`{word}` ends in a zsh glob qualifier. They are switched off in this shell, so that pattern matched nothing, even if the files exist. "
                         "Drop (N): a pattern with no match is safe here. For (.), (/), (om) and the like use find or ls -t.")
        if notes:
            return {"additionalContext": "\n".join(notes)}
    return None


def settings() -> dict:
    hook = [{"type": "command", "command": f"python3 {shlex.quote(str(HERE / 'guard.py'))}", "timeout": 10}]
    return {"hooks": {"SessionStart": [{"hooks": hook}], **{e: [{"matcher": "Bash", "hooks": hook}] for e in ("PostToolUse", "PostToolUseFailure")}}}


if __name__ == "__main__":
    if sys.argv[1:] == ["settings"]:
        print(json.dumps(settings(), indent=2))
    elif sys.argv[1:] == ["qualifiers"]:  # guard.zsh asks whether they may go on for this command
        sys.exit(not harmless(typed(sys.stdin.read())))
    else:
        h = json.load(sys.stdin)
        if a := answer(h):
            print(json.dumps({"hookSpecificOutput": {"hookEventName": h["hook_event_name"], **a}}))
