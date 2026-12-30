#!/usr/bin/env python3
"""How wide a crew can be and how long the road is: `python tests/width_test.py`.

flow.py prints, beside "Ready to start", the longest chain of unfinished milestones to the goal and how many can
start at once, and hands both to other tools as brief.json's "width". Everything runs on a scratch project in a
temp folder.
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
FAILS, OK = [], 0
HEAD = """# Fixture

| **R0 Boots** | boots | A-01 | M1 | x |
| **1.0** | ga | every P0 PASS | none | x |

| A-01 | P0 | Open | M1 | n |

| D1 | Thing | Open: x | the user | M9 |

"""


def check(name, cond, got=None):
    global OK
    if cond:
        OK += 1
    else:
        FAILS.append(name)
        print(f"FAIL {name}" + (f": {str(got)[-1200:]}" if got is not None else ""))


def main():
    with tempfile.TemporaryDirectory(prefix="foundry-width-") as td:
        root = Path(td).resolve()
        (root / "docs" / "progress").mkdir(parents=True)
        env = {k: v for k, v in os.environ.items() if not k.startswith(("FOUNDRY_", "GIT_"))}
        env.update(FOUNDRY_ROOT=str(root), FOUNDRY_MAIN=str(root), GIT_CEILING_DIRECTORIES=str(root.parent), PYTHONDONTWRITEBYTECODE="1")

        def flow(rows, done=(), blocks=()):
            """(brief.json's data, what `flow.py build` printed) for a road with these milestone rows."""
            road = HEAD + "".join(f"| {m} | {m} | A-01 | {why} |\n" for m, why in rows)
            (root / "docs" / "ROADMAP.md").write_text(road, encoding="utf-8")
            state = {"milestones": [{"id": m, "title": m, "status": "done" if m in done else "planned"} for m, _ in rows],
                     "failures": [], "usage": {}, "shift": {"blocks": [{"title": b, "status": "pending"} for b in blocks]}}
            (root / "docs" / "progress" / "state.json").write_text(json.dumps(state), encoding="utf-8")
            r = subprocess.run([sys.executable, str(REPO / "tools" / "flow.py"), "build"], cwd=str(root), env=env, capture_output=True,
                               text=True, encoding="utf-8", errors="replace", timeout=120)
            out = (r.stdout or "") + (r.stderr or "")
            check("flow.py build runs", r.returncode == 0 and "Traceback" not in out, out)
            return json.loads((root / "out" / "flow" / "brief.json").read_text(encoding="utf-8")).get("width") or {}, out

        rows = [("M1", "First"), ("M2", "Needs M1"), ("M3", "After M2"), ("M4", "Any time"), ("M5", "Any time")]
        w, out = flow(rows)
        lines = out.splitlines()
        check("a chain of three and two side jobs: 3 long and 3 wide", w.get("chain_len") == 3 and w.get("chain") == ["M1", "M2", "M3"]
              and w.get("ready") == 3 and w.get("ready_ids") == ["M1", "M4", "M5"] and w.get("goal") == "1.0", w)
        check("the build prints the chain with its length and ids", any("Longest chain to 1.0: 3 unfinished milestones: M1 → M2 → M3." in x for x in lines), out)
        check("the build prints how many can start", any("more than 3 at once has nothing to start on" in x for x in lines), out)
        at = [i for i, x in enumerate(lines) if x.startswith("- [") and any(k in x for k in ("] Ready to start", "] Longest chain", "] Width"))]
        check("the three stand together, Ready to start first", len(at) == 3 and at[2] - at[0] == 2 and "Ready to start" in lines[at[0]], out)
        check("the lines another tool repeats are the ones printed", len(w.get("lines", [])) == 2 and all(any(t in x for x in lines) for t in w["lines"]), w)

        w, _ = flow(rows, done=("M1",))
        check("a finished milestone is not in the chain", w.get("chain") == ["M2", "M3"] and w.get("ready_ids") == ["M2", "M4", "M5"], w)
        w, _ = flow(rows, blocks=("Q1: M1 boot", "Q2: M3 later"))
        check("one the push already has is said beside the count, one that still waits is not",
              w.get("ready") == 2 and w.get("in_push") == 1 and "beside the 1 in this push" in w["lines"][1], w)
        w, _ = flow([("M1", "First"), ("M2", "Needs M1"), ("M3", "Needs M1"), ("M4", "Needs M2 and M3"), ("M9", "Any time")])
        check("two ways to the same end count once; a milestone behind an open decision is not ready",
              w.get("chain") == ["M1", "M2", "M4"] and w.get("ready_ids") == ["M1"], w)
        w, out = flow([("M1", "First"), ("M2", "Needs M1"), ("M4", "Any time"), ("M3", "Last"), ("M5", "Needs M3")])
        check("a Last milestone waits on every other open one: it is in the chain and not among the ready",
              w.get("chain") == ["M1", "M2", "M3", "M5"] and w.get("ready_ids") == ["M1", "M4"] and "cycle" not in out, (w, out))
        w, out = flow([("M1", "First"), ("M2", "Needs M1"), ("M3", "Last")], done=("M1", "M2"))
        check("with the others done, a Last milestone is ready", w.get("chain") == ["M3"] and w.get("ready_ids") == ["M3"], w)
        w, out = flow([("M1", "Needs M2"), ("M2", "Needs M1")])
        check("a loop in the prose ends, and nothing is ready", w.get("ready") == 0 and "more than 0 at once has nothing to start on" in out
              and "dependency cycle" in out, (w, out))
        w, out = flow(rows, done=[m for m, _ in rows])
        check("with nothing left to do there is no chain and no line", w.get("chain_len") == 0 and w.get("lines") == [] and "Longest chain" not in out, (w, out))

    print(f"width test: {OK} ok, {len(FAILS)} failed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
