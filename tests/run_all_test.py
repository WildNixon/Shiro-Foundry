#!/usr/bin/env python3
"""The suite's own runner, on a scratch folder of small test files: `python tests/run_all_test.py`.

  - the longest entry starts first, and one that waits on real seconds takes more than one place;
  - lines print in a fixed order, a failure is counted, and the last line names the longest entry;
  - without --keep-going the run ends at the first failure, and nothing is left running.
"""
import contextlib
import io
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_all  # noqa: E402

FAILS, OK = [], 0


def check(name, cond, got=None):
    global OK
    if cond:
        OK += 1
    else:
        FAILS.append(name)
        print(f"FAIL {name}" + (f": {str(got)[-1200:]}" if got is not None else ""))


def main():
    timed, plain = "tests/sweep_test.py", "tests/a_test.py"
    check("the queue's selftest leaves one place, and can always start",
          [run_all.places_of("tools/rq.py selftest", n) for n in (1, 2, 4, 8)] == [1, 1, 3, 7])
    check("a processor is a place, at most 8, at least 1",
          [run_all.default_jobs(n) for n in (1, 2, 4, 8, 64)] == [1, 2, 4, 8, 8])
    check("with two places free the longest starts, timed or not", run_all.next_entry([timed, plain], 2, 4) == 0)
    check("with one free, a timed entry waits and a shorter one passes it", run_all.next_entry([timed, plain], 1, 4) == 1)
    check("with none free, nothing starts", run_all.next_entry([timed, plain], 0, 4) is None)
    check("--jobs 1 still runs a timed entry", run_all.next_entry([timed], 1, 1) == 0)
    known = {name for name, _ in run_all.entries()}
    root = run_all.ROOT
    gone = [n for n in set(run_all.SECONDS) | run_all.TIMED | run_all.ALONE if n not in known]
    check("every name in SECONDS and TIMED is an entry of the suite", not gone, gone)

    tools = {n.split(" ")[0] for n in known if n.startswith("tools/")}
    left = [f.name for f in (root / "tests").glob("*_selftest.py") if f"tools/{f.name[:-len('_selftest.py')]}.py" not in tools]
    check("every tests/*_selftest.py is run through its tool", not left, left)
    twice = [n for n in known if n.endswith("_selftest.py")]
    check("... and not a second time as a test file", not twice, twice)
    strange = [t for t in run_all.PARTS if t.removeprefix("tools/") not in run_all.SELFTESTS]
    check("every tool in PARTS is one whose selftest is run", not strange, strange)

    with tempfile.TemporaryDirectory(prefix="foundry-run-all-") as td:
        run_all.ROOT = Path(td).resolve()
        tests = run_all.ROOT / "tests"
        tests.mkdir()
        for name, body in (("a_test.py", "import time; time.sleep(1.5); print('a: 1 ok')"), ("b_test.py", "print('b: 1 ok')"),
                           ("c_test.py", "print('FAIL c'); raise SystemExit(1)"), ("d_test.py", "print('d: 1 ok')")):
            (tests / name).write_text(body + "\n", encoding="utf-8", newline="\n")

        def run(*argv):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = run_all.main(["run_all.py", *argv])
            return code, out.getvalue()

        for jobs in ("1", "3"):
            code, out = run("--keep-going", "--jobs", jobs)
            names = [line.split()[1] for line in out.splitlines() if line.startswith(("ok ", "FAIL "))]
            check(f"--jobs {jobs}: every entry, in the fixed order", names == [f"tests/{x}_test.py" for x in "abcd"], out)
            check(f"--jobs {jobs}: the failure is counted and named", code == 1 and "3 of 4 passed; failed: tests/c_test.py" in out, out)
            check(f"--jobs {jobs}: the last line names the longest entry",
                  f"--jobs {jobs}; the longest entry: tests/a_test.py" in out.strip().splitlines()[-1], out)
        code, out = run("--jobs", "1")
        check("without --keep-going it stops at the first failure", code == 1 and "tests/c_test.py" in out
              and "tests/d_test.py" not in out, out)

        # a selftest with named parts is an entry for each, and its file under tests/ is not one
        for f in tests.glob("*.py"):
            f.unlink()
        (run_all.ROOT / "tools").mkdir()
        (run_all.ROOT / "tools" / "office.py").write_text("import sys; print('ran', *sys.argv[1:])\n", encoding="utf-8")
        (tests / "office_selftest.py").write_text("raise SystemExit('run through its tool only')\n", encoding="utf-8")
        parts = run_all.PARTS
        try:
            for named, want in (((), ["selftest"]), (("round", "badge"), ["selftest round", "selftest badge"])):
                run_all.PARTS = {"tools/office.py": named}
                code, out = run("--jobs", "2")
                lines = [line for line in out.splitlines() if line.startswith(("ok ", "FAIL "))]
                check(f"parts {named}: one entry each, given to the tool as its argument",
                      code == 0 and [line.split("tools/office.py ")[1].split("  ")[0] for line in lines] == want
                      and [line.split("  ")[-1] for line in lines] == [f"ran {w}" for w in want], out)
        finally:
            run_all.PARTS = parts
        run_all.ROOT = root
    print(f"run_all test: {OK} ok, {len(FAILS)} failed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
