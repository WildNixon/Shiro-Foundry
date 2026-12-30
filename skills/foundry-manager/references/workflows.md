# Foundry manager: Workflows (many agents under one badge)

Read this before you hire one (`office.py hire --kind workflow`), and again when its report comes back.

A workflow is a script that starts many agents, with the loops and conditions written as code. For the crew it is a temp that hires temps: one badge (`WFL-<n>`), one line on the clock, one place in `crew_max`, however many agents run under it. It fits reading jobs that are too wide for one context: a review of a whole repository, research with several questions, triage of a night's failure reports. A job one agent can read in one sitting is a temp, and any job that changes files is a session or a temp with files of its own.

Nothing here has been measured on your project. After the first run, compare what it found and what it cost with what one reviewer finds, and write that in the journal.

## Before you start one

1. **The user's own words.** A workflow runs on a shift only when the user allowed it: `board.py shift set --workflow-ok --by "<your badge id>" --words "<the user's own words>"` (`--off` takes it back). A queued shift can carry `workflow_ok`, and `promote` brings it along. Your harness may ask for more: some start a workflow only on a turn the user typed. If it refuses, that is the answer. Do not try another way to the same end; do the job with temps, or wait for the user.
2. **The time.** A workflow lives in your session and ends with it, and no other session can take it up. Start it early enough in a block to end inside the slot, and never with a hand-off near.
3. **The budget.** Say what the run may spend, in tokens, before it starts, and write the same number into the script as its stop.
4. **The week's usage.** Read it in the app and record it. A run is refused on a reading older than 4 hours, or one within `limits.workflow_usage_margin` points of the stop.
5. **The size.** `limits.workflow_agents` caps how many agents work at once, over every run on the clock, and `limits.workflow_total` how many one run has. They are the user's. Your harness has caps of its own, which no Foundry tool knows: read them there, and the lower of the two is what counts. More agents than the job has parts buys nothing.

```
office.py hire --by "<your line>" --name skills-review --title reviewer --kind workflow --agents 4 --total 10 \
    --budget 300k --eta 40m --job "Review skills/: rules that contradict each other or the tools" --done-when "every file read by one finder; every finding tried by one refuter"
board.py usage <percent> --badge WFL-01 --when before
```

The titles are `reviewer`, `scout` and `triager`. `hire` prints a brief with the clock lines for you and the text the script gives every agent.

## The four patterns

| Pattern | Fits | Rule |
|---|---|---|
| **Fan out, then merge.** Many readers, each on one part, one merge at the end | A review of a whole repository, research with several questions, triage of failure reports, a survey before a port | Each part has one reader, and the parts together are the whole. The merge is a union by `findings.py merge`, never a summary of summaries: a summary changes with the order the reports came in. Ranking and planning are done once, on the merged list, by you |
| **Find, then try to refute.** Finders report; other agents are told to disprove each finding | Any review whose findings will cost work | Ask a refuter for one thing: "name the one claim this rests on that you could not confirm". Give refuters different questions (does it reproduce, does the cited line say that, does a test cover it already), not the same one three times. A finding no refuter answered is unverified, not refuted |
| **Make several, keep the best** | Only where the check is cheap and exact and the makers cannot move it: candidates against a failing test, chart drafts against written requirements | The makers are builders with badges of their own, not a workflow; a workflow may read and compare what they made. Compare candidates on dev runs, choose one, and give that one a single counted run. The best of several counted runs is a moved bar. A lane that will be fed this way says so in its prereg, with the number of candidates |
| **Loop until done** | A fix round against a failing check (a builder's work); a search for faults of unknown number | See the stop rules below. A loop with no stop written before round one is not started |

## When a loop stops

State both stops before round one, in the script and in the job text.

- **Toward a measure** (failing tests, open findings): a cap on the rounds, and a stop after two rounds in a row in which the number did not fall. The question then goes to the failures list with the series of numbers, not into one more round.
- **A search** (bugs, holes): stop after two rounds that found nothing new. Compare with everything seen so far, the refuted findings too, or the refuted ones come back every round.
- **Early:** a panel of three that agrees after two has answered.

## Agents that are slow or silent

Both rules are for jobs that only read.

- **k of n may go on.** When most scouts have reported, the run may merge without the rest, if the hand-in names each one that did not answer and the part it had. That part is not covered.
- **A second copy** of a scout that is far past its estimate may be started. The first answer counts, and the copy counts toward `--total`.
- Neither for a job that writes, uses the shared resource, or is graded.

A run whose badge reads STALE: look at your own session first, because that is where it runs. If the run is gone, clock it out with `--result lost`.

## How the hand-in states its coverage

The report holds the findings (the records of `brief-template.md`, joined by `findings.py merge`) and three lines, each on a line of its own:

```
Run: <the run's id, as the harness names it>
Agents: 9 (1 gave no answer: skills/gym/references)
Not covered: skills/gym/references, its reader never answered; the examples were not run
```

`office.py handin --badge "<the badge line>" --file <report>` (or `--text "..."`) reads the report and no branch, and warns for each line that is missing. "Not covered: nothing" is a claim: write it only when every part had a reader that answered. A cap you put in (the first 20 files, the top 10 findings) is something not covered. A run that stopped at its budget is `partial`.

Then read the usage again, `board.py usage <percent> --badge WFL-01 --when after`, and clock the badge out. The command prints the difference, and `board.py brief` keeps it under `usage.runs`. It is what the whole week moved by, so other work in that time is in it.

## Never

- **A grade.** Agents of one model that agree are one opinion, not many. A finding that survived is a finding; a milestone moves on a counted run graded under another badge. `hire` refuses a workflow as grader.
- **A merge, or an edit of the roadmap, the road graph, the state or a gym file.** The script's agents run no office and no board command.
- **A write in the main checkout.** Agents read, or work in worktrees of their own. During a counted run or a freeze this holds for every untracked file too.
- **A builder.** What a run found that needs a fix is hired as a builder or a fixer.
- **A start on a turn where the harness refuses it,** or one the user's words do not cover.
- **A commit.** The badge has no worktree and no branch. If the report belongs in the repository, you commit it, as you do a temp's.
