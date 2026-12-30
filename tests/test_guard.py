import getpass
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from shell import run
from guard import answer, harmless, qualifier, settings, typed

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


def test_options_of_the_linux_tools_work_and_the_macs_own_stay_the_same():
    five, g = {"n.txt": "1\n2\n3\n4\n5\n", "t.txt": "a\tb\n"}, lambda c, f: run(c, f, shell="guard")
    for cmd, want in {"head -n -2 n.txt": "1\n2\n3\n", "cat n.txt | head -n -1 | tail -1": "4\n", "head -0 n.txt; echo ok": "ok\n", "cat -A t.txt": "a^Ib$\n", "ls -l --time-style=+T n.txt | awk '{print $6}'": "T\n",
                      "sed -i 's/5/five/' n.txt; tail -1 n.txt; ls": "five\nn.txt\nt.txt\n", "sed -i -E 's/(5)/<\\1>/' n.txt; tail -1 n.txt; ls": "<5>\nn.txt\nt.txt\n"}.items():
        assert g(cmd, five) == (want, 0) and run(cmd, five)[0] != want, cmd
    for cmd in ("sed -i '' 's/5/five/' n.txt; tail -1 n.txt; ls", "sed -i .bak 's/5/five/' n.txt; ls", "sed -i.bak 's/5/five/' n.txt; ls", "head -n 2 n.txt; head -3 n.txt", "head -n -1 n.txt t.txt", "cat -n n.txt; cat -e t.txt"):
        assert g(cmd, five) == run(cmd, five), cmd


def test_a_command_or_options_in_a_variable_are_split_but_a_path_is_not():
    files = {"tool": "#!/bin/sh\nprintf '<%s>' \"$@\"; echo\n", "my dir/run": "#!/bin/sh\necho ran\n"}
    for cmd, want in {'T="./tool --s x"; $T "a b"': "<--s><x><a b>\n", 'cd . && T="./tool -q" && echo "$($T c)"': "<-q><c>\n", "S='--s x'; ./tool $S; ./tool \"$S\"": "<--s><x>\n<--s x>\n"}.items():
        assert run(cmd, files, shell="guard") == (want, 0) and run(cmd, files)[0] != want, cmd
    for cmd in ('D="my dir"; ls $D; ls "$D"', 'P="my dir/run"; $P', 'P="$PWD/my dir/run"; $P', 'M="echo is text"; echo $M', 'S="--s x"; [[ $S == "--s x" ]] && echo same', 'S="--s x"; [ $S = y ]; echo $?', 'X="nope a"; $X'):
        assert run(cmd, files, shell="guard") == run(cmd, files), cmd


def test_harmless_qualifiers_work_again_and_the_ones_that_run_code_stay_off():
    files = {"a.txt": "x\n", "d/b.txt": "x\n"}
    assert run("print -l *.md(N) *.txt(N) *(/)", files, shell="guard") == ("a.txt\nd\n", 0)
    assert run('for f in "$PWD"/*(.); do basename $f; done', files, shell="guard") == ("a.txt\n", 0)
    for bad in ("print *(e:'print RAN >&2':)", "print *(N) *(e:'print RAN >&2':)", "f() { print RAN >&2 }; print *(N) *(+f)", "eval \"print *(e:'print RAN >&2':)\"; print *(N)", 'echo "$(print *(e:\'print RAN >&2\':))" *(N)',
                "cat <<E\n$(print *(e:'print RAN >&2':))\nE\nprint *(N)", "p=\"*(e:'print RAN >&2':)\"; print ${~p} *(N)", "print *(N)(e:'print RAN >&2':)", "print *(oe:'print RAN >&2':) *(N)", "print *(e1RAN1) *(N)"):
        assert not harmless(bad) and "RAN" not in run(bad, files, shell="guard")[0].splitlines(), bad
    assert typed("source x && setopt NO_EQUALS || true && eval 'ls *(N) '\"'\"'a b'\"'\"'' < /dev/null && pwd -P") == "ls *(N) 'a b'"


def test_the_agent_is_told_when_part_of_a_successful_command_did_nothing():
    out, code = run("no-such-tool x; echo fine", {}, shell="guard")
    assert code == 0 and "no-such-tool" in hook("PostToolUse", tool_input={"command": "x"}, tool_response={"stdout": out, "stderr": ""})["additionalContext"]
    assert hook("PostToolUse", tool_input={"command": "x"}, tool_response={"stdout": "command not found: x", "stderr": ""}) is None
    for event in ("PostToolUse", "PostToolUseFailure"):
        assert "switched off" in hook(event, tool_input={"command": "ls *(N) *(e:id:)"}, tool_response={"stdout": ""})["additionalContext"]
    for fine in ("ls *(.)", "ssh host ls *(N) *(e:id:)"):
        assert hook("PostToolUse", tool_input={"command": fine}, tool_response={"stdout": ""}) is None


def test_the_hook_as_claude_code_calls_it(tmp_path):
    subprocess.run(["/usr/bin/python3", "-m", "py_compile", ROOT / "guard/guard.py"], check=True)  # the Mac's own Python is 3.9
    cmd = settings()["hooks"]["SessionStart"][0]["hooks"][0]["command"]
    env = {**os.environ, "CLAUDE_ENV_FILE": str(tmp_path / "env")}
    p = subprocess.run(cmd, shell=True, input=json.dumps({"hook_event_name": "SessionStart"}), text=True, capture_output=True, env=env)
    assert (p.returncode, p.stdout, p.stderr) == (0, "", "")
    (tmp_path / "a.txt").write_text("hello\n")
    p = subprocess.run(["/bin/zsh", "-f", "-c", (tmp_path / "env").read_text() + "cat *.txt *.md 2>/dev/null; timeout 5 echo ok"], cwd=tmp_path, capture_output=True, text=True)
    assert p.stdout == "hello\nok\n"


def test_published_numbers_match_the_saved_runs():
    load = lambda name: [json.loads(x) for x in (ROOT / name).read_text().splitlines()]
    tasks = json.loads((ROOT / "tasks/held-out.json").read_text())
    text, res = (ROOT / "README.md").read_text(), json.loads((ROOT / "first-run-results.json").read_text())
    assert len(tasks) == 118 and len({t["conversation"] for t in tasks}) == 83
    rows = load("first-run.jsonl")
    for shell in ("zsh", "bash", "no_nomatch", "gnu", "guard"):
        n = {w: sum(r["passed"] for r in rows if r["shell"] == shell and r["command"] == w) for w in ("wrong", "right")}
        real = res["weighted by how often each mistake was"][shell]
        assert n["wrong"] == res["all"][shell]["did_the_job_first_time"] and f"{n['wrong']} of 118** | **{real:.0f}%** | **{118 - n['right']}" .replace("**", "") in text.replace("**", "")
    tries = load("agents.jsonl")
    for shell in ("zsh", "no_nomatch", "guard"):
        mine = [len(r["commands"]) for r in tries if r["shell"] == shell]
        assert len(mine) == 166 and f"{sum(mine) / 166:.2f}" in text
    replay = json.loads((ROOT / "replay-results.json").read_text())
    assert replay["guard"]["normal_commands_changed"] == 0 and f"{replay['normal_commands']:,}" in text
    causes = json.loads((ROOT / "causes.json").read_text())
    assert f"{causes['shell_mistakes']:,} commands hit a shell mistake" in text


def test_nothing_private_is_published():
    for p in [*ROOT.glob("*.json*"), *ROOT.glob("tasks/*.json")]:
        found = re.findall(r"var[/-]folders[/-](?!xx)\w\w[/-]\w+|/Users/(?!user\b|you\b|me\b|name\b|\$)\w+|\b%s\b" % re.escape(getpass.getuser()), p.read_text())
        assert not found, (p.name, found[:3])
