---
name: foundry-calc
description: Work out or check a number before you write it down. Use it when a report, a hand-in or a message will hold a number you counted, added up, converted or compared, or one that somebody gave you and others will act on.
---

# Numbers

Do not work out a number in your head, and do not pass on one you were given without working it out again. Use the tool. It is exact, it reads files, and it prints a line you can paste:

```
python3 tools/calc.py "31/39"                                   calc: 31/39 = 0.794872
python3 tools/calc.py "pct(31, 39)"                             31 as a percentage of 39
python3 tools/calc.py "change(40%, 50%)"                        25%, and 10 percentage points
python3 tools/calc.py "3h20m + 1h55m - 15m"                     5h
python3 tools/calc.py 'count("out/x.json", severity="high")'    rows of a JSON file (also one object a line)
python3 tools/calc.py 'total("out/x.jsonl", "tokens", arm="a")' one key added up; mean(values(...)), median(values(...))
```

`python3 tools/calc.py --help` has the rest. What it cannot do (rows that stand twice, a CSV) you do with a short Python script, never by eye.

**Leave the claim in the report.** For each number that somebody will act on, one line, so that the hand-in can work it out again:

```
calc: 31/39 = 79.5%
calc: count("out/x.json", severity="high") = 5
calc: 1240/7 ~ 177
```

A plain whole number must be exact; `~` rounds it. Words go after a `#`.

**Before you hand in:** `python3 tools/calc.py check <report>`. A false line gives the right value. Correct the number everywhere it stands, not only in the claim.

**Not needed** for a number a command just printed, for one nobody acts on, or for a sum you can see at a glance.

**The tool cannot tell** that you chose the right sum: the mean where the median was asked, rows that should have been left out. Read what is asked again before you trust a true claim.
