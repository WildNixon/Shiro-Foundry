# Changelog

## Unreleased

Plans 18 to 20 of [the action plans](docs/ACTION-PLAN.md), from [research on a calculator for the crew](docs/CALCULATOR.md).

- **The gym kit's verdict on an exact tie changed.** `gym_kit.decide` and `frac_under` treat a value on the bar as on it: MARGINAL, "touches the bar". Before, 0.7 to 0.8 against a bar of 0.1 was PASS, and 0.6 to 0.7 was FAIL, by the rounding of floating point. `power_n` no longer asks for one unit too many. A gym keeps its own copy of the kit. A grader who takes the new one over gives each lane whose words can change a new `GRADER_VERSION`.
- `calc.py`: an exact calculator with percentages, percentage points, times, and counts from JSON files. `calc.py check` works out the `calc:` lines of a file again.
- `office.py handin` works out each `calc:` line of the report. A false one is a PROBLEM with the right value. A report without such a line is checked as before, with a note when it has percentages.
- Plan 21's trial ran on Sonnet: twelve sessions, forty jobs, no wrong figure with the calculator or without it. So no skill and no line in the brief ([the result](docs/CALCULATOR.md#the-trial)).

## 0.4.0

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
- New test, `tests/lessons_test.py`. Eight plans (10 to 17) in the action plans: 10 to 12 for what that project built, and 13 to 17 from [research on workflows](docs/WORKFLOWS.md).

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
- On Windows a lock could stay behind, held by a process that still ran: the system does not delete a file while a waiter reads it, and the release tried once. It now tries until the file is gone.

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

Plans 5 and 8 in the board: damaged input, and less to read.

- `board.py` reads around damaged input instead of stopping with a traceback: a value of the wrong kind in the state, a malformed gym file or a roadmap that is not UTF-8 is a warning that names the part. Nothing on disk is repaired.
- An edit command can no longer write a state the next build cannot read. `shift blocks --file`, `queue add --file` and `board.write_state` refuse a field of the wrong kind and name it. Damage already in the file is kept, and an edit that needs the damaged part is refused with exit 2.
- An edit held during a freeze that needs a damaged part of the state stays held, with the reason, and is applied once the file is mended.
- A lane whose newest run cannot be read has no verdict: an older PASS no longer stands in for it.
- `promote` keeps the standing blockers when the finished shift has no id, and refuses a queued shift with no id, title or blocks.
- An error `board.py` did not foresee is one line that names a file, exit 2. `FOUNDRY_DEBUG=1` shows the traceback.
- The map shows the latest 50 log entries, notes and closed failures (`board.page_entries`). Older ones are on `progress-map-older.html` beside it, to be committed with the map. The state is never trimmed.
- `board.py check --no-build` writes nothing under `.git` and never takes the index's lock. The roadmap and each series file are read once per command.

Plans 5 and 8 in the office and the queue.

- **A damaged line in the time clock no longer stops the crew.** A line that cannot be read is skipped, a value that cannot be real (an estimate in the year 60000) is left out, and `office.py roster` and `round` name both. Each punch starts on a line of its own, so none is glued to a cut-off one.
- **A damaged roster, badge key, decision-record counter or state is refused in one line** and never written over.
- `office.py hire --eta` and `amend --eta` refuse more than 14 days, and `freeze on --max` more than 366. Text for `crew_max` refuses the hire in plain words; a slot start of `6` reads as 06:00.
- `rq.py` reads a queue entry with no `at`, and a hold or a queue entry with wrong-typed fields, instead of ending every command in a traceback.
- `office.py` and `rq.py` end a fault nothing foresaw with one line and exit 2; `FOUNDRY_DEBUG=1` prints the traceback.
- `office.py` reads the time clock once per command, and `handin` asks git once for all commits instead of several times for each.
- **New: `office.py clock archive --before DATE --by <manager's line>`** moves old progress posts that nothing reads any more into `timeclock-<DATE>.jsonl`. The roster, the round, the map and the flow page read the same afterwards.

Plan 5 in the journal and the flow tools, and the first step of plan 15.

- A damaged line in the journal or the time clock (cut off, not UTF-8, JSON but no object) no longer stops `journal.py` or `flow.py`: it is left out and said, and the next line written starts on a fresh line. In the road graph's signed edit log such a line still reads as TAMPERED, now with its line number.
- A journal entry's line now holds its number (`n`), so a line damaged later moves no other entry's id, plan or approval. Entries written before are still numbered by their place.
- `journal.py take` names the damaged lines of another crew's file.
- A road graph node with no known type, or a chain of 1,200 links, no longer crashes the flow tools. The node is named and left out.
- A graph note that holds a U+2028 no longer makes a sound edit log read as tampered with.
- One wrong-typed value in one plan file is one PROBLEM line for that plan; `plan_flow.py list`, `build` and `selftest` go on with the others.
- `flow.py` prints, beside "Ready to start", the longest chain of unfinished milestones to the goal and "more than N at once has nothing to start on". Both are in `brief.json` under `width`.
- A milestone whose Why here starts with `Last` waits until every other open one is done, as the roadmap format says. `flow.py` listed it as ready to start.
- `lanes_for.py` exits 2 on a git error, as its help says; it exited 1.
- `journal.py`, `flow.py`, `plan_flow.py`, `lanes_for.py` and `foundry_profile.py` end an error they did not expect with one line that names the file in hand, exit 2. `FOUNDRY_DEBUG=1` prints the traceback.

Plan 6: the hooks.

- Hooks: one entry script, `hooks/pre_tool.py`, runs both hooks from a single python start and loads a hook only when the call's text could matter to it. `settings.example.json` names it. Settings that name `no_python_stdin.py` and `graph_readonly.py` themselves still work; both hooks now need `hooks/_shell.py` beside them, which `install.py --hooks` copies. An update from an earlier version needs `--hooks --force`.
- `install.py --hooks` also copies a `.gitignore` for the `__pycache__` python keeps in `.claude/hooks/`, so the hooks leave no untracked file to stop a counted run. A `.gitignore` of your own there is left alone.
- `graph_readonly.py`: `git checkout HEAD~1 docs` (no `--`), a write after a single `&`, a removal of the graph's folder behind `timeout` or a leading redirect, and a write whose file stands on the next line after a backslash are refused.
- `graph_readonly.py`: a writer's name counts only as the command that runs, so `grep -c move <graph>`, `echo rm <graph>` and `git clean -n docs/flow` run. Where the hook cannot tell which word runs, it still refuses.
- `no_python_stdin.py`: sees the interpreter behind wrappers with options (`env -i`, `sudo -u x`, `time -p`, `nice -n 5`), in the text handed to a shell (`bash -c`, `cmd /c`, `eval`) and with `/dev/stdin` as its script. A quoted commit message or note that mentions such a command is no longer refused, nor are `py -0p` and `python <(...)`.
- Both hooks check the shape of the payload: a list or a non-text command is no traceback, and `graph_readonly.py` refuses an odd one that names a protected file.
- `founder.py doctor` parses the hook settings and tries each hook once on a sample call. The `<python>` placeholder, a missing interpreter or file, a matcher that leaves the tool out, invalid JSON and `disableAllHooks` are PROBLEM lines.
- The hooks' selftest cases moved to `hooks/test_*.py`; new `hooks/test_pre_tool.py` and `tests/hooks_doctor_test.py`.

Plan 7: the installer knows what it installed.

- `install.py` writes `.foundry/installed.json`: the version and a hash of each file installed (line ends do not count). A later install replaces a file nobody changed without `--force`, keeps one you changed, warns when a kept tool then stands beside newer ones, and defaults `--skills`, `--tools-dir` and `--hooks` to what was installed (`--no-hooks` takes the last back). An install from before this has no such file: the installer says so and keeps every file that differs until `--force`.
- `install.py --check` exits 1 when anything differs, and lists files this version no longer ships. It exited 0 before.
- `install.py --uninstall` (new) removes the installed files nobody changed. It never removes the profile, the rules, the office or the state. It leaves the hooks while a settings file still names one, and the skills in `~/.claude/skills` unless `--skills user` is given.
- `install.py` refuses a `--tools-dir` that leads outside the project or still has a `~` in it, and a destination that is a symbolic link, before it writes anything. It used to write outside the project.
- `founder.py doctor` compares the installed files with `.foundry/installed.json`: a missing tool, two versions mixed or a file the last install could not write is a PROBLEM, changed files are a note. `--selftest` now also runs `lanes_for.py` and `flow.py --logic`.
- Every tool answers `--version`. `VERSION` in `foundry_profile.py` is the one source.
- `--help` on every command of every tool prints its usage, exits 0 and runs nothing, with a profile that cannot be read too. It used to run `lanes_for.py check` and several selftests, and `rq.py` refused it in a project with no shared resource.
- New tests: `tests/install_test.py`, `tests/version_help_test.py`.

Plans 8, 11 and 14: the suite and CI, who graded whom, one record for a finding.

- `tests/run_all.py` runs one entry per processor (at most 8), starts the longest first and names the longest at the end. `rq.py`'s selftest runs beside one other entry only. `sweep_test.py` no longer runs the sweep's selftest a second time.
- CI: a 20 minute limit, superseded runs of a branch are cancelled (never one of main), pushes to `claude/**` run too, a run can be started by hand, and one `ruff check` job with the rules in `ruff.toml`.
- `gym/run.py counted <lane> --grader LINE --builder LINE`: the record says `independence: met`, `not met` (with the rule that failed) or `not checked`. The project's office checks both signed lines; a line it refuses, a profile that cannot be read or a missing badge key stops the run before it starts. A gym with no office runs as before.
- `gym/run.py regrade <lane> <run id> --run-dir DIR` grades a counted run's folder again into a new file. The old grade, the series and the run folder stay as they were, and it is refused under another prereg than the series'.
- `office.py hire` warns when no checkpoint of a grader's lane names a current builder.
- `findings.py` (`merge`, `table`, `check`): one record for a finding, and a merge that gives the same file whatever the order or grouping of the reports. A path is given from the checkout's top, with no column. The brief template and the reviewer's page have the schema.
- `rq.py run`: a stop signal that arrives while the job's shell is being started now ends the job; before, the seat was released and the job ran on. Its `started` and `finished` lines are written in one piece, so a job's own output cannot split them.

Plan 10: the general manager's desk.

- A general manager not heard from for `limits.manager_stale_min` counts as absent. The manager's questions then go straight to the user: `board.py decide ask` takes them with no inbox entry and says why, and the inbox, the pulse and `board.py brief` say the desk is empty.
- A project with no general manager no longer needs an inbox entry for a manager's `decide ask`. This replaces the 0.3.0 rule "with or without a general manager".
- `gm.py size --with BRANCH` measures the tree as it would be with that branch merged (give it once for each branch), without touching the checkout.
- `gm.py size` and the pulse say that the expected size is not a limit. `gm.py size` exits 1 only when an area is over the most allowed.
- Sizes count only files git does not ignore, and each file once. A worktree inside the checkout is no longer walked or counted, so a project's figures may drop.
- The goal command's limit (`[goal] timeout_s` in `.foundry/gm.toml`) now stops everything the command started, not its shell alone.
- A question is one entry in the decision register: a second open one in the same words is refused, also when it came from another inbox question. `decide ask --asked-by` keeps whose question it is, and `decide answer --said-in` the session the answer was typed in.
- Two questions never share an inbox number, also after a damaged line, and a question filed after a line cut short is no longer lost.
- The shift watch reports `gm-quiet` when the office reads the general manager as STALE, not after a fixed 5 hours.

Plan 13: a workflow (a script that runs many agents) is a kind of hire.

- `office.py hire --kind workflow --agents N [--total N] --budget 200k`, for a reviewer, a scout or a triager: one badge (`WFL-n`), one line on the clock, one of `crew_max`. Refused as a builder or a grader, with no budget, on a shift with no `workflow_ok`, past the profile's caps, and on a usage reading that is over 4 hours old or near the stop. Before, such a run was as many temps or nothing on the clock.
- `board.py shift set --workflow-ok [--off] --words "..."` records the user's word like `heavy_ok`; a queue entry may carry `workflow_ok` and `promote` brings it along.
- New profile keys: `limits.workflow_agents` (4, over every run on the clock), `limits.workflow_total` (12, in one run) and `limits.workflow_usage_margin` (10 points).
- A workflow hands in a report and no branch; `handin` names the lines `Run:`, `Agents:` and `Not covered:` that are missing. `end-shift` treats a run as a temp and names the session it ends with, and `rotate` holds that session.
- `board.py checkpoint add` and `checkpoint set` refuse a workflow as the grader.
- `board.py usage 12 --badge WFL-01 --when before|after` marks a reading around a badge's run; with both, the command and `brief` (`usage.runs`) print the difference, and `round` asks for a missing one.
- `gm.py act --kind workflow --badge WFL-01` logs an action against one run. An action that names `workflow_ok` or a workflow cap needs the user's words.
- Skills: `references/workflows.md` in the manager skill (the four patterns, what a workflow never does, when a loop stops, how to state coverage), what an agent inside a workflow does in `reviewer-scout.md`, and the new keys in the founder's and manager's pages.
- New test, `tests/workflow_kind_test.py`.

Plans 10, 12, 14 and 15 at the hire and the hand-in.

- `office.py worktrees [--json]` lists the finished worktrees (branch merged, clean, tied to no badge on the clock by a hand-in, a run folder, its job's text or its notes), each with its `git worktree remove` line, and says what holds each of the others. It removes nothing.
- `office.py hire` writes a session's brief to `<office>/briefs/<id>-start-here.md`, with the project folder on its first line, and prints the path.
- `office.py hire` refuses a grader for a new lane that the gym's size budget in `.foundry/gm.toml` has no room for. `--size-ok "..."` takes the user's own words and keeps them on the roster. Before, it only warned. A `gm.toml` that does not read is named in the hire's print.
- `office.py hire` and `amend` name each badge on the clock whose file patterns can cover a file of the new one's, with the pattern.
- `office.py handin --findings FILE` takes the findings as records: a file that does not read is a PROBLEM, the count by severity and mark is in the hand-in and the time clock, and the file is kept as `<id>.findings.json`. New findings after a READY hand-in are a new round, and the earlier ones are kept.
- `office.py round` names a time clock over 1 MB near a slot's start or end, with the `clock archive` command, when there are at least 200 old posts to move.
- Skills: the manager plans the crew to the number of jobs that are ready and counts the grader's session in; finished worktrees come from `office.py worktrees`.
- New tests: `tests/hire_test.py`, `tests/worktrees_test.py`.

Plan 16: rounds of a maker and a reviewer are counted.

- `board.py rounds open|add|cap|close|status|list`: a loop of fix or review rounds with its cap stated before round one. Each round is a number that should fall, on its commit, and the command says GO ON, DONE (at 0) or STOP: at the cap, after two rounds in a row with no strict fall, or with `--until-dry N` after N rounds that found nothing new. A STOP files one failure with the series, and only the user's words raise the cap. The map, `check`, `brief` and `gm.py pulse` name the loops (plan 16).
- `board.py brief` has `rounds` (the open loops) and `width` (the lines `flow.py`'s last build wrote on the longest chain and how many can start at once, and when it was built) (plan 15).
- The manager's skill has a "Rounds" section for a maker and an independent reviewer: the measure and the cap before round one, what to do at a STOP, and a fault the measure missed becomes a lane or a veto. The G.M.'s skill says what to do when the pulse names a loop at STOP (plan 12, step 5).

Plan 17: the effort level, and a brief whose opening is the same for one title.

- **Effort by title.** `[effort]` in the profile maps a title or a role to `low`, `medium`, `high`, `xhigh` or `max`, read as `[models]` is; another word is a profile error (exit 2). `office.py hire` prints `effort: <level>`, the brief an `Effort:` line, and `me` says it. It ships empty: the example's levels were measured on no project yet.
- **Briefs of one title share their opening.** The lines that are the same for every hire of a title come first; the badge's own come last, from `Your badge:` on (the clock-in command, the job, the files, the time, the manager). Commands say `<your badge line>`. The manager's context and a bench's own lines go below the brief, not above it.
- **A gym lane on the effort axis.** `gym_init.py lane add G5 --template effort` starts a lane that runs one job at two efforts and labels each pair paid, wasted, saved, lost, even or floor. A canned answer, or a pair in which neither arm found anything, earns nothing by being cheap. It gives no verdict until a grader fills in its key and prereg.
- `gm.py`, `gym_init.py`, `founder.py`, `sweep.py` and `findings.py` end an error they did not expect with one line and exit 2, as the other tools do. For `sweep.py run` that was exit 1, which means that a lane gave no verdict.

Plan 9: upkeep.

- office.py is split into seven files: office.py is still the command line, and office_core.py, office_brief.py, office_hire.py, office_handin.py, office_round.py and office_clock.py beside it hold the code. No command, output or file format changes. A project gets the new files with the next install.
- office.py's selftest is now tests/office_selftest.py. `office.py selftest [PART ...]` runs it, whole or by part (crew, hire, top, round, rotate, limits). In a project it says that the cases are not installed there and exits 3.
- A brief for a badge that owns one of office.py's parts names `office.py selftest`, as a badge that owned office.py was told before.
- New test: tests/office_parts_test.py.
- `board.py` is now a command and four parts beside it (`board_state.py`, `board_facts.py`, `board_edits.py`, `board_render.py`), installed together. No command line changed, and `import board` still has every name.
- `board.py selftest` runs `tests/board_selftest.py` in the Shiro Foundry repository. A project's copy comes without the cases, says so and exits 3.
- An edit's command line in `board.py` is read by one function, for the edit and for a held edit, so the two cannot disagree on which argument names an item.
- The map's waiters follow `rq.py`'s own rule instead of a copy of its times.
- The map's decision register shows whose question an entry is when someone else filed it, and the session it was relayed from. `board.py brief` has `asked_by` and `relayed_from` under `decisions_open` when the entry has them. A value of the wrong kind in either is named as a warning.
- The tools' own test cases live in tests/<tool>_selftest.py and are no longer part of the tools installed in a project. In the repository `<tool>.py selftest` runs them as before; in a project it says `not installed here` and exits 3. `flow.py selftest` and `plan_flow.py selftest` still check the project's own roadmap, road graph and plans.
- `flow.py selftest` no longer also runs the tool's own cases; those are `flow.py selftest --logic`, in the repository.
- `founder.py doctor --selftest` in a project runs the checks of the roadmap and the plans, and says in one note which tools' cases are not installed. A roadmap that does not parse is now a PROBLEM there.
- `founder.py doctor` also checks for findings.py. A test fails when a new tool or skill is in none of founder.py's lists.
- tests/run_all.py can list a tool's selftest in named parts that run side by side.
- CI has a coverage report of the whole suite, the processes the tests start included, on the run's summary page. It has no threshold and never fails.

The skills' text, reviewed for the first time ([the trial of plan 13](docs/WORKFLOWS.md#the-trial)).

- 62 places where a session that followed the text did the wrong thing or was stuck. The text is fixed in every skill.

Tool faults that the same trial found.

- `founder.py audit` counts an open decision as gating the queue when its Needed before names a planned milestone among other text (`M2 (DATA-01)`, `R1 (M2)`), or a stage the planned shifts reach.
- `board.py check` and `founder.py doctor` name a usage stop or slot hours that differ between the profile and the state, with the command that settles it, and a slot start in the profile that is not written HH:MM. New: `board.py rota slots --from-profile`.
- `founder.py init` git-ignores `__pycache__/`, `doctor` reports it when it is not ignored, and the check's tree line and the brief count untracked files.
- `founder.py push new` writes in the checkout it is run from, and is refused (exit 3) in the main checkout during a freeze or a counted run.
- `board.py decide ask` prints what the new question still needs, `board.py check` names an open register decision with no row in the roadmap, and `flow.py graph` refuses a node or link for one, saying the founder adds the row first.
- `board.py decide withdraw D7 --words "..."` marks an answer the user takes back. The old answer is kept, with the user's words beside it.
- The refusal of a link to a queued shift's push block names `graph node add <id> --type block`.
- `plan_flow.py show` and `trace --up` of a step include its stage, the earlier stages and the decisions that gate them.
- `office.py rotate`, `retire` and `worktrees` count a cherry-picked or rebased branch as merged when `git cherry` finds every commit of it in the main branch.
- `office.py rotate` and `retire` hold a session while a temp or a workflow hired into it has not clocked out, also before it clocks in.
- `office.py handin`: an identity the repository's git config already held at the hire is a warning; one that came or changed during the job stays a PROBLEM.
- `office.py amend --other-model SHA --why TEXT`: the manager lets one commit of a flagged title pass when its trailer truthfully names another model. The reason is kept on the roster and in the hand-in.
- A temp's brief has only orders a temp can follow: foreground commands, no messages, a partial hand-back with its question.
- A READY hand-in tells a builder to clock out, and `hire` says when a session is assigned.
- A grader's badge owns the lane's series file as `lane add` writes it, empty. Points written, changed or removed in the grader's branch are a PROBLEM unless the manager names the file on the badge.
- `sweep.py run` does not start while `sweep-STOP` is in the office (exit 3); it used to run nothing and exit 0.
- A line of the G.M.'s inbox that is not UTF-8 is lost alone, and `gm.py inbox`, `gm.py pulse` and `office.py round` say so.
- `gym_init.py`, and `lanes_for.py check`, started in one worktree with the script of another checkout of the same repository, are refused (exit 3) and name the copy to run. Before, they wrote the lane into the other checkout, or called its gym sound. `lanes_for.py` with a range or `--files` still answers, after a note that names the checkout it read.
- A counted run under a new `prereg_id` or `GRADER_VERSION`, while the lane's series still holds points of the old one, is refused before the collect (exit 2) with the `git mv` to run. Before, it collected and graded, then failed at the publish and the result was lost. `gym_init.py check` lists the same problem for a gym whose runner keeps the starter's rule.
- `gym_kit.Series(fresh=True)` never writes over an archive: a second fresh start in the same second gets a name of its own, and an interrupt after the move does not remove it.
- The refusals and the prereg templates tell the grader what the runner accepts for a changed contract: the new sha256 in `contract.sha256` in place, the old value in a dated amendment.

Faults that a last review of the whole update found, most of them older than it.

- A prereg's bar can no longer be moved once its series holds a counted point: `office.py handin` makes it a PROBLEM, `gym_init.py check` names it, and `gym/run.py counted` and `regrade` refuse it before the collect, with an amendment or without. Points from older versions are held to it too, through the commit they name. Before any point, for a re-pin of `contract.sha256`, and under a new `prereg_id` nothing changes. A gym made before needs the new `run.py` for the runner's own refusal; `handin` and `check` work without it.
- `office.py rotate` and `retire` look at every badge a session held, not only the one hired last, so a session at work or with unmerged work no longer reads SPENT. A branch must be named whole in the hand-off.
- A branch that merged main after its first commit was cherry-picked reads as merged in `rotate` and `worktrees`, and `handin` leaves commits already on main out of the `--commits` line it prints.
- `handin` looks for a grader's series points against main as well as `--base`.
- `assign` refuses a grader's badge to a session that was a manager's.
- `rq.py leave` and a new `run` within the poll: the old process ends and the new job runs.
- Two runs of one second that draw the same run id no longer end the second one with a traceback: it draws another id.
- `sweep.py run --queued-at` does not start (exit 5) when main moved and a lane of the sweep has no row in `lane-inputs.toml`.
- `office.py round` names a counted run that did not pass and has no failure entry, does not ask again for an answer held in a freeze, and prints `freeze off` with `--by`.
- The first grader's pin gets no warning about rewriting one, and the re-pin warnings describe the way the runner takes.
- `hire` accepts files in the profile's reviews and research folders before they exist.
- `office.py ... | head` no longer says that a finished hire failed.
- A question asked during a freeze keeps the number it was given, and an answer given during a freeze keeps the question it answers. Before, a roadmap row added while the question was held moved the numbers, and the answer could be recorded on another question. An answer whose question cannot be found again stays in `board.py pending` with the reason.
- When another question took the number of a held one, an answer given to that number is refused once, with the held question's number in the message.
- Edits still held by an earlier version get their numbers and questions worked out again. Where that is not certain, the questions are filed and the answer is kept and named, to be given by hand.
- `decide list --open`, `check` and `brief` mark a decision whose answer is held as `answered, held until the freeze ends`; it no longer reads as waiting on the user.
- A held edit whose text has a Unicode line separator (U+2028, U+2029, U+0085) is applied after the freeze.
- `usage --badge` with an unknown badge is refused during a freeze too.
- A queued shift whose blocks have no status is `pending` once promoted; `check` and `brief` name its first block.
- `founder.py audit`, `founder.py push new` and `gm.py pulse` no longer stop on a damaged state entry or a null text. They read it as the map does and name each damaged place; the audit then ends with a PROBLEM.
- The check names the first of two roadmap rows with one id as the one that is read, which is what the tools do.
- Committing the road graph's two files with the map no longer brings the warning that work was committed after Now.
- `founder.py doctor` in a repository with no commit asks for the first commit, not for another main_branch.
- Printed `freeze off` (board tools) and `plan_flow.py build` commands carry `--by`.
- The walkthrough in docs/getting-started.md runs as printed in a new project: the first hire passes `--force-files` for a folder the job creates, and the blocks file and the crew list go under `out/foundry/`, so they no longer stop a counted run as untracked files.
- The documents name the current G.M. where the chart tools take its badge, `cancelled` among the clock-out results, `graph repair` and `founder.py push new` among what a freeze refuses, and `.foundry/gm.toml` among what `founder.py init` writes.
- `tests/doc_links_test.py` checks every relative link and anchor of the documents and the skills.

Upgrading from 0.3.0.

- Run `install.py` once with `--force`: with no list of what an older version installed, it cannot tell your changes from old files. Each file that differs is kept beside the new one as `.bak`. Give the same `--hooks`, `--skills` and `--tools-dir` as before.
- With hooks: put the new block of `docs/hooks.md` in the settings. The two old scripts still work, at their old speed.
- `founder.py doctor` calls a project that does not git-ignore `__pycache__/` a PROBLEM; `founder.py init` adds the line.
- `board.py check` now exits 1 for wrong types in a state edited by hand, for an open decision of the register with no row in the roadmap, and for a usage stop or slot hours that differ between the profile and the state. Each line names the command that settles it.
- A gym made before keeps its own `run.py` and `gym_kit.py`. A sweep of more than one lane, and the runner's own refusal of a moved bar, need the new `run.py`: copy `templates/gym/run.py` from the tools' folder over `gym/run.py`, put back your `LANES` lines and any change of your own, run `python gym/run.py selftest` and commit. With the old runner every lane after the first is refused (exit 2) until the records before it are committed.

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
