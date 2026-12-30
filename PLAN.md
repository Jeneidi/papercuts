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

After the first scoring:

- **The first grading was wrong, and it flattered the notes.** Claude Code tells a model which folder it is in and where its scratch folder is. Some answers used those paths. They no longer existed at grading, so 61 answers failed for a reason that had nothing to do with the notes. The first grading had learned minus generic at +7.0 (3.3 to 11.1). It is kept in `results-first-grading.json`.
- `shell.py` now points those paths, and `mktemp`, at the test's own folders. The same 810 saved answers were graded again. No model was asked anything new. That second grading gave +3.0 (-0.4 to 6.7).
- Some answers with a 4-second limit passed or failed depending on how busy the Mac was. `grade.py` now runs each answer three times and the majority decides, instead of once as planned. This was decided before its result was known. 806 of 810 answers agreed all three times. The final difference is +3.7 (0.7 to 7.0) against general advice and +1.9 (-0.4 to 4.1) against no notes.
- The plan says five weeks of logs. They cover October 21 to December 24, 2026, which is just over nine.
- After a security review, the sandbox also closes other programs' temporary files, limits output and disk use, and kills anything a command leaves running. I graded all 810 saved answers again with it: no verdict changed.

# Second plan: a guard instead of notes

Written December 30, 2026, before any later mistake was read, turned into a task or run.

## Question

The notes were not shown to help. Can the shell itself stop these mistakes, with nothing for the model to remember?

**The guard** (`guard/`) is three small hooks for Claude Code. At the start of a session it sets one zsh option, `no_nomatch`, so a pattern without a match is passed on as typed instead of dropping the command. It adds the usual tool folders and a small `timeout` to the end of the PATH. Before a command it stops a glob qualifier such as `*.txt(N)`, which Claude Code's shell has switched off. After a command it tells the agent when part of it was refused although the exit code says success.

## Split by date

- **Development: up to December 24, 2026, 13:06 UTC.** 124,628 commands still in my logs, the 45 old tasks, 23 trial tasks and a trial replay of 1,500 commands. The guard was built and tuned on these.
- **Final: after that, up to December 29, 19:14 UTC.** 19,862 commands. So far I have only counted them: 391 shell mistakes by cause, and commands per day. None has been read. Commands from work on this project are taken out.

## Three final tests

1. **First run (primary).** One mistake is drawn at random from each of 120 later sessions, leaving out tools missing from my own PATH. A model that is told nothing about the guard rewrites each as a public task and says whether the real mistake was harmless. `check_tasks.py` runs both commands of every task. Then the logged mistake runs in five shells. Measure: the share that prints what the task asked for the first time.
2. **Replay.** Up to 3,000 real later commands that only read files run again on my Mac, with writing, network and signals blocked. Measure: shell mistakes per 100 commands, and how many commands that worked before change at all. Only counts leave my Mac.
3. **Agents.** Haiku and Sonnet get each task with the logged mistake as their first command and carry on until they answer. Measure: right answers, and commands needed.

Rivals in test 1: `setopt no_nomatch` alone, the guard's `timeout` alone, and the Mac's own bash. Plain zsh is started with the options Claude Code 2.1.285 sets.

## What counts as a win

- First run: guard minus plain zsh, the 95% interval stays above +20 points.
- Replay: at most 5 in 1,000 of the commands that worked before change.
- Agents: fewer commands per task, interval below zero, and right answers not more than 3 points lower.

Intervals draw whole tasks or whole sessions 10,000 times. Trial results on development data: first run 10 of 23 in plain zsh and 23 of 23 with the guard; replay 74 mistakes to 0, with 0 of 1,327 working commands changed; Haiku was right 45 of 45 times either way, but needed 2.4 commands instead of 1.2. So I expect the gain to be fewer wasted steps, not more right answers.

Listed price at most $20 in total, about $1.50 of it spent on the trials.

## Changes to the test bench

- macOS 27.3 now has its own `timeout`. The sandbox hides it, since older versions do not. The guard's one is only used when there is no other.
- When the sandbox stops a command, the code is now -1. It was 124, which is also what `timeout` returns.
- `grade.py` still grades the old answers in the old shell.

## The first final set is spent. A new one is drawn

Written December 30, 2026, after the first later set and before the second.

**What the first set showed** (120 tasks, `tasks/later.json`, numbers in `results-spent-set.json`): the logged mistake did its job first time in 35 of 120 tasks in plain zsh and 107 with the guard, +60 points (51 to 69). But `setopt no_nomatch` alone did 110. The guard lost because it blocked every command with a glob qualifier, and several of those would have worked anyway.

**What I changed.** The guard no longer blocks anything. The command runs, and if it held a qualifier the agent is told afterwards that this pattern matched nothing. It also no longer overlooks a qualifier when the command itself switches them off. Nothing else about the guard changed. The task writer is now told that qualifiers are off, so it stops adding its own option for that. I stopped the agent test after 74 tasks to save its cost for the new set.

**The new final set.** Every later session with a shell mistake that was not in the first draw: 78 sessions, up to December 29, 23:53 UTC, one random mistake each. I have only counted them. The change was chosen after seeing the first set, so only this one counts.

**Replay.** The first one tried 3,000 later commands: 100 shell mistakes in plain zsh, 5 with the guard, and 0 of 2,743 working commands changed. I looked at one of the 5: my test had left `/sbin` out of the PATH, so `md5` was missing in every shell. That is fixed, and the replay runs again on all later commands, with the newest ones added. The part of the guard it tests has not changed.

**The win rules stay the same.** One is added: guard minus `no_nomatch` alone is shown next to the result, whatever it is. I expect a small lead or none, because nearly all of the gain comes from that one option.

## Result of the second final set

Added December 30, 2026, after the runs. Nothing about the guard changed after them.

- **First run:** 15 of 78 in plain zsh, 71 of 78 with the guard: +72 points (62 to 81). Win. Guard minus `no_nomatch` alone: +5 points (1 to 10), all of it from 4 `timeout` tasks.
- **Replay:** 110 shell mistakes to 1 in 3,419 commands, and 0 of 3,309 working commands changed. Win. About 3,000 of these commands were also in the first replay.
- **Agents:** 2.15 commands per task to 1.33, a difference of -0.82 (-1.02 to -0.63). Right answers 97.4% to 100%, +2.6 points (0.6 to 5.1). Win.
- The user name in saved `ls -l` output was replaced with `user`.
- Listed price of all model calls: about $17, of which about $3.50 is an estimate for one run of the task writer that I stopped before it saved anything.

# Third plan: fix what one zsh option cannot

Written December 30, 2026, after a review of the second result and before any task of the new set existed.

## What the review found

- `setopt no_nomatch` alone did as well as the guard, or nearly, in all three tests. I had shown it in only one.
- My 78 "sessions" were log files. 71 of them belonged to subagents, and all 78 came from 16 conversations. Drawing whole conversations, the lead of the guard over that one line was +5 points (0 to 14), so it was not shown.
- "Nobody told" was wrong. In all 48 cases the error text of zsh was in the output.
- Tools missing from the PATH were left out of the test, and the README did not say so.

## What I changed in the guard, on development logs only (up to December 24, 13:06 UTC)

I sorted the error texts again and found mistakes my list had missed: options that only the Linux (GNU) tools have (318, such as `head -n -1`, `cat -A`, `sed -i 's/a/b/' file`, `ls --time-style`), a whole command kept in a variable (36), and words that start with `=` (544, which Claude Code 2.1.285 has since fixed itself). The guard now also

1. makes those GNU options of `head`, `cat`, `ls` and `sed` work, only when the command uses them,
2. splits a variable that holds a command or options, as bash does, and leaves a path with a space alone,
3. switches glob qualifiers back on for one command, if it holds only harmless ones.

On 28 trial tasks from the development logs: plain zsh 7, `no_nomatch` 9, bash 14, `no_nomatch` plus GNU tools 17, guard 26.

## The new final set

- **Where from:** every later Claude Code conversation, and all my Codex logs, a second agent whose logs I had not used at all. I have only counted their mistakes by cause.
- **Which:** at most two random mistakes per conversation, and none that was in an earlier set. Tools missing from the PATH are in. Only words starting with `=` are out, since that mistake can no longer happen.
- A task says if its conversation gave something to an earlier set, and which agent it is from.
- For a missing tool the task writer is told whether the tool is on my Mac and in which folder. It is still told nothing about the guard.

## Tests

1. **First run (primary).** Each logged mistake once in plain zsh, bash, zsh with `no_nomatch`, zsh with `no_nomatch` and the GNU tools first on the PATH (coreutils 9.12 and sed 4.10 from conda-forge), and the guard.
2. **Replay.** 3,000 random later read-only commands of both agents, in the same shells. A mistake whose error text the command threw away is now looked for in every shell, not only in zsh.
3. **Agents.** Haiku and Sonnet, one task per conversation, with plain zsh, `no_nomatch` alone and the guard.

Error text in the output is looked for in the same way in every shell. All intervals draw whole conversations 10,000 times.

## What counts as a win

- First run: guard minus `no_nomatch` alone, the interval stays above zero. The same against the best of the four rivals.
- Replay: fewer mistakes left than with `no_nomatch`, interval below zero, and at most 5 in 1,000 working commands changed.
- Agents: fewer commands than with `no_nomatch`, interval below zero. If it includes zero, the README says that this is not shown.

Listed price at most $20 on top of the $17 before.

## Result of the third final set

Added December 30, 2026, after the runs. The guard is the one of commit 70bd9d6, frozen before the draw.

- **The draw:** 521 mistakes in 85 conversations (450 after December 24; the other 71 are Codex mistakes from December 15 to 24, which this section first called "later" too), 121 drawn, 118 fair tasks from 83 conversations (73 from Claude Code, 45 from Codex). 80 of them are from conversations that gave nothing to an earlier set. For 3 the writer found no fair task in three attempts.
- **First run:** zsh 42, `no_nomatch` 70, bash 73, `no_nomatch` plus GNU tools 89, guard 98 of 118. Guard minus `no_nomatch` +24 points (16 to 32), minus the best rival +8 (3 to 13). Win.
- **Weighted.** At most two per conversation gives rare mistakes more room than they have in the logs: Linux options are 31 of the 118 tasks but 39 of the 521 mistakes. I saw this in the result, so I added a second reading that weighs each kind by its share of the 521. It makes the lead smaller: +11 points (8 to 14) over `no_nomatch`, +6 (3 to 10) over the GNU tools. The README leads with it. Without missing tools and `timeout`, which say most about my Mac and older ones, it is +7 (4 to 9).
- **Only conversations that gave nothing before (80 tasks):** guard 65, `no_nomatch` 45, GNU tools 62. Guard minus `no_nomatch` +25 (16 to 35), minus the GNU tools +4 (0 to 8). **Only Codex (45 tasks):** 35 against 32, +7 (0 to 14), so not clear.
- **Replay:** 88 shell mistakes in 2,731 commands, 10 left with `no_nomatch` and 2 with the guard, -0.29 per 100 commands (-0.55 to -0.11). 0 of 2,643 working commands changed. Win.
- **Agents:** 1.78 commands per task with `no_nomatch`, 1.46 with the guard, -0.32 (-0.46 to -0.18). Win by the rule above, but weighted as in the first run it is -0.15 (-0.32 to 0.06), so the README says that this saving is not clear.
- Listed price: $9.04 (trial tasks $0.70, live check $0.02, tasks $3.19, agents $5.13).

# Fourth plan: close the hole in the qualifiers, and measure again

Written December 30, 2026, after a second review and before any task of the new set existed.

## What the review found

- **The guard could switch on a qualifier that runs code.** `ls *.txt(N) <1-9>(e:'touch x':)` did it in a live session. I looked for more and found three: after `*=`, after `$'\''`, and through `$~p`. The cause is not one missing form. The guard read the text of the whole command, tried to decide that nothing in it could run code, and then switched the option on for everything.
- **28 of the 118 tasks are not later.** They are Codex mistakes from December 16 to 24, before the date up to which I built the guard on Claude Code logs. I had not used the Codex logs, except to learn their format and count causes. But "later mistakes" was wrong. Each task now says if it is from after December 24. On the 90 that are: guard 76, `no_nomatch` 50, GNU tools 68. Weighted 89% against 78%, +11 points (7 to 14).
- The weighting was added after I saw the result. It lowers the lead over the one line from 24 to 11 points, and raises the guard's own share from 83% to 90%.

## What I changed in the guard

1. **Qualifiers stay off for the command, always.** A word that ends in a harmless one is looked up on its own: an alias for exactly that word calls a function that lists the files of this one pattern. The word may only hold letters, plain variables, wildcards and simple groups, and the qualifier only sorting and filtering letters. All 87 such words in the development logs fit. No Python is started any more.
2. The functions for `head`, `cat`, `ls` and `sed` are made only if the Linux option stands behind the tool in the same simple command. On the development logs `cat` is replaced in 80 commands, not 18,970, and every mistake that was fixed before still is.
3. The note about qualifiers is gone, since they work.

A fuzz test (`tests/fuzz_qualifiers.py`, added to the repo after the runs) tries random commands that mix harmless qualifiers with ones that run code. In 7,500 of them the new guard ran no code that plain zsh with `no_nomatch` did not run. The old guard did in 22 of 1,500. On the 28 trial tasks it still gets 26.

## The last final set

The guard changed after its final set, so that set is spent for it, although only 3 of the 118 tasks hold a qualifier.

- **Where from:** only mistakes after December 24, 13:06 UTC, up to December 30, 04:19 UTC: 503 in the logs. Those of an earlier set are out, which leaves 213 from 34 conversations. I have only counted them by cause and by folder.
- 53 of the 503 are from the night of December 30, mostly Claude Haiku at work on coding jobs in tests of another project. (Wrong, corrected in the fifth plan: 87 of the 503 are from such benchmark jobs.) Repeated runs of one job count as one conversation.
- **Which:** at most three per conversation, 78 in all, at random. Words starting with `=` stay out.
- The guard is frozen with this commit.

## Test and win rule

- **Primary, chosen before the draw this time:** the share that does its job the first time, each kind of mistake weighted by its share of the 503. Guard minus `no_nomatch` alone, interval above zero. The plain share, bash and the GNU tools are shown next to it.
- **The 118 older tasks** run again with the new guard. If any verdict changes, the README says so.
- **Replay:** 3,000 random read-only commands from after December 24 only. Win: at most 5 in 1,000 working commands changed, and fewer mistakes left than with `no_nomatch`.
- The agent test is not repeated. Its runs were made with the guard before this change.

Listed price at most $20 for this round.

## Result of the last final set

Added December 30, 2026, after the runs. The guard is the one of commit 784de25, frozen before the draw. Nothing about it changed after.

- **The draw:** 503 mistakes, 78 drawn from 34 conversations, 78 fair tasks. 34 tasks from 17 conversations gave nothing to an earlier set.
- **First run (primary, weighted as planned):** zsh 31%, `no_nomatch` 71%, bash 72%, `no_nomatch` plus GNU tools 82%, guard 87%. Guard minus `no_nomatch` +16 points (10 to 20), minus the best rival +5 (1 to 9). Win.
- **Plain counts:** 23, 50, 52, 63 and 67 of 78. Guard minus `no_nomatch` +22 (10 to 35), minus the GNU tools +5 (1 to 10). Correct commands broken: 0, 0, 2, 3 and 0.
- **Only conversations that gave nothing before (34 tasks):** guard 29, GNU tools 29, `no_nomatch` 18. So the lead over the GNU tools comes from the others.
- **What still fails:** 7 calls of a tool that was not installed, 3 quoting mistakes such as `"$c:slot.py"`, where zsh reads `:s` as an edit of the variable, and 1 wrong folder.
- **The 118 older tasks again:** none of the 1,180 verdicts changed.
- **Replay:** 88 shell mistakes in 2,803 commands, 14 left with `no_nomatch` and 1 with the guard, -0.46 per 100 commands (-0.80 to -0.22). 0 of 2,715 working commands changed. Win.
- One tool name of another project of mine was left in a task. I replaced it in the task and the saved output after the run. It is a missing tool under either name.
- Listed price: $1.88 (tasks $1.87, live check $0.01).

# Fifth plan: take out what was not real work, and test on normal work only

Written December 30, 2026, after a third review and before any task of the new set existed.

## What the review found

- **Commands typed to test this guard were in the logs, and I had counted them as mistakes.** An earlier live test ran in a folder that my filter missed. 5 of the 503 mistakes and 1 of the 78 tasks were such probes, and 5 of the 521 and 2 of the 118 before.
- **Many mistakes come from benchmark jobs, not from normal work.** 87 of the 503 mistakes and 35 of the 78 tasks are Claude Haiku on the test jobs of another project of mine, in one night. I had written 53. They hold 40 of the 51 Linux options, the main thing the one line cannot fix, so they made the lead over it look bigger.

## What I changed in the data

The 3 probe tasks are out of the task files, the saved runs and the agent tries, and the 5 probes are out of both counts. No command ran again. Each task now says if it is from a benchmark job, and the counts are there with and without those jobs. `mine.py` skips the folders named in a private list.

The same saved runs, counted again (77 tasks, the guard of commit 784de25):

| Weights from | One line | Linux tools | Guard | Guard minus one line | Guard minus Linux tools |
|---|---:|---:|---:|---:|---:|
| all 498 mistakes | 73% | 84% | 87% | +14 (9 to 18) | +3 (0 to 6) |
| the 411 of normal work | 78% | 84% | 87% | +9 (3 to 11) | +3 (0 to 5) |

So the lead over the one line holds but is smaller, and the lead over the Linux tools is not shown. The "Win" against the best rival above no longer stands.

## What I changed in the guard

Both changes make it do less.

1. The search for commands kept in a variable reads at most 20,000 characters and 20 variables. A long file inside a command could cost seconds.
2. A variable that starts with an option is not split if it is only printed (`echo $msg`) or follows `--`.

## The new final set

The guard changed, so I draw a new set for it, this time from normal work only.

- **Where from:** mistakes after December 24, 13:06 UTC, up to December 30, 11:48 UTC, without the benchmark jobs and every folder where the guard was tested: 443. Those of an earlier set are out, and so are 24 whose text I saw while I looked for probes. I have only counted the rest by cause.
- **Which:** at random, at most 8 per conversation, since few conversations are left. No `timeout` and no quoting mistake is left, so the set cannot say anything about those two.
- The guard is frozen with this commit.

## Tests and win rules

- **Primary:** the share that does its job the first time, each kind weighted by its share of the 443. Guard minus `no_nomatch` alone, 95% interval above zero, whole conversations drawn. The Linux tools, bash and plain counts are shown next to it.
- **The README leads with the new set, whatever it shows,** with the 77 rescored tasks next to it.
- **The 77 and 116 older tasks** run again with the changed guard. If a verdict changes, the README says so.
- **Replay:** 3,000 random read-only commands from the same normal work. Win: at most 5 in 1,000 working commands changed, and fewer mistakes left than with `no_nomatch`, interval below zero.
- The agent test is not repeated.

Listed price at most $3.

## Result of the new final set

Added December 30, 2026, after the runs. The guard is the one of commit e61fb8c, frozen before the draw. Nothing about it changed after.

- **The draw:** 68 mistakes from 14 conversations, 68 fair tasks. 12 of the conversations had given other mistakes to an earlier set.
- **First run (primary, weighted as planned):** zsh 41%, `no_nomatch` 79%, bash 79%, `no_nomatch` plus GNU tools 77%, guard 85%. Guard minus `no_nomatch` +6 points (2 to 9). Win. Minus the GNU tools +8 (0.4 to 13), minus bash +7 (1 to 12), minus zsh +44 (35 to 50). Without missing tools the lead over `no_nomatch` is +5 (0 to 9), so not clear.
- **Plain counts:** 23, 45, 46, 44 and 51 of 68. Guard minus `no_nomatch` +9 (3 to 17). Correct commands broken: 0, 0, 3, 2 and 0.
- **Where the lead comes from:** 3 commands kept in a variable, 2 tools in a folder outside the PATH and 1 glob qualifier. Only one Linux option was drawn, and it did no harm, so this set says almost nothing about them.
- **What still fails:** 14 tools that were not installed, 2 patterns and 1 `--include`. In that last one the GNU tools pass and the guard does not.
- **The older tasks again:** none of the 386 verdicts of the guard changed.
- **Replay:** 142 shell mistakes in 2,826 commands, 6 left with `no_nomatch` and 3 with the guard, -0.11 per 100 commands (-0.21 to 0.00). The interval touches zero, so by the rule above this is not a win, and the README says that the lead is not shown there. 0 of 2,684 working commands changed.
- After the runs I took the path of my test folder out of the saved output of the GNU shell.
- Listed price: $1.89, all of it for writing the tasks.

## The two older sets in full

Moved here from README on December 30, 2026. No number changed.

**The two sets before it,** with an almost identical guard, include benchmark jobs: Claude Haiku on the test jobs of another project of mine. Those hold most of the Linux options, which the one line cannot fix, so I show the result with their share in the weights and without it.

| Set | Mix of mistakes | One line | Linux tools | The guard | Guard minus one line |
|---|---|---:|---:|---:|---:|
| 77 tasks, 35 from benchmark jobs | normal work | 78% | 84% | 87% | +9 (3 to 11) |
| | benchmark jobs included | 73% | 84% | 87% | +14 (9 to 18) |
| 116 tasks, 34 from benchmark jobs | normal work | 81% | 83% | 89% | +9 (5 to 11) |
| | benchmark jobs included | 79% | 83% | 90% | +11 (8 to 14) |

- Counting only the tasks from normal work, the guard passes 37 and the one line 32 of 42, and 66 against 55 of 82.
- On the 77 tasks the lead over the Linux tools is not shown: +3 points (0 to 5). The guard's advantage there is that nothing has to be installed, and that it leaves working commands alone (the replay in README).
- These sets were 78 and 118 tasks at first. A review found that 3 of them came from commands typed to test this guard. I took them out and counted the saved runs again. Before that I had reported a lead of 16 points on the 78.
- 45 of the 116 are from Codex, a second agent. On those alone the lead is not clear: 35 against 32, +7 points (0 to 14). 28 of them are from December 16 to 24, so not later than the logs I built on.
- After these tests I made the guard do a little less (the limits on variables in README). Run again with it, none of the 386 verdicts on both sets changed.
