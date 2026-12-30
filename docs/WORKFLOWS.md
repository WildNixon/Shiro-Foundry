# Workflows: the research, read against the Foundry

A workflow is a script that starts many subagents at once, with loops and conditions written as code instead of left to a model. Research notes on the theory behind them were brought to this repository on 2026-12-30. This page says what each idea means for a crew run with these tools: what the Foundry already does under another name, what it is missing, and what does not apply. The work that follows from it is plans 13 to 17 in the [action plans](ACTION-PLAN.md).

**How this page was made.** The notes were read against the tools and skills as they stand at `2a923e3`, and against the workflow reference of the Claude Code session that wrote this page. Nothing in the sections before [The trial](#the-trial) was measured: every "should" there is a claim to test.

- [The short answer](#the-short-answer)
- [Corrections to the notes](#corrections-to-the-notes)
- [What a workflow is, in the Foundry's words](#what-a-workflow-is-in-the-foundrys-words)
- [The four patterns and the jobs they fit](#the-four-patterns-and-the-jobs-they-fit)
- [Scheduling: how many at once](#scheduling-how-many-at-once)
- [The prompt cache](#the-prompt-cache)
- [Effort is a second dial](#effort-is-a-second-dial)
- [What does not apply](#what-does-not-apply)
- [The trial](#the-trial)
- [Open questions](#open-questions)

## The short answer

1. **A workflow is a temp that hires temps.** It fits reading jobs: reviews, research, triage, the roadmap audit. It never grades, merges, or edits the roadmap, for the reason a grader is never a temp today.
2. **Most of the theory is already a Foundry rule.** One owner per file is the frame rule. The gym is the cheap, exact verifier that generate-and-filter needs. The round cap of plan 12 is the guard a loop needs when it does not converge. The road graph is the dependency graph. The notes give these rules a reason, and in four places they show a gap.
3. **The four gaps.** Nothing counts a workflow's agents against the headcount or the week's usage. Findings from parallel readers are merged by hand, in prose. A loop has a cap in the skill's text and no tool that watches it. Effort is set by whoever opened the session, with no profile key. Plans 13, 14, 16 and 17 closed the four in 0.4.0.
4. **The biggest risk is not cost. It is a workflow's verdict being read as a grade.** Eight agents of one model agreeing is one opinion, not eight.

## Corrections to the notes

The Foundry's rule is that nothing is typed that can be read. Three things in the notes were typed.

| The notes say | What was read | So |
|---|---|---|
| Up to 16 agents at once | The reference loaded in this session says 8 at a time for one workflow, and 1,000 in a run | No figure goes into a skill. The profile holds the crew's own cap, and it is the lower of the two that counts |
| A loop with a contraction factor under 1 is "guaranteed to converge to a unique valid solution" | That theorem needs a complete metric space and one fixed operator. A model repairing code is neither: the count of failing tests is not a distance between two programs, and the operator changes each round | Keep the useful half: a loop whose measure stops falling is not converging, and a tool can see that. Drop "guaranteed" |
| Majority voting drives the error to zero as the panel grows | Only when the voters err independently. Agents of one model, on one prompt, err together. Different lenses help a little; nothing in the notes says how much | A panel raises confidence in a finding. It is never a grade. Independence in the Foundry means another session, another badge, and a measure registered first |

Two smaller ones. The cost of filling a prompt is given as growing with the square of its length; what the crew pays is priced per token, and that is the figure to plan with. And the cache's inner workings (paging, eviction, tiers) are the provider's. They explain why the cache behaves as it does; none of it is a setting.

## What a workflow is, in the Foundry's words

| In the notes | In the Foundry | Where |
|---|---|---|
| The orchestrator | The manager, or a session it hires to run the script | `foundry-manager` |
| A sub-agent | A temp: no box for the user to type in, isolated, ends with the session that made it | `references/app.md`, "Temps" |
| An isolated context window (the actor model) | One badge, one session, one job, files named on the badge. Messages, not shared memory | `office.py hire`, `assign` |
| Disjoint partitions cannot race (separation logic) | One owner per file; the hand-in check sends back a branch that strays | `office.py handin` |
| A bounded pool of workers | `crew_max`, and the seats of the shared resource | `limits`, `rq.py` |
| The dependency graph and its ready set | The road graph; `flow.py` prints "Ready to start" | `flow.py`, `flow_graph.py` |
| A barrier: wait for all, then merge | A block end: the manager reads every hand-in, then plans the next block | `office.py round` |
| Pause and resume | The hand-off entry, the time clock, held edits replayed after a freeze | `office.py handoff`, `board.py` |
| A generator and a critic | A builder and a reviewer who had no part in the change | the hire cards |
| A verifier that is cheap and exact | A gym lane with its prereg | `gym` |
| A termination guard | The round cap, stated before round one | `board.py rounds` |
| Re-planning from what came back | The manager at a block end, inside the shift. The shape of the road is the founder's | `board.py`, `flow.py graph` |

Three Foundry rules have no counterpart in the notes, and each one limits what a workflow may do.

- **The user's own words.** The harness starts a workflow only when the user asked for one in their own words, or a skill they invoked says to. A turn a timer began carries no such words. So a shift needs a recorded `workflow_ok`, as it has `heavy_ok`, and where the harness still refuses, a refusal means stop.
- **The week's usage.** A workflow can spend in ten minutes what a slot spends in a night. The usage stop is read by a person in the app ([known hole](HOLES.md) 16). A run needs a budget stated before it starts and a reading recorded after.
- **The freeze.** While a counted run is queued, nothing writes in the main checkout. A workflow's agents read, or write in worktrees of their own.

And one property of workflows cuts against a Foundry habit: **a workflow lives and dies with its session.** It can be resumed only from the session that started it. The next manager cannot pick one up from a hand-off. So a run is started early enough in a block to end inside the slot, and its result is a file before the slot changes.

## The four patterns and the jobs they fit

### Fan out, then merge

Many readers, each on one part, and one merge at the end.

*Fits:* a review of the whole repository (the 0.2.1 review was four reviewers in parallel, merged by hand); research with several questions; triage of a night's failure reports; the founder's roadmap audit; a survey before a port.

*What the notes add.* The merge gives the same result in any order only when it is a plain union with a rule for doubles. A summary of summaries is not: it drifts with the order the reports came in. The [action plans](ACTION-PLAN.md) already show the shape that merges cleanly: one row per finding, with a place (`file:line`), a severity, and **R** or **S** for reproduced or read. Two rows for one place are one row with the higher severity and the stronger mark. That is a tool, not a judgment (plan 14). Ranking and grouping into plans stay a person's or a lead's work, done once, on the merged list.

*Not for:* builders. Parallel builders are sessions with badges and disjoint files, checked at hand-in. A workflow's agents that write need a worktree each, and then the manager has eight hand-ins nobody badged.

### Find, then try to refute

Finders report; other agents are told to disprove each finding; what survives is kept.

*Fits:* any review. It is the step the 0.2.1 review did by hand when it marked 47 findings **R** and 13 **S**.

*What the notes add.* The refuter's best move is to attack the weakest single step, so the brief asks for exactly that: "name the one claim this rests on that you could not confirm". A finding with no verdict is unverified, not refuted. Refuters with different lenses (does it reproduce, is the cited line what it says, does a test already cover it) beat three with the same prompt.

*The wall.* A surviving finding is a **finding**. A change is done when a registered lane says so on a counted run graded by another badge. No count of agreeing agents moves a milestone. This goes in the skill as a "never", beside "a grader is never a temp".

### Make several, keep the best

*Fits:* only where the check is cheap and exact and the makers cannot see it move: a fixer's candidates against the failing test and the dev run; drafts of a plan chart judged against written requirements.

*What the notes add, and it matters here.* Picking the best of N against a noisy score picks the luckiest as well as the best. Against the gym this is the fault the prereg exists to stop. So: candidates are compared on **dev** runs, one is chosen, and it gets **one** counted run. Best-of-N on counted runs is a moved bar. A prereg written for a lane that will be fed this way says so, with N.

### Loop until done

*Fits:* a fix round against a failing lane; the maker-and-reviewer rounds of plan 12.

*What the notes add.* A loop needs a number that falls. Where each round removes a share of what is left, it ends; where a round adds as many faults as it fixes, it goes on until the usage runs out. The Novel Foundry ran thirteen rounds toward a verdict with no measure behind it. Plan 12 gives the cap. The notes give the second stop: **two rounds in a row without a strict fall in the registered measure end the loop**, whatever the cap says, and the question goes to the manager as a failure to file, not as round fourteen. A tool can keep that count (plan 16).

For finding things of unknown number (bugs, holes), the stop is the other way round: end after two rounds that find nothing new, and compare against everything seen, not only what was confirmed, or rejected findings come back every round.

## Scheduling: how many at once

- **More hands stop helping at the width of the ready set.** With P workers, the time is at most (all the work minus the longest chain) divided by P, plus the longest chain. The longest chain in a Foundry day is serial by rule: one counted run at a time, one merge at a time, the user's approvals. A headcount above the number of jobs that are ready buys idle badges that still read the skills and cost a seat. `flow.py` already prints what is ready. Printing the longest chain beside it gives the manager both numbers before it asks for `crew_max` (plan 15).
- **The same sum for the tests.** Plan 8 wants the suite on a process pool. Six entries are 83% of 5 min 21 s, so the longest single entry is the floor, and the estimate of about 70 s is that floor, not the CPU count.
- **A batch ends when its slowest member does.** The clock already calls a silent temp STALE and then lost. Two cheaper answers from the notes, both for read-only jobs only: proceed when k of n scouts have reported and say which did not; start a second copy of a scout that is far past its estimate. Neither is allowed for a job that writes, a job on the shared resource, or anything graded.
- **Stopping early.** A panel of three that agrees after two has answered. Worth a line in a script, not a tool.
- **Overlap is the race.** Two badges on the clock whose file lists overlap can both pass their own hand-in. `hire` can say so when it happens (plan 15).

## The prompt cache

What is the provider's: how the cache is stored, shared and evicted. What is the crew's: **the order of the text**. A cached prefix is reused only up to the first token that differs.

- **A brief opened with what changes** (fixed by plan 17: the standing text now comes first and the badge's own lines last, from `Your badge:` on). `office.py brief` put the badge id, the name and the clock-in line first, then the job, then several hundred words that are the same for every hire of that title (the progress, failure, journal and hand-in lines). Two builders hired a minute apart shared almost none of it. Standing text first and the badge's own lines last costs nothing. The gain is small for sessions, where the system prompt and the skills are the bulk of the prefix and are shared anyway. It is larger for a workflow, where eight agents get one long shared context (a diff, a file list, the rules) and one short question each (plan 17).
- **No time and no counter near the top** of a brief or a script's shared prompt. The estimate ("from your clock-in") is already relative, which is right.
- **Lists in a fixed order.** Files, lanes and badges printed sorted, so two briefs built from one state are the same text.
- **The stampede is handled for us.** The harness holds a workflow's agents back until the first has started answering, so the others read the prefix it wrote. Nothing to build; one thing to avoid: do not put per-agent text before the shared part and undo it.
- **The cache goes cold.** `app.md` already says a woken temp's turn is a full-context turn. A round timer longer than the cache's life pays for the whole context each time. That is a cost to know when choosing a timer's period, not a reason to poll more often.

## Effort is a second dial

The notes are right that how hard each agent thinks and how many agents there are can be set apart, and that they fix different faults: more agents for a job too wide for one context, more thinking for a job too deep for one pass.

For the Foundry:

- **Effort was an accident** (plan 17 added the `[effort]` table, empty until a lane has measured it). A bench keeps the effort the user opened it at, and `set_session_effort` is refused in auto mode (`app.md`). The profile had `[models]` by title and nothing for effort. A temp and a workflow's agent can be given one at the start; a session cannot.
- **Where an error spreads, spend.** A plan, a merge of findings, a review, a grade: high. Reading forty files for a pattern: low. One profile table, `[effort]`, by title, read the way `[models]` is, printed in the brief and passed to temps (plan 17).
- **Measure it before believing it.** The gym already has the tool: the effort axis in `skills/gym/references/paid_and_effort.md`, with its labels paid, wasted, saved and lost. The claim "scouts lose nothing at low effort" is a lane with a prereg, not a default to type in. Until a project has run it, the table ships empty and a hire runs at the session's own.
- **The usage stop is the budget.** The notes pose a budget split across roles as a sum to maximise. In practice it is three settings the user owns: the headcount, the workflow's agent cap, and the effort table.

## What does not apply

| From the notes | Why not here |
|---|---|
| Petri nets, to prove no deadlock before a run | The crew's one shared thing is the queue, and its faults were found by tests of real cases (plan 2). A formal model of sessions that a person starts by hand would model the wrong part |
| Tree search over plans (MCTS, beam) | The plan is the founder's roadmap, approved by the user line by line. Search belongs inside one hire's job if anywhere |
| Cache paging, eviction, tiers, compression of cached keys | The provider's. See [The prompt cache](#the-prompt-cache) for the one part that is ours |
| A script that rewrites its own task graph mid-run | The manager re-plans a block; the road graph changes by a signed edit under a badge. A script edits neither |
| Weighted voting among agents | No measured weights exist, and a vote is not a grade |

## The trial

Plan 13's trial, run once on 2026-12-30: a review of the text of `skills/` (about 3,500 lines, never reviewed before) as a find-and-refute workflow. One run, one model, on this repository. It is a first row of evidence, not a verdict; no gym lane graded it.

**What ran.** The text in four slices, each read by two finders, one at `low` effort and one at `high`: 8 agents. Beside them one session at `high` read all of it alone, start to end. Each finder had to run a command before it marked a finding R. `findings.py merge` joined the 82 reports into 51 records. Then one skeptic a slice, which had not seen the others' work, repeated each finding and tried to refute it, and a different agent fixed the text.

**What came out.** The skeptics judged 66 defects in the 51 records: 65 stood, 1 was refuted. Three of the 65 were the same defect reported at a second place, which leaves 62. Five of those were rated high, which is lost work, a false verdict or a stuck session. The worst: the founder's skill had the user's own usage stop written into a profile the state no longer reads, so the default of 80% stayed in force without a word.

| | 4 finders at `low` | 4 finders at `high` | 1 reader of everything, `high` |
|---|---|---|---|
| Defects that stood | 31 | 39 | 18 |
| ... rated high or medium | 14 | 19 | 7 |
| ... found by nobody else | 13 | 19 | 10 |
| Turns | 46 | 80 | 23 |
| Tokens written | 74,000 | 120,000 | 41,000 |
| Tokens read from the cache | 6.7 million | 14.7 million | 6.2 million |

**What it says.**

- **Two cheap looks may beat one hard one.** `low` found four fifths of what `high` did for about six tenths of the tokens written and under half of those read. It was no subset: the two efforts shared 18 defects of the 52 they found together, and `low` found 13 that `high` missed.
- **The single reader still paid.** 10 of its 18 were found by no slice, several of them about two pages that disagree. A slice cannot see what stands between the slices, so a sliced review needs one reader of the whole.
- **The skeptics refuted almost nothing.** Either finders that must run the command first leave little to refute, or a skeptic of the same model shares their blind spots. This run cannot tell the two apart. The skeptics did correct severities, and they split records that the merge had joined.
- **The merge joins by place.** Overlapping lines are one record even when the defects differ (51 records held 66 judged defects). Whoever verifies must judge each source text in `from`.

## Open questions

1. **Does the harness accept a recorded `workflow_ok` on a timer's turn?** Not answered. The trial ran in a session where the user had asked for the work; no timer started it. Until a manager has tried it, treat workflows as a day-slot tool.
2. **What does one review workflow cost against the week's usage?** Not answered as a share of the week: the usage page cannot be read from the session that ran the trial. In tokens, the 8 finders and 4 skeptics wrote about 264,000 and read about 29 million from the cache. `board.py usage --badge ... --when before|after` records the share on a real crew.
3. **Does it find more than reviewers merged by hand?** More than one reader, yes: 52 defects against 18, for about 6 times the tokens written. Against several readers merged by hand it was not compared; the merge itself took seconds.
4. **The agent cap** differs between what the notes say and what this session read. Which holds on the user's own machine is read there, not here.
