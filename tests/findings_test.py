#!/usr/bin/env python3
"""tools/findings.py, one record for a finding and one merge: `python tests/findings_test.py`.

  - any shuffle of the same inputs gives the same bytes, and so does any grouping of them into merges of merges, on
    seeded random findings made to overlap in chains;
  - the groups are the ones a slow, plain search for connected findings gives;
  - an R is never lost to an X, the disputed ones say so, and no report is lost;
  - an empty file changes nothing; a wrong field is one PROBLEM line, never a traceback, and nothing is written.

Files are written in a temp folder only.
"""
import contextlib
import io
import json
import random
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))
import findings as fi  # noqa: E402

FAILS, OK = [], 0


def check(name, cond, got=None):
    global OK
    if cond:
        OK += 1
    else:
        FAILS.append(name)
        print(f"FAIL {name}" + (f": {str(got)[-1200:]}" if got is not None else ""))


def finding(where, mark="S", severity="med", by="EMP-01", what="w", **more):
    return {"where": where, "what": what, "severity": severity, "mark": mark, "by": by,
            **({"repro": "run it"} if mark == "R" else {}), **more}


def some(rng, n):
    """n findings on few paths and few lines, so that chains of overlaps are common."""
    out = []
    for _ in range(n):
        first = rng.randrange(1, 60)
        last = first + rng.choice((0, 0, 1, 3, 8))
        out.append(finding(f"{rng.choice(('a.py', './a.py', 'b/c.py', 'b' + chr(92) + 'c.py'))}:{first}" + (f"-{last}" if last > first or rng.random() < .3 else ""),
                           rng.choice("RSX"), rng.choice(("high", "med", "low")), f"EMP-0{rng.randrange(1, 5)}", rng.choice(("one", "two", "drei \u00fc"))))
    return out


def plain_groups(rows):
    """The connected groups by the definition: same path and a shared line, carried on. As sets of report texts."""
    left, groups = list(rows), []
    while left:
        group = [left.pop()]
        grew = True
        while grew:
            grew = False
            for r in list(left):
                p, a, b = fi._place(r["where"])
                if any(q == p and a <= d and c <= b for q, c, d in (fi._place(g["where"]) for g in group)):
                    group.append(r)
                    left.remove(r)
                    grew = True
        groups.append(frozenset(json.dumps(g, sort_keys=True) for g in group))
    return set(groups)


def main():
    with tempfile.TemporaryDirectory(prefix="foundry-findings-") as td:
        base = Path(td).resolve()

        def put(name, rows, lines=False):
            f = base / name
            text = "".join(json.dumps(r) + "\n" for r in rows) if lines else json.dumps(rows)
            f.write_text(text, encoding="utf-8", newline="\n")
            return f

        def run(*args):
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                try:
                    code = fi.main(["findings.py", *(str(a) for a in args)])
                except SystemExit as e:
                    code = e.code
            return code, out.getvalue(), err.getvalue()

        def merged(name, *files):
            code, out, err = run("merge", *files, "--out", base / name)
            check(f"merge to {name}", code == 0, (code, out, err))
            return (base / name).read_bytes()

        # --- order and grouping, on seeded random findings ---
        rng = random.Random(14)
        off = {"shuffle": 0, "grouping": 0, "twice": 0, "groups": 0, "lost": 0, "loads": 0}
        chains = disputed = 0
        for case in range(300):
            raw = some(rng, rng.randrange(0, 25))
            f = put("case.json", raw, lines=bool(case % 2))
            rows, bad = fi.load_findings(f)
            off["loads"] += bool(bad) or len(rows) != len(raw)
            all_at_once = fi.dump(fi.merge(rows))
            chains += any(len(r.get("from", [])) > 2 for r in fi.merge(rows))
            disputed += any(r.get("disputed") for r in fi.merge(rows))
            mixed = rng.sample(rows, len(rows))
            off["shuffle"] += fi.dump(fi.merge(mixed)) != all_at_once
            # any way of merging in parts: pick two piles, merge them, put the result back, until one is left
            piles = [[r] for r in mixed] or [[]]
            while len(piles) > 1:
                x, y = piles.pop(rng.randrange(len(piles))), piles.pop(rng.randrange(len(piles)))
                piles.append(fi.merge(x + y))
            off["grouping"] += fi.dump(fi.merge(piles[0])) != all_at_once
            off["twice"] += fi.dump(fi.merge(rows + mixed + fi.merge(rows))) != all_at_once
            made = fi.merge(rows)
            off["groups"] += {frozenset(json.dumps(r, sort_keys=True) for r in m.get("from", [m])) for m in made} != plain_groups(rows)
            off["lost"] += {json.dumps(r, sort_keys=True) for m in made for r in m.get("from", [m])} != {json.dumps(r, sort_keys=True) for r in rows}
        check("300 random inputs: every one loads", off["loads"] == 0, off)
        check("... a shuffle gives the same bytes", off["shuffle"] == 0, off)
        check("... merging in parts, in any grouping, gives what merging at once gives", off["grouping"] == 0, off)
        check("... a file given twice, or merged already, changes nothing", off["twice"] == 0, off)
        check("... the groups are the connected ones", off["groups"] == 0, off)
        check("... no report is lost", off["lost"] == 0, off)
        check("... and the inputs did hold chains and disputes", chains > 100 and disputed > 100, (chains, disputed))

        # --- the same through files ---
        raw = some(random.Random(5), 24)
        a, b, whole = put("a.json", raw[:12]), put("b.json", raw[12:], lines=True), put("whole.json", raw)
        once = merged("once.json", whole)
        check("two halves, either way round, give the same file", merged("ab.json", a, b) == once == merged("ba.json", b, a))
        merged("ma.json", a)
        merged("mb.json", b)
        check("two halves merged first and then together give the same file", merged("m.json", base / "mb.json", base / "ma.json") == once)
        for name, body in (("empty.json", ""), ("blank.json", " \n\n"), ("list.json", "[]"), ("bom.json", "\ufeff[]")):
            (base / name).write_text(body, encoding="utf-8")
            check(f"{name} changes nothing", merged("with.json", base / name, a, b) == once)
        check("nothing but empty files is an empty list", merged("none.json", base / "empty.json") == b"[]\n")
        code, out, _ = run("merge", a, b)
        check("without --out the list is printed", code == 0 and out.encode("utf-8") == once)

        # --- what a merged finding says ---
        def one(*rows):
            got = []
            for r in rows:
                row, bad = fi._row(r)
                check("the example reads", not bad, bad)
                got.append(row)
            return fi.merge(got)

        m = one(finding("a.py:1-5", by="EMP-01"), finding("a.py:5-9", by="EMP-02"), finding("a.py:9-12", by="EMP-03"))
        check("A over B and B over C is one finding, from the first line to the last",
              len(m) == 1 and m[0]["where"] == "a.py:1-12" and m[0]["by"] == ["EMP-01", "EMP-02", "EMP-03"], m)
        m = one(finding("a.py:1-5"), finding("a.py:6-9"), finding("b.py:1-5"))
        check("lines side by side, or on another path, are not one", len(m) == 3 and not any("from" in r for r in m), m)
        m = one(finding("a.py:3", "X", "low", what="not so"), finding("a.py:3", "R", "med", what="it breaks"), finding("a.py:3", "S", "high", what="maybe"))[0]
        check("an X never takes an R away: the R stands, disputed, with the highest severity and the R's own words",
              (m["mark"], m["severity"], m["what"], m.get("disputed"), m.get("repro")) == ("R", "high", "it breaks", True, "run it") and len(m["from"]) == 3, m)
        m = one(finding("a.py:3", "X"), finding("a.py:3", "S"))[0]
        check("an X beside an S is disputed too, not dropped", m["mark"] == "X" and m.get("disputed") is True, m)
        m = one(finding("a.py:3", "X", by="EMP-01"), finding("a.py:3", "X", by="EMP-02"))[0]
        check("two that agree it is refuted are not disputed", m["mark"] == "X" and "disputed" not in m, m)
        m = one(finding("b.py:2"), finding("a.py:10"), finding("a.py:9"))
        check("the list is sorted by path, then by line as a number", [r["where"] for r in m] == ["a.py:9", "a.py:10", "b.py:2"], m)

        # --- wrong fields ---
        good = finding("a.py:1", "R")
        wrong = [("where", 7), ("where", None), ("where", "a.py"), ("where", "a.py:0"), ("where", "a.py:9-2"), ("where", "a.py:x"),
                 ("where", "a.py:40:7"), ("where", "a.py:1-2:3"), ("where", "/home/x/wt/a.py:4"), ("where", "C:\\wt\\a.py:4"),
                 ("where", "../a.py:4"), ("where", "a.py:\u0663"), ("where", ["a.py:1"]), ("what", 3), ("what", "  "), ("what", {"a": 1}), ("what", "\ud800"),
                 ("severity", "High"), ("severity", 1), ("severity", ["high"]), ("severity", None), ("mark", "r"), ("mark", True), ("mark", {}),
                 ("by", 4), ("by", []), ("by", ["EMP-1", 2]), ("by", None), ("repro", 5), ("repro", ""), ("repro", None), ("line", 4)]
        for key, value in wrong:
            f = put("wrong.json", [good, {**good, key: value}])
            rows, bad = fi.load_findings(f)
            check(f"{key} = {value!r}: one problem that names the finding and the field, and the good one still loads",
                  len(bad) == 1 and "finding 2: " in bad[0] and key in bad[0] and "\n" not in bad[0] and len(rows) == 1, (bad, rows))
        bodies = {"not JSON": "[{", "half an object": '{"where": "a.py:1",\n "what":\n', "a number": "7", "text": '"x"', "a list in a list": "[[]]",
                  "null": "[null]", "nested too deep": "[" * 100000, "a deep field": '[{"by": ' + "[" * 900 + "]" * 900 + "}]"}
        for name, body in bodies.items():
            (base / "bad.json").write_text(body, encoding="utf-8")
            rows, bad = fi.load_findings(base / "bad.json")
            check(f"{name}: problems, no traceback", bad and not rows and (len(bad) == 1 or name == "a deep field"), (bad, rows))
        (base / "bad.json").write_bytes(json.dumps([good]).encode("utf-16"))
        check("a UTF-16 file: one problem", len(fi.load_findings(base / "bad.json")[1]) == 1)
        check("a file that is not there: one problem", len(fi.load_findings(base / "nowhere.json")[1]) == 1)
        (base / "lines.jsonl").write_text(json.dumps(good) + "\nnot json\n" + json.dumps(good) + "\n", encoding="utf-8")
        rows, bad = fi.load_findings(base / "lines.jsonl")
        check("one bad line of several is one problem with its number", len(rows) == 2 and len(bad) == 1 and "line 2" in bad[0], bad)
        doc = json.loads(once)
        i = next(i for i, r in enumerate(doc) if "from" in r)
        doc[i]["severity"] = {"high": "low", "med": "low", "low": "high"}[doc[i]["severity"]]
        rows, bad = fi.load_findings(put("edited.json", doc))
        check("a merged finding edited by hand is a problem", len(bad) == 1 and "from" in bad[0], bad)

        f = put("wrong.json", [{**good, "severity": 1}])
        (base / "kept.json").write_text("before", encoding="utf-8")
        code, out, err = run("merge", a, f, "--out", base / "kept.json")
        check("a merge with a wrong file writes nothing and exits 1, with one PROBLEM line",
              code == 1 and err.count("PROBLEM") == 1 and (base / "kept.json").read_text(encoding="utf-8") == "before", (code, out, err))
        code, out, _ = run("check", a, f)
        check("check: one PROBLEM line, exit 1", code == 1 and out.count("PROBLEM") == 1 and "13 finding" not in out and "1 problem(s)" in out, out)
        code, out, _ = run("check", a, b)
        check("check on good files: exit 0", code == 0 and "24 finding(s) in 2 file(s), 0 problem(s)" in out, out)
        code, _, err = run("merge", a, "--out", base)
        check("an --out that cannot be written: exit 2, no traceback", code == 2 and "cannot be written" in err, (code, err))

        # --- the table ---
        put("t.json", [finding("z.py:9", "R", "high", what="a | b\nc"), finding("a.py:1", "S", "low"), finding("a.py:4", "X", "high", what="no"),
                       finding("m.py:2-4", "R", "med", what="one"), finding("m.py:3", "X", "med", what="other")])
        merged("t2.json", base / "t.json")
        code, out, _ = run("table", base / "t2.json")
        check("the table: the action plans' three columns, most severe first, refuted last, each text of a merged one",
              code == 0 and out.splitlines() == ["| | Finding | Where |", "|---|---|---|", "| **R** High | a \\| b c | `z.py:9` |",
                                                 "| **R** Med, disputed | one<br>other | `m.py:2-4` |", "| **S** Low | w | `a.py:1` |",
                                                 "| **X** High | no | `a.py:4` |"], out)

        check("a cell: a | is escaped, and so is a backslash before it",
              fi._cell("a\\|b | c\\d") == "a\\\\\\|b \\| c\\d", fi._cell("a\\|b | c\\d"))

        # --- the schema as the skills give it ---
        for page in ("foundry-manager/references/brief-template.md", "foundry-employee/references/reviewer-scout.md"):
            text = (REPO / "skills" / page).read_text(encoding="utf-8")
            block = [x.split("```")[0] for x in text.split("```json\n")[1:] if '"where"' in x]
            check(f"the example in {page} reads", len(block) == 1 and not fi._row(json.loads(block[0]))[1], block)

    print(f"findings test: {OK} ok, {len(FAILS)} failed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
