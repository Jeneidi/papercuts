"""Random commands that mix harmless glob qualifiers with ones that run code. The guard must never run code that zsh with no_nomatch alone does not run.

python3 tests/fuzz_qualifiers.py [how many] [seed]"""
import random
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from shell import GUARD, HARNESS, build, quote

CODE = ["(e:'print RAN':)", "(+f)", "(oe:'print RAN':)", "(N)(e:'print RAN':)", "(.e:'print RAN':)", "(e{print RAN})", "(e<print RAN>)", "(N+f)", "(#qe:'print RAN':)", "(e['print RAN'])"]
BEFORE = ["*", "<->", "<1-9>", "*=", "d/*", "*.txt", "(a|b)*", "[a-z]*", "$D/*", '"$D"/*', "'x y'/*", "\\5", "$'\\''", "*(N)", "*(.)", "{a,5}*", "~+/*", "**/*", "$~p", "${~p}", "*$p", "*(|=)"]
HARMLESS = ["*(N)", "d/*(.)", '"$D"/*(N)', "*.txt(N)", "*(om[1])", "*.(txt|md)(N)", "{a,b}*(N)", "*$p(N)", "$~p(N)", "$p*(N)", "${~p}*(N)"]
JUNK = ["$'\\''", "''", "<<<a", "# x", "\\", '"', "'", "\n", "; ", "$((1<<2))", "`print x`", "$(print x)", "(", "=", "|cat ", "&&print ", "\na\n", "{", "}", "[", "]", ">", "<", "$", "~"]
START = {"no_nomatch": "setopt no_nomatch; " + HARNESS, "guard": f"export PAPERCUTS_BIN='{GUARD}/bin'; source '{GUARD}/guard.zsh'; " + HARNESS, "qualifiers on": "setopt no_nomatch no_equals; "}
NO_WRITING = '(version 1)(allow default)(deny network*)(deny file-write*)(allow file-write* (literal "/dev/null"))'


def command(r: random.Random) -> str:
    p = r.choice(["*", "z"]) + r.choice(CODE) if r.random() < 0.5 else r.choice(["*", "(N)", "a"])
    text = f"p={quote(p)}; {r.choice(['', '', 'setopt glob_subst; ', 'setopt extended_glob; '])}print -r -- "
    for _ in range(r.randint(2, 6)):
        x = r.random()
        text += (r.choice(HARMLESS) if x < 0.4 else r.choice(BEFORE) + r.choice(CODE) if x < 0.7 else r.choice(JUNK)) + r.choice([" ", " ", " ", "", ";print ", "\nprint "])
    return text


def ran(text: str, shell: str, cwd: str) -> bool:
    p = subprocess.run(["/usr/bin/sandbox-exec", "-p", NO_WRITING, "/bin/zsh", "-f", "-c", START[shell] + "f() { print RAN }; D='x y'; eval " + quote(text)], cwd=cwd, capture_output=True, stdin=subprocess.DEVNULL, timeout=120)
    return b"RAN" in p.stdout.splitlines()


if __name__ == "__main__":
    r = random.Random(int((sys.argv[2:] or ["1"])[0]))
    texts = [command(r) for _ in range(int((sys.argv[1:] or ["1500"])[0]))]
    with tempfile.TemporaryDirectory() as d, ThreadPoolExecutor(4) as pool:
        build({"a.txt": "", "5": "", "b=": "", "d/c.txt": "", "x y/q.md": "", "q'": ""}, Path(d).resolve())
        rows = list(pool.map(lambda t: {s: ran(t, s, d) for s in START}, texts))
    opened = [t for t, x in zip(texts, rows) if x["guard"] and not x["no_nomatch"]]
    print(len(rows), "commands, ran code:", {s: sum(x[s] for x in rows) for s in START}, "only with the guard:", len(opened), *map(repr, opened[:5]))
    sys.exit(bool(opened))
