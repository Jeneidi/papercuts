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
KINDS = ("no matches found", "command not found", "no such file or directory", "permission denied", "bad pattern", "parse error", "read-only variable", "not an identifier", "bad substitution", "unknown file attribute", "not found")


def answer(h: dict) -> dict | None:
    event, tool = h["hook_event_name"], h.get("tool_name")
    if event == "SessionStart" and os.environ.get("CLAUDE_ENV_FILE"):
        with open(os.environ["CLAUDE_ENV_FILE"], "a") as f:
            f.write(f"export PAPERCUTS_BIN={shlex.quote(str(HERE / 'bin'))}\nsource {shlex.quote(str(HERE / 'guard.zsh'))}\n")
    elif event == "PostToolUse" and tool == "Bash":
        r = h.get("tool_response")
        out = "\n".join(str(r.get(k) or "") for k in ("stdout", "stderr")) if isinstance(r, dict) else str(r)
        if lines := SHELL.findall(out):
            # Any program can print such a line, and the agent trusts this note. So it holds our own words only, never the printed text.
            kinds = dict.fromkeys(k for x in lines if (k := next((k for k in KINDS if k in x), "")))
            return {"additionalContext": "The exit code says success, but the output holds an error from the shell" + (f" ({', '.join(kinds)})" if kinds else "")
                    + ", so a part of this command may have done nothing. See the lines that start with (eval)."}
    return None


def settings() -> dict:
    hook = [{"type": "command", "command": f"python3 {shlex.quote(str(HERE / 'guard.py'))}", "timeout": 10}]
    return {"hooks": {"SessionStart": [{"hooks": hook}], "PostToolUse": [{"matcher": "Bash", "hooks": hook}]}}


if __name__ == "__main__":
    if sys.argv[1:] == ["settings"]:
        print(json.dumps(settings(), indent=2))
    else:
        h = json.load(sys.stdin)
        if a := answer(h):
            print(json.dumps({"hookSpecificOutput": {"hookEventName": h["hook_event_name"], **a}}))
