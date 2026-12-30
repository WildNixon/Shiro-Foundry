#!/usr/bin/env python3
"""A damaged or wrong-typed file in the crew office stops nobody: `python tests/damaged_office_test.py`.

  - a bad value or a cut-off line in the time clock is skipped and named, and the next punch is on a line of its own;
  - a damaged roster, key or state is refused in one line and never written over;
  - a fuzz: each value of a clock line, the roster, the state, a queue entry and a hold becomes null, 5, "zz", [] and
    {}, and no command prints a traceback;
  - `clock archive` moves old posts and every reader says the same before and after;
  - a command reads the clock once, and a hand-in starts as many git processes for 25 commits as for 5.

Speed is counted in file reads and git processes, never in seconds. Nothing is written outside a temp folder.
"""
import contextlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
TOOLS = REPO / "tools"
FAILS, OK = [], 0


def check(name, cond, got=None):
    global OK
    if cond:
        OK += 1
    else:
        FAILS.append(name)
        print(f"FAIL {name}" + (f": {str(got)[-1500:]}" if got is not None else ""))


def main():
    with tempfile.TemporaryDirectory(prefix="foundry-damaged-") as td:
        base = Path(td).resolve()
        for k in [k for k in os.environ if k.startswith(("FOUNDRY_", "GIT_"))]:
            os.environ.pop(k)
        root, d = base / "proj", base / "office"
        for p in (root / ".foundry", root / "docs" / "progress", d):
            p.mkdir(parents=True)
        (root / ".foundry" / "foundry.toml").write_text(
            'project = "Damaged"\n[resource]\nname = "the rig"\nseats = ["a", "b"]\n'
            '[flagged.fixer]\nmodel = "m"\ntrailer = "Checked-by: x"\n', encoding="utf-8", newline="\n")
        os.environ.update(FOUNDRY_ROOT=str(root), FOUNDRY_MAIN=str(root), FOUNDRY_PATHS_OFFICE=str(d),
                          PYTHONDONTWRITEBYTECODE="1", GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.invalid",
                          GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.invalid",
                          GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
        os.chdir(root)
        sys.path.insert(0, str(TOOLS))
        import office
        import rq
        clock_f, roster_f, key_f = d / "timeclock.jsonl", d / "roster.json", d / "badge_key.json"
        state_f, queue_f = root / "docs" / "progress" / "state.json", d / "rq.queue.json"

        def run(*args):
            """One office.py command in this process, as a fresh one would run it: (exit code, all it printed)."""
            getattr(office, "_CLOCK", {}).clear()
            out = io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                try:
                    code = office.main(["office.py", *[str(a) for a in args]])
                except SystemExit as e:
                    code = e.code
                except Exception as e:
                    code = f"Traceback {type(e).__name__}: {e}"
            return code, out.getvalue()

        def tool(name, *args, **env):
            r = subprocess.run([sys.executable, str(TOOLS / name), *[str(a) for a in args]], cwd=str(root), timeout=120,
                               env={**os.environ, **env}, capture_output=True, text=True, encoding="utf-8", errors="replace")
            return r.returncode, r.stdout + r.stderr

        def git(*args):
            r = subprocess.run(["git", "-c", "commit.gpgsign=false", *args], cwd=str(root), capture_output=True, text=True,
                               encoding="utf-8")
            assert r.returncode == 0, f"git {args}: {r.stdout}{r.stderr}"
            return r.stdout

        def clean(code):
            return not str(code).startswith("Traceback")

        def write(f, text):
            f.write_text(text, encoding="utf-8", newline="\n")

        def line_of(out):
            return next(ln[7:] for ln in out.splitlines() if ln.startswith("badge: "))

        now = time.time()
        STATE = {"shift": {"id": "S1", "crew_max": 9, "blocks": [{"time": "08:00", "title": "B1", "done_when": "x"}]},
                 "rota": {"slots": [{"id": "day", "start": "06:00"}, {"id": "night", "start": "18:00"}]},
                 "usage": {"stop": 80, "points": [{"at": now, "weekly": 10}]}, "now": {"headline": "h"},
                 "decisions": [{"id": "D1", "question": "q", "status": "open"}], "blockers": [{"what": "w", "owner": "user"}],
                 "failures": [{"id": "F001", "status": "open", "what": "w", "from": "R1"}],
                 "queue": [{"id": "S2", "blocks": []}], "tooling_known": ["k"]}
        write(state_f, json.dumps(STATE))
        write(root / ".gitignore", "out/\n")
        (root / "src").mkdir()
        write(root / "src" / "a.txt", "a\n")
        git("init", "-q", "-b", "main")
        git("add", "-A")
        git("commit", "-q", "-m", "base")

        # --- a crew ---
        _, out = run("appoint", "--name", "boss", "--this-slot", "--session", "local_m")
        mgr = line_of(out)
        run("clock-in", "--badge", mgr)
        code, out = run("hire", "--by", mgr, "--name", "one", "--role", "builder", "--kind", "session", "--job", "j",
                        "--eta", "1h", "--files", "src/")
        emp = line_of(out)
        check("a crew is hired", code == 0 and run("clock-in", "--badge", emp)[0] == 0, out)
        now = time.time()  # past every punch so far

        def everyone(extra=()):
            for args in (("roster",), ("round",), ("me", "--badge", emp), ("handoff", "--by", mgr), ("rotate", "--by", mgr),
                         ("runs",), ("roster", "--json"), *extra):
                yield args, *run(*args)
            for f in (d / "briefs").glob("*.md"):
                f.unlink()

        # --- estimates: no write is unbounded ---
        code, out = run("hire", "--by", mgr, "--name", "far", "--role", "scout", "--kind", "temp", "--job", "j", "--eta",
                        "1795572961000")
        check("hire refuses an estimate that cannot be real", code == 3 and "days" in out, (code, out))
        code, out = run("amend", "EMP-01", "--by", mgr, "--eta", "1795572961000")
        check("... and so does amend", code == 3 and "days" in out, (code, out))
        code, out = run("freeze", "on", "--by", mgr, "--why", "x", "--max", "99999999h")
        check("a freeze longer than a freeze can be is refused, not written as a file nobody can read",
              code == 3 and not (d / "freeze.json").exists(), (code, out))
        (d / "freeze.json").unlink(missing_ok=True)

        # --- the clock: a bad estimate, a cut-off line ---
        good = clock_f.read_bytes()
        rosters = roster_f.read_bytes()

        def add(*events):
            with open(clock_f, "a", encoding="utf-8", newline="\n") as fh:
                fh.writelines(json.dumps(e) + "\n" for e in events)

        add({"seq": 90, "at": now, "id": "EMP-01", "ev": "progress", "pct": 40, "eta": now + 1795572961000 * 60})
        for args, code, out in everyone():
            check(f"an impossible estimate already on the clock does not stop `{args[0]}`", code == 0, (code, out))
        code, out = run("roster")
        check("... whose roster keeps the post, falls back to the hire's estimate and names the event",
              "40%" in out and "finish ~" in out and "event 90 of EMP-01" in out and "`eta`" in out, out)

        r = json.loads(rosters)
        r["badges"]["EMP-01"]["eta_s"] = 1795572961000 * 60
        write(roster_f, json.dumps(r))
        clock_f.write_bytes(good)
        code, out = run("roster")
        check("a hire's impossible estimate already on the roster reads as no estimate", code == 0 and "no estimate" in out, (code, out))
        roster_f.write_bytes(rosters)

        with open(clock_f, "ab") as fh:
            fh.write(b'{"seq": 77, "at": 17955')
        for args, code, out in everyone():
            check(f"a cut-off last line does not stop `{args[0]}`", code == 0, (code, out))
        code, out = run("roster")
        check("the roster names the damaged line", "damaged line" in out and "line " in out, out)
        code, out = run("progress", "--badge", emp, "--pct", "55", "--note", "after\u2028the cut")
        lines = clock_f.read_bytes().split(b"\n")
        check("the next punch starts on a line of its own and is not lost", code == 0 and b'{"seq": 77, "at": 17955' in lines
              and json.loads(lines[-2])["pct"] == 55 and "55%" in run("roster")[1], lines[-3:])
        check("a note that holds a line separator is one event",
              any(e.get("note") == "after\u2028the cut" for e in office.read_events(d)))
        seqs = [e["seq"] for e in office.read_events(d)]
        check("its number is past every line, the damaged one included", seqs[-1] == len([x for x in lines if x.strip()]), seqs)
        clock_f.write_bytes(b"\xff\xfe\x00bad\n[1]\n5\n" + good)
        code, out = run("roster")
        check("bytes that are no text, a list and a number are three damaged lines", code == 0 and "3 damaged line(s)" in out, out)
        clock_f.write_bytes(good)

        # --- the roster, the key, the state: refused, never replaced ---
        for f, texts in ((roster_f, ("", "{", "[]", '{"badges": []}', '{"badges": {"EMP-01": 5}}')),
                         (key_f, ("", "{", "[]", '{"key": ""}', '{"key": 5}', '{"key": "zz"}'))):
            was = f.read_bytes()
            for text in texts:
                write(f, text)
                for args in (("me", "--badge", emp), ("progress", "--badge", emp, "--pct", "5"),
                             ("hire", "--by", mgr, "--name", "n", "--role", "scout", "--kind", "temp", "--job", "j", "--eta", "1h"),
                             ("appoint", "--name", "new", "--relieve")):
                    code, out = run(*args)
                    check(f"{f.name} as {text!r}: `{args[0]}` is refused in one clear line and nothing is written",
                          code == 3 and "damaged" in out and f.name in out and len(out.strip().splitlines()) == 1
                          and f.read_text(encoding="utf-8") == text and clock_f.read_bytes() == good, (code, out))
            f.write_bytes(was)
        for text in ("", "{", "[]"):
            write(state_f, text)
            code, out = run("roster")
            check(f"a state of {text!r} is a note on the roster, not its end", code == 0 and "state file" in out, (code, out))
            code, out = run("hire", "--by", mgr, "--name", "n", "--role", "scout", "--kind", "temp", "--job", "j", "--eta", "1h")
            check("... and a hire is refused", code == 3 and "state file" in out, (code, out))
        state_f.write_bytes(b'{"shift": "caf\xe9"}')
        check("a state that is not UTF-8 is a note too", run("roster")[0] == 0)

        # --- crew_max as text, a slot start of "6", the ADR number of a refused hire ---
        hire = ("hire", "--by", mgr, "--name", "n", "--role", "builder", "--kind", "session", "--job", "j", "--eta", "1h",
                "--files", "src/", "--adr")
        write(state_f, json.dumps({**STATE, "shift": {"id": "S1", "crew_max": "four"}}))
        code, out = run(*hire)
        check("text for crew_max refuses a hire in plain words", code == 3 and "crew_max" in out and "'four'" in out, (code, out))
        check("... and the refused hire uses no ADR number up", not (d / "adr-next.json").exists())
        write(d / "adr-next.json", "{")
        write(state_f, json.dumps(STATE))
        code, out = run(*hire)
        check("a damaged ADR counter is refused, not started again at 1", code == 3 and "counter" in out
              and (d / "adr-next.json").read_text(encoding="utf-8") == "{" and roster_f.read_bytes() == rosters, (code, out))
        (d / "adr-next.json").unlink()
        write(state_f, json.dumps({**STATE, "rota": {"slots": [{"id": "day", "start": "6"}, {"id": "night", "start": "18:00"}]}}))
        want = office.slot_at([{"id": "day", "start": "06:00"}, {"id": "night", "start": "18:00"}], now)
        try:
            got = office.slot_at([{"id": "day", "start": "6"}, {"id": "night", "start": "18:00"}], now)
        except Exception as e:
            got = e
        check('a slot start of "6" is six in the morning', got == want and run("roster")[0] == 0, got)
        code, out = run("timers", "init", "--by", mgr)
        check("... for the timers too", code == 0 and "at 06:00" in out, (code, out))
        (d / "manager-timers.json").unlink(missing_ok=True)

        # --- a state that numbers its shifts and slots: no damage, and no badge minted from it locks the office ---
        kept = clock_f.read_bytes(), roster_f.read_bytes()
        slots = [{"id": 1, "start": "06:00"}, {"id": 2, "start": "18:00"}]
        write(state_f, json.dumps({**STATE, "shift": {**STATE["shift"], "id": 7}, "rota": {"slots": slots}}))
        code, out = run(*hire[:-1])
        check("a shift whose id is the number 7 takes a hire", code == 0 and " on 7" in out and "left out" not in out, (code, out))
        code, out = run("roster")
        check("... and the roster it wrote is read", code == 0 and "shift 7" in out and re.search(r"slot [12] ", out), (code, out))
        r = json.loads(roster_f.read_text(encoding="utf-8"))
        r["badges"]["EMP-01"].update(shift=7, slot=1)  # as an older office.py wrote it
        write(roster_f, json.dumps(r))
        code, out = run("roster")
        check("a roster with a numbered shift from an older office.py is no damaged one", code == 0 and "EMP-01" in out, (code, out))
        clock_f.write_bytes(kept[0])
        roster_f.write_bytes(kept[1])
        write(state_f, json.dumps(STATE))
        write(state_f, json.dumps(STATE))
        clock_f.write_bytes(good)

        # --- the queue ---
        def rq_run(*args):
            out, argv = io.StringIO(), sys.argv
            sys.argv = ["rq.py", *args]
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                try:
                    code = rq.main()
                except SystemExit as e:
                    code = e.code
                except Exception as e:
                    code = f"Traceback {type(e).__name__}: {e}"
                finally:
                    sys.argv = argv
            return code, out.getvalue()

        entry = {"id": "MGR-1-counted", "job": "count", "prio": 0, "at": now, "beat": now, "gui": False, "max": 60, "all": True}
        write(queue_f, json.dumps([{k: v for k, v in entry.items() if k != "at"}]))
        code, out = rq_run("status")
        check("a queue entry without `at` is listed, not a traceback", code == 0 and "MGR-1-counted" in out, (code, out))
        code, out = run("roster")
        check("... and the roster still sees the counted run", code == 0 and "COUNTED SWEEP" in out, (code, out))
        check("... and it can be taken out", rq_run("leave", "--id", "MGR-1-counted")[0] == 0 and json.loads(queue_f.read_text(encoding="utf-8")) == [])
        write(queue_f, json.dumps([{**entry, "id": "EMP-07", "prio": 0}, {**entry, "id": "EMP-08", "prio": -1, "at": now + 1},
                                   {**entry, "id": "EMP-09", "prio": True}]))
        check("a prio below 0 keeps its place before 0, and one that is no number is the default",
              [(e["id"], e["prio"]) for e in rq.live(rq.read_queue(), now)] == [("EMP-08", -1), ("EMP-07", 0), ("EMP-09", 5)],
              rq.read_queue())
        write(queue_f, "{}")
        code, out = rq_run("status")
        check("a queue file that is no list is an empty queue", code == 0 and "0 waiting" in out, (code, out))
        lock = d / "rq.lock"
        lock.mkdir()
        hold = {"id": "EMP-01", "job": "j", "since": now, "max": 60, "lane": "a", "gui": False, "all": False, "prio": 5,
                "token": "t", "via": "run"}

        def share():  # what a waiter's poll works out, without its wait
            try:
                return 0, str(rq.allocate(rq.live(rq.read_queue(), now), now)) + str(rq.held_seat("EMP-01"))
            except Exception as e:
                return f"Traceback {type(e).__name__}: {e}", ""

        BAD = (None, 5, "zz", [], {}, -1, 1e300)
        for doc, f, wrap in ((entry, queue_f, lambda x: [x, entry]), (hold, lock / "hold.json", lambda x: x)):
            for k in (None, *doc):
                for v in BAD:
                    write(queue_f, "[]")
                    write(lock / "hold.json", json.dumps(hold))
                    write(f, json.dumps(wrap(v if k is None else {**doc, k: v})))
                    res = [rq_run("status"), rq_run("status", "--json"), rq_run("release", "--id", "EMP-77", "--note", "n"),
                           share(), run("roster"), run("me", "--badge", emp)]
                    check(f"{f.name} with {k} = {v!r}: no traceback", all(clean(c) and c != 2 for c, _ in res), res)
        queue_f.unlink()
        for f in lock.iterdir():
            f.unlink()
        lock.rmdir()

        # --- the fuzz: every value of a clock line, the roster and the state ---
        clock_f.write_bytes(good)
        events = [{"seq": 50, "at": now, "id": "EMP-01", "ev": "progress", "pct": 10, "eta": now + 60, "note": "n",
                   "waiting_on": "EMP-02", "run": "/r"},
                  {"seq": 51, "at": now, "id": "EMP-01", "ev": "fail", "what": "w", "lane": "G1", "verdict": "FAIL"},
                  {"seq": 52, "at": now, "id": "MGR-1", "ev": "amend", "for": "EMP-01", "was": {"job": "x"}},
                  {"seq": 53, "at": now, "id": "EMP-01", "ev": "handin", "ok": True, "tip": "abc", "branch": "b", "worktree": "/w"},
                  {"seq": 54, "at": now, "id": "MGR-1", "ev": "assign", "for": "EMP-01", "old": None, "new": "local_x"},
                  {"seq": 55, "at": now, "id": "MGR-1", "ev": "retire", "for": "EMP-01", "session": "local_y"}]
        broken, real_git = [], office.git
        office.git = lambda *a, **k: (1, "")  # what git says is not the subject here, and it is most of the time
        for i, e in enumerate(events):
            for k in e:
                for v in BAD:
                    clock_f.write_bytes(good)
                    add(*events[:i], {**e, k: v}, *events[i + 1:])
                    broken += [(e["ev"], k, v, args[0], code, out[-200:]) for args, code, out in everyone() if code != 0]
        check("no value of a clock line stops a command", not broken, (len(broken), broken[:4]))
        clock_f.write_bytes(good)

        def nodes(doc, at=()):
            yield at
            for k, v in (doc.items() if isinstance(doc, dict) else enumerate(doc) if isinstance(doc, list) else ()):
                yield from nodes(v, (*at, k))

        def put(doc, at, v):
            doc = json.loads(json.dumps(doc))
            if not at:
                return v
            cur = doc
            for k in at[:-1]:
                cur = cur[k]
            cur[at[-1]] = v
            return doc

        for f, doc in ((roster_f, json.loads(rosters)), (state_f, STATE)):
            broken = []
            for at in nodes(doc):
                for v in BAD[:5]:
                    write(f, json.dumps(put(doc, at, v)))
                    text = f.read_bytes()
                    res = list(everyone([("progress", "--badge", emp, "--pct", "7"),
                                         ("timers", "init", "--by", mgr)]))
                    broken += [(at, v, args[0], code, out[-200:]) for args, code, out in res
                               if code not in ((0, 3) if f == roster_f else (0,))]
                    if f.read_bytes() != text:
                        broken.append((at, v, "the file was written over"))
                    (d / "manager-timers.json").unlink(missing_ok=True)
                    clock_f.write_bytes(good)
            check(f"no value of {f.name} ends in a traceback or gets the file replaced", not broken, (len(broken), broken[:6]))
            write(f, json.dumps(doc))
        office.git = real_git

        # --- the last resort ---
        clock_f.unlink()
        clock_f.mkdir()
        for name, args in (("office.py", ("roster",)),):
            code, out = tool(name, *args)
            check(f"{name}: a fault nobody foresaw is one line and exit 2", code == 2 and "Traceback" not in out
                  and len(out.strip().splitlines()) == 1 and "timeclock.jsonl" in out, (code, out))
            code, out = tool(name, *args, FOUNDRY_DEBUG="1")
            check(f"{name}: FOUNDRY_DEBUG=1 gives the traceback", "Traceback" in out, out)
        clock_f.rmdir()
        clock_f.write_bytes(good)
        (d / "rq.last").mkdir()
        code, out = tool("rq.py", "status")
        check("rq.py: a fault nobody foresaw is one line and exit 2", code == 2 and "Traceback" not in out and "rq.last" in out, (code, out))
        code, out = tool("rq.py", "status", FOUNDRY_DEBUG="1")
        check("rq.py: FOUNDRY_DEBUG=1 gives the traceback", "Traceback" in out, out)
        (d / "rq.last").rmdir()

        # --- the clock is read once per command ---
        reads = []
        sys.addaudithook(lambda ev, a: reads.append(a[0]) if ev == "open" and str(a[0]).endswith("timeclock.jsonl")
                         and (a[1] or "r") in ("r", "rb") else None)
        for args in (("me", "--badge", emp), ("round", "--by", mgr), ("roster",), ("progress", "--badge", emp, "--pct", "9"),
                     ("end-shift", "--by", mgr), ("rotate", "--by", mgr)):
            reads.clear()
            code, out = run(*args)
            check(f"`{args[0]}` reads the time clock once", code == 0 and len(reads) == 1, (code, len(reads), out[-300:]))
        n = len(office.read_events(d))
        code, out = tool("office.py", "progress", "--badge", emp, "--pct", "12")
        check("a punch by another process is seen by one that read the clock before", len(office.read_events(d)) == n + 1, out)
        clock_f.write_bytes(good)

        # --- the archive ---
        _, out = run("hire", "--by", mgr, "--name", "old", "--role", "builder", "--kind", "session", "--job", "j", "--eta", "1h",
                     "--files", "src/")
        old_line = line_of(out)
        old_id = "EMP-02"
        run("assign", old_id, "--session", "local_old")
        week = now - 8 * 86400
        r = json.loads(roster_f.read_text(encoding="utf-8"))
        r["badges"][old_id]["issued"] = week
        write(roster_f, json.dumps(r))
        seq = 1 + max(e["seq"] for e in office.read_events(d))
        rows = [{"at": week, "id": old_id, "ev": "in"}]
        rows += [{"at": week + i, "id": old_id, "ev": "progress", "pct": i, "note": f"step {i}"} for i in range(1, 41)]
        rows += [{"at": week + 50, "id": old_id, "ev": "progress", "pct": 41, "run": str(root)},
                 {"at": week + 51, "id": old_id, "ev": "progress", "pct": 42, "waiting_on": "EMP-01"},
                 {"at": week + 52, "id": old_id, "ev": "progress", "pct": 43, "note": "my context 61%"},
                 {"at": week + 53, "id": old_id, "ev": "fail", "what": "it broke"},
                 {"at": week + 54, "id": old_id, "ev": "progress", "pct": 44},
                 {"at": week + 60, "id": old_id, "ev": "out", "result": "partial"}]
        rows += [{"at": week + i, "id": "EMP-01", "ev": "progress", "pct": 1} for i in range(5)]  # on the clock now
        add(*({"seq": seq + i, **e} for i, e in enumerate(rows)))
        with open(clock_f, "ab") as fh:
            fh.write(b'{"torn": \n')

        sys.path.insert(0, str(TOOLS))
        import board
        import flow

        def views():
            office._CLOCK.clear() if hasattr(office, "_CLOCK") else None
            c = office.crew(d, now)
            st, miss = office.safe_state()
            rnd = office.round_facts(d, st, miss, now)
            rnd.pop("_crew")
            crew = board.read_crew(STATE, office.local(now))
            evs = flow.timeclock(root)
            return {"crew": c, "round": rnd["needs"], "rotate": office.rotate_facts(d, st, now), "runs": run("runs")[1],
                    "board": board.crew_intervals(crew, office.local(now)), "reports": crew["reports"],
                    "waits": [e for e in evs if e.get("waiting_on")], "inout": [e for e in evs if e["ev"] in ("in", "out")]}

        before, whole = views(), office.read_events(d)
        day = office.local(now - 86400).strftime("%Y-%m-%d")
        code, out = run("clock", "archive", "--before", day, "--by", emp)
        check("only the manager archives the clock", code == 3, (code, out))
        code, out = run("clock", "archive", "--before", "2099-01-01", "--by", mgr)
        check("a day that is not past is refused", code == 3 and not list(d.glob("timeclock-*")), (code, out))
        # a line that is not UTF-8, so no reader counts it: rewritten with the byte replaced it would become a punch
        latin = json.dumps({"seq": seq + 900, "at": week + 70, "id": old_id, "ev": "out", "result": "done", "note": "caf@"})
        latin = latin.encode().replace(b"@", b"\xe9") + b"\n"
        with open(clock_f, "ab") as fh:
            fh.write(latin)
        code, out = run("clock", "archive", "--before", day, "--by", mgr)
        arch = d / f"timeclock-{day}.jsonl"
        moved = [json.loads(x) for x in arch.read_text(encoding="utf-8").splitlines()] if arch.is_file() else []
        check("the old posts of a badge off the clock move, and only those", code == 0 and len(moved) >= 40
              and {(e["id"], e["ev"]) for e in moved} == {(old_id, "progress")}, (code, out, len(moved)))
        check("the damaged lines stay where they were, byte for byte", b'{"torn": \n' + latin in clock_f.read_bytes())
        clock_f.write_bytes(clock_f.read_bytes().replace(latin, b""))  # the page's own reader is not under test here
        after = views()
        for k in before:
            a, b = json.dumps(before[k], sort_keys=True), json.dumps(after[k], sort_keys=True)
            if k == "crew":  # the manager's own punch, the archive event, is the one thing heard since
                strip = lambda c: [x for x in c["badges"] if x["id"] != "MGR-1"] + c["reports"]
                a, b = json.dumps(strip(before[k]), sort_keys=True), json.dumps(strip(after[k]), sort_keys=True)
            check(f"the archive changes nothing in: {k}", a == b, (a[:700], b[:700]))
        both = office.read_events(d, archived=True) if moved else []
        key = lambda e: json.dumps(e, sort_keys=True)
        check("nothing is lost: the clock and its archive hold every event", {key(e) for e in whole} <= {key(e) for e in both}
              and len(both) == len(whole) + 1, (len(whole), len(both)))
        e = office.append_event(d, {"at": now, "id": old_id, "ev": "fail", "what": "again"})
        check("a report after the archive gets a number no event has had", e["seq"] > max(x["seq"] for x in both), e)
        code, out = run("clock", "archive", "--before", day, "--by", mgr)
        check("a second archive finds nothing to move", code == 0 and "nothing to move" in out, (code, out))
        kept = clock_f.read_bytes()
        # cut off after the archive was written, before the clock was
        clock_f.write_bytes((json.dumps(moved[0]) + "\n").encode() + kept if moved else kept)
        check("an event in both files counts once", len(office.read_events(d, archived=True)) == len(both) + 1)
        code, out = run("clock", "archive", "--before", day, "--by", mgr)
        check("... and the next archive does not double it", code == 0 and arch.is_file()
              and len(arch.read_text(encoding="utf-8").splitlines()) == len(moved), (out, len(moved), arch.read_text(encoding="utf-8")[-600:]))
        clock_f.write_bytes(kept)
        check("the badge can still come back", run("clock-in", "--badge", old_line)[0] == 0)

        # --- the hand-in: one git for a range ---
        calls, real = [], subprocess.run

        def counting(cmd, *a, **k):
            if isinstance(cmd, (list, tuple)) and cmd and cmd[0] == "git":
                calls.append(list(cmd))
            return real(cmd, *a, **k)

        c0 = {"vm": {"sweeps": [], "unmarked": []}, "freeze": {}, "now": now, "badges": []}
        rec = {"id": "EMP-01", "role": "BUILDER", "title": "fixer", "files": "src/", "limit": {"engine": 5}}

        def handin(rec, base_="main", commits=(), where=root):
            calls.clear()
            subprocess.run = counting
            try:
                return (*office.handin_checks(rec, where, base_, list(commits), c0), len(calls))
            finally:
                subprocess.run = real

        def work(branch, start, n, first=0):
            git("switch", "-q", "-c", branch, start)
            for i in range(first, first + n):
                write(root / "src" / f"{i}.txt", f"{i}\n")
                git("add", "-A")
                git("commit", "-q", "-m", f"step {i}\n\nChecked-by: x")

        write(state_f, json.dumps(STATE))
        git("switch", "-q", "main")
        git("add", "-A")
        git("commit", "-q", "--allow-empty", "-m", "the state")
        work("few", "main", 5)
        bad, _, facts, few = handin(rec)
        check("five clean commits are read whole", facts["files"] == [f"src/{i}.txt" for i in range(5)]
              and not any("trailer" in b or "outside" in b for b in bad), (bad, facts))
        work("many", "main", 25, first=100)
        bad, _, facts, many = handin(rec)
        check("25 commits take as many git processes as 5", few == many and len(facts["files"]) == 25, (few, many))
        git("switch", "-q", "main")
        said = {}
        for b in ("few", "many"):  # in a linked worktree, as a builder's is
            git("worktree", "add", "-q", str(base / b), b)
            bad, _, _, n = handin(rec, commits=[git("rev-parse", b).strip()], where=base / b)
            said[b] = (n, next((x[:30] for x in bad if "does not name" in x), bad))
            git("worktree", "remove", "--force", str(base / b))
        few, many = said["few"], said["many"]
        check("naming one commit: the ones left out are told in as many git processes, few or many",
              few[0] == many[0] and str(few[1]).startswith("4 commit(s) past main") and str(many[1]).startswith("24 commit(s) past main"),
              said)

        # the walls hold for every shape of commit: a walled file edited inside a merge, one with an odd name, no trailer
        write(root / "main.txt", "m\n")
        git("add", "-A")
        git("commit", "-q", "-m", "main moves")
        git("switch", "-q", "few")
        git("merge", "-q", "--no-commit", "--no-ff", "main")
        (root / "gym" / "prereg").mkdir(parents=True)
        write(root / "gym" / "prereg" / "G1.json", "{}\n")
        git("add", "-A")
        git("commit", "-q", "-m", "a merge with an edit inside")
        write(root / "src" / "commit-0 x.txt", "x\n")
        git("add", "-A")
        git("commit", "-q", "-m", "no trailer here")
        shas = git("rev-list", "main..HEAD").split()
        want = sorted({x for s in shas for x in git("show", "--no-renames", "--name-only", "-z", "--format=", s).split("\0") if x.strip()})
        bad, _, facts, _ = handin(rec)
        check("the files are the ones git show gives commit by commit", facts["files"] == want and "gym/prereg/G1.json" in want,
              (facts["files"], want))
        check("a walled file edited inside a merge is a PROBLEM", any("gym/prereg/G1.json (in a commit)" in b for b in bad), bad)
        check("the commits without the trailer are the two that lack it", any("2 commit(s) lack the trailer" in b for b in bad), bad)

        def failing(args, *a, **k):
            return (None, "") if args[0] == "show" else real_git(args, *a, **k)

        office.git = failing
        try:
            bad, _, _, _ = handin(rec)
        finally:
            office.git = real_git
        check("a git that gives no answer for the range is a PROBLEM, never a clean check",
              any("could not check the files of" in b for b in bad), bad)
        os.chdir(REPO)

    print(f"damaged office test: {OK} ok, {len(FAILS)} failed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
