#!/usr/bin/env python3
"""The general manager's desk when nobody sits at it, and what its numbers mean: `python tests/gm_test.py`.

The six faults a project found in five days with a general manager (docs/ACTION-PLAN.md, plan 10):

  1. a G.M. whose session went quiet still counted as at the desk, and a question waited on nobody; and a project
     that never had one was asked for an inbox entry;
  2. "expected" was read as a cap;
  3. the size was measured on today's tree, not on the one a merge would leave;
  4. the pulse's goal command ran past its limit, and the size walked git-ignored folders;
  5. the inbox's place is written in the skill (checked here by its words);
  6. one question got several entries, and nobody could tell whose it was or where the answer was typed.

Every command is its own process on a scratch project in a temp folder. Nothing is written outside it.
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
TOOLS = REPO / "tools"
PY = sys.executable
FAILS, OK = [], 0
WORDS = "be the G.M. (the user, in this test)"


def check(name, cond, got=None):
    global OK
    if cond:
        OK += 1
    else:
        FAILS.append(name)
        print(f"FAIL {name}" + (f": {str(got)[-1500:]}" if got is not None else ""))


class Project:
    """A scratch project of its own, with an office, a state and git."""

    def __init__(self, base: Path, name: str, profile=""):
        self.root, self.office_dir = base / name, base / (name + "-office")
        self.root.mkdir()
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("FOUNDRY_", "GIT_"))}
        self.env.update(FOUNDRY_ROOT=str(self.root), FOUNDRY_MAIN=str(self.root), FOUNDRY_PATHS_OFFICE=str(self.office_dir),
                        PYTHONDONTWRITEBYTECODE="1", GIT_AUTHOR_NAME="gm", GIT_AUTHOR_EMAIL="gm@example.invalid",
                        GIT_COMMITTER_NAME="gm", GIT_COMMITTER_EMAIL="gm@example.invalid",
                        GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
        self.write(".foundry/foundry.toml", 'project = "T"\n' + profile)
        self.write("docs/progress/state.json", json.dumps({"updated": "2030-01-10T10:00:00-06:00", "now": {}, "shift": {}}))
        self.git("init", "-q", "-b", "main")

    def write(self, rel, text):
        p = self.root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8", newline="\n")
        return p

    def run(self, *args, cwd=None, limit=300):
        r = subprocess.run([str(a) for a in args], cwd=str(cwd or self.root), env=self.env, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=limit)
        return r.returncode, (r.stdout or "") + (r.stderr or "")

    def git(self, *args, cwd=None):
        rc, out = self.run("git", *args, cwd=cwd)
        if rc != 0:
            raise RuntimeError(f"git {args}: {out}")
        return out.strip()

    def commit(self, what):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", what)

    def gm(self, *args):
        return self.run(PY, TOOLS / "gm.py", *args)

    def board(self, *args):
        return self.run(PY, TOOLS / "board.py", *args)

    def badge(self, *args):
        """An office command that mints a badge, clocked in: its signed line."""
        rc, out = self.run(PY, TOOLS / "office.py", *args)
        line = next((x[len("badge: "):] for x in out.splitlines() if x.startswith("badge: ")), "")
        rc2, out2 = self.run(PY, TOOLS / "office.py", "clock-in", "--badge", line)
        if rc or rc2 or not line:
            raise RuntimeError(out + out2)
        return line

    def quiet_for(self, bid, hours):
        """Move every punch of a badge back, as if it had last been heard that long ago."""
        f = next(p for p in self.office_dir.glob("*.jsonl") if bid in p.read_text(encoding="utf-8"))
        rows = [json.loads(x) for x in f.read_text(encoding="utf-8").splitlines() if x.strip()]
        for e in rows:
            if e.get("id") == bid:
                e["at"] -= hours * 3600
        rows.sort(key=lambda e: e["at"])
        f.write_text("".join(json.dumps(e) + "\n" for e in rows), encoding="utf-8", newline="\n")

    def decisions(self):
        return json.loads((self.root / "docs/progress/state.json").read_text(encoding="utf-8")).get("decisions") or []

    def ask(self, by, question, *more):
        return self.board("decide", "ask", "--by", by, "--question", question, *more)


def the_desk(base):
    # a project that never had a G.M.: decide ask is as it was before the level existed
    p = Project(base, "none")
    rc, out = p.ask("MGR-1", "Which font?", "--options", "a | b")
    d = (p.decisions() or [{}])[0]
    check("with no G.M. ever appointed, a manager's decide ask needs no inbox entry, and says why",
          rc == 0 and d.get("question") == "Which font?" and "inbox" not in d and "no G.M. is appointed" in out, out)
    rc, out = p.ask("MGR-1", "A refusal by a hook: may I?", "--exception", "hook")
    check("... nor does one of the three exceptions, and the word is still checked",
          rc == 0 and p.decisions()[0].get("exception") == "hook"
          and p.ask("MGR-1", "Another?", "--exception", "money")[0] == 3, out)
    rc, out = p.gm("inbox", "list", "--open")
    check("... and the inbox says the desk is empty", rc == 0 and "the desk is empty (no G.M. is appointed)" in out, out)

    # a G.M. at the desk: the gate holds; gone quiet past the profile's own limit: the desk is empty
    p = Project(base, "quiet", "[limits]\nmanager_stale_min = 180\n")
    line = p.badge("gm", "--name", "gm-t", "--words", WORDS)
    rc, out = p.ask("MGR-1", "Which name?")
    check("with a G.M. at the desk, a manager's question still goes to it first (exit 3)",
          rc == 3 and "goes to the G.M. first" in out and not p.decisions(), out)
    rc, out = p.gm("inbox", "ask", "--from", "MGR-1", "--question", "Which name?")
    check("... and inbox ask says it waits at the desk", rc == 0 and "at the G.M.'s desk" in out, out)
    rc, out = p.ask("MGR-1", "which  NAME?")
    check("... and decide ask in the words of a waiting question finds it, and says whose turn it is",
          rc == 3 and "Q1 is still open at the G.M.'s desk" in out, out)
    p.quiet_for("GM-1", 2.5)
    rc, out = p.ask("MGR-1", "Another?")
    check("a G.M. quiet for less than the profile's limit is still at the desk", rc == 3 and not p.decisions(), out)
    p.quiet_for("GM-1", 2)
    j = json.loads(p.board("brief", "--keys", "inbox")[1])["inbox"]
    check("one quiet past the limit (limits.manager_stale_min) is absent: the brief says the desk is empty, and why",
          j["gm_at_desk"] is False and str(j.get("desk", "")).startswith("empty: GM-1 is on the clock but was last heard 4.5 h ago"), j)
    out = p.gm("inbox", "list", "--open")[1]
    check("... the inbox says so", "the desk is empty (GM-1 is on the clock but was last heard" in out and "limits.manager_stale_min" in out, out)
    out = p.gm("pulse")[1]
    check("... the pulse says so, and that the question goes to the user",
          "the desk: empty: GM-1" in out and "Q1: the manager takes them to the user now" in out, out)
    rc, out = p.gm("inbox", "ask", "--from", "MGR-1", "--question", "Which port?")
    check("... inbox ask sends the manager to the user", rc == 0 and "no G.M. is at the desk (GM-1 is on the clock but" in out
          and "Do not ask the user" not in out, out)
    rc, out = p.ask("MGR-1", "Which colour?")
    check("... and decide ask takes the question with no inbox entry, and says why",
          rc == 0 and "no inbox entry needed: GM-1" in out and "inbox" not in p.decisions()[0], out)
    rc, out = p.ask("MGR-1", "Which name?")
    check("... linking the entry that already waits in the inbox, so it is not ruled on as well",
          rc == 0 and p.decisions()[0].get("inbox") == "Q1", out)
    rc, out = p.gm("inbox", "rule", "Q1", "--by", line, "--ruling", "x", "--source", "y")
    check("... which a G.M. that comes back is refused to rule on, and told the desk reads empty",
          rc != 0 and "already filed as D2" in out and "Post progress" in out, out)
    p.run(PY, TOOLS / "office.py", "progress", "--badge", line, "--pct", "10", "--note", "back")
    check("one punch puts it back at the desk", p.ask("MGR-1", "Which shape?")[0] == 3)


def one_entry(base):
    p = Project(base, "entry")
    line = p.badge("gm", "--name", "gm-t", "--words", WORDS)
    p.gm("inbox", "ask", "--from", "MGR-1", "--question", "Spend 3 USD?")
    p.gm("inbox", "escalate", "Q1", "--by", line)
    rc, out = p.ask("GM-1", "May the round spend 3 USD?", "--from-inbox", "Q1")
    d = p.decisions()[0]
    check("the entry keeps whose question it is beside who filed it", rc == 0 and d["by"] == "GM-1" and d.get("asked_by") == "MGR-1", d)
    for by, q in (("FDR-1", "May the round  spend 3 usd?"), ("FDR-1", "Spend 3 USD?")):
        rc, out = p.ask(by, q)
        check(f"the same question from another session is refused and names the entry ({q!r})",
              rc == 3 and "D1 already asks the user this" in out and len(p.decisions()) == 1, out)
    rc, out = p.board("decide", "answer", "D1", "--words", "yes, once", "--said-in", "local_founder")
    d = p.decisions()[0]
    check("the answer keeps the session its words were typed in", rc == 0 and d["answer"] == "yes, once" and d.get("relayed_from") == "local_founder", out)
    out = p.board("decide", "list")[1]
    check("decide list shows both", "GM-1 for MGR-1: May the round" in out and "[typed in local_founder]" in out, out)
    rc, out = p.ask("FDR-1", "May the round spend 3 USD?")
    check("a question settled before may be asked again", rc == 0 and len(p.decisions()) == 2, out)
    rc, out = p.ask("FDR-1", "Ship on Friday?", "--asked-by", "MGR-4")
    check("--asked-by names it by hand", rc == 0 and p.decisions()[0].get("asked_by") == "MGR-4", out)
    # an inbox line that no longer reads still holds its number
    inbox = p.office_dir / "gm" / "inbox.jsonl"
    with open(inbox, "a", encoding="utf-8", newline="\n") as f:
        f.write('{"ev": "ask", "id": "Q2", "question": "torn\n')
    rc, out = p.gm("inbox", "ask", "--from", "MGR-1", "--question", "Which port?")
    check("a question after a damaged line gets a number of its own", rc == 0 and out.startswith("Q3 "), out)
    with open(inbox, "a", encoding="utf-8", newline="\n") as f:
        f.write('{"ev":"ask","id":"Q7","question":"cut sho')  # tight JSON, and no line end
    rc, out = p.gm("inbox", "ask", "--from", "MGR-2", "--question", "which PORT?")
    listed = p.gm("inbox", "list", "--open")[1]
    check("... and one after a line cut short is kept, on a line of its own", rc == 0 and out.startswith("Q8 ") and "Q8 [open]" in listed, listed)
    rc, out = p.gm("inbox", "ask", "--from", "MGR-2", "--question", "Pasted\u2028text?")
    listed = p.gm("inbox", "list", "--open")[1]
    check("a question with a line separator pasted into it is not lost", rc == 0 and "Q9 [open]" in listed, listed)
    for q in ("Q3", "Q8"):
        p.gm("inbox", "escalate", q, "--by", line, "--why", "the user's")
    first, second = (p.ask("GM-1", "Which port?", "--from-inbox", q) for q in ("Q3", "Q8"))
    check("two inbox questions in the same words are one entry for the user",
          first[0] == 0 and second[0] == 3 and "already asks the user this" in second[1] and "inbox close Q8" in second[1], second)


SIZE = '[size.src]\nglobs = ["src/**/*.py", "src/*.py"]\nexpect = 5\nmax = 20\n'


def the_size(base):
    p = Project(base, "size")
    p.write(".gitignore", "wt/\nsrc/gen/\n")
    p.write(".foundry/gm.toml", SIZE)
    p.write("src/a.py", "x\n" * 10)
    p.commit("base")
    rc, out = p.gm("size")
    check("past what was expected and under the most: exit 0, and it says expected is not a limit",
          rc == 0 and "10 lines" in out and "over what was expected" in out and "expected is not a limit" in out, out)
    check("a file two globs name is counted once", " 1 files" in out, out)
    out = p.gm("pulse")[1]
    check("the pulse says it too, beside the sizes and in what to correct",
          out.count("not a limit") == 2 and "nothing is cut to meet it" in out, out)

    for name, n in (("one", 6), ("two", 6)):
        p.git("checkout", "-q", "-b", name, "main")
        p.write(f"src/{name}.py", "y\n" * n)
        p.commit(name)
    p.git("checkout", "-q", "-b", "clash", "main")
    p.write("src/a.py", "z\n" * 10)
    p.write(".foundry/gm.toml", SIZE.replace("20", "9000"))
    p.commit("clash")
    p.git("checkout", "-q", "main")
    before = p.git("status", "--porcelain") + p.git("worktree", "list") + p.git("for-each-ref")
    rc, out = p.gm("size", "--with", "one")
    check("size --with a branch measures the tree as it would be after the merge", rc == 0 and "16 lines" in out and "with one (" in out, out)
    rc, out = p.gm("size", "--with", "one", "--with", "two")
    check("... several at once: two that each fit are over the most together (exit 1)", rc == 1 and "22 lines" in out
          and "over the most allowed" in out, out)
    rc, out = p.gm("size", "--with", "nowhere")
    check("... an unknown branch is refused", rc == 1 and "refused: no commit 'nowhere'" in out, out)
    p.write("src/a.py", "w\n" * 30)
    p.commit("main moved")
    rc, out = p.gm("size", "--with", "clash")
    check("... and one that does not merge cleanly", rc == 1 and "refused: clash does not merge cleanly" in out, out)
    p.git("reset", "-q", "--hard", "HEAD~1")
    p.write("src/a.py", "x\n" * 10)
    rc, out = p.gm("size", "--with", "clash")
    check("... a branch does not move the limit it is measured against", rc == 0 and "most 20 " in out, out)
    after = p.git("status", "--porcelain") + p.git("worktree", "list") + p.git("for-each-ref")
    check("measuring a merge leaves the checkout, its worktrees and its branches as they were", before == after, (before, after))

    # what git ignores is not walked: a worktree inside the checkout, and generated files
    p.git("worktree", "add", "-q", "wt/copy", "one")
    p.write("src/gen/big.py", "g\n" * 500)
    p.write("src/new.py", "n\n")
    p.write(".foundry/gm.toml", '[size.all]\nglobs = ["**/*.py"]\nexpect = 1000\nmax = 2000\n')
    rc, out = p.gm("size")
    check("git-ignored folders are not counted, a new file not yet added is", " 2 files" in out and "11 lines" in out, out)

    # a clone with its history cut off still merges; a submodule's files are part of the tree
    q = Project(base, "cut")
    q.write(".foundry/gm.toml", SIZE)
    for n in range(4):
        q.write(f"src/f{n}.py", "x\n")
        q.commit(f"c{n}")
    q.git("checkout", "-q", "-b", "side", "main~1")
    q.write("src/s.py", "x\n")
    q.commit("s")
    q.git("checkout", "-q", "main")
    # depth 2 from each tip keeps the commit the two share, and drops its parent
    q.git("clone", "-q", "--depth", "2", "--no-single-branch", q.root.as_uri(), str(base / "shallow"))
    rc, out = p.gm("size", "--root", str(base / "shallow"), "--with", "origin/side")
    check("size --with works in a shallow clone", rc == 0 and "5 lines" in out, out)
    q.write(".foundry/gm.toml", '[size.lib]\nglobs = ["lib/**/*.py"]\nmax = 20\n')
    q.git("-c", "protocol.file.allow=always", "submodule", "add", "-q", p.root.as_uri(), "lib")
    q.commit("a submodule")
    q.write("lib/src/more.py", "m\n" * 30)
    rc, out = q.gm("size")
    check("a submodule's files are counted, against the most too", rc == 1 and "40 lines" in out and "over the most" in out, out)
    out = q.gm("size", "--with", "side")[1]
    check("... and size --with says that it leaves them out", "nor are the files of its submodules: lib" in out, out)


def the_goal(base):
    p = Project(base, "goal")
    p.commit("base")
    # the command starts a child that holds its output open: only the end of the whole tree ends the wait
    p.write("slow.py", "import subprocess, sys\nsubprocess.run([sys.executable, '-c', 'import time; time.sleep(240)'])\n")
    p.write(".foundry/gm.toml", f"[goal]\ncommand = '\"{PY}\" slow.py'\ntimeout_s = 2\n")
    try:
        rc, out = p.run(PY, TOOLS / "gm.py", "pulse", limit=120)
    except subprocess.TimeoutExpired:
        rc, out = None, "the pulse still waited after 120 s"
    check("the goal command's limit is a key, and holds for what the command starts",
          rc is not None and "stopped after 2 s ([goal] timeout_s" in out, out)
    p.write(".foundry/gm.toml", "[goal]\ncommand = 'echo x'\ntimeout_s = \"soon\"\n")
    rc, out = p.gm("pulse")
    check("a limit that is no number is named, and the rest of the pulse is printed", "timeout_s in .foundry/gm.toml is a number of seconds" in out
          and "FLOW" in out, out)


def the_words():
    text = (REPO / "skills" / "foundry-gm" / "SKILL.md").read_text(encoding="utf-8")
    check("the G.M.'s skill says when a direct message is fine", "When a direct message is fine" in text)
    for f in ("skills/foundry-gm/SKILL.md", "skills/foundry-manager/SKILL.md", "skills/foundry-founder/SKILL.md", "docs/concepts.md"):
        rows = [x for x in (REPO / f).read_text(encoding="utf-8").splitlines() if x.startswith("|") and "GM-" in x]
        check(f"the levels table of {f} has the general manager", rows)


def main():
    with tempfile.TemporaryDirectory(prefix="foundry-gm-", ignore_cleanup_errors=True) as td:
        base = Path(td).resolve()
        for part in (the_desk, one_entry, the_size, the_goal):
            part(base)
    the_words()
    print(f"gm: {OK} ok, {len(FAILS)} failed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
