#!/usr/bin/env python3
"""Paper Cuts guard, as Claude Code hooks. `guard.py settings` prints the settings that switch it on."""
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


def qualifier(command: str) -> str | None:
    """A zsh glob qualifier such as *.txt(N). Claude Code switches them off, so the pattern never matches."""
    if re.search(r"bare_?glob_?qual", command, re.I):
        return None
    text = QUOTED.sub(lambda q: "\n" if q[0].startswith(("<<", "#")) else "_", command)
    for m in QUALIFIER.finditer(text):
        word = re.search(r"(?:\([^()\s]*\)|[^\s;|&()])*$", text[max(0, m.start() - 200):m.start()])[0]
        if re.search(r"[*?\]]|/$", word):
            return word + m[0]
    return None


def answer(h: dict) -> dict | None:
    event, tool = h["hook_event_name"], h.get("tool_name")
    if event == "SessionStart" and os.environ.get("CLAUDE_ENV_FILE"):
        with open(os.environ["CLAUDE_ENV_FILE"], "a") as f:
            f.write(f"export PAPERCUTS_BIN={shlex.quote(str(HERE / 'bin'))}\nsource {shlex.quote(str(HERE / 'guard.zsh'))}\n")
    elif event == "PreToolUse" and tool == "Bash" and (word := qualifier(h["tool_input"].get("command", ""))):
        return {"permissionDecision": "deny", "permissionDecisionReason":
                f"Not run. `{word}` ends in a zsh glob qualifier, and this shell has those switched off, so it would match nothing even if the files exist. "
                "Drop (N): a pattern with no match is safe here. For (.), (/), (om) and the like use find, ls -t or a test in the loop."}
    elif event == "PostToolUse" and tool == "Bash":
        r = h.get("tool_response")
        out = "\n".join(str(r.get(k) or "") for k in ("stdout", "stderr")) if isinstance(r, dict) else str(r)
        if lines := list(dict.fromkeys(SHELL.findall(out)))[:5]:
            return {"additionalContext": "The exit code says success, but the shell refused part of this command, so that part did nothing: " + "; ".join(x[:200] for x in lines)}
    return None


def settings() -> dict:
    hook = [{"type": "command", "command": f"python3 {shlex.quote(str(HERE / 'guard.py'))}", "timeout": 10}]
    return {"hooks": {"SessionStart": [{"hooks": hook}], "PreToolUse": [{"matcher": "Bash", "hooks": hook}], "PostToolUse": [{"matcher": "Bash", "hooks": hook}]}}


if __name__ == "__main__":
    if sys.argv[1:] == ["settings"]:
        print(json.dumps(settings(), indent=2))
    else:
        h = json.load(sys.stdin)
        if a := answer(h):
            print(json.dumps({"hookSpecificOutput": {"hookEventName": h["hook_event_name"], **a}}))
