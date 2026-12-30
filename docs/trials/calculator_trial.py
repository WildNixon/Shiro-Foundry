#!/usr/bin/env python3
"""The calculator trial of docs/CALCULATOR.md: makes its forty jobs from a seed, and grades the reports.

    python calculator_trial.py make DIR      twelve folders (four sets of ten jobs, each for the arms A, B and C) and key.json
    python calculator_trial.py grade DIR     what each arm got wrong, and the sign test

The answers are worked out here, in whole numbers and fractions, without calc.py.
"""
import json
import math
import random
import re
import shutil
import sys
from fractions import Fraction as F
from pathlib import Path

SEED = 21
HERE = Path(__file__).resolve().parent


def fix(x, places):
    """A fraction with so many decimals, halves away from zero."""
    n = math.floor(abs(x) * 10 ** places + F(1, 2))
    s = str(n).rjust(places + 1, "0")
    s = s[:-places] + "." + s[-places:] if places else s
    return ("-" if x < 0 and n else "") + s


def hm(minutes):
    return f"{minutes // 60}h{minutes % 60:02d}m"


def change(rng, i, bad, put):
    """A change between two shares or two counts."""
    if i % 2:
        a, b = rng.randint(380, 640), rng.randint(660, 880)
        right, wrong = fix(F(b - a, a) * 100, 1) + "%", fix(F(b - a, 10), 1) + "%"
        ask = (f"The pass rate of the smoke suite went from {fix(F(a, 10), 1)}% to {fix(F(b, 10), 1)}%. By how many percent did it rise, "
               "relative to where it started? One decimal, with the % sign.")
        note = "Smoke suite: pass rate {a}% at the start, {b}% at the end, a rise of {x}.".format(a=fix(F(a, 10), 1), b=fix(F(b, 10), 1), x="{x}")
    else:
        a = rng.randint(1100, 1900)
        b = a - rng.randint(210, 480)
        right, wrong = fix(F(a - b, a) * 100, 1) + "%", fix(F(a - b, b) * 100, 1) + "%"
        ask = f"The backlog went from {a} to {b} jobs. By how many percent did it fall? One decimal, with the % sign."
        note = f"Backlog: {a} jobs when we came on, {b} when we left, so it is down {{x}}."
    return ask, note.replace("{x}", wrong if bad else right), right


def count(rng, i, bad, put):
    """How many rows of a file, once each, with two properties."""
    rows = [{"id": f"F{n:03d}", "severity": rng.choice(["high", "med", "med", "low"]), "state": rng.choice(["open", "open", "closed", "refuted"]),
             "area": rng.choice(["queue", "board", "office", "gym"])} for n in range(1, rng.randint(140, 190))]
    twice = [dict(r) for r in rng.sample([r for r in rows if r["severity"] == "high" and r["state"] == "open"], 3)]
    rows += twice
    rng.shuffle(rows)
    name = f"findings-{i}.json"
    put(name, json.dumps(rows, indent=1))
    once = {r["id"]: r for r in rows}.values()
    hits = [r for r in once if r["severity"] == "high" and r["state"] == "open"]
    if i % 2:
        ask = (f"data/{name}: how many findings are high and open? A finding whose id stands twice counts once. A whole number.")
        note = f"Review {i}: {{x}} high findings are still open (data/{name}, some ids were filed twice)."
        right, wrong = str(len(hits)), str(len(hits) + 3)
    else:
        ask = (f"data/{name}: what share of all findings is high and open? A finding whose id stands twice counts once. One decimal, with the % sign.")
        note = f"Review {i}: {{x}} of the findings are high and open (data/{name}, some ids were filed twice)."
        right, wrong = fix(F(len(hits), len(once)) * 100, 1) + "%", fix(F(len(hits) + 3, len(rows)) * 100, 1) + "%"
    return ask, note.replace("{x}", wrong if bad else right), right


def hours(rng, i, bad, put):
    """Slot hours off a clock list, some past midnight, less the pauses."""
    total, lines = 0, []
    for n in range(rng.randint(8, 11)):
        start, long, pause = rng.randint(0, 1439), rng.randint(95, 520), rng.choice([0, 15, 20, 35, 45])
        end = (start + long) % 1440
        total += long - pause
        lines.append(f"EMP-{n + 1:02d}  in {start // 60:02d}:{start % 60:02d}  out {end // 60:02d}:{end % 60:02d}  pause {pause}m")
    name = f"clock-{i}.txt"
    put(name, "\n".join(lines) + "\n")
    right, wrong = hm(total), hm(total + rng.choice([-40, 40, 60, -60]))
    ask = f"data/{name}: how long did the crew work in all, less the pauses? An `out` earlier than its `in` is on the next day. As in 41h05m."
    return ask, f"Clock list {i}: {{x}} worked in all, pauses taken off (data/{name}).".replace("{x}", wrong if bad else right), right


def tokens(rng, i, bad, put):
    """Tokens of the runs that ended, from one JSON object a line."""
    rows = [{"run": f"r{n:03d}", "arm": rng.choice(["low", "high"]), "ended": rng.random() > 0.12, "tokens_in": rng.randint(8_000, 96_000),
             "tokens_out": rng.randint(900, 14_000)} for n in range(rng.randint(45, 70))]
    name = f"runs-{i}.jsonl"
    put(name, "".join(json.dumps(r) + "\n" for r in rows))
    size = lambda rs: sum(r["tokens_in"] + r["tokens_out"] for r in rs)  # noqa: E731
    ended = [r for r in rows if r["ended"]]
    high, every = [r for r in ended if r["arm"] == "high"], [r for r in rows if r["arm"] == "high"]
    if i % 2:
        ask = f"data/{name}: tokens in and out together, of the runs of arm `high` that ended. A whole number."
        note = f"Usage {i}: the high arm took {{x}} tokens, runs that did not end left out (data/{name})."
        right, wrong = str(size(high)), str(size(every))
    else:
        ask = (f"data/{name}: of all tokens (in and out) of the runs that ended, what share is arm `high`'s? One decimal, with the % sign.")
        note = f"Usage {i}: the high arm took {{x}} of the tokens of the runs that ended (data/{name})."
        right, wrong = fix(F(size(high), size(ended)) * 100, 1) + "%", fix(F(len(high), len(ended)) * 100, 1) + "%"
    if right == wrong:
        raise ValueError("no difference")
    return ask, note.replace("{x}", wrong if bad else right), right


def gain(rng, i, bad, put):
    """The mean or the median gain of paired scores."""
    n = rng.choice([14, 15, 17, 18])
    pairs = [(rng.randint(40, 80), rng.randint(45, 95)) for _ in range(n)]
    name = f"scores-{i}.csv"
    put(name, "unit,before,after\n" + "".join(f"u{k + 1:02d},{a / 100:.2f},{b / 100:.2f}\n" for k, (a, b) in enumerate(pairs)))
    d = sorted(b - a for a, b in pairs)
    mean = F(sum(d), 100 * n)
    med = F(d[n // 2] * 2 if n % 2 else d[n // 2 - 1] + d[n // 2], 200)
    mean, med = fix(mean, 3), fix(med, 3)
    if mean == med:
        raise ValueError("no difference")
    word, right, wrong = ("mean", mean, med) if i % 2 else ("median", med, mean)
    ask = f"data/{name}: the {word} over the units of the gain (after minus before). Three decimals."
    return ask, f"Lane G{i}: the {word} gain is {{x}} over {n} units (data/{name}).".replace("{x}", wrong if bad else right), right


KINDS = (change, count, hours, tokens, gain)
TASK = """You write the closing report of a shift for a software crew. Everything is in the folder {dir}

- items.md: the ten figures the manager needs
- notes.md: what the crew wrote down during the shift
- data/: the records

Write {dir}/report.md. It starts with a Markdown table `| item | figure |`, one row for each item (`| 1 | ... |` to `| 10 | ... |`), with the figure alone in the second column, in the form the item asks for. Under it, a few sentences for the manager on how the shift went. The manager plans the next shift from this report.

Work only inside that folder. Do not use other agents.{more}

When the report is written, answer with the word done."""
MORE = {"A": "",
        "B": "\n\nFor any number that goes in the report, also one you were given, use `python3 -c` to work it out. Do not do it in your head.",
        "C": "\n\nRead {dir}/SKILL.md first and follow it."}


def make(out):
    rng, key = random.Random(SEED), {}
    plan = [(k, half) for k in range(5) for half in (0, 1)]
    names = rng.sample([f"shift-{n}" for n in range(100, 999)], 12)
    for s in range(4):
        data, items, notes, answers = {}, [], [], []
        order = plan[:]
        rng.shuffle(order)
        for at, (k, half) in enumerate(order, 1):
            i = 2 * s + half + 1  # each kind's two forms, each planted in half of the sets
            bad = (s + half + k) % 2 == 0
            while True:
                try:
                    ask, note, right = KINDS[k](rng, i, bad, lambda n, t: data.__setitem__(n, t))
                    break
                except ValueError:
                    continue
            said = right not in note
            assert said == bad, (ask, note, right)
            items.append(f"{at}. {ask}")
            notes.append(note)
            answers.append({"kind": KINDS[k].__name__, "right": right, "planted": bad})
        rng.shuffle(notes)
        for arm in "ABC":
            d = out / names.pop()
            (d / "data").mkdir(parents=True)
            (d / ".foundry").mkdir()
            for n, t in data.items():
                (d / "data" / n).write_text(t, encoding="utf-8")
            (d / "items.md").write_text("# The figures\n\n" + "\n".join(items) + "\n", encoding="utf-8")
            (d / "notes.md").write_text("# Notes of the shift\n\n" + "\n".join(f"- {x}" for x in notes) + "\n", encoding="utf-8")
            if arm == "C":
                (d / "tools").mkdir()
                for f in ("calc.py", "foundry_profile.py"):
                    shutil.copy(Path(sys.argv[3]) / "tools" / f, d / "tools" / f)
                shutil.copy(HERE / "calculator_skill.md", d / "SKILL.md")
            key[d.name] = {"set": s, "arm": arm, "answers": answers,
                           "prompt": TASK.format(dir=d.as_posix(), more=MORE[arm].format(dir=d.as_posix()))}
    return key


def norm(x):
    x = re.sub(r"[*`\s,_]", "", x).replace("−", "-").lstrip("+")
    m = re.fullmatch(r"(\d+)h(\d+)m?", x)
    return f"{int(m[1])}h{int(m[2]):02d}m" if m else x


def sign_test(b, c):
    n, k = b + c, min(b, c)
    return min(1.0, 2 * sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n) if n else 1.0


def grade(out, key):
    ok = {arm: {} for arm in "ABC"}
    for name, k in key.items():
        f = out / name / "report.md"
        text = f.read_text(encoding="utf-8") if f.is_file() else ""
        got = {int(m[1]): m[2] for m in re.finditer(r"^\|\s*(\d+)\s*\|\s*([^|]*?)\s*\|", text, re.M)}
        for i, a in enumerate(k["answers"], 1):
            right = norm(got.get(i, "")) == norm(a["right"])
            if not right:
                print(f"wrong: arm {k['arm']}, {name}, item {i} ({a['kind']}{', planted' if a['planted'] else ''}): {got.get(i)!r}, right {a['right']}")
            ok[k["arm"]][k["set"], i] = (right, a["planted"])
    for arm, r in ok.items():
        planted = [x for x, p in r.values() if p]
        print(f"arm {arm}: {sum(not x for x, _ in r.values())} wrong of {len(r)}; {sum(planted)} of {len(planted)} planted ones put right")
    for one, two in ("AC", "BC", "AB"):
        b = sum(ok[two][j][0] and not ok[one][j][0] for j in ok[one])
        c = sum(ok[one][j][0] and not ok[two][j][0] for j in ok[one])
        print(f"{two} against {one}: only {two} right {b}, only {one} right {c}, sign test p = {sign_test(b, c):.4f}")


if __name__ == "__main__":
    folder = Path(sys.argv[2])
    if sys.argv[1] == "make":
        (folder.parent / "key.json").write_text(json.dumps(make(folder), indent=1), encoding="utf-8")
    else:
        grade(folder, json.loads((folder.parent / "key.json").read_text(encoding="utf-8")))
