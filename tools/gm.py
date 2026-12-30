"""gm.py: the general manager's desk. The level between the founder and the manager.

    gm.py stand-down --by LINE                   how the G.M. leaves the desk (office.py clock-out); writes nothing
    gm.py pulse [--json] [--no-goal]             progress, alignment, size, flow: one read, with what to correct
    gm.py size [--root DIR] [--with BRANCH ...]  the codebase against what was expected of it (DIR: another checkout);
                                                 --with: the tree as it would be with those branches merged. Exit 1
                                                 only when an area is over the most allowed: expected is not a limit
    gm.py inbox ask --from MGR-3 --question "..." [--options "a | b"] [--recommend "a"] [--blocks "Q8"]
    gm.py inbox list [--open] | show Q3
    gm.py inbox rule Q3 --by LINE --ruling "..." --source "D24: '<the user's words>'"
    gm.py inbox escalate Q3 --by LINE [--recommend "a"] [--why "..."]
    gm.py inbox close Q3 --by LINE --decision D31     the user answered; the manager has been told
    gm.py act --by LINE --kind reorder --what "..." --why "..." --serves "APP-1"
    gm.py act --by LINE --kind research --what "<the question>" --why "<what the answer is for>"
                                                 a use of the G.M.'s read-only research subagent
    gm.py act --by LINE --kind workflow --badge WFL-01 --what "..." --why "..."
                                                 an action on one workflow run, logged against its badge
    gm.py actions [--last 10]                    corrective actions, then the research uses apart
    gm.py selftest

--by LINE is the G.M.'s signed badge line, the one the crew office mints on the user's own words
(`office.py gm --name N --words "..."`); the G.M. must be the roster's current one and on the clock. The office
is the only place a G.M. is made: this desk has no appoint of its own. Records name the G.M. by its id (GM-n).

Everything it writes is under the crew office (paths.office)/gm: inbox.jsonl, actions.jsonl, pulse.jsonl. It
writes nothing else: not the state, not the queue, not the roadmap, not the roster. The G.M. changes those
through board.py and flow.py, or hands the manager the file, and logs what it did with `act`.
Standard library only. The settings are .foundry/gm.toml (every key optional).

At the desk means heard from: a G.M. on the clock that has gone STALE (not heard for limits.manager_stale_min of
foundry.toml) is absent, and questions go straight to the user until it posts progress again.

What a ruling is, and is not. A manager's question is ruled on by the G.M. only when the answer already
stands somewhere the user put it: an answered decision, a roadmap row, a rule, the goal. `rule` refuses
a ruling with no source. Anything that is the user's own (the goal, a cut line, a limit, money, a
key, the harness, the definition of done, and the words [desk] users_own in gm.toml adds) is escalated: it
gets its D-number and the user answers it in their own words. The G.M. never answers for the user.
"""
import argparse
import datetime as dt
import fnmatch
import glob
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
from pathlib import Path

try:
    import tomllib
except ImportError:  # pragma: no cover
    tomllib = None

sys.path.insert(0, str(Path(__file__).resolve().parent))
import office as off  # noqa: E402  (the crew office: the G.M.'s badge is minted and checked there)

ROOT = off.ROOT  # the checkout this tool lies in, found by the profile loader wherever paths.tools is
RESEARCH = "research"  # a use of the G.M.'s read-only research subagent: logged, but not a corrective action
KINDS = {
    "reorder": "moved a queued shift or a block of the current shift",
    "resize": "split, joined or re-sized blocks without changing what done means",
    "stop": "told the manager to stop or carry a block that serves no line of the goal, or loops",
    "fix-round": "ordered a fix round or a re-review for a filed failure",
    "review": "ordered an independent review before a merge",
    "workflow": "changed a plan chart, a brief template line or the order of steps the crew follows; with --badge "
                "WFL-n, asked for, narrowed or stopped that one run, through the manager",
    "unblock": "ruled on a manager's question from a source, or gave the manager the next block to take",
    "escalate": "took a question to the user with a recommendation",
    RESEARCH: "used the G.M.'s one read-only research subagent on a question (not crew, no badge; its report is "
              "never a ruling, a grade, a review or evidence for a line of the goal)",
}
NEVER = [
    "change the goal, a requirement, a cut line or the definition of done (the user's)",
    "raise or fill a limit: usage stop, headcount, heavy work, workflows on a shift and their caps, a spend cap, the fix fund (the user's)",
    "order or run a paid call, or approve one (the user's, with a ceiling named)",
    "answer a decision of the user's in the user's name",
    "touch a key or a secret, a file that holds a hard rule, the harness config or a hook",
    "edit a prereg, a lane's bar or any grader-owned file; grade; merge; build; hire or message the crew",
]
GOAL_S = 120  # how long the goal command may take when gm.toml's [goal] timeout_s names nothing
GIT_PLACE = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR", "GIT_OBJECT_DIRECTORY", "GIT_PREFIX",
             "GIT_ALTERNATE_OBJECT_DIRECTORIES")
NOT_A_CAP = ("expected is not a limit: past it, find out why, and cut nothing to meet it; only the most is one, and a "
             "brief says \"stays under the most\"")
USERS_OWN = re.compile(r"\b(spend|paid|pay|budget|ceiling|cap|usd|dollar|\$\d|key|secret|goal|cut line|"
                       r"usage stop|headcount|crew_max|heavy|workflow_(?:ok|agents|total|usage_margin)|push to|publish|settings\.json|hook|delete|hard rule)\b", re.I)


def now():
    return dt.datetime.now().astimezone()


def stamp():
    return now().isoformat(timespec="minutes")


def load_toml(p: Path) -> dict:
    if not p.is_file() or tomllib is None:
        return {}
    try:
        return tomllib.loads(p.read_text(encoding="utf-8"))
    except Exception as e:
        print(f"WARNING {p.name} does not parse ({e}); defaults used")
        return {}


class Desk:
    def __init__(self, root: Path = ROOT):
        self.root = root
        prof = load_toml(root / ".foundry" / "foundry.toml")
        paths = prof.get("paths", {})
        # where the G.M.'s badge is checked and the inbox kept: the crew office as office.py finds it (the main
        # checkout's, or FOUNDRY_PATHS_OFFICE), so board.py and office.py round read the same inbox from any
        # worktree; for any other root (the selftest's scratch project), that root's own office
        self.badges = off.office_dir() if root == ROOT else root / paths.get("office", "out/foundry")
        self.office = self.badges / "gm"
        self.state_path = root / paths.get("state", "docs/progress/state.json")
        self.handoff = root / paths.get("handoff", "docs/handoff")
        self.tools = Path(__file__).resolve().parent if root == ROOT else root / paths.get("tools", "scripts/foundry")
        self.usage_stop = prof.get("limits", {}).get("usage_stop", off.prof().get("limits.usage_stop"))
        self.cfg = load_toml(root / ".foundry" / "gm.toml")

    def users_own(self, text: str):
        """The first word of `text` that marks it as the user's to answer: the built-in list, then gm.toml's own
        ([desk] users_own, a list of words or phrases). None when there is none."""
        hit = USERS_OWN.search(text or "")
        if hit:
            return hit.group(0)
        extra = [str(w).strip() for w in (self.cfg.get("desk") or {}).get("users_own") or [] if str(w).strip()]
        hit = re.search(r"\b(" + "|".join(map(re.escape, extra)) + r")\b", text or "", re.I) if extra else None
        return hit.group(0) if hit else None

    def state(self) -> dict:
        try:
            return json.loads(self.state_path.read_text(encoding="utf-8-sig"))
        except Exception:
            return {}

    def read(self, name: str) -> list:
        return off.jsonl(self.office / name)[0]  # the one reader: a line that cannot be read is skipped

    def append(self, name: str, rec: dict) -> None:
        self.office.mkdir(parents=True, exist_ok=True)
        try:
            with open(self.office / name, "rb") as f:
                f.seek(-1, os.SEEK_END)
                torn = f.read(1) != b"\n"
        except OSError:  # no file yet, or an empty one
            torn = False
        with open(self.office / name, "a", encoding="utf-8", newline="\n") as f:
            # after a line cut short (a full disk, a killed write) the record starts a line of its own, or both are lost
            line = json.dumps(rec, ensure_ascii=False)
            for ch in "\x85\u2028\u2029":  # pasted text holds them, and the reader's splitlines() would cut the line there
                line = line.replace(ch, f"\\u{ord(ch):04x}")
            f.write(("\n" if torn else "") + line + "\n")

    def key(self):
        """The crew office's badge key, or None. Read only: a missing key is never created here."""
        try:
            return bytes.fromhex(json.loads((self.badges / "badge_key.json").read_text(encoding="utf-8"))["key"])
        except (OSError, ValueError, KeyError, TypeError):
            return None

    def gm(self) -> dict:
        """The roster's current G.M. with its clock facts ({} when the office has none, or cannot be read)."""
        try:
            c = off.crew(self.badges)
        except Exception:
            return {}
        return next((b for b in c["badges"] if b["id"] == c.get("gm") and b.get("role") == "GM"), {})

    def at_desk(self):
        """(whether a G.M. is at the desk, the reason in words): desk_facts of the office this desk reads."""
        try:
            return desk_facts(off.crew(self.badges))
        except Exception as e:
            return False, f"the crew office could not be read ({type(e).__name__})"

    def need_gm(self, by: str) -> str:
        """The id (GM-n) of the G.M. whose signed badge line --by is: the roster's current G.M., on the clock.
        Refused for anything else: an id typed alone, a changed line, a revoked or earlier G.M., anyone else's badge."""
        g = self.gm()
        if not g.get("on"):
            raise SystemExit("refused: no G.M. is at the desk" + (f" ({g['id']} is not on the clock: office.py clock-in)" if g else
                             " (the crew office mints one only on the user's own words: office.py gm --name N --words \"...\")"))
        line = " ".join(str(by or "").split())
        if not line.startswith(off.badge_prefix() + " "):
            raise SystemExit(f"refused: --by is the G.M.'s signed badge line (\"{off.badge_prefix()} ID:GM-n ... SIG:...\"), "
                             "minted on the user's own words by office.py gm; an id alone is not a badge")
        key = self.key()
        if key is None:
            raise SystemExit(f"refused: no crew office key under {self.badges}, so no badge can be checked")
        roster = off.read_roster(self.badges)
        try:
            rec = off.verify_line(key, roster, line)
        except off.Refused as e:
            raise SystemExit(f"refused: {e}")
        if rec.get("role") != "GM":
            raise SystemExit(f"refused: {rec['id']} is a {str(rec.get('role', '?')).lower()}'s badge, not the G.M.'s")
        if roster.get("gm") != rec["id"] or g.get("id") != rec["id"]:
            raise SystemExit(f"refused: {rec['id']} is not the G.M. at the desk ({g.get('id')})")
        here, why = self.at_desk()
        if not here:  # it is back, or never punches: the badge is good, but every other tool reads the desk as empty
            print(f"note: the desk reads empty ({why}), so questions go straight to the user. Post progress to be at it "
                  f"again: {off.tool()} progress --badge \"<your line>\" --pct <n> --note \"<what you are on>\"")
        return rec["id"]


# ---------------------------------------------------------------- the desk
def desk_facts(c):
    """(whether a G.M. is at the desk, the reason in words) from the crew facts `c` (office.crew). At the desk is on the
    clock and heard from: a badge that reads STALE by the profile's own limit has nobody behind it, and a question left
    with it waits on nobody. The one reading for this desk and for board.py's decide ask and brief."""
    g = next((b for b in c.get("badges") or [] if b["id"] == c.get("gm") and b.get("role") == "GM"), None)
    if g is None:
        return False, "no G.M. is appointed"
    if not g.get("on"):
        return False, f"{g['id']} is not on the clock"
    if g.get("status") == "STALE":
        return False, (f"{g['id']} is on the clock but was last heard {off.ago(c['now'] - g['heard'])} ago, past the limit "
                       f"of {off.ago(off.limit_s('manager_stale_min'))} (limits.manager_stale_min)")
    return True, f"{g['id']} is at the desk, heard {off.hhmm(g['heard'], c['now'])}"


def cmd_stand_down(a, d: Desk):
    """The G.M. leaves the desk by clocking out of the crew office; this only checks the line and says how."""
    gid = d.need_gm(a.by)
    print(f"{gid} leaves the desk by clocking out: {off.tool()} clock-out --badge \"<your line>\" --result done "
          "--note \"<what is open, and who waits on it>\". Write the hand-off note first (/foundry-gm hand-off).")


# ---------------------------------------------------------------- measures
def hours(text: str) -> float:
    m = re.match(r"\s*(\d+(?:\.\d+)?)\s*h", text or "")
    return float(m.group(1)) if m else 0.0


def goal(d: Desk) -> dict:
    g = d.cfg.get("goal", {})
    cmd = g.get("command", "")
    if not cmd:
        return {"note": "no [goal] command in .foundry/gm.toml"}
    limit = g.get("timeout_s", GOAL_S)
    if isinstance(limit, bool) or not isinstance(limit, (int, float)) or not 0 < limit < float("inf"):
        return {"note": f"[goal] timeout_s in .foundry/gm.toml is a number of seconds, not {limit!r}: the goal command was not run"}
    try:
        r = off.run_tree(cmd, d.root, limit)  # the limit ends the command's whole process tree, not its shell alone
    except subprocess.TimeoutExpired:
        return {"note": f"the goal command was stopped after {limit:g} s ([goal] timeout_s in .foundry/gm.toml)"}
    except Exception as e:
        return {"note": f"the goal command failed: {e}"}
    lines = []
    for m in re.finditer(g.get("line", r"^\s*\[(?P<status>[A-Z ]+?)\s*\]\s+(?P<id>\S+)\s+(?P<text>.*)$"), r.stdout, re.M):
        lines.append({"id": m.group("id"), "status": m.group("status").strip(), "text": m.group("text").strip()})
    met = [l for l in lines if l["status"] == g.get("met", "MET")]
    return {"lines": lines, "met": len(met), "of": len(lines)}


def all_shifts(d: Desk, st: dict) -> list:
    """The current shift, the queue, then drafted shift files nobody has queued."""
    out, seen = [], set()
    cur = st.get("shift") or {}
    if cur:
        out.append(dict(cur, where="current")); seen.add(cur.get("id"))
    for q in st.get("queue") or []:
        out.append(dict(q, where="queued")); seen.add(q.get("id"))
    for f in sorted(glob.glob(str(d.handoff / "shifts" / "*.json"))):
        try:
            s = json.loads(Path(f).read_text(encoding="utf-8-sig"))
        except Exception:
            continue
        if s.get("id") not in seen:
            out.append(dict(s, where="drafted, not queued", file=os.path.relpath(f, d.root).replace("\\", "/")))
    return out


def alignment(d: Desk, st: dict, g: dict) -> dict:
    pat = re.compile(d.cfg.get("goal", {}).get("id", r"\b[A-Z]{2,5}-\d+\b"))
    open_ids = {l["id"] for l in g.get("lines", []) if l["status"] != "MET"}
    all_ids = {l["id"] for l in g.get("lines", [])}
    named, loose = {}, []
    for s in all_shifts(d, st):
        if s["where"] == "drafted, not queued" and s.get("id") in d.cfg.get("goal", {}).get("ignore_shifts", []):
            continue
        for b in s.get("blocks") or []:
            if b.get("status") in ("done", "skipped"):
                continue
            ids = set(pat.findall(b.get("title", "") + " " + b.get("done_when", ""))) & all_ids
            for i in ids:
                named.setdefault(i, []).append(f"{s.get('id')} {b.get('title', '')[:40]}")
            if not ids:
                loose.append({"shift": s.get("id"), "where": s["where"], "block": b.get("title", ""), "hours": hours(b.get("time", ""))})
    return {"unowned": sorted(open_ids - set(named)), "loose": loose, "named": named}


def glob_hit(path: list, pat: list) -> bool:
    """Whether a path (its parts) is one glob.glob(recursive=True) finds for the pattern (its parts): `**` alone is any
    number of folders, every other part matches one name, and no wildcard takes a name that starts with a dot."""
    if not pat:
        return not path
    if pat[0] == "**":
        return glob_hit(path, pat[1:]) or bool(path) and not path[0].startswith(".") and glob_hit(path[1:], pat)
    return (bool(path) and (pat[0].startswith(".") or not path[0].startswith(".")) and fnmatch.fnmatch(path[0], pat[0])
            and glob_hit(path[1:], pat[1:]))


def repo_files(root: Path):
    """The checkout's files as git sees them (tracked, and new ones it does not ignore), relative, with forward slashes;
    None outside git. git never enters an ignored folder or another worktree, where a walk of a checkout with dozens
    of worktrees reads and counts every copy. A submodule that is checked out is part of the tree, so its files count."""
    with off.fp.env_kept():
        for k in GIT_PLACE:  # set when a hook runs this: `root` is the checkout to read, whatever they name
            os.environ.pop(k, None)
        rc, out = off.git(["ls-files", "-z", "--cached", "--others", "--exclude-standard"], root, timeout=120)
        if rc != 0:
            return None
        if not out and off.git(["check-ignore", "-q", "."], root, timeout=30)[0] == 0:
            return None  # the checkout itself lies in another repository's ignored folder
        subs = submodules(root)
    files = {x for x in out.split("\0") if x}
    for s in subs:
        if (Path(root) / s / ".git").exists():
            files |= {f"{s}/{x}" for x in repo_files(Path(root) / s) or []}
    return sorted(files)


def submodules(root: Path) -> list:
    """The submodules git's index names under `root`, relative: checked out or not."""
    rc, out = off.git(["ls-files", "-z", "--stage"], root, timeout=120)
    return sorted({x.split("\t", 1)[1] for x in out.split("\0") if x.startswith("160000 ") and "\t" in x}) if rc == 0 else []


def area_files(root: Path, a: dict, files) -> list:
    """The files one area counts, each once however many of its globs name it. `files` is repo_files(root)."""
    hits = set()
    for pat in a.get("globs", []):
        if files is None or Path(pat).is_absolute() or ".." in Path(pat).parts:  # no git, or outside the checkout
            hits |= {os.path.relpath(p, root).replace("\\", "/") for p in glob.glob(str(root / pat), recursive=True)}
        else:
            parts = [x for x in pat.replace("\\", "/").split("/") if x not in ("", ".")]
            hits |= {f for f in files if glob_hit(f.split("/"), parts)}
    return sorted(f for f in hits if os.path.isfile(root / f) and not any(fnmatch.fnmatch(f, x) for x in a.get("skip", [])))


def size(d: Desk) -> list:
    rows, areas = [], d.cfg.get("size") or {}
    files = repo_files(d.root) if areas else None
    for name, a in areas.items():
        n = k = 0
        for rel in area_files(d.root, a, files):
            k += 1
            with open(d.root / rel, encoding="utf-8", errors="replace") as f:
                n += sum(1 for _ in f)
        exp, cap = a.get("expect", 0), a.get("max", 0)
        word = "over the most allowed" if cap and n > cap else "over what was expected" if exp and n > exp else "inside"
        rows.append({"area": name, "files": k, "lines": n, "expect": exp, "max": cap, "word": word, "why": a.get("why", "")})
    return rows


def flow(d: Desk, st: dict) -> dict:
    cur = st.get("shift") or {}
    blocks = cur.get("blocks") or []
    done = [b for b in blocks if b.get("status") in ("done", "skipped")]
    left_h = sum(hours(b.get("time", "")) for b in blocks if b not in done)
    queue_h = sum(hours(b.get("time", "")) for q in st.get("queue") or [] for b in q.get("blocks") or [])
    fails = st.get("failures") or []
    decs = [x for x in st.get("decisions") or [] if x.get("status") == "open"]
    pts = (st.get("usage") or {}).get("points") or []
    out = {"shift": cur.get("id"), "blocks_done": len(done), "blocks": len(blocks), "shift_hours_left": left_h,
           "queued_shifts": len(st.get("queue") or []), "queue_hours": queue_h,
           "failures_planned": sum(1 for f in fails if f.get("status") == "planned"), "failures": len(fails),
           "decisions_open": [x.get("id") for x in decs],
           "usage": pts[-1].get("weekly") if pts else None, "usage_stop": (st.get("usage") or {}).get("stop", d.usage_stop)}
    try:
        r = subprocess.run([sys.executable, str(d.tools / "office.py"), "status"], cwd=d.root, capture_output=True, text=True,
                           timeout=60, encoding="utf-8", errors="replace")
        m = re.search(r"on the clock \((\d+)\)", r.stdout); out["on_the_clock"] = int(m.group(1)) if m else None
        m = re.search(r"^\s*manager (\S+).*?heard (\d\d:\d\d)", r.stdout, re.M); out["manager"] = m.group(1) if m else None
        out["manager_heard"] = m.group(2) if m else None
    except Exception:
        out["on_the_clock"] = None
    try:
        r = subprocess.run(["git", "log", "-1", "--format=%cI|%h|%s"], cwd=d.root, capture_output=True, text=True, timeout=30,
                           encoding="utf-8", errors="replace")
        when, h, subj = r.stdout.strip().split("|", 2)
        out["last_commit"] = {"hash": h, "subject": subj[:90], "hours_ago": round((now() - dt.datetime.fromisoformat(when)).total_seconds() / 3600, 1)}
        r = subprocess.run(["git", "status", "--short"], cwd=d.root, capture_output=True, text=True, timeout=30, encoding="utf-8", errors="replace")
        out["uncommitted"] = len([l for l in r.stdout.splitlines() if l.strip()])
    except Exception:
        pass
    return out


def pulse(d: Desk, with_goal=True) -> dict:
    st = d.state()
    g = goal(d) if with_goal else {"note": "goal not read (--no-goal)"}
    al = alignment(d, st, g) if g.get("lines") else {"unowned": [], "loose": [], "named": {}}
    fl, sz = flow(d, st), size(d)
    inbox = off.inbox(d.badges)
    waiting = [q for q in inbox.values() if q["status"] == "open"]
    todo = []
    here, desk = d.at_desk()
    if waiting and not here:
        todo.append(f"the desk is empty ({desk}) and {len(waiting)} question(s) wait there: " + ", ".join(q["id"] for q in waiting)
                    + ": the manager takes them to the user now (board.py decide ask --from-inbox)")
    elif waiting:
        todo.append(f"{len(waiting)} question(s) from the manager wait at the desk: " + ", ".join(q["id"] for q in waiting) + " (gm.py inbox list --open)")
    esc = [q for q in inbox.values() if q["status"] == "escalated"]
    if esc:
        todo.append(f"{len(esc)} question(s) wait on the user: " + ", ".join(q["id"] for q in esc))
    if fl.get("on_the_clock") == 0 and fl["blocks_done"] < fl["blocks"]:
        todo.append(f"nobody is on the clock and {fl['blocks'] - fl['blocks_done']} block(s) of {fl['shift']} are not done: find what the manager waits on and unblock it")
    if fl.get("last_commit", {}).get("hours_ago", 0) > d.cfg.get("flow", {}).get("quiet_hours", 3):
        todo.append(f"no commit for {fl['last_commit']['hours_ago']} h")
    if al["unowned"]:
        todo.append("lines of the goal no block works toward: " + ", ".join(al["unowned"]))
    if al["loose"]:
        h = sum(x["hours"] for x in al["loose"])
        todo.append(f"{len(al['loose'])} block(s), {h:g} h, name no line of the goal: each needs a line it serves, the user's word that it is wanted anyway, or a cut")
    for r in sz:
        if r["word"] != "inside":
            todo.append(f"{r['area']} is {r['lines']} lines, {r['word']} "
                        + (f"({r['max']})" if "most" in r["word"] else f"({r['expect']}): find out why; it is not a limit, and nothing is cut to meet it"))
    if fl.get("usage") is not None and fl["usage"] >= fl["usage_stop"] - d.cfg.get("flow", {}).get("usage_margin", 10):
        todo.append(f"usage {fl['usage']}% is near the stop ({fl['usage_stop']}%): start nothing that would cross it; the stop is the user's")
    lim = d.cfg.get("flow", {}).get("failures_planned_max", 0)
    if lim and fl["failures_planned"] > lim:
        todo.append(f"{fl['failures_planned']} failures are planned and not fixed (more than {lim}): order a fix round or drop the ones nobody will fix")
    if st.get("rounds"):
        import board  # here only: the rules of a loop are board.py's, and it loads this file in turn
        for x in board.loops_of(st):
            if not x.get("closed") and board.loop_verdict(x)[0] == "STOP":
                todo.append(f"the rounds {x.get('id')} on {x.get('lane')} stand at STOP ({board.loop_verdict(x)[1]}): the manager "
                            "closes the loop, or the user raises its cap")
    if len(fl["decisions_open"]) > 0:
        todo.append(f"{len(fl['decisions_open'])} decision(s) wait on the user: " + ", ".join(fl["decisions_open"]))
    return {"at": stamp(), "goal": {k: v for k, v in g.items() if k != "lines"}, "goal_lines": g.get("lines", []),
            "alignment": al, "flow": fl, "size": sz, "todo": todo, "desk": {"at_desk": here, "why": desk}}


def cmd_pulse(a, d: Desk):
    p = pulse(d, with_goal=not a.no_goal)
    prev = d.read("pulse.jsonl")[-1:] if not a.json else []
    d.append("pulse.jsonl", {"at": p["at"], "met": p["goal"].get("met"), "of": p["goal"].get("of"), "blocks_done": p["flow"]["blocks_done"],
                             "lines": {r["area"]: r["lines"] for r in p["size"]}, "todo": len(p["todo"])})
    if a.json:
        print(json.dumps(p, indent=1, ensure_ascii=False)); return 0
    g, f = p["goal"], p["flow"]
    print(f"PULSE {p['at']}")
    print("\nPROGRESS")
    print(f"  goal: {g.get('met', '?')} of {g.get('of', '?')} lines met" + (f"  ({g['note']})" if g.get("note") else "")
          + (f"; last pulse {prev[0].get('met')} of {prev[0].get('of')} at {prev[0]['at']}" if prev else ""))
    print(f"  shift {f['shift']}: {f['blocks_done']} of {f['blocks']} blocks done, {f['shift_hours_left']:g} h left by the blocks' own estimates")
    print(f"  queue: {f['queued_shifts']} shift(s), {f['queue_hours']:g} h estimated")
    print("\nFLOW")
    print("  the desk: " + ("" if p["desk"]["at_desk"] else "empty: ") + p["desk"]["why"])
    print(f"  on the clock: {f.get('on_the_clock')}; manager " + (f"{f['manager']} heard {f.get('manager_heard') or '?'}" if f.get('manager') else "none appointed"))
    if f.get("last_commit"):
        print(f"  last commit {f['last_commit']['hours_ago']} h ago: {f['last_commit']['hash']} {f['last_commit']['subject']}")
    print(f"  uncommitted paths: {f.get('uncommitted')}; failures planned {f['failures_planned']} of {f['failures']}; usage " + ("not recorded" if f.get('usage') is None else f"{f['usage']}%") + f" (stop {f['usage_stop']}%)")
    print("\nALIGNMENT")
    al = p["alignment"]
    print("  lines no block works toward: " + (", ".join(al["unowned"]) or "none"))
    for x in al["loose"]:
        print(f"  names no line of the goal: {x['shift']} ({x['where']}) {x['block'][:70]}")
    print("\nSIZE (lines)" + (f"  {NOT_A_CAP}" if p["size"] else ""))
    for r in p["size"]:
        was = prev[0].get("lines", {}).get(r["area"]) if prev else None
        print(f"  {r['area']:<14} {r['lines']:>7}  expected {r['expect']:>6}  most {r['max']:>6}  {r['word']}" + (f"  ({r['lines'] - was:+d} since last pulse)" if was is not None else ""))
    print("\nTO CORRECT" if p["todo"] else "\nNothing to correct.")
    for i, t in enumerate(p["todo"], 1):
        print(f"  {i}. {t}")
    return 1 if p["todo"] else 0


def cmd_size(a, d: Desk):
    if getattr(a, "root", None):
        top = Path(a.root)
        if not top.is_dir():
            raise SystemExit(f"refused: no folder {a.root}")
        d = Desk(top.resolve())  # that checkout's own files and its own gm.toml
    if not d.cfg.get("size"):
        print("no [size.<area>] in .foundry/gm.toml: nothing is measured")
        return 0
    if getattr(a, "with_", None):
        rows, said = size_with(d, a.with_)
        print(said)
    else:
        rows = size(d)
    bad = 0
    for r in rows:
        bad += r["word"] == "over the most allowed"
        print(f"{r['area']:<14} {r['files']:>4} files {r['lines']:>7} lines  expected {r['expect']}  most {r['max']}  {r['word']}  {r['why']}")
    print(NOT_A_CAP)
    return 1 if bad else 0


def size_with(d: Desk, branches: list):
    """(size's rows, what was measured) for the tree as it would be with `branches` merged into this checkout's commit,
    against this checkout's gm.toml (a branch does not move its own limit). The merge is made in a scratch repository
    that borrows this one's objects, so nothing here changes: no branch, no worktree, no index. Refused when a branch
    is unknown or does not merge cleanly: a tree with conflict marks in it has no size."""
    def g(args, cwd, what):
        rc, out = off.git(args, cwd, timeout=300)
        if rc != 0:
            raise SystemExit(f"refused: {what}")
        return out.strip()
    with off.fp.env_kept(), tempfile.TemporaryDirectory(prefix="foundry-size-", ignore_cleanup_errors=True) as t:
        for k in GIT_PLACE:  # set when git itself runs this (a hook): the scratch repository must not be this one
            os.environ.pop(k, None)
        os.environ["GIT_LFS_SKIP_SMUDGE"] = "1"
        shas = [g(["rev-parse", "--verify", "--quiet", x + "^{commit}"], d.root, f"no commit {x!r} in {d.root}") for x in ["HEAD", *branches]]
        objects = Path(d.root, g(["rev-parse", "--git-path", "objects"], d.root, "git names no objects folder")).resolve()
        inside = g(["rev-parse", "--show-prefix"], d.root, "git names no top folder")  # a project below its repository's top
        g(["init", "-q", t], d.root, "git could not make a scratch repository")
        info = Path(t) / ".git" / "objects" / "info"
        info.mkdir(parents=True, exist_ok=True)
        (info / "alternates").write_text(objects.as_posix() + "\n", encoding="utf-8", newline="\n")
        # a shallow clone's history ends where this file says; without it the scratch repository looks for older commits
        shallow = Path(d.root, g(["rev-parse", "--git-path", "shallow"], d.root, "git names no shallow file"))
        if shallow.is_file():
            (Path(t) / ".git" / "shallow").write_bytes(shallow.read_bytes())
        quiet = ["-c", f"core.hooksPath={os.devnull}", "-c", "user.name=size", "-c", "user.email=size@example.invalid",
                 "-c", "commit.gpgSign=false", "-c", "core.longpaths=true"]
        g([*quiet, "checkout", "-q", "--detach", shas[0]], t, f"the tree at {shas[0][:8]} could not be read into a scratch folder")
        for x, sha in zip(branches, shas[1:]):
            g([*quiet, "merge", "-q", "--no-edit", "--no-ff", sha], t,
              f"{x} does not merge cleanly into {shas[0][:8]}, so the size after the merge cannot be measured: have it "
              "rebased, then measure again")
        m = Desk(Path(t).resolve() / inside)
        m.cfg = d.cfg
        rows, subs = size(m), submodules(m.root)
    return rows, (f"as it would be: {shas[0][:8]} with " + ", ".join(f"{x} ({s[:8]})" for x, s in zip(branches, shas[1:]))
                  + " merged (commits only: work not committed is not counted"
                  + (f"; nor are the files of its submodules: {', '.join(subs)}" if subs else "") + ")")


# ---------------------------------------------------------------- the inbox
fold = off.inbox_fold  # one reading of the inbox for the desk, board.py's decide ask and office.py round


def next_question(d: Desk) -> str:
    """The number after the highest in the inbox, a line that no longer reads included: an id never names two questions."""
    try:
        text = (d.office / "inbox.jsonl").read_text(encoding="utf-8", errors="replace")
    except FileNotFoundError:
        text = ""
    return "Q%d" % (max([int(n) for n in re.findall(r'"id"\s*:\s*"Q([0-9]{1,9})"', text)] or [0]) + 1)


def cmd_inbox(a, d: Desk):
    qs = off.inbox(d.badges)  # office.py's reader: a damaged line is skipped, as board.py and office.py round do
    if a.what == "ask":
        try:
            with off.fp.file_lock(d.office / ".inbox.lock"):  # two asks at once get two numbers
                qid = next_question(d)
                d.append("inbox.jsonl", {"ev": "ask", "id": qid, "at": stamp(), "from": a.frm, "question": a.question,
                                         "options": [o.strip() for o in (a.options or "").split("|") if o.strip()],
                                         "recommend": a.recommend or "", "blocks": a.blocks or ""})
        except off.fp.LockTimeout as e:
            raise SystemExit(f"refused: {e}; nothing was filed")
        here, desk = d.at_desk()
        print(f"{qid} is at the G.M.'s desk. Do not ask the user: the G.M. rules on it or takes it to the user."
              if here else f"{qid} is filed, but no G.M. is at the desk ({desk}): file the decision at once with `"
              f"{off.tool('board.py')} decide ask --by {shlex.quote(a.frm)} --from-inbox {qid} --question {shlex.quote(a.question)}`, "
              "then ask the user; the next G.M. sees it here.")  # quoted for a POSIX shell
        if a.blocks:
            print(f"While it waits, take the next block that does not need it ({a.blocks} is held).")
        return 0
    if a.what == "list":
        rows = [q for q in qs.values() if not a.open or q["status"] in ("open", "escalated")]
        for q in rows:
            print(f"{q['id']} [{q['status']}] from {q['from']} {q['at']}: {q['question'][:110]}" + (f"  (holds {q['blocks']})" if q.get("blocks") else ""))
        print(f"{len(rows)} question(s)")
        here, desk = d.at_desk()
        print(desk if here else f"the desk is empty ({desk}): questions go straight to the user")
        return 0
    q = qs.get(a.id)
    if not q:
        raise SystemExit(f"refused: no question {a.id}")
    if a.what == "show":
        print(json.dumps(q, indent=1, ensure_ascii=False)); return 0
    gid = d.need_gm(a.by)
    if a.what == "rule":
        if q["status"] != "open":
            raise SystemExit(f"refused: {a.id} is {q['status']}")
        if dn := off.inbox_named(d.state(), every=True).get(a.id):  # filed as a decision: the user answers it
            raise SystemExit(f"refused: {a.id} is already filed as {dn}: the user answers it; when they have, inbox close {a.id} --decision {dn}")
        if not (a.source or "").strip():
            raise SystemExit("refused: a ruling names its source (an answered decision, a roadmap row, a rule, the goal). No source: escalate it.")
        hit = d.users_own(q["question"])
        if hit and not a.settled:
            raise SystemExit(f"refused: the question touches what is the user's ({hit!r}). Escalate it, or, if the user's own recorded "
                             "words already settle it, rule again with --settled and quote those words in --source.")
        d.append("inbox.jsonl", {"ev": "rule", "id": a.id, "ruled": stamp(), "by": gid, "ruling": a.ruling, "source": a.source})
        d.append("actions.jsonl", {"at": stamp(), "by": gid, "kind": "unblock", "what": f"ruled on {a.id}: {a.ruling}", "why": a.source, "serves": q.get("blocks", "")})
        print(f"{a.id} ruled. Send the manager ({q['from']}) the ruling and its source in one message.")
        return 0
    if a.what == "escalate":
        if q["status"] != "open":
            raise SystemExit(f"refused: {a.id} is {q['status']}")
        d.append("inbox.jsonl", {"ev": "escalate", "id": a.id, "escalated": stamp(), "by": gid, "gm_recommend": a.recommend or q.get("recommend", ""), "why": a.why or ""})
        d.append("actions.jsonl", {"at": stamp(), "by": gid, "kind": "escalate", "what": f"{a.id} to the user", "why": a.why or "the user's to answer", "serves": q.get("blocks", "")})
        opts = " | ".join(q.get("options") or [])
        print(f"{a.id} goes to the user. File it in the register, then ask the user with your recommendation first:")
        print(f'  {off.tool("board.py")} decide ask --by {gid} --from-inbox {a.id} --question "{q["question"]}"'
              + (f' --options "{opts}"' if opts else "") + (f' --recommend "{a.recommend or q.get("recommend", "")}"' if (a.recommend or q.get("recommend")) else ""))
        print("Record the answer in the user's own words (board.py decide answer), then: gm.py inbox close " + a.id + " --by \"<your line>\" --decision D<n>")
        return 0
    if a.what == "close":
        d.append("inbox.jsonl", {"ev": "close", "id": a.id, "closed": stamp(), "by": gid, "decision": a.decision or ""})
        print(f"{a.id} closed" + (f" on {a.decision}" if a.decision else "") + f". Tell the manager ({q['from']}).")
        return 0


# ---------------------------------------------------------------- corrective action
def cmd_act(a, d: Desk):
    gid = d.need_gm(a.by)
    if a.kind not in KINDS:
        raise SystemExit("refused: kind is one of " + ", ".join(KINDS))
    badge = (a.badge or "").strip()
    if badge:
        if a.kind != "workflow":
            raise SystemExit("refused: --badge names a workflow's badge and goes with --kind workflow")
        rec = off.read_roster(d.badges)["badges"].get(badge) or {}
        if rec.get("kind") != "WORKFLOW":
            raise SystemExit(f"refused: {badge} is " + (f"a {rec['kind'].lower()} badge, not a workflow's" if rec else
                             "no badge on the roster") + f" ({off.tool()} roster lists them); a change of the crew's steps takes "
                             "--kind workflow with no --badge")
    # a research use only asks a question (often about what is the user's, such as a cap): it changes nothing, so
    # it needs no words of the user's; acting on its answer is a corrective action of its own, checked as one
    hit = d.users_own(a.what) if a.kind != RESEARCH else None
    if hit and not a.words:
        raise SystemExit(f"refused: this touches what is the user's ({hit!r}). It needs the user's own words: --words \"...\" (quoted, with when), or escalate.")
    d.append("actions.jsonl", {"at": stamp(), "by": gid, "kind": a.kind, "what": a.what, "why": a.why, "serves": a.serves or "", "words": a.words or "", **({"badge": badge} if badge else {})})
    print(f"logged: {a.kind}{' ' + badge if badge else ''}: {a.what}")
    if a.kind == RESEARCH:
        print("Its report is input, not a ruling: rule from a source or escalate. It is never a grade, a review or "
              "evidence for a line of the goal; when its finding needs acting on, tell the manager.")
    else:
        print("Tell the manager in one message naming the file and the commit, and what to do next.")


def cmd_actions(a, d: Desk):
    """The last --last corrective actions, then the last --last uses of the research subagent, listed apart: a
    research use is not an action and is never counted as a review."""
    rows = d.read("actions.jsonl")
    line = lambda r: f"{r['at']} {r['by']} {r['kind']}{' ' + str(r['badge']) if r.get('badge') else ''}: {r['what']}  [why: {r['why']}]" + (f"  [serves: {r['serves']}]" if r.get("serves") else "")
    acts = [r for r in rows if r.get("kind") != RESEARCH][-a.last:]
    for r in acts:
        print(line(r))
    print(f"{len(acts)} action(s)")
    res = [r for r in rows if r.get("kind") == RESEARCH][-a.last:]
    print("\nresearch (the G.M.'s read-only research subagent; not actions, not reviews):")
    for r in res:
        print(f"{r['at']} {r['by']} research: {r['what']}  [for: {r['why']}]")
    print(f"{len(res)} research use(s)")


def cmd_never(a, d: Desk):
    print("The G.M. may:"); [print(f"  {k}: {v}") for k, v in KINDS.items() if k != RESEARCH]
    print(f"And, apart from those: {RESEARCH}: {KINDS[RESEARCH]}")
    print("The G.M. never:"); [print(f"  - {n}") for n in NEVER]


# ---------------------------------------------------------------- selftest
def selftest() -> int:
    import contextlib
    import io
    import tempfile
    bad = []

    def expect(what, ok):
        print(("ok   " if ok else "FAIL ") + what)
        if not ok:
            bad.append(what)

    def run(*argv):
        """gm.py in this process: (exit code, what it printed, or its refusal)."""
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            try:
                return main(list(argv), root=root), buf.getvalue()
            except SystemExit as e:
                return 3, str(e)

    def office(*argv):
        """office.py in this process, on the scratch office: (exit code, what it printed)."""
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            try:
                rc = off.main(["office.py", *argv])
            except SystemExit as e:
                rc = e.code if isinstance(e.code, int) else 2
        return rc, buf.getvalue()

    def badge_of(out):
        return next((l[len("badge: "):] for l in out.splitlines() if l.startswith("badge: ")), "")

    with tempfile.TemporaryDirectory() as t:
        root = Path(t)
        (root / ".foundry").mkdir(); (root / "docs/progress").mkdir(parents=True); (root / "src").mkdir()
        (root / "src/a.py").write_text("x\n" * 30, encoding="utf-8")
        (root / ".foundry/gm.toml").write_text('[size.src]\nglobs=["src/*.py"]\nexpect=20\nmax=25\n[desk]\nusers_own=["plot"]\n', encoding="utf-8")
        (root / "docs/progress/state.json").write_text(json.dumps({"shift": {"id": "s1", "blocks": [{"title": "B1", "time": "2h", "done_when": "x"}]},
                                                                      "decisions": [{"id": "D1", "inbox": "Q3", "status": "open"}]}), encoding="utf-8")
        # the badges come from the crew office, here a scratch one: the same folder the desk checks them in
        with off.fp.env_kept():
            os.environ.pop("FOUNDRY_NOW", None)
            os.environ.update({"FOUNDRY_PATHS_OFFICE": str(root / "out/foundry"),
                               "FOUNDRY_PATHS_STATE": str(root / "docs/progress/state.json")})
            expect("the desk checks badges in the scratch office", Desk(root).badges == root / "out/foundry" == off.office_dir())

            def rule_refused(what, words, by, source="rules.md", qid="Q1"):
                """One case: `inbox rule` is refused, and says these words."""
                rc, msg = run("inbox", "rule", qid, "--by", by, "--ruling", "the first", "--source", source)
                expect(what, rc == 3 and words in msg)
            rule_refused("a ruling on a question that does not exist is refused", "no question Q1", "x")
            expect("the inbox is kept in the crew office board.py and office.py round read",
                   Desk(ROOT).office == off.office_dir() / "gm" and Desk(root).office / "inbox.jsonl" == root / "out/foundry" / off.INBOX)
            rc, out = run("inbox", "ask", "--from", "MGR-1", "--question", q1 := "Which of the user's two \"test\" names, $A or `B`?")
            cmd = out[out.find("at once with `") + 14:out.rfind("`, then ask the user")]
            expect("with no G.M. at the desk a manager is told to ask the user; the decide ask it prints runs as printed, the question quoted",
                   rc == 0 and "Do not ask" not in out and cmd.startswith(off.tool("board.py"))
                   and shlex.split(cmd)[-8:] == ["decide", "ask", "--by", "MGR-1", "--from-inbox", "Q1", "--question", q1])
            rule_refused("nobody rules while no G.M. is at the desk", "no G.M.", "GM-1")
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                rc, msg = run("appoint", "--name", "t", "--session", "local_x")
            expect("the desk has no appoint of its own: the crew office makes the G.M.",
                   rc == 3 and "invalid choice: 'appoint'" in err.getvalue() and not Desk(root).gm())
            orc, out = office("gm", "--name", "gm-t", "--words", "be the G.M. (the user, in the selftest)", "--session", "local_x")
            g1 = badge_of(out)
            orc2, _ = office("appoint", "--name", "mgr-t")
            m1 = badge_of(_)
            expect("the crew office mints the G.M.'s badge (GM-1) and a manager's", orc == 0 and " ID:GM-1 " in g1 and orc2 == 0 and m1)
            rc, msg = run("inbox", "rule", "Q1", "--by", g1, "--ruling", "the first", "--source", "rules.md")
            import flow_graph as fg
            try:
                fg.manager(g1, office_dir=root / "out/foundry"); edits = True
            except fg.Refused:
                edits = False
            expect("a G.M. badge that is not on the clock does not rule, nor edit the graph", rc == 3 and "not on the clock" in msg and not edits)
            office("clock-in", "--badge", g1); office("clock-in", "--badge", m1)
            rule_refused("--by is the badge line: an id alone is refused", "badge line", "GM-1")
            rule_refused("a changed badge line is refused", "signature", g1.replace("NAME:", "NAME:X"))
            rule_refused("a ruling with no source is refused", "source", g1, source="")
            rule_refused("only the G.M. at the desk rules: the manager's badge is refused", "not the G.M.'s", m1)
            rc, _ = run("inbox", "rule", "Q1", "--by", g1, "--ruling", "the first", "--source", "rules.md: one source for done-when")
            q1 = fold(Desk(root).read("inbox.jsonl")).get("Q1", {})
            expect("a sourced ruling on a working question is taken, under the G.M.'s id (not its line)", rc == 0 and q1.get("by") == "GM-1")
            run("inbox", "ask", "--from", "MGR-1", "--question", "May the fix round spend 3 USD?")
            rule_refused("a question about money is not the G.M.'s to rule on", "user's", g1, source="my judgement", qid="Q2")
            rc, out = run("inbox", "escalate", "Q2", "--by", g1, "--recommend", "no")
            expect("it is escalated instead, and the decide ask it prints names the question (--from-inbox Q2)",
                   rc == 0 and "decide ask --by GM-1 --from-inbox Q2 " in out)
            expect("... with the profile's interpreter and board.py's path, not a bare python",
                   f"  {off.tool('board.py')} decide ask --by GM-1 --from-inbox Q2 " in out)
            run("inbox", "ask", "--from", "MGR-1", "--question", "Which folder name?")  # Q3, which the state's D1 names
            rule_refused("a question already filed as a D is not ruled on: the user answers it", "already filed as D1", g1, qid="Q3")
            add = lambda f, t: (Desk(root).office / f).write_text((Desk(root).office / f).read_text(encoding="utf-8") + t, encoding="utf-8", newline="\n")
            add("inbox.jsonl", "{not json\n")
            rc, out = run("inbox", "list")
            expect("gm.py inbox list reads on past a damaged line, as office.inbox does",
                   rc == 0 and "Q1 [ruled]" in out and "Q2 [escalated]" in out)
            rc, msg = run("act", "--by", g1, "--kind", "reorder", "--what", "raise the usage stop to 95", "--why", "x")
            expect("an action that touches a limit is refused without the user's words", rc == 3)
            rc, msg = run("act", "--by", g1, "--kind", "merge", "--what", "merge it", "--why", "x")
            expect("an action outside the G.M.'s kinds is refused", rc == 3)
            rc, msg = run("act", "--by", g1, "--kind", "reorder", "--what", "change the plot of the tour", "--why", "x")
            expect("a word gm.toml's [desk] users_own adds is the user's too", rc == 3 and "'plot'" in msg)
            wt = root / "wt"; (wt / ".foundry").mkdir(parents=True); (wt / "src").mkdir()
            (wt / "src/a.py").write_text("x\n" * 5, encoding="utf-8")
            (wt / ".foundry/gm.toml").write_text('[size.src]\nglobs=["src/*.py"]\nexpect=20\nmax=25\n', encoding="utf-8")
            (rc, here), (rc2, there) = run("size"), run("size", "--root", str(wt))
            expect("gm.py size measures this checkout, and with --root another one",
                   rc == 1 and "30 lines" in here and rc2 == 0 and "5 lines" in there)
            rc, _ = run("act", "--by", g1, "--kind", "reorder", "--what", "moved s3 ahead of s2", "--why", "s2 waits on D7", "--serves", "APP-1")
            expect("an action inside its authority is logged", rc == 0)
            rc, _ = run("act", "--by", g1, "--kind", "research", "--what", "what would lifting the fix fund cap cost, by F022's records?",
                        "--why", "the facts before escalating F022")
            add("actions.jsonl", "{torn\n" + "[" * 200000 + "\n")
            rows = Desk(root).read("actions.jsonl")
            expect("a use of the research subagent is logged as kind research, and asking about a cap needs no user's words; "
                   "the desk reads on past a torn line and one nested too deep ",
                   rc == 0 and rows[-1]["kind"] == "research" and rows[-1]["by"] == "GM-1")
            rc, msg = run("act", "--by", m1, "--kind", "research", "--what", "a question", "--why", "x")
            expect("a research use takes the G.M.'s badge like any act", rc == 3 and "not the G.M.'s" in msg)
            head, _, tail = run("actions")[1].partition("research (the G.M.'s read-only research subagent")
            expect("gm.py actions lists the research use apart from the actions, and never as a review",
                   "3 action(s)" in head and "research:" not in head and "F022" in tail and "1 research use(s)" in tail
                   and "review" not in tail.split("\n", 1)[1])
            may = run("never")[1].split("The G.M. never:")[0]
            expect("gm.py never names research apart from the corrective kinds", "  research:" not in may and "apart from those: research" in may)
            orc, out = office("gm", "--name", "gm-u", "--words", "a new G.M. (the user, in the selftest)", "--relieve")
            g2 = badge_of(out)
            office("clock-in", "--badge", g2)
            rc, msg = run("act", "--by", g1, "--kind", "reorder", "--what", "x", "--why", "y")
            expect("a relieved G.M.'s badge is refused", orc == 0 and " ID:GM-2 " in g2 and rc == 3 and "revoked" in msg)
            rc, msg = run("stand-down", "--by", g2)
            expect("stand-down checks the badge, says to clock out, and writes nothing", rc == 0 and Desk(root).gm().get("on"))
            p = pulse(Desk(root), with_goal=False)
            expect("the pulse reads the size and names the area over its most", any("src is 30 lines" in x for x in p["todo"]))
            expect("the pulse counts the question waiting on the user", any("wait on the user" in x for x in p["todo"]))
    print("0 problems" if not bad else f"{len(bad)} problem(s)")
    return 1 if bad else 0


def main(argv=None, root: Path = ROOT) -> int:
    if off.fp.handle_version("gm.py", sys.argv[1:] if argv is None else argv):
        return 0
    ap = argparse.ArgumentParser(prog="gm.py", description="The general manager's desk.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("stand-down"); s.add_argument("--by", required=True)
    s = sub.add_parser("pulse"); s.add_argument("--json", action="store_true"); s.add_argument("--no-goal", action="store_true")
    s = sub.add_parser("size"); s.add_argument("--root", help="another checkout, e.g. a worktree about to merge")
    s.add_argument("--with", dest="with_", action="append", metavar="BRANCH",
                   help="measure the tree as it would be with BRANCH merged; give it once for each branch")
    sub.add_parser("never"); sub.add_parser("selftest")
    s = sub.add_parser("inbox"); s.add_argument("what", choices=["ask", "list", "show", "rule", "escalate", "close"]); s.add_argument("id", nargs="?")
    s.add_argument("--from", dest="frm"); s.add_argument("--question"); s.add_argument("--options"); s.add_argument("--recommend")
    s.add_argument("--blocks"); s.add_argument("--open", action="store_true"); s.add_argument("--by"); s.add_argument("--ruling")
    s.add_argument("--source"); s.add_argument("--settled", action="store_true"); s.add_argument("--why"); s.add_argument("--decision")
    s = sub.add_parser("act"); s.add_argument("--by", required=True); s.add_argument("--kind", required=True); s.add_argument("--what", required=True)
    s.add_argument("--why", required=True); s.add_argument("--serves"); s.add_argument("--words")
    s.add_argument("--badge", help="--kind workflow: the badge of the run it is about (WFL-01)")
    s = sub.add_parser("actions"); s.add_argument("--last", type=int, default=10)
    a = ap.parse_args(argv)
    if a.cmd == "selftest":
        return selftest()
    d = Desk(root)
    if a.cmd == "inbox":
        if a.what == "ask" and not (a.frm and a.question):
            raise SystemExit("refused: inbox ask needs --from and --question")
        if a.what in ("show", "rule", "escalate", "close") and not a.id:
            raise SystemExit(f"refused: inbox {a.what} needs the question's id")
        if a.what in ("rule", "escalate", "close") and not a.by:
            raise SystemExit(f"refused: inbox {a.what} needs --by")
        if a.what == "rule" and not a.ruling:
            raise SystemExit("refused: inbox rule needs --ruling")
    fn = {"stand-down": cmd_stand_down, "pulse": cmd_pulse, "size": cmd_size, "inbox": cmd_inbox,
          "act": cmd_act, "actions": cmd_actions, "never": cmd_never}[a.cmd]
    return fn(a, d) or 0


if __name__ == "__main__":
    sys.exit(off.fp.guarded("gm.py", main))
