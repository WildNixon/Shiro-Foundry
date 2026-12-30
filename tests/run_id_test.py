#!/usr/bin/env python3
"""Two gym runs that draw the same run id: the second takes another folder and the first one's is not touched.

    python tests/run_id_test.py
"""
import importlib.util
import sys
import tempfile
import types
from pathlib import Path

GYM = Path(__file__).resolve().parent.parent / "profile" / "gym"
OK, FAILS = 0, []


def check(name, cond, got=None):
    global OK
    if cond:
        OK += 1
    else:
        FAILS.append(name)
        print(f"FAIL {name}: {got!r}")


def main():
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(GYM))
    spec = importlib.util.spec_from_file_location("starter_run", GYM / "run.py")
    run = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(run)
    lane = types.SimpleNamespace(GRADER_VERSION="v1", collect=lambda *a: {})
    with tempfile.TemporaryDirectory(prefix="foundry-run-id-", ignore_cleanup_errors=True) as td:
        out = Path(td) / "gym"
        first = out / "G1" / "same"
        first.mkdir(parents=True)
        (first / "manifest.json").write_text("the first run's", encoding="utf-8")
        ids = iter(["same", "same", "other"])
        run.new_run_id = lambda now=None: next(ids)
        got = run.start_run("G1", lane, "dev", td, str(out))
        check("the second run draws again until its id is free", got[0] == "other" and Path(got[1]) == out / "G1" / "other", got)
        check("the first run's folder is not touched", (first / "manifest.json").read_text(encoding="utf-8") == "the first run's")
        run.new_run_id = lambda now=None: "same"
        try:
            run.start_run("G1", lane, "dev", td, str(out))
            check("an id that is never free ends the run", False)
        except FileExistsError:
            check("an id that is never free ends the run", True)
    print(f"run_id_test: {OK} ok, {len(FAILS)} failed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
