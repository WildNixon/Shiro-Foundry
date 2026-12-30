#!/usr/bin/env python3
"""Which gym lanes a change can move.

    lanes_for.py <git range>            lanes whose inputs the range touches, one per line, with the matching rule
                                        as a trailing comment
    lanes_for.py --files a b c          the same for a list of repo paths
    lanes_for.py <range> --explain      per lane, every touched path that matched and why; then the touched paths
                                        no lane watches
    lanes_for.py <range> --skip GLOB    leave the touched paths matching GLOB out (may repeat); a sweep skips
                                        grader notes this way
    lanes_for.py check                  the project's own table: every lane in the gym's run.py has an entry and the
                                        other way round, every group and unit a lane names exists; prints the units
                                        no lane reads
    lanes_for.py selftest               this tool's rules, on a scratch tree in a temp folder

A range is anything `git diff --name-only` takes (`a..b`, `a...b`), or one commit, which means its diff against its
first parent (so a merge shows what it brought in). Exit 0 with no output when no lane is touched; 2 on a usage or git
error; 3 `check` refused (below). A project with no gym folder or no table yet selects no lane (one line on stderr, exit 0).

The table is lane-inputs.toml in the gym folder (paths.gym in the profile):

    [always]                      paths that can change every lane (a lock file, the gym's shared code)
    paths = ["requirements.lock", "gym/gym_kit.py"]
    [broad]                       what `broad = true` lanes react to
    paths = ["src/", "tests/"]
    [units.core]                  a unit: a folder that is built as one thing, and the units it needs
    dir = "src/core"
    needs = ["util"]
    [groups.harness]              inputs several lanes share
    paths = ["tools/harness/"]
    units = ["core"]
    [lanes.G1]
    paths = ["gym/lanes/g1.py", "gym/prereg/G1.md"]     prefixes (a folder ends in "/") or globs ("*" crosses "/")
    units = ["app"]               the lane reacts to these units and to every unit they need
    uses = ["harness"]
    broad = true                  only when the lane's inputs cannot be told from the code

Inside a unit, the files measure.not_built names (default: tests/, benches/, examples/ and *.md) are not built into
what a lane runs and select nothing through a unit or a broad rule. A unit with `own_paths = false` stands for its
needs only: lanes list its files one by one. measure.unit_manifests in the profile (globs, default none) names TOML
manifests to read units from as well: the folder of each is a unit named by its [package] name, needing the units
its [dependencies] and [build-dependencies] name (an optional one is followed unless the edge into the unit sets
default-features = false).

It reads the checkout this script lies in (FOUNDRY_ROOT names another). Started from inside another worktree of the
same repository, `check` is refused (exit 3) with that worktree's own copy named, and a range or --files is answered
after a line on stderr that names the checkout it read.

It is the manager's tool for the merge gate and a short sweep, not a grader's: this script reads the gym's run.py
for the lane names (parsed, never run) and never imports anything under the gym folder. Standard library only.
"""

import ast
import fnmatch
import re
import subprocess
import sys
import tomllib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import foundry_profile as fp  # noqa: E402

P = fp.load(__file__)
ROOT = P.root
GYM = P.local("gym")
TABLE_NAME = "lane-inputs.toml"
GIT_TIMEOUT = 120  # seconds one git call may take
DEP_TABLES = ("dependencies", "build-dependencies")
NOT_BUILT = ["tests/", "benches/", "examples/", "*.md"]  # inside a unit; measure.not_built overrides


def lanes_in(text):
    """The lane names of a run.py's top-level `LANES = {...}`, in their order, or None when it has none. The file is
    parsed, never run: a lane in a comment is no lane, either kind of quote names one, and a brace inside a value
    ends nothing. A file Python cannot parse is read as text instead, with its comments taken out."""
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError, RecursionError):
        tree = None
    if tree is not None:
        found = None
        for node in tree.body:
            targets = node.targets if isinstance(node, ast.Assign) else [node.target] if isinstance(node, ast.AnnAssign) else []
            if any(isinstance(t, ast.Name) and t.id == "LANES" for t in targets) and isinstance(node.value, ast.Dict):
                found = [k.value for k in node.value.keys if isinstance(k, ast.Constant) and isinstance(k.value, str)]
        return found
    m = re.search(r"^LANES\s*=\s*\{(.*?)\}", text, re.S | re.M)
    if not m:
        return None
    code = "\n".join(line.split("#", 1)[0] for line in m.group(1).split("\n"))
    return re.findall(r"""["']([A-Za-z0-9][A-Za-z0-9_.-]*)["']\s*:""", code)


def lane_names(gym=None):
    """The lane names in run.py's LANES, in their order; none when the gym has no run.py yet."""
    run_py = (gym or GYM) / "run.py"
    if not run_py.is_file():
        return []
    names = lanes_in(run_py.read_text(encoding="utf-8"))
    if names is None:
        raise SystemExit("lanes_for: cannot find LANES in %s" % run_py)
    return names


def units_of(root, table, manifests=()):
    """{unit: (repo dir or None, {needed unit: (optional?, follow its optional needs?)}, own paths?)} from the
    table's [units] and from the manifests the profile names."""
    raw = {}
    for pattern in manifests:
        for mf in sorted(root.glob(pattern)):
            if not mf.is_file():
                continue
            try:
                data = tomllib.loads(mf.read_text(encoding="utf-8"))
            except (OSError, ValueError):  # not TOML, or not UTF-8
                continue
            name = (data.get("package") or {}).get("name")
            if not name:
                continue
            deps = {}
            tables = [data.get(t) or {} for t in DEP_TABLES]
            for target in (data.get("target") or {}).values():
                tables.extend(target.get(t) or {} for t in DEP_TABLES)
            for tab in tables:
                for key, spec in tab.items():
                    spec = spec if isinstance(spec, dict) else {}
                    pkg = spec.get("package", key)
                    deps[pkg] = (bool(spec.get("optional")), spec.get("default-features", True))
            raw[name] = [mf.parent.relative_to(root).as_posix(), deps, True]
    for name, spec in (table.get("units") or {}).items():
        cur = raw.setdefault(name, [None, {}, True])
        if spec.get("dir"):
            cur[0] = str(spec["dir"]).replace("\\", "/").strip("/")
        for n in spec.get("needs", []):
            cur[1].setdefault(n, (False, True))
        if "own_paths" in spec:
            cur[2] = bool(spec["own_paths"])
    return {name: (d, {p: v for p, v in deps.items() if p in raw}, own) for name, (d, deps, own) in raw.items()}


def unit_closure(names, units):
    """{unit: how it was reached} for the named units and the units they need. An optional need is followed unless
    the edge into the unit said not to follow its defaults."""
    via_of, visited = {}, set()
    todo = [(n, None, True) for n in names]
    while todo:
        name, via, defaults = todo.pop(0)
        if name not in units or (name, defaults) in visited:
            continue
        visited.add((name, defaults))
        via_of.setdefault(name, via)
        for dep, (optional, dep_defaults) in units[name][1].items():
            if optional and not defaults:
                continue
            todo.append((dep, via or name, dep_defaults))
    return via_of


def path_match(path, pattern):
    if any(c in pattern for c in "*?["):
        return fnmatch.fnmatchcase(path, pattern) or fnmatch.fnmatchcase(path, pattern.rstrip("/") + "/*")
    if pattern.endswith("/"):
        return path.startswith(pattern)
    return path == pattern or path.startswith(pattern + "/")


def table_file(gym=None):
    return (gym or GYM) / TABLE_NAME


def load(root=None, gym=None, manifests=None):
    root, gym = root or ROOT, gym or GYM
    if manifests is None:
        manifests = P.get("measure.unit_manifests", []) or []
    f = table_file(gym)  # kept in a variable: an error over a wrong-typed value then names this file
    table = tomllib.loads(f.read_text(encoding="utf-8"))
    units = units_of(root, table, manifests)
    groups = table.get("groups") or {}
    rules = {}  # lane -> [(kind, pattern, label)]
    problems = []
    for name, (d, _, own) in units.items():
        if own and not d:
            problems.append("unit %s has no dir" % name)
    for lane, spec in (table.get("lanes") or {}).items():
        # Rule order is the order a file's label is chosen in: the lane's own paths and units before its groups'.
        rs = [("always", p, "always") for p in (table.get("always") or {}).get("paths", [])]
        rs += [("path", p, "path") for p in spec.get("paths", [])]
        sources = [("", list(spec.get("units", [])))]
        for g in spec.get("uses", []):
            if g not in groups:
                problems.append("%s uses unknown group %s" % (lane, g))
                continue
            rs += [("path", p, "group %s" % g) for p in groups[g].get("paths", [])]
            sources.append(("%s: " % g, groups[g].get("units", [])))
        for prefix, names in sources:
            for n in names:
                if n not in units:
                    problems.append("%s names unknown unit %s" % (lane, n))
            for c, via in sorted(unit_closure(names, units).items()):
                if not units[c][2] or not units[c][0]:
                    continue  # its own files are listed one by one (a group's or each lane's paths)
                label = "%sunit %s%s" % (prefix, c, " (via %s)" % via if via else "")
                rs.append(("unit", units[c][0] + "/", label))
        if spec.get("broad"):
            rs += [("broad", p, "broad") for p in (table.get("broad") or {}).get("paths", [])]
        rules[lane] = rs
    return rules, units, problems


def not_built(path, unit_dirs, patterns):
    """True for a file inside a unit that is not built into what a lane runs (its tests, its notes)."""
    home = max((d for d in unit_dirs if path.startswith(d + "/")), key=len, default=None)
    if home is None:
        return False
    rest = path[len(home) + 1:]
    return any(rest.startswith(p) if p.endswith("/") else fnmatch.fnmatchcase(rest, p) for p in patterns)


def match(files, rules, units=None, patterns=None):
    """{lane: [(path, label)]} for the lanes some file touches."""
    if patterns is None:
        patterns = P.get("measure.not_built", NOT_BUILT) or []
    dirs = [d for d, _, _ in (units or {}).values() if d]
    skip = {f for f in files if not_built(f, dirs, patterns)}
    hits = {}
    for lane, rs in rules.items():
        for f in files:
            for kind, pat, label in rs:
                if kind in ("unit", "broad") and f in skip:
                    continue
                if path_match(f, pat):
                    hits.setdefault(lane, []).append((f, label))
                    break
    return hits


def changed_files(rng, root=None, env=None):
    # --no-renames: with rename detection (diff.renames in a user's config) a moved file shows only its new path,
    # so a file moved out of a watched folder would select no lane
    # -z: each path as it is, ended by NUL. Without it git prints a path with a non-ASCII letter, a quote or a
    # control character in quotes with escapes ("src/caf\303\251.txt"), which matches no rule.
    args = ["git", "-c", "core.quotepath=off", "diff", "-z", "--name-only", "--no-renames"]
    args += [rng] if ".." in rng else [rng + "^1", rng]
    try:
        p = subprocess.run(args, cwd=root or ROOT, capture_output=True, env=env, timeout=GIT_TIMEOUT)
    except subprocess.TimeoutExpired:
        raise SystemExit("lanes_for: %s gave no answer in %d s" % (" ".join(args), GIT_TIMEOUT))
    except OSError as e:
        raise SystemExit("lanes_for: cannot run git: %s" % e)
    if p.returncode != 0:
        raise SystemExit("lanes_for: %s failed: %s" % (" ".join(args), p.stderr.decode("utf-8", "replace").strip()))
    return [f for f in p.stdout.decode("utf-8", "replace").split("\0") if f]


def order(lanes, gym=None):
    known = lane_names(gym)
    return sorted(lanes, key=lambda l: (known.index(l) if l in known else len(known), l))


def report(files, rules, units=None, explain=False, out=None, gym=None, patterns=None):
    out = out or sys.stdout
    hits = match(files, rules, units, patterns)
    for lane in order(hits, gym):
        labels = []
        for _, label in hits[lane]:
            if label not in labels:
                labels.append(label)
        more = " (+%d more)" % (len(labels) - 2) if len(labels) > 2 else ""
        print("%-5s # %s%s" % (lane, "; ".join(labels[:2]), more), file=out)
        if explain:
            for f, label in hits[lane]:
                print("        %s  <- %s" % (f, label), file=out)
    if explain:
        watched = {f for h in hits.values() for f, _ in h}
        loose = [f for f in files if f not in watched]
        if loose:
            print("# watched by no lane:", file=out)
            for f in loose:
                print("        %s" % f, file=out)
    return hits


def check_table(root=None, gym=None, manifests=None, out=None):
    """The table against the gym: the fails as a list, the summary lines printed."""
    out = out or sys.stdout
    gym = gym or GYM
    rules, units, problems = load(root, gym, manifests)
    fails = ["table: " + p for p in problems]
    names = lane_names(gym)
    if (gym / "run.py").is_file():
        for lane in names:
            if lane not in rules:
                fails.append("run.py lane %s has no entry in %s" % (lane, TABLE_NAME))
        for lane in rules:
            if lane not in names:
                fails.append("%s has %s, which is not in run.py's LANES" % (TABLE_NAME, lane))
        print("lanes in run.py: %d; in the table: %d" % (len(names), len(rules)), file=out)
    else:
        print("no run.py in the gym folder yet: the lane names are not compared; in the table: %d" % len(rules), file=out)
    always = (tomllib.loads(table_file(gym).read_text(encoding="utf-8")).get("always") or {}).get("paths", [])
    for p in always:
        if not any(c in p for c in "*?[") and sorted(match([p.rstrip("/") + ("/x" if p.endswith("/") else "")], rules, units)) != sorted(rules):
            fails.append("the always path %s does not select every lane" % p)
    reached = set()
    for rs in rules.values():
        reached |= {lab.split("unit ", 1)[1].split()[0] for k, _, lab in rs if k == "unit"}
    unwatched = sorted(c for c in units if c not in reached and units[c][2])
    print("units no lane reads: %s" % (" ".join(unwatched) or "none"), file=out)
    return fails


def check():
    if not table_file().is_file():
        print("lanes_for: no %s in %s yet; nothing to check" % (TABLE_NAME, GYM), file=sys.stderr)
        return 0
    fails = check_table()
    for f in fails:
        print("FAIL: " + f)
    print("lanes_for check: %s" % ("ok" if not fails else "FAILED"))
    return 1 if fails else 0


def main(argv):
    if fp.handle_version("lanes_for.py", argv, __doc__):
        return 0
    if argv[:1] and argv[0] in ("-h", "--help", "help"):
        print(__doc__)
        return 0
    if argv[:1] == ["selftest"]:
        return fp.run_selftest("lanes_for.py")
    if argv[:1] == ["check"]:
        away = fp.wrong_checkout(P, __file__, "lanes_for check", "nothing was checked")
        if away:
            print("refused: " + away, file=sys.stderr)
            return 3
        return check()
    explain = "--explain" in argv
    argv = [a for a in argv if a != "--explain"]
    skip = []
    while "--skip" in argv:
        i = argv.index("--skip")
        if i + 1 >= len(argv):
            print("lanes_for: --skip needs a glob", file=sys.stderr)
            return 2
        skip.append(argv[i + 1])
        del argv[i:i + 2]
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 2
    if argv[0] == "--files" or len(argv) == 1:
        away = fp.wrong_checkout(P, __file__, "lanes_for", "the lanes below are by that one's table")
        if away:
            print("note: " + away, file=sys.stderr)
    if argv[0] == "--files":
        files = [a.replace("\\", "/") for a in argv[1:]]
        files = [f[2:] if f.startswith("./") else f for f in files]
    elif len(argv) == 1:
        try:
            files = changed_files(argv[0])
        except SystemExit as e:  # it holds the sentence; left alone it would exit 1
            print(e, file=sys.stderr)
            return 2
    else:
        print(__doc__)
        return 2
    if not table_file().is_file():
        print("lanes_for: no %s in %s yet; no lane is selected" % (TABLE_NAME, GYM), file=sys.stderr)
        return 0
    files = [f for f in files if not any(fnmatch.fnmatchcase(f, g) for g in skip)]
    rules, units, problems = load()
    for p in problems:
        print("lanes_for: table: %s" % p, file=sys.stderr)
    report(files, rules, units, explain)
    return 0


if __name__ == "__main__":
    sys.exit(fp.guarded("lanes_for.py", main, sys.argv[1:]))
