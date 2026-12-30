# G1 artifacts: Example: the answers are the medians, and beat the mean (DRAFT: a template, not yet a contract)

The builder writes this file before any code, and takes the word DRAFT out of the first line when it is ready to
be read. The grader reads it, then writes the prereg and the lane from it, and pins this file by its sha256. After
the pin, change it only by adding a dated amendment at the end; the grader pins each one again.

## What is under test

One job of one title (for example a scout reading a folder for one pattern), run twice on the same units: once at each
effort. Name the title, the model, the prompt and the two efforts. Only the effort differs.

## The command

The one command that runs both arms, from the checkout's top. The runner sets `GYM_RUN_DIR` to the run folder; the
command writes every artifact below into that folder and nothing else anywhere in the checkout.

    <the command>

What it may cost: the estimate for both arms, and the cap the command stops at.

## The artifacts

| File | Format | What it holds |
|---|---|---|
| `arms.jsonl` | one JSON object per line, one line per unit and arm | `unit` (text), `arm` (the effort's name), `found` (a list of texts, each one fact in the form the job is told to use), `eu` (a whole number: what the unit cost, in the one unit both arms share), `canned` (true when no model answered; left out otherwise) |

## What a unit is

One question or one folder the job reads by itself. Say what would make two of them the same unit. Every unit has a
line in each arm, also when the job found nothing (`found` is then `[]`).

## How `eu` is worked out

From tokens or the metered price, at rates written here, never from wall clock.

## What the builder does not promise

What the artifacts leave out, what may differ between hosts, what is known to be rough.

## How to see it fail

One way to break the job on purpose (a unit's text cut in half), so the grader can check that its lane sees it.

## Amendments

None yet. Each one: the date and time, who wrote it, whether counted data existed, what changed and why.
