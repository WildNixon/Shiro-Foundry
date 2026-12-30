#!/usr/bin/env python3
"""The counted sweep: the gym's counted run for each lane, one lane at a time, in the main checkout, stopped the
moment the tree it is counting changes.

  sweep.py run --id MGR-01 --out out/sweeps/<name> [--lanes "G1 G2"] [--queued-at SHA] [--check-only]
               [--max-per-lane 3h] [--wait 4h] [--touched "what the runs touch in the seat"]
  sweep.py status --out out/sweeps/<name>
  sweep.py selftest

run
  --id            the badge id of whoever queued it (letters, a dash, a number: MGR-01). The queue id, and the
                  freeze, carry it, so the office and the board know a counted run is on.
  --out           the sweep's own folder for its logs and tables. It must lie inside the main checkout under a
                  git-ignored folder (out/), and must not exist yet: a sweep's folder is never used twice.
  --lanes         the lanes, in the order to run them. Default: every lane the gym knows (the LANES of the gym's
                  run.py as lanes_for.py reads them; without one, the *.json names under <paths.gym>/prereg).
  --queued-at     the commit the sweep was asked for (default: HEAD now). A sweep can wait, so by its start the
                  main branch may have moved: when it has, `lanes_for.py <queued>..<start>` says which lanes the
                  commits between can move, and the sweep does not start if one of them is a lane it would run.
  --check-only    do the start checks, write source.txt, run nothing. Exit 0: this sweep would start here.
  --max-per-lane  the longest one lane may take, with a unit (90m, 3h, 4h30m; default 3h). With a shared resource
                  it is the lane's --max in the queue (ended there only when the project enforces --max).
  --wait          how long one lane may wait in the queue for the resource (the queue's own default when left out).
  --touched       passed to the queue's release note for each lane.

The command of one lane is measure.counted in the profile, with <lane> replaced; it runs in the main checkout
through the queue's shell. The sweep refuses to start when measure.counted is empty or has no <lane>.

Before the first lane the main checkout must be clean (`git status --porcelain --untracked-files=all` prints
nothing). Before each later lane, and again after every lane, it must still be at the commit the sweep started at,
and clean apart from the run's own records (the paths of measure.records), which the lanes wrote. Anything else
stops the sweep at once with exit 4 and the changed paths: the lanes left are "not run", which is not a verdict,
and a lane during which the tree changed carries the note "tree changed during this lane: ..." on its runs.tsv
row. HEAD's reflog is compared as well, so a commit that was reset away again during a lane is a change too.

A lane's exit code. A lane that exits non-zero does not stop the sweep: its exit code is recorded and the grader
reads the run. The exit codes of measure.counted listed in measure.no_verdict_exits (default [2, 3]) mean the
command ran and gave no verdict. They are the scaffolded gym runner's: 0 PASS, 1 any other verdict word, 2 refused
(nothing written), 3 the runner failed (no verdict). Such a lane carries the note "no verdict (exit <n>)" on its
runs.tsv row, status lists it under its own heading, the last summary line counts the lanes that gave a verdict and
those that gave none apart, and the sweep itself exits 1.
Whatever the profile lists, an exit code of 126 or more, or below 0, is never a verdict: those are the shell's own
(126 the command cannot be run, 127 it was not found, 128 + n it was ended by signal n) and a command killed
outright. Such a lane carries "no verdict (exit <n>: <what the code means>)".

What a lane's command is told. FOUNDRY_SWEEP in its environment is this sweep's folder. The sweep commits nothing
between lanes, so from the second lane on the records of the lanes before it are in the tree, uncommitted; a
runner that refuses a tree that is not clean leaves the run's records out of that check when FOUNDRY_SWEEP is set
(the runner scaffolded since 0.4.0 does; an older gym/run.py must be replaced). The sweep itself still checks
everything else before and after every lane.

The shared resource. When the profile names one, each lane runs as
`rq.py run --id <badge id>-sweep --prio 0 --all-seats --max <max-per-lane> --job "counted sweep: <lane>" -- <command>`,
so the roster and the board see a counted run in the queue. A lane counts as run only when its log holds both of
rq.py's own lines for it: "rq: started [<token>]", printed once the command's shell was started, and
"rq: finished exit <n> [<token>]", printed when the command ended by itself (rq.STARTED, rq.FINISHED). The token is
made for each lane and given to rq.py alone (FOUNDRY_RQ_TOKEN, which rq.py takes out of the command's
environment), so a command that prints those words itself is not taken for them. Whatever rq.py's exit code, a
log without both means the queue did not run the lane: it refused, waited too long, stopped at the prepare line,
could not start the shell (127), failed itself, ended the command at its limit (124) or was stopped. The row then
carries the note "not run (the queue: exit <n>): ..." with rq.py's last line, and the sweep stops (exit 6).

The freeze. With or without a shared resource the sweep turns the office's freeze on for its whole run and off at
its end, because between two lanes its queue id neither holds nor waits (freeze.json in the office: by, why
"counted sweep", lane null, at, max_s, and `sweep`, this sweep's folder; the file `office.py freeze` keeps, read
here through office.py's freeze_facts() when it has one). source.txt records the freeze this sweep wrote, and at
the end the sweep removes the file only while by, why and at are still its own: a freeze it did not write is never
removed. A freeze under this id that a sweep wrote and left on is taken over, unless that sweep's `alive` file is
still fresh: then that sweep is running and this one refuses (exit 3). A freeze this id set another way (by hand,
`office.py freeze on`) stays as it is: the sweep runs under it and leaves it on. The sweep does not start while
someone else's freeze is on, or the file cannot be read (exit 3). Before every lane the freeze is read again: when
the one the sweep runs under is gone or replaced, the sweep stops there (exit 3) and says which.

One sweep at a time. Two sweeps started in the same moment: the start checks are made holding sweep.claim in the
office (created only if it is not there; one left by a killed start is taken over after 5 minutes), so the second
finds either the claim (exit 3, "another sweep is starting") or the first one's lock. A running sweep keeps
sweep.lock in the office ({"id", "out", "alive", "at"}: who, its folder,
its `alive` file) and removes it at its end. A sweep does not start (exit 3) while the sweep the lock names still
touches its `alive` file, whatever freeze is on and whoever set it; a lock whose `alive` went stale is a killed
sweep's and is written over.

A file sweep-STOP in the office pauses the sweep before the next lane (exit 0, the lanes left are not run). No tool
removes it, and a sweep does not start while it is there (exit 3): delete it first.

Stopping a sweep: an interrupt (Ctrl+C), TERM or HUP where the platform has them, or on Windows BREAK (Ctrl+Break).
The sweep passes the stop on to the lane in flight (to rq.py, which ends its job and releases its seats; with no
resource it ends the lane's command itself), waits up to 20 seconds for rq.py to finish that, lifts its own freeze,
writes `ended <time> interrupted` and exits 130, or 128 + the signal's number. If rq.py had to be killed, source.txt
and stderr say so: its seats may still be held and the lane's command may still run, until the manager's
`rq.py force-release`. A KILL of the sweep itself cannot be caught: its freeze stays on until the next sweep under
the id takes it over or the manager lifts it.

What it writes, all under --out:
  source.txt    id, queued_at, started_at, started, lanes, resource; then what a moved start selected, a refusal,
                on Windows with no resource `job_object <lane>: ...` (how the lane's command was put in one),
                the freeze it wrote, and at the end `ended <time> exit <n>` (or `ended <time> interrupted`)
  started.tsv   lane, start time, HEAD: one line before each lane runs
  runs.tsv      lane, exit code, start, end, seconds, and a note when the queue did not run the lane, the lane
                gave no verdict, or the tree changed during it
  <lane>.log    the lane's output
  alive         touched every few seconds while the sweep runs

status reads them: the lanes run with their exit codes and notes, those run with no verdict, the lanes the queue did not run, the lane in
flight (a line in started.tsv with none in runs.tsv), and the lanes left. A lane in flight with no sweep alive (no
fresh `alive`, or an `ended` line) was cut off, by a host shutdown, a stop or a killed session, and reads "VOID:
not run".

The sweep commits nothing. Its last lines tell whoever queued it to commit the run's records (measure.records) as
the run's own commit before anything else touches the main branch.

Exit codes of run:
  0    every lane was run and gave a verdict, whatever the word (or --check-only passed, or sweep-STOP paused it between lanes)
  1    every lane was run, and at least one gave no verdict (its exit code is in measure.no_verdict_exits, or is
       126 or more, or below 0)
  2    usage, or a refusal before anything was written (no measure.counted, no lanes, a bad --out, an unknown
       --queued-at); or an error the sweep did not expect, one line on stderr (what ran before it is in --out)
  3    a freeze stands in the way: someone else's is on or freeze.json cannot be read, another sweep is still
       running or is starting this moment, or the freeze this sweep ran under was lifted or replaced before a lane;
       or sweep-STOP is in the office at the start
  4    the main checkout is not clean, its HEAD moved (or moved and came back), or it changed during a lane
  5    the commits since --queued-at can move a lane of this sweep (queue it again at the new sha)
  6    the queue did not run a lane (refused, not taken within --wait, no shell, ended at its limit, stopped)
  130  the sweep was interrupted (Ctrl+C); 128 + a signal's number: it was stopped by that signal
A sweep that stops early (3, 4, 6) exits with that code even when a lane before the stop gave no verdict.
status: 0, or 2 when --out is not a sweep's folder.

Profile keys read: measure.counted, measure.records, measure.sweep_skip (globs of changed paths the moved-start
check leaves out, e.g. grader notes; default none), measure.no_verdict_exits (a list of exit codes of
measure.counted that mean "ran, no verdict"; default [2, 3]; [] for none), resource.name, paths.gym, paths.office,
main_branch.
Standard library only.
"""
import argparse
import contextlib
import json
import os
import re
import secrets
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import foundry_profile as fp  # noqa: E402
import rq  # noqa: E402

P = fp.load(__file__)
BEAT = 5         # seconds between touches of <out>/alive
ALIVE_S = 60     # an `alive` older than this means no sweep is running
STOP_WAIT = 20   # seconds rq.py gets to end its job and release its seats once a stop is passed on to it
BADGE = re.compile(r"[A-Za-z]+-\d+")
LANE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*")
WHY = "counted sweep"
SWEEP_ENV = "FOUNDRY_SWEEP"  # in a lane's environment: this sweep's folder (the gym's runner reads it)
CLAIM_S = 300    # a sweep.claim older than this was left by a start that was killed


def say(*a):
    print("sweep:", *a, flush=True)


def refuse(why, rc=2):
    """Say why nothing is done, and give the exit code to return (board.py's refuse, with the sweep's prefix)."""
    say(why)
    return rc


def stamp(t=None):
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(t))


def git(*args):
    """(exit code, stdout) of a git command in the main checkout."""
    try:
        r = subprocess.run(["git", "-C", str(P.main), *args], capture_output=True, text=True, timeout=120)
    except (OSError, subprocess.SubprocessError) as e:
        return 127, str(e)
    return r.returncode, r.stdout if r.returncode == 0 else (r.stdout + r.stderr)


def records():
    rec = P.get("measure.records") or []
    if isinstance(rec, str):
        rec = [rec]
    return [str(r).replace("\\", "/").strip("/") for r in rec if str(r).strip()]


def dirty(allow_records=False):
    """The main checkout's changed paths as git prints them; with allow_records, the run's own records are left out."""
    args = ["status", "--porcelain", "--untracked-files=all"]
    if allow_records and records():
        args += ["--", "."] + [f":(exclude){r}" for r in records()]
    rc, out = git(*args)
    if rc:
        return [f"git status failed: {out.strip()}"]
    return [l for l in out.splitlines() if l.strip()]


def head():
    rc, out = git("rev-parse", "HEAD")
    return out.strip() if rc == 0 else ""


def natural(name):
    return [int(p) if p.isdigit() else p for p in re.split(r"(\d+)", name)]


def known_lanes():
    """Every lane the gym knows: lanes_for.py's list when it has one, else the *.json names under the gym's prereg."""
    gym = P.path("gym")
    try:
        import lanes_for
        fn = getattr(lanes_for, "lane_names", None)
        names = list(fn(gym)) if fn else []
        if names:
            return names
    except (Exception, SystemExit):
        pass
    return sorted((p.stem for p in (gym / "prereg").glob("*.json")), key=natural)


def lanes_without_row(lanes):
    """Those of `lanes` that the gym's lane-inputs.toml has no [lanes.<name>] row for: lanes_for.py can select none of them,
    whatever changed."""
    try:
        import tomllib
        rows = tomllib.loads((P.path("gym") / "lane-inputs.toml").read_text(encoding="utf-8")).get("lanes")
    except (OSError, ValueError):
        rows = None
    return [l for l in lanes if not isinstance(rows, dict) or l not in rows]


def moved_lanes(queued, start):
    """(exit code, the lanes lanes_for.py says the commits queued..start can move, its raw output)."""
    cmd = [sys.executable, str(HERE / "lanes_for.py"), f"{queued}..{start}"]
    for g in P.get("measure.sweep_skip") or []:
        cmd += ["--skip", str(g)]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=300, cwd=str(P.main),
                           env=dict(os.environ, FOUNDRY_ROOT=str(P.main), FOUNDRY_MAIN=str(P.main)))
    except (OSError, subprocess.SubprocessError) as e:
        return 127, [], str(e)
    lanes = [l.split()[0] for l in r.stdout.splitlines() if l.strip() and not l.startswith("#")]
    return r.returncode, lanes, (r.stdout + r.stderr).strip()


# --- the freeze: the office's own functions when office.py has them, else the office file itself ---

def _office_mod():
    try:
        import office
        return office if hasattr(office, "freeze_facts") else None
    except (Exception, SystemExit):
        return None


def main_branch():
    """The shift's branch, named as every Foundry tool names it: office.py's main_branch() when the office has one
    (sweep.py already reaches office.py this way, lazily, for the freeze), else the same rule here: FOUNDRY_MAIN_BRANCH
    stripped, an empty or blank one counting as unset, then the profile file's main_branch, then "main". Never blank
    (a blank variable once overrode the profile with '' and the sweep's last line named a blank branch)."""
    off = _office_mod()
    if off and hasattr(off, "main_branch"):
        try:
            b = str(off.main_branch() or "").strip()
            if b:
                return b
        except Exception:
            pass
    env = (os.environ.get("FOUNDRY_MAIN_BRANCH") or "").strip()
    if env:
        return env
    prof = fp.load(__file__)
    if "FOUNDRY_MAIN_BRANCH" in os.environ and prof.file:  # set but blank: the loader took it as the value; read the file
        try:
            import tomllib
            with open(prof.file, "rb") as fh:
                v = tomllib.load(fh).get("main_branch")
            return (v.strip() if isinstance(v, str) else "") or "main"
        except (OSError, ValueError):
            return "main"
    return str(prof.get("main_branch") or "").strip() or "main"


def freeze_file():
    return rq.office() / "freeze.json"


def freeze_read():
    """The freeze in force as a dict (by, why, lane, at, max_s), or None when it is off. It is read through
    office.py's freeze_facts() when the office has one, so both tools read the file one way; a file that cannot be
    read counts as a freeze in force by "unknown": a tool that cannot tell holds still."""
    off = _office_mod()
    if off:
        try:
            fz = off.freeze_facts(rq.office())
            return {k: fz.get(k) for k in ("by", "why", "lane", "at", "max_s")} if fz.get("on") else None
        except Exception:
            pass
    f = freeze_file()
    if not f.exists():
        return None
    try:
        d = json.loads(f.read_text(encoding="utf-8"))
        if not isinstance(d, dict):
            raise ValueError("not an object")
        return d
    except (OSError, ValueError, RecursionError) as e:  # RecursionError: JSON nested too deep to read
        return {"by": "unknown", "why": f"freeze.json cannot be read ({type(e).__name__})", "lane": None, "at": None,
                "max_s": None}


def read_object(path):
    """The JSON object a file holds, or {} when it is missing, cannot be read or holds something else."""
    try:
        d = json.loads(path.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError, RecursionError):
        return {}


def write_object(path, body):
    """Write a JSON object to a file of the office in one step: a reader sees the old file or the new one."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(body, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    fp.replace_file(tmp, path)


def freeze_sweep():
    """The folder of the sweep that wrote the freeze in force (its `sweep` key), or "". freeze_facts() does not
    carry the key, so this one read is of the file itself."""
    return str(read_object(freeze_file()).get("sweep") or "")


def lock_file():
    """sweep.lock in the office: the sweep that is running, whatever freeze it runs under."""
    return rq.office() / "sweep.lock"


def running_sweep(now=None):
    """What sweep.lock says ({"id", "out", "alive", "at"}) while the sweep it names still touches its `alive` file;
    None when there is no lock or that sweep has stopped touching it (a lock left by a killed sweep is no bar)."""
    d = read_object(lock_file())
    return d if d.get("alive") and touched(Path(str(d["alive"])), now) else None


def claim_file():
    """sweep.claim in the office: held from a sweep's first start check until its lock is written."""
    return rq.office() / "sweep.claim"


def claim_on(now=None):
    """Take sweep.claim (created only if it is not there). False while another start holds a fresh one. One older
    than CLAIM_S was left by a start that was killed, and is taken over."""
    f = claim_file()
    f.parent.mkdir(parents=True, exist_ok=True)
    for _ in range(2):
        try:
            fd = os.open(f, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            try:
                if (time.time() if now is None else now) - f.stat().st_mtime <= CLAIM_S:
                    return False
                f.unlink()
            except OSError:  # gone in between: try once more
                pass
            continue
        except OSError:  # an office that cannot be written is found by the checks that follow
            return True
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(f"{os.getpid()} {stamp()}\n")
        return True
    return False


def claim_off(held):
    """Give the claim back, if this start took it (`held` is cmd_run's one-item list)."""
    if held:
        held.clear()
        try:
            claim_file().unlink()
        except OSError:
            pass


def exit_word(rc):
    """What an exit code that is never a verdict means, or "" for a code a command may give by itself."""
    if rc < 0:
        return f"ended by signal {-rc}"
    if rc == 126:
        return "the command could not be run"
    if rc == 127:
        return "the command was not found"
    if rc > 128:
        return f"ended by signal {rc - 128}, or the shell's own failure"
    if rc == 128:
        return "the shell's own failure"
    return ""


def lock_on(by, out):
    write_object(lock_file(), {"id": by, "out": str(out), "alive": str(Path(out) / "alive"), "at": time.time()})


def lock_off(out):
    """Remove sweep.lock if it still names this sweep's folder."""
    if read_object(lock_file()).get("out") == str(out):
        try:
            lock_file().unlink()
        except OSError:
            pass


def no_verdict_exits():
    """measure.no_verdict_exits: the exit codes of measure.counted that mean the lane's command ran and gave no
    verdict. Default 2 and 3, the scaffolded gym runner's "refused, nothing written" and "the runner failed"."""
    raw = P.get("measure.no_verdict_exits")
    if raw is None:
        return {2, 3}
    if isinstance(raw, (str, int)):
        raw = str(raw).replace(",", " ").split()
    out = set()
    for x in raw:
        try:
            out.add(int(x))
        except (TypeError, ValueError):
            continue
    return out


def reflog_mark():
    """HEAD's reflog as one string, its length and its newest entry: it changes with every commit, reset or
    checkout, so a HEAD that moved and came back is seen."""
    rc, top = git("reflog", "-1", "--format=%H %gs")
    rc2, n = git("rev-list", "--walk-reflogs", "--count", "HEAD")
    return f"{n.strip() if rc2 == 0 else '?'} entries, newest: {top.strip() if rc == 0 else '?'}"


def touched(alive, now=None):
    """True while a sweep touches this `alive` file."""
    now = time.time() if now is None else now
    try:
        return now - alive.stat().st_mtime <= ALIVE_S
    except OSError:
        return False


def alive_fresh(out, now=None):
    """True while the sweep whose folder is `out` touches its `alive` file."""
    return touched(Path(out) / "alive", now)


def freeze_on(by, max_s, out):
    """Write the office's freeze.json in the shape `office.py freeze on` writes, with one more key, `sweep`: this
    sweep's folder, where its `alive` file says whether it still runs. That command takes the manager's signed
    badge line, which a sweep is not given, so the sweep writes the file itself. Returns what it wrote."""
    body = {"by": by, "why": WHY, "lane": None, "at": time.time(), "max_s": int(max_s), "sweep": str(out)}
    # Under the locks `office.py freeze on` and board.py's writes take (the state's, then the office's), with the
    # freeze read once more inside them: a freeze someone else set since the start checks is not written over
    # (None), and no board edit that looked and found no freeze is still on its way to the checkout.
    with office_locks():
        now_fz = freeze_read()
        if now_fz and now_fz.get("by") != by:
            return None
        write_object(freeze_file(), body)
    return body


@contextlib.contextmanager
def office_locks():
    """The state's lock, then the office's own: the order every tool takes them in."""
    d = rq.office()
    with fp.file_lock(d / ".state.lock"), fp.file_lock(d / ".lock"):
        yield


def freeze_is(mine):
    """True while the freeze in force is the one this sweep wrote: the same by, why and at."""
    d = freeze_read()
    return bool(d and mine and all(d.get(k) == mine.get(k) for k in ("by", "why", "at")))


def freeze_off(mine):
    """Turn the freeze off if it is still the one this sweep wrote (`mine`, what freeze_on returned); a freeze the
    sweep did not write is never removed. True when it removed the file."""
    try:
        with fp.file_lock(rq.office() / ".lock"):  # read and removed in one step: never a freeze set in between
            if not freeze_is(mine):
                return False
            freeze_file().unlink()
    except (OSError, fp.LockTimeout):
        return False
    return True


def same_path(a, b):
    """True when two paths name one place, however each is spelled (a link, a junction, a short name on the way)."""
    try:
        return os.path.samefile(a, b)
    except (OSError, ValueError):
        return Path(a).resolve() == Path(b).resolve()


# --- one lane ---

def lane_ran(text, token, code):
    """(started, finished) from a lane's log: whether it holds rq.py's own line for "the command's shell was
    started" and the one for "the command ended by itself with this exit code". Both lines end with the token this
    sweep gave rq.py for the lane and the lane's command never saw, so nothing the command prints passes for them.
    The lane was run only when both are there."""
    lines = text.splitlines()
    return (any(l.endswith(rq.started_line(token)) for l in lines),
            any(l.endswith(rq.finished_line(code, token)) for l in lines))


def queue_word(text, token):
    """rq.py's last own line in a lane's log (its reason, when it did not run the lane), without the marker lines
    and the lines of the seats' release that follow the reason."""
    own = [l.strip() for l in text.splitlines() if l.startswith("rq: ") and not l.endswith(f"[{token}]")
           and " released seat " not in l]
    return own[-1][:300] if own else ""


def stop_child(proc, use_rq, job=None, wait=None):
    """Pass a stop on to the lane in flight; True when rq.py had to be killed, so its seats may still be held.
    rq.py is sent the stop it cleans up after (TERM; on Windows a BREAK to its process group) and given `wait`
    seconds to end its job and release its seats. With no resource the lane's own command is ended, tree and all."""
    wait = STOP_WAIT if wait is None else wait
    if not use_rq:
        rq.end_tree(proc, job)
        return False
    import signal
    try:
        proc.send_signal(signal.CTRL_BREAK_EVENT if os.name == "nt" else signal.SIGTERM)
    except (OSError, ValueError):
        pass
    try:
        proc.wait(timeout=wait)
        return False
    except BaseException:  # it did not end in time (or a second stop came): no more waiting
        pass
    rq.kill_now(proc)
    return True


def run_lane(a, lane, line, out, use_rq, state=None):
    """Run one lane's command, its output in <out>/<lane>.log; (exit code, note). The `alive` file is touched while
    it runs. A stop of the sweep is passed on to the lane (stop_child) before it goes on up; state["killed"] is
    then set when rq.py had to be killed."""
    state = {} if state is None else state
    more = {}
    token = secrets.token_hex(8)
    env = {k: v for k, v in os.environ.items() if k != rq.TOKEN_ENV}
    env[SWEEP_ENV] = str(out)  # the runner leaves the earlier lanes' uncommitted records out of its clean checks
    if use_rq:
        env[rq.TOKEN_ENV] = token  # rq.py ends its `started` and `finished` lines with it; the lane is not given it
        cmd = [sys.executable, str(HERE / "rq.py"), "run", "--id", f"{a.id}-sweep", "--prio", "0", "--all-seats",
               "--max", rq.span(a.max_per_lane), "--job", f"{WHY}: {lane}"]
        if a.wait:
            cmd += ["--wait", rq.span(a.wait)]
        if a.touched:
            cmd += ["--touched", a.touched]
        cmd += ["--", line]
        if os.name == "nt":  # a process group of its own, so a BREAK can be sent to rq.py and what it started
            more["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        cmd = [rq.shell(), "-c", line]
        if os.name != "nt":  # a process group of its own, so a stop can end the command with what it started
            more["start_new_session"] = True
    log = out / f"{lane}.log"
    with open(log, "wb") as f:
        try:
            io = {"cwd": str(P.main), "stdout": f, "stderr": subprocess.STDOUT, "stdin": subprocess.DEVNULL}
            if os.name == "nt" and not use_rq:
                # in its job object before its first instruction (rq.win_start), so a stop ends all it started
                proc, job = rq.win_start(cmd, env, **io)
                start = rq.LAST.get("start") or {}
                state["job_object"] = f"create {start.get('create')}, assign {start.get('assign')}"
            else:
                proc, job = subprocess.Popen(cmd, env=env, **io, **more), None
        except OSError as e:
            return 127, f"not run (cannot start: {e})"
        try:
            beat = 0.0
            while True:
                if time.time() - beat >= BEAT:
                    beat = time.time()
                    (out / "alive").write_text(f"{os.getpid()} {stamp()}\n", encoding="utf-8")
                try:
                    code = proc.wait(timeout=1.0)
                    break
                except subprocess.TimeoutExpired:
                    continue
            if job:
                rq.win_job_end(job, close_only=True)
        except BaseException:
            rq.quiet_signals()
            state["killed"] = stop_child(proc, use_rq, job)
            raise
    note = ""
    if use_rq:
        # rq.py's exit code alone cannot tell (1 is the gym runner's code for a verdict that is not PASS and rq.py's
        # own when it fails; 127 a shell that could not be started; 124 a job ended at its limit): the lane was run
        # only if rq.py started its command and saw it end by itself.
        try:
            text = log.read_text(encoding="utf-8", errors="replace")
        except OSError:
            text = ""
        started, finished = lane_ran(text, token, code)
        if not (started and finished):
            why = ("its command was started and did not end by itself (ended at its limit, or stopped)" if started
                   else "its command was never started")
            word = queue_word(text, token)
            note = f"not run (the queue: exit {code}): {why}" + (f"; the queue's last line: {word}" if word else "")
    return code, note


def tree_change(start, mark=None):
    """What changed in the tree being counted since the sweep started, as lines; [] when nothing did. The run's own
    records are left out. `mark` is HEAD's reflog at the start (reflog_mark): with HEAD where it was and the reflog
    changed, HEAD moved and came back (a commit and a reset), which a look at HEAD alone does not see."""
    now_head = head()
    changed = dirty(allow_records=True)
    if now_head != start:
        changed = [f"HEAD moved from {start[:10]} to {now_head[:10] or '?'}"] + changed
    elif mark is not None:
        now_mark = reflog_mark()
        if now_mark != mark:
            changed = [f"HEAD moved and came back to {start[:10]} (its reflog changed: {now_mark})"] + changed
    return changed


def cmd_run(a):
    held = []  # this start's claim, given back when its lock is written or it ends before that
    try:
        return _run(a, held)
    finally:
        claim_off(held)


def _run(a, held):
    if not BADGE.fullmatch(a.id or ""):
        return refuse(f"--id {a.id!r} is not a badge id (letters, a dash, a number, like MGR-01); the queue id "
                      "<badge id>-sweep is how the office and the board know a counted run")
    counted = str(P.get("measure.counted") or "").strip()
    where = P.file or (P.main / ".foundry" / "foundry.toml")
    if not counted:
        return refuse(f"measure.counted is empty: name the command of one counted run, with <lane>, under [measure] "
                      f"in {where}")
    if "<lane>" not in counted:
        return refuse(f"measure.counted has no <lane> ({counted!r}), so every lane would run the same command; fix it "
                      f"in {where}")
    lanes = a.lanes.replace(",", " ").split() if a.lanes else known_lanes()
    if not lanes:
        return refuse(f"no lanes: the gym at {P.path('gym')} names none yet (no LANES in its run.py, no "
                      "prereg/*.json); give --lanes")
    bad = [l for l in lanes if not LANE.fullmatch(l)]
    if bad or len(set(lanes)) != len(lanes):
        return refuse(f"bad --lanes: {' '.join(bad) if bad else 'a lane is named twice'}")

    # the out folder: inside the main checkout, git-ignored, new
    out = Path(a.out)
    out = out if out.is_absolute() else P.main / out
    out = Path(os.path.normpath(str(out)))
    rel = None
    # as written first (an out/ that is itself a link to another disk stays inside); then both resolved, so a
    # checkout reached under another spelling (a link, a junction, a short name) is still the same checkout
    for o, m in ((out, Path(os.path.normpath(str(P.main)))), (out.resolve(), P.main.resolve())):
        try:
            rel = o.relative_to(m).as_posix()
            break
        except ValueError:
            continue
    if rel is None:
        return refuse(f"--out {a.out} is not inside the main checkout ({P.main})")
    if rel in ("", "."):
        return refuse("--out must be a folder of its own")
    if out.exists():
        return refuse(f"--out {rel} exists already; a sweep's folder is never used twice: give a new name")
    rc, _ = git("check-ignore", "-q", rel + "/source.txt")
    if rc != 0:
        return refuse(f"--out {rel} is not under a git-ignored folder (out/): the sweep's own files would dirty the "
                      "tree it counts and stop it")

    # a pause left on, or made for the sweep that runs now: a sweep started under it would run no lane and exit 0
    stop_file = rq.office() / "sweep-STOP"
    if stop_file.exists():
        return refuse(f"{stop_file} is there: it pauses a sweep before its next lane, so this one would run nothing. Delete the "
                      "file, then start the sweep. Nothing was run or written.", 3)

    # someone else's freeze
    fz = freeze_read()
    if fz and fz.get("by") != a.id:
        since = f", since {stamp(fz['at'])}" if isinstance(fz.get("at"), (int, float)) else ""
        return refuse(f"a freeze is on, by {fz.get('by')} ({fz.get('why')}{since}); a sweep does not start under "
                      f"someone else's freeze. See `{P.tool('office.py')} freeze show`.", 3)
    if not claim_on():
        return refuse(f"another sweep is starting this moment ({claim_file()} is fresh); a second sweep does not start "
                      "beside it. If no sweep is, the file is a killed start's and is taken over after "
                      f"{CLAIM_S // 60} minutes.", 3)
    held.append(True)
    other = running_sweep()
    if other:
        return refuse(f"a sweep is still running: {other.get('id')}'s, in {other.get('out')} (sweep.lock in the "
                      f"office names it and its `alive` file was touched in the last {ALIVE_S} s); a second sweep "
                      f"does not start beside it, whatever freeze is on. See `{P.tool('sweep.py')} status --out "
                      "<its folder>`.", 3)
    if fz and fz.get("why") == WHY and alive_fresh(freeze_sweep() or os.devnull):
        return refuse(f"a sweep under {a.id} is still running (its folder: {freeze_sweep()}; its `alive` file was "
                      f"touched in the last {ALIVE_S} s) and the freeze is its own; a second sweep under the id does "
                      f"not start, and does not take that freeze over. See `{P.tool('sweep.py')} status --out "
                      "<its folder>`.", 3)
    changed = dirty()
    if changed:
        say(f"the main checkout ({P.main}) is not clean; nothing started:")
        print("\n".join(changed), flush=True)
        return 4
    start = head()
    if not start:
        return refuse(f"cannot read HEAD of {P.main}")
    queued = start
    if a.queued_at:
        rc, got = git("rev-parse", "--verify", "--quiet", a.queued_at + "^{commit}")
        if rc != 0 or not got.strip():
            return refuse(f"--queued-at {a.queued_at} is not a commit here")
        queued = got.strip()
    use_rq = P.has_resource()
    out.mkdir(parents=True)
    src = out / "source.txt"
    src.write_text(f"id {a.id}\nqueued_at {queued}\nstarted_at {start}\nstarted {stamp()}\nlanes {' '.join(lanes)}\n"
                   f"resource {P.get('resource.name') if use_rq else 'none'}\n", encoding="utf-8")

    def record(line):
        with open(src, "a", encoding="utf-8") as f:
            f.write(line + "\n")

    if queued != start:
        say(f"queued at {queued[:10]}, starting at {start[:10]}: the main branch moved while the sweep waited")
        lrc, sel, raw = moved_lanes(queued, start)
        record(f"moved_selects {' '.join(sel)}")
        hit = [l for l in lanes if l in sel]
        why = ""
        if lrc != 0:
            why = f"lanes_for.py failed (exit {lrc}), so it cannot be told which lanes moved"
        elif hit:
            why = f"the commits since it was queued can move lane(s) {' '.join(hit)} of this sweep"
        elif no_row := lanes_without_row(lanes):
            why = f"lane(s) {' '.join(no_row)} have no row in lane-inputs.toml, so it cannot be told whether they moved"
        if why:
            say(f"not started: {why}. Queue it again at the new sha ({start[:10]}).")
            if raw:
                print("\n".join(raw.splitlines()[:40]), flush=True)
            record(f"refused: {why} (between {queued} and {start})")
            return 5
        say(f"nothing since {queued[:10]} can move a lane of this sweep")
    if a.check_only:
        say(f"start check passed for {' '.join(lanes)} at {start[:10]}; --check-only, nothing run")
        record(f"ended {stamp()} exit 0 (check only)")
        return 0

    code, done, mine, kept, outcome, state = 0, [], None, None, "", {}
    lanes_to_run = list(lanes)
    no_verdict = no_verdict_exits()
    mark = reflog_mark()
    # the longest the freeze can be needed: each lane's limit, and with a resource each lane's wait in the queue
    max_s = (a.max_per_lane + ((a.wait or 4 * 3600) if use_rq else 0)) * len(lanes)
    rq.on_stop_signals()  # a TERM, HUP or BREAK now ends the sweep through the `finally` below, as an interrupt does
    try:
        (out / "alive").write_text(f"{os.getpid()} {stamp()}\n", encoding="utf-8")
        lock_on(a.id, out)
        claim_off(held)  # the lock stands for this sweep from here on
        if fz and fz.get("why") != WHY:
            kept = fz
            say(f"this id's own freeze is on already ({fz.get('why')}); the sweep runs under it and leaves it on: "
                "it did not write it, so lifting it is yours")
            record(f"freeze_kept by {fz.get('by')} at {fz.get('at')!r}: on before the sweep, not the sweep's to lift")
        else:
            if fz:
                say(f"taking over this id's own freeze, left on since {stamp(fz.get('at'))} by a sweep that no longer runs")
            mine = freeze_on(a.id, max_s, out)
            if mine is None:
                now_fz = freeze_read() or {}
                say(f"a freeze was set by {now_fz.get('by')} ({now_fz.get('why')}) while this sweep made its start "
                    "checks; a sweep does not start under someone else's freeze. Nothing was run.")
                record(f"freeze_lost at the start: one by {now_fz.get('by')} was set meanwhile")
                code, lanes_to_run = 3, []
            else:
                record(f"freeze by {mine['by']} at {mine['at']!r}: written by this sweep, lifted at its end")
                say(f"the freeze is on for {a.id} until the sweep ends")
        if lanes_to_run:
            say(f"counted runs at {start[:10]} for {a.id}: {' '.join(lanes)}"
                + (f" (each through the queue as {a.id}-sweep, prio 0, every seat)" if use_rq else ""))
        for lane in lanes_to_run:
            if stop_file.exists():
                say(f"{stop_file} is there: paused before {lane}")
                break
            if not freeze_is(mine or kept):
                # the freeze the sweep runs under is read again before every lane: without it nothing holds the
                # main checkout still for the lane
                now_fz = freeze_read()
                who = ("it was lifted (freeze.json is gone)" if not now_fz else
                       f"it was replaced by one by {now_fz.get('by')} ({now_fz.get('why')})")
                say(f"the freeze this sweep runs under is no longer {'its own' if mine else 'the one it started under'}: "
                    f"{who}. Stopped before {lane}; {lane} and the lanes after it are not run (that is not a verdict).")
                record(f"freeze_lost before {lane}: {who}")
                code = 3
                break
            changed = tree_change(start, mark)
            if changed:
                say(f"the tree being counted changed before {lane}; stopped. {lane} and the lanes after it are "
                    "not run (that is not a verdict):")
                print("\n".join(changed), flush=True)
                code = 4
                break
            t0 = time.time()
            with open(out / "started.tsv", "a", encoding="utf-8") as f:
                f.write(f"{lane}\t{stamp(t0)}\t{start}\n")
            say(f"{stamp(t0)[11:]} {lane}: {counted.replace('<lane>', lane)}")
            try:
                rc, note = run_lane(a, lane, counted.replace("<lane>", lane), out, use_rq, state)
            finally:
                if state.get("job_object"):  # Windows, no resource: how the lane's command was put in a job object
                    record(f"job_object {lane}: {state.pop('job_object')}")
            t1 = time.time()
            # the tree is read again after every lane: a change during the last lane is found too, and the lane it
            # happened under carries the mark
            not_run = bool(note)
            changed = [] if not_run else tree_change(start, mark)
            # the command ran and ended by itself, with an exit code that says it gave no verdict
            # or with one that is the shell's or a kill's, never a verdict, whatever the profile lists
            word = "" if not_run else exit_word(rc)
            silent = not not_run and (rc in no_verdict or bool(word))
            notes = ([note] if note else []) + ([f"no verdict (exit {rc}{': ' + word if word else ''})"] if silent else [])
            if changed:
                notes.append("tree changed during this lane: " + "; ".join(c.strip() for c in changed))
            note = "; ".join(notes)
            with open(out / "runs.tsv", "a", encoding="utf-8") as f:
                f.write("\t".join([lane, str(rc), stamp(t0), stamp(t1), str(int(t1 - t0))]
                                  + ([note.replace("\t", " ").replace("\n", " ")] if note else [])) + "\n")
            if not_run:
                say(f"{lane}: {note}; stopped. See {rel}/{lane}.log")
                code = 6
                break
            done.append((lane, rc, bool(changed), silent))
            say(f"{stamp(t1)[11:]} {lane} exit {rc} after {rq.span(int(t1 - t0))}"
                + (" (no verdict: its command ran and wrote none; the sweep goes on)" if silent
                   else "" if rc == 0 else " (the sweep goes on; the grader reads the run)"))
            if changed:
                say(f"the tree being counted changed during {lane}; stopped. Its row in runs.tsv carries the note, "
                    "and the lanes after it are not run (that is not a verdict):")
                print("\n".join(changed), flush=True)
                code = 4
                break
        if code == 0 and any(d[3] for d in done):
            code = 1  # nothing stopped the sweep, and a lane gave no verdict
    except BaseException as e:
        rq.quiet_signals()
        stopped = isinstance(e, KeyboardInterrupt) or (isinstance(e, SystemExit) and isinstance(e.code, int)
                                                       and e.code > 128)
        outcome = "interrupted" if stopped else f"failed ({type(e).__name__}: {e})"
        if stopped:
            say("stopped by an interrupt or a signal: the lane in flight was ended and is not run (VOID); "
                "the lanes left are not run")
        raise
    finally:
        rq.quiet_signals()
        if state.get("killed"):
            told = (f"rq.py did not end within {STOP_WAIT} s of the stop and was killed: the seats of "
                    f"{a.id}-sweep may still be held and the lane's command may still be running. See "
                    f"`{P.tool('rq.py')} status`; the manager frees a seat with `{P.tool('rq.py')} force-release "
                    "--by <MGR id> --note \"sweep stopped\" [--seat NAME]`")
            print("sweep: " + told, file=sys.stderr, flush=True)
            record("killed " + told)
        if mine and not freeze_off(mine):
            say("the freeze in force is no longer the one this sweep wrote; it is left as it is")
            record("freeze_left: the freeze in force at the end was not the one this sweep wrote; not removed")
        lock_off(out)
        try:
            (out / "alive").unlink()
        except OSError:
            pass
        record(f"ended {stamp()} " + (outcome or f"exit {code}"))

    def named(rows):
        return ", ".join(f"{l} exit {rc}" + (", the tree changed during it" if ch else "") for l, rc, ch, _ in rows)

    gave, none = [d for d in done if not d[3]], [d for d in done if d[3]]
    say(f"ended, exit {code}: {len(done)} of {len(lanes)} lane(s) run"
        + (f": {len(gave)} gave a verdict" + (f" ({named(gave)})" if gave else "")
           + f", {len(none)} gave no verdict" + (f" ({named(none)})" if none else "") if done else "")
        + (f"; not run: {' '.join(lanes[len(done):])}" if len(done) < len(lanes) else ""))
    recs = " ".join(records()) or "the run's records"
    say(f"the sweep commits nothing. {a.id}: commit the run's records ({recs}) as the run's own commit, before "
        f"anything else touches {main_branch()}. The logs and tables are in {rel}.")
    return code


# --- status ---

def _rows(path):
    try:
        return [l.split("\t") for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]
    except OSError:
        return []


def sweep_facts(out, now=None):
    """What status prints, as a dict: planned, run and not_run [(lane, exit, seconds, note)] (not_run: the rows
    whose note says the queue never ran the lane), flight, alive, left, ended, killed."""
    src = {}
    try:
        for l in (out / "source.txt").read_text(encoding="utf-8").splitlines():
            k, _, v = l.partition(" ")
            src.setdefault(k, v)
    except OSError:
        return None
    planned = src.get("lanes", "").split()
    runs = _rows(out / "runs.tsv")
    started = [r[0] for r in _rows(out / "started.tsv")]
    run_names = [r[0] for r in runs]
    flight = [l for l in started if l not in run_names]
    rows = [(r[0], r[1] if len(r) > 1 else "?", r[4] if len(r) > 4 else "?", r[5] if len(r) > 5 else "") for r in runs]
    return {"id": src.get("id", "?"), "planned": planned, "queued_at": src.get("queued_at", ""),
            "started_at": src.get("started_at", ""), "refused": src.get("refused:", ""), "ended": src.get("ended", ""),
            "killed": src.get("killed", ""),
            "run": [r for r in rows if not r[3].startswith(("not run", "no verdict"))],
            "no_verdict": [r for r in rows if r[3].startswith("no verdict")],
            "not_run": [r for r in rows if r[3].startswith("not run")],
            "flight": flight, "alive": alive_fresh(out, now) and "ended" not in src,
            "left": [l for l in planned if l not in started]}


def cmd_status(a):
    out = Path(a.out)
    out = out if out.is_absolute() else P.main / out
    f = sweep_facts(out)
    if f is None:
        return refuse(f"{a.out} is not a sweep's folder (no source.txt)")
    say(f"{f['id']}: {' '.join(f['planned'])} at {f['started_at'][:10]}"
        + (f" (queued at {f['queued_at'][:10]})" if f["queued_at"] != f["started_at"] else ""))
    if f["refused"]:
        print(f"  refused: {f['refused']}")
    print(f"  run ({len(f['run'])}):" + ("" if f["run"] else " none"))
    for lane, rc, secs, note in f["run"]:
        took = rq.span(int(secs)) if secs.isdigit() else secs
        print(f"    {lane}  exit {rc}  {took}" + (f"  {note}" if note else ""))
    if f["no_verdict"]:
        print(f"  run, with no verdict ({len(f['no_verdict'])}; the command ran and gave none):")
        for lane, rc, secs, note in f["no_verdict"]:
            took = rq.span(int(secs)) if secs.isdigit() else secs
            print(f"    {lane}  exit {rc}  {took}  {note}")
    if f["not_run"]:
        print(f"  not run by the queue ({len(f['not_run'])}; that is not a verdict):")
        for lane, rc, secs, note in f["not_run"]:
            print(f"    {lane}  exit {rc}  {note}")
    for lane in f["flight"]:
        if f["alive"]:
            print(f"  in flight: {lane}")
        else:
            print(f"  in flight: {lane}: no sweep is alive, so it was cut off. VOID: not run")
    print(f"  left ({len(f['left'])}): {' '.join(f['left']) or 'none'}"
          + (" (not run; that is not a verdict)" if f["left"] and not f["alive"] else ""))
    print(f"  the sweep: {'running' if f['alive'] else 'ended ' + f['ended'] if f['ended'] else 'not running, and it wrote no end line'}")
    if f["killed"]:
        print(f"  {f['killed']}")
    return 0


def span_arg(s):
    try:
        v = rq.seconds(s)
    except ValueError as e:
        raise argparse.ArgumentTypeError(str(e))
    if v <= 0:
        raise argparse.ArgumentTypeError(f"{s!r} is no time at all; {rq.UNIT_HINT}")
    return v


def main():
    if fp.handle_version("sweep.py", sys.argv[1:]):
        return 0
    if sys.argv[1:2] == ["selftest"]:
        return fp.run_selftest("sweep.py")
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = p.add_subparsers(dest="cmd_name", required=True)
    r = sub.add_parser("run")
    fp.arguments(r, "--id!", "--out!")
    r.add_argument("--lanes", default="")
    r.add_argument("--queued-at", default="")
    fp.arguments(r, "--check-only?")
    r.add_argument("--max-per-lane", type=span_arg, default=3 * 3600)
    r.add_argument("--wait", type=span_arg, default=0)
    r.add_argument("--touched", default="")
    fp.arguments(sub.add_parser("status"), "--out!")
    a = p.parse_args()
    try:
        return {"run": cmd_run, "status": cmd_status}[a.cmd_name](a)
    except KeyboardInterrupt:
        say("interrupted")
        return 130


if __name__ == "__main__":
    sys.exit(fp.guarded("sweep.py", main))
