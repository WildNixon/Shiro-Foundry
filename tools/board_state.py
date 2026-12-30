#!/usr/bin/env python3
"""A part of board.py: the state file and what every other part stands on.

The project's paths and names from the profile, the words the map knows, each edit command's options (EDIT_FORMS); what
holds the main checkout still (a counted run in the queue, a freeze); and state.json itself: its one schema (STATE_SCHEMA),
how it is read with its damage (read_state, normalize) and its one writer (write_state). board.py is the command.
"""
import contextlib
import datetime as dt
import functools
import html
import json
import math
import os
import re
import subprocess
import sys
from collections import Counter, namedtuple
from pathlib import Path

import foundry_profile as fp

P = fp.load(__file__)

import office  # noqa: E402  the crew office (badges, the time clock), next to this script

TOP_ROLES = tuple(getattr(office, "TOP", ("MANAGER",)))  # the founder and the manager: outside the headcount
ROOT = P.root
# FOUNDRY_PATHS_STATE and FOUNDRY_PATHS_MAP move the two written files (the guard test's scratch copies)
STATE = P.local("state")
OUT = P.local("map")
SERIES = P.gym("series")
PREREG = P.gym("prereg")
CONTRACTS = P.gym("contracts")
CHARTS = P.gym("charts")
GRADES = P.gym("grades")
ROADMAP = P.local("roadmap")
GYM = P.local("gym")
# the same places as the project writes them, for messages, git pathspecs and the page's text
STATE_REL, MAP_REL, ROADMAP_REL, GYM_REL = P.rel("state"), P.rel("map"), P.rel("roadmap"), P.rel("gym").rstrip("/")


def tool_line(name):
    """A tool's command line as the map and the check print it: relative to the checkout (`python <paths.tools>/
    board.py`, with the profile's commands.python only when it is set), so the map reads the same in every clone.
    board.absolute_commands = true prints the host's absolute paths, as a brief does."""
    if P.get("board.absolute_commands", False):
        return P.tool(name)
    py = str(P.get("commands.python") or "").replace("\\", "/") or "python"
    path = f"{P.rel('tools').rstrip('/')}/{name}"
    return " ".join(f'"{x}"' if " " in x else x for x in (py, path))


BOARD, OFFICE, RQ = tool_line("board.py"), tool_line("office.py"), tool_line("rq.py")  # command lines, as printed
OFFICE_ABS = P.tool("office.py")  # for a refusal read in another checkout: the main checkout's own office.py
PROJECT = P.project
GOAL = str(P.get("roadmap.goal") or "the goal")          # the road to <goal>
TIERS = tuple(P.get("roadmap.tiers") or ("P0", "P1", "P2"))
TOP = TIERS[0]                                            # the tier the goal is made of
RES = P.get("resource.name") or "the shared resource"    # the one thing the crew queues for
USAGE_STOP = P.get("limits.usage_stop", 80)
PHASES_TITLE = P.get("board.phases_title", "Phases")     # the heading over state.phases, when a project has them
# how many log entries, notes and closed failures the map itself shows; older ones are drawn on the page beside it
PAGE_ENTRIES = P.get("board.page_entries", 50)
if not isinstance(PAGE_ENTRIES, int) or isinstance(PAGE_ENTRIES, bool) or PAGE_ENTRIES < 1:
    PAGE_ENTRIES = 50

STALE_AFTER_H = 36  # a state older than this at shift start gets a warning
# The map's own files: edited after the block's last commit, so they never count as "dirty",
# and a commit that touches only them may sit on top of the hash Now names.
OLDER_SUFFIX = "-older.html"  # progress-map.html -> progress-map-older.html, the page of what the map leaves out
MAP_FILES = {STATE_REL, MAP_REL, re.sub(r"\.[^./]*$", "", MAP_REL) + OLDER_SUFFIX}
# the road graph's two files are committed with the map (flow.py graph says so). One that is not committed still
# reads as dirty, and a plan file beside them is a real change
ROAD_GRAPH = {P.rel("flow").replace("\\", "/").rstrip("/") + "/" + n for n in ("road.graph.json", "road.edits.jsonl")}
# paths whose commits do not move Now's tree: reports and notes, and a counted run's records
RECORD_PREFIXES = tuple(str(p).replace("\\", "/").rstrip("/") + "/"
                        for p in [P.rel("reviews"), P.rel("research"), P.rel("handoff"),
                                  *(P.get("measure.records") or [])])
# a grader's or builder's notes beside a contract (<gym>/contracts/G7-grader-notes.md) are records too;
# the contract itself and its amendments are not
RECORD_NOTES = re.compile(rf"^{re.escape(GYM_REL)}/contracts/[^/]+-notes\.md$")


def is_record(path):
    """True for a file whose commit does not move Now's tree: the map's own files, the road graph's two,
    reports, notes, run records."""
    return path in MAP_FILES or path in ROAD_GRAPH or path.startswith(RECORD_PREFIXES) or bool(RECORD_NOTES.match(path))

# status word -> (css class, glyph, label); status colours never carry meaning alone
STATUS = {
    "done": ("s-done", "✓", "done"),
    "in-progress": ("s-now", "▶", "in progress"),
    "next": ("s-next", "▷", "next"),
    "queued": ("s-next", "▷", "queued"),
    "planned": ("s-plan", "○", "planned"),
    "blocked": ("s-bad", "✕", "blocked"),
    "paused": ("s-plan", "‖", "paused"),
    "pending": ("s-plan", "○", "pending"),
    "partial": ("s-warn", "◐", "partial"),
    "skipped": ("s-plan", "–", "skipped"),
    "open": ("s-warn", "!", "open"),        # failures: open, planned, fixed, dropped; decisions: open
    "fixed": ("s-done", "✓", "fixed"),
    "dropped": ("s-plan", "–", "dropped"),
    "answered": ("s-done", "✓", "answered"),    # decisions: open, answered, withdrawn
    "withdrawn": ("s-plan", "–", "withdrawn"),
    "review": ("s-next", "◎", "review"),    # research_review kinds
    "research": ("s-now", "◇", "research"),
}
VERDICT = {
    "PASS": ("s-done", "✓"),
    "MARGINAL": ("s-warn", "~"),
    "MEASURING": ("s-warn", "…"),
    "SATURATED": ("s-warn", "↑"),
    "STARVED": ("s-warn", "○"),
    "FAIL": ("s-bad", "✕"),
    "VOID": ("s-bad", "∅"),
}
# a badge's status word (office.py) -> (css class, glyph, label)
CREW = {
    "UP": ("s-done", "✓", "up"),
    "STALE": ("s-warn", "◐", "stale"),
    "OVERDUE": ("s-bad", "✕", "overdue"),
    "HIRED": ("s-next", "▷", "hired, not in"),
    "OUT": ("s-plan", "–", "out"),
    "REVOKED": ("s-plan", "–", "revoked"),
}
NOT_PASSING = ("FAIL", "VOID", "MARGINAL", "STARVED")  # a lane's latest run in one of these needs a failure entry
BLOCK_STATUSES = ("done", "partial", "skipped", "in-progress", "pending", "blocked", "paused")  # what `block` may set
# the edit commands' options: each command takes only its own, anything else is refused (and nothing written)
EDIT_OPTS = {"note": ("by",), "usage": ("stop", "reset", "badge", "when"), "block": ("note",),
             "fail": ("what", "lane", "run-id", "verdict", "plan", "owner", "status", "from", "note", "commit"),
             "rr": ("kind", "by", "topic", "report", "commit", "finding", "action", "slot", "date"),
             "decide": ("by", "question", "options", "recommend", "needed-before", "brief", "words", "note", "id",
                        "from-inbox", "exception", "asked-by", "said-in")}
EDIT_FLAGS = {"milestone": ("force", "prune"), "decide": ("refresh",), "shift": ("workflow-ok", "off"),
              "rota": ("from-profile",)}  # options that take no value
FILE_OPTS = ("file", "crew-file")  # options whose value is a JSON file (or the JSON itself, as a held edit keeps it)
MILESTONE_STATUSES = ("done", "partial", "in-progress", "planned")
# each form of the newer edit commands: (command, verb or None) -> the options it takes, and its usage line
EDIT_FORMS = {
    ("log", "add"): (("by", "title", "slot", "done", "not-done", "verdicts", "commits", "next", "crew-file", "crew"),
                     'log add --by <badge id> --title "text" [--slot <slot id>] [--done "a | b"] [--not-done "a | b"] '
                     '[--verdicts "G1 PASS | G2 FAIL"] [--commits a,b] [--next "text"] [--crew-file crew.json | --crew "a | b"]'),
    ("now", None): (("headline", "position", "tree"), 'now [--headline "text"] [--position "text"] [--tree <sha>|auto]'),
    ("rota", "set"): (("date", "slot", "shift", "manager", "ends", "note"),
                      'rota set --date YYYY-MM-DD --slot <slot id> [--shift <shift id>] [--manager MGR-n] [--ends HH:MM] '
                      '[--note "text"]'),
    ("rota", "slots"): (("rr-min", "from-profile"), "rota slots [--from-profile] [--rr-min <minutes>]"),
    ("checkpoint", "add"): (("lane", "milestone", "builder", "grader", "note", "block"),
                            'checkpoint add --lane L --milestone M [--builder <badge id>] [--grader <badge id>] '
                            '[--note "text"] [--block <n>]'),
    ("checkpoint", "set"): (("builder", "grader", "note"),
                            'checkpoint set L [--builder <badge id>] [--grader <badge id>] [--note "text"]'),
    ("blocker", "add"): (("what", "owner", "needs", "shift"),
                         'blocker add --what "text" --owner "text" [--needs D7] [--shift <shift id>]'),
    ("blocker", "rm"): (("note", "by"), 'blocker rm <n>|<start of its text> --note "text" [--by <badge id>]'),
    ("checklist", "add"): ((), 'checklist add [--] "text"'),
    ("checklist", "done"): ((), "checklist done <n>"),
    ("checklist", "rm"): ((), "checklist rm <n>"),
    ("checklist", "reset"): ((), "checklist reset"),
    ("shift", "set"): (("crew-max", "heavy-ok", "milestone", "when", "by", "words", "workflow-ok", "off"),
                       'shift set [--crew-max <n>] [--heavy-ok yes|no] [--workflow-ok [--off]] [--milestone M] [--when "text"] '
                       '--by <badge id> --words "the user\'s own words" (--words is required with --crew-max, --heavy-ok '
                       'and --workflow-ok)'),
    ("shift", "blocks"): (("file",), "shift blocks --file blocks.json"),
    ("queue", "add"): (("file", "at"), "queue add --file shift.json [--at <n>]"),
    ("queue", "rm"): (("note", "by"), 'queue rm <shift id> --note "text" [--by <badge id>]'),
    ("queue", "move"): ((), "queue move <shift id> <n>"),
    ("rounds", "open"): (("id", "lane", "cap", "by", "until-dry"),
                         "rounds open --id R1 --lane <lane or check> --cap <n> --by <badge id> [--until-dry <n>]"),
    ("rounds", "add"): (("value", "commit", "by"),
                        "rounds add R1 --value <n> --commit <sha> [--by <badge id>] (a number that should fall: failures "
                        "left, findings open; 0 is done. With --until-dry: how many new things this round found)"),
    ("rounds", "cap"): (("cap", "words", "by"),
                        'rounds cap R1 --cap <n> --words "the user\'s own words" [--by <badge id>]'),
    ("rounds", "close"): (("note", "by"), 'rounds close R1 --note "why" [--by <badge id>]'),
    ("milestone", "set"): (("status", "note", "words", "title", "lane", "force"),
                           "milestone set M --status " + "|".join(MILESTONE_STATUSES) + ' [--note "text"] '
                           '[--force --words "the user\'s own words"] [--title "text" --lane L for a new milestone]'),
    ("milestone", "sync"): (("prune",), "milestone sync [--prune]"),
}
for _cmd, _ in EDIT_FORMS:  # a newer command takes the options of all its forms
    EDIT_OPTS[_cmd] = tuple(k for (c, _), (names, _) in EDIT_FORMS.items() if c == _cmd
                            for k in names if k not in EDIT_FLAGS.get(c, ()))
EDITS = tuple(EDIT_OPTS)  # the state edits a command line makes, held during a counted run like note


def refuse(why, rc=2):
    """Print why a command does nothing, and give the exit code to return."""
    print(why)
    return rc


def usage_of(cmd):
    """The usage text of one of the newer edit commands: every form it has, one per line."""
    return "usage: " + "\n       ".join("board.py " + line for (c, _), (_, line) in EDIT_FORMS.items() if c == cmd) + (
        "\n       board.py queue list" if cmd == "queue" else
        "\n       board.py rounds status R1\n       board.py rounds list [--open]" if cmd == "rounds" else "")
FAIL_STATUSES = ("open", "planned", "fixed", "dropped")
DECISION_STATUSES = ("open", "answered", "withdrawn")
# The roadmap's tables (their shape comes from the profile's roadmap section): a requirement row is
# "| ID | P0 | Status | ..." (or "P0→P1*" where it proposes a change), a release stage row is
# "| **R0 Boots** | theme | exit IDs | ...", the IDs as "HW-01–06, FS-02, GFX-01 (basic)"
REQ_ID = P.get("roadmap.requirement_id") or r"[A-Z0-9]+-\d+"
STAGE_ID = P.get("roadmap.stage_id") or r"R\d"
_TIER = "|".join(re.escape(t) for t in TIERS)
REQ_STATUSES = ("PASS", "Part", "Planned", "Decided", "Open")
REQ_MET = ("PASS", "Decided")  # met: a lane passed it, or, for a decision, its record exists
REQ_ROW = re.compile(rf"^\| ((?:{REQ_ID})) \| ((?:{_TIER}))(?:→((?:{_TIER}))\*)? \| ({'|'.join(REQ_STATUSES)}) \|", re.M)
STAGE_ROW = re.compile(rf"^\| \*\*((?:{STAGE_ID})) ([^*]+)\*\* \| ([^|]*) \| ([^|]*) \|", re.M)
# a PASS row with its Where and note cells, for the stale-PASS check; a lane is named by measure.lane_pattern
PASS_ROW = re.compile(rf"^\| ((?:{REQ_ID})) \| ((?:{_TIER}))(?:→((?:{_TIER}))\*)? \| PASS \| ([^|\n]*) \|([^\n]*)$", re.M)
LANE_NAME = re.compile(P.get("measure.lane_pattern") or r"\bG\d+\b")


def lane_names(text):
    """Every lane name in a text, in order (whatever groups the profile's pattern has)."""
    return [m.group(0) for m in LANE_NAME.finditer(text)]


def esc(s):
    return html.escape(str(s if s is not None else ""), quote=True)


def chip(status):
    cls, glyph, label = STATUS.get(status, ("s-plan", "?", status))
    return f'<span class="chip {cls}"><span aria-hidden="true">{glyph}</span> {esc(label)}</span>'


def verdict_chip(verdict):
    if not verdict:
        return '<span class="chip s-plan"><span aria-hidden="true">○</span> no run</span>'
    cls, glyph = VERDICT.get(verdict, ("s-warn", "?"))
    return f'<span class="chip {cls}"><span aria-hidden="true">{glyph}</span> {esc(verdict)}</span>'


def lane_key(name):
    m = re.match(r"([A-Z]+)(\d*)([a-z]*)", name)
    return (m.group(1), int(m.group(2) or 0), m.group(3)) if m else (name, 0, "")


def git(*args):
    """git's answer, "" when there is none. --no-optional-locks: a plain `git status` refreshes .git/index under its
    lock, and a reader (check --no-build) must neither write there nor fail another session's commit."""
    try:
        return subprocess.run(["git", "--no-optional-locks", "-C", str(ROOT), *args], capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=20).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def git_facts():
    head = git("rev-parse", "--short", "HEAD") or "?"
    branch = git("rev-parse", "--abbrev-ref", "HEAD") or "?"
    # git() strips the output, so the first line may have lost its leading status column: split, don't slice
    lines = [l for l in git("status", "--porcelain", "--untracked-files=normal").splitlines() if l.strip()]
    untracked = [l for l in lines if l.startswith("?? ")]  # a folder with nothing tracked in it is one line
    dirty = [l for l in lines if not l.startswith("?? ") and l.split(maxsplit=1)[-1].strip('"') not in MAP_FILES]
    last = git("log", "-1", "--date=format:%Y-%m-%d %H:%M", "--format=%ad\t%s")
    last_date, _, last_subject = last.partition("\t")
    return {"head": head, "branch": branch, "dirty": dirty, "untracked": untracked, "last_date": last_date, "last_subject": last_subject}


def local_dt(ts):
    return dt.datetime.fromtimestamp(ts, dt.timezone.utc).astimezone()  # by way of UTC, as office.local()


def parse_updated(s):
    d = dt.datetime.fromisoformat(s)
    return d if d.tzinfo else d.astimezone()


def parse_or_none(s):
    """parse_updated, or None for a missing or hand-mangled time. So is one outside 1971 to 9998: it parses, but a day
    before or after it is no date, and Windows has no clock for it."""
    try:
        d = parse_updated(s) if isinstance(s, str) else None
        return d if d is not None and 1970 < d.year < 9999 else None
    except (ValueError, OverflowError, OSError):
        return None


def number(v):
    """A finite int or float from state.json, or None (a string, bool, null, inf, nan or int too large for a float)."""
    try:
        return v if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) else None
    except OverflowError:
        return None


def usage_points(usage):
    """The usage points that parse, as (epoch seconds, weekly percent, the point), and the indexes of those that do not:
    only the `usage` command writes points, but a hand edit must not break the build."""
    good, bad = [], []
    for i, p in enumerate((usage or {}).get("points") or []):
        when = parse_or_none(p.get("at")) if isinstance(p, dict) else None
        v = number(p.get("weekly")) if isinstance(p, dict) else None
        if when is None or v is None:
            bad.append(i)
        else:
            good.append((when.timestamp(), float(v), p))
    return good, bad


def usage_runs(usage):
    """What each run marked in the usage points cost, oldest first: [{"badge", "before", "after", "points", "text"}] for
    every badge with a reading `before` and a later one `after` this week (the last `before` ahead of the last `after`).
    `points` is the percent points the whole plan's week moved by, whatever else ran meanwhile: an upper bound."""
    good = [(v, p) for _, v, p in usage_points(usage)[0] if isinstance(p.get("badge"), str)]
    out = []
    for bid in dict.fromkeys(p["badge"] for _, p in good):
        mine = [(v, p.get("when")) for v, p in good if p["badge"] == bid]
        last = max((i for i, (_, w) in enumerate(mine) if w == "after"), default=-1)
        start = [v for v, w in mine[:max(last, 0)] if w == "before"]
        if not start:
            continue
        a, b = start[-1], mine[last][0]
        out.append({"badge": bid, "before": a, "after": b, "points": round(b - a, 2) if b >= a else None,
                    "text": f"{a:g}% before, {b:g}% after: " + (
                        f"{round(b - a, 2):g} point(s) of the week, other work in that time included" if b >= a else
                        "the reading fell (the week was reset, or one was read wrong), so no difference")})
    return out


def badge_ids():
    """Every badge id on the crew office's roster; None when the roster cannot be read."""
    try:
        return set(office.read_roster(office.office_dir())["badges"])
    except Exception:
        return None


def runs_as_workflow(text):
    """True when a badge text opens with a workflow's id: many agents of one model are no grader, however they agree."""
    return bool(re.match(r"WFL-\d", str(text or "").strip(), re.I))


WORKFLOW_GRADER = "refused: {} is a workflow, and a workflow never grades; the grader is a session of its own"


def counted_checkout():
    """True in the checkout a counted sweep counts and the held edits belong to: the main checkout. FOUNDRY_SWEEP_GUARD
    is the guard test's switch: 1 says yes, 0 says no, whatever the checkout. Never export it in a shell or set it
    in a session: 0 in the main checkout turns the guard off during a sweep, and 1 in a worktree takes main's held
    edits into that worktree's state.json. Only the guard test sets it, for its own child runs."""
    env = os.environ.get("FOUNDRY_SWEEP_GUARD")
    if env in ("0", "1"):
        return env == "1"
    return P.main.resolve() == ROOT.resolve()


def running_warning(root=None):
    """office.check_running's line while the project's check runs in the main checkout, for a writing command
    run there (its output is committed next); None in a worktree or with no check running."""
    return office.check_running(root or P.main) if counted_checkout() else None


def worktree_write_refusal(cmd, root, main, targets):
    """A linked worktree's board.py writes its own copies of the state and the map (ROOT is the script's checkout),
    and a later commit on that branch would carry an older map into main. So a writing command there (build, check,
    open, init, promote and every edit command) is refused when it would write inside that worktree:
    only the crew office's checkout, the main one, writes the map. A target moved outside the worktree
    (FOUNDRY_PATHS_STATE, FOUNDRY_PATHS_MAP: a scratch copy) is not refused. The reason text, or None to go on."""
    root, main = Path(root).resolve(), Path(main).resolve()
    if root == main:
        return None
    inside = []
    for t in targets:
        with contextlib.suppress(ValueError):
            inside.append(Path(t).resolve().relative_to(root).as_posix())
    if not inside:
        return None
    return (f"this is a linked worktree ({root.as_posix()}), not the main checkout ({main.as_posix()}): "
            f"board.py {cmd} would write {' and '.join(inside)} here, and a later commit could carry them. "
            "Only the main checkout's board.py writes the map. An employee reports with office.py progress or office.py fail "
            f"(the main checkout's: {OFFICE_ABS}, which writes only the crew office); here, board.py check --no-build "
            "reads and writes nothing")


def write_targets(cmd, state, out):
    """The files a writing command writes, for worktree_write_refusal: build, check and open render only the map
    (OUT; their apply_pending replays held edits into STATE only in the main checkout, never in a worktree), so a
    worktree run with FOUNDRY_PATHS_MAP on a scratch file is not refused. init, promote and the edit forms write
    state.json too. Only when not counted_checkout(): a worktree run with FOUNDRY_SWEEP_GUARD=1 (whose apply_pending
    would move the office's held edits into the worktree's state.json) still counts state.json and stays refused."""
    return (out,) if cmd in ("build", "check", "open") and not counted_checkout() else (state, out)


def has_resource():
    """True when the profile names a shared resource the crew queues for (resource.name)."""
    return P.has_resource()


def queue_facts():
    """The resource queue as the office reads it (office.vm_facts: holds and waiters), or None when the project has
    no shared resource or the office has no folder yet."""
    if not has_resource():
        return None
    d = office.office_dir()
    return office.vm_facts(d, office.now_ts()) if d.exists() else None


def sweep_hold():
    """The counted sweeps holding or waiting for the shared resource (office.sweeps_of's records), in the main
    checkout; [] anywhere else, and [] in a project with no shared resource (no queue, so nothing to wait out)."""
    try:
        if not counted_checkout():
            return []
        q = queue_facts()
        return office.sweeps_of(q, office.now_ts()) if q else []
    except Exception as e:
        # the guard never stops the map from being read, but a guard that could not look must say so
        print(f"board.py: the counted-sweep guard could not read the resource queue ({type(e).__name__}: {e}); "
              "writing as if no sweep is queued", file=sys.stderr)
        return []


def dev_hold():
    """The whole-resource jobs under a plain id that are dev runs by their text (office.dev_uncounted): named in one
    line, not flagged as maybe counted."""
    try:
        q = queue_facts()
        return office.dev_uncounted(q) if q else []
    except Exception:
        return []


def unmarked_hold():
    """Prio-0 or whole-resource jobs under a plain id (office.unmarked_counted), maybe a counted run the guard cannot
    see. Read in any checkout; [] when the office cannot be read."""
    try:
        q = queue_facts()
        return office.unmarked_counted(q) if q else []
    except Exception:
        return []


FREEZE_OFF = {"on": False, "by": None, "why": "", "lane": None, "at": None, "max_s": None, "stale": False}


def freeze_facts(now=None):
    """The freeze on the main checkout (office.py freeze on|off), as office.freeze_facts reads it: the one reader of
    the marker. A freeze needs no shared resource: it is how a project without a queue marks a counted run."""
    try:
        fz = office.freeze_facts(office.office_dir(), office.now_ts() if now is None else now)
        if not isinstance(fz["on"], bool):
            raise TypeError("`on` is neither true nor false")
        return {**FREEZE_OFF, **fz}
    except Exception as e:  # no answer is not "off": a tool that cannot tell holds still
        return {**FREEZE_OFF, "on": True, "by": "unknown", "why": f"the freeze cannot be read ({type(e).__name__}: "
                f"{str(e)[:80]}): the manager sets it again or lifts it"}


def freeze_text(fz):
    """'MGR-2 froze the main checkout at 14:05 for G1: a counted run by hand', with DEAD? on a stale one. Every
    time in it is formatted under a guard: a marker with a number no clock can show still gets its line."""
    since = limit = ""
    try:
        if number(fz.get("at")) is not None:
            since = f" at {local_dt(fz['at']):%H:%M}"
    except (OSError, OverflowError, ValueError, TypeError):
        since = ""
    try:
        if fz.get("max_s") and number(fz.get("max_s")) is not None:
            limit = f" of {int(fz['max_s']) // 60} min"
    except (OverflowError, ValueError, TypeError):
        limit = ""
    return (f"{fz.get('by') or 'unknown'} froze the main checkout{since}"
            + (f" for {fz['lane']}" if fz.get("lane") else "") + (f": {fz['why']}" if fz.get("why") else "")
            + (f" (DEAD? it is past its limit{limit})" if fz.get("stale") else ""))


def freeze_hold():
    """The freeze as one record in sweep_hold's shape ({"id", "text", "dead", "freeze"}), in the main checkout; []
    anywhere else, and [] when no freeze is on. A freeze that is on holds edits exactly like a counted run in the
    queue; a marker that could not be read at all holds them too, by "unknown"."""
    try:
        if not counted_checkout():
            return []
    except Exception:
        pass  # cannot tell which checkout this is: read the freeze all the same
    fz = freeze_facts()
    return [{"id": "freeze", "text": freeze_text(fz), "dead": bool(fz["stale"]), "freeze": True}] if fz["on"] else []


def counted_holds():
    """Everything that freezes the main checkout now: counted runs in the resource queue, then the freeze marker."""
    return sweep_hold() + freeze_hold()


def hold_why(holds):
    """The sentence an edit, a build or a refusal prints while the main checkout is frozen, and whether every hold
    looks dead."""
    dead = all(r["dead"] for r in holds)
    runs = [r for r in holds if not r.get("freeze")]
    frz = [r for r in holds if r.get("freeze")]
    what = " and ".join(x for x in (
        f"a counted sweep is in the resource queue ({', '.join(r['text'] for r in runs)})" if runs else "",
        f"the main checkout is frozen ({frz[0]['text']})" if frz else "") if x)
    why = f"{what}: nothing in this checkout may change until it ends"
    if dead and runs:
        why += (f"; it looks DEAD (did the host restart?): check {RQ} status, and if no sweep is running, the manager "
                f"frees its seats with {RQ} force-release")
    if dead and frz:
        why += f"; the freeze looks DEAD: if no counted run is going, the manager ends it with {OFFICE} freeze off --by \"<their line>\""
    return why, dead


def pending_file():
    return office.office_dir() / "pending-state.jsonl"


def out_name():
    """The map's path as printed: relative to the checkout, or whole when FOUNDRY_PATHS_MAP moved it elsewhere."""
    try:
        return OUT.relative_to(ROOT).as_posix()
    except ValueError:
        return OUT.as_posix()


class BadInput(ValueError):
    """An input file (the state, the roadmap) or an edit that cannot be taken, as one sentence naming it."""


SHAPE_HINT = {"notes": "`board.py note --by` builds a note", "log": "`board.py log add` builds a log entry",
              "decisions": "`board.py decide ask` builds a decision"}
# The state's one schema, for reading and for writing (read_shape). A field is "text" (a null is an absent one), "id?"
# (a text or null, as the tools write it), "iso" (a time), "whole", "number", "flag", "texts" (a list of texts), "from"
# (a text or a list of them), "ticks" (checklist lines), "slots", "days", {field: kind} for an object, {"*": kind} for
# an object with any keys, or Items for a list of objects. A key that is not named here is kept and never judged.
Items = namedtuple("Items", "need main fields")  # the keys an item must have, the one a stray value is shown under
_BLOCK = {"time": "text", "title": "text", "done_when": "text", "status": "text", "note": "text", "checkpoint": "id?"}
_BLOCKER = {"what": "text", "owner": "text", "needs": "text", "fallback": "text", "shift": "id?", "at": "text"}
_SHIFT = {"id": "text", "title": "text", "when": "text", "milestone": "text", "plan_file": "text", "crew_max": "whole",
          "heavy_ok": "flag", "workflow_ok": "flag", "before_start": "texts", "blocks": Items((), "title", _BLOCK)}
_GOAL = Items(("id", "title", "status"), "title",
              {"id": "text", "title": "text", "status": "text", "lane": "text", "note": "text", "milestone": "text"})
STATE_SCHEMA = {
    "updated": "iso",
    "now": {"headline": "text", "position": "text", "tree": "text", "plan_file": "text"},
    "shift": _SHIFT,
    "queue": Items((), "title", {**_SHIFT, "blockers": Items(("what",), "what", _BLOCKER)}),
    "blockers": Items(("what",), "what", _BLOCKER),
    "checklist": "ticks",
    "log": Items(("date", "title"), "title", {
        **dict.fromkeys(("date", "time", "slot", "title", "by", "next"), "text"),
        **dict.fromkeys(("done", "not_done", "verdicts", "commits", "crew"), "texts")}),
    "milestones": _GOAL, "phases": _GOAL,
    "side_tracks": Items(("id", "title", "status"), "title",
                         {"id": "text", "title": "text", "status": "text", "note": "text", "lanes": "texts"}),
    "lanes": {"*": "text"},
    "rota": {"slots": "slots", "days": "days", "rr_since": "iso"},
    "checkpoints": Items(("lane",), "note", {
        **dict.fromkeys(("lane", "milestone", "builder", "grader", "set_at", "note"), "text"), "shift": "id?"}),
    "failures": Items(("id", "what"), "what", {
        **dict.fromkeys(("id", "at", "what", "plan", "owner", "status", "note", "closed", "commit"), "text"),
        **dict.fromkeys(("lane", "run_id", "verdict", "shift"), "id?"), "from": "from"}),
    "rounds": Items(("id", "lane", "cap"), "lane", {
        **dict.fromkeys(("id", "lane", "by", "opened", "after", "failure"), "text"), "cap": "whole", "until_dry": "whole",
        "series": Items(("value",), "commit", {"value": "number", "commit": "text", "at": "text", "by": "text"}),
        "caps": Items((), "words", {**dict.fromkeys(("at", "by", "words", "failure"), "text"),
                                    **dict.fromkeys(("was", "cap", "from_round"), "whole")}),
        "closed": {"at": "text", "by": "text", "note": "text"}}),
    "notes": Items(("at", "by", "text"), "text", {"at": "text", "by": "text", "text": "text"}),
    "research_review": Items((), "topic", {
        **dict.fromkeys(("id", "date", "slot", "kind", "by", "topic", "report", "commit"), "text"),
        "findings": "texts", "actions": "texts"}),
    "usage": {"stop": "number", "reset": "iso", "points": "points"},
    "decisions": Items(("id", "question", "status"), "question", {
        **dict.fromkeys(("id", "asked", "by", "question", "recommend", "needed_before", "status", "answer", "answered",
                         "brief", "note", "withdrawn", "taken_back", "settled", "from", "inbox", "exception", "asked_by", "relayed_from"), "text"),
        "options": "texts"}),
    "rules": "texts", "tooling_known": "texts",
}
_FILL = {"id": "?", "lane": "?"}  # what a missing key reads as on the map; the status words are per list, the rest ""
_FILL_STATUS = {"decisions": "open", "milestones": "planned", "phases": "planned", "side_tracks": "planned"}
_OUT = object()  # read_shape's word for a value the map cannot use at all: the key reads as absent
DAMAGE = "_damage"  # where a state read for the map keeps what was wrong with the file; never written


def said_value(v):
    """A value from the state as a warning names it: "a number (5)", "text ('zz')", "null", "a list", "an object"."""
    if v is None:
        return "null"
    if isinstance(v, bool):
        return str(v).lower()
    if isinstance(v, (int, float)):
        try:
            return f"a number ({str(v)[:20]})"
        except ValueError:  # an int past the digits python prints
            return "a number"
    return f"text ({v[:40]!r})" if isinstance(v, str) else "a list" if isinstance(v, list) else "an object"


HALF = re.compile("[\ud800-\udfff]")  # half a surrogate pair: JSON can name one (\ud800), no UTF-8 file can hold it


def plain(v):
    """Any value as the text the map shows for it."""
    try:
        return HALF.sub("\ufffd", v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)[:200])
    except (ValueError, RecursionError):
        return "?"


def read_shape(v, kind, path, found):
    """The value the map reads for `v`, a field of this kind (STATE_SCHEMA), or _OUT when it can use none of it. `v`
    itself is never changed. What is wrong goes to `found` as (path, sentence). A list keeps every item in its place,
    whatever it is: the check prints items by number, and an edit names them by that number."""
    def bad(want):
        found.append((path, f"is {said_value(v)}, not {want}"))
        return _OUT

    def whole(at, text):
        if HALF.search(text):
            found.append((at, f"is {said_value(text)}, which holds half a character (a lone surrogate)"))
        return plain(text)
    if isinstance(kind, Items):
        if not isinstance(v, list):
            return bad("a list")
        top = path.rsplit(".", 1)[-1]
        out = []
        for i, x in enumerate(v):
            at = f"{path}[{i}]"
            miss = [k for k in kind.need if not isinstance(x, dict) or x.get(k) is None]
            if miss or not isinstance(x, dict):
                need = f" with {', '.join(kind.need)} (missing {', '.join(miss)})" if miss else ""
                found.append((at, f"must be an object{need}: {plain(x)[:80]!r}"
                              + (f"; {SHAPE_HINT[top]}" if top in SHAPE_HINT else "")))
            y = read_shape(x, kind.fields, at, found) if isinstance(x, dict) else {kind.main: plain(x)}
            for k in kind.need:
                y.setdefault(k, _FILL_STATUS.get(top, "") if k == "status" else _FILL.get(k, ""))
            out.append(y)
        return out
    if isinstance(kind, dict):
        if not isinstance(v, dict):
            return bad("an object")
        out = dict(v)
        for k in (list(v) if "*" in kind else [k for k in kind if k in v]):
            out[k] = read_shape(v[k], kind.get(k) or kind["*"], f"{path}.{k}" if path else k, found)
            if out[k] is _OUT:
                del out[k]
        return out
    if kind in ("text", "id?"):
        if v is None:
            return None if kind == "id?" else _OUT
        if not isinstance(v, str):
            bad("text")
            return _OUT if isinstance(v, (list, dict)) else plain(v)
        return whole(path, v)
    if kind == "iso":
        return _OUT if v is None else v if parse_or_none(v) is not None else bad("a time (YYYY-MM-DDTHH:MM)")
    if kind in ("whole", "number"):
        if v is None:
            return _OUT
        n = number(v)
        if n is not None and (kind == "number" or (n == int(n) and n >= 0)):
            return int(n) if kind == "whole" else n
        bad("a whole number" if kind == "whole" else "a number")
        return int(v) if kind == "whole" and isinstance(v, str) and re.fullmatch(r"[0-9]{1,3}", v) else _OUT
    if kind == "flag":
        return v if isinstance(v, bool) else bad("true or false")
    if kind == "from" and (v is None or isinstance(v, str)):
        return v
    if not isinstance(v, list):
        out = bad("a list")
        return [v] if kind == "texts" and isinstance(v, str) else out
    if kind == "points":
        return v  # usage_points judges each point, and the check has its own line for the bad ones
    if kind in ("texts", "from"):
        out = []
        for i, x in enumerate(v):
            if not isinstance(x, str):
                found.append((f"{path}[{i}]", f"is {said_value(x)}, not text"))
            out.append(whole(f"{path}[{i}]", x) if isinstance(x, str) else plain(x))
        return out
    if kind == "ticks":
        for i, x in enumerate(v):
            if not isinstance(x, str) and not (isinstance(x, dict) and isinstance(x.get("text"), str)):
                found.append((f"{path}[{i}]", f"is {said_value(x)}, not a line of text or an object with text"))
        return [whole(f"{path}[{i}]", x) if isinstance(x, str) else plain(x) if not isinstance(x, dict) else
                {**x, "text": whole(f"{path}[{i}].text", x["text"])} if isinstance(x.get("text"), str) else x
                for i, x in enumerate(v)]
    if kind == "slots":
        out = []
        for i, x in enumerate(v):
            m = re.fullmatch(r"([01]?\d|2[0-3]):([0-5]\d)", str(x.get("start"))) if isinstance(x, dict) else None
            if not m or len(m[1]) < 2 or not isinstance(x.get("id"), str) or not x["id"]:
                found.append((f"{path}[{i}]", f"must be an object with an id and a start HH:MM: {plain(x)[:80]!r}"))
            if m and isinstance(x.get("id"), str) and x["id"]:
                y = read_shape(x, {"rr": "text"}, f"{path}[{i}]", found)
                out.append({**y, "start": f"{int(m[1]):02d}:{m[2]}"})
        return out or _OUT  # none left: the profile's slots stand, as for a state with none
    # "days": a day that is not an object, or has no date, has its own line in the check (ends_typos)
    out = []
    for i, x in enumerate(v):
        if isinstance(x, dict):
            slots = {k: {"shift": "text", "manager": "text", "ends": "text", "note": "text"} for k in x
                     if k != "date" and (isinstance(x[k], dict) or k in SLOT_WORDS)}
            x = read_shape(x, slots, f"{path}[{i}]", found)
            if "date" in x and not isinstance(x["date"], str):
                x["date"] = plain(x["date"])
        out.append(x)
    return out


def state_damage(state, view=False):
    """What in a state does not fit STATE_SCHEMA, as [(path, sentence)]: ("failures[3].what", "is a number (5), not
    text"). `view=True` returns (the state as the map reads it, that list); the state given is not changed."""
    global SLOT_WORDS
    found = []
    rota = state.get("rota") if isinstance(state.get("rota"), dict) else {}
    slots = rota.get("slots") if isinstance(rota.get("slots"), list) else []
    SLOT_WORDS = {str(s.get("id")) for s in [*slots, *default_slots()] if isinstance(s, dict)}
    out = read_shape(state, STATE_SCHEMA, "", found)
    return (out, found) if view else found


SLOT_WORDS = set()  # the ids of the rota's slots, for the day entries read_shape is looking at


def readable_state(raw, name, *keys):
    """(the state for a tool that only reads it, a line for each damaged place), for founder.py and gm.py: read as the map
    reads it, so a damaged decision or failure is still one, under whatever id and text it has; a usage point that
    cannot be read is the one thing left out. `name` is the file as the lines name it. With `keys`, only the damage
    under these parts of the state is named (the parts the caller reads)."""
    if not isinstance(raw, dict):
        return {}, [f"{name} is {said_value(raw)}, not an object: nothing of it was read; fix it by hand"]
    state, found = state_damage(raw, view=True)
    usage = state.get("usage")
    if isinstance(usage, dict) and isinstance(usage.get("points"), list):
        # a point whose time alone cannot be read still says how much is used: it stays, or a stop would go unseen
        bad = [i for i, p in enumerate(usage["points"]) if not isinstance(p, dict) or number(p.get("weekly")) is None]
        found += [(f"usage.points[{i}]", f"cannot be read as a usage point and is left out: {plain(usage['points'][i])[:80]}") for i in bad]
        state["usage"] = {**usage, "points": [p for i, p in enumerate(usage["points"]) if i not in bad]}
    return state, [f"{name}: {p} {why}; fix it by hand" for p, why in found if not keys or re.split(r"[.\[]", p)[0] in keys]


def damage_text(found, most=3):
    """The first few of state_damage's findings as one text."""
    return "; ".join(f"state.{p} {why}" for p, why in found[:most]) + (
        f"; and {len(found) - most} more" if len(found) > most else "")


def damage_at(state, *paths):
    """The findings on these exact paths, or under one that ends in * ("checklist[*")."""
    return [f for f in state_damage(state) if any(f[0].startswith(p[:-1]) if p.endswith("*") else f[0] == p for p in paths)]


def damage_marks(state):
    """state_damage as a count of each kind of finding, whatever place in its list it has: what a write compares."""
    return Counter((re.sub(r"\[\d+\]", "[]", p), why.split(": ")[0]) for p, why in state_damage(state))


def check_shape(state, known=None):
    """Refuses (BadInput) a state with something in it that the map cannot read as it stands: a `notes` item that is
    a bare string, a block whose time is a number. It saves fine and is wrong in every later build. `known` is
    damage_marks of the state before the edit: damage that was already in the file is not the edit's, and it is
    kept as it is, so one bad entry typed by hand does not stop every command."""
    left = Counter(known or ())
    for p, why in state_damage(state):
        mark = (re.sub(r"\[\d+\]", "[]", p), why.split(": ")[0])
        if left[mark] > 0:
            left[mark] -= 1
        else:
            raise BadInput(f"state.{p} {why}")


def damage_refused(fn):
    """For the commands that change the state (they work on the file as it is, damage and all): one that trips over
    a damaged part is refused with exit 2, naming the part, and nothing is written. An error with no damage
    behind it goes on to main's last handler. A held edit that is being replayed (`applied`) raises BadInput instead:
    the edit is sound and waits for the file to be mended (apply_pending)."""
    @functools.wraps(fn)
    def run(*a, **kw):
        try:
            return fn(*a, **kw)
        except BadInput as e:
            if kw.get("applied"):
                raise
            return refuse(f"refused: {e}. Nothing was written")
        except (AttributeError, IndexError, KeyError, TypeError, ValueError) as e:
            if kw.get("state") is None and not STATE.exists():
                raise
            found = state_damage(kw.get("state") if kw.get("state") is not None else read_state(required=True, fill=False)[0])
            if not found or os.environ.get("FOUNDRY_DEBUG") == "1":
                raise
            if kw.get("applied"):
                raise BadInput(f"{STATE.name}: {damage_text(found)}") from e
            return refuse(f"refused: this command needs a part of {STATE.as_posix()} that cannot be read "
                          f"({type(e).__name__}): {damage_text(found)}. Nothing was written; fix it by hand (git diff "
                          "shows the last edit)")
    return run


def write_state(state, path=None):
    """state.json in its own format, written whole or not at all (write_whole). A state with something of the wrong
    shape in it (check_shape) is refused (ValueError) before anything is written, but for what the file already has
    wrong: that is kept. So is a write over a file that cannot be read: nothing here can tell what it would lose."""
    path = Path(path or STATE)
    if DAMAGE in state:
        raise BadInput("this is the state as the map reads it, with its damaged parts left out, not the file's own: "
                       "load the JSON, change it, and write that")
    known = None
    if path.exists():
        try:
            on_disk = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError, RecursionError) as e:
            raise BadInput(f"{path.as_posix()} cannot be read ({e}), so it is not written over; fix it by hand") from e
        known = damage_marks(on_disk) if isinstance(on_disk, dict) else None
    check_shape(state, known)
    # half a character that was in the file already goes back as the escape it came from: UTF-8 cannot hold it
    write_whole(path, HALF.sub(lambda m: f"\\u{ord(m[0]):04x}", json.dumps(state, indent=1, ensure_ascii=False)) + "\n")


def write_whole(path, text):
    """Writes text to path whole or not at all (foundry_profile.atomic_write)."""
    fp.atomic_write(path, text)


def state_lock():
    """The lock every command that writes the state or the map holds from reading the state to writing the page
    (<office>/.state.lock; foundry_profile.file_lock). Two edits made in the same moment each read what the other
    wrote, so neither is lost, and `office.py freeze on` and a sweep's own freeze take it too, so a freeze cannot
    begin between a command's look for one and its write. It is always taken before the office's own lock, never
    inside it."""
    return fp.file_lock(pending_file().parent / ".state.lock")


def starter_state(now=None):
    """What `init` writes, and what a project with no state yet is drawn from: Now, an empty shift, the profile's
    rota slots, limits and usage stop, and every list empty."""
    now = now or dt.datetime.now().astimezone()
    return {
        "updated": now.isoformat(timespec="minutes"),
        "now": {"headline": f"{PROJECT}: no shift planned yet.",
                "position": "The state was just started; the manager writes the first shift plan.", "tree": "",
                "plan_file": f"{STATE_REL} (the shift's blocks)"},
        "shift": {"id": "start", "title": "No shift planned yet", "when": "not started",
                  "crew_max": P.get("limits.crew_max", 4), "heavy_ok": False, "workflow_ok": False,
                  "before_start": [], "blocks": []},
        "queue": [], "blockers": [], "log": [],
        "milestones": [], "lanes": {},
        "rota": {"slots": starter_slots(), "days": []},
        "checkpoints": [], "failures": [], "notes": [], "research_review": [],
        "usage": {"stop": USAGE_STOP, "points": []},
        "decisions": [],
    }


def default_slots():
    """The rota a state with no rota.slots is read by: the profile's, else the office's own."""
    return P.slots() or list(getattr(office, "DEFAULT_SLOTS", []))


def normalize(state, now=None):
    """The state as the map, the check and the brief read it: a copy in which everything has the shape STATE_SCHEMA
    says. What the file lacks (`now`, `updated`, `shift`) is filled, what is damaged is left out or shown as text, and
    DAMAGE lists it for the check. In memory only: write_state refuses this copy."""
    now = now or dt.datetime.now().astimezone()
    state, found = state_damage(state, view=True)
    state.setdefault("now", {})
    for k in ("headline", "position", "tree"):
        state["now"].setdefault(k, "")
    state.setdefault("updated", now.isoformat(timespec="minutes"))
    state.setdefault("shift", {})
    state.pop(DAMAGE, None)
    if found:
        state[DAMAGE] = found
    return state


def read_state(required=False, fill=True):
    """(state, True) from the state file, or (a starter state, False) when there is none yet. `required` (the edit
    commands) and a file that is not JSON in UTF-8 end the run with one plain line, never a traceback. fill=False (the
    edit commands, which write the state back) gives the file's own content, its gaps and its damage as they are."""
    try:
        text = STATE.read_text(encoding="utf-8")
    except (FileNotFoundError, NotADirectoryError):
        if required:
            raise SystemExit(f"no state yet ({STATE.as_posix()}): run board.py init first")
        return normalize(starter_state()), False
    except OSError as e:
        raise SystemExit(f"{STATE.as_posix()} could not be read ({e.strerror or e})")
    except UnicodeDecodeError as e:
        raise SystemExit(f"{STATE.as_posix()} is not UTF-8 ({e.reason} at byte {e.start}); save it as UTF-8 in the "
                         "editor that wrote it, or take it back from git")
    try:
        state = json.loads(text)
        if not isinstance(state, dict):
            raise ValueError("the top level is not an object")
    except (ValueError, RecursionError) as e:
        raise SystemExit(f"{STATE.as_posix()} is not a state the map can read ({e}); fix it by hand (git diff shows "
                         "the last edit)")
    return (normalize(state) if fill else state), True


_ONCE = None  # {path: (text or None, why it could not be read)} while a command runs


@contextlib.contextmanager
def reading_once():
    """While this is open, the roadmap and each series file are read from the disk once (file_text): one command draws
    everything from the same text. An inner use shares the outer one's."""
    global _ONCE
    if _ONCE is not None:
        yield
        return
    _ONCE = {}
    try:
        yield
    finally:
        _ONCE = None


def file_text(path):
    """(the text, "") of a UTF-8 file, (None, "") when there is none, (None, why) when it cannot be read."""
    path = Path(path)
    if _ONCE is not None and str(path) in _ONCE:
        return _ONCE[str(path)]
    try:
        got = path.read_text(encoding="utf-8"), ""
    except (FileNotFoundError, NotADirectoryError):
        got = None, ""
    except OSError as e:
        got = None, f"could not be read ({e.strerror or e})"
    except UnicodeDecodeError as e:
        got = None, f"is not UTF-8 ({e.reason} at byte {e.start}); save it as UTF-8"
    if _ONCE is not None:
        _ONCE[str(path)] = got
    return got


def hm_minutes(text):
    h, m = str(text).split(":")
    return int(h) * 60 + int(m)


def rr_slots(slots, minutes):
    """A copy of the rota's slots with each one's research-and-review window written from its start: `minutes`
    long ("22:00-23:30"). ValueError when a window would not fit inside the shortest slot."""
    srt = sorted(slots, key=lambda s: s["start"])
    starts = [hm_minutes(s["start"]) for s in srt]
    out = []
    for s in slots:
        i = srt.index(s)
        length = (starts[(i + 1) % len(starts)] - starts[i]) % 1440 or 1440
        if not 1 <= minutes <= length:
            raise ValueError(f"a window of {minutes} min does not fit the {s['id']} slot ({length} min)")
        a = starts[i]
        b = (a + minutes) % 1440
        out.append({**s, "rr": f"{a // 60:02d}:{a % 60:02d}-{b // 60:02d}:{b % 60:02d}"})
    return out


def starter_slots():
    """The rota's slots as `init` writes them: the profile's, each with its research-and-review window when the
    profile's slots.review_window_min fits (rota.rr_since is left out, so no window is checked until the manager
    runs `rota slots`)."""
    slots = default_slots()
    try:
        return rr_slots(slots, int(P.get("slots.review_window_min", 90)))
    except (TypeError, ValueError, KeyError):
        return slots


if __name__ == "__main__":  # a part of board.py, not a command: it says so, and what it is
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if not fp.handle_version("board_state.py", sys.argv[1:], __doc__):
        print("board_state.py is a part of board.py and has no commands of its own; see `board.py --help`", file=sys.stderr)
        sys.exit(2)
