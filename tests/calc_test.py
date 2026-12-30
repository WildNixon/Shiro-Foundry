#!/usr/bin/env python3
"""calc.py: exact values, claims true, false and undecided, what it refuses, the files it may read, the command line.

    python tests/calc_test.py
"""
import json
import math
import os
import random
import subprocess
import sys
import tempfile
import time
from fractions import Fraction as F
from pathlib import Path

sys.dont_write_bytecode = True
REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))
import calc  # noqa: E402

OK, FAILS = 0, []


def check(name, cond, got=None):
    global OK
    if cond:
        OK += 1
    else:
        FAILS.append(name)
        print(f"FAIL {name}: {got!r}")


def value(text, files=None):
    return calc.one(calc.work_out(calc.split(text)[0], files))


def judge(text, files=None):
    try:
        return calc.judge(text, files)
    except calc.Bad as e:
        return "bad", str(e)


def refused(text, files=None):
    try:
        return calc.judge(text, files) if calc.split(text)[1] else calc.show(value(text, files))
    except calc.Bad as e:
        return "\n" not in str(e) and "bad" or str(e)


def values():
    for text, want in (
            ("0.1+0.2", F(3, 10)), ("1/3*3", 1), ("1e14+1-1e14", 1), ("-2**2", -4), ("2^3^2", 512), ("2**-2", F(1, 4)), ("--3", 3),
            ("-5+3", -2), ("74_000/2", 37000), ("1.5e3", 1500), (".5", F(1, 2)), ("2 × 3 ÷ 4 − 1", F(1, 2)), ("(1+2)*3", 9),
            ("200 * 5%", 10), ("1 + 5%", F(21, 20)), ("(3h20m / 1h)", F(10, 3)), ("sqrt(9/4)", F(3, 2)), ("4**0.5", 2), ("(-1)**99999999", -1),
            ("round(2.675, 2)", F(268, 100)), ("round(-2.5)", -3), ("floor(-2.5)", -3), ("ceil(2.1)", 3), ("abs(-3)", 3), ("log10(1000)", 3),
            ("log10(0.01)", -2), ("ln(1)", 0), ("exp(0)", 1), ("mean(1, 2, 4)", F(7, 3)), ("median(5, 1, 3, 2)", F(5, 2)), ("median(3,1,2)", 2),
            ("min(3, 1)", 1), ("max(3, 1)", 3), ("sum(1, 2, 0.5)", F(7, 2)), ("0**0", 1), ("0**2", 0)):
        v = value(text)
        check(f"{text} is {want}, exactly", v.exact and v.lo == want, calc.show(v))
    for text, want in (
            ("31/39", "0.794872"), ("pct(31, 39)", "79.49%"), ("change(40%, 50%)", "25%"), ("points(40%, 50%)", "10pp"), ("50% - 40%", "10pp"),
            ("40% + 10pp", "50%"), ("3h20m * 4", "13h20m"), ("90s", "1m30s"), ("2d", "48h"), ("250ms * 2", "500ms"), ("1.5h", "1h30m"),
            ("0s", "0s"), ("10m - 25m", "-15m"), ("pct(20m, 1h20m)", "25%"), ("round(pct(31, 39), 1)", "79.5%"), ("change(200, 150)", "-25%"),
            ("1h/3600000000", "0.001ms"), ("mean(1h, 2h)", "1h30m"), ("2**100", "1.26765e30"), ("1000000/3", "333333.3"), ("0", "0")):
        check(f"{text} is shown as {want}", calc.show(value(text)) == want, calc.show(value(text)))
    for text, want in (("sqrt(2)", math.sqrt(2)), ("ln(10)", math.log(10)), ("log10(2)", math.log10(2)), ("exp(1)", math.e),
                       ("2**0.3", 2 ** .3), ("pi", math.pi), ("ln(1.0000001)", math.log1p(1e-7)), ("exp(-20)", math.exp(-20))):
        v = value(text)
        check(f"{text} is held between two bounds", v.lo < v.hi and abs(float(v.lo) - want) < 1e-9 * abs(want) and v.hi - v.lo < F(1, 10 ** 40),
              (float(v.lo), want))
    for n in (2, 3, 7, 1234567891):
        v = value(f"sqrt({n})")
        check(f"the bounds of sqrt({n}) hold its root", v.lo ** 2 < n < v.hi ** 2)


def claims():
    for text in ("31/39 = 79.5%", "31/39 = 79%", "31/39 = 0.79", "31/39 = 0.795", "0.1 + 0.2 = 0.3", "0.1+0.2 == 0.3", "2/4 = 1/2",
                 "1240/7 ~ 177", "74000/120000 ~ 0.6 +- 0.05", "31/39 ~ 80% ± 1%", "31/39 > 3/4", "31/39 < 80%", "2 >= 2", "2 <= 2",
                 "3h20m*4 = 13h20m", "10000s/3 = 55m33s", "sqrt(2) = 1.414", "sqrt(2) < 1.42", "0.125 = 0.13", "0.125 = 0.12", "-1/3 = -0.33",
                 "50% - 40% = 10%", "points(40%,50%) = 10pp", "change(40%, 50%) = 25%", "31/39 = 79.5% # the share: a = b, \"x", "5 ≤ 6"):
        check(f"true: {text}", judge(text) == (True, ""), judge(text))
    for text, say in (("31/39 = 79.4%", "79.49%"), ("31/39 = 79.5", "the % sign is missing"), ("59.41% = 5941%", "a percentage already"),
                      ("change(40%, 50%) = 10%", "in percentage points it is 10pp"), ("change(40%, 50%) = 25pp", "not in percentage points"),
                      ("1240/7 = 177", "write ~"), ("7/2 = 4", "3.5"), ("1240/7 ~ 178", "177.1"), ("0.61 ~ 0.6 +- 0.005", "0.61"), ("2 > 2", "2"),
                      ("1/3 = 0.3333334", "0.333333"), ("3h20m*4 = 14h", "13h20m"), ("sqrt(2) = 1.415", "1.41421"),
                      ("0.1 + 0.2 = 0.30000000000000004", "0.3"), ("points(40%, 50%) = 10", "% sign")):
        got = judge(text)
        check(f"false: {text}", got[0] is False and say in got[1], got)
    for text in ("sqrt(2)**2 = 2", "ln(exp(1)) = 1", "sqrt(2)*sqrt(2) > 2", "exp(ln(3)) = 3", "1/(sqrt(2)**2 - 2) = 1"):
        check(f"cannot tell, and never true: {text}", judge(text)[0] is None, judge(text))


def refusals():
    start = time.monotonic()
    for text in ('__import__("os").system("id")', "9**9**9", "2**100000", "(1).real", "x + 1", "open('a')", "[1]", "lambda: 1", "1 if 1 else 2",
                 "", "1 +", "(1", "1)", "1 2", "100 + 5%", "5% - 100", "10 % 3", "10%3", "74,000", "max()", "sqrt(-1)", "ln(0)", "1/0", "1/(2-2)",
                 "1h * 1h", "1h + 1", "1h ** 2", "5 / 1h", "1h = 1", "31/39", "1 = 2 = 3", "1 != 2", "1 = 1 +- 1", "1 ~ 1/3", "100 ~ 100 +- 5%",
                 "1 ~ 1 +- -1", "1e999999999", "1e99999999999999999999", "exp(99999)", "1__0", "1_", "20m1h", "change(0, 5)", "change(-1, 5)",
                 "points(1, 2)", "pct(1h, 2)", "pct(1)", "min(1, 1h)", "round(1, 0.5)", "round(1, 1000)", 'count("a")', '"a"', "count(3)",
                 "(" * 500 + "1" + ")" * 500, "2**" * 60 + "1", "1+" * 3000 + "1", "1 = 1 \0", "é = 1", "values(1) = 1", "pi() = 3", "sum = 1"):
        got = refused(text) if text != "31/39" else judge(text)[0]
        check(f"refused in one line: {text[:40]!r}", got == "bad", got)
    check("all of them within two seconds", time.monotonic() - start < 2, time.monotonic() - start)
    worst = time.monotonic()
    refused("(" + "*".join(["3**20000"] * 200) + ")")
    refused("+".join(f"1/{10 ** 9 + i}" for i in range(150)))
    refused("/".join(["exp(9999)"] * 180))
    check("the largest work it accepts ends within five seconds", time.monotonic() - worst < 5, time.monotonic() - worst)


def other_way(rng, depth):
    """(text, exact value) of a random expression, the value kept as a pair of whole numbers and never by calc.py."""
    if depth == 0 or rng.random() < 0.25:
        n, d = rng.randint(0, 999), rng.choice((0, 0, 1, 2))
        s = str(n).rjust(d + 1, "0")
        return (s[:-d] + "." + s[-d:] if d else s), (n, 10 ** d)
    (a, (p, q)), (b, (r, s)) = other_way(rng, depth - 1), other_way(rng, depth - 1)
    op = rng.choice("+-*/")
    if op == "/" and r == 0:
        op = "+"
    v = {"+": (p * s + r * q, q * s), "-": (p * s - r * q, q * s), "*": (p * r, q * s), "/": (p * s, q * r)}[op]
    return f"({a} {op} {b})", (v if v[1] > 0 else (-v[0], -v[1]))


def at_random():
    rng, wrong, unsaid = random.Random(18), [], []
    for _ in range(10_000):
        text, (p, q) = other_way(rng, 3)
        v = value(text)
        if not (v.exact and v.lo.numerator * q == p * v.lo.denominator):
            wrong.append(text)
        if judge(f"{text} = {calc.show(v)}")[0] is not True:
            unsaid.append((text, calc.show(v)))
    check("10,000 random expressions agree with whole numbers worked out beside them", not wrong, wrong[:3])
    check("and each value as it is printed is a true claim", not unsaid, unsaid[:3])
    unsaid = []
    for _ in range(3000):
        x = F(rng.randint(1, 10 ** rng.randint(1, 20)), rng.randint(1, 10 ** rng.randint(1, 20))) * rng.choice((1, -1))
        for kind in calc.KINDS:
            shown = calc.show(calc.V(x, kind=kind))
            exact = judge(f"{x.numerator}/{x.denominator} * {dict(num='1', pct='1', pp='1', time='1s')[kind]} = {shown}")
            if exact[0] is not True:
                unsaid.append((x, kind, shown, exact))
    check("so is any fraction shown as a number, a percentage, points or a time", not unsaid, unsaid[:3])


def files(base):
    root, out = base / "proj", base / "secret.json"
    (root / "out").mkdir(parents=True)
    rows = [{"severity": "high", "n": 0.1, "ok": True, "u": {"eu": 5}}, {"severity": "low", "n": 0.2, "ok": False, "u": {"eu": 7}},
            {"severity": "high", "n": 1, "ok": True, "u": {"eu": 9}}]
    dump = lambda p, x: p.write_text(json.dumps(x), encoding="utf-8")  # noqa: E731
    dump(root / "out" / "x.json", rows)
    dump(root / "deep.json", {"meta": {"runs": rows}, "n": 1})
    dump(out, rows)
    (root / "x.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n\n", encoding="utf-8")
    (root / "bad.json").write_text('[{"severity": "high"', encoding="utf-8")
    (root / "nan.json").write_text("[NaN]", encoding="utf-8")
    (root / "bomb.json").write_text("[1e999999999]", encoding="utf-8")
    (root / "nest.json").write_text("[" * 100_000, encoding="utf-8")
    (root / "bytes.txt").write_bytes(b"\xff\xfe\x00")
    (root / "t.txt").write_text("a\nb\nc", encoding="utf-8")
    dump(root / "empty.json", [])
    f = calc.Files(root)
    for text in ('count("out/x.json") = 3', 'count("out/x.json", severity="high") = 2', "count('out/x.json', severity=high) = 2",
                 'count("out/x.json", severity="high", ok=true) = 2', 'count("out/x.json", n=0.1) = 1', 'count("out/x.json", n=1) = 1',
                 'count("out\\x.json", u.eu=7) = 1', 'total("out/x.json", "n") = 1.3', 'total("out/x.json", "u.eu", severity="high") = 14',
                 'median(values("out/x.json", "u.eu")) = 7', 'mean(values("x.jsonl", "u.eu")) = 7', 'count("deep.json#meta.runs") = 3',
                 'lines("t.txt") = 3', 'count("empty.json") = 0', 'count("empty.json", a=1) = 0', 'total("empty.json", "n") = 0',
                 'pct(count("out/x.json", severity="high"), count("out/x.json")) = 66.7%', 'count("out/x.json", severity="none") = 0'):
        check(f"true: {text}", judge(text, f) == (True, ""), judge(text, f))
    check("a wrong count names the right one", judge('count("out/x.json", severity="high") = 3', f) == (False, "it is 2"),
          judge('count("out/x.json", severity="high") = 3', f))
    check("true is not 1 in a file", judge('count("out/x.json", ok=1) = 0', f) == (True, ""), judge('count("out/x.json", ok=1) = 0', f))
    for text, say in (('count("../secret.json") = 3', "outside"), (f'count("{out.as_posix()}") = 3', "from the checkout's top"),
                      ('count("no.json") = 0', "no such file"), ('count("out") = 0', "no such file"), ('count("bad.json") = 1', "neither JSON"),
                      ('count("nan.json") = 1', "neither JSON"), ('count("bomb.json") = 1', "neither JSON"), ('count("nest.json") = 1', ""),
                      ('lines("bytes.txt") = 1', "cannot be read"), ('count("deep.json") = 3', "not a list"), ('count("deep.json#no") = 3', "has no"),
                      ('count("deep.json#meta") = 3', "deep.json#meta.runs"), ('count("out/x.json", severty="high") = 0', "no row of"),
                      ('total("out/x.json", "severity") = 3', "no number"), ('total("out/x.json", "ok") = 2', "no number"),
                      ('values("out/x.json", "n") = 3', "goes in"), ('count("out/x.json", "n") = 3', "the file, then"),
                      ('mean(values("empty.json", "n")) = 0', "no numbers"), ('count("a\0b") = 1', "")):
        got = judge(text, calc.Files(root))
        check(f"refused: {text[:50]!r}", got[0] == "bad" and say in got[1], got)
    try:
        (root / "link.json").symlink_to(out)
    except OSError:
        pass  # Windows without the right to make links
    else:
        got = judge('count("link.json") = 3', calc.Files(root))
        check("a link that leads outside is refused", got[0] == "bad" and "outside" in got[1], got)
    return root


REPORT = """# Report
calc: 31/39 = 79.5%
- calc: 1+1 = 3
2. **calc:** 2+2 = 4
`calc: 2+2 = 5`
> calc: 1 = 2
CALC: 3 = 3  # a note
```
calc: 1/3 = 0.34
```
The share (calc: 1 = 2) is here.
A line that says `calc:` lines are read, and one on calculation: 1 = 2.
  * [x] calc: count("out/x.json") = 3
calc: 5
calc: sqrt(2)**2 = 2
"""


def reports(root):
    got, named = calc.check(REPORT, root)
    want = [(2, "true"), (3, "false"), (4, "true"), (5, "false"), (7, "true"), (9, "false"), (11, "unreadable"), (13, "true"),
            (14, "unreadable"), (15, "unsure")]
    check("the claims of a report, line by line", [(n, w) for n, _, w, _ in got] == want, [(n, w, c) for n, c, w, _ in got])
    check("and the files they name", named == ["out/x.json"], named)
    many = calc.check("calc: 1 = 1\n" * 600, root)[0]
    check("more claims than it reads are said", len(many) == 501 and many[-1][2] == "unreadable", many[-1])


def command_line(root):
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONIOENCODING": "utf-8"}
    env.pop("FOUNDRY_ROOT", None)

    def run(*args):
        r = subprocess.run([sys.executable, str(REPO / "tools" / "calc.py"), *args], cwd=str(root), env=env, capture_output=True, text=True,
                           encoding="utf-8", timeout=60)
        return r.returncode, r.stdout, r.stderr
    (root / ".git").mkdir()
    put = lambda name, text: (root / name).write_text(text, encoding="utf-8")  # noqa: E731
    put("r.md", REPORT)
    put("good.md", "calc: 1 = 1\n")
    put("none.md", "nothing\n")
    put("unsure.md", "calc: 1 = 1\ncalc: sqrt(2)**2 = 2\n")
    put("unread.md", "calc: 1 +\n")
    put("e.txt", "pct(31, 39) = 79.5%\n")
    for args, code, say in (
            (["31/39"], 0, "calc: 31/39 = 0.794872\n  exactly 31/39\n"), (["-5+3"], 0, "calc: -5+3 = -2\n"), (["1", "+", "1"], 0, "calc: 1 + 1 = 2\n"),
            (["change(40%, 50%)"], 0, "in percentage points: 10pp"), (["1+1 # two"], 0, "calc: 1+1 = 2\n"),
            (['count("deep.json#meta.runs")'], 0, 'calc: count("deep.json#meta.runs") = 3\n'),
            (["calc: 31/39 = 79.5%"], 0, "true\n"), (["31/39 = 79.4%"], 1, "false: it is 79.49%\n"), (["sqrt(2)**2 = 2"], 4, "cannot tell"),
            (["-f", "e.txt"], 0, "true\n"), (["check", "good.md"], 0, "1 claim(s): 1 true"), (["check", "none.md"], 0, "0 claim(s)"),
            (["check", "r.md", "good.md"], 1, "FALSE r.md:3: 1+1 = 3: it is 2"), (["check", "unsure.md"], 4, "UNSURE"),
            (["check", "unread.md", "unsure.md"], 2, "UNREADABLE"), (["--help"], 0, "A claim is a line of its own")):
        got = run(*args)
        check(f"calc.py {' '.join(args)[:40]}", got[0] == code and say in got[1] and not got[2], got)
    for args in (["1/0"], ["x"], ["-f", "no.txt"], ["check"], ["check", "no.md"], ["--root", "no", "1"], ["-f"], ["1\n2"], ["-x"]):
        got = run(*args)
        check(f"calc.py {args}: exit 2 and one line", got[0] == 2 and not got[1] and got[2].count("\n") == 1, got)
    check("--root names another checkout", run("--root", str(root.parent), 'count("secret.json")')[1] == 'calc: count("secret.json") = 3\n')


def main():
    values()
    claims()
    refusals()
    at_random()
    with tempfile.TemporaryDirectory(prefix="calc-") as tmp:
        root = files(Path(tmp).resolve())
        reports(root)
        command_line(root)
    print(f"calc_test: {OK} ok, {len(FAILS)} failed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
