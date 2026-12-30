#!/usr/bin/env python3
"""Who graded and who built, in a counted run's record: `python tests/independence_test.py`.

A scratch project with the tools installed under scripts/foundry, the starter gym, and a real crew office: a manager
appointed, a builder, a fixer, a temp and a grader hired and assigned by office.py itself. No FOUNDRY_ variable is
set, so the runner finds the office the way a project's does, through .foundry/foundry.toml.

  - `counted --grader --builder` says met only for two genuine badges of the right roles with two different sessions;
    each rule that fails is named; a line the office refuses is a refusal and nothing runs;
  - with no line, one line, or no office the run goes on and the record says it was not checked;
  - `regrade` writes a new record and leaves the old grade, the series and the run folder as they were; it refuses
    another prereg, another run's folder, an unknown run and a dirty tree;
  - `office.py hire` warns when a grader's lane has no checkpoint that names a current builder.
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
PY = sys.executable
FAILS, OK = [], 0


def check(name, cond, got=None):
    global OK
    if cond:
        OK += 1
    else:
        FAILS.append(name)
        print(f"FAIL {name}" + (f": {str(got)[-1500:]}" if got is not None else ""))


def main():
    with tempfile.TemporaryDirectory(prefix="foundry-independence-") as td:
        base = Path(td).resolve()
        root, scratch = base / "proj", base / "tmp"
        root.mkdir()
        scratch.mkdir()
        env = {k: v for k, v in os.environ.items() if not k.startswith(("FOUNDRY_", "GIT_", "GYM_", "CLAUDE_"))}
        env.pop("PYTHONDONTWRITEBYTECODE", None)  # the runner itself must leave no __pycache__ beside the tools
        env.update(GIT_AUTHOR_NAME="ind", GIT_AUTHOR_EMAIL="ind@example.invalid", GIT_COMMITTER_NAME="ind",
                   GIT_COMMITTER_EMAIL="ind@example.invalid", GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1",
                   TMP=str(scratch), TEMP=str(scratch), TMPDIR=str(scratch))

        def run(*args, cwd=None, **more):
            r = subprocess.run([str(a) for a in args], cwd=str(cwd or root), env=dict(env, **more), capture_output=True,
                               text=True, encoding="utf-8", errors="replace", timeout=300)
            return r.returncode, (r.stdout or "") + (r.stderr or "")

        def git(*args):
            return run("git", "-c", "commit.gpgsign=false", "-c", "core.autocrlf=false", *args)

        def commit(message):
            git("add", "-A")
            return git("commit", "-q", "-m", message)[0] == 0

        def tool(name, *args):
            return run(PY, root / "scripts" / "foundry" / name, *args, PYTHONDONTWRITEBYTECODE="1")

        def gym(*args, **more):
            return run(PY, root / "gym" / "run.py", *args, **more)

        def series():
            return json.loads((root / "gym" / "series" / "G1.json").read_text(encoding="utf-8"))

        def grades():
            return sorted(f.name for f in (root / "gym" / "grades").glob("*.md")) if (root / "gym" / "grades").is_dir() else []

        shutil.copytree(REPO / "tools", root / "scripts" / "foundry", ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copytree(REPO / "profile", root / "scripts" / "foundry" / "templates")
        (root / ".gitignore").write_text("out/\n", encoding="utf-8", newline="\n")
        (root / ".foundry").mkdir()
        (root / ".foundry" / "foundry.toml").write_text('project = "ind"\n\n[paths]\noffice = "out/crew"\n', encoding="utf-8", newline="\n")
        # a module of the project's own with a library's name: the office is not asked through it
        (root / "json.py").write_text("raise SystemExit('the wrong json')\n", encoding="utf-8", newline="\n")
        git("init", "-q", "-b", "main")
        code, out = tool("gym_init.py", "init", "--lane", "G1")
        check("the gym is made", code == 0, out)
        contract, pfile = root / "gym" / "contracts" / "G1-artifacts.md", root / "gym" / "prereg" / "G1.json"
        contract.write_text("# G1\n\nThe contract.\n", encoding="utf-8", newline="\n")
        pre = json.loads(pfile.read_text(encoding="utf-8"))
        pre.update(status="registered", prereg_id="G1-v1", written_at="2030-01-10T09:00:00+00:00", written_by="EMP-02",
                   written_before="gym/series/G1.json held no point")
        pre["contract"] = {"path": "gym/contracts/G1-artifacts.md", "sha256": hashlib.sha256(contract.read_bytes()).hexdigest()}
        pfile.write_text(json.dumps(pre, indent=1) + "\n", encoding="utf-8", newline="\n")
        code, out = tool("board.py", "init")
        check("the state is made", code == 0, out)
        check("the project is committed", commit("base"))

        # --- no office yet: a gym alone still runs ---
        code, out = gym("counted", "G1")
        pt = series()["points"][-1]
        check("with no line the run goes on and the record says it was not checked",
              code == 1 and pt["verdict"] == "VOID" and pt["independence"] == {"status": "not checked",
              "why": "no badge line was given (--grader, --builder)"} and "independence: not checked" in out, (code, out, pt))
        text = (root / "gym" / "grades" / f"G1-{pt['run_id']}.md").read_text(encoding="utf-8")
        check("... and so does the last line of the grade file", text.strip().splitlines()[-1].startswith("**independence: not checked.**"), text)
        commit("records")
        code, out = gym("counted", "G1", "--grader", "FB1 ID:X", "--builder", "FB1 ID:Y")
        pt = series()["points"][-1]
        check("with lines and no office the run goes on, not checked, and makes no key or roster", code == 1
              and pt["independence"]["status"] == "not checked" and "no roster" in pt["independence"]["why"]
              and not any((root / "out" / "crew" / n).exists() for n in ("badge_key.json", "roster.json")), (code, out, pt))
        commit("records")

        # --- a real crew ---
        def line_of(out):
            m = re.search(r"^badge: (.+)$", out, re.M)
            return m[1].strip() if m else ""

        def hire(name, title, kind="session", lane="G1"):
            code, out = tool("office.py", "hire", "--by", mgr, "--name", name, "--title", title, "--kind", kind, "--job", "a job",
                             "--eta", "60m", *(["--lane", lane] if lane else []))
            check(f"{name} is hired", code == 0 and line_of(out), out)
            return line_of(out), (re.search(r"hired (\w+-\d+)", out) or [None, "none"])[1], out

        code, out = tool("office.py", "appoint", "--name", "mgr", "--session", "local_m")
        mgr = line_of(out) or next((x.strip() for x in out.splitlines() if x.strip().startswith("FB1 ")), "")
        check("a manager is appointed", code == 0 and mgr, out)
        code, out = tool("office.py", "clock-in", "--badge", mgr)
        check("... and clocks in", code == 0, out)
        gline, gid, out = hire("grd", "grader")
        check("a grader's hire warns while the lane has no checkpoint", "! no builder: lane G1 has no checkpoint" in out, out)
        bline, bid, out = hire("bld", "builder")
        check("a builder's hire has no such warning", "no builder" not in out, out)
        fline, fid, _ = hire("fix", "fixer")
        tline, tid, _ = hire("tmp", "builder", kind="temp")
        state = root / "docs" / "progress" / "state.json"
        doc = json.loads(state.read_text(encoding="utf-8"))

        sys.path.insert(0, str(REPO / "tools"))
        import office
        roster = json.loads((root / "out" / "crew" / "roster.json").read_text(encoding="utf-8"))

        def warns(builder, lane="G1", badges=roster):
            return office.lane_builder_warning(dict(doc, checkpoints=[{"lane": lane, "builder": builder}]), badges, "G1") or ""

        check("the warning: a checkpoint that names a builder's badge on the roster has none", warns(bid) == "", warns(bid))
        check("... one with no builder, a badge nobody holds, a grader's badge or another lane's has one",
              "names no builder" in warns("") and "EMP-77" in warns("EMP-77") and "no current builder" in warns(gid)
              and "has no checkpoint" in warns(bid, lane="G2"), (warns(""), warns("EMP-77"), warns(gid), warns(bid, lane="G2")))
        gone = json.loads(json.dumps(roster))
        gone["badges"][bid]["revoked"] = 1
        check("... and so has a revoked builder", "no current builder" in warns(bid, badges=gone))
        check("... and a state whose checkpoints are no list does not break the hire",
              "has no checkpoint" in (office.lane_builder_warning({"checkpoints": "x"}, roster, "G1") or ""))

        # --- each rule ---
        commit("the state")

        def counted(*args, **more):
            """(exit code, output, the block of the new point or None); the records are committed after it."""
            before = len(series()["points"])
            code, out = gym("counted", "G1", *args, **more)
            pts = series()["points"]
            commit("records")
            return code, out, (pts[-1].get("independence") if len(pts) > before else None), (pts[-1] if len(pts) > before else {})

        both = ("--grader", gline, "--builder", bline)
        code, out, b, _ = counted(*both)
        check("two badges with no session on the roster: not met, and both are named",
              b and b["status"] == "not met" and gid in b["why"] and bid in b["why"] and "no session" in b["why"], (out, b))
        for who, sess in ((gid, "local_g"), (bid, "local_b"), (fid, "local_f")):
            code, out = tool("office.py", "assign", who, "--session", sess)
            check(f"{who} is assigned", code == 0, out)
        code, out, b, pt = counted(*both)
        check("a grader and a builder with two sessions: met", code == 1 and b and b["status"] == "met" and b["grader"]["id"] == gid
              and b["builder"]["id"] == bid and b["grader"]["lane"] == "G1" and "independence: met" in out, (code, out, b))
        met = pt
        text = (root / "gym" / "grades" / f"G1-{met['run_id']}.md").read_text(encoding="utf-8")
        folder = root / met["run_dir"]
        kept = json.loads((folder / "grade.json").read_text(encoding="utf-8"))
        check("the grade file and the run's grade.json say it too", f"**independence: met.** grader {gid}" in text
              and kept["independence"] == b, (text, kept.get("independence")))
        check("no record holds a badge line or a session", not any(x in text + json.dumps(series()) for x in ("SIG:", "local_g", "local_b")), text)
        code, out = git("status", "--porcelain", "--ignored")
        check("asking the office leaves no bytecode in the tree", "__pycache__" not in out, out)
        _, out, b, _ = counted("--grader", gline, "--builder", fline)
        check("a fixer's badge counts as a builder's", b and b["status"] == "met", (out, b))
        _, out, b, _ = counted("--grader", gline, "--builder", tline)
        check("a temp's session is its host's: met against the manager's session", b and b["status"] == "met", (out, b))
        _, out, b, _ = counted("--grader", bline, "--builder", gline)
        check("the two lines the wrong way round: not met", b and b["status"] == "not met" and "not a grader's" in b["why"], (out, b))
        _, out, b, _ = counted("--grader", gline, "--builder", gline)
        check("one badge twice: not met", b and b["status"] == "not met" and "not a builder's" in b["why"], (out, b))
        _, out, b, _ = counted(f"--grader={gline}")
        check("one line alone: not checked, and it says which is missing",
              b and b["status"] == "not checked" and "--builder" in b["why"] and b["grader"]["id"] == gid, (out, b))
        rfile = root / "out" / "crew" / "roster.json"
        whole = rfile.read_text(encoding="utf-8")

        def with_roster(change, *args):
            r = json.loads(whole)
            change(r["badges"])
            rfile.write_text(json.dumps(r), encoding="utf-8", newline="\n")
            try:
                return counted(*args)
            finally:
                rfile.write_text(whole, encoding="utf-8", newline="\n")

        for sess in ("local_g", "g", " LOCAL_G "):
            _, out, b, _ = with_roster(lambda x: x[bid].update(session=sess), *both)
            check(f"one session for both badges (typed {sess!r}): not met", b and b["status"] == "not met" and "one session" in b["why"], (out, b))
        _, out, b, _ = with_roster(lambda x: x[tid].update(host_session="local_g"), "--grader", gline, "--builder", tline)
        check("a temp hired from the grader's session: not met", b and b["status"] == "not met" and "one session" in b["why"], (out, b))

        # --- refusals: nothing runs, nothing is written ---
        runs = sorted((root / "out" / "gym" / "G1").iterdir())
        for name, args, word in (("a changed line", ("--grader", gline.replace("GRADER", "MANAGER"), "--builder", bline), "signature"),
                                 ("no badge line at all", ("--grader", "me", "--builder", bline), "not a"),
                                 ("an empty line", ("--grader", "", "--builder", bline), "no value"),
                                 ("an option with nothing after it", ("--builder", bline, "--grader"), "no value"),
                                 ("an option given twice", ("--grader", gline, "--grader", gline), "twice"),
                                 ("an unknown option", ("--judge", gline), "unknown option")):
            code, out, b, _ = counted(*args)
            check(f"{name} is refused (exit 2), with no run", code == 2 and "refused" in out and word in out and b is None
                  and sorted((root / "out" / "gym" / "G1").iterdir()) == runs, (code, out))
        code, out, b, _ = with_roster(lambda x: x[bid].update(revoked=1, revoked_why="lost"), *both)
        check("a revoked badge's line is refused", code == 2 and "revoked" in out and b is None, (code, out))
        code, out, b, _ = counted(*both, FOUNDRY_PROFILE=str(base / "none.toml"))
        check("a profile that cannot be read is a refusal, not `not checked`", code == 2 and "refused" in out and b is None, (code, out))
        keyf = root / "out" / "crew" / "badge_key.json"
        keyf.rename(base / "key.kept")
        code, out, b, _ = counted(*both)
        made = keyf.exists()
        keyf.unlink(missing_ok=True)
        (base / "key.kept").rename(keyf)
        check("an office whose badge key is gone: a refusal that says so, and no new key is made",
              code == 2 and "badge_key.json" in out and b is None and not made, (code, out, made))
        code, out, b, _ = counted(*both, PYTHONDONTWRITEBYTECODE="")
        check("PYTHONDONTWRITEBYTECODE set to nothing: still no bytecode of the office's in the tree the run samples",
              b and b["status"] == "met" and "__pycache__" not in out, (code, out))
        # a gym with no tools where the default says: a profile that names them wrongly is not "no office"
        bare = base / "bare"
        (bare / ".foundry").mkdir(parents=True)
        shutil.copytree(REPO / "profile" / "gym", bare / "gym", ignore=shutil.ignore_patterns("__pycache__"))
        ask = "import sys; sys.path.insert(0, 'gym'); import run; print(run.independence('.', 'x', 'y')['status'])"
        for name, text, more, want in (("no key for them", "", {}, "not checked"), ("a number", "[paths]\ntools = 7\n", {}, "Refused"),
                                       ("a text for the table", 'paths = "x"\n', {}, "Refused"),
                                       ("a FOUNDRY_PROFILE that names no file", "", {"FOUNDRY_PROFILE": "none.toml"}, "Refused")):
            (bare / ".foundry" / "foundry.toml").write_text(text, encoding="utf-8")
            code, out = run(PY, "-c", ask, cwd=bare, **more)
            check(f"no tools at the default place, the profile gives {name}: {want}", want in out, out)

        # --- regrade ---
        rid, gfile = met["run_id"], root / "gym" / "grades" / f"G1-{met['run_id']}.md"

        def held():
            return (gfile.read_bytes(), (root / "gym" / "series" / "G1.json").read_bytes(),
                    {f.relative_to(folder).as_posix(): f.read_bytes() for f in folder.rglob("*") if f.is_file()})

        was, names = held(), grades()
        code, out = gym("regrade", "G1", rid, "--run-dir", folder, *both)
        new = [n for n in grades() if n not in names]
        text = (root / "gym" / "grades" / new[0]).read_text(encoding="utf-8") if len(new) == 1 else ""
        check("a regrade writes one new record beside the old", code == 1 and len(new) == 1 and new[0].startswith(f"G1-{rid}-regrade-")
              and "Verdict now: VOID" in text and "published with the run: VOID" in text and f"**independence: met.** grader {gid}" in text, (code, out, new, text))
        check("... and leaves the old grade, the series and the run folder as they were", held() == was)
        code, out = gym("regrade", "G1", rid, "--run-dir", folder)
        check("a second regrade, with the first one's record not committed, is another file",
              code == 1 and len(grades()) == len(names) + 2 and "not checked" in out and held() == was, (code, out))
        commit("regrades")
        code, out = tool("gym_init.py", "check")
        check("gym_init.py check finds no problem in a gym with these records", code == 0 and "0 problem(s)" in out, out)
        other = root / series()["points"][-1]["run_dir"]
        for name, args, word in (("another run's folder", (rid, "--run-dir", other), "not the folder"),
                                 ("a folder with no manifest", (rid, "--run-dir", root / "gym"), "manifest"),
                                 ("a run the series does not hold", ("20300101-000000-abcd", "--run-dir", folder), "no point"),
                                 ("a run id that is none", ("../x", "--run-dir", folder), "no run id"),
                                 ("no --run-dir", (rid,), "--run-dir")):
            code, out = gym("regrade", "G1", *args)
            check(f"a regrade with {name} is refused", code == 2 and "refused" in out and word in out
                  and len(grades()) == len(names) + 2, (code, out))
        lane = root / "gym" / "lanes" / "g1_example.py"
        ltext = lane.read_text(encoding="utf-8")
        lane.write_text(ltext.replace('if __name__ == "__main__":', "_first = grade\n\n\ndef grade(run_dir):\n"
                        "    return dict(_first(run_dir), verdict='FAIL', why='read again')\n\n\nif __name__ == \"__main__\":"),
                        encoding="utf-8", newline="\n")
        code, out = gym("regrade", "G1", rid, "--run-dir", folder)
        check("a regrade by a grader that is not committed is refused", code == 2 and "not clean" in out, (code, out))
        commit("the grader changed")
        code, out = gym("regrade", "G1", rid, "--run-dir", folder)
        check("a regrade that says another word leaves the published one", code == 1 and "published verdict is VOID and stands" in out
              and "takes a new counted run" in out and held() == was, (code, out))
        pre["prereg_id"] = "G1-v2"
        pfile.write_text(json.dumps(pre, indent=1) + "\n", encoding="utf-8", newline="\n")
        commit("another prereg")
        code, out = gym("regrade", "G1", rid, "--run-dir", folder)
        check("a regrade under another prereg than the series' is refused", code == 2 and "another prereg" in out and held() == was, (code, out))

    print(f"independence test: {OK} ok, {len(FAILS)} failed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
