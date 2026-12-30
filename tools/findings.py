#!/usr/bin/env python3
"""One record for a finding, and one merge: what parallel readers found, joined the same way whatever the order.

    findings.py merge FILE... [--out F]    every finding of the files as one list (without --out: printed)
    findings.py table FILE                 the Markdown table the action plans use, the most severe first
    findings.py check FILE...              reads the files and says what is wrong in them

A finding is one JSON object. A file holds a list of them, or one a line; an empty file holds none.

    {"where": "src/a.py:40-52", "what": "the last row is dropped", "severity": "high", "mark": "R",
     "by": "EMP-07", "repro": "python tests/a.py --rows 3"}

    where      path:line or path:line-line, the path from the checkout's top
    what       what is wrong, in words
    severity   high, med or low
    mark       R reproduced, S read only, X refuted
    by         the badge id of who found it (a list when there are several)
    repro      the command that shows it; an R must have one

The merge. Two findings are one when their paths are the same and their lines overlap (a shared line is enough). That
is carried on: when A overlaps B and B overlaps C, the three are one finding, whether or not A and C touch, and its
lines run from the first to the last. The merged finding has:
    - the highest severity and every `by`;
    - the strongest mark: R, then X, then S. An X never takes an R away. An X beside an R or an S sets
      "disputed": true, for a person to settle;
    - `what` and `repro` of its strongest report (by mark, then severity, then the text);
    - `from`: every report it was made of, unchanged. Nothing a reader wrote is lost.
Every other field is worked out from `from` alone, and a merged file that is merged again is taken apart into it. So
the result rests only on which reports went in: not on the order of the files, nor on what was merged first, and a
file given twice changes nothing. The list is sorted by path and line.

A file with a wrong field stops the merge: one PROBLEM line for each, exit 1, nothing written. A merge without it
would read as if the reader had found less.

Exit 0 done; 1 a PROBLEM in a file; 2 a command line that cannot be read, or an --out that cannot be written.
For other tools: load_findings(path) -> (rows, problems), and merge(rows) -> rows.
"""
import argparse
import json
import posixpath
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import foundry_profile as fp  # noqa: E402

SEVERITY = {"high": 0, "med": 1, "low": 2}  # strongest first
MARK = {"R": 0, "X": 1, "S": 2}
FIELDS = ("where", "what", "severity", "mark", "by", "repro")
MERGED = ("disputed", "from")  # only in a merged finding
WHERE = re.compile(r"(.+):([0-9]{1,9})(?:-([0-9]{1,9}))?")
ABSOLUTE = re.compile(r"/|[A-Za-z]:")


# --- reading ---

def _place(where):
    """(path, first line, last line) of a `where` that _row has read."""
    m = WHERE.fullmatch(where)
    return m[1], int(m[2]), int(m[3] or m[2])


def _where(path, first, last):
    return f"{path}:{first}" + (f"-{last}" if last != first else "")


def _text(v):
    """A text with something in it that a UTF-8 file can hold (JSON can spell half a character)."""
    if not isinstance(v, str) or not v.strip():
        return False
    try:
        v.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


def _report(doc):
    """(the report in its one spelling, problems) of one reader's finding: a JSON object with no `from`."""
    bad, row = [], {}
    if not isinstance(doc, dict):
        return None, [f"is {_kind(doc)}, not an object"]
    unknown = sorted(str(k) for k in doc if k not in FIELDS)
    if unknown:
        bad.append(f"unknown field {', '.join(repr(k) for k in unknown)} (the fields: {', '.join(FIELDS)})")
    where = doc.get("where")
    m = WHERE.fullmatch(where.strip().replace("\\", "/")) if _text(where) else None
    if not m or not m[1].strip():
        bad.append(f"where is {_kind(where)}: path:line or path:line-line")
    elif int(m[2]) < 1 or int(m[3] or m[2]) < int(m[2]):
        bad.append(f"where is {_kind(where)}: lines count from 1, the first before the last")
    elif WHERE.fullmatch(m[1]):  # path:line:column would read as line `column` of a file named path:line
        bad.append(f"where is {_kind(where)}: path:line or path:line-line, with no column")
    else:
        path = posixpath.normpath(m[1].strip())
        if ABSOLUTE.match(path) or path.split("/")[0] == "..":  # readers in two worktrees would never meet in one path
            bad.append(f"where is {_kind(where)}: the path from the checkout's top, not one that starts elsewhere")
        else:
            row["where"] = _where(path, int(m[2]), int(m[3] or m[2]))
    if _text(doc.get("what")):
        row["what"] = doc["what"].strip()
    else:
        bad.append(f"what is {_kind(doc.get('what'))}: say what is wrong")
    for key, known in (("severity", SEVERITY), ("mark", MARK)):
        v = doc.get(key)
        if isinstance(v, str) and v in known:
            row[key] = v
        else:
            bad.append(f"{key} is {_kind(v)}: one of {', '.join(known)}")
    by = doc.get("by")
    ids = by if isinstance(by, list) else [by]
    if ids and all(_text(x) for x in ids):
        row["by"] = sorted({x.strip() for x in ids})
    else:
        bad.append(f"by is {_kind(by)}: a badge id, or a list of them")
    if doc.get("repro") is not None and not _text(doc["repro"]):
        bad.append(f"repro is {_kind(doc['repro'])}: the command that shows it")
    elif doc.get("repro") is not None:
        row["repro"] = doc["repro"].strip()
    elif doc.get("mark") == "R":
        bad.append("mark is R and there is no repro: the command that shows it (S when it was only read)")
    return {k: row[k] for k in FIELDS if k in row}, bad


def _kind(v):
    """A wrong value as a PROBLEM line names it, on one line and short."""
    if v is None:
        return "missing"
    try:
        shown = json.dumps(v)[:60]
    except RecursionError:  # lists in lists, thousands deep
        shown = "nested too deep"
    return shown if isinstance(v, str) else f"{type(v).__name__} {shown}"


def _row(doc):
    """(the finding, problems): a report, or a merged finding, which must say what its `from` gives."""
    if not isinstance(doc, dict) or not any(k in doc for k in MERGED):
        return _report(doc)
    if not isinstance(doc.get("from"), list) or not doc["from"]:
        return None, [f"from is {_kind(doc.get('from'))}: the list of reports a merged finding was made of"]
    reports, bad = [], []
    for i, r in enumerate(doc["from"], 1):
        row, wrong = _report(r)
        reports.append(row)
        bad += [f"from {i}: {w}" for w in wrong]
    if bad:
        return None, bad
    made = merge(reports)
    if len(made) != 1 or made[0] != doc:
        return None, ["its fields are not what its `from` gives (edited by hand?): merge the readers' own files again"]
    return made[0], []


def _documents(text):
    """[(label, document or None, problem or None)] of a file's text: a JSON list, one object, or one object a line."""
    if not text.strip():
        return []
    try:
        doc = json.loads(text)
    except (ValueError, RecursionError) as e:
        whole = [("", None, f"not JSON ({type(e).__name__}: {e})")]
        if text.lstrip().startswith("["):
            return whole
    else:
        return [(f"finding {i}", d, None) for i, d in enumerate(doc, 1)] if isinstance(doc, list) else [("finding 1", doc, None)]
    out = []
    for n, line in enumerate(text.split("\n"), 1):
        if line.strip():
            try:
                out.append((f"line {n}", json.loads(line), None))
            except (ValueError, RecursionError) as e:
                out.append((f"line {n}", None, f"not JSON ({type(e).__name__}: {e})"))
    return out if any(wrong is None for _, _, wrong in out) else whole  # one broken object is one problem, not one a line


def load_findings(path):
    """(rows, problems) of a findings file, for the tools that take one. `rows` are the findings that read, each in
    its one spelling (`by` always a list); `problems` are lines a person can act on, each starting with the file's
    name. Never raises for what a file holds or for one that is not there. An empty file is ([], [])."""
    name = Path(path).as_posix()
    try:
        text = Path(path).read_text(encoding="utf-8-sig")
    except (OSError, ValueError) as e:  # a UnicodeDecodeError is a ValueError
        return [], [f"{name}: cannot be read ({type(e).__name__}: {e})"]
    rows, problems = [], []
    for label, doc, wrong in _documents(text):
        row, bad = (None, [wrong]) if wrong else _row(doc)
        problems += [f"{name}: {label + ': ' if label else ''}{b}" for b in bad]
        if not bad:
            rows.append(row)
    return rows, problems


# --- the merge ---

def _one(reports):
    """The finding a group of reports makes: worked out from the set of them, whatever their order."""
    if len(reports) == 1:
        return dict(reports[0])
    best = min(reports, key=lambda r: (MARK[r["mark"]], SEVERITY[r["severity"]], _spelled(r)))
    path = _place(reports[0]["where"])[0]
    out = {"where": _where(path, min(_place(r["where"])[1] for r in reports), max(_place(r["where"])[2] for r in reports)),
           "what": best["what"], "severity": min((r["severity"] for r in reports), key=SEVERITY.get), "mark": best["mark"],
           "by": sorted({b for r in reports for b in r["by"]})}
    if "repro" in best:
        out["repro"] = best["repro"]
    marks = {r["mark"] for r in reports}
    if "X" in marks and len(marks) > 1:
        out["disputed"] = True
    out["from"] = [dict(r) for r in reports]
    return out


def _spelled(row):
    return json.dumps(row, ensure_ascii=False, sort_keys=True)


def merge(rows):
    """The union of findings as load_findings gives them (merged ones too), sorted by path and line. Merged findings
    are taken apart first, so merging in parts and then together gives what merging at once gives."""
    reports = {_spelled(r): r for row in rows for r in row.get("from", [row])}
    order = sorted(reports, key=lambda k: (*_place(reports[k]["where"]), k))
    groups, end = [], None
    for k in order:
        path, first, last = _place(reports[k]["where"])
        # sorted by first line, so a report joins the group exactly when it starts inside what the group covers
        if groups and end[0] == path and first <= end[1]:
            groups[-1].append(reports[k])
            end = path, max(end[1], last)
        else:
            groups.append([reports[k]])
            end = path, last
    return [_one(g) for g in groups]


def dump(rows):
    """A findings file's text: the same rows give the same bytes."""
    return json.dumps(rows, ensure_ascii=False, indent=1) + "\n"


# --- the table ---

def _cell(text):
    """A text on one line of a table: a | in it, and any backslash just before the |, is escaped."""
    return re.sub(r"(\\*)\|", r"\1\1\\|", " ".join(str(text).split()))


def table(rows):
    """The Markdown table of the action plans: mark and severity, the finding, where. The most severe first, the
    refuted last; then by path and line. A merged finding shows each different text its readers wrote."""
    out = ["| | Finding | Where |", "|---|---|---|"]
    for r in sorted(rows, key=lambda r: (r["mark"] == "X", SEVERITY[r["severity"]], *_place(r["where"]), _spelled(r))):
        texts = list(dict.fromkeys([r["what"]] + [f["what"] for f in r.get("from", [])]))
        out.append(f"| **{r['mark']}** {r['severity'].capitalize()}{', disputed' if r.get('disputed') else ''} "
                   f"| {'<br>'.join(_cell(t) for t in texts)} | `{_cell(r['where'])}` |")
    return "\n".join(out) + "\n"


def main(argv):
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            s.reconfigure(encoding="utf-8", errors="replace")
    if fp.handle_version("findings.py", argv[1:]):
        return 0
    ap = argparse.ArgumentParser(prog="findings.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("merge", help="every finding of the files as one list")
    p.add_argument("files", nargs="+")
    p.add_argument("--out", help="the file to write (default: print)")
    p = sub.add_parser("table", help="the Markdown table of the action plans")
    p.add_argument("files", nargs=1, metavar="file")
    p = sub.add_parser("check", help="read the files and say what is wrong in them")
    p.add_argument("files", nargs="+")
    a = ap.parse_args(argv[1:])
    rows, problems = [], []
    for f in a.files:
        got, bad = load_findings(f)
        rows += got
        problems += bad
    for line in problems:
        print(f"PROBLEM {line}", file=sys.stdout if a.cmd == "check" else sys.stderr)
    if a.cmd == "check":
        print(f"findings check: {len(rows)} finding(s) in {len(a.files)} file(s), {len(problems)} problem(s)")
        return 1 if problems else 0
    if problems:
        print(f"findings.py {a.cmd}: nothing {'written' if a.cmd == 'merge' else 'printed'}; fix the line(s) above "
              "or ask the reader for the file again", file=sys.stderr)
        return 1
    if a.cmd == "table":
        sys.stdout.write(table(rows))
        return 0
    made = merge(rows)
    if not a.out:
        sys.stdout.write(dump(made))
        return 0
    try:
        fp.atomic_write(Path(a.out), dump(made))
    except OSError as e:
        print(f"findings.py merge: {a.out} cannot be written ({e})", file=sys.stderr)
        return 2
    disputed = sum(1 for r in made if r.get("disputed"))
    print(f"{a.out}: {len(made)} finding(s) from {len(rows)} in {len(a.files)} file(s)"
          + (f", {disputed} disputed" if disputed else ""))
    return 0


if __name__ == "__main__":
    sys.exit(fp.guarded("findings.py", main, sys.argv))
