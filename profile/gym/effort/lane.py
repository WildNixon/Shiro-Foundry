"""G1: the effort axis, a template. Prereg: gym/prereg/G1.json. Contract: gym/contracts/G1-artifacts.md.

The question: is the change from one effort to another worth it, for one job? The same scout job runs at two efforts
on the same units, and each run is graded on what it found. The builder's command writes arms.jsonl into the run
folder, one object per unit and arm:

    {"unit": "u01", "arm": "high", "found": ["src/a.py:40", "src/b.py:7"], "eu": 1840}

`eu` is what the unit cost in the one integer unit both arms share (micro-dollars, or tokens at a fixed rate; never
wall clock). A row that no model answered (a stored answer, code alone) says "canned": true.

This is not a live lane, and it cannot say PASS as it stands: KEY below is empty and the prereg registers no number,
so it says MEASURING. The grader fills both before any counted data.

    the grader      pure code. A unit's accuracy is the share, in percent, of the facts in KEY that the arm found, with
                    every wrong fact counted against it: right / (facts in the key + wrong ones). So a longer list of
                    guesses does not score higher, and an answer that dropped content scores lower.
    the pair        one unit, the `from` arm against the `to` arm: d_acc = to minus from, d_eu = to minus from.
    the label       paid     more effort, more accuracy
                    wasted   more effort, no gain
                    saved    less effort, the accuracy held
                    lost     less effort, accuracy lost
                    even     the effort did not move by more than eu_margin, so the pair says nothing about effort; or
                             the cheaper answer was canned, which never earns `saved`
                    floor    both arms found nothing: the unit is too hard to tell them apart
                    "No gain" and "held" mean within acc_margin points.
    the reward      d_acc - rate * d_eu / 1000, per unit. The headline is its mean; PASS needs the interval above 0.
                    Effort spared on a canned or a floor pair earns nothing (that part is 0); effort added still costs.
    the guard       at most max_lost percent of the units may be labelled lost.
    the window      effort's share of the reward (the size of the effort part over the size of both parts) must lie in
                    [window_low, window_high]. Outside it the lane prints eu and labels and decides nothing.
    the control     the key rotated by one unit. If that key still scores above CONTROL_MAX in either arm, the units
                    cannot tell right from wrong, and the run is VOID. So is a run in which a unit lacks an arm: a unit
                    left out is not a unit that was cheap.

Run this file with no argument for its selftest, or `labels <run folder>` for the table of a folder's pairs.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys

GYM = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if GYM not in sys.path:
    sys.path.insert(0, GYM)

import gym_kit  # noqa: E402

LANE = "G1"
TITLE = "Example: the answers are the medians, and beat the mean"
GRADER_VERSION = "g1-v1"

# The command that runs the job at both efforts, as the contract names it: a list of arguments, run in the checkout
# with GYM_RUN_DIR set to the run folder. It costs what two runs of the job cost: quote it first, and give it a cap.
# Empty: the lane's stand-in writes the rows, and a counted run on a stand-in is VOID.
COLLECT = []
COLLECT_TIMEOUT_S = 3600

# What each unit holds, by the grader's own reading: {"u01": ["src/a.py:40", "src/b.py:7"], ...}. The job never sees it.
KEY = {}

ARTIFACT = "arms.jsonl"
LABELS = ("paid", "wasted", "saved", "lost", "even", "floor")
CONTROL_MAX = 20.0   # a key rotated by one unit may score at most this, in percent, in either arm
NUMBERS = ("rate", "acc_margin", "eu_margin", "max_lost", "window_low", "window_high")


class LaneRefused(Exception):
    gym_refused = True


def _number(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def prereg():
    """The registered terms: {"from", "to", "min_n", and each of NUMBERS}, None for what is not registered."""
    path = os.path.join(GYM, "prereg", LANE + ".json")
    try:
        with open(path, encoding="utf-8") as fh:
            doc = json.load(fh)
    except (OSError, ValueError):
        doc = {}
    doc = doc if isinstance(doc, dict) else {}
    part = lambda k: doc[k] if isinstance(doc.get(k), dict) else {}  # noqa: E731
    arms, reward = part("arms"), part("reward")
    terms = {k: _number(reward.get(k)) for k in NUMBERS}
    terms["min_n"] = _number(part("min_n").get("units"))
    for side in ("from", "to"):
        name = arms.get(side)
        terms[side] = name if isinstance(name, str) and name and "<" not in name else None
    return terms


# ------------------------------------------------------------------------------------------ collect

def _stand_in(run_dir):
    with open(os.path.join(run_dir, ARTIFACT), "w", encoding="utf-8", newline="\n") as fh:
        for row in _rows([(100, 900, 100, 300)] * 12):
            fh.write(json.dumps(row) + "\n")


def collect(run_dir, root, mode):
    """Make the artifacts in run_dir. Returns the facts the runner keeps in the manifest."""
    if not COLLECT:
        _stand_in(run_dir)
        return {"stand_in": True}
    env = dict(os.environ, GYM_RUN_DIR=run_dir)
    try:
        r = subprocess.run(list(COLLECT), cwd=root, env=env, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=COLLECT_TIMEOUT_S)
    except (OSError, subprocess.SubprocessError) as e:
        return {"stand_in": False, "command": list(COLLECT), "error": "%s: %s" % (type(e).__name__, e)}
    with open(os.path.join(run_dir, "collect.log"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(r.stdout + r.stderr)
    return {"stand_in": False, "command": list(COLLECT), "exit": r.returncode}


# ------------------------------------------------------------------------------------------ grade

def accuracy(found, facts):
    """Percent: the facts found, over the facts in the key plus the wrong ones given. The one grading function."""
    found, facts = set(found), set(facts)
    return 100.0 * len(found & facts) / len(facts | found) if facts else None


def label(acc_from, eu_from, acc_to, eu_to, acc_margin=0.0, eu_margin=0.0, canned=False):
    """The one label of a pair, for the step from one arm to the other."""
    if acc_from <= 0 and acc_to <= 0:
        return "floor"
    d_acc, d_eu = acc_to - acc_from, eu_to - eu_from
    if d_eu > eu_margin:
        return "paid" if d_acc > acc_margin else "wasted"
    if d_eu < -eu_margin:
        if d_acc < -acc_margin:
            return "lost"
        return "even" if canned else "saved"
    return "even"


def selfcheck():
    problems = []
    key = ["a", "b", "c"]
    if accuracy(key, key) != 100.0 or accuracy(["x"], key) != 0.0 or accuracy([], key) != 0.0:
        problems.append("grader self-check: the true key did not score 100, or a wrong or empty answer did not score 0")
    if not accuracy(key + ["x", "y", "z"], key) < 100.0:
        problems.append("grader self-check: a padded answer scored as well as the true one")
    back = {"paid": "lost", "lost": "paid", "wasted": "saved", "saved": "wasted", "even": "even", "floor": "floor"}
    for pair in ((50, 100, 90, 200), (90, 100, 90, 200), (90, 200, 90, 100), (90, 200, 50, 100), (90, 100, 90, 100),
                 (0, 100, 0, 200)):
        if label(*pair) != back[label(*pair[2:], *pair[:2])]:
            problems.append("grader self-check: the pair %s is not labelled the other way round when the arms swap" % (pair,))
    return problems


def _good_row(row):
    return (isinstance(row, dict) and isinstance(row.get("unit"), str) and isinstance(row.get("arm"), str)
            and isinstance(row.get("found"), list) and all(isinstance(x, str) for x in row["found"])
            and isinstance(row.get("eu"), int) and not isinstance(row["eu"], bool) and row["eu"] >= 0)


def load_run(run_dir):
    try:
        with open(os.path.join(run_dir, "manifest.json"), encoding="utf-8") as fh:
            manifest = json.load(fh)
    except (OSError, ValueError):
        manifest = {}
    rows, bad, found = [], 0, True
    try:
        with open(os.path.join(run_dir, ARTIFACT), encoding="utf-8") as fh:
            for line in fh:
                if not line.strip():
                    continue
                try:
                    row = json.loads(line)
                except ValueError:
                    row = None
                if _good_row(row):
                    rows.append(row)
                else:
                    bad += 1
    except (OSError, UnicodeDecodeError):
        found = False
    return {"dir": run_dir, "manifest": manifest if isinstance(manifest, dict) else {}, "rows": rows, "bad_rows": bad,
            "found": found}


def pairs_of(rows, key, terms):
    """(one record per unit of the key, the units that lack an arm). A unit run more than once in an arm counts once,
    by the mean of its rows. A unit the key does not hold is left out: nobody graded it."""
    by = {}
    for r in rows:
        by.setdefault((r["unit"], r["arm"]), []).append(r)
    pairs, lacking = [], []
    for unit in sorted(key):
        a, b = by.get((unit, terms["from"])), by.get((unit, terms["to"]))
        if not a or not b:
            lacking.append(unit)
            continue
        mean = lambda rs, f: sum(f(r) for r in rs) / len(rs)  # noqa: E731
        acc = [mean(rs, lambda r: accuracy(r["found"], key[unit])) for rs in (a, b)]
        eu = [mean(rs, lambda r: r["eu"]) for rs in (a, b)]
        canned = any(r.get("canned") or r["eu"] == 0 for r in b)
        word = label(acc[0], eu[0], acc[1], eu[1], terms["acc_margin"] or 0, terms["eu_margin"] or 0, canned)
        d_eu = eu[1] - eu[0]
        if d_eu < 0 and (canned or word == "floor"):
            d_eu = 0  # no model answered, or nobody found anything: cheap, and no evidence for the cheaper effort
        pairs.append({"unit": unit, "acc_from": acc[0], "acc_to": acc[1], "eu_from": eu[0], "eu_to": eu[1], "label": word,
                      "effort_part": (terms["rate"] or 0) * d_eu / 1000.0})
    return pairs, lacking


def evaluate(run, terms, key=None):
    """The verdict on a run, as a pure function of the run folder, the prereg's terms and the key."""
    key = {u: f for u, f in (KEY if key is None else key).items() if f}
    m = run["manifest"]
    facts = m.get("collect") if isinstance(m.get("collect"), dict) else {}
    counted = m.get("mode") == "counted"
    void = list(selfcheck())
    if not run["found"]:
        void.append("the run folder has no readable %s" % ARTIFACT)
    if run["bad_rows"]:
        void.append("%d row(s) cannot be read (each needs unit, arm, found, and eu as a whole number)" % run["bad_rows"])
    if facts.get("error") or facts.get("exit") not in (None, 0):
        void.append("the collect command failed (%s)" % (facts.get("error") or "exit %s" % facts.get("exit")))
    if counted and facts.get("stand_in"):
        void.append("the rows are the lane's stand-in, not the job (set COLLECT from the contract)")
    if counted and m.get("tree_clean_after") is False:
        void.append("blast radius: the run changed the checkout (is the run folder git-ignored?)")

    missing = ["the key (KEY)"] if not key else []
    missing += ["arms.%s" % k for k in ("from", "to") if not terms[k]]
    missing += ["min_n.units"] if terms["min_n"] is None else []
    missing += ["reward.%s" % k for k in NUMBERS if terms[k] is None]
    pairs, lacking = ([], [])
    if key and terms["from"] and terms["to"]:
        pairs, lacking = pairs_of(run["rows"], key, terms)
        if terms["from"] == terms["to"]:
            void.append("the two arms are one (%s)" % terms["to"])
        if lacking:
            void.append("%d unit(s) of the key lack an arm: %s" % (len(lacking), ", ".join(lacking[:5])))
        units = sorted(key)
        turned = {u: key[units[(i + 1) % len(units)]] for i, u in enumerate(units)} if len(units) > 1 else {}
        for side in ("acc_from", "acc_to"):
            got = [p[side] for p in pairs_of(run["rows"], turned, terms)[0]]
            if got and sum(got) / len(got) > CONTROL_MAX:
                void.append("control: the key rotated by one unit still scores %.1f in the %s arm (at most %.1f allowed)"
                            % (sum(got) / len(got), terms[side[4:]], CONTROL_MAX))

    n = len(pairs)
    counts = {w: sum(p["label"] == w for p in pairs) for w in LABELS}
    acc_part = sum(abs(p["acc_to"] - p["acc_from"]) for p in pairs)
    eu_part = sum(abs(p["effort_part"]) for p in pairs)
    share = eu_part / (acc_part + eu_part) if acc_part + eu_part else None
    ci = gym_kit.paired_bootstrap([(p["unit"], p["effort_part"], p["acc_to"] - p["acc_from"]) for p in pairs])
    if void:
        word, why = gym_kit.decide(n, 0, void=void)
    elif missing:
        word, why = "MEASURING", "not registered yet, so nothing can be decided: " + ", ".join(missing)
    elif n >= terms["min_n"] and (share is None or not terms["window_low"] <= share <= terms["window_high"]):
        word, why = "MEASURING", ("effort's share of the reward is %s, outside the window [%g, %g]: the labels stand, and "
                                  "this lane gives no verdict on the effort axis"
                                  % ("none" if share is None else "%.2f" % share, terms["window_low"], terms["window_high"]))
    else:
        lost = 100.0 * counts["lost"] / n if n else 0.0
        guards = ["%.1f%% of the units are lost (at most %g%%)" % (lost, terms["max_lost"])] if lost > terms["max_lost"] else []
        word, why = gym_kit.decide(n, terms["min_n"], lo=ci["lo"], hi=ci["hi"], bar=0.0, guards_failed=guards)
    if facts.get("stand_in"):
        why = "(stand-in rows) " + why
    mean = lambda k: sum(p[k] for p in pairs) / n if n else None  # noqa: E731
    return {
        "lane": LANE, "grader": GRADER_VERSION, "run_id": m.get("run_id") or os.path.basename(os.path.normpath(run["dir"])),
        "verdict": word, "why": why, "n": 0 if word == "VOID" else n, "headline": ci["mean"], "bar": 0.0,
        "min_n": terms["min_n"], "arms": [terms["from"], terms["to"]], "labels": counts, "reward_ci": [ci["lo"], ci["hi"]],
        "acc": [mean("acc_from"), mean("acc_to")], "eu": [mean("eu_from"), mean("eu_to")], "effort_share": share,
        "pairs": pairs, "void": void, "stand_in": bool(facts.get("stand_in")),
    }


def grade(run_dir):
    return evaluate(load_run(run_dir), prereg())


def table(result):
    """The pairs as text: one line a unit, then the count of each label."""
    out = ["%-12s %8s %8s %10s %10s  %s" % ("unit", "acc from", "acc to", "eu from", "eu to", "label")]
    out += ["%-12s %8.1f %8.1f %10.0f %10.0f  %s" % (p["unit"], p["acc_from"], p["acc_to"], p["eu_from"], p["eu_to"], p["label"])
            for p in result["pairs"]]
    return "\n".join(out + ["labels: " + ", ".join("%s %d" % (w, result["labels"][w]) for w in LABELS)])


def honest_grade(result, run_dir):
    fmt = lambda v: "none" if v is None else "%.2f" % v  # noqa: E731
    return "\n".join([
        "# %s honest grade: %s" % (LANE, result["run_id"]),
        "",
        "1. **Verdict: %s.** %s" % (result["verdict"], result["why"]),
        "2. **Headline:** mean reward %s from %s to %s over %d units, CI [%s, %s]; accuracy %s then %s; eu %s then %s."
        % (fmt(result["headline"]), result["arms"][0], result["arms"][1], result["n"], fmt(result["reward_ci"][0]),
           fmt(result["reward_ci"][1]), fmt(result["acc"][0]), fmt(result["acc"][1]), fmt(result["eu"][0]), fmt(result["eu"][1])),
        "3. **Labels:** %s; effort's share of the reward %s."
        % (", ".join("%s %d" % (w, result["labels"][w]) for w in LABELS), fmt(result["effort_share"])),
        "4. **What did not hold:** %s" % ("; ".join(result["void"]) or "nothing voided the run."),
        "5. **Reach:** this job, at these two efforts, on these units. Another title takes its own run.",
        "6. **Evidence:** run `%s`; series `gym/series/%s.json`; prereg `gym/prereg/%s.json`." % (run_dir, LANE, LANE),
        "",
        "```",
        table(result),
        "```",
        "",
    ])


# ------------------------------------------------------------------------------------------ selftest

def _facts(unit):
    return ["%s-f%d" % (unit, i) for i in range(10)]


def _rows(spec):
    """Rows from (percent found at `high`, eu, percent found at `low`, eu) per unit, ten facts a unit."""
    rows = []
    for i, (acc_high, eu_high, acc_low, eu_low) in enumerate(spec):
        unit = "u%02d" % i
        for arm, acc, eu in (("high", acc_high, eu_high), ("low", acc_low, eu_low)):
            rows.append({"unit": unit, "arm": arm, "found": _facts(unit)[:acc // 10], "eu": eu})
    return rows


def _run(rows, mode="dev", stand_in=False, bad=0, found=True):
    return {"dir": "selftest", "found": found, "rows": rows, "bad_rows": bad,
            "manifest": {"run_id": "selftest", "mode": mode, "tree_clean_after": True, "collect": {"stand_in": stand_in}}}


def selftest():
    """Every label and every verdict word this lane can say, and each control, reached by a planted run."""
    down = {"from": "high", "to": "low", "min_n": 10, "rate": 10.0, "acc_margin": 5.0, "eu_margin": 50.0,
            "max_lost": 20.0, "window_low": 0.0, "window_high": 1.0}
    up = dict(down, **{"from": "low", "to": "high"})
    blank = dict.fromkeys(down)
    key = {"u%02d" % i: _facts("u%02d" % i) for i in range(20)}
    held, dropped = [(100, 900, 100, 300)] * 20, [(100, 900, 50, 300)] * 20
    mixed = [(100, 900, 100, 300 if i % 2 else 1500) for i in range(20)]
    same_key = {u: _facts("u00") for u in key}
    same_rows = [dict(r, found=_facts("u00")) for r in _rows(held)]
    canned = [dict(r, canned=True) if r["arm"] == "low" else r for r in _rows(held)]
    cases = [
        ("PASS", "saved", _run(_rows(held)), down, key, "less effort, the accuracy held"),
        ("FAIL", "lost", _run(_rows(dropped)), down, key, "less effort, half the content dropped: lost, never saved"),
        ("PASS", "paid", _run(_rows(dropped)), up, key, "more effort, more found"),
        ("FAIL", "wasted", _run(_rows(held)), up, key, "more effort, no gain"),
        ("MARGINAL", None, _run(_rows(mixed)), down, key, "half the units cost less and half cost more"),
        ("MEASURING", "even", _run(_rows([(100, 900, 100, 880)] * 20)), dict(down, window_high=0.5), key,
         "effort is all of the reward and the window says half: labels, no verdict"),
        ("MEASURING", "even", _run(canned), down, key, "a canned arm never earns saved, nor a PASS by its price"),
        ("MEASURING", "floor", _run(_rows([(0, 900, 0, 300)] * 20)), down, key, "neither arm found anything, one for less"),
        ("FAIL", "floor", _run(_rows([(0, 900, 0, 300)] * 20)), up, key, "neither arm found anything, one for more"),
        ("MEASURING", None, _run(_rows(held)), blank, key, "a prereg that registers nothing"),
        ("MEASURING", None, _run(_rows(held)), down, {}, "no key"),
        ("VOID", None, _run(_rows(held)[:-1]), down, key, "a unit with no row in one arm"),
        ("VOID", None, _run(same_rows), down, same_key, "every unit holds the same facts: the rotated key still scores"),
        ("VOID", None, _run(_rows(held), bad=1), down, key, "a row that cannot be read"),
        ("VOID", None, _run(_rows(held), mode="counted", stand_in=True), down, key, "a counted run on the stand-in"),
        ("VOID", None, _run([], found=False), down, key, "no artifact"),
    ]
    bad = 0
    for want, word, run, terms, facts, what in cases:
        got = evaluate(run, terms, facts)
        ok = got["verdict"] == want and (want != "VOID" or got["n"] == 0) and (word is None or got["labels"][word] == 20)
        bad += not ok
        print("  %s %s selftest: want %-9s got %-9s %s" % ("ok  " if ok else "FAIL", LANE, want, got["verdict"], what))
        if not ok:
            print("       " + got["why"] + " " + str(got["labels"]))
    for problem in selfcheck():
        bad += 1
        print("  FAIL " + problem)
    return 1 if bad else 0


if __name__ == "__main__":
    if sys.argv[1:2] == ["labels"] and len(sys.argv) == 3:
        seen = grade(sys.argv[2])
        print(table(seen))
        print("%s: %s" % (seen["verdict"], seen["why"]))
        sys.exit(0)
    sys.exit(selftest())
