#!/usr/bin/env python3
"""journal.py's own cases: `python tests/journal_selftest.py`, or `python tools/journal.py selftest`."""
import json
import os
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # nothing is written outside the temp folder, a .pyc included
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import foundry_profile as fp  # noqa: E402
import office  # noqa: E402
import journal  # noqa: E402
from journal import append_j, facts, fold, jfile, lessons, me, parse_crews, parse_ids, read_j, warnings  # noqa: E402


def selftest():
    """Every check runs in one temp folder, which is removed at the end whether they pass or not."""
    import tempfile
    tmp = Path(tempfile.mkdtemp(prefix="foundry-journal-selftest-")).resolve()  # its real name, so paths compare
    try:
        code = _selftest(tmp)
    finally:
        fp.remove_tree(tmp)
    if tmp.exists():
        print(f"FAIL the selftest left its temp folder behind: {tmp}")
        return 1
    return code


def _selftest(tmp):
    state = {"shift": {"id": "test-shift", "crew_max": 3}, "rota": {"slots": office.DEFAULT_SLOTS}}
    (tmp / "state.json").write_text(json.dumps(state), encoding="utf-8")
    d = tmp / "office"
    d3 = tmp / "office-other"  # a second crew's office, for the lessons that pass between them
    crews = {"FOUNDRY_CREW": "home", "FOUNDRY_LESSONS": json.dumps({"other": str(d3 / "journal" / "carry-home.jsonl")})}
    env = {**os.environ, "FOUNDRY_PATHS_OFFICE": str(tmp / "office"), "FOUNDRY_PATHS_STATE": str(tmp / "state.json"), **crews}
    os.environ.update(crews)  # facts() and warnings() are also called in this process
    # the clock starts 5 h before a slot's end, so the plan is due 4 h in
    _, _, s1 = office.slot_at(office.DEFAULT_SLOTS, 1_800_000_000.0)
    t0 = s1 - 5 * 3600
    due = 4 * 3600
    cases = fp.Cases("journal")
    here = str(Path(journal.__file__).resolve())
    officepy = str(Path(journal.__file__).resolve().parent / "office.py")

    def run(script, *args, at=0.0, e=None):
        r = subprocess.run([sys.executable, script, *args], capture_output=True, text=True, encoding="utf-8",
                           env={**(e or env), "FOUNDRY_NOW": str(t0 + at)}, timeout=60)
        return r.returncode, r.stdout + r.stderr

    def j(*args, at=0.0, e=None):
        return run(here, *args, at=at, e=e)

    def expect(what, cond, detail=""):
        cases.expect(what, cond, str(detail).strip()[:400])

    def refused(what, words, *args, at=0.0, e=None):
        """One case: the command is refused, and says these words."""
        rc, out = j(*args, at=at, e=e)
        expect(what, rc != 0 and words in out, out)

    def made(name, manager=None):
        """A new office folder with an empty roster."""
        (tmp / name).mkdir()
        (tmp / name / "roster.json").write_text(json.dumps({"v": 1, "manager": manager, "badges": {}}),
                                                encoding="utf-8")
        return tmp / name

    def added(at, what=None):
        """One `add` event as the file holds it; with no text, one that lacks its kind and what."""
        return json.dumps({"at": t0 + at, "ev": "add", "by": "MGR-1",
                           **({"kind": "hole", "what": what} if what else {})})

    def badge_of(out):
        return next(l[len("badge: "):] for l in out.splitlines() if l.startswith("badge: "))

    def warns(at, on=True):
        return warnings(d, json.loads((tmp / "state.json").read_text(encoding="utf-8")), t0 + at, on)

    def stand(at):
        os.environ["FOUNDRY_PATHS_OFFICE"] = str(d)
        try:
            return facts(d, json.loads((tmp / "state.json").read_text(encoding="utf-8")), t0 + at)["state"]
        finally:
            os.environ.pop("FOUNDRY_PATHS_OFFICE", None)

    os.environ["FOUNDRY_PATHS_OFFICE"] = str(d)  # warnings() reads the roster through the office
    _, out = run(officepy, "appoint", "--name", "mgr-a", "--this-slot")
    mgr = badge_of(out)
    run(officepy, "clock-in", "--badge", mgr, at=10)
    _, out = run(officepy, "hire", "--by", mgr, "--name", "b1", "--role", "builder", "--kind", "session", "--job", "x", "--eta", "60m", at=20)
    b1 = badge_of(out)
    _, out = run(officepy, "hire", "--by", mgr, "--name", "r1", "--role", "reviewer", "--kind", "temp", "--job", "y", "--eta", "60m", at=21)
    r1 = badge_of(out)
    run(officepy, "clock-in", "--badge", b1, at=30)

    rc, out = j("due", at=40)
    expect("an empty journal before the due time reads OPEN", rc == 0 and "shift journal OPEN" in out, out)
    expect("no warning before the due time", warns(40) == [], warns(40))

    # the crew's limited form
    rc, out = j("add", "--badge", b1, "--kind", "hole", "--what", "the brief names a file that is vendored",
                "--fix", "hire warns on vendored paths", "--where", "office.py hire", at=100)
    expect("an employee logs an entry with its badge", rc == 0 and out.startswith("J1 logged by EMP-01 (hole)"), out)
    tampered = b1.replace("ROLE:BUILDER", "ROLE:MANAGER")
    refused("a tampered line is refused", "signature",
            "add", "--badge", tampered, "--kind", "hole", "--what", "x", at=101)
    refused("an unknown kind is refused", "--kind is one of",
            "add", "--badge", b1, "--kind", "bug", "--what", "x", at=102)
    refused("an entry with no text is refused", "--what",
            "add", "--badge", b1, "--kind", "hole", "--what", "  ", at=103)
    refused("--from is the manager's", "--from is the manager's",
            "add", "--badge", b1, "--kind", "hole", "--what", "x", "--from", "EMP-02", at=104)
    for cmd in (("plan", "J1", "--fix", "x"), ("set", "J1", "--status", "dropped", "--note", "x"), ("ready",),
                ("approve", "--words", "yes do it"), ("show",), ("due", "--end", "23:00")):
        refused(f"an employee's line is refused for `{cmd[0]}`", "not the current manager",
                cmd[0], "--by", b1, *cmd[1:], at=105)
    rc, out = j("add", "--badge", r1, "--kind", "improvement", "--what", "reviewer briefs could name the diff command", at=110)
    expect("a temp that never clocked in may still log (a genuine badge is enough)", rc == 0 and out.startswith("J2 "), out)
    rc, out = j("mine", "--badge", b1, at=111)
    expect("mine lists the employee's own entries only", rc == 0 and "J1 hole OPEN" in out and "J2" not in out, out)
    # the read-only show for an employee: the named entries only
    rc, out = j("show", "--badge", b1, "J2", at=112)
    expect("an employee reads a named entry with its badge", rc == 0 and "J2 improvement OPEN" in out
           and "reviewer briefs could name the diff command" in out and "J1 " not in out, out)
    refused("an employee's show names the entries", "name the entries", "show", "--badge", b1, at=112)
    refused("--all stays the manager's", "--all is the manager's", "show", "--badge", b1, "--all", "J1", at=112)
    refused("an unknown id is refused", "no journal entry J9", "show", "--badge", b1, "J9", at=112)
    refused("a tampered line is refused for show", "signature", "show", "--badge", tampered, "J1", at=112)
    refused("show with neither line is refused", "--badge", "show", "J1", at=112)
    roster_f = d / "roster.json"
    roster_text = roster_f.read_text(encoding="utf-8")
    ro = json.loads(roster_text)
    ro["badges"][office.parse_line(r1)[0]["ID"]].update(revoked=t0 + 112, revoked_why="selftest")
    roster_f.write_text(json.dumps(ro), encoding="utf-8")
    refused("a revoked badge is refused for show", "revoked", "show", "--badge", r1, "J2", at=113)
    roster_f.write_text(roster_text, encoding="utf-8")
    n_lines = len(jfile(d).read_text(encoding="utf-8").splitlines())
    expect("refused commands write nothing", n_lines == 2, n_lines)

    # the manager's
    whatf = tmp / "what.txt"
    whatf.write_text("I queued a job with a compound\nduration and the queue refused it", encoding="utf-8")
    rc, out = j("add", "--by", mgr, "--kind", "failure", "--what-file", str(whatf), "--fix", "rq reads XhYm", at=120)
    expect("the manager logs its own failure, text from a file, on one line",
           rc == 0 and "J3 logged by MGR-1 (failure): I queued a job with a compound duration and the queue" in out, out)
    rc, out = j("add", "--by", mgr, "--kind", "hole", "--what", "same as J1, from the hand-in", "--from", "EMP-01", at=121)
    expect("the manager logs for a crew member", rc == 0 and out.startswith("J4 "), out)
    refused("--from an unknown badge is refused", "no such badge",
            "add", "--by", mgr, "--kind", "hole", "--what", "x", "--from", "EMP-77", at=122)
    rc, out = j("mine", "--badge", b1, at=123)
    expect("mine also lists entries logged for the employee", "J4" in out and "J3" not in out, out)
    rc, out = j("show", "--by", mgr, at=124)
    expect("show lists the live entries and where the plan stands",
           rc == 0 and all(f"J{n} " in out for n in (1, 2, 3, 4)) and "no plan yet: J1, J2, J3, J4" in out
           and "draft fix: rq reads XhYm" in out, out)

    refused("ready is refused while an entry has no plan, and names them", "J1, J2, J3, J4 has no plan",
            "ready", "--by", mgr, at=130)
    rc, out = j("plan", "--by", mgr, "J1,J3", "--fix", "one builder: hire warns; rq duration parser", "--files",
                "tools/office.py, tools/rq.py", "--how", "builder", at=140)
    expect("plan takes a list of ids", rc == 0 and "planned J1, J3" in out, out)
    refused("an unknown id is refused", "no journal entry J9", "plan", "--by", mgr, "J9", "--fix", "x", at=141)
    refused("covered needs --of or --note", "covered:", "set", "--by", mgr, "J4", "--status", "covered", at=142)
    refused("--of the entry itself is refused", "itself",
            "set", "--by", mgr, "J4", "--status", "covered", "--of", "J4", at=143)
    rc, out = j("set", "--by", mgr, "J4", "--status", "covered", "--of", "J1", at=144)
    expect("a duplicate is covered by the first", rc == 0 and "J4: covered" in out, out)
    refused("dropped needs a reason", "--note says why", "set", "--by", mgr, "J2", "--status", "dropped", at=145)
    refused("fixed needs a commit or a note", "fixed:", "set", "--by", mgr, "J2", "--status", "fixed", at=146)
    refused("a commit the repo does not hold is refused (a crew with no git: any commit)",
            "does not hold" if hasattr(office, "git") else "keeps no git",
            "set", "--by", mgr, "J2", "--status", "fixed", "--commit", "0123456789abcdef0123456789abcdef01234567",
            at=147)
    rc, out = j("set", "--by", mgr, "J2", "--status", "left", "--note", "to the next slot's manager: brief template", at=148)
    expect("left names an owner", rc == 0 and "J2: left" in out, out)
    refused("a closed entry is not planned again", "closed already", "plan", "--by", mgr, "J4", "--fix", "x", at=149)

    expect("past the due time with no ready plan, the check warns",
           len(warns(due + 60)) == 1 and "is not ready" in warns(due + 60)[0], warns(due + 60))
    expect("no warning with no manager on the clock", warns(due + 60, on=False) == [])
    expect("the state reads OPEN before the due time and DUE after", stand(due - 60) == "OPEN" and stand(due + 60) == "DUE")

    refused("approve before ready is refused", "no ready plan",
            "approve", "--by", mgr, "--words", "yes, go", at=due - 700)
    rc, out = j("ready", "--by", mgr, at=due - 600)
    plan_file = next(iter(sorted((d / "journal").glob("plan-*.md"))), None)
    text = plan_file.read_text(encoding="utf-8") if plan_file else ""
    expect("ready writes the plan file and says who to ask",
           rc == 0 and "on time" in out and "2 for the user's approval: J1, J3" in out and plan_file is not None, out)
    expect("the plan file has the approval table, the left entry and the closed one",
           "## For your approval (2)" in text and "| J1 | hole | EMP-01 |" in text and "tools/office.py, tools/rq.py" in text
           and "## Left to an owner (1)" in text and "| J2 |" in text and "COVERED: see J1" in text, text)
    expect("a ready plan awaiting approval warns after the due time, not before",
           warns(due - 500) == [] and len(warns(due + 60)) == 1 and "waits for the user's approval of J1, J3" in warns(due + 60)[0],
           warns(due + 60))
    refused("approval needs the user's words", "user's own words", "approve", "--by", mgr, "--words", " ", at=due - 400)
    refused("approving an entry outside the plan is refused", "not in the ready plan",
            "approve", "--by", mgr, "--words", "yes", "--only", "J2", at=due - 399)
    rc, out = j("approve", "--by", mgr, "--words", "approve all but the queue one", "--except", "J3", at=due - 390)
    expect("the user approves all but one", rc == 0 and "approved by the user" in out and ": J1" in out
           and "not approved: J3" in out, out)
    expect("one entry still unapproved keeps the plan READY", stand(due - 380) == "READY")
    text = plan_file.read_text(encoding="utf-8")
    expect("approve rewrites the plan file's heading with the user's words and what was left out",
           "## Approved (approve all but the queue one): J1; not approved: J3\n" in text and "For your approval" not in text, text)
    rc, out = j("set", "--by", mgr, "J3", "--status", "dropped", "--note", "the user: not now", at=due - 370)
    expect("with the rest dropped on the user's word the plan is APPROVED, and the check is quiet",
           rc == 0 and stand(due + 60) == "APPROVED" and warns(due + 60) == [], warns(due + 60))

    refused("planning an approved entry again is refused without --reopen, and says the approval would be cleared",
            "J1 has the user's approval, and a new plan would clear it",
            "plan", "--by", mgr, "J1,J2", "--fix", "a different fix", at=due - 301)
    expect("the refused plan leaves the approval standing", stand(due + 60) == "APPROVED")
    rc, out = j("plan", "--by", mgr, "J1", "--fix", "a different fix", "--reopen", at=due - 300)
    expect("planning an approved entry again with --reopen clears its approval",
           rc == 0 and "it is cleared" in out and stand(due + 60) == "DUE", out)
    rc, out = j("ready", "--by", mgr, at=due + 120)
    expect("a late ready says how late", rc == 0 and "past its due time" in out, out)
    rc, out = j("approve", "--by", mgr, "--words", "ok", at=due + 130)
    expect("approve takes the whole ready plan", rc == 0 and ": J1" in out and stand(due + 140) == "APPROVED", out)
    rc, out = j("add", "--badge", b1, "--kind", "hole", "--what", "a late one", at=due + 200)
    expect("an entry logged after the plan makes it DUE again", rc == 0 and stand(due + 210) == "DUE")
    j("plan", "--by", mgr, "J5", "--fix", "y", at=due + 220)
    refused("an entry planned after the plan file cannot be approved until ready runs again", "run ready again",
            "approve", "--by", mgr, "--words", "ok", at=due + 230)
    rc, out = run(officepy, "end-shift", "--by", mgr, at=due + 240)
    expect("office.py end-shift names a journal that is not approved", rc == 0 and "the shift journal is DUE" in out, out)
    rc, out = j("set", "--by", mgr, "J5", "--status", "fixed", "--note", "an office file, not in git", at=due + 250)
    rc, out = j("set", "--by", mgr, "J5", "--status", "open", at=due + 260)
    rc2, out2 = j("show", "--by", mgr, "--json", at=due + 261)
    js = json.loads(out2) if rc2 == 0 else {}
    expect("a reopened entry keeps its plan and reads planned",
           rc == 0 and next((x["status"] for x in js.get("entries", []) if x["id"] == "J5"), "") == "planned", out2)
    rc, out = j("ready", "--by", mgr, at=due + 300)
    text = sorted((d / "journal").glob("plan-*.md"))[-1].read_text(encoding="utf-8")
    expect("the next plan lists the approved entry as carried and the new one for approval",
           rc == 0 and "## Approved earlier, not done yet (1)" in text and "## For your approval (1)" in text
           and "| J5 |" in text and "| J3 |" not in text, text)
    expect("ready says how many approved entries are not closed and names the oldest (T3)",
           "approved and not closed: 1; the 1 oldest: J1" in out, out)
    expect("journal.md is written for a person", (d / "journal" / "journal.md").is_file()
           and "J1 hole PLANNED (approved)" in (d / "journal" / "journal.md").read_text(encoding="utf-8"))

    # lessons between crews: J1 is planned and approved, J5 planned and not approved, J2 left, J3 dropped, J4 covered
    T = due + 400
    outbox = d / "journal" / "carry-other.jsonl"

    def box():
        return [json.loads(l) for l in outbox.read_text(encoding="utf-8").splitlines()] if outbox.is_file() else None

    expect("the plan file marks an entry nobody decided on with ?", "Also for |" in text and "| ? |" in text, text)
    rc, out = j("ready", "--by", mgr, at=T)
    expect("ready names the entries with no carry decision", rc == 0 and "also holds for other: J1, J5" in out, out)
    refused("carrying to an unknown crew is refused", "This office knows other",
            "carry", "--by", mgr, "J1,J5", "--to", "mars", at=T + 1)
    refused("an employee's line is refused for `carry`", "not the current manager",
            "carry", "--by", b1, "J1", "--to", "other", at=T + 2)
    refused("an employee's line is refused for `take`", "not the current manager", "take", "--by", b1, at=T + 3)
    rc, out = j("carry", "--by", mgr, "J1,J5", "--to", "other", "--note", "their form: a stage folder", at=T + 4)
    expect("an approved entry reaches the other crew's outbox; one not approved waits",
           rc == 0 and "in the outbox now (J1)" in out and "J5 reaches the outbox once" in out
           and [r["id"] for r in box() or []] == ["J1"] and box()[0]["crew"] == "home", out)
    rc, out = j("carry", "--by", mgr, "J3", "--to", "other", at=T + 5)
    expect("a dropped entry never leaves", rc == 0 and [r["id"] for r in box()] == ["J1"], box())
    rc, out = j("add", "--badge", b1, "--kind", "improvement", "--what", "name the report file in the brief", "--carry", "other", at=T + 6)
    expect("an employee may say a lesson is general when it logs it", rc == 0 and out.startswith("J6 "), out)
    rc, out = j("plan", "--by", mgr, "J6", "--fix", "brief template line", "--carry", "none", at=T + 7)
    rc2, out2 = j("show", "--by", mgr, at=T + 8)
    expect("plan --carry none overrides it", rc == 0 and "J6 improvement PLANNED " in out2 and "J1 hole PLANNED (approved) (carries to other)" in out2
           and "J5 hole PLANNED (carries to other, once fixed or approved)" in out2, out2)

    # the other crew takes them
    env3 = {**env, "FOUNDRY_PATHS_OFFICE": str(d3), "FOUNDRY_CREW": "other",
            "FOUNDRY_LESSONS": json.dumps({"home": [str(outbox), str(tmp / "backlog.jsonl"), str(tmp / "missing.jsonl")]})}
    (tmp / "backlog.jsonl").write_text(
        json.dumps({"crew": "home", "id": "B-08", "kind": "hole", "what": "nothing may change in main during a counted run",
                    "fix": "freeze rule", "where": "manager SKILL.md", "other_form": "no stage install during a counted run",
                    "target": ["manager SKILL.md", "office.py"]}) + "\n"
        + json.dumps({"crew": "other", "id": "X1", "what": "its own lesson"}) + "\n{torn\n", encoding="utf-8")
    _, out = run(officepy, "appoint", "--name", "mgr-o", "--this-slot", at=T + 10, e=env3)
    mgr3 = badge_of(out)
    run(officepy, "clock-in", "--badge", mgr3, at=T + 11, e=env3)
    rc, out = j("take", "--by", mgr3, "--list", at=T + 12, e=env3)
    expect("take --list shows what waits and writes nothing", rc == 0 and "home J1 hole:" in out and "home B-08 hole:" in out
           and "2 wait" in out and "missing.jsonl: no such file yet" in out and "X1" not in out and not jfile(d3).exists(), out)
    rc, out = j("due", at=T + 13, e=env3)
    expect("due counts the lessons that wait", rc == 0 and "2 lessons from home wait" in out, out)
    rc, out = j("take", "--by", mgr3, "--max", "1", at=T + 14, e=env3)
    expect("take brings in the first as an open entry", rc == 0 and "J1 taken from home J1 (hole)" in out and "1 more wait" in out, out)
    rc, out = j("take", "--by", mgr3, at=T + 15, e=env3)
    rc2, out2 = j("show", "--by", mgr3, at=T + 16, e=env3)
    expect("a backlog pack's lesson comes with the fix in this crew's form and its target files",
           rc == 0 and "J2 taken from home B-08" in out and "from home B-08 [manager SKILL.md, office.py]" in out2
           and "home's fix: freeze rule Here: no stage install during a counted run" in out2
           and "Note: their form: a stage folder" in out2 and "no plan yet: J1, J2" in out2, out2)
    rc, out = j("take", "--by", mgr3, at=T + 17, e=env3)
    expect("a lesson is taken once", rc == 0 and "no lesson from another crew waits" in out, out)
    back = "does not carry back"
    refused("a taken lesson does not carry back", back, "carry", "--by", mgr3, "J1", "--to", "home", at=T + 18, e=env3)
    refused("nor through plan --carry", back,
            "plan", "--by", mgr3, "J1", "--fix", "x", "--carry", "home", at=T + 19, e=env3)
    rc, out = j("set", "--by", mgr, "J1", "--status", "fixed", "--note", "an office file", at=T + 20)
    rc2, out2 = j("take", "--by", mgr3, at=T + 21, e=env3)
    expect("a lesson fixed after it was taken is not taken twice", rc == 0 and box()[0]["result"].startswith("FIXED")
           and "no lesson" in out2, out2)
    refused("take --from a missing file is refused", "no such file",
            "take", "--by", mgr3, "--from", str(tmp / "nowhere.jsonl"), at=T + 22, e=env3)
    rc, out = j("carry", "--by", mgr, "J1", "--to", "none", at=T + 23)
    expect("carry --to none empties the outbox", rc == 0 and "this crew only" in out and box() == [], box())
    j("set", "--by", mgr, "J6", "--status", "dropped", "--note", "selftest", at=T + 24)

    # the plan written in one slot, approved in the next by its own ready file
    j("plan", "--by", mgr, "J5", "--fix", "z", at=T + 25)
    j("ready", "--by", mgr, at=T + 26)
    plan_file = sorted((d / "journal").glob("plan-*.md"))[-1]
    rc, out = j("approve", "--by", mgr, "--words", "approve them", at=T + 9 * 3600)
    text = plan_file.read_text(encoding="utf-8")
    expect("approve in the next slot takes the ready file of the slot before, and marks that file",
           rc == 0 and ": J5" in out and plan_file.name in out and "## Approved (approve them)\n" in text, out + text)
    refused("with every plan file approved, nothing waits", "nothing in the ready plan waits",
            "approve", "--by", mgr, "--words", "again", at=T + 9 * 3600 + 1)

    # the approval covers the file the user was shown, and no entry of a file written after it
    A = T + 9 * 3600 + 10
    ids = []
    for k in (0, 1):  # both files in one minute: the second never takes the first one's name
        ids.append(j("add", "--by", mgr, "--kind", "hole", "--what", f"shown {k}", at=A + 3 * k)[1].split()[0])
        j("plan", "--by", mgr, ids[k], "--fix", "z", at=A + 3 * k + 1)
        j("ready", "--by", mgr, at=A + 3 * k + 2)
    shown, later = [Path(e["file"]) for e in read_j(d) if e.get("ev") == "ready"][-2:]
    expect("a second plan file in the same minute gets its own name", shown != later and shown.is_file()
           and ids[1] not in shown.read_text(encoding="utf-8"), f"{shown} {later}")
    refused("with entries waiting in two plan files approve asks which one the user was shown", "give --file",
            "approve", "--by", mgr, "--words", "yes to that file", at=A + 10)
    rc, out = j("approve", "--by", mgr, "--words", "yes to that file", "--file", shown.name, at=A + 11)
    expect("--file approves that file's entries and leaves the later file's waiting",
           rc == 0 and f": {ids[0]}\n" in out and f"not approved: {ids[1]}" in out, out)
    j("add", "--by", mgr, "--kind", "hole", "--what", "declined", at=A + 100)
    j("plan", "--by", mgr, "J" + str(int(ids[1][1:]) + 1), "--fix", "z", at=A + 101)
    j("ready", "--by", mgr, at=A + 102)
    last = [Path(e["file"]) for e in read_j(d) if e.get("ev") == "ready"][-1].name
    j("approve", "--by", mgr, "--words", "only the first", "--file", last, "--only", ids[1], at=A + 103)
    refused("what the user left out of a file is not approved later without --only", "left out",
            "approve", "--by", mgr, "--words", "approve it", at=A + 104)

    # the end the user set
    rc, out = j("due", "--by", mgr, "--end", "2h", at=1000)
    expect("due --end moves the due time (the user's hours)", rc == 0 and "set by MGR-1" in out and "one-shot timer" in out, out)
    os.environ["FOUNDRY_PATHS_OFFICE"] = str(d)
    f = facts(d, state, t0 + 1001)
    expect("the plan is due an hour before the end the manager set", abs(f["due"] - (t0 + 1000 + 3600)) < 1, f["due"] - t0)
    sid, s0, s1b = office.slot_at(office.DEFAULT_SLOTS, t0)
    ends = office.local(s1b - 2 * 3600)
    st2 = {**state, "rota": {"slots": office.DEFAULT_SLOTS, "days": [{"date": f"{office.local(s0):%Y-%m-%d}", sid: {"ends": f"{ends:%H:%M}"}}]}}
    d2 = made("office2")
    f = facts(d2, st2, t0 + 60)
    expect("the rota's `ends` for the slot sets the end", abs(f["end"] - (s1b - 2 * 3600)) < 1 and "rota" in f["end_why"], f["end_why"])
    f = facts(d2, state, t0 + 60)
    expect("otherwise the slot's own end", abs(f["end"] - s1b) < 1 and f["state"] == "OPEN", f["end_why"])
    f = facts(d2, state, s1b - 600)
    expect("an empty journal past its due time is DUE (the plan says so even when nothing was logged)", f["state"] == "DUE")
    entries, _, _, _ = fold(read_j(d))
    expect("ids read as lists and ranges", parse_ids("J1, 3-J5", entries) == [1, 3, 4, 5])
    with open(d / "journal.jsonl", "a", encoding="utf-8") as fh:
        fh.write("{torn\n")
    expect("a torn line does not stop the journal", len(fold(read_j(d))[0]) == 9)

    # a torn last line (no trailing newline) does not eat the next entry
    d_f2 = made("office-f2")
    jfile(d_f2).write_text(added(0, "first") + "\n" + added(1, "torn"), encoding="utf-8", newline="\n")
    with office.locked(d_f2):
        append_j(d_f2, {"at": t0 + 2, "ev": "add", "by": "MGR-1", "kind": "hole", "what": "after torn"})
    entries_f2, _, _, _ = fold(read_j(d_f2))
    expect("append after a torn line recovers the torn entry and adds the new one",
           len(entries_f2) == 3 and entries_f2[2]["what"] == "torn" and entries_f2[3]["what"] == "after torn",
           {n: x["what"] for n, x in entries_f2.items()})

    # a keyless add event does not crash fold
    d_f3 = made("office-f3", manager="MGR-1")
    jfile(d_f3).write_text("\n".join((added(0, "good"), added(1), added(2, "also good"))) + "\n",
                           encoding="utf-8", newline="\n")
    entries_f3, _, _, skipped_f3 = fold(read_j(d_f3))
    expect("a keyless add is skipped and the next entry keeps its number",
           len(entries_f3) == 2 and entries_f3[1]["what"] == "good" and entries_f3[2]["what"] == "also good",
           {n: x["what"] for n, x in entries_f3.items()})
    expect("fold counts the skipped add", skipped_f3 == 1, skipped_f3)
    os.environ["FOUNDRY_PATHS_OFFICE"] = str(d_f3)
    w_f3 = warnings(d_f3, state, t0 + 3, manager_on=True)
    expect("warnings does not crash on a keyless add", not any("KeyError" in w for w in w_f3), w_f3)
    expect("warnings reports the skipped line", any("malformed" in w for w in w_f3), w_f3)
    os.environ.pop("FOUNDRY_PATHS_OFFICE", None)

    # keyless add, then take, then add — no J-id reuse
    d_n1, n1_box = made("office-n1"), tmp / "carry-n1home.jsonl"
    n1_crews = {"FOUNDRY_CREW": "n1home", "FOUNDRY_LESSONS": json.dumps({"n1other": str(n1_box)})}
    env_n1 = {**env, "FOUNDRY_PATHS_OFFICE": str(d_n1), **n1_crews}
    os.environ.update(n1_crews)
    # write one good add, one keyless add, and one outbox entry
    jfile(d_n1).write_text(added(0, "first good") + "\n" + added(1) + "\n", encoding="utf-8", newline="\n")
    n1_box.write_text(json.dumps({"crew": "n1other", "id": "X1", "kind": "hole",
                                  "what": "a lesson from another crew"}) + "\n", encoding="utf-8")
    _, out = run(officepy, "appoint", "--name", "mgr-n1", "--this-slot", at=t0 + 10, e=env_n1)
    mgr_n1 = badge_of(out)
    run(officepy, "clock-in", "--badge", mgr_n1, at=t0 + 11, e=env_n1)
    rc, out = j("take", "--by", mgr_n1, at=t0 + 20, e=env_n1)
    expect("take after a keyless add prints J2 (not J3)", rc == 0 and "J2 taken from" in out, out)
    rc, out = j("add", "--by", mgr_n1, "--kind", "hole", "--what", "third entry", at=t0 + 30, e=env_n1)
    expect("the next add prints J3 (no id reuse)", rc == 0 and out.startswith("J3 logged"), out)
    entries_n1 = fold(read_j(d_n1))[0]
    expect("fold gives 3 entries with no gap", len(entries_n1) == 3
           and entries_n1[1]["what"] == "first good" and entries_n1[2]["what"] == "a lesson from another crew"
           and entries_n1[3]["what"] == "third entry", {n: x["what"] for n, x in entries_n1.items()})
    for k in ("FOUNDRY_PATHS_OFFICE", *crews):
        os.environ.pop(k, None)

    # the crews come from the profile's [crews] table: one with no lessons file is still a crew to carry to
    (tmp / "crews.toml").write_text('crew = "home"\n[crews.Alpha]\n[crews.beta]\nlessons = "x/carry-home.jsonl"\n'
                                    '[crews.home]\nlessons = "self.jsonl"\n', encoding="utf-8")
    os.environ["FOUNDRY_PROFILE"] = str(tmp / "crews.toml")
    expect("the profile's [crews] table names the other crews", me() == "home"
           and lessons() == {"alpha": [], "beta": ["x/carry-home.jsonl"]}, lessons())
    expect("carry --to takes a crew the table names, or none",
           parse_crews("Alpha, beta") == ["alpha", "beta"] and parse_crews("none") == [])
    try:
        said = f"not refused: {parse_crews('mars')}"
    except office.Refused as e:
        said = str(e)
    expect("carry --to a crew the table does not name is refused", "alpha, beta" in said and "[crews]" in said, said)

    return cases.report(listed=False)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # a console may default to a legacy code page
    sys.exit(selftest())
