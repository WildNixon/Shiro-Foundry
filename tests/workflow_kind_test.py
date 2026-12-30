#!/usr/bin/env python3
"""A workflow as a kind of hire: `python tests/workflow_kind_test.py`.

A workflow is a script that runs many agents. The office takes it as one badge (WFL-n), and:

  - the user's word comes first (`board.py shift set --workflow-ok --words`), and a queued shift carries it;
  - it is refused as a builder or a grader, with no budget, past the profile's caps, on an old usage reading and near
    the usage stop, each time with the way out in the line; a refused hire writes nothing;
  - one badge counts once toward crew_max, however many agents it has;
  - it hands in a report and no commits, and the hand-in names what is missing about its coverage;
  - every command that lists the crew knows it: roster, me, round, rotate, amend, end-shift, handoff, the map;
  - two usage points marked with its badge give what the run cost.

Every command is its own process on a scratch project in a temp folder, at a clock the test sets. Nothing is written
outside it.
"""
import datetime as dt
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
TOOLS = REPO / "tools"
PY = sys.executable
FAILS, OK = [], 0
WORDS = "yes, run the review as a workflow tonight"


def check(name, cond, got=None):
    global OK
    if cond:
        OK += 1
    else:
        FAILS.append(name)
        print(f"FAIL {name}" + (f": {str(got)[-1500:]}" if got is not None else ""))


def main():
    with tempfile.TemporaryDirectory(prefix="foundry-workflow-") as td:
        base = Path(td).resolve()
        root, office_dir = base / "proj", base / "office"
        root.mkdir()
        env = {k: v for k, v in os.environ.items() if not k.startswith(("FOUNDRY_", "GIT_"))}
        env.update(FOUNDRY_ROOT=str(root), FOUNDRY_MAIN=str(root), FOUNDRY_PATHS_OFFICE=str(office_dir),
                   PYTHONDONTWRITEBYTECODE="1", GIT_AUTHOR_NAME="workflow", GIT_AUTHOR_EMAIL="workflow@example.invalid",
                   GIT_COMMITTER_NAME="workflow", GIT_COMMITTER_EMAIL="workflow@example.invalid",
                   GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
        start = time.time()
        state_file = root / "docs" / "progress" / "state.json"

        def run(*args, at=0, **more):
            r = subprocess.run([str(a) for a in args], cwd=str(root), env={**env, **more, "FOUNDRY_NOW": str(start + at)},
                               capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
            return r.returncode, (r.stdout or "") + (r.stderr or "")

        def board(*args, **kw):
            return run(PY, TOOLS / "board.py", *args, **kw)

        def office(*args, **kw):
            return run(PY, TOOLS / "office.py", *args, **kw)

        def state():
            return json.loads(state_file.read_text(encoding="utf-8"))

        def roster():
            return json.loads((office_dir / "roster.json").read_text(encoding="utf-8"))["badges"]

        def put(fn):
            s = state()
            fn(s)
            state_file.write_text(json.dumps(s, indent=1), encoding="utf-8", newline="\n")

        def points(*pairs, stop=80):
            """The state's usage points, as (seconds from the start, percent)."""
            put(lambda s: s.update(usage={"stop": stop, "points": [
                {"at": dt.datetime.fromtimestamp(start + at).astimezone().isoformat(), "weekly": pct} for at, pct in pairs]}))

        def line_of(out):
            return next((x[7:].strip() for x in out.splitlines() if x.startswith("badge: ")), "")

        (root / ".gitignore").write_text("out/\ndocs/progress-map*.html\n", encoding="utf-8", newline="\n")
        run("git", "init", "-q", "-b", "main")
        code, out = board("init")
        check("board.py init writes a shift that allows no workflow", code == 0 and state()["shift"].get("workflow_ok") is False, out)
        run("git", "add", "-A")
        run("git", "-c", "commit.gpgsign=false", "commit", "-q", "-m", "base")
        code, out = office("appoint", "--name", "mgr", "--session", "local_host")
        mgr = line_of(out) or next((w for w in out.splitlines() if "ID:MGR-1" in w), "").strip()
        mgr = mgr[mgr.find("FB1 "):]
        code, out = office("clock-in", "--badge", mgr)
        check("a manager is on the clock", code == 0, out)

        def hire(*args, name="wf", title="reviewer", agents="4", budget="200k", kind="workflow", **kw):
            opts = [*(["--agents", agents] if agents else []), *(["--budget", budget] if budget else []),
                    *(["--title", title] if title else [])]
            return office("hire", "--by", mgr, "--name", name, "--kind", kind, "--job", "read skills/ for contradictions",
                          "--eta", "40m", *opts, *args, **kw)

        def refused(name, got, *words, code=3):
            rc, out = got
            n = len(roster())
            check(name, rc == code and all(w in out for w in words) and out.count("\n") == 1 and n == 1, (rc, out, n))

        # --- the refusals, each with its way out; none leaves a badge ---
        points((0, 20))
        refused("a shift with no workflow_ok refuses a workflow and names the command", hire(), "no workflow_ok",
                "shift set --workflow-ok", "--words")
        code, out = board("shift", "set", "--workflow-ok", "--by", "MGR-1")
        check("--workflow-ok needs the user's own words", code != 0 and "--words" in out and not state()["shift"]["workflow_ok"], out)
        code, out = board("shift", "set", "--off", "--by", "MGR-1", "--words", WORDS)
        check("--off alone is refused", code == 2 and WORDS not in state()["shift"]["when"], out)
        code, out = board("shift", "set", "--workflow-ok", "--by", "MGR-1", "--words", WORDS)
        sh = state()["shift"]
        check("--workflow-ok is recorded like heavy_ok: who, and the user's words", code == 0 and sh["workflow_ok"] is True
              and f'MGR-1: workflow_ok yes, on the user\'s words: "{WORDS}"' in sh["when"], (out, sh))
        code, out = board("shift", "set", "--workflow-ok", "--off", "--by", "MGR-1", "--words", "no more tonight")
        check("--off takes it back", code == 0 and state()["shift"]["workflow_ok"] is False and "workflow_ok no" in state()["shift"]["when"], out)
        refused("... and the hire is refused again", hire(), "no workflow_ok")
        put(lambda s: s["shift"].update(workflow_ok="yes"))
        refused("a workflow_ok typed by hand as text allows nothing", hire(), "no workflow_ok")
        code, out = board("check", "--no-build")
        check("... and the check names it", "shift.workflow_ok" in out and "true or false" in out, out)
        put(lambda s: s["shift"].update(workflow_ok=True))

        refused("never a grader", hire("--lane", "G1", title="grader"), "GRADER", "--kind session")
        refused("never a builder", hire(title="builder"), "BUILDER", "commits")
        refused("never a fixer, which is a builder", hire(title="fixer"), "BUILDER")
        refused("never a cleaner: its card does not take one", hire(title="cleaner"), "not as a workflow", "reviewer, scout and triager")
        refused("no --budget", hire(budget=None), "--budget 200k")
        refused("no --agents", hire(agents=None), "--agents")
        for bad in ("0", "lots", "1.5", "-5", "2g", "", "0.0001k", "1e9"):
            refused(f"--budget={bad!r} is refused", hire(f"--budget={bad}", budget=None), "200k, 1.5M")
        refused("more at once than the profile's cap", hire(agents="5"), "limits.workflow_agents (4)", "--total")
        refused("more in the run than the profile's cap", hire("--total", "13"), "limits.workflow_total (12)", "two runs")
        refused("a total under what runs at once", hire("--total", "3"), "--total 3")
        refused("no agent at all", hire(agents="0"), "at least 1")
        refused("--agents on a temp", hire(kind="temp", budget=None), "--kind workflow")
        refused("--limit counts lines, and a workflow has none", hire("--limit", "engine=10"), "--limit", "commits nothing")
        check("a fresh usage reading is asked for when the last is over 4 hours old",
              (r := hire(at=4 * 3600 + 5, FOUNDRY_LIMITS_MANAGER_STALE_MIN="9999"))[0] == 3 and "board.py" in r[1]
              and "usage <percent>" in r[1] and len(roster()) == 1, r)
        points()
        refused("no usage reading at all", hire(), "no usage point recorded", "usage <percent>")
        points((0, 70))
        refused("a usage reading within the margin of the stop", hire(), "limits.workflow_usage_margin", "10 points")
        points((0, 95))
        refused("... and one past it", hire(), "limits.workflow_usage_margin")
        got = hire(FOUNDRY_LIMITS_WORKFLOW_USAGE_MARGIN="-50")
        refused("a margin below zero lets no run start past the stop", got, "limits.workflow_usage_margin", "0 points")
        points((3 * 86400, 20))
        refused("a reading dated days ahead is no fresh one", hire(), "fresh reading", "usage <percent>")

        # --- the hire ---
        points((0, 69.5))
        code, out = hire("--total", "8", "--files", "skills/", "--force-files")
        wf = line_of(out)
        rec = roster().get("WFL-01") or {}
        check("a workflow just outside the margin is hired as one badge, one of crew_max", code == 0 and "crew 1 of 4" in out
              and rec.get("kind") == "WORKFLOW" and (rec["agents"], rec["total"], rec["budget"]) == (4, 8, 200000), (out, rec))
        check("... whose host is the hiring manager's session", rec.get("host_badge") == "MGR-1" and rec.get("host_session") == "local_host"
              and rec.get("session") is None, rec)
        brief = out[out.find("--- brief"):]
        for part in ("at most 4 at once and 8 in the whole run", "Budget: 200k tokens", "Run: <", "Agents: <", "Not covered: <",
                     "clock-in --badge", "handin --badge", "--badge WFL-01 --when before", "--when after", "worktree of the agent's own",
                     "never a grade and never a milestone", "read skills/ for contradictions", "Files: skills/"):
            check(f"the brief says {part!r}", part in brief, brief)
        check("the brief sends nobody to commit", "git add" not in brief and "--commits" not in brief, brief)
        other = office("brief", "WFL-01", "--by", mgr)[1]
        check("`brief` reprints it", other[other.find("You start one"):].strip() == brief[brief.find("You start one"):].strip(), other)
        check("the standing part comes first, so two runs share their opening",
              brief.find("WFL-01") > len(brief) // 2, (brief.find("WFL-01"), len(brief)))

        def lone(name, got, *words):
            check(name, got[0] == 3 and all(w in got[1] for w in words) and len(roster()) == 2, got)
        lone("a second run is counted with the first against the cap", hire(agents="1", name="w2"), "beside the 4 of WFL-01", "limits.workflow_agents")
        lone("an unknown amount of crew stays refused", office("assign", "WFL-01", "--session", "local_x"), "runs in its host's")
        put(lambda s: s["shift"].update(crew_max=1))
        lone("the one badge fills a crew_max of 1", office("hire", "--by", mgr, "--name", "t", "--title", "scout", "--kind", "temp",
             "--job", "x", "--eta", "10m"), "crew_max of 1", "WFL-01")
        put(lambda s: s["shift"].update(crew_max=2))
        code, out = office("hire", "--by", mgr, "--name", "t", "--title", "scout", "--kind", "temp", "--job", "read", "--eta", "10m")
        check("beside it there is room for one more in a crew of 2", code == 0 and "crew 2 of 2" in out, out)
        office("clock-out", "--by", mgr, "--id", "TMP-01", "--result", "cancelled")

        # --- its cost ---
        code, out = board("usage", "40", "--badge", "WFL-01", "--when", "before")
        check("a usage point is marked with the run", code == 0 and state()["usage"]["points"][-1]["badge"] == "WFL-01"
              and state()["usage"]["points"][-1]["when"] == "before", out)
        n = len(state()["usage"]["points"])
        for name, args in (("--badge with no --when", ("--badge", "WFL-01")), ("--when with no --badge", ("--when", "after")),
                           ("a --when that is neither", ("--badge", "WFL-01", "--when", "during")),
                           ("a badge nobody holds", ("--badge", "WFL-77", "--when", "after"))):
            code, out = board("usage", "41", *args)
            check(f"{name} records nothing", code == 2 and len(state()["usage"]["points"]) == n, out)

        kept = (office_dir / "roster.json").read_bytes()
        (office_dir / "roster.json").write_text("{", encoding="utf-8")
        code, out = board("usage", "41", "--badge", "WFL-01", "--when", "after")
        (office_dir / "roster.json").write_bytes(kept)
        check("a roster that cannot be read is said, not taken for a badge nobody holds", code == 2 and "cannot be read" in out
              and "on no roster line" not in out and len(state()["usage"]["points"]) == n, out)
        code, out = board("checkpoint", "add", "--lane", "G1", "--milestone", "M1", "--grader", "WFL-01 wf")
        check("a checkpoint takes no workflow as its grader", code == 3 and "never grades" in out and not state()["checkpoints"], out)
        board("checkpoint", "add", "--lane", "G1", "--milestone", "M1", "--builder", "EMP-01")
        code, out = board("checkpoint", "set", "G1", "--grader", "WFL-01")
        check("... nor is one set later", code == 3 and "never grades" in out and not state()["checkpoints"][0]["grader"], out)

        # --- on the clock ---
        code, out = office("clock-in", "--badge", wf)
        check("the run clocks in", code == 0, out)
        out = office("roster")[1]
        check("the roster shows the run, its size and its host", "WFL-01 wf (host MGR-1 local_host) reviewer workflow" in out
              and "up to 4 agents at once, 8 in the run, budget 200k tokens" in out, out)
        out = office("me", "--badge", wf)[1]
        check("`me` says where it runs and sends it to no branch", "it runs in MGR-1 local_host" in out and "never commit here" not in out, out)
        out = office("round")[1]
        check("the round lists it with its host, and asks for no session", "runs in MGR-1 local_host" in out and "with no session" not in out, out)
        out = office("round", at=3600)[1]
        check("a silent run reads STALE in the round, by its host", "WFL-01 wf (reviewer) is STALE" in out and "it runs in MGR-1 local_host" in out, out)
        code, out = office("amend", "WFL-01", "--by", mgr, "--job", "read skills/gym only")
        check("amend takes a new job and says who cannot read it", code == 0 and "agents already running" in out
              and roster()["WFL-01"]["job"] == "read skills/gym only", out)
        code, out = office("amend", "WFL-01", "--by", mgr, "--limit", "engine=5")
        check("amend gives it no line limit", code == 3 and "commits nothing" in out, out)
        out = office("host", "WFL-01")[1]
        check("host names the session it runs in", "host MGR-1 local_host" in out and "recorded at the hire" in out, out)
        code, out = board("build")
        page = next(iter((root / "docs").glob("progress-map*.html"))).read_text(encoding="utf-8")
        check("the map's crew tile knows the kind", code in (0, 1) and "reviewer · workflow" in page and "up to 4 agents at once" in page
              and "runs in MGR-1 local_host" in page, out)
        b = json.loads(board("brief", "--keys", "crew,shift,usage")[1])
        tile = next((x for x in b["crew"] if x["id"] == "WFL-01"), {})
        check("the board's brief carries the kind, the size and workflow_ok", tile.get("kind") == "WORKFLOW" and tile.get("agents") == 4
              and tile.get("budget") == 200000 and b["shift"]["workflow_ok"] is True and "runs" not in b["usage"], b)

        # --- the end of the shift, and the session under the run ---
        code, out = office("end-shift", "--by", mgr)
        check("end-shift keeps a run that is going, as it keeps a temp, and names the session it ends with",
              code == 0 and "clocked out: none" in out and "WFL-01 is a workflow still going in MGR-1 local_host" in out, out)
        code, out = office("handoff", "--by", mgr, "--out", base / "handoff.md")
        text = (base / "handoff.md").read_text(encoding="utf-8")
        check("the hand-off says the run ends with its session", "runs in MGR-1 local_host and ends with that session" in text, text)
        code, out = office("appoint", "--name", "next", "--relieve", "--session", "local_next", at=60)
        mgr2 = next((x for x in out.splitlines() if "ID:MGR-2" in x), "")
        mgr2 = mgr2[mgr2.find("FB1 "):].strip()
        office("clock-in", "--badge", mgr2, at=60)
        out = office("rotate", "--by", mgr2, at=61)[1]
        check("the old manager's session is on hold while the run is in it", any(x.strip().startswith("HOLD") and "local_host" in x
              and "the workflow WFL-01 runs in it" in x for x in out.splitlines()), out)

        # --- the hand-in ---
        code, out = office("handin", "--badge", wf, at=70)
        check("a hand-in with no report is NOT READY", code == 1 and "no report" in out, out)
        code, out = office("handin", "--badge", wf, "--text", "one finding", at=71)
        check("a report that says nothing of its coverage is taken, with each missing line named", code == 0
              and all(f"no line `{k}: ...`" in out for k in ("Run", "Agents", "Not covered")), out)
        report = "# Review\n\n- **Run:** wf_12\n- **Agents:** 7 (1 gave no answer: references/)\nNot covered: references/, nobody read it\n\n[]\n"
        (base / "r.md").write_text(report, encoding="utf-8", newline="\n")
        code, out = office("handin", "--badge", wf, "--file", base / "r.md", at=72)
        filed = (office_dir / "handins" / "WFL-01.md").read_text(encoding="utf-8")
        check("a whole report is READY with nothing to say about it", code == 0 and "READY (0 problem(s), 0 warning(s))" in out
              and "Not covered: references/, nobody read it" in filed and "no branch and no commits" in filed
              and "- branch:" not in filed, (out, filed))
        (base / "bom.md").write_bytes(b"\xef\xbb\xbfRun: wf_12\r\nAgents: 7\r\nNot covered: nothing\r\n")
        out = office("handin", "--badge", wf, "--file", base / "bom.md", at=72)[1]
        check("a report a Windows editor wrote is read from its first line", "0 warning(s)" in out, out)
        out = office("handin", "--badge", wf, "--text", report.replace("** 7", "** 9"), at=73)[1]
        check("more agents than the hire allowed is said", "9 agents ran and the hire allowed 8" in out, out)
        (root / "stray.txt").write_text("x", encoding="utf-8")
        out = office("handin", "--badge", wf, "--file", base / "r.md", at=74)[1]
        check("a file the run left in the main checkout is said", "stray.txt" in out and "writes nothing there" in out, out)
        (root / "stray.txt").unlink()
        code, out = office("handin", "--badge", wf, "--file", base / "r.md", "--commits", "abc1234", at=75)
        check("it hands in no commits", code == 3 and "commits nothing" in out, out)
        code, out = office("clock-out", "--badge", wf, "--result", "done", "--commits", "HEAD", at=76)
        check("... and clocks out with none", code == 3 and "commits nothing" in out, out)
        code, out = office("clock-out", "--badge", wf, "--result", "done", at=77)
        check("the run clocks out", code == 0 and "no hand-in on record" not in out, out)
        out = office("round", at=78)[1]
        check("the round asks for the reading after it", "the workflow WFL-01 has ended" in out and "--badge WFL-01 --when after" in out, out)
        code, out = board("usage", "43.5", "--badge", "WFL-01", "--when", "after")
        check("the reading after prints what the run cost", code == 0 and "40% before, 43.5% after: 3.5 point(s)" in out, out)
        runs = json.loads(board("brief", "--keys", "usage")[1])["usage"].get("runs")
        check("... and the brief has it", runs and runs[0]["badge"] == "WFL-01" and runs[0]["points"] == 3.5, runs)
        out = office("round", at=79)[1]
        check("... and the round asks no more", "WFL-01 has ended" not in out, out)
        out = office("rotate", "--by", mgr2, at=80)[1]
        check("the run over, its session is held no longer", "WFL-01 runs in it" not in out, out)

        # --- a run nobody started, at the end of the shift; and one the manager ends ---
        mgr = mgr2
        code, out = hire(name="never", title="triager", at=90)
        check("a triager is hired as one", code == 0 and "WFL-02" in out, out)
        code, out = office("end-shift", "--by", mgr, at=91)
        check("a run that never clocked in is lost at end-shift, like a temp", "clocked out: WFL-02" in out, out)
        code, out = hire(name="going", title="scout", at=92)
        office("clock-in", "--badge", line_of(out), at=93)
        code, out = office("end-shift", "--by", mgr, "--lose-temps", at=94)
        check("--lose-temps ends one still going", code == 0 and "clocked out: WFL-03" in out, out)

        # --- the G.M. logs an action on one run ---
        code, out = office("gm", "--name", "desk", "--words", "you are the G.M. today", at=95)
        gm = next((x for x in out.splitlines() if "ID:GM-1" in x), "")
        gm = gm[gm.find("FB1 "):].strip()
        office("clock-in", "--badge", gm, at=95)

        def act(*args):
            return run(PY, TOOLS / "gm.py", "act", "--by", gm, "--what", "asked for a narrower run", "--why", "it read too much", *args, at=96)
        code, out = act("--kind", "workflow", "--badge", "WFL-03")
        check("gm.py act logs against the run's badge", code == 0 and "WFL-03" in out
              and "workflow WFL-03: asked for" in run(PY, TOOLS / "gm.py", "actions", at=97)[1], out)
        for name, args in (("a badge that is no workflow", ("--kind", "workflow", "--badge", "TMP-01")),
                           ("a badge nobody holds", ("--kind", "workflow", "--badge", "WFL-88")),
                           ("another kind of action", ("--kind", "stop", "--badge", "WFL-03"))):
            code, out = act(*args)
            check(f"... and refuses {name}", code != 0 and "refused" in out, out)
        code, out = run(PY, TOOLS / "gm.py", "act", "--by", gm, "--kind", "resize", "--what", "set workflow_ok on the shift",
                        "--why", "x", at=96)
        check("a workflow's leave is the user's: the G.M. needs their words", code != 0 and "'workflow_ok'" in out, out)
        code, out = act("--kind", "workflow")
        check("the older sense of the kind needs no badge", code == 0 and "logged: workflow: asked" in out, out)

        # --- the queue ---
        for sid, ok in (("s2", True), ("s3", "yes")):
            (base / f"{sid}.json").write_text(json.dumps({"id": sid, "title": sid, "crew_max": 2, "workflow_ok": ok,
                                                          "blocks": [{"title": "b"}]}), encoding="utf-8")
        code, out = board("queue", "add", "--file", base / "s2.json")
        code2, out2 = board("queue", "add", "--file", base / "s3.json")
        check("a queued shift takes workflow_ok, true or false only", code == 0 and code2 == 2 and "workflow_ok" in out2, (out, out2))
        code, out = board("promote")
        check("promote carries it", code == 0 and state()["shift"]["id"] == "s2" and state()["shift"]["workflow_ok"] is True, out)

        # --- during a freeze the two new edits are held like the others, and applied after it ---
        office("freeze", "on", "--by", mgr, "--why", "counted G1", "--max", "1h", at=98)
        code, out = board("shift", "set", "--workflow-ok", "--off", "--by", "MGR-2", "--words", "stop them now", at=98)
        code2, out2 = board("usage", "44", "--badge", "WFL-03", "--when", "before", at=98)
        check("a freeze holds both", code == 0 and code2 == 0 and state()["shift"]["workflow_ok"] is True
              and not any(p.get("badge") == "WFL-03" for p in state()["usage"]["points"]), (out, out2))
        office("freeze", "off", "--by", mgr, at=99)
        code, out = board("note", "--by", "MGR-2", "the freeze is over", at=99)
        check("... and the next edit after it applies them", code == 0 and state()["shift"]["workflow_ok"] is False
              and any(p.get("badge") == "WFL-03" and p["when"] == "before" for p in state()["usage"]["points"]), out)
        put(lambda s: s["shift"].update(workflow_ok=True))

        # --- a week that turned over in the middle of a run has no difference ---
        points((0, 60), (10, 5))
        put(lambda s: [p.update(badge="WFL-03", when=w) for p, w in zip(s["usage"]["points"], ("before", "after"))])
        r = json.loads(board("brief", "--keys", "usage")[1])["usage"]["runs"][0]
        check("a reading that fell gives no difference", r["points"] is None and "reset" in r["text"], r)

        # --- the profile: a project's own card ---
        (root / ".foundry").mkdir(exist_ok=True)
        toml = root / ".foundry" / "foundry.toml"
        toml.write_text('[titles.auditor]\nlike = "reviewer"\nkinds = ["session"]\n[titles.sweeper]\nlike = "builder"\n'
                        'kinds = ["workflow"]\n[limits]\nworkflow_agents = 6\n', encoding="utf-8", newline="\n")
        points((0, 20))
        code, out = hire(title="auditor", at=100)
        check("a card that takes only sessions takes no workflow", code == 3 and "title auditor is hired as session, not as a workflow" in out, out)
        code, out = hire(title="sweeper", at=100)
        check("no card makes a workflow a builder", code == 3 and "BUILDER" in out, out)
        code, out = hire(agents="5", budget="1.5M", at=100)
        check("the profile's cap is the one that counts, and 1.5M is read", code == 0 and "budget 1.5M tokens" in out
              and roster()["WFL-04"]["budget"] == 1500000, out)
        code, out = hire(agents="1", budget="2.01k", at=101)
        check("a budget no float holds exactly is read as typed", code == 0 and roster()["WFL-05"]["budget"] == 2010, out)
    print(f"workflow_kind_test: {OK} ok, {len(FAILS)} failed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
