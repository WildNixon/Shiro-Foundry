#!/usr/bin/env python3
"""office.py and its parts (tools/office_*.py) as one module: `python tests/office_parts_test.py`.

  - every name of a part is read as office.<name>, and a name set on office reaches every part that looks it up;
  - the parts import each other one way only;
  - a brief for a badge that owns a part names office.py's selftest;
  - a project's copy of the tools runs, and its `office.py selftest` says the cases are not there.
"""
import ast
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
REPO = Path(__file__).resolve().parent.parent
TOOLS = REPO / "tools"
ORDER = ["office_core", "office_brief", "office_hire", "office_handin", "office_round", "office_clock"]
FAILS, OK = [], 0


def check(name, cond, got=None):
    global OK
    if cond:
        OK += 1
    else:
        FAILS.append(name)
        print(f"FAIL {name}" + (f": {str(got)[-800:]}" if got is not None else ""))


def one_module(root):
    sys.path.insert(0, str(TOOLS))
    import office
    check("the parts are the files", sorted(ORDER) == sorted(f.stem for f in TOOLS.glob("office_*.py")),
          sorted(f.stem for f in TOOLS.glob("office_*.py")))
    parts = [sys.modules[n] for n in ORDER]
    here = {n: v for m in parts for n, v in vars(m).items() if not n.startswith("__")}
    check("every name of a part, a private one too, is office's", all(getattr(office, n, None) is v for n, v in here.items())
          and {"_num", "crew", "handin_checks", "rotate_facts", "cmd_hire", "_CLOCK"} <= set(here), len(here))
    check("a name no part has is no attribute", not hasattr(office, "no_such_name"))
    real, calls = office.git, []

    def fake(args, *_, **__):
        calls.append(args[0])
        return None, ""

    office.git = fake
    try:
        holders = [m.__name__ for m in parts if vars(m).get("git") is fake]
        office.show_commits(root, [], ["abcdef1"])  # one caller in the core, the brief, the hire and the hand-in each
        office.base_check_lines(["abcdef1"])
        office.adr_numbers(root)
        office.reviews_since({"job": "M4", "lane": "G1"}, 1.0)
    finally:
        office.git = real
    check("office.git = fake is what every part that calls git() calls", {"rev-parse", "ls-tree", "log"} <= set(calls) and
          holders == [m.__name__ for m in parts if "git" in vars(m)] and len(holders) == len(ORDER), (calls, holders))
    check("and the real one is back in each", all(vars(m)["git"] is real for m in parts))
    del office.git
    gone = hasattr(office, "git"), [m.__name__ for m in parts if "git" in vars(m)]
    office.git = real
    check("del office.git takes it from every part, and setting it puts it back in each", gone == (False, [])
          and holders == [m.__name__ for m in parts if vars(m).get("git") is real], gone)
    office.brand_new = 1
    check("a name of nobody's is office's own", vars(office).get("brand_new") == 1 and not any("brand_new" in vars(m) for m in parts))
    check("office.prof = fake reaches office_core's own callers",
          _with(office, "prof", lambda: (_ for _ in ()).throw(KeyError("asked")), office.crew_name) == "asked")
    lines = {f: " ".join(office.tests_lines({"files": f})) for f in ("scripts/foundry/office_hire.py", "scripts/foundry/rq.py")}
    check("a brief for a badge that owns a part names office.py's selftest, another tool's does not",
          "scripts/foundry/office.py selftest`" in lines["scripts/foundry/office_hire.py"]
          and "office.py selftest" not in lines["scripts/foundry/rq.py"], lines)


def _with(mod, name, value, call):
    real = getattr(mod, name)
    setattr(mod, name, value)
    try:
        return call()
    except KeyError as e:
        return e.args[0]
    finally:
        setattr(mod, name, real)


def one_way():
    for i, name in enumerate(ORDER):
        tree = ast.parse((TOOLS / f"{name}.py").read_text(encoding="utf-8"))
        used = {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
        used |= {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
        used = {u for u in used if u == "office" or u.startswith("office_")}
        check(f"{name} imports only the parts before it", used <= set(ORDER[:i]), sorted(used))


def installed(tmp, env):
    there = tmp / "proj" / "scripts" / "foundry"
    shutil.copytree(TOOLS, there, ignore=shutil.ignore_patterns("__pycache__"))
    run = lambda *a: subprocess.run([sys.executable, *map(str, a)], cwd=str(tmp / "proj"), env=env, capture_output=True, text=True,
                                    encoding="utf-8", errors="replace", timeout=120)
    r = run(there / "office.py", "roster")
    check("a project's copy of the tools runs", r.returncode == 0 and "Crew office" in r.stdout, (r.returncode, r.stdout, r.stderr))
    r = run(there / "office.py", "selftest")
    check("its selftest says the cases are not there and exits 3", r.returncode == 3 and "not installed here" in r.stdout,
          (r.returncode, r.stdout, r.stderr))
    ask = "import office; print(office.tests_lines({'files': 'scripts/foundry/%s'})[0])"
    for name, tool in (("office_hire.py", "office.py"), ("board_edits.py", "board.py"), ("flow.py", "flow.py")):
        env["PYTHONPATH"] = str(TOOLS)
        here = run("-c", ask % name).stdout
        env["PYTHONPATH"] = str(there)
        gone = run("-c", ask % name).stdout
        env.pop("PYTHONPATH")
        check(f"a brief for {name} names {tool} selftest where its cases are", f"{tool} selftest" in here, here)
        check(f"... and in a project only when it reads the project ({name})", (f"{tool} selftest" in gone) == (tool == "flow.py"), gone)
    r = run(TOOLS / "office.py", "selftest", "nope")
    check("a part of the selftest that is not there is named, with those that are", r.returncode == 2 and "'nope'" in r.stderr
          and "crew, hire, top, round, rotate, limits" in r.stderr, (r.returncode, r.stdout, r.stderr))
    r = run(there / "office_hire.py")
    check("a part started by itself says what it is a part of", r.returncode == 2 and "is a part of office.py" in r.stderr, r)


def main():
    with tempfile.TemporaryDirectory(prefix="foundry-office-parts-", ignore_cleanup_errors=True) as td:
        tmp = Path(td).resolve()
        (tmp / "proj" / ".foundry").mkdir(parents=True)
        (tmp / "proj" / ".foundry" / "foundry.toml").write_text('project = "Parts"\n', encoding="utf-8")
        for k in [k for k in os.environ if k.startswith(("FOUNDRY_", "GIT_"))]:
            os.environ.pop(k)
        os.environ.update(FOUNDRY_ROOT=str(tmp / "proj"), FOUNDRY_MAIN=str(tmp / "proj"), PYTHONDONTWRITEBYTECODE="1",
                          PYTHONIOENCODING="utf-8")
        one_way()
        one_module(tmp / "proj")
        installed(tmp, dict(os.environ))
    print(f"office_parts_test: {OK} ok, {len(FAILS)} failed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
