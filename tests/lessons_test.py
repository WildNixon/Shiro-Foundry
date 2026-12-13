#!/usr/bin/env python3
"""What a project that ran these tools for a week sent back: `python tests/lessons_test.py`.

Each case is a thing a crew did by a workaround, or got wrong for want of a command, until the tool learned it
(docs/LESSONS.md has the list):

  - a failure that is filed can be closed, planned and reopened (`board.py fail set`), with why;
  - a placeholder is not filed as a failure;
  - `--help` on a command prints its usage and runs nothing;
  - a badge that clocked out done does not clock in again, and one hired by mistake is clocked out `cancelled`;
  - a hire that cannot write a report file hands its report in as text; `--file` twice is refused, not half kept;
  - an estimate may be a date and time, and one that cannot be real is refused before it reaches the time clock.

Every command is its own process on a scratch project in a temp folder. Nothing is written outside it.
"""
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


def check(name, cond, got=None):
    global OK
    if cond:
        OK += 1
    else:
        FAILS.append(name)
        print(f"FAIL {name}" + (f": {str(got)[-1200:]}" if got is not None else ""))


def main():
    with tempfile.TemporaryDirectory(prefix="foundry-lessons-") as td:
        base = Path(td).resolve()
        root, office_dir = base / "proj", base / "office"
        root.mkdir()
        env = {k: v for k, v in os.environ.items() if not k.startswith(("FOUNDRY_", "GIT_"))}
        env.update(FOUNDRY_ROOT=str(root), FOUNDRY_MAIN=str(root), FOUNDRY_PATHS_OFFICE=str(office_dir),
                   PYTHONDONTWRITEBYTECODE="1", GIT_AUTHOR_NAME="lessons", GIT_AUTHOR_EMAIL="lessons@example.invalid",
                   GIT_COMMITTER_NAME="lessons", GIT_COMMITTER_EMAIL="lessons@example.invalid",
                   GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")

        def run(*args, cwd=None):
            r = subprocess.run([str(a) for a in args], cwd=str(cwd or root), env=env, capture_output=True, text=True,
                               encoding="utf-8", errors="replace", timeout=300)
            return r.returncode, (r.stdout or "") + (r.stderr or "")

        def board(*args):
            return run(PY, TOOLS / "board.py", *args)

        def office(*args, cwd=None):
            return run(PY, TOOLS / "office.py", *args, cwd=cwd)

        def git(*args, cwd=None):
            return run("git", "-c", "commit.gpgsign=false", *args, cwd=cwd)

        def state():
            return json.loads((root / "docs" / "progress" / "state.json").read_text(encoding="utf-8"))

        (root / ".gitignore").write_text("out/\n", encoding="utf-8", newline="\n")
        (root / "src").mkdir()
        (root / "src" / "a.txt").write_text("a\n", encoding="utf-8", newline="\n")
        git("init", "-q", "-b", "main")
        git("add", "-A")
        git("commit", "-q", "-m", "base")
        code, out = board("init")
        check("board.py init", code == 0, out)
        git("add", "-A")
        git("commit", "-q", "-m", "state")

        # --- the board ---
        before = state()
        code, out = board("fail", "--help")
        check("`fail --help` prints the usage of both forms, exits 0 and writes nothing",
              code == 0 and "fail set F<nnn>" in out and state() == before, (code, out))
        for cmd in ("decide", "usage", "log", "blocker", "note", "milestone", "queue", "brief", "check", "build"):
            code, out = board(cmd, "--help")
            check(f"`{cmd} --help` is help, not a run or a refusal", code == 0 and ("usage" in out.lower() or "board.py" in out)
                  and state() == before, (cmd, code, out[:200]))
        code, out = board("fail", "--what", "x")
        check("a placeholder is not filed as a failure", code == 3 and "too short" in out and not state().get("failures"), (code, out))
        code, out = board("fail", "--what", "the importer drops the last row of every file")
        check("a failure is filed", code == 0 and "F001 filed (open)" in out, out)
        code, out = board("fail", "set", "F001", "--status", "fixed")
        check("closing a failure with no word of why is refused", code == 3 and "--note" in out and state()["failures"][0]["status"] == "open", (code, out))
        code, out = board("fail", "set", "F001", "--plan", "read the row count before the loop", "--owner", "EMP-01", "--status", "planned")
        f = state()["failures"][0]
        check("a filed failure is planned by a command", code == 0 and f["status"] == "planned" and f["owner"] == "EMP-01" and "plan" in f, (code, out, f))
        code, out = board("fail", "set", "F001", "--status", "fixed", "--commit", "abc1234", "--note", "the count is read first")
        f = state()["failures"][0]
        check("... and closed by one, with the fix's commit, a dated note and the day it closed",
              code == 0 and "F001 is fixed (was planned)" in out and f["status"] == "fixed" and f["commit"] == "abc1234"
              and "the count is read first" in f.get("note", "") and f.get("closed"), (code, out, f))
        code, out = board("fail", "set", "F001", "--status", "open", "--note", "it came back on empty files")
        f = state()["failures"][0]
        check("... and reopened, which takes its closing day away", code == 0 and f["status"] == "open" and "closed" not in f
              and "it came back" in f["note"] and "the count is read first" in f["note"], (code, out, f))
        code, out = board("fail", "set", "F099", "--status", "dropped", "--note", "x")
        check("an id that names no failure is refused", code == 2 and "not a filed failure" in out, (code, out))
        code, out = board("fail", "set", "F001", "--status", "done", "--note", "x")
        check("a status that is none of the four is refused", code == 2 and "--status is one of" in out, (code, out))
        code, out = board("fail", "--what", "a second one that is long enough", "--note", "x")
        check("the filing form takes no --note", code == 2 and len(state()["failures"]) == 1, (code, out))

        # --- the office: a roster with one builder, made by hand ---
        sys.path.insert(0, str(TOOLS))
        os.environ.update({k: env[k] for k in ("FOUNDRY_ROOT", "FOUNDRY_MAIN", "FOUNDRY_PATHS_OFFICE")})
        import office as officemod
        office_dir.mkdir(exist_ok=True)
        key = officemod.load_key(office_dir)
        now = time.time()

        def badge(bid, role, files="src/"):
            line = officemod.make_line(key, {"ID": bid, "NAME": "TEST", "ROLE": role, "KIND": "SESSION", "SHIFT": "T1",
                                             "SLOT": "DAY", "ISSUED": str(int(now))})
            return {"id": bid, "line": line, "name": "TEST", "role": role, "kind": "SESSION", "shift": "T1", "slot": "DAY",
                    "issued": now, "session": None, "revoked": None, "files": files, "job": "a job", "eta_s": 3600}

        emp, emp2 = badge("EMP-01", "BUILDER"), badge("EMP-02", "BUILDER")
        officemod.write_roster(office_dir, {"v": 1, "manager": None, "badges": {b["id"]: b for b in (emp, emp2)}})
        code, out = office("clock-in", "--badge", emp["line"])
        check("a badge clocks in", code == 0, out)
        code, out = office("progress", "--badge", emp["line"], "--pct", "10", "--eta", "1795572961000")
        check("an estimate that cannot be real is refused before it is written", code != 0 and "more than" in out and "Traceback" not in out, (code, out))
        code, out = office("progress", "--badge", emp["line"], "--pct", "10", "--eta", "25:99")
        check("a clock time that is no time is refused, not a traceback", code != 0 and "Traceback" not in out, (code, out))
        when = time.strftime("%Y-%m-%dT%H:%M", time.localtime(now + 2 * 86400))
        code, out = office("progress", "--badge", emp["line"], "--pct", "10", "--eta", when)
        check("an estimate may be a date and time (a job held until then)", code == 0, (code, out))
        code, out = office("roster")
        check("the roster still prints", code == 0 and "EMP-01" in out and "Traceback" not in out, (code, out))

        # the hand-in: a branch with one commit inside the badge
        git("add", "-A")
        git("commit", "-q", "-m", "the manager's state edits")
        git("switch", "-q", "-c", "claude/job")
        (root / "src" / "b.txt").write_text("b\n", encoding="utf-8", newline="\n")
        git("add", "-A")
        git("commit", "-q", "-m", "the job")
        code, out = office("handin", "--badge", emp["line"], "--file", "r1.md", "--file", "r2.md")
        check("--file given twice is refused, not half kept", code != 0 and "one report" in out, (code, out))
        code, out = office("handin", "--badge", emp["line"], "--text", "   ")
        check("an empty --text is refused", code != 0 and "empty" in out, (code, out))
        code, out = office("handin", "--badge", emp["line"], "--text", "Done: b.txt added.\nTested: the unit tests pass.")
        filed = (office_dir / "handins" / "EMP-01.md")
        body = filed.read_text(encoding="utf-8") if filed.is_file() else ""
        check("a report given as text is checked like any hand-in and kept in the hand-in file",
              code == 0 and "READY" in out and "Done: b.txt added." in body and "## The employee's report" in body, (code, out, body[-300:]))
        (root / "docs" / "outside.md").write_text("x\n", encoding="utf-8", newline="\n")
        git("add", "-A")
        git("commit", "-q", "-m", "a file outside the badge")
        code, out = office("handin", "--badge", emp["line"], "--text", "Done.")
        check("... and held to the same walls: a file outside the badge is still NOT READY", code == 1 and "outside the files your badge owns" in out, (code, out))
        git("switch", "-q", "main")

        # a closed badge stays closed
        code, out = office("clock-out", "--badge", emp["line"], "--result", "done", "--note", "handed in")
        check("the badge clocks out done", code == 0, out)
        code, out = office("clock-in", "--badge", emp["line"])
        check("a badge that clocked out done does not clock in again, and is told a follow-up is a new hire",
              code != 0 and "closed" in out and "new hire" in out, (code, out))
        code, out = office("clock-in", "--badge", emp2["line"])
        code, out = office("clock-out", "--badge", emp2["line"], "--result", "cancelled", "--note", "hired for a session that held a badge")
        check("a badge hired by mistake is clocked out `cancelled`", code == 0, (code, out))
        code, out = office("clock-in", "--badge", emp2["line"])
        check("... and is closed too", code != 0 and "closed" in out, (code, out))

    print(f"lessons test: {OK} ok, {len(FAILS)} failed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
