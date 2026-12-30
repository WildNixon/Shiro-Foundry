#!/usr/bin/env python3
"""gm.py's own cases: `python tests/gm_selftest.py`, or `python tools/gm.py selftest`."""
import json
import os
import shlex
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # nothing is written outside the temp folder, a .pyc included
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import office as off  # noqa: E402
from gm import Desk, ROOT, fold, main, pulse  # noqa: E402


def selftest() -> int:
    import contextlib
    import io
    import tempfile
    bad = []

    def expect(what, ok):
        print(("ok   " if ok else "FAIL ") + what)
        if not ok:
            bad.append(what)

    def run(*argv):
        """gm.py in this process: (exit code, what it printed, or its refusal)."""
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            try:
                return main(list(argv), root=root), buf.getvalue()
            except SystemExit as e:
                return 3, str(e)

    def office(*argv):
        """office.py in this process, on the scratch office: (exit code, what it printed)."""
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            try:
                rc = off.main(["office.py", *argv])
            except SystemExit as e:
                rc = e.code if isinstance(e.code, int) else 2
        return rc, buf.getvalue()

    def badge_of(out):
        return next((l[len("badge: "):] for l in out.splitlines() if l.startswith("badge: ")), "")

    with tempfile.TemporaryDirectory() as t:
        root = Path(t)
        (root / ".foundry").mkdir(); (root / "docs/progress").mkdir(parents=True); (root / "src").mkdir()
        (root / "src/a.py").write_text("x\n" * 30, encoding="utf-8")
        (root / ".foundry/gm.toml").write_text('[size.src]\nglobs=["src/*.py"]\nexpect=20\nmax=25\n[desk]\nusers_own=["plot"]\n', encoding="utf-8")
        (root / "docs/progress/state.json").write_text(json.dumps({"shift": {"id": "s1", "blocks": [{"title": "B1", "time": "2h", "done_when": "x"}]},
                                                                      "decisions": [{"id": "D1", "inbox": "Q3", "status": "open"}]}), encoding="utf-8")
        # the badges come from the crew office, here a scratch one: the same folder the desk checks them in
        with off.fp.env_kept():
            os.environ.pop("FOUNDRY_NOW", None)
            os.environ.update({"FOUNDRY_PATHS_OFFICE": str(root / "out/foundry"),
                               "FOUNDRY_PATHS_STATE": str(root / "docs/progress/state.json")})
            expect("the desk checks badges in the scratch office", Desk(root).badges == root / "out/foundry" == off.office_dir())

            def rule_refused(what, words, by, source="rules.md", qid="Q1"):
                """One case: `inbox rule` is refused, and says these words."""
                rc, msg = run("inbox", "rule", qid, "--by", by, "--ruling", "the first", "--source", source)
                expect(what, rc == 3 and words in msg)
            rule_refused("a ruling on a question that does not exist is refused", "no question Q1", "x")
            expect("the inbox is kept in the crew office board.py and office.py round read",
                   Desk(ROOT).office == off.office_dir() / "gm" and Desk(root).office / "inbox.jsonl" == root / "out/foundry" / off.INBOX)
            rc, out = run("inbox", "ask", "--from", "MGR-1", "--question", q1 := "Which of the user's two \"test\" names, $A or `B`?")
            cmd = out[out.find("at once with `") + 14:out.rfind("`, then ask the user")]
            expect("with no G.M. at the desk a manager is told to ask the user; the decide ask it prints runs as printed, the question quoted",
                   rc == 0 and "Do not ask" not in out and cmd.startswith(off.tool("board.py"))
                   and shlex.split(cmd)[-8:] == ["decide", "ask", "--by", "MGR-1", "--from-inbox", "Q1", "--question", q1])
            rule_refused("nobody rules while no G.M. is at the desk", "no G.M.", "GM-1")
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                rc, msg = run("appoint", "--name", "t", "--session", "local_x")
            expect("the desk has no appoint of its own: the crew office makes the G.M.",
                   rc == 3 and "invalid choice: 'appoint'" in err.getvalue() and not Desk(root).gm())
            orc, out = office("gm", "--name", "gm-t", "--words", "be the G.M. (the user, in the selftest)", "--session", "local_x")
            g1 = badge_of(out)
            orc2, _ = office("appoint", "--name", "mgr-t")
            m1 = badge_of(_)
            expect("the crew office mints the G.M.'s badge (GM-1) and a manager's", orc == 0 and " ID:GM-1 " in g1 and orc2 == 0 and m1)
            rc, msg = run("inbox", "rule", "Q1", "--by", g1, "--ruling", "the first", "--source", "rules.md")
            import flow_graph as fg
            try:
                fg.manager(g1, office_dir=root / "out/foundry"); edits = True
            except fg.Refused:
                edits = False
            expect("a G.M. badge that is not on the clock does not rule, nor edit the graph", rc == 3 and "not on the clock" in msg and not edits)
            office("clock-in", "--badge", g1); office("clock-in", "--badge", m1)
            rule_refused("--by is the badge line: an id alone is refused", "badge line", "GM-1")
            rule_refused("a changed badge line is refused", "signature", g1.replace("NAME:", "NAME:X"))
            rule_refused("a ruling with no source is refused", "source", g1, source="")
            rule_refused("only the G.M. at the desk rules: the manager's badge is refused", "not the G.M.'s", m1)
            rc, _ = run("inbox", "rule", "Q1", "--by", g1, "--ruling", "the first", "--source", "rules.md: one source for done-when")
            q1 = fold(Desk(root).read("inbox.jsonl")).get("Q1", {})
            expect("a sourced ruling on a working question is taken, under the G.M.'s id (not its line)", rc == 0 and q1.get("by") == "GM-1")
            run("inbox", "ask", "--from", "MGR-1", "--question", "May the fix round spend 3 USD?")
            rule_refused("a question about money is not the G.M.'s to rule on", "user's", g1, source="my judgement", qid="Q2")
            rc, out = run("inbox", "escalate", "Q2", "--by", g1, "--recommend", "no")
            expect("it is escalated instead, and the decide ask it prints names the question (--from-inbox Q2)",
                   rc == 0 and "decide ask --by GM-1 --from-inbox Q2 " in out)
            expect("... with the profile's interpreter and board.py's path, not a bare python",
                   f"  {off.tool('board.py')} decide ask --by GM-1 --from-inbox Q2 " in out)
            run("inbox", "ask", "--from", "MGR-1", "--question", "Which folder name?")  # Q3, which the state's D1 names
            rule_refused("a question already filed as a D is not ruled on: the user answers it", "already filed as D1", g1, qid="Q3")
            add = lambda f, t: (Desk(root).office / f).write_text((Desk(root).office / f).read_text(encoding="utf-8") + t, encoding="utf-8", newline="\n")
            add("inbox.jsonl", "{not json\n")
            rc, out = run("inbox", "list")
            expect("gm.py inbox list reads on past a damaged line, as office.inbox does",
                   rc == 0 and "Q1 [ruled]" in out and "Q2 [escalated]" in out)
            rc, msg = run("act", "--by", g1, "--kind", "reorder", "--what", "raise the usage stop to 95", "--why", "x")
            expect("an action that touches a limit is refused without the user's words", rc == 3)
            rc, msg = run("act", "--by", g1, "--kind", "merge", "--what", "merge it", "--why", "x")
            expect("an action outside the G.M.'s kinds is refused", rc == 3)
            rc, msg = run("act", "--by", g1, "--kind", "reorder", "--what", "change the plot of the tour", "--why", "x")
            expect("a word gm.toml's [desk] users_own adds is the user's too", rc == 3 and "'plot'" in msg)
            wt = root / "wt"; (wt / ".foundry").mkdir(parents=True); (wt / "src").mkdir()
            (wt / "src/a.py").write_text("x\n" * 5, encoding="utf-8")
            (wt / ".foundry/gm.toml").write_text('[size.src]\nglobs=["src/*.py"]\nexpect=20\nmax=25\n', encoding="utf-8")
            (rc, here), (rc2, there) = run("size"), run("size", "--root", str(wt))
            expect("gm.py size measures this checkout, and with --root another one",
                   rc == 1 and "30 lines" in here and rc2 == 0 and "5 lines" in there)
            rc, _ = run("act", "--by", g1, "--kind", "reorder", "--what", "moved s3 ahead of s2", "--why", "s2 waits on D7", "--serves", "APP-1")
            expect("an action inside its authority is logged", rc == 0)
            rc, _ = run("act", "--by", g1, "--kind", "research", "--what", "what would lifting the fix fund cap cost, by F022's records?",
                        "--why", "the facts before escalating F022")
            add("actions.jsonl", "{torn\n" + "[" * 200000 + "\n")
            rows = Desk(root).read("actions.jsonl")
            expect("a use of the research subagent is logged as kind research, and asking about a cap needs no user's words; "
                   "the desk reads on past a torn line and one nested too deep ",
                   rc == 0 and rows[-1]["kind"] == "research" and rows[-1]["by"] == "GM-1")
            rc, msg = run("act", "--by", m1, "--kind", "research", "--what", "a question", "--why", "x")
            expect("a research use takes the G.M.'s badge like any act", rc == 3 and "not the G.M.'s" in msg)
            head, _, tail = run("actions")[1].partition("research (the G.M.'s read-only research subagent")
            expect("gm.py actions lists the research use apart from the actions, and never as a review",
                   "3 action(s)" in head and "research:" not in head and "F022" in tail and "1 research use(s)" in tail
                   and "review" not in tail.split("\n", 1)[1])
            may = run("never")[1].split("The G.M. never:")[0]
            expect("gm.py never names research apart from the corrective kinds", "  research:" not in may and "apart from those: research" in may)
            orc, out = office("gm", "--name", "gm-u", "--words", "a new G.M. (the user, in the selftest)", "--relieve")
            g2 = badge_of(out)
            office("clock-in", "--badge", g2)
            rc, msg = run("act", "--by", g1, "--kind", "reorder", "--what", "x", "--why", "y")
            expect("a relieved G.M.'s badge is refused", orc == 0 and " ID:GM-2 " in g2 and rc == 3 and "revoked" in msg)
            rc, msg = run("stand-down", "--by", g2)
            expect("stand-down checks the badge, says to clock out, and writes nothing", rc == 0 and Desk(root).gm().get("on"))
            p = pulse(Desk(root), with_goal=False)
            expect("the pulse reads the size and names the area over its most", any("src is 30 lines" in x for x in p["todo"]))
            expect("the pulse counts the question waiting on the user", any("wait on the user" in x for x in p["todo"]))
    print("0 problems" if not bad else f"{len(bad)} problem(s)")
    return 1 if bad else 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # a console may default to a legacy code page
    sys.exit(selftest())
