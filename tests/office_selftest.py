#!/usr/bin/env python3
"""office.py's own cases: `python tools/office.py selftest [PART ...]`, which runs this file, or this file itself.

Every case runs against a scratch project in a temp folder: its own profile, checkout, office and state. Most start
office.py as a process, as a session does; the others call its functions here. The cases are in parts (PARTS), each
with a scratch project of its own, so tests/run_all.py runs them side by side; with no PART they run one after another.
Inside a part a later case may use what an earlier one left in the office.
"""
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

OFFICE = Path(__file__).resolve().parent.parent / "tools" / "office.py"
sys.dont_write_bytecode = True  # nothing is written outside the temp folder, a .pyc included
sys.path.insert(0, str(OFFICE.parent))
import office as office_mod  # noqa: E402
from office import (  # noqa: E402
    ADR_COUNTER, FIELDS, FOUNDRY_TOOLS, FREEZE_FILE, GIT_CONFIG_WRITE, HARNESS_BRIEF, HAVE_SEGNO, INBOX,
    JOURNAL_LINE, NO_HIRE_SESSION, RQ, SEEN_FILE, SWEEP_ID, TIMERS_FILE, TITLE_CARDS, Refused, adr_numbers,
    append_event, ask_refusal, badge_prefix, badge_slot, base_check_lines, branch_line, branch_warning,
    build_line, crew, crew_name, default_slots, dev_uncounted, env_without, files_warnings, flagged_of,
    freeze_facts, freeze_text, git, grader_lane_files, grader_walls, handin_checks, harness_hits, has_resource,
    headcount, hire_slot, inbox_fold, inbox_named, is_prio0, lane_collectors, lane_files, lane_selftests,
    lessons, limit_s, load_key, local, main_branch, main_checkout, make_line, model_of, named_main_branch,
    named_slot, new_handins, office_dir, owned_patterns, owns, parse_dur, parse_line, plate, prereg_pins, prof,
    project_handin_check, push_text, read_events, read_roster, ready_benches, res_name, reserve_adr,
    reviews_since, rq_start_estimate, slot_at, state_file, sweep_ids, sweeps_of, tests_lines, title_cards,
    title_of, title_text, unmarked_counted, usage_facts, usage_text, vendored_files, vendored_hits,
    vendored_warnings, write_roster)


def scratch(tmp):
    """The scratch project every part starts from, in `tmp`, and what the cases are written with: runners of office.py
    at a clock of their own, expect(), git, badge_of(). It points the FOUNDRY_ variables of this process at itself."""
    # a GIT_DIR or GIT_WORK_TREE left by a hook would point the scratch git commands at the real repo
    nogit = {k: v for k, v in os.environ.items()
             if k not in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR", "GIT_PREFIX")}
    genv = {**nogit, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
            "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid"}

    def put(base, rel, text):
        (base / rel).parent.mkdir(parents=True, exist_ok=True)
        (base / rel).write_text(text, encoding="utf-8")

    # the scratch project: a profile with a shared resource of two seats, a gym with four lane files, a hook, and
    # a hand-in check whose exit code the cases set through check.rc
    proj = tmp / "proj"
    put(tmp, "check.py", "import sys\nfrom pathlib import Path\nrc = Path(__file__).with_name('check.rc')\n"
                         "print('the check ran')\nsys.exit(int(rc.read_text()) if rc.exists() else 0)\n")
    check_cmd = f'"{Path(sys.executable).as_posix()}" "{(tmp / "check.py").as_posix()}"'
    prof_head = 'project = "Testbed"\nbadge_prefix = "tb1"\n'
    measure = ("[measure]\nselftest = \"python gym/run.py selftest\"\ndev = \"tools/dev-run <lane>\"\n"
               "vendored_paths = [\"gym/gym_kit.py\", \"gym/kit*.py\"]\ngrader_no_read = [\"src/\"]\n"
               f"handin_check = '{check_cmd}'\nhandin_check_paths = [\"src/app/core/**\"]\n")
    resource = "[resource]\nname = \"the rig\"\nseats = [\"main\", \"side\"]\n"
    put(proj, ".foundry/foundry.toml", prof_head + resource + measure + "[crews.other]\nlessons = \"other-carry.jsonl\"\n")
    put(tmp, "no-resource.toml", prof_head + measure)                 # the same project with no shared resource
    put(tmp, "bare.toml", prof_head + resource)                       # ... and with no hand-in check, no vendored paths
    put(tmp, "no-paths.toml", prof_head + resource + f"[measure]\nhandin_check = '{check_cmd}'\n")
    put(proj, "scripts/foundry/keep.txt", "the tools folder\n")
    put(proj, "src/app/core/lib.py", "A = 1\n")
    put(proj, "docs/readme.md", "x\n")
    put(proj, "gym/lanes/g1_boot.py", "def selftest():\n    return 0\n")
    put(proj, "gym/lanes/g10_other.py", "def selftest():\n    return 0\n")
    put(proj, "gym/lanes/g18_hardening.py", "def selftest():\n    return 0\n")
    put(proj, "gym/lanes/g24_settings.py", "def selftest():\n    return 0\n\n\nif __name__ == \"__main__\":\n    raise SystemExit(selftest())\n")
    put(proj, "gym/prereg/G8.json", "{}\n")
    put(proj, "gym/gym_kit.py", "KIT = 1\n")
    put(proj, "gym/kit2.py", "KIT = 2\n")
    put(proj, ".claude/hooks/no_python_stdin.py", "# a hook\n")
    put(proj, ".claude/skills/foundry-employee/SKILL.md", "# a skill\n")
    put(proj, "docs/decisions/0003-first.md", "x\n")
    put(proj, "docs/reviews/keep.md", "x\n")
    put(proj, "docs/research/keep.md", "x\n")
    for args in (("init", "-q", "-b", "main"), ("add", "-A"), ("commit", "-q", "-m", "the scratch project")):
        r = subprocess.run(["git", *args], cwd=proj, capture_output=True, text=True, env=genv, timeout=60)
        assert r.returncode == 0, (args, r.stdout, r.stderr)
    os.environ.update({"FOUNDRY_ROOT": str(proj), "FOUNDRY_MAIN": str(proj), "FOUNDRY_PATHS_OFFICE": str(tmp / "office"),
                       "FOUNDRY_PATHS_STATE": str(tmp / "state.json")})
    nogit.update({k: v for k, v in os.environ.items() if k.startswith("FOUNDRY_")})
    genv.update(nogit)
    ROOT, PRE, RES = prof().root, badge_prefix(), res_name()
    DEFAULT_SLOTS = default_slots()
    STALE_S, MGR_STALE_S, OVERDUE_S = limit_s("stale_min"), limit_s("manager_stale_min"), limit_s("overdue_min")
    state = {"shift": {"id": "test-shift", "crew_max": 2}, "rota": {"slots": DEFAULT_SLOTS}}
    (tmp / "state.json").write_text(json.dumps(state), encoding="utf-8")
    env = dict(os.environ)
    t0 = 1_800_000_000.0
    ok, bad = [], []

    def runner(env_, *head, t=t0, cwd=tmp, timeout=120):
        """A runner of this tool (or of a copy, tool_): (exit code, output) at the clock t + at; t=None sets no clock."""
        def run_(*args, at=0.0, cwd=cwd, tool_=OFFICE, **more):
            clock = {} if t is None else {"FOUNDRY_NOW": str(t + at)}
            r = subprocess.run([sys.executable, str(tool_), *head, *args], capture_output=True, text=True,
                               encoding="utf-8", timeout=timeout, cwd=cwd, env={**env_, **clock, **more})
            return r.returncode, r.stdout + r.stderr
        return run_

    run = runner(env, timeout=60)

    def office_at(office, t=0, **extra):
        """a runner of this tool against one scratch office: (exit code, output) at the clock t + at"""
        return runner({**env, "FOUNDRY_PATHS_OFFICE": str(office), **extra}, t=t, timeout=60)

    def expect(what, cond, detail=""):
        (ok if cond else bad).append(what + ("" if cond else f": {detail.strip()[:300]}"))

    def trap(fn, *a):
        try:  # (value, None) of a call that must never raise, or (None, "Type: message") when it does
            return fn(*a), None
        except Exception as e:
            return None, f"{type(e).__name__}: {e}"

    def badge_of(out):
        return next(l[len("badge: "):] for l in out.splitlines() if l.startswith("badge: "))

    repo = tmp / "repo"
    henv = {k: v for k, v in env.items() if k in nogit or k.startswith("FOUNDRY_")}

    def g(*args, cwd=repo):
        r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, env=genv, timeout=60)
        assert r.returncode == 0, (args, r.stdout, r.stderr)
        return r.stdout.strip()

    # the state once the first cases are done: room for nine, and a known tooling bug for the brief
    st2 = {**state, "shift": {"id": "test-shift", "crew_max": 9},
           "tooling_known": ["known bug 1: the queue exits 127 on an absolute path; use a relative path"]}
    return SimpleNamespace(tmp=tmp, repo=repo, nogit=nogit, genv=genv, put=put, resource=resource, proj=proj,
                           check_cmd=check_cmd, prof_head=prof_head, run=run, env=env, state=state, ROOT=ROOT,
                           PRE=PRE, RES=RES, DEFAULT_SLOTS=DEFAULT_SLOTS, STALE_S=STALE_S,
                           MGR_STALE_S=MGR_STALE_S, OVERDUE_S=OVERDUE_S, t0=t0, ok=ok, bad=bad, runner=runner,
                           office_at=office_at, expect=expect, trap=trap, badge_of=badge_of, henv=henv, g=g,
                           st2=st2)


def part_crew(s):
    """The badge, the time clock, the resource queue as the office reads it, amend, end-shift, and the hand-in: one
    office from its first appointment to its manager's relief."""
    tmp, repo, genv, put, proj, run, env, ROOT = s.tmp, s.repo, s.genv, s.put, s.proj, s.run, s.env, s.ROOT
    PRE, RES, STALE_S, MGR_STALE_S, OVERDUE_S, t0 = s.PRE, s.RES, s.STALE_S, s.MGR_STALE_S, s.OVERDUE_S, s.t0
    runner, expect, badge_of, henv, g, st2 = s.runner, s.expect, s.badge_of, s.henv, s.g, s.st2

    expect_profile = (ROOT == proj and PRE == "TB1" and office_dir() == tmp / "office" and state_file() == tmp / "state.json"
                      and has_resource() and crew_name() == "testbed" and lessons() == {"other": "other-carry.jsonl"})
    expect("the selftest runs on its scratch profile: the checkout, the badge prefix, the office, the state, the crews",
           expect_profile, f"{ROOT} {PRE} {office_dir()} {state_file()} {crew_name()} {lessons()}")
    os.environ.update({"FOUNDRY_CREW": "Home Crew", "FOUNDRY_LESSONS": json.dumps({"far": ["a.jsonl", "b.jsonl"]})})
    expect("FOUNDRY_CREW and FOUNDRY_LESSONS override the profile's crew and crews",
           crew_name() == "home-crew" and lessons() == {"far": ["a.jsonl", "b.jsonl"]}, f"{crew_name()} {lessons()}")
    os.environ.pop("FOUNDRY_CREW")
    os.environ.pop("FOUNDRY_LESSONS")

    rc, out = run("appoint", "--name", "mgr-a")
    mgr = badge_of(out)
    expect("appoint mints a manager", rc == 0 and "MGR-1" in mgr, out)
    rc, out = run("clock-in", "--badge", mgr, at=60)
    expect("the manager clocks in", rc == 0, out)
    rc, out = run("verify", mgr, at=61)
    expect("a genuine line verifies", rc == 0 and "genuine" in out, out)
    tampered = mgr.replace("ROLE:MANAGER", "ROLE:BUILDER")
    rc, out = run("verify", tampered, at=62)
    expect("a tampered line fails", rc != 0 and "signature" in out, out)
    rc, out = run("appoint", "--name", "mgr-b", at=120)
    expect("a second manager is refused while the first is fresh", rc != 0 and "one manager" in out, out)

    rc, out = run("hire", "--by", tampered, "--name", "b1", "--role", "builder", "--kind", "session", "--job", "x", "--eta", "60m", at=130)
    expect("hire without the manager's genuine line is refused", rc != 0, out)
    rc, out = run("hire", "--by", mgr, "--name", "builder-1", "--role", "builder", "--kind", "session",
                  "--job", "build the thing", "--eta", "60m", "--lane", "G99", "--seat", "bench-a", at=140)
    b1 = badge_of(out)
    expect("the manager hires a builder", rc == 0 and "EMP-01" in b1 and "--- brief" in out, out)
    expect("a builder's brief has no grader waiting-on line", "--waiting-on <its badge or queue id>` now" not in out, out)
    expect("the brief says the employee runs journal.py add only, never plan, carry, ready, approve or set",
           JOURNAL_LINE in out and "plan, carry, ready, approve and set are the manager's" in out, out)
    expect("a hired session's brief keeps scratch files in a folder named for its badge id, under its own scratchpad",
           "Scratch: keep every scratch file in a folder of its own named for your badge id, under your session's own "
           "scratchpad (<scratchpad>/EMP-01/), never loose and never in another badge's folder." in out, out)
    rc, out = run("hire", "--by", mgr, "--name", "grader-1", "--role", "grader", "--kind", "temp", "--job", "g", "--eta", "60m", "--lane", "G99", at=150)
    expect("a GRADER subagent is refused", rc != 0 and "independent" in out, out)
    rc, out = run("hire", "--by", mgr, "--name", "grader-1", "--role", "grader", "--kind", "session",
                  "--job", "grade G99", "--eta", "90m", "--lane", "G99", "--seat", "bench-a", at=155)
    expect("a second holder of one seat is refused", rc != 0 and "the seat bench-a is held" in out, out)
    rc, out = run("hire", "--by", mgr, "--name", "grader-1", "--role", "grader", "--kind", "session",
                  "--job", "grade G99", "--eta", "90m", "--lane", "G99", at=160)
    g1 = badge_of(out)
    expect("the manager hires a grader", rc == 0 and "EMP-02" in g1, out)
    expect("the GRADER brief says to post --waiting-on at once", "--waiting-on <its badge or queue id>` now, as soon "
           "as you wait" in out, out)
    rc, out = run("hire", "--by", mgr, "--name", "scout-1", "--role", "scout", "--kind", "temp", "--job", "s", "--eta", "10m", at=170)
    expect("hiring past crew_max is refused", rc != 0 and "crew_max" in out, out)
    n_badges = len(read_roster(Path(env["FOUNDRY_PATHS_OFFICE"]))["badges"])
    rc, out = run("hire", "--by", mgr, "--name", "scout-1", "--role", "scout", "--kind", "temp", "--job", "s", "--eta", "10m",
                  "--files", "scripts/foundry/new.py, src/no-such-x/**", at=171)
    expect("hire refuses a --files pattern whose folder does not exist (exit 2, the pattern named) and mints nothing",
           rc == 2 and "src/no-such-x/**" in out and "--force-files" in out
           and len(read_roster(Path(env["FOUNDRY_PATHS_OFFICE"]))["badges"]) == n_badges, out)

    rc, out = run("assign", "EMP-01", "--session", "local_aaa", at=180)
    expect("the builder's session is recorded", rc == 0, out)
    rc, out = run("assign", "EMP-02", "--session", "local_aaa", at=181)
    expect("the builder's session cannot take the grader badge", rc != 0, out)
    rc, out = run("assign", "EMP-02", "--session", "local_bbb", at=182)
    expect("the grader gets its own session", rc == 0, out)

    rc, out = run("clock-in", "--badge", b1, at=200)
    expect("the builder clocks in", rc == 0, out)
    rc, out = run("clock-in", "--badge", b1, at=201)
    expect("a second clock-in is refused", rc != 0 and "already" in out, out)
    rc, out = run("clock-in", "--badge", g1, at=210)
    rc, out = run("progress", "--badge", g1, "--pct", "30", "--eta", "40m", "--note", "pinning seeds", at=600)
    expect("progress revises the finish", rc == 0 and "30%" in out, out)
    rc, out = run("fail", "--badge", g1, "--what", "G99 VOID on the harness", "--lane", "G99", "--verdict", "VOID", at=700)
    expect("a failure report is numbered", rc == 0 and re.search(r"reported R\d+", out), out)

    rc, out = run("progress", "--badge", b1, "--pct", "80", at=4000)

    # the injected clock: the builder (60 min estimate, in at +200 s, last heard at +4000 s) is OVERDUE once
    # 15 min past its finish; the grader, silent for 45 min after its last post, is STALE
    c = crew(Path(env["FOUNDRY_PATHS_OFFICE"]), t0 + 200 + 3600 + OVERDUE_S + 60)
    st = {b["id"]: b["status"] for b in c["badges"]}
    expect("OVERDUE past the estimate", st["EMP-01"] == "OVERDUE", str(st))
    c = crew(Path(env["FOUNDRY_PATHS_OFFICE"]), t0 + 200 + 30 * 60)
    st = {b["id"]: b["status"] for b in c["badges"]}
    expect("UP inside the estimate", st["EMP-01"] == "UP", str(st))
    c = crew(Path(env["FOUNDRY_PATHS_OFFICE"]), t0 + 700 + STALE_S + 60)
    st = {b["id"]: b["status"] for b in c["badges"]}
    expect("STALE after 45 min of silence", st["EMP-02"] == "STALE", str(st))
    expect("the finish follows the last progress post", next(b for b in c["badges"] if b["id"] == "EMP-02")["eta"] == t0 + 600 + 40 * 60)

    # the resource queue: a grader waiting in rq.queue.json with a fresh beat is not STALE, and a running job is a hold
    d = Path(env["FOUNDRY_PATHS_OFFICE"])
    late = 700 + STALE_S + 60
    (d / "rq.queue.json").write_text(json.dumps([
        {"id": "EMP-02", "job": "dry-grade", "prio": 5, "at": t0 + 900, "beat": t0 + late - 10},
        {"id": "MGR-1-sweep", "job": "counted sweep G1", "prio": 0, "at": t0 + 950, "beat": t0 + late - 5, "all": True},
        {"id": "EMP-09", "job": "left the queue", "prio": 5, "at": t0 + 100, "beat": t0 + 200}]), encoding="utf-8")
    (d / "rq.lock").mkdir()
    (d / "rq.lock" / "holder").write_text("EMP-01\n", encoding="utf-8")
    (d / "rq.lock" / "hold.json").write_text(json.dumps({"id": "EMP-01", "job": "unit tests", "since": t0 + late - 300,
                                                          "max": 1800, "lane": "main"}), encoding="utf-8")
    c = crew(d, t0 + late)
    by = {b["id"]: b for b in c["badges"]}
    expect("a badge waiting in the queue is not STALE", by["EMP-02"]["status"] == "UP" and "queued" in by["EMP-02"]["vm"], str(by["EMP-02"]))
    expect("a badge holding a seat says so", by["EMP-01"]["vm"] == "holds main", str(by["EMP-01"].get("vm")))
    expect("a waiter that stopped polling is left out", [e["id"] for e in c["vm"]["queue"]] == ["MGR-1-sweep", "EMP-02"], str(c["vm"]["queue"]))
    expect("a queued counted sweep is named", c["vm"]["sweeps"] == ["MGR-1-sweep"], str(c["vm"]["sweeps"]))
    expect("a waiting badge keeps its own last punch as heard", by["EMP-02"]["heard"] == t0 + 700, str(by["EMP-02"]["heard"]))
    dead = {"holds": [{"lane": "main", "id": "MGR-1-sweep", "since": t0, "overdue": True},
                      {"lane": "side", "id": "EMP-5-dry-sweep", "since": t0, "overdue": False}], "queue": []}
    sw = sweeps_of(dead, t0 + late)
    expect("a sweep hold past its limit reads DEAD?, and only a badge's own sweep id counts",
           len(sw) == 1 and sw[0]["dead"] and "DEAD?" in sw[0]["text"], str(sw))
    rc, out = run("roster", at=late)
    expect("the roster shows holders, waiters and the sweep warning",
           rc == 0 and "seat main: EMP-01" in out and "waiting 1. MGR-1-sweep" in out and "COUNTED SWEEP" in out, out)
    expect("the roster asks for the manager's session", "session not recorded" in out, out)
    # the builder queued past its finish is not OVERDUE; holding a seat past it, it is
    over = 200 + 3600 + OVERDUE_S + 120
    (d / "rq.queue.json").write_text(json.dumps([
        {"id": "EMP-01", "job": "unit tests", "prio": 5, "at": t0 + over - 600, "beat": t0 + over - 5}]), encoding="utf-8")
    (d / "rq.lock" / "holder").write_text("EMP-09\n", encoding="utf-8")
    (d / "rq.lock" / "hold.json").write_text(json.dumps({"id": "EMP-09", "job": "x", "since": t0 + over - 60,
                                                          "max": 1800, "lane": "main"}), encoding="utf-8")
    by = {b["id"]: b for b in crew(d, t0 + over)["badges"]}
    expect("a badge whose job waits in the queue past its finish is not OVERDUE", by["EMP-01"]["status"] == "UP", str(by["EMP-01"]))
    # past its finish while its own job holds a seat, it is OVERDUE and says the job is running
    (d / "rq.queue.json").write_text("[]", encoding="utf-8")
    (d / "rq.lock" / "hold.json").write_text(json.dumps({"id": "EMP-01", "job": "unit tests", "since": t0 + over - 60,
                                                          "max": 1800, "lane": "main"}), encoding="utf-8")
    by = {b["id"]: b for b in crew(d, t0 + over)["badges"]}
    rc, out = run("roster", at=over)
    expect("OVERDUE while its own job holds a seat reads 'OVERDUE (<resource>: holds main, N of M min)' in crew and the roster",
           by["EMP-01"]["status"] == "OVERDUE" and by["EMP-01"]["status_text"] == f"OVERDUE ({RES}: holds main, 1 of 30 min)"
           and f"EMP-01 builder-1 builder session local_aaa: OVERDUE ({RES}: holds main, 1 of 30 min)" in out,
           str(by["EMP-01"].get("status_text")) + out)
    expect("OVERDUE with no hold keeps the plain word", next(b for b in crew(d, t0 + over)["badges"] if b["id"] == "EMP-02")
           .get("status_text") == next(b for b in crew(d, t0 + over)["badges"] if b["id"] == "EMP-02")["status"])
    (d / "rq.lock" / "hold.json").write_text(json.dumps({"id": "EMP-09", "job": "x", "since": t0 + over - 60,
                                                          "max": 1800, "lane": "main"}), encoding="utf-8")
    # the grader waits on EMP-01's job (--waiting-on), so while that job is queued it is neither STALE
    # nor OVERDUE; its last post names the wait, and the roster shows it
    rc, out = run("progress", "--badge", g1, "--pct", "40", "--eta", "10m", "--waiting-on", "EMP-01", at=over - 60)
    expect("progress takes --waiting-on", rc == 0 and "waits on EMP-01" in out, out)
    rc, out = run("progress", "--badge", g1, "--pct", "40", "--waiting-on", "EMP 01; rm", at=over - 59)
    expect("--waiting-on takes one id only", rc != 0, out)
    (d / "rq.queue.json").write_text(json.dumps([
        {"id": "EMP-01", "job": "unit tests", "prio": 5, "at": t0 + over - 600, "beat": t0 + over + STALE_S - 5}]), encoding="utf-8")
    by = {b["id"]: b for b in crew(d, t0 + over + STALE_S)["badges"]}
    expect("a badge waiting on a queued job is neither STALE nor OVERDUE",
           by["EMP-02"]["status"] == "UP" and "waits on EMP-01" in (by["EMP-02"]["vm"] or ""), str(by["EMP-02"]))
    (d / "rq.queue.json").write_text(json.dumps([
        {"id": "MGR-1-counted-G1", "job": "counted G1", "prio": 0, "at": t0 + over, "beat": t0 + over + STALE_S - 5, "all": True}]),
        encoding="utf-8")
    c = crew(d, t0 + over + STALE_S)
    expect("a single counted run (<badge>-counted-<lane>) freezes like a sweep", c["vm"]["sweeps"] == ["MGR-1-counted-G1"],
           str(c["vm"]["sweeps"]))
    rc, out = run("progress", "--badge", g1, "--pct", "40", "--eta", "10m", "--waiting-on", "MGR-1", at=over + STALE_S - 60)
    by = {b["id"]: b for b in crew(d, t0 + over + STALE_S)["badges"]}
    expect("--waiting-on a badge id covers its suffixed queue ids (MGR-1 -> MGR-1-counted-G1)",
           "waits on MGR-1" in (by["EMP-02"]["vm"] or ""), str(by["EMP-02"]))
    rc, out = run("progress", "--badge", g1, "--pct", "40", at=over + STALE_S - 59)  # the wait ends with a plain post
    by = {b["id"]: b for b in crew(d, t0 + over + 3 * STALE_S)["badges"]}
    expect("after a plain post the old wait no longer covers the badge", by["EMP-02"]["status"] == "STALE", str(by["EMP-02"]))
    # ids match case-insensitively; a prio-0 or whole-resource job under a plain id is flagged
    expect("a counted id matches in any case", bool(SWEEP_ID.fullmatch("mgr-1-counted-g23")) and not SWEEP_ID.fullmatch("EMP-5-dry-sweep"))
    um = unmarked_counted({"holds": [{"id": "MGR-3", "all": True}, {"id": "MGR-1-counted-G1", "all": True}],
                           "queue": [{"id": "EMP-3", "prio": 0, "all": False}, {"id": "EMP-4", "prio": 5, "all": False}]})
    expect("a prio-0 or all-seats job under a plain id is flagged as a possible counted run", um == ["MGR-3", "EMP-3"], str(um))
    # an all-seats job whose text says dev is not flagged, but named; a prio-0 one is always flagged
    dv = {"holds": [{"id": "EMP-18", "all": True, "prio": 5, "job": "G7 then G20 (dev runs, not counted)"}],
          "queue": [{"id": "EMP-19", "all": True, "prio": 5, "job": "Dev G23 dry grade"},
                    {"id": "EMP-7", "all": True, "prio": 5, "job": "tools/dev-run G18"},
                    {"id": "EMP-8", "all": True, "prio": 0, "job": "dev run G1"},
                    {"id": "EMP-9", "all": True, "prio": 5, "job": "G18 counted"}]}
    expect("a dev all-seats job (by its words, or by the profile's measure.dev command) is not a possible counted run; "
           "a prio-0 one is, whatever its text",
           unmarked_counted(dv) == ["EMP-8", "EMP-9"] and dev_uncounted(dv) == ["EMP-18", "EMP-19", "EMP-7"],
           f"{unmarked_counted(dv)} {dev_uncounted(dv)}")
    # whole words ("devfs", "device", "developer" are not dev); prio "0" as a string is prio 0
    must_warn = ["devfs counted G18", "device lane G21 counted run", "developer ci", "G18 counted"]
    mw = {"holds": [], "queue": [{"id": f"EMP-{20 + i}", "all": True, "prio": 5, "job": t} for i, t in enumerate(must_warn)]
          + [{"id": "EMP-30", "all": True, "prio": 5, "job": "dev runs G7, G20 (not counted)"},
             {"id": "EMP-31", "all": True, "prio": "0", "job": "dev run G1"}]}
    expect("a dev-prefixed-word or no-dev text still warns; 'dev runs ... (not counted)' is still dev",
           unmarked_counted(mw) == [f"EMP-{20 + i}" for i in range(len(must_warn))] + ["EMP-31"]
           and dev_uncounted(mw) == ["EMP-30"], f"{unmarked_counted(mw)} {dev_uncounted(mw)}")
    # the job text never makes a job counted. A dev run's text that names the counted run it precedes
    # is dev; a counted run is known by its -counted id or prio 0, whatever its text
    h19 = {"holds": [{"id": "EMP-18", "all": True, "prio": 5, "lane": "main",
                      "job": "G25 dev run 15 at the merged tip (option a, before MGR-6's counted G25; EMP-19 dry-grades)"}],
           "queue": [{"id": "EMP-60", "all": True, "prio": 5, "job": "G18 dev run; grade the counted run after"},
                     {"id": "EMP-61", "all": True, "prio": 0, "job": "dev run G1 (not counted)"},
                     {"id": "MGR-9-counted-G25", "all": True, "prio": 0, "job": "dev", "at": 0}]}
    expect("a dev text naming a counted run is dev; prio 0 and a -counted id decide, not the text",
           unmarked_counted(h19) == ["EMP-61"] and dev_uncounted(h19) == ["EMP-18", "EMP-60"]
           and sweep_ids(h19, 0) == ["MGR-9-counted-G25"], f"{unmarked_counted(h19)} {dev_uncounted(h19)} {sweep_ids(h19, 0)}")
    expect("prio stored as the string '0' counts as prio 0", is_prio0({"prio": "0"}) and not is_prio0({"prio": None}))
    # "not counted", "uncounted" and "(dev" read as dev; the bare word "dev" in a
    # counted run's text ("on the dev rig", "dev-built tip", "after the dev fix") does not, so the backstop still warns
    nd = {"holds": [], "queue": [{"id": f"EMP-{40 + i}", "all": True, "prio": 5, "job": t} for i, t in enumerate(
        ["G23 dry grade (not counted)", "uncounted G7 calibration", "G20 (dev)", "G18 Not Counted",
         "tools/ci (dev, not counted)"])]
        + [{"id": f"EMP-{50 + i}", "all": True, "prio": 5, "job": t} for i, t in enumerate(
            ["G18 rerun after the dev fix", "G24 measuring run on the dev rig", "G25 sweep, dev-built tip",
             "G23 final on main 044076c5 (fix from dev branch)", "G18 2>/dev/null rerun", "G18 counted, after a dev fix",
             "G25 sweep (dev-built tip)", "G24 measuring (dev rig, seats main+side)"])]}
    expect("'not counted', 'uncounted' and '(dev' mark a dev run; the bare word dev ('dev rig', 'dev-built', 'dev fix') "
           "and a counted text do not",
           dev_uncounted(nd) == [f"EMP-{40 + i}" for i in range(5)] and unmarked_counted(nd) == [f"EMP-{50 + i}" for i in range(8)],
           f"{unmarked_counted(nd)} {dev_uncounted(nd)}")
    # a wait covers only a badge holding no seat, and ends when the waited-on hold passes its --max
    T = over + 3 * STALE_S + 100
    (d / "rq.seats").write_text("main\nside\n", encoding="utf-8")
    (d / "rq.lock" / "hold.json").write_text(json.dumps({"id": "EMP-09", "job": "x", "since": t0 + T - 100, "max": 1800,
                                                          "lane": "main"}), encoding="utf-8")
    (d / "rq.lock.side").mkdir()
    (d / "rq.lock.side" / "hold.json").write_text(json.dumps({"id": "EMP-01", "job": "y", "since": t0 + T - 100, "max": 7200,
                                                              "lane": "side"}), encoding="utf-8")
    run("progress", "--badge", g1, "--pct", "50", "--eta", "1m", "--waiting-on", "EMP-09", at=T)
    run("progress", "--badge", b1, "--pct", "90", "--waiting-on", "EMP-09", at=T)
    by = {b["id"]: b for b in crew(d, t0 + T + 1000)["badges"]}
    expect("a waiter past its finish is UP while the waited-on hold is inside its --max", by["EMP-02"]["status"] == "UP", str(by["EMP-02"]))
    expect("a badge holding a seat itself is OVERDUE despite --waiting-on", by["EMP-01"]["status"] == "OVERDUE", str(by["EMP-01"]))
    by = {b["id"]: b for b in crew(d, t0 + T + 1800)["badges"]}
    expect("the wait ends when the waited-on hold passes its --max", by["EMP-02"]["status"] == "OVERDUE", str(by["EMP-02"]))
    shutil.rmtree(d / "rq.lock.side")
    (d / "rq.seats").unlink()
    (d / "rq.queue.json").write_text("[]", encoding="utf-8")
    shutil.rmtree(d / "rq.lock")
    c = crew(d, t0 + late)
    expect("with no queue entry the silent grader is STALE again",
           next(b for b in c["badges"] if b["id"] == "EMP-02")["status"] == "STALE")

    # amend: the manager widens a job; the time clock keeps what it was
    rc, out = run("amend", "EMP-02", "--by", mgr, "--add-files", "gym/prereg/G8.json", "--job", "grade G99 and G8", at=4100)
    expect("the manager amends a badge", rc == 0 and "gym/prereg/G8.json" in out, out)
    rc, out = run("amend", "EMP-02", "--by", g1, "--job", "x", at=4101)
    expect("only the manager amends", rc != 0, out)
    rc, out = run("amend", "EMP-02", "--by", mgr, at=4102)
    expect("an empty amend is refused", rc != 0 and "at least one" in out, out)
    ev = [e for e in read_events(d) if e["ev"] == "amend"]
    expect("the amend is logged under the manager with the old values",
           len(ev) == 1 and ev[0]["id"] == "MGR-1" and ev[0]["for"] == "EMP-02" and ev[0]["was"]["job"] == "grade G99", str(ev))
    # amend replaces a wrong file list and moves the badge onto the resource queue
    # a pattern whose folder does not exist is refused (exit 2) and changes nothing, unless --force-files
    rc, out = run("amend", "EMP-02", "--by", mgr, "--set-files", "gym/prereg/G8.json, src/no-such-part/**", "--rq", at=4104)
    rec2 = read_roster(d)["badges"]["EMP-02"]
    expect("amend --set-files with a missing folder is refused with exit 2, naming the pattern, and changes nothing",
           rc == 2 and "src/no-such-part/**" in out and "src/no-such" not in rec2["files"], out)
    rc, out = run("amend", "EMP-02", "--by", mgr, "--set-files", "gym/prereg/G8.json, src/no-such-part/**", "--rq",
                  "--force-files", at=4104)
    rec2 = read_roster(d)["badges"]["EMP-02"]
    expect("amend --set-files replaces the list and --rq puts the badge on the queue",
           rc == 0 and rec2["files"].startswith("gym/prereg/G8.json, src/") and rec2["vmdir"] == RQ, out)
    expect("a forced pattern whose folder does not exist is still warned about", "src/no-such-part" in out and "! " in out, out)
    # amend ends with the brief as it is now, and `brief` reprints it for the manager only
    expect("amend reprints the badge line and the amended brief",
           "--- brief" in out and f"badge: {PRE} ID:EMP-02" in out and "Files you own: gym/prereg/G8.json, src/" in out, out)
    rc, out = run("brief", "EMP-02", "--by", mgr, at=4104)
    expect("office.py brief reprints the badge line and the full brief from the roster",
           rc == 0 and f"badge: {g1}" in out and "--- brief" in out and "Job: grade G99 and G8" in out
           and "Files you own: gym/prereg/G8.json" in out and "clock-in --badge" in out, out)
    expect("the brief is built from the profile: the project's name, the employee skill, the tool's own path, the "
           "resource's name, and no interpreter but the profile's",
           "You are a Testbed employee" in out and "invoke the foundry-employee skill" in out
           and (proj / "scripts" / "foundry" / "office.py").as_posix() in out and "The rig: through the queue only" in out
           and "FOUNDRY_SEAT" in out and prof().py + " " in out, out)
    expect("a grader's brief names what it owns and what it never opens, from the profile",
           "never open src/" in out and "you own only gym/prereg, gym/lanes, gym/run.py" in out, out)
    rc, out = run("brief", "EMP-02", "--by", g1, at=4104)
    expect("only the manager reprints a brief", rc != 0 and "not the current manager" in out, out)
    rc, out = run("amend", "EMP-02", "--by", mgr, "--add-files", "x", "--set-files", "y", at=4105)
    expect("--add-files and --set-files together are refused", rc != 0, out)
    expect("files_warnings: a new file in an existing folder is fine, a missing folder is not",
           files_warnings("scripts/foundry/new-file.py, scripts/foundry/*.py", ROOT) == []
           and len(files_warnings("src/nope-x/**", ROOT)) == 1)
    # --files that covers a file the profile's measure.vendored_paths names warns (hire, amend) and the brief names it
    expect("vendored_files reads the profile's paths and fills a glob in from the checkout",
           vendored_files(ROOT) == ["gym/gym_kit.py", "gym/kit2.py"], str(vendored_files(ROOT)))
    vw = vendored_warnings("gym/run.py, gym/gym_kit.py", ROOT)
    expect("a vendored file in --files warns, naming the file and the profile key",
           len(vw) == 1 and "gym/gym_kit.py" in vw[0] and "measure.vendored_paths" in vw[0] and "kit2" not in vw[0], str(vw))
    expect("a broad pattern covering both warns once with both; unrelated files and free text do not",
           vendored_hits("gym/**", ROOT) == ["gym/gym_kit.py", "gym/kit2.py"] and len(vendored_warnings("gym/**", ROOT)) == 1
           and vendored_warnings("gym/lanes/g18_hardening.py, scripts/foundry/office.py, the review file only", ROOT) == []
           and vendored_warnings("", ROOT) == [] and vendored_warnings("gym/x.py", tmp / "no-such-base") == [])
    os.environ["FOUNDRY_PROFILE"] = str(tmp / "bare.toml")
    expect("with no measure.vendored_paths in the profile nothing is vendored",
           vendored_files(ROOT) == [] and vendored_warnings("gym/**", ROOT) == [], str(vendored_files(ROOT)))
    os.environ.pop("FOUNDRY_PROFILE")
    rc, out = run("assign", "MGR-1", "--session", "local_mgr", at=4103)
    rc2, out2 = run("roster", at=4104)
    expect("a manager's session is recorded and shown", rc == 0 and "session local_mgr" in out2, out + out2)

    # the brief: the manager on the clock, the queue rule, and the state's known tooling bugs
    (tmp / "state.json").write_text(json.dumps(st2), encoding="utf-8")
    rc, out = run("hire", "--by", mgr, "--name", "temp-1", "--role", "scout", "--kind", "temp", "--job", "read", "--eta", "30m",
                  "--rq", at=4200)
    expect("a --rq hire is refused for no other --rq badge and its brief names rq.py run --id",
           rc == 0 and re.search(r'rq\.py"? run --id TMP-', out) and (proj / "scripts" / "foundry" / "rq.py").as_posix() in out, out)
    tid = (re.search(r"hired (TMP-\d+)", out) or re.search(r"ID:(TMP-\d+)", out))
    tid = tid.group(1) if tid else "TMP-?"
    expect("a hired temp's brief keeps scratch files in a folder named for its badge id, under the session's "
           "shared scratch folder", "Scratch: keep every scratch file in a folder of its own named for your badge id, "
           "under the scratch folder your session gives you, which other temps share (<scratchpad>/" + tid + "/), never "
           "loose and never in another badge's folder." in out and tid != "TMP-?", out)
    t1 = badge_of(out)
    expect("a temp's brief names the manager, the queue rule and known tooling bugs, and tells it to message nobody",
           rc == 0 and "\nManager at " in out and "known bug 1" in out and "(rq.py run)" in out
           and "can neither replace the first's entry nor be freed by its release" in out
           and "cannot message it" in out and "message the manager" not in out, out)
    rc, out = run("hire", "--by", mgr, "--name", "temp-2", "--role", "scout", "--kind", "temp", "--job", "read", "--eta", "30m",
                  "--rq", at=4201)
    expect("two badges may both take --rq", rc == 0 and "hired TMP-" in out, out)
    rc, out = run("hire", "--by", mgr, "--name", "temp-3", "--role", "scout", "--kind", "temp", "--job", "read", "--eta", "30m",
                  "--rq", "--seat", "side", at=4202)
    expect("--rq with --seat is refused", rc == 3 and "give one" in out, out)
    rc, out = run("clock-in", "--badge", t1, at=4210)
    rc, out = run("end-shift", "--by", mgr, at=4300)
    c = crew(d, t0 + 4301)
    by = {b["id"]: b for b in c["badges"]}
    expect("end-shift keeps a working temp and clocks out one that never came in",
           rc == 0 and by["TMP-01"]["on"] and by["TMP-02"]["result"] == "lost", out)
    crew_file = d / "end-shift-crew.json"
    rc, out = run("end-shift", "--by", mgr, "--lose-temps", "--out", str(crew_file), at=4310)
    expect("end-shift --lose-temps clocks the working temp out",
           rc == 0 and not next(b for b in crew(d, t0 + 4311)["badges"] if b["id"] == "TMP-01")["on"], out)
    wrote = json.loads(crew_file.read_text(encoding="utf-8")) if crew_file.exists() else None
    expect("end-shift --out writes the crew list as JSON",
           isinstance(wrote, list) and any(x.startswith("TMP-01 ") for x in wrote), out)
    n_before = len(read_events(d))
    rc, out = run("end-shift", "--by", mgr, "--out", str(d / "no-such-dir" / "crew.json"), at=4320)
    expect("end-shift --out into a missing folder is refused before any event is written",
           rc != 0 and len(read_events(d)) == n_before and not (d / "no-such-dir").exists(), out)
    # end-shift runs flow.py and plan_flow.py selftest and the project's commands.end_shift, a NOTE for each with a problem
    stubs = {"scripts/foundry/flow.py": "print('flow selftest: 3 stages, 0 problems')\n",
             "scripts/foundry/plan_flow.py": "print('p flow selftest: 2 step, 2 problems')\n",
             "scripts/own_check.py": "import sys\nprint('docs/parts.html is behind: drawn at x')\nsys.exit(1)\n"}
    own = f'"{Path(sys.executable).as_posix()}" "{(proj / "scripts/own_check.py").as_posix()}"'
    for rel, text in stubs.items():
        put(proj, rel, text)
    rc, out = runner({**env, "FOUNDRY_COMMANDS_END_SHIFT": own})("end-shift", "--by", mgr, at=4330)
    for rel in stubs:
        (proj / rel).unlink()
    expect("end-shift prints a NOTE for plan_flow.py selftest and the project's own check with a problem, none for a clean flow.py",
           rc == 0 and "NOTE: plan_flow.py selftest has a problem now (exit 0: p flow selftest: 2 step, 2 problems)" in out
           and f"NOTE: {own} has a problem now (exit 1: docs/parts.html is behind" in out
           and "NOTE: flow.py selftest" not in out, out)

    # the crew's own tools: me, status, progress --run, runs, the queued start, handin, the clock-out sha check
    n_ev = len(read_events(d))
    rc, out = run("me", "--badge", b1, at=4400)
    expect("me reprints the brief, the manager and the place in the queue without a punch",
           rc == 0 and "--- your brief" in out and "Job: build the thing" in out and "manager on the clock: MGR-1" in out
           and "your queued job: none" in out and len(read_events(d)) == n_ev, out)
    expect("me reprints the per-badge scratch line with the badge id", "(<scratchpad>/EMP-01/), never loose" in out,
           out)
    rc, out = run("me", "--badge", g1, at=4401)
    expect("me lists what the manager amended", rc == 0 and "amended" in out and "grade G99" in out, out)
    rc, out = run("status", at=4402)
    expect("status without a badge is the roster", rc == 0 and "Crew office" in out, out)
    rc, out = run("status", "--badge", b1, at=4403)
    expect("status with a badge is me", rc == 0 and "--- your brief" in out, out)
    rundir = tmp / "wt" / "out" / "gym" / "G99" / "run-1"
    rundir.mkdir(parents=True)
    rc, out = run("progress", "--badge", b1, "--pct", "85", "--run", str(rundir), at=4410)
    expect("progress --run records the folder's absolute path", rc == 0 and rundir.resolve().as_posix() in out, out)
    r = subprocess.run([sys.executable, str(OFFICE), "progress", "--badge", b1, "--pct", "85", "--run", "out/gym/G99/run-1"],
                       capture_output=True, text=True, encoding="utf-8", env={**env, "FOUNDRY_NOW": str(t0 + 4410.5)},
                       cwd=tmp / "wt", timeout=60)
    expect("progress --run takes a path relative to the caller's folder", r.returncode == 0 and rundir.resolve().as_posix() in r.stdout, r.stdout + r.stderr)
    rc, out = run("progress", "--badge", b1, "--pct", "85", "--run", str(tmp / "no-such-run"), at=4411)
    expect("progress --run refuses a folder that is not there", rc != 0 and "no such folder" in out, out)
    rc, out = run("runs", at=4412)
    expect("runs lists the posted folder once, with its badge",
           rc == 0 and "EMP-01" in out and out.count(rundir.resolve().as_posix()) == 1, out)
    rc, out = run("runs", "--id", "EMP-02", at=4412)
    expect("runs --id keeps to that badge", rc == 0 and "no run folder posted by EMP-02" in out, out)
    rc, out = run("roster", at=4413)
    expect("the roster shows a posted run folder", rc == 0 and "run: " + rundir.resolve().as_posix() in out, out)
    T2 = t0 + 4420
    rqx = {"seats": ["main", "side"],
           "holds": [{"lane": "main", "id": "EMP-09", "since": T2 - 600, "max": 3600},
                     {"lane": "side", "id": "EMP-09", "since": T2 - 600, "max": 3600}],
           "queue": [{"id": "EMP-03", "all": True, "max": 1800}, {"id": "EMP-01", "max": 900, "lane": None},
                     {"id": "EMP-02-dry", "max": 900, "lane": "side"}]}
    est = lambda i: rq_start_estimate(rqx, i, T2)
    expect("the start estimate adds the holds' limits and the waiters ahead",
           est("EMP-03") == (T2 + 3000, None) and est("EMP-01") == (T2 + 4800, None)
           and est("EMP-02") == (T2 + 5700, None) and est("EMP-07") == (None, None),  # EMP-01 took side on the tie
           str([est(i) for i in ("EMP-03", "EMP-01", "EMP-02")]))
    rqx["holds"][0]["max"] = 60
    expect("with a hold past its own --max the start is unknown, never 'next'",
           est("EMP-01")[0] is None and "past its own --max" in est("EMP-01")[1], str(est("EMP-01")))
    # the same through the office's files: rq.queue.json's max/lane/any, crew(), the roster's and me's lines
    (d / "rq.seats").write_text("main\nside\n", encoding="utf-8")
    for lk, hid in ((d / "rq.lock", "EMP-09"), (d / "rq.lock.side", "EMP-08")):
        lk.mkdir()
        (lk / "hold.json").write_text(json.dumps({"id": hid, "job": "x", "since": T2 - 600, "max": 3600,
                                                  "lane": "main" if lk.name == "rq.lock" else "side"}), encoding="utf-8")
    (d / "rq.queue.json").write_text(json.dumps([
        {"id": "EMP-07", "job": "a", "prio": 2, "at": T2 - 50, "beat": T2, "max": 1200, "any": True},
        {"id": "EMP-01", "job": "b", "prio": 5, "at": T2 - 40, "beat": T2, "max": 900}]), encoding="utf-8")
    me1 = next(b for b in crew(d, T2)["badges"] if b["id"] == "EMP-01")
    expect("a queue entry with no seat waits for the default seat; the any-seat waiter ahead takes the other on a tie, "
           "as the queue does",
           me1["vm_start"] == T2 + 3000 and me1["vm_start_why"] is None, str((me1["vm_start"], me1["vm_start_why"])))
    over_rq = {"seats": ["main", "side"], "holds": [{"lane": "side", "id": "EMP-08", "since": T2 - 9000, "max": 60}],
               "queue": [{"id": "EMP-01", "max": 900, "lane": "main"}, {"id": "EMP-02", "max": 900, "lane": "side"}]}
    any_rq = {**over_rq, "queue": [{"id": "EMP-01", "max": 900, "lane": None}, {"id": "EMP-02", "max": 900, "lane": None}]}
    expect("an any-seat waiter takes the free seat, not the one whose hold is overdue; the next one behind it is known too",
           rq_start_estimate(any_rq, "EMP-01", T2) == (T2, None) and rq_start_estimate(any_rq, "EMP-02", T2) == (T2 + 900, None),
           str([rq_start_estimate(any_rq, i, T2) for i in ("EMP-01", "EMP-02")]))
    expect("an overdue hold makes only the starts that need its seat unknown",
           rq_start_estimate(over_rq, "EMP-01", T2) == (T2, None) and rq_start_estimate(over_rq, "EMP-02", T2)[0] is None,
           str([rq_start_estimate(over_rq, i, T2) for i in ("EMP-01", "EMP-02")]))
    rc, out = run("roster", at=4420)
    rc2, out2 = run("me", "--badge", b1, at=4420)
    expect("the roster and me print the start as an estimate, not a bound",
           "queue start about" in out and "an estimate, not a bound" in out and "at the latest" not in out + out2
           and "your queued job: queued (place 2 of 2); start about" in out2, out + out2)
    expect("the roster names the resource and its seats, never a lane, for the queue",
           f"  {RES} (a running job is a hold" in out and "seat main: EMP-09" in out and "seat side: EMP-08" in out
           and "lane main" not in out and "lane side" not in out, out)
    (d / "rq.queue.json").write_text(json.dumps([
        {"id": "EMP-01", "job": "b", "prio": 5, "at": T2 - 40, "beat": T2 + 3600, "max": 900}]), encoding="utf-8")
    rc, out = run("roster", at=4420 + 3600)  # both holds are now past their --max
    expect("the roster says unknown, with no estimate wording, when a hold ahead is overdue",
           "queue start unknown: EMP-09's hold on main is past its own --max" in out and "past its own --max (an estimate" not in out, out)
    rc, out = run("me", "--badge", b1, "--json", at=4420)
    expect("me takes no --json", rc == 2, out)
    (d / "rq.queue.json").write_text(json.dumps([
        {"id": "MGR-1-counted-G1", "job": "counted", "prio": 0, "at": T2, "beat": T2, "all": True}]), encoding="utf-8")
    rc, out = run("me", "--badge", b1, at=4420)
    expect("me says FREEZE while a counted run is queued", rc == 0 and "FREEZE" in out, out)

    # no shared resource in the profile: the same office files are not read, no queue line is printed in the roster,
    # the brief or me, and --rq and --seat are refused with the key to set
    nr = {"FOUNDRY_PROFILE": str(tmp / "no-resource.toml")}
    rc, out = run("roster", at=4420, **nr)
    rc2, out2 = run("me", "--badge", b1, at=4420, **nr)
    expect("with no [resource] name the roster and me print no queue line, hold or freeze",
           rc == 0 and rc2 == 0 and all(x not in out + out2 for x in ("seat main", "waiting 1.", "COUNTED", "FREEZE:", "FREEZE by",
                                                                     "queued job", "counted run in the queue", "rq.py", "--waiting-on"))
           and "you see it as FREEZE in `" in out2,  # the brief's own sentence is the one place the word stays
           out + out2)
    os.environ.update(nr)
    c_nr = crew(d, T2)
    expect("with no [resource] name crew() reports no hold, waiter or sweep",
           not has_resource() and c_nr["vm"] == {"holds": [], "queue": [], "sweeps": [], "unmarked": [], "dev": []}
           and all(b["vm"] is None and b["vm_start"] is None for b in c_nr["badges"]), str(c_nr["vm"]))
    os.environ.pop("FOUNDRY_PROFILE")
    for flag in (("--rq",), ("--seat", "side")):
        n_badges = len(read_roster(d)["badges"])
        rc, out = run("hire", "--by", mgr, "--name", "nr-1", "--role", "scout", "--kind", "temp", "--job", "read",
                      "--eta", "30m", *flag, at=4421, **nr)
        expect(f"with no [resource] name hire {flag[0]} is refused, naming the key to set, and mints nothing",
               rc == 3 and "[resource] name" in out and ".foundry/foundry.toml" in out
               and len(read_roster(d)["badges"]) == n_badges, out)
    rc, out = run("amend", "EMP-01", "--by", mgr, "--rq", at=4422, **nr)
    expect("with no [resource] name amend --rq is refused the same way",
           rc == 3 and "[resource] name" in out and not read_roster(d)["badges"]["EMP-01"].get("vmdir") == RQ, out)
    rc, out = run("hire", "--by", mgr, "--name", "nr-2", "--role", "grader", "--kind", "session", "--job", "grade G77",
                  "--eta", "30m", "--lane", "G77", at=4423, **nr)
    expect("with no [resource] name a brief (a grader's too) has no queue, seat, waiting-on or counted-sweep line",
           rc == 0 and "--- brief" in out and all(x not in out for x in ("rq.py", "through the queue", "its queue", "Seat:",
                                                                          "place in the queue", "--waiting-on",
                                                                          "COUNTED SWEEP", "FOUNDRY_SEAT")), out)
    run("clock-out", "--by", mgr, "--id", parse_line(badge_of(out))[0]["ID"] if rc == 0 else "EMP-00", "--result", "lost", at=4424)

    (d / "rq.queue.json").write_text("[]", encoding="utf-8")
    shutil.rmtree(d / "rq.lock")
    shutil.rmtree(d / "rq.lock.side")
    (d / "rq.seats").unlink()
    expect("owned patterns: a folder, a glob, braces and a file cover their paths; free text and a bare word are set aside",
           owned_patterns("src/a/**, ./scripts/office.py; docs/x (new), the review file only, none, src/{b,c}/core") ==
           (["src/a/**", "scripts/office.py", "docs/x", "src/b/core", "src/c/core"], ["the review file only", "none"])
           and owns(["src/a/**", "gym/lanes"], "src/a/core/lib.py") and owns(["gym/lanes"], "gym/lanes/g1.py")
           and owns(["scripts/*.py"], "scripts/office.py") and not owns(["src/a/**"], "src/ab/x.py"),
           str(owned_patterns("src/a/**, ./scripts/office.py; docs/x (new), the review file only, none, src/{b,c}/core")))
    p2 = owned_patterns("src/{a,b}/{core,tests}, docs/x.md (new, see {a,b}), scripts, nope", ROOT)
    expect("owned patterns: two brace groups expand, a note with a brace is dropped, a bare word that exists is a path",
           p2 == (["src/a/core", "src/a/tests", "src/b/core", "src/b/tests", "docs/x.md", "scripts"], ["nope"])
           and owns(p2[0], "src/b/tests/t.py") and owns(p2[0], "scripts/office.py"), str(p2))
    gcw = lambda s: bool(GIT_CONFIG_WRITE.search(s))
    expect("the git-config pattern catches a write and passes a read",
           gcw('git config user.name "sweep-check-test"') and gcw("git -C $wt config --local user.email t@example.invalid")
           and gcw('git config user.name "$(git config --get user.name)-x"')
           and not gcw("git config --get user.name") and not gcw("git config user.name") and not gcw("git config --list")
           and not gcw("git config --local -l") and not gcw("git config --show-origin user.name")
           and gcw('["git", "config", "user.name", "x"]') and gcw("git config --unset user.name")
           and gcw("git config --local --unset-all user.email")
           and not gcw("git config user.name 2>/dev/null") and not gcw("name=$(git config user.name 2>/dev/null)"))
    # the project's own hand-in check, by the profile: no command, a command with no paths, a path that matches
    hc_top, hc_changed = tmp, ["src/app/core/lib.py", "docs/x.md"]
    os.environ["FOUNDRY_PROFILE"] = str(tmp / "bare.toml")
    expect("with no measure.handin_check the hand-in check is skipped and nothing is said",
           project_handin_check(hc_top, hc_changed) == (None, None, None), str(project_handin_check(hc_top, hc_changed)))
    os.environ["FOUNDRY_PROFILE"] = str(tmp / "no-paths.toml")
    hc = project_handin_check(hc_top, hc_changed)
    expect("a hand-in check with no measure.handin_check_paths is not run, and a warning names it",
           hc[0] is None and hc[2] == "not run" and "check.py" in (hc[1] or "") and "names no path" in (hc[1] or ""), str(hc))
    os.environ.pop("FOUNDRY_PROFILE")
    hc = project_handin_check(hc_top, ["docs/x.md"])
    expect("a hand-in check whose paths match no changed file is not run, and a warning names it",
           hc[0] is None and hc[2] == "not run" and "check.py" in (hc[1] or "") and "was not run" in (hc[1] or ""), str(hc))
    (tmp / "check.rc").write_text("0", encoding="utf-8")
    hc = project_handin_check(hc_top, hc_changed)
    expect("a hand-in check that exits 0 on a matching change passes with no problem and no warning", hc == (None, None, "passed"), str(hc))
    (tmp / "check.rc").write_text("7", encoding="utf-8")
    hc = project_handin_check(hc_top, hc_changed)
    expect("a hand-in check that exits non-zero is a problem that names the command, the file and its last output",
           hc[1] is None and hc[2] == "exit 7" and "exited 7" in (hc[0] or "") and "src/app/core/lib.py" in hc[0]
           and "the check ran" in hc[0], str(hc))
    (tmp / "check.rc").write_text("0", encoding="utf-8")
    # handin, against a scratch repo: main, then a branch in a linked worktree
    wt = tmp / "repo-wt"
    repo.mkdir()
    g("init", "-q", "-b", "main")
    put(repo, "src/app/core/lib.py", "A = 1\n")
    put(repo, "docs/readme.md", "x\n")
    g("add", "-A")
    g("commit", "-q", "-m", "base")
    g("worktree", "add", "-q", str(wt), "-b", "claude/job", "main")
    rc, out = run("amend", "EMP-01", "--by", mgr, "--set-files", "src/app/**", at=4430)

    handin = runner(henv, "handin", "--badge", b1, cwd=wt)

    put(wt, "src/app/tests/t.py", "def test_t():\n    pass\n")
    g("add", "-A", cwd=wt)
    g("commit", "-q", "-m", "a test", cwd=wt)
    put(wt, "leftover.txt", "x\n")
    put(wt, "report.md", "what I did\n")
    rc, out = handin("--file", "report.md", at=4440)
    expect("handin refuses a dirty tree, and the report file itself is not the leftover",
           rc == 1 and "NOT READY" in out and "not clean (1 path(s), first: leftover.txt" in out, out)
    (wt / "leftover.txt").unlink()
    out0 = out
    rc, out = handin("--file", "report.md", at=4441)
    hi = d / "handins" / "EMP-01.md"
    expect("handin passes a clean branch inside its files and writes the hand-in with the report",
           rc == 0 and "READY (0 problem" in out and hi.is_file() and "what I did" in hi.read_text(encoding="utf-8")
           and "claude/job" in hi.read_text(encoding="utf-8"), out)
    expect("a READY hand-in tells a builder in a session to clock out now, as a fix round has a new badge; one sent back does not",
           "clock out now: a fix round after the review comes under a new badge" in out and "clock out now" not in out0, out0 + out)
    expect("a hand-in whose commits change no file under measure.handin_check_paths says the check was not run, as a "
           "warning that names it", "warning  the project's hand-in check" in out and "check.py" in out
           and "was not run" in out and "hand-in check" in hi.read_text(encoding="utf-8"), out)
    (wt / "report.md").unlink()
    rc, out = handin(at=4441.5)
    expect("a re-run without --file keeps the report an earlier run filed",
           rc == 0 and "earlier run filed is kept" in out and "what I did" in hi.read_text(encoding="utf-8"), out)
    by0 = next(b for b in crew(d, t0 + 4441.6)["badges"] if b["id"] == "EMP-01")
    expect("the employee's own handin counts as heard", by0["heard"] == t0 + 4441.5, str(by0["heard"]))
    rc, out = handin("--repo", str(wt), "--by", mgr, at=4441.7, cwd=tmp)
    by0 = next(b for b in crew(d, t0 + 4441.8)["badges"] if b["id"] == "EMP-01")
    expect("a handin the manager runs (--repo, --by) is logged under the manager and is not the employee being heard",
           rc == 0 and "run by MGR-1" in hi.read_text(encoding="utf-8") and by0["heard"] == t0 + 4441.5
           and any(e["ev"] == "handin" and e["id"] == "MGR-1" and e.get("for") == "EMP-01" for e in read_events(d)),
           out)
    expect("the report an employee filed outlives the manager's run", "what I did" in hi.read_text(encoding="utf-8"))
    r = subprocess.run([sys.executable, str(OFFICE), "handin", "--badge", b1, "--repo", str(wt), "--by", g1],
                       capture_output=True, text=True, encoding="utf-8", env={**henv, "FOUNDRY_NOW": str(t0 + 4441.75)},
                       cwd=tmp, timeout=120)
    expect("--by takes the manager's line only", r.returncode == 3 and "not the current manager" in r.stderr, r.stdout + r.stderr)
    # a report in a new folder is still not the leftover; an edited tracked report is one
    put(wt, "out-notes/new/r.md", "report\n")
    rc, out = handin("--file", "out-notes/new/r.md", at=4441.8)
    expect("an untracked report in a new folder is not a leftover", rc == 0 and "not clean" not in out, out)
    h1 = d / "handins" / "EMP-01.1.md"
    expect("a hand-in with another report keeps the earlier one as <id>.1.md; two hand-ins leave two files",
           h1.is_file() and "what I did" in h1.read_text(encoding="utf-8") and "report" in hi.read_text(encoding="utf-8")
           and "what I did" not in hi.read_text(encoding="utf-8") and "kept as" in out, out)
    rc, out = handin("--file", "out-notes/new/r.md", at=4441.805)
    expect("a re-run with the same report overwrites, keeps the first round's file, and makes no third",
           h1.is_file() and "what I did" in h1.read_text(encoding="utf-8") and "report" in hi.read_text(encoding="utf-8")
           and not (d / "handins" / "EMP-01.2.md").exists() and "kept as" not in out, out)
    put(wt, "out-notes/new/other.md", "x\n")
    rc, out = handin("--file", "out-notes/new/r.md", at=4441.81)
    expect("another untracked file beside it is named by its own path", rc == 1 and "first: out-notes/new/other.md" in out, out)
    shutil.rmtree(wt / "out-notes")
    put(wt, "src/app/tests/t.py", "def test_t():\n    return None\n")
    rc, out = handin("--file", "src/app/tests/t.py", at=4441.82)
    expect("an edited tracked file passed as the report is still a leftover", rc == 1 and "src/app/tests/t.py" in out, out)
    expect("an earlier NOT READY hand-in with another report is overwritten, not kept as <id>.2.md",
           not (d / "handins" / "EMP-01.2.md").exists() and "kept as" not in out and h1.is_file(), out)
    g("checkout", "-q", "--", "src/app/tests/t.py", cwd=wt)
    # the main checkout: other people's changed paths are a warning, this badge's own are the problem
    put(repo, "docs/someone-elses.md", "x\n")
    rc, out = handin("--commits", g("rev-parse", "--short", "claude/job"), at=4441.9, cwd=repo)
    expect("in the main checkout, changed paths outside the badge's files only warn",
           rc == 0 and "not yours to commit" in out and "not clean" not in out, out)
    put(repo, "src/app/core/wip.py", "\n")
    rc, out = handin("--commits", g("rev-parse", "--short", "claude/job"), at=4441.95, cwd=repo)
    expect("in the main checkout, an uncommitted path of the badge's own is a problem", rc == 1 and "src/app/core/wip.py" in out, out)
    (repo / "src/app/core/wip.py").unlink()
    (repo / "docs/someone-elses.md").unlink()
    put(wt, "src/app/core/lib.py", "A = 2\n")
    put(wt, "docs/readme.md", "y\n")
    g("add", "-A", cwd=wt)
    g("commit", "-q", "-m", "code, and a file outside", cwd=wt)
    (tmp / "check.rc").write_text("1", encoding="utf-8")
    rc, out = handin(at=4442)
    expect("handin names a file outside the badge's files, and runs the project's hand-in check after a change under "
           "its paths: a non-zero exit is a PROBLEM",
           rc == 1 and "docs/readme.md" in out and "outside the files your badge owns" in out
           and "PROBLEM  the project's hand-in check" in out and "exited 1" in out and "src/app/core/lib.py" in out, out)
    rc, out = run("amend", "EMP-01", "--by", mgr, "--add-files", "docs/readme.md", at=4443)
    rc, out = handin(at=4443.5)
    expect("a widened badge does not stand in for the hand-in check: it is still NOT READY while the check fails",
           rc == 1 and "exited 1" in out and "outside the files your badge owns" not in out, out)
    (tmp / "check.rc").write_text("0", encoding="utf-8")
    rc, out = handin(at=4444)
    expect("handin is READY once the badge is widened and the hand-in check passes, and the hand-in says it passed",
           rc == 0 and "the project's hand-in check" not in out and "): passed" in hi.read_text(encoding="utf-8"), out)
    put(wt, "src/app/tests/id.sh", "git config user.name scratch-test\n")
    g("add", "-A", cwd=wt)
    g("commit", "-q", "-m", "a test that writes the identity", cwd=wt)
    rc, out = handin(at=4444.5)
    expect("handin warns about a `git config user.*` write added by a commit",
           rc == 0 and "warning" in out and "src/app/tests/id.sh" in out, out)
    put(wt, "src/app/tests/id.sh", "# git config user.name scratch-test\n")
    g("add", "-A", cwd=wt)
    g("commit", "-q", "--amend", "-m", "a test with only a comment about it", cwd=wt)
    rc, out = handin(at=4444.6)
    expect("a whole-line comment naming the command is not a hit", rc == 0 and "id.sh" not in out.split("file(s)")[1], out)
    g("reset", "-q", "--hard", "HEAD~1", cwd=wt)
    put(repo, "docs/other.md", "main moved\n")
    g("add", "-A")
    g("commit", "-q", "-m", "main moves")
    rc, out = handin(at=4445)
    expect("handin warns when main has moved past the fork", rc == 0 and "commit(s) your branch lacks" in out, out)
    g("config", "user.name", "leaked-by-a-test", cwd=wt)
    rc, out = handin(at=4446)
    expect("handin catches a git identity written into the shared repo config",
           rc == 1 and "leaked-by-a-test" in out, out)
    g("config", "--unset", "user.name", cwd=wt)
    rc, out = handin("--commits", "0123abc", at=4447)
    expect("handin names a commit that does not exist", rc == 1 and "0123abc does not exist" in out, out)
    rc, out = handin(at=4448, cwd=tmp)
    expect("handin outside a git checkout is refused", rc == 3 and "not a git checkout" in out, out)
    expect("a handin is logged in the time clock and counts as heard",
           any(e["ev"] == "handin" and e["id"] == "EMP-01" and e["ok"] for e in read_events(d)))
    rc, out = run("me", "--badge", b1, at=4449)
    expect("me shows the last hand-in check", rc == 0 and "last hand-in check: NOT READY" in out, out)

    me_in = lambda cwd, at: runner(henv, "me", "--badge", b1)(at=at, cwd=cwd)
    rc, out = me_in(wt, 4449.1)
    expect("me prints the branch the session is on, the brief has one branch line, and no main warning off main",
           rc == 0 and "your branch here: claude/job in " in out and out.count("Branch: if your session starts in its "
                                                                              "own worktree") == 1
           and "you are on main" not in out, out)
    rc, out = me_in(repo, 4449.15)
    expect("me in a checkout on main says never commit there and to cut claude/<job>, and the branch line never "
           "says to work on the start branch unconditionally",
           rc == 0 and "your branch here: main in " in out and "you are on main: never commit here" in out
           and "Never commit on main" in out and "work on the branch your session starts on" not in out, out)
    rc, out = me_in(tmp, 4449.2)
    expect("me outside a git checkout says so", rc == 0 and "your branch here: none" in out, out)
    rc, out = me_in(wt, 4449.3)
    expect("with no review since the clock-in, me says none names the lane", rc == 0
           and "no review merged to main since your clock-in" in out and "names G99" in out, out)
    # reviews merged to main after b1's clock-in (t0 + 200): one names its lane G99, one names only G77
    for rel, text in (("docs/reviews/2027-01-15-g99.md", "# Review\nG99 Needs changes: a High.\n"),
                      ("docs/reviews/2027-01-15-g77.md", "# Review\nG77 and G990 only.\n")):
        put(repo, rel, text)
        g("add", "--", rel)
        r = subprocess.run(["git", "commit", "-q", "-m", "review " + rel], cwd=repo, capture_output=True, text=True,
                           env={**genv, "GIT_COMMITTER_DATE": f"{int(t0) + 4000} +0000"}, timeout=60)
        assert r.returncode == 0, r.stderr
    rc, out = me_in(wt, 4449.4)
    expect("me lists a review merged to main since the clock-in that names the lane, and not one that does not",
           rc == 0 and "reviews merged to main since your clock-in" in out and "docs/reviews/2027-01-15-g99.md (G99)" in out
           and "2027-01-15-g77.md" not in out, out)
    expect("reviews_since reads milestones from the job text",
           reviews_since({"job": "M4 slice 1b and M40x", "lane": ""}, t0)[0] == ["M4"])

    # reserve_adr counts drafts on unmerged branches, not only the main branch's records (paths.decisions)
    ra = tmp / "repo-adr"
    ra.mkdir()
    g("init", "-q", "-b", "main", cwd=ra)
    put(ra, "docs/decisions/0026-on-main.md", "x\n")
    g("add", "-A", cwd=ra)
    g("commit", "-q", "-m", "adr 26", cwd=ra)
    g("switch", "-q", "-c", "claude/contract-x", cwd=ra)
    put(ra, "docs/decisions/0032-a-draft.md", "x\n")
    g("add", "-A", cwd=ra)
    g("commit", "-q", "-m", "adr 32 draft", cwd=ra)
    g("switch", "-q", "main", cwd=ra)
    office = tmp / "office-adr"
    first, second = reserve_adr(office, ra, t0), reserve_adr(office, ra, t0 + 1)
    expect("with 0026 on main and 0032 drafted on a branch, two reservations give 0033 and 0034",
           (first, second) == ("0033", "0034") and adr_numbers(ra) == [26, 32], f"{first} {second} {adr_numbers(ra)}")

    # handin warns when a branch changes or drops a contract or prereg that main's gym/prereg pins
    r76, w76, w76b = tmp / "repo-j76", tmp / "repo-j76-wt", tmp / "repo-j76-wt2"
    r76.mkdir()
    g("init", "-q", "-b", "main", cwd=r76)
    cpath = "gym/contracts/G99-artifacts.md"
    put(r76, cpath, "draft\n")
    g("add", "-A", cwd=r76)
    g("commit", "-q", "-m", "contract draft", cwd=r76)
    g("worktree", "add", "-q", str(w76), "-b", "claude/m99", "main", cwd=r76)
    for rel, text, msg in (("gym/notes.md", "n\n", "notes"), (cpath, "draft\na1\n", "a1")):
        put(w76, rel, text)
        g("add", "-A", cwd=w76)
        g("commit", "-q", "-m", msg, cwd=w76)
    a1 = g("rev-parse", "--short=8", "HEAD", cwd=w76)
    sha = lambda b: hashlib.sha256(b).hexdigest()
    # one prereg shape: later pins sit in amendments[].pinned_changes.contract and .contract_commit, and
    # an amendment with no contract pin (a tables re-pin) comes after the latest one
    put(r76, "gym/prereg/G99.json", json.dumps({
        "prereg_id": "G99-v1",
        "contract": {"path": cpath, "git_blob": "x", "sha256": sha(b"draft\n"),
                     "commit": g("rev-parse", "--short=8", "HEAD", cwd=r76) + " (main, 'draft')"},
        "contract_history": [{"commit": "0000000", "sha256": sha(b"pre-draft\n"), "version": "read first"}],
        "amendments": [{"id": "a1", "written_at": "2027-01-02T10:00:00+00:00", "data_existed": False,
                        "pinned_changes": {"contract": sha(b"draft\na1\n"),
                                           "contract_commit": f"{a1} (claude/m99, contract amendment 1 on top of the draft)"}},
                       {"id": "a2", "pinned_changes": {"tables_sha256": "c" * 64}}]}))
    g("add", "-A", cwd=r76)
    g("commit", "-q", "-m", "prereg pins a1", cwd=r76)
    rq0 = {"vm": {"sweeps": [], "unmarked": []}}

    def pin_warns(wt_dir):
        _, ws, _ = handin_checks({"files": "gym/**", "role": "BUILDER"}, wt_dir, "main", [], rq0)
        return [x for x in ws if re.search(r"\bpin(s|ned)?\b|\bprereg\b", x)]
    expect("a branch that holds the pinned text gets no pin warning", pin_warns(w76) == [], str(pin_warns(w76)))
    for text, msg, want in (("draft\na1 reworded\n", "reword a1", "its text matches no pin"),
                            ("draft\n", "back to the draft", "its text is an older pin's")):
        put(w76, cpath, text)
        g("add", "-A", cwd=w76)
        g("commit", "-q", "-m", msg, cwd=w76)
        ws = pin_warns(w76)
        expect(f"a pinned contract changed on the branch warns ({want})",
               any(want in x and "G99-artifacts.md" in x and "appended amendment" in x for x in ws), str(ws))
    g("reset", "-q", "--keep", "HEAD~3", cwd=w76)  # back to 'notes': the pinned a1 is gone from the branch
    ws = pin_warns(w76)
    expect("a commit main's prereg names, reset off the branch, warns",
           any(f"names commit {a1}" in x and "no longer on it" in x for x in ws), str(ws))
    g("worktree", "add", "-q", str(w76b), "-b", "claude/g99", "main", cwd=r76)
    put(w76b, "gym/prereg/G99.json", json.dumps({"prereg_id": "G99-v1", "contract": {"path": cpath, "sha256": sha(b"draft\n")},
                                                 "amendments": []}))
    g("add", "-A", cwd=w76b)
    g("commit", "-q", "-m", "prereg rewritten", cwd=w76b)
    ws = pin_warns(w76b)
    expect("a branch that rewrites a pinned prereg's earlier amendment warns, and no unrelated pin commit is named",
           any("rewrites what main's gym/prereg/G99.json pinned" in x for x in ws) and not any("names commit" in x for x in ws), str(ws))
    g("rm", "-q", "gym/prereg/G99.json", cwd=w76b)
    g("commit", "-q", "-m", "prereg dropped", cwd=w76b)
    ws = pin_warns(w76b)
    expect("a branch that removes a pinned prereg warns", any("removes gym/prereg/G99.json" in x for x in ws), str(ws))
    expect("prereg_pins reads the latest pin and the named commits",
           prereg_pins({"contract": {"path": "c.md", "sha256": "a" * 64, "commit": "abcdef12 (x)"},
                        "amendments": [{"contract_sha256": "b" * 64, "contract_commit": "1234567"}, {"id": "a2"}]})
           == ("c.md", ["a" * 64, "b" * 64], ["abcdef12", "1234567"]) and prereg_pins({"prereg_id": "G0"}) is None
           and prereg_pins(["not", "an", "object"]) is None)
    h, c6, x2 = "1" * 64, "2" * 64, "3" * 64
    g26 = prereg_pins({"contract": {"path": "g26.md", "sha256": h, "commit": "6a4ab3ff (dated)"},
                       "pinned": {"contract_sha256": c6},
                       "amendments": [{"contract_pinned": {"commit": "82f23b75", "sha256": h}},
                                      {"contract_pinned": {"commits": ["92cd9b36 (x)", "f0c81099"], "sha256": c6, "was": h}}]})
    gx = prereg_pins({"contract": {"path": "gx.md", "sha256": h},
                      "pinned": {"contract_sha256": x2, "contract_sha256_after_a2": c6, "contract_sha256_after_a1": h,
                                 "contract_sha256_before_a1": "4" * 64},
                      "amendments": [{"contract_sha256_before": "4" * 64, "contract_amendment_adopted": {"commit": "b0e26bc1"}},
                                     {"contract_sha256_before": c6, "contract_sha256": x2,
                                      "contract_amendments_adopted": [{"commit": "050ed61f"}]}]})
    gx2 = prereg_pins({"contract_file": {"path": "gx2.md", "sha256": h, "commit": "a1cd8ec8 (dated)"}, "contract": None})
    expect("prereg_pins reads pinned/contract_pinned (commits list, was), pinned after_aN and adopted commits, and "
           "a contract_file block, with the latest pin last",
           g26 == ("g26.md", [h, c6], ["6a4ab3ff", "82f23b75", "92cd9b36", "f0c81099"])
           and gx == ("gx.md", ["4" * 64, c6, h, x2], ["b0e26bc1", "050ed61f"])
           and gx2 == ("gx2.md", [h], ["a1cd8ec8"]), f"{g26} {gx} {gx2}")

    rc, out = run("clock-out", "--badge", b1, "--result", "done", "--commits", "0123abc", at=4999)
    expect("a clock-out naming a commit the repo does not hold is refused", rc == 3 and "does not hold" in out, out)
    head = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
    rc, out = run("clock-out", "--badge", b1, "--result", "done", "--commits", head, at=5000)
    expect("the builder clocks out", rc == 0 and "done" in out, out)
    rc, out = run("clock-out", "--by", mgr, "--id", "EMP-02", "--result", "lost", at=5001)
    expect("the manager clocks out someone gone quiet", rc == 0, out)

    # a manager silent past MGR_STALE_S can be relieved only with --relieve; the old badge is revoked
    rc, out = run("appoint", "--name", "mgr-b", "--session", "local_mgr", at=4310 + MGR_STALE_S + 600)
    expect("a stale manager is relieved by a new appointment on the relieved badge's own session", rc == 0 and "MGR-2" in out, out)
    expect("an appointment records the manager's session",
           read_roster(Path(env["FOUNDRY_PATHS_OFFICE"]))["badges"].get("MGR-2", {}).get("session") == "local_mgr", out)
    rc, out = run("verify", mgr, at=4310 + MGR_STALE_S + 601)
    expect("the relieved manager's badge is revoked", rc != 0 and "revoked" in out, out)
    rc, out = run("appoint", "--name", "mgr-c", "--session", "local_mgr2", at=4310 + MGR_STALE_S + 602)
    expect("an appointment on a fresh session records that session, not the old manager's",
           rc == 0 and read_roster(Path(env["FOUNDRY_PATHS_OFFICE"]))["badges"].get("MGR-3", {}).get("session") == "local_mgr2", out)

    # concurrent punches under the lock lose nothing
    d = Path(env["FOUNDRY_PATHS_OFFICE"])
    before = len(read_events(d))
    procs = [subprocess.Popen([sys.executable, str(OFFICE), "_stress", "40"], env={**env, "FOUNDRY_NOW": str(t0 + 9000)})
             for _ in range(6)]
    for p in procs:
        p.wait(timeout=120)
    evs = read_events(d)
    seqs = [e["seq"] for e in evs]
    expect("240 concurrent appends all land, numbered once each",
           len(evs) - before == 240 and seqs == list(range(1, len(evs) + 1)), f"{len(evs) - before} landed")

    # the roster's JSON names a plate only when the file is there (no segno, no plate: null)
    plates = [b["plate"] for b in crew(d)["badges"]]
    gone = d / "badges" / "EMP-01.svg"
    held = gone.read_bytes() if gone.is_file() else None
    if held is not None:
        gone.unlink()
    p_gone = next((b["plate"] for b in crew(d)["badges"] if b["id"] == "EMP-01"), "absent")
    if held is not None:
        gone.write_bytes(held)
    expect("the roster's JSON gives a badge's plate as null when the file is not there, never a path that does not exist",
           bool(plates) and all(p is None or Path(p).is_file() for p in plates) and p_gone is None
           and (any(plates) if HAVE_SEGNO else not any(plates)), str(plates) + str(p_gone))

    # the plate: deterministic, and the line round-trips through parse into the same plate
    roster = read_roster(d)
    rec = roster["badges"]["EMP-01"]
    fields, _ = parse_line(rec["line"])
    rebuilt = make_line(load_key(d), {k: fields[k] for k in FIELDS})
    expect("the line round-trips through parse into the same line", rebuilt == rec["line"])
    p1 = plate(d, rec)
    if p1 is None:  # segno is optional: every case above ran without a plate
        print("  skip the plate is an SVG (segno is not installed)")
    else:
        svg1 = p1.read_text(encoding="utf-8")
        svg2 = plate(d, {**rec, "line": rebuilt}).read_text(encoding="utf-8")
        expect("the plate is an SVG and the same line draws the same plate", svg1.startswith("<svg") and svg1 == svg2)


def part_hire(s):
    """Which slot a badge is for, sessions, closed badges, the walls of an integration branch, and what a hire prints
    and warns of."""
    tmp, nogit, genv, put, resource, proj = s.tmp, s.nogit, s.genv, s.put, s.resource, s.proj
    prof_head, env, state, DEFAULT_SLOTS, t0, ok = s.prof_head, s.env, s.state, s.DEFAULT_SLOTS, s.t0, s.ok
    bad, runner, office_at, expect, badge_of, henv = s.bad, s.runner, s.office_at, s.expect, s.badge_of, s.henv
    g, st2 = s.g, s.st2

    (tmp / "state.json").write_text(json.dumps(st2), encoding="utf-8")  # room for nine
    # an appoint just before a slot boundary mints the next slot's badge and says so;
    # --this-slot keeps the current slot; 30 min before, the current slot. Each case in its own crew office.
    _, s0x, s1x = slot_at(DEFAULT_SLOTS, t0 + 50_000)
    nxt = slot_at(DEFAULT_SLOTS, s1x)
    here_id = slot_at(DEFAULT_SLOTS, s0x)[0]
    for case, before, extra, want_slot, want_end in (
            ("-15 min", 15 * 60, (), nxt[0], nxt[2]),
            ("-30 min", 30 * 60, (), here_id, s1x),
            ("-15 min --this-slot", 15 * 60, ("--this-slot",), here_id, s1x),
            ("-28 min --slot", 28 * 60, ("--slot", nxt[0]), nxt[0], nxt[2]),
            ("-28 min --slot this one", 28 * 60, ("--slot", here_id.upper()), here_id, s1x)):
        dd = tmp / ("office-appoint-" + str(len(ok) + len(bad)))
        at = s1x - before
        rc, out = office_at(dd)("appoint", "--name", "mgr-edge", *extra, at=at)
        rec = next(iter(read_roster(dd)["badges"].values()), {}) if rc == 0 else {}
        expect(f"appoint at {case} mints the {want_slot} slot's badge, its finish that slot's end",
               rec.get("slot") == want_slot and f"SLOT:{want_slot.upper()}" in rec.get("line", "")
               and abs(at + rec.get("eta_s", 0) - want_end) < 2, out + str(rec))
        moved = want_slot != here_id and "--slot" not in extra
        expect(f"appoint at {case} " + ("warns the slot moved" if moved else "has no slot warning"),
               ("use --this-slot to keep the " + here_id in out) == moved, out)
    r = subprocess.run([sys.executable, str(OFFICE), "appoint", "--name", "mgr-bad", "--slot", "dawn"], capture_output=True,
                       text=True, encoding="utf-8", timeout=60,
                       env={**env, "FOUNDRY_PATHS_OFFICE": str(tmp / "office-appoint-bad"), "FOUNDRY_NOW": str(s1x - 600)})
    expect("appoint --slot with a slot the rota lacks is refused, naming the rota's slots",
           r.returncode == 3 and "day, swing, night" in r.stderr, r.stdout + r.stderr)

    # --slot names the slot now or the next one in its last hour; --slot with --this-slot is an error
    for n, (case, at, extra, want_rc) in enumerate((
            ("--slot the next slot 90 min before it starts is refused", s1x - 90 * 60, ("--slot", nxt[0]), 3),
            ("--slot the slot after next is refused", s1x - 10 * 60, ("--slot", slot_at(DEFAULT_SLOTS, nxt[2])[0]), 3),
            ("--slot with --this-slot is an argument error", s1x - 10 * 60, ("--slot", nxt[0], "--this-slot"), 2))):
        dd = tmp / f"office-appoint-l6-{n}"
        r = subprocess.run([sys.executable, str(OFFICE), "appoint", "--name", "mgr-l6", *extra], capture_output=True,
                           text=True, encoding="utf-8", timeout=60,
                           env={**env, "FOUNDRY_PATHS_OFFICE": str(dd), "FOUNDRY_NOW": str(at)})
        expect(f"appoint {case}",
               r.returncode == want_rc and not (dd / "roster.json").exists()
               and (want_rc != 3 or "name the slot now" in r.stderr), r.stdout + r.stderr)

    # a refused appoint --relieve --slot leaves the old manager on the clock, unrevoked, with no
    # `out relieved` event in the timeclock
    dd = tmp / "office-appoint-n1"
    run_n1 = office_at(dd)
    rc, out = run_n1("appoint", "--name", "mgr-n1", at=s1x - 3 * 3600)
    run_n1("clock-in", "--badge", badge_of(out) if rc == 0 else "", at=s1x - 3 * 3600 + 60)
    for case, bad_slot in (("a slot past its last hour", nxt[0]), ("a slot the rota lacks", "dawn")):
        rc, out = run_n1("appoint", "--name", "mgr-n1b", "--relieve", "--slot", bad_slot, at=s1x - 90 * 60)
        mr = next((b for b in crew(dd, s1x - 90 * 60 + 1)["badges"] if b["id"] == "MGR-1"), {})
        ro = read_roster(dd)
        expect(f"a refused appoint --relieve --slot ({case}) leaves the old manager on the clock",
               rc == 3 and mr.get("on") and ro.get("manager") == "MGR-1" and not ro["badges"]["MGR-1"].get("revoked")
               and len(ro["badges"]) == 1
               and not any(e["ev"] == "out" and e.get("result") == "relieved" for e in read_events(dd)), out + str(mr))

    # a manager re-badged at 05:32 with --slot day is the day slot's manager from then on: its badge reads
    # the day slot (so its rota `day.ends` is read by the map) and a hire at 05:35 is stamped SLOT:DAY
    ds = named_slot(DEFAULT_SLOTS, "day", t0 + 50_000)
    ds = ds if ds[1] > t0 + 50_000 else named_slot(DEFAULT_SLOTS, "day", ds[2])
    dd = tmp / "office-appoint-m1"
    run_m1 = office_at(dd)
    rc, out = run_m1("appoint", "--name", "mgr-m1", "--slot", "day", at=ds[1] - 28 * 60)
    m1 = badge_of(out) if rc == 0 else ""
    expect("appoint --slot day at 05:32 keeps the day slot's start on the badge",
           read_roster(dd)["badges"].get("MGR-1", {}).get("slot_start") == ds[1], out)
    run_m1("clock-in", "--badge", m1, at=ds[1] - 27 * 60)
    mrec = next((b for b in crew(dd, ds[1] - 26 * 60)["badges"] if b["id"] == "MGR-1"), None)
    expect("a --slot day badge clocked in at 05:33 reads the day slot (badge_slot), so its rota day.ends is read",
           mrec is not None and badge_slot(DEFAULT_SLOTS, mrec) == ds, str(mrec))
    rc, out = run_m1("hire", "--by", m1, "--name", "m1-crew", "--role", "builder", "--kind", "temp", "--job", "j",
                     "--eta", "30m", at=ds[1] - 25 * 60)
    expect("a hire at 05:35 by a --slot day manager is stamped SLOT:DAY", "SLOT:DAY " in (badge_of(out) if rc == 0 else ""),
           out)
    expect("without the --slot record the same badge at 05:33 reads no slot",
           mrec is not None and badge_slot(DEFAULT_SLOTS, {**mrec, "slot_start": None}) is None, str(mrec))

    # a manager badge with no slot recorded (an older format) hires by the clock look-ahead: the next slot
    # within APPOINT_LEAD_S of its start, otherwise the slot now
    expect("hire_slot for a slotless manager badge 5 min before a slot is that next slot",
           hire_slot(DEFAULT_SLOTS, {}, s1x - 5 * 60) == nxt[0])
    expect("hire_slot for a slotless manager badge an hour before a slot is the slot now",
           hire_slot(DEFAULT_SLOTS, {"slot": None}, s1x - 60 * 60) == here_id)

    # hire stamps the hiring manager's own badge slot. A manager appointed 10 min before a boundary (the next slot's)
    # hires next-slot crew at -5 min; one re-appointed with --this-slot hires this slot's crew at -5 min; one appointed
    # an hour before hires this slot's crew. The brief says stop at the end and never to clear yourself, and it gives
    # its Tests line and the manager's session as the roster has it at print time.
    for n, (case, appoint_at, flags, hire_at, want_slot) in enumerate((
            ("appointed -10 min, hired -5 min", 10 * 60, (), 5 * 60, nxt[0]),
            ("appointed -10 min --this-slot, hired -5 min", 10 * 60, ("--this-slot",), 5 * 60, here_id),
            ("appointed -60 min, hired -30 min", 60 * 60, (), 30 * 60, here_id),
            ("appointed -30 min, hired +60 min, its slot ended", 30 * 60, (), -60 * 60, nxt[0]))):
        dd = tmp / f"office-hire-edge-{n}"
        run_dd = office_at(dd)
        rc, out = run_dd("appoint", "--name", "mgr-h", "--session", "local_hire-time", *flags, at=s1x - appoint_at)
        mh = badge_of(out) if rc == 0 else ""
        run_dd("clock-in", "--badge", mh, at=s1x - appoint_at + 30)
        rc, out = run_dd("hire", "--by", mh, "--name", f"edge-{n}", "--role", "builder",
                         "--kind", "temp", "--job", "j", "--eta", "30m", at=s1x - hire_at)
        line = badge_of(out) if rc == 0 else ""
        expect(f"hire ({case}) stamps SLOT:{want_slot.upper()}", f"SLOT:{want_slot.upper()} " in line, out)
        if n:
            continue
        expect("a temp's hire brief ends with its report as the final message, not with a message to the manager",
               "clock out, and give your report as your final message" in out and "message the manager" not in out, out)
        expect("the hire brief never tells a session to clear_session \"self\"",
               'clear_session "self"' not in out and "clear_session('self')" not in out, out)
        expect("the hire brief has one Tests line, run in the worktree; with no file list and no lane it names no selftest",
               out.count("Tests, run in your worktree") == 1 and "selftest`" not in out.split("--- brief", 1)[-1], out)
        expect("the hire brief carries no host note and no tag",
               not re.search(r"\((?:[JF]\d+|(?:night|day|swing) hole)", out) and "8 GB" not in out, out)
        expect("the hire brief names the manager's session from the roster", "session local_hire-time" in out, out)
        run_dd("assign", "MGR-1", "--session", "local_later-id", at=s1x - hire_at + 10)
        rc, out = run_dd("brief", "--by", mh, "TMP-01", at=s1x - hire_at + 20)
        rc2, out2 = run_dd("me", "--badge", line, at=s1x - hire_at + 30)
        hl = "your host: MGR-1 local_hire-time "  # the temp's host stays the session at its hire
        expect("me keeps a temp's host as at its hire", hl in out2, out2)
        out2 = out2.replace(hl, "")
        expect("brief and me print the manager's session as the roster has it now, and tell a temp that it cannot message it",
               all("session local_later-id" in o and "local_hire-time" not in o and "cannot message it" in o
                   for o in (out, out2)), out + out2)
        expect("the brief's manager line gives the manager's status while it is on the clock",
               "mgr-h (UP), session local_later-id" in out, out)
        rc3, out3 = run_dd("clock-out", "--badge", mh, "--result", "done", "--note", "end", at=s1x - hire_at + 40)
        rc, out = run_dd("me", "--badge", line, at=s1x - hire_at + 50)
        last = next((l for l in out.splitlines() if l.startswith("Manager at ")), "")
        expect("after the manager clocks out the brief's manager line says none on the clock and the last one is OUT",
               rc3 == 0 and "none on the clock" in last and "is OUT" in last, out3 + last)

    # appoint and assign warn when --session is local_ + CLAUDE_CODE_SESSION_ID (the CLI's id)
    dd = tmp / "office-cli-session"
    run_cli = office_at(dd, t0, CLAUDE_CODE_SESSION_ID="cli-uuid-1234")
    rc, out = run_cli("appoint", "--name", "mgr-cli", "--session", "local_cli-uuid-1234", at=100)
    expect("appoint warns when --session is local_ + CLAUDE_CODE_SESSION_ID",
           rc == 0 and "CLAUDE_CODE_SESSION_ID" in out and 'get_session "self"' in out, out)
    rc, out = run_cli("assign", "MGR-1", "--session", "local_app-5678", at=110)
    expect("assign with the app's id has no warning", rc == 0 and "CLAUDE_CODE_SESSION_ID" not in out, out)
    rc, out = run_cli("assign", "MGR-1", "--session", "local_cli-uuid-1234", at=120)
    expect("assign with the CLI's id warns", rc == 0 and "CLAUDE_CODE_SESSION_ID" in out, out)
    rc, out = run_cli("appoint", "--name", "mgr-cli2", "--relieve", "--session", "local_app-9999", at=130)
    expect("appoint with another id has no warning", "CLAUDE_CODE_SESSION_ID" not in out, out)

    # assign --dry-run lists what a session built and says whether a grader may go there; writes nothing
    dd = tmp / "office-assign-dry"
    run_ad = office_at(dd, t0)
    rc, out = run_ad("appoint", "--name", "mgr-ad", at=100)
    ma = badge_of(out)
    run_ad("clock-in", "--badge", ma, at=110)
    rc, out = run_ad("hire", "--by", ma, "--name", "bld", "--role", "builder", "--kind", "session", "--job", "j",
                     "--eta", "30m", "--lane", "G77", at=120)
    bl = badge_of(out)
    run_ad("assign", "EMP-01", "--session", "local_bench-x", at=130)
    run_ad("clock-in", "--badge", bl, at=140)
    run_ad("clock-out", "--badge", bl, "--result", "partial", at=150)
    rc, out = run_ad("hire", "--by", ma, "--name", "grd", "--role", "grader", "--kind", "session", "--job", "g",
                     "--eta", "30m", "--lane", "G77", at=160)
    rc, out = run_ad("assign", "EMP-02", "--session", "local_bench-x", "--dry-run", at=170)
    expect("assign --dry-run lists the lanes a session built and says a grader would be refused",
           rc == 3 and "EMP-01 bld builder lane G77" in out and "built: G77" in out and "would be refused" in out, out)
    expect("assign --dry-run writes nothing",
           read_roster(dd)["badges"]["EMP-02"].get("session") is None, out)
    rc, out = run_ad("assign", "EMP-02", "--session", "local_bench-y", "--dry-run", at=180)
    expect("assign --dry-run on a fresh session says it would be taken",
           rc == 0 and "has held 0 badge(s)" in out and "would be taken" in out, out)

    # a badge clocked out as done or handed-off is closed (the manager hires again); partial and
    # failed can clock in again. Each in its own office, one badge per result.
    dz = tmp / "office-closed-badge"
    run_z = office_at(dz, t0)
    rc, out = run_z("appoint", "--name", "mgr-cz", at=100)
    mz = badge_of(out)
    run_z("clock-in", "--badge", mz, at=110)
    zb = {}
    for i, res in enumerate(("done", "handed-off", "partial", "failed")):
        rc, out = run_z("hire", "--by", mz, "--name", f"z-{res}", "--role", "builder", "--kind", "temp", "--job", "j",
                        "--eta", "30m", at=120 + i)
        zb[res] = badge_of(out)
        run_z("clock-in", "--badge", zb[res], at=130 + i)
        run_z("clock-out", "--badge", zb[res], "--result", res, "--note", "x", at=140 + i)
    for i, res in enumerate(("done", "handed-off")):
        n_in = sum(e["ev"] == "in" for e in read_events(dz))
        rc, out = run_z("clock-in", "--badge", zb[res], at=150 + i)
        expect(f"a badge clocked out as {res} cannot clock in again, and the refusal says the manager hires again",
               rc == 3 and f"clocked out as {res}" in out and "hires again" in out
               and sum(e["ev"] == "in" for e in read_events(dz)) == n_in, out)
    for i, res in enumerate(("partial", "failed")):
        rc, out = run_z("clock-in", "--badge", zb[res], at=160 + i)
        expect(f"a badge clocked out as {res} can clock in again", rc == 0 and "clocked in" in out, out)
    # the brief's refusal line names both things that are not a way round
    rc, out = run_z("hire", "--by", mz, "--name", "z-brief", "--role", "builder", "--kind", "temp", "--job", "j",
                    "--eta", "30m", at=165)
    expect("every brief's refusal line names both exceptions (the form the refusal names; the file tools "
           "after the stdin-Python hook) and no other",
           rc == 0 and "never try another route to the same end. Two exceptions, and no other" in out
           and "the form the refusal's own message names, and only it (" in out
           and "the file tools for a file edit after the stdin-Python hook." in out
           and "Say in your hand-in which refusal it was and which you used." in out, out)
    f160 = ("A refusal by a hook, a permission prompt or a classifier stops that command, not the job: report its exact "
            "words and go on with the rest; never try another route to the same end. Two exceptions, and no other "
            "(.foundry/rules.md, \"Refusals and the harness\"): the form the refusal's own message names, and only it "
            "(a message that names no form means stop, and a piece that still does what was refused stays refused); "
            "the file tools for a file edit after the stdin-Python hook. Say in your hand-in which refusal it was and "
            "which you used.")
    expect("the brief carries the refusal line word for word, and says a message that names no form "
           "means stop", rc == 0 and f160 in out and "names no form means stop" in out, out)
    # a closed top badge is told its own remedy, not "the manager hires again"
    rc, out = run_z("found", "--name", "fdr-cz", at=170)
    fz = badge_of(out)
    rc, out = run_z("gm", "--name", "gm-cz", "--words", "the user said: be the G.M. (selftest)", at=171)
    gz = badge_of(out)
    for i, line in enumerate((fz, gz, mz)):
        run_z("clock-in", "--badge", line, at=172 + i)
        run_z("clock-out", "--badge", line, "--result", "done", "--note", "x", at=176 + i)
    top_out = {who: run_z("clock-in", "--badge", line, at=180 + i)
               for i, (who, line) in enumerate((("founder", fz), ("gm", gz), ("manager", mz)))}
    want = {"founder": "office.py found", "gm": "office.py gm", "manager": "office.py appoint"}
    expect("a closed FOUNDER, G.M. or MANAGER badge is refused with its own remedy (found, gm, appoint), "
           "not 'the manager hires again'",
           all(top_out[w][0] == 3 and "clocked out as done" in top_out[w][1] and want[w] in top_out[w][1]
               and "hires again" not in top_out[w][1] for w in want),
           "\n".join(top_out[w][1] for w in want))

    # a profile whose main_branch is an integration branch `claude/int`, past main and holding a
    # grader's file. The walls stand on main_branch whatever --base the builder gives (the source project's cases A and C, and a later review's
    # P1), and `me` tells no manager or founder in a checkout on main_branch never to commit there.
    dw, repo_w, wt_w = tmp / "office-int-walls", tmp / "repo-int", tmp / "repo-int-wt"
    put(tmp, "int-branch.toml", prof_head + 'main_branch = "claude/int"\n' + resource)
    wenv = {k: v for k, v in henv.items() if k != "FOUNDRY_MAIN_BRANCH"}
    wenv.update(FOUNDRY_PROFILE=str(tmp / "int-branch.toml"), FOUNDRY_PATHS_OFFICE=str(dw))

    run_w = runner(wenv)

    walled = ("gym/lanes/g1_boot.py", "gym/series/s.jsonl", "docs/flow/road.graph.json")

    def edit_walls(cwd, text):
        for p in walled:
            put(cwd, p, text + "\n")
        g("add", "-A", cwd=cwd)
        g("commit", "-q", "-m", "walled edits " + text, cwd=cwd)

    def own_commit(cwd, name):
        put(cwd, f"src/app/{name}.py", "X = 1\n")
        g("add", "-A", cwd=cwd)
        g("commit", "-q", "-m", "own " + name, cwd=cwd)

    repo_w.mkdir()
    g("init", "-q", "-b", "main", cwd=repo_w)
    for p in ("src/app/core/lib.py", "docs/readme.md") + walled:
        put(repo_w, p, "base\n")
    g("add", "-A", cwd=repo_w)
    g("commit", "-q", "-m", "base", cwd=repo_w)
    g("checkout", "-q", "-b", "claude/int", cwd=repo_w)       # the main checkout stands on the integration branch
    put(repo_w, "gym/lanes/g1_boot.py", "the grader's merge on int\n")
    g("add", "-A", cwd=repo_w)
    g("commit", "-q", "-m", "the manager merges a grader's file onto int", cwd=repo_w)
    g("worktree", "add", "-q", str(wt_w), "-b", "claude/w-clean", "claude/int", cwd=repo_w)
    rc, out = run_w("found", "--name", "fdr-w", at=1)
    fw = badge_of(out) if rc == 0 else ""
    rc, out = run_w("appoint", "--name", "mgr-w", "--session", "local_mgr-w", at=2)
    mw = badge_of(out) if rc == 0 else ""
    run_w("clock-in", "--badge", mw, at=3)
    rc, out = run_w("hire", "--by", mw, "--name", "bw", "--role", "builder", "--kind", "temp", "--job", "j",
                    "--eta", "30m", "--files", "src/app/**", at=4)
    bw = badge_of(out) if rc == 0 else ""
    run_w("clock-in", "--badge", bw, at=5)

    def handin_w(*args, at):
        return run_w("handin", "--badge", bw, *args, at=at, cwd=wt_w)

    own_commit(wt_w, "clean")
    rc, out = handin_w(at=10)
    expect("with main_branch claude/int, a clean branch cut from it is READY with no --base",
           rc == 0 and "READY (0 problem" in out and not any(p in out for p in walled), out)
    hidden = []
    g("checkout", "-q", "-b", "claude/w-a", "claude/int", cwd=wt_w)   # case A: the builder's own walled commit, then its own
    edit_walls(wt_w, "case A")
    own_commit(wt_w, "a")
    cases = [("A", "HEAD~1"), ("A", "HEAD")]
    g("checkout", "-q", "-b", "sneak", "claude/int", cwd=wt_w)        # case C: a side branch with the walled edits, merged
    edit_walls(wt_w, "case C")
    g("checkout", "-q", "-b", "claude/w-c", "claude/int", cwd=wt_w)
    g("merge", "-q", "--no-ff", "-m", "merge sneak", "sneak", cwd=wt_w)
    own_commit(wt_w, "c")
    cases += [("C", "sneak"), ("C", "HEAD~1"), ("C", "HEAD")]
    for i, (case, base_) in enumerate(cases):
        g("checkout", "-q", "claude/w-a" if case == "A" else "claude/w-c", cwd=wt_w)
        rc, out = handin_w("--base", base_, at=20 + i)
        if not (rc == 1 and "NOT READY" in out and all(p in out for p in walled) and "changes the road graph" in out
                and "changes the measure's files" in out and "changes a run's records" in out):
            hidden.append(f"case {case} --base {base_}: rc {rc}: {out}")
    expect("with main_branch claude/int, --base HEAD~1 and --base HEAD past the builder's walled commit (case A), "
           "and --base a merged side branch, HEAD~1 or HEAD (case C) do not hide an edit to a grader-owned file, a run "
           "record or the road graph", not hidden, "\n".join(hidden))

    # `me` in a checkout on main_branch: no 'never commit here' for the manager, the founder or the G.M.
    # a builder gets it
    rc, out = run_w("gm", "--name", "gm-w", "--words", "the user said: be the G.M. (selftest)", at=30)
    gw = badge_of(out) if rc == 0 else ""
    run_w("clock-in", "--badge", gw, at=31)
    me_w = {who: run_w("me", "--badge", line, at=40, cwd=repo_w) for who, line in (("manager", mw), ("founder", fw),
                                                                                  ("gm", gw), ("builder", bw))}
    expect("me on main_branch prints no 'never commit here' line for a MANAGER, a FOUNDER or a G.M. badge",
           all(me_w[w][0] == 0 and "your branch here: claude/int in " in me_w[w][1] and "never commit here" not in me_w[w][1]
               for w in ("manager", "founder", "gm")), me_w["manager"][1] + me_w["founder"][1] + me_w["gm"][1])
    expect("me on main_branch still tells any other badge (a builder) never to commit there",
           me_w["builder"][0] == 0 and "you are on claude/int: never commit here" in me_w["builder"][1], me_w["builder"][1])

    # hire --base-check on a scratch repository: one commit on main, one only on claude/side, one on no branch,
    # and a sha git does not know
    bc = tmp / "base-check"
    bc.mkdir()

    def gbc(*args):
        r = subprocess.run(["git", *args], cwd=bc, capture_output=True, text=True, env=genv, timeout=60)
        assert r.returncode == 0, (args, r.stdout, r.stderr)
        return r.stdout.strip()
    gbc("init", "-q", "-b", "main")
    gbc("commit", "-q", "--allow-empty", "-m", "on main")
    on_main = gbc("rev-parse", "HEAD")
    gbc("switch", "-q", "-c", "claude/side")
    gbc("commit", "-q", "--allow-empty", "-m", "only on the side branch")
    on_side = gbc("rev-parse", "HEAD")
    gbc("switch", "-q", "main")
    loose, no_sha = gbc("commit-tree", "HEAD^{tree}", "-p", "HEAD", "-m", "on no branch"), "deadbeef" * 5
    run_bc = office_at(tmp / "office-base-check", t0, FOUNDRY_MAIN=str(bc), FOUNDRY_MAIN_BRANCH="main")
    rc, out = run_bc("appoint", "--name", "mgr-bc", at=100)
    mbc = badge_of(out)
    run_bc("clock-in", "--badge", mbc, at=110)
    hire_bc = ("hire", "--by", mbc, "--name", "fix", "--role", "builder", "--kind", "temp", "--job", "j", "--eta", "30m")
    rc, out = run_bc(*hire_bc, "--base-check", f"{on_main}, {on_side[:10]},{loose},{no_sha}", at=120)
    said = {l.split(":")[0].strip(" -"): l for l in out.splitlines() if l.startswith("    - ")}
    expect("--base-check says a commit the main branch holds is on it, with nothing to merge",
           rc == 0 and said.get(on_main, "").endswith(": on main."), out[-300:])
    expect("--base-check says a commit the main branch lacks is missing, names the branch that holds it, and says "
           "to merge it first", rc == 0 and "MISSING from main; held by claude/side. Merge " + on_side[:10] + " into your "
           "branch first" in said.get(on_side[:10], ""), out[-300:])
    expect("--base-check says a missing commit on no branch is held by none",
           rc == 0 and "MISSING from main; held by no branch." in said.get(loose, ""), out[-300:])
    expect("--base-check names a sha git does not know as unknown, never as present or missing",
           rc == 0 and "UNKNOWN" in said.get(no_sha, "") and "on main" not in said[no_sha]
           and "MISSING" not in said[no_sha], out[-300:])
    rc, out = run_bc(*hire_bc, "--base-check", " , ", at=130)
    expect("--base-check with no sha in it is refused, not passed over",
           rc == 3 and "--base-check names no commit" in out, out[-300:])
    rc, out = run_bc(*hire_bc, at=140)
    expect("a hire without --base-check prints no base check", rc == 0 and "Base check" not in out, out[-300:])
    rc, out = run_bc("brief", "TMP-01", "--by", mbc, at=7200)
    expect("brief prints the check again, its heading naming the main branch and the time of this print",
           rc == 0 and f"Base check against the main branch main as it was at {local(t0 + 7200):%H:%M} (this print)" in out
           and "MISSING from main" in out, out[-300:])
    # the guards, in process: git() is wrapped to log each call and to fail the one named
    gbc("branch", "beefcafe", on_main)
    gbc("tag", "deadbee", on_main)
    gbc("tag", on_side[:8], on_main)
    real_git, calls = git, []

    def lines_bc(shas, fail="", rc=None):
        def fake(args, cwd=None, timeout=60):
            calls.append((args[0], timeout))
            return (rc, "") if args[0] == fail else real_git(args, cwd, timeout)
        calls.clear()
        office_mod.git = fake
        try:
            return base_check_lines(shas)[1:]
        finally:
            office_mod.git = real_git
    was_bc = {k: os.environ.get(k) for k in ("FOUNDRY_MAIN", "FOUNDRY_MAIN_BRANCH")}
    os.environ.update({"FOUNDRY_MAIN": str(bc), "FOUNDRY_MAIN_BRANCH": "main"})
    try:
        for what, s in (("a hex-named branch", "beefcafe"), ("a hex-named tag", "deadbee"),
                        ("a tag spelled like a missing commit's short sha", on_side[:8])):
            got = lines_bc([s])
            expect(f"{what} reads UNKNOWN, never present", "UNKNOWN" in got[0] and "on main" not in got[0], str(got))
        got = lines_bc(["--all"])
        expect("an option-like string reads UNKNOWN and never reaches git", "UNKNOWN" in got[0] and not calls, str(got))
        for cmd, rc in (("rev-parse", None), ("rev-parse", 128), ("merge-base", None), ("merge-base", 128),
                        ("for-each-ref", None), ("for-each-ref", 128)):
            got = lines_bc([on_side], cmd, rc)
            expect(f"{cmd} failing ({rc}) reads NOT CHECKED, not as a fact", "NOT CHECKED" in got[0] and not
                   re.search("UNKNOWN|no branch|on main", got[0]) and calls[-1][0] == cmd, str(got))
        for n, cmd in enumerate(("rev-parse", "merge-base", "for-each-ref"), 1):
            got = lines_bc([on_side, on_main], cmd)
            expect(f"git gets 10 s a call, and after {cmd} times out it is asked nothing more",
                   len(calls) == n and {t for _, t in calls} == {10} and "NOT CHECKED" in got[1], f"{calls} {got}")
    finally:
        for k, v in was_bc.items():
            os.environ.pop(k) if v is None else os.environ.update({k: v})

    # hire warns when the brief or done-when names a docs/reviews/ or docs/research/ file --files does not own
    dj = tmp / "office-report-paths"
    run_j = office_at(dj, t0)
    rc, out = run_j("appoint", "--name", "mgr-rp", at=100)
    mj = badge_of(out)
    run_j("clock-in", "--badge", mj, at=110)
    rc, out = run_j("hire", "--by", mj, "--name", "rev", "--role", "reviewer", "--kind", "temp", "--eta", "30m",
                    "--job", "review a2 and a3; write docs/reviews/2027-01-02-g1-a2-a3.md.",
                    "--done-when", "the report docs/research/2027-01-02-x.md and docs/reviews/2027-01-02-g1-a2.md committed",
                    "--files", "docs/reviews/2027-01-02-g1-a2.md", at=120)
    expect("hire warns for each report path the brief or done-when names outside --files, and not for the one it owns",
           rc == 0 and "! report path: the brief names docs/reviews/2027-01-02-g1-a2-a3.md," in out
           and "names docs/research/2027-01-02-x.md," in out and "names docs/reviews/2027-01-02-g1-a2.md," not in out, out)
    tj = badge_of(out) if rc == 0 else ""
    rc, out = run_j("hire", "--by", mj, "--name", "rev2", "--role", "reviewer", "--kind", "temp", "--eta", "30m",
                    "--job", "review into docs/reviews/2027-01-02-ok.md; see docs/reviews/ for the form",
                    "--files", "docs/reviews/2027-01-02-ok.md", at=130)
    expect("no warning when --files owns the named report (a bare folder named in passing is not a file)",
           rc == 0 and "report path" not in out, out)
    # the Tests line follows the owned files, the lane and the profile's measure.selftest
    expect("a docs-only hire's brief says to run no selftest", rc == 0 and "Tests: none." in out
           and "selftest`" not in out.split("--- brief", 1)[-1], out)
    py = prof().py
    t_docs = " ".join(tests_lines({"files": "docs/decisions/0028-x.md, gym/contracts/G35-artifacts.md"}))
    t_lane = " ".join(tests_lines({"files": "gym/lanes/g24_settings.py, gym/prereg/G24.json", "lane": "G24"}))
    t_quiet = " ".join(tests_lines({"files": "gym/lanes/g18_hardening.py, gym/prereg/G18.json", "lane": "G18"}))
    t_code = " ".join(tests_lines({"files": "scripts/foundry/office.py, scripts/foundry/rq.py, docs/x.md"}))
    t_all = " ".join(tests_lines({"files": "scripts/**"}))
    t_src = " ".join(tests_lines({"files": "src/app/**"}))
    t_bare = " ".join(tests_lines({"files": ""}))
    expect("docs and gym contract files only: no selftest", "Tests: none." in t_docs and "selftest`" not in t_docs, t_docs)
    expect("a lane brief runs the lane's own selftest first, then the gym's own (measure.selftest), which it may run in "
           "the background; it names no crew tool the files do not touch",
           f"`{py} gym/lanes/g24_settings.py`" in t_lane and "`python gym/run.py selftest`" in t_lane
           and t_lane.index("g24_settings") < t_lane.index("gym/run.py selftest")
           and "run it in the background and wait for its notice" in t_lane and "office.py selftest" not in t_lane, t_lane)
    expect("a brief whose files touch Foundry tools names the selftest of each one touched, by its path in the worktree, "
           "and no other; with no lane it names no gym selftest",
           f"`{py} scripts/foundry/office.py selftest`" in t_code and f"`{py} scripts/foundry/rq.py selftest`" in t_code
           and "board.py selftest" not in t_code and "journal.py selftest" not in t_code and "gym/run.py" not in t_code
           and "gym/lanes/" not in t_code and "Tests: none" not in t_code
           and all(f"scripts/foundry/{n} selftest" in t_all for n in FOUNDRY_TOOLS), t_code + t_all)
    expect("a brief with no file list, or files that touch no tool, names no selftest and says so; every Tests line says "
           "to run in the worktree and keeps the map's check out of the main checkout",
           all("selftest`" not in t and "names no crew tool or gym selftest" in t for t in (t_src, t_bare))
           and all("run in your worktree" in t and "Never run `board.py check`" in t for t in (t_lane, t_quiet, t_code, t_src, t_bare)),
           t_src + t_bare)
    expect("a lane file with no __main__ block (G18) is never named as a runnable selftest; the brief points at the gym's "
           "own selftest instead", f"`{py} gym/lanes/g18_hardening.py`" not in t_quiet
           and "has no `__main__` block" in t_quiet and "only inside the gym's own selftest" in t_quiet
           and "`python gym/run.py selftest`" in t_quiet, t_quiet)
    expect("lane_files finds G1's file, not G10's; lane_selftests drops it (no __main__ block) and keeps G24's",
           lane_files("G1") == ["gym/lanes/g1_boot.py"] and lane_selftests("G1") == []
           and lane_selftests("G24") == ["gym/lanes/g24_settings.py"] and lane_files("G999") == [] and lane_selftests("") == [],
           f"{lane_files('G1')} {lane_selftests('G1')} {lane_selftests('G24')}")
    # a collector beside the lane file, shaped like gx6_collect.py: a __main__ block, no selftest, a KeyError by hand
    put(proj, "gym/lanes/g24_collect.py", "import os\n\n\ndef collect():\n    return os.environ[\"GYM_RUN_DIR\"]\n\n\n"
                                          "if __name__ == \"__main__\":\n    collect()\n")
    t_coll = " ".join(tests_lines({"files": "gym/lanes/g24_*.py", "lane": "G24"}))
    expect("a lane's collector, which defines no selftest, is left out of the Tests line; the lane file stays",
           "gym/lanes/g24_collect.py" in lane_files("G24") and "g24_collect" not in t_coll
           and f"`{py} gym/lanes/g24_settings.py`" in t_coll, t_coll)
    (proj / "gym/lanes/g24_collect.py").unlink()
    os.environ["FOUNDRY_PATHS_GYM"] = "no-such-gym"
    t_nogym = " ".join(tests_lines({"files": "src/app/**", "lane": "G24"}))
    expect("with no gym folder the lane lookups are skipped quietly: no lane file, no crash, the Tests line still prints",
           lane_files("G24") == [] and lane_selftests("G24") == [] and "g24_settings" not in t_nogym
           and "Tests, run in your worktree" in t_nogym, t_nogym)
    os.environ.pop("FOUNDRY_PATHS_GYM")
    os.environ["FOUNDRY_PROFILE"] = str(tmp / "bare.toml")
    t_noself = " ".join(tests_lines({"files": "gym/lanes/g24_settings.py", "lane": "G24"}))
    expect("with no measure.selftest in the profile a lane brief names the lane's own selftest and no gym command",
           "g24_settings.py`" in t_noself and "the gym's own selftest, `" not in t_noself, t_noself)
    os.environ.pop("FOUNDRY_PROFILE")
    rc, out = run_j("amend", "TMP-02", "--by", mj, "--done-when", "docs/research/2027-01-02-new.md written", at=140)
    expect("amend warns for a report path the amended done-when names outside the files",
           rc == 0 and "! report path: the brief names docs/research/2027-01-02-new.md," in out, out)
    expect("amend's tell line keeps the space before the session", "tell TMP-02 (" in out, out)

    # hire --adr reserves the next ADR number from one counter in the office; two hires, two numbers
    da = tmp / "office-adr-hire"
    (tmp / "state-crew5.json").write_text(json.dumps({**state, "shift": {"id": "test-shift", "crew_max": 5}}), encoding="utf-8")
    run_a = office_at(da, t0, FOUNDRY_PATHS_STATE=str(tmp / "state-crew5.json"))
    rc, out = run_a("appoint", "--name", "mgr-adr", at=100)
    ma = badge_of(out)
    run_a("clock-in", "--badge", ma, at=110)
    nums = []
    for n, at in ((1, 120), (2, 130)):
        rc, out = run_a("hire", "--by", ma, "--name", f"contract-{n}", "--role", "builder", "--kind", "session",
                        "--eta", "1h", "--job", "write a contract and its ADR", "--files", "docs/decisions/**", "--adr", at=at)
        m = re.search(r"Your ADR number: (\d{4}), reserved", out)
        nums.append(int(m.group(1)) if rc == 0 and m else None)
    on_main = adr_numbers(main_checkout())
    expect("two hires with --adr get two numbers, one apart, past the main branch's records, and the brief names the "
           "profile's decisions folder and cites by file name",
           None not in nums and nums[1] == nums[0] + 1 and on_main == [3] and nums[0] == 4
           and "(docs/decisions/0005-<topic>.md)" in out
           and "cite other drafts by file name" in out.lower()
           and json.loads((da / ADR_COUNTER).read_text(encoding="utf-8"))["last"] == nums[1], f"{nums} {on_main} {out}")
    rc, out = run_a("hire", "--by", ma, "--name", "no-adr", "--role", "builder", "--kind", "temp", "--eta", "1h",
                    "--job", "j", at=140)
    expect("a hire without --adr reserves nothing", rc == 0 and "ADR number" not in out
           and json.loads((da / ADR_COUNTER).read_text(encoding="utf-8"))["last"] == (nums[1] or 0), out)
    # a TEMP badge whose --files names .claude/hooks/ or .claude/settings.json is warned at hire and amend,
    # and its brief says to deliver the change as a patch, not a commit
    dh = tmp / "office-harness"
    run_h = office_at(dh, t0)
    rc, out = run_h("appoint", "--name", "mgr-hk", at=100)
    mh = badge_of(out)
    run_h("clock-in", "--badge", mh, at=110)
    rc, out = run_h("hire", "--by", mh, "--name", "hk", "--role", "builder", "--kind", "temp", "--eta", "30m",
                    "--job", "fix a hook", "--files", ".claude/hooks/guard.py, scripts/office.py", at=120)
    expect("hire warns for a temp whose --files names .claude/hooks/, and its brief says to deliver a patch",
           rc == 0 and "! harness config: --files names .claude/hooks on a TEMP badge" in out
           and "Harness config (.claude/hooks): " in out and HARNESS_BRIEF in out.split("--- brief", 1)[-1], out)
    rc, out = run_h("hire", "--by", mh, "--name", "hs", "--role", "builder", "--kind", "session", "--eta", "30m",
                    "--job", "fix a hook", "--files", ".claude/hooks/**, .claude/settings.json", at=130)
    expect("no harness warning for a session badge (the user can type its approval there)",
           rc == 0 and "harness config" not in out.lower(), out)
    rc, out = run_h("hire", "--by", mh, "--name", "pl", "--role", "builder", "--kind", "temp", "--eta", "30m",
                    "--job", "tools", "--files", "scripts/office.py, .claude/skills/foundry-employee/SKILL.md", at=140)
    expect("no harness warning for a temp whose files miss the harness config",
           rc == 0 and "harness config" not in out.lower(), out)
    tid = parse_line(badge_of(out))[0]["ID"] if rc == 0 else "TMP-00"
    rc, out = run_h("amend", tid, "--by", mh, "--add-files", ".claude/settings.json", at=150)
    expect("amend warns when it adds .claude/settings.json to a temp, and the reprinted brief says so",
           rc == 0 and "! harness config: --files names .claude/settings.json on a TEMP badge" in out
           and "Harness config (.claude/settings.json): " in out, out)
    expect("harness_hits reads folders and globs", harness_hits(".claude/**") == [".claude/settings.json", ".claude/hooks"]
           and harness_hits(".claude/hooks") == [".claude/hooks"] and harness_hits("scripts/**") == [],
           harness_hits(".claude/**"))
    # `**/` matches zero folders, and a glob naming another hooks file still warns. A glob that
    # would also own a file of that name under .claude/hooks/ (`**/settings.json`) names the hooks too.
    for globs, want in ((".claude/**/*.json", [".claude/settings.json", ".claude/hooks"]), (".claude/*/guard.py", [".claude/hooks"]),
                        (".claude/**/guard.py", [".claude/hooks"]), (".claude/**/settings.json", [".claude/settings.json", ".claude/hooks"]),
                        ("**/settings.json", [".claude/settings.json", ".claude/hooks"]), (".claude/*/no_python_stdin.py", [".claude/hooks"]),
                        (".claude/**/*.py", [".claude/hooks"]), (".claude/skills/**, scripts/**", [])):
        expect(f"harness_hits({globs!r}) == {want}", harness_hits(globs) == want, str(harness_hits(globs)))
    expect("owns() lets `**/` match no folder, for the hand-in check too",
           owns([".claude/**/*.json"], ".claude/settings.json") and owns(["docs/**/x.md"], "docs/x.md")
           and owns(["docs/**/x.md"], "docs/a/b/x.md") and not owns(["docs/**/x.md"], "docsx.md")
           and not owns(["docs/**/x.md"], "other/x.md"), "")
    # some file systems ignore case, and a brief may give the absolute path.
    for globs, want in ((".Claude/Hooks/x.py", [".claude/hooks"]), (".CLAUDE/Settings.json", [".claude/settings.json"]),
                        ("D:/some project/.claude/hooks/x.py", [".claude/hooks"]),
                        ("D:\\some project\\.Claude\\Hooks\\x.py", [".claude/hooks"]),
                        ("D:/some project/.claude/settings.json", [".claude/settings.json"]),
                        ("D:/repo/.claude/hooks", [".claude/hooks"]),
                        ("D:/some project/.claude/skills/x.md", [])):
        expect(f"harness_hits({globs!r}) == {want}", harness_hits(globs) == want, str(harness_hits(globs)))

    # an employee's punches from its worktree never write or stage the map's files there. office.py progress and
    # fail write only the crew office; the worktree's own board.py refuses its writing commands (it would write
    # the worktree's copies, which a later commit carries).
    rj, wj = tmp / "repo-wt-punch", tmp / "repo-wt-punch-wt"
    rj.mkdir()
    g("init", "-q", "-b", "main", cwd=rj)
    tools_here = OFFICE.parent
    board_there = (tools_here / "board.py").is_file()
    for f in tools_here.glob("*.py"):  # each with the modules it imports
        put(rj, "scripts/foundry/" + f.name, f.read_text(encoding="utf-8"))
    put(rj, ".foundry/foundry.toml", prof_head)
    put(rj, "docs/progress/state.json", json.dumps(state) + "\n")
    put(rj, "docs/progress-map.html", "<!doctype html><title>map</title>\n")
    g("add", "-A", cwd=rj)
    g("commit", "-q", "-m", "base", cwd=rj)
    g("worktree", "add", "-q", str(wj), "-b", "claude/wt-punch", "main", cwd=rj)
    # the worktree's own tools find their own checkout and its main checkout: only the office is shared
    jenv = {k: v for k, v in nogit.items() if not k.startswith("FOUNDRY_")}
    jenv.update({"FOUNDRY_PATHS_OFFICE": str(dj), "FOUNDRY_NOW": str(t0 + 200),
                 "PYTHONDONTWRITEBYTECODE": "1"})  # a __pycache__ in the scratch worktree is not the map
    run_j("clock-in", "--badge", tj, at=150)

    in_wt = lambda script, *args: runner(jenv, t=None, cwd=wj, timeout=300)(*args, tool_=script)

    n_ev = len(read_events(dj))
    rc1, out1 = in_wt(wj / "scripts" / "foundry" / "office.py", "progress", "--badge", tj, "--pct", "40", "--note", "from the worktree")
    rc2, out2 = in_wt(wj / "scripts" / "foundry" / "office.py", "fail", "--badge", tj, "--what", "x VOID", "--verdict", "VOID")
    wt_status = g("status", "--porcelain", "--untracked-files=all", cwd=wj)
    expect("office.py progress and fail run from a worktree's own copy punch the shared office and leave the worktree's "
           "tree and index untouched", rc1 == 0 and rc2 == 0 and wt_status == "" and len(read_events(dj)) == n_ev + 2
           and not (rj / "out").exists() and not (wj / "out").exists(), out1 + out2 + wt_status)
    if board_there:
        rc3, out3 = in_wt(wj / "scripts" / "foundry" / "board.py", "fail", "--what", "x VOID")
        rc4, out4 = in_wt(wj / "scripts" / "foundry" / "board.py", "note", "--by", "TMP-01", "a note")
        rc5, out5 = in_wt(wj / "scripts" / "foundry" / "board.py", "check", "--no-build")
        wt_status = g("status", "--porcelain", "--untracked-files=all", cwd=wj)
        expect("the worktree's board.py fail and note are refused (exit 3) and write nothing; check --no-build writes "
               "nothing either", rc3 == 3 and rc4 == 3 and "linked worktree" in out3 and "office.py fail" in out3
               and wt_status == "", f"{rc3} {rc4} {rc5}: " + out3 + out4 + out5[-300:] + wt_status)
    else:
        print("  skip the worktree's board.py case: no board.py beside office.py")
    g("worktree", "remove", "--force", str(wj), cwd=rj)


def part_top(s):
    """A temp's host, the founder and the general manager."""
    tmp, put, state, PRE, DEFAULT_SLOTS, t0 = s.tmp, s.put, s.state, s.PRE, s.DEFAULT_SLOTS, s.t0
    office_at, expect, badge_of, st2 = s.office_at, s.expect, s.badge_of, s.st2

    (tmp / "state.json").write_text(json.dumps(st2), encoding="utf-8")  # room for nine
    # a temp's host is its hiring badge's session as the roster holds it at the hire; backfill reads only
    # the record's by and that badge's session; nothing is typed in
    (tmp / "state-host.json").write_text(json.dumps({"shift": {"id": "h", "crew_max": 8}, "rota": {"slots": DEFAULT_SLOTS}}))
    dh, dh0 = tmp / "office-host", tmp / "office-host0"
    run_h1, run_h0 = (office_at(o, t0, FOUNDRY_PATHS_STATE=str(tmp / "state-host.json")) for o in (dh, dh0))
    th = ("--role", "builder", "--kind", "temp", "--job", "j", "--eta", "30m")
    mh = badge_of(run_h1("appoint", "--name", "mgr-h", "--session", "local_mh", at=1)[1])
    mh0 = badge_of(run_h0("appoint", "--name", "mgr-h0", at=1)[1])
    run_h1("clock-in", "--badge", mh, at=2), run_h0("clock-in", "--badge", mh0, at=2)
    rc, out = run_h1("hire", "--by", mh, "--name", "t-a", *th, at=3)
    ta, r1 = badge_of(out), read_roster(dh)["badges"]["TMP-01"]
    expect("a temp hired by a manager with a session carries that session as its host, and the hire says so",
           rc == 0 and (r1["host_badge"], r1["host_session"]) == ("MGR-1", "local_mh") and "session local_mh (from" in out, out)
    rc, out = run_h0("hire", "--by", mh0, "--name", "t-0", *th, at=3)
    r0 = read_roster(dh0)["badges"].get("TMP-01", {})
    expect("a hiring badge with no session: the hire succeeds, both fields empty, one line says not independent",
           rc == 0 and (r0.get("host_badge"), r0.get("host_session")) == ("", "") and "cannot be graded as independent"
           in out and "cannot be graded as independent" in run_h0("host", "TMP-01", at=4)[1], out)
    rc, out = run_h1("hire", "--by", mh, "--name", "t-x", *th, "--host-session", "local_typed", at=4)
    expect("a host typed on the hire's command line is refused and mints nothing",
           rc == 2 and "TMP-02" not in read_roster(dh)["badges"], out)
    run_h1("clock-in", "--badge", ta, at=5)
    rc, out = run_h1("roster", at=6)
    rc2, out2 = run_h1("me", "--badge", ta, at=6)
    expect("roster shows a temp's host after its name, and me shows it too",
           "TMP-01 t-a (host MGR-1 local_mh) " in out and "your host: MGR-1 local_mh" in out2, out + out2)
    run_h1("hire", "--by", mh, "--name", "t-b", *th, at=7)  # TMP-02, hired in local_mh before any assign event
    run_h1("assign", "MGR-1", "--session", "local_mh2", "--by", mh, at=8)
    for n in ("t-c", "t-d", "t-e"):  # TMP-05 (t-e) hired in local_mh2, after a logged assign
        run_h1("hire", "--by", mh, "--name", n, *th, at=9)
    emp = badge_of(run_h1("hire", "--by", mh, "--name", "s-e", "--role", "builder", "--kind", "session", "--job", "j",
                          "--eta", "30m", at=10)[1])
    rh = read_roster(dh)
    for t_ in ("TMP-02", "TMP-03", "TMP-05"):  # as hired before no host fields
        [rh["badges"][t_].pop(k) for k in ("host_badge", "host_session")]
    rh["badges"]["TMP-03"]["by"] = "MGR-0"  # its hiring badge, since revoked
    rh["badges"]["MGR-0"] = {"id": "MGR-0", "line": "-", "name": "old", "role": "MANAGER", "kind": "SESSION",
                             "session": "local_old", "revoked": t0, "issued": t0}
    rh["badges"]["TMP-04"]["revoked"] = t0
    write_roster(dh, rh)
    rc, out = run_h1("assign", "MGR-1", "--session", "local_S2", at=11)  # after every hire: never a host
    asg = [(e["id"], e["for"], e["old"], e["new"]) for e in read_events(dh) if e["ev"] == "assign"]
    expect("assign logs the badge, its old session and its new one (under --by's id, else the office's)",
           rc == 0 and asg == [("MGR-1", "MGR-1", "local_mh", "local_mh2"), ("office", "MGR-1", "local_mh2", "local_S2")],
           str(asg) + out)
    before = json.dumps(read_roster(dh), sort_keys=True)
    bad_runs = [run_h1("host", "--backfill", "--by", mh, "--session", "local_typed", at=12),
                run_h1("host", "EMP-01", "--backfill", "--by", mh, at=12),
                run_h1("host", "--backfill", "--by", rh["badges"]["TMP-04"]["line"], at=12)]
    expect("controls: backfill refuses a typed session, a session badge and a revoked --by line, and fills nothing",
           [r[0] for r in bad_runs] == [2, 3, 3] and "not a temp" in bad_runs[1][1] and "revoked" in bad_runs[2][1]
           and json.dumps(read_roster(dh), sort_keys=True) == before, str(bad_runs))
    rc, out = run_h1("host", "--backfill", "--by", mh, at=13)
    ra = read_roster(dh)["badges"]
    expect("backfill never writes the hiring badge's session as it is now (local_S2, assigned after the hire): "
           "with no logged assign before the hire it fills the badge only, says why, and changes nothing else",
           rc == 0 and {**rh["badges"]["TMP-02"], "host_badge": "MGR-1", "host_session": ""} == ra["TMP-02"]
           and "local_S2" not in out and "filled TMP-02: host badge MGR-1 only" in out and NO_HIRE_SESSION in out, out)
    expect("backfill takes a session only from the last assign event before the hire, skips a revoked hiring "
           "line, keeps a recorded host",
           ra["TMP-05"]["host_session"] == "local_mh2" and "host_session" not in ra["TMP-03"]
           and "not filled TMP-03: MGR-0's line was revoked" in out and "kept TMP-01" in out and "2 filled of 5" in out, out)
    h2, h1, h0 = run_h1("host", "TMP-02", at=14)[1], run_h1("host", "TMP-01", at=14)[1], run_h0("host", "TMP-01", at=14)[1]
    expect("host says how the office knows each temp's host, and plainly when no session was recorded",
           "filled by MGR-1's host --backfill" in h2 and NO_HIRE_SESSION in h2 and "cannot be graded" in h2
           and "recorded at the hire from" in h1 and "no session was recorded" in h0 and "from the hiring" not in h0
           and "is a session badge" in run_h1("host", "EMP-01", at=14)[1], h2 + h1 + h0 + emp)

    # the founder: one badge outside the headcount, on its own roster line above the manager; it clocks in, posts
    # progress and clocks out, and its line is refused wherever the manager's is asked for
    df = tmp / "office-founder"
    (tmp / "state-founder.json").write_text(json.dumps(state), encoding="utf-8")  # crew_max 2

    run_f = office_at(df, t0, FOUNDRY_PATHS_STATE=str(tmp / "state-founder.json"))
    rc, out = run_f("found", "--name", "founder-a", "--session", "local_fdr", at=10)
    f1 = badge_of(out) if rc == 0 else ""
    expect("found mints the one founder badge, FDR-1, with the profile's prefix and ROLE:FOUNDER",
           rc == 0 and f1.startswith(f"{PRE} ID:FDR-1 ") and "ROLE:FOUNDER" in f1
           and read_roster(df).get("founder") == "FDR-1" and ((df / "badges" / "FDR-1.svg").is_file() or not HAVE_SEGNO), out)
    rc, out = run_f("verify", f1, at=11)
    expect("a founder's line verifies", rc == 0 and "genuine: FDR-1 founder-a founder" in out, out)
    rc, out = run_f("found", "--name", "founder-b", "--session", "local_fdr", at=12)
    expect("a second founder badge replaces one that never clocked in, on its own session, and the old line is revoked",
           rc == 0 and "FDR-2" in out and read_roster(df)["founder"] == "FDR-2" and run_f("verify", f1, at=13)[0] == 3, out)
    f2 = badge_of(out) if rc == 0 else ""
    rc, out = run_f("clock-in", "--badge", f2, at=20)
    expect("the founder clocks in, with no finish estimate", rc == 0 and "FDR-2 founder-b clocked in" in out
           and "approximate finish" not in out, out)
    rc, out = run_f("found", "--name", "founder-c", at=30)
    expect("found is refused while another founder badge is on the clock, and changes nothing",
           rc == 3 and "is the founder and on the clock" in out and "--relieve" in out
           and read_roster(df)["founder"] == "FDR-2" and "FDR-3" not in read_roster(df)["badges"], out)
    rc, out = run_f("appoint", "--name", "mgr-f", "--session", "local_mgr-f", at=40)
    mf = badge_of(out) if rc == 0 else ""
    run_f("clock-in", "--badge", mf, at=50)
    rc, out = run_f("progress", "--badge", f2, "--pct", "20", "--note", "auditing the roadmap", at=60)
    expect("the founder posts progress", rc == 0 and "FDR-2 at 20%" in out, out)
    hire_args = ("--name", "b-f", "--role", "builder", "--kind", "temp", "--job", "j", "--eta", "30m")
    rc, out = run_f("hire", "--by", f2, *hire_args, at=70)
    expect("hire refuses a founder's line as --by: the founder does not hire",
           rc == 3 and "the founder does not hire" in out and len(read_roster(df)["badges"]) == 3, out)
    rc, out = run_f("hire", "--by", mf, "--name", "founder-x", "--role", "founder", "--kind", "session", "--job", "j", "--eta", "30m", at=71)
    expect("nobody is hired as a FOUNDER (or a MANAGER)", rc == 3 and "hire one of BUILDER" in out, out)
    rc, out = run_f("hire", "--by", mf, *hire_args, at=72)
    expect("with a founder and a manager on the clock, the first hire is crew 1 of 2: neither counts",
           rc == 0 and "crew 1 of 2" in out, out)
    for cmd_args in (("amend", "TMP-01", "--by", f2, "--job", "x"), ("end-shift", "--by", f2), ("brief", "TMP-01", "--by", f2),
                     ("assign", "TMP-01", "--session", "local_x", "--by", f2),
                     ("clock-out", "--by", f2, "--id", "TMP-01", "--result", "lost")):
        n_ev = len(read_events(df))
        rc, out = run_f(*cmd_args, at=80)
        expect(f"{cmd_args[0]} refuses a founder's line as --by and writes nothing",
               rc == 3 and "founder" in out and len(read_events(df)) == n_ev
               and read_roster(df)["badges"]["TMP-01"].get("session") is None, out)
    rc, out = run_f("assign", "TMP-01", "--session", "local_x", "--by", mf, at=81)
    expect("assign takes the manager's line as --by", rc == 0 and read_roster(df)["badges"]["TMP-01"]["session"] == "local_x", out)
    rc, out = run_f("clock-out", "--by", mf, "--id", "FDR-2", "--result", "lost", at=82)
    expect("the manager does not clock the founder out", rc == 3 and "does not clock the founder out" in out, out)
    rc, out = run_f("amend", "FDR-2", "--by", mf, "--job", "x", at=83)
    expect("a founder badge is not amended", rc == 3 and "no employee badge" in out, out)
    rc, out = run_f("roster", at=90)
    rows = out.splitlines()
    i_f = next((i for i, l in enumerate(rows) if l.startswith("  founder FDR-2 founder-b: UP")), -1)
    i_m = next((i for i, l in enumerate(rows) if l.startswith("  manager MGR-1 mgr-f: UP")), -1)
    expect("the roster shows the founder on its own line above the manager, outside the headcount and the crew rows",
           rc == 0 and 0 <= i_f < i_m and "20%" in rows[i_f] and "auditing the roadmap" in rows[i_f]
           and "crew 1 of 2" in out and "on the clock (0):" in out and "    FDR-2" not in out, out)
    cf = crew(df, t0 + 90)
    expect("crew() names the founder, and the headcount holds neither the founder nor the manager",
           cf["founder"] == "FDR-2" and [b["id"] for b in headcount(cf)] == ["TMP-01"], str(cf["founder"]))
    late_f = next(b for b in crew(df, t0 + 60 + 4 * 3600)["badges"] if b["id"] == "FDR-2")
    expect("a founder is never OVERDUE; silent past the manager's limit it reads STALE",
           late_f["status"] == "STALE" and next(b for b in crew(df, t0 + 60 + 3600)["badges"] if b["id"] == "FDR-2")["status"] == "UP",
           late_f["status"])
    rc, out = run_f("me", "--badge", f2, at=91)
    expect("me for a founder prints its record and the manager, and no employee brief",
           rc == 0 and "FDR-2 founder-b (founder, session)" in out and "manager on the clock: MGR-1" in out
           and "a founder has no brief" in out and "foundry-founder" in out and "--- your brief" not in out, out)
    n_ev = len(read_events(df))
    rc, out = run_f("found", "--name", "founder-x", "--relieve", "--session", "local_mgr-f", at=91.5)
    expect("found --relieve refuses a session the manager holds and writes nothing over the founder on the clock",
           rc == 3 and "already holds MGR-1" in out and len(read_events(df)) == n_ev and not read_roster(df)["badges"]["FDR-2"].get("revoked"), out)
    rc, out = run_f("end-shift", "--by", mf, at=92)
    expect("the manager's end-shift leaves the founder on the clock and out of the crew list",
           rc == 0 and "FDR-2" not in out and next(b for b in crew(df, t0 + 93)["badges"] if b["id"] == "FDR-2")["on"], out)
    rc, out = run_f("found", "--name", "founder-c", "--relieve", "--session", "local_fdr", at=100)
    f3 = badge_of(out) if rc == 0 else ""
    evf = [e for e in read_events(df) if e["id"] == "FDR-2" and e["ev"] == "out"]
    expect("found --relieve on the old founder's own session mints FDR-3, clocks it out as relieved and revokes its badge",
           rc == 0 and "FDR-3" in f3 and "FDR-2 relieved" in out and len(evf) == 1 and evf[0]["result"] == "relieved"
           and read_roster(df)["founder"] == "FDR-3" and run_f("verify", f2, at=101)[0] == 3
           and read_roster(df)["manager"] == "MGR-1", out)
    run_f("clock-in", "--badge", f3, at=110)
    rc, out = run_f("clock-out", "--badge", f3, "--result", "done", "--note", "the audit is filed", at=120)
    expect("the founder clocks out", rc == 0 and "FDR-3 founder-c clocked out" in out, out)
    rc, out = run_f("roster", at=130)
    expect("a founder off the clock still has its roster line, as OUT", "  founder FDR-3 founder-c: OUT" in out, out)

    # the general manager: one badge (GM-n) minted only on the user's own words, outside the headcount, unable to
    # hire; the roster and status show it; flow_graph.manager (flow.py graph edits, plan_flow.py new and build into
    # the main checkout) takes its line while it is the roster's current G.M.
    dg = tmp / "office-gm"
    (tmp / "state-gm.json").write_text(json.dumps(state), encoding="utf-8")  # crew_max 2
    said = "make this session the G.M. (the user, 2026-12-09 00:30)"

    run_g = office_at(dg, t0, FOUNDRY_PATHS_STATE=str(tmp / "state-gm.json"))
    rc, out = run_g("gm", "--name", "gm-a", at=5)
    rc2, out2 = run_g("gm", "--name", "gm-a", "--words", "   ", at=6)
    expect("gm is refused without the user's words (none, or blank) and writes nothing",
           rc == 2 and "--words" in out and rc2 == 3 and "user's own words" in out2
           and not read_roster(dg)["badges"] and not read_roster(dg).get("gm"), out + out2)
    rc, out = run_g("gm", "--name", "gm-a", "--words", said, "--session", "local_gm", at=10)
    g1 = badge_of(out) if rc == 0 else ""
    rg = read_roster(dg)
    expect("gm mints the one G.M. badge, GM-1, ROLE:GM, on the user's words, with its session",
           rc == 0 and g1.startswith(f"{PRE} ID:GM-1 ") and "ROLE:GM " in g1 and rg.get("gm") == "GM-1"
           and rg["badges"]["GM-1"].get("words") == said and rg["badges"]["GM-1"].get("session") == "local_gm"
           and said in out, out)
    rc, out = run_g("verify", g1, at=11)
    expect("a G.M.'s line verifies", rc == 0 and "genuine: GM-1 gm-a gm" in out, out)
    rc, out = run_g("clock-in", "--badge", g1, at=20)
    expect("the G.M. clocks in, with no finish estimate", rc == 0 and "GM-1 gm-a clocked in" in out
           and "approximate finish" not in out, out)
    rc, out = run_g("gm", "--name", "gm-b", "--words", said, at=30)
    expect("gm is refused while another G.M. badge is on the clock, and changes nothing",
           rc == 3 and "is the G.M. and on the clock" in out and "--relieve" in out
           and read_roster(dg)["gm"] == "GM-1" and "GM-2" not in read_roster(dg)["badges"], out)
    rc, out = run_g("appoint", "--name", "mgr-g", "--session", "local_mgr-g", at=40)
    mg = badge_of(out) if rc == 0 else ""
    run_g("clock-in", "--badge", mg, at=50)
    rc, out = run_g("gm", "--name", "gm-b", "--words", said, "--relieve", "--session", "local_mgr-g", at=55)
    expect("gm refuses a session the manager holds (one badge per session) and writes nothing", rc == 3
           and "already holds MGR-1" in out and read_roster(dg)["gm"] == "GM-1" and not read_roster(dg)["badges"]["GM-1"].get("revoked"), out)
    rc, out = run_g("progress", "--badge", g1, "--pct", "10", "--note", "reading the pulse", at=60)
    expect("the G.M. posts progress", rc == 0 and "GM-1 at 10%" in out, out)
    n_badges = len(read_roster(dg)["badges"])
    rc, out = run_g("hire", "--by", g1, *hire_args, at=70)
    expect("hire refuses a G.M.'s line as --by: the G.M. does not hire, and nothing is written",
           rc == 3 and "the G.M. does not hire" in out and len(read_roster(dg)["badges"]) == n_badges, out)
    rc, out = run_g("hire", "--by", mg, "--name", "gm-x", "--role", "gm", "--kind", "session", "--job", "j", "--eta", "30m", at=71)
    expect("nobody is hired as a GM", rc == 3 and "hire one of BUILDER" in out and len(read_roster(dg)["badges"]) == n_badges, out)
    rc, out = run_g("hire", "--by", mg, *hire_args, at=72)
    expect("with a G.M. and a manager on the clock, the first hire is crew 1 of 2: neither counts",
           rc == 0 and "crew 1 of 2" in out, out)
    for cmd_args in (("amend", "TMP-01", "--by", g1, "--job", "x"), ("end-shift", "--by", g1), ("brief", "TMP-01", "--by", g1),
                     ("assign", "TMP-01", "--session", "local_x", "--by", g1),
                     ("clock-out", "--by", g1, "--id", "TMP-01", "--result", "lost"),
                     ("freeze", "on", "--by", g1, "--why", "w"), ("round", "--by", g1), ("handoff", "--by", g1),
                     ("timers", "init", "--by", g1)):
        n_ev = len(read_events(dg))
        rc, out = run_g(*cmd_args, at=80)
        expect(f"{' '.join(cmd_args[:2]) if cmd_args[0] in ('freeze', 'timers') else cmd_args[0]} refuses a G.M.'s line as --by and writes nothing",
               rc == 3 and "G.M." in out and len(read_events(dg)) == n_ev
               and read_roster(dg)["badges"]["TMP-01"].get("session") is None and not (dg / FREEZE_FILE).exists(), out)
    rc, out = run_g("assign", "TMP-01", "--session", "local_gm", at=81)
    rc2, out2 = run_g("assign", "GM-1", "--session", "local_mgr-g", at=81)
    expect("assign refuses a session the G.M. or the manager holds", rc == rc2 == 3 and "already holds GM-1" in out
           and "already holds MGR-1" in out2 and read_roster(dg)["badges"]["GM-1"]["session"] == "local_gm", out + out2)
    rc, out = run_g("clock-out", "--by", mg, "--id", "GM-1", "--result", "lost", at=82)
    expect("the manager does not clock the G.M. out", rc == 3 and "does not clock the G.M. out" in out, out)
    rc, out = run_g("amend", "GM-1", "--by", mg, "--job", "x", at=83)
    expect("a G.M. badge is not amended", rc == 3 and "no employee badge" in out, out)
    for cmd in ("roster", "status"):
        rc, out = run_g(cmd, at=90)
        rows = out.splitlines()
        i_g = next((i for i, l in enumerate(rows) if l.startswith("  G.M. GM-1 gm-a: UP")), -1)
        i_m = next((i for i, l in enumerate(rows) if l.startswith("  manager MGR-1 mgr-g: UP")), -1)
        expect(f"{cmd} shows the G.M. and its session on its own line above the manager, outside the headcount and the crew rows",
               rc == 0 and 0 <= i_g < i_m and "10%" in rows[i_g] and "local_gm" in rows[i_g] and "reading the pulse" in rows[i_g]
               and "crew 1 of 2" in out and "    GM-1" not in out, out)
    cg = crew(dg, t0 + 90)
    expect("crew() names the G.M., and the headcount holds neither the G.M. nor the manager",
           cg["gm"] == "GM-1" and [b["id"] for b in headcount(cg)] == ["TMP-01"], str(cg.get("gm")))
    late_g = next(b for b in crew(dg, t0 + 60 + 4 * 3600)["badges"] if b["id"] == "GM-1")
    expect("a G.M. is never OVERDUE; silent past the manager's limit it reads STALE", late_g["status"] == "STALE", late_g["status"])
    rc, out = run_g("me", "--badge", g1, at=91)
    expect("me for a G.M. prints its record, the manager and the user's words, and no employee brief",
           rc == 0 and "GM-1 gm-a (gm, session)" in out and "manager on the clock: MGR-1" in out
           and "the G.M. has no brief" in out and prof().skill("gm") in out and said in out
           and "--- your brief" not in out, out)
    import flow_graph as fg  # the one badge check behind flow.py graph edits and plan_flow.py new and build

    def graph_ok(line):
        was, os.environ["FOUNDRY_NOW"] = os.environ.get("FOUNDRY_NOW"), str(t0 + 1000)  # the office's clock, past every punch
        try:
            return fg.manager(line, office_dir=dg)[0]["id"]
        except fg.Refused as e:
            return f"refused: {e}"
        finally:
            os.environ.pop("FOUNDRY_NOW") if was is None else os.environ.update(FOUNDRY_NOW=was)
    expect("flow_graph.manager takes the current G.M.'s line, as it takes the manager's, and refuses a crew line",
           graph_ok(g1) == "GM-1" and graph_ok(mg) == "MGR-1" and graph_ok(read_roster(dg)["badges"]["TMP-01"]["line"]).startswith("refused"),
           f"{graph_ok(g1)} {graph_ok(mg)}")
    rc, out = run_g("gm", "--name", "gm-b", "--words", said, "--relieve", at=100)
    g2 = badge_of(out) if rc == 0 else ""
    evg = [e for e in read_events(dg) if e["id"] == "GM-1" and e["ev"] == "out"]
    expect("gm --relieve (on the user's words) mints GM-2, clocks the old G.M. out as relieved and revokes its badge",
           rc == 0 and "GM-2" in g2 and "GM-1 relieved" in out and len(evg) == 1 and evg[0]["result"] == "relieved"
           and read_roster(dg)["gm"] == "GM-2" and run_g("verify", g1, at=101)[0] == 3
           and read_roster(dg)["manager"] == "MGR-1", out)
    off_clock = graph_ok(g2)
    rc, out = run_g("clock-in", "--badge", g2, at=110)
    expect("flow_graph.manager refuses the relieved G.M.'s line, and takes the new one only once it is on the clock",
           graph_ok(g1).startswith("refused") and off_clock.startswith("refused") and graph_ok(g2) == "GM-2", f"{graph_ok(g1)} {off_clock}")
    rc, out = run_g("clock-out", "--badge", g2, "--result", "done", "--note", "the pulse is filed", at=120)
    expect("the G.M. clocks out itself", rc == 0 and "GM-2 gm-b clocked out" in out, out)
    rc, out = run_g("roster", at=130)
    expect("a G.M. off the clock still has its roster line, as OUT", "  G.M. GM-2 gm-b: OUT" in out, out)
    # last in this office, so a missing refusal fails its own line and no later one: found mints on a session no later
    # line asks for, while a missing appoint refusal would revoke MGR-1 and free local_mgr-g, so appoint comes last
    run_g("gm", "--name", "gm-c", "--words", said, "--session", "local_gm3", at=131)
    rc, out = run_g("found", "--name", "fdr-x", "--session", "local_mgr-g", at=132)
    expect("found refuses a session the manager holds and writes nothing", rc == 3 and "already holds MGR-1" in out
           and not read_roster(dg).get("founder") and "FDR-1" not in read_roster(dg)["badges"], out)
    n_ev = len(read_events(dg))
    rc, out = run_g("appoint", "--name", "mgr-x", "--relieve", "--this-slot", "--session", "local_gm3", at=133)
    rg = read_roster(dg)
    expect("appoint refuses a session the G.M. holds and writes nothing", rc == 3 and "already holds GM-3" in out
           and rg["manager"] == "MGR-1" and not rg["badges"]["MGR-1"].get("revoked") and len(read_events(dg)) == n_ev, out)
    dg2 = tmp / "office-gm-desk"
    put(dg2, "gm/gm.json", json.dumps({"id": "GM-1", "name": "first", "session": "local_old", "at": "2026-12-08T16:49-06:00"}))
    rc = office_at(dg2, t0, FOUNDRY_PATHS_STATE=str(tmp / "state-gm.json"))("gm", "--name", "gm-c", "--words", said, at=140)[0]
    expect("the office's first G.M. badge numbers past the G.M. the desk appointed itself before (gm/gm.json's GM-1)",
           rc == 0 and read_roster(dg2).get("gm") == "GM-2" and "GM-1" not in read_roster(dg2)["badges"], str(read_roster(dg2)))


def part_round(s):
    """Titles and models, the freeze, the round, the branch warning, the inbox gate, the hand-off and the timers."""
    tmp, repo, genv, put, resource, prof_head = s.tmp, s.repo, s.genv, s.put, s.resource, s.prof_head
    env, RES, DEFAULT_SLOTS, t0, runner, expect = s.env, s.RES, s.DEFAULT_SLOTS, s.t0, s.runner, s.expect
    trap, badge_of, henv, g, st2 = s.trap, s.badge_of, s.henv, s.g, s.st2

    (tmp / "state.json").write_text(json.dumps(st2), encoding="utf-8")  # room for nine
    repo.mkdir()
    g("init", "-q", "-b", "main")
    put(repo, "src/app/core/lib.py", "A = 1\n")
    put(repo, "docs/readme.md", "x\n")
    g("add", "-A")
    g("commit", "-q", "-m", "base")

    # titles, models, the push rule, the freeze, the round, the hand-off brief and the timers, in an office of
    # their own: a profile with [titles], [models], [flagged] and git.push, and a state with usage, decisions,
    # blockers and a failure
    dT = tmp / "office-titles"
    iso = lambda ts: dt.datetime.fromtimestamp(ts, dt.timezone.utc).isoformat()
    state_t = {"shift": {"id": "t-shift", "crew_max": 12,
                         "blocks": [{"time": "10:00", "title": "build M1", "status": "done", "checkpoint": "C1"},
                                    {"title": "grade G1", "status": "pending", "done_when": "G1 says PASS"}]},
               "rota": {"slots": DEFAULT_SLOTS}, "now": {"headline": "M1 is being built", "tree": "abc1234"},
               "usage": {"stop": 80, "points": [{"at": iso(t0 - 5 * 3600), "weekly": 40}]},
               "decisions": [{"id": "D1", "question": "how many seats", "status": "open"},
                             {"id": "D2", "question": "settled", "status": "decided"}],
               "blockers": [{"what": "the signing key", "owner": "the user"}, {"what": "a slow test", "owner": "EMP-01"}],
               "failures": [{"id": "F1", "what": "G1 VOID on the harness", "status": "open", "owner": "EMP-01", "from": "R999"},
                            {"id": "F2", "what": "old", "status": "fixed"}]}
    (tmp / "state-titles.json").write_text(json.dumps(state_t), encoding="utf-8")
    put(tmp, "titles.toml", prof_head + resource + "[git]\npush = true\n[models]\nscout = \"model-s\"\nfixer = \"model-f\"\n"
        "[flagged.fixer]\nmodel = \"model-flag\"\ntrailer = \"Built-by: model-flag\"\n"
        "[titles.auditor]\nlike = \"reviewer\"\nkinds = [\"session\"]\ndoes = \"audits the release notes\"\n"
        "[titles.broken]\nlike = \"nobody\"\n")

    def run_t(*args, at, profile="titles.toml", state_name="state-titles.json", cwd=tmp, base=None):
        e = {**(base or env), "FOUNDRY_PATHS_OFFICE": str(dT), "FOUNDRY_PATHS_STATE": str(tmp / state_name)}
        if profile:
            e["FOUNDRY_PROFILE"] = str(tmp / profile)
        return runner(e)(*args, at=at, cwd=cwd)

    def hire_t(name, *more, at, kind="temp", **kw):
        return run_t("hire", "--by", mT, "--name", name, "--kind", kind, "--job", f"the job of {name}", "--eta", "30m",
                     *more, at=at, **kw)

    rc, out = run_t("found", "--name", "fdr-t", at=1)
    fT = badge_of(out) if rc == 0 else ""
    rc, out = run_t("appoint", "--name", "mgr-t", "--session", "local_mgr-t", at=2)
    mT = badge_of(out) if rc == 0 else ""
    run_t("clock-in", "--badge", mT, at=3)
    rosterT = lambda: read_roster(dT)["badges"]

    rc, out = hire_t("fix-1", "--title", "fixer", "--files", "src/app/**", at=10)
    fx = badge_of(out) if rc == 0 else ""
    rec_fx = rosterT().get("TMP-01", {})
    expect("hire --title fixer sets the role BUILDER, keeps the title on the roster and prints it",
           rc == 0 and "ROLE:BUILDER" in fx and rec_fx.get("title") == "fixer" and rec_fx.get("role") == "BUILDER"
           and "hired TMP-01 fix-1 (fixer (builder), temp)" in out, out)
    expect("the brief prints the title's card: its role, kinds, what it does, may write and hands in",
           "Your card (fixer): role builder; hired as session or temp" in out and "    Does: fixes one filed failure" in out
           and "    May write: the files its badge owns" in out and "    Hands in: its commits, the failure's id" in out
           and "TMP-01 (fix-1, fixer (builder))" in out, out)
    expect("a flagged title's brief names the model of [flagged], not of [models], and the trailer every commit ends with",
           "Model: model-flag (the manager sets the session to it; say in your first progress note which model you run on)" in out
           and "Model: model-f (" not in out
           and "Every commit of yours ends with the trailer: Built-by: model-flag. Your commits get an in-depth review." in out
           and "  model: model-flag ([flagged.fixer])" in out, out)
    expect("with git.push true the brief says to push only the badge's own branch",
           "git add -- <paths> only; push only your own branch, never the main branch)" in out and "; no push)" not in out, out)
    rc, out = run_t("brief", "TMP-01", "--by", mT, at=11, profile=None)
    expect("with git.push false (the default) the brief says no push, and with no [models] or [flagged] no model or trailer",
           rc == 0 and "git add -- <paths> only; no push)" in out and "Model:" not in out and "trailer" not in out
           and "Your card (fixer)" in out, out)
    n_badges = len(rosterT())
    rc, out = hire_t("x-1", "--title", "plumber", at=12)
    expect("hire refuses an unknown title, lists the known ones (the profile's too) and mints nothing",
           rc == 3 and "the known titles are" in out and all(t in out for t in ("auditor", "builder", "cleaner", "fixer", "grader",
                                                                              "reviewer", "scout", "triager"))
           and len(rosterT()) == n_badges, out)
    rc, out = hire_t("x-2", "--title", "broken", at=13)
    expect("hire refuses a title whose profile card is broken, and says what is wrong with it",
           rc == 3 and "is broken" in out and "names no built-in card" in out and len(rosterT()) == n_badges, out)
    rc, out = hire_t("x-3", "--title", "auditor", at=14)
    rc2, out2 = hire_t("x-4", "--title", "grader", "--lane", "G1", at=14.5)
    expect("hire refuses a kind the title's card does not allow: a profile card's session only, a grader as a temp",
           rc == 3 and "title auditor is hired as session, not as a temp" in out and rc2 == 3 and "independent" in out2
           and len(rosterT()) == n_badges, out + out2)
    rc, out = hire_t("x-5", "--title", "fixer", "--role", "scout", at=15)
    expect("--title with a --role its card does not carry is refused", rc == 3 and "is a BUILDER card" in out
           and len(rosterT()) == n_badges, out)
    rc, out = run_t("hire", "--by", mT, "--name", "x-6", "--kind", "temp", "--job", "j", "--eta", "30m", at=16)
    expect("hire with neither --role nor --title is a usage error (exit 2)", rc == 2 and "--role or --title" in out, out)
    rc, out = hire_t("aud-1", "--title", "auditor", at=17, kind="session")
    rec_au = rosterT().get("EMP-01", {})
    expect("a profile card built like a built-in takes its role and independence and its own text; no model is named for it",
           rc == 0 and rec_au.get("role") == "REVIEWER" and rec_au.get("title") == "auditor"
           and "Your card (auditor): role reviewer; hired as session; independent" in out
           and "    Does: audits the release notes" in out and "    May write: its review file only (under docs/reviews/)" in out
           and "Model:" not in out, out)
    rc, out = hire_t("sc-1", "--role", "scout", at=18)
    rec_sc = rosterT().get("TMP-02", {})
    expect("--role alone hires on the role's own card, prints as before, and reads [models] by the role",
           rc == 0 and rec_sc.get("title") == "scout" and "hired TMP-02 sc-1 (scout, temp)" in out
           and "Your card (scout): role scout" in out and "(sc-1, scout), hired by" in out and "Model: model-s (" in out, out)
    rc, out = hire_t("tri-1", "--title", "triager", at=19)
    expect("a title [models] does not name reads the model of its role",
           rc == 0 and rosterT().get("TMP-03", {}).get("role") == "SCOUT" and "Model: model-s (" in out
           and "Your card (triager)" in out, out)
    n_badges = len(rosterT())
    rc, out = hire_t("fix-2", "--title", "fixer", "--model", "model-other", at=20)
    expect("hiring a flagged title with another --model is refused and mints nothing",
           rc == 3 and "is flagged" in out and "--force-model" in out and len(rosterT()) == n_badges, out)
    rc, out = hire_t("fix-2", "--title", "fixer", "--model", "model-other", "--force-model", at=21)
    expect("--force-model takes it: the brief names that model, the roster keeps it, and the trailer still stands",
           rc == 0 and rosterT().get("TMP-04", {}).get("model") == "model-other" and "Model: model-other (" in out
           and "the trailer: Built-by: model-flag." in out, out)
    rc, out = hire_t("cl-1", "--title", "cleaner", "--model", "model-c", at=22)
    expect("hire --model overrides [models] and is stored", rc == 0 and rosterT().get("TMP-05", {}).get("model") == "model-c"
           and "Model: model-c (" in out and "model-s" not in out, out)
    run_t("clock-in", "--badge", fx, at=30)
    rc, out = run_t("roster", at=31)
    rc2, out2 = run_t("me", "--badge", fx, at=32)
    expect("the roster and me show the title beside the role, and me the model",
           "    TMP-01 fix-1 (host MGR-1 local_mgr-t) fixer (builder) temp: UP" in out and "TMP-01 fix-1 (fixer (builder), temp): UP" in out2
           and "your model: model-flag ([flagged.fixer])" in out2 and "Your card (fixer)" in out2, out + out2)
    os.environ["FOUNDRY_PROFILE"] = str(tmp / "titles.toml")
    cards = title_cards()
    expect("title_cards(): seven built-in cards and the profile's over them; a badge from before titles reads as its role",
           set(TITLE_CARDS) == {"builder", "fixer", "grader", "reviewer", "scout", "triager", "cleaner"}
           and cards["grader"]["kinds"] == ["session"] and cards["grader"]["independent"] and cards["reviewer"]["independent"]
           and cards["cleaner"]["role"] == "SCOUT" and cards["fixer"]["role"] == "BUILDER" and cards["auditor"]["like"] == "reviewer"
           and "problem" in cards["broken"] and TITLE_CARDS["reviewer"]["kinds"] == ["session", "temp", "workflow"]
           and title_of({"role": "SCOUT"}) == "scout" and title_text({"role": "SCOUT"}) == "scout"
           and model_of({"role": "SCOUT"}) == ("model-s", "[models] scout") and push_text().startswith("push only"), str(cards))
    os.environ.pop("FOUNDRY_PROFILE")
    expect("with no [titles], [models] or [flagged] in the profile: the built-in cards, no model, no push",
           set(title_cards()) == set(TITLE_CARDS) and model_of({"role": "SCOUT"}) == ("", "") and flagged_of("fixer") is None
           and push_text() == "no push", str(model_of({"role": "SCOUT"})))

    # handin: a commit of a flagged-title badge without the trailer line is a PROBLEM
    wtf = tmp / "repo-wt-flag"
    g("worktree", "add", "-q", str(wtf), "-b", "claude/fix-f1", "main")
    put(wtf, "src/app/core/fix.py", "B = 2\n")
    g("add", "-A", cwd=wtf)
    g("commit", "-q", "-m", "fix F1", cwd=wtf)
    put(wtf, "fix-report.md", "what the fixer did\n")
    rc, out = run_t("handin", "--badge", fx, "--file", "fix-report.md", at=40, cwd=wtf, base=henv)
    expect("handin makes a flagged title's commit without the trailer a PROBLEM that names the trailer and the commit",
           rc == 1 and "NOT READY" in out and "1 commit(s) lack the trailer line `Built-by: model-flag`" in out
           and g("rev-parse", "--short=8", "HEAD", cwd=wtf) in out, out)
    g("commit", "-q", "--amend", "-m", "fix F1\n\nwhy it broke\n\nBuilt-by: model-flag", cwd=wtf)
    rc, out = run_t("handin", "--badge", fx, "--file", "fix-report.md", at=41, cwd=wtf, base=henv)
    expect("with the trailer line on every commit the same hand-in is READY",
           rc == 0 and "READY (0 problem" in out and "lack the trailer" not in out, out)
    rc, out = run_t("handin", "--badge", fx, "--file", "fix-report.md", at=42, cwd=wtf, base=henv, profile="bare.toml")
    expect("with no [flagged] in the profile no trailer is asked for", rc == 0 and "trailer" not in out, out)

    # the freeze: the manager's, kept in the office, seen by the roster, me and freeze_facts(), with or without a queue
    rc, out = run_t("freeze", "show", at=50)
    expect("freeze show with no freeze says the checkout is open; freeze_facts() says off",
           rc == 0 and "no freeze" in out and freeze_facts(dT, t0 + 50) ==
           {"on": False, "by": None, "why": "", "lane": None, "at": None, "max_s": None, "stale": False}, out)
    n_ev = len(read_events(dT))
    rc, out = run_t("freeze", "on", "--by", fT, "--why", "counted run of G1", at=51)
    rc2, out2 = run_t("freeze", "on", "--by", mT, at=52)
    rc3, out3 = run_t("freeze", "on", "--why", "counted run of G1", at=53)
    rc4, out4 = run_t("freeze", "off", "--by", fT, at=54)
    expect("freeze on refuses a founder's line, a missing --why and a missing --by; off refuses a founder's line; "
           "nothing is written",
           rc == 3 and "founder" in out and rc2 == 3 and "--why" in out2 and rc3 == 3 and "--by" in out3 and rc4 == 3
           and "founder" in out4 and not (dT / FREEZE_FILE).exists() and len(read_events(dT)) == n_ev, out + out2 + out3 + out4)
    rc, out = run_t("freeze", "on", "--by", mT, "--why", "counted run of G1", "--lane", "G1", "--max", "3h", at=60)
    fj = json.loads((dT / FREEZE_FILE).read_text(encoding="utf-8")) if (dT / FREEZE_FILE).exists() else {}
    ev = read_events(dT)[-1]
    expect("freeze on writes freeze.json (by, why, lane, at, max_s) and punches the time clock under the manager",
           rc == 0 and fj == {"by": "MGR-1", "why": "counted run of G1", "lane": "G1", "at": t0 + 60, "max_s": 10800}
           and ev["ev"] == "freeze" and ev["on"] is True and ev["id"] == "MGR-1" and "FREEZE on by MGR-1" in out, out + str(fj))
    fz = freeze_facts(dT, t0 + 61)
    expect("freeze_facts() reports the freeze, and stale once past at + max_s",
           fz == {"on": True, "by": "MGR-1", "why": "counted run of G1", "lane": "G1", "at": t0 + 60, "max_s": 10800, "stale": False}
           and freeze_facts(dT, t0 + 60 + 10801)["stale"] and not freeze_facts(dT, t0 + 60 + 10799)["stale"], str(fz))
    rc, out = run_t("freeze", "on", "--by", mT, "--why", "another", at=62)
    expect("a second freeze on is refused while one is on, and the first stands",
           rc == 3 and "already on" in out and freeze_facts(dT, t0 + 62)["why"] == "counted run of G1", out)
    rc, out = run_t("roster", at=63)
    rc2, out2 = run_t("me", "--badge", fx, at=64)
    rc3, out3 = run_t("me", "--badge", fx, at=64, profile="no-resource.toml")
    rc4, out4 = run_t("freeze", "show", at=65)
    rc5, out5 = run_t("roster", "--json", at=65)
    expect("the roster prints a FREEZE line, me says FREEZE (with no shared resource too), show prints it, roster --json carries it",
           "  FREEZE by MGR-1 since " in out and "lane G1" in out and "counted run of G1" in out
           and "FREEZE: the main checkout is frozen by MGR-1" in out2 and "FREEZE: the main checkout is frozen by MGR-1" in out3
           and rc4 == 0 and out4.startswith("FREEZE by MGR-1") and rc5 == 0 and json.loads(out5)["freeze"]["on"] is True,
           out + out2 + out3 + out4)
    rc, out = run_t("handin", "--badge", fx, "--file", "fix-report.md", at=66, cwd=wtf, base=henv)
    expect("a hand-in during a freeze warns that the main checkout is frozen",
           rc == 0 and "warning  the main checkout is frozen (by MGR-1" in out, out)
    rc, out = run_t("roster", at=60 + 10900)
    expect("past its --max the roster's FREEZE line reads STALE", "STALE? it is past its limit" in out, out)
    rc, out = run_t("freeze", "off", "--by", mT, "--note", "records committed", at=70)
    ev = read_events(dT)[-1]
    rc2, out2 = run_t("freeze", "off", "--by", mT, at=71)
    rc3, out3 = run_t("me", "--badge", fx, at=72, profile="no-resource.toml")
    rc4, out4 = run_t("roster", at=72)
    expect("freeze off removes the file and punches the clock; a second off writes nothing; the roster and me say so no more",
           rc == 0 and not (dT / FREEZE_FILE).exists() and ev["ev"] == "freeze" and ev["on"] is False
           and ev.get("note") == "records committed" and "freeze lifted by MGR-1" in out and rc2 == 0
           and "nothing to lift" in out2 and read_events(dT)[-1] == ev and "FREEZE:" not in out3 and "FREEZE" not in out4
           and "no freeze on the main checkout" in out3, out + out2 + out3 + out4)
    (dT / FREEZE_FILE).write_text("{not json", encoding="utf-8")
    fz = freeze_facts(dT, t0 + 73)
    rc, out = run_t("roster", at=73)
    expect("a freeze.json that cannot be read counts as a freeze in force, and nothing crashes",
           fz["on"] and fz["by"] == "unknown" and "cannot be read" in fz["why"] and rc == 0 and "  FREEZE by unknown" in out, out)
    (dT / FREEZE_FILE).unlink()

    # the round: what needs the manager, most pressing first; it writes only with --by
    rc, out = run_t("fail", "--badge", fx, "--what", "G1 VOID on the rig", "--lane", "G1", "--verdict", "VOID", at=80)
    rid = (re.search(r"reported (R\d+)", out) or [None, "R?"])[1]
    n_ev = len(read_events(dT))
    rc, out = run_t("round", "--json", at=90)
    rj_ = trap(json.loads, out)[0] or {"needs": [], "crew": [], "seats": [], "first": ""}
    kinds = [n["kind"] for n in rj_["needs"]]
    texts = "\n".join(n["text"] for n in rj_["needs"])
    first_of = lambda k: kinds.index(k) if k in kinds else -1
    expect("round --json lists what needs the manager in order: usage, what waits on the user, reports, hand-ins, crew",
           rc == 0 and 0 == first_of("usage") < first_of("decision") < first_of("blocker") < first_of("report")
           < first_of("handin") < first_of("crew") and set(rj_) >= {"needs", "notes", "crew", "seats", "first", "usage", "freeze"},
           out)
    expect("the round names each thing and what to do about it",
           "no usage point in the last 4 hours (the last is 40%" in texts and "board.py usage <percent>" in texts
           and "D1 waits on the user" in texts and "D2 waits" not in texts and "the signing key" in texts and "a slow test" not in texts
           and f"{rid} from TMP-01 is not filed (G1 VOID: G1 VOID on the rig)" in texts and f"fail --from {rid}" in texts
           and "a new hand-in, TMP-01.md (Hand-in TMP-01 fix-1 (fixer (builder)): READY" in texts
           and "EMP-01 aud-1 (auditor (reviewer)) is a session badge with no session" in texts and "assign EMP-01" in texts
           and rj_["first"] == rj_["needs"][0]["text"], texts)
    expect("the round's crew is one line each and the shared resource's seats follow",
           [b["id"] for b in rj_["crew"]] == ["TMP-01", "EMP-01", "TMP-02", "TMP-03", "TMP-04", "TMP-05"]
           and rj_["crew"][0]["text"].startswith("TMP-01 fix-1 fixer (builder) temp: UP")
           and [s["text"] for s in rj_["seats"]] == ["seat main: free", "seat side: free"], str(rj_["crew"]) + str(rj_["seats"]))
    expect("a round without --by writes nothing: no punch, no seen file",
           len(read_events(dT)) == n_ev and not (dT / SEEN_FILE).exists() and rj_.get("wrote") is None, str(rj_.get("wrote")))
    rc, out = run_t("round", at=91)
    expect("the round as text: the numbered needs, the crew, the seats, and a last line `first: ...`",
           rc == 0 and "  needs you (" in out and "    1. [usage] no usage point" in out and "  crew (6):" in out
           and f"  {RES}:" in out and "    seat main: free" in out and "nothing written (no --by)" in out
           and out.rstrip().splitlines()[-1].startswith("first: no usage point in the last 4 hours"), out)
    rc, out = run_t("round", "--by", fT, at=92)
    expect("round refuses a founder's line as --by and writes nothing",
           rc == 3 and "founder" in out and len(read_events(dT)) == n_ev and not (dT / SEEN_FILE).exists(), out)
    run_t("progress", "--badge", mT, "--pct", "35", "--note", "block 1 merged", at=93)
    rc, out = run_t("round", "--by", mT, at=94)
    ev = read_events(dT)[-1]
    seen = json.loads((dT / SEEN_FILE).read_text(encoding="utf-8")) if (dT / SEEN_FILE).exists() else {}
    expect("round --by posts the manager's heartbeat (a progress punch, pct unchanged) and marks the listed hand-ins seen",
           rc == 0 and ev["ev"] == "progress" and ev["id"] == "MGR-1" and ev["pct"] == 35 and ev["note"].startswith("round:")
           and list(seen.get("seen", {})) == ["TMP-01.md"] and seen.get("by") == "MGR-1"
           and "posted MGR-1's heartbeat; marked seen: TMP-01.md" in out and "a new hand-in, TMP-01.md" in out, out)
    rc, out = run_t("round", at=95)
    expect("a hand-in marked seen is not listed again", rc == 0 and "a new hand-in" not in out, out)
    rc, out = run_t("handin", "--badge", fx, "--file", "fix-report.md", at=96, cwd=wtf, base=henv)
    rc, out = run_t("round", at=97)
    expect("a hand-in written again after it was seen is new again", rc == 0 and "a new hand-in, TMP-01.md" in out, out)
    over = json.loads(json.dumps(state_t))
    over["usage"]["points"].append({"at": iso(t0 + 98), "weekly": 85})
    (tmp / "state-titles-over.json").write_text(json.dumps(over), encoding="utf-8")
    rc, out = run_t("round", at=99, state_name="state-titles-over.json")
    expect("usage at or past the stop is the first thing, and a fresh point is not asked for again",
           "    1. [usage] usage 85% is at or past the stop at 80%: start no new work" in out
           and "no usage point in the last" not in out and out.rstrip().splitlines()[-1].startswith("first: usage 85%"), out)
    run_t("freeze", "on", "--by", mT, "--why", "counted run of G2", "--max", "30m", at=100)
    rc, out = run_t("round", "--json", at=101)
    rc2, out2 = run_t("round", "--json", at=100 + 1900)
    fr1 = [n for n in json.loads(out)["needs"] if n["kind"] == "freeze"]
    fr2 = [n for n in json.loads(out2)["needs"] if n["kind"] == "freeze"]
    expect("a freeze in force is listed to know, not to act on; past its limit it is one to act on",
           len(fr1) == 1 and fr1[0]["act"] is False and "a freeze is in force by MGR-1" in fr1[0]["text"]
           and len(fr2) == 1 and fr2[0]["act"] is True and "STALE?" in fr2[0]["text"] and "freeze off" in fr2[0]["text"],
           str(fr1) + str(fr2))
    run_t("freeze", "off", "--by", mT, at=102)
    (dT / "rq.lock").mkdir()
    (dT / "rq.lock" / "hold.json").write_text(json.dumps({"id": "MGR-1-counted-G1", "job": "counted G1", "since": t0 + 103,
                                                          "max": 600, "all": True, "prio": 0}), encoding="utf-8")
    rc, out = run_t("round", "--json", at=110)
    rc2, out2 = run_t("round", "--json", at=110 + 700)
    cr1 = [n for n in json.loads(out)["needs"] if n["kind"] == "counted"]
    cr2 = [n for n in json.loads(out2)["needs"] if n["kind"] == "counted"]
    expect("a counted run in the queue is listed to know; one whose hold is past its limit looks dead and is to act on",
           len(cr1) == 1 and cr1[0]["act"] is False and "MGR-1-counted-G1 is in the queue" in cr1[0]["text"]
           and len(cr2) == 1 and cr2[0]["act"] is True and "looks dead" in cr2[0]["text"] and "force-release" in cr2[0]["text"]
           and json.loads(out)["seats"][0]["text"].startswith("seat main: MGR-1-counted-G1 since "), str(cr1) + str(cr2))
    shutil.rmtree(dT / "rq.lock")
    (dT / "gm").mkdir(exist_ok=True)
    (dT / INBOX).write_text("".join(json.dumps(e) + "\n" for e in (
        {"ev": "ask", "id": "Q1", "at": "x", "from": "MGR-1", "question": "Which test name?", "blocks": "G2"},
        {"ev": "ask", "id": "Q2", "at": "x", "from": "MGR-1", "question": "Spend 3 USD?"},
        {"ev": "escalate", "id": "Q2", "by": "GM-1"},
        {"ev": "ask", "id": "Q3", "at": "x", "from": "MGR-1", "question": "Closed one?"}, {"ev": "close", "id": "Q3"})),
        encoding="utf-8")
    rc, out = run_t("round", "--json", at=111)
    rc2, out2 = run_t("round", at=111)
    ib = [n for n in json.loads(out)["needs"] if n["kind"] == "inbox"]
    expect("inbox: the round shows the inbox's open and escalated questions (needs and key inbox); with no G.M. at the "
           "desk the open one is to act on: ask the user, filed --from-inbox",
           rc == 0 and [n["text"][:2] for n in ib] == ["Q1", "Q2"] and ib[0]["act"] is True and "--from-inbox Q1" in ib[0]["text"]
           and ib[1]["act"] is False and "escalated to the user" in ib[1]["text"]
           and [q["id"] for q in json.loads(out)["inbox"]["open"]] == ["Q1"] and json.loads(out)["inbox"]["gm_at_desk"] is False
           and "[inbox] Q1 waits at the G.M.'s desk" in out2 and "Q3" not in out2, out + out2)
    expect("with no G.M. at the desk the round says to file the decision at once, then ask the user (rules.md)",
           "file it at once with `" in ib[0]["text"] and "decide ask --by MGR-1 --from-inbox Q1 ...`, then ask the user" in ib[0]["text"], str(ib))
    st_was = (tmp / "state-titles.json").read_text(encoding="utf-8")
    (tmp / "state-titles.json").write_text(json.dumps(dict(json.loads(st_was), decisions=[{"id": "D1", "inbox": "Q1", "status": "open"}])), encoding="utf-8")
    rc, out = run_t("round", "--json", at=112)
    expect("an inbox question a decision already names is not listed again, nor filed again",
           rc == 0 and [n["text"][:2] for n in json.loads(out)["needs"] if n["kind"] == "inbox"] == ["Q2"] and "--from-inbox Q1" not in out
           and [q["id"] for q in json.loads(out)["inbox"]["open"]] == [], out)
    (tmp / "state-titles.json").write_text(st_was, encoding="utf-8")
    (dT / INBOX).unlink()

    # the scratch repository as the main checkout; round warns first, naming both, only when it is off the
    # shift's branch, and switches nothing
    t3 = {**henv, "FOUNDRY_MAIN": str(repo)}
    rc, out = run_t("round", at=113, base={**t3, "FOUNDRY_MAIN_BRANCH": "main"})
    rc2, out2 = run_t("round", "--json", at=113, base={**t3, "FOUNDRY_MAIN_BRANCH": "main"})
    expect("with the main checkout on the shift's branch the round prints no branch warning",
           rc == 0 and out.startswith("Round at") and "WARNING: the main checkout" not in out
           and rc2 == 0 and "branch_warning" not in json.loads(out2), out + out2)
    rc, out = run_t("round", at=114, base={**t3, "FOUNDRY_MAIN_BRANCH": "claude/shift"})
    rc2, out2 = run_t("round", "--json", at=114, base={**t3, "FOUNDRY_MAIN_BRANCH": "claude/shift"})
    j2 = json.loads(out2) if rc2 == 0 else {}
    expect("with the main checkout off the shift's branch the round's first line warns, naming both, and nothing "
           "is switched",
           rc == 0 and out.splitlines()[0].startswith("WARNING: the main checkout") and "is on main, not the shift's "
           "branch claude/shift" in out.splitlines()[0] and list(j2)[:1] == ["branch_warning"]
           and "claude/shift" in j2["branch_warning"] and g("rev-parse", "--abbrev-ref", "HEAD") == "main", out + out2)
    bl = branch_line()
    expect("the brief's branch line tells a temp or bench in the main checkout to make a worktree of its own and "
           "leave the main checkout on the shift's branch, not to cut claude/<job> there",
           "make a worktree of your own for claude/<job>" in bl and "git worktree add -b claude/<job>" in bl
           and f"leave the main checkout on {main_branch()}: never switch its branch" in bl
           and "cut claude/<job> from" not in bl, bl)
    expect("with git.worktrees named the brief's branch line names no ../<job> fallback",
           "../<job>" not in bl and "names no git.worktrees" not in bl, bl)
    os.environ["FOUNDRY_GIT_WORKTREES"] = ""
    try:
        bl0 = branch_line()
    finally:
        os.environ.pop("FOUNDRY_GIT_WORKTREES")
    expect("with no git.worktrees in the profile the brief's branch line says the worktree goes in ../<job>, "
           "beside the main checkout", "git worktree add -b claude/<job> ../<job>" in bl0
           and "names no git.worktrees, so that command puts the worktree in ../<job>, a folder beside the main "
           "checkout" in bl0, bl0)

    # branch_warning on scratch repositories: a detached HEAD, a profile naming no main_branch, an
    # unborn branch, and a folder that is no repository; every git call is read-only, so HEAD is as it was
    f138 = tmp / "f138"
    f138.mkdir()
    g138_keys = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR", "GIT_PREFIX")
    # the GIT_* variables come back in a finally (env_without), so a raising case cannot leak their loss
    with env_without(g138_keys):

        def g138(d, *args):
            return subprocess.run(["git", *args], cwd=d, capture_output=True, text=True, env=genv, timeout=60)
        det = f138 / "detached"
        det.mkdir()
        for args in (["init", "-q", "-b", "shift-x"], ["commit", "-q", "--allow-empty", "-m", "s"],
                     ["switch", "-q", "--detach"]):
            g138(det, *args)
        bwd = branch_warning(det, "shift-x")
        expect("a detached HEAD is said as one, naming the shift's branch, with no 'is on HEAD' or 'lands on HEAD'",
               bool(bwd) and "on a detached HEAD (no branch), not the shift's branch shift-x" in bwd
               and "is on HEAD" not in bwd and "lands on HEAD" not in bwd
               and g138(det, "rev-parse", "--abbrev-ref", "HEAD").stdout.strip() == "HEAD", str(bwd))
        off = f138 / "off"
        off.mkdir()
        for args in (["init", "-q", "-b", "master"], ["commit", "-q", "--allow-empty", "-m", "s"]):
            g138(off, *args)
        mb_was = os.environ.pop("FOUNDRY_MAIN_BRANCH", None)
        os.environ["FOUNDRY_PROFILE"] = str(tmp / "bare.toml")
        try:
            nm = (named_main_branch(), main_branch(), branch_warning(off), branch_warning(off, "shift-x"))
        finally:
            os.environ.pop("FOUNDRY_PROFILE")
            if mb_was is not None:
                os.environ["FOUNDRY_MAIN_BRANCH"] = mb_was
        expect("a profile naming no main_branch: branch_warning is silent on a master checkout (no guess at "
               "'main'), the other tools' main_branch() still falls back to main, and a shift named outright still warns",
               nm[0] == "" and nm[1] == "main" and nm[2] is None and bool(nm[3]) and "is on master" in nm[3], str(nm))
        unb = f138 / "unborn"
        unb.mkdir()
        g138(unb, "init", "-q", "-b", "fresh-b")
        bwu = branch_warning(unb, "shift-x")
        expect("an unborn branch (no commit yet) is named in the warning; on the shift's branch it is silent",
               bool(bwu) and "is on fresh-b, not the shift's branch shift-x" in bwu
               and branch_warning(unb, "fresh-b") is None, str(bwu))
        nor = f138 / "not-a-repo"
        nor.mkdir()
        ceil_was = os.environ.get("GIT_CEILING_DIRECTORIES")
        os.environ["GIT_CEILING_DIRECTORIES"] = str(f138)
        try:
            quiet = (branch_warning(nor, "shift-x"), branch_warning(f138 / "missing", "shift-x"))
        finally:
            if ceil_was is None:
                os.environ.pop("GIT_CEILING_DIRECTORIES")
            else:
                os.environ["GIT_CEILING_DIRECTORIES"] = ceil_was
        expect("a folder that is no repository, or no folder at all, is quiet: None, no traceback",
               quiet == (None, None), str(quiet))
        # an empty or blank FOUNDRY_MAIN_BRANCH counts as unset: the profile's main_branch still warns
        (tmp / "named-mb.toml").write_text('project = "T3"\nmain_branch = "shift-x"\n', encoding="utf-8")
        mb_was = os.environ.pop("FOUNDRY_MAIN_BRANCH", None)
        os.environ["FOUNDRY_PROFILE"] = str(tmp / "named-mb.toml")
        try:
            blank = []
            for v in ("", "   "):
                os.environ["FOUNDRY_MAIN_BRANCH"] = v
                blank.append((named_main_branch(), branch_warning(off)))
        finally:
            os.environ.pop("FOUNDRY_PROFILE")
            os.environ.pop("FOUNDRY_MAIN_BRANCH", None)
            if mb_was is not None:
                os.environ["FOUNDRY_MAIN_BRANCH"] = mb_was
        expect("FOUNDRY_MAIN_BRANCH set but empty (or blank) with a profile naming shift-x: the profile's "
               "branch is used and a master checkout still warns", all(
                   n == "shift-x" and bool(w) and "is on master, not the shift's branch shift-x" in w for n, w in blank),
               str(blank))
        # main_branch() and named_main_branch() read FOUNDRY_MAIN_BRANCH the same way (env_main_branch)
        mb_was = os.environ.pop("FOUNDRY_MAIN_BRANCH", None)
        pairs = []
        try:
            for pf in ("named-mb.toml", "bare.toml"):
                os.environ["FOUNDRY_PROFILE"] = str(tmp / pf)
                for v in (None, "", "   ", "  x  ", "x"):
                    if v is None:
                        os.environ.pop("FOUNDRY_MAIN_BRANCH", None)
                    else:
                        os.environ["FOUNDRY_MAIN_BRANCH"] = v
                    pairs.append((pf, v, named_main_branch(), main_branch()))
        finally:
            os.environ.pop("FOUNDRY_PROFILE", None)
            os.environ.pop("FOUNDRY_MAIN_BRANCH", None)
            if mb_was is not None:
                os.environ["FOUNDRY_MAIN_BRANCH"] = mb_was
        want = {("named-mb.toml", None): "shift-x", ("named-mb.toml", ""): "shift-x",
                ("named-mb.toml", "   "): "shift-x", ("bare.toml", None): "main", ("bare.toml", ""): "main",
                ("bare.toml", "   "): "main"}
        expect("for FOUNDRY_MAIN_BRANCH unset, '', '   ', '  x  ' and 'x', with a profile naming shift-x and "
               "with none, main_branch() agrees with named_main_branch() wherever that names a branch, is never blank, "
               "and a blank variable counts as unset", all(
                   m.strip() == m and m and (not n or m == n) and m == want.get((pf, v), "x")
                   for pf, v, n, m in pairs), str(pairs))

    # env_without puts the variables back even when the case inside it raises
    gp_was, gd_was = os.environ.get("GIT_PREFIX"), os.environ.get("GIT_DIR")
    os.environ["GIT_PREFIX"] = "f143/"
    inside = "unset"
    try:
        with env_without(("GIT_PREFIX", "GIT_DIR")):
            inside = os.environ.get("GIT_PREFIX")
            raise RuntimeError("a raising case")
    except RuntimeError:
        pass
    back, gd_back = os.environ.get("GIT_PREFIX"), os.environ.get("GIT_DIR")
    if gp_was is None:
        os.environ.pop("GIT_PREFIX")
    else:
        os.environ["GIT_PREFIX"] = gp_was
    expect("a case that raises inside env_without still gets the GIT_* variables back, and adds none",
           inside is None and back == "f143/" and gd_back == gd_was,
           f"inside={inside!r} back={back!r} GIT_DIR {gd_was!r} -> {gd_back!r}")

    # ask_refusal itself (board.py's decide ask calls it), so the gate is guarded here too
    ar = ask_refusal
    qs = inbox_fold([
        {"ev": "ask", "id": "Q1", "from": "MGR-1", "question": "open"},
        {"ev": "ask", "id": "Q2", "from": "MGR-1", "question": "escalated"}, {"ev": "escalate", "id": "Q2"},
        {"ev": "ask", "id": "Q3", "from": "MGR-1", "question": "ruled"}, {"ev": "rule", "id": "Q3"},
        {"ev": "ask", "id": "Q4", "from": "MGR-1", "question": "closed"}, {"ev": "close", "id": "Q4"},
        {"ev": "ask", "id": "Q5", "from": "MGR-9", "question": "another manager's"}])
    for by in ("MGR7", "MGR_7", "MGR-7x", "Manager MGR-7", '"MGR-7"', "TMP-143", "EMP-1", "", None,
               "mgr-7", "MGR-07", " MGR-7 ", "MGR-7 night-mgr", "MGR-7\n"):
        why = str(ar(by, "", None, qs, True))
        expect(f"ask_refusal fails closed: --by {by!r} with no inbox question is held to the manager's rule",
               why.startswith("refused") and "goes to the G.M. first" in why, why)
    for by in ("GM-1", "FDR-1", "gm-2 g.m.", " FDR-3 "):
        expect(f"ask_refusal: {by!r} (the G.M. or the founder) asks freely", ar(by, "", None, qs, True) is None)
    for what, args, says in (
            ("a question the inbox does not have", ("MGR-1", "Q9", None, qs, True), "has no Q9"),
            ("a question still open at a manned desk", ("MGR-1", "Q1", None, qs, True), "still open"),
            ("a question the G.M. ruled on", ("MGR-1", "Q3", None, qs, False), "follow the ruling"),
            ("an exception the rules do not name", ("MGR-1", "Q1", "money", qs, True), "hook (a refusal"),
            ("an exception's copy that is closed", ("MGR-1", "Q4", "hook", qs, True), "Q4 is closed"),
            ("an exception's copy the G.M. ruled on", ("MGR-1", "Q3", "usage", qs, True), "Q3 is ruled"),
            ("an exception's copy another manager filed", ("MGR-1", "Q5", "key", qs, True), "filed by MGR-9"),
            ("an exception's copy under a misspelt --by", ("MGR1", "Q1", "key", qs, True), "filed by MGR-1")):
        why = str(ar(*args))
        expect(f"ask_refusal refuses {what}", why.startswith("refused") and says in why, why)
    for what, args in (("an escalated question", ("MGR-1", "Q2", None, qs, True)),
                       ("an open question while no G.M. is at the desk", ("MGR-1", "Q1", None, qs, False)),
                       ("an exception with its own open copy", ("MGR-1", "Q1", "hook", qs, True)),
                       ("an exception with its own escalated copy", ("mgr-1 night", "Q2", "usage", qs, True))):
        expect(f"ask_refusal lets a manager file {what}", ar(*args) is None, ar(*args))
    for by in ("MGR-1", "GM-1", "FDR-1"):
        why = str(ar(by, "Q2", None, qs, True, named={"Q2": "D4"}))
        expect(f"ask_refusal: an inbox question a decision already names is refused, even to {by}",
               why.startswith("refused") and "already filed as D4" in why, why)
    decs = {"decisions": [{"id": "D1", "inbox": ["Q1"], "status": "open"}, {"id": "D2", "inbox": "Q2", "status": "answered"},
                          {"id": "D3", "inbox": "Q3", "status": "open"}, {"id": "D4", "inbox": "Q4", "status": "withdrawn"}, 7]}
    expect("inbox_named skips a non-string inbox field and names an open decision's question; every=True any decision's",
           (inbox_named(decs), inbox_named(decs, every=True)) == ({"Q3": "D3"}, {"Q2": "D2", "Q3": "D3", "Q4": "D4"}))

    # the hand-off brief: Markdown, filled from the office and the state, three sections left to the manager
    run_t("assign", "TMP-01", "--session", "local_fix", at=119)
    n_ev = len(read_events(dT))
    rc, out = run_t("handoff", "--by", fT, at=120)
    expect("handoff refuses a founder's line and writes nothing",
           rc == 3 and "founder" in out and not list((dT / "briefs").glob("handoff-*")) and len(read_events(dT)) == n_ev, out)
    run_t("freeze", "on", "--by", mT, "--why", "counted run of G3", at=121)
    rc, out = run_t("handoff", "--by", mT, at=122)
    ho = Path(out.splitlines()[0].strip()) if rc == 0 and out.strip() else tmp / "none"
    slot_t = rosterT()["MGR-1"]["slot"]
    md = ho.read_text(encoding="utf-8") if ho.is_file() else ""
    expect("handoff writes <office>/briefs/handoff-<slot>-<YYYYMMDD>.md and prints its path first",
           rc == 0 and ho.parent == dT / "briefs" and ho.name == f"handoff-{slot_t}-{local(t0 + 122):%Y%m%d}.md" and md, out)
    expect("the hand-off brief carries the state's now, the shift's blocks with their status, and every badge on the clock",
           "- headline: M1 is being built" in md and "- tree: abc1234" in md and "## Shift t-shift (crew_max 12)" in md
           and "- [done] 10:00 build M1 (checkpoint C1)" in md and "- [pending] grade G1; done when: G1 says PASS" in md
           and "- MGR-1 mgr-t, manager, session, session local_mgr-t: " in md
           and "- TMP-01 fix-1, fixer (builder), temp, session local_fix: the job of fix-1; " in md and "%, finish ~" in md
           and "- hired, not clocked in: EMP-01 aud-1 (auditor (reviewer))" in md and "\nBenches: \n" in md, md)
    expect("the hand-off brief lists open failures with status and owner, open decisions, the freeze, the journal and usage",
           "## Open failures (1)" in md and "- F1 open, owner EMP-01: G1 VOID on the harness" in md and "- F2" not in md
           and f"- reports not filed yet: {rid}" in md and "## Open decisions (1)" in md and "- D1: how many seats" in md
           and "- FREEZE by MGR-1 since " in md and "counted run of G3" in md and "## Journal" in md
           and "## Usage" in md and "- 40% at " in md and "the stop is 80%" in md, md)
    heads = ["## The user's words this slot (quoted, with the time)", "## Promised to the crew",
             "## Background jobs this session started"]
    expect("the hand-off brief ends with three sections for the manager to fill, each with one line saying what goes there",
           all(h in md for h in heads) and md.count("_Fill by hand: ") == 4
           and md.index(heads[0]) < md.index(heads[1]) < md.index(heads[2]), md[-900:])
    rc, out = run_t("handoff", "--by", mT, at=123)
    ho2 = Path(out.splitlines()[0].strip()) if rc == 0 and out.strip() else tmp / "none"
    expect("a second handoff never overwrites: it writes <name>-2.md and leaves the first as it was",
           rc == 0 and ho2.name == ho.stem + "-2.md" and ho2.is_file() and ho.read_text(encoding="utf-8") == md, out)
    rc, out = run_t("handoff", "--by", mT, "--out", str(tmp / "my-handoff.md"), at=124)
    rc2, out2 = run_t("handoff", "--by", mT, "--out", str(tmp / "my-handoff.md"), at=125)
    rc3, out3 = run_t("handoff", "--by", mT, "--out", str(tmp / "no-such-folder" / "h.md"), at=126)
    expect("handoff --out writes the named file, a second call beside it as -2, and a missing folder is refused",
           rc == 0 and (tmp / "my-handoff.md").is_file() and rc2 == 0 and (tmp / "my-handoff-2.md").is_file()
           and rc3 == 3 and "folder does not exist" in out3, out + out2 + out3)
    run_t("freeze", "off", "--by", mT, at=127)

    # a freeze.json with an odd number holds (ON, by unknown, the reason in why) and nothing that prints it crashes
    odd_ok, odd_out = True, ""
    for label, text in (("at in milliseconds", '{"by": "MGR-1", "why": "w", "at": 1790000000000, "max_s": 60}'),
                        ("at 1e999", '{"by": "MGR-1", "why": "w", "at": 1e999, "max_s": 60}'),
                        ("at NaN", '{"by": "MGR-1", "why": "w", "at": NaN}'),
                        ("at below zero", '{"by": "MGR-1", "why": "w", "at": -5}'),
                        ("at true", '{"by": "MGR-1", "why": "w", "at": true}'),
                        ("at a list", '{"by": "MGR-1", "why": "w", "at": [1]}'),
                        ("nested past the reader's depth", '{"at": ' + "[" * 200000 + "]" * 200000 + "}"),
                        ("max_s 1e999", '{"by": "MGR-1", "why": "w", "at": %r, "max_s": 1e999}' % (t0 + 127),),
                        ("max_s below zero", '{"by": "MGR-1", "why": "w", "at": %r, "max_s": -1}' % (t0 + 127),),
                        ("max_s a word", '{"by": "MGR-1", "why": "w", "at": %r, "max_s": "long"}' % (t0 + 127),)):
        (dT / FREEZE_FILE).write_text(text, encoding="utf-8")
        try:
            fz = freeze_facts(dT, t0 + 127.5)
            line = freeze_text(fz, t0 + 127.5)
        except Exception as e:  # the case is that there is none
            fz, line = {}, f"{type(e).__name__}: {e}"
        outs = [run_t("roster", at=127.5), run_t("me", "--badge", fx, at=127.5), run_t("round", at=127.5),
                run_t("freeze", "show", at=127.5), run_t("freeze", "show", "--json", at=127.5),
                run_t("handoff", "--by", mT, "--out", str(tmp / "odd-handoff.md"), at=127.5)]
        good = (fz.get("on") is True and fz.get("by") == "unknown" and "cannot be read" in fz.get("why", "")
                and fz.get("at") is None and line.startswith("by unknown")
                and all(rc_ == 0 and "Traceback" not in o_ for rc_, o_ in outs) and "FREEZE by unknown" in outs[0][1]
                and "frozen by unknown" in outs[1][1] and "FREEZE by unknown" in outs[3][1])
        if not good:
            odd_ok, odd_out = False, odd_out + f"\n{label}: {fz} {line}\n" + "\n".join(o_[-400:] for _, o_ in outs)
    (dT / FREEZE_FILE).unlink()
    expect("a freeze.json whose at or max_s is not a sane time or length reads as ON by unknown, and the roster, me, "
           "round, handoff and freeze show print it without a traceback", odd_ok, odd_out)
    e_, bad_line = trap(freeze_text, {"on": True, "by": "MGR-1", "why": "w", "lane": None, "at": 1.79e12, "max_s": float("inf"),
                                      "stale": False}, t0 + 127.5)[::-1]
    bad_line = e_ or bad_line
    expect("freeze_text() says a time it cannot show instead of raising",
           bad_line.startswith("by MGR-1 since a time that cannot be shown") and "limit cannot be shown" in bad_line, bad_line)
    u_text = [e or t for t, e in map(trap, (lambda: usage_text({"stop": "eighty", "last": None, "at": None}, t0), lambda: usage_text(
        {"stop": None, "last": 40.0, "at": t0 - 60}, t0), lambda: usage_text(usage_facts({"usage": {"stop": "x"}}, t0), t0)))]
    expect("a usage stop that is not a number is said, not formatted",
           len(u_text) == 3 and u_text[0] == "no usage point recorded; the stop is not a number"
           and u_text[1].startswith("40% at ") and u_text[1].endswith("the stop is not a number")
           and u_text[2] == "no usage point recorded; the stop is 80%", str(u_text))
    # freeze --max takes a unit, as rq.py and sweep.py do; --eta alone still reads a bare number as minutes
    rc, out = run_t("freeze", "on", "--by", mT, "--why", "counted run of G3", "--max", "180", at=128)
    rc2, out2 = run_t("freeze", "on", "--by", mT, "--why", "counted run of G3", "--max", "1h30", at=128)
    rc3, out3 = run_t("hire", "--help", at=128)
    rc4, out4 = run_t("progress", "--help", at=128)
    try:
        durs = (parse_dur("45"), parse_dur("1h30"), parse_dur("30m", unit=True), parse_dur("1h30m", unit=True), parse_dur("3h", unit=True))
    except Refused as e:
        durs = str(e)
    expect("freeze on --max refuses a bare number and names the units; hire and progress say --eta still reads one as minutes",
           rc == 3 and "write a unit: 30m, 3h" in out and rc2 == 3 and "cannot read the duration" in out2
           and not (dT / FREEZE_FILE).exists() and "bare number as minutes" in " ".join(out3.split())
           and "bare number as minutes" in " ".join(out4.split()) and durs == (2700, 5400, 1800, 5400, 10800),
           out + out2 + str(durs))
    # a counted sweep's own freeze is not lifted under it without --force
    n_ev = len(read_events(dT))
    sweep_ok, sweep_out = True, ""
    for by_, why_ in (("MGR-1-sweep", "counted sweep"), ("MGR-1-counted-G1", "a run"), ("MGR-1", "Counted sweep of 3 lanes")):
        (dT / FREEZE_FILE).write_text(json.dumps({"by": by_, "why": why_, "lane": None, "at": t0 + 128, "max_s": 3600}),
                                      encoding="utf-8")
        rc, out = run_t("freeze", "off", "--by", mT, at=128.5)
        if not (rc == 3 and "sweep.py" in out and " status" in out and "--force" in out and "may still be running" in out
                and (dT / FREEZE_FILE).exists() and len(read_events(dT)) == n_ev):
            sweep_ok, sweep_out = False, sweep_out + f"\n{by_}/{why_}: {rc} {out}"
    rc, out = run_t("freeze", "off", "--by", mT, "--force", "--note", "the sweep's session died", at=129)
    ev = read_events(dT)[-1]
    expect("freeze off refuses a counted sweep's freeze (by its why or its id) and names sweep.py status; --force lifts it",
           sweep_ok and rc == 0 and not (dT / FREEZE_FILE).exists() and ev["ev"] == "freeze" and ev["on"] is False
           and "freeze lifted by MGR-1" in out, sweep_out + out)
    # an earlier hand-in kept as <id>.<n>.md is not a new hand-in
    live_before = [h["file"] for h in new_handins(dT)[0]]
    (dT / "handins").mkdir(parents=True, exist_ok=True)
    (dT / "handins" / "TMP-01.1.md").write_text("# Hand-in TMP-01 fix-1 (fixer (builder)): READY\n", encoding="utf-8")
    (dT / "handins" / "TMP-77.md").write_text("# Hand-in TMP-77 x (builder): READY\n", encoding="utf-8")
    new_, stamps_ = new_handins(dT)
    rc, out = run_t("round", at=129.5)
    expect("the round lists only the live <id>.md hand-ins, never an archived <id>.<n>.md",
           [h["file"] for h in new_] == sorted(live_before + ["TMP-77.md"]) and "TMP-01.1.md" not in stamps_
           and "TMP-77.md" in out and "TMP-01.1.md" not in out, str(new_) + out)
    (dT / "handins" / "TMP-01.1.md").unlink()
    (dT / "handins" / "TMP-77.md").unlink()
    head_ = (dT / "handins" / "TMP-01.md").read_text(encoding="utf-8").split("\n", 1)[0] if (dT / "handins" / "TMP-01.md").is_file() else ""
    expect("the hand-in file's heading shows the title as the roster does", head_.startswith("# Hand-in TMP-01 fix-1 (fixer (builder)): "), head_)
    rc, out = run_t("brief", "TMP-01", "--by", mT, at=129.6, profile="no-resource.toml")
    rc2, out2 = run_t("brief", "TMP-01", "--by", mT, at=129.6)
    expect("with no shared resource the brief says a counted run shows as FREEZE in `office.py me`",
           rc == 0 and "While a counted run is going (you see it as FREEZE in `" in out and " me`)" in out
           and "the manager says when" not in out and rc2 == 0 and "the roster says COUNTED SWEEP" in out2, out)

    # the manager's timer list: a file the tool writes and checks; it creates no timer
    tf_ = dT / TIMERS_FILE
    rc, out = run_t("timers", "show", at=130)
    rc2, out2 = run_t("timers", "init", "--by", fT, at=131)
    rc3, out3 = run_t("timers", "init", at=132)
    expect("timers show with no file exits 1 and names init; init refuses a founder's line and a missing --by",
           rc == 1 and "timers init" in out and rc2 == 3 and "founder" in out2 and rc3 == 3 and not tf_.exists(), out + out2 + out3)
    rc, out = run_t("timers", "init", "--by", mT, at=133)
    tj_ = json.loads(tf_.read_text(encoding="utf-8")) if tf_.exists() else {"timers": []}
    by_name = {t.get("name"): t for t in tj_["timers"]}
    expect("timers init writes the round and each slot's hand-off (40 min before its end) and start, from the rota and the "
           "manager skill's name",
           rc == 0 and list(by_name) == ["round", "handoff-day", "start-day", "handoff-swing", "start-swing", "handoff-night",
                                         "start-night"]
           and by_name["round"] == {"name": "round", "recurring": True, "every": "2h",
                                    "prompt": "/foundry-manager status, then the round"}
           and by_name["handoff-day"] == {"name": "handoff-day", "recurring": True, "at": "13:20",
                                          "prompt": "/foundry-manager shift-change"}
           and by_name["handoff-night"]["at"] == "05:20" and by_name["handoff-swing"]["at"] == "21:20"
           and by_name["start-swing"] == {"name": "start-swing", "recurring": True, "at": "14:00",
                                          "prompt": "/foundry-manager start"}, out + str(tj_))
    expect("timers init says the tool creates no timer", "the manager creates them in its session: this file is the list" in out, out)
    body = tf_.read_text(encoding="utf-8") if tf_.exists() else ""
    rc, out = run_t("timers", "init", "--by", mT, at=134)
    rc2, out2 = run_t("timers", "show", at=135)
    expect("a second timers init leaves the file as it is; show prints it and finds its shape right (exit 0)",
           rc == 0 and "already there" in out and tf_.read_text(encoding="utf-8") == body and rc2 == 0
           and "7 timers, the shape is right" in out2 and "    handoff-day: at 13:20, recurring: /foundry-manager shift-change" in out2
           and "the manager creates them in its session: this file is the list" in out2, out + out2)
    tj_["timers"] += [{"name": "odd", "recurring": "yes", "prompt": "x"}, {"recurring": True, "at": "25:00", "prompt": ""}, 7,
                      {"name": "late", "recurring": False, "every": "soon", "prompt": "p"}]
    tf_.write_text(json.dumps(tj_), encoding="utf-8")
    rc, out = run_t("timers", "show", at=136)
    expect("timers show exits 1 and names each bad entry and what is wrong with it",
           rc == 1 and "BAD entry 8 (odd): recurring is not true or false, neither every nor at" in out
           and "BAD entry 9 (unnamed): no name, at '25:00' is not a clock time (HH:MM), no prompt" in out
           and "BAD entry 10: not an object" in out and "BAD entry 11 (late): every 'soon' is not a duration" in out
           and "BAD entry 1 " not in out, out)
    tf_.write_text("[1, 2]", encoding="utf-8")
    rc, out = run_t("timers", "show", at=137)
    expect("a timers file of another shape is named as such (exit 1)", rc == 1 and 'not {"timers": [...]}' in out, out)


def part_rotate(s):
    """A quiet office, a lane's files by its table, a hire's size lines, and the rotation of sessions."""
    tmp, put, resource, check_cmd, prof_head, env = s.tmp, s.put, s.resource, s.check_cmd, s.prof_head, s.env
    DEFAULT_SLOTS, t0, runner, expect, trap = s.DEFAULT_SLOTS, s.t0, s.runner, s.expect, s.trap
    badge_of, henv, g, st2 = s.badge_of, s.henv, s.g, s.st2

    (tmp / "state.json").write_text(json.dumps(st2), encoding="utf-8")  # room for nine
    iso = lambda ts: dt.datetime.fromtimestamp(ts, dt.timezone.utc).isoformat()
    # a quiet office with no shared resource: nothing needs the manager; then no state file at all
    dq = tmp / "office-quiet"
    _, q0, q1 = slot_at(DEFAULT_SLOTS, t0 + 86400)

    def run_q(*args, ts, state_name="state-quiet.json"):
        return runner({**env, "FOUNDRY_PATHS_OFFICE": str(dq), "FOUNDRY_PATHS_STATE": str(tmp / state_name),
                       "FOUNDRY_PROFILE": str(tmp / "no-resource.toml")}, t=0)(*args, at=ts)

    quiet = {"shift": {"id": "q-shift", "crew_max": 2}, "usage": {"points": [{"at": iso(q0 + 500), "weekly": 10}]}}
    (tmp / "state-quiet.json").write_text(json.dumps(quiet), encoding="utf-8")
    rc, out = run_q("appoint", "--name", "mgr-q", "--this-slot", ts=q0 + 600)
    mq = badge_of(out) if rc == 0 else ""
    run_q("clock-in", "--badge", mq, ts=q0 + 610)
    rc, out = run_q("round", "--by", mq, ts=q0 + 700)
    expect("in a quiet office with no shared resource the round lists nothing, prints no seat, and says to end the turn",
           rc == 0 and "  needs you: nothing" in out and "crew: nobody hired or on the clock" in out and "seat " not in out
           and "usage: 10% at " in out and out.rstrip().splitlines()[-1] == "first: nothing needs you; end the turn", out)
    quiet["usage"]["points"][0]["weekly"] = 80
    (tmp / "state-quiet-over.json").write_text(json.dumps(quiet), encoding="utf-8")
    rc, out = run_q("round", ts=q0 + 701, state_name="state-quiet-over.json")
    expect("with no stop in the state the round reads limits.usage_stop from the profile",
           rc == 0 and "usage 80% is at or past the stop at 80%" in out, out)
    if (OFFICE.parent / "journal.py").is_file():
        quiet["usage"]["points"] = [{"at": iso(q1 - 2000), "weekly": 10}]
        (tmp / "state-quiet-late.json").write_text(json.dumps(quiet), encoding="utf-8")
        rc, out = run_q("round", "--json", ts=q1 - 1800, state_name="state-quiet-late.json")
        needs_q = (trap(json.loads, out)[0] or {}).get("needs", [])
        expect("inside the last hour of the shift the round says the journal's plan is due and how to make it ready",
               rc == 0 and [n["kind"] for n in needs_q] == ["journal"] and "journal.py" in needs_q[0]["text"]
               and " ready`" in needs_q[0]["text"], out)
    else:
        print("  skip the round's journal case: no journal.py beside office.py")
    rc, out = run_q("round", ts=q0 + 710, state_name="no-such-state.json")
    rc2, out2 = run_q("handoff", "--by", mq, ts=q0 + 711, state_name="no-such-state.json")
    hq = Path(out2.splitlines()[0].strip()) if rc2 == 0 and out2.strip() else tmp / "none"
    mdq = hq.read_text(encoding="utf-8") if hq.is_file() else ""
    rc3, out3 = run_q("timers", "init", "--by", mq, ts=q0 + 712, state_name="no-such-state.json")
    rc4, out4 = run_q("freeze", "on", "--by", mq, "--why", "counted run of G1", ts=q0 + 713, state_name="no-such-state.json")
    rc5, out5 = run_q("roster", ts=q0 + 714, state_name="no-such-state.json")
    expect("with no state file the round, the hand-off and the timers each say what is missing, and nothing crashes",
           rc == 0 and "note: no state file (" in out and "board.py" in out and "first: " in out
           and rc2 == 0 and "**Missing:** no state file (" in mdq and "- not read (no state)" in mdq
           and "## The user's words this slot" in mdq
           and rc3 == 0 and "the profile's: there is no state file" in out3 and (dq / TIMERS_FILE).is_file()
           and "Traceback" not in out + out2 + out3 + out4 + out5, out + out2 + out3)
    expect("with no shared resource and no state file a freeze still holds: the roster prints its FREEZE line",
           rc4 == 0 and rc5 == 0 and "  FREEZE by MGR-1 since " in out5 and freeze_facts(dq, q0 + 715)["on"], out4 + out5)

    # hire --lane fills a grader's files from its lane; a builder on the lane is still refused them, and its
    # edit to a collector or to its lane's row is reported by handin. A scratch repo with a gym of two lanes (GX1, GX6)
    # that share a collector, and a profile whose grader_owned holds gym/collect_*.py.
    dt2, repo_t, wt_tb, wt_tg = tmp / "office-t2", tmp / "repo-t2", tmp / "repo-t2-b", tmp / "repo-t2-g"
    owned_t2 = '["gym/prereg", "gym/lanes", "gym/run.py", "gym/gym_kit.py", "gym/collect_*.py"]'
    put(tmp, "t2.toml", prof_head + resource + f"[measure]\ngrader_owned = {owned_t2}\n")
    (tmp / "state-t2.json").write_text(json.dumps({"shift": {"id": "t2-shift", "crew_max": 4},
                                                   "rota": {"slots": DEFAULT_SLOTS}}), encoding="utf-8")
    tenv = {k: v for k, v in henv.items() if k != "FOUNDRY_MAIN_BRANCH"}
    tenv.update(FOUNDRY_PROFILE=str(tmp / "t2.toml"), FOUNDRY_PATHS_OFFICE=str(dt2), FOUNDRY_ROOT=str(repo_t),
                FOUNDRY_MAIN=str(repo_t), FOUNDRY_PATHS_STATE=str(tmp / "state-t2.json"))

    run_t = runner(tenv)

    run_py = 'LANES = {"GX1": "gx1_a",\n         "GX6": "gx6_b"}\n'
    table = ('version = 1\n\n[lanes.GX1]\npaths = ["gym/lanes/gx1_a.py", "gym/collect_shared.py"]\n\n'
             '[lanes.GX6]\npaths = ["gym/lanes/gx6_b.py", "gym/collect_shared.py", "gym/collect_six.py"]\n')
    repo_t.mkdir()
    g("init", "-q", "-b", "main", cwd=repo_t)
    for p_, t_ in (("gym/run.py", run_py), ("gym/lane-inputs.toml", table), ("gym/collect_shared.py", "C = 1\n"),
                   ("gym/collect_six.py", "C = 6\n"), ("gym/lanes/gx1_a.py", "L = 1\n"), ("gym/prereg/GX1.json", "{}\n"),
                   ("gym/contracts/GX1-artifacts.md", "x\n"), ("src/app/x.py", "X = 1\n")):
        put(repo_t, p_, t_)
    g("add", "-A", cwd=repo_t)
    g("commit", "-q", "-m", "base", cwd=repo_t)
    rc, out = run_t("appoint", "--name", "mgr-t2", "--session", "local_mgr-t2", at=1)
    mt = badge_of(out) if rc == 0 else ""
    run_t("clock-in", "--badge", mt, at=2)
    rc, out = run_t("hire", "--by", mt, "--name", "grd-t2", "--role", "grader", "--kind", "session", "--job", "grade GX7",
                    "--eta", "30m", "--lane", "GX7", at=3)
    gt = badge_of(out) if rc == 0 else ""
    files_line = next((l for l in out.splitlines() if l.startswith("Files you own: ")), "")
    six = ("gym/contracts/GX7-*", "gym/prereg/GX7.json", "gym/lanes/gx7_*.py", "gym/run.py (its GX7 line in LANES only)",
           "gym/lane-inputs.toml (its [lanes.GX7] row only)", "gym/collect_gx7.py", "gym/collect_gx7_*.py")
    expect("a grader's brief for a new lane lists all six kinds of file (contract, prereg, lane file, its LANES line, "
           "its lane-inputs row, its collector)", rc == 0 and all(x in files_line for x in six), out)
    expect("the grader's brief says a collector several lanes share is on no lane's badge, and the manager "
           "adds it when the job needs it", rc == 0 and "a collector several lanes share is on no lane's badge" in out
           and "the manager adds it" in out, out)
    expect("a lane's collectors are its own collect_<lane>.py and collect_<lane>_*.py and those its row alone names; "
           "a shared one is no lane's",
           lane_collectors("GX6", repo_t) == ["gym/collect_gx6.py", "gym/collect_gx6_*.py", "gym/collect_six.py"]
           and lane_collectors("GX1", repo_t) == ["gym/collect_gx1.py", "gym/collect_gx1_*.py"],
           str(lane_collectors("GX6", repo_t)))
    gx1_pats = owned_patterns(", ".join(grader_lane_files("GX1", repo_t)))[0]
    expect("GX1's grader owns collect_gx1.py and collect_gx1_*.py but not GX10's collect_gx10.py or "
           "collect_gx10_x.py, and a GX1 builder is not walled from them",
           owns(gx1_pats, "gym/collect_gx1.py") and owns(gx1_pats, "gym/collect_gx1_x.py")
           and not owns(gx1_pats, "gym/collect_gx10.py") and not owns(gx1_pats, "gym/collect_gx10_x.py")
           and not owns(grader_walls("GX1", repo_t), "gym/collect_gx10.py"), str(gx1_pats))
    rc, out = run_t("hire", "--by", mt, "--name", "bld-t2", "--role", "builder", "--kind", "temp", "--job", "build GX7",
                    "--eta", "30m", "--lane", "GX7", "--files", "src/app/**, gym/lane-inputs.toml, gym/collect_gx7.py",
                    at=4)
    bt = badge_of(out) if rc == 0 else ""
    bfiles = next((l for l in out.splitlines() if l.startswith("Files you own: ")), "")
    expect("a builder hired on the same lane gets none of the grader's lane files",
           rc == 0 and "gym/prereg/GX7.json" not in bfiles and "gym/lanes/gx7_" not in bfiles
           and "(its GX7 line" not in bfiles and "lane GX7: the grader's files" not in out, out)
    run_t("clock-in", "--badge", bt, at=5)
    run_t("clock-in", "--badge", gt, at=6)
    g("worktree", "add", "-q", str(wt_tb), "-b", "claude/t2-b", "main", cwd=repo_t)
    put(wt_tb, "gym/collect_gx7.py", "C = 7\n")
    put(wt_tb, "src/app/y.py", "Y = 1\n")
    g("add", "-A", cwd=wt_tb)
    g("commit", "-q", "-m", "the builder writes the lane's collector", cwd=wt_tb)
    rc, out = run_t("handin", "--badge", bt, "--base", "main", at=10, cwd=wt_tb)
    expect("a builder's edit to a collector is reported by handin (grader_owned's gym/collect_*.py, and the lane's "
           "own wall), even when its badge lists the file", rc == 1 and "NOT READY" in out
           and "changes the measure's files (gym/collect_gx7.py" in out
           and "changes lane GX7's grader files (gym/collect_gx7.py" in out, out)
    g("checkout", "-q", "-b", "claude/t2-b2", "main", cwd=wt_tb)
    put(wt_tb, "gym/lane-inputs.toml", table + '\n[lanes.GX7]\npaths = ["gym/lanes/gx7_c.py"]\n')
    g("add", "-A", cwd=wt_tb)
    g("commit", "-q", "-m", "the builder writes the lane's row", cwd=wt_tb)
    rc, out = run_t("handin", "--badge", bt, "--base", "main", at=12, cwd=wt_tb)
    expect("a builder's edit to its lane's row in the lane-inputs table is a problem, though its badge lists the "
           "file", rc == 1 and "changes lane GX7's [lanes.GX7] row in gym/lane-inputs.toml" in out, out)
    g("worktree", "add", "-q", str(wt_tg), "-b", "claude/t2-g", "main", cwd=repo_t)
    put(wt_tg, "gym/run.py", 'LANES = {"GX1": "gx1_a",\n         "GX6": "gx6_b",\n         "GX7": "gx7_c"}\n')
    put(wt_tg, "gym/lane-inputs.toml", table + '\n[lanes.GX7]\npaths = ["gym/lanes/gx7_c.py", "gym/collect_gx7.py"]\n')
    for p_ in ("gym/lanes/gx7_c.py", "gym/collect_gx7.py", "gym/prereg/GX7.json", "gym/contracts/GX7-grader-notes.md"):
        put(wt_tg, p_, "x\n")
    g("add", "-A", cwd=wt_tg)
    g("commit", "-q", "-m", "the grader adds lane GX7", cwd=wt_tg)
    rc, out = run_t("handin", "--badge", gt, "--base", "main", at=20, cwd=wt_tg)
    expect("a grader's own lane files, LANES line and row (the last LANES line's brace moved) hand in READY with no "
           "warning on another lane's line", rc == 0 and "READY (0 problem" in out and "outside lane GX7" not in out, out)
    put(wt_tg, "gym/run.py", 'LANES = {"GX1": "gx1_other",\n         "GX6": "gx6_b",\n         "GX7": "gx7_c"}\n')
    g("add", "-A", cwd=wt_tg)
    g("commit", "-q", "-m", "the grader changes GX1's line", cwd=wt_tg)
    rc, out = run_t("handin", "--badge", gt, "--base", "main", at=22, cwd=wt_tg)
    expect("a grader's change to another lane's LANES line is a warning that names the line",
           rc == 0 and "outside lane GX7's line in LANES" in out and '"GX1": "gx1_other"' in out, out)
    # a line removed from one lane's table and added in another's never cancels out
    p1, p6 = ('paths = ["gym/lanes/gx1_a.py", "gym/collect_shared.py"]',
              'paths = ["gym/lanes/gx6_b.py", "gym/collect_shared.py", "gym/collect_six.py"]')
    swapped = table.replace(p1, "@1").replace(p6, p1).replace("@1", p6)
    moved = table.replace(p1 + "\n", "") + "\n[lanes.GX7]\n" + p1 + "\n"
    for i, (case, text_) in enumerate((("swap", swapped), ("move", moved))):
        g("checkout", "-q", "-b", f"claude/t2-g-{case}", "main", cwd=wt_tg)
        put(wt_tg, "gym/lane-inputs.toml", text_)
        g("add", "-A", cwd=wt_tg)
        g("commit", "-q", "-m", f"the grader's {case} of a row line", cwd=wt_tg)
        rc, out = run_t("handin", "--badge", gt, "--base", "main", at=30 + i, cwd=wt_tg)
        expect(f"a grader's {case} of a `paths = [...]` line "
               + ("between GX1's and GX6's tables" if case == "swap" else "from GX1's table into its own")
               + " is a warning on another lane's row", case in ("swap", "move") and text_ != table
               and "outside lane GX7's [lanes.GX7] row" in out and "gx1_a.py" in out, out)

    # what a hire prints, handin --text, rotation (rotate, retire, round's line, assign after a retire): a
    # scratch repo with a gm.toml of two areas and a gym of three lanes, its own office and state
    dr, repo_r = tmp / "office-rot", tmp / "repo-rot"
    put(tmp, "rot.toml", prof_head + resource + f"[measure]\nhandin_check = '{check_cmd}'\nhandin_check_paths = [\"src/core/**\"]\n")
    blocks_r = [{"title": "R1 done", "time": "1h", "status": "done"},
                {"title": "R2 next", "time": "2h; builder, then a reviewer in an own session and a grader in its own session"}]
    (tmp / "state-rot.json").write_text(json.dumps({"shift": {"id": "rot-shift", "crew_max": 12, "blocks": blocks_r},
                                                    "rota": {"slots": DEFAULT_SLOTS}}), encoding="utf-8")
    renv = {k: v for k, v in henv.items() if k != "FOUNDRY_MAIN_BRANCH"}
    renv.update(FOUNDRY_PROFILE=str(tmp / "rot.toml"), FOUNDRY_PATHS_OFFICE=str(dr), FOUNDRY_ROOT=str(repo_r),
                FOUNDRY_MAIN=str(repo_r), FOUNDRY_PATHS_STATE=str(tmp / "state-rot.json"))

    run_r = runner(renv)

    def id_of(line):
        m = re.search(r"\bID:(\S+)", line or "")
        return m.group(1) if m else ""

    gm_tight = '[size.src]\nglobs = ["src/**/*.py"]\nexpect = 50\nmax = 60\n\n[size.gym]\nglobs = ["gym/**/*.py"]\nexpect = 60\nmax = 70\n'
    repo_r.mkdir()
    g("init", "-q", "-b", "main", cwd=repo_r)
    for p_, t_ in ((".foundry/gm.toml", gm_tight), ("src/app.py", "A = 1\nB = 2\n"), ("docs/notes.md", "x\n"),
                   ("gym/lanes/g1_a.py", "x = 1\n" * 10), ("gym/lanes/g2_b.py", "x = 1\n" * 20),
                   ("gym/lanes/g3_c.py", "x = 1\n" * 30)):
        put(repo_r, p_, t_)
    g("add", "-A", cwd=repo_r)
    g("commit", "-q", "-m", "base", cwd=repo_r)
    head_r = g("rev-parse", "--short=8", "HEAD", cwd=repo_r)
    rc, out = run_r("appoint", "--name", "mgr-rot", "--session", "local_r-mgr", at=1)
    mr = badge_of(out) if rc == 0 else ""
    run_r("clock-in", "--badge", mr, at=2)
    rc, out = run_r("round", at=3)
    expect("round prints one line when the pool is short: the next block's two session hires against no idle session",
           rc == 0 and "[rotate]" in out and "needs about 2 session hire(s)" in out and "please open 2 new session(s)" in out, out)
    rc, out = run_r("hire", "--by", mr, "--name", "b-size", "--role", "builder", "--kind", "session", "--job", "x",
                    "--eta", "30m", "--files", "src/**", at=5)
    import gm as gm_mod
    src_n = next((r_["lines"] for r_ in gm_mod.size(gm_mod.Desk(repo_r)) if r_["area"] == "src"), -1)
    lines_ = out.splitlines()
    bi = next((i for i, l in enumerate(lines_) if l.startswith("badge: ")), 0)
    expect("a hire that can add code prints gm.py size's own figures and the room under each most, as of the "
           "commit of the tree it is made from, and says builders at once share the room",
           rc == 0 and f"size room as of commit {head_r} in {repo_r.as_posix()}" in out and src_n == 2
           and f"src: {src_n:,} lines of most 60 (58 left)  <- your files" in out and "gym: 60 lines of most 70 (10 left)" in out
           and "builders working at once share this room" in out, out)
    expect("a session hire prints `assign first` on the line just above the badge line",
           rc == 0 and bi > 0 and lines_[bi - 1].strip().startswith("assign first: record the session")
           and "gets its next job only after it clocks out" in lines_[bi - 1], out)
    rc, out = run_r("hire", "--by", mr, "--name", "s-docs", "--role", "scout", "--kind", "temp", "--job", "x",
                    "--eta", "30m", "--files", "docs/notes.md", at=6)
    expect("a hire that owns only documents prints no size line, and a temp no `assign first`",
           rc == 0 and "size room" not in out and "assign first" not in out, out)
    # lanes of 10, 20 and 30 lines (median 20); the gym has 10 lines of room
    rc, out = run_r("hire", "--by", mr, "--name", "g-new", "--role", "grader", "--kind", "session", "--job", "x",
                    "--eta", "30m", "--lane", "GX9", at=7)
    expect("a grader on a new lane is refused, with both numbers, when the gym's room is under the lanes' median",
           rc == 3 and "lane GX9 is new" in out and "take the limit to the user before this hire" in out
           and "--size-ok" in out and "badge: " not in out, out)
    rc, out = run_r("hire", "--by", mr, "--name", "g-new", "--role", "grader", "--kind", "session", "--job", "x",
                    "--eta", "30m", "--lane", "GX9", "--size-ok", "yes, go over", at=7)
    expect("and is hired on the user's words", rc == 0 and "! gym room: lane GX9 is new" in out and "room is 10 lines under its most of 70"
           in out and "median size of 20 lines" in out and "yes, go over" in out
           and "badge: " in out, out)
    rc, out = run_r("hire", "--by", mr, "--name", "g-old", "--role", "grader", "--kind", "session", "--job", "x",
                    "--eta", "30m", "--lane", "G1", at=8)
    expect("a grader on a lane that has its file already is not warned", rc == 0 and "gym room" not in out, out)
    put(repo_r, ".foundry/gm.toml", gm_tight.replace("max = 70", "max = 200"))
    rc, out = run_r("hire", "--by", mr, "--name", "g-roomy", "--role", "grader", "--kind", "session", "--job", "x",
                    "--eta", "30m", "--lane", "GX8", at=9)
    put(repo_r, ".foundry/gm.toml", gm_tight)
    expect("a new lane with room to spare under the gym's most is not warned",
           rc == 0 and "gym room" not in out and "gym: 60 lines of most 200 (140 left)" in out, out)
    # four builders, each in a session and a worktree of its own, each hands in with --text and clocks out
    rb = {}
    for i, k in enumerate("abcd"):
        rc, out = run_r("hire", "--by", mr, "--name", f"r-{k}", "--role", "builder", "--kind", "session", "--job", k,
                        "--eta", "30m", "--files", "src/**", at=20 + i)
        rb[k] = badge_of(out) if rc == 0 else ""
        run_r("assign", id_of(rb[k]), "--session", f"local_r-{k}", at=25 + i)
        run_r("clock-in", "--badge", rb[k], at=30 + i)
        g("worktree", "add", "-q", str(tmp / f"repo-rot-{k}"), "-b", f"claude/r-{k}", "main", cwd=repo_r)
    wa = tmp / "repo-rot-a"
    # the refusals, then a --text hand-in held to each wall
    rc, out = run_r("handin", "--badge", rb["a"], "--text", "", at=40, cwd=wa)
    rc2, out2 = run_r("handin", "--badge", rb["a"], "--text", "x", "--file", "nofile.md", at=41, cwd=wa)
    expect("handin refuses an empty --text and --text with --file, each in a plain line",
           rc == 3 and "--text is empty" in out and rc2 == 3 and "--file or as --text, not both" in out2, out + out2)
    for j, (p_, word) in enumerate((("gym/lanes/g1_a.py", "changes the measure's files (gym/lanes/g1_a.py"),
                                    ("gym/series/r.json", "changes a run's records (gym/series/r.json"),
                                    ("docs/other.md", "outside the files your badge owns"),
                                    ("src/core/x.py", "exited 7"))):
        g("checkout", "-q", "-b", f"claude/r-a-wall{j}", "main", cwd=wa)
        put(wa, p_, "y = 2\n")
        g("add", "-A", cwd=wa)
        g("commit", "-q", "-m", f"wall {j}", cwd=wa)
        (tmp / "check.rc").write_text("7" if p_.startswith("src/core") else "0", encoding="utf-8")
        rc, out = run_r("handin", "--badge", rb["a"], "--text", f"report {j}", at=42 + j, cwd=wa)
        expect(f"a --text hand-in is held to the same wall as a --file one ({word.split(' (')[0]})",
               rc == 1 and "NOT READY" in out and word in out, out)
    (tmp / "check.rc").write_text("0", encoding="utf-8")
    g("checkout", "-q", "claude/r-a", cwd=wa)
    for k in "abcd":
        wk = tmp / f"repo-rot-{k}"
        put(wk, f"src/{k}.py", f"{k.upper()} = 1\n")
        g("add", "-A", cwd=wk)
        g("commit", "-q", "-m", f"builder {k}", cwd=wk)
        rc, out = run_r("handin", "--badge", rb[k], "--text", "line one\r\nline two\r\n" if k == "a" else f"report {k}",
                        at=50 + "abcd".index(k), cwd=wk)
        if k == "a":
            raw = (dr / "handins" / f"{id_of(rb['a'])}.md").read_bytes()
            expect("a --text hand-in is READY, written by the tool under the hand-ins folder, stored with LF line ends "
                   "and read back as given", rc == 0 and "READY (0 problem" in out and b"\r" not in raw
                   and raw.split(b"## The employee's report\n\n", 1)[-1] == b"line one\nline two\n", out + repr(raw[-80:]))
        run_r("clock-out", "--badge", rb[k], "--result", "done", at=60 + "abcd".index(k))
    for k in "abd":
        g("merge", "-q", "--no-ff", "-m", f"merge {k}", f"claude/r-{k}", cwd=repo_r)

    def rot(at):
        rc_, out_ = run_r("rotate", "--by", mr, "--json", at=at)
        try:
            return {r_["id"]: r_ for r_ in json.loads(out_)["rows"]}, out_
        except ValueError:
            return {}, out_

    ia, ib, ic, i_d = (id_of(rb[k]) for k in "abcd")
    put(tmp / "repo-rot-b", "scratch.txt", "left behind\n")
    rows, out = rot(70)
    expect("the manager's own badge reads NEVER; a clocked-out, handed-in, clean and merged badge reads SPENT (the "
           "control of every HOLD case below)", rows.get(id_of(mr), {}).get("word") == "NEVER"
           and rows.get(ia, {}).get("word") == "SPENT", out)
    expect("a clocked-out badge with a dirty worktree reads HOLD and counts the changed files",
           rows.get(ib, {}).get("word") == "HOLD" and any("worktree dirty (1 changed file" in w for w in rows[ib]["why"]), out)
    expect("a badge whose branch is neither merged nor named in the newest hand-off reads HOLD",
           rows.get(ic, {}).get("word") == "HOLD" and any("neither merged into main nor named" in w for w in rows[ic]["why"]), out)
    rc, out = run_r("retire", ib, "--by", mr, "--archived", "--words", "Yes, once checked", at=71)
    expect("retire on a HOLD badge is refused and says why", rc == 3 and "reads HOLD" in out and "worktree dirty" in out, out)
    rc, out = run_r("round", at=72)
    expect("round prints one line when a SPENT session exists", rc == 0 and "[rotate]" in out
           and f"SPENT session(s) can be retired ({ia}" in out, out)
    expect("a pool of only HOLD and SPENT sessions reads short, and the sentence says they are not counted",
           "2 HOLD and 2 SPENT session(s) are not counted as idle" in out and "please open 2 new session(s)" in out, out)
    (tmp / "repo-rot-b" / "scratch.txt").unlink()
    (dr / "briefs").mkdir(parents=True, exist_ok=True)
    (dr / "briefs" / "handoff-night-x.md").write_text("claude/r-c is carried by the next shift\n", encoding="utf-8")
    rows, out = rot(73)
    expect("T3 controls: the same badges read SPENT once the worktree is clean and the branch is named in the newest "
           "hand-off", rows.get(ib, {}).get("word") == "SPENT" and rows.get(ic, {}).get("word") == "SPENT", out)
    run_r("freeze", "on", "--by", mr, "--why", "counted G1", "--max", "1h", at=74)
    (dr / "rq.queue.json").write_text(json.dumps([{"id": f"{i_d}-counted-G1", "job": "counted G1", "prio": 0,
                                                   "at": t0 + 74, "beat": t0 + 74, "all": True}]), encoding="utf-8")
    rows, out = rot(75)
    expect("the session that owns a queued counted run reads HOLD while a freeze is on",
           rows.get(i_d, {}).get("word") == "HOLD" and any("a freeze is on" in w for w in rows[i_d]["why"])
           and any(f"a counted run of its own is queued or running ({i_d}-counted-G1)" in w for w in rows[i_d]["why"]), out)
    (dr / "rq.queue.json").unlink()
    run_r("freeze", "off", "--by", mr, at=76)
    rows, out = rot(77)
    expect("the same session reads SPENT once the run has left the queue and the freeze is off",
           rows.get(i_d, {}).get("word") == "SPENT", out)
    rc, out = run_r("rotate", "--by", mr, at=78)
    expect("rotate's text lists each session, the idle ones, the next block's session hires and its sentence, and "
           "ends with what it cannot know", rc == 0 and f"SPENT {ia} r-a (builder), session local_r-a" in out
           and "idle benches in the roster (cleared, no badge): 0" in out and "please open 2 new session(s)" in out
           and out.rstrip().splitlines()[-1].startswith("It cannot know whether"), out)
    rc, out = run_r("retire", ia, "--by", mr, "--archived", at=79)
    rc2, out2 = run_r("retire", ia, "--by", mr, "--archived", "--words", "Yes, once checked", at=80)
    rows, _ = rot(81)
    expect("retire needs --words; with them it records a SPENT badge's session, and rotate lists it no more",
           rc == 3 and "--words is required" in out and rc2 == 0 and "local_r-a" in out2 and ia not in rows
           and any(e["ev"] == "retire" and e.get("for") == ia and e.get("words") == "Yes, once checked"
                   and e.get("branch") == "claude/r-a" and e.get("tip") for e in read_events(dr)), out + out2)
    rc, out = run_r("hire", "--by", mr, "--name", "r-e", "--role", "builder", "--kind", "session", "--job", "e",
                    "--eta", "30m", at=82)
    rc2, out2 = run_r("assign", id_of(badge_of(out)) if rc == 0 else "EMP-99", "--session", "local_r-a", at=83)
    rc3, out3 = run_r("assign", id_of(badge_of(out)) if rc == 0 else "EMP-99", "--session", "local_r-fresh", at=84)
    expect("after a retire, assign refuses that session for a new badge in plain words; a fresh session is taken",
           rc2 == 3 and "was archived" in out2 and "takes no new badge" in out2 and rc3 == 0, out2 + out3)

    # each HOLD or short pool with its control
    wd, f_d, clock_f = tmp / "repo-rot-d", dr / "handins" / f"{i_d}.md", dr / "timeclock.jsonl"
    put(tmp, "moved.py", "import pathlib, runpy\nP, real = pathlib.Path, pathlib.Path.read_text\n"  # is_file, then moved
        "P.read_text = lambda p, *a, **k: real(p / 'moved' if p.parent.name == 'handins' else p, *a, **k)\n"
        f"runpy.run_path({str(OFFICE)!r}, run_name='__main__')\n")
    put(wd, "scratch.txt", "left behind\n")
    retire, none_ = ("retire", i_d, "--by", mr, "--archived", "--words", "Yes, once checked"), ["its hand-in has no report"]
    for at, text_, old_, want in (  # old_: the event as one from before the `report` key, so the file says
            (90, (), False, ["its newest hand-in check is NOT READY"]), (93, (), False, none_), (94, (), True, none_),
            (95, ("--text", "report d"), False, []), (96, (), True, [])):
        if at == 93:
            f_d.unlink()
        rc, out = run_r("handin", "--badge", rb["d"], *text_, at=at, cwd=wd)
        (wd / "scratch.txt").unlink(missing_ok=True)
        if old_:
            clock_f.write_text(re.sub(', "report": (true|false)', "", clock_f.read_text(encoding="utf-8")), encoding="utf-8")
        rows, out2 = rot(at)
        rc3, out3 = run_r(*retire, at=at) if want else (3, "reads HOLD")
        expect(f"a badge reads {'HOLD and retire refuses it: ' + want[0] if want else 'SPENT, READY with a report'}"
               + (" (an event with no `report` key)" if old_ else ""), rc == (at == 90) and rc3 == 3 and "reads HOLD" in out3
               and rows.get(i_d, {}).get("why") == want and old_ == ('"report"' not in clock_f.read_text(encoding="utf-8")),
               out + out2 + out3)
    (rc, out), (rc2, out2) = (run_r(*x, at=97, tool_=str(tmp / "moved.py")) for x in (("rotate", "--by", mr), retire))
    expect("a hand-in file moved or unreadable at that moment reads HOLD in rotate and in retire, with no traceback",
           rc == 0 and rc2 == 3 and all("its hand-in file is missing or cannot be read" in o for o in (out, out2)), out + out2)

    def flag(m, s_="local_x", day="%Y-%m-%d "):  # the line of /foundry-bench, step 6, cleared at minute m
        return (f"BENCH-READY Bench 3 session {s_} cleared at {local(t0 + 60 * m):{day}%H:%M}; context Messages 14021; "
                'titled "(waits for a badge)".')

    for s_ in ("local_r-a", "local_r-fresh", "local_r-b", "local_new"):  # retired, on a badge, cleared, fresh
        run_r("progress", "--badge", mr, "--pct", "5", "--note", flag(2, s_), at=130)
    (rc, out), (rc2, out2) = run_r("rotate", "--by", mr, at=131), run_r("round", at=131)
    expect("control: a bench flagged BENCH-READY in the manager's note counts as idle; a retired session and one "
           "with a live badge do not; round is quiet on a pool that is long enough", "(cleared, no badge): 2: local_r-b, "
           "local_new (" in out and "no new session is needed for it" in out and rc2 == 0 and "please open" not in out2, out + out2)
    expect("the next block's session hires are printed as an estimate, in the list and in the sentence",
           "session hires, an estimate: 2 (" in out and "needs about 2 session hire(s) (an estimate" in out, out)
    punch = {"on": {"ev": "assign", "new": "local_x"}, "off": {"ev": "out", "id": "EMP-1"},
             "moved": {"ev": "assign", "old": "local_x", "new": "local_y"}}
    people = [{"id": "MGR-1", "role": "MANAGER", "status": "UP"},
              {"id": "EMP-1", "role": "BUILDER", "status": "OUT", "session": "local_x"}]
    f5, bare, used = flag(5), flag(5, day=""), ((10, "on"), (20, "off"))
    for name, want, runs in (  # a run: (minute, a punch or a note, who noted it if not the manager)
            ("A: a line noted or quoted after the badge was given, or whose clearing is not proved later than the clock-out, "
             "leaves a used session out", [], [((10, "on"), (15, f5), (20, "off")), (*used, (25, "its line was: " + f5)),
                                               *((*used, (25, flag(m, day=x))) for m, x in ((20, "%Y-%m-%d "), (40, "%Y-%m-%d "), (40, ""))),
                                               ((6, bare), *used, (1465, bare))]),
            ("A control: a session cleared after its last badge, or never badged, counts", ["local_x"],
             [(*used, (25, flag(22))), (*used, (25, flag(22, day=""))), ((6, f5),)]),
            ("B: a sentence that only mentions BENCH-READY flags no bench", [], [((6, x),) for x in (
                "waiting for BENCH-READY from session local_x", "Bench 3 sent no BENCH-READY, its session is not cleared",
                "BENCH-READY Bench 3 session local_x is late", "no BENCH-READY yet from session local_x cleared at 02:05; context")]),
            ("C: a badge given or moved off unflags a bench, and only a manager's note flags one", [],
             [((6, f5), *used), ((6, f5), (10, "moved")), ((6, f5, "EMP-1"),)])):
        got = [ready_benches([{"at": t0 + 60 * m, "id": (*who, "MGR-1")[0], "ev": "progress", "note": x, **punch.get(x, {})}
                              for m, x, *who in r], people) for r in runs]
        expect(f"rotation: {name}", got == [want] * len(runs), str(got))
    blocks_r[1]["time"] = "2h; the same designer, or a builder beside one, under a signed badge; no session"
    (tmp / "state-rot.json").write_text(json.dumps({"shift": {"id": "rot-shift", "crew_max": 12, "blocks": blocks_r}}),
                                        encoding="utf-8")
    rc, out = run_r("rotate", "--by", mr, at=103)
    expect("a time text that names no session hire is not read as a fact that none is needed",
           "names no session hire (an estimate" in out and "no new session is needed" not in out, out)


def part_limits(s):
    """Late amendments, a silent temp, the check's marker, line limits, merged commits and build folders."""
    tmp, genv, put, proj, env, state, STALE_S = s.tmp, s.genv, s.put, s.proj, s.env, s.state, s.STALE_S
    t0, runner, office_at, expect, trap, badge_of = s.t0, s.runner, s.office_at, s.expect, s.trap, s.badge_of
    st2 = s.st2

    (tmp / "state.json").write_text(json.dumps(st2), encoding="utf-8")  # room for nine
    (tmp / "state-crew5.json").write_text(json.dumps({**state, "shift": {"id": "test-shift", "crew_max": 5}}), encoding="utf-8")
    # amend warns on a badge that has handed in, and refuses one clocked out as done, saying to hire anew
    dk = tmp / "office-j230"
    run_k = office_at(dk, t0)
    rc, out = run_k("appoint", "--name", "mgr-k", at=100)
    mk = badge_of(out)
    run_k("clock-in", "--badge", mk, at=110)
    rc, out = run_k("hire", "--by", mk, "--name", "fix", "--role", "builder", "--kind", "temp", "--eta", "30m",
                    "--job", "fix", "--files", "docs/x.md", at=120)
    tk = badge_of(out) if rc == 0 else ""
    run_k("clock-in", "--badge", tk, at=130)
    append_event(dk, {"at": t0 + 140, "id": "TMP-01", "ev": "handin", "ok": True})
    rc, out = run_k("amend", "TMP-01", "--by", mk, "--job", "fix more", at=150)
    expect("amend of a badge that has handed in warns that a done clock-out closes it",
           rc == 0 and "! TMP-01 handed in at" in out and "needs a new hire" in out, out)
    run_k("clock-out", "--badge", tk, "--result", "done", at=160)
    rc, out = run_k("amend", "TMP-01", "--by", mk, "--job", "fix even more", at=170)
    expect("amend of a badge clocked out as done is refused and says to hire anew",
           rc != 0 and "clocked out as done" in out and "office.py hire" in out, out)

    # end-shift carries a silent (STALE) temp to the next manager; a temp marked lost may still clock itself out
    dl = tmp / "office-j233"
    run_l = office_at(dl, t0)
    rc, out = run_l("appoint", "--name", "mgr-l", at=100)
    ml = badge_of(out)
    run_l("clock-in", "--badge", ml, at=110)
    rc, out = run_l("hire", "--by", ml, "--name", "slow", "--role", "builder", "--kind", "temp", "--eta", "30m",
                    "--job", "long check", "--files", "docs/x.md", at=120)
    tl = badge_of(out) if rc == 0 else ""
    run_l("clock-in", "--badge", tl, at=130)
    late = 130 + STALE_S + 60
    run_l("progress", "--badge", ml, "--pct", "50", "--eta", "1h", at=late - 30)
    rc, out = run_l("end-shift", "--by", ml, at=late)
    sl = next((b for b in crew(dl, t0 + late + 1)["badges"] if b["id"] == "TMP-01"), {})
    expect("end-shift keeps a silent temp on the clock and names it among those carried over",
           rc == 0 and sl.get("on") and sl.get("status") == "STALE" and "TMP-01 slow 0% STALE, host" in out, out)
    run_l("end-shift", "--by", ml, "--lose-temps", at=late + 10)
    rc, out = run_l("clock-out", "--badge", tl, "--result", "done", "--note", "alive", at=late + 20)
    sl = next((b for b in crew(dl, t0 + late + 21)["badges"] if b["id"] == "TMP-01"), {})
    expect("a temp marked lost clocks itself out and its result is recorded, with when it was lost",
           rc == 0 and sl.get("result") == "done" and sl.get("note", "").startswith("after lost at"), out)
    rc, out = run_l("clock-out", "--badge", tl, "--result", "done", at=late + 30)
    expect("only once: the same badge clocked out after lost is not on the clock", rc != 0, out)

    # the roster warns while the check's marker is in the main checkout, and is quiet once it is gone, and with no
    # commands.check_running in the profile
    mark = "out/check/RUNNING"
    run_m = runner({**env, "FOUNDRY_PATHS_OFFICE": str(dl), "FOUNDRY_COMMANDS_CHECK_RUNNING": mark})
    put(proj, mark, "pages\n")
    rc, out = run_m("roster", at=late + 40)
    quiet_rc, quiet_out = run_l("roster", at=late + 45)
    (proj / mark).unlink()
    rc2, out2 = run_m("roster", at=late + 50)
    expect("the roster says CHECK RUNNING with the marker's first line while out/check/RUNNING is there",
           rc == 0 and "CHECK RUNNING: the project's check is running in the main checkout" in out and ": pages)" in out
           and quiet_rc == 0 and "CHECK RUNNING" not in quiet_out
           and rc2 == 0 and "CHECK RUNNING" not in out2, out + out2)

    # hire --limit is a field the brief prints and handin counts, by gm.py's own areas, net of deletions
    rl, wl = tmp / "repo-j232", tmp / "repo-j232-wt"
    rl.mkdir()
    put(rl, ".foundry/gm.toml", '[size.src]\nglobs = ["src/**/*.py"]\nexpect = 20\nmax = 99\n')
    put(rl, "src/a.py", "".join(f"A{i} = {i}\n" for i in range(4)))
    for args in (("init", "-q", "-b", "main"), ("add", "-A"), ("commit", "-q", "-m", "base"),
                 ("worktree", "add", "-q", str(wl), "-b", "claude/j232", "main")):
        subprocess.run(["git", *args], cwd=rl, capture_output=True, env=genv, timeout=60)
    put(wl, "src/a.py", "".join(f"B{i} = {i}\n" for i in range(28)))  # 28 added, 4 taken out: +24 net
    put(wl, "docs/n.md", "".join(f"{i}\n" for i in range(50)))       # in no area: not counted
    for args in (("add", "-A"), ("commit", "-q", "-m", "work")):
        subprocess.run(["git", *args], cwd=wl, capture_output=True, env=genv, timeout=60)
    rc, out = run_k("hire", "--by", mk, "--name", "lim", "--role", "builder", "--kind", "session", "--eta", "30m",
                    "--job", "x", "--files", "src/**, docs/**", "--limit", "src", at=200)
    expect("hire refuses a --limit that is not area=lines", rc != 0 and "write area=lines" in out, out)
    got = {}
    for n, lim in ((3, "src=3"), (4, "src=4,nope=9")):
        rc, out = run_k("hire", "--by", mk, "--name", f"lim{n}", "--role", "builder", "--kind", "session", "--eta",
                        "30m", "--job", "x", "--files", "src/**, docs/**", "--limit", lim, at=200 + n)
        got[n] = out
        got[-n] = runner({**env, "FOUNDRY_PATHS_OFFICE": str(dk)})(
            "handin", "--badge", badge_of(out) if rc == 0 else "x", "--text", "r", at=210 + n, cwd=wl)[1]
    expect("the brief prints the limit as a field", "Line limit (net lines added past your base, by gm.py size "
           "area): src 3." in got[3] and "more than 20 over is a PROBLEM" in got[3], got[3])
    expect("handin counts +24 net src lines, over a limit of 3 by more than 20: a PROBLEM that says to stop",
           "PROBLEM  src: +24 net lines past main, over the brief's limit of 3" in got[-3] and "stop" in got[-3], got[-3])
    expect("within 20 of the limit (+24 of 4) is no PROBLEM, and an area gm.py does not hold is one",
           "PROBLEM  src:" not in got[-4] and "names the area nope" in got[-4], got[-4])

    run_wl = runner({**env, "FOUNDRY_PATHS_OFFICE": str(dk)})
    lim3 = badge_of(got[3])
    rc, out = run_k("amend", parse_line(lim3)[0]["ID"], "--by", mk, "--limit", "src=30", at=215)
    rc2, out2 = run_wl("handin", "--badge", lim3, "--text", "r", at=216, cwd=wl)
    ev = [e for e in read_events(dk) if e["ev"] == "amend"][-1]
    expect("amend --limit is recorded with the amendment, printed in the brief and read by handin",
           rc == 0 and "area): src 30." in out and (ev["was"], ev["now"]) == ({"limit": {"src": 3}}, {"limit": {"src": 30}})
           and "PROBLEM  src:" not in out2 and "src +24 of 30" in
           (dk / "handins" / f"{parse_line(lim3)[0]['ID']}.md").read_text(encoding="utf-8"), out + out2)

    # a temp's brief says where a private finding goes (its own worktree), a session's does not need it
    for bid in ("EMP-01", "EMP-02"):  # room under crew_max
        run_k("clock-out", "--by", mk, "--id", bid, "--result", "lost", at=290)
    rc, out = run_k("hire", "--by", mk, "--name", "peek", "--role", "scout", "--kind", "temp", "--eta", "30m",
                    "--job", "look", at=300)
    expect("a temp's brief puts a private finding in its own worktree's office folder, named first in its reply",
           "A private finding (one that must not be committed) goes in your own worktree's " in out
           and "/private/; name its path first in your final message" in out
           and "A private finding" not in got[3], out)
    expect("a temp's brief says its hand-back ends its run, so it comes after handin, clock-out and its last "
           "background command; a session's brief does not", "Your hand-back ends your run, so send it only after handin "
           "and clock-out have printed OK" in out and "no background command of yours is alive" in out
           and "hand-back ends your run" not in got[3], out)

    # a fix branch merges a builder's branch and main's newer commits, then adds one commit of its own
    def gl(*args, cwd=wl):
        r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, env=genv, timeout=60)
        assert r.returncode == 0, (args, r.stdout, r.stderr)
        return r.stdout.strip()

    put(rl, "docs/flow/road.graph.json", "{}\n")
    put(rl, "map.md", "newer\n")
    gl("add", "-A", cwd=rl)
    gl("commit", "-q", "-m", "main moves its road graph", cwd=rl)
    gl("switch", "-q", "-c", "claude/fix")
    gl("merge", "-q", "--no-edit", "main")

    def fixes(n, path, text, base):
        put(wl, path, text)
        gl("add", "-A")
        gl("commit", "-q", "-m", f"fix {n}")
        return run_wl("handin", "--badge", fixer, "--base", base, "--commits", gl("rev-parse", "HEAD"), "--text", "r",
                      at=320 + n, cwd=wl)

    crew5 = {"FOUNDRY_PATHS_STATE": str(tmp / "state-crew5.json")}
    fixer = badge_of(run_k("hire", "--by", mk, "--name", "mfix", "--role", "builder", "--kind", "session", "--eta", "30m",
                           "--job", "x", "--files", "src/fix.py", "--limit", "src=1", at=320, **crew5)[1])
    (rc, out), (rc2, out2) = (fixes(n, "src/fix.py", f"F = {n}\n", b) for n, b in ((1, "main"), (2, "claude/j232")))
    expect("handin --commits judges files and line limit by the badge's own commit, and names the merged ones; its "
           "own earlier commit, left out, is a PROBLEM", rc == 0 and "'work' (on claude/j232)" in out and "PROBLEM" not in out
           and rc2 == 1 and "'fix 1' (on no other branch)" in out2 and out2.count("PROBLEM") == 1, out + out2)
    gl("reset", "-q", "--hard", "HEAD~2")
    rc, out = fixes(3, "src/fix.py", "F = 3\n", "claude/j232")
    rc2, out2 = fixes(4, "docs/flow/road.graph.json", "{1}\n", "claude/j232")
    expect("the main branch's newer road graph, merged in, is not the fixer's; its own change to it still is",
           rc == 0 and "on main)" in out and rc2 == 1 and "changes the road graph" in out2, out + out2)

    rc, out = fixes(5, "src/fix.py", "F = 5\n", "HEAD")
    expect("commits below --base that no other branch holds are named, with or without --commits",
           "lie below --base HEAD" in out and "'fix 5'" in out, out)

    # the size of git.build_dirs in the badge's own worktree; the walk is bounded and nothing is deleted
    put(rl, ".git/info/exclude", "page/target/\n")
    rc, out = fixes(6, "src/fix.py", "F = 6\n", "claude/j232")
    built = wl / "page" / "target"
    run_wl = runner({**env, "FOUNDRY_PATHS_OFFICE": str(dk), "FOUNDRY_GIT_BUILD_DIRS": "page/target, no/such"})
    for n in range(3):
        put(built, f"debug/deps/f{n}.bin", "x" * 1_000_000)
    rc2, out2 = fixes(7, "src/fix.py", "F = 7\n", "claude/j232")
    filed = (dk / "handins" / f"{parse_line(fixer)[0]['ID']}.md").read_text(encoding="utf-8")
    says = f"build output: {built.as_posix()} holds 3.0 MB. Once the review is in, remove it"
    expect("handin prints the size of the profile's build folders and asks for it to be removed after the review, in the "
           "hand-in file too; it changes no verdict, deletes nothing, and is silent with no such folder",
           says in out2 and says in filed and "build output" not in out and rc == rc2
           and len(list(built.rglob("*.bin"))) == 3, out + out2)
    os.environ["FOUNDRY_GIT_BUILD_DIRS"] = "page/target"
    cut = [trap(lambda k=k: build_line({"worktree": str(wl), "in_main": False}, **k)) for k in ({"most": 4}, {"secs": -1})]
    os.environ.pop("FOUNDRY_GIT_BUILD_DIRS")
    expect("the walk stops at its most entries or seconds, and the line then says at least",
           all(f"holds at least {n} MB" in str(x) for n, (x, _) in zip(("2.0", "0.0"), cut)), str(cut))

    # a file's age is the real clock's, so this office runs on it: one stray made before the clock-in, one after
    d302, base302 = tmp / "office-j302", time.time() - 100
    run_o = office_at(d302, base302)
    mo = badge_of(run_o("appoint", "--name", "mgr-o", "--this-slot")[1])
    run_o("clock-in", "--badge", mo, at=1)
    put(rl, "old_tmp.txt", "x\n")
    seen = {}
    for name, at in (("early", 3), ("late", 500)):  # the file is made about 100 s in, between the two clock-ins
        bo = badge_of(run_o("hire", "--by", mo, "--name", name, "--role", "scout", "--kind", "temp", "--eta", "30m",
                            "--job", "x", "--files", "docs/**", at=at)[1])
        run_o("clock-in", "--badge", bo, at=at)
        seen[name] = run_o("handin", "--badge", bo, "--base", "main", "--text", "r", at=501, cwd=wl)
    (rl / "old_tmp.txt").unlink()
    expect("handin warns, by name, of an untracked file in the main checkout newer than the clock-in, never a "
           "PROBLEM; an older one is not named", "old_tmp.txt" not in seen["late"][1]
           and "(old_tmp.txt): if one is yours" in seen["early"][1] and seen["early"][0] == seen["late"][0],
           seen["late"][1] + seen["early"][1])


PARTS = {"crew": part_crew, "hire": part_hire, "top": part_top, "round": part_round, "rotate": part_rotate,
         "limits": part_limits}


def run_part(name):
    """(the scratch folder, the cases that passed, the ones that failed) of one part, in a scratch project of its own.
    The caller's FOUNDRY_ variables, and those for bytecode, are set aside for the run and put back at its end."""
    mine = lambda: [k for k in os.environ if k.startswith("FOUNDRY_") or k in ("PYTHONDONTWRITEBYTECODE",
                                                                              "PYTHONPYCACHEPREFIX")]
    saved = {k: os.environ.pop(k) for k in mine()}
    try:
        tmp = Path(tempfile.mkdtemp(prefix=f"foundry-office-selftest-{name}-")).resolve()
        os.environ["PYTHONPYCACHEPREFIX"] = str(tmp / "pycache")  # the office's parts are compiled once, not once a run
        s = scratch(tmp)
        PARTS[name](s)
        return s.tmp, s.ok, s.bad
    finally:
        for k in mine():
            os.environ.pop(k)
        os.environ.update(saved)


def remove(tmp):
    def unlock(fn, path, _exc):  # git writes its objects read-only, which some systems will not delete
        try:
            os.chmod(path, 0o700)
            fn(path)
        except OSError:
            pass
    shutil.rmtree(tmp, **({"onexc": unlock} if sys.version_info >= (3, 12) else {"onerror": unlock}))


def main(names):
    unknown = [n for n in names if n not in PARTS]
    if unknown:
        print(f"office selftest: no part {unknown[0]!r}; the parts are {', '.join(PARTS)}", file=sys.stderr)
        return 2
    n_ok, n_bad, kept = 0, 0, []
    for name in names or PARTS:
        tmp, ok, bad = run_part(name)
        for x in ok:
            print(f"  ok   {x}")
        for x in bad:
            print(f"  FAIL {x}", flush=True)
        n_ok, n_bad = n_ok + len(ok), n_bad + len(bad)
        if bad:
            kept.append(tmp.as_posix())
        else:
            remove(tmp)
    print(f"office selftest{''.join(' ' + n for n in names)}: {n_ok} ok, {n_bad} failed"
          + (f" (scratch kept: {', '.join(kept)})" if kept else ""))
    return 1 if n_bad else 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # some consoles default to a code page
    sys.exit(main(sys.argv[1:]))
