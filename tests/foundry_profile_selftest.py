#!/usr/bin/env python3
"""foundry_profile.py's own cases: `python tests/foundry_profile_selftest.py`, or
`python tools/foundry_profile.py selftest`.
"""
import os
import subprocess
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True  # nothing is written outside the temp folder, a .pyc included
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
from foundry_profile import (  # noqa: E402
    BREAK_STALE_S, Cases, DEFAULTS, HOST, LOCK_HARD_S, LOCK_UNKNOWN_S, LockTimeout, _break_lock, atomic_write,
    env_kept, file_lock, load, lock_stale, pid_alive
)


def selftest():
    import tempfile
    cases = Cases("foundry_profile")
    check = cases.expect
    with env_kept():
        for k in [k for k in os.environ if k.startswith("FOUNDRY_")]:
            os.environ.pop(k)
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "my proj"
            (root / ".foundry").mkdir(parents=True)
            (root / "scripts" / "foundry").mkdir(parents=True)
            toml = root / ".foundry" / "foundry.toml"

            def loaded(strict=True, **env):
                """The profile read with these FOUNDRY_ variables set for this one read."""
                with env_kept():
                    os.environ.update({f"FOUNDRY_{k}": v for k, v in env.items()})
                    return load(root, strict=strict)

            def lenient(text):
                """The profile read from this text, its problems listed and not raised."""
                toml.write_text(text, encoding="utf-8")
                return loaded(strict=False)
            p = load(root)
            check("defaults without a file", p.file is None and p.badge_prefix == "FB1")
            check("project from the folder", p.project == "my proj" and p.crew == "my-proj")
            check("office under main", p.path("office") == p.main / "out" / "foundry")
            toml.write_text('project = "Kestrel"\nbadge_prefix = "kb1"\n[paths]\noffice = "out/crew"\n'
                            '[resource]\nname = "dev VM"\nseats = ["a", "b"]\n[crews.other]\nlessons = "x.jsonl"\n',
                            encoding="utf-8")
            p = load(root / "scripts" / "foundry")
            check("found from a subfolder", p.root == root.resolve())
            check("file values", p.project == "Kestrel" and p.badge_prefix == "KB1" and p.rel("office") == "out/crew")
            check("untouched defaults stay", p.rel("state") == "docs/progress/state.json" and p.get("limits.usage_stop") == 80)
            check("resource", p.has_resource() and p.get("resource.seats") == ["a", "b"])
            check("crews table", p.get("crews.other.lessons") == "x.jsonl")
            check("slots in order", [s["id"] for s in p.slots()] == ["day", "swing", "night"])
            check("tool line quotes a spaced path", p.tool("office.py").endswith('office.py"'))
            check("missing key", p.get("nope.nothing", 7) == 7)
            p = loaded(PATHS_OFFICE=str(Path(td) / "office"), LIMITS_USAGE_STOP="95", RESOURCE_SEATS="a, b")
            check("env path", p.path("office") == Path(td) / "office")
            check("env int and list", p.get("limits.usage_stop") == 95 and p.get("resource.seats") == ["a", "b"])
            for blank in ("", "   "):  # a blank paths override counts as unset: never the main checkout itself
                p = loaded(PATHS_OFFICE=blank, PATHS_STATE=blank)
                check(f"blank paths override {blank!r} keeps the file's office",
                      p.rel("office") == "out/crew" and p.path("office") == p.main / "out" / "crew")
                check(f"blank paths override {blank!r} keeps the default state",
                      p.rel("state") == "docs/progress/state.json")
            check("a set paths override still applies, trimmed",
                  loaded(PATHS_OFFICE="  out/elsewhere  ").rel("office") == "out/elsewhere")
            p = loaded(GIT_WORKTREES="", RESOURCE_NAME="")
            check("blank git.worktrees still gives blank", p.get("git.worktrees") == "")
            check("blank resource.name still gives blank (no resource)",
                  p.get("resource.name") == "" and not p.has_resource())
            toml.write_text('[measure]\ngrader_owned = ["g/lanes", "g/run.py"]\nrecords = ["g/series"]\n'
                            'grader_no_read = ["src"]\n', encoding="utf-8")
            listed = {"grader_owned": ["g/lanes", "g/run.py"], "records": ["g/series"], "grader_no_read": ["src"]}
            mkeys = {k: f"MEASURE_{k.upper()}" for k in listed}
            for blank in ("", "   ", ", ,", " , "):  # a blank measure list would make hand-in check nothing: unset
                for k, var in mkeys.items():
                    check(f"blank FOUNDRY_{var}={blank!r} keeps the file's list",
                          loaded(**{var: blank}).get(f"measure.{k}") == listed[k])
            for k, var in mkeys.items():
                check(f"a set FOUNDRY_{var} still overrides",
                      loaded(**{var: " x/one , x/two "}).get(f"measure.{k}") == ["x/one", "x/two"])
            toml.write_text('project = "Kestrel"\n', encoding="utf-8")
            check("a blank measure list leaves the default where the file names none",
                  loaded(MEASURE_GRADER_OWNED=" ").get("measure.grader_owned") == DEFAULTS["measure"]["grader_owned"])
            p = loaded(MEASURE_SELFTEST="run me", MEASURE_HANDIN_CHECK="", MEASURE_HANDIN_CHECK_PATHS=", ,")
            check("other measure keys are unchanged (a blank handin_check stays blank, ', ,' handin_check_paths is [])",
                  p.get("measure.selftest") == "run me" and p.get("measure.handin_check") == ""
                  and p.get("measure.handin_check_paths") == [])
            p = lenient("project = [broken")
            check("a broken file is reported, defaults stand", p.problems and p.badge_prefix == "FB1")
            import contextlib, io
            code = None
            with contextlib.redirect_stderr(io.StringIO()) as err:
                try:
                    load(root)
                except SystemExit as e:
                    code = e.code
            check("a broken file stops a tool: exit 2, the reason on stderr",
                  code == 2 and "cannot be read" in err.getvalue())
            toml.write_bytes('project = "x"\n'.encode("utf-16"))
            p = loaded(strict=False)
            check("a file that is not UTF-8 is a problem, not a traceback", any("not UTF-8" in x for x in p.problems))
            p = lenient('paths = "x"\n[resource]\nseats = "a"\n[limits]\nusage_stop = "80"\n')
            check("wrong kinds are named, the defaults stand",
                  len(p.problems) == 3 and p.rel("office") == "out/foundry" and p.get("limits.usage_stop") == 80)
            p = lenient('project = "ok"\n[titles.x]\nlike = "fixer"\n[models]\nbuilder = "m"\n')
            check("free tables (titles, models) take any keys", not p.problems and p.get("titles.x.like") == "fixer")
            p = loaded(strict=False, PROFILE=str(root / "nope.toml"))
            check("FOUNDRY_PROFILE naming no file is a problem", any("names no file" in x for x in p.problems))
            os.environ.pop("FOUNDRY_PROFILE", None)
            # the lock every tool takes for a shared file
            lk = root / "office" / ".lock"
            with file_lock(lk):
                held = lk.read_text(encoding="utf-8").split()
                try:
                    with file_lock(lk, wait=0.2):
                        inner = "taken"
                except LockTimeout as e:
                    inner = str(e)
            check("a lock names its process and host, and a second taker waits and gives up while it is held",
                  held[:2] == [str(os.getpid()), HOST] and "is held by process" in inner and not lk.exists())
            gone = subprocess.run([sys.executable, "-c", "import os; print(os.getpid())"], capture_output=True, text=True)
            dead = gone.stdout.strip()
            lk.write_text(f"{dead} {HOST} {time.time():.3f} x\n", encoding="utf-8")
            t0 = time.time()
            with file_lock(lk, wait=5):
                took = time.time() - t0
            check("a lock whose process is gone is taken over at once, not after a wait", took < 2 and not lk.exists())
            check("pid_alive: this process runs, an ended one does not, a word is not a process id",
                  pid_alive(os.getpid()) is True and pid_alive(dead) is False and pid_alive("x") is None)
            live = f"{os.getpid()} {HOST} 0 x\n"
            check("a lock whose process runs is not stale after minutes; past the hard limit it is",
                  not lock_stale(live, LOCK_UNKNOWN_S + 60) and lock_stale(live, LOCK_HARD_S + 1))
            check("a lock that cannot be checked (another host, an old tool's bare pid) goes stale by time alone",
                  not lock_stale("1 otherhost 0 x", 30) and lock_stale("1 otherhost 0 x", LOCK_UNKNOWN_S + 1)
                  and not lock_stale("4242", 30) and lock_stale("4242", LOCK_UNKNOWN_S + 1))
            lk.write_text("fresh holder\n", encoding="utf-8")
            check("breaking removes only the lock that was judged stale, never one taken since",
                  _break_lock(lk, "another text\n") is False and lk.exists() and _break_lock(lk, "fresh holder\n") and not lk.exists())
            lk.write_text(f"{dead} {HOST} 0 x\n", encoding="utf-8")
            (root / "office" / ".lock.break").write_text("", encoding="utf-8")
            try:
                with file_lock(lk, wait=0.3):
                    stuck = False
            except LockTimeout:
                stuck = True
            check("while another breaker is at work a taker waits", stuck and lk.exists())
            old = time.time() - BREAK_STALE_S - 5
            os.utime(root / "office" / ".lock.break", (old, old))
            with file_lock(lk, wait=5):
                pass
            check("a breaker's own file left behind does not block for good", not lk.exists() and not (root / "office" / ".lock.break").exists())
            f = root / "office" / "whole.txt"
            atomic_write(f, "one\n")
            mode1 = f.stat().st_mode & 0o777
            if os.name != "nt":
                os.chmod(f, 0o640)
            atomic_write(f, "two\n")
            um = os.umask(0)
            os.umask(um)
            check("atomic_write: a new file has an ordinary mode, a replaced one keeps its own, no temp file is left",
                  f.read_text(encoding="utf-8") == "two\n" and [x.name for x in f.parent.iterdir() if x.suffix == ".tmp"] == []
                  and (os.name == "nt" or (mode1 == 0o666 & ~um and f.stat().st_mode & 0o777 == 0o640)))
            check("defaults were not mutated", DEFAULTS["paths"]["office"] == "out/foundry" and DEFAULTS["badge_prefix"] == "FB1")
    return cases.report(listed=False)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # a console may default to a legacy code page
    sys.exit(selftest())
