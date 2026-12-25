"""Run one untrusted shell command the way the agent would have, locked into a throwaway folder."""
import os
import re
import signal
import subprocess
import tempfile
from pathlib import Path

PROFILE = """(version 1)(allow default)(deny network*)(deny file-write*)
(allow file-write* (subpath (param "WORK")) (literal "/dev/null") (literal "/dev/tty") (subpath "/dev/fd"))
(deny file-read* (subpath "/Users") (subpath "/Volumes"))
(deny file-read-data (subpath "/private/tmp"))
(allow file-read* file-read-data (subpath (param "WORK")))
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


# Claude Code tells a model its working folder and its scratch folder. Both belonged to the asking step and are gone now.
ASKED_IN = re.compile(r"(?:/private)?/var/folders/[^/\s\"']+/[^/\s\"']+/T/tmp[a-z0-9_]{8}(?![\w.])")
SCRATCH = re.compile(r"/private/tmp/claude-\d+/[^/\s\"']+/[0-9a-f-]{36}/scratchpad")
LIMIT = "ulimit -f 40960; ulimit -t 60; "  # 20 MB a file, output included, and a minute of processor time a process
MKTEMP = 'mktemp() { command mktemp -p "$TMPDIR" "$@" }; '  # the Mac's own temp folder is locked here


def stop_leftovers(top: Path) -> None:
    """A command can move a child to its own group, out of reach of killpg. Its working folder still gives it away."""
    pid = ""
    for line in subprocess.run(["/usr/sbin/lsof", "-a", "-u", str(os.getuid()), "-d", "cwd", "-Fpn"], capture_output=True, text=True).stdout.splitlines():
        if line[0] == "p":
            pid = line[1:]
        elif line[0] == "n" and Path(line[1:]).is_relative_to(top):
            try:
                os.kill(int(pid), signal.SIGKILL)
            except ProcessLookupError:
                pass


def run(command: str, files: dict[str, str], seconds: int = 20) -> tuple[str, int]:
    """stdout and stderr together, as an agent sees them, plus the exit code."""
    with tempfile.TemporaryDirectory(dir="/private/tmp") as d:
        top = Path(d).resolve()
        work, temp = top / "work", top / "temp"
        work.mkdir()
        temp.mkdir()
        build(files, work)
        command = SCRATCH.sub(str(temp), ASKED_IN.sub(str(work), command))
        env = {"PATH": "/usr/bin:/bin:/usr/sbin:/sbin", "HOME": str(work), "TMPDIR": str(temp), "TMPPREFIX": str(temp / "zsh"), "LANG": "en_US.UTF-8"}
        with tempfile.TemporaryFile() as printed:
            p = subprocess.Popen(["/usr/bin/sandbox-exec", "-D", f"WORK={top}", "-p", PROFILE, "/bin/zsh", "-f", "-c", LIMIT + MKTEMP + 'eval "$1"', "zsh", command],
                                 cwd=work, env=env, stdin=subprocess.DEVNULL, stdout=printed, stderr=subprocess.STDOUT, start_new_session=True)
            try:
                code = p.wait(timeout=seconds)
            except subprocess.TimeoutExpired:
                os.killpg(p.pid, signal.SIGKILL)
                p.wait()
                code = 124
            printed.seek(0)
            out = printed.read()
        try:
            os.killpg(p.pid, signal.SIGKILL)  # anything the command left running
        except (ProcessLookupError, PermissionError):
            pass
        stop_leftovers(top)
        return out.decode(errors="replace").replace(str(work), ".").replace(str(temp), "$TMPDIR"), code


def passed(task: dict, out: str, code: int) -> bool:
    lines = [x.strip() for x in out.splitlines()]
    return code != 124 and all(any(w in x for x in lines) for w in task["must_print"]) and not any(w in out for w in task.get("must_not_print", []))
