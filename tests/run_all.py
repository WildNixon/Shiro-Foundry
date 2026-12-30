#!/usr/bin/env python3
"""Run every selftest and test file in the repository, several at a time.

    python tests/run_all.py [--keep-going] [--jobs N]      (N: default the processors, at most 8; 1: in turn)

Each tool's `selftest` and each file under tests/ and hooks/test_*.py runs in its own process with the same
interpreter. A tool's own cases are in tests/<tool>_selftest.py: that file runs once, through its tool, and one with
named parts (PARTS) as an entry for each. Every one works in temp folders only. The longest start first, so the whole
run takes about as long as its longest entry, which the last line names. An entry that waits on real seconds (TIMED)
takes two of the N places while it runs, and rq.py's selftest (ALONE) all but one, so a full machine does not make them
fail. Lines print in a fixed order whatever the order the entries end in. Exit 1 when any failed.
"""

import os
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SELFTESTS = ["foundry_profile.py", "founder.py", "office.py", "rq.py", "board.py", "journal.py", "plan_flow.py",
             "lanes_for.py", "sweep.py", "gm.py"]
# The named parts of a selftest that can run in pieces, side by side: each is an entry of its own, "tools/X.py selftest
# PART", with its own line in SECONDS. No names: the selftest is one entry.
PARTS = {"tools/office.py": ("crew", "hire", "top", "round", "rotate", "limits")}
# About how many seconds each long entry takes, for the order they start in: only the order rests on it, never a
# limit. An entry that is not here counts as OTHER, so a new test starts after these and before the short ones.
SECONDS = {"tools/office.py selftest crew": 30, "tools/office.py selftest hire": 31, "tools/office.py selftest top": 19,
           "tools/office.py selftest round": 33, "tools/office.py selftest rotate": 23, "tools/office.py selftest limits": 10,
           "tools/rq.py selftest": 55, "tests/board_edits_test.py": 45,
           "tests/lock_test.py": 37, "tests/sweep_test.py": 25, "tools/sweep.py selftest": 22,
           "tools/journal.py selftest": 21, "tests/version_help_test.py": 20, "tests/workflow_kind_test.py": 18,
           "hooks/test_graph_readonly.py": 13, "tools/foundry_profile.py selftest": 1, "tools/founder.py selftest": 1,
           "tools/board.py selftest": 1, "tools/plan_flow.py selftest": 1, "tools/lanes_for.py selftest": 1,
           "tools/gm.py selftest": 1, "tools/flow.py selftest --logic": 1,
           "tests/py311_syntax_test.py": 1}
OTHER = 10
# These start jobs, stop them and wait for what they leave, against limits in real seconds.
TIMED = {"tools/rq.py selftest", "tools/sweep.py selftest", "tests/sweep_test.py", "tests/lock_test.py"}

# This one also sends a signal the moment its job is up, and a loaded machine moves that moment. It starts second, so
# it runs beside the longest entry alone, which costs the whole run little.
ALONE = {"tools/rq.py selftest"}


def places_of(name, jobs):
    """How many of the `jobs` places an entry takes while it runs."""
    return max(1, jobs - 1) if name in ALONE else min(2, jobs) if name in TIMED else 1


def default_jobs(cpus=None):
    """One place a processor, at most 8: past that the longest entry decides the time, not the places."""
    return max(1, min(8, cpus or os.cpu_count() or 2))


def next_entry(waiting, free, jobs):
    """The place in `waiting` (longest first) of the entry to start now with `free` places, or None. An entry
    whose places are not free (places_of) is passed by a shorter one that needs fewer."""
    for i, name in enumerate(waiting):
        if places_of(name, jobs) <= free:
            return i
    return None


def entries():
    """[(name, arguments)] of the whole suite, in the order its lines print."""
    runs = []
    for t in SELFTESTS:
        if (ROOT / "tools" / t).is_file():
            for part in PARTS.get(f"tools/{t}") or [""]:
                runs.append((f"tools/{t} selftest {part}".rstrip(), [str(ROOT / "tools" / t), "selftest", *part.split()]))
    if (ROOT / "tools" / "flow.py").is_file():
        runs.append(("tools/flow.py selftest --logic", [str(ROOT / "tools" / "flow.py"), "selftest", "--logic"]))
    for f in sorted((ROOT / "tests").glob("*.py")):
        if f.name != "run_all.py" and not f.name.endswith("_selftest.py"):  # a selftest is run through its tool, above
            runs.append((f"tests/{f.name}", [str(f)]))
    for f in sorted((ROOT / "hooks").glob("test_*.py")):
        runs.append((f"hooks/{f.name}", [str(f)]))
    return runs


def main(argv):
    if hasattr(sys.stdout, "reconfigure"):  # a failing test's tail may hold any character
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    runs = entries()
    env = {k: v for k, v in os.environ.items() if not k.startswith("FOUNDRY_")}
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    jobs = max(1, int(argv[argv.index("--jobs") + 1])) if "--jobs" in argv[:-1] else default_jobs()
    failed = []

    def one(args):
        t0 = time.time()
        try:
            r = subprocess.run([sys.executable, *args], cwd=str(ROOT), env=env, capture_output=True, text=True,
                               encoding="utf-8", errors="replace", timeout=1800)
            code, out = r.returncode, (r.stdout or "") + (r.stderr or "")
            summary = (r.stdout or "").strip().splitlines()  # the count line is the last of stdout
        except subprocess.TimeoutExpired:
            code, out = 124, "timed out after 30 minutes"
            summary = []
        return code, out, summary, time.time() - t0

    done, change, stop = {}, threading.Condition(), threading.Event()
    args_of, started = dict(runs), time.time()

    def work(name, places):
        nonlocal free
        try:
            result = one(args_of[name])
        except BaseException as e:  # the entry could not be started: that is a failure of it, never a wait for ever
            result = 125, f"could not be run ({type(e).__name__}: {e})", [], 0.0
        with change:
            done[name] = result
            free += places
            change.notify_all()

    free = jobs

    def start_all():
        nonlocal free
        waiting = sorted(args_of, key=lambda n: (-SECONDS.get(n, OTHER), n))
        with change:
            while waiting and not stop.is_set():
                i = next_entry(waiting, free, jobs)
                if i is None:
                    change.wait()
                    continue
                name = waiting.pop(i)
                places = places_of(name, jobs)
                free -= places
                threads.append(threading.Thread(target=work, args=(name, places), daemon=True))
                threads[-1].start()

    threads = []
    starter = threading.Thread(target=start_all, daemon=True)
    starter.start()
    for name, _ in runs:  # reported in this order, each as soon as it and those before it have ended
        with change:
            change.wait_for(lambda: name in done)
        code, out, summary, took = done[name]
        last = (summary or out.strip().splitlines() or ["(no output)"])[-1][:150]
        print(f"{'ok  ' if code == 0 else 'FAIL'} {name:<34} {took:6.1f}s  {last}", flush=True)
        if code != 0:
            failed.append(name)
            print("\n".join("     " + line for line in out.strip().splitlines()[-25:]))
            if os.environ.get("GITHUB_ACTIONS"):  # an annotation anyone can read, with what failed
                lines = out.strip().splitlines()
                tail = [x for x in lines if "FAIL" in x or "Traceback" in x or "Error" in x][-12:] or lines[-12:]
                text = "%0A".join(x.strip()[:300].replace("%", "%25").replace("\r", "") for x in tail)
                print(f"::error title={name} (exit {code})::{text}", flush=True)
            if "--keep-going" not in argv:
                break
    with change:
        stop.set()
        change.notify_all()
    starter.join()
    for t in threads:  # those in flight clean up their temp folders before this ends
        t.join()
    print(f"\n{len(runs) - len(failed)} of {len(runs)} passed" + (f"; failed: {', '.join(failed)}" if failed else ""))
    longest = max(done, key=lambda n: done[n][3])
    print(f"{time.time() - started:.0f}s with --jobs {jobs}; the longest entry: {longest}, {done[longest][3]:.0f}s "
          "(no number of jobs makes the run shorter than that)")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
