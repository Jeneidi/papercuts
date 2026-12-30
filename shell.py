"""Run one untrusted shell command the way the agent would have, locked into a throwaway folder."""
import atexit
import ctypes
import functools
import getpass
import os
import platform
import re
import shutil
import signal
import subprocess
import sys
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
(allow file-read* file-read-data (subpath (param "WORK")) (subpath (param "GNU")))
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
HARNESS = "setopt NO_EXTENDED_GLOB NO_BARE_GLOB_QUAL NO_BRACE_CCL NO_MAGIC_EQUAL_SUBST NO_RC_QUOTES NO_EQUALS; "  # what Claude Code 2.1.285 sets before every zsh command
GNU = os.environ.get("GNU_TOOLS", "/nonexistent")  # optional: a folder with bin/ holding GNU coreutils and sed, for the "gnu" rival
GUARD = Path(__file__).resolve().parent / "guard"
sys.path.insert(0, str(GUARD))
CUT_OFF = -1  # the exit code when this file stops a command. Not 124: that is what `timeout` itself returns.
LIMIT = "ulimit -f 40960; ulimit -t 60; "  # 20 MB a file, output included, and a minute of processor time a process
STEPS = 'sh=$1 rc=$2; shift 2; while [ $# -gt 1 ]; do "$sh" $rc -c "$1" >/dev/null 2>&1; shift; done; exec "$sh" $rc -c "$1"'
MKTEMP = 'mktemp() { command mktemp -p "$TMPDIR" "$@"; }; '  # the Mac's own temp folder is locked here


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


@functools.cache
def tools() -> str:
    """The Mac's own tools without `timeout`: macOS 27.3 has one, older versions do not."""
    if not Path("/usr/bin/timeout").exists():
        return "/usr/bin"
    d = tempfile.TemporaryDirectory(dir="/private/tmp")
    atexit.register(d.cleanup)
    for p in Path("/usr/bin").iterdir():
        if p.name != "timeout":
            Path(d.name, p.name).symlink_to(p)
    return d.name


def note(command: str, out: str, code: int) -> str:
    """What the guard's hook tells the agent after a command, or nothing."""
    from guard import answer
    a = answer({"hook_event_name": "PostToolUseFailure" if code else "PostToolUse", "tool_name": "Bash", "tool_input": {"command": command}, "tool_response": out})
    return a["additionalContext"] if a else ""


def watch(p: subprocess.Popen, seconds: float, top: Path) -> int:
    """Wait for a command, and stop it when it takes too long or fills its folder. Its exit code, or CUT_OFF."""
    end = time.monotonic() + seconds
    try:
        while True:
            try:
                # ponytail: a look every 0.1 s, so a fast burst can pass 200 MB for a moment. A small disk image per run would be a hard cap.
                code = p.wait(timeout=min(0.1, max(0.01, end - time.monotonic())))
                return CUT_OFF if too_big(top) else code
            except subprocess.TimeoutExpired:
                if time.monotonic() >= end or too_big(top):
                    return CUT_OFF
    finally:
        try:
            os.killpg(p.pid, signal.SIGKILL)  # the command, or anything it left running
        except (ProcessLookupError, PermissionError):
            pass
        p.wait()
        stop_leftovers(top)


def limits() -> str:
    return f"ulimit -u {len(my_programs()) + 300}; " + LIMIT  # the Mac counts every program I have open, so 300 on top of those


def quote(x: str) -> str:
    return "'" + x.replace("'", "'\\''") + "'"


def run(command: str, files: dict[str, str], seconds: int = 20, shell: str = "zsh", before: tuple[str, ...] = ()) -> tuple[str, int]:
    """stdout and stderr together, as an agent sees them, plus the exit code. Commands in `before` run first, each in its own shell, and print nothing.
    shell: old (bare zsh), zsh (as Claude Code starts it), no_nomatch (plus that one option), gnu (that option, and GNU tools first on the PATH), bash (the Mac's own), guard (Paper Cuts)."""
    with tempfile.TemporaryDirectory(dir="/private/tmp") as d:
        top = Path(d).resolve()
        work, temp = top / "work", top / "temp"
        work.mkdir()
        temp.mkdir()
        build(files, work)
        steps = [SCRATCH.sub(str(temp), ASKED_IN.sub(str(work), c)) for c in (*before, command)]
        start = {"old": "", "bash": "", "zsh": HARNESS, "no_nomatch": "setopt no_nomatch; " + HARNESS, "gnu": f"PATH={GNU}/bin:$PATH; setopt no_nomatch; " + HARNESS,
                 "guard": f"export PAPERCUTS_BIN={top}/guard/bin; source {top}/guard/guard.zsh; " + HARNESS}[shell]
        if shell == "guard":
            shutil.copytree(GUARD, top / "guard", ignore=shutil.ignore_patterns("__pycache__"))
        env = {"PATH": f"{tools()}:/bin:/usr/sbin:/sbin", "HOME": str(work), "TMPDIR": str(temp), "TMPPREFIX": str(temp / "zsh"), "LANG": "en_US.UTF-8"}
        limit = limits()
        with tempfile.TemporaryFile() as printed:
            p = subprocess.Popen(["/usr/bin/sandbox-exec", "-D", f"WORK={top}", "-D", f"GNU={GNU}", "-p", PROFILE, "/bin/sh", "-c", STEPS, "sh", *(["/bin/bash", "--norc"] if shell == "bash" else ["/bin/zsh", "-f"]),
                                  *(limit + MKTEMP + start + "eval " + quote(c) for c in steps)],
                                 cwd=work, env=env, stdin=subprocess.DEVNULL, stdout=printed, stderr=subprocess.STDOUT, start_new_session=True)
            code = watch(p, seconds, top)
            printed.seek(0)
            out = printed.read()
        return out.decode(errors="replace").replace(str(work), ".").replace(str(temp), "$TMPDIR"), code


def public(text: str) -> str:
    """Output that can be published: without my user name, where the Linux tools lie, and the name of my temporary folder, in both ways it is written."""
    return re.sub(r"\b%s\b" % re.escape(getpass.getuser()), "user", re.sub(r"(var[/-]folders[/-])\w\w([/-])\w+", r"\1xx\2xxxxxxxx", text)).replace(GNU, "$GNU_TOOLS")


def passed(task: dict, out: str, code: int) -> bool:
    lines = [x.strip() for x in out.splitlines()]
    return code != CUT_OFF and all(any(w in x for x in lines) for w in task["must_print"]) and not any(w in out for w in task.get("must_not_print", []))
