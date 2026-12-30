# A calculator for the crew: the research, read against the Foundry

An agent that works out a number in its head can be wrong and sound sure. Research notes on giving agents a calculator, built around the TI-83, were brought to this repository on 2026-12-30. This page says which of those ideas fit a crew run with these tools, which do not, and what a check on the crew's numbers should be. The work that follows is plans 18 to 22 in the [action plans](ACTION-PLAN.md). Plans 18 to 20 are built. Plan 21's trial was run and its skill is not shipped; 22 is not started.

**How this page was made.** The notes were read against the tools and skills at `d1eb681`. Whatever is marked **run** was run here, on Linux with Python 3.13, with a throwaway prototype or this repository's own code. What comes from a paper or a manual is linked, and was read from search extracts, not from the full text. The rest is a claim to test.

- [The short answer](#the-short-answer)
- [A fault this found in the gym](#a-fault-this-found-in-the-gym)
- [Which numbers go wrong](#which-numbers-go-wrong)
- [Corrections to the notes](#corrections-to-the-notes)
- [Why not the TI-83](#why-not-the-ti-83)
- [What the notes give us](#what-the-notes-give-us)
- [The design](#the-design)
- [What reflexive can mean](#what-reflexive-can-mean)
- [What it cannot catch](#what-it-cannot-catch)
- [The trial](#the-trial)
- [Open questions](#open-questions)

## The short answer

1. **Build a small exact calculator, not an emulator.** One Python file with no packages, as every tool here. It works in fractions, so 0.1 + 0.2 is 0.3. A TI-83 keeps 14 digits and needs a ROM file nobody may hand out.
2. **The value is in the check, not the calculator.** An agent can already run `python -c`. What is missing is a written claim, `calc: 31/39 = 79.5%`, that a tool can work out again when the report is handed in.
3. **A skill reminds; only a check holds.** "Reflexive" needs both: a short rule in the skill and the brief, and a hand-in that comes back when a claim is false.
4. **Fix our own arithmetic first.** The gym's kit calls an exact tie PASS or FAIL depending on rounding. That is plan 18, and it does not wait for the rest.
5. **Measured before it went in a brief, and it did not go in.** On forty jobs asked for by name, Sonnet made no mistake with the tool, with a line about `python -c`, or with nothing ([the trial](#the-trial)).

## A fault this found in the gym

Fixed by plan 18. Until then `gym_kit.py` mapped a measurement to a verdict word with ordinary floating point. **Run** at `d1eb681`, with a bar of 0.1 and 30 units that all moved by exactly 0.1:

| Every unit goes | Exact gain | What `decide` said then | Should be |
|---|---|---|---|
| 0.6 to 0.7 | 0.1 | **FAIL**, "CI [0.1, 0.1] misses the bar 0.1" | MARGINAL |
| 0.7 to 0.8 | 0.1 | **PASS**, "CI [0.1, 0.1] clears the bar 0.1" | MARGINAL |

Of the 96 ways three scores in tenths can average exactly to a bar from 0.1 to 0.9, 23 come out below the bar and another 23 above it. `power_n`, which says how many units a lane needs, asked for one too many in 136 of 4,920 cases tried.

It needs an interval that ends exactly on the bar, so it is rare on noisy data. It is likelier where scores are coarse: pass rates, steps of a tenth, every unit moving alike. A false PASS is the one thing the gym exists to prevent.

## Which numbers go wrong

What this repository's own records show:

| Kind | Case | Would exact arithmetic catch it? |
|---|---|---|
| Counted or remembered wrongly | The first draft of [the trial's table](WORKFLOWS.md#the-trial) counted doubles as separate defects, and gave 8 high ones where there were 5 | Only if the claim names the file it counts |
| Right number, wrong source | "A hand-in quoted another run's count" ([LESSONS](LESSONS.md)) | Only if the claim names the file |
| Scale or unit | A tile read "5941%": the value was a percentage already (`skills/gym/references/pitfalls.md`) | Yes, if percent is a type and not a sign |
| Wrong estimator | A median per exam against one over all questions, 48.4 and 59.2 (same page) | No. Both are worked out correctly |
| Rounding at a bar | The table above | Yes |

So arithmetic is the smaller part. **A calculator that only does sums would miss most of what went wrong here.** It has to count from files too.

A second look, **run** over `docs/`, `skills/`, the README and the changelog: no sum is written out anywhere in the form `a + b = c`. There are 74 phrases such as "half" and "four fifths", 30 percentages and 14 "N of M". A tool that reads prose for wrong sums would find nothing to check. The claim must be written in a form of its own.

## Corrections to the notes

| The notes say | What was read or run | So |
|---|---|---|
| Graph `f(x) - g(x)`; if it leaves the line y = 0, reject the step | **Run** on a 96 by 64 screen from -10 to 10: a step wrong by 0.1 *everywhere* lights no pixel off the axis, since one row is 0.32 high. A narrow spike of height 5 is missed as well. In a window from 0 to 10, "√(x²) = x" looks true | Compare exact values at chosen points, not pixels. The screen can reject a step; it can never accept one |
| A grammar "mathematically guarantees zero syntax errors" | It guarantees the form, not that the expression is the right one. It also needs control of the model's decoder, which a crew of hosted sessions does not have | Keep the useful half: a parser that accepts a short list of things and refuses the rest in plain words |
| Read the 14-digit register to get the "exact" output | [TI's manual](https://www.manualsdir.com/manuals/212858/texas-instruments-ti-83.html?page=757): values are kept to 14 digits. **Run** at 14 digits: 10¹⁴ + 1 − 10¹⁴ is 0, and 1/3 × 3 is 0.99999999999999 | Fractions give 1 and 1 |
| The machine's answer settles it | The TI-83 can return a derivative at a point that has none ([TI's guidebook](https://archive.org/stream/ti-83-plus-guidebook/TI83PlusGuidebook_djvu.txt), on `nDeriv(`) | A numeric answer says how it was got, and the tool has a third answer: cannot tell |

One claim holds up well. Letting a program do the sum, and the model only the setting up, gave [PAL](https://arxiv.org/abs/2211.10435) 15 points over step-by-step reasoning on school word problems, and 40 points when the numbers were made large. Those are its authors' figures, on models of 2022. How much is left on today's models is what plan 21 measures.

## Why not the TI-83

- **The ROM.** The emulators are free software; the calculator's own system is not. [TilEm's documentation](https://allstar.jhuapl.edu/repo/p4/amd64/tilem/doc/README) and [ticalc.org](https://ticalc.org/programming/emulators/romdump.html) both say it may not be passed on. Each user would have to dump one from their own calculator. The free replacement, [KnightOS](https://github.com/KnightOS/KnightOS), would take TI's mathematics away with TI's system; nothing read here says how much of its own it has.
- **It is worse at the job.** 14 digits, no fractions beyond display, no units, no files.
- **It breaks the installer's promise.** The tools need Python 3.11 and nothing else, on three systems. An emulator is a C program to build on each.
- **Reading a screen adds a second thing that can be wrong.**

A TI-83 agent is a good project of its own, for research on models that use screens. It should not carry the crew's numbers.

## What the notes give us

| In the notes | In the Foundry | Plan |
|---|---|---|
| The model sets up, the machine works out (Toolformer, PAL) | `calc.py "<expression>"` | 19 |
| A grammar that shuts out bad input | A parser with a short list of allowed parts. No names, no calls but its own, so it is safe to allow without a prompt | 19 |
| Reward only when the register matches the answer | `calc.py check`: a claim is true, false, or cannot be told | 19 |
| The result is put back in the context | The printed line is the line that goes in the report, ready to paste | 19, 20 |
| A check at each step (process reward models) | `calc.py same F G`: two forms compared at exact points | 22, if the trial asks for it |
| Framing the window so the interesting part is on screen | Naming the range a check covered, and what it left out | 22 |
| Programs for loops, Monte Carlo | Already there: a lane, a script, a run in the queue | none |
| Search over keystrokes, training with rewards | Does not apply: the crew does not train models | none |

## The design

**Two halves.** `calc.py` works a value out. A claim is that value, written down so anyone can work it out again.

```
calc.py "31/39"                      calc: 31/39 = 0.794872
calc.py "pct(31, 39)"                calc: pct(31, 39) = 79.49%
calc.py "change(40%, 50%)"           calc: change(40%, 50%) = 25%   and on the next line: 10pp
calc.py "3h20m * 4"                  calc: 3h20m * 4 = 13h20m
calc.py 'count("out/x.json", severity="high")'
calc.py check report.md              every calc: line of the file, worked out again
```

A claim in a report is one line:

```
calc: 31/39 = 79.5%
calc: 74000/120000 ~ 0.6 +- 0.05
calc: count("out/x.json", severity="high") = 5
```

**The rules that make it trustworthy**

- **Exact.** `0.1` means one tenth. Values are fractions until they are printed.
- **A claim is judged at the digits it was written with.** 79.5% is true for 31/39, and 79.4% is false. A plain whole number must be exact, or `7/2 = 4` would be true; `~` rounds it. "About" needs its margin stated (`~ ... +- ...`).
- **Percent is a type.** A change in percent and a difference in percentage points are two answers, and both are printed. That is what the 5941% tile lacked.
- **Three answers.** True, false, cannot tell. Roots and logarithms are worked out to more digits than the claim shows; when that does not settle it, the tool says so. "Cannot tell" is never shown as true.
- **It cannot do harm.** No assignment, no import, no attribute, no writing. Files are read only inside the checkout. Size limits come before the work: **run**, the prototype refused `9**9**9` in a tenth of a millisecond.
- **Cheap.** Starting Python with what it needs took about 0.03 seconds here.

**What it is not.** It does not grade. A lane's verdict comes from the lane, and a claim beside it changes nothing. A builder and a grader who both use the tool also share its faults, so its selftest checks it against numbers worked out another way.

## What reflexive can mean

Nothing here can see an agent think. A hook sees commands and file writes, not the sum behind a sentence, and it would interrupt every file with a number in it. So the reflex has three parts, from soft to hard:

1. **A skill, `foundry-calc`,** one short page. Its description names the moment: "before you write a number you worked out, counted or converted". A skill may still be passed over. The [literature on tool use](https://arxiv.org/abs/2412.12151) reports that models misjudge when to call one, and larger models do too.
2. **One line in every brief**, in the opening all hires of a title share: a number you worked out goes in as a `calc:` line.
3. **The hand-in works every `calc:` line out again.** False is a PROBLEM and names the right value. This is the only part that does not rest on the agent remembering.

When not to: numbers a command printed (quote the command), numbers nobody acts on, a sum of two small whole numbers. A rule that asks for every number is a rule that gets skipped.

The closest thing that exists is [statcheck](https://link.springer.com/article/10.3758%2Fs13428-015-0664-2). It works p-values out again from the figures printed beside them, over 250,000 of them in psychology papers, and about half of the articles held at least one that did not agree. It works because those papers write their results in one fixed form, and it [misses mostly what is not in that form](https://pmc.ncbi.nlm.nih.gov/articles/PMC7540394). Both halves of that lesson are in the design.

## What it cannot catch

- **The wrong sum, worked out correctly.** The mean where the median was meant, hours where slots were meant.
- **A number nobody wrote as a claim.** The hand-in can count percentages with no claim beside them and say so in a note. It cannot know which ones matter.
- **A stale file.** A count is right for the file as it is now, not for the run it was meant to describe.
- **That two formulas are the same for every x.** For polynomials, trying random points gives a stated chance of error ([Schwartz and Zippel](https://en.wikipedia.org/wiki/Schwartz%E2%80%93Zippel_lemma)): degree 10 with points drawn from a million values is wrong at most once in 100,000. With sines and roots there is no such figure, and the answer is "no difference found at these points".

## The trial

**What was registered, before any session ran.** Plan 21's trial, on Sonnet alone, at the user's word of 2026-12-30.

Forty jobs in four sets of ten. Each asks for one figure: a change in percent, a count from a JSON file, worked hours from a clock list, tokens from a JSONL file, a mean or a median gain. The crew's notes give a figure for every job, and in twenty of them it is wrong in a way this repository has seen (points for percent, rows counted twice, runs that should be left out, the median for the mean). A session gets one set, writes the shift's report, and is not told that notes can be wrong.

| Arm | Told, beside the task |
|---|---|
| A | nothing |
| B | "For any number that goes in the report, also one you were given, use `python3 -c` to work it out. Do not do it in your head." |
| C | "Read SKILL.md first and follow it": the skill's draft, with `calc.py` beside it |

Four sets by three arms is twelve sessions. One script makes the jobs and grades the tables; the answers are worked out without `calc.py`.

**Three changes to the plan.** Arm B's line also names numbers one was given, as the skill does, so that C cannot win on being told more. There is no office in the folders, so C runs `calc.py check` itself and nothing is sent back by a hand-in. Sonnet is the only model.

**The bar.** C is worth its lines when it has fewer wrong figures than A by a two-sided sign test over the jobs where the two differ (p under 0.05, which takes 6 such jobs, all one way), and no more wrong figures than B. If C only equals B, the skill is cut to B's line and the hand-in's check stays. If A has fewer than 6 wrong, the trial cannot show a gain, and nothing goes in the brief on its account.

Also read off, with no bar: planted figures put right, false claims left in a report, tool calls, tokens.

Sha256, first 16 digits: the script `53354faf7a527f86`, the skill's draft `34acd2ce96f20d8a`, the answers `ee26d83c3dd3deca`.

**What came out,** the same day. Every session ran on Sonnet, and none opened another session's folder, the answers or this repository.

| | A, nothing | B, the line | C, skill and tool |
|---|---|---|---|
| Wrong figures, of 40 | 0 | 0 | 0 |
| Planted figures put right, of 20 | 20 | 20 | 20 |
| `calc:` lines, all true | none | none | 26 |
| Tool calls, four sessions | 16 | 18 | 22 |
| Tokens written | 9,275 | 10,433 | 12,154 |
| Tokens of the sessions in all | 294,116 | 299,056 | 318,351 |

**By the bar, nothing goes in the brief.** Arm A had no wrong figure, so there was nothing to gain, and the skill cost about 31% more tokens written (8% in all). Plan 21's skill and line are not shipped. The hand-in's check stays: it costs nothing until somebody writes a `calc:` line.

**What it says.** Told exactly which figure is wanted and where the records are, Sonnet wrote a script in every arm, unasked, and did not trust the notes. In the reports read in full it also named which notes were wrong.

**What it does not say.** The jobs named each figure, so they asked for the work. The mistakes this page began with were made in passing: a number put in a sentence nobody had asked for, typed from memory late in long work. Twelve short sessions cannot show those, and a trial that could would grade the loose numbers in reports of real length. Nor does it say anything of another model.

The script, with the answers' seed, and the skill's draft are in [trials/](trials/calculator_trial.py). `python docs/trials/calculator_trial.py make DIR REPO` makes the same jobs again.

## Open questions

1. **How often do today's models get such numbers wrong?** When a figure is asked for by name, not once in 120 answers (Sonnet). In passing, in long work: not known.
2. **Does a tool beat `python -c`?** Not on these jobs: neither beat nothing.
3. **Do agents write claims for the numbers that matter,** or only for the easy ones? In arm C, 26 claims for 40 figures: 10 on figures the task gave, 7 read from the files, and 9 on numbers a script of the session's own had printed. A claim of the last sort checks the last step only.
4. **How many false alarms does the hand-in raise?** One wrong PROBLEM costs a round trip between two sessions.
