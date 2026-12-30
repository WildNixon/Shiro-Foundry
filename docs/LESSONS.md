# Lessons from the Novel Foundry

What a third project taught these tools, and what was done about each. The project is a writing application built by a crew running Shiro Foundry around the clock from 2026-12-08: eighteen managers, about forty crew sessions, 150 journal entries, more than 200 filed failures and about 150 decisions in six days. Its journal marked each entry as being about the application or about the Foundry; only the second kind is here.

**How this list was made.** The project's journal is on its owner's machine and was not read directly. The lessons were reconstructed on 2026-12-13 from the transcripts of its founder's, managers', general manager's and a sample of crew sessions. The managers' sessions between 12-08 midday and 12-12 midday were seen only through their own summaries. So this list is certainly incomplete, and where it says "the project did X" that is what a session said or ran, not a diff that was read. The project has its own closing shift planned to write these lessons up; that write-up came as release 0.3.0 ([changelog](../CHANGELOG.md)), and where the two solved the same problem its wording was mostly taken. The marks below are as they stand after that merge.

The marks: **done** (changed here, with a test where it is a tool), **written** (a skill or doc line, no tool), **open** (known, nothing done).

## What the crew could not do without a workaround

| Lesson | What happened | Now |
|---|---|---|
| No command closed a failure | Every manager for five days closed failures with a scratch script the sixth manager wrote; the first attempt at one crashed | **done**: `board.py fail set F012 --status fixed --note ... [--commit SHA]` |
| A placeholder was filed as a failure | A test line chained in front of a hire filed an empty failure, then a status note was filed as another | **done**: a `--what` under 10 characters is not filed |
| `--help` was refused, or ran the command | `board.py fail --help`, `usage --help`, `decide --help` and others answered "takes no option --help". Each new manager guessed the options again. A project script given `--help` ran and rewrote a tracked file | **done**: every `board.py` command answers `--help` with its usage and runs nothing. A rule for every tool: parse `--help`, refuse unknown options (plan 7) |
| A temp could not hand in its report | In an isolated worktree the harness refuses the file tools for a report file, and `handin --file` needs a file | **done**: `handin --text` |
| `--file` twice kept only the last | Silently | **done**: refused |
| A badge hired by mistake could not be voided | `clock-out --result cancelled` was refused, so it was closed as `failed` | **done**: `cancelled` is a result |
| A finished badge clocked in again | `amend` refused a clocked-out badge and `clock-in` did not, so a job reported done ran on | **done**: `clock-in` refuses a badge that clocked out done, handed-off or cancelled |
| An estimate could not be a date | A job held until a morning two days off had no way to say so | **done**: `--eta 2030-01-15T08:00`; an estimate more than 14 days off is refused (this also closes the review's finding that one bad `--eta` stopped every roster) |
| A plan approved just after a slot change could not be recorded | The user answered 16 minutes after the manager who made the plan ready had handed over; `journal.py approve` said there was no ready plan | **done** (0.3.0): the next manager records the approval of a plan any slot made ready, for the entries not planned again since; `approve --file` names the plan the user was shown |

## The hand-in check

| Lesson | What happened | Now |
|---|---|---|
| Crews cut from a branch other than `main` | The project's work lived on a long branch hundreds of commits ahead of `main`. The walls always stand against the profile's main branch, so every hand-in read NOT READY for files the badge never touched. This was the most repeated entry in the journal | **done** in part: `founder.py doctor` says when the main checkout is on another branch than `main_branch` and what to set; the founder skill says to point `main_branch` at the long branch and set it back at the merge. The hand-in names both branches when `--base` is not the main branch |
| The brief named one base, the worktree was cut at another | Hand-in then blamed the hire for the manager's commits | **done**: `hire` prints where the main branch stands and that any other cut needs `handin --base`; the manager skill says the base is named in the brief |
| The badge was sent before the session was assigned | `assign` then refused it (one badge per session) | **done**: `hire --kind session` prints the `assign` line first; the manager skill says assign, then send, and paste the line whole |
| Environment variables move the walls | `FOUNDRY_MAIN_BRANCH`, `FOUNDRY_PROFILE` and `FOUNDRY_MEASURE_*` stand in for the profile, from the caller's own shell | **done** in part: the hand-in warns when one is set. Refusing them outright is **open** (the tests use them) |
| On Windows a new worktree starts dirty | A file committed as executable shows as modified by its mode alone, so "the tree is not clean" before any work | **done** in part: `doctor` notes `core.fileMode true` on Windows and the one command that settles it |
| A reviewer stacked on a builder's commit | Its hand-in counted the builder's files as its own | **written**: the brief names `--base <the reviewed commit>`. A wall that knows a reviewer from a builder is **open** |
| `--by` on the board is a plain id | A manager typing the founder's id passes | **open** (already [known hole](HOLES.md) 5) |

## Refusals

| Lesson | What happened | Now |
|---|---|---|
| "A refusal means stop, never split" against a guard that says "split it" | The worktree guard refuses chained commands and its own message says to run them separately. The skill forbade exactly that. Temps stopped work and lost runs; it was logged at least seven times | **done**: the rule in both skills and in every brief `hire` prints now reads: a refusal stops that command, not the job; never another route; one exception, the form the refusal's own message names, and only it, said in the hand-in |
| The stated reason for a rule was false on this host | "Python on standard input hangs" was tested by a scout: nothing hung. The real reasons are that a heredoc mangles backslashes and paths, and a script file can be run again. The hook also misses common spellings | **written**: the environment reference says the true reason. The hook's gaps are plan 6 |
| A relayed approval is not the user's | Auto mode refused to act on words one session passed to another, correctly | **written**: an answer counts where it is recorded; a hook, permission or settings change is approved in the session that makes it |

## Sessions and leads

| Lesson | What happened | Now |
|---|---|---|
| The user answers in whichever session is at hand | With three lead sessions open, the same question was asked two or three times and answered differently | **written**: whoever files the D-number asks; relayed words count once the board holds them exactly, with where they were said. **Done** (0.4.0): one register entry says who asked and where relayed words were said (`board.py decide ask --asked-by`, `decide answer --said-in`) |
| A blocking question froze a lead for nine hours | A question tool waiting for a click, left open at a slot change | **written**: no blocking question across a slot change |
| Timers die with the session | A crashed manager session lost a night's timers; another night sat idle three hours | **written**: arm every round timer at clock-in and again after any temp dies ([known hole](HOLES.md) 18 stands) |
| Other sessions switch the main checkout's branch | A lead's commit landed on the wrong branch | **written**: nobody switches the main checkout's branch; a session there makes a worktree of its own. `office.py round` and `board.py brief` warn (0.3.0) |
| Sessions and worktrees pile up | 33 sessions archived at once; 164 finished worktrees removed in two batches, which had slowed every check | **written**: `references/rotation.md`, with the checks before a session is retired. **Done** (0.3.0): `office.py rotate` and `retire`. **Done** (0.4.0): the list of finished worktrees, `office.py worktrees` |
| The founder edited rules in place | Crew in worktrees read unreviewed rules as live; the review then found a fault in nearly every one | **written**: patch first, in the founder skill |
| The usage stop lives in two places | The profile and the state; the state wins; a skill had the figure typed in as well | **written**: change both in one commit. One source is **open** |
| A session opened in the wrong folder loaded no skills | | **written**: a user-started session's brief is a file whose first line names the project folder |

## Measuring

| Lesson | What happened | Now |
|---|---|---|
| "A check passed" read as "the thing is sound" | A broken page passed two graded rounds. Each round measured only what it changed; the stylesheet was shared | **written**: a pass says what it did not measure; a change to something shared is measured everywhere it is used |
| A check result outlived its commit | | **written**: a result counts on the commit it ran on; a code commit voids it |
| Check output overwritten by another session | The scratchpad is shared; a hand-in quoted another run's count | **written**: output goes to the worktree's own folder, named with the badge id |
| Parallel checks collided on a port | | **written**: such checks run one at a time |
| The grade record always said "independence: not met" | Whoever ran it | **done** (0.4.0): the runner takes the grader's and the builder's signed badge lines and writes the line from them (plan 11) |
| A loop to a reviewer's "golden" verdict never ended | Thirteen rounds, no pass, the week's usage nearly spent. No round cap, and the verdict was a judgment with no measure registered before round one | **done** (0.4.0): `board.py rounds` counts them against a cap stated before round one (plans 12 and 16) |

## What the project built

The first three and the rotation tools came with 0.3.0, and the rest of plans 10 and 12 with 0.4.0.

- **A general manager**, between the founder and the manager: it orders the queue, watches progress against the goal, the size of each part of the codebase against a budget and the week's usage, and takes the manager's questions before the user sees them. It has its own badge, tool and skill. It answered a real need (most slots run with the user away) and had real faults (a stale one still counted as present; "expected size" was read as a cap). Plan 10.
- **Size budgets** per area of the code, checked before a merge and at a hire. Plan 10.
- **An inbox** for the manager's questions, with three kinds that go straight to the user. Plan 10.
- **Rotation tools** and a worktree clean-up. Plan 12.
- **Two tags**, "the application" and "the Foundry", on every journal entry, report and commit, so the second kind can be carried back. That is how this page could be written at all. **Open**: worth making a journal field.

## What held up

Not everything broke. The journal-to-shift loop worked as designed: entries were logged when noticed, planned by the manager, approved by the user in batches and built as small tool shifts. The freeze, the counted runs and the grader's wall did their jobs; the wall was widened by the project (collector scripts, the lane table) rather than worked around. The one-badge-per-session rule was a nuisance exactly where it should be.
