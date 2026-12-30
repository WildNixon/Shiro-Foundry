# Tools reference

Every tool is one Python file under `paths.tools` (default `scripts/foundry`). They use the standard library only; `segno` is optional and draws the badges' QR plates. Each tool's module docstring is its own command reference, and it is the truth where this page and a tool differ.

Conventions on this page:

- Commands are written `python scripts/foundry/<tool>.py ...`. Run the manager's and the founder's commands from the main checkout. An employee copies the absolute paths from its brief.
- `LINE` is a whole badge line, in quotes. An id is the short form: `MGR-1`, `EMP-07`.
- "Office" is `paths.office` in the main checkout (default `out/foundry`). File shapes are in [state.md](state.md).
- Every tool with commands has a `selftest`, except `gym_init.py`, `findings.py` and `calc.py` (their checks are `tests/gym_init_test.py`, `tests/findings_test.py` and `tests/calc_test.py`). A tool's own cases are in `tests/<tool>_selftest.py` of the Shiro Foundry repository, work in a temp folder, and are not installed: in a project `<tool>.py selftest` says `not installed here` and exits 3. Two selftests check the project's own files and work everywhere: `flow.py selftest` (the roadmap and the road graph) and `plan_flow.py selftest` (the plans). `flow.py`'s own cases are `flow.py selftest --logic`.
- A profile that cannot be read stops every tool: it prints `foundry: the profile cannot be read: ...` on stderr and exits 2, and nothing is done. That covers a TOML error, a file that is not UTF-8, a key of the wrong kind, an `[effort]` level that is none of the five, and a `FOUNDRY_PROFILE` that names no file. Only `foundry_profile.py` (`where`, `show`) and `founder.py` go on, and each names the problem. See [troubleshooting.md](troubleshooting.md#the-profile-does-not-parse).
- Every tool answers `--version` as its first word (one line: the tool, the version, `(Shiro Foundry)`). The version is `VERSION` in `foundry_profile.py` and is kept nowhere else in the tools. `--help` or `-h` after any command prints how it is used, exits 0 and runs nothing. What follows a bare `--` belongs to the command queued there. Both answer with a profile that cannot be read too, when `--help` stands right after the command.
- `journal.py`, `flow.py`, `plan_flow.py`, `lanes_for.py`, `foundry_profile.py`, `gm.py`, `gym_init.py`, `founder.py`, `sweep.py`, `findings.py` and `calc.py` end an error they did not expect with one line on stderr, `<tool>: stopped by an error it did not expect ...`, that names the file in hand, and exit 2. `FOUNDRY_DEBUG=1` prints the traceback before it.

| Tool | For | Run by |
|---|---|---|
| [`founder.py`](#founderpy) | Scaffold a project, check the install, audit the roadmap, start a push draft | Founder |
| [`office.py`](#officepy) | Badges, the time clock, the roster, briefs, hand-ins, the freeze, the round | Everyone |
| [`gm.py`](#gmpy) | The general manager's desk: the pulse, the inbox, corrective actions | General manager; a manager asks |
| [`rq.py`](#rqpy) | The queue for the shared resource's seats | Everyone who has a resource job |
| [`sweep.py`](#sweeppy) | A counted run of every lane, one at a time | Manager |
| [`board.py`](#boardpy) | The progress map, the check, the brief, every state edit, the decision register | Manager (founder for decisions; employees read only) |
| [`journal.py`](#journalpy) | The shift journal | Everyone logs; the manager plans |
| [`flow.py`](#flowpy) | The workflow page and the road graph | Founder, general manager and manager edit; everyone reads |
| [`flow_graph.py`](#flow_graphpy) | The road graph's edit commands, run as `flow.py graph ...` | Founder, general manager and manager |
| [`flow_page.py`](#flow_pagepy) | The canvas the chart pages share (a library, no commands) | Nobody directly |
| [`plan_flow.py`](#plan_flowpy) | Plan charts | Founder, general manager and manager make; everyone reads |
| [`lanes_for.py`](#lanes_forpy) | Which gym lanes a change can move | Manager |
| [`gym_init.py`](#gym_initpy) | Start a gym, add a lane, check the gym | Founder or the first grader |
| [`findings.py`](#findingspy) | Join what several readers found into one list, and print it as a table | Manager; a reviewer checks its own file |
| [`calc.py`](#calcpy) | Work out a number exactly, and check the `calc:` lines of a report | Everyone |
| [`foundry_profile.py`](#foundry_profilepy) | Print the profile in force | Anyone |

---

## founder.py

The founder's own tool. It scaffolds and reads; it does not write the roadmap or the queue.

| Command | What it does |
|---|---|
| `founder.py init [--project NAME] [--resource NAME] [--gym]` | Writes the starter profile (`.foundry/foundry.toml`), the rules file, what the G.M.'s desk measures (`.foundry/gm.toml`), a starter roadmap, the state (through `board.py init`) and the git-ignore lines for the office, the built pages, the crew's worktrees folder (`git.worktrees`) and Python's bytecode (`__pycache__/`, when the project does not ignore it yet). `--resource` names the shared resource in the profile. `--gym` also runs `gym_init.py init` and git-ignores `out/gym`. Never overwrites: a file that exists is kept and named. The starter roadmap opens with a `<!-- STARTER` line, and the new state takes no milestone or decision from it |
| `founder.py doctor [--selftest]` | Checks the interpreter, the profile, every tool (one `ok` line when all are there), the installed files against `.foundry/installed.json` (one `ok` line with the version; a missing tool or two versions mixed is a PROBLEM, changed files are listed in a note), every skill, that the office, the built pages, the worktrees folder and the tools' bytecode are git-ignored (each a PROBLEM when not), the state (a note where its usage stop or slot hours differ from the profile's, with the command that settles it), the roadmap, the hooks (each one the settings run is tried once on a sample call; a PROBLEM when it does not refuse it), `segno`. `--selftest` also runs the selftests that are here: in a project the checks of its roadmap and its plans (`flow.py`, `plan_flow.py`), with one note that names the tools whose own cases are not installed; in the Shiro Foundry repository every tool's own cases too |
| `founder.py audit [--json]` | The roadmap audit in one read: distance to the goal by tier, top-tier requirements no milestone names, duplicate ids, the queue's gaps, open decisions that gate the current or a queued shift (its milestone, or a stage the shifts reach, is named in Needed before), decisions open a week, failures with no plan, managers' proposal files, usage against the stop, then what `flow.py selftest`, `flow.py brief` and `board.py brief --keys warnings` print. A damaged part of the state is read as the map reads it, and is a PROBLEM that names its place (`decisions[0]`). Writes nothing |
| `founder.py push new NAME [--title TEXT] [--by FDR-1]` | Writes a push plan's starter, `<paths.handoff>/<date>-<name>-draft.md`, with the usage budget, the resource's seats, the open failures and the open decisions filled in from the state. It writes in the checkout it is run from. In the main checkout it is refused during a freeze or a counted run. `--by` is the badge id |
| `founder.py selftest` | Its own cases, in the Shiro Foundry repository only |

**Exit codes.** `init`: 1 when a PROBLEM line printed. `doctor`: 1 when a PROBLEM line printed. `audit`: 1 when it printed a PROBLEM. `push new`: 2 when the name is empty or the draft exists, 3 when a freeze or a counted run holds the main checkout.

**Reads.** The profile, `.foundry/installed.json`, the templates (`<tools>/templates/`), the state, the roadmap, `.claude/skills/` (and `~/.claude/skills/`), `.claude/hooks/`, `.claude/settings.json`.

**Writes.** `init`: `.foundry/foundry.toml`, `.foundry/rules.md`, `.foundry/gm.toml`, `paths.roadmap`, `paths.state` and the map (through `board.py init`), `.gitignore`. `push new`: one file under `paths.handoff` of the checkout it is run from. Nothing else.

---

## office.py

The crew office: badges, the time clock and the roster for the founder, the one manager and its employees.

**Exit codes.** 0 done. 1 a check that found something (`handin` NOT READY; `timers show` with a bad entry or no file). 2 a command line that cannot be read, a `--files` path whose folder is missing, or a fault nothing foresaw (one line on stderr; `FOUNDRY_DEBUG=1` prints the traceback). 3 refused; the message says why. A damaged roster, key or state is refused in one line and never written over.

**Reads.** The profile; the state file (`shift.id`, `shift.crew_max`, `rota.slots`, `tooling_known`, and for the round: usage, decisions, failures); the office; the queue's files; git (for `handin`, `me`, `clock-out --commits`).

**Writes.** Only in the office: `badge_key.json`, `roster.json`, `timeclock.jsonl`, `timeclock-<date>.jsonl`, `badges/<id>.svg`, `handins/<id>.md`, `handins/<id>.findings.json`, `freeze.json`, `handins-seen.json`, `manager-timers.json`, `briefs/handoff-*.md`, `briefs/<id>-start-here.md`, `adr-next.json`. It never writes the tree.

**Its files.** `office.py` holds the command line. The code is in six parts beside it, installed with it; each imports only from those before it, and run by itself answers `--version` and `--help` only: `office_core.py` (the profile, times, the office's files and locks, the badge line, the queue as the office reads it, who is where), `office_brief.py` (titles, file patterns, the brief), `office_hire.py`, `office_handin.py`, `office_round.py` (the freeze, the round, rotation, worktrees, the hand-off, the timers) and `office_clock.py` (the badge and clock commands). Another tool imports `office` and reads every name of a part from it.

**Its selftest.** `office.py selftest [PART ...]` runs `tests/office_selftest.py` of the Foundry repository; the parts are `crew`, `hire`, `top`, `round`, `rotate` and `limits`, all of them with no word. In a project it says that the cases are not installed there and exits 3.

### Badges and hiring

| Command | Who | What it does |
|---|---|---|
| `office.py found --name NAME [--relieve] [--session local_...]` | Founder | Mints the one FOUNDER badge (`FDR-n`). Refused while another founder badge is on the clock, unless `--relieve`. The founder is outside the headcount and never hires |
| `office.py gm --name NAME --words "..." [--relieve] [--session local_...]` | The session where the user typed the words, or the manager | Mints the one general manager badge (`GM-n`), only on the user's own words. Outside the headcount; it hires no one |
| `office.py appoint --name NAME [--relieve] [--session local_...] [--this-slot \| --slot day\|swing\|night]` | Manager | Mints the one MANAGER badge (`MGR-n`). Refused while another manager is on the clock and UP, unless `--relieve`. A manager appointed within 20 minutes of the next slot's start is that slot's manager; `--this-slot` keeps the current slot. `--slot` names the slot now, or the next one in the last hour before it starts |
| `office.py hire --by MGR_LINE --name N (--role R \| --title T) --kind session\|temp --job TEXT --eta 90m [--lane G1] [--rq \| --seat NAME] [--files TEXT] [--done-when TEXT] [--force-files] [--adr] [--model ID [--force-model]] [--base-check SHA,SHA...] [--limit AREA=N,...] [--size-ok "..."]` | Manager | Mints an employee badge (`EMP-n` for a session, `TMP-n` for a temp) and prints its line and a ready brief. A session's brief is also written to `<office>/briefs/<id>-start-here.md`, whose first line names the project folder: a session the user opens needs one line, "Read that file and do it" |
| `office.py hire --by MGR_LINE --name N --title reviewer\|scout\|triager --kind workflow --agents N [--total N] --budget 200k --job TEXT --eta 40m [--files TEXT] [--done-when TEXT] [--model ID]` | Manager | Mints one badge (`WFL-n`) for a script that runs many agents, and prints its line and brief. See below |
| `office.py assign ID --session local_... [--by MGR_LINE] [--dry-run]` | Manager | Records the session the app returned for a badge (a manager's or a founder's too). `--dry-run` lists the badges and lanes the session has held, says whether `assign` would be refused, and writes nothing |
| `office.py amend ID --by MGR_LINE [--job TEXT] [--add-files TEXT \| --set-files TEXT] [--done-when TEXT] [--eta 2h] [--rq \| --seat NAME] [--force-files] [--limit AREA=N,...] [--other-model SHA,SHA --why TEXT]` | Manager | Widens, narrows or rewords a badge's job. Logged in the time clock. `--other-model` lets `handin` pass these commits of a flagged title whose trailer truthfully names another model; the reason in `--why` is kept on the roster and in the hand-in. It holds for that sha only, and is taken for a badge that has clocked out too when nothing else is amended. It prints the same `! overlap:` lines as `hire` for the files given. The start-here file is not rewritten; `amend` says so |
| `office.py brief ID --by MGR_LINE` | Manager | Reprints a badge's line and its brief as the roster has it now |
| `office.py verify LINE` | Anyone | Checks a line: `genuine: ...` or a refusal |
| `office.py badge ID` | Anyone | Redraws a badge's plate and prints its line. The plate needs the optional `segno`; without it `badge` says so, and everything else works |

`hire` in detail:

- `--role` is `builder`, `grader`, `reviewer` or `scout`. `--title` names the card the badge is hired on and sets the role. The built-in titles: `builder`, `fixer` (role builder; session or temp); `grader` (role grader; session only; independent); `reviewer` (role reviewer; session or temp; independent); `scout`, `triager`, `cleaner` (role scout; temp or session). A project adds titles under `[titles]` in the profile. `--role` alone hires on the role's own card.
- `--eta` is how long the job takes: `90m`, `2h`, `1h30m`. A bare number is minutes. More than 14 days is refused.
- `--rq`: the badge reaches the shared resource through `rq.py run --id <its id>`, any seat; many badges share the queue. `--seat NAME`: one seat of its own. Both are refused when the profile names no shared resource.
- `--files`: the files the badge owns, comma-separated prefixes or globs. A pattern whose folder does not exist is refused (exit 2) unless `--force-files`; the profile's report folders (`paths.reviews`, `paths.research`) may not be there yet.
- `! overlap: ...` names each badge on the clock (hired and not in yet counts) whose file patterns can cover a file the new one's cover, with the pattern. Two patterns are compared as text, by the rules the hand-in check uses (`*` and `**` both cross folders, a folder is everything under it); no folder is read. A warning, not a refusal. Left out: two readers (reviewer, scout) in the reviews and research folders, unless both name the same file, and the two gym files every grader holds for its own lane's lines.
- `--size-ok "..."`: the user's own words that let a grader be hired for a new lane the gym's size budget has no room for. Kept on the roster as `size_ok`, only when they were needed.
- `--adr`: reserves the next decision-record number (`NNNN`) for the badge and prints it in the brief.
- `--model`: the model the brief names, kept on the roster. Without it the brief prints `Model: <id>` when the profile's `[models]` names the title or the role (the title first). For a title with a `[flagged.<title>]` table, a `--model` other than the table's needs `--force-model`.
- `--lane` on a grader adds the lane's own files (contract, prereg, the series file while it is empty, lane file, its rows in the runner and `lane-inputs.toml`, collectors) to `--files`. `hire` prints `! no builder: ...` when no checkpoint of that lane names a current builder (a builder's badge on the roster, not revoked): the grader then cannot be shown independent of anyone ([gym.md](gym.md#who-graded-and-who-built)). A warning, not a refusal.
- A level in the profile's `[effort]` for the title or the role prints `effort: <level>` after the hire line and `Effort: <level>` in the brief. No table: no line. The tool sets no session's effort.
- The brief's order: the lines that are the same for every hire of a title first, then the badge's own from `Your badge:` on (the clock-in command, the job, done-when, the lane, the files in sorted order, the limits, the base check, the tests, the time, the manager). Two briefs of one title share their opening, so a cached prefix is reused. The commands say `<your badge line>`; the line itself is printed once, in the clock-in command.
- `--base-check`: the brief says which of these commits the main branch lacks and which branches hold them.
- `--limit AREA=N`: the net lines this badge may add in an area of `.foundry/gm.toml`; `handin` makes more than 20 past it a PROBLEM.
- The brief's push rule follows `git.push`: `false` (the default) prints "no push"; `true` prints "push only your own branch, never the main branch".

**A workflow** (`--kind workflow`) is one badge for the whole run, and counts as one toward `crew_max`. The session that starts the script holds the badge; the script's agents punch nothing.

- `--agents`: how many work at once. `--total`: how many in the whole run (default: the same). `--budget`: the tokens the run may spend, as `200k`, `1.5M` or a whole number. The tool keeps the three on the roster and prints them in the brief; it counts no token itself.
- Refused (exit 3), each with the way out in the message: the roles builder and grader; no `--budget` or no `--agents`; `--limit`, `--adr` or `--base-check` (it commits nothing); more at once than `limits.workflow_agents`, every run on the clock counted together; more in the run than `limits.workflow_total`; a shift with no `workflow_ok`; a newest usage point older than 4 hours, or none; usage within `limits.workflow_usage_margin` points of the stop.
- It has no session of its own (`assign` is refused): it runs in its host, the hiring manager's session, and ends with it. `rotate` holds that session while the run is hired or on the clock, and does the same for a temp. `end-shift` treats a run as it treats a temp.
- `amend` changes its job text, files and estimate. Its agents and budget stay as hired: clock it out and hire again for others.

`hire` refuses (exit 3): an unknown title or role; a title whose profile card is broken; a kind the card does not allow; a grader as a temp; a grader with no `--lane`; a second grader for a lane on the shift; `--rq` or `--seat` with no shared resource; a `--seat` another badge holds; any hire while the shift has no `crew_max`, has one that is no number, or is at it; a grader for a new lane (no file under the gym's `lanes/`) when `.foundry/gm.toml` gives the gym a `max` and the room left under it is less than the median size of the lanes there, unless `--size-ok`. With no `gm.toml`, or no `max` for the gym, nothing is refused for size; a `gm.toml` that does not read refuses nothing either, and the hire prints `! gym room: not checked`.

### The clock

| Command | Who | What it does |
|---|---|---|
| `office.py clock-in --badge LINE` | Everyone | Presents the badge. Refused for a changed line, a revoked badge, one already on the clock, or one that clocked out as `done`, `handed-off` or `cancelled` (new work is a new hire) |
| `office.py progress --badge LINE --pct N [--eta 40m\|17:50] [--note TEXT] [--waiting-on EMP-07\|MGR-3-counted] [--run DIR]` | Everyone | Posts progress. `--eta` is the time left (a bare number is minutes), a clock time, or a date and time for a job held until then (`2030-01-15T08:00`); one more than 14 days off is refused. `--waiting-on`: not STALE or OVERDUE while that badge's (or queue id's) job holds a seat or waits. `--run`: a run folder, recorded by its absolute path |
| `office.py me --badge LINE` | Everyone | Your own record: the brief again, what the manager amended, the manager on the clock, a freeze, your place in the queue and an estimate of its start. Writes nothing |
| `office.py status [--badge LINE] [--json]` | Everyone | `me` with a badge; the roster without one |
| `office.py roster [--json]` | Everyone | Who is on the clock, their job, percent and approximate finish; the shared resource's seats, who holds each and who waits; a freeze or a counted run. In the JSON a badge's `plate` is its plate file, or null when none was drawn |
| `office.py runs [--id EMP-07]` | Everyone | The run folders the crew posted, newest first |
| `office.py fail --badge LINE --what TEXT [--lane L] [--run-id R] [--verdict V] [--plan TEXT]` | Everyone | Reports a failure. It gets a report number, `R<seq>`; the manager files it with `board.py fail --from R<seq>` |
| `office.py clock-out --badge LINE --result done\|partial\|failed\|handed-off\|cancelled [--note TEXT] [--commits a,b]` | Everyone | Clocks out. A sha the repository does not hold is refused. `done`, `handed-off` and `cancelled` (a badge hired by mistake and never used) close the badge: `clock-in` refuses it afterwards, and follow-up work is a new hire |
| `office.py clock-out --by MGR_LINE --id EMP-07 --result lost\|cancelled [--note TEXT]` | Manager | Clocks out an employee who is gone (`lost`), or a badge hired by mistake (`cancelled`) |
| `office.py clock archive --before DATE --by MGR_LINE` | Manager | Moves the progress posts nothing reads any more, from before `DATE` (`YYYY-MM-DD`), out of the time clock into `timeclock-<DATE>.jsonl`. Only posts of badges off the clock move, and each such badge keeps its last ones; every other punch stays ([state.md](state.md#the-clocks-archive)). The roster, the round, the map and the flow page read the same before and after. Refused for a day that is not past |

A line of the time clock that cannot be read is skipped, and a value that cannot be real (an estimate in the year 60000) is left out of its event. `roster` and `round` say so in a `note:` line that names the lines.

### Hand-ins

| Command | Who | What it does |
|---|---|---|
| `office.py handin --badge LINE [--base main] [--commits a,b] [--file REPORT.md \| --text "..."] [--findings FILE]` | Employee | Run in your own worktree before clock-out. Checks the branch against the badge and writes `<office>/handins/<ID>.md` with the report file's text |
| `office.py handin --badge LINE --repo DIR --by MGR_LINE` | Manager | The same check, run for an employee. Logged under the manager, so it does not count as the employee being heard |

`handin` takes the report once: `--file` for a file, or `--text` for a hire that cannot write one (a temp in an isolated worktree). A text report is held to every check a file is. `--file` given twice is refused. A warning says when `FOUNDRY_PROFILE`, `FOUNDRY_MAIN_BRANCH`, or a `FOUNDRY_MEASURE_*` or `FOUNDRY_PATHS_FLOW*` variable was set for the check: each stands in for the profile and can move the walls, so the manager runs it again without them.

`--findings` takes the findings as records ([`findings.py`](#findingspy)), with a report or without one. A file that does not read is a PROBLEM for each fault. The count by severity and by mark is in the hand-in file and in the time clock's event, and the file is kept as it was given, `<office>/handins/<ID>.findings.json`. A re-run without `--findings` reads the kept file again, so a fault in it stays until a good file is handed in (`[]` for none). When a new report moves an earlier READY hand-in to `<ID>.<n>.md`, its findings move to `<ID>.<n>.findings.json`. New findings under the same report are a new round too: the READY hand-in and its findings are moved, not overwritten.

Each `calc:` line of the report is worked out again ([`calc.py`](#calcpy)), with the files it names read in the badge's worktree (in the main checkout for a workflow). A false one is a PROBLEM that gives the right value. The filed hand-in lists every claim with its result, and names the files that git does not keep. A report with percentages and no claim gets a note, which is neither a problem nor a warning.

A workflow's hand-in is its report alone: no branch, worktree or commit is looked at, and `--commits` is refused. No report is a PROBLEM. A warning names each of the lines `Run:`, `Agents:` and `Not covered:` the report lacks, more agents than the hire allowed, and untracked files in the main checkout newer than its clock-in.

`--base` is the branch you were cut from (default: the profile's `main_branch`). Without `--commits`, the commits checked are those on the branch past the base. A re-run without `--file` keeps the report an earlier run filed. An earlier READY hand-in with a different report is kept as `<ID>.<n>.md`. The hand-in file's heading names the badge, its title and READY or NOT READY.

What it checks. A **PROBLEM** makes the hand-in NOT READY (exit 1); a **warning** must be explained in the report.

The three walls (the road graph, the measure's files, a run's records) read more than each commit's own file list. They also read the branch's tree against the base: what the branch changed since the fork, and where its tree differs from the base now. So a merge that kept one side (`git merge -s ours`), or a commit left out of `--commits`, does not hide a change. A path where only the base moved on since the fork is not held against the badge.

The walls always stand against the profile's main branch as well as `--base`. `--base` names the branch a badge was cut from, for the check of its own files; a walled change made on that branch would otherwise pass unseen. So whenever `--base` is not the main branch there is a warning saying both were checked, and when the main branch is not in the repository at all, it is a PROBLEM for any badge but the manager's.

| Check | Result |
|---|---|
| A named commit does not exist | PROBLEM |
| The tree is not clean (the untracked `--file` report does not count) | PROBLEM |
| The branch changes the road graph's files (any badge but the manager's, the founder's or the G.M.'s) | PROBLEM: `your branch changes the road graph ...` |
| The branch changes a path under `measure.grader_owned` (any role but grader) | PROBLEM: `your branch changes the measure's files ...` |
| The branch changes a path under `measure.records` (any badge that is neither a grader nor the manager) | PROBLEM: `your branch changes a run's records ...` |
| A grader's branch brings or changes points in its lane's series file, and the badge does not name that file itself (`--files`, `amend --add-files`). Looked for against the main branch as well as `--base` | PROBLEM: `your branch changes the points of ...` |
| The branch moves the bar of a prereg whose series holds a point under the same `prereg_id`, in place, with a dated amendment or without ([gym.md](gym.md#the-bar)) | PROBLEM: `your branch moves the bar in ...` |
| It changes another field of such a prereg in place (not the pin, the amendments, a title or a comment) | warning |
| Changed files outside the files the badge owns | PROBLEM (it names any entry of the badge's list that cannot be checked) |
| The repository's own git config sets `user.name` or `user.email` | PROBLEM when it appeared or changed since the hire, or the badge has no record of the config at its hire; a warning when it was the same at the hire |
| The `--findings` file does not read | PROBLEM, one for each fault (ten at most, then the count) |
| A `calc:` line of the report is false | PROBLEM, with the right value (ten at most, then the count) |
| A `calc:` line cannot be read or cannot be told, or the project's tools have no `calc.py` | warning |
| A flagged title's commit lacks the profile's trailer line | PROBLEM; a warning with the manager's reason when its trailer names another model and `amend --other-model` lets that commit pass |
| The profile's `measure.handin_check` command exits non-zero | PROBLEM |
| No commit past the base | warning |
| The main branch has commits the branch lacks; commits already in the main branch as copies (the `then:` line leaves them out of `--commits`) | warning |
| A commit adds what reads as a `git config user.*` write | warning |
| The branch changes or removes a contract or prereg that the main branch's prereg pins | warning |
| `measure.handin_check` is set and did not run (no changed file matches `measure.handin_check_paths`, a timeout, it could not start) | warning |
| A counted run is in the queue, or a freeze is on | warning |
| The badge has a `--limit` and the branch's net lines in that area are more than 20 past it | PROBLEM |
| The worktree holds one of the profile's `git.build_dirs` | its size is printed |
| The badge names no checkable file list | warning |
| `--base` is not the profile's main branch (the walls were checked against both) | warning |
| The main branch is not in this repository, so the walls cannot be checked against it | PROBLEM (a warning for the manager's badge) |
| `git diff` of the branch against the base did not run, so the walls saw only the commits | warning |

### The round, the rotation and the hand-off

| Command | Who | What it does |
|---|---|---|
| `office.py round [--by MGR_LINE] [--json]` | Manager | The manager's wake-up: what needs the manager, most pressing first (usage, what waits on the user, a counted run or freeze, reports not filed, a lane whose latest counted run did not pass and has no failure entry, new hand-ins, STALE or OVERDUE crew, the journal's plan; within an hour of a slot's start or end, a time clock over 1 MB when at least 200 old posts can be archived), then the crew, the seats and a `first: ...` line. Only a live `<ID>.md` counts as a hand-in; an earlier one kept as `<ID>.<n>.md` is not listed. With `--by` it also posts the manager's heartbeat and marks the listed hand-ins seen. Without it, it writes nothing |
| `office.py end-shift --by MGR_LINE [--lose-temps] [--out crew.json]` | Manager | The slot's crew summary. A temp that never clocked in is clocked out as lost; one that did stays on the clock, a silent one too (`--lose-temps` clocks every temp out as lost). A workflow is treated the same, and one still going is named with the session it ends with. `--out` writes the log entry's crew list as JSON, for `board.py log add --crew-file`. It also runs the chart tools' selftests and the profile's `commands.end_shift`, and prints a NOTE for each with a problem |
| `office.py rotate --by MGR_LINE [--json]` | Manager | One line for each session the roster knows: SPENT (its work is handed in, clean, and its tip is in the main branch, or every commit of it is there as a copy (`git cherry`), or its branch is named in the newest hand-off file; and no other badge the session held is on the clock, has a job in the queue or a question at the desk, or left a dirty worktree or an unmerged branch that still exists), HOLD and why, or NEVER; then the idle benches and the seats the next block needs. Writes nothing |
| `office.py worktrees [--json]` | Anyone | The finished worktrees: branch merged into the main branch, clean, and tied to no badge on the clock. Each has its `git worktree remove` line. Then the others, each with what holds it. Removes nothing |
| `office.py retire ID --by MGR_LINE --archived --words "..."` | Manager | Records that a SPENT session was archived, on the user's word; `assign` then refuses that session |
| `office.py handoff --by MGR_LINE [--out FILE]` | Manager | Writes the next manager's hand-off brief as Markdown (default `<office>/briefs/handoff-<slot>-<YYYYMMDD>.md`) and prints its path. Three sections are left for the manager to fill by hand. Never overwrites: a second call writes `<name>-2` |
| `office.py timers init --by MGR_LINE` | Manager | Writes `<office>/manager-timers.json` when it is missing: the round (every `slots.round_every`), and each slot's hand-off (40 minutes before its end) and start |
| `office.py timers show` | Manager | Prints the list and checks its shape. Exit 1: a bad entry, or no file |

`worktrees` in detail. A badge on the clock holds the worktree it handed in from, or an earlier badge of its session did, one it posted a run folder in, and one whose branch or path (whole, or from the main checkout) its job, done-when, files or posted notes name. Also held: a branch not merged (a cherry-picked or rebased one counts as merged when `git cherry` finds every commit of it in the main branch as a copy, and its row says so; a squash of several commits cannot be told from unmerged work, and the line says that), a detached HEAD, a locked one, one whose folder is gone (`git worktree prune`), the main branch's own, the one the command runs in, one with files in `<paths.office>/private/`, one that is not clean. A branch no commit was ever made on is held while the office knows no worktree of some badge on the clock: it may be that badge's new one. The list and the merged branches are one git command each; the search for copies and `git status` run only where nothing else holds the worktree. Exit 3 when the main branch is not in the repository.

The tool creates no timer. The manager creates them in its session; the file is the list.

### The freeze

| Command | Who | What it does |
|---|---|---|
| `office.py freeze on --by MGR_LINE --why TEXT [--lane G1] [--max 3h]` | Manager | Holds the main checkout still for a counted run. Writes `freeze.json`. `--max`: how long it should last at most, with its unit (`30m`, `3h`); a bare number is refused (exit 3). Past it the freeze reads STALE. A second `on` is refused until `off` |
| `office.py freeze off --by MGR_LINE [--note TEXT] [--force]` | Manager | Lifts it. A freeze a counted sweep or counted run set (its `why` starts "counted sweep", or its `by` is a `-sweep` or `-counted` id) is refused (exit 3) without `--force`: the sweep may still be running, and it lifts its own freeze at its end |
| `office.py freeze show [--json]` | Anyone | Whether a freeze is on, by whom, since when |

`on` and `off` are punches in the time clock. While a freeze is on, the roster and every `me` say FREEZE, `board.py` holds its edits, and `flow.py graph` edits, `gym_init.py init` and `lane add`, `plan_flow.py new` and `founder.py push new` are refused in the main checkout ([concepts.md](concepts.md#the-freeze-during-a-counted-run)). A project with a shared resource usually needs no `freeze on`: the counted run's queue id marks it.

A `freeze.json` that cannot be read, or whose time or length is not a sane one, reads as a freeze that is on, by "unknown", with the reason in `why`: a tool that cannot tell holds still. `freeze off` removes it.

`--eta` (of `hire`, `amend` and `progress`) is the one place a bare number is still read, as minutes.

---

## gm.py

The general manager's desk. Its badge is minted by `office.py gm`, and `--by` is that signed line while it is on the clock.

**Exit codes.** 0 done. 1 the pulse has something to correct, or `size` found an area over the most allowed (only over what was expected is 0: that is not a limit). 3 or a message starting `refused:`: nothing was written.

**At the desk** means on the clock and heard from. A general manager not heard for `limits.manager_stale_min` counts as absent: `inbox list`, the pulse and `board.py brief` say the desk is empty and why, and `decide ask` takes a manager's question with no inbox entry. One `office.py progress` puts it back.

**Reads.** `.foundry/gm.toml` (every key optional; [profile.md](profile.md#foundrygmtoml)), the state, `<paths.handoff>/shifts/*.json`, the office, git. **Writes.** Only `<office>/gm/`: `inbox.jsonl`, `actions.jsonl`, `pulse.jsonl`. A line of the inbox that is not UTF-8 or not a JSON object is left out alone; `gm.py inbox`, `gm.py pulse` and `office.py round` name it.

| Command | Who | What it does |
|---|---|---|
| `gm.py pulse [--json] [--no-goal]` | General manager | The goal's lines met, lines no block works toward, blocks that name no line, the crew, the last commit, usage, each area's size, and a numbered list of what to correct (a loop of rounds that stands at STOP is on it, and so is each damaged part of the state). `--no-goal` skips the goal command |
| `gm.py size [--root DIR] [--with BRANCH ...]` | Anyone | Only the size table, over the files git does not ignore, those of a checked-out submodule included. `--with`, once for each branch, measures the tree as it would be with those branches merged, in a scratch folder: nothing in the checkout changes. It does not count submodules, and says so. An unknown branch, or one that does not merge cleanly, is refused. `--root` measures another checkout |
| `gm.py inbox ask --from MGR-3 --question "..." [--options "a \| b"] [--recommend "a"] [--blocks "Q8"]` | Manager | Files a question. With nobody at the desk it prints the `board.py decide ask` line to use at once |
| `gm.py inbox list [--open]`, `inbox show Q3` | Anyone | The questions and where each stands |
| `gm.py inbox rule Q3 --by LINE --ruling "..." --source "..." [--settled]` | General manager | Rules from a source. Refused with no source, for a question already filed as a decision, and for one that touches what is the user's unless `--settled` |
| `gm.py inbox escalate Q3 --by LINE [--recommend "a"] [--why "..."]` | General manager | Takes it to the user; prints the `decide ask` line |
| `gm.py inbox close Q3 --by LINE --decision D31` | General manager | The user answered and the manager has been told |
| `gm.py act --by LINE --kind K --what "..." --why "..." [--serves "APP-1"] [--words "..."]` | General manager | Logs a corrective action: `reorder`, `resize`, `stop`, `fix-round`, `review`, `workflow`, `unblock`, `escalate`; or a `research` use. `--kind workflow --badge WFL-01` logs it against one workflow run. Refused without `--words` when it touches what is the user's (a workflow's caps and `workflow_ok` too) |
| `gm.py actions [--last 10]`, `gm.py never` | Anyone | The log; what the general manager may and may never do |
| `gm.py stand-down --by LINE` | General manager | Says how to leave the desk (`office.py clock-out`). Writes nothing |

---

## rq.py

A fair queue over the seats of the one shared resource. One job holds a seat at a time. It refuses to run (exit 2) when the profile names no shared resource.

| Command | Who | What it does |
|---|---|---|
| `rq.py run --id EMP-07 --job "unit tests + lint" --touched "src/app src/core" [--prio 5] [--max 30m] [--wait 4h] [--seat NAME \| --all-seats] [--exclusive] [--no-prepare] [--enforce-max] -- <command>` | Everyone | The preferred way. Queues for any free seat, runs the profile's `resource.prepare` line there, runs `<command>` (a shell command line) with the seat's name in the variable `resource.seat_env` names, then releases the seat with a note naming `--touched`, whatever the command's exit |
| `rq.py take --id EMP-07 --job "..." [--prio 5] [--max 30m] [--wait 4h] [--seat NAME] [--exclusive]` | Everyone | By hand: blocks until this id holds the first seat (or `--seat`), then prints that seat's last release note. Work in that seat only, and release when done |
| `rq.py release --id EMP-07 --note "what ran" --touched "src/app src/core"` | The holder | Frees the id's holds |
| `rq.py leave --id EMP-07 [--note TEXT]` | The waiter | Takes a waiter out of the queue. Its waiting process exits 6 at its next poll |
| `rq.py status [--resource] [--json]` | Anyone | Each seat's holder and minutes of its `--max`, then the waiters. `--resource` also runs the profile's `resource.status` command and prints what it says. `--json` prints one object for other tools |
| `rq.py force-release --by MGR-01 --note "why" [--seat NAME]` | Manager | Frees a hold whose owner is gone. `--by` is the manager's badge id |
| `rq.py selftest` | Anyone | Its rules, on scratch seats in a temp folder, in the Shiro Foundry repository only |

Flags of `run` and `take`:

| Flag | Meaning |
|---|---|
| `--id` | Required. The badge id, not the line. A counted run uses `<badge id>-counted-<lane>`; a sweep uses `<badge id>-sweep` |
| `--job` | Required. What the job is, in words |
| `--prio` | Default 5. Lower runs first: 0 counted runs and their dry runs, 1 the slot-end checks, 2 the critical path the manager names. A waiter older than 90 minutes ranks at 2 |
| `--max` | How long the hold may last. Default `resource.default_max` (30 minutes). Needs a unit, and is longer than zero |
| `--wait` | How long to wait for a seat. Default 4 hours. Needs a unit, and is longer than zero |
| `--seat NAME` | That seat only |
| `--all-seats` | (`run`) Wait until every seat is free, then hold them all. The command runs in the first seat, with the variable `resource.seats_env` names listing every seat held |
| `--exclusive` | Mark the job exclusive: only one exclusive job holds a seat at a time. A job whose `--job` text or command matches `resource.exclusive` is exclusive without the flag |
| `--touched` | (`run`) What the job touches in the seat; written into the release note for the next holder's prepare line |
| `--no-prepare` | (`run`) Skip the prepare line |
| `--enforce-max` | (`run`) End this job at its `--max` plus `resource.max_grace` |

**Times carry a unit.** `--max` and `--wait` take `90s`, `30m`, `2h` or `4h30m`. A bare number is refused (exit 2), and so is a zero time such as `0s`.

**One job per badge.** `run` and `take` refuse (exit 3) an id that already waits or holds a seat. To chain steps, quote the whole chain as one word after `--` (`-- "step-one && step-two"`).

**Whole-resource jobs and backfill.** Behind a waiting `--all-seats` job, another waiter takes a free seat only when its `--max` is 30 minutes or less and ends before the last busy seat's hold reaches its limit. Once the whole-resource job has waited 60 minutes, nothing backfills.

**The prepare line** reads `FOUNDRY_SEAT` and `FOUNDRY_SEATS` (or the names the profile gives them), `FOUNDRY_JOB_ID`, `FOUNDRY_TOUCHED`, `FOUNDRY_LAST_HOLDER`, `FOUNDRY_LAST_NOTE` and `FOUNDRY_LAST_TOUCHED`. Its exit code is printed, not acted on.

**The shell.** Commands run as `<shell> -c "<line>"`. The shell is `resource.shell` when set, else `bash` from the PATH, else `sh`.

**What `run` prints.** `rq: running in seat ...` before the command; `rq: started [<token>]` once the command's shell was started; `rq: finished exit <n> [<token>]` when the command ended by itself; then the release. The token is what the caller put in `FOUNDRY_RQ_TOKEN` (empty brackets when it set none). `rq.py` takes that variable out of the command's environment, so a command cannot print the two lines for itself. `sweep.py` reads them to tell a lane that ran from one the queue never ran. A hold or a wait under a minute is printed in seconds.

**Stopping a `run`.** Every `run` job runs in a process group of its own (on Windows, a job object). An interrupt (Ctrl+C), TERM or HUP where the platform has them, or BREAK on Windows (Ctrl+Break) ends the job with everything it started, releases the seat with a note saying so, and exits 130 (after printing `rq: interrupted`), or 128 plus the signal's number. A stop while `run` still waits takes it out of the queue. A KILL cannot be caught: the job runs on and the seat stays held until the manager's `force-release`.

**Enforcing `--max`** is opt-in: `resource.enforce_max = true`, or `run --enforce-max` for one job. When on, a `run` job (its prepare line included) still going at its `--max` plus the grace (`resource.max_grace`) is ended as a whole group, with everything it started, its seat is released with a note, and `run` exits 124. Off, nothing ends a job: a long hold only reads OVERDUE. A `take` hold is never ended.

**Exit codes.** `run`: the command's own exit code; 2 a usage error or no shared resource; 3 refused (the id already waits or holds a seat); 6 the wait ran out, or the job was taken out with `leave`; 124 ended at its limit; 130, or 128 plus a signal's number, stopped. `take`: 0 held; 3 refused; 6 not taken within `--wait`. `release`: 3 when the id holds no seat. `leave`: 3 when the id is not waiting. `force-release`: 3 when `--by` is not a manager id; 1 when the seat is free.

**`status --json`** prints one object: `resource`, `now`, `enforce_max`, `seats` (each `seat`, `holder`, and for a held seat `job`, `since`, `max`, `overdue`, `all`, `exclusive`, `prio`, `via`; `holder` is null when the seat is free), `queue` (the waiters in order: `id`, `job`, `prio`, `at`, `wants`, `max`, `exclusive`; `wants` is `all`, `any` or a seat's name) and `counted` (`holding` and `waiting`: the ids that mark a counted run). Times are seconds since the epoch.

**Reads.** The profile's `[resource]` table; `rq.seats` in the office (one seat a line), which overrides the profile's list when present.

**Writes.** In the office: `rq.queue.json`, `rq.requeue.json`, `rq.released.json`, `rq.mutex.lock`, and for each seat a lock folder and a last-release note. The first seat uses `rq.lock` and `rq.last`; another seat `S` uses `rq.lock.S` and `rq.last.S`.

---

## sweep.py

The counted sweep: the gym's counted run for each lane, one lane at a time, in the main checkout, stopped the moment the tree it is counting changes. See [gym.md](gym.md#the-sweep).

| Command | What it does |
|---|---|
| `sweep.py run --id MGR-01 --out out/sweeps/<name> [--lanes "G1 G2"] [--queued-at SHA] [--check-only] [--max-per-lane 3h] [--wait 4h] [--touched "what the runs touch in the seat"]` | Runs the sweep |
| `sweep.py status --out out/sweeps/<name>` | The lanes run with their exit codes and notes, those run with no verdict, the lanes the queue did not run, the lane in flight, the lanes left. A lane in flight with no sweep alive reads `VOID: not run` |
| `sweep.py selftest` | Its own cases, in the Shiro Foundry repository only |

| Flag | Meaning |
|---|---|
| `--id` | The badge id of whoever queued it. The queue id (`<id>-sweep`) and the freeze carry it |
| `--out` | The sweep's own folder for its logs and tables. It must lie inside the main checkout under a git-ignored folder, and must not exist yet |
| `--lanes` | The lanes, in order. Default: every lane the gym knows (the `LANES` of the gym's `run.py`; without one, the `*.json` names under `<paths.gym>/prereg`) |
| `--queued-at` | The commit the sweep was asked for (default: HEAD now). When the main branch has moved since, `lanes_for.py` says which lanes the commits between can move, and the sweep does not start if one of them is a lane it would run, or if a lane of it has no row in `lane-inputs.toml` (nothing can tell whether it moved) |
| `--check-only` | Do the start checks, write `source.txt`, run nothing |
| `--max-per-lane` | The longest one lane may take, with a unit (default `3h`) |
| `--wait` | How long one lane may wait in the queue (the queue's own default when left out) |
| `--touched` | Passed to the queue's release note for each lane |

The command of one lane is `measure.counted` in the profile, with `<lane>` replaced. With a shared resource, each lane runs as `rq.py run --id <badge id>-sweep --prio 0 --all-seats --max <max-per-lane> --job "counted sweep: <lane>" -- <command>`.

**The freeze.** With or without a shared resource, the sweep turns the office's freeze on for its whole run and off at its end, because between two lanes its queue id neither holds nor waits. Its `freeze.json` carries one extra key, `sweep` (the sweep's folder). At the end it removes the file only while it is still its own. A freeze this id set by hand (`office.py freeze on`) is kept: the sweep runs under it and leaves it on. A freeze a sweep under this id wrote and left on is taken over, unless that sweep's `alive` file is still fresh: then that sweep is running and this one is refused (exit 3). It does not start while someone else's freeze is on, or the file cannot be read (exit 3). Before every lane the freeze is read again: when the one the sweep runs under was lifted or replaced, the sweep stops there (exit 3) and says which.

**One sweep at a time.** A running sweep keeps `sweep.lock` in the office and removes it at its end. The start checks are made holding `sweep.claim` in the office (created only if it is not there; one left by a killed start is taken over after 5 minutes), so of two sweeps started in the same moment the second is refused (exit 3). A sweep does not start (exit 3) while the sweep the lock names still touches its `alive` file, whatever freeze is on and whoever set it. A lock whose `alive` went stale is a killed sweep's, and is written over.

**The tree.** Before the first lane the main checkout must be clean. Before each later lane, and again after every lane, it must still be at the commit the sweep started at, and clean apart from the run's own records (`measure.records`). Anything else stops the sweep at once (exit 4); a lane during which the tree changed carries the note `tree changed during this lane: ...` on its `runs.tsv` row. HEAD's reflog is compared as well, so a commit that was made and reset away again during a lane is a change too.

**A lane's exit code.** A lane that exits non-zero does not stop the sweep: its exit code is recorded and the grader reads the run. The exit codes listed in `measure.no_verdict_exits` (default `[2, 3]`, the scaffolded runner's "refused" and "the runner failed") mean the command ran and gave no verdict. Such a lane carries `no verdict (exit <n>)` on its `runs.tsv` row, `status` lists it under its own heading, the last summary line counts the two kinds apart, and the sweep itself exits 1. Whatever that key lists, an exit code of 126 or more, or below 0, is never a verdict: those are the shell's own (126 the command cannot be run, 127 it was not found, 128 + n it was ended by signal n) or a kill. The row then reads `no verdict (exit <n>: <what the code means>)`.

**What a lane's command is told.** `FOUNDRY_SWEEP` in its environment is the sweep's folder. The sweep commits nothing between lanes, so a runner that refuses a tree that is not clean leaves the run's records out of that check when the variable is set. The runner scaffolded since 0.4.0 does; an older `gym/run.py` must be replaced ([gym.md](gym.md#the-runners-exit-codes)).

**A lane the queue never ran.** A lane counts as run only when its log holds both of `rq.py`'s lines with the lane's own token: `rq: started [<token>]` and `rq: finished exit <n> [<token>]`. Without both (the queue refused, waited too long, stopped at the prepare line, could not start the shell, failed itself, ended the command at its limit, or was stopped) the row carries `not run (the queue: exit <n>): ...` with `rq.py`'s last line, and the sweep stops (exit 6).

**Stopping it.** A file named `sweep-STOP` in the office pauses the sweep before the next lane (exit 0, and its last line names the lanes not run). No tool removes the file: delete it before the next sweep, which does not start while it is there (exit 3). An interrupt (Ctrl+C), TERM, HUP or BREAK is passed on to the lane in flight; the sweep waits up to 20 seconds for `rq.py` to end the job and release its seats, lifts its own freeze, writes `ended <time> interrupted` and exits 130, or 128 plus the signal's number. If `rq.py` had to be killed, `source.txt` and stderr say that its seats may still be held, until the manager's `rq.py force-release`. A KILL of the sweep itself cannot be caught: its freeze stays on until the next sweep under the id takes it over, or the manager lifts it (`office.py freeze off --force`).

**Exit codes of `run`.**

| Code | Meaning |
|---|---|
| 0 | Every lane was run and gave a verdict, whatever the word (or `--check-only` passed, or `sweep-STOP` paused it between two lanes) |
| 1 | Every lane was run, and at least one gave no verdict (its exit code is in `measure.no_verdict_exits`, or is 126 or more, or below 0) |
| 2 | Usage, or a refusal before anything was written (no `measure.counted`, no lanes, a bad `--out`, an unknown `--queued-at`); or an error the sweep did not expect, one line on stderr (what ran before it is in `--out`) |
| 3 | A freeze stands in the way: someone else's is on or `freeze.json` cannot be read, another sweep is still running, or the freeze this sweep ran under was lifted or replaced before a lane. Or `sweep-STOP` is in the office at the start |
| 4 | The main checkout is not clean, its HEAD moved (or moved and came back), or it changed during a lane |
| 5 | The commits since `--queued-at` can move a lane of this sweep, or that cannot be told (queue it again at the new sha) |
| 6 | The queue did not run a lane (refused, not taken within `--wait`, no shell, ended at its limit, stopped) |
| 130 | The sweep was interrupted (Ctrl+C); 128 plus a signal's number: it was stopped by that signal |

A sweep that stops early (3, 4, 6) exits with that code even when a lane before the stop gave no verdict. `status`: 0, or 2 when `--out` is not a sweep's folder.

**Reads.** `measure.counted`, `measure.records`, `measure.sweep_skip`, `measure.no_verdict_exits`, `resource.name`, `paths.gym`, `paths.office`, `main_branch`; git.

**Writes.** Under `--out`: `source.txt`, `started.tsv`, `runs.tsv` (with a note when the queue did not run the lane, the lane gave no verdict, or the tree changed during it), `<lane>.log`, `alive`. In the office: `sweep.claim` (while it starts), `freeze.json` and `sweep.lock`, for the length of the run. It commits nothing. Its last lines tell whoever queued it to commit the run's records.

---

## board.py

The progress map: where the project is, kept by hand and checked against the gym. Its one hand-kept input is the state file; `write_state` is the state's one writer.

The code is `board.py` and four parts beside it, all installed together: `board_state.py` (the profile's paths and names, the freeze, the state's schema, its reader and its writer), `board_facts.py` (the roadmap, the gym, the crew and the queue as read; what needs attention; what disagrees), `board_edits.py` (every edit, made or held) and `board_render.py` (the page). The parts have no commands: run by itself each answers `--version` and `--help` only. A tool that imports `board` finds every name there.

**Reads.** The state (`paths.state`), the gym's series, prereg, contract and grade files (`paths.gym`), the office (the roster, the time clock, the queue, the freeze), the roadmap's tables (`paths.roadmap`), git.

**Writes.** The state, the map (`paths.map`) and, once there is something to put on it, the page of older entries beside the map (`progress-map-older.html`), and `pending-state.jsonl` in the office for held edits. In a linked worktree every writing form is refused (exit 3): the state and the map are written in the main checkout only.

### Reading

| Command | Who | What it does |
|---|---|---|
| `board.py` (or `board.py build`) | Manager | Builds the map from the state and the gym's series. Prints each warning |
| `board.py check` | Manager | Builds, then prints the shift-start summary and every warning. Exit 1 when a warning is present. When the roadmap names a milestone or an open decision the state lacks, the warning gives the command: `board.py milestone sync`, `board.py decide adopt D<n>` |
| `board.py check --no-build` | Anyone | The same summary; writes nothing. The form an employee uses |
| `board.py open` | Manager | Builds, then opens the map in the browser |
| `board.py brief [--full] [--keys a,b]` | Manager, founder | One compact JSON; writes nothing. Warnings come first. Long texts are cut unless `--full`. `--keys` prints only those keys (warnings always; a key it does not know comes back under `unknown_keys`). Exit 1 means only "warnings present" |
| `board.py decide list [--open]` | Anyone | The decision register, newest first |
| `board.py queue list` | Anyone | The later shifts |
| `board.py rounds status R1`, `rounds list [--open]` | Anyone | Where a loop of rounds stands (GO ON, DONE or STOP, and why) with every round; the loops, one a line |
| `board.py pending` | Anyone | The edits held while the main checkout was frozen. A line of the file that cannot be read is shown as `UNREADABLE line, kept and skipped` |
| `board.py stamp` | Anyone | The time now, as the state file writes it. Use it in a script instead of calling `date` |
| `board.py selftest` | Anyone | The tool's own cases on made-up inputs, in a temp folder: `tests/board_selftest.py` of the Shiro Foundry repository. A project's copy comes without them and says so (exit 3) |

The brief's keys: `warnings`, `at`, `tree`, `now`, `slot`, `shift`, `blocks`, `next_block`, `queue`, `crew`, `attention`, `recent_runs`, `usage`, `checkpoints`, `checkpoints_passed_earlier`, `rounds` (the loops still open, each with its `verdict`, `why` and `values`), `width` (`lines`: the two sentences of `flow.py`'s last build on the longest chain and how many can start at once; `built`: when; no lines when it never ran), `failures_open`, `untriaged`, `research_review`, `blockers`, `decisions_open`, `inbox`, `release`, `held_edits`. Only while a freeze is on: `freeze`. Only in a project with a shared resource: `resource`, `counted_sweep`, `counted_unmarked`, `dev_not_counted`.

**The page of older entries.** The map shows the latest `board.page_entries` (default 50) log entries, notes and closed failures. Older ones move to `progress-map-older.html` in the map's folder, and the map links it. The state keeps every entry. The page is rewritten only when what it says changes; commit it with the map. The latest closed failure is the one closed last, not the one filed last.

**Damaged input.** A key of the wrong kind in the state, a gym file cut short or a file that is not UTF-8 is a warning that names the part. The map is drawn without it, and nothing on disk is repaired. A lane whose newest run cannot be read has no verdict: an older PASS does not stand in for it. See [troubleshooting.md](troubleshooting.md#parts-of-the-state-cannot-be-read).

### State edits

Each edit sets `updated`, writes the state and rebuilds the map. Each command takes only its own options; any other is refused and nothing is written. A bare `--` ends the options, so a text may start with `--`.

| Command | Writes | Notes |
|---|---|---|
| `board.py note --by MGR-1 "text"` | `notes` | A note at the top |
| `board.py usage 12 [--stop 80] [--reset 2030-01-07T01:00-06:00] [--badge WFL-01 --when before\|after]` | `usage` | A weekly-usage point, in percent. A later `--reset` starts a new line of points. `--badge` and `--when` go together and mark the reading before or after that badge's run; with both, the command and `brief` (`usage.runs`) print the difference |
| `board.py block 3 done [--note "text"]` | `shift.blocks[2]` | Statuses: `done`, `partial`, `skipped`, `in-progress`, `pending`, `blocked`, `paused` |
| `board.py fail --what "text" [--lane L] [--run-id R] [--verdict V] [--plan P] [--owner O] [--status open\|planned\|fixed\|dropped] [--from R12,R13]` | `failures` | The next `F<nnn>`. Without `--status`, an entry with a plan and an owner is `planned`, any other `open` |
| `board.py fail set F012 [--status open\|planned\|fixed\|dropped] [--note "text"] [--commit SHA] [--plan P] [--owner O]` | `failures` | Changes one that is filed: plans it, closes it, reopens it. Closing (`fixed`, `dropped`) takes `--note` or `--commit`, and records the day in `closed`; a note is dated and added to the notes before it. A `--what` under 10 characters is not filed (exit 3) |
| `board.py rr --kind review\|research --by "TMP-1 x" --topic "text" [--report P] [--commit C] [--finding "a \| b"] [--action "a \| b"] [--slot day] [--date 2030-01-02]` | `research_review` | The next `RR<nnn>` |
| `board.py log add --by MGR-1 --title "text" [--slot day] [--done "a \| b"] [--not-done "a \| b"] [--verdicts "G1 PASS \| G2 FAIL"] [--commits a,b] [--next "text"] [--crew-file crew.json \| --crew "a \| b"]` | `log` | A log entry at the top, dated from the clock. `--crew-file` takes the JSON list `office.py end-shift --out` wrote |
| `board.py now [--headline "text"] [--position "text"] [--tree <sha>\|auto]` | `now` | At least one of the three. `--tree auto` is the last commit on this branch that is not only records (the map's files, the road graph's two files, reports, notes, run records) |
| `board.py rota set --date 2030-01-02 --slot day [--shift ID] [--manager MGR-2] [--ends 16:00] [--note "text"]` | `rota.days` | Writes or updates that day's slot entry. An empty `--ends` or `--note` takes the key out |
| `board.py rota slots [--rr-min 90]` | `rota.slots[].rr`, `rota.rr_since` | Writes each slot's research-and-review window from its start (default length: `slots.review_window_min`), and sets `rota.rr_since` to now when it is missing |
| `board.py rota slots --from-profile [--rr-min 90]` | `rota.slots` | Takes the slots' ids and start times from the profile's `[slots]`. Each window starts with its slot and stays as long as it was; other keys of a slot stay. A default slot the profile does not write stays as the state has it. Refused (exit 2) while a start in the profile is no `HH:MM`. Prints the old and the new hours, and the timer command to run after it |
| `board.py checkpoint add --lane G1 --milestone M1 [--builder EMP-3] [--grader EMP-4] [--note "text"] [--block 3]` | `checkpoints`, `lanes`, and `checkpoint` on that block | A grader who is the builder is refused, and so is a workflow (`WFL-n`) as the grader |
| `board.py checkpoint set G1 [--builder ID] [--grader ID] [--note "text"]` | `checkpoints` | |
| `board.py rounds open --id R1 --lane <lane or check> --cap 5 --by MGR-1 [--until-dry 2]` | `rounds` | Opens a loop of fix or review rounds, with its cap stated before round one. Refused (exit 3) while the lane has an open loop, so the count cannot be started again midway |
| `board.py rounds add R1 --value 3 --commit SHA [--by EMP-3]` | `rounds`, and `failures` at a STOP | One round, on the commit it ran on. The value is a number that should fall: failures left, findings open. With `--until-dry` it is how many new things the round found. Prints GO ON, DONE or STOP. Refused (exit 3) after a STOP, after DONE and on a closed loop |
| `board.py rounds cap R1 --cap 8 --words "the user's own words" [--by MGR-1]` | `rounds` | Raises the cap and lifts a STOP; the rows of idle rounds are counted afresh from there. Never lowers it |
| `board.py rounds close R1 --note "why" [--by MGR-1]` | `rounds` | Ends the loop; its lane may then have a new one, which names the one before it when that had not reached 0 |
| `board.py blocker add --what "text" --owner "the user" [--needs D7] [--shift ID]` | `blockers` | Standing unless `--shift` ties it to a shift (`promote` drops it then) |
| `board.py blocker rm 2\|"start of its text" --note "text" [--by MGR-1]` | `blockers`, `notes` | What it was and the note go to `notes` |
| `board.py checklist add "text"`, `checklist done 2`, `checklist rm 2`, `checklist reset` | `checklist` | The list the next manager walks: add a line, tick one, remove one, clear the ticks |
| `board.py shift set [--crew-max 4] [--heavy-ok yes\|no] [--milestone M1] [--when "text"] --by MGR-1 --words "the user's own words"` | `shift` | `crew_max` and `heavy_ok` are the user's numbers: `--words` is required with them, and is appended to the shift's `when` with the time |
| `board.py shift set --workflow-ok [--off] --by MGR-1 --words "the user's own words"` | `shift` | The user allows workflows on this shift (`--off`: no longer). Recorded in `when` the same way. Goes with the other options of `shift set` |
| `board.py shift blocks --file blocks.json` | `shift.blocks` | Replaces the current shift's blocks with a JSON list, before its work begins. Refused once a block is done, skipped, partial or in progress |
| `board.py queue add --file shift.json [--at 1]` | `queue` | A queued shift has `id`, `title`, `crew_max` and `blocks` (each with a title). Ids are unique across the shift and the queue. Place 1 is promoted next |
| `board.py queue rm ID --note "text" [--by MGR-1]`, `board.py queue move ID 1` | `queue` | |
| `board.py milestone set M1 --status done\|partial\|in-progress\|planned [--note "text"] [--force --words "the user's own words"] [--title "text" --lane G1]` | `milestones` | `done` is refused unless the milestone's lane has PASS as its latest counted verdict in the gym's series; `--force --words` records the user's override. `--title` and `--lane` add a milestone the list does not have yet. For a new id the roadmap names, no `--title` is needed: it takes the roadmap's title and lane, and every other milestone the roadmap names is added too. For a milestone the list has, `--title` changes nothing, and another `--lane` is refused (exit 3) unless `--force --words` records the change (`forced` then keeps `lane_was`) |
| `board.py milestone sync [--prune]` | `milestones` | Adds every milestone the roadmap's tables name and the state lacks: `planned`, with the roadmap's title and lane. It also rewrites, from its row, the title and lane of a planned milestone nothing has touched (no note, checkpoint, forced record, shift or log entry). `--prune` removes the planned, untouched ones the roadmap no longer names; without it they are only named |
| `board.py promote` | `shift`, `queue`, `blockers` | When every block of the shift is done or skipped: moves `queue[0]` into `shift` and its blockers into `blockers` |

**When a loop of rounds ends.** The first of these that applies is printed:

1. DONE: the value is 0 (not with `--until-dry`).
2. STOP: the loop is at its cap.
3. STOP: two rounds in a row with no strict fall, each against the round before it. 5, 3, 3, 3 stops at the fourth round, and 5, 6, 7 at the third (the reason then says it rose twice). Round one has no round before it and never counts.
4. With `--until-dry N`, in place of rule 3: STOP after N rounds in a row that found nothing new.

A value that goes up and down (5, 6, 5, 6) meets none of the rules but the cap. A STOP files one `failures` entry with the series, when the round is added; `status` and `brief` file nothing.

**Exit codes of an edit command.** 0 written (or held). 1 there is no state file: `no state yet (...): run board.py init first`. 2 the command cannot be read or names something the state does not have. 3 a rule refuses it (a linked worktree, a milestone done whose lane has not passed, a milestone's lane re-pointed without the user's words, a grader who is the builder, blocks replaced after work began, a round after a STOP). 4 held under a hold that looks dead. 5 not held (the office's lock was busy: run it again). `promote`: 2 when nothing is queued or a block is still pending; 3 during a freeze.

**Held edits.** While a counted run's id holds or waits for the shared resource, or the office's freeze is on, an edit run in the main checkout is checked, then held in the office's `pending-state.jsonl` and applied with its own time by the next writing command run there after the run. `board.py pending` lists what is held.

- A held edit keeps the JSON of a `--file` it was given and the commit `--tree auto` meant.
- A number that names an item (`blocker rm 2`, `checklist done 2`, `block 3 done`, `checkpoint add --block 3`, `queue move ID 2`, `queue add --at 2`) is read against the state as it is written, the list `board.py check` prints, and kept as the item's identity: the blocker's or line's text, the block's title, the queued shift's id.
- A held `decide ask` keeps the id it printed, so the roadmap's row can be added while it is held. An edit that names a decision (`decide answer`, `decide withdraw`, `blocker add --needs`) keeps its question. When another question has taken the id by the replay, the ask gets the next id and says so, and the edits held for it follow the question. An answer is never applied to a question in other words. When a number was printed for a held question and is another one in the register by now, an answer given to that number is refused, with the held question's number in the message (in the freeze, and in the command that applies the held edits). An ask whose id the roadmap gives to a row in other words stays in the file, with its answer: adopt that row (`decide adopt`) and give the answer by hand.
- The edit is checked against the state as it will be once the edits already held are applied. So a second `blocker rm` of the same blocker is refused at once (exit 2), not at the replay.
- At the replay each edit finds its item again. One whose item is gone, or cannot be told from another, stays in the file with the reason (`board.py pending` prints `FAILED: ...`), and the later ones are still applied. Settle it by hand, then delete the file.
- Every held edit has an id, and the state keeps the id of the last one replayed in `_applied`. A replay cut short between the two writes never applies an edit twice.

### Decisions

| Command | Who | What it does |
|---|---|---|
| `board.py decide ask --by FDR-1 --question "text" [--options "a \| b"] [--recommend "a"] [--needed-before M12] [--brief docs/decisions/D7-x.md] [--from-inbox Q3] [--exception hook\|key\|usage] [--asked-by MGR-3]` | Founder, general manager, manager | Files the next `D<n>` in `state.decisions`: a question only the user answers. The id is the one after the highest of the register and of the roadmap's decisions table together, so one id never means two questions. Ids follow the profile's `roadmap.decision_id`; where that pattern is not a prefix and a number, `ask` cannot pick the next one and takes `--id <id>`. `--by` is the badge id. A manager's question names its inbox entry with `--from-inbox` (refused without it, exit 3: the general manager sees it first). With nobody at the desk, or in a project that never had a general manager, no entry is needed and the command says why; a waiting inbox question in the same words is linked by itself. `--exception` is for a refusal, a key or the usage stop. `--asked-by` is whose question it is when somebody else files it (by default whoever filed the inbox entry, else `--by`). A question an open decision already asks in the same words is refused, exit 3. Where the project has its own roadmap, the output for a question that needs a row there (all but an `--exception` that gates nothing) names the next step: the question's row in the roadmap's table, then its node and link in the road graph |
| `board.py decide answer D7 --words "the user's own words" [--said-in <session>]` | Founder, manager | Records the answer. Empty words are refused. `--said-in` keeps the session the words were typed in |
| `board.py decide withdraw D7 --note "text"` | Founder, manager | The question no longer needs an answer. It also takes an answered entry that was adopted from a roadmap that no longer names it |
| `board.py decide withdraw D7 --words "the user's own words" [--note "text"]` | Founder, manager | An answered decision the user takes back. The entry reads withdrawn, keeps its answer, and has the words in `taken_back`. Refused (exit 2) for one that is not answered |
| `board.py decide adopt D2 [--by MGR-1] [--needed-before M3]` | Founder, manager | A register entry for a decision the roadmap's table already names, under the same id. The question is the roadmap's row. It is answered where the roadmap says Decided, else open. Refused (exit 2) when the register has the id or the roadmap does not |
| `board.py decide adopt D2 --refresh` | Founder, manager | Reads an adopted entry again from the roadmap's row, after the row was rewritten. Only an entry adopted by `roadmap` itself (`init`'s, or `adopt` with no `--by`) that nobody has answered or withdrawn through the register; any other is refused (exit 2) |
| `board.py decide list [--open]` | Anyone | Reads only |

Only an open decision is answered, or withdrawn with a note. A changed question is asked as a new one. The check names an open decision of the register with no row in the roadmap's table (not one with `--exception` that gates nothing). It warns while the register and the roadmap disagree on whether a decision is answered, names a decisions row that opens like a row and was not read, and names an id that stands in more than one row. An entry answered or withdrawn through the register carries `settled`.

### Init

| Command | Who | What it does |
|---|---|---|
| `board.py init` | Founder (through `founder.py init`) | Writes a starter state when none exists, then builds the map. Refuses to overwrite (exit 3) |

The starter state takes its rota from the profile's `[slots]`, its `crew_max` from `limits.crew_max` and its usage stop from `limits.usage_stop`. When a roadmap is already there, `init` also lists every milestone its tables name (as `milestone sync` does) and adopts every decision its table names (as `decide adopt` does). The starter roadmap `founder.py init` writes is the exception: while its first line opens with `<!-- STARTER`, its rows are examples, nothing is taken from it, and the check's roadmap-against-state lines are skipped. `init`'s closing `Next:` line says which case it met.

---

## journal.py

The shift journal: holes, failures of the process and improvements, each with an action plan for the user's approval. It runs on the office's badges.

Everyone with a badge:

| Command | What it does |
|---|---|
| `journal.py add --badge LINE --kind hole\|failure\|improvement --what TEXT [--fix TEXT] [--where TEXT] [--what-file F] [--fix-file F] [--carry CREW]` | Logs an entry as you notice it; prints its id (`J12`) |
| `journal.py mine --badge LINE` | Your own entries and what became of them |
| `journal.py show --badge LINE J29,J32 [--json]` | Reads the entries you name; read-only |

The manager on the clock only (`--by` is the manager's badge line):

| Command | What it does |
|---|---|
| `journal.py add --by LINE --kind K --what TEXT [--fix TEXT] [--where TEXT] [--from EMP-07]` | `--from`: logged for a crew member |
| `journal.py show --by LINE [J12,...] [--all] [--json]` | The live entries. `--all`: closed ones too |
| `journal.py plan --by LINE J12,J14-J16 --fix TEXT [--files TEXT] [--how TEXT] [--owner TEXT] [--carry CREW] [--reopen]` | The action for one entry or several. Planning an approved entry again is refused without `--reopen`, which clears its approval |
| `journal.py set --by LINE J12 --status fixed\|covered\|dropped\|left\|open [--note TEXT] [--commit SHA] [--of J3]` | `fixed`: `--commit` or `--note`. `covered`: `--of` or `--note`. `dropped`, `left`: `--note` |
| `journal.py due [--by LINE --end 16:00]` | When the plan is due (an hour before the slot's end) and where it stands: OPEN, READY or APPROVED. `--end`: the user's end for this manager, when the rota does not carry it |
| `journal.py ready --by LINE` | Refuses while an entry has no plan; writes the plan file for the user and marks the plan ready |
| `journal.py approve --by LINE --words "the user's own words" [--only J1,J2 \| --except J4] [--file PLAN]` | Records the user's approval of a ready plan, whichever slot wrote it. `--file` names the plan file the user was shown; it is needed when two have entries waiting |
| `journal.py carry --by LINE J12,J14 --to CREW\|none [--note TEXT]` | The lesson also holds for another crew (`none`: it does not) |
| `journal.py take --by LINE [--max 10] [--list] [--from FILE [--crew NAME]]` | Takes the lessons other crews carried here into this journal as open entries, each once |
| `journal.py selftest` | Its own cases, in the Shiro Foundry repository only |

An entry is open (no plan), planned, left, or closed: fixed, covered or dropped.

**Exit codes.** 0 done; 3 refused (the message says why).

A line of `journal.jsonl` that cannot be read (cut off, not UTF-8, JSON but no object) is left out, and every command names it on stderr. `take` names the damaged lines of another crew's file. An event with a missing or wrong-typed field is left out too, and `due` counts both.

**Reads.** The office (badges, the roster), the state's rota for the slot's end, the profile's `crew` and `[crews]`.

**Writes.** In the office: `journal.jsonl` (append-only), and under `journal/`: `journal.md` (the page a person opens), `plan-<YYYYMMDD>-<HHMM>-<badge id>.md`, `carry-<crew>.jsonl`. Nothing in git changes.

---

## flow.py

The road to the goal as a dependency graph, the pipeline every milestone moves through, and where work waits. See [charts.md](charts.md).

| Command | Who | What it does |
|---|---|---|
| `flow.py build` (the default) | Founder, manager | Writes `workflow.html`, `brief.json` and `graph.json` under `paths.flow_out` and prints the findings |
| `flow.py brief` | Anyone | Prints the findings as JSON (what `build` writes as `brief.json`). Its `width` key says how many can start at once: `goal`, `ready` (how many), `ready_ids`, `in_push` (startable and already in the push), `in_work`, `chain_len` and `chain` (the longest chain of unfinished milestones, first to last), and `lines`, the two sentences `build` prints beside "Ready to start" |
| `flow.py edges` | Anyone | Prints the graph as parsed from the roadmap, to check an edit kept its shape |
| `flow.py selftest` | Anyone | Exit 1 when the roadmap no longer parses into a sound graph (a milestone or decision row that opens like a row and does not parse, and an id that stands in two rows, are each named with the row's line), or the road graph asset was changed by hand or no longer names the roadmap's milestones, decisions and stages. Inputs a new project does not have yet are NOTE lines only |
| `flow.py selftest --logic` | Anyone | The tool's own cases, with no project read, in the Shiro Foundry repository only |
| `flow.py graph ...` | See below | The road graph asset |

Options: `--out=DIR` puts the built files elsewhere (a branch's build); `--root=DIR` reads another checkout. Both are written joined by `=`. Run from any worktree, it reads the main checkout's live files unless `--root` says otherwise.

**Reads.** The roadmap, the state, the gym's series, git (when each lane's contract and prereg first appeared), the office (roster, time clock, the queue), `road.graph.json`.

**Writes.** Only under `paths.flow_out` (or `--out`). A build never dirties the tree.

## flow_graph.py

The road graph as an authored asset. It is run as `flow.py graph ...`. Both files lie in `paths.flow`: `road.graph.json` (the nodes and links) and `road.edits.jsonl` (every edit, signed with the office's key and chained to the one before).

Edits take the badge line of the manager on the clock, of the general manager on the clock, or of the founder. A crew badge is refused.

| Command | What it does |
|---|---|
| `flow.py graph seed --by LINE` | Once: writes the asset from the links `flow.py` reads out of the roadmap's prose, each marked seeded (unconfirmed) |
| `flow.py graph link FROM TO [--ids A-01,B-02] [--why TEXT] --by LINE` | FROM must come before TO. `--ids`: a decision gates only those requirement ids |
| `flow.py graph unlink FROM TO --by LINE` | Removes a link |
| `flow.py graph confirm FROM TO [--why TEXT] --by LINE` | Marks a seeded link as checked |
| `flow.py graph node add ID [--type milestone\|decision\|stage\|block] [--note TEXT] --by LINE` | Adds a node. A decision needs its row in the roadmap's decisions table first: without it the node and any link of it are refused. A block of a queued shift takes `--type block` |
| `flow.py graph node set ID --note TEXT --by LINE` | Sets a node's note |
| `flow.py graph node rm ID --by LINE` | Refused while a link touches it |
| `flow.py graph undo --by LINE` | Takes back the last edit (again: puts it back) |
| `flow.py graph repair --by LINE` | Writes the asset again from its signed edit log. Mends an asset a cut-short run left one edit behind, one that is missing, one changed outside `flow.py graph` (that change is discarded: the log is the record), and a log that ends in half a line. A log whose own chain or signatures are broken is not mended |

Anyone may read, with no badge:

| Command | What it does |
|---|---|
| `flow.py graph show [ID]` | The asset in short, or one node with its pins and links |
| `flow.py graph trace ID [--up\|--down]` | Everything ID waits on, or everything that waits on ID (both by default) |
| `flow.py graph verify` | Exit 1 when the asset was changed by hand, holds a node with no known type, or the log's chain is broken. A log line that cannot be read breaks the chain: it is named with its line number, never passed over |

**During a freeze.** An edit writes tracked files. So in the main checkout every edit command (`seed`, `link`, `unlink`, `confirm`, `node`, `undo`, `repair`) is refused, exit 3 with one line naming the freeze, while the manager's freeze is on or a counted run or sweep holds or waits for the shared resource. The badge is checked first. `show`, `trace` and `verify` only read and are never refused. A worktree is never frozen.

**Exit codes.** 0 done; 1 `verify` found tampering; 3 refused (a crew badge, or a freeze).

**Writes.** `road.graph.json` and `road.edits.jsonl` under `paths.flow`. It commits nothing: commit the two files with the map.

## flow_page.py

The canvas the chart pages share: typed nodes with named pins, pan and zoom, search, a details panel, tracing. It has no commands: run by itself it answers `--version` and `--help` only, as `flow_graph.py` does. `flow.py` and `plan_flow.py` import it. A project's own "system graph" reader can draw onto it: [charts.md](charts.md#a-projects-own-system-graph).

---

## plan_flow.py

Plan charts: a plan written as one file, drawn as a flow chart and checked against the tree. See [charts.md](charts.md#plan-charts).

| Command | What it does |
|---|---|
| `plan_flow.py list` | Every plan under the flow folder, with its counts and problems |
| `plan_flow.py new NAME --title "..." [--question "..."] [--by "LINE"]` | Starts `NAME.plan.toml` there from the template. Never overwrites |
| `plan_flow.py build [NAME] [--out DIR] [--by "LINE"]` | Writes `NAME.html` and `NAME.graph.json` (every plan when no NAME) |
| `plan_flow.py show NAME ID` | One stage, step, decision or lane, with its links. A step also shows its stage, and the stages and decisions before that, each decision with whether it is answered |
| `plan_flow.py trace NAME ID [--up\|--down]` | Everything before it, or everything that follows from it. Before a step come the steps it needs, then the stages and decisions before its stage and theirs |
| `plan_flow.py edges NAME` | Every link, one per line, then the problems |
| `plan_flow.py selftest [NAME]` | The plan's own checks (every plan when no NAME). Exit 1 on a problem |

An option's value follows it (`--title "x"`) or is joined to it (`--title="x"`).

It works on the checkout the shell stands in. A write that would land in the main checkout (`new` there, a `build` there, or an `--out` that points into it) takes the badge of the manager, the founder or the current G.M. (`--by "LINE"`); without it the command exits 2. Anyone else works in a worktree, or builds with an `--out` outside the main checkout. During a freeze even the manager's `new` is refused there, and a build may write only under the git-ignored output folder.

**One bad plan.** A wrong-typed value in a plan is one PROBLEM line for that plan. A plan that cannot be drawn at all is one PROBLEM line too, and the other plans are still listed, built and checked.

**Exit codes.** 0 done. 1 a selftest or build found a problem, `show` or `trace` was asked of a plan that cannot be drawn, or `new` found the plan already there. 2 a command line that cannot be read, an unknown plan, or a write into the main checkout without the badge. 3 a write into the main checkout refused during a freeze (or while the office cannot be read, so a freeze cannot be ruled out): the same code `flow.py graph` and `gym_init.py` give.

**Reads.** `NAME.plan.toml` under `paths.flow`; each step's and decision's anchor (a file and a text it must hold); the roadmap row a decision names; the office (for the badge and the freeze).

**Writes.** Under `paths.flow_out` (or `--out`); `new` writes one file under `paths.flow`. It commits nothing.

---

## lanes_for.py

Which gym lanes a change can move. The manager's tool for the merge gate and a short sweep. See [gym.md](gym.md#lanes_forpy-and-lane-inputstoml).

| Command | What it does |
|---|---|
| `lanes_for.py <git range>` | The lanes whose inputs the range touches, one per line, with the matching rule as a trailing comment |
| `lanes_for.py --files a b c` | The same for a list of repository paths |
| `lanes_for.py <range> --explain` | Per lane, every touched path that matched and why; then the touched paths no lane watches |
| `lanes_for.py <range> --skip GLOB` | Leave the touched paths matching GLOB out (may repeat) |
| `lanes_for.py check` | The project's own table: every lane in the gym's `run.py` has an entry and the other way round, every group and unit a lane names exists; prints the units no lane reads |
| `lanes_for.py selftest` | Its rules, on a scratch tree in a temp folder, in the Shiro Foundry repository only |

A range is anything `git diff --name-only` takes (`a..b`, `a...b`), or one commit, which means its diff against its first parent.

**Exit codes.** 0 (with no output when no lane is touched); 1 `check` found a problem; 2 on a usage or git error; 3 `check` refused from inside another worktree. A project with no gym folder or no table selects no lane (one line on stderr, exit 0).

It reads the checkout the script lies in (`FOUNDRY_ROOT` names another). From inside another worktree of the same repository `check` is refused, and a range or `--files` is answered after a line on stderr that names the checkout it read.

**Reads.** `lane-inputs.toml` in the gym folder; the gym's `run.py`, parsed and never run, for the lane names; `measure.not_built`, `measure.unit_manifests`; git. It never imports anything under the gym folder. **Writes** nothing.

---

## gym_init.py

Starts a gym: the smallest one the Foundry's tools can read. See [gym.md](gym.md).

| Command | What it does |
|---|---|
| `gym_init.py init [--lane G1] [--title "what the lane proves"]` | Writes the gym folder (`paths.gym`): `run.py`, `gym_kit.py`, `lane-inputs.toml`, `README.md`, one example lane with its prereg template and contract template, and an empty series file. A file that is already there is kept and named |
| `gym_init.py lane add G2 [--title "what the lane proves"]` | One more lane in a gym that has a `run.py`: its lane file, prereg template, contract template, empty series file, its line in `run.py`'s `LANES` and its entry in `lane-inputs.toml` |
| `gym_init.py lane add G5 --template effort` | The same, from the effort-axis lane: one job at two efforts, each pair labelled paid, wasted, saved, lost, even or floor. It decides nothing until a grader fills it in ([gym.md](gym.md#a-lane-on-the-effort-axis)) |
| `gym_init.py check` | Reads the gym as the tools will and prints what is wrong. Exit 1 on any problem. A prereg that is still a template is a note, not a problem |

`init` and `lane add` write tracked files. So in the main checkout they are refused (exit 3, one line naming the freeze) while the manager's freeze is on or a counted run or sweep holds or waits for the shared resource. In a worktree, and in a project with no crew office yet, nothing is frozen. `check` only reads and always runs.

`lane add` never leaves a `run.py` that does not compile: if the file would not compile with the lane's line added to `LANES`, it leaves `run.py` alone and exits 1.

**Exit codes.** 0 done. 1 `check` found a problem, or `lane add` could not finish an edit. 2 a refusal of the request itself (a lane name the profile does not read, no gym to add to, no templates). 3 refused during a freeze, or from inside another worktree.

It works on the checkout the script lies in (`FOUNDRY_ROOT` names another), not the one the shell stands in, so in a worktree run the worktree's own copy. Started from inside another worktree of the same repository than the script's, every command is refused (exit 3), and the line names that worktree's own copy. It writes only under that checkout's gym folder. The templates are the files under `templates/gym` beside the script. It commits nothing.

The gym's own runner, `<paths.gym>/run.py`, is the project's file once scaffolded. Its commands and exit codes are in [gym.md](gym.md#the-runners-exit-codes).

---

## findings.py

One record for a finding and one merge, so that what parallel readers hand back is joined the same way whatever order it is read in.

| Command | What it does |
|---|---|
| `findings.py merge FILE... [--out F]` | Writes every finding of the files as one list, sorted by path and line. Without `--out` it prints the list |
| `findings.py table FILE` | Prints the Markdown table the action plans use: mark and severity, the finding, where. The most severe first, the refuted last |
| `findings.py check FILE...` | Reads the files and prints one `PROBLEM` line for each wrong field |

A file holds a JSON list of findings, or one finding a line. An empty file holds none and changes nothing.

```json
{"where": "src/a.py:40-52", "what": "the last row is dropped", "severity": "high", "mark": "R",
 "by": "EMP-07", "repro": "python tests/a.py --rows 3"}
```

| Field | What |
|---|---|
| `where` | `path:line` or `path:line-line`, the path from the checkout's top. `\` reads as `/`. No column, and no path that starts elsewhere (`/`, `C:`, `..`): two readers in two worktrees must name one file one way |
| `what` | What is wrong, in words |
| `severity` | `high`, `med` or `low` |
| `mark` | `R` reproduced, `S` read only, `X` refuted |
| `by` | The badge id of who found it, or a list of ids |
| `repro` | The command that shows it. An `R` must have one |

**The merge.** Two findings are one when the paths are the same and the lines overlap. This is carried on: when A overlaps B and B overlaps C, all three are one, whether or not A and C touch, and the lines run from the first to the last. The merged finding has the highest severity, every `by`, and the strongest mark (`R`, then `X`, then `S`). An `X` never takes an `R` away: an `X` beside an `R` or an `S` sets `"disputed": true`, for a person to settle. `what` and `repro` are those of the strongest report. `from` holds every report unchanged, and `table` prints each different text.

Every other field is worked out from `from`, and a merged file that is merged again is taken apart into it first. So the same reports give the same bytes in any order, in one merge or in several, and a file given twice changes nothing. A merged finding edited by hand no longer matches its `from` and is a PROBLEM.

Lines that overlap can hold two different defects. The merge joins them all the same; both texts are in `from` and in the table, and whoever reads the table splits them.

**Exit codes.** 0 done. 1 a PROBLEM in a file: `merge` and `table` then write nothing, since a list without that file's findings would read as if there were fewer. 2 a command line that cannot be read, or an `--out` that cannot be written.

**Reads** the files named. **Writes** `--out` only. For other tools: `load_findings(path)` returns `(rows, problems)` and does not raise for what the file holds; `merge(rows)` returns the merged rows.

---

## calc.py

An exact calculator, and claims that anyone can work out again.

| Command | What it does |
|---|---|
| `calc.py "31/39"` | Prints the line a report can hold: `calc: 31/39 = 0.794872` |
| `calc.py "31/39 = 79.5%"` | Says true, false (with the right value) or cannot tell |
| `calc.py check FILE...` | Works out every `calc:` line of the files, and prints each that is not true |
| `calc.py -f FILE` | Takes the expression from a file, for a shell that changes `%`, `*`, `^` or quotes |

`calc.py --help` lists the functions and the way numbers are written. `--root DIR` names the checkout whose files are read.

**Numbers** are fractions, so 0.1 + 0.2 is 0.3 and 1/3 * 3 is 1. A root, a logarithm or `exp` is held between two bounds, about 48 digits apart. When those bounds do not settle a comparison the answer is "cannot tell", never "true".

**Kinds.** A plain number, a percentage (`79.5%`), percentage points (`10pp`) and a time (`3h20m`) are kept apart. `100 + 5%` is refused, since it can mean 105 or 100.05. `change(40%, 50%)` is 25% and `points(40%, 50%)` is 10pp.

**Claims.** One to a line, `calc:` first; a list mark, bold or backticks round it are fine, and `# words` may end it. A line that starts with `>` is a quotation and is not read.

| Written | True when |
|---|---|
| `calc: 31/39 = 79.5%` | the value rounds to the digits written. A plain whole number must be exact |
| `calc: 1240/7 ~ 177` | it rounds to the number, a whole one too |
| `calc: 74000/120000 ~ 0.6 +- 0.05` | it is within the margin |
| `calc: 31/39 > 3/4` | it is (`<`, `<=`, `>=` as well) |
| `calc: count("out/x.json", severity="high") = 5` | so many rows of the file match |

**Files.** `count`, `total`, `values` and `lines` read a file by its path from the checkout's top, and nothing outside the checkout. JSON must be a list, or `F.json#a.b` names the list inside it; one JSON value a line is read too. A key that no row has, or a row with no number where one is added up, is refused and never counted as 0.

**Limits.** There are no names, no assignments and no calls but its own, so it can be allowed to run without a prompt. The length of the text, the size of a number and of a file are limited before any work.

**Exit codes.** 0 worked out, or every claim true. 1 a claim is false. 2 something cannot be read. 4 cannot tell. In `check` the first that fits, in the order 1, 2, 4.

**Reads** the files named. **Writes** nothing. For other tools: `check(text, root)` returns the claims with their results, and the files they name.

---

## foundry_profile.py

Reads the project's profile for every other tool. See [profile.md](profile.md).

| Command | What it does |
|---|---|
| `foundry_profile.py show [KEY]` | The profile in force as JSON. KEY is one dotted key, for example `paths.office`. With a profile that cannot be read it prints the defaults, names each problem on stderr and exits 1 |
| `foundry_profile.py where` | The checkout, the main checkout and the profile file in use. Each problem with the file is a `PROBLEM` line, and exit 1 |
| `foundry_profile.py selftest` | Its own cases, in the Shiro Foundry repository only |

Every other tool loads the profile strictly: a profile that cannot be read ends the tool with `foundry: the profile cannot be read: <file>: <problem>` on stderr and exit 2, never a traceback and never the defaults in silence. The problems it names: a TOML error; a file that is not UTF-8; a key of the wrong kind (`paths = "x"` where a table belongs, a list written as text, a number in quotes); a `FOUNDRY_PROFILE` that names no file. `where`, `show`, `founder.py doctor` and the hooks load it without that check, because they must go on.

**Reads.** `.foundry/foundry.toml` in the checkout, else in the main checkout, else the defaults; the environment overrides. **Writes** nothing.

---

## The Foundry's own tests

For someone changing the tools, in the Foundry repository:

```
python tests/run_all.py --keep-going
```

It runs, several at a time (`--jobs N`, by default one for each processor and at most 8; `--jobs 1` for one after another), every tool's `selftest`, and every other file under `tests/` and `hooks/test_*.py`, each in its own process, in temp folders only. Exit 1 when any failed; without `--keep-going` it stops at the first failure. The longest entries start first, and an entry that waits on real seconds takes two places while it runs (`rq.py`'s selftest all but one). The last line names the longest entry: the run cannot be shorter than that. CI runs the same line on the three systems, and `ruff check .` once (the rules are in `ruff.toml`, the pinned version in `.github/workflows/tests.yml`).

**Where a tool's cases are.** In `tests/<tool>_selftest.py`, a script that runs alone too. `<tool>.py selftest` runs that file as a process of its own, and `run_all.py` runs it once, through the tool. A selftest replaces some of its tool's names (`rq.RES`, `flow.at`): write those with the module's name, `rq.RES = ...`. A name taken with `from rq import RES` and given a new value changes nothing the tool reads, and the case passes without testing. What judges a project's own files (`flow.py selftest`, `plan_flow.py selftest`) stays in the tool.

**A new tool or skill** goes in one of the lists at the top of `founder.py` (`TOOLS` or `OPTIONAL_TOOLS`, `SKILLS` or `OPTIONAL_SKILLS`), and a tool with a selftest in `SELFTESTS` there and in `tests/run_all.py`: `tests/founder_lists_test.py` fails until it is. A selftest that can run in pieces has their names in `PARTS` in `run_all.py`: each is an entry, run as `<tool>.py selftest <part>`, with its own line in `SECONDS`.

**Coverage.** One CI job runs the suite under coverage.py and puts a table of the lines run, by file, on the run's summary page. It has no threshold and never fails. By hand, in a virtual environment: `pip install coverage`, then `coverage run tests/run_all.py --keep-going`, `coverage combine` and `coverage report`. The processes the tests start are counted, and a scratch project's installed copy of a tool counts as the tool (`.coveragerc`). One case of `hooks/test_pre_tool.py` fails while measured, because it finds coverage.py's own modules.

| File | What it checks |
|---|---|
| `tests/rq_start_test.py` | `rq.py`: a stop signal while the job's shell is being started ends the job, and its marker lines are written whole |
| `tests/run_all_test.py` | The suite's runner: the order entries start and print in, a failure, the longest entry, a selftest in named parts, every `tests/*_selftest.py` run once |
| `tests/founder_lists_test.py` | `founder.py`'s lists hold every tool and skill; in an install the selftests say that they are not there, and `doctor --selftest` and `office.py end-shift` still check the project's charts |
| `tests/py311_syntax_test.py` | Every Python file in the repository is Python 3.11 syntax |
| `tests/office_selftest.py` | `office.py`'s own cases, in six parts; `office.py selftest` runs it |
| `tests/office_parts_test.py` | `office.py` and its parts as one module: names read and set through it, imports one way only, a project's copy |
| `tests/office_wall_test.py` | The hand-in wall between builder and grader: the measure's files and a run's records, in a commit or in the branch's tree |
| `tests/board_edits_test.py` | The board's edit commands, the freeze marker, the stage-exit reader and the starter roadmap |
| `tests/board_guard_test.py` | The board's counted-run guard: held edits and their replay |
| `tests/board_ends_test.py` | An end the user set for a manager's slot (`ends` in `rota.days`) |
| `tests/lessons_test.py` | The commands a real project had to work around: closing a failure, `--help`, a text hand-in, a closed badge, an estimate as a date |
| `tests/install_test.py` | The installer on scratch projects: a fresh install, an upgrade, drift, `--force`, an install with no manifest, links and paths that lead out, `--uninstall`, and doctor's lines on the installed files |
| `tests/version_help_test.py` | One version in the tools, the README, the changelog and HOLES; `--version` of every tool; `--help` of every command, which must run nothing |
| `tests/lock_test.py` | Shared files under several processes at once: parallel `board.py` edits, locks left by a process that is gone or held by one that runs, one badge key, a queue waiter after the host slept |
| `tests/sweep_gym_test.py` | The sweep and the starter gym together: two lanes through the real runner, a command that is not found, a killed one |
| `tests/sweep_test.py` | The sweep beyond its selftest: a scratch shared resource, the freeze, a stop |
| `tests/independence_test.py` | `run.py counted --grader --builder` and `regrade` against a real office, and the warning at a grader's hire |
| `tests/findings_test.py` | `findings.py`: the merge in any order and any grouping, chains of overlaps, disputed findings, wrong fields, the table |
| `tests/calc_test.py` | `calc.py`: exact values, claims true, false and undecided, refusals, files, 10,000 random expressions against another way of working them out |
| `tests/claims_handin_test.py` | The hand-in's claims: false, corrected, unreadable, none, a file git does not keep, tools without `calc.py`, a workflow |
| `tests/gym_kit_bar_test.py` | The gym kit on an exact tie with the bar, and `power_n` against fractions |
| `tests/gym_guards_test.py` | The gym's guards: `gym_init.py` and `lanes_for.py` started in another worktree, a series of another prereg or grader version, archives never written over, a changed contract's refusal |
| `tests/gym_init_test.py` | `gym_init.py` and the gym it starts: the selftest, a dev run and counted runs through its `run.py` |
| `tests/damaged_lines_test.py` | Damaged lines in the journal, the time clock as `flow.py` reads it and the graph's edit log; wrong-typed values in the graph, the state and the plan files; the one-line end of an error no tool expected |
| `tests/rounds_test.py` | `board.py rounds`: when a loop goes on, is done or stops; the filed failure, a raised cap, the freeze; flow's width in the brief |
| `tests/board_argv_test.py` | Every form of every `board.py` edit, its options after, before and between the words, made directly and held: the same change, and the held edit points at the argument the edit reads |
| `tests/final_board_test.py` | Held questions and their answers in every order, with rows and questions added meanwhile and with a pending file of an earlier version; a damaged state in the audit, `push new` and the pulse; a shift with no block statuses; a repository with no commit |
| `tests/board_parts_test.py` | `board.py`'s parts as one module (a name replaced on `board` is replaced where it is read), an installed copy, the queue by `rq.py`'s own rules, who asked an open decision |
| `tests/hire_test.py` | A hire's overlap warning (its glob test against the hand-in's own rule), start-here file and refusal for the gym's size; `handin --findings`; the round's line on a large time clock |
| `tests/office_faults_test.py` | `office.py` and `sweep.py`: copied branches in `rotate`, `retire` and `worktrees`, a manager's session with a temp in it, the identity and the other-model checks of `handin`, a temp's brief, a damaged inbox line, a `sweep-STOP` left from before |
| `tests/worktrees_test.py` | `office.py worktrees`: a worktree for each reason to hold one, and that nothing is removed |
| `tests/width_test.py` | The longest chain and the ready count of `flow.py` |
| `tests/test_flow_graph.py`, `tests/test_plan_flow.py` | The road graph asset and the plan charts, and the structure of the built pages |
