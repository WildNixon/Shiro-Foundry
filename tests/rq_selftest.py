#!/usr/bin/env python3
"""rq.py's own cases: `python tests/rq_selftest.py`, or `python tools/rq.py selftest`."""
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True  # nothing is written outside the temp folder, a .pyc included
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import foundry_profile as fp  # noqa: E402
import rq  # noqa: E402
from rq import (  # noqa: E402
    AGE, ALL_AGE, BACKFILL_MAX, FINISHED, MUTEX, P, REQUEUE_GAP, RUNNING, STALE, STARTED, UNIT_HINT, allocate,
    brief, cmd_line, default_max, do_release, dur, enforcing, finished_line, force_release, last_of, last_parts,
    leave, live, lock_of, max_grace, names_exclusive, note_release, office, queue_file, read_queue,
    read_released, released_file, requeue_file, requeued, seats, seats_file, shell, span, started_line,
    status_facts, take, win_in_job, write_queue
)


@fp.env_kept()
def selftest():
    """The queue's rules on scratch seats (a, b) in a temp office; nothing in the project's office is read or
    written, and the project's own resource commands are not run."""
    import tempfile
    import types
    keep_res, keep_token = rq.RES, rq.HOLD_TOKEN
    tmp = Path(tempfile.mkdtemp(prefix="foundry-rq-selftest-"))
    cases, diags = fp.Cases("rq"), []
    expect, skipped = cases.expect, cases.skipped

    def diag_case(case, cond, child_out, **facts):
        """When a case failed: what a reader of the CI annotation needs, one short line each."""
        if cond:
            return
        if not diags:
            diags.append("python " + " ".join(sys.version.split()))
            diags.append(f"sys.executable={sys.executable}")
            diags.append(f"realpath={os.path.realpath(sys.executable)}")
            diags.append(f"sys._base_executable={getattr(sys, '_base_executable', None)}")
            diags.append(f"selftest pid={os.getpid()} in a job object: {win_in_job() if os.name == 'nt' else 'n/a'}; "
                         f"shell={shell()}")
        diags.append(f"[{case}] " + "; ".join(f"{k}={v}" for k, v in facts.items()))
        lines = [l.strip() for l in str(child_out).splitlines() if l.strip()]
        for l in lines:
            if l.startswith("rq-diag: "):
                diags.append(f"[{case}] {l[9:]}")
        for l in [x for x in lines if not x.startswith("rq-diag: ")][-3:]:
            diags.append(f"[{case}] the child's last lines: {l}")

    def hold(seat, who, age, limit=7200, **facts):
        """A seat held by someone else's job, taken this many seconds ago."""
        lock_of(seat).mkdir()
        (lock_of(seat) / "hold.json").write_text(json.dumps({"id": who, "since": now - age, "max": limit, **facts}),
                                                 encoding="utf-8")

    def stopped(proc, sig, limit):
        """Send a running `run` a stop signal; (sent, its exit code or a word saying it had to be killed)."""
        try:
            proc.send_signal(sig)
            sent = True
        except OSError:
            sent = False
        try:
            return sent, proc.wait(timeout=limit)
        except subprocess.TimeoutExpired:
            proc.kill()
            return sent, f"still running {limit} s after the signal"

    def until(cond, limit):
        end = time.time() + limit
        while time.time() < end and not cond():
            time.sleep(0.1)
        return cond()

    def text_of(path):
        try:
            return path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return ""
    try:
        os.environ["FOUNDRY_PATHS_OFFICE"] = str(tmp)
        rq.RES = {"name": "bench", "seats": ["a", "y", "z"], "seat_env": "FOUNDRY_SEAT", "seats_env": "FOUNDRY_SEATS",
               "prepare": "", "exclusive": "", "status": "", "default_max": "30m", "shell": keep_res.get("shell", "")}
        if os.name == "nt" and not rq.RES["shell"]:
            # the WSL launcher in a WindowsApps folder, first on the PATH, is no shell; the next bash is
            keep_path = os.environ.get("PATH", "")
            stub, real = tmp / "Microsoft" / "WindowsApps", tmp / "Git" / "usr" / "bin"
            for d in (stub, real):
                d.mkdir(parents=True)
                (d / "bash.exe").write_bytes(b"")
            try:
                os.environ["PATH"] = os.pathsep.join([str(stub), str(real), keep_path])
                got = shell()
            finally:
                os.environ["PATH"] = keep_path
            expect("shell() skips a bash.exe in a WindowsApps folder (the WSL launcher) for the next bash on the PATH",
                   os.path.normcase(os.path.dirname(got)) == os.path.normcase(str(real)), got)
        else:
            skipped.append("shell() and a WindowsApps bash: not Windows, or resource.shell is set")
        expect("the office is the temp folder while FOUNDRY_PATHS_OFFICE names it", office() == tmp, office())
        got = []
        for val in ("   ", f"  {tmp}  "):  # the profile loader's rule for a blank or padded paths override
            os.environ["FOUNDRY_PATHS_OFFICE"] = val
            got.append(office())
        os.environ["FOUNDRY_PATHS_OFFICE"] = str(tmp)
        expect("a whitespace-only FOUNDRY_PATHS_OFFICE is unset (the profile's office, never the main checkout), and a "
               "padded one loses its padding", got == [P.path("office"), tmp] and got[0] != P.main, got)
        expect("without rq.seats the profile's resource.seats are the seats", seats() == ["a", "y", "z"], seats())
        seats_file().write_text("# scratch seats\na\nb\n", encoding="utf-8")
        expect("rq.seats in the office overrides the profile's list", seats() == ["a", "b"], seats())
        expect("the first seat's files carry no suffix; another seat's carry its name",
               (lock_of("a").name, last_of("a").name, lock_of("b").name, last_of("b").name)
               == ("rq.lock", "rq.last", "rq.lock.b", "rq.last.b"))
        now = time.time()
        hold("b", "EMP-L", 600)  # a long job holds b for 2 h; a is free
        whole = {"id": "EMP-A", "job": "counted G2", "prio": 5, "at": now - 900, "beat": now, "all": True, "max": 7200}
        short = {"id": "EMP-X", "job": "unit tests", "prio": 5, "at": now - 60, "beat": now, "any": True, "max": 1200}
        expect("a short job queued behind a whole-resource job backfills the free seat",
               allocate([whole, dict(short)], now).get("EMP-X") == "a")
        expect("a job whose --max is past the backfill cap does not backfill",
               "EMP-X" not in allocate([whole, dict(short, max=BACKFILL_MAX + 60)], now))
        expect("a job that would outlast the busy seat's hold does not backfill",
               "EMP-X" not in allocate([dict(whole), dict(short)], now + 7200 - 600 - 600))
        expect("a short job re-queued right after its own release does not backfill ahead of the whole-resource job",
               "EMP-X" not in allocate([whole, dict(short, requeued=True)], now))
        expect("a re-queue that was already waiting before the whole-resource job queued still backfills",
               allocate([whole, dict(short, requeued=True, at=now - 1000)], now).get("EMP-X") == "a")
        expect("after ALL_AGE of waiting, nothing backfills ahead of the whole-resource job",
               "EMP-X" not in allocate([dict(whole, at=now - ALL_AGE - 60), dict(short)], now))
        shutil.rmtree(lock_of("b"))
        expect("with every seat free the whole-resource job takes them all",
               allocate([whole, dict(short)], now) == {"EMP-A": "*"})
        note_release("EMP-OLD", now - REQUEUE_GAP - 60)
        note_release("EMP-X", now - 30)
        expect("a job queued within REQUEUE_GAP of its id's release is a re-queue; another id's is not",
               requeued("EMP-X", now) and not requeued("EMP-Y", now) and not requeued("EMP-OLD", now))
        expect("the release record drops entries older than REQUEUE_GAP",
               "EMP-OLD" not in read_released() and "EMP-X" in read_released())

        # the order: prio, then arrival; ageing to prio 2; a silent waiter drops out
        q = [{"id": "EMP-1", "prio": 5, "at": now - 100, "beat": now}, {"id": "EMP-2", "prio": 0, "at": now - 10, "beat": now},
             {"id": "EMP-3", "prio": 5, "at": now - 200, "beat": now}, {"id": "EMP-4", "prio": 5, "at": now - AGE - 5, "beat": now},
             {"id": "EMP-5", "prio": 1, "at": now - 300, "beat": now - STALE - 5}]
        expect("order is prio then arrival, a waiter past 90 minutes ranks at prio 2, a silent one drops out",
               [e["id"] for e in live(q, now)] == ["EMP-2", "EMP-4", "EMP-3", "EMP-1"] and q[3]["prio"] == 2,
               [e["id"] for e in live(q, now)])
        a1 = {"id": "EMP-1", "prio": 5, "at": now - 100, "beat": now, "any": True, "max": 1200, "job": "t"}
        t1 = {"id": "EMP-2", "prio": 5, "at": now - 50, "beat": now, "lane": "a", "max": 1200, "job": "t"}
        expect("a `run` waiter prefers a seat other than the first, so a `take` waiter behind it gets the first",
               allocate([a1, t1], now) == {"EMP-1": "b", "EMP-2": "a"}, allocate([a1, t1], now))

        # the wiring, through take() and do_release() themselves (no hand-set `requeued`, no direct note_release),
        # as `run` queues (any seat): a job that takes and releases b, then re-queues behind a whole-resource waiter,
        # is held back; another id queued the same way still backfills. Here the busy seat is a and the free one b;
        # a later case frees a instead, so a backfill on the first seat behind the whole-resource waiter is pinned too.
        for f in (queue_file(), released_file()):
            f.unlink(missing_ok=True)
        job = lambda who, **kw: types.SimpleNamespace(**{**dict(  # noqa: E731
            id=who, job="unit tests", prio=5, max=1200, wait=0, seat=None, exclusive=False, cmd=None), **kw})
        rc, seat = take(job("EMP-X"), any_seat=True, via="run")
        expect("take() on free scratch seats gives EMP-X seat b", (rc, seat) == (0, "b"), (rc, seat))
        rc, seat = take(job("EMP-X"), any_seat=True, via="run")
        expect("one job per id: a second take() under an id that holds a seat is refused (exit 3)",
               (rc, seat) == (3, None) and not lock_of("a").is_dir(), (rc, seat))
        rc = do_release("EMP-X", "unit tests", "src/app")
        expect("do_release() frees b, records EMP-X's release time and writes rq.last.b with the touched note",
               rc == 0 and not lock_of("b").is_dir() and requeued("EMP-X", time.time())
               and last_parts("b")[0] == "EMP-X" and last_parts("b")[2] == "src/app", (rc, read_released(), last_parts("b")))
        now = time.time()
        hold("a", "EMP-L", 600)  # a long job holds a; a whole-resource job waits; b is free
        write_queue([dict(whole, at=now - 900, beat=now)])
        rc, seat = take(job("EMP-X"), any_seat=True, via="run")
        expect("take() of EMP-X re-queued after its own do_release() does not backfill b ahead of the whole-resource job",
               rc == 6 and seat is None and not lock_of("b").is_dir(), (rc, seat))
        rc, seat = take(job("EMP-Y"), any_seat=True, via="run")
        expect("take() of another id queued the same way still backfills b", (rc, seat) == (0, "b"), (rc, seat))
        do_release("EMP-Y", "unit tests", "none")
        expect("a release that touched nothing carries the previous holder's touched note",
               last_parts("b")[2].startswith("src/app (carried from EMP-X's hold"), last_parts("b"))

        # a free, b held long, a whole-resource job waiting ahead: a short job (another id) takes a
        shutil.rmtree(lock_of("a"))
        now = time.time()
        hold("b", "EMP-L", 600)
        write_queue([dict(whole, at=now - 900, beat=now)])
        rc, seat = take(job("EMP-Z"), any_seat=True, via="run")
        expect("take() of a short job behind a whole-resource waiter backfills the first seat when it is the free one",
               (rc, seat) == (0, "a"), (rc, seat))
        do_release("EMP-Z", "unit tests", "none")
        shutil.rmtree(lock_of("b"))
        queue_file().unlink(missing_ok=True)

        # one job per id, a waiter: an id that waits is refused; the manager's requeue lets it take its place again
        now = time.time()
        write_queue([{"id": "EMP-W", "job": "first", "prio": 5, "at": now - 30, "beat": now, "lane": "nowhere", "max": 600}])
        rc, seat = take(job("EMP-W"), any_seat=True, via="run")
        expect("one job per id: take() under an id that waits in the queue is refused (exit 3)",
               (rc, seat) == (3, None) and read_queue()[0]["job"] == "first", (rc, seat))
        requeue_file().write_text(json.dumps({"EMP-W": now - 30}), encoding="utf-8")
        rc, seat = take(job("EMP-W"), any_seat=True, via="run")
        expect("a waiter the manager moved (rq.requeue.json) takes its own place again",
               rc == 0 and seat == "b" and "EMP-W" not in json.loads(requeue_file().read_text(encoding="utf-8")), (rc, seat))
        do_release("EMP-W", "moved", "none")
        rc, seat = take(job("EMP-W", seat="nowhere"))
        expect("take() refuses a seat that is not listed (exit 3)", (rc, seat) == (3, None), (rc, seat))

        # exclusive jobs: by the profile's regex, by the flag, and no rule when the regex is empty
        now = time.time()
        gjob = dict(short, id="EMP-G", job="dev run G6")
        hold("a", "EMP-H", 0, 1800, job="dev run G5")
        expect("with resource.exclusive empty, two jobs naming G5 and G6 hold seats at the same time",
               allocate([dict(gjob)], now).get("EMP-G") == "b", allocate([dict(gjob)], now))
        rq.RES["exclusive"] = r"\bG(?:5|6)\b"
        expect("with resource.exclusive set, a job matching it waits while another matching job holds a seat",
               "EMP-G" not in allocate([dict(gjob)], now))
        expect("a job that does not match passes the waiting exclusive job",
               allocate([dict(gjob), dict(short)], now) == {"EMP-X": "b"}, allocate([dict(gjob), dict(short)], now))
        shutil.rmtree(lock_of("a"))
        got = allocate([dict(gjob), dict(short, id="EMP-G2", job="dev run G5"), dict(short)], now)
        expect("of two exclusive waiters only the first takes a seat; the plain job behind takes the other",
               got == {"EMP-G": "b", "EMP-X": "a"}, got)
        rq.RES["exclusive"] = ""
        rc, seat = take(job("EMP-E1", exclusive=True), any_seat=True, via="run")
        rc2, seat2 = take(job("EMP-E2", exclusive=True), any_seat=True, via="run")
        rc3, seat3 = take(job("EMP-E3"), any_seat=True, via="run")
        expect("--exclusive: a second exclusive job waits (exit 6 at --wait 0) while the first holds; a plain job runs",
               (rc, seat, rc2, seat2, rc3, seat3) == (0, "b", 6, None, 0, "a"), (rc, seat, rc2, seat2, rc3, seat3))
        rq.RES["exclusive"] = r"\bslow\b"
        rc, seat = take(job("EMP-E4", job="tests", cmd=["make", "slow"]), any_seat=True, via="run")
        expect("a job whose command matches resource.exclusive is exclusive too", (rc, seat) == (6, None), (rc, seat))
        do_release("EMP-E1", "x", "none")
        do_release("EMP-E3", "x", "none")
        rq.RES["exclusive"] = "("
        expect("a resource.exclusive that is not a regex makes no job exclusive", not names_exclusive("dev run G5"))
        rq.RES["exclusive"] = ""

        # force-release and leave
        rc, seat = take(job("EMP-F"), any_seat=True, via="take")
        rc1 = force_release(types.SimpleNamespace(by="EMP-09", note="x", seat="b"))
        rc2 = force_release(types.SimpleNamespace(by="MGR-01", note="its process is gone", seat="b"))
        rc3 = force_release(types.SimpleNamespace(by="MGR-01", note="again", seat="b"))
        expect("only the manager force-releases (exit 3); the manager frees the seat (0); a free seat is exit 1",
               (rc1, rc2, rc3) == (3, 0, 1) and not lock_of("b").is_dir() and last_parts("b")[2].startswith("unknown"),
               (rc1, rc2, rc3))
        write_queue([{"id": "EMP-V", "job": "t", "prio": 5, "at": time.time(), "beat": time.time(), "any": True}])
        rc1 = leave(types.SimpleNamespace(id="EMP-V", note="not needed"))
        rc2 = leave(types.SimpleNamespace(id="EMP-V", note=""))
        expect("leave takes a waiter out (0); an id that is not waiting is exit 3",
               (rc1, rc2) == (0, 3) and read_queue() == [], (rc1, rc2))
        expect("the default --max is resource.default_max", default_max() == 1800)

        expect("dur reads 30m, 2h, 90s and compound 4h30m, 1h15m30s",
               [dur(x) for x in ("30m", "2h", "90s", "4h30m", "1h15m30s", "1.5h")]
               == [1800, 7200, 90, 16200, 4530, 5400])
        bad_dur, said = [], []
        for x in ("", "h", "4x", "30mh", "m30", "120", "90", "1.5", "0", "0s", "0m", "0h0m0s", "-5m"):
            try:
                dur(x)
                bad_dur.append(x)
            except ValueError as e:
                said.append(str(e))
        expect("dur refuses empty, unit-only, unknown-unit and out-of-order durations, and a bare number",
               not bad_dur and all(UNIT_HINT in s for s in said) and "has no unit" in said[5], (bad_dur, said))
        expect("dur refuses a zero time (0s, 0m) with its own words, and a negative one: neither becomes 30 minutes",
               not bad_dur and len(said) == 13 and all("no time at all" in s for s in said[9:12]), (bad_dur, said[9:]))
        expect("span writes seconds back with units", [span(x) for x in (5400, 90, 0, 7200)] == ["1h30m", "1m30s", "0s", "2h"])
        rq.RES["default_max"] = "45"
        expect("a bare number in resource.default_max is not read: the 30-minute default stands", default_max() == 1800)
        rq.RES["default_max"] = "30m"
        rq.RES["max_grace"] = "0s"
        zero = max_grace()
        del rq.RES["max_grace"]
        expect("resource.max_grace defaults to 2m and may be 0s", (max_grace(), zero) == (120, 0), (max_grace(), zero))
        rq.RES["enforce_max"] = True
        on = enforcing()
        del rq.RES["enforce_max"]
        expect("resource.enforce_max or --enforce-max turns enforcing on; neither leaves it off",
               on and enforcing(types.SimpleNamespace(enforce_max=True)) and not enforcing()
               and not enforcing(types.SimpleNamespace(enforce_max=False)))

        # status --json's facts: a counted sweep holds every seat, a counted run and a plain job wait
        now = time.time()
        for s in ("a", "b"):
            hold(s, "MGR-9-sweep", 7200, 3600, job="counted sweep: G1", lane=s, all=True, prio=0, via="run")
            (lock_of(s) / "holder").write_text("MGR-9-sweep\n", encoding="utf-8")
        write_queue([{"id": "EMP-7", "job": "unit tests", "prio": 5, "at": now - 50, "beat": now, "any": True, "max": 600},
                     {"id": "MGR-9-counted-G2", "job": "counted G2", "prio": 0, "at": now - 10, "beat": now, "all": True},
                     {"id": "EMP-5-dry-sweep", "job": "dry", "prio": 5, "at": now - 5, "beat": now, "lane": "b"}])
        f = status_facts(now)
        expect("status facts: each seat with its holder, since, max and overdue",
               [(s["seat"], s["holder"], s["max"], s["overdue"], s["all"]) for s in f["seats"]]
               == [("a", "MGR-9-sweep", 3600, True, True), ("b", "MGR-9-sweep", 3600, True, True)], f["seats"])
        expect("status facts: the waiters in queue order with what each wants",
               [(e["id"], e["wants"]) for e in f["queue"]]
               == [("MGR-9-counted-G2", "all"), ("EMP-7", "any"), ("EMP-5-dry-sweep", "b")], f["queue"])
        expect("status facts: the counted run holding and the one waiting, by id; a dry run's id is not counted",
               f["counted"] == {"holding": ["MGR-9-sweep"], "waiting": ["MGR-9-counted-G2"]}, f["counted"])
        for s in ("a", "b"):
            shutil.rmtree(lock_of(s))
        queue_file().unlink(missing_ok=True)
        f = status_facts(now)
        expect("status facts: a free seat has holder null, and nothing is counted",
               f["seats"] == [{"seat": "a", "holder": None}, {"seat": "b", "holder": None}]
               and f["queue"] == [] and f["counted"] == {"holding": [], "waiting": []}, f)
        expect("cmd_line keeps sh -c's script as one word", cmd_line(["sh", "-c", "a && b"]) == "sh -c 'a && b'",
               cmd_line(["sh", "-c", "a && b"]))
        expect("cmd_line passes a single shell-line argument as written", cmd_line(["a && b"]) == "a && b")
        expect("cmd_line leaves plain words plain", cmd_line(["make", "test", "G2"]) == "make test G2")

        # the commands end to end, each in its own process, on a second temp office and a profile made of env only
        off2 = tmp / "office2"
        off2.mkdir()
        env = {k: v for k, v in os.environ.items() if not k.startswith("FOUNDRY_")}
        (tmp / "none.toml").write_text("", encoding="utf-8")  # an empty profile file: every key comes from env
        env.update(FOUNDRY_PROFILE=str(tmp / "none.toml"), FOUNDRY_PATHS_OFFICE=str(off2), FOUNDRY_RESOURCE_NAME="bench",
                   FOUNDRY_RESOURCE_SEATS="a, b", RQ_T=off2.as_posix())
        if rq.RES.get("shell"):
            env["FOUNDRY_RESOURCE_SHELL"] = str(rq.RES["shell"])

        def cli(*args, **more):
            r = subprocess.run([sys.executable, str(Path(rq.__file__).resolve()), *args], capture_output=True, text=True,
                               env=dict(env, **more), timeout=120)
            return r.returncode, r.stdout + r.stderr

        rc, out = cli("status", FOUNDRY_RESOURCE_NAME="")
        expect("with no resource named, a command exits 2 with one line saying where to name it",
               rc == 2 and len(out.strip().splitlines()) == 1 and "[resource]" in out, (rc, out))
        rc, out = cli("status")
        expect("status lists each seat and the queue", rc == 0 and "seat a: free" in out and "queue: 0 waiting" in out, (rc, out))
        rc, out = cli("status", "--resource")
        expect("status --resource without resource.status says none is configured",
               rc == 0 and "no status command is configured" in out, (rc, out))
        rc, out = cli("status", "--json")
        try:
            j = json.loads(out)
        except ValueError:
            j = {}
        expect("status --json prints one JSON object: resource, seats, queue, counted",
               rc == 0 and j.get("resource") == "bench" and [s["seat"] for s in j.get("seats", [])] == ["a", "b"]
               and j.get("queue") == [] and j.get("counted") == {"holding": [], "waiting": []}
               and j.get("enforce_max") is False, (rc, out))
        for flag in ("--max", "--wait"):
            rc, out = cli("take", "--id", "EMP-01", "--job", "by hand", flag, "120")
            expect(f"{flag} with a bare number is refused (exit 2) and told to write a unit",
                   rc == 2 and UNIT_HINT in out and not (off2 / "rq.lock").is_dir(), (rc, out))
        rc, out = cli("run", "--id", "EMP-01", "--job", "x", "--max", "120", "--", "true")
        expect("run --max with a bare number is refused too (exit 2)", rc == 2 and UNIT_HINT in out, (rc, out))
        for flag in ("--max", "--wait"):
            rc, out = cli("run", "--id", "EMP-01", "--job", "x", flag, "0s", "--", "true")
            expect(f"{flag} 0s is refused (exit 2) with a clear line, not read as 30 minutes",
                   rc == 2 and "no time at all" in out and not (off2 / "rq.lock").is_dir()
                   and not (off2 / "rq.lock.b").is_dir(), (rc, out))
        rc, out = cli("take", "--id", "EMP-01", "--job", "by hand", "--wait", "1s")
        rc2, out2 = cli("take", "--id", "EMP-01", "--job", "again", "--wait", "1s")
        rc3, out3 = cli("run", "--id", "EMP-01", "--job", "again", "--wait", "1s", "--", "true")
        expect("take holds the first seat; a second take or run under the id is refused (exit 3) and told to release",
               rc == 0 and "holds seat a" in out and rc2 == 3 and rc3 == 3 and "release --id EMP-01" in out2, (rc, rc2, rc3, out2))
        rc, out = cli("status")
        expect("status prints a hold of a few seconds in seconds (N s of 30 min), not as 0 of 30 min",
               rc == 0 and re.search(r"seat a: EMP-01 since \d\d:\d\d \(\d+ s of 30 min, ok", out), (rc, out))
        expect("brief: seconds below one minute, whole minutes from there",
               [brief(x) for x in (0, 7.9, 59, 60, 119, 1800)] == ["0 s", "7 s", "59 s", "1 min", "1 min", "30 min"])
        # an interrupt that comes up out of a command (as it does after run's cleanup), in a process of its own
        code = ("import sys\nsys.path.insert(0, " + repr(str(Path(rq.__file__).resolve().parent)) + ")\nimport rq\n\n\n"
                "def cut_short(_a):\n    raise KeyboardInterrupt\n\n\n"
                "rq.dispatch = cut_short\nsys.argv = ['rq.py', 'status']\nsys.exit(rq.main())\n")
        r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env, timeout=120)
        expect("an interrupt that reaches main() ends in exit 130 with one line, not a traceback",
               r.returncode == 130 and "Traceback" not in r.stdout + r.stderr and "rq: interrupted" in r.stdout,
               (r.returncode, r.stdout, r.stderr))
        rc, out = cli("force-release", "--by", "EMP-02", "--note", "x")
        expect("force-release by an employee is refused (exit 3)", rc == 3 and (off2 / "rq.lock").is_dir(), (rc, out))
        rc, out = cli("release", "--id", "EMP-01", "--note", "by hand", "--touched", "src/app")
        rc2, _ = cli("release", "--id", "EMP-01", "--note", "twice")
        expect("release frees the seat and writes rq.last; a second release is exit 3",
               rc == 0 and rc2 == 3 and not (off2 / "rq.lock").is_dir()
               and "touched: src/app" in (off2 / "rq.last").read_text(encoding="utf-8"), (rc, rc2, out))
        sh = shell()
        if not (os.path.isfile(sh) or shutil.which(sh)):
            skipped.append("the `run` cases: no bash or sh on this host (set resource.shell)")
        else:
            rc, out = cli("run", "--id", "EMP-02", "--job", "unit tests", "--touched", "src/core", "--",
                          'printf "%s|%s" "$FOUNDRY_SEAT" "$FOUNDRY_SEATS" > "$RQ_T/out.txt"; exit 7')
            got, last_b = text_of(off2 / "out.txt"), text_of(off2 / "rq.last.b")
            expect("run sets the seat variables, exits with the command's exit code and releases the seat with a note",
                   rc == 7 and got == "b|b" and not (off2 / "rq.lock.b").is_dir()
                   and "unit tests (exit 7)" in last_b and "touched: src/core" in last_b, (rc, got, last_b, out))
            prep = ('printf "%s|%s|%s|%s|%s" "$MY_SEAT" "$FOUNDRY_LAST_HOLDER" "$FOUNDRY_LAST_TOUCHED" "$FOUNDRY_JOB_ID" '
                    '"$FOUNDRY_TOUCHED" > "$RQ_T/prep.txt"; printf "%s" "$FOUNDRY_LAST_NOTE" > "$RQ_T/note.txt"')
            rc, out = cli("run", "--id", "EMP-03", "--job", "lint", "--seat", "b", "--touched", "docs", "--",
                          'printf "%s" "$MY_SEAT" > "$RQ_T/out.txt"',
                          FOUNDRY_RESOURCE_PREPARE=prep, FOUNDRY_RESOURCE_SEAT_ENV="MY_SEAT")
            got, note = text_of(off2 / "prep.txt"), text_of(off2 / "note.txt")
            expect("resource.prepare runs before the job with the seat, the last holder, its note and what it touched; "
                   "resource.seat_env renames the seat variable",
                   rc == 0 and got == "b|EMP-02|src/core|EMP-03|docs" and "unit tests (exit 7)" in note
                   and (off2 / "out.txt").read_text(encoding="utf-8") == "b", (rc, got, note, out))
            (off2 / "prep.txt").unlink(missing_ok=True)
            rc, out = cli("run", "--id", "EMP-03", "--job", "lint", "--no-prepare", "--", "true",
                          FOUNDRY_RESOURCE_PREPARE=prep + "; exit 9")
            expect("run --no-prepare skips the prepare line", rc == 0 and not (off2 / "prep.txt").exists(), (rc, out))
            rc, out = cli("run", "--id", "EMP-04", "--job", "lint", "--", "exit 0", FOUNDRY_RESOURCE_PREPARE="exit 9")
            expect("a prepare line that fails is said, and the job runs all the same",
                   rc == 0 and "prepare line exited 9" in out, (rc, out))
            rc, out = cli("run", "--id", "EMP-05", "--job", "counted G2", "--all-seats", "--",
                          'printf "%s|%s" "$FOUNDRY_SEAT" "$FOUNDRY_SEATS" > "$RQ_T/out.txt"')
            got = (off2 / "out.txt").read_text(encoding="utf-8")
            expect("run --all-seats holds every seat, runs in the first and frees them all",
                   rc == 0 and got == "a|a,b" and not (off2 / "rq.lock").is_dir() and not (off2 / "rq.lock.b").is_dir(),
                   (rc, got, out))
            rc, out = cli("status", "--resource", FOUNDRY_RESOURCE_STATUS="echo 12 GB free")
            expect("status --resource prints what resource.status says", rc == 0 and "bench: 12 GB free" in out, (rc, out))

            # enforcing --max: off, a job past its limit runs on; on, it is ended with what it started
            slow = 'sleep 4; printf done > "$RQ_T/slow.txt"'
            rc, out = cli("run", "--id", "EMP-06", "--job", "slow", "--max", "1s", "--", slow)
            expect("with enforcing off, a job past its --max runs to its own end",
                   rc == 0 and (off2 / "slow.txt").exists() and "enforced" not in out, (rc, out))
            (off2 / "slow.txt").unlink(missing_ok=True)
            prof = tmp / "enforce.toml"
            prof.write_text('[resource]\nname = "bench"\nseats = ["a", "b"]\nmax_grace = "1s"\n', encoding="utf-8")
            t = time.time()
            rc, out = cli("run", "--id", "EMP-06", "--job", "slow", "--max", "1s", "--enforce-max", "--",
                          'sleep 30; printf done > "$RQ_T/slow.txt"', FOUNDRY_PROFILE=str(prof), FOUNDRY_RQ_DIAG="1")
            took = time.time() - t
            last_b = (off2 / "rq.last.b").read_text(encoding="utf-8") if (off2 / "rq.last.b").exists() else ""
            good = (rc == 124 and took < 20 and not (off2 / "rq.lock.b").is_dir()
                    and "ended at its limit" in last_b and "--max 1s plus 1s grace" in last_b)
            expect("run --enforce-max ends a job still going at --max plus resource.max_grace: exit 124, the seat "
                   "released, rq.last says it was ended at its limit", good, (rc, took, last_b, out))
            diag_case("enforce-max", good, out, exit=rc, expected=124, elapsed_s=round(took, 1),
                      seat_b_held=(off2 / "rq.lock.b").is_dir(), rq_last=last_b.splitlines()[0][-150:] if last_b else None)
            expect("the rq.last note of a job ended at its limit says which way it was ended",
                   "ended through " in last_b, last_b)
            time.sleep(1.5)
            good = not (off2 / "slow.txt").exists()
            expect("... and what the job started is ended with it (nothing ran after the sleep)", good)
            diag_case("enforce-max, what the job started", good, out, exit=rc, elapsed_s=round(took, 1),
                      note="slow.txt was written: the job's `sleep 30` ran to its end after the kill")
            if os.name == "nt":
                expect("on Windows the job's shell is put in its job object before it runs (started suspended)",
                       "'create': 'ok', 'assign': 'ok', 'resume': 'NtResumeProcess'" in out
                       and "its job object, then a walk of the" in last_b, (out, last_b))
                (off2 / "slow.txt").unlink(missing_ok=True)
                t = time.time()
                rc, out = cli("run", "--id", "EMP-06", "--job", "slow", "--max", "1s", "--enforce-max", "--",
                              '(sleep 12; printf done > "$RQ_T/slow.txt") & wait', FOUNDRY_PROFILE=str(prof),
                              FOUNDRY_RQ_DIAG="1", FOUNDRY_RQ_NO_JOB="1")
                took = time.time() - t
                last_b = (off2 / "rq.last.b").read_text(encoding="utf-8") if (off2 / "rq.last.b").exists() else ""
                time.sleep(max(0.0, t + 13.5 - time.time()))
                good = (rc == 124 and took < 11 and "no job object (" in last_b and not (off2 / "slow.txt").exists()
                        and "still alive 3 s after the kill: []" in out)
                expect("with no job object the tree under the shell is walked and ended all the same (exit 124), and "
                       "rq.last says no job object was used", good, (rc, took, last_b, out))
                diag_case("enforce-max without a job object", good, out, exit=rc, elapsed_s=round(took, 1),
                          rq_last=last_b.splitlines()[0][-150:] if last_b else None)
            prof.write_text('[resource]\nname = "bench"\nseats = ["a", "b"]\nmax_grace = "1s"\nenforce_max = true\n',
                            encoding="utf-8")
            rc, out = cli("run", "--id", "EMP-06", "--job", "quick", "--max", "20s", "--", "exit 3",
                          FOUNDRY_PROFILE=str(prof))
            expect("with resource.enforce_max on, a job inside its limit exits with its own code",
                   rc == 3 and "--max is enforced" in out and "quick (exit 3)" in
                   (off2 / "rq.last.b").read_text(encoding="utf-8"), (rc, out))
            rc, out = cli("run", "--id", "EMP-06", "--job", "slow", "--max", "1s", "--", "sleep 30",
                          FOUNDRY_PROFILE=str(prof))
            expect("with resource.enforce_max on, a job past its limit is ended without the flag (exit 124)",
                   rc == 124 and not (off2 / "rq.lock.b").is_dir(), (rc, out))
            rc, out = cli("status", "--json", FOUNDRY_PROFILE=str(prof))
            expect("status --json says enforcing is on", rc == 0 and json.loads(out).get("enforce_max") is True, (rc, out))

            # the lines a caller reads to tell whether the job's command ran: started, finished, the caller's token
            rc, out = cli("run", "--id", "EMP-06", "--job", "marks", "--",
                          'printf "[%s]" "$FOUNDRY_RQ_TOKEN" > "$RQ_T/tok.txt"; echo "rq: started [t0k]"; exit 7',
                          FOUNDRY_RQ_TOKEN="t0k")
            lines = out.splitlines()
            expect("run prints `rq: started [token]` once the shell is started, after the `running in seat` line, and "
                   "`rq: finished exit N [token]` when the command ended by itself",
                   rc == 7 and lines.count(started_line("t0k")) == 2 and finished_line(7, "t0k") in lines
                   and [l.startswith(RUNNING) for l in lines].index(True) < lines.index(started_line("t0k")), (rc, out))
            tok = (off2 / "tok.txt").read_text(encoding="utf-8") if (off2 / "tok.txt").exists() else None
            expect("... and the job is not given the token (FOUNDRY_RQ_TOKEN is taken out of its environment)",
                   tok == "[]", tok)
            rc, out = cli("run", "--id", "EMP-06", "--job", "no shell", "--", "true", FOUNDRY_RQ_TOKEN="t0k",
                          FOUNDRY_RESOURCE_SHELL="no-such-shell-here")
            expect("a shell that cannot be started: exit 127, the `running in seat` line but no `started` line",
                   rc == 127 and RUNNING in out and STARTED not in out and FINISHED not in out
                   and not (off2 / "rq.lock.b").is_dir(), (rc, out))
            rc, out = cli("run", "--id", "EMP-06", "--job", "slow", "--max", "1s", "--enforce-max", "--", "sleep 30",
                          FOUNDRY_PROFILE=str(prof), FOUNDRY_RQ_TOKEN="t0k")
            expect("a job ended at its limit has a `started` line and no `finished` line (exit 124)",
                   rc == 124 and started_line("t0k") in out and FINISHED not in out, (rc, out))
            rc, out = cli("run", "--id", "EMP-06", "--job", "quick", "--max", "45s", "--", "true")
            expect("a hold shorter than a minute is printed in seconds, not as 0 min",
                   rc == 0 and "for up to 45 s (waited 0 s)" in out and "0 min" not in out, (rc, out))

            # stopping a `run`: a stop signal sent to rq.py itself ends the job and releases the seat
            import signal
            prof.write_text('[resource]\nname = "bench"\nseats = ["a", "b"]\nmax_grace = "1s"\n', encoding="utf-8")
            new_group = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {}

            def started(log, *args):
                with open(log, "wb") as lf:
                    return subprocess.Popen([sys.executable, str(Path(rq.__file__).resolve()), *args], stdout=lf,
                                            stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                            env=dict(env, FOUNDRY_PROFILE=str(prof), FOUNDRY_RQ_DIAG="1"), **new_group)

            sigs = [signal.CTRL_BREAK_EVENT] if os.name == "nt" else [signal.SIGTERM, signal.SIGHUP, signal.SIGINT]
            if os.name == "nt":
                skipped.append("POSIX only: an INT (Ctrl+C) sent to `run` ends in exit 130 with no traceback (main's "
                               "own catch is tested above)")
            for n, sig in enumerate(sigs):
                name = "BREAK" if os.name == "nt" else signal.Signals(sig).name
                want = 128 + (signal.SIGBREAK if os.name == "nt" else sig)
                if os.name != "nt" and sig == signal.SIGINT:
                    want = 130  # the documented exit of an interrupt, with no traceback
                log, pidf, late = tmp / f"stop{n}.log", off2 / "job.pid", off2 / "late.txt"
                for f in (pidf, late):
                    f.unlink(missing_ok=True)
                t = time.time()
                # the first with --max enforced, the next without: a stop ends the job's whole group either way
                proc = started(log, "run", "--id", "EMP-07", "--job", "long", "--max", "5m",
                               *(["--enforce-max"] if n == 0 else []), "--",
                               'echo $$ > "$RQ_T/job.pid"; (sleep 6; printf done > "$RQ_T/late.txt") & wait')
                up = until(pidf.exists, 30)
                sent, rc = stopped(proc, sig, 40)
                last_b = text_of(off2 / "rq.last.b")
                if os.name == "nt" and (not sent or rc == 0):
                    skipped.append("a BREAK sent to `run`: this host delivered none (no console is attached)")
                    if (off2 / "rq.lock.b").is_dir():
                        cli("force-release", "--by", "MGR-01", "--note", "selftest", "--seat", "b")
                    continue
                expect(f"a {name} sent to rq.py while its job runs releases the seat with a note saying so "
                       f"(exit {want})",
                       up and rc == want and not (off2 / "rq.lock.b").is_dir() and "stopped by " in last_b
                       and "stopped by " in text_of(log) and "Traceback" not in text_of(log)
                       and started_line("") in text_of(log) and FINISHED not in text_of(log),
                       (up, rc, last_b, text_of(log)))
                time.sleep(max(0.0, t + 8 - time.time()))
                expect(f"... and the job is ended with it: nothing of it runs on after the {name}", not late.exists())
                if os.name != "nt":
                    try:
                        os.kill(int(text_of(pidf).strip() or 0) or -1, 0)
                        alive = True
                    except (OSError, ValueError):
                        alive = False
                    expect(f"... and the job's shell is gone after the {name}", not alive)
            # a stop while `run` still waits for a seat: it leaves the queue and holds nothing
            for seat in ("a", "b"):
                cli("take", "--id", f"EMP-1{seat.upper()}", "--job", "by hand", "--seat", seat, "--wait", "5s")
            log = tmp / "stopw.log"
            t = time.time()
            proc = started(log, "run", "--id", "EMP-08", "--job", "waits", "--wait", "15s", "--", "true")
            up = until(lambda: any(e.get("id") == "EMP-08" for e in (json.loads(text_of(off2 / "rq.queue.json") or "[]"))), 30)
            _, rc = stopped(proc, sigs[0], 60)
            q_left = [e.get("id") for e in json.loads(text_of(off2 / "rq.queue.json") or "[]")]
            if os.name == "nt" and rc == 6:
                skipped.append("a BREAK sent to a waiting `run`: this host delivered none (no console is attached)")
            else:
                want = 128 + (signal.SIGBREAK if os.name == "nt" else sigs[0])
                good = (up and rc == want and "EMP-08" not in q_left
                        and (off2 / "rq.lock").is_dir() and (off2 / "rq.lock.b").is_dir())
                expect("a stop signal sent to a `run` that still waits takes it out of the queue; the seats' holders stay",
                       good, (up, rc, q_left, text_of(log)))
                diag_case("stop while waiting", good, text_of(log), exit=rc, expected=want, seen_queued=up,
                          queue_after=q_left, waiter_pid=proc.pid, elapsed_s=round(time.time() - t, 1),
                          mutex_left=(off2 / MUTEX).exists(),
                          seats_held=[(off2 / n).is_dir() for n in ("rq.lock", "rq.lock.b")])
                expect("... and the queue's mutex is not left behind by the stop", not (off2 / MUTEX).exists())
            for seat in ("a", "b"):
                cli("release", "--id", f"EMP-1{seat.upper()}", "--note", "selftest")

            # --enforce-max outside Windows: the group is KILLed after the grace even when the shell has ended
            if os.name == "nt":
                skipped.append("POSIX only: at an enforced --max a child that ignores TERM is KILLed with its group "
                               "(Windows ends the job object whole, tested above)")
            else:
                late = off2 / "ign.txt"
                late.unlink(missing_ok=True)
                t = time.time()
                rc, out = cli("run", "--id", "EMP-09", "--job", "ignores TERM", "--max", "1s", "--enforce-max", "--",
                              '(trap "" TERM; sleep 14; printf done > "$RQ_T/ign.txt") & wait', FOUNDRY_PROFILE=str(prof))
                took = time.time() - t
                expect("at an enforced --max the shell ends at TERM and the seat is released (exit 124)",
                       rc == 124 and took < 14 and not (off2 / "rq.lock.b").is_dir(), (rc, took, out))
                time.sleep(max(0.0, t + 16 - time.time()))
                expect("... and its child that ignores TERM was KILLed with the group: it wrote nothing afterwards",
                       not late.exists())
    finally:
        rq.RES, rq.HOLD_TOKEN = keep_res, keep_token
        shutil.rmtree(tmp, ignore_errors=True)
    # short lines, each one whole in a CI annotation
    return cases.report(more=["DIAG FAIL-info: " + x[:230] for x in diags])


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # a console may default to a legacy code page
    sys.exit(selftest())
