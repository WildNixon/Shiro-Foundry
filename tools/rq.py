#!/usr/bin/env python3
"""The crew's resource queue: a fair queue over the seats of the one shared resource (a VM, a GPU, a test device,
a licence). One job holds a seat at a time.

The resource and its seats are named in the profile ([resource] name, seats). The file rq.seats in the office, one
seat per line, overrides the profile's list when present. The first seat (the first of the profile's
resource.seats) uses the office files rq.lock and rq.last; another seat S uses rq.lock.S and rq.last.S.

  rq.py run --id EMP-07 --job "unit tests + lint" --touched "src/app src/core" [--prio 5] [--max 30m] [--wait 4h]
            [--seat NAME | --all-seats] [--exclusive] [--no-prepare] [--enforce-max] -- <command>
      The preferred way. Queues for any free seat, runs the profile's resource.prepare line there (if one is set),
      runs <command> (a shell command line) with the seat's name in the variable resource.seat_env names (default
      FOUNDRY_SEAT), then releases the seat with an rq.last note naming --touched, whatever the command's exit.
      Exits with the command's exit code.
  rq.py take --id EMP-07 --job "..." [--prio 5] [--max 30m] [--wait 4h] [--seat NAME]
      By hand: blocks until this id holds the first seat (or --seat), then prints that seat's rq.last. Work in that
      seat only, and release when done. Exit 6: --wait passed, not taken.
  rq.py release --id EMP-07 --note "what ran" --touched "src/app src/core"
  rq.py leave --id EMP-07              take a waiter out of the queue; its waiting process exits 6 at its next poll
                                       (a hold is freed with release, or force-release by the manager)
  rq.py status [--resource] [--json]   (--resource also runs the profile's resource.status command and prints what
                                       it says: the resource's own health, read without taking a seat; --json
                                       prints one JSON object for other tools, see below)
  rq.py force-release --by MGR-01 --note "why" [--seat NAME]      (the manager only)
  rq.py selftest                       the rules below, on scratch seats in a temp folder

Order: lower --prio first, then first come; a waiter older than 90 minutes ranks at prio 2 (written into the queue so
every waiter agrees), so no one starves. 0 counted runs and their dry runs, 1 the slot-end checks, 2 the critical path
the manager names, 5 everyone else (the default). A `run` waiter takes the first free seat its turn allows; a `take`
waiter takes only its own seat, so it never blocks a `run` waiter behind it. Holds are resource.default_max long
(30 minutes) unless --max says otherwise; status marks a longer hold OVERDUE. A waiter that stops polling for 2
minutes drops out of the queue.

Times carry a unit: --max and --wait take 90s, 30m, 2h or a compound 4h30m, and refuse a bare number (exit 2),
because a bare number means seconds to one tool and minutes to the next, and a "120" meant as two hours becomes a
two-minute hold. A zero time (0s) is refused too (exit 2).

Stopping a `run`: an interrupt (Ctrl+C), TERM or HUP where the platform has them, or on Windows BREAK (Ctrl+Break,
a CTRL_BREAK_EVENT) ends the job with everything it started (every job's shell runs as a process group of its own;
on Windows in a job object), releases the seat with an rq.last note saying so, and exits 130 or 128 + the signal's
number. A stop while `run` still waits takes it out of the queue. A KILL (or Windows' TerminateProcess) cannot be
caught: the job runs on and the seat stays held until the manager's force-release.

Enforcing --max is opt-in: resource.enforce_max = true in the profile, or `run --enforce-max` for one job. When
on, a `run` job (its prepare line included) still going at its --max plus a grace (resource.max_grace, default
"2m") is ended with everything it started (on Windows the job runs in a job object that is ended whole, then
`taskkill /T /F` on the shell's pid; elsewhere the shell's process group gets TERM and, a few seconds later, KILL,
whether or not the shell itself has ended by then), its seat is released with an rq.last note saying it was ended
at its limit, and `run` exits 124. Off, nothing ends a job: a long hold only reads OVERDUE. A `take` hold is never ended.

status --json prints one object: {"resource", "now", "enforce_max", "seats": [{"seat", "holder", "job", "since",
"max", "overdue", "all", "exclusive", "prio", "via"}] (holder null when the seat is free), "queue": the waiters in
order [{"id", "job", "prio", "at", "wants" ("all", "any" or a seat's name), "max", "exclusive"}], "counted":
{"holding": [ids], "waiting": [ids]}}. A counted run or sweep is known by its id, <badge id>-sweep or
<badge id>-counted[-<lane>], the shape the office and the board read. Times are seconds since the epoch.

Exclusive jobs: some jobs cannot share the resource even from different seats (two harnesses that stop programs by
name in one machine stop each other's). resource.exclusive is a regex: a job whose --job text or command matches it
(or that passes --exclusive) is an exclusive job, and only one exclusive job holds a seat at a time; other jobs pass
it in the queue. An empty regex means no such rule.

Whole-resource jobs: `run --all-seats` (counted runs, and runs that must hold every seat because the seats share
state) waits until every seat is free and then holds them all. Behind it, a waiter takes a free seat meanwhile only
when its --max is 30 minutes or less and ends before the last busy seat's hold reaches its --max (a backfill): a
short test job runs while a long job finishes. If the busy job ends early, the whole-resource job can wait up to
30 minutes for the backfill, longer if the backfill overruns its own --max and --max is not enforced (status then
shows it OVERDUE). The command runs in the first seat, with the variable resource.seats_env names (default
FOUNDRY_SEATS) listing every seat held, and release frees them all. A whole-resource job keeps its place: a job
queued within 5 minutes of its own id's release, after the whole-resource job queued, never backfills ahead of it (a
re-queue goes behind it), and once the whole-resource job has waited 60 minutes nothing backfills.

One job per badge: `run` and `take` refuse (exit 3) an id that already waits in the queue or holds a seat, so a
second job can neither replace the first one's queue entry nor be freed by its release. A waiter the manager moved
with rq.requeue.json may take its own place again. A `run` releases only the seats its own process took (a token in
hold.json), never another hold under the same id; `release --id` frees the id's holds. hold.json records `via` (run
or take), and the refusal tells that holder what to do: a `take` holder releases its own hold when its work is done;
a `run` job's hold is never released by hand.

The prepare line (resource.prepare, a shell line; empty = none) runs before each `run` job, in the seat the job
took. It reads FOUNDRY_SEAT and FOUNDRY_SEATS (or the names the profile gives them), FOUNDRY_JOB_ID (this job's id),
FOUNDRY_TOUCHED (this job's --touched), FOUNDRY_LAST_HOLDER (the id that held the seat before), FOUNDRY_LAST_NOTE
(that holder's release note) and FOUNDRY_LAST_TOUCHED (what that holder said it touched), so it can bring the seat
back to a known state: clean what the last holder built, reset a device. Its exit code is printed, not acted on.
`run --no-prepare` skips it.

The shell: commands run as `<shell> -c "<line>"`. The shell is resource.shell when set, else bash from the PATH, else
sh. Exit 2: the project names no shared resource, a usage error, or a fault nothing foresaw (one line;
FOUNDRY_DEBUG=1 prints the traceback). A queue entry or a hold with a missing or wrong-typed field is read with the
default in its place, never a traceback.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import foundry_profile as fp  # noqa: E402

P = fp.load(__file__)
RES = dict(P.get("resource") or {})  # the [resource] table in force; the selftest puts its own in
POLL = 15
STALE = 120
AGE = 90 * 60  # a waiter older than this ranks with the critical path (prio 2), so no one starves
BACKFILL_MAX = 30 * 60  # the longest --max that may backfill a free seat behind a waiting whole-resource job
REQUEUE_GAP = 5 * 60  # a job queued this soon after its id's release is a re-queue: it goes behind a whole-resource waiter
ALL_AGE = 60 * 60  # a whole-resource job that has waited this long gets no more backfills ahead of it
HOLD_TOKEN = None  # set by take(): this process's own holds carry it in hold.json, and run() releases only those
TOUCHED = "touched: "  # the second line of rq.last: what the holder said it touched
RUNNING = "rq: running in seat"  # how the line `run` prints starts, once it holds a seat and starts the job's
#                                  command; sweep.py reads a lane's log for it: with no such line the lane was not run
STARTED = "rq: started"  # the line `run` prints after the job's shell was started (RUNNING is printed before)
FINISHED = "rq: finished exit"  # ... and the one when the command ended by itself, with its exit code. Both end
#                                 with [<token>], the caller's FOUNDRY_RQ_TOKEN (empty when none was given): a job
#                                 that was ended at its limit or stopped has a `started` line and no `finished` one
TOKEN_ENV = "FOUNDRY_RQ_TOKEN"  # read by `run`, taken out of the job's environment
KILL_GRACE = 5  # seconds between TERM and KILL when a job's process group is ended
QUEUED = False  # set by take() once this process has put its own entry in the queue
QUEUE_TOKEN = f"{os.getpid()}-{time.time_ns()}"  # on that entry: a later job of the same badge is not this process's


def office():
    """The crew office, resolved at each call: FOUNDRY_PATHS_OFFICE when set (the selftest sets it), else the
    profile's paths.office under the main checkout. Read here, not only at load, so it takes the profile loader's
    rule too: a blank (whitespace-only) value is unset, a set one loses its padding."""
    env = os.environ.get("FOUNDRY_PATHS_OFFICE")
    if env is not None and fp._blank_is_unset("paths", "office") and not env.strip():
        env = None
    if env:
        p = Path(env.strip())
        return p if p.is_absolute() else P.main / p
    return P.path("office")


def queue_file():
    return office() / "rq.queue.json"


def requeue_file():
    """{id: at}: a waiter the manager moved to a newer copy of this tool keeps its place."""
    return office() / "rq.requeue.json"


def released_file():
    """{id: at}: each id's last release, so a re-queue is known."""
    return office() / "rq.released.json"


def seats_file():
    return office() / "rq.seats"


def seats():
    try:
        ls = [l.strip() for l in seats_file().read_text(encoding="utf-8").splitlines()
              if l.strip() and not l.startswith("#")]
    except (OSError, ValueError):
        ls = []
    if not ls:
        conf = RES.get("seats") or []
        if isinstance(conf, str):
            conf = conf.split(",")
        ls = [str(s).strip() for s in conf if str(s).strip()]
    return ls or ["main"]


def first():
    """The first seat: the first of the profile's resource.seats (office.py reads it the same way). Its office files
    carry no suffix, and `take` asks for it by default."""
    conf = RES.get("seats") or []
    if isinstance(conf, str):
        conf = conf.split(",")
    return next((str(s).strip() for s in conf if str(s).strip()), "main")


def lock_of(seat):
    return office() / ("rq.lock" if seat == first() else "rq.lock." + seat)


def last_of(seat):
    return office() / ("rq.last" if seat == first() else "rq.last." + seat)


_EXCL = {}


def exclusive_re():
    """resource.exclusive compiled, or None when it is empty or not a regex (said once on stderr)."""
    pat = str(RES.get("exclusive") or "")
    if pat not in _EXCL:
        try:
            _EXCL[pat] = re.compile(pat) if pat else None
        except re.error as e:
            print(f"rq: resource.exclusive is not a regex ({e}); no job is exclusive by its text", file=sys.stderr)
            _EXCL[pat] = None
    return _EXCL[pat]


def names_exclusive(text):
    r = exclusive_re()
    return bool(r and r.search(text or ""))


def is_exclusive(e):
    """A queue entry's or a hold's exclusive flag (the key `gui`); an entry without one is decided by its job text."""
    return bool(e["gui"]) if "gui" in e else names_exclusive(e.get("job", ""))


DUR = re.compile(r"(?:(\d+(?:\.\d+)?)h)?(?:(\d+(?:\.\d+)?)m)?(?:(\d+(?:\.\d+)?)s)?")


UNIT_HINT = "write a unit: 90s, 30m, 2h, 4h30m"
# A counted run or sweep by its queue id: <badge id>-sweep or <badge id>-counted[-<lane>] (office.py reads the same
# shape; a dry run's EMP-5-dry-sweep does not match).
COUNTED_ID = re.compile(r"[A-Z]+-\d+-(?:sweep|counted(?:-[0-9A-Z]+)?)", re.I)


def seconds(s):
    """A time with its unit, in seconds: 30m, 2h, 90s, or a compound 4h30m / 1h15m30s. A bare number is refused:
    it is seconds to one reader and minutes to the next."""
    s = str(s).strip().lower()
    m = DUR.fullmatch(s)
    if not s or not m or not any(m.groups()):
        if s.replace(".", "", 1).isdigit():
            raise ValueError(f"{s!r} has no unit; {UNIT_HINT}")
        raise ValueError(f"invalid duration {s!r}; {UNIT_HINT}")
    h, mi, se = (float(x) if x else 0.0 for x in m.groups())
    return int(h * 3600 + mi * 60 + se)


def dur(s):
    """seconds(), for a hold or a wait: a zero length is refused (it used to become 30 minutes without a word)."""
    v = seconds(s)
    if v <= 0:
        raise ValueError(f"{str(s).strip()!r} is no time at all: a hold or a wait is longer than zero; {UNIT_HINT}")
    return v


def dur_arg(s):
    """dur() for argparse, so the refusal prints its own words (exit 2)."""
    try:
        return dur(s)
    except ValueError as e:
        raise argparse.ArgumentTypeError(str(e))


def span(sec):
    """Seconds as a time with units: 5400 -> 1h30m, 90 -> 1m30s, 0 -> 0s."""
    sec = int(sec)
    h, m, s = sec // 3600, sec % 3600 // 60, sec % 60
    return "".join(f"{v}{u}" for v, u in ((h, "h"), (m, "m"), (s, "s")) if v) or "0s"


_SAID = set()


def _profile_time(key, default):
    """A time from the [resource] table; one that cannot be read is said once on stderr and the default stands."""
    raw = RES.get(key)
    if raw is None or raw == "":
        return seconds(default)
    try:
        return seconds(raw)
    except ValueError as e:
        if key not in _SAID:
            _SAID.add(key)
            print(f"rq: resource.{key} in the profile: {e}; using {default}", file=sys.stderr)
        return seconds(default)


def default_max():
    return _profile_time("default_max", "30m") or 1800


def max_grace():
    """How long past its --max an enforced job may still run (resource.max_grace, default 2m; 0s is allowed)."""
    return _profile_time("max_grace", "2m")


def enforcing(a=None):
    """True when --max is enforced: resource.enforce_max in the profile, or this run's --enforce-max."""
    v = RES.get("enforce_max")
    return bool(getattr(a, "enforce_max", False) or v is True or str(v).strip().lower() in ("1", "true", "yes", "on"))


def cmd_line(cmd):
    """The shell line for `run -- <cmd>`. One argument is a shell line as written (`-- "a && b"`); several are
    quoted word by word, so `-- sh -c 'a && b'` reaches sh with its script whole (a plain join gave sh -c only the
    first word)."""
    import shlex
    if len(cmd) == 1:
        return cmd[0]
    if not (len(cmd) >= 3 and cmd[1] == "-c") and any(re.search(r"&&|\|\||;|\|", w) for w in cmd):
        print("rq: warning: several words after --, and one holds a shell operator; each word is quoted, so the "
              "operator is not run. Quote the whole chain as one word, or queue `-- sh <file>`.",
              file=sys.stderr, flush=True)
    return shlex.join(cmd)


def hhmm(t):
    return time.strftime("%H:%M", time.localtime(t))


def me():
    """This tool's command line, as a message should print it."""
    return P.tool("rq.py")


_DEFER = 0       # > 0 while this process is inside the queue's mutex or starts a job's shell (run_line): a stop
                 # signal's exception waits for its end
_PENDING = None  # the exception of a stop signal that arrived meanwhile; raised as the mutex is left


def _leave_mutex():
    """One mutex level left (or a shell started): raise the stop that arrived inside it, now that the mutex's folder is gone and the
    queue file is whole."""
    global _DEFER, _PENDING
    _DEFER = max(0, _DEFER - 1)
    if _DEFER == 0 and _PENDING is not None:
        pending, _PENDING = _PENDING, None
        raise pending


MUTEX = "rq.mutex.lock"  # the queue's mutex, a lock file in the office (foundry_profile.file_lock)


class Mutex:
    """The queue's mutex (the file rq.mutex.lock in the office). One left by a process that is gone is taken over
    at once (the file names its process); one whose process runs is waited for. A stop signal that arrives while
    this process holds it, or is taking or leaving it, is held back until it is left: raised in the middle, it
    would leave the file behind or the queue's bookkeeping half done (an entry written and not yet known as this
    process's own)."""

    def __enter__(self):
        global _DEFER
        _DEFER += 1
        try:
            self.lock = fp.file_lock(office() / MUTEX, poll=0.05)
            self.lock.__enter__()
            return self
        except fp.LockTimeout as e:
            why = f"rq: the queue's mutex is stuck ({e}); ask the manager"
        except BaseException:
            _leave_mutex()
            raise
        _leave_mutex()
        raise SystemExit(why)

    def __exit__(self, *exc):
        try:
            self.lock.__exit__(None, None, None)
        except OSError:
            pass
        _leave_mutex()


def num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and v == v and 0 <= v < 1e11


def mended(e):
    """A queue entry with every field the queue reads, or None when it names no one or nothing says when it last
    polled. One without `at` waits since its last beat (its next poll writes that down); a prio, a limit or a job of
    the wrong kind gets the default."""
    if not isinstance(e, dict) or not isinstance(e.get("id"), str) or not e["id"]:
        return None
    beat = e.get("beat") if num(e.get("beat")) else e.get("at")
    if not num(beat):
        return None
    prio = e.get("prio")
    if isinstance(prio, str) and re.fullmatch(r"\s*-?\d{1,6}\s*", prio):
        prio = int(prio)
    ranks = num(prio) or (isinstance(prio, (int, float)) and num(-prio))  # --prio -1 goes before 0
    e = {**e, "beat": beat, "at": e.get("at") if num(e.get("at")) else beat, "prio": prio if ranks else 5}
    if not isinstance(e.get("job"), str):
        e["job"] = "?" if e.get("job") is None else str(e["job"])
    if e.get("max") is not None and not num(e["max"]):
        e["max"] = None
    if "lane" in e and not isinstance(e["lane"], str):
        e.pop("lane")
    return e


def read_table(f):
    """A {id: time} file of the queue's; {} when it is missing or damaged. Values that are no time are left out."""
    try:
        doc = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {k: v for k, v in doc.items() if num(v)} if isinstance(doc, dict) else {}


def read_queue():
    try:
        q = json.loads(queue_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [e for e in map(mended, q) if e] if isinstance(q, list) else []


def write_queue(q):
    fp.atomic_write(queue_file(), json.dumps(q, indent=1))


def holder(seat=None):
    seat = seat or first()
    lk = lock_of(seat)
    if not lk.is_dir():
        return None
    h = {"id": (lk / "holder").read_text(encoding="utf-8", errors="replace").strip() if (lk / "holder").exists() else "?",
         "lane": seat}
    try:
        doc = json.loads((lk / "hold.json").read_text(encoding="utf-8"))
        h.update({k: v for k, v in doc.items() if k not in ("id", "job", "token", "via") or isinstance(v, str)}
                 if isinstance(doc, dict) else {})
    except (OSError, ValueError):
        pass
    if not num(h.get("since")):
        h["since"] = lk.stat().st_mtime
    if "max" in h and not num(h["max"]):
        h.pop("max")
    return h


def live(q, now):
    # Ageing is written into the entry itself, so every waiter (whatever copy of this file it started with) reads the
    # same order from the queue file.
    for e in q:
        if now - e["at"] > AGE and e["prio"] > 2:
            e["prio"] = 2
    return sorted((e for e in q if now - e["beat"] <= STALE), key=lambda e: (e["prio"], e["at"]))


def allocate(q, now=None):
    """Hand the free seats to the waiters in queue order: a `run` waiter (any) takes the first free seat, preferring a
    seat other than the first so a `take` waiter behind it can still take the first; a `take` waiter only its own
    seat. Behind a waiting whole-resource job, only a backfill that ends before the busy seats free (by their holds'
    --max) takes a seat."""
    now = time.time() if now is None else now
    every, one = seats(), first()
    free = [s for s in every if not lock_of(s).is_dir()]
    excl_busy = any(is_exclusive(holder(s) or {}) for s in every if lock_of(s).is_dir())
    got = {}
    until = None  # set once a whole-resource job waits: the time the last busy seat's hold reaches its --max
    all_at = None  # when that whole-resource job queued
    for e in q:
        if not free:
            break
        if e.get("all"):
            if until is None and len(free) == len(every):
                got[e["id"]] = "*"
                free = []
                continue
            if until is None:
                ends = [(h.get("since") or now) + (h.get("max") or 1800) for h in (holder(s) for s in every) if h]
                until = max(ends) if ends else now
                all_at = e["at"]
            continue  # it waits for the whole resource; the waiters behind it may only backfill
        if until is not None and (now - all_at > ALL_AGE or (e.get("requeued") and e["at"] >= all_at)):
            # a job re-queued right after its own release goes behind the whole-resource job, and one that has
            # waited ALL_AGE gets no more backfills, so a chain of short jobs cannot keep it waiting
            continue
        if until is not None and not (e.get("max") and e["max"] <= BACKFILL_MAX and now + e["max"] <= until):
            # an entry with no --max recorded, one past BACKFILL_MAX, or one that would outlast the busy seats'
            # holds waits. --max is enforced only when the project turns that on, so the cap bounds how long a
            # backfill can delay the whole-resource job once the seats free
            continue
        if excl_busy and is_exclusive(e):
            continue
        if e.get("any"):
            pick = next((s for s in free if s != one), free[0])
        else:
            want = e.get("lane", one)
            pick = want if want in free else None
        if pick:
            got[e["id"]] = pick
            free.remove(pick)
            excl_busy = excl_busy or is_exclusive(e)
    return got


def own_entry(e, who):
    """Is this queue entry the one this process put there? By its token as well as the badge's id: after `leave` the badge may
    queue again while the first process still waits out its poll. An entry with no token was queued before tokens were."""
    return e["id"] == who and e.get("token", QUEUE_TOKEN) == QUEUE_TOKEN


def take(a, any_seat=False, via="take"):
    t0 = time.time()
    one = first()
    seat_req = getattr(a, "seat", None) or one
    if seat_req not in seats():
        print(f"rq: seat {seat_req} is not one of the seats ({', '.join(seats())})")
        return 3, None
    excl = bool(getattr(a, "exclusive", False)
                or names_exclusive(a.job + " " + " ".join(getattr(a, "cmd", None) or [])))
    seat_env = str(RES.get("seat_env") or "FOUNDRY_SEAT")
    global HOLD_TOKEN, QUEUED
    with Mutex():
        rq = read_table(requeue_file())
        waiting = next((e for e in live(read_queue(), t0) if e["id"] == a.id), None)
        holds = held_seat(a.id)
        # One job per badge: a second job under one id would replace the first one's queue entry, and its release
        # would free the first one's seat under a running job. Refuse the second. A waiter the manager moved
        # (rq.requeue.json) may retake its own queue place, never a second hold.
        if holds or (waiting and a.id not in rq):
            if holds:
                h = holder(holds) or {}
                head = (f"rq: {a.id} holds seat {holds} ({h.get('job', '?')}). One queue job per badge, so this "
                        "job is refused. ")
                release = (f"`{me()} release --id {a.id} --note \"what ran\"` (a `take` holder always "
                           "releases its own hold when its work is done)")
                wait = ("wait for it to end; it releases its own seat. Never `release` a `run` job's hold while the job "
                        "may still run: that frees its seat under the job. If its process is gone, ask the manager "
                        "to force-release it")
                # say what this holder must do, by how its hold was taken (hold.json "via")
                if h.get("via") == "take":
                    print(head + "That hold is a `take`: your own manual work on the seat. Finish that work, then free "
                          f"the seat yourself with {release}, and run this job again.", flush=True)
                elif h.get("via") == "run":
                    print(head + "That hold is a `run` job: " + wait + ". Then run this job again.", flush=True)
                else:
                    print(head + "Its hold.json does not say how it was taken. If it is your own "
                          f"`take` and your manual work on it is done, free it yourself with {release}. If it is a "
                          "`run` job, or you are not sure, " + wait + ". Then run this job again.", flush=True)
            else:
                print(f"rq: {a.id} already waits in the queue ({waiting.get('job', '?')}). One queue job per badge: "
                      f"wait for it, or take it out with `{me()} leave --id {a.id}`, then run again. A waiter "
                      "whose process died drops out 2 minutes after its last poll.", flush=True)
            return 3, None
        q = [e for e in read_queue() if e["id"] != a.id]
        at = rq.pop(a.id, t0)
        if at != t0:
            requeue_file().write_text(json.dumps(rq), encoding="utf-8")
        e = {"id": a.id, "job": a.job, "prio": a.prio, "at": at, "beat": t0, "gui": excl, "max": a.max,
             "token": QUEUE_TOKEN}
        if requeued(a.id, t0):
            e["requeued"] = True
        if getattr(a, "all_seats", False):
            e["all"] = True
        elif any_seat:
            e["any"] = True
        else:
            e["lane"] = seat_req
        q.append(e)
        write_queue(q)
        QUEUED = True
    how = "every seat" if e.get("all") else ("any seat" if any_seat else "seat " + seat_req)
    print(f"rq: {a.id} queued at {hhmm(t0)} (prio {a.prio}, {how}"
          f"{', exclusive: one at a time across seats' if excl else ''}): {a.job}", flush=True)
    polled = None  # when this waiter last polled
    while True:
        now = time.time()
        with Mutex():
            raw = read_queue()
            # This waiter is alive: its own beat is renewed before anyone is judged by theirs. And a poll that
            # comes later than STALE after the one before it means this host slept (a suspend, a clock set
            # forward): every waiter's beat is as old for the same reason, so each gets a new one and one more
            # STALE to show it still polls. Otherwise the first to wake would drop the whole queue, itself included.
            slept = polled is not None and now - polled > STALE
            for e in raw:
                if slept or own_entry(e, a.id):
                    e["beat"] = now
            if slept:
                print(f"rq: {a.id} polled {brief(now - polled)} after its last poll (the host slept, or its clock "
                      "was set forward); every waiter keeps its place", flush=True)
            polled = now
            q = live(raw, now)
            mine = next((e for e in q if own_entry(e, a.id)), None)
            if mine is None:
                print(f"rq: {a.id} is out of the queue (rq.py leave, or it stopped polling); run it again if "
                      "it is still wanted", flush=True)
                return 6, None
            seat = allocate(q, now).get(a.id)
            # the first seat keeps one more rule: a `run` waiter takes it only at the queue's head while a `take`
            # waiter for it stands ahead (a whole-resource entry is not such a waiter; allocate() already rules on
            # backfill behind it)
            if seat == one and q[0]["id"] != a.id and any(not x.get("any") and not x.get("all")
                                                         and x.get("lane", one) == one
                                                         for x in q[:q.index(mine)]):
                seat = None
            if seat:
                held = seats() if seat == "*" else [seat]
                HOLD_TOKEN = f"{os.getpid()}-{int(now * 1000)}"
                for s in held:
                    lk = lock_of(s)
                    lk.mkdir()
                    (lk / "holder").write_text(a.id + "\n", encoding="utf-8")
                    (lk / "hold.json").write_text(json.dumps(
                        {"id": a.id, "job": a.job, "since": now, "max": a.max, "lane": s, "gui": excl,
                         "all": len(held) > 1, "prio": a.prio, "token": HOLD_TOKEN, "via": via}),
                        encoding="utf-8")
                write_queue([e for e in q if e["id"] != a.id])
                seat = held[0]
                last = last_of(seat)
                print(f"rq: {a.id} holds seat{'s ' + ', '.join(held) if len(held) > 1 else ' ' + seat} "
                      f"({seat_env}={seat}) from {hhmm(now)} for up to {brief(a.max)} "
                      f"(waited {brief(now - t0)}). {last.name}:", flush=True)
                print(last.read_text(encoding="utf-8", errors="replace") if last.exists() else "(none)", flush=True)
                return 0, seat
            write_queue(q)
        if now - t0 > a.wait:
            with Mutex():
                write_queue([e for e in read_queue() if not own_entry(e, a.id)])
            print(f"rq: {a.id} not taken within {brief(a.wait)}; left the queue", flush=True)
            return 6, None
        time.sleep(POLL)


def read_released():
    return read_table(released_file())


def requeued(who, t0):
    """True when `who` released a seat within REQUEUE_GAP before t0 (its new job is a re-queue)."""
    at = read_released().get(who)
    return isinstance(at, (int, float)) and 0 <= t0 - at <= REQUEUE_GAP


def note_release(who, at):
    with Mutex():
        rel = {k: v for k, v in read_released().items() if isinstance(v, (int, float)) and at - v <= REQUEUE_GAP}
        rel[who] = at
        fp.atomic_write(released_file(), json.dumps(rel))


def held_seat(who):
    return next((s for s in seats() if (holder(s) or {}).get("id") == who), None)


def do_release(who, note, touched_arg, token=None):
    """Free who's holds; with a token (run's own release), only the holds this process took."""
    held = [s for s in seats() if (holder(s) or {}).get("id") == who
            and (token is None or (holder(s) or {}).get("token") == token)]
    if not held:
        print(f"rq: {who} holds no seat" + (" taken by this process (force-released?)" if token else ""))
        return 3
    for seat in held:      # a whole-resource hold (--all-seats) frees every seat it holds
        release_seat(who, seat, note, touched_arg)
    note_release(who, time.time())
    return 0


def last_parts(seat):
    """(holder id, note line, touched) from the seat's rq.last; three empty strings when there is none."""
    last = last_of(seat)
    try:
        lines = last.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return "", "", ""
    note = lines[0] if lines else ""
    line = next((l for l in lines if l.startswith(TOUCHED)), "")
    return note.split(" ")[0], note, line[len(TOUCHED):].strip()


def release_seat(who, seat, note, touched_arg):
    last = last_of(seat)
    touched = touched_arg or "none"
    # A hold that touched nothing ("none ...") leaves the previous holder's note still to act on: carry it.
    if touched.startswith("none") and last.exists():
        prev_id, _, left = last_parts(seat)
        if left and not left.startswith("none"):
            touched = f"{left} (carried from {prev_id}'s hold; {touched})"
    last.write_text(f"{who} {hhmm(time.time())} released seat {seat} after: {note}\n"
                    f"{TOUCHED}{touched}\n", encoding="utf-8")
    shutil.rmtree(lock_of(seat))
    print(f"rq: {who} released seat {seat} at {hhmm(time.time())}")


def release(a):
    return do_release(a.id, a.note, a.touched)


def leave(a):
    """Take a waiter out of the queue. Its waiting process finds itself gone at its next poll and exits 6, so nobody
    has to kill it and wait out STALE."""
    with Mutex():
        q = read_queue()
        mine = [e for e in q if e["id"] == a.id]
        if mine:
            write_queue([e for e in q if e["id"] != a.id])
    if not mine:
        held = held_seat(a.id)
        print(f"rq: {a.id} is not waiting" + (f"; it holds seat {held}: free it with release (or the manager's "
                                                 "force-release)" if held else ""))
        return 3
    print(f"rq: {a.id} left the queue at {hhmm(time.time())}" + (f" ({a.note})" if a.note else "") +
          "; its waiting process exits 6 within a poll")
    return 0


def shell():
    """The shell that runs a job's command line: resource.shell when set, else bash from the PATH, else sh. On
    Windows a bash.exe in the system folder or in a WindowsApps folder is skipped (each is a launcher for another
    system, WSL, not a shell here), and the bash that ships beside git is tried before sh."""
    conf = str(RES.get("shell") or "").strip()
    if conf:
        return conf
    skip = None
    if os.name == "nt":
        skip = os.path.normcase(os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32"))
    exts = [""] + ([e for e in os.environ.get("PATHEXT", ".EXE").split(os.pathsep) if e] if os.name == "nt" else [])

    def on_path(name):
        for d in os.environ.get("PATH", "").split(os.pathsep):
            nd = os.path.normcase(os.path.normpath(d)) if d else ""
            if not d or (skip and (nd == skip or os.path.basename(nd) == "windowsapps")):
                continue
            for ext in exts:
                c = os.path.join(d, name + ext)
                if os.path.isfile(c) and (os.name == "nt" or os.access(c, os.X_OK)):
                    return c
        return None

    found = on_path("bash")
    if not found and os.name == "nt":
        git = on_path("git")
        for parent in (Path(git).resolve().parents if git else []):
            for cand in (parent / "bin" / "bash.exe", parent / "usr" / "bin" / "bash.exe"):
                if cand.is_file():
                    return str(cand)
    return found or on_path("sh") or "bash"


def win_job_end(job, close_only=False):
    try:
        _ctypes, k = _k32()
        if not close_only:
            k.TerminateJobObject(job, 124)
        k.CloseHandle(job)
    except Exception:
        pass


DIAG_ENV = "FOUNDRY_RQ_DIAG"  # when set, `run` prints `rq-diag:` lines: how its job was started and ended
LAST = {}  # this process's last job: "start" (how the shell was put in a job object) and "end" (how it was ended)


def diag(msg):
    if os.environ.get(DIAG_ENV):
        print("rq-diag: " + str(msg)[:215], flush=True)


def diag_end(when):
    end = LAST.get("end") or {}
    diag(f"end {when}: {end.get('way')}")
    diag(f"end {when}: found under the shell before the kill: {end.get('tree')}")
    diag(f"end {when}: still alive 3 s after the kill: {end.get('alive')}")


def _k32():
    """(ctypes, kernel32) with the argument and result types of every call used here."""
    import ctypes
    from ctypes import wintypes
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    H, D, B = wintypes.HANDLE, wintypes.DWORD, wintypes.BOOL
    for name, res, args in (
            ("CreateJobObjectW", H, [ctypes.c_void_p, wintypes.LPCWSTR]),
            ("AssignProcessToJobObject", B, [H, H]),
            ("TerminateJobObject", B, [H, wintypes.UINT]),
            ("IsProcessInJob", B, [H, H, ctypes.POINTER(B)]),
            ("GetCurrentProcess", H, []),
            ("CloseHandle", B, [H]),
            ("CreateToolhelp32Snapshot", H, [D, D]),
            ("Process32FirstW", B, [H, ctypes.c_void_p]),
            ("Process32NextW", B, [H, ctypes.c_void_p]),
            ("Thread32First", B, [H, ctypes.c_void_p]),
            ("Thread32Next", B, [H, ctypes.c_void_p]),
            ("OpenProcess", H, [D, B, D]),
            ("OpenThread", H, [D, B, D]),
            ("ResumeThread", D, [H]),
            ("TerminateProcess", B, [H, wintypes.UINT]),
            ("GetProcessTimes", B, [H] + [ctypes.c_void_p] * 4),
            ("WaitForSingleObject", D, [H, D])):
        f = getattr(k, name)
        f.restype, f.argtypes = res, args
    return ctypes, k


def win_in_job():
    """True when this process is itself in a job object (a CI runner's, say), False when not, None when unknown."""
    try:
        ctypes, k = _k32()
        from ctypes import wintypes
        inside = wintypes.BOOL()
        if not k.IsProcessInJob(k.GetCurrentProcess(), None, ctypes.byref(inside)):
            return None
        return bool(inside.value)
    except Exception:
        return None


def win_resume(proc):
    """Let a process started suspended run; how it was done, or "" when it could not be."""
    try:
        import ctypes
        from ctypes import wintypes
        nt = ctypes.WinDLL("ntdll")
        nt.NtResumeProcess.restype, nt.NtResumeProcess.argtypes = ctypes.c_long, [wintypes.HANDLE]
        if nt.NtResumeProcess(int(proc._handle)) == 0:
            return "NtResumeProcess"
    except Exception:
        pass
    try:  # the documented way: each of the process's threads
        ctypes, k = _k32()
        from ctypes import wintypes

        class THREADENTRY32(ctypes.Structure):
            _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ThreadID", wintypes.DWORD),
                        ("th32OwnerProcessID", wintypes.DWORD), ("tpBasePri", wintypes.LONG),
                        ("tpDeltaPri", wintypes.LONG), ("dwFlags", wintypes.DWORD)]

        snap = k.CreateToolhelp32Snapshot(0x4, 0)  # TH32CS_SNAPTHREAD
        if not snap or snap == ctypes.c_void_p(-1).value:
            return ""
        n = 0
        try:
            e = THREADENTRY32()
            e.dwSize = ctypes.sizeof(e)
            more = k.Thread32First(snap, ctypes.byref(e))
            while more:
                if e.th32OwnerProcessID == proc.pid:
                    th = k.OpenThread(0x2, False, e.th32ThreadID)  # THREAD_SUSPEND_RESUME
                    if th:
                        if k.ResumeThread(th) != 0xFFFFFFFF:
                            n += 1
                        k.CloseHandle(th)
                more = k.Thread32Next(snap, ctypes.byref(e))
        finally:
            k.CloseHandle(snap)
        return f"ResumeThread on {n} thread(s)" if n else ""
    except Exception:
        return ""


def win_start(args, env, **more):
    """Windows: start a job's shell inside a job object of its own; (the Popen, the job's handle or None).

    The shell is started suspended, put in the job and only then let run, so everything it starts is in the job
    from its first instruction. Assigning the job after the start loses a race with a shell that is a launcher: the
    bash.exe in Git's bin folder starts the real bash as a child at once, and a child started before
    the assignment is outside the job; ending the job then ends the launcher alone, and with the launcher gone no
    walk of parent ids from its pid finds the rest. When no job can be made or the shell cannot be put in it
    (LAST["start"] says which call failed, with its error code), the shell runs without one and end_tree ends the
    tree by walking it. `more` goes to Popen as it is (cwd, stdout, stderr, stdin)."""
    info = {"in_job": win_in_job(), "create": None, "assign": None, "resume": None}
    LAST["start"] = info
    job = k = ctypes = None
    if os.environ.get("FOUNDRY_RQ_NO_JOB"):  # for the selftest: the path taken when no job object can be had
        info["create"] = "not tried (FOUNDRY_RQ_NO_JOB is set)"
    else:
        try:
            ctypes, k = _k32()
            job = k.CreateJobObjectW(None, None)
            info["create"] = "ok" if job else f"failed, error {ctypes.get_last_error()}"
        except Exception as e:
            info["create"], job = f"failed, {type(e).__name__}: {e}", None
    if not job:
        # no job object: a process group of its own instead, so end_tree can send the whole group a BREAK (a walk of
        # parent ids alone misses what a shell's child started and left: its parent's pid is gone by then)
        info["group"] = True
        return subprocess.Popen(args, env=env, creationflags=subprocess.CREATE_NEW_PROCESS_GROUP, **more), None
    try:
        proc = subprocess.Popen(args, env=env, creationflags=0x4, **more)  # CREATE_SUSPENDED
    except BaseException:
        k.CloseHandle(job)
        raise
    try:
        ok = k.AssignProcessToJobObject(job, int(proc._handle))
        info["assign"] = "ok" if ok else f"failed, error {ctypes.get_last_error()}"
    except Exception as e:
        ok, info["assign"] = False, f"failed, {type(e).__name__}: {e}"
    if not ok:
        k.CloseHandle(job)
        job = None  # the shell runs outside a job (and in rq's own process group): end_tree walks its tree
    info["resume"] = win_resume(proc)
    if not info["resume"]:
        kill_now(proc)
        if job:
            k.CloseHandle(job)
        raise OSError("the shell was started suspended and could not be let run")
    return proc, job


def win_tree(proc):
    """Windows: every process whose chain of parents leads to proc, from one snapshot of the process list, each
    opened at once: [{"pid", "exe", "handle"}]. The open handle keeps the pid from being given to another process,
    so ending by handle later ends this process and no other. A process that says its parent is one of ours and was
    created before the shell is left out (its parent's pid was used again). Never raises."""
    out = []
    try:
        ctypes, k = _k32()
        from ctypes import wintypes

        class PROCESSENTRY32W(ctypes.Structure):
            _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD),
                        ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", wintypes.DWORD),
                        ("cntThreads", wintypes.DWORD), ("th32ParentProcessID", wintypes.DWORD),
                        ("pcPriClassBase", wintypes.LONG), ("dwFlags", wintypes.DWORD),
                        ("szExeFile", wintypes.WCHAR * 260)]

        def created(handle):
            t = [wintypes.FILETIME() for _ in range(4)]
            if not k.GetProcessTimes(handle, *[ctypes.byref(x) for x in t]):
                return None
            return (t[0].dwHighDateTime << 32) | t[0].dwLowDateTime

        snap = k.CreateToolhelp32Snapshot(0x2, 0)  # TH32CS_SNAPPROCESS
        if not snap or snap == ctypes.c_void_p(-1).value:
            return out
        kids = {}
        try:
            e = PROCESSENTRY32W()
            e.dwSize = ctypes.sizeof(e)
            more = k.Process32FirstW(snap, ctypes.byref(e))
            while more:
                kids.setdefault(e.th32ParentProcessID, []).append((e.th32ProcessID, e.szExeFile))
                more = k.Process32NextW(snap, ctypes.byref(e))
        finally:
            k.CloseHandle(snap)
        born = created(int(proc._handle))
        todo, seen = [proc.pid], {proc.pid, 0}
        while todo:
            for pid, exe in kids.get(todo.pop(), []):
                if pid in seen:
                    continue
                seen.add(pid)
                # PROCESS_TERMINATE | SYNCHRONIZE | PROCESS_QUERY_LIMITED_INFORMATION
                h = k.OpenProcess(0x1 | 0x100000 | 0x1000, False, pid)
                if not h:
                    continue
                when = created(h)
                if born is not None and when is not None and when < born:
                    k.CloseHandle(h)
                    continue
                out.append({"pid": pid, "exe": exe, "handle": h})
                todo.append(pid)
    except Exception:
        pass
    return out


def ended_through():
    """How the last job of this process was ended, for the rq.last note."""
    end = LAST.get("end")
    if not end:
        return "no job of it was running"
    return "ended through " + end["way"] + (f"; still alive afterwards: pid {', '.join(map(str, end['alive']))}"
                                            if end.get("alive") else "")


def end_tree(proc, job=None):
    """End a job's shell and everything it started. On Windows: the processes under the shell are listed first
    (win_tree), then the job object is ended (when there is one), then `taskkill /T /F` on the shell's pid, then
    every listed process by its handle; the job object alone is not relied on. Elsewhere: the process group the
    shell leads (run_line starts every job's shell as one). LAST["end"] says which way was used. Never raises."""
    try:
        if os.name == "nt":
            tree = win_tree(proc)  # before anything is ended: once the shell is gone its children have no parent to find
            start = LAST.get("start") or {}
            if job:
                way = "its job object"
                win_job_end(job)
            else:
                why = next((f"{c}: {start[c]}" for c in ("create", "assign") if start.get(c) not in (None, "ok")), "none made")
                way = f"no job object ({why})"
                if start.get("group") and proc.poll() is None:
                    # the shell leads a process group of its own: a BREAK reaches every process in it, whoever its
                    # parent was. This process ignores BREAK meanwhile, should the console hand it one as well.
                    import signal
                    try:
                        was = signal.signal(signal.SIGBREAK, signal.SIG_IGN)
                    except (OSError, ValueError, RuntimeError):
                        was = None
                    try:
                        os.kill(proc.pid, signal.CTRL_BREAK_EVENT)
                        way += ", a BREAK to the shell's process group"
                        time.sleep(1.0)
                    except OSError:
                        pass
                    finally:
                        if was is not None:
                            try:
                                signal.signal(signal.SIGBREAK, was)
                            except (OSError, ValueError, RuntimeError):
                                pass
            way += f", then a walk of the {len(tree)} process(es) found under the shell (pid {proc.pid})"
            LAST["end"] = {"way": way, "tree": [f"{t['pid']}:{t['exe']}" for t in tree], "alive": []}
            try:
                subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True, timeout=30,
                               stdin=subprocess.DEVNULL)
            except (OSError, subprocess.SubprocessError):
                pass
            try:
                _ctypes, k = _k32()
                for t in tree:
                    k.TerminateProcess(t["handle"], 124)
                for t in tree:
                    if k.WaitForSingleObject(t["handle"], 3000) != 0:  # 0: the process has ended
                        LAST["end"]["alive"].append(t["pid"])
                    k.CloseHandle(t["handle"])
            except Exception:
                pass
        else:
            LAST["end"] = {"way": "its process group (TERM, then KILL)", "tree": [], "alive": []}
            import signal
            # TERM to the group, then KILL to the group after the grace whether or not the shell itself has ended: a
            # child that ignores TERM must not outlive the seat. The KILL is left out only when the group is seen
            # empty first.
            gone = False
            try:
                os.killpg(proc.pid, signal.SIGTERM)
                end = time.time() + KILL_GRACE
                while time.time() < end:
                    proc.poll()  # reap the shell, so an ended shell does not keep the group looking alive
                    os.killpg(proc.pid, 0)
                    time.sleep(0.1)
            except ProcessLookupError:
                gone = True
            except OSError:
                pass
            if not gone:
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except OSError:  # ProcessLookupError among them: the group ended in the meantime
                    pass
    except (OSError, subprocess.SubprocessError):
        pass
    try:
        proc.wait(timeout=5)
    except (OSError, subprocess.SubprocessError):
        kill_now(proc)


def kill_now(proc):
    """Kill a child and wait a moment for its end; what cannot be killed is left, never an error."""
    try:
        proc.kill()
        proc.wait(timeout=10)
    except (OSError, subprocess.SubprocessError):
        pass


def stop_signals():
    """The signals that ask this process to stop, beyond the keyboard's interrupt, on this platform: TERM and HUP
    where the platform has them, and on Windows BREAK (Ctrl+Break, or a CTRL_BREAK_EVENT sent to the process group:
    the one stop a Windows process can be sent and still clean up after)."""
    import signal
    names = ("SIGBREAK", "SIGTERM") if os.name == "nt" else ("SIGTERM", "SIGHUP")
    return [getattr(signal, n) for n in names if hasattr(signal, n)]


def quiet_signals():
    """Ignore the keyboard's interrupt and every stop signal from here on, so a second one cannot cut a cleanup
    (a seat's release, a freeze's lift) short. Never raises."""
    import signal
    for sig in [signal.SIGINT] + stop_signals():
        try:
            signal.signal(sig, signal.SIG_IGN)
        except (OSError, ValueError, RuntimeError):
            pass


def on_stop_signals():
    """Make a stop signal end this process the way an exception does, so every `finally` runs: TERM, HUP or BREAK
    raises SystemExit(128 + the signal's number), the keyboard's interrupt raises KeyboardInterrupt as ever. The
    first one to arrive turns the others off (quiet_signals). Outside the main thread nothing is installed."""
    import signal

    def stop(signum, _frame):
        global _PENDING
        quiet_signals()
        exc = KeyboardInterrupt() if signum == signal.SIGINT else SystemExit(128 + signum)
        if _DEFER > 0:
            _PENDING = exc  # inside the queue's mutex, or starting a shell: raised at its end (_leave_mutex)
            diag(f"stop signal {signum} held back until the mutex is left or the shell is started")
            return
        diag(f"stop signal {signum} raised at once")
        raise exc

    for sig in [signal.SIGINT] + stop_signals():
        try:
            signal.signal(sig, stop)
        except (OSError, ValueError, RuntimeError):
            pass


def started_line(token):
    """The line `run` prints once the job's shell has been started (the Popen succeeded)."""
    return f"{STARTED} [{token}]"


def finished_line(code, token):
    """The line `run` prints when the job's command ended by itself, with its own exit code."""
    return f"{FINISHED} {code} [{token}]"


def brief(sec):
    """A length for a status line: whole minutes, and seconds below one minute (45 s, not 0 min)."""
    sec = int(sec)
    return f"{sec // 60} min" if sec >= 60 else f"{max(sec, 0)} s"


def run_line(sh, line, env, deadline=None, said=None):
    """Run one shell line; (exit code, ended at its limit). The line runs as its own process group (a session of its
    own; on Windows a job object), so it can be ended with everything it started. With no deadline nothing ends it
    but a stop of this process. With one, it is ended, tree and all, when the deadline passes: the exit code is then
    124. An interrupt or a stop signal that reaches this process ends the line, tree and all, before it is passed
    on. (A line in a session of its own does not get the terminal's Ctrl+C itself: this process gets it and ends
    the line.) `said` is printed once the shell has been started, and not when it could not be. A stop that arrives
    while the shell is being started waits until this process knows it: raised in the middle, it would release the
    seat and leave the job running."""
    global _DEFER
    _DEFER += 1
    try:
        if os.name == "nt":
            proc, job = win_start([sh, "-c", line], env)
            diag(f"start rq={os.getpid()} shell={proc.pid} {LAST.get('start')}")
        else:
            proc, job = subprocess.Popen([sh, "-c", line], env=env, start_new_session=True), None
    except BaseException:
        _leave_mutex()
        raise
    try:
        _leave_mutex()  # a stop that waited is raised here, where the job is ended with it
        if said:  # in one write, its newline with it: the job already prints to the same place
            print(said + "\n", end="", flush=True)
        while True:
            left = 1.0 if deadline is None else deadline - time.time()
            if left <= 0:
                end_tree(proc, job)
                diag_end("at the limit")
                return 124, True
            try:
                code = proc.wait(timeout=min(left, 1.0))
                if job:
                    win_job_end(job, close_only=True)
                return code, False
            except subprocess.TimeoutExpired:
                continue
    except BaseException:  # an interrupt of this process must not leave the job running
        quiet_signals()
        end_tree(proc, job)
        diag_end("after a stop")
        raise


def drop_own(who):
    """After a stop while queueing: take this process's own queue entry out and free the holds it took. Never
    raises; what it could not do, it says."""
    diag(f"drop_own: queued={QUEUED} hold_token={HOLD_TOKEN} mutex_there={(office() / MUTEX).exists()}")
    if QUEUED:
        try:
            with Mutex():
                write_queue([e for e in read_queue() if not own_entry(e, who)])
        except (Exception, SystemExit) as e:
            # the mutex could not be had (another process holds it, or left it behind): the entry must still go,
            # or this id reads as waiting for two more minutes; the write is one atomic replace
            print(f"rq: {who}: the queue's mutex could not be had while leaving the queue ({type(e).__name__}: {e}); "
                  "leaving it without", flush=True)
            try:
                write_queue([e for e in read_queue() if not own_entry(e, who)])
            except (Exception, SystemExit) as e2:
                print(f"rq: {who} is still in the queue ({type(e2).__name__}: {e2}); it drops out 2 minutes after "
                      f"its last poll, or take it out with `{me()} leave --id {who}`", flush=True)
    try:
        if HOLD_TOKEN and any((holder(s) or {}).get("token") == HOLD_TOKEN for s in seats()):
            do_release(who, "stopped before its job started", "", token=HOLD_TOKEN)
    except (Exception, SystemExit) as e:
        print(f"rq: {who}: could not release its hold after the stop ({type(e).__name__}: {e}); the manager frees it "
              "with force-release", flush=True)
    diag(f"drop_own done: in the queue now: {[e.get('id') for e in read_queue()]}")


def run(a):
    if not a.cmd:
        print("rq: run needs a command after --")
        return 2
    on_stop_signals()  # a TERM, HUP or BREAK now ends the job and releases the seat, as an interrupt does
    try:
        rc, seat = take(a, any_seat=not a.seat, via="run")
    except BaseException:
        quiet_signals()
        drop_own(a.id)
        raise
    if rc:
        return rc
    code, ended, deadline, cut_by = 1, False, None, ""
    try:  # from here the seat is held: whatever happens, the `finally` releases it
        if enforcing(a):
            grace = max_grace()
            deadline = ((holder(seat) or {}).get("since") or time.time()) + a.max + grace
            print(f"rq: --max is enforced: the job is ended at {time.strftime('%H:%M:%S', time.localtime(deadline))} "
                  f"({span(a.max)} plus {span(grace)} grace) if it still runs", flush=True)
        prev_id, prev_note, prev_touched = last_parts(seat)
        env = dict(os.environ)
        # the caller's token marks this run's own `started` and `finished` lines; the job is not given it, so
        # nothing the job prints can pass for them
        token = env.pop(TOKEN_ENV, "")
        env[str(RES.get("seat_env") or "FOUNDRY_SEAT")] = seat
        env[str(RES.get("seats_env") or "FOUNDRY_SEATS")] = ",".join(
            s for s in seats() if (holder(s) or {}).get("id") == a.id)
        prepare = str(RES.get("prepare") or "").strip()
        sh = shell()
        if prepare and not a.no_prepare:
            print(f"rq: preparing seat {seat}: {prepare}", flush=True)
            prc, ended = run_line(sh, prepare, dict(
                env, FOUNDRY_JOB_ID=a.id, FOUNDRY_TOUCHED=a.touched, FOUNDRY_LAST_HOLDER=prev_id,
                FOUNDRY_LAST_NOTE=prev_note, FOUNDRY_LAST_TOUCHED=prev_touched), deadline)
            if prc and not ended:
                print(f"rq: the prepare line exited {prc}; the job runs all the same", flush=True)
        if ended:
            code = 124
        else:
            line = cmd_line(a.cmd)
            print(f"{RUNNING} {seat}: {line}", flush=True)
            code, ended = run_line(sh, line, env, deadline, said=started_line(token))
            if not ended and 0 <= code <= 255:
                print(finished_line(code, token) + "\n", end="", flush=True)
        if ended:
            print(f"rq: {a.id}'s job was still running at its limit ({span(a.max)} plus {span(max_grace())} grace) "
                  "and was ended with what it started; exit 124. A counted run it was in is VOID: not run.", flush=True)
    except OSError as e:
        print(f"rq: cannot start the shell ({e}); set resource.shell in the profile", flush=True)
        code = 127
    except (KeyboardInterrupt, SystemExit) as e:
        quiet_signals()
        if isinstance(e, SystemExit) and not (isinstance(e.code, int) and e.code > 128):
            raise  # not a stop signal's exit (the queue's own refusal, say): the note below carries the exit code
        sig = e.code - 128 if isinstance(e, SystemExit) else 0
        cut_by = f"signal {sig}" if sig else "an interrupt"
        code = 128 + sig if sig else 130
        print(f"rq: {a.id}'s job was stopped by {cut_by} sent to the queue; it was ended and its seat is released. "
              "A counted run it was in is VOID: not run.", flush=True)
        raise
    finally:
        quiet_signals()
        # A code outside 0..255 is a platform status (the host shut down, the job was interrupted), not the command's
        # own exit: the run was cut off, and a counted run it was in is VOID: not run.
        cut = f" = 0x{code & 0xFFFFFFFF:08X}: killed, not finished (host shutdown or reboot?)" if not 0 <= code <= 255 else ""
        if ended:
            note = (f"{a.job} (ended at its limit: still running at --max {span(a.max)} plus {span(max_grace())} "
                    f"grace; exit 124; what it left in the seat is unknown; {ended_through()})")
        elif cut_by:
            note = (f"{a.job} (stopped by {cut_by} sent to the queue; what it left in the seat is unknown; "
                    f"{ended_through()})")
        else:
            note = f"{a.job} (exit {code}{cut})"
        do_release(a.id, note, a.touched, token=HOLD_TOKEN)
    return code


def force_release(a):
    if not a.by.startswith("MGR-"):
        print("rq: only the manager force-releases")
        return 3
    seat = a.seat or first()
    h = holder(seat)
    if h is None:
        print(f"rq: seat {seat} is free")
        return 1
    last_of(seat).write_text(f"{a.by} {hhmm(time.time())} force-released {h['id']}'s hold on seat {seat} "
                             f"({h.get('job', '?')}): {a.note}\n{TOUCHED}unknown; prepare the seat as after an "
                             f"unknown holder\n", encoding="utf-8")
    shutil.rmtree(lock_of(seat))
    print(f"rq: {a.by} force-released {h['id']}'s hold on seat {seat}")
    return 0


def resource_status():
    """What the profile's resource.status command prints, or one line saying why there is nothing to print."""
    cmd = str(RES.get("status") or "").strip()
    if not cmd:
        return "no status command is configured (resource.status in the profile)"
    try:
        r = subprocess.run([shell(), "-c", cmd], capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.SubprocessError) as e:
        return f"unknown (the status command did not finish: {type(e).__name__})"
    out = (r.stdout + r.stderr).strip()
    return (out or "(no output)") + ("" if r.returncode == 0 else f"\n(the status command exited {r.returncode})")


def status_facts(now=None):
    """What status --json prints: the seats, the waiters in order, and the counted runs holding or waiting."""
    now = time.time() if now is None else now
    out = {"resource": str(RES.get("name") or ""), "now": now, "enforce_max": enforcing(), "seats": [], "queue": [],
           "counted": {"holding": [], "waiting": []}}
    for seat in seats():
        h = holder(seat)
        if h is None:
            out["seats"].append({"seat": seat, "holder": None})
            continue
        since, mx = h.get("since", now), h.get("max", 1800) or 1800
        out["seats"].append({"seat": seat, "holder": h["id"], "job": h.get("job", ""), "since": since, "max": mx,
                             "overdue": now - since > mx, "all": bool(h.get("all")), "exclusive": is_exclusive(h),
                             "prio": h.get("prio"), "via": h.get("via")})
        if COUNTED_ID.fullmatch(str(h["id"])) and h["id"] not in out["counted"]["holding"]:
            out["counted"]["holding"].append(h["id"])
    for e in live(read_queue(), now):
        out["queue"].append({"id": e["id"], "job": e.get("job", ""), "prio": e["prio"], "at": e["at"],
                             "wants": "all" if e.get("all") else "any" if e.get("any") else e.get("lane", first()),
                             "max": e.get("max"), "exclusive": is_exclusive(e)})
        if COUNTED_ID.fullmatch(str(e["id"])) and e["id"] not in out["counted"]["waiting"]:
            out["counted"]["waiting"].append(e["id"])
    return out


def status(a):
    now = time.time()
    if getattr(a, "json", False):
        facts = status_facts(now)
        if getattr(a, "resource", False):
            facts["resource_status"] = resource_status()
        print(json.dumps(facts, indent=1))
        return 0
    for seat in seats():
        h = holder(seat)
        if h is None:
            print(f"seat {seat}: free")
            continue
        age, mx = now - h.get("since", now), h.get("max", 1800) or 1800
        flag = "OVERDUE" if age > mx else "ok"
        print(f"seat {seat}: {h['id']} since {hhmm(h.get('since', now))} ({brief(age)} of {brief(mx)}, {flag}"
              f"{', exclusive' if is_exclusive(h) else ''}{', ALL SEATS' if h.get('all') else ''}): {h.get('job', '?')}")
    q = live(read_queue(), now)
    print(f"queue: {len(q)} waiting")
    for i, e in enumerate(q, 1):
        how = ("every seat" if e.get("all") else "any seat" if e.get("any") else "seat " + e.get("lane", first())) + \
              (", exclusive" if is_exclusive(e) else "")
        print(f"  {i}. {e['id']} prio {e['prio']} since {hhmm(e['at'])} ({how}): {e['job']}")
    for seat in seats():
        last = last_of(seat)
        if last.exists():
            print(f"{last.name}: " + last.read_text(encoding="utf-8", errors="replace").strip().replace("\n", " | "))
    if getattr(a, "resource", False):
        print(f"{RES.get('name') or 'resource'}: {resource_status()}")
    return 0


def main():
    if fp.handle_version("rq.py", sys.argv[1:]):
        return 0
    if sys.argv[1:2] == ["selftest"]:
        return fp.run_selftest("rq.py")
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = p.add_subparsers(dest="cmd_name", required=True)
    for name in ("take", "run"):
        t = sub.add_parser(name)
        fp.arguments(t, "--id!", "--job!")
        t.add_argument("--prio", type=int, default=5)
        t.add_argument("--max", type=dur_arg, default=default_max())
        t.add_argument("--wait", type=dur_arg, default=4 * 3600)
        fp.arguments(t, "--seat", "--exclusive?")
        if name == "run":
            fp.arguments(t, "--all-seats?")
            t.add_argument("--touched", default="")
            fp.arguments(t, "--no-prepare?", "--enforce-max?")
            t.add_argument("cmd", nargs=argparse.REMAINDER)
    r = sub.add_parser("release")
    fp.arguments(r, "--id!", "--note!")
    r.add_argument("--touched", default="")
    fp.arguments(sub.add_parser("force-release"), "--by!", "--note!", "--seat")
    fp.arguments(sub.add_parser("status"), "--resource?", "--json?")
    lv = sub.add_parser("leave")
    fp.arguments(lv, "--id!")
    lv.add_argument("--note", default="")
    a = p.parse_args()  # before the next check: --help answers in a project with no resource too
    if not P.has_resource():
        where = P.file or (P.main / ".foundry" / "foundry.toml")
        print(f"rq: this project names no shared resource, so there is nothing to queue for; name one under "
              f"[resource] (name, seats) in {where}")
        return 2
    if a.cmd_name == "run" and a.cmd and a.cmd[0] == "--":
        a.cmd = a.cmd[1:]
    try:
        return dispatch(a)
    except KeyboardInterrupt:
        # the cleanup has run by now (run's `finally` ended the job and released the seat): the documented exit,
        # not a traceback
        quiet_signals()
        print("rq: interrupted", flush=True)
        return 130
    except Exception as e:  # noqa: BLE001 - the last resort (the cleanup has run by now): one line, not a traceback
        if os.environ.get("FOUNDRY_DEBUG") == "1":
            raise
        print(f"rq: {a.cmd_name} failed: {type(e).__name__}: {' '.join(str(e).split())[:300]} (office "
              f"{office().as_posix()}; FOUNDRY_DEBUG=1 prints the traceback)", file=sys.stderr)
        return 2


def dispatch(a):
    if a.cmd_name == "take":
        on_stop_signals()  # a stop while it waits takes its entry out of the queue, as `run` does
        try:
            return take(a)[0]
        except BaseException:
            quiet_signals()
            drop_own(a.id)
            raise
    return {"run": run, "release": release, "force-release": force_release, "status": status, "leave": leave}[a.cmd_name](a)


if __name__ == "__main__":
    sys.exit(main())
