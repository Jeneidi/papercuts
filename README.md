<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/logo.svg">
    <img src="assets/logo-light.svg" alt="Paper Cuts" width="120" height="120">
  </picture>
</p>

# Paper Cuts

Coding agents make small shell mistakes and carry on as if nothing happened. Paper Cuts reads an agent's own logs, finds those mistakes, and tests whether notes learned from them prevent the next ones.

## What nine weeks of my logs showed

I ran it on 23 GB of my own Claude Code logs from October 21 to December 24, 2026: **130,325 shell commands in 2,915 sessions**.

- **3,342 commands hit a shell mistake**, about 1 in 39.
- **2,973 of those (89%) came back marked as a success.** A later command in the same line worked, so the exit code said everything was fine. An agent that trusts exit codes never notices.

| Mistake | Times | Marked as success |
|---|---:|---:|
| A file pattern that matches nothing, which makes zsh drop the whole command | 1,858 | 85% |
| A command that is not installed or not on the PATH | 798 | 96% |
| `timeout`, which macOS does not have | 341 | 92% |
| An unquoted `--include=*.py` | 296 | 97% |

The rest are unquoted web addresses (36) and syntax errors (13).

## Did notes from the logs help? Not beyond giving no notes at all

I turned the early failures into a 119-word note, and later ones into 45 new tasks. Two models wrote one command per task, 3 times, with the learned note, with general advice of about the same length, or with nothing.

| Notes given | Tasks done right (270 tries each) | Shell mistakes |
|---|---:|---:|
| None | 92.6% | 3 |
| Learned from the logs | 94.4% | 1 |
| General advice | 90.7% | 7 |

- **Learned minus none: +1.9 points (-0.4 to 4.1).** The 95% interval includes zero, so the notes are not shown to help.
- Learned minus general advice, the main comparison in the plan: +3.7 (0.7 to 7.0). It just clears zero, and I would not lean on it. An earlier grading of the same answers gave +3.0 (-0.4 to 6.7), so about two answers out of 540 decide it. General advice scored lowest of the three.
- Without any notes, the models made a shell mistake in only 3 of 270 tries, on tasks picked because an agent once got them wrong. They seem to know the rule when they write one fresh command. The logs come from long, busy sessions, and this test does not reproduce those.

**What I would do with this:** make the harness catch the mistake instead of asking the model to remember. The error text is easy to match, even when the exit code says success. I have not tested that yet.

### A mistake of my own

My first grading said the learned notes won by 7.0 points (3.3 to 11.1). It was wrong. Claude Code tells a model the path of its working folder, some answers used that path, and my sandbox had already deleted it. 61 answers failed for that reason, unevenly across the three groups. I fixed the paths and graded the same saved answers again. The win shrank to +3.0 (-0.4 to 6.7).

That second grading had a smaller problem. Some answers need a 4-second limit, and on a busy Mac a right answer could miss it. So the final grading runs every answer three times and takes the majority: 806 of 810 answers gave the same result all three times. I chose this before seeing what it did to the numbers. The [first](results-first-grading.json) and [final](results.json) gradings are both here.

## How it works

```
agent logs -> mine.py    every shell command and how it ended
           -> causes.py  sorts the failures by cause, from the error text
early failures -> notes  written by an agent that never sees the later ones
later failures -> tasks  written by an agent that never sees the notes
           -> try.py     asks each model for one command per task
           -> grade.py   runs each command in a locked folder and checks the output
```

- **Success means the right output.** The exit code is not trusted, since that is the problem being studied. The check reads what was printed, not how it was made. So I looked for answers that just print the expected text: no passing answer contains all of it.
- **Every task is checked first.** The right command must pass and the original mistake must fail for the reason the logs gave.
- **Commands from a model are untrusted.** Each runs in a macOS sandbox with no network and no access to my home folder, other disks or temporary files. It cannot stop my other programs. Time, output, disk use and the number of processes are limited, and anything it leaves running is killed.
- **The plan came first.** [PLAN.md](PLAN.md) was committed before any note, task or model call. Everything that changed later is listed in it.

## Run it

You need macOS and Python 3.11 or newer. There is nothing to install. `try.py` also needs [Claude Code](https://claude.com/claude-code) signed in.

```
python3 mine.py ~/.claude/projects    # your own logs, results stay in private/
python3 causes.py

python3 check_tasks.py tasks/late.json
python3 try.py tasks/late.json my-tries.jsonl
python3 grade.py tasks/late.json tries.jsonl    # regrade the published answers
```

## Limits

- One person's logs, on one Mac, from one coding agent. Yours will differ, which is why the tool runs on your logs.
- Causes are matched from error text. A mistake that prints nothing is not counted, so the real number is higher.
- The logs are private. Only the counts, the rewritten tasks, and the test results are published.
- 45 tasks can only show a fairly large effect. A small real gain could be hiding in that interval.

## License

MIT
