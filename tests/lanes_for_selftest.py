#!/usr/bin/env python3
"""lanes_for.py's own cases: `python tests/lanes_for_selftest.py`, or `python tools/lanes_for.py selftest`."""
import os
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # nothing is written outside the temp folder, a .pyc included
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import foundry_profile as fp  # noqa: E402
from lanes_for import (  # noqa: E402
    NOT_BUILT, TABLE_NAME, changed_files, check_table, lane_names, lanes_in, load, match, order, path_match,
    report, unit_closure
)

SELFTEST_TABLE = """\
version = 1
[always]
paths = ["requirements.lock", "gym/gym_kit.py", "gym/tools/"]
[broad]
paths = ["src/", "tools/", "requirements.lock"]
[units.util]
dir = "src/util"
[units.core]
dir = "src/core"
needs = ["util"]
[units.app]
dir = "src/app"
needs = ["core"]
[units.paint]
dir = "src/paint"
[units.spare]
dir = "src/spare"
[units.harness]
dir = "tools/harness"
needs = ["core"]
own_paths = false
[groups.harness]
paths = ["tools/harness/main.py", "tools/harness/run_*.py"]
units = ["harness"]
[lanes.G1]
paths = ["gym/lanes/g1.py", "gym/prereg/G1.md", "data/g1/"]
units = ["app"]
[lanes.G2]
paths = ["gym/lanes/g2.py"]
uses = ["harness"]
[lanes.G3]
paths = ["gym/lanes/g3.py"]
units = ["util", "plug"]
[lanes.G10]
paths = ["gym/lanes/g10.py"]
broad = true
"""


def selftest():
    """This tool's rules on a scratch tree; nothing of the project is read, and nothing is written outside the temp
    folder."""
    import io
    import tempfile
    tmp = Path(tempfile.mkdtemp(prefix="foundry-lanes-selftest-")).resolve()  # its real name, so paths compare
    cases = fp.Cases("lanes_for")
    expect = cases.expect
    try:
        root, gym = tmp / "repo", tmp / "repo" / "gym"
        gym.mkdir(parents=True)
        (gym / TABLE_NAME).write_text(SELFTEST_TABLE, encoding="utf-8")
        (gym / "run.py").write_text('import x\nLANES = {\n    "G1": 1,\n    "G2": 2,\n    "G10": 3,\n    "G3": 4,\n}\n', encoding="utf-8")
        plug = root / "plugins" / "plug"
        plug.mkdir(parents=True)
        (plug / "unit.toml").write_text('[package]\nname = "plug"\n[dependencies]\nextra = { path = "../extra", optional = true }\n'
                                        'paint = { path = "x", default-features = false }\nelsewhere = "1"\n', encoding="utf-8")
        (root / "plugins" / "extra").mkdir()
        (root / "plugins" / "extra" / "unit.toml").write_text('[package]\nname = "extra"\n', encoding="utf-8")
        man = ["plugins/*/unit.toml"]
        pats = list(NOT_BUILT)
        rules, units, problems = load(root, gym, man)
        sel = lambda *files: order(match(list(files), rules, units, pats), gym)  # noqa: E731

        expect("the table loads without problems", not problems, problems)
        expect("lane names come from run.py as text, in its order", lane_names(gym) == ["G1", "G2", "G10", "G3"], lane_names(gym))
        expect("a lane's own path selects it", sel("gym/lanes/g1.py") == ["G1"], sel("gym/lanes/g1.py"))
        expect("a folder prefix selects by any file under it", sel("data/g1/a/b.bin") == ["G1"], sel("data/g1/a/b.bin"))
        expect("a unit's file selects the lanes that name the unit, and the broad lane",
               sel("src/app/main.py") == ["G1", "G10"], sel("src/app/main.py"))
        expect("a needed unit's file selects every lane that reaches it (G1 via app, G2 via its group)",
               sel("src/core/x.py") == ["G1", "G2", "G10"], sel("src/core/x.py"))
        expect("a unit needed two steps away is reached", sel("src/util/u.py") == ["G1", "G2", "G10", "G3"], sel("src/util/u.py"))
        expect("a unit in no lane selects only the broad lane", sel("src/spare/p.py") == ["G10"], sel("src/spare/p.py"))
        expect("a unit's tests/ file and its notes select nothing, the broad lane included",
               sel("src/core/tests/t.py", "src/app/README.md", "src/util/examples/e.py") == [],
               sel("src/core/tests/t.py", "src/app/README.md", "src/util/examples/e.py"))
        expect("a path rule still selects a file the not-built rule covers",
               order(match(["gym/prereg/G1.md"], rules, units, pats), gym) == ["G1"])
        expect("a unit with own_paths = false gives no folder rule: only its listed files select its lanes",
               sel("tools/harness/other.py") == ["G10"] and sel("tools/harness/main.py") == ["G2", "G10"]
               and sel("tools/harness/run_g2.py") == ["G2", "G10"], (sel("tools/harness/other.py"), sel("tools/harness/main.py")))
        expect("an always path selects every lane", sel("requirements.lock") == ["G1", "G2", "G10", "G3"]
               and sel("gym/tools/png.py") == ["G1", "G2", "G10", "G3"], sel("requirements.lock"))
        expect("a docs-only change selects no lane", sel("docs/ROADMAP.md", "README.md", "docs/research/note.md") == [])
        expect("a unit read from a manifest is a unit; its optional need is followed from a lane that names it",
               sel("plugins/plug/a.py") == ["G3"] and sel("plugins/extra/a.py") == ["G3"],
               (sel("plugins/plug/a.py"), sel("plugins/extra/a.py")))
        expect("an edge with default-features = false is followed, but not that unit's optional needs",
               "paint" in unit_closure(["plug"], units) and "elsewhere" not in units, unit_closure(["plug"], units))
        deep = {"a": ("a", {"b": (False, False)}, True), "b": ("b", {"c": (True, True)}, True), "c": ("c", {}, True)}
        expect("an optional need behind a no-defaults edge is not followed; from the unit itself it is",
               sorted(unit_closure(["a"], deep)) == ["a", "b"] and sorted(unit_closure(["b"], deep)) == ["b", "c"])
        expect("without the manifests the lane names an unknown unit, and the table check says so",
               any("G3 names unknown unit plug" in p for p in load(root, gym, [])[2]), load(root, gym, [])[2])

        buf = io.StringIO()
        report(["src/core/x.py", "docs/a.md"], rules, units, explain=True, out=buf, gym=gym, patterns=pats)
        text = buf.getvalue()
        expect("the report prints a lane per line with its rule, in run.py's order, and --explain the loose paths",
               text.splitlines()[0].startswith("G1    # unit core (via app)") and "G2    # harness: unit core (via harness)" in text
               and "G10   # broad" in text and "# watched by no lane:\n        docs/a.md" in text
               and text.index("G2 ") < text.index("G10"), text)

        buf = io.StringIO()
        cf = check_table(root, gym, man, out=buf)
        expect("check passes on the scratch table and lists the units no lane reads",
               not cf and "lanes in run.py: 4; in the table: 4" in buf.getvalue()
               and "units no lane reads: spare" in buf.getvalue(), (cf, buf.getvalue()))
        expect("a lane in a comment is no lane; either quote names one; a brace in a value ends nothing",
               lanes_in('LANES = {\n    "G1": "a}b",  # "G9": "retired",\n    # "G8": "gone",\n    \'G2\': "x",\n}\n') == ["G1", "G2"]
               and lanes_in("x = 1\n") is None and lanes_in("LANES = {}\n") == [],
               lanes_in('LANES = {\n    "G1": "a}b",  # "G9": "retired",\n    # "G8": "gone",\n    \'G2\': "x",\n}\n'))
        expect("a run.py Python cannot parse is read as text, comments left out",
               lanes_in('def broken(:\nLANES = {\n    "G1": 1,  # "G9": 2\n    \'G2\': 2,\n}\n') == ["G1", "G2"])
        (gym / "run.py").write_text('LANES = {"G1": 1, "G2": 2, "G10": 3, "G4": 5}\n', encoding="utf-8")
        cf = check_table(root, gym, man, out=io.StringIO())
        expect("check fails for a lane in run.py with no entry, and for an entry that is not a lane",
               any("lane G4 has no entry" in f for f in cf) and any("has G3, which is not" in f for f in cf), cf)
        (gym / "run.py").unlink()
        expect("with no run.py yet, lanes are ordered by name and nothing crashes",
               lane_names(gym) == [] and sel("requirements.lock") == ["G1", "G10", "G2", "G3"], sel("requirements.lock"))
        expect("path_match: a prefix, an exact file, a glob, and a near miss",
               path_match("a/b/c.py", "a/b/") and path_match("a/b", "a/b") and path_match("a/b/c.py", "a/b")
               and path_match("a/x/c.py", "a/*/c.py") and not path_match("a/bc.py", "a/b"))

        # a range and one commit, through git, in a scratch repository (identity by environment, no config written)
        genv = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        genv.update(GIT_AUTHOR_NAME="selftest", GIT_AUTHOR_EMAIL="selftest@example.invalid", GIT_COMMITTER_NAME="selftest",
                    GIT_COMMITTER_EMAIL="selftest@example.invalid", GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")

        def git(*args):
            return subprocess.run(["git", "-c", "commit.gpgsign=false", "-c", "core.autocrlf=false", *args], cwd=root,
                                  capture_output=True, text=True, env=genv)
        try:
            have_git = git("init", "-q", "-b", "main").returncode == 0
        except OSError:
            have_git = False
        if not have_git:
            print("  skip the git cases: git is not on the PATH")
        else:
            for f in ("src/app/main.py", "src/paint/p.py", "docs/a.md"):
                (root / f).parent.mkdir(parents=True, exist_ok=True)
                (root / f).write_text("1\n", encoding="utf-8")
            git("add", "-A")
            git("commit", "-q", "-m", "base")
            (root / "src/app/main.py").write_text("2\n", encoding="utf-8")
            git("commit", "-q", "-am", "app")
            (root / "docs/a.md").write_text("2\n", encoding="utf-8")
            git("commit", "-q", "-am", "docs")
            git("mv", "src/app/main.py", "src/paint/main.py")
            git("commit", "-q", "-m", "move")
            one = changed_files("HEAD~2", root, genv)
            expect("one commit means its diff against its first parent", one == ["src/app/main.py"], one)
            expect("a docs-only commit selects no lane", sel(*changed_files("HEAD~1", root, genv)) == [])
            rng = changed_files("HEAD~3..HEAD~1", root, genv)
            expect("a range lists every path it touches", sorted(rng) == ["docs/a.md", "src/app/main.py"], rng)
            moved = changed_files("HEAD", root, genv)
            expect("a moved file shows both its old and its new path, so the lane it left is selected",
                   sorted(moved) == ["src/app/main.py", "src/paint/main.py"] and "G1" in sel(*moved), moved)
            (root / "src/app").mkdir(parents=True, exist_ok=True)
            (root / "src/app/caf\u00e9 menu.txt").write_text("1\n", encoding="utf-8")
            git("add", "-A")
            git("commit", "-q", "-m", "a name git would quote")
            odd = changed_files("HEAD", root, genv)
            expect("a path with a non-ASCII letter comes as it is, and selects its lane",
                   odd == ["src/app/caf\u00e9 menu.txt"] and "G1" in sel(*odd), odd)
            try:
                changed_files("no-such-rev", root, genv)
                expect("a bad range is a clear error", False, "no SystemExit")
            except SystemExit as e:
                expect("a bad range is a clear error", "failed" in str(e), e)
    finally:
        fp.remove_tree(tmp)
    expect("the selftest leaves no temp folder behind", not tmp.exists(), tmp)
    return cases.report(listed=False)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # a console may default to a legacy code page
    sys.exit(selftest())
