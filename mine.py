"""Read raw Claude Code or Codex logs and keep every shell command with how it ended. Output stays in private/.

python3 mine.py ~/.claude/projects private/calls.jsonl
python3 mine.py ~/.codex/sessions private/codex.jsonl

private/leave_out.txt can name folders to skip, one pattern a line: where you test the guard, or where another tool's benchmark runs."""
import hashlib
import json
import re
import sys
from pathlib import Path

EXIT = re.compile(r"^(?:Error: )?Exit code (\d+)")


def text_of(content) -> str:
    if isinstance(content, str):
        return content
    return "\n".join(b.get("text", "") for b in content or [] if isinstance(b, dict))


def short(name: str) -> str:
    return hashlib.sha256(name.encode()).hexdigest()[:10]


def calls(path: Path, conversation: str = ""):
    """Yield one record per finished shell call. Broken lines are counted, not hidden."""
    open_calls, broken = {}, 0
    with open(path, "rb") as f:
        for line in f:
            if b'"tool_use"' not in line and b'"tool_result"' not in line:
                continue
            try:
                e = json.loads(line)
            except ValueError:
                broken += 1
                continue
            m = e.get("message")
            if not isinstance(m, dict) or not isinstance(m.get("content"), list):
                continue
            for b in m["content"]:
                if not isinstance(b, dict):
                    continue
                if b.get("type") == "tool_use" and b.get("name") == "Bash":
                    cmd = (b.get("input") or {}).get("command")
                    if isinstance(cmd, str):
                        open_calls[b["id"]] = (cmd, m.get("model", ""), e.get("timestamp", ""), e.get("cwd", ""))
                elif b.get("type") == "tool_result" and b.get("tool_use_id") in open_calls:
                    cmd, model, at, cwd = open_calls.pop(b["tool_use_id"])
                    out = text_of(b.get("content"))
                    x = EXIT.match(out)
                    yield {"id": b["tool_use_id"], "session": short(path.stem), "conversation": short(conversation or path.stem), "model": model, "at": at, "cwd": cwd,
                           "error": bool(b.get("is_error")), "exit": int(x[1]) if x else None, "command": cmd, "output": out[:4000]}
    yield {"broken": broken, "unfinished": len(open_calls)}


JS = r"""("(?:[^"\\\n]|\\.)*"|'(?:[^'\\\n]|\\.)*'|`(?:[^`\\]|\\.)*`)"""  # a string in JavaScript
CODEX = re.compile(r"""\bcmd["']?\s*:\s*""" + JS + r"""|\bload\(["'`][\w-]+["'`]\)\)?\(\s*""" + JS, re.S)  # Codex calls the shell from a line of JavaScript, often through a helper it saved


def unquote(js: str) -> str | None:
    if js[0] == "`" and re.search(r"(?<!\\)\$\{", js):  # put together at run time, so not known here
        return None
    esc = {"n": "\n", "t": "\t", "r": "\r", "\n": ""}
    return re.sub(r"\\(?:u([0-9a-fA-F]{4})|(.))", lambda m: chr(int(m[1], 16)) if m[1] else esc.get(m[2], m[2]), js[1:-1], flags=re.S)


def codex_calls(path: Path):
    """The same records from a Codex log. Only steps with exactly one command count, so its output is known."""
    open_calls, where, broken = {}, "", 0
    with open(path, "rb") as f:
        for line in f:
            if b'"custom_tool_call' not in line and b'"session_meta"' not in line:
                continue
            try:
                e = json.loads(line)
            except ValueError:
                broken += 1
                continue
            p = e.get("payload") or {}
            if e.get("type") == "session_meta":
                where = p.get("cwd") or ""
            elif p.get("type") == "custom_tool_call":
                found = [m[1] or m[2] for m in CODEX.finditer(p.get("input") or "")]
                if len(found) == 1 and (cmd := unquote(found[0])):
                    wd = re.search(r"""\bworkdir["']?\s*:\s*""" + JS, p["input"])
                    open_calls[p["call_id"]] = (cmd, e.get("timestamp", ""), (wd and unquote(wd[1])) or where)
            elif p.get("type") == "custom_tool_call_output" and p.get("call_id") in open_calls:
                cmd, at, cwd = open_calls.pop(p["call_id"])
                out = re.sub(r"^zsh:(?=\d+:|[a-z]+:\d+:)", "(eval):", text_of(p.get("output")).split("Output:\n", 1)[-1].lstrip("\n"), flags=re.M)
                # many Codex runs of one day in one folder were started by one piece of work, so they count as one conversation
                yield {"id": p["call_id"], "session": short(path.stem), "conversation": short("codex " + at[:10] + "/".join(where.split("/")[:7])), "model": "codex", "at": at, "cwd": cwd,
                       "error": out.startswith("Script failed"), "exit": None, "command": cmd, "output": out[:4000]}
    yield {"broken": broken, "unfinished": len(open_calls)}


def folders_to_skip(file: Path = Path("private/leave_out.txt")) -> re.Pattern | None:
    lines = file.read_text().split() if file.exists() else []
    return re.compile("|".join(lines)) if lines else None


def main(root: Path, out: Path) -> None:
    seen, n, skip = set(), dict(files=0, bytes=0, calls=0, repeats=0, left_out=0, broken=0, unfinished=0), folders_to_skip()
    with open(out, "w") as f:
        for p in sorted(root.rglob("*.jsonl")):
            n["files"] += 1
            n["bytes"] += p.stat().st_size
            # <root>/<project>/<conversation>.jsonl, and a subagent's own file lies in <root>/<project>/<conversation>/...
            parts = p.relative_to(root).with_suffix("").parts
            for r in codex_calls(p) if ".codex" in root.parts else calls(p, parts[min(1, len(parts) - 1)]):
                if "broken" in r:
                    n["broken"] += r["broken"]
                    n["unfinished"] += r["unfinished"]
                elif r["id"] in seen:  # a resumed session copies its history into a new file
                    n["repeats"] += 1
                else:
                    seen.add(r["id"])
                    if skip and skip.search(r["cwd"]):
                        n["left_out"] += 1
                        continue
                    n["calls"] += 1
                    f.write(json.dumps(r) + "\n")
    print(json.dumps(n))


if __name__ == "__main__":
    main(Path(sys.argv[1]).expanduser(), Path(sys.argv[2]))
