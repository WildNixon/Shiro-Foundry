#!/usr/bin/env python3
"""Shared files under several sessions at once: `python tests/lock_test.py`.

Every tool that changes a file the crew shares holds a lock from foundry_profile.file_lock. These cases run the
tools as a crew would, several processes at the same moment, and leave locks behind the way a killed process does:

  - board.py edits made together are all kept (state.json is read, changed and written under one lock);
  - a lock left by a process that is gone is taken over at once, for the office, the state and the queue;
  - a lock whose process still runs is never taken from it, however old the file is;
  - the first commands of a new office make one badge key between them;
  - a release the system refuses for a moment (Windows, while a waiter reads the file) still frees the lock;
  - a waiter in the queue whose beat is old when it polls (the host slept) keeps its place.

Each command is its own process on a scratch project in a temp folder. Nothing is written outside it.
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
sys.path.insert(0, str(TOOLS))
import foundry_profile as fp  # noqa: E402


def check(name, cond, got=None):
    global OK
    if cond:
        OK += 1
    else:
        FAILS.append(name)
        print(f"FAIL {name}" + (f": {str(got)[-1200:]}" if got is not None else ""))


def dead_pid():
    """The id of a process that has ended."""
    r = subprocess.run([PY, "-c", "import os; print(os.getpid())"], capture_output=True, text=True)
    return r.stdout.strip()


def lock_text(pid):
    return f"{pid} {fp.HOST} {time.time():.3f} test\n"


class Project:
    def __init__(self, base, profile=""):
        self.root = base / "proj"
        self.root.mkdir()
        self.office = base / "office"
        env = {k: v for k, v in os.environ.items() if not k.startswith(("FOUNDRY_", "GIT_"))}
        env.update(FOUNDRY_ROOT=str(self.root), FOUNDRY_MAIN=str(self.root), FOUNDRY_PATHS_OFFICE=str(self.office),
                   PYTHONDONTWRITEBYTECODE="1", GIT_AUTHOR_NAME="lock-test", GIT_AUTHOR_EMAIL="lock-test@example.invalid",
                   GIT_COMMITTER_NAME="lock-test", GIT_COMMITTER_EMAIL="lock-test@example.invalid",
                   GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
        if profile:
            pf = base / "foundry.toml"
            pf.write_text(profile, encoding="utf-8", newline="\n")
            env["FOUNDRY_PROFILE"] = str(pf)
        self.env = env
        (self.root / ".gitignore").write_text("out/\n", encoding="utf-8", newline="\n")
        self.run("git", "init", "-q", "-b", "main")
        self.run("git", "add", "-A")
        self.run("git", "-c", "commit.gpgsign=false", "commit", "-q", "-m", "base")

    def run(self, *args, **more):
        r = subprocess.run([str(a) for a in args], cwd=str(self.root), env=dict(self.env, **more), capture_output=True,
                           text=True, encoding="utf-8", errors="replace", timeout=300)
        return r.returncode, (r.stdout or "") + (r.stderr or "")

    def start(self, *args, **more):
        return subprocess.Popen([str(a) for a in args], cwd=str(self.root), env=dict(self.env, **more),
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")

    def tool(self, name, *args, **more):
        return self.run(PY, TOOLS / name, *args, **more)

    def state(self):
        return json.loads((self.root / "docs" / "progress" / "state.json").read_text(encoding="utf-8"))


def together(p, lines, **more):
    """Start every command line at once; [(exit code, output)] in the same order."""
    procs = [p.start(PY, TOOLS / line[0], *line[1:], **more) for line in lines]
    return [(q.wait(timeout=300), q.communicate()[0]) for q in procs]


def board_cases(base):
    p = Project(base)
    code, out = p.tool("board.py", "init")
    check("board.py init", code == 0, out)
    if os.name != "nt":
        um = os.umask(0)
        os.umask(um)
        mode = (p.root / "docs" / "progress" / "state.json").stat().st_mode & 0o777
        check("a new state.json has an ordinary file's mode, not a private temp file's", mode == 0o666 & ~um, oct(mode))
    n = 12
    got = together(p, [("board.py", "note", "--by", "MGR-1", f"note {i}") for i in range(n)])
    notes = [x.get("text") for x in p.state().get("notes", [])]
    check(f"{n} notes written in the same moment are all kept",
          all(c == 0 for c, _ in got) and sorted(notes) == sorted(f"note {i}" for i in range(n)), (got, notes))
    got = together(p, [("board.py", "fail", "--what", f"failure number {i} of eight") for i in range(8)])
    fails = p.state().get("failures", [])
    ids = [f.get("id") for f in fails]
    check("8 failure reports filed in the same moment are all kept, each under its own number",
          all(c == 0 for c, _ in got) and len(fails) == 8 and len(set(ids)) == 8, (got, ids))
    check("no lock and no temp file is left behind",
          not (p.office / ".state.lock").exists() and not (p.office / ".lock").exists()
          and not [f.name for f in (p.root / "docs" / "progress").iterdir() if f.suffix == ".tmp"],
          sorted(f.name for f in p.office.iterdir()) if p.office.is_dir() else "no office")

    # a lock left by a process that is gone: taken over at once
    lock = p.office / ".state.lock"
    lock.write_text(lock_text(dead_pid()), encoding="utf-8")
    t0 = time.time()
    code, out = p.tool("board.py", "note", "--by", "MGR-1", "after a dead holder")
    check("a state lock left by a process that is gone is taken over at once",
          code == 0 and time.time() - t0 < 10 and "after a dead holder" in [x.get("text") for x in p.state()["notes"]]
          and not lock.exists(), (code, out, time.time() - t0))
    # a lock whose process still runs is not taken from it, however old the file is
    mine = lock_text(os.getpid())
    lock.write_text(mine, encoding="utf-8")
    old = time.time() - 300
    os.utime(lock, (old, old))
    code, out = p.tool("board.py", "note", "--by", "MGR-1", "under a live holder", FOUNDRY_LOCK_WAIT="1")
    check("a state lock whose process still runs is not taken from it: the edit is not written (exit 5) and says so",
          code == 5 and "NOT written" in out and "under a live holder" not in [x.get("text") for x in p.state()["notes"]]
          and lock.read_text(encoding="utf-8") == mine, (code, out))
    lock.unlink()
    return p


OFFICE_LOCKED = ("import sys, time\nfrom pathlib import Path\nimport office\n"
                 "t0 = time.time()\n"
                 "try:\n    with office.locked(Path(sys.argv[1])):\n        print('held %.1f' % (time.time() - t0))\n"
                 "except office.Refused as e:\n    print('refused', e)\n")
ONE_KEY = "import sys\nfrom pathlib import Path\nimport office\nprint(office.load_key(Path(sys.argv[1])).hex())\n"


def office_cases(p):
    env = dict(PYTHONPATH=str(TOOLS))
    lock = p.office / ".lock"
    lock.write_text(lock_text(dead_pid()), encoding="utf-8")
    code, out = p.run(PY, "-c", OFFICE_LOCKED, p.office, **env)
    check("the office lock left by a process that is gone is taken over at once",
          code == 0 and out.startswith("held") and float(out.split()[1]) < 5 and not lock.exists(), (code, out))
    mine = lock_text(os.getpid())
    lock.write_text(mine, encoding="utf-8")
    old = time.time() - 300  # ten times the 30 seconds after which the old lock was taken from its holder
    os.utime(lock, (old, old))
    code, out = p.run(PY, "-c", OFFICE_LOCKED, p.office, FOUNDRY_LOCK_WAIT="1", **env)
    check("the office lock is not taken from a process that still runs, however long it has held it",
          out.startswith("refused") and "locked" in out and lock.read_text(encoding="utf-8") == mine, (code, out))
    lock.unlink()
    lock.write_text("4242", encoding="utf-8")  # the lock file of an older copy of the tools: a bare process id
    code, out = p.run(PY, "-c", OFFICE_LOCKED, p.office, FOUNDRY_LOCK_WAIT="1", **env)
    fresh_refused = out.startswith("refused")
    old = time.time() - fp.LOCK_UNKNOWN_S - 30
    os.utime(lock, (old, old))
    code, out = p.run(PY, "-c", OFFICE_LOCKED, p.office, FOUNDRY_LOCK_WAIT="1", **env)
    check("a lock that names no host (an older tool's) is waited for while fresh and taken over once it is old",
          fresh_refused and out.startswith("held") and not lock.exists(), (fresh_refused, out))

    # the first commands of a new office make one key between them
    key = p.office / "badge_key.json"
    key.unlink(missing_ok=True)
    procs = [p.start(PY, "-c", ONE_KEY, p.office, **env) for _ in range(8)]
    keys = {q.communicate()[0].strip() for q in procs}
    check("eight first commands of a new office read one and the same badge key",
          len(keys) == 1 and len(next(iter(keys))) == 64 and json.loads(key.read_text(encoding="utf-8"))["key"] in keys, keys)


def queue_cases(base):
    p = Project(base, 'project = "scratch"\n[resource]\nname = "bench"\nseats = ["a"]\n')
    mutex = p.office / "rq.mutex.lock"
    p.office.mkdir(exist_ok=True)
    mutex.write_text(lock_text(dead_pid()), encoding="utf-8")
    t0 = time.time()
    code, out = p.tool("rq.py", "take", "--id", "EMP-1", "--job", "holds the seat", "--seat", "a", "--wait", "5s")
    check("the queue's mutex left by a process that is gone is taken over at once, not waited out",
          code == 0 and time.time() - t0 < 10 and "holds seat a" in out and not mutex.exists(), (code, out, time.time() - t0))
    # a waiter whose beat is old when it polls: the host slept between two polls
    waiter = p.start(PY, TOOLS / "rq.py", "run", "--id", "EMP-2", "--job", "waits", "--wait", "10m", "--", "echo ran")
    qf = p.office / "rq.queue.json"
    try:
        end = time.time() + 30
        while time.time() < end and not (qf.is_file() and "EMP-2" in qf.read_text(encoding="utf-8")):
            time.sleep(0.2)
        q = json.loads(qf.read_text(encoding="utf-8")) if qf.is_file() else []
        check("the waiter is in the queue behind the held seat", [e.get("id") for e in q] == ["EMP-2"], q)
        for e in q:
            e["beat"] = e["beat"] - 130  # older than the 2 minutes after which a waiter counts as gone
        qf.write_text(json.dumps(q), encoding="utf-8")
        time.sleep(18)  # one poll (15 s) and a little
        still = waiter.poll() is None
        q2 = json.loads(qf.read_text(encoding="utf-8")) if qf.is_file() else []
        check("a waiter whose own beat was old when it polled renews it and keeps its place",
              still and [e.get("id") for e in q2] == ["EMP-2"] and q2[0]["beat"] > q[0]["beat"] + 100, (still, q2))
        # the seat is released: the waiter takes it and runs its job
        code, out = p.tool("rq.py", "release", "--id", "EMP-1", "--note", "done", "--touched", "nothing")
        try:
            text = waiter.communicate(timeout=40)[0]
        except subprocess.TimeoutExpired:
            text = "(still waiting 40 s after the seat was released)"
        check("... and takes the seat when it is released", waiter.returncode == 0 and "ran" in text, (code, out, text))
    finally:
        if waiter.poll() is None:
            waiter.kill()
            waiter.communicate()


def release_cases(base):
    """A lock file Windows will not delete while a waiter reads it: played here by an unlink that is refused."""
    lock, real, left = base / "busy.lock", Path.unlink, [3]

    def unlink(self, *a, **k):
        if self.name == lock.name and left[0]:
            left[0] -= 1
            raise PermissionError(13, "in use", str(self))
        return real(self, *a, **k)
    Path.unlink = unlink
    try:
        with fp.file_lock(lock):
            pass
        check("a release refused three times still removes the lock", not lock.exists() and left[0] == 0, left)
        left[0] = 10**9
        t0 = time.time()
        fp._release(lock, "none", wait=0.05)  # nothing there: nothing to do
        with open(lock, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(mine := f"{os.getpid()} {fp.HOST} {time.time():.3f} abc\n")
        fp._release(lock, mine, wait=0.05)
        check("a release that never succeeds ends after its wait", lock.exists() and time.time() - t0 < 5)
    finally:
        Path.unlink = real
    try:
        with fp.file_lock(lock, wait=1):
            got = True
    except fp.LockTimeout as e:
        got = e
    check("... and the same process takes its own left lock over", got is True and not lock.exists(), got)
    lock.write_text(other := f"{os.getpid()} {fp.HOST} 1 other\n", encoding="utf-8", newline="\n")
    fp._release(lock, mine)
    check("a release never removes another holder's lock", lock.read_text(encoding="utf-8") == other)


def main():
    with tempfile.TemporaryDirectory(prefix="foundry-lock-test-") as td:
        base = Path(td).resolve()
        (base / "a").mkdir()
        (base / "b").mkdir()
        p = board_cases(base / "a")
        office_cases(p)
        queue_cases(base / "b")
        release_cases(base)
    print(f"lock test: {OK} ok, {len(FAILS)} failed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
