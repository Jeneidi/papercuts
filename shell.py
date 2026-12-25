"""Run one untrusted shell command the way the agent would have, locked into a throwaway folder."""
import ctypes
import os
import platform
import re
import signal
import subprocess
import tempfile
import time
from pathlib import Path

SANDBOX = ctypes.CDLL("/usr/lib/libsandbox.dylib")
PAD = [ctypes.c_long(0)] * 5 if platform.machine() == "arm64" else []  # Apple chips take a C function's optional arguments from the stack, after 8 registers
PROFILE = """(version 1)(allow default)(deny network*)(deny file-write*)
(allow file-write* (subpath (param "WORK")) (literal "/dev/null") (literal "/dev/tty") (subpath "/dev/fd"))
(deny file-read* (subpath "/Users") (subpath "/Volumes"))
(deny file-read-data (subpath "/private/tmp") (subpath "/private/var") (subpath "/Library/Preferences") (subpath "/Library/Keychains") (subpath "/Library/Logs") (subpath "/Library/Application Support"))
(allow file-read-data (subpath "/private/var/db/dyld") (subpath "/private/var/db/timezone") (subpath "/private/var/select") (literal "/private/var/db/xcode_select_link")
  (literal "/Library/Preferences/com.apple.dt.Xcode.plist") (regex #"^/private/var/folders/.*/T/xcrun_db"))
(allow file-read* file-read-data (subpath (param "WORK")))
(deny process-exec (subpath "/opt/homebrew") (subpath "/usr/local"))
(deny signal)(allow signal (target same-sandbox))"""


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


def my_programs() -> list[int]:
    return [int(p) for p in subprocess.run(["/bin/ps", "-U", str(os.getuid()), "-o", "pid="], capture_output=True, text=True).stdout.split()]


def stop_leftovers(top: Path) -> None:
    """Kill what killpg missed. A child can change its group and folder, but never the sandbox it inherited:
    ours is the only one that may write inside this run's folder and not beside it."""
    may_write = lambda pid, path: SANDBOX.sandbox_check(pid, b"file-write-data", 1, *PAD, ctypes.c_char_p(os.fsencode(path))) == 0
    top.mkdir(exist_ok=True)  # the check needs a real folder, and the command may have deleted this one
    for _ in range(3):  # a child may start another while we look
        ours = [p for p in my_programs() if may_write(p, top) and not may_write(p, top.parent)]
        for p in ours:
            try:
                os.kill(p, signal.SIGKILL)
            except ProcessLookupError:
                pass
        if not ours:
            return


def too_big(top: Path) -> bool:
    size = files = 0
    for folder, _, names in os.walk(top):
        files += len(names) + 1
        for n in names:
            try:
                size += os.lstat(os.path.join(folder, n)).st_blocks * 512
            except OSError:
                pass
    return size > 200_000_000 or files > 20_000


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
        limit = f"ulimit -u {len(my_programs()) + 300}; " + LIMIT  # the Mac counts every program I have open, so 300 on top of those
        with tempfile.TemporaryFile() as printed:
            p = subprocess.Popen(["/usr/bin/sandbox-exec", "-D", f"WORK={top}", "-p", PROFILE, "/bin/zsh", "-f", "-c", limit + MKTEMP + 'eval "$1"', "zsh", command],
                                 cwd=work, env=env, stdin=subprocess.DEVNULL, stdout=printed, stderr=subprocess.STDOUT, start_new_session=True)
            try:
                end = time.monotonic() + seconds
                while True:
                    try:
                        # ponytail: a look every 0.1 s, so a fast burst can pass 200 MB for a moment. A small disk image per run would be a hard cap.
                        code = p.wait(timeout=min(0.1, max(0.01, end - time.monotonic())))
                        if too_big(top):
                            code = 124
                        break
                    except subprocess.TimeoutExpired:
                        if time.monotonic() >= end or too_big(top):
                            raise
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
