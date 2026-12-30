<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/logo.svg">
    <img src="assets/logo-light.svg" alt="Paper Cuts" width="120" height="120">
  </picture>
</p>

# Paper Cuts

Coding agents make small shell mistakes, and the exit code often says everything went fine. Paper Cuts finds these mistakes in an agent's own logs, and its guard for Claude Code makes most of them harmless.

**On 78 later mistakes the guard was never tuned on, the same commands did their job the first time in 71 cases instead of 15.** In a replay of 3,309 real commands that already worked, it changed none.

## Try it

You need a Mac and Claude Code. There is nothing to install and no setting is changed for good:

```
git clone https://github.com/Jeneidi/papercuts
claude --settings "$(python3 papercuts/guard/guard.py settings)"
```

To keep it, copy what `guard.py settings` prints into `~/.claude/settings.json`.

## What the guard does

```
$ cat *.txt *.md 2>/dev/null; echo end        # there is no .md file

without   (eval):1: no matches found: *.md    # the .txt files were never read
          end
with      hello
          end
```

- **When a session starts** it sets one zsh option, `no_nomatch`. A pattern that matches nothing is passed on as typed, as in bash, and no longer drops the whole command. This also covers `--include=*.py` and unquoted web addresses.
- **It adds a `timeout`** for Macs older than macOS 27.3, and the usual tool folders, at the end of the PATH. What works today keeps working the same way.
- **After a command** it tells the agent if zsh refused a part although the exit code says success, or if a pattern ended in a qualifier like `*.txt(N)`. Claude Code switches those off, so such a pattern finds nothing even when the files exist.

It never blocks or rewrites a command. The hook takes under 0.1 seconds.

## Does it work?

I built it on logs up to December 24, 2026 and tested it on mistakes from later sessions. [PLAN.md](PLAN.md) was committed before each test.

**1. The same command, five shells.** One random mistake from each of 78 later sessions, rewritten as a public task by a model that was told nothing about the guard. In 15 of them the real mistake was harmless.

| Shell | Did the job first time | Failed, exit code said success, nobody told |
|---|---:|---:|
| zsh as Claude Code starts it | 15 of 78 (19%) | 48 |
| The Mac's own bash | 65 of 78 (83%) | 3 |
| zsh with only `setopt no_nomatch` | 67 of 78 (86%) | 7 |
| **The guard** | **71 of 78 (91%)** | **1** |

- Guard minus plain zsh: **+72 points (95% interval 62 to 81).**
- Guard minus the one option alone: +5 points (1 to 10). **One line of zsh does most of the work.** The lead comes from 4 `timeout` tasks, which would not fail on macOS 27.3. The notes add the rest: 7 untold failures become 1.

**2. Real commands, run again.** 3,419 later commands of mine that only read files, with writing, network and signals blocked.

| | zsh | bash | The guard |
|---|---:|---:|---:|
| Commands with a shell mistake | 110 | 1 | 1 |
| Working commands whose result changed, of 3,309 | | 130 | **0** |

In 48 of the 110, the guard also showed output that plain zsh had lost. That is 3.2 fewer mistakes per 100 commands (2.1 to 4.6). It put a note on 50 of the 3,309 working commands. I ran those again and sorted the reasons: every one was a real zsh complaint, mostly `cd` into a folder that is gone by now.

**3. Does the mistake reach the user?** Two models started from the mistake and worked on to an answer, 156 tries per side.

| | zsh | The guard | Difference (95% interval) |
|---|---:|---:|---:|
| Commands per task | 2.15 | 1.33 | -0.82 (-1.02 to -0.63) |
| Listed model price per task | 1.33 cents | 0.85 cents | -0.47 (-0.60 to -0.34) |
| Right answers | 97.4% | 100% | +2.6 points (0.6 to 5.1) |

So the usual cost is a wasted step, not a wrong answer: on short tasks the models nearly always notice. Sonnet was right every time either way. All 4 wrong answers were Haiku's.

## What nine weeks of my logs showed

I ran it on 23 GB of my own Claude Code logs from October 21 to December 24, 2026: **130,325 shell commands in 2,915 sessions**.

- **3,342 commands hit a shell mistake**, about 1 in 39.
- **2,973 of those (89%) came back marked as a success.** A later command in the same line worked, so the exit code said everything was fine. An agent that only looks at the exit code would not notice.

| Mistake | Times | Marked as success |
|---|---:|---:|
| A file pattern that matches nothing, which makes zsh drop the whole command | 1,858 | 85% |
| A command that is not installed or not on the PATH | 798 | 96% |
| `timeout`, which macOS did not have until 27.3 | 341 | 92% |
| An unquoted `--include=*.py` | 296 | 97% |

The rest are unquoted web addresses (36) and syntax errors (13).

## What I tried first: notes

I turned the early failures into a 119-word note and tested it on 45 tasks, 270 tries per group.

| Notes given | Tasks done right |
|---|---:|
| None | 92.6% |
| Learned from the logs | 94.4% |
| General advice | 90.7% |

Learned minus none was +1.9 points (-0.4 to 4.1), so the notes are not shown to help. They also age: my note recommends `*.txt(N)`, which Claude Code has since switched off. An early grading of that test was wrong in my favour, and [PLAN.md](PLAN.md) tells how I found it.

The first version of the guard had its own miss. It blocked commands with a qualifier, and on 120 tasks it came out at 107, behind the 110 of the single option. I changed it to a note, counted that set as spent ([results](results-spent-set.json)) and drew the 78 new sessions above.

## How it works

```
agent logs -> mine.py        every shell command and how it ended
           -> causes.py      sorts the failures by cause, from the error text
           -> make_tasks.py  one random mistake per session becomes a public task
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
python3 mine.py ~/.claude/projects private/calls.jsonl
python3 causes.py                                   # your mistakes, counted
python3 replay.py private/calls.jsonl 1000          # what the guard would change for you

python3 check_tasks.py tasks/final.json             # rerun my tests
python3 first_run.py tasks/final.json
python3 agent.py tasks/final.json my-agents.jsonl   # needs Claude Code signed in, about $3.40
```

## Limits

- One person's logs, one Mac, one coding agent, and only zsh. If your shell is already bash, you do not need this.
- A model wrote the tasks from my logs and judged which mistakes were harmless. It has seen the real command, but its judgement can be off. The replay does not depend on it.
- With the guard, `cat *.log > all.txt` empties `all.txt` when no log exists, as bash does. Plain zsh would have stopped first. In my logs about 2% of these mistakes wrote to a file that way, and the replay cannot test them because it blocks writing.
- A tool that is not installed stays missing. The agent is only told.
- Mistakes are found by their error text. One that prints nothing is not counted.

## License

MIT
