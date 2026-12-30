#!/usr/bin/env python3
"""board.py's own cases on made-up inputs: `python tools/board.py selftest`, or this file by itself.

The tree check's record files, stale roadmap run ids, a project with no state, gym or roadmap, init, the decisions
register, the edit commands, the freeze marker, a stage's exit cell, printed commands. Nothing outside a temp folder is
read or written.
"""
import contextlib
import datetime as dt
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import board  # noqa: E402
import foundry_profile as fp  # noqa: E402
import office  # noqa: E402


class Names:
    """board.py's names by key, so that a case can put its own in place of a path, a reader or a lock and take it back.
    Each is set the way a test outside sets it (board.NAME = ...), so what is replaced here is what the code reads."""

    def __getitem__(self, name):
        return getattr(board, name)

    def __setitem__(self, name, value):
        setattr(board, name, value)

    def get(self, name):
        return getattr(board, name, None)

    def update(self, names):
        for name, value in names.items():
            setattr(board, name, value)


@fp.env_kept()
def selftest():
    """Checks on made-up inputs: nothing in the checkout is read or written (the cases that need files make them in
    a temp folder, with the module's paths swapped for it and restored)."""
    import inspect
    import shutil
    cases = fp.Cases("board")
    expect = cases.expect

    def quiet(fn, *a, **kw):
        """(return value, printed text) of a call whose prints are not the selftest's."""
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = fn(*a, **kw)
        return rc, buf.getvalue()

    def trap(fn, *a):
        """(value, None) of a call that must never raise, or (None, "Type: message") when it does."""
        try:
            return fn(*a), None
        except Exception as e:
            return None, f"{type(e).__name__}: {e}"

    g = Names()
    # the fixtures name lanes G1, G2 ...: read them by that shape whatever the project's own lane pattern is
    lane_was = g["LANE_NAME"]
    g["LANE_NAME"] = re.compile(r"\bG\d+[a-z]?\b")

    # a commit of grader notes, reviews, research or run records does not move Now's tree
    notes_only = [f"{board.GYM_REL}/contracts/G7-grader-notes.md", f"{board.GYM_REL}/contracts/G20-grader-notes.md",
                  *(p + "2030-01-11-day.md" for p in board.RECORD_PREFIXES), board.STATE_REL, board.MAP_REL]
    expect("a notes-and-records-only commit does not move the tree", not [f for f in notes_only if not board.is_record(f)],
           str([f for f in notes_only if not board.is_record(f)]))
    for f in ("tools/office.py", "src/app/main.rs", f"{board.GYM_REL}/contracts/G7-artifacts.md",
              f"{board.GYM_REL}/contracts/sub/G7-grader-notes.md", f"{board.GYM_REL}/lanes/g7.py", "README.md"):
        expect(f"{f} still moves the tree", not board.is_record(f))

    # a roadmap row quoting a lane's old counted run and not its newest is stale
    runs = {"G1": ["20300103-004533-48ac", "20300110-115716-d005", "20300111-135643-0854"],
            "G2": ["20300102-173859-3440", "20300111-162107-5818"]}
    text = "\n".join([
        "| **R1 Desktop** | shell | APP-01 | M3 done (G1 FAIL n=30, 20300110-115716-d005) | Part |",
        "| APP-02 | P0 | PASS | M3 | G1 PASS n=34, 20300111-135643-0854 |",
        "| FILE-01 | P0 | Part | M4 | G2 PASS n=732, run 20300102-173859-3440, latest 20300111-162107 |",
        "| FILE-03 | P0 | Part | M4 | G2 newest counted VOID: 20300102-173859-3440 |",
        "| SET-01 | P0 | Part | M5 | G3 MEASURING 20300110-165310 |",
        "Prose naming G1 20300103-004533-48ac is not a row.",
        "| UPD-01 | P0 | Part | M2 | quotes 20300110-115716-d005 and names no lane |"])
    got = board.roadmap_stale_runs(text, runs)
    rows = sorted((s["row"], s["lane"]) for s in got)
    expect("a row quoting only an older run is flagged, with the lane's newest", rows == [("FILE-03", "G2"), ("R1 Desktop", "G1")]
           and all(s["newest"] == runs[s["lane"]][-1] for s in got), str(got))
    expect("a row quoting the newest (also by prefix, 'run X, latest Y') is not flagged",
           not any(r in ("APP-02", "FILE-01") for r, _ in rows), str(rows))
    expect("a lane with no series, prose and a row naming no lane are not flagged",
           not any(r in ("SET-01", "UPD-01") for r, _ in rows), str(rows))

    # a VOID or STARVED point newer than the PASS a row quotes supersedes nothing; a row quoting only the VOID still
    # names an old run once a decided one follows it
    vruns = {"G2": [("20300102-173859-3440", "VOID"), ("20300111-162107-5818", "PASS"),
                    ("20300112-010000-a323", "VOID"), ("20300112-020000-4a4f", "STARVED")]}
    vtext = "\n".join(["| FILE-01 | P0 | PASS | M4 | G2's counted PASS 20300111-162107-5818, not the VOIDs a323/4a4f |",
                       "| FILE-03 | P0 | Part | M4 | G2 VOID 20300102-173859-3440 |"])
    got = board.roadmap_stale_runs(vtext, vruns)
    expect("a row quoting the PASS is not flagged when newer VOID/STARVED points follow it",
           [s["row"] for s in got] == ["FILE-03"] and got[0]["newest"] == "20300111-162107-5818", str(got))

    # the newest named by its four-hex suffix alone ("fixed: G1 PASS 0854") is named; a suffix inside another word
    # or id is not
    l2 = board.roadmap_stale_runs("\n".join([
        "| X-01 | P0 | PASS | M3 | G1 FAIL 20300110-115716-d005 (its failure entry), fixed: G1 PASS 0854 |",
        "| X-02 | P0 | Part | M3 | G1 FAIL 20300110-115716-d005, commit 0854abc |"]), runs)
    expect("a history row naming the newest by its four-hex suffix is not flagged; a sha starting with it is",
           [s["row"] for s in l2] == ["X-02"], str(l2))

    # a manager re-badged before its slot with `appoint --slot day` (its badge keeps slot_start, the day slot's
    # start) reads the day entry's `ends`; the same badge without slot_start reads none
    three = [{"id": "day", "start": "06:00"}, {"id": "swing", "start": "14:00"}, {"id": "night", "start": "22:00"}]
    d0 = dt.datetime(2030, 1, 12, 6, 0).astimezone()
    at = lambda hh, mm: d0.replace(hour=hh, minute=mm).timestamp()
    rb = {"id": "MGR-7", "role": "MANAGER", "slot": "day", "issued": at(5, 32), "in_at": at(5, 33),
          "slot_start": d0.timestamp()}
    ends_st = {"rota": {"slots": three, "days": [{"date": "2030-01-12", "day": {"ends": "15:17"}}]}}
    expect("user_end: a --slot day badge clocked in at 05:33 reads the day entry's ends 15:17",
           board.user_end(ends_st, rb) == at(15, 17), board.user_end(ends_st, rb))
    expect("user_end: the same badge without slot_start reads no end", board.user_end(ends_st, {**rb, "slot_start": None}) is None)
    expect("user_end: a slot_start more than an hour after the issue is not honoured",
           board.user_end(ends_st, {**rb, "issued": at(4, 50), "in_at": at(4, 51)}) is None)

    # the record and stale-run checks through consistency() itself, on a fixture roadmap, series and git (module
    # paths swapped for a temp dir and restored; nothing in the checkout is read)
    swapped = ("ROOT", "STATE", "OUT", "GYM", "ROADMAP", "SERIES", "PREREG", "CONTRACTS", "CHARTS", "GRADES", "git",
               "unmarked_hold", "sweep_hold", "dev_hold", "read_pending", "read_crew", "has_resource", "freeze_facts",
               "pending_file", "read_inbox", "read_gm")
    keep = {k: g[k] for k in swapped}
    tmp = Path(tempfile.mkdtemp(prefix="board-selftest-"))
    try:
        g["freeze_facts"] = lambda now=None: dict(board.FREEZE_OFF)  # the checkout's own office is not read
        g["read_inbox"], g["read_gm"] = (lambda: ({}, False)), (lambda: None)
        (tmp / "series").mkdir()
        (tmp / "prereg").mkdir()
        (tmp / "series" / "G1.json").write_text(json.dumps({"points": [
            {"run_id": "20300110-115716-d005", "verdict": "FAIL"}, {"run_id": "20300111-135643-0854", "verdict": "PASS"},
            {"run_id": "20300112-000000-beef", "verdict": "VOID"}]}), encoding="utf-8")
        g["ROOT"] = tmp
        g["SERIES"], g["PREREG"], g["ROADMAP"] = tmp / "series", tmp / "prereg", tmp / "ROADMAP.md"
        g["unmarked_hold"] = lambda: []
        between = {"files": []}

        def fake_git(*args):
            if args[:1] == ("diff",):
                return "\n".join(between["files"])
            return "commit" if args[:2] == ("cat-file", "-t") else ""
        g["git"] = fake_git
        now = dt.datetime.now().astimezone()
        st = {"updated": now.isoformat(), "now": {"tree": "abc1234"}, "shift": {"id": "t", "crew_max": 1, "blocks": []},
              "queue": [], "lanes": {}}
        facts = {"head": "def5678", "dirty": []}
        crew = {"badges": [], "slot": ("night", now.timestamp() - 60, now.timestamp() + 3600), "error": None, "reports": []}

        def warns(roadmap, files):
            g["ROADMAP"].write_text(roadmap, encoding="utf-8")
            between["files"] = files
            return board.consistency(st, {}, facts, now, crew)
        tree = lambda w: [x for x in w if x.startswith("Now says the tree")]
        road = lambda w: [x for x in w if "older counted run" in x]
        w = warns("| R1 | x | APP-01 | G1 FAIL 20300110-115716-d005 |\n", [f"{board.GYM_REL}/contracts/G7-grader-notes.md"])
        expect("consistency(): a notes-only commit on top of Now's tree gives no tree warning", not tree(w), str(tree(w)))
        expect("consistency(): a roadmap row quoting an older run than the newest decided one warns",
               len(road(w)) == 1 and "20300111-135643-0854" in road(w)[0], str(w))
        w = warns("| R1 | x | APP-01 | G1 PASS 20300111-135643-0854 |\n", ["tools/office.py", board.RECORD_PREFIXES[-1] + "G1.json"])
        expect("consistency(): a code commit still moves the tree", len(tree(w)) == 1 and "tools/office.py" in tree(w)[0], str(w))
        expect("consistency(): a row quoting the PASS before a newer VOID does not warn", not road(w), str(road(w)))

        # a contract whose file no pin in the prereg names warns; a re-pin in an amendment clears it
        (tmp / "gym" / "contracts").mkdir(parents=True)
        g["PREREG"] = tmp / "gym" / "prereg"
        g["PREREG"].mkdir()
        cf = tmp / "gym" / "contracts" / "G77-artifacts.md"
        cf.write_bytes(b"# G77 contract\n")
        pin = hashlib.sha256(cf.read_bytes()).hexdigest()
        pre = {"contract": {"path": "gym/contracts/G77-artifacts.md", "sha256": pin}}
        (g["PREREG"] / "G77.json").write_text(json.dumps(pre), encoding="utf-8")
        (g["PREREG"] / "G78.json").write_text(json.dumps({"contract": {"path": "gym/contracts/G78-artifacts.md"}}),
                                              encoding="utf-8")
        pinw = lambda w: [x for x in w if "re-pinned" in x]
        w = warns("", [])
        expect("consistency(): a contract matching its prereg pin gives no pin warning; a contract not in the checkout "
               "is skipped", not pinw(w), str(pinw(w)))
        cf.write_bytes(b"# G77 contract\n\n## Amendment 1\n")
        w = warns("", [])
        expect("consistency(): a contract changed after its pin warns",
               len(pinw(w)) == 1 and "G77's prereg" in pinw(w)[0] and "no counted G77" in pinw(w)[0], str(w))
        body = cf.read_bytes()
        blob = hashlib.sha1(b"blob %d\0" % len(body) + body).hexdigest()
        (g["PREREG"] / "G77.json").write_text(json.dumps({**pre, "amendments": [{"contract_blob": blob}]}), encoding="utf-8")
        expect("consistency(): a re-pin by git blob in an amendment clears the pin warning", not pinw(warns("", [])))

        # a manager whose badge names the slot that ended reads no slot warning when the rota names it
        today = f"{board.local_dt(now.timestamp() - 60):%Y-%m-%d}"
        crew["badges"] = [{"id": "MGR-9", "role": "MANAGER", "on": True, "slot": "swing", "status": "UP",
                           "in_at": now.timestamp() - 3600, "heard": now.timestamp() - 60}]
        slotw = lambda w: [x for x in w if "clocked in for the swing slot" in x]
        w = warns("", [])
        expect("consistency(): a manager past its badge's slot warns while the rota does not name it", len(slotw(w)) == 1, str(w))
        st["rota"] = {"days": [{"date": today, "night": {"manager": "MGR-9 re-badged before the slot"}}]}
        expect("consistency(): no slot warning when the slot's rota.days entry names the manager",
               not slotw(warns("", [])), str(warns("", [])))
        st["rota"] = {"days": [{"date": today, "night": {"manager": "MGR-8 day; MGR-9 relieved"}}]}
        expect("consistency(): a rota entry naming the manager only later in its text does not count", len(slotw(warns("", []))) == 1)

        # a project with no state, no gym folder and no roadmap still gets a page and a brief: one line each under
        # Needs attention, no traceback, nothing written but the map
        proj = tmp / "empty project"
        proj.mkdir()
        g["ROOT"] = proj
        g["STATE"], g["OUT"] = proj / "docs" / "progress" / "state.json", proj / "docs" / "progress-map.html"
        g["GYM"], g["ROADMAP"] = proj / "gym", proj / "docs" / "ROADMAP.md"
        for k in ("SERIES", "PREREG", "CONTRACTS", "CHARTS", "GRADES"):
            g[k] = proj / "gym" / k.lower()
        g["git"] = lambda *args: ""
        g["sweep_hold"] = g["dev_hold"] = g["read_pending"] = lambda: []
        g["read_crew"] = lambda state, now: {"dir": "", "manager": None, "badges": [], "reports": [], "events": [],
                                             "error": "", "slot": office.slot_at((state.get("rota") or {}).get("slots"),
                                                                                 now.timestamp())}
        g["has_resource"] = lambda: False
        _, err = trap(quiet, board.build)  # the point of the case: no input's absence may raise
        page = "" if err else g["OUT"].read_text(encoding="utf-8")
        expect("no state, gym or roadmap: build writes the map and raises nothing", err is None and "<h1>" in page, err)
        needs = page[page.find("Needs attention"):page.find('<div class="stats">')]
        expect("... with one line each under Needs attention (no state, no roadmap, no gym)",
               all(x in needs for x in ("no state yet", "no roadmap yet: the founder writes", "no gym yet")), needs[:400])
        expect("... and nothing but the map was written (no state.json appeared)",
               not g["STATE"].exists() and sorted(p.name for p in proj.rglob("*") if p.is_file()) == ["progress-map.html"],
               str(sorted(p.name for p in proj.rglob("*"))))
        expect("... the page has the project's name, a Decisions section, and no resource card without a resource",
               f"<title>{board.esc(board.PROJECT)} progress map</title>" in page and 'id="decisions"' in page
               and 'id="resource"' not in page, page[:300])
        j, err = trap(lambda: json.loads(quiet(board.brief, *board.build(write=False))[1]))
        j = j or {}
        expect("no state, gym or roadmap: brief prints JSON with the three setup lines under attention",
               err is None and len([a for a in j.get("attention", []) if a.startswith("[setup] no ")]) == 3, err or j.get("attention"))
        expect("... brief has decisions_open (empty), no resource and no queue keys without a resource",
               j.get("decisions_open") == [] and not {"resource", "counted_sweep", "counted_unmarked", "dev_not_counted"} & set(j)
               and j.get("release", {}).get("roadmap") is False, sorted(j))
        expect("... and a missing roadmap or gym is not a warning", not [w for w in j.get("warnings", [])
               if "ROADMAP" in w or "roadmap" in w or "gym" in w], j.get("warnings"))
        rc, said = quiet(board.check, *board.build(write=False), rebuilt=False)
        expect("no state, gym or roadmap: check prints its summary", "no roadmap yet" in said and "needs attention: 3" in said, said[-400:])
        g["has_resource"] = lambda: True
        j = json.loads(quiet(board.brief, *board.build(write=False))[1])
        expect("with a resource in the profile and no queue yet, brief has an empty resource list and the queue keys",
               j.get("resource") == [] and j.get("counted_sweep") == [] and "dev_not_counted" in j, sorted(j))
        page_r = board.render(*board.build(write=False))
        expect("... and the page has the resource card, headed by its name, saying seats",
               'id="resource"' in page_r and f"{board.esc(board.RES)}: seats" in page_r and "No resource queue in the crew office" in page_r)
        g["has_resource"] = lambda: False

        # G3: the G.M.'s pulse on the map, read through read_gm from a scratch office's gm folder (files on disk)
        gmo, args = tmp / "gm-office", board.build(write=False)
        page0 = board.render(*args)  # read_gm swapped to None: the map as it was before G3
        g["read_gm"] = lambda: keep["read_gm"](gmo)
        same = [board.render(*args) == page0]
        (gmo / "gm").mkdir(parents=True)
        same.append(board.render(*args) == page0)
        (gmo / "gm" / "pulse.jsonl").write_bytes(b"")
        same.append(board.render(*args) == page0)
        expect("pulse: no gm folder, an empty one, or one with an empty file gives the same map as the build without it",
               same == [True, True, True] and 'id="pulse"' not in page0, same)
        pl = lambda at, met, eng, ft: {"at": at, "met": met, "of": 10, "blocks_done": 1, "lines": {"engine": eng, "foundry-tools": ft}, "todo": 2}
        jl = lambda rs: "".join(json.dumps(r) + "\n" for r in rs).encode("utf-8")
        (gmo / "gm" / "pulse.jsonl").write_bytes(jl([pl("2030-01-12T01:00", 3, 90, 210), pl("2030-01-12T02:00", 4, 100, 200),
                                                     pl("2030-01-12T03:00", 6, 120, 190)]))
        (gmo / "gm" / "actions.jsonl").write_bytes(jl([{"at": f"2030-01-12T0{i}:00", "by": "GM-1", "kind": "reorder", "what": f"act A{i}",
                                                        "why": "w", "serves": "SAGA-1"} for i in range(1, 8)]
                                                      + [{"at": "2030-01-12T09:00", "by": "GM-1", "kind": "research", "what": "R9", "why": "w"}]))
        (gmo / "gm" / "inbox.jsonl").write_bytes(jl([
            {"ev": "ask", "id": "Q1", "at": "x", "from": "MGR-2", "question": "Which name?", "blocks": "G3"},
            {"ev": "ask", "id": "Q2", "at": "x", "from": "MGR-2", "question": "Ruled one?"},
            {"ev": "rule", "id": "Q2", "by": "GM-1", "ruling": "a", "source": "rules.md"},
            {"ev": "ask", "id": "Q3", "at": "x", "from": "MGR-2", "question": "Spend 3 USD?"}, {"ev": "escalate", "id": "Q3", "by": "GM-1"}]))
        snap = lambda: sorted((p.relative_to(gmo).as_posix(), p.stat().st_mtime_ns, p.stat().st_size) for p in gmo.rglob("*"))
        before_gm = snap()
        _, said = quiet(board.build)
        page = g["OUT"].read_text(encoding="utf-8")
        sec = page[page.find('<h2 id="pulse">'):page.find('<h2 id="status">')]
        expect("pulse: the pulse is drawn from the gm folder: the lines met with the trend and an SVG with an aria-label",
               "6 of 10 lines met" in sec and "+2 since the pulse before (4 of 10)" in sec
               and 'role="img" aria-label="lines of the goal met at the last 3 pulses, from 3 to 6"' in sec, sec[:600])
        expect("pulse: ... the size table, with the change since the pulse before",
               '<td>engine</td><td class="num">120</td><td class="num">+20</td>' in sec
               and '<td>foundry-tools</td><td class="num">190</td><td class="num">-10</td>' in sec, sec)
        expect("pulse: ... the open questions (at the desk, and taken to the user), not the ruled one",
               "Open questions (2)" in sec and "Which name?" in sec and "(holds G3)" in sec and "Spend 3 USD?" in sec
               and "Ruled one?" not in sec, sec)
        s9 = board.render(dict(args[0], decisions=[{"id": "D9", "inbox": "Q1", "status": "open", "question": "Filed?"}, {"id": "D8", "inbox": "Q3",
                         "status": "answered"}, {"id": "D7", "inbox": "Q3", "status": "withdrawn"}, {"id": "D6", "inbox": ["Q2"], "status": "open"}]), *args[1:])
        s9 = s9[s9.find('<h2 id="pulse">'):s9.find('<h2 id="status">')]
        expect("the map's open questions leave out only one an open decision names (D9: Q1, not D8, D7: Q3); D6's list raises nothing",
               "Open questions (1)" in s9 and "Which name?" not in s9 and "Spend 3 USD?" in s9, s9)
        acts_at = [sec.find(f"act A{i}") for i in (7, 6, 5, 4, 3)]
        expect("pulse: ... and the last five corrective actions, newest first, with no research use",
               -1 not in acts_at and acts_at == sorted(acts_at) and "act A2" not in sec and "R9" not in sec, sec)
        nav_pulse = "<a href=\"#pulse\">G.M.'s pulse</a> "
        expect("pulse: the rest of the map is as before: only the section and its link in the contents are added",
               board.render(*args).replace(nav_pulse, "", 1).replace(sec, "", 1) == page0 and "Left out" not in sec)
        expect("pulse: the map wrote nothing in the gm folder (same files, sizes and mtimes)", snap() == before_gm, f"{before_gm} -> {snap()}")
        add, good = (lambda f, b: (gmo / "gm" / f).write_bytes((gmo / "gm" / f).read_bytes() + b)), (gmo / "gm" / "pulse.jsonl").read_bytes()
        add("pulse.jsonl", b"{not json\n[1, 2]\n" + json.dumps({"at": 5, "met": "six", "of": None, "lines": [1], "todo": {}}).encode() + b"\n")
        sec, err = trap(board.render, *args)
        expect("pulse: damaged pulse lines are skipped with a plain note, a pulse of the wrong kinds reads '?', never a crash",
               err is None and "2 line(s) of pulse.jsonl could not be read and were skipped." in sec
               and "? of ? lines met" not in sec and "Which name?" in sec, err or sec[sec.find('id="pulse"'):][:600])
        nogoal = {"at": "2030-01-12T04:00", "met": None, "of": None, "lines": {"engine": 130}, "todo": 1}
        (gmo / "gm" / "pulse.jsonl").write_bytes(good + jl([nogoal]))
        sec, err = trap(board.render, *args)
        expect("a --no-goal pulse last keeps the goal line and trend from the last pulses with a goal; the size is the last pulse's",
               err is None and "6 of 10 lines met at 2030-01-12 03:00; +2 since the pulse before (4 of 10)" in sec
               and '<td>engine</td><td class="num">130</td><td class="num">+10</td>' in sec, err or sec[:900])
        add("inbox.jsonl", b'{"ev": "ask", "id": "Q4", "question": "torn\n')
        sec, err = trap(board.render, *args)
        expect("a torn inbox line is skipped with a plain note, the questions still show",
               err is None and "1 line(s) of inbox.jsonl could not be read and were skipped." in sec and "Which name?" in sec, err or sec[:900])
        big, err = trap(board.number, 10 ** 400)
        expect("number() reads an int too large for a float as None, never raises", err is None and big is None, err or big)
        (gmo / "gm" / "pulse.jsonl").write_bytes(good + jl([dict(nogoal, met=10 ** 400, lines={"engine": 10 ** 400})]))
        [add(x, b"[" * 200000 + b"\n") for x in board.GM_FILES]  # a line nested too deep for json (RecursionError)
        sec, err = trap(board.render, *args)
        expect("a line nested too deep in each file is skipped with a note per file, an int too large reads '?', never a crash",
               err is None and all(f"line(s) of {x} could not be read and were skipped." in sec for x in board.GM_FILES)
               and '<td>engine</td><td class="num">?</td>' in sec and "6 of 10 lines met" in sec and "Which name?" in sec
               and "act A7" in sec, err or sec[:900])
        (gmo / "gm" / "pulse.jsonl").write_bytes(b"\xff\xfe\x00 not text \x81\n")
        before_gm = snap()
        sec, err = trap(board.render, *args)
        expect("pulse: a pulse file that cannot be decoded is left out with a plain note; the questions and actions still show",
               err is None and "pulse.jsonl could not be read (UnicodeDecodeError), so it is left out." in sec
               and "No pulse recorded yet" in sec and "act A7" in sec and snap() == before_gm, err or sec[:300])
        g["read_gm"] = lambda: None

        # an edit command with no state says so in one line
        try:
            quiet(board.edit_state, ["note", "--by", "MGR-1", "x"])
            said = "no exit"
        except SystemExit as e:
            said = str(e)
        expect("an edit with no state yet ends with one line naming init", "run board.py init first" in said, said)

        # init: writes the starter state once, never over an existing one
        rc, said = quiet(board.init_state)
        st0 = json.loads(g["STATE"].read_text(encoding="utf-8")) if g["STATE"].exists() else {}
        expect("init writes a starter state (exit 0)", rc == 0 and bool(st0), said)
        expect("init: Now, an empty shift with the profile's crew_max, heavy_ok false",
               all(k in st0.get("now", {}) for k in ("headline", "position", "tree"))
               and st0.get("shift", {}).get("blocks") == [] and st0["shift"].get("crew_max") == board.P.get("limits.crew_max", 4)
               and st0["shift"].get("heavy_ok") is False, st0.get("shift"))
        expect("init: the profile's rota slots, the usage stop, and every list empty",
               [{k: s[k] for k in ("id", "start")} for s in st0.get("rota", {}).get("slots", [])] == board.default_slots()
               and "rr_since" not in st0["rota"] and st0.get("usage") == {"stop": board.USAGE_STOP, "points": []}
               and all(st0.get(k) == [] for k in ("queue", "blockers", "log", "checkpoints", "failures", "notes",
                                                  "research_review", "decisions")), st0)
        before = g["STATE"].read_bytes()
        rc, said = quiet(board.init_state)
        expect("init refuses to overwrite an existing state (exit 3, the file untouched)",
               rc == 3 and "refused" in said and g["STATE"].read_bytes() == before, said)
        result, said = quiet(board.build)
        expect("after init the state line is gone from Needs attention and the fresh state gives no warning",
               "no state yet" not in g["OUT"].read_text(encoding="utf-8") and result[3] == [], result[3])
        g["STATE"].write_text("{}", encoding="utf-8")
        _, err = trap(quiet, board.build)
        expect("an empty state ({}) still builds a page and a brief", err is None and quiet(board.brief, *board.build(write=False))[0] in (0, 1), err)
        expect("... and its gaps were filled in memory only", g["STATE"].read_text(encoding="utf-8") == "{}")
        g["STATE"].write_bytes(before)

        def ed(*argv):
            return quiet(board.edit_state, list(argv))

        def saved():
            return json.loads(g["STATE"].read_text(encoding="utf-8"))

        def refused(what, code, words, *argv):
            """One case: the edit is refused with this exit code, says each of the words and writes nothing."""
            was = g["STATE"].read_bytes()
            rc, said = ed(*argv)
            expect(what, rc == code and all(w in said for w in words) and g["STATE"].read_bytes() == was, f"rc {rc}: {said}")

        # the decisions register
        ask = ["decide", "ask", "--by", "FDR-1", "--question", "Ship the importer in M12 or after?", "--options",
               "in M12 | after M12", "--recommend", "after M12", "--needed-before", "M12", "--brief", "docs/decisions/D1-importer.md"]
        rc, said = quiet(board.edit_state, ask, write=False)
        expect("decide ask with write=False checks and writes nothing", rc == 0 and "checked, not written" in said
               and g["STATE"].read_bytes() == before, said)
        rc, said = quiet(board.edit_state, ask)
        decs = json.loads(g["STATE"].read_text(encoding="utf-8")).get("decisions", [])
        expect("decide ask files D1, open, with every field of the register",
               rc == 0 and "D1 filed" in said and len(decs) == 1 and decs[0]["id"] == "D1" and decs[0]["status"] == "open"
               and decs[0]["by"] == "FDR-1" and decs[0]["options"] == ["in M12", "after M12"]
               and decs[0]["recommend"] == "after M12" and decs[0]["needed_before"] == "M12" and decs[0]["answer"] == ""
               and decs[0]["answered"] == "" and decs[0]["brief"] == "docs/decisions/D1-importer.md"
               and board.parse_or_none(decs[0]["asked"]) is not None, decs)
        rc, said = quiet(board.edit_state, ["decide", "ask", "--by", "GM-1", "--question", "Second question?"])
        decs = json.loads(g["STATE"].read_text(encoding="utf-8"))["decisions"]
        expect("the next ask is D2, newest first", rc == 0 and [d["id"] for d in decs] == ["D2", "D1"], decs)
        for what, argv in (("ask with no question", ["decide", "ask", "--by", "FDR-1"]),
                           ("ask with no --by", ["decide", "ask", "--question", "q"]),
                           ("answer with empty words", ["decide", "answer", "D1", "--words", "   "]),
                           ("answer with no --words", ["decide", "answer", "D1"]),
                           ("answer to an unknown id", ["decide", "answer", "D9", "--words", "yes"]),
                           ("an option of another form (answer --question)", ["decide", "answer", "D1", "--question", "q"]),
                           ("an option decide does not have", ["decide", "answer", "D1", "--lane", "G1"]),
                           ("withdraw with no note", ["decide", "withdraw", "D2"]), ("an unknown form", ["decide", "close", "D1"])):
            refused(f"decide: {what} is refused (exit 2) and nothing is written", 2, (), *argv)

        # a manager's question goes to the G.M. first. The inbox is a file on disk, read by office.inbox
        was, desk = g["STATE"].read_bytes(), [True]
        ibx = tmp / "office" / "gm" / "inbox.jsonl"
        ibx.parent.mkdir(parents=True)
        ibx.write_text("".join(json.dumps(e) + "\n" for e in (
            {"ev": "ask", "id": "Q1", "at": "x", "from": "MGR-2", "question": "Which test name?", "blocks": "G2"},
            {"ev": "ask", "id": "Q2", "at": "x", "from": "MGR-2", "question": "Ruled one?"},
            {"ev": "rule", "id": "Q2", "by": "GM-1", "ruling": "the first", "source": "rules.md"},
            {"ev": "ask", "id": "Q3", "at": "x", "from": "MGR-2", "question": "Spend 3 USD?"}, {"ev": "escalate", "id": "Q3", "by": "GM-1"},
            # the copies of three exception questions, each filed by MGR-2 and still waiting (Q6 escalated)
            {"ev": "ask", "id": "Q4", "at": "x", "from": "MGR-2", "question": "copy: a hook refused"},
            {"ev": "ask", "id": "Q5", "at": "x", "from": "MGR-2", "question": "copy: the key"},
            {"ev": "ask", "id": "Q6", "at": "x", "from": "MGR-2", "question": "copy: usage stop"},
            {"ev": "escalate", "id": "Q6", "by": "GM-1"},
            {"ev": "ask", "id": "Q7", "at": "x", "from": "MGR-2", "question": "Closed one?"},
            {"ev": "close", "id": "Q7", "by": "GM-1"},
            {"ev": "ask", "id": "Q8", "at": "x", "from": "MGR-9", "question": "Another manager's?"})) + "not json\n",
            encoding="utf-8")
        g["read_inbox"] = lambda: (office.inbox(tmp / "office"), desk[0])
        expect("office.inbox reads the inbox from disk, skips a line it cannot read, and folds each status",
               {k: q["status"] for k, q in office.inbox(tmp / "office").items()} == {
                   "Q1": "open", "Q2": "ruled", "Q3": "escalated", "Q4": "open", "Q5": "open", "Q6": "escalated",
                   "Q7": "closed", "Q8": "open"}
               and office.inbox(tmp / "nowhere") == {} and office.gm_on(tmp / "nowhere") is False)
        mq = ["decide", "ask", "--by", "MGR-2", "--question", "Q?"]
        expect("the inbox refusal table below has one tuple a line", "says in (" + " (" not in Path(__file__).read_text(encoding="utf-8"))
        for what, extra, says in (
                ("with no --from-inbox", [], "goes to the G.M. first"),
                ("naming a question the inbox does not have", ["--from-inbox", "Q9"], "has no Q9"),
                ("naming a question still open while a G.M. is at the desk", ["--from-inbox", "Q1"], "still open"),
                ("naming a question the G.M. ruled on", ["--from-inbox", "Q2"], "follow the ruling"),
                ("with an exception the rules do not name", ["--exception", "money", "--from-inbox", "Q1"], "hook (a refusal"),
                ("with an exception but no copy in the inbox", ["--exception", "hook"], "goes to the G.M. first"),
                ("under an exception whose copy the G.M. ruled on", ["--exception", "usage", "--from-inbox", "Q2"], "Q2 is ruled"),
                ("under an exception whose copy is closed", ["--exception", "hook", "--from-inbox", "Q7"], "Q7 is closed"),
                ("under an exception whose copy another manager filed", ["--exception", "key", "--from-inbox", "Q8"], "filed by MGR-9")):
            refused(f"inbox: a manager's decide ask {what} is refused (exit 3), says what to do instead, and writes nothing",
                    3, (says, "inbox"), *mq, *extra)
        for by in ("MGR2", "MGR_2", "MGR-2x", "Manager MGR-2", "TMP-143", "EMP-1", "mgr-2", "MGR-02", "MGR-2 night-mgr"):
            refused(f"inbox: decide ask --by {by!r} with no inbox question is held to the manager's rule (exit 3), "
                    "writes nothing", 3, ("goes to the G.M. first",), "decide", "ask", "--by", by, "--question", "Q?")
        rc, said = quiet(board.edit_state, mq + ["--from-inbox", "Q1"], write=False)
        expect("inbox: a held (write=False) manager's ask is checked against the inbox too", rc == 3 and "still open" in said, said)
        # F6: the held-state simulation keeps a held ask the replay will file, though the inbox has changed since
        held_ask = [{"id": "h-g2", "at": now.isoformat(timespec="seconds"), "argv": mq + ["--from-inbox", "Q3"]}]
        back, g["read_inbox"] = g["read_inbox"], (lambda: ({}, True))
        try:
            sim = board.held_state(json.loads(was), held_ask)
        finally:
            g["read_inbox"] = back
        expect("inbox: held_state keeps a held manager's ask though the inbox changed after the hold, as the replay files it",
               [d.get("inbox") for d in sim.get("decisions") or []][:1] == ["Q3"], sim.get("decisions"))
        for what, extra in (("naming a question the G.M. escalated", ["--from-inbox", "Q3"]),
                            ("under the exception hook (a refusal by a hook or a permission prompt), its copy in the inbox",
                             ["--exception", "hook", "--from-inbox", "Q4"]),
                            ("under the exception key (anything about the key)", ["--exception", "key", "--from-inbox", "Q5"]),
                            ("under the exception usage (a stop at the usage limit), its copy escalated",
                             ["--exception", "usage", "--from-inbox", "Q6"])):
            rc, said = quiet(board.edit_state, mq[:-1] + [f"Q? ({extra[-1]})"] + extra)
            d0 = json.loads(g["STATE"].read_text(encoding="utf-8"))["decisions"][0]
            expect(f"inbox: a manager's decide ask {what} is filed, and the entry names its inbox question",
                   rc == 0 and d0["by"] == "MGR-2" and d0.get("inbox") == extra[-1]
                   and d0.get("exception") == (extra[1] if extra[0] == "--exception" else None), said)
        for who, extra in (("MGR-2", ["--from-inbox", "Q3"]), ("GM-1", ["--from-inbox", "Q3"]),
                           ("MGR-2", ["--exception", "hook", "--from-inbox", "Q4"])):
            refused(f"inbox: {who}'s decide ask naming {extra[-1]}, which a decision already names, is refused and writes "
                    "nothing", 3, (f"{extra[-1]} is already filed as ",), "decide", "ask", "--by", who, "--question", "Again?", *extra)
        desk[0] = False
        rc, said = quiet(board.edit_state, mq + ["--from-inbox", "Q1"])
        expect("inbox: with no G.M. at the desk, a manager asks as before, naming the question it filed", rc == 0 and "filed" in said, said)
        for who in ("GM-1", "FDR-1"):
            rc, said = quiet(board.edit_state, ["decide", "ask", "--by", who, "--question", f"{who}'s own question?"])
            expect(f"inbox: {who}'s own decide ask needs no inbox question", rc == 0, said)
        desk[0], filed = True, g["STATE"].read_bytes()
        g["STATE"].write_bytes(was)
        j = json.loads(quiet(board.brief, *board.build(write=False))[1])
        rc2, said2 = quiet(board.brief, *board.build(write=False), keys=["inbox"])
        j2 = json.loads(said2)
        expect("inbox: brief shows the inbox's open and escalated questions (key inbox), and --keys inbox knows it",
               [q["id"] for q in j["inbox"]["open"]] == ["Q1", "Q4", "Q5", "Q8"]
               and [q["id"] for q in j["inbox"]["escalated"]] == ["Q3", "Q6"]
               and j["inbox"]["open"][0]["holds"] == "G2" and j["inbox"]["gm_at_desk"] is True
               and set(j2) <= {"warnings", "inbox"} and "unknown_keys" not in j2 and j2["inbox"] == j["inbox"], said2)
        g["STATE"].write_bytes(filed)
        j3 = json.loads(quiet(board.brief, *board.build(write=False), keys=["inbox"])[1])["inbox"]
        st = json.loads(filed)  # then the decision naming Q4 is answered, the one naming Q5 withdrawn
        g["STATE"].write_text(json.dumps(dict(st, decisions=[dict(x, status={"Q4": "answered", "Q5": "withdrawn"}.get(x.get("inbox"), x.get("status"))) for x in st["decisions"]])), encoding="utf-8")
        j4, (rc, said) = json.loads(quiet(board.brief, *board.build(write=False), keys=["inbox"])[1])["inbox"], quiet(board.edit_state, ["decide", "ask", "--by", "GM-1", "--question", "Q?", "--from-inbox", "Q4"])
        expect("brief --keys inbox leaves out a question an open decision names (Q1, Q3 to Q6), shows again one whose decision is answered (Q4) "
               "or withdrawn (Q5); decide ask still refuses Q4", [q["id"] for q in j3["open"]] == ["Q8"] and j3["escalated"] == []
               and [q["id"] for q in j4["open"]] == ["Q4", "Q5", "Q8"] and rc == 3 and "Q4 is already filed as " in said, (j3, j4, said))
        g["STATE"].write_bytes(was)
        g["read_inbox"] = lambda: ({}, False)
        S1 = board.read_state()[0]
        attn = [t for _, grp, t, _ in board.attention(S1, {}, g["read_crew"](S1, now), {"seats": [], "queue": []}, now) if grp == "the user"]
        expect("an open decision is under Needs attention as 'waits on the user', with what needs it",
               any(t.startswith("D1 waits on the user (needed before M12): Ship the importer") for t in attn)
               and any(t.startswith("D2 waits on the user: Second question?") for t in attn), attn)
        j = json.loads(quiet(board.brief, *board.build(write=False))[1])
        expect("brief lists the open decisions in decisions_open, newest first",
               [d["id"] for d in j["decisions_open"]] == ["D2", "D1"] and j["decisions_open"][1]["needed_before"] == "M12",
               j.get("decisions_open"))
        rc, said = quiet(board.edit_state, ["decide", "answer", "D1", "--words", "After M12. Keep M12 small."])
        decs = {d["id"]: d for d in json.loads(g["STATE"].read_text(encoding="utf-8"))["decisions"]}
        expect("decide answer records the user's own words and the time",
               rc == 0 and decs["D1"]["status"] == "answered" and decs["D1"]["answer"] == "After M12. Keep M12 small."
               and board.parse_or_none(decs["D1"]["answered"]) is not None, decs["D1"])
        rc, said = quiet(board.edit_state, ["decide", "answer", "D1", "--words", "again"])
        expect("an answered decision is not answered twice", rc == 2 and "already answered" in said, said)
        rc, said = quiet(board.edit_state, ["decide", "withdraw", "D2", "--note", "the importer was dropped"])
        decs = {d["id"]: d for d in json.loads(g["STATE"].read_text(encoding="utf-8"))["decisions"]}
        expect("decide withdraw closes the question with its note",
               rc == 0 and decs["D2"]["status"] == "withdrawn" and decs["D2"]["note"] == "the importer was dropped", decs["D2"])
        rc, said = quiet(board.edit_state, ["decide", "ask", "--by", "FDR-1", "--question", "Third?"])
        rc, said = quiet(board.decide_list, [])
        expect("decide list prints the register newest first, with the answer and the open count",
               rc == 0 and said.splitlines()[0] == "3 decision(s), 1 open" and [l.split()[0] for l in said.splitlines()[1:]]
               == ["D3", "D2", "D1"] and "-> After M12. Keep M12 small." in said, said)
        rc, said = quiet(board.decide_list, ["--open"])
        expect("decide list --open prints only the open ones", rc == 0 and "D3 open" in said and "D1" not in said and "D2" not in said, said)
        expect("decide list refuses anything but --open", quiet(board.decide_list, ["--all"])[0] == 2)
        result, said = quiet(board.build)
        page = g["OUT"].read_text(encoding="utf-8")
        sect = page[page.find('<h2 id="decisions">'):page.find('<h2 id="research">')]
        expect("the page's Decisions section shows the open question, and folds the answered and withdrawn ones",
               "Third?" in sect and "2 answered or withdrawn" in sect and "After M12. Keep M12 small." in sect
               and "D3 waits on the user: Third?" in page, sect[:300])
        expect("the register's ids and statuses give no warning", not [w for w in result[3] if "ecision" in w], result[3])
        S2 = board.read_state()[0]
        S2["decisions"].append({"id": "D3", "question": "dup", "status": "maybe"})
        w = board.consistency(S2, {}, {"head": "?", "dirty": []}, now, g["read_crew"](S2, now))
        expect("a decision id used twice and a status the map does not know both warn",
               any("D3 is used more than once" in x for x in w) and any("'maybe'" in x for x in w), w)
        try:
            board.write_state({"decisions": ["D4"]}, tmp / "bad.json")
            err = None
        except ValueError as e:
            err = str(e)
        expect("write_state refuses a decision that is not an object, and writes nothing",
               err is not None and "state.decisions[0]" in err and not (tmp / "bad.json").exists(), err)
        expect("decide is held during a counted run like note (it is one of the edits)", "decide" in board.EDITS and "note" in board.EDITS)

        # the edits of every block: each form writes its own keys, a bad one is refused and writes nothing
        expect("every newer edit command is one of the edits held during a counted run, with a usage line per form",
               all(c in board.EDITS for c, _ in board.EDIT_FORMS) and all(set(o) <= set(board.EDIT_OPTS[c]) | set(board.EDIT_FLAGS.get(c, ()))
                                                              for (c, _), (o, _) in board.EDIT_FORMS.items()))
        rc, said = ed("log", "add", "--by", "MGR-1", "--title", "Block 1: the skeleton", "--done", "a | b", "--not-done", "c",
                      "--verdicts", "G1 PASS n=30 | G2 FAIL", "--commits", "abc1234,def5678", "--next", "block 2",
                      "--crew", "EMP-1 x (builder): done, 1.0 h")
        e = saved()["log"][0]
        expect("log add writes an entry at the top with the clock's date and time and the slot now",
               rc == 0 and e["title"] == "Block 1: the skeleton" and e["by"] == "MGR-1" and e["done"] == ["a", "b"]
               and e["not_done"] == ["c"] and e["verdicts"] == ["G1 PASS n=30", "G2 FAIL"]
               and e["commits"] == ["abc1234", "def5678"] and e["next"] == "block 2" and e["crew"] == ["EMP-1 x (builder): done, 1.0 h"]
               and bool(re.fullmatch(r"\d{4}-\d\d-\d\d", e["date"])) and bool(re.fullmatch(r"\d\d:\d\d", e["time"]))
               and e["slot"] in [s["id"] for s in board.default_slots()], said + str(e))
        crew_file = tmp / "crew.json"
        crew_file.write_text(json.dumps(["EMP-2 y (grader): done, 0.5 h"]), encoding="utf-8")
        rc, said = ed("log", "add", "--by", "MGR-1", "--title", "Block 2", "--crew-file", str(crew_file))
        expect("log add --crew-file reads the list office.py end-shift --out wrote",
               rc == 0 and saved()["log"][0]["crew"] == ["EMP-2 y (grader): done, 0.5 h"], said)
        held = board.held_argv(["log", "add", "--by", "MGR-1", "--title", "t", "--crew-file", str(crew_file)])
        expect("a held edit keeps the JSON of the file it was given, and applies from it",
               held[-1] == '["EMP-2 y (grader): done, 0.5 h"]' and ed(*held)[0] == 0
               and saved()["log"][0]["crew"] == ["EMP-2 y (grader): done, 0.5 h"], held)
        rc, said = ed("now", "--headline", "M1 in work", "--position", "block 2 of 5", "--tree", "abc1234")
        expect("now sets the headline, the position and the tree",
               rc == 0 and saved()["now"]["headline"] == "M1 in work" and saved()["now"]["tree"] == "abc1234", said)
        log_lines = "\x01aaa1111\ndocs/progress/state.json\n\x01bbb2222\nsrc/app/main.rs\n\x01ccc3333\nREADME.md"
        g["git"] = lambda *a: log_lines.replace("docs/progress/state.json", board.STATE_REL) if a[:1] == ("log",) else ""
        expect("now --tree auto is the last commit that is not only records", board.code_tip() == ("bbb2222", None), board.code_tip())
        rc, said = ed("now", "--tree", "auto")
        expect("... and writes it", rc == 0 and saved()["now"]["tree"] == "bbb2222", said)
        expect("... and a held `now --tree auto` keeps the commit it meant", board.held_argv(["now", "--tree", "auto"])[-1] == "bbb2222")
        g["git"] = lambda *args: ""
        day0 = "2030-01-12"
        rc, said = ed("rota", "set", "--date", day0, "--slot", "day", "--shift", "start", "--manager", "MGR-1",
                      "--ends", "15:00", "--note", "the user: 'run to three'")
        ent = saved()["rota"]["days"][0]
        expect("rota set writes the day's slot entry",
               rc == 0 and ent["date"] == day0 and ent["day"] == {"shift": "start", "manager": "MGR-1", "ends": "15:00",
                                                                 "note": "the user: 'run to three'"}, said + str(ent))
        rc, said = ed("rota", "set", "--date", day0, "--slot", "day", "--ends", "")
        expect("rota set updates the same entry; an empty --ends takes the key out",
               rc == 0 and len(saved()["rota"]["days"]) == 1 and "ends" not in saved()["rota"]["days"][0]["day"]
               and saved()["rota"]["days"][0]["day"]["manager"] == "MGR-1", said)
        rc, said = ed("rota", "slots", "--rr-min", "60")
        r1 = saved()["rota"]
        expect("rota slots writes each slot's window from its start and sets rr_since",
               rc == 0 and [s["rr"][:5] for s in r1["slots"]] == [s["start"] for s in r1["slots"]]
               and board.rr_window(r1, r1["slots"][0]["id"], dt.datetime.fromisoformat(f"{day0}T{r1['slots'][0]['start']}:00")
                             .astimezone().timestamp()) is not None and board.parse_or_none(r1.get("rr_since")) is not None, said)
        since = r1["rr_since"]
        rc, said = ed("rota", "slots")
        expect("... and a second run keeps rr_since and writes the profile's window",
               rc == 0 and saved()["rota"]["rr_since"] == since, said)
        blocks_json = json.dumps([{"time": "06:00-08:00", "title": "Q1: skeleton", "done_when": "it starts"},
                                  {"time": "08:00-10:00", "title": "Q2: the counted run", "done_when": "G1 graded"}])
        rc, said = ed("shift", "blocks", "--file", blocks_json)
        expect("shift blocks replaces the plan, every block pending",
               rc == 0 and [b["status"] for b in saved()["shift"]["blocks"]] == ["pending", "pending"], said)
        rc, said = ed("checkpoint", "add", "--lane", "G1", "--milestone", "M1", "--builder", "EMP-1", "--grader", "EMP-2", "--block", "2")
        s1 = saved()
        expect("checkpoint add writes the checkpoint, the block's checkpoint and the lane's row",
               rc == 0 and s1["checkpoints"][-1]["lane"] == "G1" and s1["checkpoints"][-1]["grader"] == "EMP-2"
               and s1["checkpoints"][-1]["shift"] == "start" and s1["shift"]["blocks"][1].get("checkpoint") == "G1"
               and s1["lanes"].get("G1") == "M1", said)
        refused("a grader who is the builder is refused (exit 3), nothing written", 3, ("independent",),
                "checkpoint", "set", "G1", "--grader", "EMP-1 again")
        rc, said = ed("checkpoint", "set", "G1", "--note", "prereg abc1234")
        expect("checkpoint set changes one field", rc == 0 and saved()["checkpoints"][-1]["note"] == "prereg abc1234", said)
        rc, said = ed("blocker", "add", "--what", "The signing key is not here", "--owner", "the user", "--needs", "D3")
        rc2, said2 = ed("blocker", "add", "--what", "Second blocker", "--owner", "EMP-1", "--shift", "start")
        bl = saved()["blockers"]
        expect("blocker add writes what, owner, needs and the shift it is tied to",
               rc == 0 and rc2 == 0 and bl[0]["needs"] == "D3" and "shift" not in bl[0] and bl[1]["shift"] == "start", said + said2)
        rc, said = ed("blocker", "rm", "the signing", "--note", "the user sent it", "--by", "MGR-1")
        s1 = saved()
        expect("blocker rm by the start of its text removes it and leaves a note",
               rc == 0 and [b["what"] for b in s1["blockers"]] == ["Second blocker"]
               and s1["notes"][0]["by"] == "MGR-1" and "the user sent it" in s1["notes"][0]["text"], said)
        ed("checklist", "add", "Read the hand-off")
        ed("checklist", "add", "--", "--no-build for employees")
        rc, said = ed("checklist", "done", "1")
        cl = saved()["checklist"]
        expect("checklist add and done: a ticked line keeps its text and the time",
               rc == 0 and board.check_item(cl[0])[0] == "Read the hand-off" and board.check_item(cl[0])[1] and cl[1] == "--no-build for employees", cl)
        rc, said = ed("checklist", "rm", "2")
        rc2, said2 = ed("checklist", "reset")
        expect("checklist rm and reset", rc == 0 and rc2 == 0 and saved()["checklist"] == ["Read the hand-off"], said + said2)
        rc, said = ed("shift", "set", "--crew-max", "6", "--heavy-ok", "yes", "--milestone", "M1", "--by", "MGR-1",
                      "--words", "six is fine, heavy too")
        sh = saved()["shift"]
        expect("shift set writes the user's numbers and appends the words to `when`",
               rc == 0 and sh["crew_max"] == 6 and sh["heavy_ok"] is True and sh["milestone"] == "M1"
               and "six is fine, heavy too" in sh["when"] and "MGR-1" in sh["when"], said + str(sh.get("when")))
        ed("block", "1", "done")
        refused("shift blocks is refused once a block is done (exit 3)", 3, (), "shift", "blocks", "--file", blocks_json)
        qfile = tmp / "next-shift.json"
        qfile.write_text(json.dumps({"id": "m2-store", "title": "M2 store", "crew_max": 3, "milestone": "M2",
                                     "blocks": [{"time": "06:00-08:00", "title": "Q1", "done_when": "x"}]}), encoding="utf-8")
        rc, said = ed("queue", "add", "--file", str(qfile))
        rc2, said2 = ed("queue", "add", "--file", json.dumps({"id": "m3-ship", "title": "M3 ship", "crew_max": 2,
                                                              "blocks": [{"title": "Q1"}]}), "--at", "1")
        expect("queue add appends, and --at puts a shift at its place",
               rc == 0 and rc2 == 0 and [q["id"] for q in saved()["queue"]] == ["m3-ship", "m2-store"], said + said2)
        rc, said = ed("queue", "move", "m2-store", "1")
        rc2, said2 = quiet(board.queue_list, [])
        expect("queue move and queue list", rc == 0 and [q["id"] for q in saved()["queue"]] == ["m2-store", "m3-ship"]
               and rc2 == 0 and "1. m2-store" in said2 and "2. m3-ship" in said2, said + said2)
        rc, said = ed("queue", "rm", "m3-ship", "--note", "folded into M2")
        expect("queue rm removes it and leaves a note", rc == 0 and [q["id"] for q in saved()["queue"]] == ["m2-store"]
               and "folded into M2" in saved()["notes"][0]["text"], said)
        # the G.M.'s badge id is taken as --by wherever the founder's is (the G.M. re-orders the queue)
        rc, said = ed("queue", "add", "--file", json.dumps({"id": "m4-gm", "title": "M4", "crew_max": 1, "blocks": [{"title": "Q1"}]}))
        rc2, said2 = ed("queue", "move", "m4-gm", "1")
        rc3, said3 = ed("queue", "rm", "m4-gm", "--note", "the G.M. folded it into M2", "--by", "GM-1")
        expect("queue add, move and rm take the G.M.'s badge id as --by, as they take the founder's",
               rc == 0 and rc2 == 0 and rc3 == 0 and [q["id"] for q in saved()["queue"]] == ["m2-store"]
               and saved()["notes"][0]["by"] == "GM-1" and "folded it into M2" in saved()["notes"][0]["text"], said + said2 + said3)
        rc, said = ed("note", "--by", "GM-1", "the G.M. re-ordered the queue")
        expect("note takes the G.M.'s badge id as --by", rc == 0 and saved()["notes"][0]["by"] == "GM-1", said)
        rc, said = ed("milestone", "set", "M1", "--status", "in-progress", "--title", "Skeleton")
        expect("milestone set --title adds a milestone the list lacks",
               rc == 0 and saved()["milestones"][-1] == {"id": "M1", "title": "Skeleton", "status": "in-progress", "lane": "",
                                                         "note": ""}, said)
        g["SERIES"] = tmp / "series"  # G1's series ends FAIL, PASS, VOID: its latest counted verdict is not PASS
        refused("milestone set done is refused (exit 3) while the checkpoint's lane has not passed, and says so", 3,
                ("G1 has VOID as its latest counted verdict", "PASS"), "milestone", "set", "M1", "--status", "done")
        refused("--force without the user's words is refused", 2, (), "milestone", "set", "M1", "--status", "done", "--force")
        rc, said = ed("milestone", "set", "M1", "--status", "done", "--force", "--words", "call it done, the VOID was the rig")
        m1 = saved()["milestones"][-1]
        expect("--force --words records the user's override",
               rc == 0 and m1["status"] == "done" and m1["forced"]["words"] == "call it done, the VOID was the rig"
               and m1["forced"]["verdict"] == "VOID" and m1["lane"] == "G1", said + str(m1))
        (tmp / "series" / "G1.json").write_text(json.dumps({"points": [{"run_id": "20300113-000000-0001", "verdict": "PASS"}]}),
                                                encoding="utf-8")
        rc, said = ed("milestone", "set", "M1", "--status", "done", "--note", "G1 passed")
        m1 = saved()["milestones"][-1]
        expect("milestone set done is taken once the lane's latest counted verdict is PASS; the override is dropped",
               rc == 0 and m1["status"] == "done" and "forced" not in m1 and m1["note"] == "G1 passed", said + str(m1))
        for what, argv in (("log add with no title", ["log", "add", "--by", "MGR-1"]),
                           ("log add with a commit that is not a hash", ["log", "add", "--by", "MGR-1", "--title", "t", "--commits", "HEAD"]),
                           ("log add with a verdict that names no verdict word", ["log", "add", "--by", "MGR-1", "--title", "t", "--verdicts", "G1 passed"]),
                           ("log add with an unknown slot", ["log", "add", "--by", "MGR-1", "--title", "t", "--slot", "noon"]),
                           ("now with nothing to set", ["now"]),
                           ("now with a tree that is not a hash", ["now", "--tree", "main"]),
                           ("rota set with a bad date", ["rota", "set", "--date", "2030-13-01", "--slot", "day", "--shift", "start"]),
                           ("rota set with an unknown slot", ["rota", "set", "--date", day0, "--slot", "noon", "--shift", "start"]),
                           ("rota set with an unknown shift", ["rota", "set", "--date", day0, "--slot", "day", "--shift", "nope"]),
                           ("rota set with an end that is not a time", ["rota", "set", "--date", day0, "--slot", "day", "--ends", "25:00"]),
                           ("rota slots with a window longer than a slot", ["rota", "slots", "--rr-min", "2000"]),
                           ("checkpoint add with no milestone", ["checkpoint", "add", "--lane", "G2"]),
                           ("checkpoint add for a lane that has one", ["checkpoint", "add", "--lane", "G1", "--milestone", "M1"]),
                           ("checkpoint set for an unknown lane", ["checkpoint", "set", "G9", "--note", "x"]),
                           ("blocker add with no owner", ["blocker", "add", "--what", "x"]),
                           ("blocker add needing an unknown decision", ["blocker", "add", "--what", "x", "--owner", "y", "--needs", "D99"]),
                           ("blocker rm with no note", ["blocker", "rm", "1"]),
                           ("checklist done past the end", ["checklist", "done", "9"]),
                           ("shift set of crew_max without the user's words", ["shift", "set", "--crew-max", "9", "--by", "MGR-1"]),
                           ("shift set with no --by", ["shift", "set", "--milestone", "M2"]),
                           ("queue add with an id already used", ["queue", "add", "--file", json.dumps(
                               {"id": "start", "title": "t", "crew_max": 1, "blocks": [{"title": "b"}]})]),
                           ("queue add with no crew_max", ["queue", "add", "--file", json.dumps(
                               {"id": "q9", "title": "t", "blocks": [{"title": "b"}]})]),
                           ("queue add with a block that has no title", ["queue", "add", "--file", json.dumps(
                               {"id": "q9", "title": "t", "crew_max": 1, "blocks": [{"time": "x"}]})]),
                           ("queue add from a file that is not there", ["queue", "add", "--file", str(tmp / "none.json")]),
                           ("queue rm with no note", ["queue", "rm", "m2-store"]),
                           ("milestone set for an unknown milestone with no title", ["milestone", "set", "M9", "--status", "planned"]),
                           ("milestone set with an unknown status", ["milestone", "set", "M1", "--status", "finished"]),
                           ("an option of another form (checklist add --note)", ["checklist", "add", "--note", "x", "y"]),
                           ("an unknown form (blocker close)", ["blocker", "close", "1"])):
            refused(f"{what} is refused (exit 2) and nothing is written", 2, (), *argv)
        _, err = trap(quiet, board.build)
        page = "" if err else g["OUT"].read_text(encoding="utf-8")
        expect("the page builds from a state the edit commands wrote: the ticked line, the log entry, the blocker",
               err is None and "Read the hand-off" in page and "Block 1: the skeleton" in page and "Second blocker" in page, err)
        g["SERIES"] = proj / "gym" / "series"

        # the freeze marker reads like a counted run in the queue, with no shared resource
        odir = tmp / "office-freeze"
        odir.mkdir()
        t_now = now.timestamp()
        expect("no freeze.json: the freeze is off", office.freeze_facts(odir, t_now) == board.FREEZE_OFF)
        (odir / "freeze.json").write_text(json.dumps({"by": "MGR-1", "why": "a counted run by hand", "lane": "G1",
                                                      "at": t_now - 600, "max_s": 3600}), encoding="utf-8")
        fz = office.freeze_facts(odir, t_now)
        expect("freeze.json: on, with who, why, the lane, since when and its limit; not stale inside the limit",
               fz == {"on": True, "by": "MGR-1", "why": "a counted run by hand", "lane": "G1", "at": t_now - 600,
                      "max_s": 3600, "stale": False}, fz)
        expect("a freeze past its max_s is stale", office.freeze_facts(odir, t_now + 7200)["stale"] is True)
        (odir / "freeze.json").write_text("{not json", encoding="utf-8")
        expect("a freeze.json that cannot be read is a freeze by unknown (the safe reading)",
               office.freeze_facts(odir, t_now)["on"] is True and office.freeze_facts(odir, t_now)["by"] == "unknown")
        office_fn = office.freeze_facts
        try:
            g["freeze_facts"] = keep["freeze_facts"]
            office.freeze_facts = lambda d=None, now=None: {"on": True, "by": "MGR-7", "why": "w", "lane": None,
                                                           "at": t_now, "max_s": 60, "stale": False}
            got = board.freeze_facts(t_now)
            expect("office.freeze_facts answers when the office has it, in the same shape",
                   got["on"] is True and got["by"] == "MGR-7" and set(got) == set(board.FREEZE_OFF), got)
            odd = []
            for bad in (None, lambda *a: 1 / 0, *(lambda *a, x=x: x for x in (
                    None, {}, "on", [], {"by": "MGR-7"}, {"on": None}, {"on": "no"}))):
                if bad:
                    office.freeze_facts = bad
                else:
                    del office.freeze_facts  # an office.py without it
                got, err = trap(board.freeze_facts, t_now)
                odd.append(isinstance(got, dict) and got.get("on") is True and got.get("by") == "unknown" and bool(got.get("why")))
            office.freeze_facts, dir_fn = office_fn, office.office_dir
            office.office_dir = lambda: 1 / 0
            odd.append(board.freeze_facts(t_now)["on"] is True)
            office.office_dir = dir_fn
            expect("an office.freeze_facts that is missing, raises or answers oddly is a freeze by unknown", all(odd), odd)
        finally:
            office.freeze_facts = office_fn
        g["freeze_facts"] = lambda now=None: fz
        j = json.loads(quiet(board.brief, *board.build(write=False))[1])
        expect("brief has `freeze` (the facts) while one is on, and Needs attention says who froze and why",
               j.get("freeze", {}).get("by") == "MGR-1" and any(a.startswith("[freeze] MGR-1 froze the main checkout")
                                                               and "a counted run by hand" in a for a in j["attention"]), j.get("attention"))
        g["freeze_facts"] = lambda now=None: {**fz, "stale": True}
        attn = [t for _, grp, t, _ in board.attention(board.read_state()[0], {}, g["read_crew"]({}, now), {"seats": [], "queue": []}, now)
                if grp == "freeze"]
        expect("a stale freeze says DEAD? and how to end it", len(attn) == 1 and "DEAD?" in attn[0] and "freeze off" in attn[0], attn)
        g["freeze_facts"] = lambda now=None: dict(board.FREEZE_OFF)
        expect("with no freeze, brief has no `freeze` key",
               "freeze" not in json.loads(quiet(board.brief, *board.build(write=False))[1]))
        why, dead = board.hold_why([{"id": "freeze", "text": board.freeze_text({**fz, "stale": True}), "dead": True, "freeze": True}])
        expect("a held edit under a dead freeze is told to end it with office.py freeze off, not force-release",
               dead and "freeze off" in why and "force-release" not in why and "frozen (MGR-1 froze" in why, why)
        why, dead = board.hold_why([{"id": "MGR-1-sweep", "text": "MGR-1-sweep", "dead": False},
                              {"id": "freeze", "text": board.freeze_text(fz), "dead": False, "freeze": True}])
        expect("a sweep and a freeze together are both named", not dead and "MGR-1-sweep" in why and "frozen" in why, why)
        # a marker whose numbers no clock can show is a freeze by "unknown"; no reader and no line raises on it
        odd_fz = []
        for body in (json.dumps({"by": "MGR-1", "at": t_now * 1000, "max_s": 600}), '{"by": "MGR-1", "at": 1e999}',
                     '{"by": "MGR-1", "at": %d, "max_s": 1e999}' % int(t_now), '{"by": "MGR-1", "at": [1], "max_s": true}'):
            (odir / "freeze.json").write_text(body, encoding="utf-8")
            try:
                got = office.freeze_facts(odir, t_now)
                odd_fz.append(got["on"] is True and got["by"] == "unknown" and got["at"] is None and bool(got["why"])
                              and board.freeze_text(got).startswith("unknown froze the main checkout: "))
            except Exception as e:
                odd_fz.append(f"{type(e).__name__}: {e}")
        expect("a freeze.json with `at` in milliseconds, 1e999, a max_s of 1e999 or a list is a freeze by unknown",
               odd_fz == [True] * 4, odd_fz)
        line, err = trap(board.freeze_text, {"on": True, "by": "MGR-1", "at": t_now * 1000, "max_s": float("inf"), "stale": True})
        expect("freeze_text guards every time it formats", line == "MGR-1 froze the main checkout (DEAD? it is past its limit)", err or line)

        # a milestone the list has keeps its lane: another --lane is refused without the user's words
        refused("milestone set --lane on an existing milestone is refused (exit 3), nothing written", 3, ("re-point",),
                "milestone", "set", "M1", "--status", "done", "--lane", "G7")
        rc, said = ed("milestone", "set", "M1", "--status", "planned", "--lane", "G7", "--force", "--words", "judge it on G7")
        m1 = saved()["milestones"][-1]
        expect("... and taken with --force --words: `forced` keeps the words and the lane it had",
               rc == 0 and m1["lane"] == "G7" and m1["forced"].get("lane_was") == "G1"
               and m1["forced"].get("words") == "judge it on G7", said + str(m1))

        # the roadmap's decisions and milestones: one numbering for decisions, and the state takes the milestones
        g["ROADMAP"].write_text("\n".join([
            "| M1 | Skeleton | APP-01 | First |", "| M8 | Polish: the last pass | APP-02 | After M1. Needs D7 |",
            "| D6 | Release channel | **Decided:** one channel | the user | — |",
            "| D7 | Storage format | Open: one file, or a folder | the user | M8 |"]) + "\n", encoding="utf-8")
        road_ms, road_decs = board.road_plan()
        expect("road_plan reads the roadmap's milestones and decisions",
               list(road_ms) == ["M1", "M8"] and road_ms["M8"]["title"] == "Polish: the last pass"
               and {k: d["state"] for k, d in road_decs.items()} == {"D6": "answered", "D7": "open"}, (road_ms, road_decs))
        w = board.road_warnings(saved())
        expect("the check names the milestone the state lacks, the open decision the register lacks and the open one with no "
               "row in the roadmap, each with its command", len(w) == 3 and "D3" in w[2] and "graph node add" in w[2] and "M8" in w[0] and "milestone sync" in w[0] and "M1," not in w[0]
               and "decide adopt D7" in w[1] and "D6" not in w[1], w)
        rc, said = ed("decide", "ask", "--by", "FDR-1", "--question", "After the roadmap's own?")
        expect("decide ask numbers after the roadmap's highest decision too", rc == 0 and said.startswith("D8 filed"), said)
        rc, said = ed("decide", "adopt", "D7", "--by", "MGR-1")
        d7 = saved()["decisions"][0]
        rc2, said2 = ed("decide", "adopt", "D7")
        rc3, said3 = ed("decide", "adopt", "D99")
        expect("decide adopt files the roadmap's decision under its id, once; an id the roadmap lacks is refused",
               rc == 0 and d7["id"] == "D7" and d7["question"] == "Storage format" and d7["status"] == "open"
               and d7["needed_before"] == "M8" and d7["by"] == "MGR-1" and rc2 == 2 and rc3 == 2, said + said2 + said3)
        ed("decide", "answer", "D7", "--words", "one file")
        w = board.road_warnings(saved())
        expect("the check says when the register and the roadmap disagree on an answer",
               any("disagree" in x and "D7" in x for x in w) and not any("decide adopt" in x for x in w), w)
        m_was = [m for m in saved()["milestones"]]
        rc, said = ed("milestone", "sync")
        m_now = saved()["milestones"]
        expect("milestone sync adds what the roadmap names and the state lacks, and changes nothing else",
               rc == 0 and "M8" in said and m_now[:len(m_was)] == m_was
               and m_now[len(m_was):] == [{"id": "M8", "title": "Polish: the last pass", "status": "planned", "lane": "", "note": ""}],
               said + str(m_now))
        rc, said = ed("milestone", "sync")
        expect("... and a second sync adds nothing", rc == 0 and "nothing to add" in said and saved()["milestones"] == m_now, said)
        # a planned milestone nothing has touched follows its roadmap row; --prune drops the ones the roadmap dropped
        g["ROADMAP"].write_text("\n".join([
            "| M1 | Skeleton | APP-01 | First |", "| M8 | Polish, renamed | APP-02 | After M1 |",
            "| D7 | Storage format, asked again | Open: one file | the user | M8 |"]) + "\n", encoding="utf-8")
        ed("milestone", "set", "M7", "--status", "planned", "--title", "Dropped")
        ed("milestone", "set", "M6", "--status", "planned", "--title", "Kept", "--note", "the user's own")
        rc, said = ed("milestone", "sync")
        by_id = {m["id"]: m for m in saved()["milestones"]}
        expect("milestone sync rewrites the title of an untouched planned milestone and names the ones --prune would drop",
               rc == 0 and by_id["M8"]["title"] == "Polish, renamed" and "M8 title" in said and "--prune" in said
               and by_id["M1"]["title"] == "Skeleton" and "M7" in by_id, said)
        rc, said = ed("milestone", "sync", "--prune")
        left = [m["id"] for m in saved()["milestones"]]
        expect("milestone sync --prune removes the planned, untouched one and keeps the one with a note",
               rc == 0 and "removed M7" in said and "M6 (it has a note)" in said and "M7" not in left and "M6" in left, said)
        expect("milestone_touched says why a milestone is not the roadmap's alone",
               [board.milestone_touched({"checkpoints": [{"milestone": "M2", "lane": "G2"}], "shift": {"milestone": "M3"},
                                   "log": [{"title": "Block 1: M4 started"}]}, m)
                for m in ({"id": "M1", "status": "done"}, {"id": "M2"}, {"id": "M3"}, {"id": "M4"}, {"id": "M5", "forced": {"at": "x"}},
                          {"id": "M40"})]
               == ["it is done", "it has a checkpoint", "a shift carries it", "the log names it", "it has a forced record", ""])
        rc, said = ed("decide", "adopt", "D7", "--refresh")
        expect("decide adopt --refresh leaves an entry a person settled in the register (exit 2)", rc == 2, said)
        ed("decide", "adopt", "D6")  # the roadmap above no longer names D6: adopt is refused, the register has none
        saved_decs = saved()["decisions"]
        g["STATE"].write_text(json.dumps({**saved(), "decisions": [
            {"id": "D6", "asked": "x", "by": "roadmap", "question": "Old", "status": "answered", "answer": "old", "from": "roadmap"},
            {"id": "D9", "asked": "x", "by": "roadmap", "question": "Old", "status": "open", "from": "roadmap"}] + saved_decs},
            ensure_ascii=False), encoding="utf-8")
        rc, said = ed("decide", "withdraw", "D6", "--note", "the old roadmap's")
        d6 = next(d for d in saved()["decisions"] if d["id"] == "D6")
        expect("decide withdraw takes an answered entry adopted from a roadmap that no longer names it",
               rc == 0 and d6["status"] == "withdrawn" and d6["note"] == "the old roadmap's", said)
        # the roadmap's own rows: a pipe inside a cell, and an id on two rows
        g["ROADMAP"].write_text("\n".join([
            "| M1 | Skeleton | APP-01 | First |", "| M1 | Skeleton again | APP-01 | First |",
            "| D7 | Storage format | Open: one file | the user | M1 |",
            "| D8 | Format: one file \\| a folder | Open: undecided | the user | M1 |",
            "| D7 | Storage format, twice | Open: still | the user | M1 |", "| D9 | too short |"]) + "\n", encoding="utf-8")
        w = board.road_shape_warnings()
        expect("the check names the decisions rows that were not read and the ids two rows carry",
               len(w) == 3 and "D9" in w[0] and "not read" in w[0] and "milestone row for M1" in w[1]
               and "decision row for D7" in w[2] and (("D8" in w[0]) != ("D8" in board.road_plan()[1])), w)
        expect("row_cells splits a row on the pipes that are not escaped",
               board.row_cells("| D8 | one file \\| a folder | Open | the user | M1 |") == ["D8", "one file | a folder", "Open", "the user", "M1"])
        flow_was = list(board._FLOW)
        board._FLOW[:] = [None]  # without flow.py the board reads the rows itself, the escaped pipe included
        try:
            own = board.road_plan()[1]
            expect("without flow.py the board's own reader takes the row with the escaped pipe",
                   own.get("D8", {}).get("what") == "Format: one file | a folder" and own["D7"]["state"] == "open", own)
        finally:
            board._FLOW[:] = flow_was
        expect("next_decision_id: the highest number's prefix plus one, as wide as it was written; D1 on an empty register",
               [board.next_decision_id(x) for x in (["D2", "D12", "D3"], ["D007", "D002"], [], ["D1", "x"])] == ["D13", "D008", "D1", "D2"])
        expect("the starter roadmap is known by its first line, and the check's roadmap lines are skipped for it",
               board.road_is_starter("<!-- STARTER: examples -->\n| M9 | x | y | z |\n") and not board.road_is_starter("# Roadmap\n")
               and board.road_warnings(saved()) != [] and (g["ROADMAP"].write_text("<!-- STARTER: x -->\n| M9 | Later | APP-01 | First |\n",
                                                                           encoding="utf-8") or True)
               and board.road_warnings(saved()) == [], board.road_warnings(saved()))
        g["ROADMAP"].unlink()

        # a held edit names its item by what it is, not by a number in a list that will have moved
        three_bl = {"blockers": [{"what": "alpha"}, {"what": "bravo"}, {"what": "charlie"}]}
        two_bl = {"blockers": [{"what": "bravo"}, {"what": "charlie"}]}
        rm2 = ["blocker", "rm", "2", "--note", "n"]
        ref, why = board.held_ref(rm2, three_bl, two_bl)
        expect("held_ref reads `blocker rm 2` against the written state and keeps the blocker's text",
               why is None and ref == {"kind": "blocker", "arg": 2, "key": "bravo"}, (ref, why))
        expect("replay_argv finds it again where it is now", board.replay_argv(rm2, ref, two_bl) == (["blocker", "rm", "1", "--note", "n"], None),
               board.replay_argv(rm2, ref, two_bl))
        expect("... and says so when it is gone, or when two items read the same",
               "gone" in str(board.replay_argv(rm2, ref, {"blockers": [{"what": "charlie"}]})[1])
               and "cannot be told" in str(board.replay_argv(rm2, ref, {"blockers": [{"what": "bravo"}, {"what": "bravo"}]})[1]))
        expect("ref_slot knows each form that takes a number",
               [board.ref_slot(a) for a in (["checklist", "done", "2"], ["block", "3", "done", "--note", "x"],
                                      ["checkpoint", "add", "--lane", "G1", "--block", "3"], ["queue", "move", "q3", "2"],
                                      ["queue", "add", "--file", "{}", "--at", "1"], ["note", "--by", "MGR-1", "2"])]
               == [("checklist", 2), ("block", 1), ("block", 5), ("queue", 3), ("queue-at", 5), None])
        os.environ["FOUNDRY_SWEEP_GUARD"] = "1"
        g["pending_file"] = lambda: tmp / "held-office" / "pending-state.jsonl"
        g["read_pending"] = keep["read_pending"]
        try:
            for what in ("alpha", "bravo"):
                ed("blocker", "add", "--what", what, "--owner", "EMP-1")
            names = [b["what"] for b in saved()["blockers"]]
            t_held = dt.datetime.now().astimezone()
            rcs = [quiet(board.hold_edit, ["blocker", "rm", str(n), "--note", "n"], t_held)[0] for n in (len(names) - 1, len(names))]
            again = quiet(board.hold_edit, ["blocker", "rm", str(len(names)), "--note", "n"], t_held)
            lines = board.read_pending()
            expect("two held blocker rm, each with an id and the text its number named; a third of the same one is refused",
                   rcs == [0, 0] and again[0] == 2 and "gone" in again[1] and [h["ref"]["key"] for h in lines] == ["alpha", "bravo"]
                   and len({h["id"] for h in lines}) == 2, (rcs, again, lines))
            n_done, said = quiet(board.apply_pending)
            s1 = saved()
            expect("the replay removes those two, writes the last id into `_applied` and empties the file",
                   n_done == 2 and [b["what"] for b in s1["blockers"]] == names[:-2] and s1.get("_applied") == lines[-1]["id"]
                   and not board.pending_file().exists(), said)
            board.write_pending(lines[-1:])  # as a run cut between the state's write and the file's would leave it
            n_done, said = quiet(board.apply_pending)
            expect("a held edit whose id the state already has is dropped, not applied again",
                   n_done == 0 and "not applied twice" in said and saved()["blockers"] == s1["blockers"]
                   and not board.pending_file().exists(), said)
        finally:
            g["read_pending"] = lambda: []
            os.environ.pop("FOUNDRY_SWEEP_GUARD", None)
        # a writing command in the main checkout warns while the check's marker is there; a worktree never does
        rw, mark = g.get("running_warning"), tmp / "running" / "out" / "check" / "RUNNING"
        mark.parent.mkdir(parents=True)
        mark.write_text("full\n", encoding="utf-8")
        os.environ.update(FOUNDRY_SWEEP_GUARD="1", FOUNDRY_COMMANDS_CHECK_RUNNING="out/check/RUNNING")
        said = rw(tmp / "running") if rw else None
        os.environ["FOUNDRY_SWEEP_GUARD"] = "0"
        in_wt = rw(tmp / "running") if rw else "absent"
        os.environ.pop("FOUNDRY_SWEEP_GUARD", None)
        os.environ.pop("FOUNDRY_COMMANDS_CHECK_RUNNING", None)
        mark.unlink()
        expect("board.py warns in the main checkout while out/check/RUNNING is there, and not in a worktree",
               "check is running" in str(said) and ": full" in str(said) and in_wt is None, (said, in_wt))

        # a stage's exit cell is read by flow.py's reader: short lists, runs, "every P0", the goal row
        fl = board.flow_tool()
        expect("flow.py loads beside board.py", fl is not None, board.FLOW_ERROR)
        if fl is not None:
            tier, goal = fl.TOP, fl.GOAL
            g["ROADMAP"].write_text("\n".join([
                "| **R0 Usable** | theme | APP-01, 03; DATA-01–02 (basic) | M1 | x |",
                f"| **{goal} Release** | goal | every {tier}; DOC-01, ZZ-09 | M3 | x |",
                f"| APP-01 | {tier} | Part | M1 | x |", f"| APP-02 | {tier} | Planned | M1 | x |",
                f"| APP-03 | {tier} | Decided | M1 | x |", f"| DATA-01 | {tier} | Open | M2 | x |",
                f"| DATA-02 | {tier} | Planned | M2 | x |", f"| DOC-01 | {board.TIERS[-1]} | Planned | M3 | x |"]) + "\n", encoding="utf-8")
            reqs_, stages_ = board.read_roadmap()
            by = {s["id"]: s for s in stages_}
            expect("a short list and a run with a remark are read ('APP-01, 03; DATA-01–02 (basic)')",
                   by.get("R0", {}).get("ids") == ["APP-01", "APP-03", "DATA-01", "DATA-02"] and by["R0"]["met"] == 1, by.get("R0"))
            want = [i for i, (p, _) in reqs_.items() if p == tier] + ["DOC-01", "ZZ-09"]
            expect("the goal row is a stage: every first-tier ID, the IDs beside it, and an ID with no row kept as missing",
                   by.get(goal, {}).get("ids") == list(dict.fromkeys(want)) and by[goal]["counts"]["missing"] == 1
                   and [s["id"] for s in stages_] == ["R0", goal], by.get(goal))
            w = board.consistency(board.read_state()[0], {}, {"head": "?", "dirty": []}, now, g["read_crew"]({}, now))
            expect("an exit ID with no requirement row still warns", any("names ZZ-09" in x for x in w), w)
            ref = fl.parse_roadmap(g["ROADMAP"].read_text(encoding="utf-8"))[1]
            expect("the board's exit IDs are flow.py's (plus the missing ones)",
                   set(by) == set(ref) and all([i for i in by[k]["ids"] if i in reqs_] == ref[k]["ids"] for k in by), ref)
            g["ROADMAP"].unlink()

        # printed commands are relative to the checkout unless the profile asks for the host's paths
        if not board.P.get("board.absolute_commands", False) and not Path(board.P.rel("tools")).is_absolute():
            expect("the map's command lines are relative to the checkout",
                   board.BOARD.endswith(f"{board.P.rel('tools').rstrip('/')}/board.py") and board.P.main.as_posix() not in board.BOARD
                   and (bool(board.P.get("commands.python")) or board.BOARD.startswith("python ")), board.BOARD)
            expect("... on the page and in the check's hints too",
                   board.P.tool("board.py") not in page and f"{board.esc(board.BOARD)} check" in page, board.BOARD)
        # a folder in the map's place makes the real os.replace fail on any host
        doors = {k: g[k] for k in ("counted_holds", "worktree_write_refusal", "apply_pending")}
        g["counted_holds"], g["worktree_write_refusal"], g["apply_pending"] = (lambda: []), (lambda *a: None), (lambda: 0)
        sleep_was, slept, frees = time.sleep, [], [0]

        def fake_sleep(s):
            if s < 0.1:  # Windows: foundry_profile.replace_file's own quick tries inside each of the map's
                return
            slept.append(s)
            if len(slept) == frees[0]:
                g["OUT"].rmdir()
        time.sleep = fake_sleep
        try:
            g["OUT"].unlink()
            g["OUT"].mkdir()
            ed("queue", "add", "--file", json.dumps({"id": "j206", "title": "t", "crew_max": 1, "blocks": [{"title": "b"}]}))
            res, err = trap(quiet, board.main, ["board.py", "queue", "rm", "j206", "--note", "n"])
            rc, said = res or (None, "")
            expect("queue rm with the map's file blocked: 3 waits, exit 0, one sentence, the state saved, no temporary "
                   "file left", err is None and rc == 0 and len(slept) == 3 and said.count("the state is saved") == 1
                   and "wrote " not in said and "j206" not in [q["id"] for q in saved()["queue"]]
                   and sorted(p.name for p in g["OUT"].parent.iterdir()) == ["progress", "progress-map.html"], f"{err} {rc} {said}")
            got = {c: trap(quiet, board.main, ["board.py", c]) for c in ("build", "check", "open")}
            expect("build and open exit 1 when the map is not drawn, and check says it was not rebuilt",
                   not any(e for _, e in got.values()) and got["build"][0][0] == got["open"][0][0] == 1
                   and "(not rebuilt)" in got["check"][0][1], got)
            slept.clear()
            frees[0] = 2  # the file comes free during the second wait
            res, err = trap(quiet, board.main, ["board.py", "note", "--by", "MGR-1", "j206 note"])
            expect("the map is drawn once the file comes free", err is None and res[0] == 0 and "wrote " in res[1]
                   and len(slept) == 2 and "j206 note" in g["OUT"].read_text(encoding="utf-8"), f"{err} {res}")
        finally:
            time.sleep = sleep_was
            g.update(doors)
        expect("the selftest's project folder holds only its state and its map",
               sorted(p.name for p in proj.rglob("*") if p.is_file()) == ["progress-map.html", "state.json"],
               str(sorted(p.name for p in proj.rglob("*"))))
    finally:
        g.update(keep)
        shutil.rmtree(tmp, ignore_errors=True)

    # a linked worktree's writing command is refused when it would write the map's files inside that worktree
    wt, mc = Path("/x/main/.claude/worktrees/agent-1"), Path("/x/main")
    in_wt = (wt / "docs" / "progress" / "state.json", wt / "docs" / "progress-map.html")
    why = board.worktree_write_refusal("fail", wt, mc, in_wt)
    expect("a worktree's board.py fail that would write its own state.json and map is refused, both named",
           bool(why) and "docs/progress/state.json and docs/progress-map.html" in why and "office.py fail" in why, why)
    expect("the main checkout writes its map", board.worktree_write_refusal("note", mc, mc,
           (mc / "docs" / "progress" / "state.json", mc / "docs" / "progress-map.html")) is None)
    expect("a worktree run whose targets are scratch copies outside it (the guard test's) is not refused",
           board.worktree_write_refusal("build", wt, mc, (Path("/tmp/s/state.json"), Path("/tmp/s/map.html"))) is None)
    why = board.worktree_write_refusal("build", wt, mc, (Path("/tmp/s/state.json"), wt / "docs" / "progress-map.html"))
    expect("one target inside the worktree is enough to refuse, and only it is named",
           bool(why) and "would write docs/progress-map.html here" in why, why)

    # build, check and open write only the map, so their worktree run with only FOUNDRY_PATHS_MAP moved to scratch is
    # not refused, and a refusal names the map alone; init, promote and the edit forms still name both
    st_wt, scratch_out = wt / "docs" / "progress" / "state.json", Path("/tmp/s/map.html")
    os.environ["FOUNDRY_SWEEP_GUARD"] = "1"  # a counted checkout's build replays held edits into STATE
    why = board.worktree_write_refusal("build", wt, mc, board.write_targets("build", st_wt, scratch_out))
    expect("with FOUNDRY_SWEEP_GUARD=1 a worktree's board.py build counts state.json and stays refused",
           bool(why) and "would write docs/progress/state.json here" in why, why)
    os.environ["FOUNDRY_SWEEP_GUARD"] = "0"  # the cases below are a worktree's, wherever the selftest runs
    for c in ("build", "check", "open"):
        expect(f"a worktree's board.py {c} with only the map moved to scratch is not refused",
               board.worktree_write_refusal(c, wt, mc, board.write_targets(c, st_wt, scratch_out)) is None,
               str(board.write_targets(c, st_wt, scratch_out)))
    why = board.worktree_write_refusal("build", wt, mc, board.write_targets("build", st_wt, wt / "docs" / "progress-map.html"))
    expect("a worktree's board.py build refusal names only the map, not state.json",
           bool(why) and "would write docs/progress-map.html here" in why and "state.json" not in why.split("here")[0], why)
    for c in ("note", "fail", "promote", "init", "decide"):
        why = board.worktree_write_refusal(c, wt, mc, board.write_targets(c, st_wt, scratch_out))
        expect(f"a worktree's board.py {c} still writes state.json, so it stays refused with the map moved",
               bool(why) and "would write docs/progress/state.json here" in why, why)
    g["LANE_NAME"] = lane_was

    # a scratch repository as the main checkout; brief's warnings name both branches first, only when they differ
    for k in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR", "GIT_PREFIX", "FOUNDRY_MAIN_BRANCH"):
        os.environ.pop(k, None)
    t3 = Path(tempfile.mkdtemp(prefix="board-selftest-t3-")).resolve()
    try:
        genv = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
                "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid"}
        for args in (["init", "-q", "-b", "shift-b"], ["commit", "-q", "--allow-empty", "-m", "s"]):
            subprocess.run(["git", *args], cwd=t3, env=genv, capture_output=True, timeout=60)
        same = board.brief_warnings(["w1"], t3, "shift-b")
        subprocess.run(["git", "switch", "-q", "-c", "other-b"], cwd=t3, env=genv, capture_output=True, timeout=60)
        off = board.brief_warnings(["w1"], t3, "shift-b")
        head = subprocess.run(["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=t3, capture_output=True, text=True,
                              timeout=60).stdout.strip()
        expect("brief's warnings are unchanged with the main checkout on the shift's branch", same == ["w1"], str(same))
        expect("brief's first warning names both branches when the main checkout is off the shift's branch, and "
               "switches nothing", len(off) == 2 and off[1] == "w1" and off[0].startswith("WARNING:")
               and "on other-b" in off[0] and "shift's branch shift-b" in off[0] and head == "other-b", str(off))
        # a profile naming no main_branch: no guess at "main", so no warning on other-b
        (t3 / "bare.toml").write_text('project = "T3"\n', encoding="utf-8")
        os.environ["FOUNDRY_PROFILE"] = str(t3 / "bare.toml")
        unnamed = board.brief_warnings(["w1"], t3)
        expect("with no main_branch named in the profile brief's warnings add none (no guess at 'main')",
               unnamed == ["w1"], str(unnamed))
    finally:
        shutil.rmtree(t3, ignore_errors=True)

    # every case runs before the ok/FAIL lines print, so a failing one is named
    src = inspect.getsource(selftest)
    tail = src[src.rfind("cases.report("):]
    expect("no selftest case sits after the ok/FAIL print loops (a failure there would print no FAIL line)",
           "expect(" not in tail, tail[:200])
    return cases.report()


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # a console may default to a legacy code page
    sys.exit(selftest())
