# Why this exists

Short case-study notes: the problem Shiro Foundry answers, where its rules came from, and what its own first outside review showed. Everything here is taken from what this repository records. Where the record is thin, that is said.

## The problem

One coding agent in one session is easy to supervise: you read what it did. A crew of them, working in shifts around the clock on one repository, is not. Four things go wrong, and they go wrong quietly:

- **A report stands in for proof.** An agent says a block is done. Nobody ran anything that shows it.
- **The builder marks its own work.** The session that wrote the code also decides whether it passed, and the bar moves to where the code landed.
- **Sessions step on each other.** Two agents change the same file, or one commits into the tree another is measuring.
- **Nothing carries over.** The next session starts with no memory. What the last one learned, or was told by the user, is gone unless it was written down.

None of these needs a careless agent. Each one happens to careful agents that were never told where the lines are.

## The answer, in one paragraph

Give every session one job and a badge that names its files. Put a manager on each shift who checks hand-ins instead of trusting them, and a founder who owns the plan and never directs the crew. Let a **gym** decide what "done" means: a measure written by a grader who has not seen the builder's code, registered before any data exists, run on a clean tree. Draw the progress map from what the runs wrote, never from what was typed. Make the crew log the faults in its own process and bring you the fixes to approve. Write the hand-off down, because the next manager knows nothing else.

## Where the rules came from

They were not designed up front. They are the residue of running two projects this way: Glasswing, an operating system build, and Shiro, an AI fleet. The crew routine comes from several weeks of that; the gym's method is older, from about four months, 60-odd gym scripts and about 77 graded rounds on one of the projects.

The skills say so in their own words: "Each rule below is here because breaking it cost a run, a merge or a night." Three examples that the text itself records:

| The rule | What it cost to learn |
|---|---|
| Nothing changes in the main checkout during a counted run: no commit, no draft, no scratch file | "Two report drafts are enough to cost a run." A counted run samples a tree; an untracked file makes it a different tree |
| After a restart, look for the signs before trusting the roster | "A forced update or a crash kills every running job without a word, and nothing reports it" |
| Every item in the gym's pitfall list | Each "is a measured incident", kept with what was measured |

The same habit is why the tools refuse instead of warn in so many places. A warning is read by an agent that wants to finish. A refusal stops it and sends the question to you.

## Case study: the first outside review

Version 0.2.1 had been through two independent reviews, which found 8 High and 17 Medium defects between them, all fixed, and it had a green test run on three systems. A third review found 60 defects that were on no list ([the action plans](ACTION-PLAN.md)). Two of them make the case for this project better than any argument:

**The gym and the sweep had never met.** The starter gym was tested alone and the sweep was tested alone, each thoroughly. Run together on a new project, the sweep could not finish a second lane: the first lane's own records made the second refuse. And a lane whose command did not exist was counted as having "given a verdict", with the sweep exiting 0. The tool whose whole job is "a report is not proof" was itself accepting a report.

**Twelve notes in, eleven out.** Every routine edit of the shared state was an unlocked read, change and write. Twelve notes written in the same moment left eleven, and each command said it had succeeded. The lock the office did have could be taken from a live holder after 30 seconds: two hires then got the same badge number.

What these show:

- **Parts that pass alone still fail together.** The fix for the first was one test that runs the real runner under the real sweep. Ten of its seventeen checks fail on 0.2.1.
- **A quiet success is the dangerous kind.** Neither defect raised an error. Both would have been found only by someone counting.
- **A test can hide what it was written to find.** Every test set `PYTHONDONTWRITEBYTECODE`, and that one variable hid the fault that stops a new gym's first counted run.
- **Two reviews are not three.** Each fresh reader found what the ones before had stopped seeing. HOLES.md had already named the walls most worth another look.
- **The method applies to itself.** The review was run the way the tools ask a crew to work: independent readers, each finding reproduced before it was written down, and the ones only read marked as such.

## What is still unproven

Stated plainly, as [Known holes](HOLES.md) does:

- Nobody but the authors has run these skills on a new project from a clean start. An earlier rewrite of the same skills lost to the originals on a held-out test.
- The badge and the user's-words rules are records, not locks. They keep honest sessions apart; they do not stop one that sets out to cheat.
- This page has three examples of a rule and its cost because the repository records three plainly. The incidents behind most rules live in the source projects' journals, not here. If you ran those projects, this is the section to add to.

## Who it is for

Someone running more than a couple of agent sessions on one codebase for longer than a day, who has already been told "done" about something that was not. If one session and your own reading are enough, you do not need this.
