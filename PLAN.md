# Plan

Written and committed before any note, test or model call existed.

## Question

A coding agent's logs show the same small shell mistakes again and again. Can a short set of notes, learned from the logs, stop them on tasks the notes have never seen?

## Data

Five weeks of my own Claude Code logs. `mine.py` reads them, `causes.py` sorts the shell mistakes. The logs are private. Only the counts in `causes.json` are published.

Three causes go into the test, because they can happen to anyone on a Mac: a file pattern that matches nothing, an unquoted `--include=*.py`, and `timeout`, which macOS does not have. Commands missing from my own PATH are left out, because they are about my machine.

## Split by date

- **Before December 10, 2026:** 45 random failures. The notes are written from these.
- **From December 10, 2026:** 45 random failures, 24 pattern, 11 include, 10 timeout. Each becomes a test: a neutral task, made-up files, a right command, and the original kind of mistake. Private names and content are replaced.

One agent writes the notes and never sees the later failures. Another writes the tests and never sees the notes. `check_tasks.py` runs both commands of every test: the right one must pass and the mistake must fail, for the reason the logs gave.

The tasks are chosen because an agent once failed on something like them. So the failure rate here is much higher than in daily work. It measures whether notes help, not how often agents fail.

## Arms

1. **none:** no notes.
2. **learned:** the notes from the logs, at most 120 words.
3. **generic:** general advice of the same length (quote carefully, check that files exist, prefer portable commands). This shows whether any notes would have done the job.

`claude-sonnet-5-6` and `claude-haiku-5-5`, 3 tries each per test.

## Score

A try **passes** if the output holds what the task asked for. It is run once, in a sandbox with no network and no access to my files. Also counted: whether the shell mistake appears, and whether it appears while the exit code still says success.

Main comparison: learned minus generic, pass rate, both models together. Then learned minus none. 95% intervals from 10,000 bootstrap samples of whole tests. A difference counts as shown only if the interval excludes zero. If the notes do not beat generic advice, the README leads with that.

## Changes after freezing

Before any model call:

- The sandbox now lets zsh write its temporary file for a heredoc inside the test folder. Without that, a correct answer using a heredoc failed.
- Asking and grading are two steps (`try.py`, `grade.py`), so that a busy machine cannot make an answer time out unnoticed. Grading runs every saved command again from scratch.
