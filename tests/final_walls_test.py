#!/usr/bin/env python3
"""The walls of the last review before the release: `python tests/final_walls_test.py`.

  - a prereg's bar moves no more once its series holds a point: `handin`, `gym_init.py check`, `counted` and `regrade` say
    so, for points that hold nothing of the bar too; before data, for a re-pin and under a new prereg_id it is free;
  - `rotate` and `retire` look at every badge a session held, and at a branch's whole name in the hand-off;
  - a grader's points are looked for against the main branch, whatever --base says;
  - a manager's session cannot take a grader's badge;
  - a branch that merged main after its first commit was copied there reads as merged;
  - the round names a failed counted run with no entry, does not ask again for an answer held in a freeze, and prints
    `freeze off` with --by;
  - `rq.py leave` and a new `run` within the poll: the first process ends, the new job runs;
  - a sweep does not say that a lane with no row in lane-inputs.toml did not move;
  - a hire on the profile's report folders, the first grader's pin, and a closed output pipe.

Scratch projects in a temp folder; nothing is written outside it.
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from office_faults_test import REPO, TOOLS, Project  # noqa: E402

FAILS, OK = [], 0


def check(name, cond, got=None):
    global OK
    if cond:
        OK += 1
    else:
        FAILS.append(name)
        print(f"FAIL {name}" + (f": {str(got)[-1500:]}" if got is not None else ""))


COLLECT = '''import json, os
with open(os.path.join(os.environ["GYM_RUN_DIR"], "samples.jsonl"), "w", encoding="utf-8") as fh:
    for i in range(60):
        v = [i * 7 + 1, i * 11 + 300, i * 13 + 900, i * 3 + 40, i * 17 + 2000]
        fh.write(json.dumps({"id": str(i), "values": v, "answer": sorted(v)[2] + (0 if i % 5 else 1)}) + "\\n")
'''


class Gym(Project):
    """A project with the starter gym, whose collect gives 60 units, 80% of them right. The bar is 95."""

    def __init__(self, at):
        super().__init__(at, '[measure]\ngrader_owned = ["gym/prereg"]\n')
        self.pre, self.ser = self.root / "gym/prereg/G1.json", self.root / "gym/series/G1.json"
        self.tool("gym_init.py", "init")
        self.put("src/collect.py", COLLECT)
        lane = self.root / "gym/lanes/g1_example.py"
        lane.write_text(lane.read_text(encoding="utf-8").replace("COLLECT = []", 'COLLECT = [sys.executable, "src/collect.py"]'),
                        encoding="utf-8", newline="\n")
        self.commit("the gym")

    def doc(self, at=None):
        return json.loads(((at or self.root) / "gym/prereg/G1.json").read_text(encoding="utf-8"))

    def write(self, doc, at=None):
        self.put("gym/prereg/G1.json", json.dumps(doc, indent=1, ensure_ascii=False) + "\n", at)

    def register(self, threshold, at=None, **more):
        doc = self.doc(at)
        doc.update(status="registered", prereg_id="G1-v1", written_at="2030-01-01T00:00:00+00:00", written_before="no data",
                   min_n={"units": 30}, **more)
        doc["bars"][0]["threshold"] = threshold
        text = ((at or self.root) / "gym/contracts/G1-artifacts.md").read_bytes()
        doc["contract"].update(path="gym/contracts/G1-artifacts.md", sha256=hashlib.sha256(text).hexdigest())
        self.write(doc, at)

    def bar(self, value, at=None, **more):
        doc = self.doc(at)
        doc["bars"][0]["threshold"] = value
        self.write({**doc, **more}, at)

    def gym(self, *a):
        r = subprocess.run([sys.executable, "gym/run.py", *a], cwd=str(self.root), env=self.env, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=300)
        return r.returncode, r.stdout + r.stderr

    def verdicts(self):
        return [x["verdict"] for x in json.loads(self.ser.read_text(encoding="utf-8"))["points"]]

    def runs(self):
        d = self.root / "out/gym/G1"
        return sorted(x.name for x in d.iterdir()) if d.is_dir() else []


def the_bar(p):
    _, line, _ = p.hire("gr", "--role", "grader", "--lane", "G1")

    def handin(name, at, *more):
        rc, out = p.office("handin", "--badge", line, *more, cwd=at)
        return rc, out

    # the first grader's pin, over the template
    at = p.tree("first")
    p.register(94, at)
    p.commit("registered", at)
    rc, out = handin("first", at)
    check("the first grader's pin gets no word about rewriting one", rc == 0 and "rewrites what" not in out, out)
    p.git("merge", "-q", "--ff-only", "claude/first")

    # before any point the bar is free
    at = p.tree("early")
    p.bar(95, at)
    p.commit("the bar, before any data", at)
    rc, out = handin("early", at)
    check("a bar corrected before any counted point is free", rc == 0 and "moves the bar" not in out, out)
    p.git("merge", "-q", "--ff-only", "claude/early")
    rc, out = p.gym("counted", "G1")
    check("... and the counted run goes", rc == 1 and p.verdicts() == ["FAIL"], out)
    point = json.loads(p.ser.read_text(encoding="utf-8"))["points"][0]
    p.commit("the run's records")

    # after it: lowered, in place
    at = p.tree("lower")
    p.bar(50, at)
    p.commit("lower", at)
    rc, out = handin("lower", at)
    check("a bar lowered after a counted FAIL is a PROBLEM", rc == 1 and "moves the bar in gym/prereg/G1.json (bars.b1.threshold 95 -> 50)" in out
          and "new prereg_id" in out, out)
    p.bar(50, at, amendments=[{"id": "A1", "at": "2030-01-02", "what": "threshold 95 -> 50"}])
    p.commit("with an amendment", at)
    rc, out = handin("lower", at)
    check("... and so with a dated amendment beside it", rc == 1 and "moves the bar" in out, out)
    p.git("branch", "side", "HEAD", cwd=at)
    p.put("gym/lanes/g1_note.md", "x\n", at)
    p.commit("one more", at)
    rc, out = handin("lower", at, "--base", "side")
    check("... and so against --base a branch that holds it already", rc == 1 and "moves the bar" in out, out)

    # what stays free after data
    for name, change in (("raise", {"min_n": {"units": 40}}), ("rule", {"decision_rule": {"PASS": "always"}})):
        at = p.tree(name)
        p.write({**p.doc(at), **change}, at)
        p.commit(name, at)
        rc, out = handin(name, at)
        check(f"after data: another {next(iter(change))} is a PROBLEM", rc == 1 and "moves the bar" in out, out)
    at = p.tree("anew")
    p.bar(50, at, prereg_id="G1-v2")
    p.commit("a new prereg", at)
    rc, out = handin("anew", at)
    check("a new bar under a new prereg_id is none", rc == 0 and "moves the bar" not in out, out)
    at = p.tree("repin")
    old = p.doc()["contract"]["sha256"]
    p.git("switch", "-q", "main")
    p.put("gym/contracts/G1-artifacts.md", (p.root / "gym/contracts/G1-artifacts.md").read_text(encoding="utf-8") + "\n2030: a line.\n")
    p.commit("the contract, amended")
    p.git("merge", "-q", "main", cwd=at)
    p.register(95, at, title="Another title", amendments=[{"id": "A1", "contract_sha256_before": old}])
    p.commit("pinned again", at)
    rc, out = handin("repin", at)
    check("a re-pin with a new title moves no bar, and the warning tells the way the runner takes",
          rc == 0 and "moves the bar" not in out and "contract.sha256 in place" in out and "contract_sha256_before" in out
          and "a dated amendment instead" not in out, out)
    p.git("merge", "-q", "--ff-only", "claude/repin")
    rc, out = p.gym("counted", "G1")
    check("... and the runner takes it", rc == 1 and p.verdicts() == ["FAIL", "FAIL"], out)
    p.commit("records")

    # a branch behind main is not held to what main did
    at = p.wts / "early"
    rc, out = handin("early", at)
    check("a branch behind main moves no bar", "moves the bar" not in out, out)

    # past the hand-in: the runner and check
    kept, ran = p.ser.read_bytes(), p.runs()
    p.bar(50)
    p.commit("lowered on main")
    rc, out = p.gym("counted", "G1")
    check("counted refuses the lowered bar before the collect, with the way out", rc == 2 and p.runs() == ran and p.ser.read_bytes() == kept
          and "bars.b1.threshold 95 -> 50" in out and "Put the bar back" in out and "git mv gym/series/G1.json gym/series/G1.json.archived-" in out, out)
    rc, out = p.tool("gym_init.py", "check")
    check("gym_init check names it", rc == 1 and "bars.b1.threshold 95 -> 50" in out and "git mv gym/series/G1.json" in out, out)
    rc, out = p.gym("regrade", "G1", point["run_id"], "--run-dir", point["run_dir"])
    check("regrade under another bar is refused", rc == 2 and "bars.b1.threshold 95 -> 50" in out and "git mv" not in out, out)
    low = p.git("rev-parse", "HEAD")
    rc, out = p.office("handin", "--badge", line, "--commits", low, cwd=p.root)
    check("a bar moved by a commit made in the main checkout is a PROBLEM too", rc == 1 and "moves the bar" in out, out)
    mixed = json.loads(p.ser.read_text(encoding="utf-8"))
    mixed["points"].append({**point, "run_id": "20300101-000000-bbbb", "commit": low, "verdict": "PASS"})
    p.put("gym/series/G1.json", json.dumps(mixed))
    p.bar(95)
    p.commit("a run under the lower bar, as an old runner took it, and the bar put back")
    rc, out = p.gym("counted", "G1")
    check("a series of two bars is refused under either, and only the move is offered", rc == 2 and "more than one bar" in out
          and "Put the bar back" not in out and "git mv" in out, out)
    # another id first, and in a later branch the old one with the lower bar: main's prereg has another id by then
    p.git("reset", "-q", "--hard", low + "^")
    p.bar(50, prereg_id="G1-v2")
    p.commit("a new prereg_id, the series not moved aside")
    at = p.tree("back")
    p.bar(50, at, prereg_id="G1-v1")
    p.commit("the old id again", at)
    rc, out = handin("back", at)
    check("an id taken up again is held to the points under it", rc == 1 and "bars.b1.threshold 95 -> 50" in out, out)
    p.git("reset", "-q", "--hard", low)
    p.git("revert", "--no-edit", "HEAD")
    rc, out = p.gym("regrade", "G1", point["run_id"], "--run-dir", point["run_dir"])
    check("... and goes once the bar is back", rc == 1 and "regraded: FAIL" in out, out)
    p.commit("the regrade")
    rc, out = p.gym("counted", "G1")
    check("... and so does a counted run", rc == 1 and len(p.verdicts()) == 3, out)
    p.commit("records")

    # a commit no history here holds: the one that brought the point stands in for it
    text = p.ser.read_text(encoding="utf-8")
    for c in {x["commit"] for x in json.loads(text)["points"]}:
        text = text.replace(c, "0123456789" * 4)
    p.ser.write_text(text, encoding="utf-8", newline="\n")
    p.commit("the series of a clone without those commits")
    p.bar(50)
    p.commit("lowered again")
    rc, out = p.gym("counted", "G1")
    check("a point whose commit is not here is held to the bar it came in with", rc == 2 and "95 -> 50" in out, out)
    # a series git knows nothing of refuses nothing
    p.git("mv", "gym/series/G1.json", "gym/series/G1.json.archived-1")
    p.put("gym/series/G1.json", json.dumps({"meta": {"lane": "G1", "grader": "g1-v1", "prereg": "G1-v1"},
                                           "points": [{"run_id": "20300101-000000-aaaa", "verdict": "FAIL", "n": 1}]}) + "\n")
    p.commit("moved aside")
    rc, out = p.gym("counted", "G1")
    check("a series that came with the prereg as it is refuses nothing, and the lower bar passes", rc == 0 and "PASS" in out, out)


def bar_keys():
    """What makes up the bar, in the starter's preregs and in a project's own, and the two copies of the code."""
    code = ("import json,sys,inspect;sys.path[:0]=[%r,%r];import run,gym_init as g;"
            "same=all(inspect.getsource(getattr(run,n))==inspect.getsource(getattr(g,n)) for n in ('bar_of','bar_moves'))"
            " and all(getattr(run,n)==getattr(g,n) for n in ('BAR_KEYS','BAR_SIGNS','BAR_WORDS','BAR_ASIDE','BAR_NOTE'));"
            "print(json.dumps([same,[g.bar_moves(a,b) for a,b in json.load(sys.stdin)]]))" % (str(REPO / "profile/gym"), str(TOOLS)))
    effort = json.loads((REPO / "profile/gym/effort/prereg.json").read_text(encoding="utf-8"))
    own = {"prereg_id": "a", "thresholds": {"acc": 0.9}, "minN": 30, "target": "95%", "controls": [{"name": "r", "expect": "score <= 15"}],
           "bars": [{"id": "x", "floor": 1}, {"id": "y", "floor": 2}], "runs_so_far": 3, "contract": {"path": "c", "sha256": "1"},
           "preconditions": ["Jaccard >= 0.95"], "dry_run": {"n": 4}}
    moved = [("an effort lane's rate", effort, {**effort, "reward": {**effort["reward"], "rate": 2}}),
             ("an effort lane's arm", {**effort, "arms": {"from": "high", "to": "low"}}, {**effort, "arms": {"from": "high", "to": "medium"}}),
             ("a project's own thresholds", own, {**own, "thresholds": {"acc": 0.8}}),
             ("its own minN", own, {**own, "minN": 10}), ("its target", own, {**own, "target": "90%"}),
             ("a bar taken away", own, {**own, "bars": own["bars"][:1]}), ("a minimum added late", {**own, "min_n": {"units": None}}, {**own, "min_n": {"units": 5}}),
             ("a control's limit", own, {**own, "controls": [{"name": "r", "expect": "score <= 40"}]}),
             ("a bar that stands in its title", {**own, "bars": [{"id": "x", "title": "score >= 95"}]}, {**own, "bars": [{"id": "x", "title": "score >= 50"}]}),
             ("a bar's pass_at", {**own, "bars": [{"id": "x", "pass_at": 95}]}, {**own, "bars": [{"id": "x", "pass_at": 50}]}),
             ("a number with no nought before its point", {**own, "preconditions": ["J >= .95"]}, {**own, "preconditions": ["J >= .5"]}),
             ("a sign of one character turned round", {**own, "preconditions": ["J \u2265 0.95"]}, {**own, "preconditions": ["J \u2264 0.95"]}),
             ("a control taken away", own, {**own, "controls": []}), ("a precondition's number", own, {**own, "preconditions": ["Jaccard >= 0.5"]})]
    free = [("the bars in another order, 1.0 for 1", own, {**own, "bars": [{"id": "y", "floor": 2.0}, {"id": "x", "floor": 1}]}),
            ("a comment, a title, an amendment, a pin, a counter", own, {**own, "title": "t", "comment": "9", "amendments": [{"bars": 1}],
             "runs_so_far": 4, "contract": {"path": "c", "sha256": "2"}, "contract_history": [{"sha256": "1"}], "dry_run": {"n": 9}}),
            ("a control in other words, and one more", own, {**own, "controls": [{"name": "r", "expect": "the score is <= 15"}, {"name": "s", "expect": "0"}]}),
            ("a bar's comment", own, {**own, "bars": [{"id": "x", "floor": 1, "comment": "why 1"}, own["bars"][1]]})]
    r = subprocess.run([sys.executable, "-B", "-c", code], input=json.dumps([[a, b] for _, a, b in moved + free]), capture_output=True, text=True,
                       encoding="utf-8", timeout=60, cwd=str(REPO), env={k: v for k, v in os.environ.items() if not k.startswith("FOUNDRY_")})
    same, got = json.loads(r.stdout) if r.returncode == 0 else (False, [None] * 99)
    check("the runner's and the tool's reading of a bar are one", same, r.stderr)
    for (name, _, _), g in zip(moved, got):
        check(f"moved: {name}", bool(g), g)
    for (name, _, _), g in zip(free, got[len(moved):]):
        check(f"not moved: {name}", g == [], g)


def points_and_base(p):
    _, line, _ = p.hire("gr", "--role", "grader", "--lane", "G7")
    at = p.tree("g7")
    p.put("gym/series/G7.json", '{"points": [{"verdict": "PASS", "n": 5}]}\n', at)
    p.commit("a made-up point", at)
    p.git("branch", "side", "HEAD", cwd=at)
    p.put("gym/lanes/g7_x.py", "x = 1\n", at)
    p.commit("more", at)
    rc, out = p.office("handin", "--badge", line, "--base", "side", cwd=at)
    check("points below --base are a PROBLEM all the same", rc == 1 and "changes the points of gym/series/G7.json" in out, out)


def rotation(p):
    def row(session):
        rc, out = p.office("rotate", "--by", p.mgr, "--json")
        return next((r for r in json.loads(out)["rows"] if r["session"] == session), {}) if rc == 0 else {"out": out}

    def done(name, session, merge=True, files="src/"):
        bid, line, _ = p.hire(name, "--role", "builder", "--files", files)
        p.office("assign", bid, "--session", session)
        at = p.tree(name)
        p.put(f"src/{name}.txt", "x\n", at)
        p.commit(name, at)
        p.office("handin", "--badge", line, "--text", "report", cwd=at)
        p.office("clock-out", "--badge", line, "--result", "done")
        if merge:
            p.git("merge", "-q", "--no-ff", "--no-edit", "claude/" + name)
        return bid, line, at

    # A: the badge hired first is given the session last, and is at work in it
    one, oline, _ = p.hire("one", "--role", "builder", "--files", "src/")
    two, _, _ = done("two", "local_a")
    check("rotate: one badge, merged, is SPENT", row("local_a").get("word") == "SPENT", row("local_a"))
    p.office("assign", one, "--session", "local_a")
    r = row("local_a")
    check("rotate: HOLD while another badge of the session is on the clock, and it is named", r.get("word") == "HOLD" and one in str(r.get("why")), r)
    rc, out = p.office("retire", two, "--by", p.mgr, "--archived", "--words", "yes")
    check("... and retire refuses it", rc == 3 and one in out, out)
    p.office("clock-out", "--badge", oline, "--result", "done")
    check("... and it is SPENT again once that badge clocked out", row("local_a").get("word") == "SPENT", row("local_a"))

    # B: an earlier badge's branch and its uncommitted file
    b1, _, wt = done("b1", "local_b", merge=False)
    p.put("src/left.txt", "x\n", wt)
    b2, _, _ = done("b2", "local_b")
    r = row("local_b")
    check("rotate: HOLD for an earlier badge's dirty worktree and its unmerged branch", r.get("word") == "HOLD" and r.get("id") == b2
          and "worktree dirty" in str(r.get("why")) and "branch claude/b1" in str(r.get("why")) and b1 in str(r.get("why")), r)
    (wt / "src/left.txt").unlink()
    p.git("cherry-pick", "claude/b1")
    check("... and SPENT once its work is on main, as a copy", row("local_b").get("word") == "SPENT", row("local_b"))
    p.git("worktree", "remove", str(wt))
    p.git("branch", "-D", "claude/b1")
    check("... and with the branch deleted after it", row("local_b").get("word") == "SPENT", row("local_b"))
    rc, out = p.office("retire", b2, "--by", p.mgr, "--archived", "--words", "yes")
    check("... and retire takes it", rc == 0, out)

    # C: an earlier badge's job in the queue
    c1, _, _ = done("c1", "local_c")
    done("c2", "local_c")
    p.put(".foundry/foundry.toml", 'project = "Faults"\n[resource]\nname = "box"\nseats = ["a"]\n')
    now = time.time()
    p.office_dir.joinpath("rq.queue.json").write_text(json.dumps([{"id": c1, "job": "long", "prio": 5, "at": now, "beat": now, "any": True}]), encoding="utf-8")
    r = row("local_c")
    check("rotate: HOLD for an earlier badge's job in the queue", r.get("word") == "HOLD" and c1 in str(r.get("why")), r)
    p.office_dir.joinpath("rq.queue.json").unlink()

    # the hand-off names a longer branch
    done("fix", "local_d", merge=False)
    note = p.office_dir / "briefs" / "handoff-day-20300101.md"
    note.parent.mkdir(exist_ok=True)
    note.write_text("branch claude/fix-lexer is parked\n", encoding="utf-8")
    check("rotate: claude/fix-lexer in the hand-off does not name claude/fix", row("local_d").get("word") == "HOLD", row("local_d"))
    note.write_text("parked: other/claude/fix and src/claude/fix\n", encoding="utf-8")
    check("... nor does the same name under another folder", row("local_d").get("word") == "HOLD", row("local_d"))
    for text in ("branch `claude/fix` is parked", "parked: origin/claude/fix.", "claude/fix at 1234abcd"):
        note.write_text(text + "\n", encoding="utf-8")
        check(f"... and {text!r} does", row("local_d").get("word") == "SPENT", row("local_d"))

    # a manager's session and a grader's badge
    old = p.mgr
    p.office("handoff", "--by", old)
    p.mgr = p.badge(p.office("appoint", "--name", "next", "--session", "local_n", "--relieve")[1])
    p.office("clock-in", "--badge", p.mgr)
    gid, _, _ = p.hire("gr", "--role", "grader", "--lane", "G1")
    rc, out = p.office("assign", gid, "--session", "local_m", "--by", p.mgr)
    check("a former manager's session takes no grader's badge", rc == 3 and "cannot grade lane G1" in out, out)
    rc, out = p.office("assign", gid, "--session", "local_fresh", "--by", p.mgr)
    check("... and a fresh one does", rc == 0, out)


def merged_after_copy(p):
    bid, line, _ = p.hire("b", "--role", "builder", "--files", "src/")
    p.office("assign", bid, "--session", "local_b")
    at = p.tree("b")
    p.put("src/contract.md", "the contract\n", at)
    first = p.commit("the contract", at)
    p.put("src/a.txt", "main moves\n")
    p.commit("main moves")
    p.git("cherry-pick", first)
    p.git("merge", "-q", "--no-edit", "main", cwd=at)
    rc, out = p.office("worktrees", "--json")
    check("a branch whose one commit was copied before it merged main is merged", [Path(r["path"]).name for r in json.loads(out)["removable"]] == ["b"], out)
    p.put("src/code.txt", "code\n", at)
    code = p.commit("the code", at)
    rc, out = p.office("handin", "--badge", line, "--text", "r", cwd=at)
    check("handin names the copy, and leaves it out of the --commits line", rc == 0 and f"already in main as copies ({first[:8]})" in out
          and first[:8] not in out.split("--commits")[-1] and code[:8] in out.split("--commits")[-1], out)
    p.office("clock-out", "--badge", line, "--result", "done")
    rc, out = p.office("rotate", "--by", p.mgr)
    check("... on HOLD while the code is not on main", f"HOLD  {bid}" in out and code[:8] in out and first[:8] not in out, out)
    p.git("cherry-pick", code)
    rc, out = p.office("rotate", "--by", p.mgr)
    check("... and SPENT once it is", f"SPENT {bid}" in out, out)


def the_round(p):
    def first():
        rc, out = p.office("round", "--by", p.mgr)
        return out

    p.tool("board.py", "usage", "10")
    p.put("gym/series/G1.json", json.dumps({"meta": {"lane": "G1"}, "points": [
        {"run_id": "20300101-000000-aaaa", "verdict": "FAIL", "n": 5, "ts": time.time()}]}))
    p.commit("a counted FAIL")
    out = first()
    check("the round names a failed counted run with no entry", "[lane] G1 FAIL, run 20300101-000000-aaaa: no failure entry" in out
          and "nothing needs you" not in out, out)
    rc, said = p.tool("board.py", "fail", "--what", "the answers were under the bar", "--lane", "G1", "--run-id", "20300101-000000-aaaa", "--verdict", "FAIL", "--plan", "p")
    out = first()
    check("... and not once it is filed", rc == 0 and "[lane]" not in out, said + out)
    rc, said = p.tool("board.py", "decide", "ask", "--question", "When?", "--options", "now | later", "--recommend", "now", "--by", "MGR-1")
    check("a decision that waits is asked", "waits on the user" in first(), said)
    p.office("freeze", "on", "--by", p.mgr, "--why", "counted run of G1")
    out = first()
    check("the round prints `freeze off` with --by", 'freeze off --by "<your line>"' in out, out)
    did = next(w for w in said.replace(":", " ").split() if w[0] == "D" and w[1:].isdigit())
    rc, said = p.tool("board.py", "decide", "answer", did, "--words", "Friday.")
    out = first()
    check("an answer held in a freeze is not asked for again", rc == 0 and f"{did} waits on the user" not in out and f"{did} is settled" in out, said + out)
    f = p.office_dir / "pending-state.jsonl"
    f.write_text(json.dumps({**json.loads(f.read_text(encoding="utf-8")), "failed": "no"}) + "\n", encoding="utf-8")
    check("... but one marked failed still waits", f"{did} waits on the user" in first())


def small_ones(p):
    for folder in ("docs/reviews/2030-01-01-day.md", "docs/research/x/y.md"):
        rc, out = p.office("hire", "--by", p.mgr, "--name", "rev", "--role", "scout", "--kind", "temp", "--job", "j", "--eta", "1h", "--files", folder)
        check(f"a hire on {folder} needs no --force-files", rc == 0 and "hired" in out, out)
    rc, out = p.office("hire", "--by", p.mgr, "--name", "rev", "--role", "scout", "--kind", "temp", "--job", "j", "--eta", "1h", "--files", "docs/review/x.md")
    check("... and a mistyped folder is refused as before", rc != 0 and "matches no file" in out, out)

    # what reads the output is gone before the first line
    r, w = os.pipe()
    os.close(r)
    try:
        done = subprocess.run([sys.executable, "-u", str(TOOLS / "office.py"), "hire", "--by", p.mgr, "--name", "piped", "--role", "scout", "--kind", "temp",
                               "--job", "j", "--eta", "1h"], env=p.env, cwd=str(p.root), stdout=w, stderr=subprocess.PIPE, text=True, encoding="utf-8", timeout=120)
    finally:
        os.close(w)
    said = done.stderr
    if os.name != "nt":  # Windows names a closed pipe another way
        check("a closed output pipe is no failed hire, and no exit 0", done.returncode == 1 and not said.strip(), (done.returncode, said))
    check("... and the badge is there once", sum(b["name"] == "piped" for b in json.loads((p.office_dir / "roster.json").read_text(encoding="utf-8"))["badges"].values()) == 1)


def leave_and_run(p):
    p.put(".foundry/foundry.toml", 'project = "Faults"\n[resource]\nname = "box"\nseats = ["a"]\n')
    slow = "import sys;sys.path.insert(0,%r);import rq;rq.POLL=2;sys.exit(rq.main())" % str(TOOLS)
    env = dict(p.env, PYTHONUNBUFFERED="1")

    def start(job):
        f = open(p.office_dir / (job + ".log"), "w", encoding="utf-8")
        return subprocess.Popen([sys.executable, "-c", slow, "run", "--id", "EMP-05", "--job", job, "--no-prepare", "--", f"echo RAN-{job}"], stdout=f,
                                stderr=subprocess.STDOUT, env=env, cwd=str(p.root), stdin=subprocess.DEVNULL), f

    def text(job):
        return (p.office_dir / (job + ".log")).read_text(encoding="utf-8", errors="replace")

    def until(cond):
        end = time.time() + 60
        while not cond() and time.time() < end:
            time.sleep(0.05)

    p.tool("rq.py", "take", "--id", "EMP-09", "--job", "holds it")
    old, f1 = start("old")
    until(lambda: "queued at" in text("old"))
    rc, out = p.tool("rq.py", "leave", "--id", "EMP-05")
    new, f2 = start("new")
    until(lambda: "queued at" in text("new"))
    until(lambda: old.poll() is not None)
    check("the process whose job left the queue exits 6, though its badge queued again", old.poll() == 6 and "RAN-old" not in text("old").replace("echo RAN-old", ""),
          (old.poll(), out, text("old")))
    p.tool("rq.py", "release", "--id", "EMP-09", "--note", "done")
    until(lambda: new.poll() is not None)
    check("... and the new job keeps its place and runs", new.poll() == 0 and "RAN-new" in text("new"), (new.poll(), text("new")))
    for q, f in ((old, f1), (new, f2)):
        if q.poll() is None:
            q.kill()
        q.wait()
        f.close()


def no_row(p):
    p.put(".foundry/foundry.toml", 'project = "Faults"\n[measure]\ncounted = "python gym/run.py counted <lane>"\n')
    p.tool("gym_init.py", "init")
    table = p.root / "gym/lane-inputs.toml"
    good = table.read_text(encoding="utf-8")
    queued = p.commit("the gym")
    p.put("notes.txt", "x\n")
    p.commit("a commit that moves no lane")
    rc, out = p.tool("sweep.py", "run", "--id", "MGR-1", "--out", "out/s0", "--queued-at", queued, "--check-only")
    check("a sweep whose lanes all have a row starts", rc == 0 and "can move a lane of this sweep" in out, out)
    table.write_text(good.replace("[lanes.G1]", "[lanes.G9]"), encoding="utf-8", newline="\n")
    queued = p.commit("no row for G1")
    p.put("gym/lanes/g1_example.py", (p.root / "gym/lanes/g1_example.py").read_text(encoding="utf-8") + "\n# moved\n")
    p.commit("the lane moved")
    rc, out = p.tool("sweep.py", "run", "--id", "MGR-1", "--out", "out/s1", "--queued-at", queued, "--check-only")
    check("one with no row for its lane says that it cannot be told, and does not start", rc == 5 and "G1 have no row in lane-inputs.toml" in out, out)


def main():
    tmp = Path(tempfile.mkdtemp(prefix="foundry-final-walls-")).resolve()
    try:
        for n, (part, kind) in enumerate(((bar_keys, None), (the_bar, Gym), (points_and_base, Project), (rotation, Project), (merged_after_copy, Project),
                                          (the_round, Project), (small_ones, Project), (leave_and_run, Project), (no_row, Project))):
            try:
                part(*([kind(tmp / str(n))] if kind else []))
            except Exception as e:  # one part that breaks is one failure, and the others still run
                check(f"{part.__name__} ran to its end", False, f"{type(e).__name__}: {e}")
    finally:
        os.chdir(REPO)
        shutil.rmtree(tmp, ignore_errors=True)
    print(f"final_walls_test: {OK} ok, {len(FAILS)} failed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
