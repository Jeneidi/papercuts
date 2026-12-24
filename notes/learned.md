The shell is macOS zsh, not Linux bash.

- An unquoted pattern with no match is an error: the command never runs, `2>/dev/null` does not hide it, and a `for` loop aborts the whole line.
  - Files that may not exist: `find dir -maxdepth 1 -name 'log*' 2>/dev/null`, not `ls dir/log*`.
  - Loops and `rm -f`: add `(N)` to every pattern: `for f in dir/*.txt(N); do ...; done`. Never `ls *.x(N)`: no match lists the current folder.
- Quote patterns meant for the program: `grep -rn foo --include='*.py' src`, `-o 'name.%(ext)s'`.
- `timeout` and `gtimeout` do not exist. Drop them, or use:
  `perl -e 'alarm shift; exec @ARGV or exit 127' 60 cmd args` (exit 142 means timed out).
