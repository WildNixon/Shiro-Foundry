#!/usr/bin/env python3
"""sweep.py's own cases: `python tests/sweep_selftest.py`, or `python tools/sweep.py selftest`. tests/sweep_test.py runs
the rest on the same scratch project (Scratch).
"""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True  # nothing is written outside the temp folder, a .pyc included
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import foundry_profile as fp  # noqa: E402
import rq  # noqa: E402
import sweep  # noqa: E402
from sweep import (  # noqa: E402
    ALIVE_S, CLAIM_S, HERE, WHY, _rows, lane_ran, main_branch, queue_word, read_object, same_path, stop_child
)

FAKE = r'''import json, os, subprocess, sys, time
from pathlib import Path
lane = sys.argv[1]
root = Path(__file__).resolve().parent.parent
office = Path(os.environ["FAKE_OFFICE"])
seen = root / "out" / "fake"
seen.mkdir(parents=True, exist_ok=True)


def read(p):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


facts = {"seat": os.environ.get("FOUNDRY_SEAT"), "seats": os.environ.get("FOUNDRY_SEATS"),
         "cwd": os.getcwd(), "freeze": read(office / "freeze.json"), "hold": read(office / "rq.lock" / "hold.json"),
         "lock": read(office / "sweep.lock"), "token": os.environ.get("FOUNDRY_RQ_TOKEN")}
(seen / (lane + ".json")).write_text(json.dumps(facts), encoding="utf-8")
series = root / "gym" / "series"
series.mkdir(parents=True, exist_ok=True)
with open(series / (lane + ".json"), "a", encoding="utf-8") as f:
    f.write(json.dumps({"lane": lane, "at": time.time()}) + "\n")
print("fake counted run of", lane, flush=True)
if lane in os.environ.get("FAKE_DIRTY", "").split():
    (root / "stray.txt").write_text("x", encoding="utf-8")
if lane in os.environ.get("FAKE_COMMIT", "").split():
    subprocess.run(["git", "-C", str(root), "commit", "-q", "--allow-empty", "-m", "moved under the sweep"])
if lane in os.environ.get("FAKE_COMMIT_RESET", "").split():
    subprocess.run(["git", "-C", str(root), "commit", "-q", "--allow-empty", "-m", "made and taken back under the sweep"])
    subprocess.run(["git", "-C", str(root), "reset", "-q", "--soft", "HEAD~1"])
if lane in os.environ.get("FAKE_SPOOF", "").split():
    tok = os.environ.get("FOUNDRY_RQ_TOKEN", "")
    print("rq: started [" + tok + "]\nrq: finished exit 124 [" + tok + "]\nrq: finished exit 0 [" + tok + "]", flush=True)
if lane in os.environ.get("FAKE_UNFREEZE", "").split():
    (office / "freeze.json").unlink()
if lane in os.environ.get("FAKE_REFREEZE", "").split():
    (office / "freeze.json").write_text(json.dumps(dict(facts["freeze"] or {}, at=time.time(), sweep="")), encoding="utf-8")
if lane in os.environ.get("FAKE_SLEEP", "").split():
    (seen / (lane + ".started")).write_text(str(os.getpid()), encoding="utf-8")
    time.sleep(float(os.environ.get("FAKE_SLEEP_S", "8")))
    (seen / (lane + ".slept")).write_text("x", encoding="utf-8")
if lane in os.environ.get("FAKE_EXIT1", "").split():
    sys.exit(1)
sys.exit(3 if lane in os.environ.get("FAKE_FAIL", "").split() else 0)
'''

TABLE = '''[lanes.G1]
paths = ["src/a/"]
[lanes.G2]
paths = ["src/b/"]
[lanes.G3]
paths = ["src/c/"]
'''


class Scratch:
    """A scratch git repository in a temp folder with a three-lane gym, a fake measure.counted and a profile kept
    outside the tree. Git's identity comes from the environment; nothing here runs `git config`."""

    def __init__(self, tmp, resource=False, counted=None):
        # resolved once, here: a temp folder is often reached through a link or a short name (macOS /var, a
        # Windows runner's RUNNER~1), and a child's cwd comes back under the real spelling
        self.tmp = Path(tmp).resolve()
        self.repo = self.tmp / "proj"
        self.office = self.repo / "out" / "foundry"
        self.profile = self.tmp / "foundry.toml"
        for d in ("gym", "fake", "src/a", "src/b", "src/c", "docs"):
            (self.repo / d).mkdir(parents=True)
        (self.repo / ".gitignore").write_text("/out/\n", encoding="utf-8")
        (self.repo / "gym" / "run.py").write_text('LANES = {\n    "G1": 1,\n    "G2": 2,\n    "G3": 3,\n}\n', encoding="utf-8")
        (self.repo / "gym" / "lane-inputs.toml").write_text(TABLE, encoding="utf-8")
        (self.repo / "fake" / "counted.py").write_text(FAKE, encoding="utf-8")
        for d in "abc":
            (self.repo / "src" / d / "code.txt").write_text("1\n", encoding="utf-8")
        py = str(sys.executable).replace("\\", "/")
        self.counted = f'"{py}" fake/counted.py <lane>' if counted is None else counted
        self.write_profile(resource)
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("FOUNDRY_", "FAKE_", "GIT_"))}
        self.env.update(FOUNDRY_ROOT=str(self.repo), FOUNDRY_MAIN=str(self.repo), FOUNDRY_PROFILE=str(self.profile),
                        FAKE_OFFICE=str(self.office), GIT_AUTHOR_NAME="sweep-test", GIT_COMMITTER_NAME="sweep-test",
                        GIT_AUTHOR_EMAIL="sweep-test@example.invalid", GIT_COMMITTER_EMAIL="sweep-test@example.invalid")
        self.git("init", "-q", "-b", "main")
        self.commit("start")

    def write_profile(self, resource=False, counted=None, measure="", more=""):
        """`measure` is more lines for the [measure] table, `more` for the [resource] table."""
        counted = self.counted if counted is None else counted
        text = f"project = \"scratch\"\n[measure]\ncounted = '{counted}'\nrecords = [\"gym/series\"]\n{measure}"
        if resource:
            text += '[resource]\nname = "bench"\nseats = ["a", "b"]\n' + more
        self.profile.write_text(text, encoding="utf-8")

    def git(self, *args):
        r = subprocess.run(["git", "-C", str(self.repo), *args], capture_output=True, text=True, env=self.env)
        if r.returncode != 0:
            raise RuntimeError(f"git {' '.join(args)}: {r.stdout}{r.stderr}")
        return r.stdout.strip()

    def commit(self, message):
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", message)
        return self.git("rev-parse", "HEAD")

    def sweep(self, *args, **more):
        r = subprocess.run([sys.executable, str(HERE / "sweep.py"), *args], capture_output=True, text=True,
                           env=dict(self.env, **more), timeout=300)
        return r.returncode, r.stdout + r.stderr

    def start(self, log, *args, **more):
        """A sweep started and left running, its output in the file `log`, in a process group of its own on
        Windows so stop() can reach it."""
        kw = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {}
        with open(log, "wb") as f:
            return subprocess.Popen([sys.executable, str(HERE / "sweep.py"), *args], stdout=f, stderr=subprocess.STDOUT,
                                    stdin=subprocess.DEVNULL, env=dict(self.env, **more), **kw)

    @staticmethod
    def stop(proc, sig=None):
        """Send a running sweep the stop it cleans up after: TERM (or `sig`), on Windows a BREAK to its group.
        Returns the exit code the sweep should end with, or None when the stop could not be sent."""
        import signal
        try:
            if os.name == "nt":
                proc.send_signal(signal.CTRL_BREAK_EVENT)
                return 128 + signal.SIGBREAK
            proc.send_signal(sig or signal.SIGTERM)
            return 130 if sig == signal.SIGINT else 128 + (sig or signal.SIGTERM)
        except (OSError, ValueError):
            return None

    def wait_for(self, cond, limit=60):
        end = time.time() + limit
        while time.time() < end and not cond():
            time.sleep(0.1)
        return bool(cond())

    def seen(self, lane):
        return read_object(self.repo / "out" / "fake" / f"{lane}.json")

    def rows(self, name):
        return _rows(self.repo / "out" / "sweeps" / name / "runs.tsv")

    def source(self, name):
        try:
            return (self.repo / "out" / "sweeps" / name / "source.txt").read_text(encoding="utf-8")
        except OSError:
            return ""


def selftest():
    """The sweep's rules on a scratch project with no shared resource; tests/sweep_test.py adds the queue."""
    import stat
    import tempfile
    tmp = Path(tempfile.mkdtemp(prefix="foundry-sweep-selftest-")).resolve()
    alt = tmp.parent / (tmp.name + "-alt")  # a second spelling of tmp (a link or a junction), made further down
    cases = fp.Cases("sweep")
    expect, bad, skipped = cases.expect, cases.bad, cases.skipped

    def unlink_alt():
        for rm in (os.unlink, os.rmdir):
            try:
                rm(alt)
                return
            except OSError:
                continue
    try:
        # every lane below runs through the queue's shell; one that cannot run a command line makes each fake
        # lane exit 1, and the FAIL lines that follow are that, not the sweep. Named here, first.
        sh = rq.shell()
        try:
            r = subprocess.run([sh, "-c", "exit 0"], capture_output=True, stdin=subprocess.DEVNULL, timeout=60)
            rc_sh = r.returncode
        except (OSError, subprocess.SubprocessError) as e:
            rc_sh = f"{type(e).__name__}: {e}"
        stub = "windowsapps" in os.path.normcase(sh)
        expect(f"the queue's shell runs a command line (rq.shell() is {sh})", rc_sh == 0,
               f"exit {rc_sh}" + (": that is the Windows Store's WSL launcher, not a shell. rq.shell() skips a bash "
                                  "in System32 or in a WindowsApps folder on the PATH, so this one came from "
                                  "resource.shell; each lane below exits 1 under it" if stub else ""))
        s = Scratch(tmp)
        out_dir, freeze_f = s.repo / "out" / "sweeps", s.office / "freeze.json"

        def refuses(what, code, words, name, *args):
            """One case: a sweep to out/sweeps/<name> is refused with this exit code, says each of the words (parted
            by " | ") and makes no folder."""
            rc, o = s.sweep("run", "--id", "MGR-9", "--out", f"out/sweeps/{name}", *args)
            expect(what, rc == code and all(w in o for w in words.split(" | ")) and "Traceback" not in o
                   and not (out_dir / name).exists(), (rc, o[-600:]))

        # refusals before anything is written
        s.write_profile(counted="")
        refuses("an empty measure.counted is refused at the start (exit 2) with where to name it", 2,
                "measure.counted is empty", "r0")
        s.write_profile(counted="make counted")
        refuses("a measure.counted with no <lane> is refused (exit 2)", 2, "no <lane>", "r0")
        s.write_profile()
        rc, o = s.sweep("run", "--id", "MGR-9", "--out", "runs/s1")
        expect("--out outside a git-ignored folder is refused (exit 2)",
               rc == 2 and "git-ignored" in o and not (s.repo / "runs").exists(), (rc, o))
        rc, o = s.sweep("run", "--id", "MGR-9", "--out", str(tmp / "elsewhere"))
        expect("--out outside the main checkout is refused (exit 2)", rc == 2 and "not inside the main checkout" in o, (rc, o))
        (out_dir / "old").mkdir(parents=True)
        rc, o = s.sweep("run", "--id", "MGR-9", "--out", "out/sweeps/old")
        expect("--out that exists is refused (exit 2): a sweep's folder is never used twice",
               rc == 2 and "never used twice" in o and not (out_dir / "old" / "source.txt").exists(), (rc, o))
        rc, o = s.sweep("run", "--id", "sweeper", "--out", "out/sweeps/r1")
        expect("an --id that is not a badge id is refused (exit 2)", rc == 2 and "badge id" in o, (rc, o))
        refuses("--max-per-lane with a bare number is refused (exit 2) and told to write a unit", 2, rq.UNIT_HINT,
                "r1", "--max-per-lane", "180")
        refuses("a lane named twice is refused (exit 2)", 2, "twice", "r1", "--lanes", "G1 G1")
        refuses("a --queued-at that is no commit is refused (exit 2)", 2, "not a commit", "r1",
                "--queued-at", "0123456789abcdef")

        # a dirty tree at the start
        (s.repo / "note.txt").write_text("x", encoding="utf-8")
        refuses("an untracked file in the main checkout stops the start (exit 4), named, with nothing written", 4,
                "note.txt", "d1")
        (s.repo / "note.txt").unlink()

        # someone else's freeze
        s.office.mkdir(parents=True, exist_ok=True)
        freeze_f.write_text(json.dumps({"by": "EMP-1", "why": "counted run", "lane": "G1", "at": time.time(),
                                        "max_s": 600}), encoding="utf-8")
        rc, o = s.sweep("run", "--id", "MGR-9", "--out", "out/sweeps/f1")
        expect("someone else's freeze stops the start (exit 3) and stays as it was",
               rc == 3 and "EMP-1" in o and not (out_dir / "f1").exists()
               and freeze_owner(s.office) == "EMP-1", (rc, o))
        freeze_f.write_text("{broken", encoding="utf-8")
        refuses("a freeze file that cannot be read counts as someone's freeze (exit 3)", 3, "unknown", "f2")
        own = {"by": "MGR-9", "why": WHY, "lane": None, "at": time.time() - 9000, "max_s": 600}
        freeze_f.write_text(json.dumps(own), encoding="utf-8")

        # the whole run: every lane the gym knows, one failing, the freeze on for the run and off after
        rc, o = s.sweep("run", "--id", "MGR-9", "--out", "out/sweeps/s1", "--max-per-lane", "10m", FAKE_FAIL="G2")
        rows = s.rows("s1")
        expect("with no --lanes every lane of the gym's run.py is run, in its order",
               [r[0] for r in rows] == ["G1", "G2", "G3"], (rc, o))
        expect("a lane that exits non-zero does not stop the sweep: its exit code is in runs.tsv",
               [r[1] for r in rows] == ["0", "3", "0"], (rc, rows, o))
        expect("a lane whose exit code says no verdict (3: the runner failed) carries the note on its row, the others "
               "none, and the sweep itself exits 1",
               rc == 1 and [len(r) for r in rows] == [5, 6, 5] and rows[1][5] == "no verdict (exit 3)", (rc, rows, o))
        expect("the summary line counts the lanes that gave a verdict and those that gave none apart",
               "ended, exit 1: 3 of 3 lane(s) run: 2 gave a verdict (G1 exit 0, G3 exit 0), 1 gave no verdict (G2 exit 3)"
               in o, o)
        expect("each lane's output is in its own log", all("fake counted run of " + l in
               (out_dir / "s1" / f"{l}.log").read_text(encoding="utf-8") for l in ("G1", "G2", "G3")))
        fz = [s.seen(l).get("freeze") or {} for l in ("G1", "G2", "G3")]
        expect("with no shared resource the freeze is on for the whole run: by the badge id, why, lane null, max_s",
               all(f.get("by") == "MGR-9" and f.get("why") == WHY and f.get("lane") is None and f.get("max_s") == 1800
                   and isinstance(f.get("at"), (int, float)) for f in fz) and fz[0].get("at") == fz[2].get("at"), fz)
        expect("... an own freeze left on by a cut-off sweep is taken over, and the freeze is off at the end",
               "taking over" in o and not freeze_f.exists(), o)
        expect("a lane runs in the main checkout, with no queue hold",
               same_path(s.seen("G1").get("cwd", ""), s.repo) and s.seen("G1").get("hold") is None,
               (s.seen("G1"), str(s.repo)))
        src = s.source("s1")
        sha = s.git("rev-parse", "HEAD")
        expect("source.txt has the id, the sha queued at and started at, the lanes, and the end",
               f"id MGR-9\nqueued_at {sha}\nstarted_at {sha}\n" in src and "\nlanes G1 G2 G3\n" in src
               and "\nresource none\n" in src and "\nended " in src and src.rstrip().endswith("exit 1"), src)
        expect("the records the lanes wrote do not stop the later lanes, and the sweep commits nothing",
               s.git("rev-parse", "HEAD") == sha and "gym/series/G1.json" in s.git("status", "--porcelain", "--untracked-files=all"))
        tail = o.strip().splitlines()[-1]
        expect("the last line tells whoever queued it to commit the run's records before anything else touches main",
               "commits nothing" in tail and "MGR-9" in tail and "gym/series" in tail and "main" in tail, tail)
        rc, o = s.sweep("status", "--out", "out/sweeps/s1")
        expect("status lists the lanes run with their exit codes, the one with no verdict under its own heading, "
               "none in flight, none left",
               rc == 0 and "run (2)" in o and "run, with no verdict (1" in o and "G2  exit 3" in o
               and "no verdict (exit 3)" in o and "in flight" not in o and "left (0): none" in o, (rc, o))
        refuses("a sweep does not start on the last sweep's uncommitted records (exit 4)", 4, "gym/series", "s2")
        s.commit("the sweep's records")
        rc, o = s.sweep("run", "--id", "MGR-9", "--out", "out/sweeps/v1", "--lanes", "G1 G2", FAKE_EXIT1="G1")
        expect("a lane that exits 1 (a verdict that is not PASS) gave a verdict: no note, and the sweep exits 0",
               rc == 0 and [(r[1], len(r)) for r in s.rows("v1")] == [("1", 5), ("0", 5)]
               and "2 gave a verdict (G1 exit 1, G2 exit 0), 0 gave no verdict" in o, (rc, s.rows("v1"), o))
        s.commit("records")
        s.write_profile(measure="no_verdict_exits = [1, 7]\n")
        rc, o = s.sweep("run", "--id", "MGR-9", "--out", "out/sweeps/v2", "--lanes", "G1 G2 G3", FAKE_EXIT1="G1", FAKE_FAIL="G2")
        rows = s.rows("v2")
        expect("measure.no_verdict_exits names the exit codes that mean no verdict: with [1, 7] an exit 1 is one and "
               "an exit 3 is not (sweep exit 1)",
               rc == 1 and [(r[1], len(r)) for r in rows] == [("1", 6), ("3", 5), ("0", 5)]
               and rows[0][5] == "no verdict (exit 1)", (rc, rows, o))
        s.commit("records")
        s.write_profile(measure="no_verdict_exits = []\n")
        rc, o = s.sweep("run", "--id", "MGR-9", "--out", "out/sweeps/v3", "--lanes", "G2", FAKE_FAIL="G2")
        expect("an empty measure.no_verdict_exits sets no exit code apart (sweep exit 0)",
               rc == 0 and [(r[1], len(r)) for r in s.rows("v3")] == [("3", 5)], (rc, s.rows("v3"), o))
        s.write_profile()
        s.commit("the sweep's records")

        # the tree changes under the sweep
        rc, o = s.sweep("run", "--id", "MGR-9", "--out", "out/sweeps/c1", FAKE_DIRTY="G1")
        expect("a file that appears in the tree stops the sweep before the next lane (exit 4), named",
               rc == 4 and "stray.txt" in o and [r[0] for r in s.rows("c1")] == ["G1"] and "not run: G2 G3" in o, (rc, o))
        expect("... and the freeze is off after the stop", not freeze_f.exists())
        row = (s.rows("c1") or [[]])[0]
        expect("... and the lane during which the tree changed carries the note on its runs.tsv row, with the path",
               len(row) == 6 and row[5].startswith("tree changed during this lane:") and "stray.txt" in row[5], row)
        rc, o = s.sweep("status", "--out", "out/sweeps/c1")
        expect("status of a stopped sweep: one lane run, two left and not run",
               rc == 0 and "run (1)" in o and "left (2): G2 G3" in o and "not a verdict" in o and "exit 4" in o, (rc, o))
        expect("... and status shows the lane's note", "tree changed during this lane" in o and "stray.txt" in o, o)
        (s.repo / "stray.txt").unlink(missing_ok=True)  # a lane that wrote none must not hide the FAIL lines
        s.commit("records")
        rc, o = s.sweep("run", "--id", "MGR-9", "--out", "out/sweeps/c2", "--lanes", "G2 G1", FAKE_COMMIT="G2")
        expect("a commit to the main branch under the sweep stops it before the next lane (exit 4)",
               rc == 4 and "HEAD moved" in o and [r[0] for r in s.rows("c2")] == ["G2"], (rc, o))
        expect("... and that lane's row says HEAD moved during it", "HEAD moved" in ((s.rows("c2") or [[]])[0] + [""] * 6)[5],
               s.rows("c2"))
        s.commit("records")
        rc, o = s.sweep("run", "--id", "MGR-9", "--out", "out/sweeps/c3", "--lanes", "G1 G3", FAKE_DIRTY="G3")
        rows = s.rows("c3")
        expect("a tree that changed during the last lane is found too (exit 4): that lane's row carries the note, "
               "the lane before it none",
               rc == 4 and [r[0] for r in rows] == ["G1", "G3"] and len(rows[0]) == 5 and len(rows[1]) == 6
               and "tree changed during this lane" in rows[1][5] and "stray.txt" in rows[1][5]
               and "the tree changed during it" in o and s.source("c3").rstrip().endswith("exit 4"), (rc, rows, o))
        (s.repo / "stray.txt").unlink(missing_ok=True)
        base = s.commit("records")

        # the sha it was queued at against the sha it starts at
        (s.repo / "docs" / "notes.md").write_text("a note\n", encoding="utf-8")
        s.commit("docs only")
        rc, o = s.sweep("run", "--id", "MGR-9", "--out", "out/sweeps/q1", "--queued-at", base, "--check-only")
        src = s.source("q1")
        expect("--queued-at: commits that can move no lane do not stop the start; --check-only runs nothing (exit 0)",
               rc == 0 and "nothing since" in o and "start check passed" in o and f"queued_at {base}\n" in src
               and f"started_at {s.git('rev-parse', 'HEAD')}\n" in src and not s.rows("q1")
               and not freeze_f.exists(), (rc, o, src))
        (s.repo / "src" / "b" / "code.txt").write_text("2\n", encoding="utf-8")
        s.commit("a change in G2's inputs")
        rc, o = s.sweep("run", "--id", "MGR-9", "--out", "out/sweeps/q2", "--queued-at", base[:12], "--lanes", "G1 G3",
                        "--check-only")
        expect("--queued-at: a commit that moves a lane this sweep does not run does not stop it",
               rc == 0 and "moved_selects G2" in s.source("q2"), (rc, o, s.source("q2")))
        rc, o = s.sweep("run", "--id", "MGR-9", "--out", "out/sweeps/q3", "--queued-at", base)
        src = s.source("q3")
        expect("--queued-at: a commit that can move a lane of the sweep stops the start (exit 5): queue it again",
               rc == 5 and "can move lane(s) G2" in o and "Queue it again at the new sha" in o
               and "refused: " in src and not s.rows("q3") and not freeze_f.exists(), (rc, o, src))
        rc, o = s.sweep("status", "--out", "out/sweeps/q3")
        expect("status of a refused sweep says why", rc == 0 and "refused:" in o and "run (0)" in o, (rc, o))

        # the main checkout under another spelling: --out through a link (a junction on Windows) to the same folder
        linked = False
        try:
            os.symlink(tmp, alt, target_is_directory=True)
            linked = True
        except (OSError, NotImplementedError, AttributeError):
            if os.name == "nt":
                linked = subprocess.run(["cmd", "/c", "mklink", "/J", str(alt), str(tmp)], capture_output=True).returncode == 0
        if linked:
            rc, o = s.sweep("run", "--id", "MGR-9", "--out", str(alt / "proj" / "out" / "sweeps" / "j1"), "--check-only")
            expect("--out given through a link to the main checkout is still inside it: paths are compared resolved",
                   rc == 0 and (out_dir / "j1" / "source.txt").exists(), (rc, o))
            unlink_alt()
        else:
            skipped.append("--out through a link to the main checkout: this host lets the test make neither a "
                           "symlink nor a junction")

        # the freeze is the sweep's own: a second sweep under the id, a freeze it did not write
        live = out_dir / "live"
        live.mkdir()
        (live / "alive").write_text("1 now\n", encoding="utf-8")
        freeze_f.write_text(json.dumps({**own, "at": time.time(), "sweep": str(live)}), encoding="utf-8")
        rc, o = s.sweep("run", "--id", "MGR-9", "--out", "out/sweeps/m1", "--lanes", "G1")
        expect("a second sweep under the id refuses (exit 3) while the first one's `alive` is fresh, and leaves its freeze",
               rc == 3 and "still running" in o and not (out_dir / "m1").exists()
               and json.loads(freeze_f.read_text(encoding="utf-8")).get("sweep") == str(live), (rc, o))
        old = time.time() - ALIVE_S - 30
        os.utime(live / "alive", (old, old))
        rc, o = s.sweep("run", "--id", "MGR-9", "--out", "out/sweeps/m2", "--lanes", "G1")
        fz = s.seen("G1").get("freeze") or {}
        expect("... once that `alive` is stale the freeze is taken over: rewritten as this sweep's, lifted at its end, "
               "and source.txt says the sweep wrote it",
               rc == 0 and "taking over" in o and not freeze_f.exists()
               and same_path(fz.get("sweep", ""), out_dir / "m2")
               and f"\nfreeze by MGR-9 at {fz.get('at')!r}: written by this sweep" in s.source("m2"), (rc, o, fz, s.source("m2")))
        s.commit("records")
        rc, o = s.sweep("run", "--id", "MGR-9", "--out", "out/sweeps/m3", "--lanes", "G1", FAKE_REFREEZE="G1")
        expect("a freeze the sweep did not write is never removed: one that replaced its own during the run (another "
               "`at`) is still there at the end, and source.txt says it was left",
               rc == 0 and freeze_owner(s.office) == "MGR-9" and "\nfreeze_left" in s.source("m3"), (rc, o, s.source("m3")))
        s.commit("records")
        by_hand = {**own, "why": "counted run, set by hand", "at": time.time()}
        freeze_f.write_text(json.dumps(by_hand), encoding="utf-8")
        rc, o = s.sweep("run", "--id", "MGR-9", "--out", "out/sweeps/m4", "--lanes", "G1")
        after = read_object(freeze_f)
        expect("a freeze this id set by hand is not the sweep's: the sweep runs under it and leaves it on, unchanged",
               rc == 0 and after == by_hand and "\nfreeze_kept" in s.source("m4") and "taking over" not in o
               and (s.seen("G1").get("freeze") or {}).get("why") == by_hand["why"], (rc, o, after))
        freeze_f.unlink(missing_ok=True)
        s.commit("records")

        # the freeze is read again before every lane
        rc, o = s.sweep("run", "--id", "MGR-9", "--out", "out/sweeps/m5", "--lanes", "G1 G2", FAKE_UNFREEZE="G1")
        expect("a freeze lifted under the sweep stops it before the next lane (exit 3), saying it was lifted",
               rc == 3 and "it was lifted" in o and [r[0] for r in s.rows("m5")] == ["G1"] and "not run: G2" in o
               and "\nfreeze_lost before G2" in s.source("m5") and s.source("m5").rstrip().endswith("exit 3"),
               (rc, o, s.source("m5")))
        s.commit("records")
        rc, o = s.sweep("run", "--id", "MGR-9", "--out", "out/sweeps/m6", "--lanes", "G1 G2", FAKE_REFREEZE="G1")
        expect("a freeze replaced under the sweep stops it before the next lane (exit 3), saying by whom, and the "
               "new freeze stays",
               rc == 3 and "it was replaced by one by MGR-9" in o and [r[0] for r in s.rows("m6")] == ["G1"]
               and freeze_owner(s.office) == "MGR-9", (rc, o))
        freeze_f.unlink(missing_ok=True)
        s.commit("records")
        freeze_f.write_text(json.dumps(by_hand), encoding="utf-8")
        rc, o = s.sweep("run", "--id", "MGR-9", "--out", "out/sweeps/m7", "--lanes", "G1 G2", FAKE_UNFREEZE="G1")
        expect("... and so does the lifting of a hand-set freeze the sweep started under (exit 3)",
               rc == 3 and "the one it started under" in o and [r[0] for r in s.rows("m7")] == ["G1"], (rc, o))
        s.commit("records")

        # one sweep at a time, whatever freeze is on: sweep.lock in the office
        lock = {"id": "MGR-9", "out": str(live), "alive": str(live / "alive"), "at": time.time()}
        (s.office / "sweep.lock").write_text(json.dumps(lock), encoding="utf-8")
        (live / "alive").write_text("1 now\n", encoding="utf-8")
        freeze_f.write_text(json.dumps(by_hand), encoding="utf-8")
        rc, o = s.sweep("run", "--id", "MGR-9", "--out", "out/sweeps/k1", "--lanes", "G1")
        expect("under the id's hand-set freeze a second sweep is refused (exit 3) while sweep.lock names a sweep whose "
               "`alive` is fresh",
               rc == 3 and "still running" in o and "sweep.lock" in o and not (out_dir / "k1").exists()
               and json.loads((s.office / "sweep.lock").read_text(encoding="utf-8")) == lock, (rc, o))
        freeze_f.unlink(missing_ok=True)
        refuses("... and with no freeze on at all (exit 3)", 3, "still running", "k1", "--lanes", "G1")
        # two sweeps started in the same moment: the start checks are made holding sweep.claim
        (s.office / "sweep.lock").unlink()
        (s.office / "sweep.claim").write_text("123 now\n", encoding="utf-8")
        rc, o = s.sweep("run", "--id", "MGR-9", "--out", "out/sweeps/claim1")
        expect("while another start holds a fresh sweep.claim a sweep does not start (exit 3), and leaves that claim",
               rc == 3 and "is starting" in o and not (out_dir / "claim1").exists() and (s.office / "sweep.claim").exists(), (rc, o))
        aged = time.time() - CLAIM_S - 60
        os.utime(s.office / "sweep.claim", (aged, aged))
        rc, o = s.sweep("run", "--id", "MGR-9", "--out", "out/sweeps/claim1", "--check-only")
        expect("a claim left by a killed start is taken over, and a start gives its claim back when it ends",
               rc == 0 and not (s.office / "sweep.claim").exists(), (rc, o))
        (s.office / "sweep.lock").write_text(json.dumps(lock), encoding="utf-8")
        os.utime(live / "alive", (old, old))
        rc, o = s.sweep("run", "--id", "MGR-9", "--out", "out/sweeps/k2", "--lanes", "G1")
        seen_lock = s.seen("G1").get("lock") or {}
        expect("a lock whose `alive` went stale is a killed sweep's: the sweep starts, the lock names it while it runs "
               "and is gone at its end",
               rc == 0 and same_path(seen_lock.get("out", ""), out_dir / "k2") and seen_lock.get("id") == "MGR-9"
               and seen_lock.get("alive", "").endswith("alive") and not (s.office / "sweep.lock").exists(), (rc, o, seen_lock))
        s.commit("records")

        # HEAD moved and came back during a lane
        rc, o = s.sweep("run", "--id", "MGR-9", "--out", "out/sweeps/c4", "--lanes", "G1 G2", FAKE_COMMIT_RESET="G1")
        rows = s.rows("c4")
        expect("a commit made and reset away during a lane is seen in HEAD's reflog (exit 4): the lane's row says "
               "HEAD moved and came back, the next lane is not run",
               rc == 4 and [r[0] for r in rows] == ["G1"] and len(rows[0]) == 6
               and rows[0][5].startswith("tree changed during this lane: HEAD moved and came back")
               and "not run: G2" in o, (rc, rows, o))
        s.commit("records")

        # a freeze file nested too deep to read
        freeze_f.write_text("[" * 200000, encoding="utf-8")
        refuses("a freeze.json nested too deep to read counts as someone's unreadable freeze (exit 3), not a traceback",
                3, "unknown", "f3", "--lanes", "G1")
        freeze_f.unlink(missing_ok=True)

        # a stop sent to the sweep: the lane in flight is ended, the freeze lifted, the end line says interrupted
        t = time.time()
        p = s.start(tmp / "i1.log", "run", "--id", "MGR-9", "--out", "out/sweeps/i1", "--lanes", "G1 G2",
                    FAKE_SLEEP="G1", FAKE_SLEEP_S="6")
        up = s.wait_for((s.repo / "out" / "fake" / "G1.started").exists)
        t = time.time()
        on = freeze_owner(s.office)
        want = s.stop(p)
        try:
            rc = p.wait(timeout=60)
        except subprocess.TimeoutExpired:
            p.kill()
            rc = "still running 60 s after the stop"
        src = s.source("i1")
        no_break = os.name == "nt" and (want is None or rc == 0)
        if no_break:
            skipped.append("a stop sent to the sweep: this host delivers no BREAK (no console is attached)")
        else:
            expect("a stop sent to the sweep (TERM; on Windows BREAK) ends it through its cleanup: exit 128 + the "
                   "signal, and source.txt ends `interrupted`, never `exit 0`",
                   up and rc == want and "\nended " in src and src.rstrip().endswith("interrupted") and "exit 0" not in src,
                   (up, rc, want, src, (tmp / "i1.log").read_text(encoding="utf-8", errors="replace")))
            if os.name == "nt":
                expect("on Windows, with no resource, the lane's command is put in its job object before it runs "
                       "(rq.win_start), and source.txt says so",
                       "\njob_object G1: create ok, assign ok\n" in src, src)
            expect("... its freeze was on during the lane and is lifted by the stop",
                   on == "MGR-9" and not freeze_f.exists(), on)
            time.sleep(max(0.0, t + 7.5 - time.time()))
            expect("... and the lane in flight was ended with it: its command did not run on, and it has no row",
                   not (s.repo / "out" / "fake" / "G1.slept").exists() and not s.rows("i1"), s.rows("i1"))
            rc, o = s.sweep("status", "--out", "out/sweeps/i1")
            expect("status of a stopped sweep: the lane in flight reads VOID: not run, the end reads interrupted",
                   rc == 0 and "G1: no sweep is alive" in o and "VOID: not run" in o and "interrupted" in o
                   and "left (1): G2" in o, (rc, o))
        freeze_f.unlink(missing_ok=True)
        s.commit("records")

        # stop_child on its own: rq.py is given a moment to clean up; killed only when it does not end
        child = tmp / "child.py"
        child.write_text("import signal\nimport sys\nimport time\n"
                         "for n in ('SIGBREAK', 'SIGTERM'):\n"
                         "    if hasattr(signal, n) and sys.argv[1] == 'deaf':\n"
                         "        signal.signal(getattr(signal, n), signal.SIG_IGN)\n"
                         "print('up', flush=True)\ntime.sleep(60)\n", encoding="utf-8")
        got = {}
        for kind in ("hears", "deaf"):
            kw = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {}
            c = subprocess.Popen([sys.executable, str(child), kind], stdout=subprocess.PIPE, stdin=subprocess.DEVNULL, **kw)
            c.stdout.readline()
            t = time.time()
            got[kind] = (stop_child(c, True, None, wait=3), c.poll() is not None, time.time() - t < (3 if kind == "hears" else 20))
            c.stdout.close()
        if no_break:
            skipped.append("stop_child: this host delivers no BREAK (no console is attached)")
        else:
            expect("a child that ends at the stop inside the wait is not killed: its seats were its own to release",
                   got["hears"] == (False, True, True), got)
        expect("a child that does not end inside the wait is killed, and that is reported (the seats may still be held)",
               got["deaf"] == (True, True, True), got)
        log = f"rq: X-1-sweep queued\n{rq.RUNNING} a: make G1\n{rq.started_line('tk')}\nout"
        expect("a lane was run only when its log holds rq.py's `started` and `finished` lines with this lane's token "
               "and exit code; the `running in seat` line alone, another token or another exit code is not enough",
               lane_ran(log + rq.finished_line(1, "tk") + "\n", "tk", 1) == (True, True)
               and lane_ran(log + "\n", "tk", 1) == (True, False)
               and lane_ran(log + "\n" + rq.finished_line(0, "tk") + "\n", "tk", 1) == (True, False)
               and lane_ran(log.replace("[tk]", "[]") + "\n" + rq.finished_line(1, "") + "\n", "tk", 1) == (False, False)
               and lane_ran(f"rq: X-1-sweep queued\n{rq.RUNNING} a: make G1\nrq: cannot start the shell\n", "tk", 127)
               == (False, False) and lane_ran("", "tk", 0) == (False, False))
        expect("the queue's own last line is what a not-run note quotes, never a marker line",
               queue_word(log + "\nrq: X's job was still running at its limit\n", "tk")
               == "rq: X's job was still running at its limit")

        # a lane that was cut off
        cut = out_dir / "cut"
        cut.mkdir()
        (cut / "source.txt").write_text("id MGR-9\nqueued_at abc\nstarted_at abc\nlanes G1 G2 G3\n", encoding="utf-8")
        (cut / "started.tsv").write_text("G1\t2000-01-01 00:00:00\tabc\nG2\t2000-01-01 00:10:00\tabc\n", encoding="utf-8")
        (cut / "runs.tsv").write_text("G1\t0\t2000-01-01 00:00:00\t2000-01-01 00:10:00\t600\n", encoding="utf-8")
        rc, o = s.sweep("status", "--out", "out/sweeps/cut")
        expect("a lane in started.tsv with no line in runs.tsv and no sweep alive was cut off: VOID: not run",
               rc == 0 and "G2: no sweep is alive" in o and "VOID: not run" in o and "left (1): G3" in o
               and "G1  exit 0  10m" in o, (rc, o))
        (cut / "alive").write_text("1 now\n", encoding="utf-8")
        rc, o = s.sweep("status", "--out", "out/sweeps/cut")
        expect("with a fresh `alive` the same lane reads in flight, not VOID",
               rc == 0 and "in flight: G2" in o and "VOID" not in o and "running" in o, (rc, o))
        old = time.time() - ALIVE_S - 30
        os.utime(cut / "alive", (old, old))
        rc, o = s.sweep("status", "--out", "out/sweeps/cut")
        expect("an `alive` that went stale reads cut off again", "VOID: not run" in o, o)
        rc, o = s.sweep("status", "--out", "out/sweeps/nothing")
        expect("status of a folder that is no sweep's is exit 2", rc == 2, (rc, o))

        ro = tmp / "ro" / "deep"
        ro.mkdir(parents=True)
        (ro / "object").write_text("x", encoding="utf-8")
        os.chmod(ro / "object", stat.S_IREAD)
        fp.remove_tree(tmp / "ro")
        expect("remove_tree removes a folder that holds a read-only file (git's objects, on Windows)", not (tmp / "ro").exists())

        # the closing line names the shift's branch as office.py does; a blank variable is unset
        bprof = tmp / "branch.toml"
        bprof.write_text('main_branch = "shift-b"\n', encoding="utf-8")
        real_office = sweep._office_mod
        try:
            with fp.env_kept():
                os.environ["FOUNDRY_PROFILE"] = str(bprof)
                for how, mod in (("through office.py", real_office), ("by sweep's own reader", lambda: None)):
                    sweep._office_mod = mod
                    for val, want in (("", "shift-b"), ("   ", "shift-b"), ("  night-7  ", "night-7"),
                                      (None, "shift-b")):
                        os.environ["FOUNDRY_MAIN_BRANCH"] = val or ""
                        if val is None:
                            os.environ.pop("FOUNDRY_MAIN_BRANCH")
                        got = main_branch()
                        expect(f"main_branch() {how} with FOUNDRY_MAIN_BRANCH={val!r} names {want!r}",
                               got == want, repr(got))
        finally:
            sweep._office_mod = real_office
    except Exception as e:  # a step that crashes is one FAIL, and the checks before it still print
        import traceback
        at = [f for f in traceback.extract_tb(e.__traceback__) if Path(f.filename).name == Path(__file__).name][-1]
        bad.append(f"the selftest stopped at sweep_selftest.py:{at.lineno}: {type(e).__name__}: {e}")
    finally:
        unlink_alt()
        fp.remove_tree(tmp)
    expect("the selftest leaves no temp folder behind (the scratch repository's read-only git objects included)",
           not tmp.exists(), str(tmp))
    return cases.report()


def freeze_owner(office_dir):
    return read_object(Path(office_dir) / "freeze.json").get("by")


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # a console may default to a legacy code page
    sys.exit(selftest())
