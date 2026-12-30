# Action plans: review of 0.2.1

A third review of the whole repository at `c75907b` (0.2.1), done 2026-11-25 on Linux with Python 3.13. The suite passed before the review (23 of 23, 5 min 21 s). Four reviewers read the code in parallel and reproduced what they could in scratch projects; nothing in the repository was changed.

**60 findings, none already in [HOLES.md](HOLES.md).** 47 were reproduced (marked **R**) and 13 are from reading only (9 marked **S**, plus the 4 upkeep items in plan 9). Each plan that is done says so under its heading.

The plans are in the order to do them. Each is sized to be one branch. Plans 1 to 17 are done (0.4.0), 18 to 20 are built and not released. 21's trial was run and nothing of it ships. 22 is not started.

| # | Plan | Kind | Findings | Size |
|---|---|---|---|---|
| 1 | [The gym and sweep on a real project](#1-the-gym-and-sweep-on-a-real-project) | holes | 8 | M |
| 2 | [One lock for every shared file](#2-one-lock-for-every-shared-file) | holes | 9 | M |
| 3 | [The hand-in check's walls](#3-the-hand-in-checks-walls) | holes | 7 | M |
| 4 | [Crash safety of the graph and of held edits](#4-crash-safety-of-the-graph-and-of-held-edits) | holes | 6 | S |
| 5 | [Damaged and wrong-typed input](#5-damaged-and-wrong-typed-input) | holes | 11 | M |
| 6 | [The hooks](#6-the-hooks) | holes, optimization | 6 | M |
| 7 | [Install, version and doctor](#7-install-version-and-doctor) | improvement | 4 | M |
| 8 | [Speed](#8-speed) | optimization | 5 | S–M |
| 9 | [Upkeep](#9-upkeep) | improvement | 4 | L |
| 10 | [The general manager, its inbox and size budgets](#10-the-general-manager-its-inbox-and-size-budgets) | port from the Novel Foundry | | L |
| 11 | [Independence in the grade record](#11-independence-in-the-grade-record) | port | | S–M |
| 12 | [Rotation, worktree clean-up and review rounds](#12-rotation-worktree-clean-up-and-review-rounds) | port | | M |
| 13 | [Workflows as a kind of hire](#13-workflows-as-a-kind-of-hire) | from the workflow research | | M |
| 14 | [One record for a finding, one merge](#14-one-record-for-a-finding-one-merge) | research | | S |
| 15 | [Width, the longest chain and overlapping badges](#15-width-the-longest-chain-and-overlapping-badges) | research | | S |
| 16 | [A loop that knows when to stop](#16-a-loop-that-knows-when-to-stop) | research, with plan 12 | | S |
| 17 | [Effort by title, and briefs that share their opening](#17-effort-by-title-and-briefs-that-share-their-opening) | research | | S–M |
| 18 | [A tie at the bar is a tie](#18-a-tie-at-the-bar-is-a-tie) | hole, found by the calculator research | 2 | S |
| 19 | [An exact calculator](#19-an-exact-calculator) | from the calculator research | | M |
| 20 | [Claims the hand-in works out again](#20-claims-the-hand-in-works-out-again) | research | | S–M |
| 21 | [The skill, the brief's line, and a trial](#21-the-skill-the-briefs-line-and-a-trial) | research | | M |
| 22 | [Checking a step, not only a sum](#22-checking-a-step-not-only-a-sum) | research, only if the trial asks for it | | M |

Plans 1 to 3 are the ones that can make the tools say something false (a PASS-shaped result for a run that never happened, a lost failure report, a READY for a branch that strays). Do those before another project adopts this.

---

## 1. The gym and sweep on a real project

**Status: done** (0.4.0). Two steps were done another way than written below. Step 1: the runner leaves the records out only when the sweep tells it to (`FOUNDRY_SWEEP`), so a run by hand keeps the rule that the records before it are committed. Step 2: no new `measure.verdict_exits` key; an exit of 126 or more, or below 0, is never a verdict, and `measure.no_verdict_exits` stays as it was. The prereg finding became notes in `gym_init.py check`, since a project's own runner may have other rules.

**Why first.** The starter gym and the sweep were each tested alone. Together, on a fresh project, the sweep cannot finish two lanes, and a lane that never ran is counted as having given a verdict.

| | Finding | Where |
|---|---|---|
| **R** High | The starter runner's `counted` refuses any dirty tree, but lane 1 leaves its own records (series, chart, grade) uncommitted, so lane 2 always refuses. The sweep tolerates those paths; the runner does not. | `profile/gym/run.py:316-321`, `tools/sweep.py:166-171` |
| **R** High | A fresh gym's first counted run refuses itself: importing the kit and the lane writes `gym/__pycache__`, which is untracked. Every test sets `PYTHONDONTWRITEBYTECODE=1`, which hides it. | `profile/gym/run.py:66,118-120`, `tools/gym_init.py:179-188` |
| **R** High | Only exits 2 and 3 mean "no verdict". A command that does not exist (127) or was killed (-9, 137) is listed as "gave a verdict" and the sweep exits 0. | `tools/sweep.py:498-513,705-709` |
| **R** Med | The runner appends the series point before it writes the grade and chart. A failure in between exits 3 "no verdict" with the point already published; the map reads the series. | `profile/gym/run.py:287-306` |
| **R** Med | `lanes_for.py` reads `git diff --name-only`, which quotes non-ASCII paths. A change to `src/a/café.txt` matches no lane, so the "commits since queued" check passes wrongly. | `tools/lanes_for.py:211-224` |
| **R** Low | Lane names are read from `run.py` as text: a commented-out lane is still swept, single-quoted keys give no lanes. | `tools/lanes_for.py:74-77`, `tools/gym_init.py:228-231` |
| **S** Low | `gym_init.py check` accepts preregs the runner refuses (a git blob hash, a fallback from `G1b.json` to `G1.json`). | `tools/gym_init.py:375-378,414-415` |
| **S** Low | Two sweeps started together can both pass the start checks; the lock is written after them. | `tools/sweep.py:583-599,656-666` |

**Steps**

1. `run.py counted`: leave the profile's `measure.records` paths out of the clean check, the way the sweep does. Set `sys.dont_write_bytecode = True` before the first import, and have `gym_init` write a `gym/.gitignore` for `__pycache__/`.
2. `sweep.py`: a verdict is an exit in a declared set (0 and 1 by default; add `measure.verdict_exits`). Everything else, including negative codes and 126 and up, is "not run".
3. `run.py`: build the grade text and chart first, append the series point last.
4. `lanes_for.py`: `git -c core.quotepath=off diff -z --name-only` with a timeout; read `LANES` with `ast` instead of a pattern.
5. `gym_init.py check`: call the runner's own `prereg_refusal` rules.
6. `sweep.py`: create `sweep.lock` with `O_EXCL` before the checks; remove it on refusal.

**Tests to add.** One end-to-end test: `gym_init init`, add a second lane, register both preregs, commit, run `sweep.py` with the real runner and **without** `PYTHONDONTWRITEBYTECODE`. Cases for exit 127 and a killed lane; a non-ASCII path; a commented lane.

**Done when** that test passes on all three systems and a sweep of two starter lanes ends with two verdicts.

---

## 2. One lock for every shared file

**Status: done** (0.4.0). Not done as written: the state has a lock of its own (`.state.lock`, always taken before the office's `.lock`) instead of sharing the office's, because held edits are replayed under the office lock from inside a state edit. A counted run entering the queue (not a freeze) between an edit's look and its write is still not excluded. The "host slept" branch of the queue is covered only by its own-beat case in the test: the 2-minute gap itself is not waited out. The repeat-50-times bar was run as 30 rounds of 12 parallel edits on Linux, none lost.

**Why.** Several sessions write the same files at once. The office lock can be taken from a live holder, the board does not lock at all, and the queue's mutex gives up before it would break a dead one.

| | Finding | Where |
|---|---|---|
| **R** High | The office lock counts as stale after 30 s by file time alone; the holder's PID is never read. `hire --adr` holds it across two git calls. Reproduced: two hires both printed `hired EMP-01`, one roster line lost. The holder's `finally` then deletes whoever holds the lock by then. `journal.py`, `board.py` and `flow_graph.py` share this lock. | `tools/office.py:407-430` |
| **R** High | Every ordinary `board.py` edit is an unlocked read-change-write of `state.json`. 12 parallel `note` left 11; 8 parallel `fail` left 7, each exiting 0. | `tools/board.py:3823-4033`, `3039-3060`, `3004-3018` |
| **R** Med | A queue mutex left by a killed process: waiters give up after 20 s, but it only counts as stale after 30 s, so they exit instead of taking over. `take` installs no stop handler, which is one way to leave it. | `tools/rq.py:333-349,1148` |
| **R** Med | After a suspend or clock step of over 2 minutes, the first poller drops every waiter, itself included, because it filters on old beats before refreshing its own. | `tools/rq.py:386-392,511-519` |
| **S** Low | Breaking a stale lock or mutex is check-then-delete: a second waiter can delete the first's fresh lock. | `tools/office.py:413-416`, `tools/rq.py:338-341` |
| **S** Low | The first-run badge key is created outside the lock and not atomically; two first commands can each write a different key. | `tools/office.py:433-439` |
| **S** Low | `freeze on`/`off` decide on a `freeze.json` read before the lock, and the sweep writes it with no lock. | `tools/office.py:2873-2918`, `tools/sweep.py:338-349` |
| **S** Low-Med | The board reads "is there a freeze" once, then writes later with no re-check, so an edit can land in a checkout frozen in between. | `tools/board.py:5043,5089-5094` |
| **S** Med | On Windows `os.replace` fails while a reader has the file open. `office.write_roster` retries; the board's and journal's writers do not. The map itself is written in place. | `tools/board.py:998,697,2998`, `tools/journal.py:361` |

**Steps**

1. One lock helper in `foundry_profile.py` (every tool already imports it): an `O_EXCL` file holding PID and start time; stale means that PID is dead, not that time passed; break it by renaming to a unique name and checking the content is still what was judged; wait longer than any stale age.
2. One `atomic_write(path, text)` helper with the replace retry, used for the roster, state, pending edits, journal, freeze, key, hand-ins and the map.
3. Use both in `office.py` (move the git calls of `hire --adr` out of the lock, create the key under it), `board.py` (lock around read-edit-write, and re-read the freeze inside it), `journal.py`, `flow_graph.py`, `sweep.py` (freeze writes), and `rq.py` (the mutex).
4. `rq.py`: refresh the caller's beat before filtering; treat a poll gap far over the interval as a suspend. Give `take` the same stop handler as `run`.

**Tests to add.** 12 parallel `board.py note` keep 12; two `hire` with a slow git keep two badges; a mutex left by a dead PID is taken over; beats set 130 s back do not empty the queue.

**Done when** those four pass 50 times in a row on each system.

---

## 3. The hand-in check's walls

**Status: done** (0.4.0). Done another way than written: step 4, `hire` refuses only an entry that reads as several paths separated by spaces, and prints the other uncheckable entries instead of refusing a badge that has none checkable (a reviewer's badge is often free text). Step 5, the main checkout's profile is read from its file on disk, and its two wall lists are added to the worktree's; `[flagged]` and `measure.handin_check` are still the worktree's own. Step 6 applies to builders only; a report-only badge on main is told as before. Step 7 ends the process tree itself rather than going through `rq.py`, and the command still runs under the system's default shell, not `resource.shell`.

**Why.** HOLES.md item 36 (item 27 at 0.2.1) named this as the wall most worth fresh eyes. Each of these is an honest mistake, not a cheat, that ends in READY.

| | Finding | Where |
|---|---|---|
| **R** High | `handin --commits <subset>` checks "files your badge owns" only for the named commits. A branch whose other commit touches `docs/sneak.md` is READY. The tree's file list is already gathered and never checked. | `tools/office.py:2246-2258,2406-2416` |
| **R** High | Most git calls in the check ignore the exit code, and a 60 s timeout returns empty. With a corrupt index and an uncommitted file, `handin` said READY, 0 problems. | `tools/office.py:1942-1950,2256,2268,2293,2421-2441` |
| **R** Med | `measure.grader_owned` and `measure.records` are matched as literal prefixes while every neighbouring key takes globs. `gym/prereg/**` switches the wall off in silence. | `tools/office.py:2350-2357,2382-2384` |
| **R** Med | `hire --files "src/a.txt src/b.txt"` (spaces, or one free-text entry) makes the list uncheckable; `hire` says nothing and outside files become a warning. | `tools/office.py:1972-1994,2406-2418` |
| **R** Med | Running the worktree's own copy of the tool reads the worktree's profile, so a branch that is behind main, or that edits `.foundry/foundry.toml`, is checked against its own walls. | `tools/foundry_profile.py:339` |
| **R** Med | `handin` run in the main checkout on `main` gives READY with 0 commits and overwrites the worktree's NOT READY hand-in. | `tools/office.py:2259-2261,2549` |
| **S** Low | The project's check command runs with `shell=True` and a timeout that kills only the shell: children are orphaned, and on Windows the call can hang past the timeout. It ignores `resource.shell`. | `tools/office.py:2071-2075` |

**Steps**

1. A `git_ok()` helper: a non-zero exit or a timeout becomes a PROBLEM line "could not check X". Use it for every call in `handin_checks`.
2. Run the own-files check over the named commits **and** the files changed since the fork point.
3. Match `grader_owned` and `records` with `owns()`; have the profile check and `doctor` warn on a pattern that matches nothing.
4. `hire` and `amend` print the entries that cannot be checked and refuse when none can (unless forced). Outside files stay a PROBLEM when any checkable pattern exists.
5. `handin` loads the profile from the main branch (`git show <main>:.foundry/foundry.toml`), records which it used, and warns when the worktree's differs.
6. For a builder, HEAD on the main branch with no `--commits` is a PROBLEM. Never replace a hand-in from another worktree without keeping it.
7. Run the check command through `rq.py`'s process code (group or job object, tree ended on timeout).

**Tests to add** to `tests/office_wall_test.py`: one per row above. Each must fail on today's code.

**Done when** all seven fail before and pass after.

---

## 4. Crash safety of the graph and of held edits

**Status: done** (0.4.0). `graph verify` does not write: it reports an asset one edit behind as sound, and the next edit or `graph repair` writes it. `graph repair` also discards a change made by hand, which the plan left open; a log whose own chain or signatures are broken is still the user's to settle. The chart pages were run in Chromium after the escaping change: no script error on either page.

| | Finding | Where |
|---|---|---|
| **R** Med | A graph edit replaces the asset, then appends the log. A failure in between leaves it TAMPERED for good: no repair command, and the hook blocks restoring the file with git. | `tools/flow_graph.py:444-456` |
| **R** High-Med | Replaying held edits marks an edit `failed` on any exception, and failed edits are never retried. One unreadable `state.json` at that moment (a merge marker) loses every held edit; `pending` still says the next build applies them. | `tools/board.py:918-929,5051` |
| **R** Med | `graph link Q1 Q2` (block to block) is accepted and verifies, then `flow.py` treats Q2 as a milestone and the selftest fails. | `tools/flow.py:494-496` |
| **R** Med | `flow.py selftest --logic` reads the real office when `paths.office` is absolute, so it fails for good on such a project, and `founder.py audit` with it. | `tools/flow.py:1510-1522` |
| **R** Med | A chart page draws nothing when any title holds `<!--` followed by `<script`: only `</` is escaped in the embedded data. | `tools/flow_page.py:141` |
| **R** Low | A series point's `n` goes into the map unescaped in two places (two others escape it). | `tools/board.py:2331,2630` |

**Steps**

1. `flow_graph.write()`: append and flush the log entry first, then replace the asset; `verify` rolls forward when the asset is one entry behind. Add `graph repair` for anything else, by the manager's badge.
2. `apply_pending`: if the state cannot be read, stop before the loop and leave the file alone. Mark `failed` only when the edit itself is refused.
3. `flow.py`: take milestone dependencies only from edges that leave a `done` pin.
4. The logic selftest forces every input path under its temp root.
5. `flow_page.py`: escape every `<` in the data as `<`. `board.py`: `esc(n)` at both sites.

**Tests to add.** An append that raises leaves the graph usable; a replay against a broken state keeps the edits pending; the block link; the `<!-- <script` title (the structural page check can assert the data element closes); a hostile `n`.

---

## 5. Damaged and wrong-typed input

**Status: done** (0.4.0). The state is checked against a schema at each write, one damaged file or line costs a warning, and a fuzz of the state, the roster, the clock and the plan files runs with the tests. Nothing damaged is repaired on disk; it is named.

**Why.** One bad line in one shared file stops the whole crew with a traceback. The tools already have the right habit in places (`safe_state`, the profile's exit 2); it is not applied everywhere.

| | Finding | Where |
|---|---|---|
| **R** High | `progress --eta 1795572961000` (an epoch, read as minutes) is written to the clock, then `roster`, `round`, `me` and `handoff` traceback for everyone until that badge punches again. | `tools/office.py:1934-1935,257-298` |
| **R** Med | A cut-off last line in `timeclock.jsonl` breaks `roster` and `round`; the next punch is glued onto it and lost. An empty roster or key file, text for `crew_max`, a slot start of `"6"`: all tracebacks. | `tools/office.py:303-305,433-478` |
| **R** Med | `shift blocks --file` and `queue add --file` accept wrong-typed fields, write the state, and every later build tracebacks. `brief` hides it. | `tools/board.py:3240-3250,3594-3618` |
| **R** Med | One malformed gym file (an empty contract, `points: null`, a text `ts`) tracebacks every board command. | `tools/board.py:1494-1525` |
| **R** Med | A `state.json` or roadmap that is not UTF-8 (a Windows editor saving ANSI) is a `UnicodeDecodeError` traceback. | `tools/board.py:1049,1086,1128,1394,2085` |
| **R** Med-Low | Fuzzing found 113 spots where a wrong type or missing key in `state.json` tracebacks; `normalize()` covers three keys. | `tools/board.py:1029,966` |
| **R** Med | A graph node with no `type`, a log line that is JSON but not an object, or a 1,200-link chain (recursion) crash the flow tools. | `tools/flow.py:675`, `tools/flow_graph.py:317,367` |
| **R** Low-Med | One wrong-typed value in one plan file takes down `plan_flow.py list`, `build` and `selftest` for every plan. | `tools/plan_flow.py:305-331` |
| **R** Low | A queue entry without `at` crashes every `rq.py` command for the whole crew. | `tools/rq.py:359-392` |
| **R** Low | A refused `hire --adr` still uses up the ADR number. | `tools/office.py:1518-1521` |
| **S** Low | A journal line that is JSON but not an object tracebacks every journal command. | `tools/journal.py:125-152` |

**Steps**

1. Bound `--eta` before the punch (at most 7 days ahead; hour and minute ranges). Parse every argument before taking a lock or reserving a number.
2. One reader for line files (`timeclock`, journal, graph log, queue): skip and report a line that is not a JSON object; start every append on a fresh line.
3. `board.py`: grow `normalize`/`check_shape` into one schema pass run on read **and** before every write, so a command cannot write a state the next build cannot read. Build each lane record inside its own `try`. Read text with `(OSError, UnicodeDecodeError)` caught.
4. `flow_graph`: flag untyped nodes on load; make `cycle()` a loop.
5. `plan_flow`: type-check before the membership tests; one plan's failure is one PROBLEM line.
6. Every tool's `main()`: a last `except Exception` that prints one line naming the file and exits 2, with the traceback behind `FOUNDRY_DEBUG=1`.

**Tests to add.** A small fuzz test (the reviewer's was about 60 lines): replace each node of a state with `None`, `5`, `"zz"`, `[]`, `{}` and assert no command prints `Traceback`. The same for one line of each line file.

---

## 6. The hooks

**Status: done** (0.4.0). One entry script (`hooks/pre_tool.py`) runs both hooks from one start of Python; doctor tries each on a sample call. The 40 ms target is not enforced by a test, and settings that name the two old scripts keep the old cost. How the harness reads matchers is from knowledge of it, not checked in a live session.

| | Finding | Where |
|---|---|---|
| **R** Med | `no_python_stdin` misses common forms: `PYTHONPATH=. python - <<EOF`, `env python3 -`, `time python -`, `python3 -W ignore -`, and the dashless ones that read stdin just the same (`python3 <<EOF`, `echo … \| python3`, `python3 < s.py`). | `hooks/no_python_stdin.py:16` |
| **R** Med | `graph_readonly` lets through `git checkout HEAD~1 docs` (restores the graph from another commit) and anything after a single `&` (`echo hi & rm -rf docs/flow`). Neither is in the README's list. | `hooks/graph_readonly.py:587,701` |
| **R** Med | `graph_readonly` blocks ordinary reads: `grep -c move docs/flow/road.edits.jsonl`, `grep -w rm …`, `git clean -n docs/flow`. A writer word is matched anywhere in the command, not as the command. | `hooks/graph_readonly.py:75-79,106,631` |
| **R** Low | `no_python_stdin` tracebacks (exit 1, the call still runs) on a JSON list or a non-text command. | `hooks/no_python_stdin.py:174-175` |
| **R** Low-Med | `doctor` reports a hook as installed when the settings still hold the `<python>` placeholder; the hook then prints "inactive" on every call. | `tools/founder.py:269-278` |
| **R** Low-Med | The two hooks add about 90 ms to every Bash call on Linux (27 + 64), more on Windows. Most of it is start-up before a 0.01 ms pre-check. | `hooks/graph_readonly.py` |

**Steps**

1. Move `command_of()` (the tokeniser that skips `VAR=`, wrappers, `then`/`do`/`{`) into a small shared module; use it in both hooks.
2. `no_python_stdin`: block when the command is python and it has a lone `-`, or no script argument while stdin is a heredoc, pipe or `<`.
3. `graph_readonly`: count a writer only when it is the command (or follows a wrapper or `xargs`); split on a lone `&`; for `checkout` with two or more path words apply the path check without `--`; let `clean -n` through.
4. Type guards on the payload in both.
5. `doctor`: parse the settings, find the hook's entry, flag the placeholder or a missing interpreter, run the hook once on a sample.
6. Speed: one entry script for both hooks that reads the payload and does the cheap text pre-check **before** importing anything else; the selftests move to `hooks/test_*.py`.

**Tests to add.** Each form above as a case in the two hook test files. A timing check that an unrelated command returns in under about 40 ms.

**Update** `hooks/README.md`'s list of what the hook cannot see once the two gaps are closed.

---

## 7. Install, version and doctor

**Status: done** (0.4.0). `.foundry/installed.json`, `--uninstall`, one `VERSION`, `--version` and `--help` on every tool. The first upgrade from before 0.4.0 still needs `--force` once.

| | Finding | Where |
|---|---|---|
| **R** Low-Med | `install.py` writes outside the project: through a dangling symlink at a destination, and with `--tools-dir ../x` or an absolute path. Its docstring says it never does. | `install.py:36-37,77-90` |
| **R** Med | No manifest, upgrade or uninstall. `--check` exits 0 when files differ; a tool removed upstream is never mentioned; each `--force` adds another `.bak`. `doctor` checks only that 13 files exist. | `install.py:68-92`, `tools/founder.py:221-229` |
| **R** Med | The version is kept by hand in four places (`foundry_profile.py:37`, read by nothing; README; CHANGELOG; HOLES). No `--version`. | |
| **R** Low | Small mismatches: `doctor --selftest` skips two selftests the docs say it runs; `--help` on subcommands errors or, for `board.py brief --help`, runs the brief; `install.py --check --hooks` prints "Hooks copied." | `tools/founder.py:42`, `install.py:98-100` |

**Steps**

1. Refuse a `--tools-dir` that resolves outside the project and a destination that is a symlink; copy by temp file and replace.
2. Write `.foundry/installed.json`: version, and a hash for each file installed. `--check` exits 1 on drift and lists files the manifest has that upstream no longer ships. Add `--uninstall` (removes only unchanged files from the manifest).
3. `doctor` compares the installed files with the manifest and says which differ.
4. `VERSION` in `foundry_profile.py` is the one source; every tool takes `--version`; a test asserts README, CHANGELOG and HOLES agree with it.
5. `--help` works on every subcommand and exits 0.

**Tests to add.** `tests/install_test.py` (there is none today): fresh install, re-install, drift, `--force`, symlink, outside path, uninstall.

---

## 8. Speed

**Status: done in part** (0.4.0). The clock and the series are read once per command, `handin` asks git once, the map's page is capped, and the suite runs longest first on a place per processor. **The done-when is not met:** the suite takes about 3 minutes here with 4 jobs, not 90 seconds. It holds twice the entries it held then, and no entry takes over a minute now.

| | Finding | Now | After |
|---|---|---|---|
| **R** | `tests/run_all.py` runs 23 entries one after another. Six of them are 83% of the time; `sweep_test.py` re-runs the sweep selftest. Every entry already works in its own temp folder. | 5 min 21 s here, × 12 CI jobs | about 70 s with a process pool |
| **R** | CI has no job timeout, no cancel of superseded runs, no lint. | | |
| **R** | `office.py` re-reads the whole time clock for every punch and up to five times in `me`; the clock is never rotated. A 40-commit hand-in starts 99 git processes. | `me` 3.4 s at 200k events | one read per command; one `git log` for the range |
| **R** | The board reads the roadmap 7 times and each series file twice per build. Nothing bounds `state.json` or the page: 2.8 MB of HTML at a large state, rewritten and committed on every edit. | build 0.18 s (fine), diffs grow | read once; page shows the latest N, older entries in a side file |
| **R** | `board.py check --no-build` ("reads and writes nothing") rewrites `.git/index` and takes its lock, which can fail another session's commit. | | `--no-optional-locks` on every git call |

**Steps**

1. `run_all.py --jobs N` (default: the CPU count) with a process pool; print results in a fixed order; drop the doubled sweep selftest. Check first that `rq.py` and `sweep.py` selftests do not share an office path when run side by side.
2. CI: `timeout-minutes: 20`, a `concurrency` group that cancels older runs of a branch, and one lint job (`ruff check` on Linux, one Python) outside the matrix.
3. `office.py`: read events once per command and pass them down; keep the sequence number in a small counter file; rotate the clock at a slot boundary into `timeclock-<date>.jsonl`. `handin`: one `git log --name-only -z` for the range.
4. `board.py`: read the roadmap and series once per build; cap the rendered log, notes and closed failures; `GIT_OPTIONAL_LOCKS=0` in the shared `git()`.
5. The hook start-up cost is in plan 6.

**Done when** the suite runs in under 90 s locally and a CI job in under 3 minutes.

---

## 9. Upkeep

**Status: done** (0.4.0). The selftests are in `tests/`, `office.py` and `board.py` are a command line with parts beside them, one function reads an edit's command line, and one CI job reports coverage. `journal.py` and `install.py` have test files.

Do this last and on its own branch: it moves a lot of lines and would make every other diff hard to read.

| | Finding |
|---|---|
| Size | `office.py` is 5,510 lines and `board.py` 5,108. `office.py`'s selftest is one 1,900-line function (35% of the file); `board.py`'s is 843 lines; `rq.py` and `sweep.py` are each about a third selftest. All of it is installed into every project. |
| Doubles | Two parsers of the same argv grammar in `board.py` must be kept in step by hand (`split_argv` and the loop in `edit_state`); a drift points a held edit at the wrong argument. Queue constants copied from `rq.py`; `read_freeze` re-implements `office.freeze_facts`; three pipe-splitting helpers. |
| Dead | `rq.py` `win_job()` (replaced by `win_start`); unused `d` parameters in `office.mint` and `manager_of`; a blank gap between the decorator and `def locked`; `journal.py` imports `subprocess` only for its selftest. |
| Coverage | `journal.py` and `install.py` have no file under `tests/`. No test measures coverage. |

**Steps**

1. Move each selftest to `tests/<tool>_selftest.py`; the tool's `selftest` command runs it when the file is there (so the repo keeps one command) and says "not installed" in a project. This alone cuts the installed tools by about a quarter and speeds the hook's import.
2. Split `office.py` (badge and clock; hand-in; round and hand-off) and `board.py` (state and schema; edits; render). Keep `office.py` and `board.py` as the entry points so no skill's command line changes.
3. One argv parser in `board.py` that returns values and positions; delete the copies and the dead code above.
4. Add coverage to one CI job as a report, with no threshold at first.

---

Plans 10 to 12 came from the [Novel Foundry's lessons](LESSONS.md), not from the review. Its smaller lessons are already in (0.3.0). These three are things that project built or drafted on its own copy of the tools. What is below was read off session transcripts, and the code was not seen. Release 0.3.0 then brought that project's own versions of plan 10 and of part of plan 12; each plan says what is left.

## 10. The general manager, its inbox and size budgets

**Status: shipped in 0.3.0** (steps 1, 2 and 4: `gm.py`, `office.py gm`, the `foundry-gm` skill, `.foundry/gm.toml`, `decide ask --from-inbox`). The faults below were checked against it and closed in 0.4.0; a general manager gone quiet now counts as absent.

**Why.** Most slots run with the user away. The manager stalled on questions, nobody ordered the queue across shifts, and nobody watched drift, size and usage in one place. The project's owner asked for a level between founder and manager; it ran for five days.

**What the project has**

- A badge (`GM-n`) minted on the user's own words, outside the headcount, unable to hire, refused wherever the manager's line is asked for. One session cannot hold it and the manager's.
- A tool, `gm.py`: `pulse` (progress against the goal, flow, alignment; exit 1 when something needs correcting), `size`, `act --kind reorder|resize|stop|fix-round|review|research|workflow|unblock|escalate --what --why --serves` (logged, and refused when the text touches what is the user's), `inbox ask|list|show|rule|escalate|close`, `never`, `stand-down`.
- A skill, `foundry-gm`, with the list of what it never does: raise a limit, approve a paid step, answer in the user's name, grade, merge, build, hire.
- An inbox: a manager's question goes to `gm.py inbox ask` first and gets a D-number only when the general manager escalates it. Three kinds go straight to the user with a copy filed: a hook or permission refusal, anything about a key, a stop at the usage limit. `board.py decide ask` grew `--from-inbox Q<n>` and `--exception hook|key|usage`.
- Size budgets in `.foundry/gm.toml`: for each area of the code, its globs, an expected size and a most. Only the user moves one.

**What went wrong there, to fix in the port**

1. A general manager whose session was stale still counted as "at the desk", so a question waited on nobody for nine hours. A stale one is absent.
2. "Expected" was read as a cap: a brief said "at most" the expected figure and a fixer deleted lines to add tests. The tool prints that expected is not a limit; briefs say only "stays under the most".
3. Limits were hit again and again, each a question to the user. Size room is measured at the hire and before a merge, on the tree as it would be after it; a new lane's grader is not hired without room.
4. The pulse's goal command timed out on a checkout with dozens of worktrees. Its time limit is a profile key, and it does not walk git-ignored folders.
5. The inbox was used four times in five days; direct messages went around it. Decide whether it earns its place before porting it whole.
6. Three lead sessions meant three places the user answered. One register entry per question, with who asks and where the words were typed.

**Steps**

1. Bring over `gm.py`, the skill, the profile section and the badge command from the project, with their tests.
2. Make them project-neutral: the areas, the user-owned words and the goal command are profile keys.
3. Fix the six faults above, each with a test.
4. Add the level to `docs/concepts.md` and the levels tables in the three skills.

**Done when** a project with no general manager behaves exactly as today, and one with it passes the project's own selftest for the tool.

## 11. Independence in the grade record

**Status: done** (0.4.0): `run.py counted --grader --builder` and `regrade`. What `met` rests on is the roster; it proves no session's identity.

**Why.** A goal that says "graded by someone who did not build it" needs the record to say so. The starter runner's grade says nothing, and the project's first version wrote "not met" whoever ran it.

**What the project has.** `gym/run.py counted <lane> --grader LINE --builder LINE`, and `regrade <lane> <run id> --run-dir DIR` writing a new record beside the old one. Each line is checked by the office (`verify_line`); a line the office refuses is a refusal. The record says `independence: met` only when both are given, one is a grader's badge and the other a builder's (a fixer's counts), they are two badges, and the office holds two different sessions for them. A regrade under another prereg than the series' is refused.

**Steps**

1. The two options and the block in `profile/gym/run.py`, with the office found through the profile and optional: a gym with no office still runs, and its record says independence was not checked.
2. `regrade` as a new record that never edits an old grade file.
3. `office.py hire --lane` warns when the lane's checkpoint names no current builder: the grader then cannot be shown independent of anyone.
4. Known limit to write down: the session tie rests on the roster. A real tie needs the office to sign a one-time token for the grader's session.

## 12. Rotation, worktree clean-up and review rounds

**Status: done**, in part in 0.3.0 (steps 1, 2 and 4: `office.py rotate`, `retire` and the branch warning) and the rest in 0.4.0: `office.py worktrees`, the rounds section with plan 16's counter, and the start-here file.

**Why.** In six days the project made about forty sessions and 164 worktrees. Spent sessions were archived 33 at once, finished worktrees removed in two batches after they had slowed every check, and graded work waited hours for a session nobody had asked the user to open. Separately, a designer and a reviewer looped thirteen rounds toward a verdict that had no measure behind it.

**Steps**

1. `office.py rotate --by LINE`: a read-only list of every session badge as SPENT, HOLD (with the reason) or NEVER, by the six checks of `references/rotation.md` that a tool can make (clocked out, hand-in filed, branch merged, worktree clean, no job in the queue, no freeze).
2. `office.py retire <badge> --archived --words "..."`: records that the user had the session archived; `assign` then refuses that session id.
3. `office.py worktrees`: lists worktrees whose branch is merged into the main branch, that are clean and that no badge on the clock names, with the `git worktree remove` line for each. It removes nothing itself.
4. `office.py round` and `board.py brief` warn when the main checkout is not on the main branch (the project built this).
5. A "rounds" section in the manager skill for a maker and an independent reviewer: a round cap stated before round one (the project's own research said gains end at three to five), the verdict word defined by a registered measure before round one, and "a fault the user finds that the measure missed becomes a lane or a veto".
6. `office.py hire` for a user-started session writes the start-here brief file.

---

Plans 13 to 17 came from [research on workflows](WORKFLOWS.md), read against these tools on 2026-12-30. That page gives the reasons; here is the work. All of it is built in 0.4.0. Of what it rests on, only the trial of plan 13 was measured, once.

**Order.** 14 first (small, stands alone, and the trial needs it), then 13 with its trial, then 17, 15 and 16. Plan 16 is the tool half of plan 12's step 5 and can ride on that branch. None of them waits on plans 5 to 9, but plan 13 adds a state key, so do it after plan 5's schema pass if that is near.

## 13. Workflows as a kind of hire

**Status: done, with its trial** (0.4.0). The trial's figures and what it could not answer (a timer's turn, the share of the week's usage) are in [WORKFLOWS.md](WORKFLOWS.md#the-trial). Two things differ from the steps: the script's agents do not clock in, the session that starts it does; and a missing coverage line in the report is a warning.

**Why.** A workflow starts up to eight agents at a time under one session. Today that is either eight temps against a `crew_max` of four, or nothing on the clock at all. Nothing ties a run to the user's word or to the week's usage, and nothing says its verdict is not a grade.

**Steps**

1. `office.py hire --kind workflow --agents N --budget TOKENS --title reviewer|scout|triager`: one badge for the whole run. It counts as one toward `crew_max`; its agents count against a new `limits.workflow_agents` (at once) and `limits.workflow_total` (in the run). Refused: the titles grader and builder, a run with no `--budget`, a shift with no `workflow_ok`, a usage reading older than the round's reminder age or within a margin of the stop (`limits.workflow_usage_margin`).
2. `board.py shift set --workflow-ok --words "..."`, recorded like `heavy_ok`: the time, the badge, the user's words. The queue entry takes the same key.
3. The brief for the kind: the script's agents clock in under the run's badge (one line on the clock per run, not per agent), read or work in worktrees of their own, and the run hands in with `handin --text`: the run id, how many agents ran, what was not covered and why.
4. A "Workflows" section in the manager skill and a reference file: the four patterns and the job each fits, and the nevers. Never a grade, a merge, a roadmap or graph edit, a write in the main checkout. Never started where it cannot end inside the slot. Never on a timer's turn where the harness refuses it. A surviving finding is a finding; a milestone moves on a counted run. No agent figure typed into the skill.
5. Read-only stragglers, as rules in that file: k of n may proceed for scouts when the hand-in names who did not report; a second copy of a scout far past its estimate is allowed; neither for a job that writes or is graded.
6. `board.py usage` before and after each run, with the run's badge on the entry, so cost per run can be read off the state.
7. When plan 10 is ported, `gm.py act --kind workflow` logs against the same badge.

**The trial, which is the done-when.** A review of the text of `skills/` (never reviewed: HOLES item 36) as a find-and-refute workflow on this repository, with the findings merged by plan 14's tool. Record: usage before and after, agents run, findings kept and refuted, and whether a second session reading the same text by hand finds something the run missed. Answer the four open questions of [WORKFLOWS.md](WORKFLOWS.md) from it and write the answers there.

**Tests to add.** A workflow hire with no `workflow_ok` is refused; one as grader is refused; one past the agent cap is refused; one badge counts once toward `crew_max`; `end-shift` treats a run still going as it treats a temp.

## 14. One record for a finding, one merge

**Status: done** (0.4.0): `findings.py merge`, `table` and `check`, and `handin --findings`. The trial used it.

**Why.** Parallel readers hand back prose and a lead merges it by hand. The result depends on the order the reports were read in, and a double is caught only if someone notices.

**Steps**

1. A finding is one JSON object: `where` (`path:line` or `path:line-line`), `what`, `severity` (high, med, low), `mark` (`R` reproduced, `S` read only, `X` refuted), `by` (a badge id), and `repro` (the command, when `R`). The schema goes in `references/brief-template.md` as the shape a reviewer, scout or triager returns.
2. `tools/findings.py merge <files...> --out F`: a union. Two findings are one when their paths match and their lines overlap; the merged one keeps the higher severity, the stronger mark (`R` over `S`; an `X` never removes an `R`, it is listed as disputed), and every `by`. Output sorted by path and line.
3. `findings.py table F`: the Markdown table the action plans use.
4. A reviewer's hand-in may carry the file (`handin --findings F`); the check refuses one that does not parse.

**Tests to add.** The merge of any shuffle of the same inputs is byte for byte the same; merging in two halves and then together gives the same as merging all at once; an empty file changes nothing; a wrong-typed field is one PROBLEM line, not a traceback.

**Done when** those pass, and the trial of plan 13 uses it.

## 15. Width, the longest chain and overlapping badges

**Status: done** (0.4.0): the chain and the ready count in `flow.py` and the board's brief, and the overlap warning at `hire` and `amend`.

**Why.** A headcount above the number of ready jobs buys nothing, and the manager asks for `crew_max` without either number in front of it. Two badges with overlapping files can each pass their own hand-in.

**Steps**

1. `flow.py` beside "Ready to start": the longest chain of unfinished milestones to the goal, and one line, "more than N at once has nothing to start on". `board.py brief` repeats it.
2. `office.py hire` and `amend`: a warning naming every badge on the clock whose checkable file patterns overlap the new one's, with the overlapping pattern. A warning, not a refusal: a reviewer reads what a builder owns.
3. The manager skill's crew-planning step: plan to the ready count; count the grader's session in it.
4. `tests/run_all.py --jobs` (plan 8, step 1) prints the longest single entry, which is the floor for the suite's time.

**Tests to add.** A graph with a chain of three and two side jobs prints 3 and 3; two builders on `src/**` and `src/a.py` are named to each other; disjoint ones are not.

## 16. A loop that knows when to stop

**Status: done** (0.4.0): `board.py rounds`. A value that goes up and down is stopped only by the cap.

**Why.** Plan 12, step 5 gives the maker-and-reviewer rounds a cap in the skill's text. Nothing counts the rounds, and nothing sees a loop that has stopped gaining before it reaches the cap.

**Steps**

1. `board.py rounds open --id R1 --lane <lane or check> --cap N --by <badge>`: the measure and the cap are stated before round one, and a `rounds open` after a first `rounds add` for the same work is refused.
2. `board.py rounds add R1 --value V --commit SHA`: one line per round, on the commit it ran on.
3. `board.py rounds status R1` and `brief`: GO ON, or STOP with the reason. STOP at the cap; STOP after two rounds in a row with no strict fall in the value; STOP when the value rose twice. A STOP is filed as a failure for the manager, with the series.
4. For a search of unknown size (a bug hunt), the other rule, as a flag: `--until-dry 2` stops after two rounds that add nothing new.
5. Raising a cap is `shift set` business: the user's words.

**Tests to add.** 5, 3, 3, 3 stops at the fourth; 5, 6, 7 stops at the third; a cap of 3 stops a falling series at 3; a late `open` is refused.

## 17. Effort by title, and briefs that share their opening

**Status: done** (0.4.0). The `[effort]` table ships empty. The trial ran its finders at two efforts; the difference is in [WORKFLOWS.md](WORKFLOWS.md#the-trial).

**Why.** Effort is whatever the session was opened at. And every brief opens with the badge's own lines, so two hires of one title share almost no prefix.

**Steps**

1. An `[effort]` table in the profile, by title or role, read as `[models]` is. `hire` prints `effort: <level>` and the brief an `Effort:` line. For a temp or a workflow agent the manager passes it at the start; for a session the line tells the manager what to ask the user to open it at (the tool sets none, as with the model).
2. The table ships empty. The example file comments one in: high for reviewer and grader, low for scout and triager, with the line "measured on no project yet".
3. `brief()` in `office.py`: the lines that are the same for every hire of a title first (skill, the progress, failure, journal and hand-in commands, the resource rule), then the badge line, job, files, lane and estimate. The clock-in command stays the first thing the employee is told to do, by saying so in the standing part and giving the line below. Lists print sorted.
4. A gym lane template on the effort axis (`paid_and_effort.md`): the same scout job at two efforts, graded on what it found, labelled paid, wasted, saved or lost. A project sets its table from that lane's result.

**Tests to add.** Two briefs of one title for different badges are identical up to the first badge-specific line, and that line is in the last third; an unknown effort level in the profile is a profile error (exit 2); an empty table prints no line.

**Done when** the brief test passes, and plan 13's trial has been run once at two efforts for its finders with the difference written into [WORKFLOWS.md](WORKFLOWS.md).

---

Plans 18 to 22 came from [research on a calculator](CALCULATOR.md), read against these tools on 2026-12-30. That page gives the reasons. 18, 19 and 20 are built; 21 ended at its trial.

**Order.** 18 at once: it is a fault, and stands alone. Then 19, 20, and 21 with its trial. Hold the release of 20 and 21 until the trial is read. 22 only if the trial or a project's lane shows a need.

## 18. A tie at the bar is a tie

**Why.** `gym_kit.decide` compares floating-point numbers with `<` and `>`. With a bar of 0.1, thirty units that each go from 0.7 to 0.8 read PASS, and from 0.6 to 0.7 read FAIL. Both are exact ties, which is MARGINAL.

| # | Finding | Where | |
|---|---|---|---|
| 1 | An interval that ends exactly on the bar is PASS, MARGINAL or FAIL by rounding | `profile/gym/gym_kit.py`, `decide` | R |
| 2 | `power_n` asks for one unit too many: `power_n(10, 0.07, 0.01)` is 491, exactly 490 (136 of 4,920 cases) | same file, `power_n` | R |

**Steps**

1. `decide`: a bound within rounding of the bar (a relative 1e-9, with a small absolute floor) counts as on it. On the bar is neither clear nor missed: MARGINAL, and the reason says "touches the bar".
2. `power_n`: work with the numbers as they were written (`Fraction(str(x))`).
3. `frac_under`, and the example lane and the effort lane where they compare with a bar: the same helper, or a line saying why not.
4. Both copies of `gym_kit.py` stay the same file. `docs/gym.md` and `prereg_and_verdicts.md` say what a tie is.
5. The changelog says that a lane can change its word on an exact tie, so a project that takes the new kit gives such a lane a new `GRADER_VERSION`. An existing gym keeps its own copy until a grader takes the new one over.

**Tests to add.** The two cases above are MARGINAL, in both directions of a bar; a gain of 0.1001 is still PASS and 0.0999 still FAIL; `power_n` agrees with fractions over the 4,920 cases.

**Done when** those pass and no planted verdict of the kit's selftest changes.

## 19. An exact calculator

**Why.** Nothing the crew has gives an exact value, keeps percent apart from percentage points, or counts from a file in a form that another session can repeat.

**Steps**

1. `tools/calc.py "<expression>"`, standard library only. A small reader of its own takes a short list of allowed parts and works them out in fractions: `+ - * / ** ( )`, comparison, numbers with `_`, `%`, `pp` (percentage points), and times (`3h20m`). `^` is read as a power. Anything else is refused by name (exit 2).
2. Functions: `pct`, `change`, `points`, `round`, `min`, `max`, `sum`, `mean`, `median`, `sqrt`, `ln`, `log10`, `exp`. `sqrt` and the logarithms are worked out with a known error, so a comparison can answer "cannot tell".
3. From files, read only and inside the checkout: `count(F, key=value ...)`, `total(F, key)`, `values(F, key)`, `lines(F)`. JSON, and JSON one object a line. A file that does not read is a refusal, never 0.
4. `calc.py check FILE`: every `calc:` line of the file. `=` is judged at the digits written (a plain whole number must be exact), `~ 177` rounds to a whole number too, and `~ ... +- ...` goes by its margin. Each false one is printed with the right value. Exit 0 all true, 1 one is false, 4 none is false and one cannot be told, 2 a line cannot be read.
5. Limits before the work: length of the text, depth, size of a power, digits of a result, size of a file.
6. `-f FILE` takes the expression from a file, for shells that change `%`, `*`, `^` or quotes. A leading minus works.
7. It goes in `founder.py`'s lists, `docs/tools.md` and the installer, with `--help` and `--version` as every tool.

**Tests to add.** 0.1 + 0.2 = 0.3 is true. 31/39 = 79.5% is true, 79.4% false. 40% to 50% prints 25% and 10 points. `9**9**9`, `__import__("os")`, an attribute, a name, a path outside the checkout, a link that leads outside: each refused, in under a second, with one line. Ten thousand random expressions agree with an evaluation written another way. A damaged file is a refusal. The whole file runs on Windows.

**Done when** those pass, and every figure of the table in [WORKFLOWS.md](WORKFLOWS.md#the-trial) that rests on arithmetic is written as a claim and comes out true.

## 20. Claims the hand-in works out again

**Why.** A rule the agent must remember is a hope. A hand-in that comes back is not.

**Steps**

1. `office.py handin` reads the `calc:` lines of the report (`--file`, `--text`) and works each out in the badge's worktree. False is a PROBLEM with the right value. "Cannot tell", or a line that does not read, is a warning.
2. A claim on a file git does not track is checked, and the hand-in says that the file is not kept: the next reader cannot repeat it.
3. A note, never more, when a report has percentages and no claim at all.
4. The filed hand-in keeps each claim with its result. `office.py round` needs nothing new: NOT READY is already shown.
5. `founder.py doctor` is not touched. A project whose tools lack `calc.py` gets one warning and no refusal.

**Tests to add.** A false claim is NOT READY and the output has the right value; the same report corrected is READY; a report with no claim behaves as today, byte for byte, but for the note; a claim inside a fenced example is still a claim, and one after `>` (a quotation) is not; a false claim cannot be hidden by a letter case or a list mark.

**Done when** those pass and the suite is green on the three systems.

## 21. The skill, the brief's line, and a trial

**Closed by its trial.** On Sonnet the arm that was told nothing made no mistake in forty jobs, so by the bar below neither the skill nor the brief's line ships ([the result](CALCULATOR.md#the-trial)). Open it again when a wrong number made in passing gets through a hand-in.

**Why.** The tool is worth nothing unused, and a rule in every brief costs every hire. So it is measured first.

**Steps**

1. `skills/foundry-calc/SKILL.md`, one page: when (before you write a number you worked out, counted or converted), when not, six examples, the form of a claim, and what the tool cannot tell. Optional, as `foundry-gm` is.
2. One line in the standing part of the brief, and one in the grader's and the reviewer's cards: work a report's numbers out again before you rely on them.
3. The trial, below. Its result goes in [CALCULATOR.md](CALCULATOR.md).
4. By the result, step 2 ships, ships for some titles, or does not.

**The trial, which is the done-when.** Forty short jobs made from this repository's own kinds of numbers: shares and changes in percent, counts from a JSON file, slot hours, tokens, a bar and its interval. In half of them the material holds a planted wrong number. The answers are fixed before any run. Three arms, each job once in each:

| Arm | What the agent is told |
|---|---|
| A | Nothing new, as today |
| B | One line: use `python -c` for any number you work out |
| C | The skill, the tool, the claim line and the hand-in's check |

Read off for each arm: wrong numbers in the report, planted ones caught, claims written for the numbers that matter, calls that were not needed, false alarms, tokens. Ten jobs a session makes twelve sessions. The unit is the job.

**The bar, stated now.** C is worth its lines if it has fewer wrong numbers than A, by a sign test on the jobs where the two differ (p under 0.05, which takes at least 6 such jobs all one way), and no more than B. If C only equals B, the skill is cut to B's line and the hand-in's check stays. If A makes almost no mistakes, none of it goes in the brief.

**Needs the user's word** before it starts: it is twelve sessions, or a workflow run with `workflow_ok`, against the week's usage.

## 22. Checking a step, not only a sum

**Why.** The notes' best idea is a check at each step of a longer derivation. No project that runs the Foundry has been seen to need one yet.

**Steps**

1. `calc.py same "F" "G" --x LO..HI`: both forms at exact points, the ends and simple fractions first, then random ones from a printed seed. It answers "different, at x = -1: 1 and -1", "the same polynomial" when both can be expanded and compared, or "no difference found at 200 points of this range". The last is never printed as "the same".
2. `calc.py root "F" --in LO..HI`: a bracket whose ends have opposite signs, narrowed, printed as an interval and not as one number.
3. No graph. If a picture is wanted, the plan charts draw one, and nobody reads a verdict off it.
4. A computer algebra package stays outside: a project that needs one adds it to its own lane.

**Tests to add.** `(x+1)**2` against `x**2 + 2*x + 1.1` is different; `sqrt(x**2)` against `x` is different on -1..1 and "no difference found" on 0..10; a spike between the points is not reported as "the same".

**Done when** those pass and one real lane or review has used it.

---

## From HOLES.md, still worth doing

These are already listed there; the review found nothing that changes them, only reasons to do two of them sooner.

- **Item 1, a fresh session on a new project.** Plan 1's first two findings are what such a run would have hit on its first counted sweep. Do the trial after plans 1 to 3, not before.
- **Item 36, a third review.** This document is it for the tools. The skills' text (`skills/`) was reviewed later, by the trial of plan 13: 62 defects, fixed in 0.4.0.
- **Item 4, the Mermaid diagrams** are still not rendered; a CI step with the Mermaid CLI would settle it.

## What held up

Worth knowing what not to touch: every string from the state, roadmap and plans is escaped in the pages (one field aside); held edits are not applied twice when a run is killed between its two writes; git arguments are never built from unchecked text; the journal locks every write; the two copies of `gym_kit.py` are tested for equality; the sweep reuses the queue's process code; polling intervals and per-lane git calls are not a cost.
