#!/usr/bin/env python3
"""A measurement on its bar: no verdict word may rest on how 0.8 - 0.7 rounds, and power_n is exact.

    python tests/gym_kit_bar_test.py
"""
import math
import sys
from fractions import Fraction as F
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "profile" / "gym"))
import gym_kit as kit  # noqa: E402

OK, FAILS = 0, []


def check(name, cond, got=None):
    global OK
    if cond:
        OK += 1
    else:
        FAILS.append(name)
        print(f"FAIL {name}: {got!r}")


def words(a, b, direction="up"):
    """The word for 30 units that each go from a to b, with a bar of 0.1."""
    ci = kit.paired_bootstrap([(i, a, b) for i in range(30)], B=200)
    return kit.decide(30, 30, lo=ci["lo"], hi=ci["hi"], bar=0.1, direction=direction)


def main():
    for d in ("up", "down"):
        for a, b in ((0.6, 0.7), (0.7, 0.8), (0.0, 0.1), (0.2, 0.3)):
            w = words(a, b, d)
            check(f"every unit from {a} to {b}, bar 0.1, {d}: a tie", w[0] == "MARGINAL" and "touches the bar" in w[1], w)
    check("a gain a little over the bar still passes", words(0.7, 0.8001)[0] == "PASS", words(0.7, 0.8001))
    check("a gain a little under it still fails", words(0.7, 0.7999)[0] == "FAIL", words(0.7, 0.7999))
    check("the other direction too", (words(0.7, 0.7999, "down")[0], words(0.7, 0.8001, "down")[0]) == ("PASS", "FAIL"))
    # a wide interval that only starts on the bar
    check("one end on the bar, the rest over it: a tie", kit.decide(30, 30, lo=0.8 - 0.7, hi=0.5, bar=0.1)[0] == "MARGINAL")
    check("one end on the bar, the rest under it: a tie", kit.decide(30, 30, lo=-0.5, hi=0.7 - 0.6, bar=0.1)[0] == "MARGINAL")
    check("a bar of 0", [kit.decide(30, 30, lo=x, hi=1, bar=0.0)[0] for x in (0.3 - 0.1 - 0.2, 0.0, 1e-6, -1e-6)]
          == ["MARGINAL", "MARGINAL", "PASS", "MARGINAL"])
    check("an interval across the bar says straddles", "straddles" in kit.decide(30, 30, lo=0.0, hi=1.0, bar=0.1)[1])
    ties = [(x / 10, y / 10, (3 * b - x - y) / 10, b / 10) for b in range(1, 10) for x in range(11) for y in range(x, 11)
            if y <= 3 * b - x - y <= 10]
    got = {kit.decide(3, 3, lo=sum(t[:3]) / 3, hi=sum(t[:3]) / 3, bar=t[3])[0] for t in ties}
    check("the 96 means of three tenths that are their bar", len(ties) == 96 and got == {"MARGINAL"}, (len(ties), got))
    check("a value on the bar is neither under nor over it",
          (kit.frac_under([0.8 - 0.7, 0.7 - 0.6, 0.05, 0.2], 0.1), kit.frac_under([0.8 - 0.7, 0.7 - 0.6, 0.05, 0.2], 0.1, below=False))
          == (0.25, 0.25))
    wrong = [(n, h, b) for n in (10, 20, 30, 50, 100, 200) for h in range(1, 41) for b in range(1, h + 1)
             if kit.power_n(n, h / 100, b / 100) != math.ceil(n * F(h, b) ** 2)]
    check("power_n is what fractions give", not wrong, wrong[:5])
    print(f"gym_kit_bar_test: {OK} ok, {len(FAILS)} failed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
