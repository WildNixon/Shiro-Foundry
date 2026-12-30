#!/usr/bin/env python3
"""The founder's tool, the board, the road graph and the plan charts, where they said too little or sent a reader in a
circle: `python tests/founder_board_test.py`.

  - the audit reads the milestones and stages out of an open decision's Needed before, not the whole cell;
  - a usage stop or slot hours that differ between the profile and the state are named, by the check and by doctor, with
    the command that settles each, and `rota slots --from-profile` takes the hours over;
  - the tools' bytecode is git-ignored by init, and doctor and the check say when a file is untracked;
  - `push new` holds still during a freeze, and writes in the checkout it is run from;
  - a decision asked in the register is told, and checked for, its row in the roadmap, and the graph no longer advises a
    node its own selftest fails on;
  - an answer the user takes back is marked with the user's words and stays readable;
  - a step of a plan waits on what comes before its stage.

Every command is its own process, run from a copy of the tools in a scratch project. Nothing is written outside the temp
folder, and no git config is.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
PY = sys.executable
FAILS, OK = [], 0

ROADMAP = """# Fixture

| Stage | Theme | Exit | Milestones | Now |
|---|---|---|---|---|
| **R0 Usable** | one | APP-01, DATA-01 | M1, M2 | x |
| **R1 Wide** | two | DATA-02, REL-01 | M3, M4 | x |
| **1.0 Release** | all | every P0 | M4 | x |

| Milestone | Theme | Closes | Why here |
|---|---|---|---|
| M1 | Skeleton | APP-01 | First |
| M2 | Store | DATA-01 | After M1 |
| M3 | Backups | DATA-02 | After M2 |
| M4 | Release | REL-01 | After M3 |

| ID | P | Status | Where | Note |
|---|---|---|---|---|
| APP-01 | P0 | Open | M1 | n |
| DATA-01 | P0 | Open | M2 | n |
| DATA-02 | P0 | Open | M3 | n |
| REL-01 | P0 | Open | M4 | n |

| # | Decision | Where it stands | Owner | Needed before |
|---|---|---|---|---|
| D1 | Channel | **Decided:** one | the user | — |
"""

PLAN = """[meta]
title = "Demo"
written = "2030-01-01"
question = "q"
[[stage]]
id = "S1"
title = "First"
about = "a"
[[stage]]
id = "S2"
title = "Second"
about = "b"
[[step]]
id = "A1"
stage = "S1"
title = "one"
what = "w"
state = "new"
effort = "S"
confidence = "estimate"
needs = []
[[step]]
id = "B1"
stage = "S2"
title = "two"
what = "w"
state = "new"
effort = "S"
confidence = "estimate"
needs = []
[[decision]]
id = "Q1"
title = "Which"
question = "Which?"
options = ["a", "b"]
lean = "a"
answer = ""
gates = ["S2"]
"""


def check(name, cond, got=None):
    global OK
    if cond:
        OK += 1
    else:
        FAILS.append(name)
        print(f"FAIL {name}" + (f": {str(got)[-1500:]}" if got is not None else ""))


class Project:
    def __init__(self, base, name):
        self.root = base / name
        self.tools = self.root / "scripts" / "foundry"
        self.tools.mkdir(parents=True)
        for f in (REPO / "tools").glob("*.py"):
            shutil.copy(f, self.tools / f.name)
        shutil.copytree(REPO / "profile", self.tools / "templates", ignore=shutil.ignore_patterns("__pycache__"))
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("FOUNDRY_", "GIT_"))}
        self.env.update(FOUNDRY_HOME=str(base / "home"), PYTHONDONTWRITEBYTECODE="1", GIT_AUTHOR_NAME="t",
                        GIT_AUTHOR_EMAIL="t@example.invalid", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.invalid",
                        GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
        self.git("init", "-q", "-b", "main")
        self.state_file = self.root / "docs" / "progress" / "state.json"
        self.road = self.root / "docs" / "ROADMAP.md"
        self.profile = self.root / ".foundry" / "foundry.toml"

    def run(self, *args, cwd=None, **env):
        r = subprocess.run([str(a) for a in args], cwd=str(cwd or self.root), env={**self.env, **env}, capture_output=True,
                           text=True, encoding="utf-8", errors="replace", timeout=300)
        return r.returncode, (r.stdout or "") + (r.stderr or "")

    def tool(self, name, *args, **kw):
        return self.run(PY, self.tools / f"{name}.py", *args, **kw)

    def board(self, *args, **kw):
        return self.tool("board", *args, **kw)

    def founder(self, *args, **kw):
        return self.tool("founder", *args, **kw)

    def git(self, *args, cwd=None):
        return self.run("git", "-c", "commit.gpgsign=false", *args, cwd=cwd)

    def commit(self, text):
        self.git("add", "-A")
        return self.git("commit", "-q", "-m", text)

    def state(self):
        return json.loads(self.state_file.read_text(encoding="utf-8"))

    def write_state(self, **keys):
        self.state_file.write_text(json.dumps({**self.state(), **keys}, indent=1), encoding="utf-8", newline="\n")

    def edit_profile(self, *pairs):
        text = self.profile.read_text(encoding="utf-8")
        for a, b in pairs:
            text, n = re.subn(rf"(?m)^{a}\s*=\s*\S+", f"{a} = {b}", text)
            assert n == 1, a
        self.profile.write_text(text, encoding="utf-8", newline="\n")

    def freeze(self, on):
        f = self.root / "out" / "foundry" / "freeze.json"
        if on:
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(json.dumps({"by": "MGR-1", "why": "counted run of G1", "at": time.time(), "max_s": 36000}), encoding="utf-8")
        else:
            f.unlink()


def starts(state):
    return {s["id"]: s["start"] for s in state["rota"]["slots"]}


def founding(p):
    # bytecode, and what doctor and the check say of a tree with an untracked file
    code, out = p.founder("init", "--project", "Scratch", PYTHONDONTWRITEBYTECODE="")
    check("init git-ignores Python's bytecode", code == 0 and "__pycache__/" in (p.root / ".gitignore").read_text(encoding="utf-8").split(), out)
    p.commit("founded")
    p.tool("office", "roster", PYTHONDONTWRITEBYTECODE="")
    left = p.git("status", "--porcelain", "--untracked-files=all")[1]
    check("... so running a tool leaves the tree clean for a counted run", (p.tools / "__pycache__").is_dir() and not left.strip(), left)
    code, out = p.founder("doctor")
    check("doctor has nothing to say of the bytecode then", "bytecode" not in out, out)
    gi = p.root / ".gitignore"
    kept = gi.read_text(encoding="utf-8")
    gi.write_text(kept.replace("__pycache__/\n", ""), encoding="utf-8", newline="\n")
    code, out = p.founder("doctor")
    check("doctor makes it a PROBLEM when it is not ignored", code == 1 and re.search(r"PROBLEM .*__pycache__.*not git-ignored", out), out)
    gi.write_text(kept.replace("__pycache__/", "*.pyc"), encoding="utf-8", newline="\n")
    code, out = p.founder("init")
    check("a project that ignores *.pyc is left as it is, by init and by doctor",
          "added" not in out and "bytecode" not in p.founder("doctor")[1], out)
    gi.write_text(kept, encoding="utf-8", newline="\n")

    line = lambda out: next((x for x in out.splitlines() if x.strip().startswith("tree ")), "")
    check("the check calls a clean tree clean", " clean; last" in line(p.board("check", "--no-build")[1]), line(p.board("check", "--no-build")[1]))
    (p.root / "draft.md").write_text("x", encoding="utf-8")
    out = p.board("check", "--no-build")[1]
    check("... and counts an untracked file, which a counted run is refused on", " clean, 1 untracked; last" in line(out), line(out))
    check("the brief has the count too", '"untracked": 1' in p.board("brief", "--keys", "tree")[1])
    (p.root / "draft.md").unlink()


def one_fact(p):
    code, out = p.board("check", "--no-build")
    check("a fresh state agrees with its profile: no word on it", code == 0 and "in force" not in out
          and "in force is the state's" not in p.founder("doctor")[1], out)
    p.edit_profile(("day", '"08:00"'), ("night", '"23:00"'), ("usage_stop", "60"))
    code, out = p.board("check", "--no-build")
    check("the check names a usage stop the profile has otherwise, both numbers and the command",
          code == 1 and re.search(r"usage_stop is 60 .*state's, 80: run .*usage <percent used now> --stop 60", out), out)
    check("... and the slot hours, both lists and the command",
          re.search(r"say day 08:00, swing 14:00, night 23:00 .*state's, day 06:00, swing 14:00, night 22:00: run .*rota slots --from-profile", out), out)
    out = p.founder("doctor")[1]
    check("doctor notes both", re.search(r"note .*--stop 60", out) and re.search(r"note .*rota slots --from-profile", out), out)
    p.board("rota", "slots", "--rr-min", "60")
    since = p.state()["rota"]["rr_since"]
    p.freeze(True)
    code, out = p.board("rota", "slots", "--from-profile")
    check("rota slots --from-profile is held during a freeze", code == 0 and "held, not written" in out
          and starts(p.state())["day"] == "06:00", out)
    p.freeze(False)
    code, out = p.board("build")
    rota = p.state()["rota"]
    check("... and applied after it: the profile's hours, each window from the new start and as long as it was",
          starts(p.state()) == {"day": "08:00", "swing": "14:00", "night": "23:00"}
          and [s["rr"] for s in rota["slots"]] == ["08:00-09:00", "14:00-15:00", "23:00-00:00"] and rota["rr_since"] == since, rota)
    code, out = p.board("rota", "slots", "--from-profile")
    check("said again it says the same and names no timer", code == 0 and "day 08:00" in out and "timers" not in out, out)
    check("rota set does not take the option", p.board("rota", "set", "--date", "2030-01-02", "--slot", "day", "--from-profile")[0] == 2)
    code, out = p.board("rota", "slots", "--from-profile", "--rr-min", "900")
    check("a window longer than a slot is refused and nothing is written", code == 2 and "does not fit" in out and p.state()["rota"] == rota, out)
    p.board("usage", "10", "--stop", "60")
    out = p.board("check", "--no-build")[1]
    check("with both settled the check is silent on them", "in force" not in out, out)
    text = p.profile.read_text(encoding="utf-8")
    p.profile.write_text(re.sub(r"(?m)^(usage_stop|day|swing|night)\s*=.*\n", "", text), encoding="utf-8", newline="\n")
    out = p.board("check", "--no-build")[1]
    check("a default the user never wrote is not held against the state", "in force" not in out, out)
    # own names beside the defaults: a default slot the rota no longer has does not come back, one it has keeps its hour
    rota = p.state()["rota"]
    p.write_state(rota={**rota, "slots": [{"id": "early", "start": "05:00", "rr": "05:00-06:00"}, {"id": "night", "start": "21:00", "rr": "21:00-21:30"}]})
    own = lambda early: p.profile.write_text(re.sub(r"(?m)^(day|swing|night)\s*=.*\n", "", text).replace("[slots]", f'[slots]\nearly = "{early}"', 1),
                                             encoding="utf-8", newline="\n")
    own("05:00")
    out = p.board("check", "--no-build")[1]
    check("... nor one the rota left out, when the user's own slots agree with it", "in force is" not in out and "slot hours in force" not in out, out)
    own("04:00")
    code, out = p.board("rota", "slots", "--from-profile")
    check("... and --from-profile moves the user's own slot only, each window as long as it was", code == 0
          and [(s["id"], s["start"], s["rr"]) for s in p.state()["rota"]["slots"]]
          == [("early", "04:00", "04:00-05:00"), ("night", "21:00", "21:00-21:30")], p.state()["rota"]["slots"])
    check("the timers command it prints is whole", 'timers init --by "<the manager\'s line>"' in out, out)
    p.write_state(rota=rota)
    # a start mistyped is no slot that went: taking the profile over would drop it
    was = p.state_file.read_bytes()
    for typed in ("8:00", "25:99"):
        p.profile.write_text(re.sub(r"(?m)^day\s*=.*$", f'day = "{typed}"', text), encoding="utf-8", newline="\n")
        out = p.board("check", "--no-build")[1]
        code, said = p.board("rota", "slots", "--from-profile")
        check(f"a start written {typed!r} is named by the check, and rota slots --from-profile is refused, not the slot dropped",
              f'day = "{typed}"' in out and "--from-profile" not in out and code == 2 and f'day = "{typed}"' in said
              and p.state_file.read_bytes() == was, out + said)
    p.profile.write_text(re.sub(r"(?m)^day\s*=.*$", 'day = ""', text), encoding="utf-8", newline="\n")
    code, out = p.board("rota", "slots", "--from-profile")
    check("an empty start leaves the slot out", code == 0 and sorted(starts(p.state())) == ["night", "swing"], out)
    p.write_state(rota=rota)
    p.profile.write_text(text, encoding="utf-8", newline="\n")


def audit(p):
    p.road.write_text(ROADMAP, encoding="utf-8", newline="\n")
    asks = {"D2": "M2 (DATA-01)", "D3": "M9, M2's close", "D4": "R0", "D5": "M20", "D6": "R1", "D7": "R1 (DATA-02)", "D8": "1.0", "D9": "",
            "D10": "R0's exit (APP-01)", "D12": "R1 (M2)", "D13": "M9-M2"}
    decs = [{"id": k, "question": "q?", "status": "open", "needed_before": v} for k, v in asks.items()]
    decs.append({"id": "D11", "question": "q?", "status": "answered", "answer": "a", "needed_before": "M2"})
    p.write_state(decisions=decs, shift={**p.state()["shift"], "milestone": "M1"},
                  queue=[{"id": "s2", "title": "t", "crew_max": 1, "milestone": "M2", "blocks": [{"title": "b", "checkpoint": "G2"}]}])

    def gating():
        code, out = p.founder("audit", "--json")
        got = json.loads(out)
        return code, sorted(x.split(":")[0] for x in got["findings"]["decisions_gating_the_queue"]), got["problems"]
    code, ids, problems = gating()
    check("the audit reads milestones out of a cell with ids or two of them, and a stage the shifts reach; not M20, not a "
          "stage whose other milestones are not planned", ids == ["D10", "D12", "D13", "D2", "D3", "D4"], ids)
    check("... and counts them as a PROBLEM", code == 1 and "6 gating decisions" in problems, problems)
    p.write_state(queue=[{"id": "s2", "title": "t", "crew_max": 1, "milestone": "M3", "blocks": [{"title": "b", "checkpoint": "G2"}]}])
    check("a stage narrowed to some ids goes by the milestone that closes those", gating()[1] == ["D10", "D7"], gating()[1])
    p.write_state(decisions=[], queue=[], shift={k: v for k, v in p.state()["shift"].items() if k != "milestone"})


def register(p):
    p.board("decide", "adopt", "D1")
    p.board("milestone", "sync")
    code, out = p.tool("office", "found", "--name", "test", "--session", "local_t")
    by = next((m[0] for m in re.finditer(r"FB1\S*.*FDR-1.*", out)), "")
    p.tool("office", "clock-in", "--badge", by)
    code, out = p.tool("flow", "graph", "seed", "--by", by)
    check("the fixture's graph is seeded and its selftest is clean", code == 0 and p.tool("flow", "selftest")[0] == 0, out + p.tool("flow", "selftest")[1])

    code, out = p.board("decide", "ask", "--by", "FDR-1", "--question", "Encrypt?", "--needed-before", "M2")
    check("decide ask prints the next step: the row, then the node and the link",
          code == 0 and re.search(r"D2 filed.*Next: D2 gets its row in docs/ROADMAP.md.*graph node add D2 and graph link D2", out), out)
    code, out = p.board("check", "--no-build")
    check("the check names an open register decision with no row", code == 1 and re.search(r"open decision\(s\) D2 have no row", out), out)
    for args in (("link", "D2", "M2"), ("node", "add", "D2")):
        code, out = p.tool("flow", "graph", *args, "--by", by)
        check(f"graph {args[0]} of it is refused, and sends to the founder's row, not in a circle",
              code == 3 and "founder adds the row first" in out, out)
    check("... so flow.py selftest stays clean", p.tool("flow", "selftest")[0] == 0)
    with_row = ROADMAP + "| D2 | Encrypt? | Open: yes or no | the user | M2 |\n"
    p.road.write_text(with_row, encoding="utf-8", newline="\n")
    a, b = (p.tool("flow", "graph", *args, "--by", by) for args in (("node", "add", "D2"), ("link", "D2", "M2")))
    check("with the row the node and the link are taken, and nothing is said of D2",
          a[0] == b[0] == 0 and "no row" not in p.board("check", "--no-build")[1] and p.tool("flow", "selftest")[0] == 0,
          a[1] + b[1] + p.tool("flow", "selftest")[1])
    p.road.write_text(ROADMAP, encoding="utf-8", newline="\n")
    out = p.tool("flow", "selftest")[1]
    check("a node whose row went, while the register has it open: the selftest asks for the row, not for the node to go",
          "D2 (decision) has no row in ROADMAP.md's decisions table, and the register has it open: the founder adds the row" in out
          and "node rm D2" not in out, out)
    p.road.write_text(with_row, encoding="utf-8", newline="\n")
    code, out = p.board("decide", "ask", "--by", "FDR-1", "--question", "May the hook be changed?", "--exception", "hook")
    check("... nor told to get one when it is asked", code == 0 and "filed" in out and "gets its row" not in out, out)
    check("a refusal, a key or the usage stop needed before nothing is asked for no row", "no row" not in p.board("check", "--no-build")[1])

    code, out = p.tool("flow", "graph", "link", "Q3a", "Q3b", "--by", by)
    check("a link of a queued shift's block names the way on", code == 3 and "graph node add Q3a --type block" in out, out)
    p.tool("flow", "graph", "node", "add", "Q3a", "--type", "block", "--by", by)
    p.tool("flow", "graph", "node", "add", "Q3b", "--type", "block", "--by", by)
    code, out = p.tool("flow", "graph", "link", "Q3a", "Q3b", "--by", by)
    check("... which works", code == 0, out)

    # an answer the user takes back
    entry = lambda k: next(d for d in p.state()["decisions"] if d["id"] == k)
    code, out = p.board("decide", "withdraw", "D2", "--words", "never mind")
    check("--words on an open decision is refused: nothing was answered", code == 2 and entry("D2")["status"] == "open", out)
    p.board("decide", "answer", "D2", "--words", "yes, encrypt it")
    was = p.state_file.read_bytes()
    for args in (("--note", "changed"), ("--words", " ")):
        code, out = p.board("decide", "withdraw", "D2", *args)
        check(f"an answered decision is not taken back with {args[0]} {args[1]!r}", code == 2 and p.state_file.read_bytes() == was, out)
    check("... and the refusal names the command", "decide withdraw D2 --words" in p.board("decide", "withdraw", "D2", "--note", "x")[1])
    p.road.write_text(with_row.replace("Open: yes or no", "**Decided:** yes"), encoding="utf-8", newline="\n")
    code, out = p.board("decide", "withdraw", "D2", "--words", "no, I take that back")
    d = entry("D2")
    check("with the user's words it is, and both stand in the entry", code == 0 and d["status"] == "withdrawn"
          and d["answer"] == "yes, encrypt it" and d["answered"] and d["taken_back"] == "no, I take that back" and d["withdrawn"], d)
    out = p.board("decide", "list")[1]
    check("the list shows both", "no, I take that back" in out and "yes, encrypt it" in out, out)
    page = (p.root / "docs" / "progress-map.html").read_text(encoding="utf-8")
    check("the map shows both", "no, I take that back" in page and "yes, encrypt it" in page)
    code, out = p.board("check", "--no-build")
    check("the check names the roadmap's row that still says decided", code == 1 and "took back the answer of D2" in out, out)
    p.road.write_text(with_row.replace("Open: yes or no", "**Decided:** taken back 2030-01-02, asked again as D4"), encoding="utf-8", newline="\n")
    check("... until the row says so", "took back" not in p.board("check", "--no-build")[1])
    check("a second time is refused", p.board("decide", "withdraw", "D2", "--words", "again")[0] == 2)


def push(p):
    p.commit("so far")
    hand = Path("docs") / "handoff"
    wt = p.root / ".claude" / "worktrees" / "fdr"
    p.git("worktree", "add", "-q", str(wt), "-b", "fdr/push")
    drafts = lambda root: sorted(f.name for f in (root / hand).glob("*-draft.md")) if (root / hand).is_dir() else []
    p.freeze(True)
    code, out = p.founder("push", "new", "spring")
    check("push new in the main checkout is refused during a freeze: exit 3, who froze it", code == 3 and "MGR-1" in out
          and "counted run of G1" in out and not drafts(p.root), out)
    code, out = p.founder("push", "new", "spring", cwd=wt)
    check("... and from a worktree it writes in that worktree", code == 0 and len(drafts(wt)) == 1 and not drafts(p.root), out)
    check("... from the live state", "stop is 60%" in (wt / hand / drafts(wt)[0]).read_text(encoding="utf-8") if drafts(wt) else False)
    p.freeze(False)
    code, out = p.founder("push", "new", "spring")
    check("with the freeze lifted it writes in the main checkout", code == 0 and len(drafts(p.root)) == 1, out)


def plans(p):
    (p.root / "docs" / "flow").mkdir(parents=True, exist_ok=True)
    (p.root / "docs" / "flow" / "demo.plan.toml").write_text(PLAN, encoding="utf-8", newline="\n")
    code, out = p.tool("plan_flow", "trace", "demo", "B1", "--up")
    check("trace --up of a step has what comes before its stage", code == 0 and out.strip() == "before B1 (2): S1, Q1", out)
    code, out = p.tool("plan_flow", "show", "demo", "B1")
    check("show of a step names its stage, the stages before it and each gate with where it stands",
          "stage: S2  (Second)" in out and "before its stage: S1  (an earlier stage)" in out
          and "before its stage: Q1  (decision; the user's to answer)" in out, out)
    out = p.tool("plan_flow", "show", "demo", "A1")[1]
    check("a step of the first stage has nothing before its stage", "stage: S1" in out and "before its stage" not in out, out)
    check("trace of a stage is as it was", p.tool("plan_flow", "trace", "demo", "S2", "--up")[1].strip() == "before S2 (2): S1, Q1")


def main():
    with tempfile.TemporaryDirectory(prefix="foundry-founder-board-", ignore_cleanup_errors=True) as td:
        p = Project(Path(td).resolve(), "proj")
        for part in (founding, one_fact, audit, register, push, plans):
            try:
                part(p)
            except Exception as e:  # noqa: BLE001 - the other parts still say what they find
                check(f"{part.__name__} ran to its end", False, f"{type(e).__name__}: {e}")
    print(f"founder and board: {OK} ok, {len(FAILS)} failed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # a console may default to a legacy code page
    sys.exit(main())
