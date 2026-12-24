"""Run one untrusted shell command the way the agent would have, locked into a throwaway folder."""
import os
import signal
import subprocess
import tempfile
from pathlib import Path

PROFILE = """(version 1)(allow default)(deny network*)(deny file-write*)
(allow file-write* (subpath (param "WORK")) (literal "/dev/null") (literal "/dev/tty") (subpath "/dev/fd"))
(deny file-read* (subpath "/Users") (subpath "/Volumes"))
(allow file-read* (subpath (param "WORK")))
(deny process-exec (subpath "/opt/homebrew") (subpath "/usr/local"))"""


def build(files: dict[str, str], work: Path) -> None:
    for name, text in files.items():
        p = (work / name).resolve()
        if not p.is_relative_to(work):
            raise ValueError(f"outside the folder: {name}")
        p.parent.mkdir(parents=True, exist_ok=True)
        if name.endswith("/"):
            p.mkdir(exist_ok=True)
        else:
            p.write_text(text)
            p.chmod(0o755 if text.startswith("#!") else 0o644)


def run(command: str, files: dict[str, str], seconds: int = 20) -> tuple[str, int]:
    """stdout and stderr together, as an agent sees them, plus the exit code."""
    with tempfile.TemporaryDirectory(dir="/private/tmp") as d:
        work = Path(d).resolve()
        build(files, work)
        env = {"PATH": "/usr/bin:/bin:/usr/sbin:/sbin", "HOME": str(work), "TMPDIR": str(work), "TMPPREFIX": str(work / ".zsh"), "LANG": "en_US.UTF-8"}
        p = subprocess.Popen(["/usr/bin/sandbox-exec", "-D", f"WORK={work}", "-p", PROFILE, "/bin/zsh", "-f", "-c", 'eval "$1"', "zsh", command],
                             cwd=work, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True)
        try:
            out, _ = p.communicate(timeout=seconds)
            code = p.returncode
        except subprocess.TimeoutExpired:
            os.killpg(p.pid, signal.SIGKILL)
            out, code = p.communicate()[0], 124
        try:
            os.killpg(p.pid, signal.SIGKILL)  # anything the command left running
        except (ProcessLookupError, PermissionError):
            pass
        return out.decode(errors="replace").replace(str(work), "."), code


def passed(task: dict, out: str, code: int) -> bool:
    lines = [x.strip() for x in out.splitlines()]
    return code != 124 and all(any(w in x for x in lines) for w in task["must_print"]) and not any(w in out for w in task.get("must_not_print", []))
