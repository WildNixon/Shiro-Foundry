#!/usr/bin/env python3
"""The `calc:` lines of a report at the hand-in: `python tests/claims_handin_test.py`.

A false one is a PROBLEM with the right value, one that cannot be read or told is a warning, a report without any is
checked as before. Every command is its own process on a scratch project in a temp folder.
"""
import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
FAILS, OK = [], 0


def check(name, cond, got=None):
    global OK
    if cond:
        OK += 1
    else:
        FAILS.append(name)
        print(f"FAIL {name}" + (f": {str(got)[-2500:]}" if got is not None else ""))


def main():
    with tempfile.TemporaryDirectory(prefix="claims-") as tmp:
        base = Path(tmp).resolve()
        root, wt, home, tools = base / "proj", base / "wt", base / "home", base / "tools"
        root.mkdir()
        home.mkdir()
        shutil.copytree(REPO / "tools", tools, ignore=shutil.ignore_patterns("__pycache__"))
        env = {k: v for k, v in os.environ.items() if not k.startswith(("FOUNDRY_", "GIT_"))}
        env.update(FOUNDRY_HOME=str(home), HOME=str(home), USERPROFILE=str(home), PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8",
                   GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", FOUNDRY_ROOT=str(root))
        for who in ("AUTHOR", "COMMITTER"):
            env.update({f"GIT_{who}_NAME": "claims", f"GIT_{who}_EMAIL": "claims@example.invalid"})

        def run(*args, cwd=root):
            r = subprocess.run([str(a) for a in args], cwd=str(cwd), env=env, capture_output=True, text=True, encoding="utf-8",
                               errors="replace", timeout=120)
            return r.returncode, r.stdout + r.stderr

        def office(*args, cwd=root):
            return run(sys.executable, tools / "office.py", *args, cwd=cwd)

        def git(*a, cwd=root):
            rc, out = run("git", *a, cwd=cwd)
            assert rc == 0, (a, out)

        def put(rel, text, top=root):
            (top / rel).parent.mkdir(parents=True, exist_ok=True)
            (top / rel).write_text(text, encoding="utf-8", newline="\n")

        def line(out):
            m = re.search(r"^badge: (.+)$", out, re.M)
            assert m, out
            return m.group(1).strip()

        put(".foundry/foundry.toml", 'project = "Claims"\n')
        put(".gitignore", "out/\n")
        put("docs/progress/state.json", json.dumps({"shift": {"id": "s", "crew_max": 30, "workflow_ok": True},
                                                      "usage": {"stop": 80, "points": [{"at": dt.datetime.now().astimezone().isoformat(), "weekly": 20}]}}))
        put("src/a.py", "A = 0\n")
        put("rows.json", '[{"s": "high"}]')
        put("src/a.py", "A = 0\n")
        git("init", "-q", "-b", "main")
        git("add", "-A")
        git("commit", "-q", "-m", "base")
        mgr = line(office("appoint", "--name", "boss")[1])
        office("clock-in", "--badge", mgr)
        out = office("hire", "--by", mgr, "--name", "one", "--title", "builder", "--kind", "session", "--job", "the job", "--eta", "1h",
                     "--files", "src/**, rows.json")[1]
        badge, md = line(out), root / "out" / "foundry" / "handins" / "EMP-01.md"
        office("clock-in", "--badge", badge)
        git("worktree", "add", "-q", "-b", "claude/one", wt, "main")
        put("src/a.py", "A = 1\n", wt)
        put("rows.json", '[{"s": "high"}, {"s": "high"}, {"s": "low"}]', wt)  # the worktree's copy is not the main checkout's
        git("add", "-A", cwd=wt)
        git("commit", "-q", "-m", "work", cwd=wt)

        def handin(text=None, *more):
            rc, out = office("handin", "--badge", badge, *(["--text", text] if text is not None else []), *more, cwd=wt)
            return rc, out, md.read_text(encoding="utf-8")

        rc, out, filed = handin("done, 31 of 39")
        check("a report with no claim and no percentage says nothing of claims", rc == 0 and "claims worked" not in out + filed and "calc:" not in out + filed, out)
        rc, out, filed = handin("done, 79.5% of it, and 5 % more\n```\n12% in output\n```\n")
        check("percentages with no claim: a note, READY, no warning more", rc == 0 and "note: the report has 1 percentage(s)" in out
              and "note: the report has 1 percentage(s)" in filed and ", 0 warning(s)" in out, out)
        good = 'done\n\n- calc: 31/39 = 79.5%\n- calc: count("rows.json", s="high") = 2\n'
        rc, out, filed = handin(good.replace("79.5%", "78.5%"))
        check("a false claim: NOT READY, with its line and the right value", rc == 1 and "NOT READY" in out
              and "PROBLEM  the report's line 3, `calc: 31/39 = 78.5%`, is false: it is 79.49%" in out, out)
        check("the filed hand-in keeps each claim with its result", "- claims worked out again: 2 (1 true, 1 false)" in filed
              and "  - line 3, false: 31/39 = 78.5% (it is 79.49%)" in filed and '  - line 4, true: count("rows.json", s="high") = 2' in filed, filed)
        rc, out, filed = handin()
        check("a re-run without the report does not lose it", rc == 1 and "78.5%" in out, out)
        rc, out, filed = handin(good)
        check("corrected, it is READY, and files are read in the badge's worktree", rc == 0 and "claims worked out again: 2 (2 true)" in out, out)
        put("report.md", good.replace("= 2", "= 1"), wt)
        rc, out, filed = handin(None, "--file", "report.md")
        check("a report given as a file is read too", rc == 1 and "it is 2" in out, out)
        (wt / "report.md").unlink()
        rc, out, filed = handin("calc: sqrt(2)**2 = 2\ncalc: 31 of 39\ncalc: 5\nso (calc: 1 = 2) it is\n> calc: 1 = 2\n")
        check("one that cannot be told or read is a warning, never a pass in silence", rc == 0 and out.count("cannot be read") == 3
              and "cannot be told" in out and "1 cannot be told, 3 unreadable" in out, out)
        rc, out, filed = handin("  * **CALC:** 1 = 2\n```\ncalc: 1 = 3\n```\n")
        check("letter case, a list mark or a fence hides nothing", rc == 1 and out.count("is false") == 2, out)
        rc, out, filed = handin("calc: 1 = 2\n" * 14)
        check("many false claims do not flood the list", rc == 1 and out.count("is false") == 10 and "4 more claim(s) like these" in out, out)
        put("out/run.json", "[1, 2]", wt)
        rc, out, filed = handin('calc: count("out/run.json") = 2\ncalc: count("../proj/rows.json") = 1\n')
        check("a file git does not keep is named, and one outside the worktree is not read", rc == 0 and "git does not keep out/run.json" in filed
              and "is outside the checkout" in out, out + filed)
        shutil.rmtree(wt / "out")
        (tools / "calc.py").unlink()
        rc, out, filed = handin(good)
        check("tools without calc.py: one warning, no refusal", rc == 0 and out.count("have no calc.py") == 1 and "1 warning(s)" in out, out)
        shutil.copy(REPO / "tools" / "calc.py", tools / "calc.py")
        out = office("hire", "--by", mgr, "--name", "run", "--title", "reviewer", "--kind", "workflow", "--job", "a review", "--eta", "40m",
                     "--agents", "4", "--budget", "200k")[1]
        if "badge: " in out:
            run_badge = line(out)
            office("clock-in", "--badge", run_badge)
            rc, out = office("handin", "--badge", run_badge, "--text", 'Run: r1\nAgents: 4\nNot covered: nothing\ncalc: count("rows.json") = 3\n')
            check("a workflow's claims are read in the main checkout", rc == 1 and "it is 1" in out, out)
        else:
            check("the workflow is hired", False, out)
    print(f"claims_handin_test: {OK} ok, {len(FAILS)} failed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
