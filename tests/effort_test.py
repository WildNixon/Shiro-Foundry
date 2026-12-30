#!/usr/bin/env python3
"""The [effort] table, the effort-axis lane template and the last resort of five tools: `python tests/effort_test.py`.

  - [effort] maps a title or a role to low, medium, high, xhigh or max; `hire`, the brief and `me` print it, the title
    before the role; an empty table prints no line; another word is a profile error, exit 2;
  - the starter profile ships it commented out, says it was measured on no project, and parses when uncommented;
  - profile/gym/effort is a template and no live lane: gym_init.py check and lanes_for.py do not see it, `lane add
    --template effort` makes a lane of it, a dev run of that lane cannot say PASS and a counted run is refused; with
    its key and prereg filled in it labels the pairs of a rows file;
  - gm.py, gym_init.py, founder.py, sweep.py and findings.py end an error they did not expect with one line, exit 2.

Every command is its own process on a scratch project in a temp folder. Nothing is written outside it.
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
TOOLS = REPO / "tools"
PY = sys.executable
FAILS, OK = [], 0


def check(name, cond, got=None):
    global OK
    if cond:
        OK += 1
    else:
        FAILS.append(name)
        print(f"FAIL {name}" + (f": {str(got)[-1500:]}" if got is not None else ""))


class Project:
    def __init__(self, base):
        self.root = base / "proj"
        (self.root / ".foundry").mkdir(parents=True)
        self.profile = self.root / ".foundry" / "foundry.toml"
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("FOUNDRY_", "GIT_", "GYM_"))}
        self.env.update(FOUNDRY_ROOT=str(self.root), FOUNDRY_MAIN=str(self.root), FOUNDRY_PATHS_OFFICE=str(base / "office"),
                        FOUNDRY_PATHS_STATE=str(base / "state.json"), PYTHONDONTWRITEBYTECODE="1",
                        GIT_AUTHOR_NAME="effort", GIT_AUTHOR_EMAIL="effort@example.invalid", GIT_COMMITTER_NAME="effort",
                        GIT_COMMITTER_EMAIL="effort@example.invalid", GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
        (base / "state.json").write_text(json.dumps({"shift": {"id": "s1", "crew_max": 9, "blocks": []}}), encoding="utf-8")
        self.write("")

    def write(self, more):
        self.profile.write_text('project = "Testbed"\n' + more, encoding="utf-8")

    def run(self, *args, **env):
        r = subprocess.run([str(a) for a in args], cwd=str(self.root), env={**self.env, **env}, capture_output=True,
                           text=True, encoding="utf-8", errors="replace", timeout=300)
        return r.returncode, (r.stdout or "") + (r.stderr or "")

    def tool(self, name, *args, **env):
        return self.run(PY, TOOLS / name, *args, **env)


def badge_line(out):
    return next((x[len("badge: "):] for x in out.splitlines() if x.startswith("badge: ")), "")


def table_cases(p):
    p.tool("office.py", "found", "--name", "f")
    mgr = badge_line(p.tool("office.py", "appoint", "--name", "m", "--session", "local_m")[1])
    rc, out = p.tool("office.py", "clock-in", "--badge", mgr)
    check("the manager clocks in", rc == 0, out)

    def hire(name, title, kind="temp"):
        return p.tool("office.py", "hire", "--by", mgr, "--name", name, "--title", title, "--kind", kind, "--job", "j",
                      "--eta", "30m")
    rc, out = hire("a", "reviewer")
    check("with no [effort] hire and the brief print no effort line", rc == 0 and "ffort:" not in out, out)
    p.write("[effort]\n")
    rc, out = hire("b", "reviewer")
    check("an empty [effort] prints no line", rc == 0 and "ffort:" not in out, out)

    p.write('[effort]\nreviewer = "high"\nscout = "low"\ntriager = "medium"\n')
    rc, out = hire("c", "reviewer", "session")
    check("hire prints the level and that the user opens a session at it",
          rc == 0 and "  effort: high ([effort] reviewer): ask the user to open the session at it" in out, out)
    brief = out.split("--- brief", 1)[-1]
    check("the brief has an Effort line, above the badge's own lines",
          0 < brief.find("\nEffort: high (") < brief.find("\nYour badge: "), brief)
    line = badge_line(out)
    p.tool("office.py", "clock-in", "--badge", line)
    rc, out = p.tool("office.py", "me", "--badge", line)
    check("me says it", rc == 0 and "your effort: high ([effort] reviewer)" in out, out)
    rc, out = hire("d", "triager")
    check("the title's level comes before its role's, and a temp gets it at the start",
          rc == 0 and "effort: medium ([effort] triager): pass it when you start the agent" in out, out)
    rc, out = hire("e", "cleaner")
    check("a title the table does not name reads its role's", rc == 0 and "effort: low ([effort] scout)" in out, out)

    for bad, said in (('[effort]\nreviewer = "hihg"\n', "`effort.reviewer` must be one of low, medium, high, xhigh, max, not 'hihg'"),
                      ("[effort]\nscout = 3\n", "`effort.scout` must be one of"), ('effort = "high"\n', "`effort` must be a table"),
                      ('[effort]\nscout = ["low"]\n', "`effort.scout` must be one of")):
        p.write(bad)
        rc, out = p.tool("office.py", "roster")
        check(f"{bad.strip()!r} is a profile error, exit 2", rc == 2 and said in out and "Traceback" not in out, out)
        rc, out = p.tool("foundry_profile.py", "where")
        check(f"`where` names it ({bad.strip()!r})", said in out and "Traceback" not in out, out)
    p.write('[effort]\nscout = "low"\n')
    rc, out = p.tool("office.py", "roster", FOUNDRY_EFFORT_SCOUT="fast")
    check("a level from the environment is checked too", rc == 2 and "FOUNDRY_EFFORT_SCOUT must be one of" in out, out)
    rc, out = p.tool("foundry_profile.py", "show", "effort.scout", FOUNDRY_EFFORT_SCOUT=" ")
    check("a blank one counts as unset", rc == 0 and "low" in out, out)
    rc, out = p.tool("foundry_profile.py", "show", "effort.scout", FOUNDRY_EFFORT_SCOUT="max ")
    check("one with a space after it (a Windows `set X=max & ...`) is the level", rc == 0 and "max" in out and "low" not in out, out)
    p.write("")


def example_case():
    text = (REPO / "profile" / "foundry.example.toml").read_text(encoding="utf-8")
    check("the starter profile sets no effort", "effort" not in tomllib.loads(text))
    m = re.search(r"^# \[effort\]\n((?:# \w+ = .*\n)+)", text, re.M)
    check("it comments a table in", m is not None)
    if m:
        doc = tomllib.loads(re.sub(r"^# ", "", m.group(0), flags=re.M))
        check("high for reviewer and grader, low for scout and triager",
              doc == {"effort": {"reviewer": "high", "grader": "high", "scout": "low", "triager": "low"}}, doc)
    check("it says the levels were measured on no project", "measured on no project yet" in text)


def lane_cases(p, base):
    template = REPO / "profile" / "gym" / "effort"
    check("the template has its three files", all((template / f).is_file() for f in ("lane.py", "prereg.json", "contract.md")))
    if not (template / "lane.py").is_file():
        return
    rc, out = p.run(PY, template / "lane.py")
    check("the template's own selftest passes", rc == 0 and "  ok   " in out, out)
    check("it reaches every label", all(f'"{w}", _run(' in (template / "lane.py").read_text(encoding="utf-8")
                                        for w in ("paid", "wasted", "saved", "lost", "even", "floor")))
    p.run("git", "init", "-q", "-b", "main")
    (p.root / ".gitignore").write_text("out/\n", encoding="utf-8")
    rc, out = p.tool("gym_init.py", "init", "--lane", "G1")
    check("init starts a gym", rc == 0, out)
    names = [f.name for f in (p.root / "gym").rglob("*")]
    check("init puts no effort lane in it", not any("effort" in n for n in names), names)
    rc, out = p.tool("gym_init.py", "check")
    check("check sees one lane", rc == 0 and "1 lane(s) (G1)" in out and "effort" not in out, out)
    # a project that keeps the tools has the template folder in its own tree
    kept = p.root / "scripts" / "foundry" / "templates" / "gym" / "effort"
    kept.mkdir(parents=True)
    for f in template.iterdir():
        if f.is_file():
            (kept / f.name).write_text(f.read_text(encoding="utf-8"), encoding="utf-8")
    rc, out = p.tool("gym_init.py", "check")
    check("check does not take the template folder for a lane", rc == 0 and "1 lane(s) (G1)" in out, out)
    rc, out = p.tool("lanes_for.py", "check")
    check("lanes_for.py check does not either", rc == 0 and "effort" not in out, out)
    rc, out = p.tool("lanes_for.py", "scripts/foundry/templates/gym/effort/lane.py")
    check("a change to the template moves no lane", not re.search(r"\bG\d", out), (rc, out))

    rc, out = p.tool("gym_init.py", "lane", "add", "G5", "--template", "effort")
    lane = next(iter((p.root / "gym" / "lanes").glob("g5_*.py")), None)
    check("lane add --template effort makes a lane of it", rc == 0 and lane is not None, out)
    if lane is None:
        return
    text = lane.read_text(encoding="utf-8")
    check("its name is filled in", 'LANE = "G5"' in text and "G1" not in text and "medians" not in text, text[:400])
    rc, out = p.tool("gym_init.py", "check")
    check("check reads it as a lane whose prereg is still a template",
          rc == 0 and "2 lane(s) (G1, G5)" in out and "G5: its prereg is still a template" in out, out)
    runner = p.root / "gym" / "run.py"
    rc, out = p.run(PY, runner, "dev", "G5")
    check("a dev run of it says MEASURING, never PASS", rc == 1 and "MEASURING" in out and "PASS" not in out, out)
    p.run("git", "add", "-A")
    p.run("git", "commit", "-q", "-m", "gym")
    rc, out = p.run(PY, runner, "counted", "G5")
    check("a counted run of it is refused", rc == 2 and "template" in out, out)
    # registered in words, with not one number: still no PASS
    pre = p.root / "gym" / "prereg" / "G5.json"
    doc = json.loads(pre.read_text(encoding="utf-8"))
    pre.write_text(json.dumps({**doc, "status": "registered"}), encoding="utf-8")
    rc, out = p.run(PY, runner, "dev", "G5")
    check("nor with only its status changed", rc == 1 and "PASS" not in out, out)

    # a project fills it in: the key, the arms and the numbers; then a rows file with a pair of each label
    spec = {  # unit: (found and eu at high, found and eu at low), of four facts
        "u1": (4, 900, 4, 300, "saved"), "u2": (4, 900, 1, 300, "lost"), "u3": (4, 300, 4, 900, "wasted"),
        "u4": (2, 300, 4, 900, "paid"), "u5": (4, 300, 4, 301, "even"), "u6": (0, 900, 0, 300, "floor"),
        "u7": (4, 900, 4, 0, "even"),  # 0 eu: no model answered, so it saves nothing
    }
    key = {u: [f"{u}-f{i}" for i in range(4)] for u in spec}
    lane.write_text(text.replace("\nKEY = {}\n", f"\nKEY = {json.dumps(key)}\n"), encoding="utf-8")
    pre.write_text(json.dumps({**doc, "arms": {"from": "high", "to": "low"}, "min_n": {"units": 5}, "reward": {
        "rate": 1.0, "acc_margin": 5, "eu_margin": 10, "max_lost": 50, "window_low": 0, "window_high": 1}}), encoding="utf-8")
    run = base / "rows"
    run.mkdir()

    def write(units, extra=()):
        rows = [{"unit": u, "arm": arm, "found": key[u][:n], "eu": eu} for u in units
                for arm, n, eu in (("high", spec[u][0], spec[u][1]), ("low", spec[u][2], spec[u][3]))]
        (run / "arms.jsonl").write_text("".join(json.dumps(r) + "\n" for r in [*rows, *extra]), encoding="utf-8")
        return p.run(PY, lane, "labels", run)
    rc, out = write(spec)
    got = {x.split()[0]: x.split()[-1] for x in out.splitlines() if re.match(r"u\d ", x)}
    check("filled in, it labels each pair of a rows file", rc == 0 and got == {u: v[4] for u, v in spec.items()}, out)
    check("and counts them", "labels: paid 1, wasted 1, saved 1, lost 1, even 2, floor 1" in out, out)
    # what the cheap arm did not earn is no reason for a PASS, however much less it cost
    for what, rows in (("a canned arm", lambda u: ((4, 900, {}), (4, 300, {"canned": True}))),
                       ("an arm of 0 eu", lambda u: ((4, 900, {}), (4, 0, {}))),
                       ("two arms that found nothing", lambda u: ((0, 900, {}), (0, 300, {})))):
        (run / "arms.jsonl").write_text("".join(
            json.dumps({"unit": u, "arm": arm, "found": key[u][:n], "eu": eu, **more}) + "\n"
            for u in spec for arm, (n, eu, more) in zip(("high", "low"), rows(u))), encoding="utf-8")
        rc, out = p.run(PY, lane, "labels", run)
        check(f"{what} gives no PASS by its price", rc == 0 and "saved 0" in out and "\nMEASURING: " in out, out)
    rc, out = write([u for u in spec if u != "u3"])
    check("a unit left out voids the run", "VOID" in out and "lack an arm: u3" in out, out)
    rc, out = write(spec, [{"unit": "u1", "arm": "low", "found": [], "eu": "cheap"}])
    check("a row with no whole number of eu voids it", "VOID" in out and "cannot be read" in out, out)


def guarded_cases(p, base):
    """Each tool stopped by an error inside its main(): run as a script, with one function it calls made to fail."""
    calls = {"gm.py": ["size"], "gym_init.py": ["check"], "founder.py": ["doctor"], "sweep.py": ["status", "--out", "x"],
             "findings.py": ["table", "x"]}
    boom = base / "boom.py"
    boom.write_text("import runpy, sys\n"
                    "sys.path.insert(0, sys.argv[1])\n"
                    "import foundry_profile as fp\n"
                    "def fails(*a, **k):\n    raise KeyError('a planted fault')\n"
                    "fp.handle_version = fails\n"
                    "sys.argv = sys.argv[2:]\n"
                    "runpy.run_path(sys.argv[0], run_name='__main__')\n", encoding="utf-8")
    for tool, args in calls.items():
        rc, out = p.run(PY, boom, TOOLS, TOOLS / tool, *args)
        check(f"{tool}: an error it did not expect is one line, exit 2",
              rc == 2 and f"{tool}: stopped by an error it did not expect" in out and "Traceback" not in out
              and len(out.strip().splitlines()) == 1, (rc, out))
        rc, out = p.run(PY, boom, TOOLS, TOOLS / tool, *args, FOUNDRY_DEBUG="1")
        check(f"{tool}: FOUNDRY_DEBUG=1 prints the traceback", rc == 2 and "Traceback" in out, (rc, out))


def main():
    with tempfile.TemporaryDirectory(prefix="foundry-effort-") as td:
        base = Path(td).resolve()
        p = Project(base)
        table_cases(p)
        example_case()
        guarded_cases(p, base)
        lane_cases(p, base)
    print(f"effort_test: {OK} ok, {len(FAILS)} failed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
