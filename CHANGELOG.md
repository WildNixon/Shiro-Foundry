# Changelog

## Unreleased

### License

- The license is now Apache 2.0 (it was MIT), with a `NOTICE` file. Copies taken under MIT keep MIT.

### Lessons

Lessons from a third project, the Novel Foundry, that ran these tools for six days ([what it taught and what was done](docs/LESSONS.md)).

- `board.py fail set F012 [--status ...] [--note ...] [--commit SHA] [--plan ...] [--owner ...]`: a filed failure is planned, closed and reopened by a command. There was none, and each manager used a script of its own.
- `board.py fail` does not file a `--what` under 10 characters.
- Every `board.py` command answers `--help` with its usage and runs nothing. Before, most refused it and `brief --help` ran the brief.
- `office.py handin --file` given twice is refused.
- `cancelled` is a new clock-out result, for a badge hired by mistake. It closes the badge.
- `office.py hire` prints where the main branch stands, with when `handin --base` is needed, and names `assign --dry-run`.
- `--eta` takes a date and time, and an estimate more than 14 days off is refused before it is written (one such value stopped every roster from printing).
- `office.py handin` warns when `FOUNDRY_PROFILE`, `FOUNDRY_MAIN_BRANCH`, or a `FOUNDRY_MEASURE_*` or `FOUNDRY_PATHS_FLOW*` variable was set for the check.
- `founder.py doctor` says when the main checkout is on another branch than `main_branch`, and when `core.fileMode` is true on Windows.
- Skills: name the base, no blocking question across a slot change, a pass says what it did not measure, a check result belongs to its commit, checks that bind a port run one at a time, a list of finished worktrees at a slot boundary, `cancelled` and `board.py fail set` in the manager's procedures.
- New test, `tests/lessons_test.py`. Eight plans (10 to 17) in the action plans: 10 to 12 for what that project built, of which 0.3.0 ships plan 10 and part of plan 12, and 13 to 17 from [research on workflows](docs/WORKFLOWS.md).

Plan 1 of [the review's action plans](docs/ACTION-PLAN.md): the gym and the sweep on a real project.

- A sweep of the starter gym can finish more than one lane. `sweep.py` sets `FOUNDRY_SWEEP` in each lane's environment, and with it set the starter runner leaves its own record folders out of its clean checks: before, the first lane's uncommitted records made every later lane refuse. A counted run started by hand still refuses until the records before it are committed.
- The starter runner writes no `__pycache__` and tells the commands a collect starts not to; `gym_init.py init` writes `gym/.gitignore` for it. Before, a new gym's first counted run refused over its own bytecode.
- `sweep.py`: an exit code of 126 or more, or below 0, is never a verdict, whatever `measure.no_verdict_exits` lists. Before, a command that was not found (127) or was killed counted as a lane that gave a verdict and the sweep exited 0.
- The starter runner publishes the grade file, then the series point, then the chart. Before, a lane whose `honest_grade` failed left a point in the series while exiting 3, "no verdict".
- `lanes_for.py` reads changed paths with `git diff -z`, so a path with a non-ASCII letter matches its rule (git quoted it before, and it matched none), and its git call has a time limit.
- Lane names are parsed from `run.py`, not matched as text: a lane commented out of `LANES` is no lane, either kind of quote names one. `gym_init.py check` uses the same reader.
- `gym_init.py check` adds a note where the starter runner's counted run is stricter than the check: a prereg found under another name, or a pin that is not `contract.sha256`.
- `sweep.py` makes its start checks holding `sweep.claim` in the office, so two sweeps started in the same moment cannot both start.
- New test, `tests/sweep_gym_test.py`: the real starter runner under `sweep.py` for two lanes, without `PYTHONDONTWRITEBYTECODE`. Ten of its checks fail on 0.2.1.

Plan 2: one lock for every shared file.

- `foundry_profile.py` has the one lock (`file_lock`) and the one whole-file write (`atomic_write`) every tool now uses. A lock file names its process and host. One whose process is gone is taken over at once; one whose process still runs is never taken from it. Before, the office's lock was taken from a live holder after 30 seconds by the file's age alone: two hires then got the same badge id and one roster line was lost.
- `board.py` holds a lock from reading `state.json` to writing the map. Before, every edit was an unlocked read-change-write: of 12 notes written together 11 were kept, each command exiting 0.
- `board.py` looks for a freeze again under that lock, and `office.py freeze on` and a sweep's own freeze take it, so a freeze cannot begin between an edit's look and its write. `freeze on` and `off` read the freeze again under the office lock; a sweep no longer writes over a freeze set while it made its start checks.
- `rq.py`: the mutex is a lock file of the same kind (`rq.mutex.lock`). Before, a mutex left by a killed process made every waiter exit after 20 seconds, 10 seconds before it would have counted as stale.
- `rq.py`: a waiter renews its own beat before anyone is judged by theirs, and a poll that comes more than 2 minutes after the one before it (the host slept) renews every waiter's. Before, the first waiter to poll after a suspend dropped the whole queue, itself included.
- `rq.py take` leaves the queue when it is stopped while waiting, as `run` does.
- The badge key is made under a lock and written whole: two first commands of a new office make one key.
- `hire --adr` asks git for the numbers in use before it takes the lock, and reserves its number last, so a refused hire uses none up.
- `state.json`, the map, the roster, the freeze, the queue and the journal are written through `atomic_write`: a replace that is tried again while a reader has the file open (Windows), and a new file with an ordinary mode (a new `state.json` was `0600`).
- New test, `tests/lock_test.py`.

Plan 3: the hand-in check's walls. Each of these ended in READY before.

- `handin --commits` naming some of a branch's commits: a file another commit changed outside the badge is now a PROBLEM. The manager merges the branch, not a list of commits.
- A git command the check needs that fails or gives no answer in time is a PROBLEM naming what was not checked. Before, a failed `git status` read as a clean tree.
- `measure.grader_owned` and `measure.records` take a file, a folder or a glob, as the profile's other path lists do, and a glob's `*` crosses folders. In 0.2.1 `gym/prereg/**` matched nothing and the wall was off in silence; in 0.3.0 a glob matched within one folder only.
- A badge that lists free text beside its paths has an outside file sent back as a PROBLEM, not a warning. `hire` and `amend` print the entries that cannot be checked, and refuse an entry that reads as several paths with spaces between them.
- The walls' lists are read from the main checkout's profile as well as the worktree's, and both count.
- A builder's `handin` in the main checkout on the main branch with no commits named is NOT READY, so it no longer writes a READY over the worktree's own hand-in.
- The project's hand-in check command is ended with everything it started at its time limit.
- `tests/office_wall_test.py` has a case for each.

Plan 4: crash safety of the graph and of held edits.

- `flow.py graph`: an edit is logged first and the asset written second. A run cut short in between leaves an asset one edit behind its log, which `graph verify` calls sound and the next edit finishes. Before, the asset was written first, and a failed log append left it TAMPERED for good, with no command to mend it.
- New `flow.py graph repair --by LINE`: the asset written again from its signed edit log. It mends an asset left behind, missing or changed by hand, and a log that ends in half a line.
- An append to the edit log that fails part way is taken back out, so the log never ends in half a line.
- `board.py`: held edits are no longer marked failed when `state.json` cannot be read or written at the moment of the replay. They stay held and apply once the state is mended. Before, one merge marker in the state lost every held edit. `board.py pending` says which held edits did not apply and are not tried again.
- `flow.py`: a push block's link to the block after it is no longer read as a milestone. Before, `graph link Q1 Q2` was accepted and then failed the selftest.
- `flow.py selftest --logic` builds its "empty project" with every input under its temp folder. Before, an absolute `paths.office` pointed it at the real office and it failed for good.
- Chart pages: every `<` in the embedded data is written as `\u003c`. Before, a title holding `<!--` and then `<script` left the data element open and the page drew nothing.
- The map escapes a run's `n` in the two places that did not.

## 0.3.0 (2026-12-23)

What one crew learned in seventeen days on 0.2.1. Everything here came out of its journal, with that project's own facts taken out or turned into profile keys.

### A level between founder and manager

- `gm.py` and the `foundry-gm` skill: an optional general manager. The pulse (goal lines met, work that serves no line, size against what was expected, where work waits), an inbox that takes the manager's questions before you see them, and a log of corrective actions. It rules only from a source you already gave.
- `office.py gm` mints its badge on your own words. `board.py decide ask` holds a manager to the inbox, with three exceptions (a refusal, a key, the usage stop). The map draws the last pulse.
- `foundry-shift`: a read-only watch on the rota that reports an empty slot, a silent manager or usage at the line.
- `.foundry/gm.toml` with a starter from `founder.py init`.

### Tools

- `office.py rotate` and `retire`: which sessions are spent, which hold something, which seats the next block needs. The manager's `rotation.md` has the procedure.
- `hire --lane` gives a grader its lane's files; `--base-check` names commits the main branch lacks; `--limit` gives a badge its share of an area's lines and `handin` checks it; each badge gets a scratch folder of its own.
- A badge clocked out as `done` or `handed-off` stays closed: new work is a new hire.
- `handin --text` takes a report without a file; it also warns of leftovers and prints the size of build output.
- `end-shift` keeps a temp that is still working, and runs the chart selftests and your own checks.
- The tools warn when the main checkout is not on the branch the shift works on.
- `journal.py`: `approve --file`, and clearer refusals. `board.py` writes the map in one step, so a reader never sees half a page. A blank `FOUNDRY_*` override no longer empties a path or the measure's walls. A failing selftest prints its FAIL lines last.
- New profile keys: `commands.check_running`, `commands.end_shift`, `git.build_dirs`.

### Hooks

- `no_python_stdin.py` also refuses a python with no script (`python <<EOF`, `python < file`, `... | python`) and an interpreter given by a quoted path or a shell variable, anywhere in a command of several lines. The refusal says to delete a stray probe. This was the crew's most repeated slip.

### Skills, rules and templates

- `foundry-manager` is split: the procedures are in `commands.md`, `crew-work.md` and `rotation.md`, and SKILL.md says when to open each.
- The rules file starts with rules, not only questions: briefs, the merge gate, saying a thing is done, working with nobody watching, refusals. The skills point at those sections by name.
- The one form a refusal's own message names may be used; anything else is still another route.
- The gym: no bar moves after counted data, in either direction; the pin of an amended contract is the one field changed in place; MEASURING and SATURATED need no failure entry.

### Upgrading from 0.2.1

`install.py --force` replaces the files that differ and keeps each old one as `.bak-<date>`. Then copy the starred sections of `templates/rules.example.md` that your rules file lacks, and `templates/gm.example.toml` to `.foundry/gm.toml` if you want a general manager. Do it at a slot boundary. A manager's `decide ask` now needs `--from-inbox`, with or without a general manager.

## 0.2.1 (2026-11-24)

The first release with a green CI run on every system.

- `rq.py` on Windows: a job's shell is now created suspended, placed in its job object and then resumed, so nothing it starts can be outside the job. Before, the job object was assigned after the shell had started, and on GitHub's Windows runner with Python 3.14 an enforced time limit released the seat while what the job had started ran on. Without a job object the tree is snapshotted and ended by handle. `sweep.py` starts a lane the same way when there is no shared resource.
- `rq.py`: a stop signal that arrives while the queue's mutex is held is raised when the mutex is left, so a stopped waiter always leaves the queue and never leaves the mutex behind.
- `tests/run_all.py` prints each failing test's output as a CI annotation.
- CI: all 12 jobs pass (Linux, macOS and Windows; Python 3.11, 3.12, 3.13, 3.14). This was the first run of the queue's Linux and macOS process-group and signal code.

## 0.2.0 (2026-11-24)

The first published release. It closes most of what 0.1.0's own audit found.

### New tools

- `sweep.py`: the counted sweep for any project. One lane at a time, through the resource queue when there is one and under its own freeze when there is none; it stops when the tree it counts changes, and refuses to start when the commits since it was queued can move one of its lanes.
- `gym_init.py`: scaffolds the smallest gym the tools can read (a runner, the kit, an example lane with a null, a veto and a control, prereg and contract templates), adds lanes, and checks a gym the way the tools will read it. A fresh gym cannot produce a PASS: the template prereg is marked not registered and a counted run refuses it.

### office.py

- Hiring by title: `hire --title` with cards for builder, fixer, grader, reviewer, scout, triager and cleaner, and a project's own cards in the profile's `[titles]`. The card is printed into the brief and a kind the card does not allow is refused.
- The brief prints the model from `[models]` or `[flagged.<title>]`, the trailer a flagged title's commits must carry, and push wording that follows `git.push`. The hand-in check sends back a flagged badge's commit without its trailer.
- The hand-in check sends back any badge that is not a grader's whose commits change a path under `measure.grader_owned`.
- `freeze on|off|show`: a freeze of the main checkout that every tool sees without a queue.
- `round`: what needs the manager, most pressing first, ending in one `first:` line. `handoff`: the next manager's brief from the roster and the state. `timers init|show`: the manager's timer list from the rota.
- The brief names the project's own test command (`commands.test`).

### board.py

- A command for every routine state edit: `log add`, `now`, `rota set`, `rota slots`, `checkpoint add|set`, `blocker add|rm`, `checklist add|done|rm|reset`, `shift set`, `shift blocks`, `queue add|rm|move|list`, `milestone set`. Each is held during a counted run or a freeze like `note`.
- `milestone set … done` is refused unless the lane's latest counted run is PASS; an override records the user's words.
- A stage's exit cell is read with the flow tool's own parser, so the map and the graph agree.
- The map prints command lines relative to the checkout.

### rq.py

- `--max` and `--wait` need a unit; a bare number is refused.
- `--enforce-max` (or `resource.enforce_max`): a job still running at its limit plus a grace is ended and its seat released.
- `status --json`.

### Hardening, from two independent reviews

- The hand-in walls read the branch's tree as well as its commits, always against the main branch as well as `--base`, so a merge that keeps one side, or a hand-in from a branch of a branch, cannot carry a change to the measure or to a run's records past the check.
- The sweep counts a lane as run only when the queue's own started and finished lines, carrying that lane's token, are in its log; a lane that gave no verdict is set apart; the tree, HEAD and its reflog are checked before and after every lane; the sweep's freeze holds for the whole run and is re-read before every lane.
- A profile that does not parse, is not UTF-8, has a key of the wrong kind, or is named by a `FOUNDRY_PROFILE` that points nowhere stops every tool with exit 2 and the reason. Before, the defaults were used in silence.
- Held edits are stored by the item they name, checked against the state as it will be, and replayed once.
- `board.py init` takes nothing from the starter roadmap; `milestone sync`, `decide adopt` and their `--prune` and `--refresh` forms bring the state in line with the roadmap the founder writes. Decision ids are shared between the roadmap and the register and follow the profile's pattern.
- The scaffolded gym runner publishes VOID when the tree, HEAD or its reflog changed during the collect, or when git cannot say; a lane that exits the process is a runner failure (exit 3), never a pass.
- The graph hook refuses more spellings of a write and fewer ordinary commands; its README lists exactly what it cannot see.
- Graph edits and the gym scaffold are refused in the main checkout during a freeze.
- Everything runs on Python 3.11 (one 3.12-only f-string removed; a test now scans for the pattern) and without the optional `segno` package.

### Other

- `plan_flow.py` takes options in the ordinary spaced form, and follows the same freeze rule as the office and the board (a counted run is known by its queue id or the freeze marker).
- `graph_readonly.py` follows `paths.flow` and `paths.tools`, and matches a generic file name by its path tail.
- `founder.py init --gym`; `founder.py audit` lists the managers' roadmap proposals.
- The starter roadmap carries no PASS row, so a new project's first check is quiet.
- The chart pages' script was run in two browsers with every view, node and trace clicked: no script errors. A structural check of both pages runs with the tests.
- Documentation under `docs/`.
- CI: every selftest and test on Linux, macOS and Windows for Python 3.11 to 3.14.

## 0.1.0 (2026-11-24)

The crew routine of one long-running project, made project-neutral. Not published.

### Skills

- `foundry-founder` (new as a skill): founding a project, the roadmap audit, push planning, the decision register, the profile. It replaces an earlier draft that was a level inside the manager skill and knew only a dashboard tool; it now covers the road graph, plan charts, the journal, the resource queue and the hooks.
- `foundry-manager`, `foundry-employee`, `foundry-flow`, `foundry-bench`: converted from the project's own skills. Every rule and its reason kept; project facts moved to the profile and the rules file; how the desktop app behaves and how to merge gathered into their own references.
- `gym`: the measure skill, with one project's private machinery removed and a section on how a Foundry project uses it.

### Tools

- `foundry_profile.py` (new): one profile file, `.foundry/foundry.toml`, read by every tool; defaults for everything; environment overrides for tests.
- `office.py` (was the project's crew office): the founder's badge (`found`), `--rq`/`--seat` for the shared resource, a profile-driven hand-in check, no project paths.
- `rq.py` (was a VM queue): a queue for the seats of any shared resource, with `prepare`, `exclusive` and `status` hooks from the profile.
- `board.py` (was the progress map): profile-driven paths and roadmap shapes, `init`, the `decide` register, a page that builds with inputs missing.
- `journal.py`, `flow.py`, `flow_graph.py`, `flow_page.py`, `plan_flow.py`, `lanes_for.py`: ported; crew names, badge prefix, paths and id shapes from the profile.
- `founder.py` (new): `init`, `doctor`, `audit`, `push new`.
- `install.py` (new): copies tools, templates, skills and (on request) hooks into a project; never overwrites without `--force`.

### Not carried over

The source projects' own wrappers and readers: the VM command wrapper, the system-graph and kernel-plan readers, and host watchdogs.
