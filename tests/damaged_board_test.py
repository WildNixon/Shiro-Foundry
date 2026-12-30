#!/usr/bin/env python3
"""tools/board.py on damaged input: `python tests/damaged_board_test.py`.

A state, a roadmap or a gym file typed by hand, cut short or saved in another encoding. The cases:

  1. fuzz: each node of a state that uses every key is replaced by null, 5, "zz", [] and {}; no reading command and
     no edit raises or falls through to main's last handler, no reading command changes the file, and no edit
     changes or drops the damaged part it was not asked to change;
  2. an edit never writes what a later build cannot read (`shift blocks --file`, `queue add --file`, write_state), and
     damage already in the file neither stops an unrelated edit nor is repaired by it;
  3. gym files: an empty contract, points that are null, a time that is text, a series that is not JSON: one lane's
     warning, the other lanes drawn, and an older PASS never stands in for a newest run that cannot be read;
  4. a state and a roadmap that are not UTF-8: one line each, and no edit that needs the roadmap goes on without it;
  5. main's last handler: one line that names a file, exit 2; the traceback with FOUNDRY_DEBUG=1;
  6. one command reads the roadmap and each series file once; the page shows the latest entries and links the rest;
     `check --no-build` writes nothing, under .git either.

It runs in one process: board is imported once, on a scratch project in a temp folder, and its commands are called
through board.main. Nothing is written outside that folder.
"""
import contextlib
import copy
import io
import json
import os
import subprocess
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
FAILS, OK = [], 0
BAD = (None, 5, "zz", [], {})


def check(name, cond, got=None):
    global OK
    if cond:
        OK += 1
    else:
        FAILS.append(name)
        print(f"FAIL {name}" + (f": {str(got)[-1500:]}" if got is not None else ""))


STATE = {
    "updated": "2030-01-10T12:00:00+00:00",
    "now": {"headline": "M1 in work", "position": "block 1", "tree": "abc1234", "plan_file": "state.json"},
    "shift": {"id": "s1", "title": "First", "when": "today", "crew_max": 3, "heavy_ok": False, "milestone": "M1",
              "before_start": ["read the map"],
              "blocks": [{"time": "06:00-07:00", "title": "Prereg", "done_when": "pinned", "status": "done", "note": "n"},
                         {"time": "1h", "title": "Run", "done_when": "a verdict", "status": "pending", "checkpoint": "G1"}]},
    "queue": [{"id": "s2", "title": "Second", "when": "later", "crew_max": 2, "heavy_ok": True, "milestone": "M2",
               "before_start": ["ask"], "blockers": [{"what": "a phone", "owner": "the user"}],
               "blocks": [{"time": "2h", "title": "Store", "done_when": "it stores", "status": "pending"}]}],
    "blockers": [{"what": "the key", "owner": "the user", "needs": "D1", "fallback": "none", "shift": "s1", "at": "x"}],
    "checklist": ["is the VM up", {"text": "read the review", "done": "2030-01-10T11:00+00:00"}],
    "log": [{"date": "2030-01-10", "time": "11:00", "slot": "day", "title": "Started", "by": "MGR-1", "done": ["a"],
             "not_done": ["b"], "verdicts": ["G1 PASS"], "commits": ["abc1234"], "next": "go on", "crew": ["EMP-1 x"]}],
    "milestones": [{"id": "M1", "title": "Skeleton", "status": "in-progress", "lane": "G1", "note": "half"},
                   {"id": "M2", "title": "Store", "status": "done", "lane": "G2", "note": "",
                    "forced": {"at": "2030-01-09", "words": "take it", "lane": "G2", "verdict": "FAIL"}}],
    "phases": [{"id": "P1", "title": "Phase one", "status": "planned", "lane": "G1", "milestone": "M1", "note": "n"}],
    "side_tracks": [{"id": "S1", "title": "Side", "status": "planned", "note": "n", "lanes": ["G1"]}],
    "lanes": {"G1": "M1", "G2": "M2"},
    "rota": {"slots": [{"id": "day", "start": "06:00", "rr": "06:00-07:30"}, {"id": "night", "start": "18:00", "rr": "18:00-19:00"}],
             "rr_since": "2030-01-01T00:00+00:00",
             "days": [{"date": "TODAY", "day": {"shift": "s1", "manager": "MGR-1", "ends": "17:00", "note": "n"},
                       "night": {"shift": "s1", "manager": "MGR-2"}}]},
    "checkpoints": [{"lane": "G1", "milestone": "M1", "shift": "s1", "builder": "EMP-1", "grader": "EMP-2", "set_at": "x", "note": "n"}],
    "failures": [{"id": "F001", "at": "2030-01-09", "lane": "G2", "run_id": None, "verdict": "FAIL", "what": "it fails often",
                  "plan": "", "owner": "EMP-1", "status": "open", "from": ["R1"], "shift": "s1"},
                 {"id": "F002", "at": "2030-01-09", "lane": None, "what": "it failed once", "status": "fixed", "note": "n",
                  "closed": "2030-01-09", "commit": "abc1234", "from": "R2"}],
    "notes": [{"at": "2030-01-10T11:00+00:00", "by": "MGR-1", "text": "a note"}],
    "research_review": [{"id": "RR001", "date": "2030-01-10", "slot": "day", "kind": "review", "by": "TMP-1", "topic": "t",
                         "findings": ["f"], "actions": ["a"], "report": "docs/r.md", "commit": "abc1234"}],
    "usage": {"stop": 80, "reset": "2030-01-14T01:00+00:00", "points": [{"at": "2030-01-10T10:00+00:00", "weekly": 12}]},
    "decisions": [{"id": "D1", "asked": "2030-01-10T10:00+00:00", "by": "FDR-1", "question": "Which?", "options": ["a", "b"],
                   "recommend": "a", "needed_before": "M2", "status": "open", "answer": "", "answered": "", "brief": "docs/d.md",
                   "inbox": "Q1"},
                  {"id": "D2", "question": "Old?", "status": "withdrawn", "note": "gone", "withdrawn": "x"}],
    "rules": ["be plain"], "tooling_known": ["a bug"], "_applied": "x", "own_key": {"kept": [1, None]},
}
ROADMAP = """# Road

| ID | P | Status | Where | Note |
|---|---|---|---|---|
| APP-01 | P0 | PASS | G1 | G1 PASS 20300110-100000-aaaa |
| APP-02 | P0 | Planned | G2 | |

| Stage | Theme | Exit |
|---|---|---|
| **R0 Boots** | it runs | APP-01, APP-02 |

| Milestone | Theme | Lane | Exit |
|---|---|---|---|
| M1 | Skeleton | G1 | APP-01 |
| M2 | Store | G2 | APP-02 |
"""
READS = (["check", "--no-build"], ["build"], ["brief", "--full"], ["brief"], ["decide", "list"], ["queue", "list"])


def edits(tmp):
    """One of each edit command, none of which is asked to change what the fuzz damages but the ones that say so."""
    blocks, shift = tmp / "blocks.json", tmp / "shift.json"
    blocks.write_text(json.dumps([{"title": "New", "time": "1h"}]), encoding="utf-8")
    shift.write_text(json.dumps({"id": "s9", "title": "Ninth", "crew_max": 1, "blocks": [{"title": "b"}]}), encoding="utf-8")
    return (["note", "--by", "MGR-1", "hello"], ["usage", "20"], ["usage", "20", "--reset", "2031-01-14T01:00+00:00"],
            ["block", "2", "done", "--note", "x"], ["fail", "--what", "the importer drops a row"],
            ["fail", "set", "F001", "--status", "fixed", "--note", "why"],
            ["rr", "--kind", "review", "--by", "TMP-1", "--topic", "t"],
            ["decide", "ask", "--by", "FDR-1", "--question", "What?"], ["decide", "answer", "D1", "--words", "a"],
            ["log", "add", "--by", "MGR-1", "--title", "t"], ["now", "--headline", "h"],
            ["rota", "set", "--date", "TODAY", "--slot", "day", "--note", "n"], ["rota", "slots"],
            ["checkpoint", "add", "--lane", "G3", "--milestone", "M1", "--block", "2"], ["checkpoint", "set", "G1", "--note", "n"],
            ["blocker", "add", "--what", "w", "--owner", "me"], ["blocker", "rm", "1", "--note", "n"],
            ["checklist", "add", "x"], ["checklist", "done", "1"], ["checklist", "reset"],
            ["shift", "set", "--when", "w", "--by", "MGR-1"], ["shift", "blocks", "--file", str(blocks)],
            ["queue", "add", "--file", str(shift)], ["queue", "move", "s2", "1"], ["queue", "rm", "s2", "--note", "n"],
            ["milestone", "set", "M1", "--status", "partial"], ["milestone", "sync", "--prune"], ["promote"])


def nodes(v, path=()):
    """The path of every node under v."""
    for k, x in (v.items() if isinstance(v, dict) else enumerate(v) if isinstance(v, list) else ()):
        yield (*path, k)
        yield from nodes(x, (*path, k))


def swapped(state, path, bad):
    out = copy.deepcopy(state)
    at = out
    for k in path[:-1]:
        at = at[k]
    at[path[-1]] = copy.deepcopy(bad)
    return out


def main():
    with tempfile.TemporaryDirectory(prefix="foundry-damaged-") as td:
        tmp = Path(td).resolve()
        root = tmp / "proj"
        root.mkdir()
        # only what a process needs: no FOUNDRY_ or GIT_ setting of the caller's, and the office looks through the
        # whole environment at every call, of which this test makes many thousands
        for k in [k for k in os.environ if k.upper() not in ("PATH", "SYSTEMROOT", "COMSPEC", "PATHEXT", "TEMP", "TMP", "TMPDIR", "HOME", "USERPROFILE")]:
            del os.environ[k]
        os.environ.update(FOUNDRY_ROOT=str(root), FOUNDRY_MAIN=str(root), FOUNDRY_PATHS_OFFICE=str(tmp / "office"),
                          GIT_CEILING_DIRECTORIES=str(tmp), GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
        sys.dont_write_bytecode = True
        sys.path.insert(0, str(REPO / "tools"))
        import board
        run_cases(board, tmp, root)
    print(f"damaged board: {OK} ok, {len(FAILS)} failed")
    return 1 if FAILS else 0


def run_cases(board, tmp, root):
    state_file, page = board.STATE, board.OUT
    today = f"{time.strftime('%Y-%m-%d')}"
    good = json.loads(json.dumps(STATE).replace("TODAY", today))
    now = time.time()
    series = board.SERIES
    for d in (state_file.parent, series, board.PREREG, board.CONTRACTS):
        d.mkdir(parents=True, exist_ok=True)

    def put(state):
        state_file.write_text(json.dumps(state), encoding="utf-8")

    def disk():
        return json.loads(state_file.read_text(encoding="utf-8"))

    def run(*argv):
        """(exit code, all it printed, the exception it let out or None)."""
        out = io.StringIO()
        try:
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                rc = board.main(["board.py", *argv])
            return rc, out.getvalue(), None
        except SystemExit as e:
            return 1, out.getvalue() + str(e), None
        except Exception as e:  # what the command line would print as a traceback
            return None, out.getvalue(), e

    def fell(res):
        return res[2] is not None or "stopped:" in res[1]

    def lane_file(name, points, **more):
        (series / f"{name}.json").write_text(json.dumps({"points": points, **more}), encoding="utf-8")

    board.ROADMAP.parent.mkdir(parents=True, exist_ok=True)
    board.ROADMAP.write_text(ROADMAP, encoding="utf-8")
    (board.PREREG / "G1.json").write_text("{}", encoding="utf-8")
    lane_file("G1", [{"run_id": "20300110-100000-aaaa", "verdict": "PASS", "n": 5, "ts": now - 7200}], meta={"grader": "EMP-2"})
    lane_file("G2", [{"run_id": "20300110-110000-bbbb", "verdict": "FAIL", "n": 5, "ts": now - 3600}])
    real_git, board.git = board.git, lambda *a: ""  # the fuzz runs thousands of commands; case 6 uses git itself

    # 0. the whole state is well formed, so every finding below comes from the damage put into it
    put(good)
    rc, out, err = run("check", "--no-build")
    check("the representative state has nothing the schema objects to", err is None and "cannot be read as they stand" not in out, out)
    check("... and a view of it is that state", {k: v for k, v in board.read_state()[0].items() if k != "_damage"} == good)
    every = [["note", "--by", "MGR-1", "hello"], *edits(tmp)]
    for argv in every:
        put(good)
        res = run(*[a.replace("TODAY", today) for a in argv])
        # on this state promote is refused (a block is pending) and so is a new plan (a block is done); the rest is written
        want = {"promote": 2, "blocks": 3}.get(argv[1] if argv[0] == "shift" else argv[0], 0)
        check(f"on the sound state `{' '.join(argv[:3])}` works", not fell(res) and res[0] == want, res)

    # 1. the fuzz
    fell_down, changed, lost, n = [], [], [], 0
    paths = list(nodes(good))
    for i, path in enumerate(paths):
        for bad in BAD:
            st = swapped(good, path, bad)
            text = json.dumps(st)
            state_file.write_text(text, encoding="utf-8")
            # what main does for each command, from one build
            out, what = io.StringIO(), "build"
            try:
                with contextlib.redirect_stdout(out):
                    result = board.build()
                    for what, call in (("check", lambda: board.check(*result)), ("brief", lambda: board.brief(*result)),
                                       ("brief --full", lambda: board.brief(*result, full=True)),
                                       ("decide list", lambda: board.decide_list([])), ("queue list", lambda: board.queue_list([]))):
                        call()
                        n += 1
            except (Exception, SystemExit) as e:
                fell_down.append((path, bad, what, f"{type(e).__name__}: {e}"))
            if state_file.read_text(encoding="utf-8") != text:
                changed.append((path, bad))
    check(f"no reading command stops on any of {len(paths)} nodes damaged five ways ({n} runs)", not fell_down,
          f"{len(fell_down)}: {fell_down[:5]}")
    check("... and none changes the state file", not changed, changed[:5])

    # the edits: every one on the damaged lists and objects of the top level, and on a deeper node one in 23, by turns
    all_edits = [[a.replace("TODAY", today) for a in argv] for argv in edits(tmp)]
    board_render, board.render = board.render, lambda *a: ""  # the reading runs above drew the page for each of these
    fell_down, n = [], 0
    for i, path in enumerate(paths):
        for j, bad in enumerate(BAD):
            st = swapped(good, path, bad)
            marks = board.damage_marks(st)
            for k, argv in enumerate(all_edits):
                if len(path) > 1 and (i + 2 * j + k) % 23:
                    continue
                put(st)
                n += 1
                res = run(*argv)
                after = disk()
                if fell(res):
                    fell_down.append((path, bad, argv, res))
                if res[0] and argv != ["promote"] and after != st:
                    lost.append(("refused, and the file changed", path, bad, argv))
                if board.damage_marks(after) - marks:
                    lost.append(("the edit wrote new damage", path, bad, argv))
                # a whole key that was damaged is still there as it was, whatever the edit did elsewhere
                # (a null held nothing: `rota set` may start the rota there)
                if marks and bad is not None and len(path) == 1 and path[0] != "updated" and after.get(path[0]) != bad:
                    lost.append(("the damaged key was written over", path, bad, argv))
    board.render = board_render
    check(f"no edit stops on a damaged state ({n} runs)", not fell_down,
          f"{len(fell_down)}: {[(p, b, a, r[1][-200:], r[2]) for p, b, a, r in fell_down[:5]]}")
    check("a refused edit writes nothing, no edit adds damage, and none writes over a damaged key", not lost, f"{len(lost)}: {lost[:5]}")

    # 2. what an edit may write, and what it leaves alone
    for what, block in (("a time that is a number", {"title": "b", "time": 5}), ("a done_when that is a list", {"title": "b", "done_when": ["x"]}),
                        ("a title that is a number", {"title": 5}), ("a checkpoint that is an object", {"title": "b", "checkpoint": {}})):
        st = copy.deepcopy(good)
        st["shift"]["blocks"] = [{"title": "Prereg", "status": "pending"}]
        put(st)
        res = run("shift", "blocks", "--file", json.dumps([block]))
        check(f"shift blocks --file refuses {what}, naming it, and writes nothing", res[0] == 2 and "--file[0]." in res[1] and disk() == st, res)
        res = run("queue", "add", "--file", json.dumps({"id": "s9", "title": "t", "crew_max": 1, "blocks": [block]}))
        check(f"queue add --file refuses {what}", res[0] == 2 and "blocks[0]." in res[1] and disk() == st, res)
    for key, v in (("before_start", 5), ("blockers", ["a phone"]), ("milestone", {}), ("when", 5), ("heavy_ok", "no")):
        res = run("queue", "add", "--file", json.dumps({"id": "s9", "title": "t", "crew_max": 1, "blocks": [{"title": "b"}], key: v}))
        check(f"queue add --file refuses {key} {v!r}", res[0] == 2 and key in res[1] and disk() == st, res)

    st = copy.deepcopy(good)
    st["failures"].insert(0, "typed by hand")
    st["notes"].append("bare")
    st["shift"]["blocks"][0]["time"] = 5
    put(st)
    rc, out, _ = run("fail", "--what", "the importer drops a row")
    after = disk()
    check("an edit on a state with damage elsewhere is written, and every damaged part is kept as it was",
          rc == 0 and after["failures"][:3] == st["failures"] and after["failures"][3]["id"] == "F003"
          and after["notes"] == st["notes"] and after["shift"] == st["shift"], (rc, out))
    check("... and the build names each part", all(x in out for x in ("state.failures[0]", "state.notes[1]", "state.shift.blocks[0].time is a number (5)")), out)
    text = page.read_text(encoding="utf-8")
    check("... and shows the stray texts instead of hiding them", "typed by hand" in text and "bare" in text)
    put({**good, "blockers": ["a bare text", {"what": "second", "owner": "me"}]})
    rc, out, _ = run("check", "--no-build")
    check("a list with a damaged item keeps its numbers in the check", out.find("- a bare text") < out.find("- second") and "- a bare text" in out, out)
    rc, out, _ = run("blocker", "rm", "2", "--note", "done")
    check("... so the number an edit names is the item it takes", rc == 0 and disk()["blockers"] == ["a bare text"], out)
    st = {**good, "notes": "a page of notes"}
    put(st)
    rc, out, _ = run("blocker", "rm", "1", "--note", "done")
    check("an item is not removed while the notes that would keep it cannot be written", rc == 2 and "state.notes" in out and disk() == st, out)
    st = copy.deepcopy(good)
    del st["shift"]["id"]
    st["shift"]["blocks"] = [{"title": "b", "status": "done"}]
    st["blockers"] = [{"what": "standing", "owner": "me"}]
    put(st)
    rc, out, _ = run("promote")
    check("promote keeps the standing blockers when the finished shift has no id", rc == 0 and "standing" in [b["what"] for b in disk()["blockers"]], out)
    st["queue"] = [{"id": "s2"}]
    put(st)
    rc, out, _ = run("promote")
    check("promote refuses a queued shift with no title and no blocks, and writes nothing", rc == 2 and "no title and no blocks" in out and disk() == st, out)

    def refusal(fn, *a):
        try:
            fn(*a)
        except ValueError as e:
            return str(e)
        return ""
    put(good)
    before = state_file.read_bytes()
    said = refusal(board.write_state, swapped(good, ("shift", "blocks", 0, "time"), 5))
    check("write_state refuses a state the next build cannot read", "state.shift.blocks[0].time" in said and state_file.read_bytes() == before, said)
    put(swapped(good, ("own_key",), 5))
    st = swapped(good, ("milestones", 0, "note"), 5)
    put(st)
    st["notes"].insert(0, {"at": "a", "by": "b", "text": "c"})
    check("... and takes one whose damage the file already had", refusal(board.write_state, st) == "" and disk() == st)
    view = board.read_state()[0]
    check("... but never the copy the map reads, whose damaged parts are gone", "as the map reads it" in refusal(board.write_state, view) and disk() == st)
    state_file.write_text('{"notes": [', encoding="utf-8")
    check("... nor over a file that cannot be read", "not written over" in refusal(board.write_state, good) and state_file.read_text(encoding="utf-8") == '{"notes": [')
    put(good)

    # half a surrogate pair: JSON can name one, and no UTF-8 file can hold it
    odd = swapped(swapped(good, ("own_key",), "half \ud83d"), ("shift", "blocks", 0, "note"), "half \ud83d")
    put(odd)
    rc, out, _ = run("note", "--by", "MGR-1", "x")
    check("half a character in the state is named, and an edit keeps it", rc == 0 and "state.shift.blocks[0].note is" in out
          and disk()["own_key"] == odd["own_key"] and disk()["shift"] == odd["shift"], out)
    put(good)
    for argv in (["note", "--by", "MGR-1", "caf\udce9"], ["queue", "add", "--file", json.dumps(
            {"id": "s9", "title": "t", "crew_max": 1, "blocks": [{"title": "half \ud83d"}]})]):
        res = run(*argv)
        check(f"... and `{argv[0]}` does not add one", res[0] == 2 and "half a character" in res[1] and disk() == good, res)
    for path in (("updated",), ("usage", "reset"), ("usage", "points", 0, "at")):
        put(swapped(good, path, "0001-01-01T00:00+00:00"))
        check(f"a time in the year 1 in {path[0]} still draws", not fell(run("build")))

    # edits held during a freeze wait for a damaged part to be mended: they are not marked as failed
    put(good)
    pending = board.pending_file()
    pending.parent.mkdir(parents=True, exist_ok=True)
    held = [{"id": f"h{i}", "at": "2030-01-10T12:00:00+00:00", "argv": ["note", "--by", "MGR-1", f"held {i}"]} for i in (1, 2)]
    pending.write_text("".join(json.dumps(h) + "\n" for h in held), encoding="utf-8")
    put({**good, "notes": "a page of notes"})
    rc, out, _ = run("build")
    check("a held edit that needs a damaged part stays held, with the reason", "state.notes is text" in out
          and board.read_pending() == held and disk()["notes"] == "a page of notes", out)
    put(good)
    rc, out, _ = run("build")
    check("... and is applied once the part is mended", [n["text"] for n in disk()["notes"][:2]] == ["held 2", "held 1"]
          and not pending.exists(), out)
    put(good)

    # 3. the gym's files
    keep = {f: f.read_bytes() for f in series.glob("*.json")}
    contract = board.CONTRACTS / "G1-artifacts.md"
    passed = {"run_id": "20300110-100000-aaaa", "verdict": "PASS", "ts": now - 9000}
    cases = [("an empty contract", lambda: contract.write_bytes(b""), "G1-artifacts.md is empty"),
             ("a contract that is not UTF-8", lambda: contract.write_bytes(b"# caf\xe9"), "G1-artifacts.md is not UTF-8")]
    for what, text, want in (("points that are null", '{"points": null}', "no list of points"), ("a series that is a list", "[]", "no list of points"),
                             ("a series cut short", '{"points": [', "is not JSON"),
                             ("a point that is a number", json.dumps({"points": [passed, 5]}), "point 2: not an object"),
                             ("a ts that is text", json.dumps({"points": [passed, {**passed, "ts": "noon"}]}), "point 2: ts text"),
                             ("a ts no clock can show", json.dumps({"points": [{**passed, "ts": 1e300}]}), "point 1: ts a number"),
                             ("a verdict that is a list", json.dumps({"points": [passed, {**passed, "verdict": ["PASS"]}]}), "point 2: verdict a list"),
                             ("a meta that is a text", json.dumps({"points": [passed], "meta": "zz"}), "")):
        cases.append((what, lambda text=text: (series / "G1.json").write_text(text, encoding="utf-8"), want))
    for what, make, want in cases:
        make()
        results = [run(*argv) for argv in READS] + [run("note", "--by", "MGR-1", "x")]
        check(f"{what}: every command runs", not any(map(fell, results)), [r for r in results if fell(r)][:1])
        check(f"{what}: the check says so, and the other lane is drawn", want in results[0][1] and "G2" in page.read_text(encoding="utf-8")
              and board.read_lanes(good)["G2"]["verdict"] == "FAIL", results[0][1])
        contract.unlink(missing_ok=True)
        for f, b in keep.items():
            f.write_bytes(b)
    lane_file("G1", [passed, 5])
    put(good)
    rc, out, _ = run("milestone", "set", "M1", "--status", "done")
    check("a newest run that cannot be read is not the PASS before it: the milestone is not done", rc == 3 and disk() == good, out)
    lane_file("G1", [{**passed, "ts": now + 86400}])
    check("a first PASS stamped tomorrow still draws", not fell(run("build")))
    for f, b in keep.items():
        f.write_bytes(b)

    # 4. files in another encoding
    state_file.write_bytes('{"notes": [], "own": "café"}'.encode("cp1252"))
    before = state_file.read_bytes()
    results = [run(*argv) for argv in READS] + [run("note", "--by", "MGR-1", "x")]
    check("a state that is not UTF-8 is one line naming it, and it is not written over",
          all(r[2] is None and "is not UTF-8" in r[1] and state_file.name in r[1] and r[0] for r in results) and state_file.read_bytes() == before, results[0])
    put(good)
    board.ROADMAP.write_bytes(ROADMAP.replace("it runs", "it runs à la carte").encode("cp1252"))
    results = [run(*argv) for argv in READS]
    check("a roadmap that is not UTF-8 is one warning", not any(map(fell, results)) and "ROADMAP.md is not UTF-8" in results[0][1], results[0])
    for argv in (["decide", "ask", "--by", "FDR-1", "--question", "What?"], ["milestone", "sync", "--prune"], ["decide", "adopt", "D9"]):
        res = run(*argv)
        check(f"`{' '.join(argv[:2])}`, which reads it, is refused meanwhile", res[0] == 2 and "not UTF-8" in res[1] and not fell(res) and disk() == good, res)
    check("... and one that does not read it is written", run("note", "--by", "MGR-1", "x")[0] == 0)
    board.ROADMAP.write_text(ROADMAP, encoding="utf-8")
    put(good)

    # 5. the last handler
    real = board.consistency

    def broken(*a):
        raise RuntimeError("two\nlines")
    board.consistency = broken
    rc, out, err = run("check")
    check("what nothing foresaw is one line that names a file, exit 2", err is None and rc == 2 and len(out.strip().splitlines()) == 1
          and "RuntimeError: two lines" in out and state_file.as_posix() in out and "FOUNDRY_DEBUG=1" in out, (rc, out, err))
    os.environ["FOUNDRY_DEBUG"] = "1"
    check("... and the exception itself with FOUNDRY_DEBUG=1", isinstance(run("check")[2], RuntimeError))
    del os.environ["FOUNDRY_DEBUG"]

    def closed(*a):
        raise BrokenPipeError(32, "Broken pipe")
    board.consistency = closed
    rc, out, err = run("check")
    check("output cut short by its reader (`| head`) blames no file", err is None and rc == 1 and "stopped:" not in out, (rc, out, err))
    board.consistency = real

    # 6. what a command reads and writes
    reads, read_text = Counter(), Path.read_text

    def counted(self, *a, **kw):
        reads[self] += 1
        return read_text(self, *a, **kw)
    Path.read_text = counted
    try:
        for argv in (["check"], ["brief"]):
            reads.clear()
            run(*argv)
            got = {f.name: reads[f] for f in (board.ROADMAP, *series.glob("*.json"))}
            check(f"`{argv[0]}` reads the roadmap and each series file once", set(got.values()) == {1}, got)
    finally:
        Path.read_text = read_text

    older = page.with_name(page.stem + "-older.html")
    check("no page of older entries while the map shows them all", not older.exists())
    keep_n, m = board.PAGE_ENTRIES, 7
    total = keep_n + m
    big = {**good, "log": [{"date": "2030-01-01", "title": f"logged-{i}."} for i in range(total)],
           "notes": [{"at": "a", "by": "b", "text": f"noted-{i}."} for i in range(total)],
           "failures": [{"id": f"F{i:03d}", "what": f"failed-{i}.", "status": "fixed"} for i in range(total)] + good["failures"][:1]}
    put(big)
    rc, out, _ = run("build")
    text, rest = page.read_text(encoding="utf-8"), older.read_text(encoding="utf-8") if older.exists() else ""
    for word, new, old in (("logged", 0, total - 1), ("noted", 0, total - 1), ("failed", total - 1, 0)):
        check(f"the map shows the latest {keep_n} {word} and the page beside it the other {m}",
              text.count(f"{word}-") == keep_n and rest.count(f"{word}-") == m and f"{word}-{new}." in text and f"{word}-{old}." in rest,
              (text.count(f"{word}-"), rest.count(f"{word}-")))
    check("... the map links it", all(f'href="{older.name}#{a}"' in text for a in ("log", "notes", "failures")))
    check("... and the build names both files, which are committed together", f"and {older.name}" in out, out)
    check("... an open failure is never moved off the map", "it fails often" in text and "it fails often" not in rest)
    check("... and the state is not trimmed", disk() == big)
    st = copy.deepcopy(big)
    st["failures"][0]["closed"] = "2030-01-10"
    put(st)
    run("build")
    check("... and the latest closed failure is the one closed last, however long ago it was filed",
          "failed-0." in page.read_text(encoding="utf-8") and "failed-0." not in older.read_text(encoding="utf-8"))
    put(big)
    run("build")
    stamp = older.stat().st_mtime_ns
    os.utime(older, ns=(stamp - 10**10, stamp - 10**10))
    stamp = older.stat().st_mtime_ns
    run("build")
    check("a build that moves nothing leaves the older page's file alone", older.stat().st_mtime_ns == stamp)
    put(good)
    run("build")
    check("... and once the map shows everything again it says so", "logged-" not in older.read_text(encoding="utf-8"))

    board.git = real_git
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@example.invalid"}

    def git(*args):
        # no upkeep: a commit may start `git maintenance` in the background, which then writes under .git on its own
        return subprocess.run(["git", "-c", "commit.gpgsign=false", "-c", "maintenance.auto=false", "-c", "gc.auto=0", *args], cwd=root, env=env, capture_output=True, text=True, timeout=60)
    git("init", "-q", "-b", "main")
    git("add", "-A")
    git("commit", "-q", "-m", "base")
    os.utime(board.ROADMAP, (now - 5000, now - 5000))  # the index's record of it is stale: a plain git status rewrites it

    def snap():
        return {p.relative_to(root).as_posix(): (p.stat().st_mtime_ns, p.read_bytes()) for p in root.rglob("*") if p.is_file()}
    before = snap()
    res = run("check", "--no-build")
    after = snap()
    check("check --no-build writes nothing, under .git either", not fell(res) and "main" in res[1] and before == after,
          [k for k in {*before, *after} if before.get(k) != after.get(k)] or res)
    (root / ".git" / "index.lock").write_bytes(b"")
    check("... and does not wait for or need the index's lock", not fell(run("check", "--no-build")))


if __name__ == "__main__":
    sys.exit(main())
