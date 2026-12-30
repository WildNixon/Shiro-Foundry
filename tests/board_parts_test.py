#!/usr/bin/env python3
"""What board.py takes from its parts and from the tools beside it: `python tests/board_parts_test.py`.

  - the waiters on the map are the queue's own (rq.live), not a copy of its rules.

The project is a scratch one in a temp folder; nothing outside it is read or written.
"""
import os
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
    print(f"board_parts_test: {OK} ok, {len(FAILS)} failed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
