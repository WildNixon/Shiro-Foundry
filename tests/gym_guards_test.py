#!/usr/bin/env python3
"""Tests of the gym's guards: `python tests/gym_guards_test.py`.

  - gym_init.py and lanes_for.py started in one worktree with the script of another checkout say so and neither write
    into the other gym nor call it sound; the ways they are normally started see no change
  - a counted run whose series holds points of another prereg or grader version is refused before the collect, and
    gym_init.py check names the same git mv
  - Series(fresh=True) never writes over an archive
  - what the refusal of a changed contract tells the grader to do is what makes the runner take the prereg

Everything is made in a temp folder: a scratch project with its own copy of the tools, and a linked worktree of it.
"""
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
PY = sys.executable
OK, FAILS = [], []


def check(name, cond, got=None):
    (OK if cond else FAILS).append(name)
    if not cond:
        print(f"FAIL {name}" + (f": {str(got)[-900:]}" if got is not None else ""))


def environment(base):
    env = {k: v for k, v in os.environ.items() if not k.startswith(("FOUNDRY_", "GIT_", "GYM_"))}
    (base / "tmp").mkdir()
    env.update(PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8", GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.invalid",
               GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.invalid", GIT_CONFIG_GLOBAL=os.devnull,
               GIT_CONFIG_NOSYSTEM="1", TMP=str(base / "tmp"), TEMP=str(base / "tmp"), TMPDIR=str(base / "tmp"))
    return env


def run(env, cwd, *args, **more):
    """(exit code, stdout, stderr) of one command."""
    r = subprocess.run([str(a) for a in args], cwd=str(cwd), env={**env, **more}, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=300)
    return r.returncode, r.stdout, r.stderr


def snapshot(folder):
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in sorted(folder.rglob("*")) if p.is_file()}


def project(base, env):
    """A project with the tools in scripts/foundry, a gym with lane G1, everything committed."""
    root = base / "proj"
    tools = root / "scripts" / "foundry"
    tools.mkdir(parents=True)
    for f in (REPO / "tools").glob("*.py"):
        shutil.copy(f, tools / f.name)
    shutil.copytree(REPO / "profile" / "gym", tools / "templates" / "gym", ignore=shutil.ignore_patterns("__pycache__"))
    (root / ".foundry").mkdir()
    (root / ".foundry" / "foundry.toml").write_text('project = "proj"\n', encoding="utf-8")
    (root / ".gitignore").write_text("/out/\n__pycache__/\n", encoding="utf-8")
    git(env, root, "init", "-q", "-b", "main")
    code, out, err = run(env, root, PY, "scripts/foundry/gym_init.py", "init")
    check("init by the main checkout's own copy, from its top", code == 0, out + err)
    git(env, root, "add", "-A")
    git(env, root, "commit", "-q", "-m", "base")
    return root


def git(env, root, *args):
    code, out, err = run(env, root, "git", "-c", "commit.gpgsign=false", "-c", "core.autocrlf=false", *args)
    if code:
        raise SystemExit(f"git {' '.join(args)}: {out}{err}")
    return out


def worktree_cases(base, root, env):
    wt = root / ".claude" / "worktrees" / "g2"  # where a crew's worktrees lie: inside the main checkout's folder
    git(env, root, "worktree", "add", "-q", "--detach", str(wt))
    main_gym, main_lanes = root / "scripts" / "foundry" / "gym_init.py", root / "scripts" / "foundry" / "lanes_for.py"
    before = snapshot(root / "gym")
    own = (wt / "scripts" / "foundry" / "gym_init.py").as_posix()
    for args in (("init",), ("lane", "add", "G2")):
        code, out, err = run(env, wt, PY, main_gym, *args)
        check(f"{' '.join(args)} by the main checkout's script from a worktree is refused (exit 3) and names the worktree's copy",
              code == 3 and err.startswith("refused: ") and own in err and len(err.strip().splitlines()) == 1, (code, out, err))
    check("and it wrote nothing in either gym", snapshot(root / "gym") == before == snapshot(wt / "gym"))
    code, out, err = run(env, wt / "gym", PY, main_gym, "lane", "add", "G2")
    check("the same from a subfolder of the worktree", code == 3 and snapshot(root / "gym") == before, (code, out, err))
    code, out, err = run(env, root, PY, own, "lane", "add", "G2")
    check("a worktree's script from the main checkout is refused too",
          code == 3 and snapshot(wt / "gym") == before and main_gym.as_posix() in err, (code, out, err))

    # a broken gym in the worktree, a sound one in the main checkout: no check may say ok for the wrong one
    table = wt / "gym" / "lane-inputs.toml"
    kept = table.read_text(encoding="utf-8")
    table.write_text(kept.replace("[lanes.G1]", "[lanes.G9]"), encoding="utf-8")
    for tool, name in ((main_gym, "gym_init.py"), (main_lanes, "lanes_for.py")):
        code, out, err = run(env, wt, PY, tool, "check")
        check(f"{name} check by the main checkout's script from a worktree is no pass: exit 3, no result, both checkouts named",
              code == 3 and not out.strip() and wt.as_posix() in err and "nothing was" in err, (code, out, err))
        code, out, err = run(env, wt, PY, f"scripts/foundry/{name}", "check")
        check(f"{name} check by the worktree's own copy reads the worktree's gym", code == 1 and "G9" in out, (code, out, err))
        code, out, err = run(env, root, PY, f"scripts/foundry/{name}", "check")
        check(f"{name} check in the main checkout is as it was", code == 0 and not err.strip(), (code, out, err))
        code, out, err = run(env, base, PY, tool, "check")
        check(f"{name} check from outside the repository is as it was", code == 0 and not err.strip(), (code, out, err))
        code, out, err = run(env, wt, PY, tool, "check", FOUNDRY_ROOT=str(wt))
        check(f"{name}: FOUNDRY_ROOT names the checkout, so the main script then reads the worktree's", code == 1 and "G9" in out, (code, out, err))
        # as inside a git hook: git's own variables must not hide which tree the shell stands in, nor invent another
        code, out, err = run(env, root, PY, tool, "check", GIT_DIR=str(root / ".git"), GIT_INDEX_FILE=str(root / ".git" / "index"))
        check(f"{name} check in a git hook of the main checkout is as it was", code == 0 and not err.strip(), (code, out, err))
    table.write_text(kept, encoding="utf-8")

    code, out, err = run(env, wt, PY, main_lanes, "--files", "gym/run.py")
    check("lanes_for.py --files from a worktree still answers, after a note naming the checkout it read",
          code == 0 and out.startswith("G1") and err.startswith("note: ") and root.as_posix() in err, (code, out, err))
    code, out, err = run(env, root, PY, main_lanes, "--files", "gym/run.py")
    check("lanes_for.py --files in the main checkout prints no note", code == 0 and out.startswith("G1") and not err.strip(), (code, out, err))

    code, out, err = run(env, wt, PY, "scripts/foundry/gym_init.py", "lane", "add", "G2")
    check("lane add by the worktree's own copy writes there and only there",
          code == 0 and (wt / "gym" / "prereg" / "G2.json").is_file() and snapshot(root / "gym") == before, (code, out, err))
    check("and the check it says to run next is that copy's", f"{own} check" in out, out)
    (wt / "scripts" / "foundry" / "gym_init.py").unlink()
    code, out, err = run(env, wt, PY, main_gym, "check")
    check("a worktree with no copy of the script is told of FOUNDRY_ROOT", code == 3 and "FOUNDRY_ROOT to " + wt.as_posix() in err, (code, out, err))
    git(env, root, "worktree", "remove", "--force", str(wt))


def series_cases(root, env):
    gym = root / "gym"
    pre, ser, lane, contract = gym / "prereg" / "G1.json", gym / "series" / "G1.json", gym / "lanes" / "g1_example.py", gym / "contracts" / "G1-artifacts.md"

    def register(prereg_id, **more):
        doc = json.loads(pre.read_text(encoding="utf-8"))
        doc.update(status="registered", prereg_id=prereg_id, written_at="2030-01-01T00:00:00+00:00", written_before="no counted data", **more)
        doc["contract"].update(path="gym/contracts/G1-artifacts.md", sha256=hashlib.sha256(contract.read_bytes()).hexdigest())
        pre.write_text(json.dumps(doc, indent=1), encoding="utf-8", newline="\n")

    def commit():
        git(env, root, "add", "-A")
        git(env, root, "commit", "-q", "-m", "step")

    def counted():
        return run(env, root, PY, "gym/run.py", "counted", "G1")

    def checked():
        return run(env, root, PY, "scripts/foundry/gym_init.py", "check")

    def folders():
        d = root / "out" / "gym" / "G1"
        return len(list(d.iterdir())) if d.is_dir() else 0

    register("G1-v1-x")
    commit()
    code, out, err = counted()
    check("the first counted run takes over the empty series", code == 1 and len(json.loads(ser.read_text(encoding="utf-8"))["points"]) == 1, (code, out, err))
    commit()
    code, out, err = checked()
    check("gym_init check: a series of this prereg and grader is no problem", code == 0, (code, out, err))
    code, out, err = counted()
    check("a second run under the same prereg and grader adds its point", code == 1 and len(json.loads(ser.read_text(encoding="utf-8"))["points"]) == 2, (code, out, err))
    commit()

    register("G1-v2-x")
    commit()
    held, ran = ser.read_bytes(), folders()
    code, out, err = counted()
    move = [line.split("git mv ", 1)[1].split() for line in err.splitlines() if "git mv " in line]
    check("under a new prereg id it is refused: exit 2, before any run folder, the series untouched",
          code == 2 and folders() == ran and ser.read_bytes() == held and "G1-v1-x" in err and "G1-v2-x" in err, (code, out, err))
    check("the refusal gives the git mv", bool(move) and len(move[0]) == 2 and move[0][0] == "gym/series/G1.json", err)
    code, out, err = checked()
    check("gym_init check says it beforehand, with the same git mv", code == 1 and bool(move) and "git mv " + " ".join(move[0]) in out and "1 problem(s)" in out, (code, out, err))
    # what check reads of the lane: the file LANES names, its own top level, with no word of its own on stderr
    helper = gym / "lanes" / "g1_helpers.py"
    helper.write_text('GRADER_VERSION = "not this one"\nif __name__ == "__main__":\n    print("ok")\n', encoding="utf-8")
    good = lane.read_text(encoding="utf-8")
    lane.write_text(good.replace('GRADER_VERSION = "g1-v1"', 'GRADER_VERSION = "g1-v2"\nDIGITS = "\\d"\n\n\nclass Stub:\n    GRADER_VERSION = "stub"\n'),
                    encoding="utf-8", newline="\n")
    code, out, err = checked()
    check("check reads the version in the file LANES names, at its top level, and prints none of Python's warnings of it",
          code == 1 and "now 'g1-v2'" in out and "cannot be told" not in out and "stub" not in out and not err.strip(), (code, out, err))
    lane.write_text(good, encoding="utf-8", newline="\n")
    helper.unlink()
    runner = gym / "run.py"
    text = runner.read_text(encoding="utf-8")
    runner.write_text(text.replace('"prereg": prereg.get("prereg_id", "")}', '"bank": prereg.get("bank", "")}'), encoding="utf-8", newline="\n")
    code, out, err = checked()
    check("a runner whose points are measured under something else is not judged by the starter's rule", code == 0 and "another instrument" not in out, (code, out, err))
    runner.write_text(text, encoding="utf-8", newline="\n")
    if move:
        git(env, root, "mv", *move[0])
        commit()
        code, out, err = checked()
        check("after the move check has no problem", code == 0, (code, out, err))
        code, out, err = counted()
        check("after the move the run goes, into a new series", code == 1 and len(json.loads(ser.read_text(encoding="utf-8"))["points"]) == 1, (code, out, err))
        check("and the old points are kept", (root / move[0][1]).read_bytes() == held)
        commit()

    lane.write_text(lane.read_text(encoding="utf-8").replace('GRADER_VERSION = "g1-v1"', 'GRADER_VERSION = "g1-v2"'), encoding="utf-8", newline="\n")
    commit()
    ran = folders()
    code, out, err = counted()
    check("under a new GRADER_VERSION it is refused too, and the name it gives is not the archive already there",
          code == 2 and folders() == ran and "g1-v2" in err and not (root / err.strip().split()[-1]).exists(), (code, out, err))
    code, out, err = checked()
    check("gym_init check reads GRADER_VERSION in the lane file", code == 1 and "now 'g1-v2'" in out and out.count("PROBLEM") == 1, (code, out, err))
    lane.write_text(lane.read_text(encoding="utf-8").replace('GRADER_VERSION = "g1-v2"', 'GRADER_VERSION = "g1-" + "v2"'), encoding="utf-8", newline="\n")
    code, out, err = checked()
    check("a GRADER_VERSION that is no plain text is a note, not a guess", code == 0 and "cannot be told" in out, (code, out, err))
    git(env, root, "checkout", "-q", "--", "gym/lanes/g1_example.py")
    ser.write_text("{cut off", encoding="utf-8")
    commit()
    code, out, err = counted()
    check("a series that cannot be read is refused before the collect as well", code == 2 and folders() == ran and "series" in err, (code, out, err))
    ser.write_text('{"meta": {"lane": "G1", "grader": "g1-v2", "prereg": "G1-v2-x"}, "points": []}\n', encoding="utf-8")
    commit()

    # a changed contract: the refusal's own words, followed, end the refusal
    old = hashlib.sha256(contract.read_bytes()).hexdigest()
    contract.write_text(contract.read_text(encoding="utf-8") + "\n2030-01-02: one more line.\n", encoding="utf-8", newline="\n")
    commit()
    code, out, err = counted()
    c2, out2, _ = checked()
    check("a changed contract: the runner and check both say contract.sha256 in place, the old value in a dated amendment",
          code == 2 and c2 == 1 and all("contract.sha256 in place" in t and "contract_sha256_before" in t for t in (err, out2)), (err, out2))
    register("G1-v2-x", amendments=[{"id": "A1", "contract_sha256_before": old}])
    commit()
    code, out, err = counted()
    check("done that way, the counted run is not refused", code == 1 and folders() == ran + 1, (code, out, err))
    for f in ("prereg/G1.json", "effort/prereg.json"):
        said = json.loads((REPO / "profile" / "gym" / f).read_text(encoding="utf-8"))["contract"]["comment"]
        check(f"the template {f} says the same", "in place" in said and "contract_sha256_before" in said and "never by editing" not in said, said)


def archive_cases(base):
    kits = [REPO / "profile" / "gym" / "gym_kit.py", REPO / "skills" / "gym" / "scripts" / "gym_kit.py"]
    check("the two copies of gym_kit.py are the same bytes", kits[0].read_bytes() == kits[1].read_bytes())
    spec = importlib.util.spec_from_file_location("kit_under_test", kits[0])
    kit = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(kit)
    real, kit.time = kit.time, type("Clock", (), {"time": staticmethod(lambda: 1.0), "strftime": staticmethod(lambda *a: "20300101-000000")})
    d = base / "kit"
    d.mkdir()
    path = str(d / "G1.json")
    try:
        names = []
        for i in range(3):
            kit.Series(path).append({"n": i})
            names.append(kit.Series(path, fresh=True).archived)
        kept = [json.loads(Path(n).read_text(encoding="utf-8"))["points"][0]["n"] for n in names]
        check("three fresh starts in one second leave three archives, each with its points", len(set(names)) == 3 and kept == [0, 1, 2], (names, kept))
        check("the first keeps the plain stamp", names[0] == path + ".archived-20300101-000000", names)
        kit.Series(path).append({"n": 9})
        real_replace = kit.os.replace

        def refuse(*a):
            raise PermissionError("held open")

        before = sorted(p.name for p in d.iterdir())
        kit.os.replace = refuse
        try:
            kit.Series(path, fresh=True)
            failed = False
        except PermissionError:
            failed = True
        finally:
            kit.os.replace = real_replace
        check("a move that fails leaves the series where it was, and no empty archive", failed and before == sorted(p.name for p in d.iterdir()))
        kit.Series(path).append({"n": 10})

        def interrupted(*a):  # Ctrl+C just after the move: it is done, and the archive is all there is
            real_replace(*a)
            raise KeyboardInterrupt

        kit.os.replace = real_replace
        kept = {p.name for p in d.iterdir()}
        kit.os.replace = interrupted
        try:
            kit.Series(path, fresh=True)
        except KeyboardInterrupt:
            pass
        finally:
            kit.os.replace = real_replace
        new = [p for p in d.iterdir() if p.name not in kept]
        check("an interrupt after the move does not take the archive with it",
              len(new) == 1 and [p["n"] for p in json.loads(new[0].read_text(encoding="utf-8"))["points"]] == [9, 10], new)
    finally:
        kit.time = real


def main():
    sys.dont_write_bytecode = True
    with tempfile.TemporaryDirectory(prefix="foundry-gym-guards-") as td:
        base = Path(os.path.realpath(td))
        env = environment(base)
        archive_cases(base)
        root = project(base, env)
        worktree_cases(base, root, env)
        series_cases(root, env)
    print(f"gym_guards_test: {len(OK)} ok, {len(FAILS)} failed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
