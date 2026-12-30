import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from shell import run
from guard import answer, qualifier, settings

FILES = {"a.txt": "hello\n", "src/b.py": "needle\n"}
TIMEOUT = str(ROOT / "guard/bin/timeout")


def hook(event, **more):
    return answer({"hook_event_name": event, "tool_name": "Bash", **more})


def test_a_pattern_without_a_match_no_longer_drops_the_command():
    for cmd, want in (("cat *.txt *.md 2>/dev/null; echo end", "hello"), ("grep -rh needle --include=*.py . ; echo end", "needle")):
        assert want not in run(cmd, FILES)[0].splitlines()
        assert run(cmd, FILES, shell="guard") == (f"{want}\nend\n", 0)


def test_timeout_works_like_gnu():
    code = lambda *a: subprocess.run([TIMEOUT, *a], capture_output=True).returncode
    assert code("5", "sh", "-c", "exit 3") == 3 and code("0.2", "sleep", "5") == 124 and code("5", "no-such-program") == 127
    assert code("-k", "0.2", "0.2", "sh", "-c", "trap '' TERM; sleep 5; sleep 5") == 137 and code("--preserve-status", "0.2", "sleep", "5") == 143
    assert code("5") == 125 and code("5x", "true") == 125 and code("-s", "NOPE", "5", "true") == 125
    assert run("timeout 5 cat a.txt", FILES, shell="guard") == ("hello\n", 0)


def test_qualifiers_are_found_and_look_alikes_are_not():
    for bad in ("ls *.txt(N)", "for f in d/*(.); do echo $f; done", "ls -t x/*(om[1])", "rm -f a*(N) b", "setopt no_bare_glob_qual; ls *(/)", "cat p/*.(txt|md)(N)"):
        assert qualifier(bad), bad
    for good in ("ls *.txt", "grep -E 'a*(N)' f", "echo \"*(N)\"", "case $x in *.txt) echo;; esac", "python3 - <<'E'\nx*(N)\nE", "echo $((x*(N)))",
                 "setopt bare_glob_qual; ls *(N)", "f() { ls; }", "ls *.(txt|md)", "sed -E s/a\\*(N)/b/ f"):
        assert not qualifier(good), good


def test_the_agent_is_told_when_part_of_a_successful_command_did_nothing():
    out, code = run("no-such-tool x; echo fine", {}, shell="guard")
    assert code == 0 and "no-such-tool" in hook("PostToolUse", tool_input={"command": "x"}, tool_response={"stdout": out, "stderr": ""})["additionalContext"]
    assert hook("PostToolUse", tool_input={"command": "x"}, tool_response={"stdout": "command not found: x", "stderr": ""}) is None
    for event in ("PostToolUse", "PostToolUseFailure"):
        assert "switched off" in hook(event, tool_input={"command": "ls *(.)"}, tool_response={"stdout": ""})["additionalContext"]


def test_the_hook_as_claude_code_calls_it(tmp_path):
    cmd = settings()["hooks"]["SessionStart"][0]["hooks"][0]["command"]
    env = {**os.environ, "CLAUDE_ENV_FILE": str(tmp_path / "env")}
    p = subprocess.run(cmd, shell=True, input=json.dumps({"hook_event_name": "SessionStart"}), text=True, capture_output=True, env=env)
    assert (p.returncode, p.stdout, p.stderr) == (0, "", "")
    (tmp_path / "a.txt").write_text("hello\n")
    p = subprocess.run(["/bin/zsh", "-f", "-c", (tmp_path / "env").read_text() + "cat *.txt *.md 2>/dev/null; timeout 5 echo ok"], cwd=tmp_path, capture_output=True, text=True)
    assert p.stdout == "hello\nok\n"


def test_published_numbers_match_the_saved_runs():
    rows = [json.loads(x) for x in (ROOT / "first-run.jsonl").read_text().splitlines()]
    res = json.loads((ROOT / "first-run-results.json").read_text())
    text = (ROOT / "README.md").read_text()
    for shell in ("zsh", "bash", "no_nomatch", "guard"):
        n = sum(r["passed"] for r in rows if r["shell"] == shell and r["command"] == "wrong")
        assert n == res[shell]["did_the_job_first_time"] and f"{n} of 78" in text
    tries = [json.loads(x) for x in (ROOT / "agents.jsonl").read_text().splitlines()]
    for shell in ("zsh", "guard"):
        mine = [len(r["commands"]) for r in tries if r["shell"] == shell]
        assert len(mine) == 156 and f"{sum(mine) / 156:.2f}" in text
    replay = json.loads((ROOT / "replay-results.json").read_text())
    assert replay["guard"]["normal_commands_changed"] == 0 and f"{replay['normal_commands']:,}" in text
