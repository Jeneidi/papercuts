"""Read raw Claude Code logs and keep every shell command with how it ended. Output stays in private/."""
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


def calls(path: Path):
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
                    yield {"id": b["tool_use_id"], "session": hashlib.sha256(path.stem.encode()).hexdigest()[:10], "model": model, "at": at, "cwd": cwd,
                           "error": bool(b.get("is_error")), "exit": int(x[1]) if x else None, "command": cmd, "output": out[:4000]}
    yield {"broken": broken, "unfinished": len(open_calls)}


def main(root: Path, out: Path) -> None:
    seen, n = set(), dict(files=0, bytes=0, calls=0, repeats=0, broken=0, unfinished=0)
    with open(out, "w") as f:
        for p in sorted(root.rglob("*.jsonl")):
            n["files"] += 1
            n["bytes"] += p.stat().st_size
            for r in calls(p):
                if "broken" in r:
                    n["broken"] += r["broken"]
                    n["unfinished"] += r["unfinished"]
                elif r["id"] in seen:  # a resumed session copies its history into a new file
                    n["repeats"] += 1
                else:
                    seen.add(r["id"])
                    n["calls"] += 1
                    f.write(json.dumps(r) + "\n")
    print(json.dumps(n))


if __name__ == "__main__":
    main(Path(sys.argv[1]).expanduser(), Path(sys.argv[2]))
