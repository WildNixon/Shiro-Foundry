#!/usr/bin/env python3
"""founder.py's own cases: `python tests/founder_selftest.py`, or `python tools/founder.py selftest`."""
import json
import os
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # nothing is written outside the temp folder, a .pyc included
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import foundry_profile as fp  # noqa: E402
from founder import HERE, SKILLS, audit, cmd_doctor, cmd_init, cmd_push, set_toml_value, templates  # noqa: E402


def selftest():
    import contextlib
    import io
    import tempfile
    cases = fp.Cases("founder")
    check = cases.expect
    with fp.env_kept():
        for k in [k for k in os.environ if k.startswith("FOUNDRY_")]:
            os.environ.pop(k)
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "proj"
            root.mkdir()
            os.environ.update(FOUNDRY_ROOT=str(root), FOUNDRY_MAIN=str(root), FOUNDRY_HOME=str(Path(td) / "home"),
                              FOUNDRY_NOW="1795000000")
            text, done = set_toml_value('project = "x"   # name\n[resource]\nname = ""  # none\n', "resource", "name", "GPU 0")
            check("set_toml_value in a section keeps the comment", done and 'name = "GPU 0"  # none' in text)
            text, done = set_toml_value(text, None, "project", 'A "B"')
            check("set_toml_value top level, quoted", done and 'project = "A \\"B\\""   # name' in text)
            prof_file = root / ".foundry" / "foundry.toml"

            def said(command, *argv):
                """(exit code, printed text) of one command."""
                with contextlib.redirect_stdout(io.StringIO()) as out:
                    return command(list(argv)), out.getvalue()
            rc, _ = said(cmd_init, "--project", "Test Proj", "--resource", "the rig")
            P = fp.load(root)
            check("init wrote a profile that parses", P.file is not None and not P.problems and P.project == "Test Proj")
            check("init named the resource and the crew", P.get("resource.name") == "the rig" and P.crew == "test-proj")
            check("init wrote the G.M. desk's settings, which parse and measure nothing yet",
                  not (templates() / "gm.example.toml").is_file() or fp.tomllib.loads((root / ".foundry" / "gm.toml").read_text(encoding="utf-8")).get("size") is None)
            check("init wrote rules and a starter roadmap", (root / ".foundry" / "rules.md").is_file()
                  and P.path("roadmap").read_text(encoding="utf-8").startswith("<!-- STARTER"))
            check("init exit follows board.py's presence", rc == (0 if (HERE / "board.py").is_file() else 1))
            before = prof_file.read_text(encoding="utf-8")
            _, again = said(cmd_init, "--project", "Other")
            check("init never overwrites", prof_file.read_text(encoding="utf-8") == before and "kept" in again)

            road = ("# R\n\n| ID | Tier | Status | Lane |\n|---|---|---|---|\n"
                    "| APP-01 | P0 | PASS | G1 |\n| APP-02 | P0 | Planned | M2 |\n| APP-03 | P0 | Open | |\n"
                    "| APP-04 | P1 | Open | |\n| APP-05 | P0 | Part | |\n\n### M3\nCloses: APP-05\n")
            P.path("roadmap").write_text(road, encoding="utf-8")
            state = {"shift": {"id": "s1", "milestone": "M2", "crew_max": 3, "blocks": [{"title": "b"}]},
                     "queue": [{"id": "s2", "blocks": []}],
                     "decisions": [{"id": "D1", "status": "open", "question": "ship without it?", "needed_before": "M2",
                                    "asked": "2026-11-01T10:00-06:00"},
                                   {"id": "D2", "status": "answered", "question": "x", "needed_before": "M2"}],
                     "failures": [{"id": "F001", "status": "open"}, {"id": "F002", "status": "planned", "plan": "p", "owner": "o"},
                                  {"id": "F003", "status": "planned", "plan": "p"}],
                     "usage": {"stop": 80, "reset": "2026-11-24T01:00-06:00", "points": [{"at": "t", "weekly": 85}]}}
            P.path("state").parent.mkdir(parents=True, exist_ok=True)
            P.path("state").write_text(json.dumps(state), encoding="utf-8")
            a = audit(P)
            F = a["findings"]
            check("audit distance by tier", F["distance"] == {"P0": {"met": 1, "total": 4}, "P1": {"met": 0, "total": 1}})
            check("audit: a top-tier row with no milestone", F["top_tier_no_milestone"] == ["APP-03"])
            check("audit: the queue's gaps", any("s2: names no milestone" in g for g in F["queue_gaps"])
                  and any("s1: no block carries a checkpoint" in g for g in F["queue_gaps"]))
            check("audit: a decision gating the queue, and its age", len(F["decisions_gating_the_queue"]) == 1
                  and F["decisions_open_a_week"] and F["decisions_open"] == 1)
            check("audit: failures without a plan", F["failures_without_a_plan"] == ["F001", "F003"])
            check("audit: usage past the stop is a problem", any("past the stop" in p for p in a["problems"]))
            P.path("roadmap").unlink()
            check("audit without a roadmap reads on", any("missing" in n for n in audit(P)["not_read"]))

            rc, _ = said(cmd_push, "new", "Push One", "--by", "FDR-1")
            drafts = list(P.path("handoff").glob("*-push-one-draft.md"))
            body = drafts[0].read_text(encoding="utf-8") if drafts else ""
            check("push new writes a draft", rc == 0 and len(drafts) == 1 and "FDR-1" in body)
            check("push draft carries usage, the resource, decisions and failures",
                  "85% of the week" in body and "the rig" in body and "D1: ship without it?" in body and "F001" in body
                  and "D2" not in body)
            check("push new refuses to overwrite", said(cmd_push, "new", "Push One")[0] == 2)

            rc, d = said(cmd_doctor)
            check("doctor names missing skills as problems", rc == 1 and "skill foundry-manager is not installed" in d)
            check("doctor sees the starter state of things", "roadmap" in d and "shared resource: the rig" in d)
            for level in SKILLS:
                sk = root / ".claude" / "skills" / P.skill(level)
                sk.mkdir(parents=True)
                (sk / "SKILL.md").write_text("x", encoding="utf-8")
            _, d = said(cmd_doctor)
            check("doctor finds project skills", "skill foundry-manager (project)" in d)
            check("doctor names a missing G.M. skill as a note, not a PROBLEM",
                  "note    optional skill foundry-gm is not installed" in d and "PROBLEM skill foundry-gm" not in d)

            # main_branch, read against git: ok on main, a note on another branch git holds, a PROBLEM on one
            # it cannot find. The identity for the scratch commit comes from the environment, never git config.
            genv = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
                    "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid"}
            for args in (["init", "-q", "-b", "main"], ["add", "-A"], ["commit", "-q", "-m", "scratch"],
                         ["branch", "claude/int"]):
                subprocess.run(["git", *args], cwd=str(root), capture_output=True, env=genv, timeout=60)
            prof_text = prof_file.read_text(encoding="utf-8")

            def doctor_with(branch):
                text_, done_ = set_toml_value(prof_text, None, "main_branch", branch)
                if not done_:
                    text_ = f'main_branch = "{branch}"\n' + prof_text
                prof_file.write_text(text_, encoding="utf-8")
                return said(cmd_doctor)[1]

            d_main, d_int, d_gone = doctor_with("main"), doctor_with("claude/int"), doctor_with("no-such-branch")
            prof_file.write_text(prof_text, encoding="utf-8")
            check("doctor says main_branch main is ok, with no note or problem about it",
                  "ok      main_branch main" in d_main and "main_branch is" not in d_main
                  and "PROBLEM main_branch" not in d_main)
            check("doctor notes (not a PROBLEM) a main_branch other than main that git holds, naming the step "
                  "to set it back in the commit that merges it into main",
                  "note    main_branch is claude/int, not main: in the commit that merges claude/int into main" in d_int
                  and "PROBLEM main_branch" not in d_int)
            check("doctor names a main_branch git cannot find as a PROBLEM",
                  "PROBLEM main_branch (no-such-branch) names a ref git cannot find" in d_gone)
    return cases.report(listed=False)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # a console may default to a legacy code page
    sys.exit(selftest())
