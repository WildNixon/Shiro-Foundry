#!/usr/bin/env python3
"""The sweep and the starter gym together: `python tests/sweep_gym_test.py`.

sweep.py's own tests run a fake counted command, and the gym's tests run its runner by hand. This file runs the two
as a project would on its first sweep: `gym_init.py init`, a second lane, both preregs registered and pinned,
everything committed, then `sweep.py run` with measure.counted set to the starter runner.

What that needs, and what each case would fail on without it:
  - the runner writes no __pycache__ (the scratch project ignores only out/, and this test does not set
    PYTHONDONTWRITEBYTECODE): otherwise the first lane's own bytecode is an untracked file in the tree it counts;
  - under a sweep the runner leaves the earlier lanes' uncommitted records out of its clean checks: otherwise the
    second lane always refuses;
  - a lane whose command was not found, or was killed, gave no verdict;
  - by hand, a counted run still refuses until the records before it are committed.

Every command is its own process with FOUNDRY_ROOT and FOUNDRY_MAIN on the scratch project. Nothing is written
outside the temp folder.
"""
import hashlib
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


def check(name, cond, got=None):
    global OK
    if cond:
        OK += 1
    else:
        FAILS.append(name)
        print(f"FAIL {name}" + (f": {str(got)[-1500:]}" if got is not None else ""))


class Project:
    def __init__(self, base):
        self.root = base / "proj"
        self.root.mkdir()
        self.office = base / "office"  # outside the project, so the tree stays clean
        env = {k: v for k, v in os.environ.items()
               if not k.startswith(("FOUNDRY_", "GIT_", "GYM_")) and k != "PYTHONDONTWRITEBYTECODE"}
        env.update(FOUNDRY_ROOT=str(self.root), FOUNDRY_MAIN=str(self.root), FOUNDRY_PATHS_OFFICE=str(self.office),
                   GIT_AUTHOR_NAME="sweep-gym", GIT_AUTHOR_EMAIL="sweep-gym@example.invalid",
                   GIT_COMMITTER_NAME="sweep-gym", GIT_COMMITTER_EMAIL="sweep-gym@example.invalid",
                   GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
        scratch = base / "tmp"
        scratch.mkdir()
        env.update(TMP=str(scratch), TEMP=str(scratch), TMPDIR=str(scratch))
        self.env = env
        (self.root / ".gitignore").write_text("out/\n", encoding="utf-8", newline="\n")
        self.git("init", "-q", "-b", "main")

    def run(self, *args, **more):
        try:
            r = subprocess.run([str(a) for a in args], cwd=str(self.root), env=dict(self.env, **more),
                               capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600)
        except OSError as e:
            return 127, str(e)
        return r.returncode, (r.stdout or "") + (r.stderr or "")

    def git(self, *args):
        return self.run("git", "-c", "commit.gpgsign=false", "-c", "core.autocrlf=false", *args)

    def commit(self, message):
        self.git("add", "-A")
        return self.git("commit", "-q", "-m", message)[0] == 0

    def tool(self, name, *args, **more):
        return self.run(PY, TOOLS / name, *args, **more)

    def profile(self, counted):
        d = self.root / ".foundry"
        d.mkdir(exist_ok=True)
        (d / "foundry.toml").write_text(f"project = \"scratch\"\n[measure]\ncounted = '{counted}'\n",
                                        encoding="utf-8", newline="\n")

    def status(self):
        return self.git("status", "--porcelain", "--untracked-files=all")[1].strip()

    def points(self, lane):
        try:
            return json.loads((self.root / "gym" / "series" / f"{lane}.json").read_text(encoding="utf-8"))["points"]
        except (OSError, ValueError, KeyError):
            return None


def register(p, lane):
    gym = p.root / "gym"
    contract = gym / "contracts" / f"{lane}-artifacts.md"
    contract.write_text(contract.read_text(encoding="utf-8").replace(" (DRAFT: a template, not yet a contract)", ""),
                        encoding="utf-8", newline="\n")
    f = gym / "prereg" / f"{lane}.json"
    pre = json.loads(f.read_text(encoding="utf-8"))
    pre.update(status="registered", prereg_id=f"{lane}-v1", written_at="2030-01-10T09:00:00+00:00", written_by="EMP-02",
               written_before=f"gym/series/{lane}.json held no point", question="Are the answers the medians?")
    pre["contract"].update(path=f"gym/contracts/{lane}-artifacts.md", sha256=hashlib.sha256(contract.read_bytes()).hexdigest())
    f.write_text(json.dumps(pre, indent=1) + "\n", encoding="utf-8", newline="\n")


def main():
    with tempfile.TemporaryDirectory(prefix="foundry-sweep-gym-") as td:
        base = Path(td).resolve()
        p = Project(base)
        gym = p.root / "gym"
        code, out = p.tool("gym_init.py", "init")
        check("gym_init init", code == 0, out)
        code, out = p.tool("gym_init.py", "lane", "add", "G2", "--title", "a second lane")
        check("gym_init lane add G2", code == 0, out)
        check("init writes the gym's own .gitignore for bytecode", (gym / ".gitignore").is_file() and "__pycache__/" in (gym / ".gitignore").read_text(encoding="utf-8"))
        # this project ignores only out/: the runner itself must leave no bytecode in the tree it counts
        (gym / ".gitignore").unlink(missing_ok=True)
        for lane in ("G1", "G2"):
            register(p, lane)
        runner = str(PY).replace("\\", "/")
        p.profile(f'"{runner}" gym/run.py counted <lane>')
        code, out = p.tool("gym_init.py", "check")
        check("gym_init check passes on the two registered lanes",
              code == 0, out)
        check("the project is committed", p.commit("a gym with two registered lanes") and p.status() == "", p.status())

        # the first sweep of a new project: both lanes run and give a verdict
        code, out = p.tool("sweep.py", "run", "--id", "MGR-1", "--out", "out/sweeps/s1")
        logs = {lane: (p.root / "out" / "sweeps" / "s1" / f"{lane}.log") for lane in ("G1", "G2")}
        text = {lane: (f.read_text(encoding="utf-8", errors="replace") if f.is_file() else "(no log)") for lane, f in logs.items()}
        check("a sweep of the starter gym's two lanes runs both and each gives a verdict (exit 0)",
              code == 0 and "2 of 2 lane(s) run: 2 gave a verdict" in out, (code, out, text))
        check("no lane refused over the tree: not its own bytecode, not the lane before it's records",
              all("not clean" not in t and "refused" not in t for t in text.values()), text)
        pts = {lane: p.points(lane) for lane in ("G1", "G2")}
        check("each lane published one point, the stand-in's VOID, with nothing about the tree in its reason",
              all(v and len(v) == 1 and v[0].get("verdict") == "VOID" and "lane_verdict" not in v[0] for v in pts.values()), pts)
        caches = [str(f.relative_to(p.root)) for f in p.root.rglob("__pycache__") if "out" not in f.relative_to(p.root).parts[:1]]
        check("the runs left no __pycache__ in the tree", caches == [], caches)
        left = p.status().splitlines()
        check("after the sweep the tree holds the runs' records and nothing else",
              left and all(line.split()[-1].startswith(("gym/series/", "gym/grades/", "gym/charts/")) for line in left), left)
        man = sorted((p.root / "out" / "gym" / "G2").glob("*/manifest.json"))
        doc = json.loads(man[0].read_text(encoding="utf-8")) if man else {}
        check("the second lane's manifest says which record folders its clean checks left out",
              doc.get("records_left_out") == ["gym/series", "gym/charts", "gym/grades"] and doc.get("tree_clean_after") is True, doc)

        # by hand the rule stands: the records of the run before are committed first
        code, out = p.run(PY, gym / "run.py", "counted", "G1")
        check("by hand, a counted run on uncommitted records is still refused",
              code == 2 and "not clean" in out and p.points("G1") and len(p.points("G1")) == 1, (code, out))
        check("the records are committed", p.commit("the sweep's records") and p.status() == "", p.status())

        # a command that is not there: the shell's 127 is no verdict
        p.profile("no_such_command_xyz <lane>")
        p.commit("a counted command that is not there")
        code, out = p.tool("sweep.py", "run", "--id", "MGR-1", "--out", "out/sweeps/s2")
        rows = (p.root / "out" / "sweeps" / "s2" / "runs.tsv").read_text(encoding="utf-8") if (p.root / "out" / "sweeps" / "s2" / "runs.tsv").is_file() else ""
        check("a lane whose command was not found gave no verdict, and the sweep exits 1",
              code == 1 and "0 gave a verdict" in out and "2 gave no verdict" in out and "no verdict (exit 127: the command was not found)" in rows,
              (code, out, rows))
        code, out = p.tool("sweep.py", "status", "--out", "out/sweeps/s2")
        check("status lists those lanes as run with no verdict", "run, with no verdict (2" in out, out)

        if os.name != "nt":  # a kill by signal as the shell reports it
            p.profile("kill -9 $$ # <lane>")
            p.commit("a counted command that is killed")
            code, out = p.tool("sweep.py", "run", "--id", "MGR-1", "--out", "out/sweeps/s3", "--lanes", "G1")
            check("a lane whose command was killed gave no verdict",
                  code == 1 and "0 gave a verdict" in out and "1 gave no verdict" in out and "signal 9" in out + (p.root / "out" / "sweeps" / "s3" / "runs.tsv").read_text(encoding="utf-8"),
                  (code, out))

        # an exit code the profile lists as a verdict's is one (1, the runner's "any other word"), 126 and up never
        fake = p.root / "fake.py"
        fake.write_text("import sys\nsys.exit(int(sys.argv[1]))\n", encoding="utf-8", newline="\n")
        p.profile(f'"{runner}" fake.py 130 <lane>')
        p.commit("a counted command that exits 130")
        code, out = p.tool("sweep.py", "run", "--id", "MGR-1", "--out", "out/sweeps/s4", "--lanes", "G1")
        check("an exit of 126 or more is never a verdict, whatever the command", code == 1 and "1 gave no verdict" in out, (code, out))

    print(f"sweep gym test: {OK} ok, {len(FAILS)} failed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
