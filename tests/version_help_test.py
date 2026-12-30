#!/usr/bin/env python3
"""One version, and asking for help never runs anything: `python tests/version_help_test.py`.

  - every tool in tools/ answers `--version` with the VERSION of foundry_profile.py;
  - README, CHANGELOG and HOLES state that version;
  - `--help` and `-h` on every command of every tool exit 0, print something, and change no file.

The tools are found in the folder and their commands in their own --help, so a new one is covered without a line here.
The commands run in a scratch project with no profile and no resource, in a temp folder.
"""
import os
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
TOOLS = sorted((REPO / "tools").glob("*.py"))
PY = sys.executable
FAILS, OK = [], 0
# commands that a tool's own help does not list in the form read below, and commands with a second word
MORE = {
    "board.py": ["decide list", "decide ask", "queue list", "queue add", "shift blocks", "fail set", "rota slots"],
    "flow.py": ["graph", "graph show", "graph seed", "graph verify", "graph node", "selftest --logic"],
    "founder.py": ["push new"],
    "gym_init.py": ["lane add"],
    "lanes_for.py": ["main..HEAD", "--files a.py"],
    "office.py": ["selftest"],
    "journal.py": ["selftest"],
    "plan_flow.py": ["list", "new x", "build", "build x", "selftest", "edges x", "show x M1", "trace x M1"],
    "rq.py": ["selftest"],
    "sweep.py": ["selftest"],
}


def check(name, cond, got=None):
    global OK
    if cond:
        OK += 1
    else:
        FAILS.append(name)
        print(f"FAIL {name}" + (f": {str(got)[-800:]}" if got is not None else ""))


def commands(tool, text):
    """The commands a tool's --help names: argparse's {a,b,c}, else the word after the tool's name in its docstring."""
    m = re.search(r"\{([a-z_][\w,-]*)\}", text) if text.startswith("usage:") else None
    if m:
        found = m[1].split(",")
    else:
        found = re.findall(rf"(?:^|[\s`]){re.escape(tool)} +([a-z][\w-]*)", text, re.M)
        found += [w for m in re.findall(rf"{re.escape(tool)} +([a-z][\w-]*(?:\|[a-z][\w-]*)+)", text) for w in m.split("|")]
    return sorted(set(found) | set(MORE.get(tool, [])))


def snapshot(folder):
    return {p.relative_to(folder).as_posix(): p.read_bytes() if p.is_file() else None for p in folder.rglob("*")
            if "/.git/" not in p.as_posix()}


def main():
    version = re.search(r'^VERSION = "([^"]+)"', (REPO / "tools" / "foundry_profile.py").read_text(encoding="utf-8"), re.M)[1]
    for name, pattern in (("README.md", r"^Version (\d+\.\d+\.\d+)\b"), ("CHANGELOG.md", r"^## (\d+\.\d+\.\d+)\b"),
                          ("docs/HOLES.md", r"\bat (\d+\.\d+\.\d+)\b")):
        m = re.search(pattern, (REPO / name).read_text(encoding="utf-8"), re.M)
        check(f"{name} states the version of tools/foundry_profile.py ({version})", m and m[1] == version, m and m[1])

    with tempfile.TemporaryDirectory(prefix="foundry-help-", ignore_cleanup_errors=True) as td:
        root = Path(td).resolve() / "proj"
        root.mkdir()
        env = {k: v for k, v in os.environ.items() if not k.startswith(("FOUNDRY_", "GIT_"))}
        env.update(FOUNDRY_ROOT=str(root), FOUNDRY_MAIN=str(root), PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8",
                   GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
        subprocess.run(["git", "init", "-q", str(root)], env=env, capture_output=True, timeout=60)

        def run(args):
            r = subprocess.run([PY, str(REPO / "tools" / args[0]), *args[1:]], cwd=str(root), env=env, capture_output=True,
                               text=True, encoding="utf-8", errors="replace", timeout=300, stdin=subprocess.DEVNULL)
            return args, r.returncode, r.stdout or "", r.stderr or ""

        before = snapshot(root)
        with ThreadPoolExecutor(max_workers=2) as pool:
            for args, rc, out, err in pool.map(run, [[t.name, "--version"] for t in TOOLS]):
                check(f"{args[0]} --version", rc == 0 and out.split()[:2] == [args[0], version] and not err, (rc, out, err))
            tops = {}
            for args, rc, out, err in pool.map(run, [[t.name, h] for t in TOOLS for h in ("--help", "-h")]):
                check(" ".join(args), rc == 0 and out.strip() and not err, (rc, out, err))
                tops[args[0]] = out
            asks = [[t.name, *c.split(), h] for t in TOOLS for c in commands(t.name, tops[t.name]) for h in ("--help", "-h")]
            asked = {t.name: sum(1 for a in asks if a[0] == t.name) for t in TOOLS}
            parts = {n for n, text in tops.items() if n != "flow_graph.py" and re.search(r"has no commands of its own|^A part of \w+\.py, not a command", text + (REPO / "tools" / n).read_text(encoding="utf-8"), re.M)}
            check("the commands of every tool were found", all(n >= 2 for t, n in asked.items() if t != "flow_graph.py" and t not in parts)
                  and asked.get("office.py", 0) > 30 and asked.get("board.py", 0) > 20, asked)
            for args, rc, out, err in pool.map(run, asks):
                check(" ".join(args), rc == 0 and out.strip() and "selftest: " not in out and not err, (rc, out, err))
        after = snapshot(root)
        for more in (["--help", "graph", "seed"], ["--root=.", "graph", "show", "--help"]):
            args, rc, out, err = run(["flow.py", *more])
            check(f"flow.py {' '.join(more)}", rc == 0 and out.strip() and "no graph asset" not in out and not err, (rc, out, err))
        for t in ("flow.py", "plan_flow.py"):
            args, rc, out, err = run([t, "selftest", "--help"])
            check(f"{t} selftest --help does not say it reads temp folders only: it reads the project", "on temp folders" not in out, out)
        check("asking changed no file", after == before, sorted(set(after) ^ set(before)))
        args, rc, out, err = run(["rq.py", "status"])
        check("rq.py still refuses a command where no resource is named", rc == 2 and "names no shared resource" in out + err, (rc, out, err))
        (root / ".foundry").mkdir()
        (root / ".foundry" / "foundry.toml").write_text("[broken", encoding="utf-8")
        for t in TOOLS:
            rcs = [run([t.name, w])[1] for w in ("--version", "--help")]
            check(f"{t.name} answers --version and --help with a profile that cannot be read", rcs == [0, 0], rcs)
        for args in (["office.py", "roster", "--help"], ["board.py", "decide", "list", "--help"], ["rq.py", "run", "-h"],
                     ["journal.py", "selftest", "--help"]):
            check(f"so does {' '.join(args)}", run(args)[1] == 0, run(args))
        args = ["rq.py", "run", "--id", "EMP-01", "--job", "x", "python", "x.py", "--help"]
        check("but not a command that runs another program's --help", run(args)[1] == 2 and "cannot be read" in run(args)[3], run(args))
        check("and a command is still stopped by it", run(["rq.py", "status"])[1] == 2)
    print(f"version_help_test: {OK} ok, {len(FAILS)} failed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
