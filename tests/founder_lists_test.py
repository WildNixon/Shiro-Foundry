#!/usr/bin/env python3
"""The founder's lists of tools and skills, and the selftests in a project: `python tests/founder_lists_test.py`.

  - every tools/*.py and every folder of skills/ stands in one of founder.py's lists, so `doctor` misses none;
  - founder.py and tests/run_all.py run the selftest of every tool that has one;
  - in an install, where the tools' own cases are not: each says so and exits 3, `doctor --selftest` notes it and still
    judges the project's roadmap and plans, and `office.py end-shift` still runs the two chart checks.

The install is made in a temp folder. Nothing is written outside it.
"""
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
PY = sys.executable
FAILS, OK = [], 0
sys.dont_write_bytecode = True
sys.path[:0] = [str(REPO / "tools"), str(REPO / "tests")]
import founder  # noqa: E402
import foundry_profile as fp  # noqa: E402
import run_all  # noqa: E402


def check(name, cond, got=None):
    global OK
    if cond:
        OK += 1
    else:
        FAILS.append(name)
        print(f"FAIL {name}" + (f": {str(got)[-1500:]}" if got is not None else ""))


def lists():
    here = {f.name for f in (REPO / "tools").glob("*.py")}
    named = [*founder.TOOLS, *founder.OPTIONAL_TOOLS]
    check("founder.py's TOOLS and OPTIONAL_TOOLS name every file of tools/, each once, and no other",
          sorted(named) == sorted(here), f"add to a list: {sorted(here - set(named))}; not in tools/: {sorted(set(named) - here)}")
    folders = {d.name for d in (REPO / "skills").iterdir() if (d / "SKILL.md").is_file()}
    levels = [*founder.SKILLS, *founder.OPTIONAL_SKILLS]
    skills = [fp.DEFAULTS["skills"].get(x) or f"foundry-{x}" for x in levels]
    check("founder.py's SKILLS and OPTIONAL_SKILLS name every folder of skills/, each once, and no other",
          sorted(skills) == sorted(folders), f"add to a list: {sorted(folders - set(skills))}; not in skills/: {sorted(set(skills) - folders)}")
    # a tool has a selftest when a word of its command line is compared with "selftest"
    own = {f.name for f in (REPO / "tools").glob("*.py") if f.name != "foundry_profile.py"
           and re.search(r'== \[?"selftest"', f.read_text(encoding="utf-8"))} | {"foundry_profile.py"}
    check("doctor --selftest runs every tool that has a selftest", set(founder.SELFTESTS) == own, set(founder.SELFTESTS) ^ own)
    check("so does tests/run_all.py (flow.py's by its --logic entry)", set(run_all.SELFTESTS) | {"flow.py"} == own,
          (set(run_all.SELFTESTS) | {"flow.py"}) ^ own)


def in_a_project(base):
    root, home = base / "proj", base / "home"
    root.mkdir()
    home.mkdir()
    env = {k: v for k, v in os.environ.items() if not k.startswith(("FOUNDRY_", "GIT_"))}
    env.update(FOUNDRY_HOME=str(home), HOME=str(home), USERPROFILE=str(home), PYTHONDONTWRITEBYTECODE="1",
               PYTHONIOENCODING="utf-8", GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
    for who in ("AUTHOR", "COMMITTER"):
        env.update({f"GIT_{who}_NAME": "lists", f"GIT_{who}_EMAIL": "lists@example.invalid"})

    def run(*args):
        r = subprocess.run([str(a) for a in args], cwd=str(root), env=env, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=300)
        return r.returncode, (r.stdout or "") + (r.stderr or "")

    tools = root / "scripts" / "foundry"
    run("git", "init", "-q", "-b", "main")
    rc, out = run(PY, REPO / "install.py", "--project", root)
    rc2, out2 = run(PY, tools / "founder.py", "init", "--project", "Lists")
    run("git", "add", "-A")
    run("git", "commit", "-q", "-m", "start")
    check("a scratch project is installed and founded", rc == 0 and rc2 == 0, out + out2)

    for stem in sorted(f.name[:-len("_selftest.py")] for f in (REPO / "tests").glob("*_selftest.py")):
        rc, out = run(PY, tools / f"{stem}.py", "selftest", *(["--logic"] if stem == "flow" else []))
        check(f"in a project `{stem}.py selftest` says its cases are not installed there, exit 3",
              rc == 3 and f"{stem}.py selftest: not installed here" in out and "Traceback" not in out, (rc, out))
    for args in (["flow.py", "selftest"], ["plan_flow.py", "selftest"]):
        rc, out = run(PY, tools / args[0], *args[1:])
        check(f"{' '.join(args)} checks the project's own files there", rc == 0 and "0 problems" in out, (rc, out))

    rc, out = run(PY, tools / "founder.py", "doctor", "--selftest")
    check("doctor --selftest finds no problem in a sound project, runs the project's checks and notes the rest",
          rc == 0 and "\nPROBLEM" not in out and re.search(r"^ok +selftest flow\.py: flow selftest: \d+ requirements.* 0 problems$", out, re.M)
          and re.search(r"^ok +selftest plan_flow\.py: .*0 problems$", out, re.M)
          and re.search(r"^note +the tools' own cases are not installed in a project, so they were not run: .*rq\.py", out, re.M), out)
    check("... which names no tool whose check did run as one that did not",
          "plan_flow.py" not in out.split("were not run: ")[-1].split(". They")[0], out)
    check(f"... and counts every tool of TOOLS ({len(founder.TOOLS)})", f"tools: all {len(founder.TOOLS)} present" in out, out)

    # a roadmap row that no longer parses, and an end of shift: both chart tools' checks run in the install
    def end_shift(*more):
        out = run(PY, tools / "office.py", "appoint", "--name", "mgr", *more)[1]
        badge = next((line[len("badge: "):] for line in out.splitlines() if line.startswith("badge: ")), "")
        run(PY, tools / "office.py", "clock-in", "--badge", badge)
        return run(PY, tools / "office.py", "end-shift", "--by", badge)
    rc, out = end_shift()
    check("office.py end-shift in an install: no NOTE for sound charts", rc == 0 and "selftest has a problem" not in out, (rc, out))
    road = root / "docs" / "ROADMAP.md"
    text = road.read_text(encoding="utf-8")
    broken = re.sub(r"^(\| D1 \|.*)\|[^|\n]*\|$", r"\1|", text, count=1, flags=re.M)
    check("the starter roadmap has a decision row to break", broken != text)
    road.write_text(broken, encoding="utf-8", newline="\n")
    rc, out = run(PY, tools / "founder.py", "doctor", "--selftest")
    check("doctor --selftest: a roadmap row that does not parse is a PROBLEM", rc == 1 and re.search(r"^PROBLEM selftest flow\.py: ", out, re.M), out)
    rc, out = end_shift("--relieve")
    check("office.py end-shift in an install: a NOTE for flow.py's check of that roadmap, and none that says not installed",
          rc == 0 and "NOTE: flow.py selftest has a problem now" in out and "not installed here" not in out, (rc, out))


def main():
    lists()
    with tempfile.TemporaryDirectory(prefix="foundry-lists-", ignore_cleanup_errors=True) as td:
        in_a_project(Path(td).resolve())
    print(f"founder_lists_test: {OK} ok, {len(FAILS)} failed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
