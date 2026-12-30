#!/usr/bin/env python3
"""What board.py takes from its parts and from the tools beside it: `python tests/board_parts_test.py`.

  - the waiters on the map are the queue's own (rq.live), not a copy of its rules;
  - board.py's parts (tools/board_*.py) are one module to whoever imports board: a name set there is set in every part
    that reads it, or a test that puts its own in place would test nothing; and a part run by itself says what it is;
  - the map's open decisions and the brief say whose question it is and where it was relayed from.

The project is a scratch one in a temp folder; nothing outside it is read or written.
"""
import ast
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

TOOLS = Path(__file__).resolve().parent.parent / "tools"
if "--tools" in sys.argv:
    TOOLS = Path(sys.argv[sys.argv.index("--tools") + 1]).resolve()
FAILS, OK = [], 0


def check(name, cond, got=None):
    global OK
    if cond:
        OK += 1
    else:
        FAILS.append(name)
        print(f"FAIL {name}" + (f": {str(got)[-1200:]}" if got is not None else ""))


def queue_cases(board):
    import rq
    t = 1_900_000_000.0
    q = [{"id": "EMP-1", "job": "a", "prio": 5, "at": t - 60, "beat": t}, {"id": "EMP-2", "prio": 5, "at": t - rq.AGE - 5, "beat": t},
         {"id": "EMP-3", "prio": 1, "at": t - 300, "beat": t - rq.STALE - 5}, {"id": 4, "prio": 3, "at": t - 30, "beat": t},
         {"id": "EMP-5", "prio": "x", "at": t, "beat": t}, "no waiter", {"id": "EMP-6"}]
    got = board.live_waiters(q, t)
    check("a waiter that stopped polling is gone, one that waited long ranks at prio 2, and an entry that is none is left out",
          [(e["id"], e["prio"], e["job"]) for e in got] == [("EMP-2", 2, ""), ("4", 3, ""), ("EMP-1", 5, "a")], got)
    check("... and the queue's file as read is not changed by looking", q[1]["prio"] == 5)
    was = rq.STALE, rq.AGE
    try:
        rq.STALE, rq.AGE = 600, 10
        got = [(e["id"], e["prio"]) for e in board.live_waiters(q, t)]
    finally:
        rq.STALE, rq.AGE = was
    check("the times are rq.py's own: changed there, they are changed on the map", got == [("EMP-3", 1), ("EMP-2", 2), ("EMP-1", 2), ("4", 2)], got)


def decision_cases(board):
    base = board.starter_state()
    base["decisions"] = [
        {"id": "D3", "asked": "2030-01-02T10:00", "by": "GM-1", "asked_by": "MGR-3", "relayed_from": "local_<b>", "question": "Which?", "status": "open"},
        {"id": "D2", "asked": "2030-01-02T09:00", "by": "FDR-1", "asked_by": "FDR-1", "question": "When?", "status": "open"},
        {"id": "D1", "asked": "2030-01-02T08:00", "by": "FDR-1", "question": "Old?", "status": "open"}]
    cells = {i: row.split("</td>")[2] for row in board.decisions_html(base).split("<tr>") for i in ("D1", "D2", "D3") if f"<td>{i}</td>" in row}
    check("the map says who filed an open decision, for whom, and where it was relayed from",
          "GM-1 for MGR-3" in cells["D3"] and "relayed from local_&lt;b&gt;" in cells["D3"], cells["D3"])
    check("... and no more than who filed it when that is who asks, or the entry does not say",
          all(">FDR-1</span>" in cells[k] and " for " not in cells[k] and "relayed" not in cells[k] for k in ("D1", "D2")), cells)
    done = board.decisions_html({"decisions": [dict(base["decisions"][0], status="answered", answer="this one", answered="2030-01-02T11:00")]})
    cell = done.split("<tr>")[-1].split("</td>")
    check("an answered one names the session beside the answer", "relayed from" in cell[6] and "this one" in cell[6] and "relayed" not in cell[2], cell)
    board.STATE.parent.mkdir(parents=True, exist_ok=True)
    board.write_state(base)
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        board.main(["board.py", "brief", "--keys", "decisions_open"])
    got = {d["id"]: d for d in json.loads(out.getvalue())["decisions_open"]}
    check("the brief has the same two keys, each only when the entry has it", {k: (d.get("asked_by"), d.get("relayed_from")) for k, d in got.items()}
          == {"D3": ("MGR-3", "local_<b>"), "D2": ("FDR-1", None), "D1": (None, None)} and "relayed_from" not in got["D2"]
          and "asked_by" not in got["D1"], got)
    page = board.decisions_html(board.normalize(dict(base, decisions=[dict(base["decisions"][0], asked_by={"a": 1}, relayed_from=5)])))
    check("a hand-typed value of the wrong kind there does not stop the map", "Which?" in page, page)


def part_cases(board, root):
    names = {}
    for part in board.PARTS:
        for k in vars(part):
            if not k.startswith("__"):
                names.setdefault(k, []).append(part)
    check("two parts that have a name have the same thing under it",
          len(names) > 200 and all(len({id(vars(p)[k]) for p in ps}) == 1 for k, ps in names.items()),
          [k for k, ps in names.items() if len({id(vars(p)[k]) for p in ps}) > 1])
    missed = []
    for k, ps in names.items():
        was, mine = getattr(board, k), object()
        setattr(board, k, mine)
        if getattr(board, k) is not mine or any(vars(p)[k] is not mine for p in ps) or vars(board).get(k, mine) is not mine:
            missed.append(k)
        setattr(board, k, was)
        if getattr(board, k) is not was or any(vars(p)[k] is not was for p in ps):
            missed.append(k)
    check("each name of a part is a name of board, and one set on board is set in every part that has it", not missed, missed)
    # a name its own part gives a new value while it runs is read there, never from an older copy
    held = sorted(k for part in board.PARTS for n in ast.walk(ast.parse(Path(part.__file__).read_text(encoding="utf-8")))
                  if isinstance(n, ast.Global) for k in n.names)
    check("a name that a part sets as it runs is in that part alone, and board reads it there",
          held and all(len(names[k]) == 1 and k not in vars(board) for k in held), held)
    was = board.STATE
    try:
        board.STATE = root / "other.json"
        board.STATE.write_text('{"now": {"headline": "elsewhere"}}', encoding="utf-8")
        check("so a state moved by a test is the state that is read", board.read_state()[0]["now"]["headline"] == "elsewhere")
    finally:
        board.STATE = was
    try:
        board.no_such_name
        said = "nothing"
    except AttributeError as e:
        said = str(e)
    check("a name that nothing has is refused as any module refuses it", said == "module 'board' has no attribute 'no_such_name'", said)
    for part in board.PARTS:
        r = subprocess.run([sys.executable, part.__file__], cwd=str(root), capture_output=True, text=True, encoding="utf-8", timeout=120)
        check(f"{Path(part.__file__).name} run by itself says it is a part of board.py (exit 2)", r.returncode == 2 and not r.stdout
              and "is a part of board.py and has no commands of its own" in r.stderr, (r.returncode, r.stdout, r.stderr))
    # an install is a folder of the tools alone
    copy = root / "scripts" / "foundry"
    copy.mkdir(parents=True)
    for f in TOOLS.glob("*.py"):
        shutil.copyfile(f, copy / f.name)
    r = subprocess.run([sys.executable, str(copy / "board.py"), "selftest"], cwd=str(root), capture_output=True, text=True, encoding="utf-8", timeout=120)
    check("selftest in a project says the cases are not installed there (exit 3)", r.returncode == 3 and "not installed here" in r.stdout, (r.returncode, r.stdout, r.stderr))
    r = subprocess.run([sys.executable, str(copy / "board.py"), "check", "--no-build"], cwd=str(root), capture_output=True, text=True, encoding="utf-8", timeout=120)
    check("... and the board of an installed copy runs", "shift-start check" in r.stdout and not r.stderr, (r.returncode, r.stdout, r.stderr))


def main():
    with tempfile.TemporaryDirectory(prefix="foundry-parts-", ignore_cleanup_errors=True) as td:
        base = Path(td).resolve()
        root = base / "proj"
        (root / ".foundry").mkdir(parents=True)
        (root / ".foundry" / "foundry.toml").write_text('project = "T"\n', encoding="utf-8")
        for k in [k for k in os.environ if k.startswith(("FOUNDRY_", "GIT_"))]:
            os.environ.pop(k)
        os.environ.update(FOUNDRY_ROOT=str(root), FOUNDRY_MAIN=str(root), FOUNDRY_PATHS_OFFICE=str(base / "office"),
                          GIT_CEILING_DIRECTORIES=str(base), PYTHONDONTWRITEBYTECODE="1")
        sys.dont_write_bytecode = True
        sys.path.insert(0, str(TOOLS))
        import board
        queue_cases(board)
        decision_cases(board)
        part_cases(board, root)
    print(f"board_parts_test: {OK} ok, {len(FAILS)} failed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
