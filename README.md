<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/logo.svg">
    <img src="assets/logo-light.svg" alt="Paper Cuts" width="120" height="120">
  </picture>
</p>

# Paper Cuts

Coding agents make small shell mistakes, and the exit code often says everything went fine. Paper Cuts finds these mistakes in an agent's own logs, and its guard for Claude Code makes most of them harmless.

**I took 78 commands that had gone wrong in my logs and ran them again. With the guard 67 do their job the first time, without it 23, and with the best one-line fix 50.** Weighted by how often each kind of mistake really happens, that is 87%, 31% and 71%. In a replay of 2,715 real commands that worked, the guard changed none.

## Try it

You need a Mac and Claude Code. There is nothing to install and no setting is changed for good:

```
git clone https://github.com/Jeneidi/papercuts
claude --settings "$(python3 papercuts/guard/guard.py settings)"
```

To keep it, copy what `guard.py settings` prints into `~/.claude/settings.json`.

## What the guard does

```
$ sed -i 's/hello/bye/' a.txt; cat a.txt       # how Linux writes it

without   sed: 1: "a.txt": command a expects \ followed by text
          hello                                # nothing was changed, and the exit code is 0
with      bye
```

- **A pattern that matches nothing** is passed on as typed, as in bash. Plain zsh drops the whole command. This is one line, `setopt no_nomatch`, and it also covers `--include=*.py` and unquoted web addresses.
- **Linux options on the Mac's own tools** work: `head -n -1`, `cat -A`, `ls --time-style`, `sed -i 's/a/b/' file`.
- **A command kept in a variable** is split into words: `AB="tool --session s"; $AB open`. A path with a space stays whole.
- **Missing tools:** the usual tool folders go at the end of the PATH, and a `timeout` for Macs older than macOS 27.3.
- **Glob qualifiers** such as `*.txt(N)` work again. Claude Code switches them off, because some of them run code: `*(e:'command':)`. They stay off for the command. The guard only looks up single words that end in a sorting or filtering one, each in its own function. `tests/fuzz_qualifiers.py` tries thousands of random mixes to break that.
- **After a command** it tells the agent if the output holds a shell error although the exit code says success.

It reads the command, but never blocks or rewrites it. `head`, `cat`, `ls` and `sed` are replaced only if a Linux option stands behind them, and variables are split only if the command stores a command or options in one. That adds about 2 ms to a command, and the check after it takes about 35 ms.

## Does it work?

I built it on Claude Code logs up to December 24, 2026. [PLAN.md](PLAN.md) was committed before each test. All intervals are 95% and draw whole conversations, since mistakes of one conversation are alike.

**1. The same command in five shells.** 78 random mistakes from after December 24, at most three from each of 34 conversations, half of them never used in an earlier test. The guard was frozen before they were drawn. A model that was told nothing about the guard rewrote each one as a public task. In 23 of them the real mistake was harmless, so plain zsh passes those.

| Shell | Did the job first time | In the real mix of mistakes | Correct commands it breaks |
|---|---:|---:|---:|
| zsh as Claude Code starts it | 23 of 78 | 31% | 0 |
| The Mac's own bash | 52 of 78 | 72% | 2 |
| zsh with only `setopt no_nomatch` | 50 of 78 | 71% | 0 |
| The same, with the Linux tools installed (coreutils 9.12, sed 4.10) | 63 of 78 | 82% | 3 |
| **The guard** | **67 of 78** | **87%** | **0** |

A few per conversation favour rare mistakes, so the third column weighs each kind by its share of all 503 mistakes since December 24. There the guard is ahead of the one line by **16 points (10 to 20)** and of the Linux tools by 5 (1 to 9). This was the planned measure. On the 34 tasks from conversations I had never used, the guard and the Linux tools tie at 29, and the one line passes 18.

| Kind of mistake | In the logs | zsh | One line | The guard |
|---|---:|---:|---:|---:|
| A file pattern that matches nothing | 254 | 21 of 36 | 34 | 35 |
| An unquoted `--include=*.py` or web address | 110 | 0 of 14 | 14 | 14 |
| A Linux option the Mac's tool does not have | 51 | 2 of 13 | 2 | 13 |
| A tool missing from the PATH | 48 | 0 of 7 | 0 | 0 |
| Quoting or syntax | 16 | 0 of 4 | 0 | 1 |
| A command kept in a variable | 12 | 0 of 2 | 0 | 2 |
| `timeout` (macOS has it since 27.3) | 12 | 0 of 2 | 0 | 2 |

**The larger set before it** has 118 tasks: 73 from Claude Code after December 24, and 45 from Codex, a second agent whose logs I had not used to build anything. The guard passes 98, the one line 70 and the Linux tools 89. Weighted, that is 90%, 79% and 83%, a lead of 11 points (8 to 14) over the one line. I added that weighting after I saw the result. It lowers the lead from 24 to 11 points, and raises the guard's own share from 83% to 90%.

- 28 of the 45 Codex tasks are from December 16 to 24, so they are not later than the logs I built on. Without them it is 76 against 50 of 90, weighted 89% against 78%, +11 points (7 to 14).
- On the Codex tasks alone the lead is not clear: 35 against 32 of 45, +7 points (0 to 14). Codex rarely uses Linux options.
- After this set a review found that the guard could switch on a qualifier that runs code. I changed that part, so I drew the 78 new tasks. Run again with the new guard, none of the verdicts on the 118 changed.

**2. Real commands, run again.** 2,803 random commands of both agents, all from after December 24, that only read files. Writing, network and signals were blocked.

| | zsh | bash | One line | Linux tools | The guard |
|---|---:|---:|---:|---:|---:|
| Commands with a shell mistake | 88 | 18 | 14 | 1 | **1** |
| Working commands whose output changed, of 2,715 | | 90 | 0 | 880 | **0** |

Per 100 commands that is 3.1 fewer mistakes than plain zsh (1.8 to 4.4), and 0.5 fewer than the one line (0.2 to 0.8). Many of the 880 are only a different layout. The guard put a note on 35 working commands.

**3. What the mistake costs.** Two models started from the mistake and worked on to an answer, one task per conversation of the larger set, 166 tries per shell. The guard was the version before its last change.

| | zsh | One line | The guard | Guard minus one line |
|---|---:|---:|---:|---:|
| Commands per task | 2.08 | 1.78 | 1.46 | -0.32 (-0.46 to -0.18) |
| In the real mix of mistakes | 2.13 | 1.62 | 1.47 | -0.15 (-0.32 to 0.06) |
| Right answers | 96.4% | 95.8% | 98.2% | +2.4 points (0.0 to 5.4) |

The usual cost is a wasted step, not a wrong answer. The error text is nearly always in the output, and the models notice it. Against plain zsh the guard saves 0.66 commands per mistake (0.45 to 0.84) in the real mix. Against the one line that saving is not clear.

## What nine weeks of my logs showed

I ran it on 23 GB of my own Claude Code logs from October 21 to December 24, 2026: **130,325 shell commands in 2,915 sessions**.

- **4,241 commands hit a shell mistake**, about 1 in 31.
- **3,274 of those (77%) came back marked as a success.** A later command in the same line worked, so the exit code said everything was fine.

| Mistake | Times | Marked as success |
|---|---:|---:|
| A file pattern that matches nothing, which makes zsh drop the whole command | 1,857 | 85% |
| A command that is not on the PATH (723 of them one tool of mine) | 768 | 97% |
| A word that starts with `=`, such as `echo ===`. Claude Code has fixed this one since | 568 | 4% |
| `timeout`, which macOS did not have until 27.3 | 341 | 92% |
| A Linux option that the Mac's own tool does not have | 326 | 84% |
| An unquoted `--include=*.py` | 296 | 97% |

The rest are unquoted web addresses (36), commands kept in a variable (36) and syntax errors (13).

## What I tried first: notes

I turned the early failures into a 119-word note and tested it on 45 tasks, 270 tries per group.

| Notes given | Tasks done right |
|---|---:|
| None | 92.6% |
| Learned from the logs | 94.4% |
| General advice | 90.7% |

Learned minus none was +1.9 points (-0.4 to 4.1), so the notes are not shown to help. They also age: my note recommends `*.txt(N)`, which Claude Code has since switched off. An early grading of that test was wrong in my favour, and [PLAN.md](PLAN.md) tells how I found it.

Two still earlier versions of the guard did not beat `setopt no_nomatch` alone. The first blocked commands and came out behind it, 107 against 110 of 120. The second led 71 to 67 of 78, but those 78 log files came from only 16 conversations, and with whole conversations drawn the lead was 0 to 14 points. Both sets count as spent ([results](results-spent-sets.json)). What the one line cannot fix came from sorting the error texts again.

## How it works

```
agent logs -> mine.py        every shell command and how it ended
           -> causes.py      sorts the failures by cause, from the error text
           -> make_tasks.py  random mistakes become public tasks, a few per conversation at most
           -> first_run.py   the same command in five shells
           -> agent.py       a model carries on from the mistake
           -> replay.py      your own read-only commands, with and without the guard
```

- **Success means the right output,** never the exit code, since that is the problem being studied.
- **Every task is checked by running it.** The right command must pass, and the mistake must show the logged error.
- **Commands from a model are untrusted.** Each runs in a macOS sandbox with no network and no access to my home folder. Time, output, disk use and the number of processes are limited, and anything it leaves running is killed.

## Run it on your own logs

Python 3.11 or newer, nothing to install. Everything private stays in `private/`.

```
python3 mine.py ~/.claude/projects private/calls.jsonl     # or ~/.codex/sessions
python3 causes.py                                   # your mistakes, counted
python3 replay.py private/calls.jsonl 1000          # what the guard would change for you

python3 check_tasks.py tasks/last.json              # rerun my tests, held-out.json is the larger set
python3 first_run.py tasks/last.json                # GNU_TOOLS=<folder with bin/> adds the Linux tools
python3 agent.py tasks/held-out.json my-agents.jsonl   # needs Claude Code signed in, about $5
```

## Limits

- One person's logs, one Mac, and only zsh. Codex's mistakes are in the test, but the guard is only set up and checked for Claude Code.
- A model wrote the tasks from my logs and judged which mistakes were harmless. It has seen the real command, but its judgement can be off. The replay does not depend on it.
- A tool that is not installed stays missing. In nine weeks nearly all my missing-tool mistakes were one tool in a folder that the guard adds to the PATH. In the last test all 7 were not installed, so it helped with none.
- Linux options work when you type the tool in a command, not inside `xargs`, `find -exec` or a script, and only the ones listed above.
- Text that starts with an option and is kept in a variable is split when used without quotes, as in bash: `D="-old name"; mkdir -- $D` makes two folders. `sed -i -e ...` leaves no backup copy, as on Linux.
- With the guard, `cat *.log > all.txt` empties `all.txt` when no log exists, as bash does. Plain zsh would have stopped first. In my logs about 2% of these mistakes wrote to a file that way, and the replay cannot test them because it blocks writing.
- Mistakes are found by their error text. One that prints nothing is not counted. I look for error text thrown away with `2>/dev/null` only in the replay.
- Some replayed commands were also in my earlier replays. The guard was never changed because of a replay.

## License

MIT
