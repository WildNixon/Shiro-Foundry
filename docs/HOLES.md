# Known holes

What is not verified, not enforced or still missing at 0.3.0 and the unreleased fixes on top of it, most important first. The first audit's list (0.1.0) had 28 items; the changelog says which were closed and how. What is left is here, with nothing rounded up.

## Not verified

1. **Nobody but the authors has run the skills on a new project.** The skills are conversions of ones in daily use on two projects, and every command they name was checked against the tools, most by running it. That is not the same as a fresh manager session following the text with no other knowledge. An earlier rewrite of the same skills lost to the original on a held-out test (it led with routine steps ahead of the key action and padded its answers). A project that already runs working skills should test these on real incidents, scored on the first action and on precision, before switching.
2. **Linux and macOS run only in CI.** Development was on Windows with Git Bash. CI runs the whole suite on Linux, macOS and Windows for Python 3.11 to 3.14 and all 12 jobs pass; the badge on the README is the current answer. Nobody has used the tools by hand on Linux or macOS, and the tests on those systems are the queue's and the sweep's own cases, not a working day.
3. **The chart pages were run in two browsers, not every case.** Every view, node and trace button was clicked on a plan page and a workflow page with no script error, and a structural check of both runs with the tests. Not exercised: dragging, wheel zoom, the light theme.
4. **The diagrams in the documentation** (Mermaid) were written, not rendered.

## Rules the tools do not enforce

5. **The badge is a claim, not a credential.** The signing key sits beside the roster. It stops mix-ups and keeps an honest record; it does not stop a session that sets out to cheat. The same holds for `--by`: `board.py` does not check who runs an edit, so the split between what the founder and the manager may change is a rule in the skills.
6. **`--words` is whatever is typed.** `shift set`, `milestone set --force` and `decide answer` record the words given; nothing can check they were the user's.
7. **No push is a printed rule.** The brief says it (or "only your own branch" when the profile allows pushing); nothing stops a `git push`.
8. **A freeze holds the tools, not git.** While a counted run or a freeze is on, the board holds its edits and the graph, plan and gym tools refuse to write in the main checkout. A plain `git commit` there is not stopped by any tool; the sweep notices and stops.
9. **The session's model.** The brief prints the model a title should run on, and the hand-in check enforces a flagged title's commit trailer. Setting a session to that model is done in the app by the manager.
10. **The hooks cannot see everything.** `graph_readonly.py` refuses direct edits and the common shell routes to the road graph's files. `hooks/README.md` lists what it cannot see (8.3 short names and links, names built by the shell, a `cd` in an earlier call, a bare `git reset --hard`). The signed edit log catches a change the hook missed: `flow.py selftest` then says TAMPERED.
11. **`rq.py --max` is enforced only when asked** (`--enforce-max` or `resource.enforce_max`). Otherwise a hold past its limit only reads OVERDUE. A `take` hold is never ended.
12. **Who mints the general manager.** `office.py gm` asks for the user's words but takes no `--by`, and no hook guards it. That it runs only where the user typed the words is a rule in the skill.
13. **A bare `cd` moves the session.** It has put a manager's next command in the wrong checkout more than once. The rule is in the skills and the rules file; no hook refuses it.
14. **Skipping git's own hooks** (`--no-verify`) and writing a line that stands for the user's sign-off are forbidden in the rules file, and nothing checks either.
15. **A manager gone quiet still counts as present.** With a general manager badge on the clock but nobody behind it, a manager's question waits at the desk. `foundry-shift` reports the silence; no tool falls back to the user by itself.

## Missing

16. **A way to read usage.** The manager reads the plan's weekly usage in the app and records it with `board.py usage`. The round reminds it when the last reading is old.
17. **A system graph reader.** The canvas can draw the system as built; the reader that makes that graph from a project's code is the project's own to write.
18. **Timers are a list, not timers.** `office.py timers init` writes what the manager should create in its session; the tool creates none, and they end with the session. A timer that must survive a restart is a scheduled task the user sets.
19. **Another harness.** `foundry-bench` and the manager's `references/app.md` describe the Claude desktop app's session tools by name. Another harness needs its own version of those two files.
20. **Hand-in of joined work.** `handin` has no form for a badge that joins several branches: a commit already on main as a copy, or a reviewer stacked on a grader's unmerged commit, needs `--base` or `--commits` chosen by hand.
21. **One queue for long checks.** Two full test runs at once can time each other out. Without a shared resource in the profile nothing makes them take turns.
22. **Stale worktrees** are not listed by any tool; `rotate` lists sessions.
23. **A restarted host is not noticed.** The roster shows a crew silent all at once; reading the last start time is a rule.
24. **`gym_init.py check` reads fixture files as lanes** when they sit in `gym/lanes`, and a lane with no prereg gets no warning at the hire.

## Rough edges

25. Decision briefs (`D<n>-topic.md`) and decision records hired with `--adr` (`NNNN-topic.md`) share `paths.decisions`.
26. The default lane pattern and push-block pattern (`G1`, `Q1`) are the source projects' habits. Both are profile keys.
27. The queue's files keep their original key names inside (`lane` for a seat, `gui` for exclusive); `rq.py status --json` prints the new names.
28. With two seats free, `rq.py run` may take the second and leave the first for a `take`.
29. Briefs print commands with the host's absolute paths (the map prints them relative). Fine for one machine; a brief pasted to another machine needs its paths changed.
30. A badge's title or model cannot be amended; it takes a new hire.
31. With a shared resource the sweep releases and re-takes the seats for each lane. Its freeze holds the checkout throughout, but a job already waiting for the whole resource can run between two lanes.
32. `measure.sweep`, `measure.done_means` and `git.merge` are notes for people; no tool reads them.
33. The defaults of `measure.grader_owned` and `measure.records` are written as `gym/...`. A project that moves `paths.gym` must change those two lists with it.
34. On Windows, when Git's `bash` is not first on the PATH, the queue can find the WSL launcher's `bash.exe` instead (it fails with "no installed distributions"). Set `resource.shell` to the shell you mean.
35. `board.py init` and `check` ignore the starter roadmap, but two commands do not: `decide ask` numbers past the starter's example decisions, and `milestone set` on an id the starter names still takes that milestone from the starter. `milestone sync` refreshes the planned ones after the founder writes the real roadmap; one already in progress keeps its starter title until it is renamed by hand.
36. Two independent reviews of 0.2.1 found 8 High and 17 Medium defects between them; all were fixed and most fixes have a test that fails without them. A third review then found 60 more that were on no list ([the action plans](ACTION-PLAN.md)). Plans 1 to 4 are done and unreleased: the gym with the sweep, the locks, the hand-in check's walls, crash safety. Still open from that review: damaged and wrong-typed input that ends a command in a traceback (plan 5), the hooks' missed and over-eager matches (plan 6), an installer with no manifest or version check (plan 7), speed (plan 8) and the size of the two largest files (plan 9). The fixes of plans 1 to 4 have run on Linux only: the lock's check of whether a process is alive has a Windows path of its own that no run has exercised.

## The source projects

The 0.3.0 changes were used daily by one crew, on Windows, in the project they came from. In this general form they have been run by their tests and a fresh install only: the profile keys that replaced that project's own paths (`commands.check_running`, `commands.end_shift`, `git.build_dirs`, `[desk] users_own`), the wider stdin hook and the rewritten skills have not yet had a working day.

Glasswing and Shiro still run their own older copies. Moving one over is mostly a profile (`badge_prefix`, `paths.office` and the roadmap id shapes keep its badges, office and roadmap valid), plus renamed queue files and flags; [Adopting](adopting.md) has the steps. Do it at a slot boundary with nothing counted in the queue, after the test in item 1.
