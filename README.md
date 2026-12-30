<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/logo.svg">
    <img src="assets/logo-light.svg" alt="Paper Cuts" width="120" height="120">
  </picture>
</p>

# Paper Cuts

Coding agents make small shell mistakes, and the exit code often says everything went fine. Paper Cuts finds these mistakes in an agent's own logs, and its guard for Claude Code makes most of them harmless.

**I rebuilt 68 commands that had gone wrong in my own logs as small public tasks, and ran each one in every shell.** With each kind of mistake weighted by how often it happens in normal work, the share that does its job the first time is:

| Plain zsh, as Claude Code starts it | Best one-line fix, `setopt no_nomatch` | The guard |
|---:|---:|---:|
| 41% | 79% | **85%** |

Most of the gain comes from that one line, which the guard includes. The guard adds 6 points (95% interval 2 to 9) and changed none of 2,684 real commands that already worked.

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
- **A command kept in a variable** is split into words: `AB="tool --session s"; $AB open`. A path with a space stays whole, and so does text that is only printed.
- **Missing tools:** the usual tool folders go at the end of the PATH, and a `timeout` for Macs older than macOS 27.3.
- **Glob qualifiers** such as `*.txt(N)` work again. Claude Code switches them off, because some of them run code: `*(e:'command':)`. They stay off for the command. The guard only looks up single words that end in a sorting or filtering one, each in its own function. `tests/fuzz_qualifiers.py` tries thousands of random mixes to break that.
- **After a command** it tells the agent if the output holds a shell error although the exit code says success.

It reads the command, but never blocks or rewrites it. `head`, `cat`, `ls` and `sed` are replaced only if a Linux option stands behind them, and variables are split only if the command stores a command or options in one. That adds about 2 ms to a command, about 40 ms to one of over 15,000 characters, and the check after it takes about 35 ms.

## Does it work?

I built it on Claude Code logs up to December 24, 2026, and tested it on later ones. [PLAN.md](PLAN.md) was committed before each test. All intervals are 95% and draw whole conversations, since mistakes of one conversation are alike.

**1. The same command in five shells.** 68 random mistakes from normal work after December 24, at most 8 from each of 14 conversations. None was in an earlier test, though 12 of the conversations had given other mistakes to one. The guard was frozen before they were drawn. A model that was told nothing about the guard rewrote each one with made-up files. In 23 of them the real mistake was harmless, so plain zsh passes those.

| Shell | Did the job first time | In the real mix of mistakes | Correct commands it breaks |
|---|---:|---:|---:|
| zsh as Claude Code starts it | 23 of 68 | 41% | 0 |
| The Mac's own bash | 46 of 68 | 79% | 3 |
| zsh with only `setopt no_nomatch` | 45 of 68 | 79% | 0 |
| The same, with the Linux tools installed (coreutils 9.12, sed 4.10) | 44 of 68 | 77% | 2 |
| **The guard** | **51 of 68** | **85%** | **0** |

The third column weighs each kind by its share of the 443 mistakes of normal work since December 24. This was the planned measure. There the guard is ahead of the one line by **6 points (2 to 9)**, of bash by 7 (1 to 12) and of the Linux tools by 8 (0.4 to 13). Without the missing tools, which say most about my own Mac, the lead over the one line is 5 points (0 to 9), so not clear.

| Kind of mistake | In the logs | zsh | One line | The guard |
|---|---:|---:|---:|---:|
| A file pattern that matches nothing | 242 | 22 of 33 | 30 | 31 |
| An unquoted `--include=*.py` or web address | 108 | 0 of 15 | 14 | 14 |
| A tool missing from the PATH | 47 | 0 of 16 | 0 | 2 |
| A command kept in a variable | 13 | 0 of 3 | 0 | 3 |
| A Linux option the Mac's tool does not have | 12 | 1 of 1 | 1 | 1 |

So this set says almost nothing about Linux options, and nothing about `timeout` (12 in the logs) and broken quoting (9), which are left out of the weights: no unused ones were left. 14 of the 16 missing tools were not installed at all, and no shell setting can fix that.

**The two sets before it,** with an almost identical guard, include benchmark jobs: Claude Haiku on the test jobs of another project of mine. Those hold most of the Linux options, which the one line cannot fix, so I show the result with their share in the weights and without it.

| Set | Mix of mistakes | One line | Linux tools | The guard | Guard minus one line |
|---|---|---:|---:|---:|---:|
| 77 tasks, 35 from benchmark jobs | normal work | 78% | 84% | 87% | +9 (3 to 11) |
| | benchmark jobs included | 73% | 84% | 87% | +14 (9 to 18) |
| 116 tasks, 34 from benchmark jobs | normal work | 81% | 83% | 89% | +9 (5 to 11) |
| | benchmark jobs included | 79% | 83% | 90% | +11 (8 to 14) |

- Counting only the tasks from normal work, the guard passes 37 and the one line 32 of 42, and 66 against 55 of 82.
- On the 77 tasks the lead over the Linux tools is not shown: +3 points (0 to 5). The guard's advantage there is that nothing has to be installed, and that it leaves working commands alone (next test).
- These sets were 78 and 118 tasks at first. A review found that 3 of them came from commands typed to test this guard. I took them out and counted the saved runs again. Before that I had reported a lead of 16 points on the 78.
- 45 of the 116 are from Codex, a second agent. On those alone the lead is not clear: 35 against 32, +7 points (0 to 14). 28 of them are from December 16 to 24, so not later than the logs I built on.
- After these tests I made the guard do a little less (the limits on variables below). Run again with it, none of the 386 verdicts on both sets changed.

**2. Real commands, run again.** 2,826 random commands from normal work after December 24 that only read files. Writing, network and signals were blocked.

| | zsh | bash | One line | Linux tools | The guard |
|---|---:|---:|---:|---:|---:|
| Commands with a shell mistake | 142 | 13 | 6 | 2 | 3 |
| Working commands whose output changed, of 2,684 | | 157 | 0 | 637 | **0** |

Per 100 commands that is 4.9 fewer mistakes than plain zsh (3.4 to 6.3). Against the one line it is only 0.1 fewer (0.0 to 0.2), so there the lead is not shown. Many of the 637 are only a different layout. The guard put a note on 53 working commands.

**3. What the mistake costs.** Two models started from the mistake and worked on to an answer, one task per conversation of the 116, 162 tries per shell. The guard was an earlier version.

| | zsh | One line | The guard | Guard minus one line |
|---|---:|---:|---:|---:|
| Commands per task | 2.07 | 1.80 | 1.47 | -0.33 (-0.47 to -0.19) |
| In the mix of normal work | 2.13 | 1.62 | 1.49 | -0.13 (-0.31 to 0.09) |
| Right answers | 96.3% | 95.7% | 98.1% | +2.5 points (0.0 to 5.6) |

The usual cost is a wasted step, not a wrong answer. The error text is nearly always in the output, and the models notice it. Against plain zsh the guard saves 0.64 commands per mistake (0.43 to 0.84) in the mix of normal work. Against the one line that saving is not clear.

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

python3 check_tasks.py tasks/work.json              # rerun my tests, last.json and held-out.json are the older sets
python3 first_run.py tasks/work.json                # GNU_TOOLS=<folder with bin/> adds the Linux tools
python3 agent.py tasks/held-out.json my-agents.jsonl   # needs Claude Code signed in, about $5
```

## Limits

- One person's logs, one Mac, and only zsh. Codex's mistakes are in the test, but the guard is only set up and checked for Claude Code.
- A model wrote the tasks from my logs and judged which mistakes were harmless. It has seen the real command, but its judgement can be off. The replay does not depend on it.
- A tool that is not installed stays missing. In nine weeks nearly all my missing-tool mistakes were one tool in a folder that the guard adds to the PATH. In the last test it helped with 2 of 16.
- Linux options work when you type the tool in a command, not inside `xargs`, `find -exec` or a script, and only the ones listed above.
- Options kept in a variable are split when used without quotes, as in bash, unless they are only printed or follow `--`. `sed -i -e ...` leaves no backup copy, as on Linux.
- The search for commands kept in a variable reads the first 20,000 characters and 20 variables of a command.
- With the guard, `cat *.log > all.txt` empties `all.txt` when no log exists, as bash does. Plain zsh would have stopped first. In my logs about 2% of these mistakes wrote to a file that way, and the replay cannot test them because it blocks writing.
- Mistakes are found by their error text. One that prints nothing is not counted. I look for error text thrown away with `2>/dev/null` only in the replay.
- Some replayed commands were also in my earlier replays. The guard was never changed because of a replay.

## License

MIT
