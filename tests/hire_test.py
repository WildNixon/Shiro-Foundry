#!/usr/bin/env python3
"""What a hire refuses, warns of and writes, and what a hand-in carries: `python tests/hire_test.py`.

  - two badges whose --files can cover one file are named to each other, at the hire and at an amend; the glob test
    itself is held against office.owns() over every short path;
  - a session's brief is a start-here file whose first line names the project folder;
  - a grader's new lane that the gym's size budget has no room for is refused, but on the user's words;
  - `handin --findings`: a file that does not read is a PROBLEM, the counts are in the hand-in and the time clock, and
    the file is kept beside the hand-in;
  - the round names a large time clock at a slot boundary, while there is something to archive.

Every command is its own process on a scratch project in a temp folder. Nothing is written outside it.
"""
import datetime as dt
import itertools
import json
import os
import random
import re
import subprocess
import sys
import tempfile
from pathlib import Path

TOOLS = Path(__file__).resolve().parent.parent / "tools"
FAILS, OK = [], 0


def check(name, cond, got=None):
    global OK
    if cond:
        OK += 1
    else:
        FAILS.append(name)
        print(f"FAIL {name}" + (f": {str(got)[-2500:]}" if got is not None else ""))


def globs(off):
    """patterns_overlap against owns(), the rule handin uses."""
    for a, b, want in (("src/**", "src/a.py", True), ("src/*.py", "src/a*.py", True), ("docs", "docs/x.md", True),
                       ("src/a.py", "src/b.py", False), ("src/*.py", "src/*.md", False), ("src", "srcs/a.py", False),
                       ("src/a*.py", "src/b*.py", False), ("**/*.json", ".claude/settings.json", True),
                       ("a/**/x.py", "a/x.py", True), ("src/[ab].py", "src/[bc].py", True), ("src/[ab].py", "src/[cd].py", False),
                       ("src/[!a].py", "src/a.py", False), ("app/[id]/p.ts", "app/[id]/p.ts", True), ("a", "a?", False),
                       ("app/[id]/**", "app/[id]/p.ts", True), ("*", "x/y/z", True), ("src/*_test.py", "src/test_*.py", True)):
        check(f"{a} against {b}: {'an overlap' if want else 'none'}",
              off.patterns_overlap(a, b) is want and off.patterns_overlap(b, a) is want)
    def paths(*lengths):
        return [p for n in lengths for p in map("".join, itertools.product("ab/", repeat=n))
                if not p.startswith("/") and not p.endswith("/") and "//" not in p]
    short = paths(*range(1, 8))
    rng, pats = random.Random(7), set()
    while len(pats) < 60:
        p = "".join(rng.choice(["a", "b", "/", "*", "?", "**", "**/", "[ab]", "[!a]", "a/"]) for _ in range(rng.randint(1, 4)))
        if not p.startswith("/") and not p.endswith("/") and "//" not in p:
            pats.add(p)
    pats = sorted(pats)
    owned = {p: {x for x in short if off.owns([p], x)} for p in pats}
    # left out: a folder that is itself named "[ab]", which no path here is
    odd = lambda a, b: "[" in a + b and (a.startswith(b.removesuffix("/**") + "/") or b.startswith(a.removesuffix("/**") + "/"))
    missed, extra = [], []
    for a, b in itertools.combinations_with_replacement(pats, 2):
        said, real = off.patterns_overlap(a, b), bool(owned[a] & owned[b])
        if said != real and not odd(a, b):
            (missed if real else extra).append((a, b))
    longer = paths(8, 9) if extra else []  # the first path two patterns share can be longer
    extra = [(a, b) for a, b in extra if not any(off.owns([a], x) and off.owns([b], x) for x in longer)]
    check("the glob test says what owns() says of every short path, for sixty patterns against each other", not missed and not extra, (missed[:20], extra[:20]))
    check("a long run of wildcards is answered, not walked for ever",
          off.patterns_overlap("**/" * 12 + "*a*" * 8 + "x", "**/" * 12 + "*b*" * 8 + "y") is False)


def main():
    with tempfile.TemporaryDirectory(prefix="foundry-hire-") as td:
        base = Path(td).resolve()
        root, office_dir = base / "proj", base / "office"
        root.mkdir()
        env = {k: v for k, v in os.environ.items() if not k.startswith(("FOUNDRY_", "GIT_"))}
        env.update(FOUNDRY_ROOT=str(root), FOUNDRY_MAIN=str(root), FOUNDRY_PATHS_OFFICE=str(office_dir),
                   PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8", GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.invalid",
                   GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.invalid", GIT_CONFIG_GLOBAL=os.devnull,
                   GIT_CONFIG_NOSYSTEM="1")
        # ten in the morning of a fixed day, in the middle of the starter rota's day slot
        ten = dt.datetime(2026, 3, 4, 10, 0).astimezone().timestamp()
        clock = [ten]

        def run(*args, cwd=None):
            env["FOUNDRY_NOW"] = str(clock[0])
            r = subprocess.run([str(a) for a in args], cwd=str(cwd or root), env=env, capture_output=True, text=True,
                               encoding="utf-8", errors="replace", timeout=300)
            clock[0] += 1
            return r.returncode, (r.stdout or "") + (r.stderr or "")

        def office(*args, cwd=None):
            return run(sys.executable, TOOLS / "office.py", *args, cwd=cwd)

        def put(rel, text, top=root):
            (top / rel).parent.mkdir(parents=True, exist_ok=True)
            (top / rel).write_text(text, encoding="utf-8", newline="\n")

        def line(out):
            m = re.search(r"^badge: (.+)$", out, re.M)
            return m.group(1).strip() if m else ""

        def git(*a, cwd=root):
            rc, out = run("git", *a, cwd=cwd)
            assert rc == 0, (a, out)
            return out.strip()

        put(".foundry/foundry.toml", 'project = "Hire"\n')
        put("src/a.py", "A = 1\n")
        put("docs/reviews/keep.md", "x\n")
        put("docs/research/keep.md", "x\n")
        put("gym/run.py", "LANES = {}\n")
        for i in (1, 2, 3):
            put(f"gym/lanes/g{i}_x.py", "x = 1\n" * 10 * i)
        put(".gitignore", "out/\n")
        put("docs/progress/state.json", json.dumps({"shift": {"id": "s", "crew_max": 30}}))
        git("init", "-q", "-b", "main")
        git("add", "-A")
        git("commit", "-q", "-m", "base")
        rc, out = office("appoint", "--name", "boss")
        mgr = line(out)
        assert mgr, out
        office("clock-in", "--badge", mgr)

        def hire(name, title, files, *more, kind="session"):
            return office("hire", "--by", mgr, "--name", name, "--title", title, "--kind", kind, "--job", "the job", "--eta", "1h",
                          *(["--files", files] if files else []), *more)

        def clash(out):
            return [x.strip() for x in out.splitlines() if "! overlap:" in x]

        # --- overlap ---
        rc, out = hire("one", "builder", "src/**")
        check("the first builder overlaps nobody", rc == 0 and not clash(out), out)
        first = line(out)
        rc, out = hire("two", "builder", "src/a.py")
        got = clash(out)
        check("two builders on src/** and src/a.py: the hire goes through and names the badge and both patterns",
              rc == 0 and len(got) == 1 and "EMP-01 one (builder)" in got[0] and "src/** (here: src/a.py)" in got[0], out)
        rc, out = hire("three", "builder", "docs/x.md")
        check("a disjoint one is not named", rc == 0 and not clash(out), out)
        rc, out = office("amend", "EMP-03", "--by", mgr, "--add-files", "src/a*.py")
        got = clash(out)
        check("amend names every badge the added files overlap, and never the badge itself", rc == 0 and len(got) == 2
              and any("EMP-01" in x for x in got) and any("EMP-02" in x for x in got), out)
        rc, out = office("amend", "EMP-03", "--by", mgr, "--job", "another job")
        check("an amend of the job alone says nothing of files", rc == 0 and not clash(out), out)
        rc, out = hire("rev-a", "reviewer", "docs/reviews/", kind="temp")
        rc2, out2 = hire("res-b", "scout", "docs/reviews/, docs/research/", kind="temp")
        check("two readers' report folders are no clash", rc == 0 and rc2 == 0 and not clash(out) and not clash(out2), out + out2)
        hire("rev-c", "reviewer", "docs/reviews/r1.md", kind="temp")
        rc, out = hire("rev-d", "reviewer", "docs/reviews/r1.md", kind="temp")
        got = clash(out)
        check("two readers with one same report file are", len(got) == 1 and "rev-c" in got[0], out)
        rc, out = hire("writer", "builder", "docs/")
        check("a builder over a reader's folder is named to it", len(clash(out)) >= 4, out)
        rc, out = hire("free", "builder", "the review file only")
        check("an entry that is no pattern overlaps nothing", not clash(out), out)

        # --- the start-here file ---
        f = office_dir / "briefs" / "EMP-01-start-here.md"
        text = f.read_text(encoding="utf-8") if f.is_file() else ""
        check("a session's hire writes its start-here file: the project folder first, then the brief with its badge line",
              text.split("\n")[0].startswith(f"Project folder: {root.as_posix()} ") and first in text and "the job" in text, text)
        rc, out = hire("path", "builder", "docs/y.md")
        m = re.search(r"start here: (\S.*?-start-here\.md) ", out)
        check("the hire prints the file's path", bool(m) and Path(m.group(1)).is_file(), out)
        check("a temp gets none", not list((office_dir / "briefs").glob("TMP-*")))
        rc, out = office("amend", "EMP-01", "--by", mgr, "--job", "a new job")
        check("an amend says the file still holds the old brief", f.as_posix() in out and "as it was at the hire" in out, out)

        # --- room for a new lane ---
        def grader(lane, *more):
            return hire(f"g-{lane}", "grader", "", "--lane", lane, *more)

        rc, out = grader("G7")
        check("with no gm.toml a grader's new lane is hired as before", rc == 0 and "gym room" not in out, out)
        put(".foundry/gm.toml", '[size.gym]\nglobs = ["gym/**/*.py"]\nexpect = 60\nmax = 70\n')
        n = len(json.loads((office_dir / "roster.json").read_text(encoding="utf-8"))["badges"])
        rc, out = grader("G8", "--adr")
        check("a new lane with no room is refused, exit 3, with the numbers and the way past; nobody is hired and no number "
              "is used", rc == 3 and "lane G8 is new" in out and "--size-ok" in out and "median size of 20" in out
              and not (office_dir / "adr-next.json").exists()
              and len(json.loads((office_dir / "roster.json").read_text(encoding="utf-8"))["badges"]) == n, out)
        rc, out = grader("G8", "--size-ok", "  ")
        check("blank words are none", rc == 3 and "--size-ok is empty" in out, out)
        rc, out = grader("G8", "--size-ok", "ok, go over by a lane (14:02)")
        kept = json.loads((office_dir / "roster.json").read_text(encoding="utf-8"))["badges"]
        check("the user's words hire it, are printed and stay on the roster", rc == 0 and "! gym room: lane G8" in out
              and "go over by a lane" in out and list(kept.values())[-1].get("size_ok") == "ok, go over by a lane (14:02)", out)
        rc, out = grader("G2")
        check("a lane that has its file is hired without them", rc == 0 and "gym room" not in out, out)
        put("gym/lanes/G5_x.py", "x = 1\n")
        rc, out = grader("G5")
        check("whatever the case of the file's name", rc == 0 and "gym room" not in out, out)
        (root / "gym" / "lanes" / "G5_x.py").unlink()
        for lane, bad in (("G11", "[size.gym\n"), ("G12", '[size.gym]\nglobs = ["gym/**/*.py"]\nmax = "seventy"\n')):
            put(".foundry/gm.toml", bad)
            rc, out = grader(lane)
            check(f"a damaged gm.toml does not drop the limit without a word ({lane})", rc == 0
                  and f"! gym room: not checked for lane {lane}" in out and "gm.toml" in out, out)
        rc, out = hire("b8", "builder", "gym/contracts/G9-artifacts.md", "--lane", "G9", "--force-files")
        check("a builder on a new lane is not held to it", rc == 0, out)
        put(".foundry/gm.toml", '[size.gym]\nglobs = ["gym/**/*.py"]\nexpect = 60\nmax = 700\n')
        rc, out = grader("G9", "--size-ok", "yes")
        check("with room the words are not needed and not kept", rc == 0 and "not needed" in out and "size_ok" not in list(
            json.loads((office_dir / "roster.json").read_text(encoding="utf-8"))["badges"].values())[-1], out)
        check("two graders' own lines in the gym's shared files are no clash", "gym/run.py" not in " ".join(clash(out)), out)
        (root / ".foundry" / "gm.toml").unlink()

        # --- handin --findings ---
        rc, out = hire("reader", "reviewer", "docs/reviews/r9.md")
        rb, rid = line(out), "EMP-" + re.search(r"ID:EMP-(\d+)", out).group(1)
        office("clock-in", "--badge", rb)
        wt = base / "wt"
        git("worktree", "add", "-q", "-b", "claude/reader", wt, "main")
        put("docs/reviews/r9.md", "GO\n", wt)
        git("add", "-A", cwd=wt)
        git("commit", "-q", "-m", "report", cwd=wt)
        one = {"where": "src/a.py:1", "what": "wrong", "severity": "high", "mark": "R", "by": rid, "repro": "x"}
        two = {"where": "src/a.py:9", "what": "slow", "severity": "low", "mark": "S", "by": rid}
        folder = office_dir / "handins"
        beside, md = folder / f"{rid}.findings.json", folder / f"{rid}.md"

        def handin(*a):
            return office("handin", "--badge", rb, *a, cwd=wt)

        def event():
            rows = [json.loads(x) for x in (office_dir / "timeclock.jsonl").read_text(encoding="utf-8").splitlines()]
            return [e for e in rows if e["ev"] == "handin"][-1]

        rc, out = handin("--findings", "none.json", "--text", "x")
        check("a findings file that is not there is refused and nothing is written", rc == 3 and not md.exists(), out)
        put("found.json", json.dumps([one, {**two, "severity": "bad"}]), wt)
        rc, out = handin("--text", "round one", "--findings", "found.json")
        check("one that does not read is a PROBLEM that names the fault: NOT READY, exit 1", rc == 1 and "NOT READY" in out
              and "found.json does not read: finding 2: severity" in out and "1 problem(s) in the file" in out, out)
        rc, out = handin("--text", "round one")
        check("a re-run that leaves --findings out does not lose the fault", rc == 1 and "severity" in out, out)
        put("found.json", "\n".join(json.dumps(x) for x in (one, two)) + "\n", wt)
        rc, out = handin("--text", "round one", "--findings", "found.json")
        check("a good file: READY (the untracked file is no leftover), and the counts are printed",
              rc == 0 and "findings: 2 (high 1, med 0, low 1; R 1, X 0, S 1)" in out, out)
        check("the counts are in the hand-in file", f"- findings: 2 (high 1, med 0, low 1; R 1, X 0, S 1), kept as {beside.name}"
              in md.read_text(encoding="utf-8"))
        check("and in the clock's event", event().get("findings") == {"n": 2, "high": 1, "med": 0, "low": 1, "R": 1, "X": 0, "S": 1}, event())
        check("the file is kept beside the hand-in, byte for byte", beside.read_bytes() == (wt / "found.json").read_bytes())
        rc, out = run(sys.executable, TOOLS / "findings.py", "check", beside)
        check("and findings.py reads it", rc == 0 and "2 finding(s)" in out, out)
        (wt / "found.json").unlink()
        rc, out = handin()
        check("a re-run keeps the report and the findings", rc == 0 and "given in an earlier run" in out and event().get("findings", {}).get("n") == 2
              and "round one" in md.read_text(encoding="utf-8"), out)
        put("found.json", "[]", wt)
        rc, out = handin("--file", "docs/reviews/r9.md", "--findings", "found.json")
        check("a second round with --file: its own findings, and the first round's kept with its report", rc == 0 and "findings: 0 (" in out
              and (folder / f"{rid}.1.md").is_file() and beside.read_text(encoding="utf-8") == "[]"
              and len((folder / f"{rid}.1.findings.json").read_text(encoding="utf-8").splitlines()) == 2, out)
        (wt / "found.json").unlink()
        rc, out = handin("--text", "round three")
        check("a later round that gives none carries none", rc == 0 and "findings" not in event() and not beside.exists(), out)
        put("found.json", json.dumps([one]), wt)
        rc, out = handin("--findings", "found.json")
        put("found.json", json.dumps([two]), wt)
        rc2, out2 = handin("--findings", "found.json")
        was = sorted(folder.glob(f"{rid}.*.findings.json"), key=lambda p: int(p.name.split(".")[1]))
        check("new findings under the same report are a new round too: a READY hand-in's findings are never overwritten",
              rc == 0 and rc2 == 0 and json.loads(was[-1].read_text(encoding="utf-8")) == [one]
              and json.loads(beside.read_text(encoding="utf-8")) == [two] and "round three" in md.read_text(encoding="utf-8")
              and was[-1].with_name(was[-1].name.replace(".findings.json", ".md")).is_file(), (out2, sorted(p.name for p in folder.iterdir())))
        n = len(list(folder.iterdir()))
        rc, out = handin("--findings", "found.json")
        check("the same findings again are no new round", rc == 0 and len(list(folder.iterdir())) == n, out)
        put("found.json", "[" + "1," * 40 + "1]", wt)
        rc, out = handin("--findings", "found.json", "--text", "round three")
        check("a file full of faults prints ten and the count of the rest", rc == 1 and out.count("  PROBLEM  ") == 11
              and "31 more" in out, out)

        # --- the round and a large time clock ---
        rc, out = hire("old", "builder", "docs/z.md")
        ob = line(out)
        office("clock-in", "--badge", ob)
        office("clock-out", "--badge", ob, "--result", "done", "--note", "x")
        oid = re.search(r"ID:(EMP-\d+)", ob).group(1)
        log = office_dir / "timeclock.jsonl"
        lines = log.read_text(encoding="utf-8").splitlines()
        seq = max(json.loads(x)["seq"] for x in lines)
        old = ten - 3 * 86400
        with open(log, "a", encoding="utf-8", newline="\n") as fh:
            for i in range(1100):
                fh.write(json.dumps({"seq": seq + 1 + i, "at": old + i, "id": oid, "ev": "progress", "pct": 5, "note": "n" * 1000}) + "\n")

        def clock_line(at):
            clock[0] = at
            _, out_ = office("round")
            return [x for x in out_.splitlines() if "[clock]" in x], out_

        start = dt.datetime(2026, 3, 4, 14, 0).astimezone().timestamp()  # the starter rota's swing slot
        got, out = clock_line(ten + 3600)
        check("mid-slot the round says nothing of a large clock", not got, out)
        got, out = clock_line(start - 1800)
        cmd = re.search(r"clock archive --before (\S+) ", got[0]) if got else None
        check("within an hour of a slot's start it names the size, the count and the command", len(got) == 1 and "1.2 MB" in got[0]
              and cmd and cmd.group(1) == "2026-03-04", out)
        rc, out = office("clock", "archive", "--before", "2026-03-04", "--by", mgr)
        m = re.match(r"(\d+) progress", out)
        check("the command moves as many as the line said", rc == 0 and m and f"the {m.group(1)} old progress" in got[0], (out, got))
        got, out = clock_line(start + 1800)
        check("after the archive it is quiet", not got, out)

        sys.path.insert(0, str(TOOLS))
        for k in [k for k in os.environ if k.startswith("FOUNDRY_")]:
            os.environ.pop(k)
        os.environ.update({k: env[k] for k in ("FOUNDRY_ROOT", "FOUNDRY_MAIN", "FOUNDRY_PATHS_OFFICE")})
        sys.dont_write_bytecode = True
        import office as off
        globs(off)
    print(f"hire: {OK} ok, {len(FAILS)} failed" + (": " + ", ".join(FAILS) if FAILS else ""))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
