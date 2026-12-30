#!/usr/bin/env python3
"""Where the office was wrong and the skills had to work around it: `python tests/office_faults_test.py`.

  - a branch whose commits were cherry-picked counts as merged for `rotate` and `retire`; a branch with a commit of its
    own left, a merge that changed files, commits that change nothing, or a git that fails does not;
  - `rotate` holds a manager's session while a temp runs in it;
  - an identity the repository's config held at the hire is a warning in the hand-in, one that came later is a PROBLEM;
  - a flagged title's commit that names another model passes only on the manager's word for that commit;
  - a grader's badge owns the series file `gym_init.py lane add` writes, and the lane's builder is refused it;
  - a READY hand-in says to clock out, and `hire` says when a session is assigned;
  - a temp's brief has no order a temp cannot follow;
  - a line of the G.M.'s inbox that is not UTF-8 is lost alone, and the round, the map and gm.py say so;
  - a sweep does not start on a sweep-STOP left from before, and one made during a lane still pauses it.

Scratch projects in a temp folder; nothing is written outside it.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
TOOLS = REPO / "tools"
FAILS, OK = [], 0


def check(name, cond, got=None):
    global OK
    if cond:
        OK += 1
    else:
        FAILS.append(name)
        print(f"FAIL {name}" + (f": {str(got)[-1500:]}" if got is not None else ""))


class Project:
    """A scratch repository with a crew office and a manager on the clock, whose session is local_m."""

    def __init__(self, base, profile=""):
        self.root, self.office_dir, self.wts = base / "proj", base / "office", base / "wt"
        (self.root / ".foundry").mkdir(parents=True)
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("FOUNDRY_", "GIT_"))}
        self.env.update(FOUNDRY_ROOT=str(self.root), FOUNDRY_MAIN=str(self.root), FOUNDRY_PATHS_OFFICE=str(self.office_dir),
                        PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8", GIT_CONFIG_GLOBAL=os.devnull,
                        GIT_CONFIG_NOSYSTEM="1", GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.invalid",
                        GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.invalid")
        self.put(".foundry/foundry.toml", 'project = "Faults"\n' + profile)
        self.put(".gitignore", "out/\n")
        self.put("src/a.txt", "a\n")
        self.put("docs/progress/state.json", json.dumps({"shift": {"id": "s1", "crew_max": 20, "blocks": []}, "queue": []}))
        self.git("init", "-q", "-b", "main")
        self.commit("base")
        self.mgr = self.badge(self.office("appoint", "--name", "boss", "--session", "local_m")[1])
        self.office("clock-in", "--badge", self.mgr)

    def put(self, rel, text, at=None):
        f = (at or self.root) / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text, encoding="utf-8", newline="\n")

    def tool(self, name, *a, cwd=None, **env):
        r = subprocess.run([sys.executable, str(TOOLS / name), *map(str, a)], cwd=str(cwd or self.root), env={**self.env, **env},
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
        return r.returncode, r.stdout + r.stderr

    def office(self, *a, **k):
        return self.tool("office.py", *a, **k)

    def git(self, *a, cwd=None):
        r = subprocess.run(["git", "-c", "commit.gpgsign=false", *a], cwd=str(cwd or self.root), env=self.env, capture_output=True,
                           text=True, encoding="utf-8", errors="replace", timeout=120)
        assert r.returncode == 0, (a, r.stdout, r.stderr)
        return r.stdout.strip()

    def commit(self, message, cwd=None, *more):
        self.git("add", "-A", cwd=cwd)
        self.git("commit", "-q", *more, "-m", message, cwd=cwd)
        return self.git("rev-parse", "HEAD", cwd=cwd)

    @staticmethod
    def badge(out):
        return next((x[7:] for x in out.splitlines() if x.startswith("badge: ")), "")

    def hire(self, name, *more, kind="session"):
        """(id, badge line, all that hire printed) of a hire that has clocked in."""
        _, out = self.office("hire", "--by", self.mgr, "--name", name, "--kind", kind, "--job", f"job {name}", "--eta", "1h", *more)
        line = self.badge(out)
        self.office("clock-in", "--badge", line)
        return line.partition("ID:")[2].split(" ")[0], line, out

    def tree(self, name):
        at = self.wts / name
        self.git("worktree", "add", "-q", "-b", "claude/" + name, str(at), "main")
        return at

    def roster(self, bid):
        return json.loads((self.office_dir / "roster.json").read_text(encoding="utf-8"))["badges"][bid]


def merged_as_copies(p):
    ids, lines = {}, {}
    for name in ("picked", "kept", "evil", "nothing", "gone", "tidy"):
        bid, line, _ = p.hire(name, "--role", "builder", "--files", "src/")
        p.office("assign", bid, "--session", "local_" + name)
        ids[name], lines[name] = bid, line
        at = p.tree(name)
        if name != "nothing":
            p.put(f"src/{name}.txt", name + "\n", at)
            p.commit(name, at)
    p.put("src/kept2.txt", "x\n", p.wts / "kept")
    p.commit("kept, more", p.wts / "kept")
    # main moves, so that a copy has another sha; one more on `evil` merges main and changes a file in the merge
    p.put("src/a.txt", "moved\n")
    p.commit("main moves")
    p.commit("nothing at all", p.wts / "nothing", "--allow-empty")
    p.commit("nothing at all", None, "--allow-empty")  # main holds an empty commit too, so git may call the other its copy
    for name in ("evil", "tidy"):
        p.git("merge", "-q", "--no-commit", "--no-ff", "main", cwd=p.wts / name)
        if name == "evil":
            p.put("src/a.txt", "changed in the merge\n", p.wts / name)
        p.commit("merge main", p.wts / name)
    for name in ("picked", "kept", "evil", "gone", "tidy"):
        p.git("cherry-pick", p.git("rev-list", "--reverse", "--no-merges", f"main..claude/{name}").split()[0])
    for name in ids:
        rc, out = p.office("handin", "--badge", lines[name], "--text", "report", cwd=p.wts / name)
        check(f"{name}: the hand-in is READY", rc == 0, out)
        p.office("clock-out", "--badge", lines[name], "--result", "done")

    def rows():
        rc, out = p.office("rotate", "--by", p.mgr, "--json")
        return {r["id"]: r for r in json.loads(out)["rows"]} if rc == 0 else {}

    got = {name: rows().get(bid, {}) for name, bid in ids.items()}
    check("rotate: a cherry-picked branch is merged, so its session is SPENT", got["picked"].get("word") == "SPENT", got["picked"])
    check("... and so is one that also merged the main branch in and changed nothing by it", got["tidy"].get("word") == "SPENT", got["tidy"])
    for name, words in (("kept", "1 of its commits have no copy there"), ("evil", "a merge commit on it changes files itself"),
                        ("nothing", "neither merged")):
        check(f"rotate: {name} stays on HOLD, with why", got[name].get("word") == "HOLD" and words in str(got[name].get("why")), got[name])
    rc, out = p.office("retire", ids["picked"], "--by", p.mgr, "--archived", "--words", "yes")
    rc2, out2 = p.office("retire", ids["kept"], "--by", p.mgr, "--archived", "--words", "yes")
    check("retire takes the cherry-picked one and refuses the other", rc == 0 and rc2 == 3 and "no copy there" in out2, out + out2)

    # the question itself, asked of git and of a git that fails
    for k in [k for k in os.environ if k.startswith(("FOUNDRY_", "GIT_"))]:
        os.environ.pop(k)
    os.environ.update({k: v for k, v in p.env.items() if k.startswith(("FOUNDRY_", "GIT_"))})
    sys.path.insert(0, str(TOOLS))
    import office
    said = {n: office.copied_over(p.root, "main", "claude/" + n) for n in ids}
    check("copied_over: None for copies alone", said["picked"] is None and said["gone"] is None and all(said[n] for n in ("kept", "evil", "nothing")), said)
    p.git("branch", "at-main", "main")
    check("copied_over: a branch with no commit of its own is no merged work", "no commit" in (office.copied_over(p.root, "main", "at-main") or ""))
    real = office.git
    try:
        for word in ("cherry", "log", "diff"):
            for rc in (None, 128):
                office.git = lambda args, *a, word=word, rc=rc, **k: (rc, "") if args[0] == word else real(args, *a, **k)
                check(f"copied_over: a `git {word}` that fails ({rc}) is never read as merged", office.copied_over(p.root, "main", "claude/picked"))
    finally:
        office.git = real

    # worktrees: the same rule
    rc, out = p.office("worktrees", "--json")
    f = json.loads(out)
    go = {Path(r["path"]).name for r in f["removable"]}
    check("worktrees: the copied ones are finished, the others are held with why",
          go == {"picked", "gone", "tidy"} and all("not merged into main: " in str(r["why"]) for r in f["held"]) and len(f["held"]) == 3, f)

    # a temp in the manager's session holds that session
    old = p.mgr
    tid, tline, _ = p.hire("helper", "--role", "scout", kind="temp")
    p.office("handoff", "--by", old)
    p.mgr = p.badge(p.office("appoint", "--name", "next", "--session", "local_n", "--relieve")[1])
    p.office("clock-in", "--badge", p.mgr)
    row = rows().get("MGR-1", {})
    check("rotate: a relieved manager's session is on HOLD while a temp runs in it", row.get("word") == "HOLD"
          and f"the temp {tid} runs in it and ends with it" in row.get("why", []), row)
    rc, out = p.office("retire", "MGR-1", "--by", p.mgr, "--archived", "--words", "yes")
    check("... and cannot be retired", rc == 3 and tid in out, out)
    # one hired there that has not clocked in yet holds it too
    p.office("clock-out", "--badge", tline, "--result", "done")
    _, out = p.office("hire", "--by", p.mgr, "--name", "late", "--kind", "temp", "--role", "scout", "--job", "j", "--eta", "1h")
    late = p.badge(out)
    lid = late.partition("ID:")[2].split(" ")[0]
    old, p.mgr = p.mgr, p.badge(p.office("appoint", "--name", "third", "--session", "local_o", "--relieve")[1])
    p.office("clock-in", "--badge", p.mgr)
    row = rows().get("MGR-2", {})
    check("... and so does a temp that is hired and not clocked in yet", f"the temp {lid} runs in it and ends with it" in row.get("why", []), row)
    p.office("clock-out", "--by", p.mgr, "--id", lid, "--result", "lost")
    row = rows().get("MGR-2", {})
    check("... until it is clocked out", row.get("why") == ["no hand-off written"], row)
    row = rows().get("MGR-1", {})
    check("... and is SPENT once the temp clocked out", row.get("word") == "SPENT", row)


def identity(p):
    p.git("config", "user.name", "The Project")
    _, line, _ = p.hire("one", "--role", "builder", "--files", "src/")
    at = p.tree("one")
    p.put("src/one.txt", "1\n", at)
    p.commit("one", at)
    handin = lambda: p.office("handin", "--badge", line, cwd=at)  # noqa: E731
    rc, out = handin()
    check("an identity from before the hire is a warning, and the hand-in is READY",
          rc == 0 and "warning  the repo's own git config sets user.name = 'The Project', as it did when this badge was hired" in out, out)
    p.git("config", "user.email", "leak@example.invalid", cwd=at)
    rc, out = handin()
    check("one that appeared during the job is a PROBLEM", rc == 1 and "PROBLEM  the repo's own git config sets user.email" in out
          and "it was not set when this badge was hired" in out and "PROBLEM  the repo's own git config sets user.name" not in out, out)
    p.git("config", "--unset", "user.email")
    p.git("config", "user.name", "leaked")
    rc, out = handin()
    check("one that changed during the job is a PROBLEM that names what it was", rc == 1 and "'leaked'" in out and "it was 'The Project'" in out, out)
    p.git("config", "--unset", "user.name")
    rc, out = handin()
    check("one that is gone is a warning", rc == 0 and "no longer sets user.name" in out, out)
    p.git("config", "user.name", "The Project")
    f = p.office_dir / "roster.json"
    doc = json.loads(f.read_text(encoding="utf-8"))
    for b in doc["badges"].values():
        b.pop("git_identity", None)
    f.write_text(json.dumps(doc), encoding="utf-8")
    rc, out = handin()
    check("a badge with no record of the config at its hire is not let off", rc == 1 and "no record of what it held" in out, out)
    p.git("config", "--unset", "user.name")


def another_model(p):
    bid, line, out = p.hire("sec", "--title", "guard", "--files", "src/")
    check("hire: a session is assigned before its badge when it is open, and once its id is known when it is started",
          "assign first: record the session" in out and "already open" in out and "as soon as its id is known" in out, out)
    at = p.tree("sec")
    p.put("src/s1.txt", "1\n", at)
    p.commit("by the title's model\n\nBuilt-by: model-one", at)
    p.put("src/s2.txt", "2\n", at)
    other = p.commit("by another\n\nBuilt-by: model-two", at)
    handin = lambda: p.office("handin", "--badge", line, cwd=at)  # noqa: E731
    rc, out = handin()
    check("a commit that names another model is a PROBLEM that sends it to the manager, not to a false trailer",
          rc == 1 and f"{other[:8]} `Built-by: model-two`" in out and "--other-model" in out and "lack the trailer" not in out, out)
    p.put("src/s3.txt", "3\n", at)
    bare = p.commit("names nobody", at)
    allow = lambda *a, by=p.mgr: p.office("amend", bid, "--by", by, *a)  # noqa: E731
    for what, a in (("no reason", ("--other-model", other[:8])), ("an empty reason", ("--other-model", other[:8], "--why", " ")),
                    ("a reason alone", ("--why", "x")), ("a sha nobody has", ("--other-model", "abcdef12", "--why", "x")),
                    ("a branch's name", ("--other-model", "claude/sec", "--why", "x")),
                    ("a commit with no trailer", ("--other-model", bare[:8], "--why", "x"))):
        rc, out = allow(*a)
        check(f"amend --other-model refuses {what}", rc == 3 and "other_model" not in p.roster(bid), out)
    rc, out = allow("--other-model", other[:8], "--why", "x", by=line)
    check("... and the employee's own line", rc == 3 and "other_model" not in p.roster(bid), out)
    rc, out = allow("--other-model", other[:8], "--why", "the first turn\nran on  model-two")
    kept = p.roster(bid).get("other_model", {})
    check("the manager's allowance is on the roster with its reason", rc == 0 and list(kept) == [other]
          and kept[other]["why"] == "the first turn ran on model-two" and kept[other]["by"] == "MGR-1", out)
    rc, out = handin()
    check("a commit with no trailer stays a PROBLEM beside it", rc == 1 and f"1 commit(s) lack the trailer line `Built-by: model-one` ({bare[:8]})" in out
          and out.count("PROBLEM  ") == 1, out)
    p.git("reset", "-q", "--hard", "HEAD~1", cwd=at)
    rc, out = handin()
    filed = (p.office_dir / "handins" / f"{bid}.md").read_text(encoding="utf-8")
    check("without it the hand-in is READY, and the filed hand-in gives the commit, the model and the reason", rc == 0
          and all(x in filed for x in (other[:8], "Built-by: model-two", "the first turn ran on model-two", "MGR-1 lets it pass")), out)
    check("a READY hand-in tells a builder's session to clock out", "clock out now" in out and "stay clocked in" not in out, out)
    p.git("commit", "-q", "--amend", "-m", "again\n\nbuilt-by: Model-One", cwd=at)
    rc, out = handin()
    rc2, out2 = allow("--other-model", p.git("rev-parse", "HEAD", cwd=at), "--why", "x")
    check("the title's own trailer in other letters names no other model: reword it", rc == 1 and "lack the trailer line" in out
          and rc2 == 3 and "names no other model" in out2, out + out2)
    p.git("commit", "-q", "--amend", "-m", "again\n\nBuilt-by: model-two", cwd=at)
    rc, out = handin()
    check("the allowance is for that sha alone", rc == 1 and "name another model" in out, out)
    p.office("clock-out", "--badge", line, "--result", "partial")
    new = p.git("rev-parse", "HEAD", cwd=at)
    rc, out = allow("--other-model", new, "--why", "the same work")
    rc2, out2 = allow("--other-model", new, "--why", "the same work", "--job", "more")
    rc3, out3 = p.office("handin", "--badge", line, "--by", p.mgr, "--repo", at)
    check("it is given after a clock-out too, alone, and the manager's own check then passes",
          rc == 0 and rc2 == 3 and "clocked out" in out2 and rc3 == 0, out + out2 + out3)
    plain, _, _ = p.hire("plain", "--role", "builder", "--files", "src/")
    rc, out = p.office("amend", plain, "--by", p.mgr, "--other-model", new, "--why", "x")
    check("a title with no trailer needs none", rc == 3 and "asks for no trailer" in out, out)


def series_file(p):
    _, line, out = p.hire("gr", "--role", "grader", "--lane", "G7")
    _, bline, _ = p.hire("bu", "--role", "builder", "--lane", "G7", "--files", "src/")
    for who, badge in (("grader", line), ("builder", bline)):
        at = p.tree("g7-" + who)
        p.put("gym/series/G7.json", '{"points": []}\n', at)
        p.commit("the lane's empty series", at)
        rc, out = p.office("handin", "--badge", badge, cwd=at)
        if who == "grader":
            check("a grader's badge owns the lane's series file", rc == 0, out)
            for what, text in (("a point written by hand", '{"points": [{"verdict": "PASS"}]}\n'), ("a file that does not read", "{\n")):
                p.put("gym/series/G7.json", text, at)
                p.commit(what, at)
                rc, out = p.office("handin", "--badge", badge, cwd=at)
                check(f"... but not {what} in it", rc == 1 and "changes the points of gym/series/G7.json" in out, out)
            p.office("amend", badge.partition("ID:")[2].split(" ")[0], "--by", p.mgr, "--add-files", "gym/series/G7.json", "--force-files")
            rc, out = p.office("handin", "--badge", badge, cwd=at)
            check("... unless the manager names the file on the badge", rc == 0, out)
        else:
            check("the lane's builder is refused it, whatever its files say", rc == 1 and "changes lane G7's grader files (gym/series/G7.json" in out, out)


    # a grader who empties, or takes away, a series that holds points
    p.put("gym/series/G8.json", '{"points": [{"verdict": "FAIL"}]}\n')
    p.commit("a counted run's records")
    _, line, _ = p.hire("gr8", "--role", "grader", "--lane", "G8")
    at = p.tree("g8")
    p.put("gym/series/G8.json", '{"points": []}\n', at)
    p.commit("emptied", at)
    rc, out = p.office("handin", "--badge", line, cwd=at)
    check("a grader's branch that empties the series is a PROBLEM", rc == 1 and "changes the points of" in out, out)
    p.git("rm", "-q", "gym/series/G8.json", cwd=at)
    p.commit("taken away", at)
    rc, out = p.office("handin", "--badge", line, cwd=at)
    check("... and so is one that takes it away", rc == 1 and "changes the points of" in out, out)


def temp_brief(p):
    """The temp's brief beside a session's of the same title: what a temp cannot do is in the session's alone."""
    p.put(".foundry/foundry.toml", 'project = "Faults"\n[resource]\nname = "the bench"\nseats = ["a"]\n[measure]\nselftest = "gymtest"\n')
    more = ("--role", "builder", "--files", "src/", "--rq", "--lane", "G1", "--limit", "src=5", "--base-check", "abcdef12")
    tid, line, temp = p.hire("t", *more, kind="temp")
    _, _, sess = p.hire("s", *more)
    temp, sess = (x.split("--- brief (", 1)[-1] for x in (temp, sess))
    cannot = ("message the manager", "in the background", "end your turn", "its end wakes you", "Ask the manager", "report to the manager",
              "before you message", "--waiting-on", "and stop. Never clear yourself", "the user /clears it")
    check("a session's brief has each of these orders", all(x in sess for x in cannot), [x for x in cannot if x not in sess])
    left = [x for x in cannot if x in temp.replace("no background command", "")]
    check("a temp's brief has none of them", not left, (left, temp))
    check("... and says what a temp does instead", all(x in temp for x in (
        "Run every command in the foreground", "cannot message it", "--result partial", "give your report as your final message")), temp)
    rc, out = p.office("me", "--badge", line)
    check("`me` prints the temp's own brief", rc == 0 and not [x for x in cannot if x in out.replace("no background command", "")], out)


def inbox(p):
    ask = lambda q: p.tool("gm.py", "inbox", "ask", "--from", "MGR-1", "--question", q)  # noqa: E731
    ask("the first?")
    f = p.office_dir / "gm" / "inbox.jsonl"
    with open(f, "ab") as fh:
        fh.write(b'{"ev": "ask", "id": "Q2", "question": "caf\xe9?"}\n')
    rc, out = ask("the third?")
    check("a new question's number is past the damaged line's", rc == 0 and "Q3 is" in out, out)
    said = "gm/inbox.jsonl has 1 damaged line(s), left out: line 2: not UTF-8 text"
    rc, out = p.tool("gm.py", "inbox", "list")
    check("gm.py inbox list: the other lines are there, and the lost one is said", rc == 0 and "the first?" in out and "the third?" in out and said in out, out)
    rc, out = p.tool("gm.py", "pulse", "--no-goal")
    check("gm.py pulse: the same, with what ends it", "Q1, Q3" in out and said in out and "take the line out of the file" in out, out)
    rc, out = p.office("round")
    check("office.py round: the same", rc == 0 and "Q1 waits" in out and "Q3 waits" in out and f"note: {said}" in out, out)
    r = subprocess.run([sys.executable, str(TOOLS / "gm.py"), "inbox", "show", "Q1"], cwd=str(p.root), env=p.env, capture_output=True,
                       text=True, encoding="utf-8", timeout=120)
    check("gm.py inbox show prints JSON alone on stdout", json.loads(r.stdout or "{}").get("id") == "Q1", r.stdout + r.stderr)


def stop_file(base):
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from sweep_selftest import Scratch
    s = Scratch(base)
    s.office.mkdir(parents=True, exist_ok=True)
    stop = s.office / "sweep-STOP"
    stop.write_text("", encoding="utf-8")
    for more in ((), ("--check-only",)):
        rc, out = s.sweep("run", "--id", "MGR-9", "--out", "out/sweeps/a", "--lanes", "G1", *more)
        check(f"a sweep-STOP left from before refuses the start{' (--check-only)' if more else ''}: exit 3, the file named, nothing written",
              rc == 3 and "sweep-STOP is there" in out and "Delete the file" in out and not (s.repo / "out" / "sweeps").exists()
              and sorted(x.name for x in s.office.iterdir()) == ["sweep-STOP"], (rc, out))
    stop.unlink()
    # a lane whose command makes the file: the pause between two lanes stays exit 0
    py = str(sys.executable).replace("\\", "/")
    (s.repo / "fake" / "pause.py").write_text("import os, pathlib\npathlib.Path(os.environ['FAKE_OFFICE'], 'sweep-STOP').touch()\n",
                                              encoding="utf-8")
    s.write_profile(counted=f'"{py}" fake/pause.py <lane>')
    s.commit("a lane that pauses the sweep")
    rc, out = s.sweep("run", "--id", "MGR-9", "--out", "out/sweeps/b", "--lanes", "G1 G2")
    check("one made during a lane pauses the sweep before the next, exit 0", rc == 0 and "paused before G2" in out and "not run: G2" in out
          and [r[0] for r in s.rows("b")] == ["G1"], (rc, out))


def main():
    tmp = Path(tempfile.mkdtemp(prefix="foundry-faults-")).resolve()
    guard = '[titles.guard]\nlike = "fixer"\n[flagged.guard]\nmodel = "model-one"\ntrailer = "Built-by: model-one"\n'
    try:
        for part, *a in ((merged_as_copies, "copies"), (identity, "identity"), (another_model, "model", guard),
                         (series_file, "series", '[measure]\ngrader_owned = ["gym/prereg"]\n'),
                         (temp_brief, "temp"), (inbox, "inbox"), (stop_file, "sweep")):
            try:
                part(tmp / a[0] if part is stop_file else Project(tmp / a[0], *a[1:]))
            except Exception as e:  # one part that breaks is one failure, and the others still run
                check(f"{part.__name__} ran to its end", False, f"{type(e).__name__}: {e}")
    finally:
        os.chdir(REPO)
        shutil.rmtree(tmp, ignore_errors=True)
    print(f"office_faults_test: {OK} ok, {len(FAILS)} failed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
