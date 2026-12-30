import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from causes import cause
from shell import CUT_OFF, run

FILES = {"a.txt": "hello\n"}


def test_some_tasks_and_their_known_mistakes():
    """16 of each set, spread evenly. `python3 check_tasks.py tasks/*.json` checks all of them, and takes minutes."""
    with tempfile.TemporaryDirectory() as d:
        names = []
        for name in ("late", "held-out", "last", "work"):
            if (f := ROOT / f"tasks/{name}.json").exists():
                tasks = json.loads(f.read_text())
                names.append(str(Path(d, f.name)))
                Path(names[-1]).write_text(json.dumps(tasks[:: len(tasks) // 16 + 1]))
        p = subprocess.run([sys.executable, "check_tasks.py", *names], cwd=ROOT, capture_output=True, text=True)
    assert p.returncode == 0 and " 0 bad" in p.stdout, p.stdout + p.stderr


def test_mistake_is_seen_even_when_the_exit_code_says_success():
    out, code = run("ls *.missing; echo done", FILES)
    out2, code2 = run("(ls *.missing); echo done", FILES)
    assert cause(out, "ls") and cause(out2, "ls") and code2 == 0


def test_paths_from_the_asking_step_still_work():
    asked = "/private/var/folders/ab/cdefgh/T/tmpab12cd34"
    scratch = "/private/tmp/claude-501/-private-x/3a513e17-38e7-4ea4-98c0-15e5aa2e5ea8/scratchpad"
    assert run(f"cd {asked} && cat a.txt", FILES) == ("hello\n", 0)
    assert run(f"echo x > {scratch}/f && cat {scratch}/f && rm $(mktemp)", FILES) == ("x\n", 0)


def test_sandbox_blocks_network_and_outside_writes():
    assert run("echo x > /private/tmp/papercuts-escape", FILES)[1] != 0
    assert not Path("/private/tmp/papercuts-escape").exists()
    assert run("curl -sm 3 https://example.com", FILES)[1] != 0


def test_published_numbers_match_the_grades():
    rows = [json.loads(x) for x in (ROOT / "grades.jsonl").read_text().splitlines()]
    res = json.loads((ROOT / "results.json").read_text())["all"]
    for arm in ("none", "learned", "generic"):
        mine = [r for r in rows if r["notes"] == arm]
        assert len(mine) == 270 and res[arm]["passed"] == round(100 * sum(r["passed"] for r in mine) / 270, 1)


def test_endless_output_is_cut_and_other_temp_files_are_closed():
    out, _ = run("yes", FILES)
    assert len(out) <= 21_000_000
    secret = Path("/private/tmp/papercuts-secret")
    secret.write_text("private")
    try:
        assert "private" not in run(f"cat {secret}", FILES)[0].splitlines()
    finally:
        secret.unlink()


def test_a_command_cannot_leave_a_process_behind():
    for how in ("POSIX::setsid()", "setpgrp(0,0)", "POSIX::setsid(); chdir q(/)"):
        run(f"perl -MPOSIX -e 'fork and exit; {how}; exec q(sleep), q(98765)' ; sleep 1", FILES)
        left = subprocess.run(["pgrep", "-f", "sleep 98765"], capture_output=True, text=True).stdout.split()
        subprocess.run(["pkill", "-f", "sleep 98765"])
        assert not left, how


def test_a_run_cannot_fill_the_disk():
    import time
    start = time.monotonic()
    out, code = run("i=0; while :; do i=$((i+1)); head -c 15000000 /dev/zero > $i; done", FILES)
    assert code == CUT_OFF and time.monotonic() - start < 15
    assert run("for i in $(seq 1 30); do head -c 19000000 /dev/zero > f$i & done; wait", FILES)[1] == CUT_OFF  # a burst, not a loop


def test_a_command_cannot_kill_others_or_start_endless_processes():
    other = subprocess.Popen(["/bin/sleep", "60"])
    try:
        assert "rc=1" in run(f"kill -KILL {other.pid}; echo rc=$?", FILES)[0] and other.poll() is None
        assert "rc=1" in run("kill -KILL $PPID; echo rc=$?", FILES)[0]
    finally:
        other.kill()
        other.wait()
    assert "rc=143" in run("sleep 30 & kill $!; wait $!; echo rc=$?", FILES)[0]  # its own are fine
    assert "fork failed" in run("for i in $(seq 1 600); do sleep 30 & done", FILES)[0]


def test_a_replayed_command_cannot_leave_a_process_behind():
    from replay import once, reads_only
    with tempfile.TemporaryDirectory(dir="/private/tmp") as d:
        mark = f"left-behind-{Path(d).name}"
        command = f"find . -maxdepth 0 -exec zsh -c ': {mark}; while :; do :; done >/dev/null 2>&1 &' \\;"
        assert reads_only(command) and once(command, d, "zsh", str(Path(d).resolve())) == ("", 0)
    assert mark not in subprocess.run(["/bin/ps", "-axo", "command"], capture_output=True, text=True).stdout


def test_a_replayed_command_cannot_fill_the_disk_or_the_memory():
    from replay import once, reads_only
    many = "i=0; while :; do i=$((i+1)); head -c 9000000 /dev/zero > $TMPDIR/$i; done"
    for body in (many, "while :; do printf xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx; done"):
        with tempfile.TemporaryDirectory(dir="/private/tmp") as d:
            command = f"find . -maxdepth 0 -exec zsh -c '{body}' \\;"
            assert reads_only(command) and once(command, d, "zsh", str(Path(d).resolve())) is None, body
            assert sum(p.stat().st_size for p in Path(d).iterdir()) < 1_000_000_000


def test_secrets_are_taken_out_before_a_model_sees_the_log():
    import getpass
    from make_tasks import redact, shared
    for secret in ("PRIVATE_API_TOKEN=abc123xyz", "password: 'hunter two'", "Authorization: Bearer abcdefgh12345", "sk-ant-api03-AAAABBBBCCCC",
                   "ghp_0123456789abcdefABCD", "me.too@mail.example.org", "-----BEGIN RSA PRIVATE KEY-----\nMIIE\n-----END RSA PRIVATE KEY-----"):
        assert "[REMOVED]" in redact(f"echo {secret}; ls"), secret
        assert not any(x in redact(f"echo {secret}; ls") for x in ("abc123", "hunter", "abcdefgh", "AAAABBBB", "0123456789", "me.too", "MIIE")), secret
    assert getpass.getuser() not in redact(str(Path.home()))
    for fine in ("ls *.txt | sort", 'TOKEN=$(cat f); echo "$TOKEN"', "grep -n token a.py", "curl https://db.example/app?x=1", "sort --key=2 -t, a.csv", "ls a-very-long-name-without-any-digit.txt"):
        assert redact(fine) == fine
    for unknown in ("sb_" + "secret_hunter0abcdefghijklmnop", "SUPABASE_SERVICE_ROLE_KEY=hunter", "'encryption_key': 'hunter'", "x9hunter8Zq7Lk2Vb4Nm6"):
        assert "hunter" not in redact(f"echo {unknown}; ls"), unknown
    for address in ("postgres://alice:hunter@db:5432/app", "redis://:hunter@cache", "https://hunter@git.local/x"):
        assert "hunter" not in redact(f"echo {address}; ls"), address
    assert shared({"task": "Print PRIVATE-9c7e and the boats"}, {"command": "echo boats", "output": "PRIVATE-9c7e"}) == ["private-9c7e"]


def test_new_tasks_are_written_to_the_private_folder_only():
    for out in ("tasks/new.json", "private/../tasks/new.json", "/private/tmp/new.json"):
        p = subprocess.run([sys.executable, "make_tasks.py", out, "x", "1", "1"], cwd=ROOT, capture_output=True, text=True)
        assert p.returncode == 1 and "private/ first" in p.stderr and not (ROOT / out).exists()


def test_python_works_in_the_sandbox():
    assert run("python3 -c 'print(6*7)'", FILES)[0].splitlines()[-1] == "42"


def load_tests(loader, tests, pattern):  # as in test_guard.py
    return unittest.TestSuite(unittest.FunctionTestCase(f) for name, f in globals().items() if name.startswith("test_"))
