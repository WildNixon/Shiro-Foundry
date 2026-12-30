#!/usr/bin/env python3
"""The gym's runner.

    python gym/run.py list                 the lanes, one per line: name, file, title
    python gym/run.py selftest             gym_kit's selftest, this runner's own, then every lane's
    python gym/run.py dev <lane>           an uncounted run: collects, grades dry; nothing is published
    python gym/run.py counted <lane> [--grader LINE] [--builder LINE]
                                           a counted run: one point in gym/series/<lane>.json, a grade, a chart
    python gym/run.py regrade <lane> <run id> --run-dir DIR [--grader LINE] [--builder LINE]
                                           grade a counted run's folder again: a new record beside the old one

A run gets an id (YYYYMMDD-HHMMSS-xxxx) and a folder, out/gym/<lane>/<run id>/ (GYM_OUT names another base). The
runner writes manifest.json there, the lane's collect() writes the artifacts its contract lists, and the lane's
grade() reads that folder and nothing else. A dev run leaves dry-grade.json in the folder. A counted run leaves
grade.json there and publishes: one point in the lane's series, gym/grades/<lane>-<run id>.md and
gym/charts/<lane>.html.

A counted run is refused (exit 2, nothing written) when: the checkout is not a git checkout, or `git status` shows
any change, tracked or not (the run samples the tree, so it must be the commit it names; under a sweep the records
of the lanes before this one are left out, see below); the lane has no
gym/prereg/<lane>.json; the prereg is still a template; or the prereg pins no contract, a contract whose path
leaves the checkout (an absolute path elsewhere, or one with `..` that resolves outside), or a contract whose
file does not have the pinned sha256; or the lane's series holds points measured under another prereg_id or
GRADER_VERSION than the lane has now, or cannot be read; or the bar moved in place, under the same prereg_id, after a
run had data: the prereg is compared with the one at the commit each point of the series names (bar_of below says what
of a prereg is its bar). The refusal names the git mv that moves the old series aside.

Independence. --grader and --builder take the two signed badge lines the crew office gave, and every counted run's
record says what they show. `independence: met` is written only when both are given, one is a grader's badge and the
other a builder's (a fixer's counts), they are two badges, and the office holds two different sessions for them (a
temp's is the session it was hired from). `not met` names the rule that failed. `not checked` means that a line is
missing, or that no crew office is found from the profile: a gym with no office still runs. A line the office
refuses (changed, unknown, revoked) is a refusal, before the run. The record names the badges, never their lines. It
rests on the roster: the office knows a badge's session because the manager recorded it, not because the session
proved it.

`regrade` runs the lane's grade() again on the folder of a counted run and writes what it says to a new file,
gym/grades/<lane>-<run id>-regrade-<stamp>.md. It edits no old grade, adds no point to the series and writes nothing
in the run folder: the published verdict stands, and another one takes another counted run. It is refused when the
folder is not that run's, the run has no point in the lane's series, the lane's prereg is not the one the series was
measured under, its bar is not the one that run had, or the tree has a change that is no record.

The verdict word is the lane's. The runner never chooses one: a lane that returns no word from gym_kit.WORDS is
refused and nothing is published. It changes one only when nothing shows that a counted run sampled the commit
it names. Then the runner publishes the run as VOID with the reason, whatever the lane said (the lane's own word
is kept in the point and the grade as lane_verdict):
    - the tree is not clean after the collect (the manifest's tree_clean_after is false);
    - git cannot say whether it is (tree_clean_after is null): git answered before the run, so something in the
      run stopped it;
    - HEAD, or HEAD's reflog, is not what it was before the collect (head_moved): the collect committed, reset or
      checked out, so a clean tree afterwards says nothing.
The runner asks git with GIT_DIR, GIT_WORK_TREE and GIT_INDEX_FILE taken out of the environment, so a collect
that sets one of them does not point these checks at another repository.

Under a sweep. sweep.py runs every lane in turn at one commit and commits nothing in between, so by the second
lane the first lane's records are in the tree, uncommitted. It sets FOUNDRY_SWEEP (its folder) in each lane's
environment; with it set, the runner leaves its own record folders (series/, charts/ and grades/ under the gym)
out of both clean checks, before the run and after the collect. Everything else must still be clean, and the
sweep checks the same between lanes. A run started by hand has no FOUNDRY_SWEEP: the records of the run before it
must be committed first.

The runner writes no bytecode (no __pycache__ beside the kit or a lane) and sets PYTHONDONTWRITEBYTECODE for the
commands a collect starts: an untracked __pycache__ would be a change in the tree the run samples.

Publishing order: the grade file, then the point in the series, then the chart. A failure before the point leaves
no point (and the grade file is removed); a chart that cannot be drawn after it is said on stderr and changes
neither the point nor the exit code.

Exit code:
    0   PASS, or a passing selftest, or `list`
    1   any other verdict word (MARGINAL, FAIL, MEASURING, STARVED, VOID, SATURATED), or a failing selftest
        (regrade: the same two codes, for the word the new record holds)
    2   a refusal (nothing was published), or a command line the runner does not know
    3   the runner failed: an error that is no refusal, with its traceback on stderr, or a lane (or code it
        calls) that ended the process with sys.exit, whatever code it gave. There is no verdict; a caller must
        not read this as a FAIL, and a lane's sys.exit(0) is never the PASS code.
    130 interrupted (Ctrl+C). There is no verdict.

What a lane file gives the runner (see lanes/, and the README):
    LANE, TITLE, GRADER_VERSION        its name as LANES spells it, one line on what it proves, the grader's version
    collect(run_dir, root, mode)       make the artifacts in run_dir; returns facts for the manifest
    grade(run_dir)                     a dict with "verdict", "n" and "why" at least
    selftest()                         0 when every verdict word and every control was reached, else 1
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import traceback

# No bytecode: a __pycache__ written beside the kit or a lane is an untracked file in the tree a counted run samples.
sys.dont_write_bytecode = True
os.environ.setdefault("PYTHONDONTWRITEBYTECODE", "1")  # for the python commands a collect starts

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import gym_kit  # noqa: E402

# Lane name -> its file under lanes/, without ".py". Other tools read the names here without running this file (it is parsed): keep it a plain table of text keys.
LANES = {
    "G1": "g1_example",
}

RUN_ID = re.compile(r"20\d{6}-\d{6}-[0-9a-f]{4}")


class Refused(Exception):
    """The runner's own refusal. A lane may raise its own class with gym_refused = True."""
    gym_refused = True


GIT_REDIRECTS = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE")  # each points git at something other than `root`


def _git(root, *args):
    """git's answer about the checkout `root`, or None. Asked without the variables that would turn the question
    to another repository, work tree or index: a collect may have set one in this process."""
    env = {k: v for k, v in os.environ.items() if k not in GIT_REDIRECTS}
    try:
        r = subprocess.run(["git", "-C", root, *args], capture_output=True, text=True, timeout=60, env=env)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout if r.returncode == 0 else None


def find_root(gym=HERE):
    """The checkout the gym lies in (git's answer), else the gym folder's parent."""
    top = _git(gym, "rev-parse", "--show-toplevel")
    return os.path.normpath(top.strip()) if top and top.strip() else os.path.dirname(gym)


def out_base(root):
    return os.environ.get("GYM_OUT") or os.path.join(root, "out", "gym")


def new_run_id(now=None):
    return time.strftime("%Y%m%d-%H%M%S", time.localtime(now)) + "-" + os.urandom(2).hex()


def load_lane(lane, gym=HERE, lanes=None):
    lanes = LANES if lanes is None else lanes
    if lane not in lanes:
        raise Refused("unknown lane %s; known: %s" % (lane, ", ".join(lanes) or "none"))
    if not isinstance(lanes[lane], str):
        return lanes[lane]  # the selftest's stub
    path = os.path.join(gym, "lanes", lanes[lane] + ".py")
    if not os.path.isfile(path):
        raise Refused("lane %s names %s, which is not there" % (lane, path))
    spec = importlib.util.spec_from_file_location("gym_lane_" + lanes[lane], path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def write_json(path, obj):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(obj, fh, indent=1, sort_keys=True, default=str)
        fh.write("\n")
    os.replace(tmp, path)


SWEEP_ENV = "FOUNDRY_SWEEP"  # set by sweep.py in a lane's environment: the lanes before this one left records
RECORD_DIRS = ("series", "charts", "grades")  # under the gym: what a counted run publishes


def tree_changes(root, skip=()):
    """The lines of `git status --porcelain` (untracked files too), or None outside a git checkout. Paths under
    `skip` (relative to root) are left out."""
    args = ["status", "--porcelain", "--untracked-files=all"]
    if skip:
        args += ["--", "."] + [":(exclude,top)%s" % s for s in skip]
    out = _git(root, *args)
    return None if out is None else [line for line in out.splitlines() if line.strip()]


def sweep_records(gym, root, env=None):
    """The record folders to leave out of the clean checks: none for a run started by hand; under a sweep
    (FOUNDRY_SWEEP is set) the gym's series/, charts/ and grades/, as paths under the checkout."""
    if not (os.environ if env is None else env).get(SWEEP_ENV):
        return ()
    paths = []
    for d in RECORD_DIRS:
        try:
            rel = os.path.relpath(os.path.join(os.path.realpath(gym), d), os.path.realpath(root)).replace("\\", "/")
        except ValueError:  # another drive: not under this checkout
            continue
        if not rel.startswith(".."):
            paths.append(rel)
    return tuple(paths)


def file_shas(path):
    """Every hash a pin may hold for this file: the sha256 of its bytes, and of its bytes with CRLF read as LF."""
    with open(path, "rb") as fh:
        body = fh.read()
    return {hashlib.sha256(body).hexdigest(), hashlib.sha256(body.replace(b"\r\n", b"\n")).hexdigest()}


def inside(path, root):
    """Whether a path resolves to a place inside the folder `root` (links and `..` followed, case as the system reads it)."""
    try:
        p, r = os.path.normcase(os.path.realpath(path)), os.path.normcase(os.path.realpath(root))
        return p != r and os.path.commonpath([p, r]) == r
    except (OSError, ValueError):  # another drive, or a path the system cannot read
        return False


def head_state(root):
    """(HEAD's commit, a line for HEAD's reflog: its length and its newest entry), each None when git cannot say."""
    commit = (_git(root, "rev-parse", "HEAD") or "").strip() or None
    count, tip = _git(root, "rev-list", "--walk-reflogs", "--count", "HEAD"), _git(root, "reflog", "-n", "1", "--format=%H %gs", "HEAD")
    return commit, (None if count is None or tip is None else "%s %s" % (count.strip(), tip.strip()))


def unsound(manifest):
    """Why a counted run cannot be said to have sampled the commit it names, or None: what the manifest holds of
    the tree and of HEAD after the collect."""
    clean = manifest.get("tree_clean_after")
    if clean is False:
        changed = [str(c).strip() for c in manifest.get("tree_changes_after") or []]
        names = ("; ".join(changed[:5]) + ("; ..." if len(changed) > 5 else "")) or "git status shows changes"
        return "the tree was not clean after the collect (%s)" % names
    if clean is not True:
        return ("git could not say whether the tree was clean after the collect, though it could before the run "
                "(did the collect change git's environment or the repository?)")
    if manifest.get("head_moved"):
        return "HEAD moved during the collect (%s)" % manifest["head_moved"]
    return None


def void_if_unsound(result, manifest):
    """The lane's result, or that result as VOID when the run cannot be said to have sampled the commit it names
    (unsound), whatever the lane says. The one case where the runner changes a verdict word."""
    reason = unsound(manifest)
    if reason is None:
        return result
    why = ("%s, so the run did not sample the commit it names; the lane said %s (%s)"
           % (reason, result.get("verdict"), result.get("why")))
    return dict(result, verdict="VOID", why=why, lane_verdict=result.get("verdict"))


def prereg_refusal(lane, gym, root):
    """Why this lane may not run counted, or None. Returns (reason, prereg doc)."""
    path = os.path.join(gym, "prereg", lane + ".json")
    if not os.path.isfile(path):
        return "lane %s has no prereg (%s): an independent grader writes it before any counted data" % (lane, path), None
    try:
        with open(path, encoding="utf-8") as fh:
            doc = json.load(fh)
    except (OSError, ValueError) as e:
        return "%s is not JSON (%s)" % (path, e), None
    if not isinstance(doc, dict):
        return "%s is not a JSON object" % path, None
    if str(doc.get("status") or "").strip().upper().startswith("TEMPLATE"):
        return ("%s is still a template: the grader fills it, sets \"status\" to \"registered\" and commits it "
                "before the first counted run" % path), doc
    c = doc.get("contract") if isinstance(doc.get("contract"), dict) else {}
    rel, sha = str(c.get("path") or "").strip(), str(c.get("sha256") or "").strip().lower()
    if not rel or not sha:
        return ("%s pins no contract: set contract.path and contract.sha256 to the builder's contract as the "
                "grader read it" % path), doc
    cfile = os.path.join(root, rel)
    if not inside(cfile, root):
        return ("%s pins %s, which is not a file inside this checkout (%s): contract.path is a path under the "
                "checkout, with no `..` that leaves it" % (path, rel, root)), doc
    if not os.path.isfile(cfile):
        return "%s pins %s, which is not in this checkout" % (path, rel), doc
    if sha not in file_shas(cfile):
        return ("%s pins %s at sha256 %s, and the file here is another text: the grader reads the change and, with the "
                "manager's agreement, puts the file's new sha256 in contract.sha256 in place and the old one in a dated "
                "amendment (contract_sha256_before)" % (path, rel, sha[:12])), doc
    return None, doc


# What of a prereg is its bar: once the lane's series holds a point under a prereg_id, none of it moves (docs/gym.md, "The
# bar"). gym_init.py in the Foundry's tools holds the same lines: `check` and `handin` go by them.
BAR_KEYS = ("bars", "bar", "min_n", "decision_rule", "reward", "arms")  # whole, every word of them
BAR_SIGNS = ("preconditions", "controls", "vetoes", "statistic", "estimator", "unit_of_inference", "pairing",
             "constants_pinned_in_code")  # what they name, their numbers and their signs: a reworded sentence moves no bar
BAR_WORDS = re.compile(r"(^|_)(bars?|thresholds?|min|max|minimum|maximum|margins?|floors?|ceilings?|limits?|targets?|cutoffs?|"
                       r"tolerances?|guards?|gates?)(_|$)")  # a key of the project's own that is a bar by its name
BAR_ASIDE = re.compile(r"^(comments?|notes?|status|lane|prereg_id|title|question|supersedes|amendments|contract.*|pinned.*|"
                       r"written_.*|.*_(comment|notes?|at))$")  # says who, when and why, or is a pin: no part of the bar
BAR_NOTE = re.compile(r"^(comments?|notes?|status|written_.*|.*_(comment|notes?))$")  # inside the bar only these are none:
# a bar's title may be the bar in words, and its pass_at the number


def bar_of(doc):
    """{place: value} of all that makes up a prereg's bar, a place as "bars.b1.threshold"; an empty value is left out."""
    out = {}

    def plain(key):  # minN as min_n
        return re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", str(key)).lower()

    def words(v):
        if isinstance(v, dict):
            return [w for k, x in v.items() if not BAR_ASIDE.search(plain(k)) for w in
                    (["name " + str(x)] if k in ("name", "id") else words(x))]
        if isinstance(v, list):
            return [w for x in v for w in words(x)]
        return [w if w[0] in "<>\u2264\u2265" else float(w) for w in re.findall(r"[<>\u2264\u2265]=?|(?<![\w.])-?(?:\d+(?:\.\d+)?|\.\d+)", "" if v is None else str(v))]

    def walk(v, place, whole):
        if isinstance(v, dict):
            for k, x in v.items():
                if not (BAR_NOTE if whole else BAR_ASIDE).search(plain(k)):
                    walk(x, place + [str(k)], whole or bool(BAR_WORDS.search(plain(k))))
        elif isinstance(v, list):
            names = [x.get("id") or x.get("name") if isinstance(x, dict) else None for x in v]
            for i, x in enumerate(v):
                named = isinstance(names[i], str) and names.count(names[i]) == 1
                walk(x, place + [names[i] if named else str(i + 1)], whole)
        elif whole and v is not None and v != "":
            out[".".join(place)] = " ".join(v.split()) if isinstance(v, str) else v

    for key, value in doc.items():
        if key in BAR_SIGNS:
            said = sorted(words(value), key=str)
            if said:
                out[key] = said
        elif not BAR_ASIDE.search(plain(key)):
            walk(value, [str(key)], key in BAR_KEYS or bool(BAR_WORDS.search(plain(key))))
    return out


def bar_moves(old, new):
    """What moved in the bar from one text of a prereg to another, each as "bars.b1.threshold 95 -> 50"; [] when nothing did."""
    a, b = bar_of(old), bar_of(new)

    def gone(place):  # of what a control or a method says, a word more is no bar that moved, and one less is
        left = list(b.get(place, []))
        return any(w not in left or left.remove(w) for w in a[place])

    # a key of the project's own that was not there before (a floor written down later) is no bar that moved either
    places = [p for p in a if (gone(p) if p in BAR_SIGNS else p not in b or a[p] != b[p])]
    places += [p for p in b if p not in a and p.split(".")[0] in BAR_KEYS]

    def say(side, place):
        text = json.dumps(side[place], ensure_ascii=False) if place in side else "nothing"
        return text if len(text) <= 60 else text[:57] + "..."

    return [p if p in BAR_SIGNS else "%s %s -> %s" % (p, say(a, p), say(b, p)) for p in places]


def series_meta(lane, mod, prereg):
    """What a lane's points are measured under. A series never holds points of two."""
    return {"lane": lane, "grader": getattr(mod, "GRADER_VERSION", ""), "prereg": prereg.get("prereg_id", "")}


def aside(path, root):
    """The two names of the `git mv` that moves a series aside, as a command line takes them."""
    rel = os.path.relpath(path, root).replace("\\", "/")
    stem = new = "%s.archived-%s" % (rel, time.strftime("%Y%m%d"))
    n = 1
    while os.path.exists(os.path.join(root, new)):
        n += 1
        new = "%s-%d" % (stem, n)
    return ['"%s"' % p if " " in p else p for p in (rel, new)]


def series_refusal(gym, root, meta):
    """Why the lane's series would not take a point of this grader and prereg, or None: said before the collect, since
    publish() can only fail after it. No file, or one with no point, takes any."""
    path = os.path.join(gym, "series", meta["lane"] + ".json")
    if not os.path.exists(path):
        return None
    doc = read_object(path, "the lane's series, %s," % path)
    points, old = doc.get("points") or [], doc.get("meta") or {}
    if not isinstance(points, list) or not isinstance(old, dict):
        return "%s is not a series: it has no list of points and table of meta" % path
    off = ["%s %r, now %r" % (k, old.get(k), v) for k, v in meta.items() if old.get(k) != v]
    if not points or not off:
        return None
    rel, new = aside(path, root)
    return ("%s holds %d point(s) of another instrument (%s), and a series never mixes two. The manager moves it aside, "
            "outside a freeze, and commits, then runs again: git mv %s %s" % (rel, len(points), "; ".join(off), rel, new))


def prereg_then(gym, lane, point):
    """The lane's prereg as the run of this point read it, or None when git cannot tell: at the commit the point names,
    else (that commit is in no history here) at the one that brought the point into the series. Every point names its
    commit, so one written before the bar was compared is held to it as well."""
    def show(commit):
        env = {k: v for k, v in os.environ.items() if k not in GIT_REDIRECTS}
        try:  # bytes: json reads them as UTF-8, whatever this system's own encoding is
            r = subprocess.run(["git", "-C", gym, "show", "%s:./prereg/%s.json" % (commit, lane)], capture_output=True, timeout=60, env=env)
            doc = json.loads(r.stdout) if r.returncode == 0 else None
        except (OSError, subprocess.SubprocessError, ValueError, RecursionError):
            return None
        return doc if isinstance(doc, dict) else None

    commit, run_id = str(point.get("commit") or ""), str(point.get("run_id") or "")
    doc = show(commit) if re.fullmatch(r"[0-9a-f]{7,64}", commit) else None
    if doc is None and run_id:
        brought = (_git(gym, "log", "--format=%H", "-S" + run_id, "--", "./series/%s.json" % lane) or "").split()
        doc = show(brought[-1]) if brought else None
    return doc


def bar_refusal(gym, root, lane, prereg, points, move=True):
    """Why these points of the lane's series and the prereg as it is now do not go by one bar, or None. All of them, not
    the newest: a series never mixes two bars, as it never mixes two graders. Points whose bar git cannot tell are named
    on stderr and refuse nothing."""
    path = os.path.join(gym, "series", lane + ".json")
    rel = os.path.relpath(path, root).replace("\\", "/")
    seen, bars, untold = {}, [], []
    for p in points:
        p = p if isinstance(p, dict) else {}
        key = str(p.get("commit") or p.get("run_id"))
        if key not in seen:
            doc = prereg_then(gym, lane, p)
            seen[key] = doc if doc and doc.get("prereg_id", "") == prereg.get("prereg_id", "") else None
        if seen[key] is None:
            untold.append(str(p.get("run_id")))
        elif not any(not bar_moves(seen[key], b) for _, b in bars):
            bars.append((p.get("run_id"), seen[key]))
    if untold:
        print("note: git cannot tell the bar %d point(s) of %s were measured under (%s): they were not compared with the prereg's bar"
              % (len(untold), rel, ", ".join(untold[:3]) + (", ..." if len(untold) > 3 else "")), file=sys.stderr)
    moved = next(((r, m) for r, b in bars for m in [bar_moves(b, prereg)] if m), None)
    if moved is None:
        return None
    text = ("the bar in %s is not the one run %s was measured under (%s), and once a run has data no bar moves, in place or by an "
            "amendment. " % (os.path.relpath(os.path.join(gym, "prereg", lane + ".json"), root).replace("\\", "/"), moved[0],
                             "; ".join(moved[1][:4]) + ("; ..." if len(moved[1]) > 4 else "")))
    if not move:
        return text + "Put the bar back as that run had it, and commit: a run is graded again under its own bar or not at all"
    text += ("The points of %s were measured under more than one bar: to go on" % rel if len(bars) > 1 else
             "Put the bar back as that run had it, and commit. Or, for a new bar")
    return text + (", the grader gives the prereg a new prereg_id, and the manager moves the old series aside, outside a freeze, "
                   "and commits, then runs again: git mv %s %s" % tuple(aside(path, root)))


# What the runner asks the project's own office.py, in a process of its own: whether each badge line is genuine, and
# the badge's record. The answer is one JSON line; a profile that cannot be read ends it with another exit code.
ASK_OFFICE = """
import json, sys
sys.path.insert(0, sys.argv[1])
import office
d = office.office_dir()
if not (d / "roster.json").is_file():
    print(json.dumps({"none": "the crew office has no roster"}))
    raise SystemExit(0)
if not (d / "badge_key.json").is_file():  # load_key would make a new one, and every badge out there would be void
    raise SystemExit("its badge key, badge_key.json, is missing")
key, roster, out = office.load_key(d), office.read_roster(d), {}
for who, line in json.loads(sys.argv[2]).items():
    try:
        rec = office.verify_line(key, roster, line)
        out[who] = {k: rec.get(k) for k in ("id", "role", "title", "kind", "lane", "session", "host_session")}
    except office.Refused as e:
        out[who] = {"refused": str(e)}
print(json.dumps(out))
"""


def tools_folder(root):
    """The folder that holds the Foundry's office.py (the profile's paths.tools), or None: a gym may have no crew."""
    import tomllib
    tops, common = [root], (_git(root, "rev-parse", "--git-common-dir") or "").strip()
    if common:
        main = os.path.dirname(os.path.normpath(os.path.join(root, common)))
        tops += [main] if os.path.normcase(main) != os.path.normcase(root) else []
    named = (os.environ.get("FOUNDRY_PATHS_TOOLS") or "").strip()
    env = os.environ.get("FOUNDRY_PROFILE")
    if env and not os.path.isfile(env):  # as the tools read it: a mistyped name does not mean "no office"
        raise Refused("the badge lines cannot be checked: FOUNDRY_PROFILE names no file (%s)" % env)
    for f in [env] if env else [os.path.join(t, ".foundry", "foundry.toml") for t in tops]:
        if named or not os.path.isfile(f):
            continue
        try:
            with open(f, "rb") as fh:
                paths = tomllib.load(fh).get("paths")
        except (OSError, ValueError, RecursionError) as e:
            raise Refused("the badge lines cannot be checked: the profile %s cannot be read (%s)" % (f, e))
        named = paths.get("tools", "") if isinstance(paths, dict) else "" if paths is None else None
        if not isinstance(named, str):
            raise Refused("the badge lines cannot be checked: the profile %s cannot be read (paths must be a table, and "
                          "paths.tools a text)" % f)
        named = named.strip()
        break
    for top in tops:
        folder = os.path.join(top, named or os.path.join("scripts", "foundry"))
        if os.path.isfile(os.path.join(folder, "office.py")):
            return folder
    return None


def badge_records(root, lines):
    """({"grader": record, ...}, None) for the badge lines given, or (None, why) when there is no crew office. A line
    the office refuses is a Refused, and so is an office that cannot answer."""
    folder = tools_folder(root)
    if folder is None:
        return None, "no crew office was found from the profile"
    env = {k: v for k, v in os.environ.items() if k not in GIT_REDIRECTS}
    env["PYTHONIOENCODING"] = "utf-8"
    try:  # -P: a json.py at the project's top is not read in place of the library's; -B: no bytecode in the tree
        r = subprocess.run([sys.executable, "-P", "-B", "-c", ASK_OFFICE, folder, json.dumps(lines)], cwd=root, env=env, timeout=60,
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        said = json.loads(r.stdout.strip().splitlines()[-1]) if r.returncode == 0 else None
    except (OSError, subprocess.SubprocessError, ValueError, IndexError) as e:
        raise Refused("the crew office could not check the badge lines (%s: %s)" % (type(e).__name__, str(e)[:200]))
    if not isinstance(said, dict):
        last = (r.stderr.strip().splitlines() or ["no output"])[-1]
        raise Refused("the crew office could not check the badge lines (exit %d: %s)" % (r.returncode, last))
    if "none" in said:
        return None, said["none"]
    for who in lines:
        if "refused" in said[who]:
            raise Refused("--%s: the office refuses the line: %s" % (who, said[who]["refused"]))
    return said, None


def independence(root, grader=None, builder=None):
    """What the two badge lines show of who graded and who built: {"status": "met" | "not met" | "not checked",
    "why", and "grader" / "builder" with the badge's id, role and lane}. The lines themselves are kept nowhere."""
    lines = {k: v for k, v in (("grader", grader), ("builder", builder)) if v is not None}
    if not lines:
        return {"status": "not checked", "why": "no badge line was given (--grader, --builder)"}
    recs, none = badge_records(root, lines)
    if recs is None:
        return {"status": "not checked", "why": none}
    out = {who: {k: r[k] for k in ("id", "role", "title", "lane") if r.get(k)} for who, r in recs.items()}
    if len(recs) < 2:
        return dict(out, status="not checked", why="no --%s line was given" % ("builder" if "grader" in recs else "grader"))
    g, b = recs["grader"], recs["builder"]

    def sessions(r):  # a temp works in the session of the badge that hired it; one id may be typed with local_ or not
        ids = [str(x).strip().lower() for x in (r.get("session"), r.get("host_session")) if x]
        return {x[6:] if x.startswith("local_") else x for x in ids}

    unknown = [r["id"] for r in (g, b) if not (r.get("host_session") if r.get("kind") == "TEMP" else r.get("session"))]
    if g.get("role") != "GRADER":
        why = "%s is a %s's badge, not a grader's" % (g["id"], str(g.get("role")).lower())
    elif b.get("role") != "BUILDER":
        why = "%s is a %s's badge, not a builder's" % (b["id"], str(b.get("role")).lower())
    elif g["id"] == b["id"]:
        why = "both lines are of one badge, %s" % g["id"]
    elif unknown:
        why = "the office holds no session for %s" % " and ".join(unknown)
    elif sessions(g) & sessions(b):
        why = "the office holds one session for both badges, %s and %s" % (g["id"], b["id"])
    else:
        return dict(out, status="met", why="two badges, and the office's roster holds two different sessions for them")
    return dict(out, status="not met", why=why)


def independence_text(block):
    """The block as the grade file's last line."""
    who = "; ".join("%s %s%s" % (k, block[k]["id"], " (hired for lane %s)" % block[k]["lane"] if block[k].get("lane") else "")
                    for k in ("grader", "builder") if k in block)
    return "**independence: %s.** %s%s." % (block["status"], who + ": " if who else "", block["why"])


def word_of(result):
    """The lane's verdict word, or a Refused: the runner never supplies one."""
    word = result.get("verdict") if isinstance(result, dict) else None
    if word not in gym_kit.WORDS:
        raise Refused("the lane returned no verdict word (%r); known words: %s. Nothing is published"
                      % (word, ", ".join(gym_kit.WORDS)))
    return word


def start_run(lane, mod, mode, root, out, skip=()):
    for left in range(20, 0, -1):  # two runs of one second can draw the same id: the second one draws again
        run_id = new_run_id()
        run_dir = os.path.join(out, lane, run_id)
        try:
            os.makedirs(run_dir)
            break
        except FileExistsError:
            if left == 1 or not os.path.isdir(run_dir):  # a file in the way of the folder: no other id helps
                raise
    commit, reflog = head_state(root)
    manifest = {"run_id": run_id, "lane": lane, "mode": mode, "started": time.time(),
                "grader": getattr(mod, "GRADER_VERSION", ""), "commit": commit}
    write_json(os.path.join(run_dir, "manifest.json"), manifest)
    manifest["collect"] = mod.collect(run_dir, root, mode)
    commit_after, reflog_after = head_state(root)
    if commit_after != commit:
        manifest["commit_after"] = commit_after
        manifest["head_moved"] = "from %s to %s" % ((commit or "nothing")[:12], (commit_after or "nothing git can name")[:12])
    elif reflog_after != reflog:
        manifest["head_moved"] = "it names the same commit, but its reflog changed: a commit, a reset or a checkout was made in between"
    changes = tree_changes(root, skip)
    if skip:
        manifest["records_left_out"] = list(skip)  # under a sweep: the earlier lanes' uncommitted records
    manifest["tree_clean_after"] = None if changes is None else not changes
    if changes:
        manifest["tree_changes_after"] = changes[:50]
    manifest["ended"] = time.time()
    write_json(os.path.join(run_dir, "manifest.json"), manifest)
    return run_id, run_dir, manifest


def dev(lane, gym=HERE, root=None, out=None, lanes=None):
    root = root or find_root(gym)
    mod = load_lane(lane, gym, lanes)
    run_id, run_dir, _ = start_run(lane, mod, "dev", root, out or out_base(root))
    result = mod.grade(run_dir)
    word = word_of(result)
    doc = dict(result, dry=True, run_id=run_id, run_dir=run_dir)
    write_json(os.path.join(run_dir, "dry-grade.json"), doc)
    print("%s dev %s: %s (n=%s) %s" % (lane, run_id, word, result.get("n"), result.get("why")))
    print("dry grade (not published): %s" % os.path.join(run_dir, "dry-grade.json"))
    return 0 if word == "PASS" else 1


def grade_text(lane, mod, result, run_id, run_dir, shown, series, block=None):
    """The words of a grade file: the lane's own honest_grade, or the runner's, then what the badge lines show."""
    text = mod.honest_grade(result, run_dir) if hasattr(mod, "honest_grade") else "\n".join([
        "# %s honest grade: %s" % (lane, run_id), "",
        "1. **Verdict: %s.** %s" % (result["verdict"], result.get("why", "")),
        "2. **Headline:** %s (n=%s)." % (result.get("headline"), result.get("n")),
        "3. **Evidence:** run `%s`; series `%s`." % (shown, series), ""])
    if not isinstance(text, str):
        raise TypeError("the lane's honest_grade returned %s, not text" % type(text).__name__)
    text = text if text.endswith("\n") else text + "\n"
    return text + ("\n" + independence_text(block) + "\n" if block else "")


def publish(lane, mod, result, run_id, run_dir, manifest, prereg, gym, root, block=None):
    """One point in the lane's series, the grade and the chart. The series file is what the board reads."""
    meta = series_meta(lane, mod, prereg)
    spath = os.path.join(gym, "series", lane + ".json")
    if os.path.isfile(spath):
        try:
            with open(spath, encoding="utf-8") as fh:
                empty = not (json.load(fh).get("points") or [])
        except (OSError, ValueError, AttributeError):
            empty = False
        if empty:  # a series with no point holds no evidence: it takes this grader's meta
            os.remove(spath)
    series = gym_kit.Series(spath, meta=meta)
    try:
        shown = os.path.relpath(run_dir, root).replace("\\", "/")
    except ValueError:
        shown = run_dir
    point = {"run_id": run_id, "verdict": result["verdict"], "n": result.get("n"), "why": result.get("why"),
             "headline": result.get("headline"), "commit": manifest.get("commit"), "run_dir": shown}
    if result.get("lane_verdict"):  # the runner made this run VOID (void_if_unsound); what the lane said is kept
        point["lane_verdict"] = result["lane_verdict"]
    if block:
        point["independence"] = block
    # The grade's text first: a lane's honest_grade that fails must fail before the point is in the series.
    grade_path = os.path.join(gym, "grades", "%s-%s.md" % (lane, run_id))
    text = grade_text(lane, mod, result, run_id, run_dir, shown, os.path.relpath(spath, root).replace("\\", "/"), block)
    os.makedirs(os.path.dirname(grade_path), exist_ok=True)
    with open(grade_path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    try:
        series.append(point)  # the point is the verdict's record: nothing that can fail for the lane's sake comes after
    except BaseException:
        try:
            os.remove(grade_path)  # no point, so no grade for it
        except OSError:
            pass
        raise
    try:
        pts = series.points
        heads = [p.get("headline") if isinstance(p.get("headline"), (int, float)) else None for p in pts]
        if any(h is not None for h in heads):
            gym_kit.write_chart(
                os.path.join(gym, "charts", lane + ".html"), "%s: %s" % (lane, getattr(mod, "TITLE", "")),
                [str(p.get("run_id", ""))[4:13] for p in pts], [{"label": "headline", "data": heads}],
                before=result.get("bar") if isinstance(result.get("bar"), (int, float)) else None,
                kpis={"Verdict": (result["verdict"], run_id), "n": result.get("n"), "Counted runs": len(pts)},
                notes=["Each point is one counted run. The dashed line is the pre-registered bar."],
                subtitle="Prereg %s, grader %s" % (meta["prereg"], meta["grader"]))
    except Exception as e:  # noqa: BLE001 - the point is published; a chart is a drawing of the series, not a record of the verdict
        print("the chart was not drawn (%s: %s); the point and the grade are published and the verdict stands"
              % (type(e).__name__, e), file=sys.stderr)
    return spath, grade_path


def counted(lane, gym=HERE, root=None, out=None, lanes=None, grader=None, builder=None):
    root = root or find_root(gym)
    mod = load_lane(lane, gym, lanes)
    why, prereg = prereg_refusal(lane, gym, root)
    if why:
        raise Refused(why)
    why = series_refusal(gym, root, series_meta(lane, mod, prereg))
    if why:
        raise Refused(why)
    spath = os.path.join(gym, "series", lane + ".json")
    points = (read_object(spath, "the lane's series").get("points") or []) if os.path.exists(spath) else []
    why = bar_refusal(gym, root, lane, prereg, points)
    if why:
        raise Refused(why)
    skip = sweep_records(gym, root)
    changes = tree_changes(root, skip)
    if changes is None:
        raise Refused("a counted run needs a git checkout (%s is not one): the run names the commit it sampled" % root)
    if changes:
        raise Refused("the tree is not clean (%s%s): commit or remove every change, tracked or not, then run again"
                      % ("; ".join(c.strip() for c in changes[:5]), "; ..." if len(changes) > 5 else ""))
    block = independence(root, grader, builder)  # before the run: a refused line publishes nothing
    run_id, run_dir, manifest = start_run(lane, mod, "counted", root, out or out_base(root), skip)
    result = mod.grade(run_dir)
    word_of(result)  # a lane with no verdict word is refused before anything else is decided
    result = void_if_unsound(result, manifest)
    word = word_of(result)
    write_json(os.path.join(run_dir, "grade.json"), dict(result, run_id=run_id, independence=block))
    spath, grade_path = publish(lane, mod, result, run_id, run_dir, manifest, prereg, gym, root, block)
    print("%s %s: %s (n=%s) %s" % (lane, run_id, word, result.get("n"), result.get("why")))
    print("independence: %s (%s)" % (block["status"], block["why"]))
    print("series: %s\nhonest grade: %s" % (spath, grade_path))
    print("commit the records (series, grades, charts) before the next counted run"
          + (" (a sweep's: when the sweep ends)" if skip else ""))
    return 0 if word == "PASS" else 1


def read_object(path, what):
    """A JSON object from a file, or a Refused naming what it should have been."""
    try:
        with open(path, encoding="utf-8") as fh:
            doc = json.load(fh)
    except (OSError, ValueError) as e:
        raise Refused("%s cannot be read (%s: %s)" % (what, type(e).__name__, e))
    if not isinstance(doc, dict):
        raise Refused("%s is not a JSON object (%s)" % (what, path))
    return doc


def regrade(lane, run_id, run_dir, gym=HERE, root=None, lanes=None, grader=None, builder=None):
    """Grade a counted run's folder again, into a new file beside the old grade. The series and the old grade stay."""
    root = root or find_root(gym)
    mod = load_lane(lane, gym, lanes)
    if not RUN_ID.fullmatch(run_id):
        raise Refused("%r is no run id (YYYYMMDD-HHMMSS-xxxx)" % run_id)
    why, prereg = prereg_refusal(lane, gym, root)
    if why:
        raise Refused(why)
    spath = os.path.join(gym, "series", lane + ".json")
    series = read_object(spath, "the lane's series")
    points = series.get("points") if isinstance(series.get("points"), list) else []
    point = next((p for p in points if isinstance(p, dict) and p.get("run_id") == run_id), None)
    if point is None:
        raise Refused("run %s has no point in %s: only a counted run is graded again" % (run_id, spath))
    meta = series.get("meta") if isinstance(series.get("meta"), dict) else {}
    if meta.get("prereg") != prereg.get("prereg_id", ""):
        raise Refused("the series was measured under the prereg %r and the lane's prereg is now %r: a run is not "
                      "graded again under another prereg; it takes a counted run" % (meta.get("prereg"), prereg.get("prereg_id", "")))
    why = bar_refusal(gym, root, lane, prereg, [point], move=False)
    if why:
        raise Refused(why)
    run_dir = os.path.abspath(run_dir)
    manifest = read_object(os.path.join(run_dir, "manifest.json"), "the run folder's manifest.json")
    for key, want in (("run_id", run_id), ("lane", lane), ("mode", "counted"), ("commit", point.get("commit"))):
        if manifest.get(key) != want:
            raise Refused("%s is not the folder of the counted run %s: its manifest says %s %r, not %r"
                          % (run_dir, run_id, key, manifest.get(key), want))
    # The record names the commit its grader was read at, so the grader must be that commit's. Other records may wait.
    changes = tree_changes(root, sweep_records(gym, root, {SWEEP_ENV: "regrade"}))
    if changes is None:
        raise Refused("a regrade needs a git checkout (%s is not one): the record names the commit of the grader" % root)
    if changes:
        raise Refused("the tree is not clean (%s%s): commit or remove every change that is no record, then grade again"
                      % ("; ".join(c.strip() for c in changes[:5]), "; ..." if len(changes) > 5 else ""))
    block = independence(root, grader, builder)
    result = mod.grade(run_dir)
    word_of(result)
    result = void_if_unsound(result, manifest)
    word, was, now = word_of(result), point.get("verdict"), new_run_id()
    version = getattr(mod, "GRADER_VERSION", "")
    try:
        shown = os.path.relpath(run_dir, root).replace("\\", "/")
    except ValueError:  # another drive
        shown = run_dir
    text = "\n".join([
        "# %s regrade of run %s" % (lane, run_id), "",
        "- **Verdict now: %s.** %s" % (word, result.get("why", "")),
        "- **Verdict published with the run: %s.** It stands: a regrade adds no point to the series." % was,
        "- Graded at commit `%s` with grader %s (the series: %s), prereg %s."
        % (head_state(root)[0], version, meta.get("grader"), meta.get("prereg")), "",
        grade_text(lane, mod, result, run_id, run_dir, shown, os.path.relpath(spath, root).replace("\\", "/"), block)])
    path = os.path.join(gym, "grades", "%s-%s-regrade-%s.md" % (lane, run_id, now))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "x", encoding="utf-8", newline="\n") as fh:  # x: never over a grade that is there
        fh.write(text)
    print("%s %s regraded: %s (n=%s) %s" % (lane, run_id, word, result.get("n"), result.get("why")))
    print("the published verdict is %s and stands%s" % (was, "" if was == word else
          "; the regrade says another word: a new verdict takes a new counted run"))
    print("independence: %s (%s)" % (block["status"], block["why"]))
    print("the new record: %s (commit it; the old grade was not touched)" % path)
    return 0 if word == "PASS" else 1


def options(argv, names):
    """(the plain arguments, {name: value}) of a command line whose options are `names`, each `--name VALUE` or
    `--name=VALUE`. An empty value is refused: an unset shell variable must not read as "no line was given"."""
    plain, got, i = [], {}, 0
    while i < len(argv):
        name, eq, value = argv[i].partition("=")
        if not argv[i].startswith("--"):
            plain.append(argv[i])
        elif name[2:] not in names:
            raise Refused("unknown option %s; this command takes %s" % (name, ", ".join("--" + n for n in names)))
        else:
            if not eq:
                i += 1
                value = argv[i] if i < len(argv) else ""
            if not value.strip() or value.startswith("--"):
                raise Refused("%s has no value" % name)
            if name[2:] in got:
                raise Refused("%s is given twice" % name)
            got[name[2:]] = value
        i += 1
    return plain, got


def _selftest():
    """The runner's own checks, on a stub lane in a temp folder."""
    checks = []

    def ok(cond, what):
        checks.append(bool(cond))
        print(("  ok   " if cond else "  FAIL ") + what)

    class Stub:
        LANE, TITLE, GRADER_VERSION = "ZZ", "a stub", "zz-v1"
        word = "PASS"

        @staticmethod
        def collect(run_dir, root, mode):
            with open(os.path.join(run_dir, "artifact.txt"), "w", encoding="utf-8") as fh:
                fh.write("1\n")
            return {"stub": True}

        @classmethod
        def grade(cls, run_dir):
            return {"verdict": cls.word, "n": 3, "why": "stub", "headline": 1.0}

    def quiet(fn, *a, **kw):
        stdout, stderr = sys.stdout, sys.stderr
        sys.stdout = sys.stderr = open(os.devnull, "w")
        try:
            return fn(*a, **kw)
        except Refused as e:
            return "refused: %s" % e
        finally:
            sys.stdout.close()
            sys.stdout, sys.stderr = stdout, stderr

    tmp = os.path.realpath(tempfile.mkdtemp(prefix="gymrun-"))  # its real name, so path comparisons hold
    other = os.path.realpath(tempfile.mkdtemp(prefix="gymrun-other-"))
    try:
        gym, out, lanes = os.path.join(tmp, "gym"), os.path.join(tmp, "out"), {"ZZ": Stub}
        os.makedirs(gym)
        ok(RUN_ID.fullmatch(new_run_id()) and new_run_id(0)[:15] != new_run_id(86400)[:15], "a run id reads YYYYMMDD-HHMMSS-xxxx, by its time")
        rc = quiet(dev, "ZZ", gym, tmp, out, lanes)
        runs = os.listdir(os.path.join(out, "ZZ"))
        files = sorted(os.listdir(os.path.join(out, "ZZ", runs[0]))) if runs else []
        ok(rc == 0 and len(runs) == 1 and RUN_ID.fullmatch(runs[0]) and files == ["artifact.txt", "dry-grade.json", "manifest.json"],
           "dev: PASS exits 0; the run folder holds the artifacts, the manifest and the dry grade")
        ok(not os.path.exists(os.path.join(gym, "series")), "dev publishes nothing: no series, grade or chart")
        Stub.word = "FAIL"
        ok(quiet(dev, "ZZ", gym, tmp, out, lanes) == 1, "dev: a word other than PASS exits 1")
        Stub.word = "GOOD"
        ok(str(quiet(dev, "ZZ", gym, tmp, out, lanes)).startswith("refused: the lane returned no verdict word"),
           "a lane that returns no verdict word is refused: the runner supplies none")
        Stub.word = "PASS"
        ok(str(quiet(dev, "NOPE", gym, tmp, out, lanes)).startswith("refused: unknown lane"), "an unknown lane is refused")
        ok("has no prereg" in str(quiet(counted, "ZZ", gym, tmp, out, lanes)), "counted: no prereg is refused")
        os.makedirs(os.path.join(gym, "prereg"))
        pre = os.path.join(gym, "prereg", "ZZ.json")
        write_json(pre, {"status": "TEMPLATE: not registered", "prereg_id": "ZZ-v1"})
        ok("still a template" in str(quiet(counted, "ZZ", gym, tmp, out, lanes)), "counted: a template prereg is refused")
        write_json(pre, {"status": "registered", "prereg_id": "ZZ-v1", "contract": {"path": "", "sha256": ""}})
        ok("pins no contract" in str(quiet(counted, "ZZ", gym, tmp, out, lanes)), "counted: a prereg with no contract pin is refused")
        con = os.path.join(tmp, "contract.md")
        with open(con, "w", encoding="utf-8", newline="\n") as fh:
            fh.write("# the contract\n")
        write_json(pre, {"status": "registered", "prereg_id": "ZZ-v1", "contract": {"path": "contract.md", "sha256": "0" * 64}})
        ok("another text" in str(quiet(counted, "ZZ", gym, tmp, out, lanes)), "counted: a stale contract pin is refused")
        write_json(pre, {"status": "registered", "prereg_id": "ZZ-v1",
                         "contract": {"path": "contract.md", "sha256": sorted(file_shas(con))[0]}})
        why, _ = prereg_refusal("ZZ", gym, tmp)
        ok(why is None, "a registered prereg whose pin matches the contract passes the prereg gate")
        # a pin whose path leaves the checkout is refused, however it is spelled, though the sha256 matches
        away = os.path.join(other, "contract.md")
        shutil.copyfile(con, away)
        spellings = [away, os.path.join("gym", "..", "..", os.path.basename(other), "contract.md")]
        try:
            spellings.append(os.path.relpath(away, tmp))
        except ValueError:
            pass
        whys = []
        for spelled in spellings:
            write_json(pre, {"status": "registered", "prereg_id": "ZZ-v1",
                             "contract": {"path": spelled, "sha256": sorted(file_shas(con))[0]}})
            whys.append(prereg_refusal("ZZ", gym, tmp)[0] or "")
        ok(all("not a file inside this checkout" in w for w in whys),
           "counted: a contract path that leaves the checkout (absolute, or by ..) is refused")
        write_json(pre, {"status": "registered", "prereg_id": "ZZ-v1",
                         "contract": {"path": os.path.join("gym", "..", "contract.md"), "sha256": sorted(file_shas(con))[0]}})
        ok(prereg_refusal("ZZ", gym, tmp)[0] is None, "a contract path with .. that stays inside the checkout passes")
        write_json(pre, {"status": "registered", "prereg_id": "ZZ-v1",
                         "contract": {"path": "contract.md", "sha256": sorted(file_shas(con))[0]}})
        # the tree not clean after the collect: the runner makes the run VOID, whatever the lane said
        said = {"verdict": "PASS", "n": 3, "why": "stub", "headline": 1.0}
        v = void_if_unsound(said, {"tree_clean_after": False, "tree_changes_after": ["?? stray.txt"]})
        ok(v["verdict"] == "VOID" and v["lane_verdict"] == "PASS" and "stray.txt" in v["why"] and "PASS" in v["why"]
           and said["verdict"] == "PASS", "a run whose tree is not clean after the collect is VOID, with the reason and the lane's word")
        ok(void_if_unsound(said, {"tree_clean_after": True}) is said, "a clean tree and a HEAD that did not move leave the lane's result as it is")
        v1, v2 = void_if_unsound(said, {"tree_clean_after": None}), void_if_unsound(said, {})
        ok(v1["verdict"] == "VOID" and v1["lane_verdict"] == "PASS" and "git could not say" in v1["why"] and v2["verdict"] == "VOID",
           "a counted run after which git cannot say whether the tree is clean is VOID, not clean")
        v = void_if_unsound(said, {"tree_clean_after": True, "head_moved": "from aaaa to bbbb"})
        ok(v["verdict"] == "VOID" and v["lane_verdict"] == "PASS" and "HEAD moved during the collect (from aaaa to bbbb)" in v["why"],
           "a counted run whose collect moved HEAD is VOID, though the tree is clean after it")
        # the same through git itself, when there is one: a collect that commits, and one that commits and resets back
        repo = os.path.join(tmp, "repo")
        genv = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        genv.update(GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.invalid", GIT_COMMITTER_NAME="t",
                    GIT_COMMITTER_EMAIL="t@example.invalid", GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")

        def g(*args):
            try:
                return subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True, timeout=60, env=genv).returncode == 0
            except (OSError, subprocess.SubprocessError):
                return False

        os.makedirs(repo)
        if g("init", "-q") and g("commit", "-q", "--allow-empty", "-m", "one"):
            class Commits(Stub):
                steps = (("commit", "-q", "--allow-empty", "-m", "two"),)

                @classmethod
                def collect(cls, run_dir, root, mode):
                    for step in cls.steps:
                        g(*step)
                    return {}

            run_out = os.path.join(tmp, "out-repo")
            m1 = quiet(start_run, "ZZ", Commits, "counted", repo, run_out)[2]
            Commits.steps = (("commit", "-q", "--allow-empty", "-m", "three"), ("reset", "-q", "--hard", "HEAD~1"))
            m2 = quiet(start_run, "ZZ", Commits, "counted", repo, run_out)[2]
            m3 = quiet(start_run, "ZZ", Stub, "counted", repo, run_out)[2]
            ok(m1["tree_clean_after"] is True and "from " in m1.get("head_moved", "") and unsound(m1),
               "a collect that commits: the tree is clean, HEAD moved, the run is unsound")
            ok(m2["tree_clean_after"] is True and "reflog" in m2.get("head_moved", "") and unsound(m2),
               "a collect that commits and resets back: the same commit, another reflog, the run is unsound")
            ok(m3["tree_clean_after"] is True and "head_moved" not in m3 and unsound(m3) is None,
               "a collect that leaves git alone: clean, HEAD where it was, sound")
            # under a sweep the earlier lanes' records are in the tree, uncommitted: left out of the clean checks,
            # and nothing else is
            name = "g" + "ym"  # not written as a path: the scaffold rewrites the gym folder's path in this file
            rgym = os.path.join(repo, name)
            os.makedirs(os.path.join(rgym, "series"))
            os.makedirs(os.path.join(rgym, "grades"))
            for rel in ("series/G0.json", "grades/G0-x.md"):
                with open(os.path.join(rgym, rel), "w", encoding="utf-8") as fh:
                    fh.write("{}\n")
            skip = sweep_records(rgym, repo, {SWEEP_ENV: "out/sweeps/s1"})
            ok(sweep_records(rgym, repo, {}) == () and skip == tuple(name + "/" + d for d in RECORD_DIRS),
               "the record folders are left out only under a sweep (FOUNDRY_SWEEP): series, charts, grades under the gym")
            ok(len(tree_changes(repo)) == 2 and tree_changes(repo, skip) == [],
               "by hand, another run's uncommitted records are a change; under a sweep they are not")
            with open(os.path.join(repo, "stray.txt"), "w", encoding="utf-8") as fh:
                fh.write("x\n")
            with open(os.path.join(rgym, "notes.md"), "w", encoding="utf-8") as fh:
                fh.write("x\n")
            left = sorted(line.split()[-1] for line in tree_changes(repo, skip))
            ok(left == [name + "/notes.md", "stray.txt"], "under a sweep every other change still counts, in the gym too")
            m4 = quiet(start_run, "ZZ", Stub, "counted", repo, run_out, skip)[2]
            ok(m4["tree_clean_after"] is False and m4.get("records_left_out") == list(skip) and "stray.txt" in unsound(m4),
               "the check after the collect leaves the same folders out, and says so in the manifest")
            os.remove(os.path.join(repo, "stray.txt"))
            shutil.rmtree(rgym)
            # a collect that leaves GIT_DIR set in this process does not blind the checks after it
            had = {k: os.environ.get(k) for k in GIT_REDIRECTS}

            class Redirects(Stub):
                @staticmethod
                def collect(run_dir, root, mode):
                    os.environ["GIT_DIR"] = os.path.join(root, "no-such-git-dir")
                    with open(os.path.join(root, "stray.txt"), "w", encoding="utf-8") as fh:
                        fh.write("x\n")
                    return {}

            try:
                m4 = quiet(start_run, "ZZ", Redirects, "counted", repo, run_out)[2]
            finally:
                for k, v in had.items():
                    if v is None:
                        os.environ.pop(k, None)
                    else:
                        os.environ[k] = v
            ok(m4["tree_clean_after"] is False and any("stray.txt" in c for c in m4.get("tree_changes_after", [])),
               "a collect that sets GIT_DIR and leaves a file: the runner still sees the file (it asks git without GIT_DIR)")
        else:
            print("  skip the git cases: git could not make a scratch repository here")

        class Exits(Stub):
            code = 0

            @classmethod
            def collect(cls, run_dir, root, mode):
                raise SystemExit(cls.code)

        class Interrupted(Stub):
            @staticmethod
            def collect(run_dir, root, mode):
                raise KeyboardInterrupt()

        class Broken(Stub):
            @staticmethod
            def collect(run_dir, root, mode):
                raise RuntimeError("the collect broke")

        real, real_out = dict(LANES), os.environ.get("GYM_OUT")
        LANES.clear()
        LANES["ZZ"] = Broken
        os.environ["GYM_OUT"] = out  # main() takes no folder: its run folder goes under the temp folder too
        try:
            rc3 = quiet(main, ["dev", "ZZ"])
            rc2 = quiet(main, ["dev", "NOPE"])
            LANES["ZZ"] = Exits
            rc_exit0 = quiet(main, ["dev", "ZZ"])
            Exits.code = 7
            rc_exit7 = quiet(main, ["dev", "ZZ"])
            Exits.code = None
            rc_exit_none = quiet(main, ["dev", "ZZ"])
            LANES["ZZ"] = Interrupted
            rc_int = quiet(main, ["dev", "ZZ"])
        finally:
            LANES.clear()
            LANES.update(real)
            if real_out is None:
                os.environ.pop("GYM_OUT", None)
            else:
                os.environ["GYM_OUT"] = real_out
        ok(rc3 == 3 and rc2 == 2, "an error that is no refusal exits 3 (the runner failed; no verdict); a refusal exits 2")
        ok((rc_exit0, rc_exit7, rc_exit_none) == (3, 3, 3), "a lane that calls sys.exit, with 0, 7 or nothing, exits 3: never the PASS code")
        ok(rc_int == 130, "an interrupt exits 130, not a verdict's code")
        ok("git checkout" in str(quiet(counted, "ZZ", gym, tmp, out, lanes)) or "not clean" in str(quiet(counted, "ZZ", gym, tmp, out, lanes)),
           "counted: outside a clean git checkout is refused")
        ok(not os.path.exists(os.path.join(gym, "series")), "every refusal published nothing")
        run_dir = os.path.join(out, "ZZ", "20300101-000000-abcd")
        os.makedirs(run_dir)
        result = {"verdict": "FAIL", "n": 3, "why": "stub", "headline": 0.5, "bar": 0.9}
        spath, gpath = publish("ZZ", Stub, result, "20300101-000000-abcd", run_dir, {"commit": "c0ffee"}, {"prereg_id": "ZZ-v1"}, gym, tmp)
        with open(spath, encoding="utf-8") as fh:
            doc = json.load(fh)
        p = doc["points"][0]
        ok(doc["meta"] == {"lane": "ZZ", "grader": "zz-v1", "prereg": "ZZ-v1"} and p["run_id"] == "20300101-000000-abcd"
           and p["verdict"] == "FAIL" and p["n"] == 3 and isinstance(p["ts"], float),
           "publish: the series holds meta and one point with run_id, verdict, n and an epoch ts")
        ok(os.path.isfile(gpath) and os.path.isfile(os.path.join(gym, "charts", "ZZ.html")), "publish: the grade and the chart are written")

        # a lane whose honest_grade fails: no point, no grade file (the runner then exits 3, no verdict)
        def raising(result, run_dir):
            raise RuntimeError("the lane's grade text failed")

        Bad = type("Bad", (Stub,), {"honest_grade": staticmethod(raising)})
        try:
            publish("ZZ", Bad, result, "20300101-000009-abcd", run_dir, {}, {"prereg_id": "ZZ-v1"}, gym, tmp)
            failed = False
        except RuntimeError:
            failed = True
        with open(spath, encoding="utf-8") as fh:
            after = json.load(fh)["points"]
        ok(failed and len(after) == 1 and not os.path.exists(os.path.join(gym, "grades", "ZZ-20300101-000009-abcd.md")),
           "publish: a grade text that fails leaves no point in the series and no grade file")
        # a chart that cannot be drawn after the point is published: the point and the grade stand
        real_chart = gym_kit.write_chart

        def no_chart(*a, **kw):
            raise OSError("no chart today")

        gym_kit.write_chart = no_chart
        try:
            drawn = quiet(publish, "ZZ", Stub, result, "20300101-000010-abcd", run_dir, {}, {"prereg_id": "ZZ-v1"}, gym, tmp)
        finally:
            gym_kit.write_chart = real_chart
        with open(spath, encoding="utf-8") as fh:
            after = json.load(fh)["points"]
        ok(isinstance(drawn, tuple) and len(after) == 2 and os.path.isfile(drawn[1]),
           "publish: a chart that cannot be drawn does not undo the point or the grade")
        os.remove(drawn[1])
        write_json(spath, {"meta": doc["meta"], "points": [p]})
        ok(sys.dont_write_bytecode and os.environ.get("PYTHONDONTWRITEBYTECODE"),
           "the runner writes no bytecode, and tells the commands it starts not to")
        write_json(spath, {"meta": {"lane": "ZZ", "grader": "older", "prereg": ""}, "points": []})
        publish("ZZ", Stub, result, "20300101-000001-abcd", run_dir, {}, {"prereg_id": "ZZ-v1"}, gym, tmp)
        try:
            publish("ZZ", type("Other", (Stub,), {"GRADER_VERSION": "zz-v2"}), result, "20300101-000002-abcd", run_dir, {}, {"prereg_id": "ZZ-v1"}, gym, tmp)
            ok(False, "a series with points refuses another grader version")
        except ValueError:
            ok(True, "an empty series takes the grader's meta; one with points refuses another grader version")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
        shutil.rmtree(other, ignore_errors=True)
    n = sum(checks)
    print("run.py selftest: %d/%d ok" % (n, len(checks)))
    return 0 if n == len(checks) else 1


def main(argv):
    try:
        if argv == ["list"]:
            for lane, name in LANES.items():
                try:
                    title = getattr(load_lane(lane), "TITLE", "")
                except Refused as e:
                    title = "(%s)" % e
                print("%-6s %-24s %s" % (lane, name, title))
            return 0
        if argv == ["selftest"]:
            rc = gym_kit._selftest()
            print("run.py:")
            rc |= _selftest()
            for lane in LANES:
                print("lane %s:" % lane)
                rc |= load_lane(lane).selftest()
            print("gym selftest: %s" % ("ok" if rc == 0 else "FAILED"))
            return rc
        if len(argv) == 2 and argv[0] == "dev":
            return dev(argv[1])
        if len(argv) >= 2 and argv[0] == "counted":
            plain, got = options(argv[1:], ("grader", "builder"))
            if len(plain) == 1:
                return counted(plain[0], **got)
        if len(argv) >= 2 and argv[0] == "regrade":
            plain, got = options(argv[1:], ("run-dir", "grader", "builder"))
            if len(plain) == 2:
                if "run-dir" not in got:
                    raise Refused("regrade needs --run-dir DIR, the counted run's folder")
                return regrade(plain[0], plain[1], got.pop("run-dir"), **got)
    except Exception as e:  # noqa: BLE001 - a refusal exits 2; any other error is the runner's failure, exit 3
        if getattr(e, "gym_refused", False) is True:
            print("refused: %s" % e, file=sys.stderr)
            return 2
        traceback.print_exc()
        print("the runner failed; no verdict (%s: %s). Exit 3 is not a verdict word: nothing here says PASS or FAIL"
              % (type(e).__name__, e), file=sys.stderr)
        return 3
    except SystemExit as e:  # a lane, or code it calls, ended the process: its code must not pass for a verdict's
        traceback.print_exc()
        print("the runner failed; no verdict (the lane, or code it calls, called sys.exit(%r)). Exit 3 is not a verdict "
              "word: nothing here says PASS or FAIL" % (e.code,), file=sys.stderr)
        return 3
    except KeyboardInterrupt:
        print("interrupted; no verdict", file=sys.stderr)
        return 130
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
