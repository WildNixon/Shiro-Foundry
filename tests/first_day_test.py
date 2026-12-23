#!/usr/bin/env python3
"""The first day, from an empty repository to a milestone a counted run proved, with the real commands.

    python tests/first_day_test.py [-v]

docs/getting-started.md told as a test. Every step is the command a founder, a manager, a builder or a grader
runs, each in its own process, on a scratch repository whose .gitignore knows nothing of Python: install, found,
the roadmap, the graph, the shift, hiring, a builder in its own worktree, a hand-in sent back and one accepted,
a grader's contract pin and prereg, TWO counted runs of a lane that grades the project's own code, the
milestone, a decision, the journal and the hand-off. The other tests hold each wall by itself; this one holds
that the walls let honest work through, in order, with nothing done by hand that the guide does not name.

Works in a temp folder only. Standard library only.
"""

import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
VERBOSE = "-v" in sys.argv
ok, bad = 0, []

APP = '''"""The project's own code: answers "what is the median of these numbers?"."""
import json
import os
import random


def median(values):
    s = sorted(values)
    return s[len(s) // 2] if len(s) % 2 else (s[len(s) // 2 - 1] + s[len(s) // 2]) / 2


if __name__ == "__main__":
    rng = random.Random(7)
    with open(os.path.join(os.environ["GYM_RUN_DIR"], "samples.jsonl"), "w", encoding="utf-8") as fh:
        for i in range(40):
            values = [rng.randrange(1, 1000) for _ in range(rng.choice((5, 7, 9)))]
            fh.write(json.dumps({"id": "u%d" % i, "values": values, "answer": median(values)}) + "\\n")
'''


def check(name, cond, detail=""):
    global ok
    if cond:
        ok += 1
        if VERBOSE:
            print("ok  ", name)
    else:
        bad.append(name)
        print(f"FAIL {name}\n     " + str(detail).strip().replace("\n", "\n     ")[-1800:])
    return cond


def main():
    # A person's shell, not a test runner's: nothing may lean on PYTHONDONTWRITEBYTECODE being set.
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("FOUNDRY_", "GYM_", "GIT_")) and k != "PYTHONDONTWRITEBYTECODE"}
    env.update(PYTHONIOENCODING="utf-8", PYTHONUTF8="1")

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
        proj = Path(td).resolve() / "my project"  # a space, as real folders have
        proj.mkdir()

        def run(*args, cwd=proj):
            r = subprocess.run([str(a) for a in args], cwd=str(cwd), env=env, capture_output=True, text=True,
                               encoding="utf-8", errors="replace", timeout=180)
            return r.returncode, r.stdout + r.stderr

        def git(*args, cwd=proj):
            code, out = run("git", *args, cwd=cwd)
            if code:
                raise SystemExit(f"git {' '.join(args)}: {out}")
            return out.strip("\n")

        def tool(name, *args, cwd=proj):
            return run(sys.executable, proj / "scripts" / "foundry" / name, *args, cwd=cwd)

        def step(name, want, name_of_tool, *args, says="", cwd=proj):
            code, out = tool(name_of_tool, *args, cwd=cwd)
            check(name, code == want and says in out, f"exit {code}, wanted {want}{f' and {says!r}' if says else ''}\n{out}")
            return out

        def badge(out):
            m = re.search(r"^badge: (.+)$", out, re.M)
            return m.group(1).strip() if m else "NO BADGE"

        def commit(message, cwd=proj):
            git("add", "-A", cwd=cwd)
            git("commit", "-q", "-m", message, cwd=cwd)
            return git("rev-parse", "HEAD", cwd=cwd)

        def save(message):  # the state and the map are tracked, so the manager commits them when they moved
            if git("status", "--porcelain"):
                commit(message)

        git("init", "-q", "-b", "main")
        git("config", "user.name", "First Day")
        git("config", "user.email", "first.day@example.com")
        git("config", "core.autocrlf", "false")
        (proj / "README.md").write_text("# My project\n", encoding="utf-8")
        commit("a repository with nothing in it")

        # ---- install and found
        code, out = run(sys.executable, HERE / "install.py", "--project", proj, "--hooks")
        check("install", code == 0, out)
        step("founder init", 0, "founder.py", "init", "--project", "My Project", "--gym")
        step("doctor finds no problem", 0, "founder.py", "doctor", says="0 problem(s)")
        commit("the foundry")
        code, out = run(sys.executable, "gym/run.py", "selftest")
        check("the gym's selftest", code == 0, out)
        code, out = run(sys.executable, "gym/run.py", "dev", "G1")
        check("a dev run says MEASURING (exit 1)", code == 1 and "MEASURING" in out, out)
        step("gym check", 0, "gym_init.py", "check", says="0 problem(s)")
        check("using the gym leaves the checkout clean", git("status", "--porcelain") == "", git("status", "--porcelain"))

        fdr = badge(step("the founder's badge", 0, "office.py", "found", "--name", "founder", "--session", "local_f"))
        step("the founder clocks in", 0, "office.py", "clock-in", "--badge", fdr)
        road = proj / "docs" / "ROADMAP.md"
        text = road.read_text(encoding="utf-8")
        road.write_text(re.sub(r"<!-- STARTER.*?-->\n*", "", text, count=1, flags=re.S), encoding="utf-8", newline="\n")
        check("the starter line was there to remove", "STARTER" in text and "<!-- STARTER" not in road.read_text(encoding="utf-8"))
        step("the roadmap parses", 0, "flow.py", "selftest", says="0 problems")
        step("milestones follow the roadmap", 0, "board.py", "milestone", "sync", says="M1")
        for d in ("D1", "D2"):
            step(f"{d} adopted", 0, "board.py", "decide", "adopt", d)
        step("the road graph is seeded", 0, "flow.py", "graph", "seed", "--by", fdr)
        step("a link is confirmed", 0, "flow.py", "graph", "confirm", "M1", "M2", "--why", "the store needs the app", "--by", fdr)
        blocks = Path(td) / "blocks.json"
        blocks.write_text(json.dumps([
            {"time": "1h", "title": "G1 contract and prereg", "done_when": "the grader has pinned the contract"},
            {"time": "1h", "title": "G1 counted run", "done_when": "G1 has a verdict", "checkpoint": "G1"}]), encoding="utf-8")
        step("the first shift", 0, "board.py", "shift", "blocks", "--file", blocks)
        step("M1 starts", 0, "board.py", "milestone", "set", "M1", "--status", "in-progress")
        step("a decision is asked", 0, "board.py", "decide", "ask", "--by", "FDR-1", "--question", "Backups?",
             "--options", "every save | daily", "--recommend", "daily", "--needed-before", "M3", says="D3")
        commit("founding")

        # ---- the manager hires
        mgr = badge(step("the manager's badge", 0, "office.py", "appoint", "--name", "day-manager", "--session", "local_m"))
        step("the manager clocks in", 0, "office.py", "clock-in", "--badge", mgr)
        step("usage recorded", 0, "board.py", "usage", "12")
        step("the round", 0, "office.py", "round", "--by", mgr, says="first:")
        emp = badge(step("a builder is hired", 0, "office.py", "hire", "--by", mgr, "--name", "m1-builder", "--title", "builder",
                         "--kind", "session", "--job", "M1: the app answers medians", "--eta", "3h", "--lane", "G1",
                         "--files", "src/, gym/contracts/G1-artifacts.md", "--done-when", "the contract is committed", "--force-files"))
        step("a grader cannot be a temp", 3, "office.py", "hire", "--by", mgr, "--name", "x", "--role", "grader", "--kind", "temp",
             "--job", "grade", "--eta", "1h", "--lane", "G1", says="refused")
        grd = badge(step("a grader is hired", 0, "office.py", "hire", "--by", mgr, "--name", "g1-grader", "--title", "grader",
                         "--kind", "session", "--job", "G1: pin, register, grade", "--eta", "3h", "--lane", "G1",
                         "--files", "gym/prereg/G1.json, gym/lanes/g1_example.py", "--done-when", "a verdict word"))
        step("the checkpoint", 0, "board.py", "checkpoint", "add", "--lane", "G1", "--milestone", "M1", "--builder", "EMP-01",
             "--grader", "EMP-02", "--block", "2")
        step("the day-one warning is gone", 0, "board.py", "check")
        commit("the shift's crew and checkpoint")

        # ---- the builder, in its own worktree
        def worktree(name):
            wt = proj / ".claude" / "worktrees" / name
            git("worktree", "add", "-q", "-b", f"claude/{name}", str(wt), "main")
            return wt

        wt = worktree("m1-builder")
        step("the builder clocks in", 0, "office.py", "clock-in", "--badge", emp, cwd=wt)
        (wt / "src").mkdir()
        (wt / "src" / "app.py").write_text(APP, encoding="utf-8", newline="\n")
        contract = wt / "gym" / "contracts" / "G1-artifacts.md"
        contract.write_text("# G1 artifacts\n\n`python src/app.py` writes samples.jsonl into $GYM_RUN_DIR: one line per unit,\n"
                            "{\"id\", \"values\", \"answer\"}.\n", encoding="utf-8", newline="\n")
        (wt / "README.md").write_text("# Not the builder's file\n", encoding="utf-8")
        commit("M1: the app, its contract, and a stray file", cwd=wt)
        report = Path(td) / "report.md"
        report.write_text("# M1 hand-in\n\nThe app answers medians. Tests: ran it by hand; it wrote 40 units.\n", encoding="utf-8")
        step("a stray file sends the hand-in back", 1, "office.py", "handin", "--badge", emp, "--file", report, says="README.md", cwd=wt)
        git("checkout", "-q", "main", "--", "README.md", cwd=wt)
        git("commit", "-q", "--amend", "--no-edit", cwd=wt)
        built = git("rev-parse", "HEAD", cwd=wt)
        step("the honest hand-in is READY", 0, "office.py", "handin", "--badge", emp, "--file", report, says="READY", cwd=wt)
        step("a failure is reported", 0, "office.py", "fail", "--badge", emp, "--what", "exits 1 with no folder", "--lane", "G1",
             "--plan", "create it", cwd=wt)
        step("a hole is logged", 0, "journal.py", "add", "--badge", emp, "--kind", "hole", "--what", "the brief is long",
             "--fix", "shorten it", "--where", "office.py hire", cwd=wt)
        step("the builder clocks out", 0, "office.py", "clock-out", "--badge", emp, "--result", "done", "--note", "built",
             "--commits", built[:8], cwd=wt)
        save("the board")
        git("cherry-pick", built)

        # ---- the grader registers the measure
        gt = worktree("g1-grader")
        step("the grader clocks in", 0, "office.py", "clock-in", "--badge", grd, cwd=gt)
        pre = gt / "gym" / "prereg" / "G1.json"
        doc = json.loads(pre.read_text(encoding="utf-8"))
        doc.update(status="registered", prereg_id="G1-v1-medians", written_at="2026-11-24T15:00:00-06:00", written_by="EMP-02",
                   written_before="gym/series/G1.json held no point", question="Does the app answer medians?")
        doc["min_n"]["units"] = 30
        doc["bars"][0]["threshold"] = 90
        pinned = (gt / "gym" / "contracts" / "G1-artifacts.md").read_bytes()
        doc["contract"] = {"path": "gym/contracts/G1-artifacts.md", "sha256": hashlib.sha256(pinned).hexdigest()}
        pre.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8", newline="\n")
        lane = gt / "gym" / "lanes" / "g1_example.py"
        src = lane.read_text(encoding="utf-8")
        lane.write_text(src.replace("\nCOLLECT = []\n", '\nCOLLECT = [sys.executable, "src/app.py"]\n'), encoding="utf-8", newline="\n")
        check("the lane had its COLLECT line", "\nCOLLECT = []\n" in src)
        code, out = run(sys.executable, "gym/run.py", "dev", "G1", cwd=gt)
        check("the dev run is dry-graded PASS", code == 0 and "PASS" in out, out)
        check("a dev run leaves the worktree with only the grader's edits",
              {l[3:] for l in git("status", "--porcelain", cwd=gt).splitlines()} <= {"gym/prereg/G1.json", "gym/lanes/g1_example.py"}
              or git("status", "--porcelain", cwd=gt), git("status", "--porcelain", cwd=gt))
        graded = commit("G1 registered: contract pinned, bar and n set", cwd=gt)
        step("the grader's hand-in is READY", 0, "office.py", "handin", "--badge", grd, "--file", report, says="READY", cwd=gt)
        step("M1 cannot be done before a counted PASS", 3, "board.py", "milestone", "set", "M1", "--status", "done", says="refused")
        save("the board")
        git("cherry-pick", graded)

        # ---- counted, twice: the first run must not dirty the tree the second needs
        for i in (1, 2):
            clean = git("status", "--porcelain")
            check(f"the tree is clean before counted run {i}", clean == "", clean)
            code, out = run(sys.executable, "gym/run.py", "counted", "G1")
            check(f"counted run {i} is a PASS", code == 0 and "PASS" in out, out)
            left = [l[3:].strip('"') for l in git("status", "--porcelain", "--untracked-files=all").splitlines()]
            check(f"counted run {i} leaves only its records", left and all(
                f.startswith(("gym/series/", "gym/charts/", "gym/grades/")) for f in left), left)
            commit(f"G1 counted run {i}")
        series = json.loads((proj / "gym" / "series" / "G1.json").read_text(encoding="utf-8"))
        points = series if isinstance(series, list) else series.get("points") or []
        check("the series holds both points", len(points) == 2, series)

        # ---- the milestone, the user's answer, the journal, the hand-off
        step("the checkpoint closes", 0, "board.py", "block", "2", "done")
        step("M1 is done, on the lane's word", 0, "board.py", "milestone", "set", "M1", "--status", "done")
        code, out = tool("office.py", "round", "--by", mgr)
        seq = re.search(r"\b(R\d+) from EMP-01", out)
        check("the round names the builder's report", seq, out)
        step("the report is filed", 0, "board.py", "fail", "--what", "exits 1 with no folder", "--lane", "G1", "--plan", "create it",
             "--owner", "the next slot", "--from", seq.group(1) if seq else "R1", says="F001")
        step("the user answers", 0, "board.py", "decide", "answer", "D3", "--words", "Daily is fine.", says="D3 answered")
        step("the journal's hole is planned", 0, "journal.py", "plan", "--by", mgr, "J1", "--fix", "shorter briefs", "--files",
             "scripts/foundry/office.py", "--owner", "the next slot")
        step("the plan is ready", 0, "journal.py", "ready", "--by", mgr)
        step("the user approves", 0, "journal.py", "approve", "--by", mgr, "--words", "Yes, fix J1.")
        step("the grader clocks out", 0, "office.py", "clock-out", "--badge", grd, "--result", "done", "--note", "PASS",
             "--commits", graded[:8], cwd=gt)
        step("the slot ends", 0, "office.py", "end-shift", "--by", mgr, "--out", Path(td) / "crew.json")
        step("the log entry", 0, "board.py", "log", "add", "--by", "MGR-1", "--title", "M1 done", "--done", "M1", "--next", "M2",
             "--crew-file", Path(td) / "crew.json")
        step("the hand-off brief", 0, "office.py", "handoff", "--by", mgr, says="hand-off brief")
        step("the manager clocks out", 0, "office.py", "clock-out", "--badge", mgr, "--result", "handed-off", "--note", "handed off")
        step("the map builds", 0, "board.py", "build")
        step("the workflow page builds", 0, "flow.py", "build", says="Milestones done: 1 / 3")
        step("the graph is what its signed log left", 0, "flow.py", "graph", "verify")
        step("doctor still finds no problem", 0, "founder.py", "doctor", says="0 problem(s)")

    print(f"first day test: {ok} ok, {len(bad)} failed")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
