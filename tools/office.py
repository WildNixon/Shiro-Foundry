#!/usr/bin/env python3
"""Foundry crew office: badges, the time clock and the roster for the founder, the one manager and its employees.

    office.py found --name NAME [--relieve] [--session local_...]
                                                    mint the one FOUNDER badge (id FDR-n; refused while another founder
                                                    badge is on the clock, unless --relieve). The founder is outside
                                                    the headcount and never hires: it clocks in, posts progress and
                                                    clocks out, and the roster shows it on its own line above the manager
    office.py gm --name NAME --words "the user's own words, with when" [--relieve] [--session local_...]
                                                    mint the one G.M. badge (id GM-n), only on the user's own words
                                                    (refused with none; refused while another G.M. badge is on the
                                                    clock, unless --relieve; a new one revokes the old). The general
                                                    manager is outside the headcount, hires no one and directs no
                                                    crew: its line is refused wherever the manager's is asked for, and
                                                    is its --by for gm.py, plan_flow.py, flow.py graph and board.py.
                                                    The roster shows it on its own line, between founder and manager
    office.py appoint --name NAME [--relieve] [--session local_...] [--this-slot | --slot day|swing|night]
                                                    mint the one MANAGER badge (refused while another is fresh)
    office.py hire --by MGR_LINE --name N (--role R | --title T) --kind session|temp --job TEXT --eta 90m
                   [--lane G1] [--rq | --seat NAME] [--files TEXT] [--done-when TEXT] [--force-files] [--adr]
                   [--model ID [--force-model]] [--base-check SHA,SHA...] [--size-ok "the user's words"]
                                                    --base-check: the brief says which of these commits the main
                                                    branch lacks and which branches hold them, to merge first;
                                                    --role: builder, grader, reviewer or scout;
                                                    --title: the card the badge is hired on, which sets the role
                                                    (see Titles below); refused when the title is unknown, its
                                                    profile card is broken, or the kind is not one the card allows;
                                                    --rq: the badge reaches the shared resource through rq.py run
                                                    --id <its id> (any seat); --seat: one seat of its own;
                                                    --adr: reserve the next decision-record number for it;
                                                    --lane on a grader adds the lane's files to --files: its
                                                    contract, prereg, lane file, LANES line, lane-inputs row and
                                                    collectors (a builder on the lane gets none of them);
                                                    --model: the model the brief names, kept on the roster (for a
                                                    flagged title a model other than its own needs --force-model).
                                                    It prints the size room under each `most` (gm.py size's count,
                                                    for a hire that can add code or tests), "assign first" for a
                                                    session, and a warning when no checkpoint of a grader's lane
                                                    names a current builder, or when another badge on the clock owns
                                                    some of the same files. A grader's new lane that does not fit under
                                                    the gym's `most` is refused; --size-ok: hired all the same, on the
                                                    user's own words. A session's brief is also written to
                                                    <office>/briefs/<id>-start-here.md
    office.py hire --by MGR_LINE --name N --title reviewer|scout|triager --kind workflow --agents N [--total N]
                   --budget 200k --job TEXT --eta 40m [--files TEXT] [--done-when TEXT] [--model ID]
                                                    a badge for a run of many agents: --agents is how many work at
                                                    once, --total how many in the whole run (default: --agents), --budget
                                                    the tokens it may spend (200k, 1.5M or a number)
    office.py assign ID --session local_... [--by MGR_LINE] [--dry-run]
                                                    record the session that start_session returned (a manager's or a
                                                    founder's too); --by, when given, is the manager's line
    office.py amend ID --by MGR_LINE [--job TEXT] [--add-files TEXT | --set-files TEXT] [--done-when TEXT]
                   [--eta 2h] [--rq | --seat NAME] [--limit AREA=N,...]  widen, narrow or reword a badge's job; logged in the time clock
    office.py brief ID --by MGR_LINE                reprint a badge's line and its brief as the roster has it now
    office.py clock-in --badge LINE
    office.py progress --badge LINE --pct N [--eta 40m|17:50] [--note TEXT] [--waiting-on EMP-07|MGR-3-counted]
                   [--run DIR]                      --waiting-on: not STALE or OVERDUE while that badge's (or queue
                                                    id's) job holds a seat or waits in the queue;
                                                    --run: a run folder of yours, recorded by its absolute
                                                    path so a grader finds it without a relay
    office.py me --badge LINE                       your own record: the brief again, what the manager amended,
                                                    the manager on the clock, a freeze (the manager's, or a counted
                                                    run in the queue), your place in
                                                    the queue and an estimate of its start; writes nothing
    office.py status [--badge LINE]                 `me` with a badge, the roster without one
    office.py runs [--id EMP-07]                    the run folders the crew posted (newest first)
    office.py handin --badge LINE [--base main] [--commits a,b] [--file REPORT.md | --text "..."] [--findings FILE]
                   [--repo DIR --by MGR_LINE]
                                                    run in your own worktree before clock-out: checks the
                                                    branch against your badge (owned files, a clean tree,
                                                    main's place, git config, the gym's pins, the project's
                                                    own hand-in check) and writes <office>/handins/<ID>.md
                                                    with the report file's text (--text: the report as text);
                                                    --findings: the findings as records (findings.py), checked,
                                                    counted and kept beside it as <ID>.findings.json;
                                                    --repo and --by: the manager runs it for an employee
    office.py fail --badge LINE --what TEXT [--lane L] [--run-id R] [--verdict V] [--plan TEXT]
    office.py clock-out --badge LINE --result done|partial|failed|handed-off [--note TEXT] [--commits a,b]
    office.py clock-out --by MGR_LINE --id EMP-07 --result lost [--note TEXT]
    office.py roster [--json]                       who is on the clock, their job, % and approximate finish,
                                                    and the shared resource's seats: who holds each, who waits
    office.py end-shift --by MGR_LINE [--lose-temps] [--out crew.json]
                                                    the slot's crew summary; a temp still working stays on
                                                    the clock (--lose-temps clocks every temp out as lost)
    office.py freeze on --by MGR_LINE --why TEXT [--lane G1] [--max 3h]   (--max takes a unit: 30m, 3h)
    office.py freeze off --by MGR_LINE [--note TEXT] [--force]   (--force: lift a counted sweep's own freeze)
    office.py freeze show [--json]                  hold the main checkout still for a counted run, with or without
                                                    a shared resource: the roster and every `me` say FREEZE while it
                                                    is on, and past --max it reads STALE. on and off are punches in
                                                    the time clock; a second `on` is refused until `off`
    office.py round [--by MGR_LINE] [--json]        the manager's wake-up: what needs the manager, most pressing
                                                    first (usage, what waits on the user, a counted run or freeze,
                                                    reports not filed, new hand-ins, STALE or OVERDUE crew, the
                                                    journal's plan), then the crew, the seats and `first: ...`.
                                                    With --by it also posts the manager's heartbeat and marks the
                                                    listed hand-ins seen; without it, it writes nothing
    office.py rotate --by MGR_LINE [--json]         the rotation list, read only: one line per session the roster
                                                    knows (its newest badge): SPENT (clocked out, hand-in READY with its
                                                    report, worktree clean, branch merged or named in the newest hand-off),
                                                    HOLD and why, or NEVER (founder, G.M., the manager on the clock);
                                                    then the idle benches (the manager's progress note holds its
                                                    BENCH-READY line, cleared after its last badge), an estimate of
                                                    the next block's session hires, and the sentence for the user
    office.py retire ID --by MGR_LINE --archived --words "the user's word"
                                                    record that the manager archived ID's SPENT session (refused for
                                                    any other); assign then refuses that session for a new badge
    office.py worktrees [--json]                    the finished worktrees: branch merged into the main branch, clean, and
                                                    named by no badge on the clock, each with its `git worktree remove`
                                                    line; then the others and why each is held. It removes nothing
    office.py handoff --by MGR_LINE [--out FILE]    write the next manager's hand-off brief as Markdown (default
                                                    <office>/briefs/handoff-<slot>-<YYYYMMDD>.md) and print its
                                                    path; three sections are left for the manager to fill by hand.
                                                    Never overwrites: a second call writes <name>-2
    office.py timers init --by MGR_LINE             write <office>/manager-timers.json when it is missing: the round,
                                                    and each slot's hand-off (40 min before its end) and start
    office.py timers show                           print the list and check its shape (exit 1: a bad entry, or no
                                                    file). The tool creates no timer: the manager creates them in
                                                    its session, and this file is the list
    office.py clock archive --before DATE --by MGR_LINE
                                                    move the progress posts nothing reads any more (of badges off the
                                                    clock, from before DATE, YYYY-MM-DD) out of timeclock.jsonl into
                                                    timeclock-<DATE>.jsonl. Every other punch stays, so the roster,
                                                    the map and the flow page read the same after it
    office.py verify LINE | badge ID                check a line; redraw a plate
    journal.py ...                                  the shift journal (holes, failures, improvements and their
                                                    action plan), its own script on this office's badges
    office.py selftest

Exit codes: 0 done; 1 a check that found something (handin NOT READY, timers show with a bad entry or no file);
2 a command line that cannot be read, a --files path whose folder is missing, or a failure nothing foresaw (one
line; FOUNDRY_DEBUG=1 prints the traceback); 3 refused (the message says why; a damaged roster or key is refused).

Titles. A badge is hired on a card. The built-in cards: builder and fixer (role BUILDER, session or temp), grader
(GRADER, session only, independent), reviewer (REVIEWER, session or temp, independent), scout, triager and cleaner
(SCOUT, temp or session); reviewer, scout and triager also as a workflow. A card says what the title does, what it may write and what it hands in, and the brief
prints it as "Your card (title)". --role alone hires on the role's own card. A project adds or changes a card in
the profile:

    [titles.auditor]
    like = "reviewer"                 # a built-in card to start from
    kinds = ["session"]               # and any of: role, kinds, does, may_write, hands_in, independent

Workflows. A script that starts many agents is hired as one badge (WFL-n) and counts as one toward crew_max. The session
that starts the script holds the badge: it clocks in, posts, hands in and clocks out, and the script's agents punch
nothing. It runs in the hiring manager's own session (its host) and ends with it. The hire is refused for a builder or
a grader, with no --budget, past limits.workflow_agents (every run on the clock counted together) or
limits.workflow_total, on a shift with no workflow_ok (board.py shift set --workflow-ok --words "..."), and when the
newest usage point is older than 4 hours or within limits.workflow_usage_margin points of the stop. It has no worktree
and no commits: handin takes its report (--file or --text) and looks at no branch.

Models. The brief prints `Model: <id>` when the profile's [models] names the title or the role (the title first),
or when the hire gave --model. A title with a [flagged.<title>] table (model, trailer) is built on that model, the
brief says every commit ends with the trailer, and handin makes a commit without the trailer line a PROBLEM. The
brief's push rule follows git.push: false (the default) is "no push"; true is "push only your own branch, never the
main branch".

Effort. hire prints `effort: <level>` and the brief `Effort: <level>` when the profile's [effort] names the title or
the role (the title first). The tool sets no session's effort: the manager passes it when it starts a temp, or asks
the user to open the session at it.

The brief's order. The lines that are the same for every hire of a title come first and the badge's own last, from
"Your badge:" on (the clock-in command, the job, the files, the lane, the limits, the time, the manager), so two briefs
of one title share their opening.

Office files this adds: freeze.json ({"by", "why", "lane", "at", "max_s"}; absent means no freeze; other tools read
it through freeze_facts()), handins-seen.json ({"seen": {file name: its time stamp}, "at", "by"}),
manager-timers.json ({"timers": [{"name", "recurring", "every" or "at", "prompt"}]}) and briefs/handoff-*.md.

A badge is one signed line that starts with the profile's badge prefix, drawn as a QR plate (HMAC-SHA256, base32,
QR alphanumeric). Clocking in is presenting the line; every punch is appended to timeclock.jsonl and the roster is
worked out from it. Everything lives in the office folder of the main checkout (paths.office in
.foundry/foundry.toml, git-ignored), so a session in any worktree reaches the same office; FOUNDRY_PATHS_OFFICE
overrides it. The key sits next to the roster: a badge stops mix-ups and keeps an honest record, it is not
security against a session that sets out to cheat (a claim, never a credential).

Every project fact comes from the profile (foundry_profile.py): the crew's name and the other crews' lesson
files, the badge prefix, the limits, the rota's default slots, the shared resource and its seats, the gym's
folders, the hand-in check. With no [resource] name the office prints no queue lines and refuses --rq and --seat.
Standard library plus segno (for the plates only).
"""

import argparse
import base64
import contextlib
import datetime as dt
import hashlib
import hmac
import json
import os
import re
import secrets
import shlex
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from fractions import Fraction
from pathlib import Path

if len(sys.argv) > 1 and sys.argv[1] in ("selftest", "_stress"):
    sys.dont_write_bytecode = True  # the selftest (tests/office_selftest.py) writes nothing outside its temp folder
sys.path.insert(0, str(Path(__file__).resolve().parent))
import foundry_profile as fp  # noqa: E402

P = fp.load(__file__)
ROOT = P.root

def _env_key():
    return tuple(sorted((k, v) for k, v in os.environ.items() if k.startswith("FOUNDRY_") and k != "FOUNDRY_NOW"))


_PROFILES = {_env_key(): P}


def prof():
    """The profile in force now. fp.load reads the environment when it is called, and the selftest changes the
    environment mid-run, so every function asks here instead of keeping the P of import time. One load per
    distinct set of FOUNDRY_ variables."""
    key = _env_key()
    if key not in _PROFILES:
        _PROFILES.clear()
        _PROFILES[key] = fp.load(__file__)
    return _PROFILES[key]


def crew_name():
    """This crew's short name (the profile's crew; FOUNDRY_CREW overrides it)."""
    return prof().crew


def lessons():
    """{other crew: the file, or the list of files, where its lessons for this crew lie}: FOUNDRY_LESSONS (JSON)
    when set, else the profile's [crews] table (name -> {"lessons": path or list}). journal.py carry and take read it."""
    env = os.environ.get("FOUNDRY_LESSONS")
    if env:
        try:
            raw = json.loads(env)
        except ValueError:
            raw = {}
        return raw if isinstance(raw, dict) else {}
    out = {}
    for name, c in (prof().get("crews") or {}).items():
        out[str(name)] = (c.get("lessons") if isinstance(c, dict) else c) or []
    return out


CREW = crew_name()
LESSONS = lessons()

APPOINT_LEAD_S = 20 * 60   # a manager appointed this close before a slot starts is that slot's manager
SLOT_PICK_LEAD_S = 60 * 60  # appoint --slot names the slot now or the next one starting within this
ROLES = ("FOUNDER", "GM", "MANAGER", "BUILDER", "GRADER", "REVIEWER", "SCOUT")
TOP = ("FOUNDER", "GM", "MANAGER")  # outside the headcount, never OVERDUE, never hired
SOLO = ("FOUNDER", "GM")  # a clock only: no finish estimate, no brief, never clocked out by the manager, never hires
KINDS = ("SESSION", "TEMP", "WORKFLOW")
HOSTED = ("TEMP", "WORKFLOW")  # these work inside the session of the badge that hired them, and end with it
PREFIX = {"SESSION": "EMP", "TEMP": "TMP", "WORKFLOW": "WFL"}  # an employee badge's id, by its kind
WORKFLOW_ROLES = ("REVIEWER", "SCOUT")  # what a workflow may be hired as: it reads, and never builds or grades
RESULTS = ("done", "partial", "failed", "handed-off", "lost", "relieved", "cancelled")  # cancelled: hired and never used
CLOSED = ("done", "handed-off", "cancelled")  # a badge whose last punch is a clock-out with one of these never clocks in again
REFUSAL_LINE = (  # printed into every brief; a brief carries no journal tag, so none stands here
    "A refusal by a hook, a permission prompt or a classifier stops that command, not the job: report its exact "
    "words and go on with the rest; never try another route to the same end. Two exceptions, and no other "
    "(.foundry/rules.md, \"Refusals and the harness\"): the form the refusal's own message names, and only it (a "
    "message that names no form means stop, and a piece that still does what was refused stays refused); the file "
    "tools for a file edit after the stdin-Python hook. Say in your hand-in which refusal it was and which you used.")
CLOSED_REMEDY = {  # what a closed badge's holder does next, by role
    "MANAGER": "A new manager badge is made with office.py appoint for any further work",
    "FOUNDER": "A new founder badge is made with office.py found for any further work",
    "GM": "A new G.M. badge is made with office.py gm, on the user's own words (--words), for any further work",
    None: "Follow-up work is a new hire: ask the manager, who hires again (office.py hire) for any further work",
}
FIELDS = ("ID", "NAME", "ROLE", "KIND", "SHIFT", "SLOT", "ISSUED")
QR_ALNUM = set("0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ $%*+-./:")
_SLOTS = [{"id": "day", "start": "06:00"}, {"id": "swing", "start": "14:00"}, {"id": "night", "start": "22:00"}]


def default_slots():
    """The rota a state.json with no rota.slots is read by: the profile's [slots]."""
    return prof().slots() or _SLOTS


DEFAULT_SLOTS = default_slots()


def limit_s(name):
    """A limit of the profile's [limits], given there in minutes, as seconds: stale_min (an employee not heard from
    for this long reads STALE), manager_stale_min (a manager or founder posts at every block end; past this it reads
    STALE and can be relieved), overdue_min (past its approximate finish by this much reads OVERDUE)."""
    fallback = {"stale_min": 45, "manager_stale_min": 120, "overdue_min": 15}[name]
    try:
        return int(float(prof().get("limits." + name, fallback)) * 60)
    except (TypeError, ValueError):
        return fallback * 60


def env_main_branch():
    """FOUNDRY_MAIN_BRANCH stripped of surrounding whitespace; '' when it is unset, empty or blank. The one reader of
    the variable for main_branch() and named_main_branch(), so the two cannot drift."""
    return (os.environ.get("FOUNDRY_MAIN_BRANCH") or "").strip()


def main_branch():
    """The shift's branch: FOUNDRY_MAIN_BRANCH when it names one, else the profile's main_branch, else "main". An
    empty or blank variable counts as unset, as in named_main_branch(); never a blank string."""
    env = env_main_branch()
    if env:
        return env
    if "FOUNDRY_MAIN_BRANCH" in os.environ:  # set but blank: the profile's loader took it as the value, so read the file
        return named_main_branch() or "main"
    return str(prof().get("main_branch") or "").strip() or "main"


def badge_prefix():
    """The first word of every badge line. A plate holds QR-alphanumeric text only, so anything else is dropped."""
    p = "".join(ch for ch in prof().badge_prefix if ch in QR_ALNUM and ch not in " :")
    return p or "FB1"


try:  # optional: draws the badges' QR plates
    import segno as _segno  # noqa: F401
    HAVE_SEGNO = True
except ImportError:
    HAVE_SEGNO = False


class Refused(Exception):
    """A punch or a hire the office will not take; the message says why."""


class Damaged(Refused, ValueError):
    """A file of the office, or the state, that is there and cannot be used. Refused, never replaced; a ValueError
    too, which is what the readers of these files raised before."""


def main_checkout():
    return prof().main


def office_dir():
    return prof().path("office")


def state_file():
    return prof().path("state")


def tool(name="office.py"):
    """A Foundry tool's command line as a brief or a refusal prints it."""
    return prof().tool(name)


def now_ts():
    env = os.environ.get("FOUNDRY_NOW")  # the selftest's injected clock
    return float(env) if env else time.time()


def local(ts):
    """`ts` in the host's zone. By way of UTC: Windows refuses to find the zone of a naive time of early 1970."""
    return dt.datetime.fromtimestamp(ts, dt.timezone.utc).astimezone()


TIME_MIN, TIME_MAX = 946684800.0, 4102444800.0  # 2000-01-01 .. 2100-01-01 UTC: seconds, not milliseconds


def is_num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and v == v and abs(v) != float("inf")


def sane_time(v):
    """`v` when it is a time that can be real and shown, else None (hhmm prints that as a dash)."""
    return v if is_num(v) and TIME_MIN <= v <= TIME_MAX else None


def hhmm(ts, ref=None):
    if ts is None:
        return "—"
    d = local(ts)
    return f"{d:%H:%M}" if local(ref if ref is not None else now_ts()).date() == d.date() else f"{d:%m-%d %H:%M}"


def ago(seconds):
    m = int(round(seconds / 60))
    return f"{m} min" if abs(m) < 90 else f"{m / 60:.1f} h"


def token(s, n=24):
    """A free-text value as QR-alphanumeric: upper case, anything else a dash, no spaces or colons."""
    t = re.sub(r"[^0-9A-Z$%*+\-./]+", "-", str(s).upper()).strip("-")
    return re.sub(r"-{2,}", "-", t)[:n] or "NA"


def parse_dur(s, unit=False):
    """90m, 2h, 1h30m, 45 (minutes) -> seconds. With unit=True a bare number is refused, as rq.py and sweep.py
    refuse one (freeze --max); --eta alone still reads a bare number as minutes."""
    if unit and re.fullmatch(r"\s*\d+(?:\.\d+)?\s*", str(s)):
        raise Refused(f"cannot read the duration {s!r}: write a unit: 30m, 3h")
    m = re.fullmatch(r"\s*(?:(\d+(?:\.\d+)?)h)?\s*(?:(\d+)m?)?\s*", str(s))
    if not m or not (m.group(1) or m.group(2)) or (unit and m.group(2) and not str(s).strip().endswith("m")):
        raise Refused(f"cannot read the duration {s!r}; write 90m, 2h or 1h30m")
    try:
        return int(float(m.group(1) or 0) * 3600 + int(m.group(2) or 0) * 60)
    except (ValueError, OverflowError):  # more digits than a number holds
        raise Refused(f"cannot read the duration {str(s)[:40]!r}...; write 90m, 2h or 1h30m") from None


ETA_MAX_S = 14 * 86400  # no job's estimate is further off than this: a larger figure is a mistake (an epoch, say)


def parse_job_eta(s):
    """The --eta of hire and amend: a duration no longer than ETA_MAX_S. A larger one went into the roster and then
    stopped every roster from printing once the badge clocked in."""
    v = parse_dur(s)
    if v > ETA_MAX_S:
        raise Refused(f"--eta {s!r} is more than {ETA_MAX_S // 86400} days: write a duration (90m, 2h, 1h30m)")
    return v


def parse_eta(s, now):
    """A clock time (17:50, today or the next day), a date and time (2030-01-15T08:00 or "2030-01-15 08:00", local:
    a job held until then), or a duration from now -> epoch seconds. Refused when it cannot be a real time or lies
    more than ETA_MAX_S ahead: one such value in the time clock stopped every roster from printing."""
    text = str(s).strip()
    m = re.fullmatch(r"(\d{1,2}):(\d{2})", text)
    try:
        if m:
            d = local(now).replace(hour=int(m.group(1)), minute=int(m.group(2)), second=0, microsecond=0)
            if d.timestamp() < now - 3600:
                d += dt.timedelta(days=1)
            t = d.timestamp()
        elif re.fullmatch(r"\d{4}-\d{2}-\d{2}[T ]\d{1,2}:\d{2}", text):
            d = dt.datetime.strptime(text.replace("T", " "), "%Y-%m-%d %H:%M")
            t = d.replace(tzinfo=local(now).tzinfo).timestamp()
            if t < now - 3600:
                raise Refused(f"--eta {text!r} is in the past")
        else:
            t = now + parse_dur(s)
    except (ValueError, OverflowError, OSError):
        raise Refused(f"cannot read the time {text!r}: write a clock time (17:50), a date and time (2030-01-15T08:00) "
                      "or a duration (90m, 2h, 1h30m)") from None
    if t - now > ETA_MAX_S:
        raise Refused(f"--eta {text!r} is more than {ETA_MAX_S // 86400} days from now: write a clock time (17:50), a "
                      "date and time (2030-01-15T08:00) or a duration (90m, 2h)")
    return t


# --- the state the manager keeps (the shift, its headcount, the rota's slots) ---

def read_state():
    """The state file as a dict, {} when there is none. One that cannot be used is refused (safe_state goes on)."""
    s, why = safe_state()
    if why and state_file().exists():
        raise Damaged(f"{why}. Mend it, or restore it from git, then run this again; nothing was written")
    return s


def rota_slots(state):
    """rota.slots as the state has it, None when there is none (or no rota that can be read)."""
    rota = state.get("rota") if isinstance(state, dict) else None
    return rota.get("slots") if isinstance(rota, dict) else None


_SLOT_SAID = set()


def clean_slots(slots):
    """The rota's slots in clock order, each {"id", "start": "HH:MM"}. A start written as an hour alone ("6", 6) or
    without its leading zero reads as that time. A slot that cannot be read is left out and named once on stderr;
    with none left the profile's slots stand."""
    out = []
    for s in slots if isinstance(slots, list) else []:
        m = re.fullmatch(r"\s*(\d{1,2})(?::(\d{2}))?\s*", str(s.get("start"))) if isinstance(s, dict) else None
        if m and int(m.group(1)) < 24 and int(m.group(2) or 0) < 60 and as_text(s.get("id")):
            out.append({**s, "id": as_text(s["id"]), "start": f"{int(m.group(1)):02d}:{m.group(2) or '00'}"})
        elif repr(s) not in _SLOT_SAID:
            _SLOT_SAID.add(repr(s))
            print(f"office.py: the rota's slot {str(s)[:120]} cannot be read (it needs an id and a start HH:MM) and is "
                  "left out", file=sys.stderr)
    if not out:
        out = [dict(s) for s in default_slots()]
        if any(not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", str(s["start"])) for s in out):
            out = [dict(s) for s in _SLOTS]
    return sorted(out, key=lambda s: s["start"])


def slot_at(slots, ts):
    """(slot id, start, end) of the rota slot holding ts; slots are daily start times, the last wraps past midnight."""
    slots = clean_slots(slots)
    d = local(ts)
    starts = []
    for back in (1, 0, -1):
        day = d.date() - dt.timedelta(days=back)
        for s in slots:
            h, m = map(int, s["start"].split(":"))
            starts.append((dt.datetime.combine(day, dt.time(h, m), d.tzinfo), s["id"]))
    starts.sort()
    for (t0, sid), (t1, _) in zip(starts, starts[1:]):
        if t0 <= d < t1:
            return sid, t0.timestamp(), t1.timestamp()
    return slots[0]["id"], d.timestamp(), d.timestamp()


def manager_slot(slots, ts, lead=APPOINT_LEAD_S):
    """(slot id, start, end) of the slot a manager appointed at ts is for: the slot holding ts, or the next
    slot when it starts within `lead` of ts, so a manager appointed at 13:5x for the 14:00 slot is that slot's manager
    and reads its rota entry and its end."""
    sid, s0, s1 = slot_at(slots, ts)
    if s1 > ts and s1 - ts <= lead:
        return slot_at(slots, s1)
    return sid, s0, s1


def named_slot(slots, sid, ts):
    """(slot id, start, end) of the slot `sid` holding ts, or its next start after ts (appoint --slot); None
    when the rota has no such slot."""
    slots = clean_slots(slots)
    if sid not in {s["id"] for s in slots}:
        return None
    cur = slot_at(slots, ts)
    for _ in range(len(slots) + 1):
        if cur[0] == sid:
            return cur
        cur = slot_at(slots, cur[2])
    return None


def picked_slot(slots, b, ts):
    """(slot id, start, end) of the next slot a badge minted by `appoint --slot` named (its `slot_start`),
    when that slot starts within SLOT_PICK_LEAD_S after both the badge's issue and ts; otherwise None. A manager
    re-badged at 05:32 with --slot day is the day slot's manager from 05:32, for its clock-in and its hires."""
    st, sid = b.get("slot_start"), b.get("slot")
    if not st or not sid:
        return None
    if not (0 < st - ts <= SLOT_PICK_LEAD_S and 0 < st - b.get("issued", ts) <= SLOT_PICK_LEAD_S):
        return None
    got = slot_at(slots, st)
    return got if got[0] == sid else None


def hire_slot(slots, mgr, ts):
    """The slot a hire made at ts by the manager badge `mgr` (its roster record) is stamped with:
    - a badge with no slot recorded (an older format): the clock look-ahead, manager_slot (the slot holding ts, or
      the next one within APPOINT_LEAD_S);
    - the next slot a badge minted by `appoint --slot` named, in the hour before it starts (picked_slot);
    - the manager's own slot when it is the slot holding ts or the next one within APPOINT_LEAD_S (night
      crew hired at 21:5x, a --this-slot manager near the boundary);
    - otherwise the slot holding ts, so a manager whose badge names a slot that has ended (re-badged at 05:32,
      SLOT:NIGHT) hires day crew from 06:00."""
    mslot = mgr.get("slot")
    if not mslot:
        return manager_slot(slots, ts)[0]
    if picked_slot(slots, mgr, ts):
        return mslot
    here = slot_at(slots, ts)[0]
    return mslot if mslot in (here, manager_slot(slots, ts)[0]) else here


def badge_slot(slots, b, lead=APPOINT_LEAD_S):
    """(slot id, start, end) of the badge's own slot as it clocked in, or None: the slot holding its
    clock-in when that is the badge's slot; the next slot a badge minted by `appoint --slot` named, when it was issued
    and clocked in within SLOT_PICK_LEAD_S of its start; or the next slot when the badge names it and it
    starts within `lead` of the clock-in (a manager appointed and clocked in just before the boundary)."""
    sid, s0, s1 = slot_at(slots, b["in_at"])
    if not b.get("slot") or sid == b.get("slot"):
        return sid, s0, s1
    picked = picked_slot(slots, b, b["in_at"])
    if picked:
        return picked
    if s1 - b["in_at"] <= lead:
        nxt = slot_at(slots, s1)
        if nxt[0] == b.get("slot"):
            return nxt
    return None


def as_text(v):
    """An id as the text a badge record holds: a state written by hand may number its shifts and slots (7, not "7").
    None for a value that is neither text nor a number."""
    return v if isinstance(v, str) else str(v) if is_num(v) else None


def shift_facts(state):
    sh = state.get("shift")
    sh = sh if isinstance(sh, dict) else {}
    return as_text(sh.get("id")) or "none", sh.get("crew_max")


def crew_max_of(state):
    """The shift's crew_max as a whole number, None when the shift has none. Text that is no number is refused."""
    v = shift_facts(state)[1]
    if v is None:
        return None
    try:
        if isinstance(v, bool):
            raise ValueError
        return int(v)
    except (TypeError, ValueError, OverflowError):
        raise Refused(f"the shift's crew_max in state.json is {v!r}, not a number; the manager sets it "
                      f"(`{tool('board.py')} shift set --crew-max <n>`) before the next hire") from None


# --- the office's files ---

@contextlib.contextmanager
def locked(d):
    """Hold the office's lock (<office>/.lock) for the block: foundry_profile.file_lock. A lock whose process is
    gone is taken over at once; one whose process runs is not taken from it, however long it holds."""
    try:
        with fp.file_lock(Path(d) / ".lock"):
            yield
    except fp.LockTimeout as e:
        raise Refused(f"the crew office is locked ({e.path}; held {e.holder or 'by a holder that cannot be read'}); "
                      "a punch is in progress, try again") from None


@contextlib.contextmanager
def state_locked(d):
    """Hold the lock board.py's writing commands hold (<office>/.state.lock). Always taken before locked(d)."""
    try:
        with fp.file_lock(Path(d) / ".state.lock"):
            yield
    except fp.LockTimeout as e:
        raise Refused(f"a command is writing the state ({e.path}; held {e.holder or 'by a holder that cannot be read'}); "
                      "try again") from None


def load_key(d):
    f = d / "badge_key.json"
    if not f.exists():  # written once, never replaced: a new key would void every badge out there
        # under a lock of its own (commands read the key before they take the office lock), looked for again
        # inside it, and written whole: two first commands make one key, and no reader sees half a file
        with fp.file_lock(d / ".key.lock"):
            if not f.exists():
                fp.atomic_write(f, json.dumps({"v": 1, "key": secrets.token_hex(32), "created": int(time.time()),
                                               "note": "crew badges; never replace"}) + "\n")
    try:
        key = bytes.fromhex(json.loads(f.read_text(encoding="utf-8"))["key"])
        if len(key) < 16:
            raise ValueError("the key is empty or cut short")
        return key
    except (OSError, ValueError, KeyError, TypeError, RecursionError) as e:
        raise Damaged(f"the badge key {f.as_posix()} is damaged ({type(e).__name__}: {str(e)[:80]}). It is never "
                      "replaced: a new key would void every badge. Restore the file from a copy; nothing was "
                      "written") from None


ROSTER_NEED = {"id": str, "line": str, "name": str, "role": str, "kind": str, "issued": "time"}
ROSTER_MAY = {"session": str, "revoked": "time", "revoked_why": str, "shift": str, "slot": str, "slot_start": "time",
              "eta_s": "num", "job": str, "done_when": str, "files": str, "lane": str, "vmdir": str, "title": str,
              "by": str, "model": str, "adr": str, "host_badge": str, "host_session": str, "base_check": list,
              "limit": dict, "agents": "num", "total": "num", "budget": "num"}


def _is_a(v, want):
    return is_num(v) and 0 <= v <= TIME_MAX if want == "time" else is_num(v) if want == "num" else isinstance(v, want)


def read_roster(d):
    """roster.json, or a new roster when there is no file. A file that is empty, cut off or holds a badge the office
    cannot read is refused with what is wrong: taken for a new roster, the next hire would write over every badge."""
    f = d / "roster.json"
    if not f.exists():
        return {"v": 1, "manager": None, "badges": {}}
    try:
        text = f.read_text(encoding="utf-8")
        if not text.strip():
            raise ValueError("the file is empty")
        r = json.loads(text)
        if not isinstance(r, dict) or not isinstance(r.get("badges"), dict):
            raise ValueError("it has no table of badges")
        for bid, b in r["badges"].items():
            if not isinstance(b, dict) or b.get("id") != bid or not re.fullmatch(r"[A-Z]+-\d+", bid):
                raise ValueError(f"the entry {bid[:40]!r} is no badge record")
            b.setdefault("kind", "SESSION")  # a record written by hand or by another tool may lack these two
            b.setdefault("issued", 0)
            # an older office.py wrote a numbered shift or slot of the state as the number it was
            b.update({k: as_text(b[k]) for k, t in ROSTER_MAY.items() if t is str and is_num(b.get(k))})
            wrong = [k for k, t in ROSTER_NEED.items() if not _is_a(b.get(k), t)]
            wrong += [k for k, t in ROSTER_MAY.items() if b.get(k) is not None and not _is_a(b[k], t)]
            if wrong:
                raise ValueError(f"{bid}'s `{wrong[0]}` is missing or not usable")
        for k in ("manager", "founder", "gm"):
            if r.get(k) is not None and not isinstance(r[k], str):
                raise ValueError(f"`{k}` is not a badge id")
        return r
    except (OSError, ValueError, RecursionError) as e:
        raise Damaged(f"the roster {f.as_posix()} is damaged ({type(e).__name__}: {str(e)[:120]}). It is never "
                      "replaced: a new one would lose every badge. Mend it, or restore it from a copy; nothing was "
                      "written") from None


def write_roster(d, roster):
    """roster.json written whole or not at all (a temp file, then a replace that is tried again while a reader
    such as the map's build has the file open)."""
    fp.atomic_write(d / "roster.json", json.dumps(roster, indent=1, ensure_ascii=False) + "\n")


CLOCK_FILE = "timeclock.jsonl"
EVENT_TEXT = ("note", "run", "waiting_on", "result", "what", "lane", "run_id", "verdict", "plan", "for", "new", "old",
              "session", "branch", "worktree", "tip", "why", "how", "file")
_CLOCK = {}  # {the clock's path: (its stamp, the events, the notes on damaged lines, how many lines hold something)}


def clean_event(e):
    """(the event, None or a note): a line of the time clock as every reader may use it, or (None, why) for one
    that is no punch. A value of the wrong kind (an estimate in the year 60000, a pct that is text) is left out of
    the event, so one bad line written by an older tool or by hand stops nobody's roster."""
    name = f"event {e.get('seq', '?')} of {e.get('id', '?')}"[:80]
    if sane_time(e.get("at")) is None or not isinstance(e.get("id"), str) or not isinstance(e.get("ev"), str):
        return None, f"{name}: no usable `at`, `id` and `ev`"
    seq_ok = isinstance(e.get("seq"), int) and not isinstance(e["seq"], bool)
    if e["ev"] == "fail" and not seq_ok:
        return None, f"{name}: a failure report with no number"
    drop = [k for k in EVENT_TEXT if e.get(k) is not None and not isinstance(e[k], str)]
    drop += ["seq"] if "seq" in e and not seq_ok else []
    drop += ["pct"] if "pct" in e and not is_num(e["pct"]) else []
    drop += ["eta"] if e.get("eta") is not None and sane_time(e["eta"]) is None else []
    drop += ["was"] if e.get("was") is not None and not isinstance(e["was"], dict) else []
    if not drop:
        return e, None
    return {k: v for k, v in e.items() if k not in drop}, f"{name}: `{'`, `'.join(drop)}` cannot be used and is left out"


def _stamp(f):
    try:
        st = f.stat()
    except FileNotFoundError:
        return None
    return st.st_ino, st.st_size, st.st_mtime_ns


def clock(d):
    """(events, notes, lines) of the time clock, read once for as long as the file stays as it is: a command that asks
    five times reads it once, and a punch by another session is seen because it changes the file's size."""
    f = Path(d) / CLOCK_FILE
    stamp = _stamp(f)  # before the read: a line that lands in between makes the next call read again
    got = _CLOCK.get(str(f))
    if stamp is None or not got or got[0] != stamp:
        rows, notes = fp.read_jsonl(f)
        lines, events = len(rows) + len(notes), []
        for row in rows:
            e, why = clean_event(row)
            events += [e] if e else []
            notes += [why] if why else []
        got = _CLOCK[str(f)] = (stamp, events, notes, lines)
    return got[1:]


def clock_note(d):
    """One line for the roster and the round when the time clock holds lines that were skipped or mended, else ''."""
    notes = clock(d)[1]
    return (f"{CLOCK_FILE} has {len(notes)} damaged line(s), skipped or read without the bad value: "
            + "; ".join(notes[:3]) + (" ..." if len(notes) > 3 else "")) if notes else ""


def read_events(d, archived=False):
    """The time clock's events in order. archived=True adds what `clock archive` moved out (posts only a count or a
    history asks for); an event still in the clock too, after an archive that was cut off, counts once."""
    events = list(clock(d)[0])
    if archived:
        same = lambda e: json.dumps(e, sort_keys=True)
        have, old = {same(e) for e in events}, []
        for f in sorted(Path(d).glob("timeclock-*.jsonl")):
            for e in filter(None, (clean_event(r)[0] for r in fp.read_jsonl(f)[0])):
                if same(e) not in have:
                    have.add(same(e))
                    old.append(e)
        if old:
            events = sorted(old + events, key=lambda e: e["at"])
    return events


def append_event(d, ev):
    """Call under the lock: numbers the event and appends it on a line of its own. The number is past every number in
    the clock (`clock archive` leaves the highest there) and past its count of lines, damaged ones included, so no
    R<seq> ever names two reports."""
    f = Path(d) / CLOCK_FILE
    events, notes, lines = clock(d)
    ev = {"seq": 1 + max([lines, *(e["seq"] for e in events if "seq" in e)]), **ev}
    fp.append_jsonl(f, ev)
    kept, why = clean_event(json.loads(json.dumps(ev)))  # what a fresh read would give, without reading it all again
    _CLOCK[str(f)] = (_stamp(f), events + ([kept] if kept else []), notes + ([why] if why else []), lines + 1)
    return ev


# --- the badge line ---

def sign(key, body):
    return base64.b32encode(hmac.new(key, body.encode(), hashlib.sha256).digest()[:10]).decode()


def make_line(key, fields):
    body = badge_prefix() + " " + " ".join(f"{k}:{fields[k]}" for k in FIELDS)
    assert set(body) <= QR_ALNUM, body
    return f"{body} SIG:{sign(key, body)}"


def parse_line(line):
    line = " ".join(str(line).split())
    pre = badge_prefix() + " "
    if not line.startswith(pre):
        raise Refused(f"not a {pre.strip()} badge line")
    out = {}
    for part in line[len(pre):].split(" "):
        k, sep, v = part.partition(":")
        if not sep:
            raise Refused(f"badge line field without a colon: {part!r}")
        out[k] = v
    if any(k not in out for k in FIELDS + ("SIG",)):
        raise Refused("badge line lacks a field")
    return out, line


def verify_line(key, roster, line):
    """The badge's roster record if the line is genuine, current and not revoked; Refused otherwise."""
    fields, line = parse_line(line)
    body = line.rsplit(" SIG:", 1)[0]
    if not hmac.compare_digest(sign(key, body), fields["SIG"]):
        raise Refused(f"badge {fields['ID']}: the signature does not match (a changed or mistyped line)")
    rec = roster["badges"].get(fields["ID"])
    if not rec or rec["line"] != line:
        raise Refused(f"badge {fields['ID']} is not on the roster")
    if rec.get("revoked"):
        raise Refused(f"badge {fields['ID']} was revoked at {hhmm(rec['revoked'])}: {rec.get('revoked_why', '')}")
    return rec


def plate(d, rec):
    """The QR plate (segno: error M, alphanumeric, scale 4, border 4), black on white so it scans in dark mode.
    segno is optional: without it the badge is its signed line alone, no plate is drawn, and this returns None."""
    try:
        import segno
    except ImportError:
        return None
    qr = segno.make_qr(rec["line"], error="m", mode="alphanumeric", boost_error=False)
    (d / "badges").mkdir(parents=True, exist_ok=True)
    out = d / "badges" / f"{rec['id']}.svg"
    qr.save(str(out), kind="svg", scale=4, border=4, dark="#000", light="#fff", xmldecl=False, omitsize=True,
            title=f"{rec['id']} {rec['name']} ({rec['role'].lower()})")
    return out


# --- the resource queue (rq.py's files in the office), read by its rules ---
# The keys inside those files are the queue's own and stay as they are: a hold's or a waiter's seat is its `lane`.
# The roster record keeps a badge's seat under `vmdir` and crew() reports under `vm`, for the same reason: the
# tools that read them must not drift.

RQ_STALE_S = 120          # rq.py: a waiter that stopped polling for this long has left the queue
RQ_MAX_S = 1800           # rq.py: a hold's limit when hold.json names none


def has_resource():
    return prof().has_resource()


def res_name():
    """The shared resource as people say it (resource.name)."""
    return str(prof().get("resource.name") or "the shared resource")


def default_seat():
    """The seat a job with no seat named waits for: the first of the profile's resource.seats. Its lock is rq.lock
    and its last-holder file rq.last; another seat S uses rq.lock.S and rq.last.S."""
    s = prof().get("resource.seats") or ["main"]
    return str(s[0]) if isinstance(s, list) and s else "main"


def seat_names(d):
    """The seats: the office's rq.seats (one per line) when it is there, else the profile's resource.seats."""
    try:
        names = [l.strip() for l in (d / "rq.seats").read_text(encoding="utf-8").splitlines()
                 if l.strip() and not l.startswith("#")]
    except (OSError, ValueError):
        names = []
    if not names:
        s = prof().get("resource.seats")
        names = [str(x) for x in s] if isinstance(s, list) else []
    return names or [default_seat()]


def need_resource(flag):
    """--rq and --seat mean nothing without a shared resource."""
    if not has_resource():
        raise Refused(f"{flag}: this project names no shared resource. Name one as `[resource] name` in "
                      ".foundry/foundry.toml (and its seats), then hire again")


def rq_facts(d, now):
    """Who holds each seat and who waits, from rq.seats, rq.lock[.<seat>] and rq.queue.json. A running job is in a
    lock dir only: rq.queue.json lists the waiters. No file, however mangled, raises. With no shared resource in the
    profile there is nothing to read."""
    out = {"holds": [], "queue": [], "seats": []}
    if not has_resource():
        return out
    names, first = seat_names(d), default_seat()
    for seat in names:
        lk = d / ("rq.lock" if seat == first else "rq.lock." + seat)
        if not lk.is_dir():
            continue
        h = {}
        try:
            j = json.loads((lk / "hold.json").read_text(encoding="utf-8"))
            h = j if isinstance(j, dict) else {}
        except (OSError, ValueError):
            pass
        who = h.get("id")
        if not isinstance(who, str) or not who.strip():
            try:
                who = (lk / "holder").read_text(encoding="utf-8").strip() or "unknown"
            except (OSError, ValueError):
                who = "unknown"
        try:
            since = float(h.get("since") or lk.stat().st_mtime)
            mx = float(h.get("max") or RQ_MAX_S)
            if sane_time(since) is None or not is_num(mx):
                raise ValueError("no time")
        except (OSError, TypeError, ValueError, OverflowError):
            since, mx = now, RQ_MAX_S
        out["holds"].append({"lane": seat, "id": who, "job": str(h.get("job") or ""), "since": since, "max": mx,
                             "all": bool(h.get("all")), "prio": h.get("prio"), "overdue": now - since > mx})
    try:
        q = json.loads((d / "rq.queue.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        q = []
    for e in q if isinstance(q, list) else []:
        try:
            beat = e.get("beat") if sane_time(e.get("beat")) else e["at"]
            if sane_time(beat) and now - beat <= RQ_STALE_S:  # as rq.py: an entry with no `at` waits since its beat
                out["queue"].append({"id": str(e["id"]), "job": str(e.get("job") or ""), "prio": e.get("prio", 5),
                                     "at": float(e["at"] if sane_time(e.get("at")) else beat), "beat": float(beat),
                                     "all": bool(e.get("all")),
                                     "max": float(e["max"] if is_num(e.get("max")) and e["max"] > 0 else RQ_MAX_S),
                                     # rq.py: an entry with neither `any` nor `all` waits for one seat, the default
                                     # seat when it names none
                                     "lane": None if e.get("any") or e.get("all") else (e.get("lane") or first)})
        except (KeyError, TypeError, ValueError, AttributeError, OverflowError):
            continue
    out["queue"].sort(key=lambda e: (prio_num(e["prio"]), e["at"]))
    out["seats"] = names
    return out


def prio_num(v):
    """A waiter's prio as a number: a hand-edited queue may hold "0", and one that is no number ranks as the default."""
    try:
        return float(v) if float(v) == float(v) else 5.0
    except (TypeError, ValueError, OverflowError):
        return 5.0


vm_facts = rq_facts  # the name the other tools knew it by


def rq_start_estimate(rq, bid, now):
    """(time, None) when a badge's first queued job would start if every hold ahead ran to its own --max and every
    waiter ahead took its whole --max; (None, why) when no figure can be given; (None, None) when it does not wait.
    An estimate, not a bound: the queue does not enforce --max, a job at a higher priority can join ahead, jobs the
    profile's resource.exclusive names never run together, and a short job may backfill a seat ahead of a
    whole-resource waiter. Holds also often end sooner."""
    mine = lambda e: e["id"] == bid or e["id"].startswith(bid + "-")
    if not any(mine(e) for e in rq["queue"]):
        return None, None
    first = default_seat()
    free = {s: now for s in rq.get("seats") or [first]}
    over = {}  # a seat whose hold is past its own --max: nothing says when it frees
    for h in rq["holds"]:
        if now > h["since"] + h["max"]:
            over[h["lane"]] = h["id"]
        free[h["lane"]] = max(now, h["since"] + h["max"])
    for e in rq["queue"]:
        if e.get("all"):
            start = max(free.values())
            took = list(free)
        else:
            # as rq.py: a one-seat waiter takes its seat; an any-seat waiter the first to free, a seat other than the
            # default one on a tie. A seat whose hold is overdue is taken last, or a free seat would read "unknown".
            seat = e.get("lane") if e.get("lane") in free else min(free, key=lambda s: (s in over, free[s], s == first))
            start, took = free[seat], [seat]
        late = [s for s in took if s in over]
        if late:  # this job, or one ahead of it, needs a seat that is overdue: no figure can be given
            return None, f"unknown: {over[late[0]]}'s hold on {late[0]} is past its own --max"
        if mine(e):
            return start, None
        for s in took:
            free[s] = start + e.get("max", RQ_MAX_S)
    return None, None


def rq_start_text(b, now):
    """The roster's and me's line for a queued job's start, or ''."""
    if b.get("vm_start_why"):
        return f"start {b['vm_start_why']}"
    if b.get("vm_start") is None:
        return ""
    if b["vm_start"] - now <= 60:
        return "next to start if the seat frees on time"
    return (f"start about {hhmm(b['vm_start'], now)} (in {ago(b['vm_start'] - now)}) if every job ahead runs to its --max "
            "and none joins ahead; an estimate, not a bound")


def rq_of(rq, bid):
    """What a badge is doing with the shared resource: (text, the time that proves it is alive) or (None, None). A
    queue id is the badge id, or the badge id and a suffix (MGR-3-sweep)."""
    mine = lambda e: e["id"] == bid or e["id"].startswith(bid + "-")
    held = [h for h in rq["holds"] if mine(h)]
    if held:
        # a hold has no heartbeat: it counts as alive until its own limit has passed
        alive = None if all(h["overdue"] for h in held) else rq["now"]
        return "holds " + ", ".join(h["lane"] for h in held), alive
    wait = [e for e in rq["queue"] if mine(e)]
    if wait:
        return f"queued (place {1 + rq['queue'].index(wait[0])} of {len(rq['queue'])})", max(e["beat"] for e in wait)
    return None, None


# A sweep of every lane is queued as <badge id>-sweep; a single counted run as <badge id>-counted[-<lane>]: both
# freeze the main checkout. Nothing else matches (a dry run's EMP-5-dry-sweep does not).
SWEEP_ID = re.compile(r"[A-Z]+-\d+-(?:sweep|counted(?:-[0-9A-Z]+)?)", re.I)


# A whole-resource job whose --job text says it is a dev run is not a counted run (a prio-0 one always may be).
# Whole words only: "not counted", "uncounted" and "(dev)", "(dev," or "(dev;" mark a dev run, as does a text that
# starts with "dev" or has "dev run". The bare word "dev" elsewhere does not: "on the dev rig", "dev-built tip" and
# "after the dev fix" are ordinary words in a counted run's text.
DEV_JOB = re.compile(r"^\s*dev\b|\bdev runs?\b|\(dev\s*[,;)]|\bnot counted\b|\buncounted\b", re.I)


def dev_command():
    """The project's dev-run command up to its <lane> (measure.dev): a job text that holds it is a dev run."""
    cmd = str(prof().get("measure.dev") or "").split("<lane>")[0].strip()
    return cmd.lower() if len(cmd) >= 3 else ""


def is_prio0(e):
    """A hand-edited queue may hold prio as the string "0"."""
    return str(e.get("prio")).strip() == "0"


def is_dev_job(e):
    """A counted run is known by its queue id (<badge>-counted[-<lane>], <badge>-sweep) or its prio 0, never by its
    --job text. The text can only mark a plain-id, prio > 0 whole-resource job as dev; a word "counted" in it does
    not undo that (a dev run's text often names the counted run it comes before). The manager's counted form is
    `--id <badge>-counted-<lane> --prio 0`, so a counted run queued by the skill is caught by id or prio."""
    if is_prio0(e):
        return False
    job = str(e.get("job") or "")
    return bool(DEV_JOB.search(job)) or bool(dev_command() and dev_command() in job.lower())


def _plain_whole(rq):
    seen = []
    for e in rq["holds"] + rq["queue"]:
        if (e.get("all") or is_prio0(e)) and not SWEEP_ID.fullmatch(e["id"]):
            seen.append(e)
    return seen


def unmarked_counted(rq):
    """A prio-0 or whole-resource job (a hold or a waiter) whose id is not <badge>-sweep or
    <badge>-counted[-<lane>] is probably a counted run the guard cannot see: the roster and the brief warn, and the
    manager freezes main by hand until it ends. A job whose text marks it a dev run is left out (dev_uncounted)."""
    out = []
    for e in _plain_whole(rq):
        if not is_dev_job(e) and e["id"] not in out:
            out.append(e["id"])
    return out


def dev_uncounted(rq):
    """The whole-resource jobs under a plain id that unmarked_counted skips because their --job text says dev (see
    DEV_JOB and dev_command), named in one short line. An id also flagged is not repeated."""
    flagged, out = set(unmarked_counted(rq)), []
    for e in _plain_whole(rq):
        if is_dev_job(e) and e["id"] not in flagged and e["id"] not in out:
            out.append(e["id"])
    return out


def sweeps_of(rq, now):
    """The counted sweeps and runs holding or waiting for the shared resource. While one is there, nothing in the
    main checkout may change, tracked or not: a counted run checks git status before it measures. One whose every
    hold is past its own limit and that no longer waits is `dead`: probably killed with its session or its host, its
    lock left behind (the manager frees it with rq.py force-release)."""
    out = {}
    for h in rq["holds"]:
        if SWEEP_ID.fullmatch(h["id"]):
            r = out.setdefault(h["id"], {"id": h["id"], "since": h["since"], "dead": True})
            r["since"] = min(r["since"], h["since"])
            r["dead"] = r["dead"] and h["overdue"]
    for e in rq["queue"]:
        if SWEEP_ID.fullmatch(e["id"]):
            out.setdefault(e["id"], {"id": e["id"], "since": e["at"], "dead": False})["dead"] = False
    return [{**r, "text": r["id"] + (f" (DEAD? its hold is past its limit, since {hhmm(r['since'], now)})" if r["dead"] else "")}
            for _, r in sorted(out.items())]


def sweep_ids(rq, now=None):
    return [r["text"] for r in sweeps_of(rq, now_ts() if now is None else now)]


# --- the roster worked out from the punches ---

def crew(d, now=None):
    """Every badge with its clock facts at `now`: on the clock or not, %, approximate finish, last heard, status, hours."""
    now = now_ts() if now is None else now
    roster = read_roster(d)
    events = [e for e in read_events(d) if e["at"] <= now]
    rq = {**rq_facts(d, now), "now": now}
    stale_s, top_stale_s, overdue_s = limit_s("stale_min"), limit_s("manager_stale_min"), limit_s("overdue_min")
    by_id = {}
    for e in events:
        by_id.setdefault(e["id"], []).append(e)
    out = []
    for bid, rec in roster["badges"].items():
        evs = by_id.get(bid, [])
        top = rec["role"] in TOP
        punches = [e for e in evs if e["ev"] in ("in", "out")]
        on = bool(punches) and punches[-1]["ev"] == "in"
        ins = [e for e in punches if e["ev"] == "in"]
        in_at = ins[-1]["at"] if ins else None
        out_ev = punches[-1] if punches and punches[-1]["ev"] == "out" else None
        hours, start = 0.0, None
        for e in punches:
            if e["ev"] == "in":
                start = e["at"]
            elif start is not None:
                hours += (e["at"] - start) / 3600
                start = None
        if start is not None:
            hours += (now - start) / 3600
        prog = [e for e in evs if e["ev"] == "progress" and (in_at is None or e["at"] >= in_at)]
        pct = 100 if out_ev and out_ev.get("result") == "done" else prog[-1].get("pct", 0) if prog else 0
        eta = next((e["eta"] for e in reversed(prog) if e.get("eta")), None)
        if eta is None and in_at is not None:
            eta = sane_time(in_at + (rec.get("eta_s") or 0))
        heard = max((e["at"] for e in evs), default=None)
        rq_text, rq_alive = rq_of(rq, bid) if on else (None, None)
        # the last progress post's --waiting-on names whose queued job this badge waits for (a badge id or a queue
        # id); while that job holds a seat or waits in the queue, it proves this badge alive too
        wait_on = (prog[-1].get("waiting_on") if prog else None) if on else None
        w_text, w_alive = rq_of(rq, wait_on) if wait_on else (None, None)
        if w_text:
            rq_text = (rq_text + "; " if rq_text else "") + f"waits on {wait_on} ({w_text})"
            if rq_alive is None or (w_alive is not None and w_alive > rq_alive):
                rq_alive = w_alive
        # its queued or running job proves it is alive; `heard` stays its own last punch
        seen = heard
        if rq_alive is not None and heard is not None and not top:
            seen = max(heard, min(rq_alive, now))
        # a badge whose own job only waits in the queue, or that waits on a live job, is not OVERDUE: its finish
        # moves with the queue, and chasing it only asks for a new estimate. A badge holding a seat itself can still
        # be OVERDUE, and a wait ends when the waited-on hold passes its own --max.
        own_holds = bool(rq_text and rq_text.startswith("holds"))
        waiting = not own_holds and (w_alive is not None or bool(rq_text and rq_text.startswith("queued")))
        if on:
            limit = top_stale_s if top else stale_s
            status = ("STALE" if now - seen > limit else
                      "OVERDUE" if not top and eta and now > eta + overdue_s and not waiting else "UP")
        elif rec.get("revoked") and not punches:
            status = "REVOKED"
        elif out_ev:
            status = "OUT"
        else:
            status = "HIRED"  # not yet clocked in
        # OVERDUE while its own job holds a seat says so, so the manager sees the run is going
        status_text = status
        if status == "OVERDUE" and own_holds:
            mine = [h for h in rq["holds"] if h["id"] == bid or h["id"].startswith(bid + "-")]
            if mine:
                h = mine[0]
                status_text = (f"OVERDUE ({res_name()}: holds {', '.join(x['lane'] for x in mine)}, "
                               f"{int((now - h['since']) // 60)} of {int(h['max'] // 60)} min)")
        rq_start, rq_start_why = rq_start_estimate(rq, bid, now) if on else (None, None)
        out.append({**rec, "on": on, "in_at": in_at, "out_at": out_ev["at"] if out_ev else None,
                    "result": out_ev.get("result") if out_ev else None, "pct": pct, "eta": eta if on else None,
                    "heard": heard, "status": status, "status_text": status_text, "hours": round(hours, 2), "vm": rq_text,
                    "vm_start": rq_start, "vm_start_why": rq_start_why,
                    "run": next((e["run"] for e in reversed(prog) if e.get("run")), None),
                    "note": next((e.get("note") for e in reversed(evs) if e.get("note")), ""),
                    # null when no plate was drawn (no segno): never the name of a file that is not there
                    "plate": str(d / "badges" / f"{bid}.svg") if (d / "badges" / f"{bid}.svg").is_file() else None})
    return {"dir": str(d), "now": now, "founder": roster.get("founder"), "gm": roster.get("gm"),
            "manager": roster.get("manager"), "badges": out,
            "reports": [e for e in events if e["ev"] == "fail"], "freeze": freeze_facts(d, now),
            "vm": {"holds": rq["holds"], "queue": rq["queue"], "sweeps": sweep_ids(rq, now),
                   "unmarked": unmarked_counted(rq), "dev": dev_uncounted(rq)}}


def headcount(c):
    """Employees that count against the shift's crew_max: hired and not clocked out, revoked ones aside. The founder
    and the manager are outside it."""
    return [b for b in c["badges"] if b["role"] not in TOP and b["status"] in ("HIRED", "UP", "STALE", "OVERDUE")]


def holders(c, session, but=()):
    """The live badges (not revoked, not clocked out) on `session`, of any role, the founder, G.M. and manager
    included, leaving out the ids in `but`: one badge per session."""
    return [b for b in c["badges"] if session and b.get("session") == session and b["id"] not in but
            and not b.get("revoked") and b["status"] in ("HIRED", "UP", "STALE", "OVERDUE")]


# --- titles: the card a badge is hired on ---
# A title is a card: the role its badge carries, the kinds it may be hired as, whether it must be independent of
# the build, and one line each for what it does, what it may write and what it hands in. Seven are built in; a
# project adds or changes cards in the profile ([titles.<name>] with like = "<built-in>" plus any field).
# {reviews}, {research} and {grader_owned} in a card's text are filled in from the profile when it is printed.

_WRITES_OWN = "the files its badge owns, in its own worktree or on its own branch"
TITLE_CARDS = {
    "builder": {"role": "BUILDER", "kinds": ["session", "temp"], "independent": False,
                "does": "builds what the job names, with the tests that show it works",
                "may_write": _WRITES_OWN,
                "hands_in": "its commits, the tests it ran with their results, and a report through handin"},
    "fixer": {"role": "BUILDER", "kinds": ["session", "temp"], "independent": False,
              "does": "fixes one filed failure: reproduces it, fixes the cause, and shows the test that now passes",
              "may_write": _WRITES_OWN,
              "hands_in": "its commits, the failure's id, and the test that failed before and passes now"},
    "grader": {"role": "GRADER", "kinds": ["session"], "independent": True,
               "does": "grades one lane, independent of the build: writes the lane's measure before the run and reads "
                       "the verdict the grader's code prints",
               "may_write": "only the measure's files ({grader_owned})",
               "hands_in": "the pinned measure and the verdict word, quoted from the grader's output"},
    "reviewer": {"role": "REVIEWER", "kinds": ["session", "temp", "workflow"], "independent": True,
                 "does": "reads a change or a plan it had no part in and says GO or NO-GO, its findings ranked by severity",
                 "may_write": "its review file only (under {reviews}/)",
                 "hands_in": "the review file: each finding with its file and line"},
    "scout": {"role": "SCOUT", "kinds": ["temp", "session", "workflow"], "independent": False,
              "does": "reads and reports: research, a survey, a question answered with its sources",
              "may_write": "its report file only (under {research}/)",
              "hands_in": "the report file"},
    "triager": {"role": "SCOUT", "kinds": ["temp", "session", "workflow"], "independent": False,
                "does": "sorts failure reports: reproduces each, names the cause or the next check, and drafts its "
                        "failure entry",
                "may_write": "its report file only (under {research}/)",
                "hands_in": "one entry per report: the report's id, the cause, an owner and a plan"},
    "cleaner": {"role": "SCOUT", "kinds": ["temp", "session"], "independent": False,
                "does": "cleans up at a shift's end: worktrees and branches already merged, leftovers on the shared "
                        "resource",
                "may_write": "nothing in the tree; it removes only what its brief lists",
                "hands_in": "the list of what it removed and what it left, each with the reason"},
}
CARD_TEXTS = ("does", "may_write", "hands_in")


def title_cards():
    """{title: card} in force: the built-in cards, then the profile's [titles.<name>] over them. A profile card
    starts from the built-in its `like` names (its own name when that is a built-in) and replaces any of role, kinds,
    does, may_write, hands_in, independent. A card the profile wrote wrongly keeps a `problem` text, and hire
    refuses that title with it."""
    cards = {k: {**v, "kinds": list(v["kinds"])} for k, v in TITLE_CARDS.items()}
    table = prof().get("titles") or {}
    for name, t in (table.items() if isinstance(table, dict) else []):
        name = str(name).strip().lower()
        if not isinstance(t, dict):
            cards[name] = {**cards.get(name, {}), "problem": f"[titles.{name}] is not a table"}
            continue
        like = str(t.get("like") or (name if name in TITLE_CARDS else "")).strip().lower()
        if like and like not in TITLE_CARDS:
            cards[name] = {"problem": f"[titles.{name}] like = {like!r} names no built-in card "
                                      f"({', '.join(TITLE_CARDS)})"}
            continue
        base = TITLE_CARDS.get(like)
        card = ({**base, "kinds": list(base["kinds"])} if base else
                {"role": "", "kinds": ["session", "temp"], "independent": False, "does": "", "may_write": "", "hands_in": ""})
        if like and like != name:
            card["like"] = like
        problems = []
        if "role" in t:
            card["role"] = str(t["role"]).strip().upper()
        if card["role"] not in ROLES or card["role"] in TOP:
            problems.append(f"role {card['role'] or '(none)'!r} is not one of "
                            f"{', '.join(r for r in ROLES if r not in TOP)} (give `like` or `role`)")
        if "kinds" in t:
            raw = t["kinds"] if isinstance(t["kinds"], list) else re.split(r"[,\s]+", str(t["kinds"]))
            kinds = [str(k).strip().lower() for k in raw if str(k).strip()]
            if not kinds or any(k.upper() not in KINDS for k in kinds):
                problems.append(f"kinds {t['kinds']!r}: a list of session, temp, workflow")
            else:
                card["kinds"] = kinds
        for k in CARD_TEXTS:
            if k in t:
                card[k] = str(t[k]).strip()
        if "independent" in t:
            if isinstance(t["independent"], bool):
                card["independent"] = t["independent"]
            else:
                problems.append(f"independent {t['independent']!r}: true or false")
        if problems:
            card["problem"] = f"[titles.{name}]: " + "; ".join(problems)
        cards[name] = card
    return cards


def title_of(rec):
    """A badge's title: the one it was hired on, else its role's own card (a badge from before titles)."""
    return str(rec.get("title") or rec.get("role", "")).lower()


def title_text(rec):
    """The title as the roster prints it: `fixer (builder)`, or the role alone when the title is the role's own."""
    t, role = title_of(rec), str(rec.get("role", "")).lower()
    return role if t == role else f"{t} ({role})"


def card_lines(rec):
    """The brief's "Your card (title)" block, or [] for a badge whose title has no card (the founder, the manager)."""
    title = title_of(rec)
    card = title_cards().get(title)
    if not card or card.get("problem"):
        return []
    p = prof()
    fill = {"{reviews}": p.rel("reviews").strip("/"), "{research}": p.rel("research").strip("/"),
            "{grader_owned}": ", ".join(str(x) for x in (p.get("measure.grader_owned") or [])) or "none listed"}

    def text(k):
        s = card.get(k) or "(the card does not say)"
        for a, b in fill.items():
            s = s.replace(a, b)
        return s
    head = f"Your card ({title}): role {card['role'].lower()}; hired as {' or '.join(card['kinds'])}"
    if card.get("independent"):
        head += "; independent: you had no part in what you judge, and you take no word of its author for a result"
    return [head, f"    Does: {text('does')}", f"    May write: {text('may_write')}", f"    Hands in: {text('hands_in')}"]


def flagged_of(title):
    """The profile's [flagged.<title>] ({"model": ..., "trailer": ...}) with its values as stripped text, or None.
    Work under a flagged title is built on the model named there, and every commit of it ends with the trailer, so a
    reviewer finds each one for an in-depth review."""
    f = prof().get("flagged") or {}
    t = f.get(title) if isinstance(f, dict) else None
    if not isinstance(t, dict):
        return None
    return {"model": str(t.get("model") or "").strip(), "trailer": str(t.get("trailer") or "").strip()}


def model_of(rec):
    """(model id, where it comes from) for a badge, or ('', ''): the hire's own --model, else [flagged.<title>]'s
    model, else the profile's [models] by title, then by role."""
    if rec.get("model"):
        return str(rec["model"]), "hire --model"
    title, role = title_of(rec), str(rec.get("role", ""))
    fl = flagged_of(title)
    if fl and fl["model"]:
        return fl["model"], f"[flagged.{title}]"
    models = prof().get("models") or {}
    for k in (title, role.lower(), role.upper()):
        if isinstance(models, dict) and models.get(k):
            return str(models[k]).strip(), f"[models] {k}"
    return "", ""


def model_lines(rec):
    """The brief's Model line, and the trailer line of a flagged title."""
    out = []
    model, _ = model_of(rec)
    if model:
        out.append(f"Model: {model} (the manager sets the session to it; say in your first progress note which model "
                   "you run on)")
    fl = flagged_of(title_of(rec))
    if fl and fl["trailer"]:
        out.append(f"Every commit of yours ends with the trailer: {fl['trailer']}. Your commits get an in-depth review.")
    return out


def effort_of(rec):
    """(effort level, where it comes from) for a badge, or ('', ''): the profile's [effort] by title, then by role, as
    [models] is read. The profile's own check has refused every level it does not know."""
    table = prof().get("effort") or {}
    title, role = title_of(rec), str(rec.get("role", ""))
    for k in (title, role.lower(), role.upper()):
        if isinstance(table, dict) and table.get(k):
            return str(table[k]).strip(), f"[effort] {k}"
    return "", ""


def effort_lines(rec):
    """The brief's Effort line; none when the profile names no level for the title or the role."""
    level, _ = effort_of(rec)
    return [f"Effort: {level} (the profile's level for this title: the manager starts you at it, or asks the user to open "
            "the session at it; no tool sets it)"] if level else []


def push_text():
    """The brief's push rule, by the profile's git.push: false (the default) is no push at all."""
    v = prof().get("git.push", False)
    on = v.strip().lower() in ("1", "true", "yes", "on") if isinstance(v, str) else bool(v)
    return "push only your own branch, never the main branch" if on else "no push"


# --- the freeze: the main checkout held still for a counted run, with or without a queue ---

FREEZE_FILE = "freeze.json"
FREEZE_AT_MIN, FREEZE_AT_MAX = TIME_MIN, TIME_MAX
FREEZE_MAX_S = 366 * 86400  # no freeze is meant to last past a year
SEEN_FILE = "handins-seen.json"
TIMERS_FILE = "manager-timers.json"


def freeze_facts(d=None, now=None):
    """The freeze the manager set with `office.py freeze on`, for every tool that must not write the main checkout
    during a counted run: {"on", "by", "why", "lane", "at", "max_s", "stale"}. The office's freeze.json is the
    state: absent means off. `stale` is True once now is past at + max_s (a freeze with no limit is never stale):
    the run it covered has probably ended and nobody lifted it. A file that cannot be read counts as a freeze in
    force, with the reason in `why`: a tool that cannot tell holds still."""
    d = office_dir() if d is None else Path(d)
    now = now_ts() if now is None else now
    off = {"on": False, "by": None, "why": "", "lane": None, "at": None, "max_s": None, "stale": False}
    f = d / FREEZE_FILE
    if not f.exists():
        return off
    try:
        j = json.loads(f.read_text(encoding="utf-8"))
        if not isinstance(j, dict):
            raise ValueError("not an object")
        at = j["at"]
        if isinstance(at, bool) or not isinstance(at, (int, float, str)):
            raise TypeError("at is not a number")
        at = float(at)
        if not FREEZE_AT_MIN <= at <= FREEZE_AT_MAX:  # nan and the infinities fail this too
            raise ValueError("at is not a time in seconds")
        local(at)  # a time this system cannot show is not a sane time
        max_s = j.get("max_s")
        if max_s is not None:
            if isinstance(max_s, bool) or not isinstance(max_s, (int, float, str)):
                raise TypeError("max_s is not a number")
            max_s = float(max_s)
            if not 0 <= max_s <= FREEZE_MAX_S:
                raise ValueError("max_s is not a sane length")
            max_s = int(max_s)
    except (OSError, ValueError, KeyError, TypeError, OverflowError, RecursionError) as e:
        return {**off, "on": True, "by": "unknown",
                "why": f"{FREEZE_FILE} cannot be read ({type(e).__name__}: {str(e)[:80]}): the manager sets it again "
                       "or lifts it"}
    return {"on": True, "by": str(j.get("by") or "unknown"), "why": str(j.get("why") or ""),
            "lane": (str(j["lane"]) if j.get("lane") else None), "at": at, "max_s": max_s,
            "stale": bool(max_s is not None and now > at + max_s)}


def freeze_text(fz, now):
    """One line for a freeze in force: who, since when, which lane, its limit, why. Never an exception: a time or
    a length that cannot be shown is said so, in every place that prints a freeze (roster, me, round, handoff)."""
    since = limit = ""
    try:
        since = f" since {hhmm(fz['at'], now)}" if fz.get("at") is not None else ""
    except (OverflowError, OSError, ValueError, TypeError):
        since = " since a time that cannot be shown"
    lane = f", lane {fz['lane']}" if fz.get("lane") else ""
    try:
        if fz.get("max_s") is not None and fz.get("at") is not None:
            limit = f", limit {ago(fz['max_s'])} (to {hhmm(fz['at'] + fz['max_s'], now)})"
    except (OverflowError, OSError, ValueError, TypeError):
        limit = ", limit cannot be shown"
    stale = " STALE? it is past its limit;" if fz.get("stale") else ""
    return f"by {fz['by']}{since}{lane}{limit}:{stale} {fz['why'] or '(no reason given)'}"


def check_marker():
    """commands.check_running: the marker file (relative to the checkout) that the project's own check writes while it
    runs and removes at its end; '' when the project has none, and then nothing warns."""
    return str(prof().get("commands.check_running") or "").strip()


def check_running(root=None, now=None):
    """one line of warning while the project's check runs in the main checkout (its marker file is there), for
    whoever is about to commit or cherry-pick into it; None when the marker is absent."""
    marker = check_marker()
    if not marker:
        return None
    f = Path(root or main_checkout()) / marker
    try:
        first = (f.read_text(encoding="utf-8", errors="replace").strip().splitlines() or [""])[0][:100]
        since = hhmm(f.stat().st_mtime, now)
    except OSError:
        return None
    return (f"the project's check is running in the main checkout ({marker} since {since}{': ' + first if first else ''}): "
            "commit or cherry-pick nothing there until it ends; a result counts only for the commit it ran on")


# --- the commands ---

RQ = "rq"  # a badge's seat when it reaches the shared resource through rq.py run --id <badge> (any seat; many share it)


def seat_arg(a):
    """hire's or amend's seat: --rq (through the queue) or --seat NAME; '' when neither is given."""
    rq, seat = getattr(a, "rq", False), getattr(a, "seat", None)
    if rq and seat:
        raise Refused("--rq and --seat: give one")
    if rq or seat:
        need_resource("--rq" if rq else "--seat")
    return RQ if rq else (seat or "")


def files_warnings(files, base=None):
    """A --files pattern that matches nothing and whose folder does not exist is probably a wrong path (src/core/**
    when the folder is src/app/core). A new file in an existing folder is fine."""
    base = Path(base) if base else main_checkout()
    out = []
    for pat in [p.strip() for p in re.split(r"[,;]", files or "") if p.strip()]:
        pat = pat.split(" (")[0].strip().strip("`'\"")  # "docs/x.md (new)": the path only
        # free text ("the review file only") and absolute paths are not checked
        if not pat or re.search(r"\s", pat) or "/" not in pat or pat.startswith("/") or re.match(r"^[A-Za-z]:", pat):
            continue
        fixed = []
        for part in pat.split("/"):
            if any(ch in part for ch in "*?["):
                break
            fixed.append(part)
        whole = len(fixed) == len(pat.split("/"))
        folder = base.joinpath(*fixed[:-1]) if whole else base.joinpath(*fixed)
        if folder.is_dir():
            continue  # the folder exists: a new file in it, or a pattern under it; no tree walk
        if not folder.is_dir():
            out.append(f"--files {pat!r} matches no file and {folder.relative_to(base).as_posix() or '.'}/ does not "
                       "exist in the main checkout: check the path (amend --set-files replaces the list)")
    return out


def vendored_files(base=None):
    """The repo paths of the files the profile's measure.vendored_paths names: files copied from elsewhere that are
    never edited in place. A glob is filled in from `base` (the main checkout); a folder stands for every file under
    it; a plain path is taken as written."""
    base = Path(base) if base else main_checkout()
    out = []
    globs = prof().get("measure.vendored_paths", []) or []
    for g in globs if isinstance(globs, list) else [globs]:
        g = str(g).replace("\\", "/").strip().strip("/")
        if not g or g.startswith("..") or re.match(r"^[A-Za-z]:", g):
            continue
        try:
            if any(ch in g for ch in "*?["):
                out += sorted(p.relative_to(base).as_posix() for p in base.glob(g) if p.is_file())
            elif (base / g).is_dir():
                out += sorted(p.relative_to(base).as_posix() for p in (base / g).rglob("*") if p.is_file())
            else:
                out.append(g)
        except (OSError, ValueError):
            continue
    return list(dict.fromkeys(out))


def vendored_hits(files, base=None):
    """The vendored paths a --files list covers."""
    pats, _ = owned_patterns(files)
    return [v for v in (vendored_files(base) if pats else []) if owns(pats, v)]


def vendored_warnings(files, base=None):
    """A --files list that covers a vendored file. A warning, not a refusal: the manager re-vendors on purpose now
    and then, and a broad pattern (lib/**) is fine as long as the employee is told."""
    hits = vendored_hits(files, base)
    if not hits:
        return []
    return [f"--files covers {', '.join(hits)}, vendored (measure.vendored_paths): it is not edited in place; a new "
            "version is copied in whole. Drop it from --files, or say in the job that this is a re-vendoring"]


def report_path_re():
    """A file under the profile's reviews or research folder, as a brief names it."""
    p = prof()
    return re.compile("(?:" + "|".join(re.escape(p.rel(k).strip("/")) for k in ("reviews", "research"))
                      + r")/[^\s`'\",;()<>\[\]]+")


def report_path_warnings(files, *texts):
    """A brief or done-when that names a reviews or research file which --files does not own: the employee commits
    the report the brief names and handin refuses it as outside the badge. A warning, not a refusal: the manager
    fixes --files (amend --add-files)."""
    pats, _ = owned_patterns(files)
    seen, out = set(), []
    for text in texts:
        for m in report_path_re().finditer(text or ""):
            path = m.group(0).rstrip(".:!?")
            if path.endswith("/") or path in seen:
                continue  # a folder named in passing is not a file the employee commits
            seen.add(path)
            if not owns(pats, path):
                out.append(f"the brief names {path}, which --files does not own: handin will refuse that report as "
                           "outside the badge. Add it to --files (amend --add-files), or fix the name in the brief")
    return out


HARNESS_PATHS = (".claude/settings.json", ".claude/hooks/")
HARNESS_BRIEF = ("deliver the .claude change as a patch file outside the tree, not a commit; the manager moves it to "
                 "a bench")


def harness_hits(files):
    """The harness-config paths (.claude/settings.json, .claude/hooks/) a --files list covers. Each hooks path is
    probed (a made-up probe.py, every real file under .claude/hooks/ listed now, and the file a pattern names, so
    `.claude/*/guard.py` warns). Some file systems ignore case, so patterns and probes are compared lower-cased, and
    an absolute or loose entry is read from its `/.claude/` on."""
    pats, loose = owned_patterns(files)
    pats = [p.lower() for p in pats]
    for raw in loose:  # "D:/repo/.claude/hooks/x.py", which owned_patterns keeps as free text
        low = raw.strip().strip("`'\"").replace("\\", "/").lower()
        i = low.find("/.claude/")
        if i >= 0 or low.endswith("/.claude"):
            pats.append(low[i + 1:].rstrip("/") if i >= 0 else ".claude")
    hooks = prof().root / ".claude" / "hooks"
    real = sorted(".claude/hooks/" + f.relative_to(hooks).as_posix().lower()
                  for f in (hooks.rglob("*") if hooks.is_dir() else []) if f.is_file())
    named = []
    for p in pats:  # the file a glob names, its wildcards filled in: `.claude/*/guard.py` probes hooks/guard.py
        last = re.sub(r"\[[^\]]*\]", "x", p.rsplit("/", 1)[-1]).replace("*", "probe").replace("?", "x")
        if last and last not in (".", ".."):
            named.append(".claude/hooks/" + last)
    hits = []
    for h in HARNESS_PATHS:
        probes = [h + "probe.py", *real, *named] if h.endswith("/") else [h]
        if any(owns(pats, pr) for pr in probes) or (h.endswith("/") and any(p.startswith(h) for p in pats)):
            hits.append(h.rstrip("/"))
    return hits


def harness_warnings(files, kind):
    """A TEMP badge whose --files names .claude/hooks/ or .claude/settings.json. Such a change needs the user's
    approval typed in the employee's own session, and a temp has no box the user types in. A warning, not a refusal:
    the temp may still draft the change as a patch."""
    hits = harness_hits(files) if str(kind).upper() == "TEMP" else []
    if not hits:
        return []
    return [f"--files names {', '.join(hits)} on a TEMP badge: a harness-config change needs the user's approval "
            "typed in the employee's own session, which a temp lacks. The brief tells it to " + HARNESS_BRIEF
            + "; hire a session (a bench) for the commit"]


class FilesRefused(Refused):
    """A --files pattern under a folder that does not exist (exit 2, not 3)."""
    code = 2


def spaced_paths(files):
    """The entries of a --files text that read as several paths with spaces between them ("src/a.py src/b.py"):
    the list is separated by commas, and such an entry is free text to the hand-in check, which then checks no
    file against it."""
    out = []
    text = re.sub(r"\s\([^)]*\)", "", files or "")
    for raw in [p.strip() for p in re.split(r"[,;](?![^{]*\})", text) if p.strip()]:
        words = raw.strip("`'\"").split()
        if len(words) > 1 and all(re.search(r"[/*]|\.\w+$", w) for w in words):
            out.append(raw)
    return out


def unchecked_files(files, base=None):
    """The entries of a --files text the hand-in check cannot check a file against (owned_patterns' second list)."""
    return owned_patterns(files, Path(base) if base else main_checkout())[1]


def refuse_bad_files(files, force):
    """hire and amend refuse a pattern whose folder is missing, and an entry that reads as several paths separated
    by spaces, unless --force-files (a folder the job creates; a file name that holds a space)."""
    bad = files_warnings(files)
    bad += [f"--files entry {e!r} reads as several paths with spaces between them: separate them with commas "
            f"({', '.join(e.split())}), or the hand-in check can check no file against it" for e in spaced_paths(files)]
    if bad and not force:
        raise FilesRefused("; ".join(bad) + ". Fix the list, or pass --force-files if it is meant (a folder the job "
                           "creates, a name that holds a space)")
    return bad


def unchecked_note(files):
    """One line for hire and amend when a --files list holds entries handin cannot check, or None."""
    loose = unchecked_files(files)
    if not loose:
        return None
    pats = owned_patterns(files, main_checkout())[0]
    return (f"handin cannot check a file against {'; '.join(repr(x) for x in loose)} (free text, or a name that is "
            "not a path here)" + ("" if pats else ": the badge has no checkable file list at all, so handin will check no "
                                  "changed file against it") + ". Name paths or globs for every file the job may change")


def next_id(roster, prefix, floor=0):
    """The next id for a prefix, past every badge of it on the roster and past `floor` (a number used elsewhere)."""
    n = 1 + max([floor, *(int(b.split("-")[1]) for b in roster["badges"] if b.startswith(prefix + "-"))])
    return f"{prefix}-{n}" if prefix in ("MGR", "FDR", "GM") else f"{prefix}-{n:02d}"


def mint(d, key, roster, *, prefix, name, role, kind, state, now, slot=None, id_floor=0, **extra):
    shift_id, _ = shift_facts(state)
    slot = slot or slot_at(rota_slots(state), now)[0]
    bid = next_id(roster, prefix, id_floor)
    fields = {"ID": bid, "NAME": token(name, 20), "ROLE": role, "KIND": kind, "SHIFT": token(shift_id, 24),
              "SLOT": token(slot, 8), "ISSUED": str(int(now))}
    rec = {"id": bid, "line": make_line(key, fields), "name": name, "role": role, "kind": kind,
           "shift": shift_id, "slot": slot, "issued": now, "session": None, "revoked": None, **extra}
    roster["badges"][bid] = rec
    return rec


def manager_of(d, key, roster, line, c):
    rec = verify_line(key, roster, line)
    if rec["role"] == "FOUNDER":
        raise Refused(f"{rec['id']} is the founder's badge: the founder does not hire, assign, amend or end a shift. "
                      f"That is the manager's ({roster.get('manager') or 'none appointed'}); give --by its line")
    if rec["role"] == "GM":
        raise Refused(f"{rec['id']} is the G.M.'s badge: the G.M. does not hire, assign, amend or end a shift, and directs "
                      f"no crew. That is the manager's ({roster.get('manager') or 'none appointed'}); the G.M. tells the "
                      "manager, who gives --by its own line")
    if rec["role"] != "MANAGER" or rec["id"] != roster.get("manager"):
        raise Refused(f"{rec['id']} is not the current manager ({roster.get('manager') or 'none appointed'})")
    me = next(b for b in c["badges"] if b["id"] == rec["id"])
    if not me["on"]:
        raise Refused(f"manager {rec['id']} is not clocked in")
    return rec


def cmd_found(a, d, now):
    """Mint the one founder badge. The founder writes the roadmap and the profile and audits the work; it is outside
    the headcount and hires no one, so its badge is only a clock: in, progress, out."""
    key = load_key(d)
    state = read_state()
    with locked(d):
        roster = read_roster(d)
        c = crew(d, now)
        old = next((b for b in c["badges"] if b["id"] == roster.get("founder")), None)
        if old and old["on"] and not a.relieve:
            raise Refused(f"{old['id']} ({old['name']}) is the founder and on the clock, heard {hhmm(old['heard'], now)}. "
                          "There is one founder: ask the user before relieving it (found --relieve).")
        taken = holders(c, a.session, (old["id"],) if old else ())
        if taken:
            raise Refused(f"session {a.session} already holds {taken[0]['id']} ({taken[0]['name']}); one badge per session")
        if old and old["on"]:
            append_event(d, {"at": now, "id": old["id"], "ev": "out", "result": "relieved",
                             "note": f"relieved by a new founder badge ({a.name})"})
        if old:
            roster["badges"][old["id"]]["revoked"] = now
            roster["badges"][old["id"]]["revoked_why"] = f"a new founder badge was minted ({a.name})"
        rec = mint(d, key, roster, prefix="FDR", name=a.name, role="FOUNDER", kind="SESSION", state=state, now=now,
                   job="found the project: the roadmap, the profile, audits, pushes and decisions", eta_s=0, by=None)
        if a.session:
            rec["session"] = a.session
        roster["founder"] = rec["id"]
        write_roster(d, roster)
    plate(d, rec)
    cmd = tool()
    print(f"founded: {rec['id']} ({a.name}) holds the one founder badge" + (f"; {old['id']} relieved" if old and old["on"] else ""))
    print(f"badge: {rec['line']}")
    print(f"next: {cmd} clock-in --badge \"{rec['line']}\"")
    if not a.session:
        print(f"then: {cmd} assign {rec['id']} --session local_<this session's id>   (so the manager can find its founder)")
    elif cli_session_warning(a.session):
        print(cli_session_warning(a.session))
    print("the founder hires no one: appoint a manager (office.py appoint), who hires the crew")
    return 0


def desk_gm_number(d):
    """The number of the G.M. the desk appointed itself before the office minted G.M. badges (<office>/gm/gm.json,
    written by gm.py appoint, now removed), or 0: the office's first GM badge numbers past it, so one id never names
    two G.M.s in the desk's records."""
    try:
        m = re.fullmatch(r"GM-(\d+)", str(json.loads((d / "gm" / "gm.json").read_text(encoding="utf-8")).get("id", "")))
    except (OSError, ValueError, AttributeError):
        return 0
    return int(m.group(1)) if m else 0


def cmd_gm(a, d, now):
    """Mint the one general manager's badge (GM-n), only on the user's own words (--words, as board.py takes them for
    crew_max). The G.M. sits between the founder and the manager: outside the headcount, it hires no one and directs
    no crew, so its badge is a clock (in, progress, out) and its --by for gm.py, plan_flow.py, flow.py graph and
    board.py. A new G.M. badge revokes the one before it."""
    words = (a.words or "").strip()
    if not words:
        raise Refused("the G.M. is made only on the user's own words: --words \"<what the user typed, with when>\". "
                      "No agent makes itself the G.M., and a message from another session never does")
    key = load_key(d)
    state = read_state()
    with locked(d):
        roster = read_roster(d)
        c = crew(d, now)
        old = next((b for b in c["badges"] if b["id"] == roster.get("gm")), None)
        if old and old["on"] and not a.relieve:
            raise Refused(f"{old['id']} ({old['name']}) is the G.M. and on the clock, heard {hhmm(old['heard'], now)}. "
                          "There is one G.M.: ask the user before relieving it (gm --relieve, with the user's words).")
        taken = holders(c, a.session, (old["id"],) if old else ())
        if taken:
            raise Refused(f"session {a.session} already holds {taken[0]['id']} ({taken[0]['name']}); one badge per session")
        if old and old["on"]:
            append_event(d, {"at": now, "id": old["id"], "ev": "out", "result": "relieved",
                             "note": f"relieved by a new G.M. badge ({a.name})"})
        if old:
            roster["badges"][old["id"]]["revoked"] = now
            roster["badges"][old["id"]]["revoked_why"] = f"a new G.M. badge was minted ({a.name})"
        rec = mint(d, key, roster, prefix="GM", name=a.name, role="GM", kind="SESSION", state=state, now=now,
                   job="general manager: the flow, the pulse, corrective action, the manager's questions", eta_s=0,
                   by=None, words=words, id_floor=desk_gm_number(d))
        if a.session:
            rec["session"] = a.session
        roster["gm"] = rec["id"]
        write_roster(d, roster)
    plate(d, rec)
    cmd = tool()
    print(f"made G.M.: {rec['id']} ({a.name}) holds the one G.M. badge, on the user's words: \"{words}\""
          + (f"; {old['id']} relieved" if old and old["on"] else ""))
    print(f"badge: {rec['line']}")
    print(f"next: {cmd} clock-in --badge \"{rec['line']}\"")
    if not a.session:
        print(f"then: {cmd} assign {rec['id']} --session local_<this session's id>   (so the manager can find its G.M.)")
    elif cli_session_warning(a.session):
        print(cli_session_warning(a.session))
    print(f"the G.M. hires no one and directs no crew: it tells the manager. Its --by for {tool('gm.py')} is this line")
    return 0


def cmd_appoint(a, d, now):
    key = load_key(d)
    state = read_state()
    with locked(d):
        roster = read_roster(d)
        c = crew(d, now)
        old = next((b for b in c["badges"] if b["id"] == roster.get("manager")), None)
        if old and old["on"] and old["status"] == "UP" and not a.relieve:
            raise Refused(f"{old['id']} ({old['name']}) is the manager and on the clock, heard {hhmm(old['heard'], now)}. "
                          "There is one manager: ask the user before relieving it (appoint --relieve).")
        # every refusal (the slot checks below too) comes before the old manager is clocked out or revoked.
        # A manager's finish is its slot's end; appointed just before a boundary, its slot is the next one, unless
        # --this-slot keeps the current one (re-appointing this slot's manager, whose rota `ends` then still reads)
        slots = rota_slots(state)
        here = slot_at(slots, now)
        picked = {}
        if a.slot:
            # a re-badge in the last hour before a slot names that slot; its finish is that slot's end
            chosen = named_slot(slots, a.slot.lower(), now)
            if chosen is None:
                raise Refused(f"--slot {a.slot}: the rota's slots are "
                              + ", ".join(s["id"] for s in clean_slots(slots)))
            if chosen[0] != here[0] and not (chosen[1] == here[2] and here[2] - now <= SLOT_PICK_LEAD_S):
                # only the slot now, or the next one in the last hour before it starts
                raise Refused(f"--slot {a.slot}: name the slot now ({here[0]}) or, in the last "
                              f"{SLOT_PICK_LEAD_S // 60} min before it starts, the next one; the {chosen[0]} slot "
                              f"starts at {local(chosen[1]):%H:%M}")
            mslot, _, slot_end = chosen
            if chosen[0] != here[0]:
                # the badge keeps the start of the slot it named, so badge_slot and hire_slot read that slot from
                # the appointment on, not only within APPOINT_LEAD_S of its start
                picked = {"slot_start": chosen[1]}
        else:
            mslot, _, slot_end = here if a.this_slot else manager_slot(slots, now)
        taken = holders(c, a.session, (old["id"],) if old else ())
        if taken:
            raise Refused(f"session {a.session} already holds {taken[0]['id']} ({taken[0]['name']}); one badge per session")
        if old and old["on"]:
            append_event(d, {"at": now, "id": old["id"], "ev": "out", "result": "relieved",
                             "note": f"relieved by a new appointment ({a.name})"})
        if old:
            roster["badges"][old["id"]]["revoked"] = now
            roster["badges"][old["id"]]["revoked_why"] = f"a new manager was appointed ({a.name})"
        rec = mint(d, key, roster, prefix="MGR", name=a.name, role="MANAGER", kind="SESSION", state=state, now=now, slot=mslot,
                   job="manage the slot: rota, crew, checkpoints, failures, the map", eta_s=int(slot_end - now), by=None,
                   **picked)
        if a.session:
            rec["session"] = a.session
        roster["manager"] = rec["id"]
        write_roster(d, roster)
    plate(d, rec)
    cmd = tool()
    print(f"appointed {rec['id']} ({a.name}) as the one manager" + (f"; {old['id']} relieved" if old and old["on"] else ""))
    if mslot != here[0] and not a.slot:
        print(f"note: appointed for the {mslot} slot (within {APPOINT_LEAD_S // 60} min of its start); "
              f"use --this-slot to keep the {here[0]} slot")
    print(f"badge: {rec['line']}")
    print(f"next: {cmd} clock-in --badge \"{rec['line']}\"")
    if not a.session:
        print(f"then: {cmd} assign {rec['id']} --session local_<this session's id>   (so the crew can find its manager)")
    elif cli_session_warning(a.session):
        print(cli_session_warning(a.session))
    carry = [b for b in c["badges"] if b["role"] not in TOP and b["on"]]
    if carry:
        # a brief's "message your manager" goes stale at every change of manager: tell each one
        print(f"tell the crew still on the clock that {rec['id']} is the manager now (one message each):")
        for b in carry:
            print(f"    {b['id']} {b['name']}: {b.get('session') or 'no session recorded'}")
    sweeps = c["vm"]["sweeps"]
    if sweeps:
        print(f"a counted sweep or run is in the queue of {res_name()} ({', '.join(sweeps)}): it is a background job of "
              "the session that started it. Do not stop or archive that session, and change nothing in the main "
              "checkout until it ends.")
    if c["freeze"]["on"]:
        print(f"the main checkout is frozen {freeze_text(c['freeze'], now)}. Change nothing there until the run it "
              f"covers has ended and its records are committed; then lift it: {cmd} freeze off --by \"<your line>\"")
    return 0


ADR_COUNTER = "adr-next.json"  # the last decision-record number reserved at hire, in the crew office


def adr_numbers(repo, ref=None):
    """The numbers of the decision records (NNNN-<topic>.md) under the profile's paths.decisions on `ref` (the main
    branch) and on every local branch: a draft on an unmerged branch holds its number too."""
    folder = prof().rel("decisions").strip("/")
    _, out = git(["ls-tree", "--name-only", ref or main_branch(), folder + "/"], repo)
    _, drafts = git(["log", "--branches", "--diff-filter=A", "--name-only", "--format=", "--", folder], repo)
    return sorted({int(m.group(1)) for n in (out + "\n" + drafts).splitlines()
                   if (m := re.match(r"(\d{4})-", Path(n.strip()).name))})


def reserve_adr(d, repo, now, taken=None):
    """The next decision-record number past every number on the main branch and the local branches and every number
    reserved before, written to the office's one counter. The caller holds the office lock, so two hires never take
    one number. `taken` is adr_numbers(repo) read by the caller before it took the lock: git can be slow, and the
    counter alone keeps two hires apart."""
    f = d / ADR_COUNTER
    try:
        last = int(json.loads(f.read_text(encoding="utf-8")).get("last", 0)) if f.exists() else 0
    except (OSError, ValueError, AttributeError, TypeError, OverflowError) as e:  # read as 0, a reserved number would go twice
        raise Damaged(f"the decision-record counter {f.as_posix()} is damaged ({type(e).__name__}): write "
                      "{\"last\": <the highest number given out>} into it, then hire again; nothing was written") from None
    n = max([last, *(adr_numbers(repo) if taken is None else taken)]) + 1
    fp.atomic_write(f, json.dumps({"last": n, "at": now}) + "\n")
    return f"{n:04d}"


DOC_EXT = (".md", ".markdown", ".txt", ".rst", ".pdf")


def size_rows(root=None):
    """gm.py size's own rows (area, files, lines, expect, max) for the tree at `root` (default the main checkout, the
    tree a hire is made from), counted by gm.py itself, not a copy of its count; None when gm.py cannot run."""
    try:
        import gm
        return gm.size(gm.Desk(Path(root or main_checkout())))
    except Exception:
        return None


def code_hire(files):
    """True when a hire's files can add code or tests: a pattern that is not a document, or no pattern that can be
    checked (the tool cannot tell). A hire that owns only documents (.md, .txt, ...) is False."""
    pats, _ = owned_patterns(files or "")
    return not pats or any(not p.lower().endswith(DOC_EXT) for p in pats)


def size_lines(files, root=None):
    """the size figures and the room left under each `most`, as the lines `hire` prints; [] for a hire that
    owns only documents, or when gm.py's count cannot be read."""
    if not code_hire(files):
        return []
    root = Path(root or main_checkout())
    rows = size_rows(root)
    if not rows:
        return []
    _, sha = git(["rev-parse", "--short=8", "HEAD"], root, timeout=20)
    pats, _ = owned_patterns(files or "")
    lit = lambda s: re.split(r"[*?\[{]", s, maxsplit=1)[0]
    area_globs = gm_cfg_globs(root)

    def mine(r):  # an owned pattern and an area's glob share a folder
        globs = area_globs.get(r["area"]) or []
        return any(lit(p).startswith(lit(g_)) or lit(g_).startswith(lit(p)) for p in pats for g_ in globs if lit(p) and lit(g_))

    out = [f"size room as of commit {sha.strip() or '(unknown)'} in {root.as_posix()}, counted by gm.py size (builders "
           "working at once share this room):"]
    for r in rows:
        room = f"{r['max'] - r['lines']:,} left" if r.get("max") else "no most set"
        out.append(f"    {r['area']}: {r['lines']:,} lines of most {r.get('max') or 0:,} ({room})"
                   + ("  <- your files" if pats and mine(r) else ""))
    return out


LIMIT_SLACK = 20  # lines a badge may go past its brief's limit before handin calls it a PROBLEM


def parse_limit(text):
    """hire --limit "engine=120,tests=200" as {area: net lines}, or a Refused naming the bad part."""
    out = {}
    for part in [x.strip() for x in (text or "").split(",") if x.strip()]:
        m = re.fullmatch(r"([\w.-]+)\s*=\s*(\d+)", part)
        if not m:
            raise Refused(f"--limit {part!r}: write area=lines, with commas between (engine=120,tests=200)")
        out[m[1]] = int(m[2])
    return out


def limit_lines(top, base, limit, own=None):
    """(problems, facts) of the branch's net added lines (base...HEAD) in each area of its brief's limit, the
    areas' globs read from gm.py's own table at `top`. With `own` ({sha: its files}, from handin --commits) the
    sum of those commits; a merge counts only the files it settled by hand, against its first parent."""
    globs, bad, facts = gm_cfg_globs(top), [], {}
    rows = []
    if own is None:
        rc, out = git(["diff", "--numstat", "--no-renames", f"{base}...HEAD"], top)
        parts = {None: out}
    else:
        rc, parts = show_commits(top, ["--numstat"], list(own))
    if rc != 0:
        bad.append("could not check the brief's line limit: git did not count the branch's lines")
    for s, out in parts.items():
        rows += [r for r in (l.split("\t", 2) for l in out.splitlines() if l.count("\t") >= 2)
                 if rc == 0 and (s is None or r[2] in own.get(s, ()))]
    pat = lambda g: re.compile(re.escape(g).replace(r"\*\*/", "(?:.*/)?").replace(r"\*\*", ".*")
                               .replace(r"\*", "[^/]*").replace(r"\?", "[^/]") + "$")
    for area, most in limit.items():
        res = [pat(g) for g in globs.get(area, [])]
        if not res:
            bad.append(f"the brief's limit names the area {area}, which gm.py's size table does not hold")
            continue
        net = sum(int(a) - int(d) for a, d, f in rows if a.isdigit() and d.isdigit() and any(r.match(f) for r in res))
        facts[area] = f"{net:+d} of {most}"
        if net > most + LIMIT_SLACK:
            bad.append(f"{area}: {net:+d} net lines past {base}, over the brief's limit of {most} by more than "
                       f"{LIMIT_SLACK}: stop, and report to the manager before you go on")
    return bad, facts


def gm_cfg_globs(root):
    """{area: its globs} from .foundry/gm.toml at `root`, read only (gm.py's own file; never written here)."""
    try:
        import gm
        return {k: list(v.get("globs") or []) for k, v in (gm.Desk(Path(root)).cfg.get("size") or {}).items()}
    except Exception:
        return {}


def gm_unread(root=None):
    """Why no size limit can be read from the main checkout's .foundry/gm.toml when the file is there, else None: a
    limit the user set must not go away without a word because the file is damaged."""
    f = Path(root or main_checkout()) / ".foundry" / "gm.toml"
    if not f.is_file():
        return None
    try:
        import tomllib
        tomllib.loads(f.read_text(encoding="utf-8"))
    except (ImportError, OSError, ValueError) as e:  # a decode error of either kind is a ValueError
        return f"{f.as_posix()} does not read ({e})"
    return None if size_rows(root) is not None else f"gm.py cannot count the sizes in {f.as_posix()} (`{tool('gm.py')} size` says why)"


def gym_room_warning(lane, root=None):
    """for a grader hired on a lane with no file yet under the gym's lanes folder, why the gym's size budget has no
    room for it: the room left under the gym's `most` is less than the median size of the lanes already there (none
    there: no room at all); None otherwise. `hire` refuses on it, unless --size-ok gives the user's words."""
    root = Path(root or main_checkout())
    gym = gym_rel()
    lanes_dir = root / gym / "lanes"
    if (not lane or not re.fullmatch(r"[A-Za-z0-9]+", lane)
            or (lanes_dir.is_dir() and any(f.stem.split("_")[0].lower() == lane.lower() for f in lanes_dir.glob("*.py")))):
        return None
    globs = gm_cfg_globs(root)
    area = next((k for k, gl in globs.items() if any(x.startswith(gym + "/") for x in gl)), "gym" if "gym" in globs else None)
    row = next((r for r in size_rows(root) or [] if r["area"] == area), None)
    if not row or not row.get("max"):
        return None
    sizes = {}
    for f in sorted(lanes_dir.glob("*.py")) if lanes_dir.is_dir() else []:
        try:
            with open(f, encoding="utf-8", errors="replace") as fh:
                sizes[f.stem.split("_")[0].lower()] = sizes.get(f.stem.split("_")[0].lower(), 0) + sum(1 for _ in fh)
        except OSError:
            continue
    if not sizes:
        return None if row["max"] > row["lines"] else (
            f"lane {lane} is new (no file under {gym}/lanes/), and the gym has {row['lines']:,} lines of its most of "
            f"{row['max']:,}: take the limit to the user before this hire")
    v = sorted(sizes.values())
    median = v[len(v) // 2] if len(v) % 2 else (v[len(v) // 2 - 1] + v[len(v) // 2]) // 2
    room = row["max"] - row["lines"]
    if room >= median:
        return None
    return (f"lane {lane} is new (no file under {gym}/lanes/), and the gym's room is {room:,} lines under its most of "
            f"{row['max']:,} while the {len(v)} lanes there have a median size of {median:,} lines: take the limit to "
            "the user before this hire")


def lane_builder_warning(state, roster, lane):
    """A warning when no checkpoint of a grader's new lane names a current builder (a BUILDER's badge on the roster,
    not revoked; one that has clocked out still counts), or None: the counted run's record can say `independence: met`
    only against that badge's line."""
    cps = state.get("checkpoints")
    named = [str(cp.get("builder") or "").strip() for cp in (cps if isinstance(cps, list) else [])
             if isinstance(cp, dict) and cp.get("lane") == lane]
    badges = [roster["badges"].get(b) for b in named if b]
    if any(b and b.get("role") == "BUILDER" and not b.get("revoked") for b in badges):
        return None
    why = (f"has no checkpoint (board.py checkpoint add --lane {lane} ... --builder <badge id>)" if not named
           else f"has a checkpoint that names no builder (board.py checkpoint set {lane} --builder <badge id>)" if not any(named)
           else f"has a checkpoint whose builder, {', '.join(b for b in named if b)}, is no current builder's badge "
                f"(board.py checkpoint set {lane} --builder <badge id>)")
    return (f"lane {lane} {why}: until it names one, this grader cannot be shown independent of anyone, and the counted "
            "run's record cannot say `independence: met`")


# --- workflows: many agents under one badge ---

def parse_tokens(text):
    """hire --budget as a whole number of tokens: 200k, 1.5M or a plain number. A Refused names what it takes."""
    m = re.fullmatch(r"([0-9]{1,12}(?:\.[0-9]{1,6})?)\s*([km]?)", str(text or "").strip().lower())
    # exact, not a float: 2.01 * 1000 is a hair under 2010 as a float and would read as no whole number
    n = Fraction(m.group(1)) * {"": 1, "k": 10**3, "m": 10**6}[m.group(2)] if m else 0
    if n < 1 or n != int(n):
        raise Refused(f"--budget {text!r}: the tokens the run may spend, as 200k, 1.5M or a whole number")
    return int(n)


def tokens_text(n):
    """A number of tokens as a person says it: 200k, 1.5M, 950."""
    n = _num(n)
    if n is None:
        return "not known"
    for size, word in ((1e6, "M"), (1e3, "k")):
        if n >= size and n % (size / 1000) == 0:
            return f"{n / size:.6g}{word}"
    return f"{n:.0f}"


def workflow_text(b):
    """What a workflow badge was hired for, in a few words; '' for any other badge."""
    if b.get("kind") != "WORKFLOW":
        return ""
    return (f"up to {_num(b.get('agents')) or 0:g} agents at once, {_num(b.get('total')) or 0:g} in the run, "
            f"budget {tokens_text(b.get('budget'))} tokens")


def workflow_args(a, kind, role, title):
    """{agents, total, budget} of a workflow hire, {} for the other kinds. Everything a workflow hire is refused for
    that its own command line shows; workflow_refusal has the rest."""
    given = [f"--{k}" for k in ("agents", "total", "budget") if getattr(a, k, None) is not None]
    if kind != "WORKFLOW":
        if given:
            raise Refused(f"{', '.join(given)} belong{'s' if len(given) == 1 else ''} to --kind workflow: add it, or leave "
                          f"{'it' if len(given) == 1 else 'them'} out for a {kind.lower()}")
        return {}
    if role not in WORKFLOW_ROLES:
        raise Refused(f"a workflow is never hired as a {role}: " + (
            "agents of one model that agree are one opinion, not a grade. Hire the grader as its own session "
            "(--title grader --kind session --lane <lane>)" if role == "GRADER" else
            "it has no worktree and no commits. Hire each builder on a badge and files of its own (--kind session or temp); "
            "a workflow reads, as a reviewer, a scout or a triager"))
    if a.budget is None:
        raise Refused("a workflow needs --budget: the tokens the run may spend, said before it starts (--budget 200k)")
    if a.agents is None:
        raise Refused("a workflow needs --agents: how many of its agents work at once (and --total for how many in the "
                      "whole run, when that is more)")
    other = [f"--{k.replace('_', '-')}" for k in ("adr", "limit", "base_check") if getattr(a, k, None)]
    if other:
        raise Refused(f"{', '.join(other)}: for a badge that commits, and a workflow commits nothing. Leave it out, or hire "
                      "a session or a temp for the change")
    agents, total = a.agents, a.agents if a.total is None else a.total
    if agents < 1 or total < agents:
        raise Refused(f"--agents {agents} at once and --total {total} in the run: at least 1, and the total no smaller than "
                      "what runs at once")
    return {"agents": agents, "total": total, "budget": parse_tokens(a.budget)}


def workflow_refusal(run, state, c, now):
    """Why this shift takes no workflow of this size now, as one line that names the way out, or None."""
    lim, board = (lambda k: _num(prof().get("limits." + k)) or 0), tool("board.py")
    most, whole = lim("workflow_agents"), lim("workflow_total")
    going = [b for b in headcount(c) if b["kind"] == "WORKFLOW"]
    busy = sum(_num(b.get("agents")) or 0 for b in going)
    if busy + run["agents"] > most:
        return (f"{run['agents']} agent(s) at once" + (f" beside the {busy:g} of {', '.join(b['id'] for b in going)}" if busy else "")
                + f" is past the profile's limits.workflow_agents ({most:g}): ask for fewer at once with more in --total"
                + (", wait for that run to clock out" if busy else "") + ", or the user raises the limit in the profile")
    if run["total"] > whole:
        return (f"{run['total']} agents in the run is past the profile's limits.workflow_total ({whole:g}): split the job "
                "into two runs, one after the other, or the user raises the limit in the profile")
    sh = state.get("shift") if isinstance(state.get("shift"), dict) else {}
    if sh.get("workflow_ok") is not True:
        return (f"the shift {shift_facts(state)[0]} has no workflow_ok: only the user allows a workflow. Ask, then record "
                f"the answer: `{board} shift set --workflow-ok --by <your badge id> --words \"<the user's own words>\"`")
    u = usage_facts(state, now)
    if u["old"] or u["at"] > now + 3600:  # a reading dated ahead of the clock would stay fresh until its date came
        return (f"a workflow is started on a fresh reading of the week's usage, and {usage_text(u, now)}: read it in the "
                f"app and record it, `{board} usage <percent>` (no older than {USAGE_FRESH_S // 3600} hours)")
    margin = max(lim("workflow_usage_margin"), 0)  # below zero it would let a run start past the stop
    if u["stop"] is None or u["last"] >= u["stop"] - margin:
        return (f"the week's usage is too near its stop for a workflow: {usage_text(u, now)}, and the profile's "
                f"limits.workflow_usage_margin keeps {margin:g} points free. Read the job with one temp instead, or ask "
                "the user")
    return None


def workflow_brief(rec, mgr, state=None):
    """The brief of a workflow badge: for the session that starts the script, with the text every agent of it gets. What
    is the same for every run comes first and this run's own lines last."""
    p, cmd, board = prof(), tool(), tool("board.py")
    folder = f"<scratchpad>/{rec['id']}/"
    lines = [
        f"You start one workflow for {p.project}: a script that runs many agents under one badge. The badge and the job "
        "are at the end of this brief. Before the script starts, clock in with the command there.",
        "",
        "One badge, one line on the clock:",
        "- You, the session that starts the script, hold the badge: you clock in, post progress, hand in and clock out. "
        "The script's agents run no office command and no board command, and get no badge line.",
        "- Start it only where the user's own words allow a workflow and it can end inside the slot: it lives and dies with "
        "this session. If the harness refuses to start it, that is the answer: clock out as failed and tell the manager.",
        "- Write the agent count and the budget below into the script. At the budget it stops, and says what it left.",
        "",
        "What the script tells every agent (this text first and the same for all, its own question last):",
        "- Read only. A command that writes runs in a worktree of the agent's own, never in the main checkout.",
        "- Change no code, no roadmap, no road graph, no state, no gym file. Grade nothing, merge nothing, start no agent.",
        "- Return findings, each one JSON object: where (path:line, from the checkout's top), what, severity (high, med, "
        "low), mark (R when you made it happen, with the command in repro; S when you only read it; X when you looked "
        f"into it and it is not one), by (the badge id below). `{tool('findings.py')} merge` joins them.",
        "- Say what you did not look at. Nothing found is an answer; a guess is not a finding.",
        "",
        "What comes out is a finding, however many agents agree on it: never a grade and never a milestone, which moves on a "
        "counted run. Where the card below asks for GO or NO-GO, hand in the findings; the manager decides on them.",
        "",
        "The hand-in. It holds the findings, and these three lines, each on a line of its own:",
        "    Run: <the run's id, as the harness names it>",
        "    Agents: <how many ran> (<how many gave no answer, and which part each had>)",
        "    Not covered: <what nobody read or checked, and why; \"nothing\" when that is so>",
        "It has no branch and no commits, so the check reads the report only.",
        REFUSAL_LINE,
        "While a counted run is queued or a freeze is on, nothing in the main checkout may change, tracked or not.",
        f"Post progress at least every 30 min:  {cmd} progress --badge \"<the badge line>\" --pct N --eta 20m --note "
        "\"what the run is on\"",
        f"Log a hole or a failure of the process when you hit it:  {tool('journal.py')} add --badge \"<the badge line>\" "
        "--kind hole|failure|improvement --what \"...\" --fix \"<a draft fix>\"",
    ]
    known = [str(k) for k in ((state or {}).get("tooling_known") or []) if k]
    if known:
        lines.append("Known tooling bugs and their workarounds (state.tooling_known):")
        lines += [f"    - {k}" for k in known]
    lines += ["", f"This run: badge {rec['id']} ({rec['name']}, {title_text(rec)}), hired by the manager {mgr['id']}."]
    lines += card_lines(rec) + model_lines(rec) + effort_lines(rec)
    lines += [f"Agents: at most {_num(rec.get('agents')) or 0:g} at once and {_num(rec.get('total')) or 0:g} in the whole run.",
              f"Budget: {tokens_text(rec.get('budget'))} tokens for the whole run.",
              f"Job: {rec['job']}"]
    if rec.get("done_when"):
        lines.append(f"Done when: {rec['done_when']}")
    if rec.get("lane"):
        lines.append(f"Lane: {rec['lane']} (read about it; its verdict is its grader's)")
    if rec.get("files"):
        lines.append(f"Files: {rec['files']} (what the run reads, or where its report goes; no commit comes from this badge)")
    if rec.get("vmdir") == RQ:
        lines.append(f"{res_name()[:1].upper() + res_name()[1:]}: through the queue only, one job at a time for the whole run, "
                     f"`{tool('rq.py')} run --id {rec['id']} --job \"...\" --max {p.get('resource.default_max') or '30m'} -- <command>`")
    elif rec.get("vmdir"):
        lines.append(f"Seat: {p.get('resource.seat_env') or 'FOUNDRY_SEAT'}={rec['vmdir']} on {res_name()}, one command at a "
                     "time for the whole run")
    lines += [f"Approximate time: {ago(rec.get('eta_s') or 0)} from your clock-in.",
              manager_now_line(),
              "In this order:",
              f"    {board} usage <percent> --badge {rec['id']} --when before     (the week's usage, read in the app)",
              f"    {cmd} clock-in --badge \"{rec['line']}\"",
              f"    ... the script; keep each agent's answer as a file under {folder} ...",
              f"    {cmd} handin --badge \"<the badge line>\" --file {folder}report.md     (or --text \"...\")",
              f"    {board} usage <percent> --badge {rec['id']} --when after",
              f"    {cmd} clock-out --badge \"<the badge line>\" --result done|partial|failed --note \"...\"",
              "The two usage lines are the manager's to run, in the main checkout."]
    return "\n".join(lines)


RUN_LINES = (("Run", "the run's id"), ("Agents", "how many agents ran"),
             ("Not covered", "what nobody read or checked, and why (\"nothing\" when that is so)"))


def workflow_handin(rec, body, c):
    """The hand-in check of a workflow: its report, and nothing of git's. The same (problems, warnings) as
    handin_checks."""
    bad, warn = [], []
    if not body.strip():
        return ["no report: a workflow hands in its findings and what it did not cover, with --file REPORT.md or "
                "--text \"...\""], warn
    said = {}
    for name, what in RUN_LINES:
        m = re.search(rf"^[ \t\ufeff>*#_-]*{name}[*_]*\s*:[*_]*[ \t]*(\S.*)$", body, re.I | re.M)
        if m:
            said[name] = m.group(1)
        else:
            warn.append(f"the report has no line `{name}: ...` ({what})")
    ran = re.match(r"\d{1,6}", said.get("Agents", ""))
    if ran and int(ran.group()) > (_num(rec.get("total")) or 0):
        warn.append(f"{ran.group()} agents ran and the hire allowed {_num(rec.get('total')) or 0:g} in the run: say so to the "
                    "manager")
    since = next((b["in_at"] for b in c.get("badges", ()) if b["id"] == rec["id"]), None)
    left = new_leftovers(main_checkout(), since) if since else []
    if left:
        warn.append(f"{len(left)} untracked file(s) in the main checkout are newer than the run's clock-in ({', '.join(left[:6])}"
                    f"{' …' if len(left) > 6 else ''}): a workflow writes nothing there; name to the manager each one that is "
                    "the run's")
    return bad, warn


def cmd_hire(a, d, now):
    key = load_key(d)
    state = read_state()
    kind = a.kind.upper()
    cards = title_cards()
    title = (getattr(a, "title", None) or "").strip().lower()
    if title:
        # --title sets the role: the card names it
        card = cards.get(title)
        if card is None:
            raise Refused(f"title {a.title!r}: the known titles are {', '.join(sorted(cards))} (a project adds one "
                          "as [titles.<name>] with like = \"<built-in>\" in .foundry/foundry.toml)")
        if card.get("problem"):
            raise Refused(f"title {title}: its card in the profile is broken: {card['problem']}")
        role = card["role"]
        if a.role and a.role.upper() != role:
            raise Refused(f"--title {title} is a {role} card and --role says {a.role.upper()}: give --title alone, or "
                          "the title whose card has that role")
    elif a.role:
        role = a.role.upper()
        if role not in ROLES or role in TOP:
            raise Refused(f"role {a.role!r}: hire one of {', '.join(r for r in ROLES if r not in TOP)}")
        title = role.lower()  # the role's own card
        card = cards.get(title) or {}
        if card.get("problem"):
            raise Refused(f"role {a.role}: its card in the profile is broken: {card['problem']}")
    else:
        raise Refused("hire needs --role or --title")
    if kind not in KINDS:
        raise Refused(f"kind {a.kind!r}: session, temp or workflow")
    run = workflow_args(a, kind, role, title)
    if role == "GRADER" and kind != "SESSION":
        raise Refused("a GRADER is its own session: a subagent of the manager is not independent of the build")
    if card.get("kinds") and kind.lower() not in card["kinds"]:
        raise Refused(f"title {title} is hired as {' or '.join(card['kinds'])}, not as a {kind.lower()}" + (
            " (its card's `kinds` in the profile says which; the built-in reviewer, scout and triager take one)" if run else
            ": its card says independent, and a subagent of the manager is not" if card.get("independent") else ""))
    if role == "GRADER" and not a.lane:
        raise Refused("a GRADER is hired for a lane (--lane G1)")
    model = (getattr(a, "model", None) or "").strip()
    flagged = flagged_of(title)
    if flagged is not None and not (flagged["model"] or flagged["trailer"]):
        raise Refused(f"[flagged.{title}] in the profile names neither a model nor a trailer: give it `model`, "
                      "`trailer` or both, or take the table out")
    if (flagged and flagged["model"] and model and model != flagged["model"]
            and not getattr(a, "force_model", False)):
        raise Refused(f"title {title} is flagged: its work is built on {flagged['model']} ([flagged.{title}] model), "
                      f"not {model}. Drop --model, or pass --force-model if the user said so")
    shas = list(dict.fromkeys(re.findall(r"[^\s,]+", a.base_check or "")))
    if a.base_check is not None and not shas:
        raise Refused("--base-check names no commit: give one sha or more, with commas between")
    forced = refuse_bad_files(a.files, a.force_files)
    eta_s = parse_job_eta(a.eta)  # refused here, before anything is reserved
    adr_taken = adr_numbers(main_checkout()) if a.adr else None  # git, asked before the lock: it can be slow
    files = a.files or ""
    limit = parse_limit(a.limit)
    lane_filled = []
    if role == "GRADER" and a.lane:
        # a grader's files come from its lane: the contract, prereg and lane file, its LANES line, its
        # lane-inputs row and its collectors, added to what --files named. A builder on the lane gets none of them.
        have, _ = owned_patterns(files)
        lane_filled = [x for x in grader_lane_files(a.lane) if owned_patterns(x)[0][0] not in have]
        files = ", ".join(x for x in [files.strip().rstrip(",")] + lane_filled if x)
    size_ok = (a.size_ok or "").strip()
    if a.size_ok is not None and not size_ok:
        raise Refused("--size-ok is empty: give the user's own words that allow this hire, with when")
    gw = gym_room_warning(a.lane) if role == "GRADER" and a.lane else None
    if gw and not size_ok:
        raise Refused(gw + ". When the user has said to go on all the same, pass their own words with --size-ok \"...\"")
    with locked(d):
        roster = read_roster(d)
        c = crew(d, now)
        mgr = manager_of(d, key, roster, a.by, c)
        shift_id, crew_max = shift_facts(state)[0], crew_max_of(state)
        if crew_max is None:
            raise Refused(f"the shift {shift_id} has no crew_max in state.json; the manager sets the headcount per shift first")
        hc = headcount(c)
        if len(hc) >= crew_max:
            raise Refused(f"the shift {shift_id} is at its crew_max of {crew_max} "
                          f"({', '.join(b['id'] + ' ' + b['name'] for b in hc)}); clock someone out or raise crew_max with a note")
        no = workflow_refusal(run, state, c, now) if run else None
        if no:
            raise Refused(no)
        if role == "GRADER" and any(b.get("lane") == a.lane and b["role"] == "GRADER" for b in hc):
            raise Refused(f"lane {a.lane} already has a GRADER on this shift")
        seat = seat_arg(a)
        if seat and seat != RQ and any(b.get("vmdir") == seat for b in hc):
            raise Refused(f"the seat {seat} is held by another employee; one seat per employee "
                          "(a badge that queues through rq.py takes --rq, which many may share)")
        # the crew badge reads its hiring manager's own slot: the night manager appointed at 21:5x hires night crew,
        # a manager re-appointed with --this-slot keeps hiring for its slot near the boundary, and one appointed
        # with --slot hires for the slot it named from the appointment on; never a slot that has ended. A manager
        # badge with no slot recorded falls back to the clock look-ahead (hire_slot).
        hslot = hire_slot(rota_slots(state), mgr, now)
        # last of all under the lock, so a hire refused above uses no number up
        adr = {"adr": reserve_adr(d, main_checkout(), now, adr_taken)} if a.adr else {}
        # a temp (and a workflow) works in the session of the badge whose signed line hired it, as the roster holds it
        # now; never typed in. No session there: both stay empty, and the hire still goes through.
        hs = (mgr.get("session") or "") if kind in HOSTED else ""
        host = {"host_badge": mgr["id"] if hs else "", "host_session": hs} if kind in HOSTED else {}
        rec = mint(d, key, roster, prefix=PREFIX[kind], name=a.name, role=role, kind=kind,
                   state=state, now=now, slot=hslot, job=a.job, done_when=a.done_when or "", lane=a.lane or "", vmdir=seat,
                   files=files, eta_s=eta_s, by=mgr["id"], title=title,
                   **({"model": model} if model else {}), **({"base_check": shas} if shas else {}), **adr, **host,
                   **({"limit": limit} if limit else {}), **({"size_ok": size_ok} if gw else {}), **run)
        write_roster(d, roster)
    plate(d, rec)
    print(f"hired {rec['id']} {rec['name']} ({title_text(rec)}, {kind.lower()}); crew {len(hc) + 1} of {crew_max} on {shift_id}")
    m_id, m_from = model_of(rec)
    if m_id:
        print(f"  model: {m_id} ({m_from}): set the session to it before it starts"
              + ("; a temp runs on the model its Agent call names" if kind == "TEMP" else
                 "; the script's agents run on the model the script names" if run else ""))
    e_level, e_from = effort_of(rec)
    if e_level:
        print(f"  effort: {e_level} ({e_from}): " + ("ask the user to open the session at it; the tool sets none"
              if kind == "SESSION" else "pass it when you start the agent; the tool sets none"))
    if flagged and flagged["trailer"]:
        print(f"  flagged title: every commit ends with `{flagged['trailer']}` (handin checks it); its commits get an "
              "in-depth review")
    if kind == "TEMP":
        print(f"  host: {rec['id']} works in {mgr['id']}'s session {hs} (from the roster at the hire)" if hs else
              f"  ! no host: {mgr['id']} has no session in the roster, so a build by this temp cannot be graded as "
              "independent")
    if run:
        print(f"  workflow: {workflow_text(rec)}; one badge, one of crew_max. It runs in "
              + (f"{mgr['id']}'s session {hs} and ends with it" if hs else
                 f"{mgr['id']}'s session, which the roster does not know, and ends with it"))
        print(f"  its cost: `{tool('board.py')} usage <percent> --badge {rec['id']} --when before` now, and `--when after` once it "
              "has handed in")
    if rec.get("adr"):
        print(f"  ADR {rec['adr']} reserved for {rec['id']} ({(d / ADR_COUNTER).as_posix()})")
    if lane_filled:
        print(f"  lane {a.lane}: the grader's files were filled from its lane: {', '.join(lane_filled)}")
    mb = main_branch()
    rc_b, tip = git(["rev-parse", "--short=10", mb], main_checkout())
    if rc_b == 0 and tip.strip() and not run:
        print(f"  base: {mb} is at {tip.strip()} now. A worktree cut there hands in as it is; one cut from another commit "
              f"(a branch of a branch, a reviewed commit) hands in with `handin --base <that commit>`, and its brief "
              "says so")
    for w in forced:
        print(f"  ! --force-files: {w}")
    if unchecked_note(a.files) and not run:  # its hand-in checks no file
        print(f"  ! files: {unchecked_note(a.files)}")
    for w in vendored_warnings(a.files):
        print(f"  ! vendored: {w}")
    for w in report_path_warnings(a.files, a.job, a.done_when):
        print(f"  ! report path: {w}")
    for w in harness_warnings(a.files, kind):
        print(f"  ! harness config: {w}")
    for x in size_lines(files) if not run else []:
        print(f"  {x}")
    if gw:
        print(f"  ! gym room: {gw.split(': take the limit')[0]}; hired on the user's words: \"{size_ok}\"")
    elif role == "GRADER" and a.lane and (unread := gm_unread()):
        print(f"  ! gym room: not checked for lane {a.lane}: {unread}")
    elif size_ok:
        print("  --size-ok was not needed (it is for a grader's new lane that does not fit the gym's size); not kept")
    for w in overlap_warnings(rec, files, c):
        print(f"  ! overlap: {w}")
    bw = lane_builder_warning(state, roster, a.lane) if role == "GRADER" and a.lane else None
    if bw:
        print(f"  ! no builder: {bw}")
    text = brief(rec, mgr, state)
    if kind == "SESSION":
        print(f"  {write_start_here(d, rec, text)}")
        # the line just above the badge line
        print(f"  assign first: record the session (`{tool()} assign {rec['id']} --session local_...`) before you send "
              "this badge, and paste the badge line whole; a session that still holds a badge gets its next job only "
              "after it clocks out (`assign --dry-run` says first whether it may take one)")
    print(f"badge: {rec['line']}")
    print("\n--- brief (" + ("for the session that starts the script" if rec.get("kind") == "WORKFLOW" else
                            "paste into start_session's prompt or the Agent prompt") + ") ---")
    print(text)
    return 0


def start_here(d, rec):
    """The file a session's brief is written to, so the user who opens the session pastes one line."""
    return Path(d) / "briefs" / f"{rec['id']}-start-here.md"


def write_start_here(d, rec, text):
    """Write the start-here file and return the line `hire` prints of it. Its first line names the project folder: a
    session opened in the parent folder loads none of the project's skills or settings. The badge is minted by now,
    so a file that cannot be written is said, and the hire stands."""
    f, root = start_here(d, rec), main_checkout().as_posix()
    try:
        fp.atomic_write(f, f"Project folder: {root} (open the session in this folder, not in the one above it)\n\n{text}\n")
    except OSError as e:
        return f"! start here: {f.as_posix()} could not be written ({e}); paste the brief below instead"
    return (f"start here: {f.as_posix()} (the brief below as a file; add your context to it, and a session the user opens in "
            f"{root} needs one line: \"Read {f.as_posix()} and do it.\")")


def manager_now_line():
    """The manager and its session as the roster has them when the brief is printed, not the id the hiring manager
    pasted at hire, which goes stale at the next change of manager."""
    try:
        roster = read_roster(office_dir())
    except (OSError, ValueError):
        roster = {}
    mid = roster.get("manager")
    m = (roster.get("badges") or {}).get(mid) if mid else None
    now = now_ts()
    when = hhmm(now)
    if not m:
        return f"Manager at {when} (this print): none appointed in the roster; check office.py roster before you message one."
    # the roster keeps the last appointed manager after it clocks out, so say its status
    try:
        status = next((b["status"] for b in crew(office_dir(), now)["badges"] if b["id"] == m["id"]), "unknown")
    except (OSError, ValueError, KeyError):
        status = "unknown"
    if status in ("OUT", "REVOKED"):
        return (f"Manager at {when} (this print, from the roster): none on the clock; the last appointed, {m['id']} "
                f"{m.get('name', '')} (session {m.get('session') or 'not recorded'}), is {status}. Check office.py roster "
                "for the manager on the clock before you message one.")
    return (f"Manager at {when} (this print, from the roster): {m['id']} {m.get('name', '')} ({status}), session "
            f"{m.get('session') or 'not recorded'}. A session id pasted with this brief may be older: check office.py roster "
            "before you message the manager.")


def branch_line():
    """The brief's one branch line."""
    p = prof()
    mb, pre = main_branch(), str(p.get("git.branch_prefix", "claude/"))
    wts = str(p.get("git.worktrees") or "").replace("\\", "/")
    # with no git.worktrees the command puts the worktree at ../<job>; the text says so
    where = ("" if wts else " The profile names no git.worktrees, so that command puts the worktree in ../<job>, a "
             "folder beside the main checkout, not inside it.")
    return (f"Branch: if your session starts in its own worktree{' (under ' + wts + ')' if wts else ''}, work on that "
            f"branch and report its name (a new one fast-forwarded to {mb} first; a fix round keeps its branch as it "
            f"is). Otherwise (a temp or a bench in the main checkout) make a worktree of your own for {pre}<job>, cut "
            f"from {mb} or from the sha the brief names (`git worktree add -b {pre}<job> {wts or '..'}/<job> {mb}`), "
            f"work only there, and leave the main checkout on {mb}: never switch its branch.{where} Never commit on "
            f"{mb}. `office.py me` prints the branch you are on.")


def base_check_lines(shas):
    """where each commit of hire's --base-check stands against main_branch(), the branch the worktree is cut
    from, read when the brief is printed. Only merge-base's exit 0 says present. rev-parse exits 1 for a commit git does
    not know; any other failure is NOT CHECKED. rev-parse also takes a branch or tag with a hex name: its sha gives it away."""
    mb, top, out, dead = main_branch(), main_checkout(), [], False

    def ask(*args):  # after the first timeout (None) git is asked nothing more
        nonlocal dead
        rc, said = (None, "") if dead else git(args, top, timeout=10)
        dead = dead or rc is None
        return rc, said.strip()
    for s in shas:
        rc, sha = ask("rev-parse", "-q", "--verify", s + "^{commit}") if re.fullmatch(r"[0-9a-fA-F]{4,64}", s) else (1, "")
        if rc == 1 or rc == 0 and not sha.startswith(s.lower()):
            out.append(f"{s}: UNKNOWN, git finds no one commit with this sha. Ask the manager for the right sha before you start.")
            continue
        rc = ask("merge-base", "--is-ancestor", sha, mb)[0] if rc == 0 else None
        if rc == 0:
            out.append(f"{s}: on {mb}.")
        elif rc == 1:
            rc, refs = ask("for-each-ref", "--contains", sha, "--format=%(refname:short)", "refs/heads", "refs/remotes")
            refs = refs.split()
            more = f" and {len(refs) - 5} more" if len(refs) > 5 else ""
            held = "held by " + (', '.join(refs[:5]) + more or 'no branch') if rc == 0 else "its branches NOT CHECKED, git failed"
            out.append(f"{s}: MISSING from {mb}; {held}. Merge {s} into your "
                       "branch first, before any other work.")
        else:
            out.append(f"{s}: NOT CHECKED, git could not compare it with {mb}. Check it yourself before you start.")
    return [f"Base check against the main branch {mb} as it was at {hhmm(now_ts())} (this print); your own worktree may "
            "differ:"] + [f"    - {x}" for x in out] if out else []


def scratch_line(rec):
    """the brief's one scratch line. Temps are subagents and share their session's scratchpad, so two temps
    writing loose there overwrite each other's files; a folder per badge id keeps them apart (.foundry/rules.md)."""
    where = ("the scratch folder your session gives you, which other temps share" if rec.get("kind") == "TEMP"
             else "your session's own scratchpad")
    return (f"Scratch: keep every scratch file in a folder of its own named for your badge id, under {where} "
            f"(<scratchpad>/{rec['id']}/), never loose and never in another badge's folder.")


def named_main_branch():
    """The shift's branch as the profile's file (or FOUNDRY_MAIN_BRANCH) names it; '' when neither names one. Unlike
    main_branch() it does not fall back to "main": branch_warning cannot know the shift's branch then. An
    empty or blank FOUNDRY_MAIN_BRANCH counts as unset, so the profile's file still names the branch."""
    env = env_main_branch()
    if env:
        return env
    f = prof().file
    if not f:
        return ""
    try:
        import tomllib
        with open(f, "rb") as fh:
            v = tomllib.load(fh).get("main_branch")
    except (OSError, ValueError):
        return ""
    return v.strip() if isinstance(v, str) else ""


@contextlib.contextmanager
def env_without(keys):
    """the environment without the variables named, put back as they were on the way out, even when the body
    raises (the selftest runs some of its git calls without the GIT_* variables)."""
    saved = {k: os.environ.pop(k) for k in keys if k in os.environ}
    try:
        yield saved
    finally:
        for k in keys:
            os.environ.pop(k, None)
        os.environ.update(saved)


def branch_warning(root=None, shift=None):
    """a plain warning when the main checkout's branch is not the shift's branch (the profile's main_branch),
    naming both; None when they are equal or the branch cannot be read. It reads git only: it changes nothing and
    switches nothing. Silent when the profile names no main_branch (it cannot know the shift's branch);
    an unborn branch is named (symbolic-ref reads it before any commit); a detached HEAD is said as such."""
    shift = shift or named_main_branch()
    if not shift:
        return None
    root = Path(root) if root else main_checkout()
    rc, out = git(["symbolic-ref", "--short", "-q", "HEAD"], root, timeout=20)
    here = out.strip() if rc == 0 else ""
    detached = False
    if not here:  # detached (symbolic-ref exits 1), or not a repository (both fail: None)
        rc, out = git(["rev-parse", "--abbrev-ref", "HEAD"], root, timeout=20)
        here = out.strip() if rc == 0 else ""
        detached = here == "HEAD"
    if not here or (here == shift and not detached):
        return None
    if detached:
        return (f"WARNING: the main checkout ({root.as_posix()}) is on a detached HEAD (no branch), not the shift's "
                f"branch {shift}. A commit made there now belongs to no branch. Nothing was changed or switched: ask "
                f"the session that left it there to switch it back to {shift}, and work on other branches in "
                "worktrees of their own.")
    return (f"WARNING: the main checkout ({root.as_posix()}) is on {here}, not the shift's branch {shift}. A commit "
            f"made there now lands on {here}. Nothing was changed or switched: ask the session that switched it to "
            f"switch it back to {shift}, and work on other branches in worktrees of their own.")


JOURNAL_LINE = ("The journal is `journal.py add` (and `mine`) for you, nothing else: plan, carry, ready, approve and set "
                "are the manager's, and journal.py refuses them to you. Draft any plan text in your report, and the "
                "manager enters it.")
# The Foundry tools that have a selftest: a brief whose files touch one names it.
FOUNDRY_TOOLS = ("office.py", "rq.py", "board.py", "journal.py", "flow.py", "plan_flow.py", "lanes_for.py",
                 "foundry_profile.py", "gm.py")


def gym_rel():
    return prof().rel("gym").strip("/")


def no_selftest(path):
    """Files no selftest reads (docs, a gym contract): a brief that owns only these gets no selftest to run."""
    return bool(re.search(r"\.md$", path)) or path.startswith(gym_rel() + "/contracts/")


def lane_files(lane):
    """The lane's files, <gym>/lanes/<lane>_*.py (or <lane>.py), repo-relative; none when the gym folder is missing."""
    if not lane or not re.fullmatch(r"[A-Za-z0-9]+", lane):
        return []
    p = prof()
    lanes = p.gym("lanes")
    if not lanes.is_dir():
        return []
    return sorted(f.relative_to(p.root).as_posix() for f in
                  (list(lanes.glob(f"{lane.lower()}_*.py")) + list(lanes.glob(f"{lane.lower()}.py"))))


def lane_selftests(lane):
    """The lane files that run their own selftest when started with no argument: those that define `selftest` and have
    an `if __name__ == "__main__"` block. A file without the block defines its functions and exits 0, which reads as a
    pass; its selftest runs only inside the gym's own selftest (measure.selftest). A file with the block and no
    selftest is another program, such as the lane's collector."""
    out = []
    for rel in lane_files(lane):
        try:
            text = (prof().root / rel).read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if (re.search(r"^if __name__ == [\"']__main__[\"']\s*:", text, re.M)
                and re.search(r"^def selftest\s*\(", text, re.M)):
            out.append(rel)
    return out


def lane_table_rel():
    """The lane-inputs table lanes_for.py reads, repo-relative: <gym>/lane-inputs.toml."""
    return gym_rel() + "/lane-inputs.toml"


def lane_rows(root=None):
    """{lane: [paths]} from the gym's lane-inputs table ({} when it is missing or does not parse)."""
    try:
        import tomllib
        doc = tomllib.loads(((Path(root) if root else prof().root) / lane_table_rel()).read_text(encoding="utf-8"))
    except (ImportError, OSError, ValueError):
        return {}
    lanes = doc.get("lanes") if isinstance(doc.get("lanes"), dict) else {}
    return {str(k): [str(x) for x in (v.get("paths") or []) if isinstance(x, str)]
            for k, v in lanes.items() if isinstance(v, dict)}


def lane_collectors(lane, root=None):
    """The collectors a lane owns alone: <gym>/collect_<lane>.py and collect_<lane>_*.py (a new lane's, named by the convention, even before
    the file exists), and each <gym>/collect_*.py the lane's row in the lane-inputs table names that no other lane's row
    names. A collector several lanes share (collect_control_room.py) is no one lane's: it is left out, and the grader of
    one lane asks the manager before changing it."""
    g = gym_rel()
    rows = lane_rows(root)
    mine = [x for x in rows.get(lane, []) if re.fullmatch(re.escape(g) + r"/collect_[^/]*\.py", x)]
    alone = [x for x in mine if not any(x in v for k, v in rows.items() if k != lane)]
    # collect_<lane>.py and collect_<lane>_*.py, never collect_<lane>*.py, which would give GX1's grader
    # GX10's collector
    own = [f"{g}/collect_{lane.lower()}.py", f"{g}/collect_{lane.lower()}_*.py"]
    return own + sorted(x for x in alone if not owns(own, x))


def grader_lane_files(lane, root=None):
    """The files a grader hired with --lane owns, as --files text entries (each note in brackets is stripped by
    owned_patterns): the lane's contract, prereg and lane file, its line in run.py's LANES, its row in the lane-inputs
    table, and its collectors. Patterns, not a listing, so a new lane's files are owned before they exist. Empty for a
    lane name that is not a plain word."""
    if not lane or not re.fullmatch(r"[A-Za-z0-9]+", lane):
        return []
    g, lo = gym_rel(), lane.lower()
    return ([f"{g}/contracts/{lane}-*", f"{g}/prereg/{lane}.json", f"{g}/lanes/{lo}_*.py", f"{g}/lanes/{lo}.py",
             f"{g}/run.py (its {lane} line in LANES only)", f"{lane_table_rel()} (its [lanes.{lane}] row only)"]
            + lane_collectors(lane, root))


def grader_walls(lane, root=None):
    """The lane's grader files that a builder or fixer hired on the same lane is refused at hand-in, whatever its
    badge's files say: all of grader_lane_files but the contract (the builder writes the lane's contract,
    references/builder.md) and the two shared files, which are checked line by line (lane_line_changes)."""
    shared = (gym_rel() + "/run.py", lane_table_rel())
    pats, _ = owned_patterns(", ".join(grader_lane_files(lane, root)))
    return [p for p in pats if p not in shared and "/contracts/" not in p]


def lane_line_owners(path, text):
    """For each line of a shared gym file, the lane it belongs to, or None. run.py: the lane a line gives in LANES (one
    lane per line, as run.py says). The lane-inputs table: the lane whose [lanes.<lane>] table (or a sub-table of it)
    the line lies in, header included; a line in any other table belongs to none."""
    lines = text.splitlines()
    if path.endswith("/run.py"):
        key = re.compile(r"^\s*(?:LANES\s*=\s*\{)?\s*[\"']([A-Za-z0-9]+)[\"']\s*:")
        return [(key.match(l).group(1) if key.match(l) else None) for l in lines]
    out, cur = [], None
    for l in lines:
        m = re.match(r"^\s*\[+\s*([^\]]+?)\s*\]+", l)
        if m:
            parts = m.group(1).replace('"', "").replace("'", "").split(".")
            cur = parts[1].strip() if len(parts) > 1 and parts[0].strip() == "lanes" else None
        out.append(cur)
    return out


def lane_line_changes(top, b, path, lane):
    """(the lane's own lines, other lines) that the branch at `top` changed in a shared gym file (run.py, the
    lane-inputs table) since it forked from `b`. A blank or bracket-only line, and a line removed and added again
    in the same lane's line or table with only a trailing comma or brace changed (a new last entry in LANES), count as
    neither. A line removed from one lane's table and added in another's counts on both sides (two lanes'
    rows swapped, or a row moved into another lane's table). (None, None) when git cannot say."""
    rc, mb = git(["merge-base", b, "HEAD"], top)
    if rc != 0 or not mb.split():
        return None, None
    mb = mb.split()[0]
    rc, diff = git(["diff", "-U0", "--no-renames", "--no-color", mb, "HEAD", "--", path], top)
    if rc != 0:
        return None, None

    def text(rev):
        rc_, out = git(["show", f"{rev}:{path}"], top)
        return out if rc_ == 0 else ""

    old_s, new_s = lane_line_owners(path, text(mb)), lane_line_owners(path, text("HEAD"))
    removed, added, o, n = [], [], 0, 0
    for l in diff.splitlines():
        m = re.match(r"^@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@", l)
        if m:
            o, n = int(m.group(1)), int(m.group(2))
        elif l.startswith("-") and not l.startswith("---"):
            removed.append((l[1:], old_s[o - 1] if 0 < o <= len(old_s) else None))
            o += 1
        elif l.startswith("+") and not l.startswith("+++"):
            added.append((l[1:], new_s[n - 1] if 0 < n <= len(new_s) else None))
            n += 1

    def norm(s):
        return s.strip().rstrip(",}] \t")

    # a line cancels against its twin on the other side only within the same lane's line or table, one for one
    gone = [(norm(t), who) for t, who in removed]
    come = [(norm(t), who) for t, who in added]
    mine, other = [], []
    for side, rows, opp in (("-", removed, list(come)), ("+", added, list(gone))):
        for t, who in rows:
            k = norm(t)
            if not k.strip("{}[]"):
                continue
            if (k, who) in opp:
                opp.remove((k, who))
                continue
            (mine if who == lane else other).append(f"{side}{t.strip()}")
    return mine, other


def tools_touched(pats):
    """The Foundry tools (repo paths) a list of owned patterns covers."""
    rel = prof().rel("tools").strip("/")
    return [f"{rel}/{n}" for n in FOUNDRY_TOOLS if owns(pats, f"{rel}/{n}")]


def tests_lines(rec):
    """The brief's Tests line: the lane's own selftest, the selftest of each Foundry tool the badge's files touch, and
    the gym's selftest (measure.selftest) when a lane is named."""
    p = prof()
    pats, _ = owned_patterns(rec.get("files", ""))
    if pats and all(no_selftest(x) for x in pats):
        return ["Tests: none. Every file you own is docs or a gym contract, which no selftest reads: run none, and say "
                "so in the hand-in."]
    lane = rec.get("lane") or ""
    gym_cmd = str(p.get("measure.selftest") or "").strip() if lane else ""
    own = lane_selftests(lane)
    quiet = [f for f in lane_files(lane) if f not in own]
    steps, note = [], ""
    if own:
        steps.append("the lane's own selftest, " + ", ".join(f"`{p.py} {f}`" for f in own))
    elif quiet:  # started alone it exits 0 and prints nothing, which is no pass
        note = (f" {lane}'s lane file ({', '.join(quiet)}) has no `__main__` block that runs a selftest, so "
                "started alone it tests nothing: its selftest runs only inside the gym's own selftest.")
    tools = tools_touched(pats)
    if tools:
        steps.append("the selftest of each crew tool you touch, " + ", ".join(f"`{p.py} {t} selftest`" for t in tools))
    if gym_cmd:
        steps.append(f"the gym's own selftest, `{gym_cmd}` (every lane's verdict selftest; if it takes over 2 minutes, "
                     "run it in the background and wait for its notice)")
    proj_cmd = str(p.get("commands.test") or "").strip()
    if proj_cmd:  # the project's own test command, named once in the profile so every brief carries it
        steps.insert(0, f"the project's tests, `{proj_cmd}`")
    head = ("Tests, run in your worktree: " + "; then ".join(steps) + "." if steps else
            "Tests, run in your worktree: the brief names no crew tool or gym selftest for these files.")
    return [head + note + " Run your job's own tests too, and name each test and its result in the hand-in. Never run "
            "`board.py check` or `board.py build` in the main checkout."]


def files_in_order(files):
    """A badge's --files text with its entries sorted, so two briefs built from one state are the same text. A comma
    inside a note in brackets or a {a,b} group parts no entries. Text with free words in it is left as it was written:
    its order may be a sentence's."""
    if owned_patterns(files)[1]:
        return files
    parts, depth = [""], 0
    for ch in files:
        depth = max(0, depth + (ch in "({") - (ch in ")}"))
        if ch in ",;" and not depth:
            parts.append("")
        else:
            parts[-1] += ch
    return ", ".join(sorted(x.strip() for x in parts if x.strip()))


def brief(rec, mgr, state=None):
    """The brief a hire prints. What is the same for every hire of a title comes first, so two briefs of one title
    share their opening (a cached prefix is reused only up to the first text that differs). The lines of the badge
    itself come last, from `Your badge:` on: a line that names the badge, its job, its files or the time of the print
    goes into `own`, never into `lines`."""
    if rec.get("kind") == "WORKFLOW":
        return workflow_brief(rec, mgr, state)
    p = prof()
    cmd = tool()
    res = res_name()
    lines = [
        f"You are a {p.project} employee, title {title_text(rec)}. Clocking in comes before any other work: first invoke "
        f"the {p.skill('employee')} skill and follow it, then run the clock-in command printed under `Your badge:` near "
        "the end of this brief. It holds your signed badge line, which every command below takes where it says "
        "<your badge line>. Your job, your files and your time are there too: read to the end before you start.",
        "",
    ]
    lines += card_lines(rec)
    models = model_lines(rec)
    own_model = models[:1] if rec.get("model") else []  # hire --model names it for this badge, not for the title
    lines += models[len(own_model):]
    lines += effort_lines(rec)
    lines += [
        "Post progress at each step and at least every 30 min:",
        f"    {cmd} progress --badge \"<your badge line>\" --pct N --eta 40m --note \"what you are on\"",
        f"Report every failure for the manager's list:  {cmd} fail --badge \"<your badge line>\" --what \"...\" [--lane L --run-id R --verdict V]",
        f"When the job ends:  {cmd} clock-out --badge \"<your badge line>\" --result done|partial|failed|handed-off --note \"...\" --commits a,b",
    ]
    if has_resource():
        lines.append(
            f"Every command on {res} goes through its queue (rq.py run), a workaround included, one job at a time "
            "under your badge: the queue refuses a second `run` under an id that waits or holds a seat, so a second "
            "job can neither replace the first's entry nor be freed by its release. Run the job in the background and "
            "end your turn: its end wakes you, and the roster shows your queue place meanwhile, so post progress when "
            "something changes, not to say you still wait. Waiting on another badge's queued job, post once with "
            "--waiting-on <that badge>.")
    if rec.get("role") == "GRADER" and has_resource():
        lines.append("Waiting on a queued run (the builder's dev run, the manager's counted run): post `progress "
                     "--waiting-on <its badge or queue id>` now, as soon as you wait, not later; until you do, the roster "
                     "counts you STALE.")
    lines += [
        "Post a run folder with progress --run <folder>: it lies in your worktree, not in the main checkout.",
        f"Your record at any time (this brief, amendments, the manager{', your place in the queue' if has_resource() else ''}):  "
        f"{cmd} me --badge \"<your badge line>\"",
        "Log a hole, a failure of the process or an improvement in the crew skill, its tools or this brief when you hit it, "
        f"not only at the end:  {tool('journal.py')} add --badge \"<your badge line>\" "
        "--kind hole|failure|improvement --what \"...\" --fix \"<a draft fix>\"  (no run outcome or verdict in it)",
        JOURNAL_LINE,
        branch_line(),
        f"Before you clock out, in your worktree:  {cmd} handin --badge \"<your badge line>\" [--file <your report> | "
        "--text \"<your report>\" if you cannot write a file]",
        "At the end: hand in, clock out, message the manager, and stop. Never clear yourself (auto mode refuses it): "
        "the manager retitles a bench and the user /clears it.",
        REFUSAL_LINE,
    ]
    if has_resource():
        lines.append("While a counted sweep or run is queued or running (the roster says COUNTED SWEEP or run), commit "
                     "nothing in the main checkout, not even a report: commit in your own worktree.")
    else:
        lines.append(f"While a counted run is going (you see it as FREEZE in `{cmd} me`), commit nothing in the main "
                     "checkout, not even a report: commit in your own worktree.")
    lines += [
        f"You never hire, start sessions, appoint, promote, or edit {p.rel('state')} or the map.",
        "If blocked, message the manager on the clock, not the session that started you: managers change every slot, and",
        f"    {cmd} roster      names the current one and its session.",
    ]
    if rec.get("kind") == "TEMP":
        lines += [
            "Your hand-back ends your run, so send it only after handin and clock-out have printed OK (handin: READY, unless "
            "you clock out partial, failed or handed-off; with no commits, clock-out alone) and no background command of yours is alive.",
            # never the main checkout's office, which an isolated temp cannot write
            f"A private finding (one that must not be committed) goes in your own worktree's "
            f"{p.rel('office').strip('/')}/private/; name its path first in your final message, and the "
            "manager copies it to the main checkout before your worktree is removed."]
    known = sorted(str(k) for k in ((state or {}).get("tooling_known") or []) if k)
    if known:
        lines.append("Known tooling bugs and their workarounds (state.tooling_known):")
        lines += [f"    - {k}" for k in known]

    own = [
        "",
        f"Your badge: {rec['id']} ({rec['name']}, {title_text(rec)}), hired by the manager {mgr['id']}. Clock in with it "
        "before any other work:",
        f"    {cmd} clock-in --badge \"{rec['line']}\"",
        "",
        f"Job: {rec['job']}",
    ]
    if rec.get("done_when"):
        own.append(f"Done when: {rec['done_when']}")
    own += own_model
    if rec.get("lane"):
        extra = ""
        if rec["role"] == "GRADER":
            owned = [str(x) for x in (p.get("measure.grader_owned") or [])]
            blind = [str(x) for x in (p.get("measure.grader_no_read", []) or [])]
            extra = (f" (you are its independent grader: the {p.skill('gym')} skill applies"
                     + (f"; never open {' or '.join(blind)}" if blind else "")
                     + (f"; you own only {', '.join(owned)}" if owned else "")
                     + (f"; {gym_rel()}/run.py and {lane_table_rel()} are shared by every lane: change only your "
                        f"lane's line and row, and ask the manager before any other (handin warns on a line of "
                        f"another lane's); a collector several lanes share is on no lane's badge: the manager adds it "
                        f"to yours (office.py amend) when the job needs it" if grader_lane_files(rec["lane"]) else "")
                     + ")")
        own.append(f"Lane: {rec['lane']}" + extra)
    if rec.get("files"):
        own.append(f"Files you own: {files_in_order(rec['files'])} (touch nothing else; git add -- <paths> only; {push_text()})")
        hits = vendored_hits(rec["files"])  # the employee reads it too
        if hits:
            own.append(f"Vendored, never edited in place: {', '.join(sorted(hits))}. Leave it unless the job says you "
                       "re-vendor it (copy the new version in whole); ask the manager if unsure")
        if harness_warnings(rec["files"], rec.get("kind", "")):
            own.append(f"Harness config ({', '.join(harness_hits(rec['files']))}): its change needs the user's approval "
                       f"typed in your own session, which a temp lacks: {HARNESS_BRIEF}.")
    if has_resource():
        seat_env = str(p.get("resource.seat_env") or "FOUNDRY_SEAT")
        if rec.get("vmdir") == RQ:
            own.append(f"{res[:1].upper() + res[1:]}: through the queue only, `{tool('rq.py')} run --id {rec['id']} "
                       f"--job \"...\" --max {p.get('resource.default_max') or '30m'} -- <command>` "
                       f"(it picks the seat and sets {seat_env}); never set {seat_env} by hand")
        elif rec.get("vmdir"):
            own.append(f"Seat: {seat_env}={rec['vmdir']} on {res} is yours alone; never two commands at once in it")
    if rec.get("limit"):  # a field handin reads, not prose
        own.append("Line limit (net lines added past your base, by gm.py size area): "
                   + ", ".join(f"{k} {v}" for k, v in sorted(rec["limit"].items())) + f". `handin` counts them; more than "
                   f"{LIMIT_SLACK} over is a PROBLEM: stop there and report to the manager before you go on.")
    own += base_check_lines(rec.get("base_check") or [])
    own.append(scratch_line(rec))
    if rec.get("adr"):
        own.append(f"Your ADR number: {rec['adr']}, reserved for you at hire ({p.rel('decisions').strip('/')}/"
                   f"{rec['adr']}-<topic>.md). Cite other drafts by file name, never by a number they took on their "
                   "own branch.")
    own += tests_lines(rec)
    own += [
        f"Approximate time: {ago(rec.get('eta_s') or 0)} from your clock-in.",
        manager_now_line(),
    ]
    return "\n".join(lines + own)


def cli_session_warning(session):
    """A warning when `session` is local_ plus this process's CLAUDE_CODE_SESSION_ID: that is the CLI's
    own id, not the desktop app's session id, so a message sent to it reaches no one. None otherwise."""
    cli = os.environ.get("CLAUDE_CODE_SESSION_ID", "").strip()
    if session and cli and session.strip() in (cli, "local_" + cli):
        return (f"warning: --session {session} is this process's CLAUDE_CODE_SESSION_ID, the CLI's id, not the app's "
                "session id; messages to it reach no one. Take the id from get_session \"self\" (its local_… id) and "
                "run office.py assign <id> --session local_… again.")
    return None


def cmd_assign(a, d, now):
    warn = cli_session_warning(a.session)
    if warn:
        print(warn)
    with locked(d):
        roster = read_roster(d)
        rec = roster["badges"].get(a.id)
        if not rec:
            raise Refused(f"no badge {a.id}")
        if rec["kind"] == "WORKFLOW":
            raise Refused(f"{a.id} is a workflow: it has no session of its own and runs in its host's ({host_words(rec)}). For a "
                          "run in another session, hire that session (--kind session) for the job")
        c = crew(d, now)
        by = None
        if getattr(a, "by", None):  # optional: when given, it is the manager's line, never a founder's
            by = manager_of(d, load_key(d), roster, a.by, c)["id"]
        live = {b["id"]: b for b in holders(c, a.session, (a.id,))}
        held = [b for b in roster["badges"].values() if b["id"] != a.id and b.get("session") == a.session]
        why = None
        for b in held:
            if b["id"] in live:
                why = f"session {a.session} already holds {b['id']} ({b['name']}); one badge per session"
            elif rec["role"] == "GRADER" and b["role"] in ("BUILDER", "MANAGER") and (b.get("lane") in ("", rec.get("lane"))):
                why = f"session {a.session} built as {b['id']}; it cannot grade lane {rec.get('lane')}"
            if why:
                break
        gone = retired_sessions(read_events(d)).get(a.session)  # an archived session takes no new badge
        if gone and not why:
            why = (f"session {a.session} was archived when {gone.get('for')} retired (recorded by {gone['id']} at "
                   f"{hhmm(gone['at'], now)}): an archived session takes no new badge; give {a.id} a fresh session")
        if a.dry_run:
            # what the session has held, so a grader's bench is picked before the hire, not after
            print(f"session {a.session} has held {len(held)} badge(s)" + (":" if held else ""))
            for b in held:
                print(f"    {b['id']} {b['name']} {b['role'].lower()}" + (f" lane {b['lane']}" if b.get("lane") else "")
                      + (" (on the clock)" if b["id"] in live else ""))
            built = sorted({b.get("lane") or "(no lane: counts for every lane)" for b in held
                            if b["role"] in ("BUILDER", "MANAGER")})
            print("built: " + (", ".join(built) if built else "nothing"))
            print(f"dry run: assign {a.id} would be " + (f"refused: {why}" if why else "taken") + "; nothing written")
            return 3 if why else 0
        if why:
            raise Refused(why)
        old, rec["session"] = rec.get("session"), a.session
        write_roster(d, roster)
        # the time clock keeps each change of a badge's session, so host --backfill can show a session at a hire
        # (logged under the manager's id when --by is given, else "office": never as the badge being heard)
        append_event(d, {"at": now, "id": by or "office", "ev": "assign", "for": a.id, "old": old, "new": a.session})
    print(f"{a.id} is session {a.session}")
    return 0


def cmd_amend(a, d, now):
    """The manager widens or rewords a badge's job mid-shift: the roster record changes and the time clock
    keeps what it was. The event is logged under the manager's id, so it does not count as the employee being heard."""
    limit = parse_limit(a.limit)
    eta_s = parse_job_eta(a.eta) if a.eta else None  # every argument is read before the lock is taken
    if not (a.job or a.add_files or a.set_files or a.done_when or a.eta or a.seat or a.rq or limit):
        raise Refused("amend needs at least one of --job, --add-files, --set-files, --done-when, --eta, --seat, --rq, --limit")
    if a.add_files and a.set_files:
        raise Refused("--add-files widens, --set-files replaces: give one")
    forced = refuse_bad_files(a.add_files or a.set_files, a.force_files)
    key = load_key(d)
    with locked(d):
        roster = read_roster(d)
        c = crew(d, now)
        mgr = manager_of(d, key, roster, a.by, c)
        rec = roster["badges"].get(a.id)
        if not rec or rec["role"] in TOP:
            raise Refused(f"no employee badge {a.id}")
        me = next(b for b in c["badges"] if b["id"] == a.id)
        if me["result"] in CLOSED and not me["on"]:  # a closed badge never clocks in again to read the amend
            raise Refused(f"{a.id} clocked out as {me['result']}: that badge is closed and cannot clock in again, so an "
                          f"amend would reach no one. {CLOSED_REMEDY[None]}, with a new brief for the new work")
        if rec.get("revoked") or me["status"] in ("OUT", "REVOKED"):
            raise Refused(f"{a.id} is clocked out; hire again instead of amending")
        if limit and rec["kind"] == "WORKFLOW":
            raise Refused(f"--limit: {a.id} is a workflow and commits nothing, so there are no lines to count. Leave it out")
        handed = [e for e in read_events(d) if e["id"] == a.id and e["ev"] == "handin" and e.get("ok")
                  and e["at"] >= (me["in_at"] or 0) and e["at"] <= now]
        was = {}
        if a.job:
            was["job"], rec["job"] = rec.get("job", ""), a.job
        if limit:  # the areas named change; the others keep their limit
            was["limit"], rec["limit"] = rec.get("limit") or {}, {**(rec.get("limit") or {}), **limit}
        if a.done_when:
            was["done_when"], rec["done_when"] = rec.get("done_when", ""), a.done_when
        if a.add_files:
            was["files"] = rec.get("files", "")
            rec["files"] = ", ".join(x for x in (rec.get("files", ""), a.add_files) if x)
        if a.set_files:  # a wrong pattern is dropped, not only joined by the right one
            was["files"], rec["files"] = rec.get("files", ""), a.set_files
        if a.eta:
            was["eta_s"], rec["eta_s"] = rec.get("eta_s", 0), eta_s
        seat = seat_arg(a)
        if seat:
            if seat != RQ and any(b.get("vmdir") == seat and b["id"] != a.id for b in headcount(c)):
                raise Refused(f"the seat {seat} is held by another employee; one seat per employee")
            was["vmdir"], rec["vmdir"] = rec.get("vmdir", ""), seat
        append_event(d, {"at": now, "id": mgr["id"], "ev": "amend", "for": a.id, "was": was,
                         "now": {k: rec[k] for k in was}})
        write_roster(d, roster)
    print(f"{a.id} amended by {mgr['id']}: {', '.join(was)}")
    for k in was:
        print(f"    {k}: {rec[k]}")
    if handed:
        print(f"  ! {a.id} handed in at {hhmm(handed[-1]['at'], now)}: if it clocks out as done before it reads this, "
              "the badge closes and the new work needs a new hire")
    for w in vendored_warnings(a.add_files or a.set_files):
        print(f"  ! vendored: {w}")
    for w in forced:
        print(f"  ! --force-files: {w}")
    if (a.add_files or a.set_files) and rec["kind"] != "WORKFLOW" and unchecked_note(rec.get("files", "")):
        print(f"  ! files: {unchecked_note(rec.get('files', ''))}")
    if a.job or a.done_when or a.add_files or a.set_files:  # the amended brief against the amended files
        for w in report_path_warnings(rec.get("files", ""), rec.get("job", ""), rec.get("done_when", "")):
            print(f"  ! report path: {w}")
    if a.add_files or a.set_files:  # the amended files on a temp badge
        for w in harness_warnings(rec.get("files", ""), rec.get("kind", "")):
            print(f"  ! harness config: {w}")
        for w in overlap_warnings(rec, a.add_files or a.set_files, c):
            print(f"  ! overlap: {w}")
    if start_here(d, rec).is_file():
        print(f"  {start_here(d, rec).as_posix()} still holds the brief as it was at the hire: change it by hand if no session "
              "has read it yet")
    if rec["kind"] == "WORKFLOW":
        print(f"  ! agents already running have the old text: this reaches {a.id} only if its script has not started. Its "
              f"agents and budget stay as hired ({workflow_text(rec)}); for others, clock it out and hire again")
    else:
        print(f"tell {a.id} ({rec.get('session') or 'no session recorded'}) by message: the badge line is unchanged")
    print_brief(rec, mgr)
    return 0


def print_brief(rec, mgr):
    """The badge line and the brief as `hire` printed it, from the roster record as it is now."""
    print(f"badge: {rec['line']}")
    print("\n--- brief (" + ("for the session that starts the script" if rec.get("kind") == "WORKFLOW" else
                            "paste into start_session's prompt or the Agent prompt") + ") ---")
    print(brief(rec, {"id": rec.get("by") or mgr["id"]}, safe_state()[0]))


def cmd_brief(a, d, now):
    """The manager reprints a badge's line and full brief, for a bench re-badge or a refused
    start_session, instead of rebuilding it by hand. Read-only."""
    key = load_key(d)
    roster = read_roster(d)
    mgr = manager_of(d, key, roster, a.by, crew(d, now))
    rec = roster["badges"].get(a.id)
    if not rec or rec["role"] in TOP:
        raise Refused(f"no employee badge {a.id}")
    if rec.get("revoked"):
        print(f"note: {a.id} is revoked; hire again for new work")
    print_brief(rec, mgr)
    return 0


def cmd_clock_in(a, d, now):
    key = load_key(d)
    with locked(d):
        roster = read_roster(d)
        rec = verify_line(key, roster, a.badge)
        me = next(b for b in crew(d, now)["badges"] if b["id"] == rec["id"])
        if me["on"]:
            raise Refused(f"{rec['id']} is already on the clock (in at {hhmm(me['in_at'], now)})")
        if me["result"] in CLOSED:  # a finished job's badge stays closed; partial or failed can come back
            raise Refused(f"{rec['id']} clocked out as {me['result']}: that badge is closed and cannot clock in again. "
                          + CLOSED_REMEDY.get(rec["role"], CLOSED_REMEDY[None]))
        append_event(d, {"at": now, "id": rec["id"], "ev": "in"})
    print(f"{rec['id']} {rec['name']} clocked in at {hhmm(now, now)}"
          + ("" if rec["role"] in SOLO else f"; approximate finish {hhmm(sane_time(now + (rec.get('eta_s') or 0)), now)}"))
    return 0


def punch(a, d, now, ev, **fields):
    key = load_key(d)
    with locked(d):
        roster = read_roster(d)
        rec = verify_line(key, roster, a.badge)
        e = append_event(d, {"at": now, "id": rec["id"], "ev": ev, **{k: v for k, v in fields.items() if v not in (None, "", [])}})
    return rec, e


def cmd_progress(a, d, now):
    if not 0 <= a.pct <= 100:
        raise Refused("--pct is 0 to 100")
    eta = parse_eta(a.eta, now) if a.eta else None
    wait_on = (a.waiting_on or "").strip() or None
    if wait_on and not re.fullmatch(r"[A-Za-z0-9._-]+", wait_on):
        raise Refused("--waiting-on is one badge id or queue id (EMP-07, MGR-3-counted)")
    run = None
    if a.run:  # a run folder lies in its builder's worktree; the roster carries its absolute path
        p = Path(a.run).expanduser()
        p = p if p.is_absolute() else Path.cwd() / p
        if not p.is_dir():
            raise Refused(f"--run {a.run!r}: no such folder ({p.as_posix()}); give the run folder itself, from your worktree")
        run = p.resolve().as_posix()
    rec, _ = punch(a, d, now, "progress", pct=a.pct, eta=eta, note=a.note, waiting_on=wait_on, run=run)
    print(f"{rec['id']} at {a.pct}%" + (f", approximate finish {hhmm(eta, now)}" if eta else "") +
          (f"; waits on {wait_on}: not STALE or OVERDUE while its job holds a seat or waits in the queue "
           "(post again without --waiting-on when the wait ends)" if wait_on else "") +
          (f"; run folder on the roster: {run}" if run else ""))
    return 0


def git(args, cwd=None, timeout=60):
    """(exit code, stdout) of a git command; (None, '') when git itself cannot run."""
    try:
        # quotePath off: a non-ASCII path comes back as itself, not as octal escapes
        r = subprocess.run(["git", "-c", "core.quotePath=false", *args], cwd=str(cwd) if cwd else None, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=timeout)
    except (OSError, subprocess.SubprocessError):
        return None, ""
    return r.returncode, r.stdout


def show_commits(top, args, shas):
    """(exit code, {sha: what `git show` prints for it}), from one git for up to 400 of them (a command line has a
    limit). It is `git show`, never `git log`: log prints nothing for a merge, and show prints what a merge changed
    against both its parents, which is how a walled file edited inside a merge is seen. Each commit's part follows
    a word only this call can know, so no file name or message passes for one."""
    shas, got = list(dict.fromkeys(shas)), {}
    mark = f"commit-{secrets.token_hex(12)}-"
    form = f"--format=tformat:{mark}%H" + ("%n%B" if "-s" in args else "")
    for i in range(0, len(shas), 400):
        some = shas[i:i + 400]
        rc, out = git(["show", "--no-renames", *args, form, *some, "--"], top, timeout=60 + len(some))
        if rc != 0:
            return rc, {}
        n = len(some[0])  # a full sha: 40 digits, or 64 in a sha256 repository
        got.update({part[:n]: part[n:] for part in out.split(mark)[1:]})
    return 0, got


_FOLD = {}


def path_fold(top):
    """The function that makes two spellings of one path equal in the checkout at `top`: os.path.normcase and lower
    case where the file system does not tell Gym/Prereg from gym/prereg (found once per checkout: are the repo's
    .git and .GIT the same path?), else the path as it is. Paths here use /, as git prints them."""
    key = str(top)
    if key not in _FOLD:
        try:
            a = Path(top) / ".git"
            _FOLD[key] = bool(a.exists() and (Path(top) / ".GIT").exists() and os.path.samefile(a, Path(top) / ".GIT"))
        except OSError:
            _FOLD[key] = False
    if _FOLD[key]:
        return lambda p: os.path.normcase(str(p)).replace("\\", "/").lower()
    return lambda p: str(p)


def owned_patterns(files, base=None):
    """A badge's --files text as (patterns that can be checked, entries that cannot): free text ("the review file
    only") and absolute paths are not patterns, as in files_warnings. A bare word ("none", "tests") is free text
    too, unless `base` holds a file or folder of that name ("docs", "Makefile")."""
    pats, loose = [], []
    text = re.sub(r"\s\([^)]*\)", "", files or "")  # "docs/x.md (new, see {a,b})": the note goes first
    for raw in [p.strip() for p in re.split(r"[,;](?![^{]*\})", text) if p.strip()]:  # not inside {a,b}
        pat = raw.strip("`'\"").replace("\\", "/")
        pat = pat[2:] if pat.startswith("./") else pat
        bare = not re.search(r"[/.*]", pat)
        if (not pat or re.search(r"\s", pat) or pat.startswith("/") or re.match(r"^[A-Za-z]:", pat)
                or (bare and not (base and (Path(base) / pat).exists()))):
            loose.append(raw)
            continue
        todo = [pat]
        while todo:  # {a,b}, which fnmatch does not know, one group at a time
            p = todo.pop(0)
            m = re.search(r"\{([^{}]*)\}", p)
            if m:
                todo += [p[:m.start()] + alt.strip() + p[m.end():] for alt in m.group(1).split(",")]
            else:
                pats.append(p.rstrip("/"))
    return pats, loose


def owns(pats, path):
    """Does a list of owned patterns cover a repo path? A pattern is a file, a folder (everything under it) or a
    glob, where * and ** both cross folders, and `**/` also matches no folder at all (`.claude/**/*.json`
    owns `.claude/settings.json`)."""
    import fnmatch

    def zero_folder(p):  # the pattern with every subset of its `**/` removed
        out, todo = [], [p]
        while todo:
            q = todo.pop()
            if q in out:
                continue
            out.append(q)
            i = q.find("**/")
            while i >= 0:
                todo.append(q[:i] + q[i + 3:])
                i = q.find("**/", i + 1)
        return out

    for p0 in pats:
        for p in zero_folder(p0):
            if path == p or path.startswith(p + "/") or fnmatch.fnmatchcase(path, p.replace("**", "*")):
                return True
            if p.endswith("/**") and path.startswith(p[:-3].rstrip("/") + "/"):
                return True
    return False


def pattern_tokens(p):
    """A pattern of owns() as the steps of a small automaton: ("lit", c), ("set", "[ab]"), ("any",) for `?`,
    ("star",) for * and **, which both cross folders, and ("skip", 3), which may jump over the two steps that follow:
    `**/` is anything up to a slash, or nothing."""
    out, i = [], 0
    while i < len(p):
        if p.startswith("**/", i):
            out += [("skip", 3), ("star",), ("lit", "/")]
            i += 3
        elif p[i] == "*":
            out.append(("star",))
            i += 1
        elif p[i] == "?":
            out.append(("any",))
            i += 1
        else:
            j = i + 1 + p.startswith("!", i + 1)
            end = p.find("]", j + 1) if p[i] == "[" else -1  # a "]" that comes first is one of the set, as in fnmatch
            out.append(("set", p[i:end + 1]) if end > 0 else ("lit", p[i]))
            i = end + 1 if end > 0 else i + 1
    return out


def tokens_meet(a, b):
    """Is there one path that both token lists match? A walk over the pairs of places in the two, no file system: a
    pair is reached when some text leads to both places. A path has no empty part, so no slash follows a slash, starts
    the text or ends it."""
    import fnmatch

    def takes(t, c):
        return t[0] in ("star", "any") or (t[1] == c if t[0] == "lit" else fnmatch.fnmatchcase(c, t[1]))

    def other(x, y):  # one character that is no slash and that both take
        near = {chr(ord(c) + k) for t in (x, y) if len(t) > 1 for c in t[1] for k in (-1, 0, 1) if 0 < ord(c) + k < 0x110000}
        return any(takes(x, c) and takes(y, c) for c in near | {"a", "~"} if c != "/")

    todo, seen, met = [(0, 0, True)], set(), {}
    while todo:
        at = i, j, slash = todo.pop()
        if at in seen:
            continue
        seen.add(at)
        if i == len(a) and j == len(b) and not slash:
            return True
        x, y = a[i] if i < len(a) else None, b[j] if j < len(b) else None
        if x and x[0] in ("skip", "star"):
            todo += [(i + 1, j, slash)] + ([(i + x[1], j, slash)] if x[0] == "skip" else [])
        if y and y[0] in ("skip", "star"):
            todo += [(i, j + 1, slash)] + ([(i, j + y[1], slash)] if y[0] == "skip" else [])
        if not x or not y or "skip" in (x[0], y[0]):
            continue
        to = (i + (x[0] != "star"), j + (y[0] != "star"))
        if not slash and takes(x, "/") and takes(y, "/"):
            todo.append((*to, True))
        if (x, y) not in met:
            met[x, y] = other(x, y)
        if met[x, y]:
            todo.append((*to, False))
    return False


def patterns_overlap(a, b):
    """Can one file be under both patterns, by the rules of owns()? A pattern with no wildcard is a path and everything
    under it; one with a wildcard is what the wildcard matches."""
    plain = [p.removesuffix("/**") for p in (a, b)]
    for x, y in (plain, plain[::-1]):  # by their text first: a folder may be named "[id]", which owns() takes as it is
        if not re.search(r"[*?]", x) and (y + "/").startswith(x + "/"):
            return True
    fixed = [re.split(r"[*?\[]", p, maxsplit=1)[0] for p in (a, b)]
    if not (fixed[0].startswith(fixed[1]) or fixed[1].startswith(fixed[0])):
        return False  # most pairs: they differ before the first wildcard

    def forms(p):
        bare = p.replace("**/", "")  # `**/docs` owns docs and, as a plain path, everything under it
        lit = [("lit", c) for c in bare]
        return ([] if re.search(r"[*?\[]", bare) else [lit, lit + [("lit", "/"), ("star",)]]) + ([pattern_tokens(p)] if p != bare
                or re.search(r"[*?\[]", p) else [])

    return any(tokens_meet(x, y) for x in forms(a) for y in forms(b))


def overlap_warnings(rec, files, c):
    """One line for each badge on the clock (hired and not in yet counts) whose checkable patterns can cover a file
    that `files`, this badge's new ones, cover too. A warning: a reviewer reads what a builder owns. Left out: two readers'
    patterns in the reviews and research folders, unless both name the one same file, and the two gym files that every
    grader holds for its lane's own lines (handin reads those line by line), and a workflow, which commits nothing."""
    if rec["kind"] == "WORKFLOW":
        return []
    base = main_checkout()
    fold, p = path_fold(base), prof()
    readers = ("REVIEWER", "SCOUT")
    reports = [fold(p.rel(k).strip("/")) for k in ("reviews", "research")]
    shared = [fold(x) for x in (gym_rel() + "/run.py", lane_table_rel())]
    mine = list(dict.fromkeys(owned_patterns(files, base)[0]))
    out = []

    def by_design(b, x, y):
        if rec["role"] == "GRADER" == b["role"]:
            return x == y and x in shared
        return (rec["role"] in readers and b["role"] in readers and any((x + "/").startswith(r + "/") and (y + "/").startswith(r + "/")
                for r in reports) and not (x == y and re.search(r"\.\w+$", x)))

    for b in headcount(c):
        if b["id"] == rec["id"] or b["kind"] == "WORKFLOW":
            continue
        hits = [(x, y) for y in dict.fromkeys(owned_patterns(b.get("files", ""), base)[0]) for x in mine
                if patterns_overlap(fold(x), fold(y)) and not by_design(b, fold(x), fold(y))]
        if hits:
            out.append(f"{b['id']} {b['name']} ({title_text(b)}) is on the clock with "
                       + ", ".join(y if x == y else f"{y} (here: {x})" for x, y in hits[:4])
                       + (f" and {len(hits) - 4} more" if len(hits) > 4 else "") + ": both can pass their own hand-in. Split "
                       "the files, or say in both briefs which lands first")
    return out


# `git … config … user.name <value>` or `--unset user.name`: a write. A read (--get, --list, -l, --show-*, no value,
# or only a redirect after the key) is not. A text match cannot be sure, so a hit in a diff is a warning to read
# the line; the shared config actually holding user.* is the problem.
GIT_CONFIG_WRITE = re.compile(
    r"\bgit\b[^\n|;&]*?\bconfig\b(?:(?!--get|--list|--show|\s-l\b)[^\n|;&])*?"
    r"(?:--unset(?:-all)?[\"',\s]+[\"']?user\.(?:name|email)\b|\buser\.(?:name|email)[\"']?[\s,]+(?!\d?>)[\"'\w$])")


def git_bytes(args, cwd=None, timeout=60):
    """(exit code, stdout bytes) of a git command, for file contents hashed as they are; (None, b'') when git cannot run."""
    try:
        r = subprocess.run(["git", *args], cwd=str(cwd) if cwd else None, capture_output=True, timeout=timeout)
    except (OSError, subprocess.SubprocessError):
        return None, b""
    return r.returncode, r.stdout


def lf_sha256(data):
    """The prereg pins' rule: sha256 of the bytes with CRLF read as LF."""
    return hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()


def project_handin_check(top, changed):
    """The project's own hand-in check as (problem, warning, fact), each a text or None. The profile names it:
    measure.handin_check is a command line, run in the worktree when the branch changes a file that matches a glob in
    measure.handin_check_paths (a size audit after a change to shipped code, say). Both empty: skipped, nothing
    said. A problem when it exits non-zero; a warning that names it when it is configured and did not run."""
    p = prof()
    cmd = str(p.get("measure.handin_check", "") or "").strip()
    if not cmd:
        return None, None, None
    globs = p.get("measure.handin_check_paths", []) or []
    globs = [str(g).replace("\\", "/").strip().rstrip("/") for g in (globs if isinstance(globs, list) else [globs])
             if str(g).strip()]
    hit = [f for f in changed if owns(globs, f)]
    if not hit:
        why = ("measure.handin_check_paths names no path" if not globs else
               "no file your commits change matches measure.handin_check_paths")
        return None, (f"the project's hand-in check (`{cmd}`) was not run: {why}. If your change needs it, run it "
                      "yourself and give its result in the hand-in"), "not run"
    what = hit[0] + (f" and {len(hit) - 1} more" if len(hit) > 1 else "")
    try:
        limit = float(p.get("measure.handin_check_timeout_s", 900))
    except (TypeError, ValueError):
        limit = 900.0
    try:
        r = run_tree(cmd, top, limit)
    except subprocess.TimeoutExpired:
        return None, (f"the project's hand-in check (`{cmd}`) was not run to its end: no answer in {int(limit)} s. You "
                      f"changed {what}: run it yourself and give its result in the hand-in"), "not finished"
    except (OSError, subprocess.SubprocessError) as e:
        return None, (f"the project's hand-in check (`{cmd}`) was not run: it could not start ({type(e).__name__}). You "
                      f"changed {what}: run it yourself and give its result in the hand-in"), "not run"
    if r.returncode != 0:
        tail = " | ".join([l.strip() for l in (r.stdout + "\n" + r.stderr).splitlines() if l.strip()][-3:])[:300]
        return (f"the project's hand-in check (`{cmd}`, run because you changed {what}) exited {r.returncode}"
                + (f": {tail}" if tail else "") + ". Fix what it names and run handin again; if the brief says the "
                "manager runs it, say that in the hand-in instead"), None, f"exit {r.returncode}"
    return None, None, "passed"


def run_tree(cmd, cwd, limit):
    """Run a shell command line with a time limit that holds for everything it starts: at the limit the whole
    process tree is ended (its process group; on Windows `taskkill /T`), not the shell alone, which would leave
    its children running and, on Windows, the wait for their output open. Returns a CompletedProcess."""
    more = {"start_new_session": True} if os.name != "nt" else {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP}
    proc = subprocess.Popen(cmd, shell=True, cwd=str(cwd), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                            encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL, **more)
    try:
        out, err = proc.communicate(timeout=limit)
    except subprocess.TimeoutExpired:
        try:
            if os.name == "nt":
                subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True, timeout=30)
            else:
                import signal
                os.killpg(proc.pid, signal.SIGKILL)
        except (OSError, subprocess.SubprocessError):
            proc.kill()
        try:
            proc.communicate(timeout=10)
        except (subprocess.TimeoutExpired, OSError, ValueError):
            pass
        raise
    return subprocess.CompletedProcess(cmd, proc.returncode, out, err)


def prereg_pins(doc):
    """(contract path, every sha256 it was pinned by with the latest last, the commits named for it) from one prereg's
    JSON, or None when it pins no contract. Prereg formats vary by lane; these are the keys read as holding a
    contract's sha256 or commit:
      the contract:   contract (or contract_file) .sha256/.commit, contract_history[].sha256/.commit,
                      top-level contract_sha256/contract_commit, pinned.contract_sha256[_after_aN]
      each amendment: contract_sha256/contract_commit, contract.sha256/.commit, pinned_changes.contract/.contract_commit,
                      contract_pinned.sha256/.commit/.commits, contract_amendment_adopted.commit,
                      contract_amendments_adopted[].commit
      older pins:     contract_sha256_before, replaces_contract_sha256, contract_pinned.was, pinned.contract_sha256_before_a1
    The latest pin is the last of: contract_history, the contract block, the pinned block, then each amendment in
    order; an older pin never counts as the latest."""
    if not isinstance(doc, dict):
        return None
    c = doc.get("contract") if isinstance(doc.get("contract"), dict) else doc.get("contract_file")
    if not isinstance(c, dict) or not isinstance(c.get("path"), str):
        return None
    pins, older, commits = [], [], []

    def sha(v, into):
        if isinstance(v, str) and re.fullmatch(r"[0-9a-f]{64}", v.strip()):
            into.append(v.strip())

    def cm(v):
        if isinstance(v, list):
            for x in v:
                cm(x)
        elif isinstance(v, str):
            m = re.match(r"([0-9a-f]{7,40})\b", v.strip())
            if m:
                commits.append(m.group(1))

    def blk(b, into=pins):
        if isinstance(b, dict):
            sha(b.get("sha256"), into)
            cm(b.get("commit"))
            cm(b.get("commits"))

    for h in doc.get("contract_history") or []:  # the texts read before the one the prereg pins
        blk(h)
    blk(c)
    sha(doc.get("contract_sha256"), pins)
    cm(doc.get("contract_commit"))
    pd = doc.get("pinned") if isinstance(doc.get("pinned"), dict) else {}
    sha(pd.get("contract_sha256_before_a1"), older)
    for k in sorted((k for k in pd if re.fullmatch(r"contract_sha256_after_a\d+", k)), key=lambda k: int(k.rsplit("a", 1)[1])):
        sha(pd[k], pins)
    sha(pd.get("contract_sha256"), pins)
    for am in doc.get("amendments") or []:
        if not isinstance(am, dict):
            continue
        sha(am.get("contract_sha256_before"), older)
        sha(am.get("replaces_contract_sha256"), older)
        cp = am.get("contract_pinned")
        if isinstance(cp, dict):
            sha(cp.get("was"), older)
        sha(am.get("contract_sha256"), pins)
        cm(am.get("contract_commit"))
        blk(am.get("contract"))
        blk(cp)
        pc = am.get("pinned_changes")
        if isinstance(pc, dict):
            sha(pc.get("contract"), pins)
            cm(pc.get("contract_commit"))
        ad = am.get("contract_amendment_adopted")
        cm(ad.get("commit") if isinstance(ad, dict) else None)
        for ad in am.get("contract_amendments_adopted") or []:
            cm(ad.get("commit") if isinstance(ad, dict) else None)
    latest = pins[-1:] if pins else older[-1:]
    every = [s for s in dict.fromkeys(older + pins) if s not in latest] + latest
    return c["path"].replace("\\", "/"), every, list(dict.fromkeys(commits))


def pinned_warnings(top, base, changed, head="HEAD"):
    """What a branch does to a contract or prereg that `base`'s <gym>/prereg pins: a pinned contract changed
    to text no pin holds, or to an older pin; one dropped; a commit a prereg names dropped from the branch (reset or
    rebased away); a pinned prereg's contract block or earlier amendments rewritten. Warnings, not problems: the
    manager decides. `head` is the branch tip to check (HEAD; a ref name reads another branch, read-only)."""
    out = []
    _, ls = git(["ls-tree", "--name-only", base, gym_rel() + "/prereg/"], top)
    _, mine = git(["log", "--format=%H%x09%s", f"{base}..{head}"], top)
    titles = {}  # a branch commit's title -> its short sha: a named commit rebased away has a copy with its title
    for row in mine.splitlines():
        sha_, _, title = row.partition("\t")
        titles.setdefault(title.strip(), sha_[:8])
    mine = {row.partition("\t")[0] for row in mine.splitlines() if row.strip()}
    for p in [x.strip() for x in ls.splitlines() if x.strip().endswith(".json")]:
        _, text = git(["show", f"{base}:{p}"], top)
        try:
            doc = json.loads(text)
        except ValueError:
            continue
        if not isinstance(doc, dict):
            continue
        new = None
        if p in changed:
            rc, now_text = git(["show", f"{head}:{p}"], top)
            if rc != 0:
                out.append(f"your branch removes {p}, a prereg {base} has pinned: a pin is never removed without the "
                           "manager's word")
            else:
                try:
                    new = json.loads(now_text)
                except ValueError:
                    new = None
                olds = doc.get("amendments") if isinstance(doc.get("amendments"), list) else []
                news = new.get("amendments") if isinstance(new, dict) and isinstance(new.get("amendments"), list) else []
                if not isinstance(new, dict) or new.get("contract") != doc.get("contract") or news[:len(olds)] != olds:
                    out.append(f"your branch rewrites what {base}'s {p} pinned (its contract block or an earlier "
                               "amendment): add a dated amendment instead, with the manager's word")
        pin = prereg_pins(doc)
        if not pin:
            continue
        path, pins, named = pin
        repin = (prereg_pins(new) or (None, [], []))[1] if new else []  # the branch's own prereg pinning it anew
        if path in changed and pins:
            rc, data = git_bytes(["show", f"{head}:{path}"], top)
            if rc != 0:
                out.append(f"your branch removes {path}, which {base}'s {p} pins by sha256: a pinned contract is never "
                           "removed without the manager's word")
            elif lf_sha256(data) not in (pins[-1], *repin[-1:]):
                old = lf_sha256(data) in pins
                out.append(f"your branch changes {path}, which {base}'s {p} pins by sha256 (latest {pins[-1][:12]}); "
                           + ("its text is an older pin's: was a pinned amendment dropped? " if old else
                              "its text matches no pin: ")
                           + "a pinned contract changes only by a new appended amendment, with the manager's word, and "
                           "the grader pins it again before counted data")
        for cm in named if mine else []:
            rc, hist = git(["rev-list", "--max-count=500", cm, f"^{base}"], top)
            hist = hist.split()
            if rc != 0 or not hist or hist[0] in mine or not (set(hist) & mine):
                continue  # unknown, on main already, held by the branch, or another branch's commit
            _, title = git(["log", "-1", "--format=%s", cm], top)
            copy = titles.get(title.strip())
            out.append(f"{base}'s {p} names commit {cm} for {path}, which shares your branch's history but is no "
                       "longer on it (" + (f"rebased: {copy} has its title; the prereg still names the old sha" if copy
                                           else "reset or rebased away?") +
                       "): restore it, or tell the manager before the hand-in")
    return out


def new_leftovers(main, since):
    """the untracked files (ignored ones aside) in the checkout `main` made after `since`, by name."""
    _, out = git(["ls-files", "--others", "--exclude-standard", "-z"], main)
    new = []
    for f in filter(None, out.split("\0")):
        try:
            st = (Path(main) / f).lstat()
            if getattr(st, "st_birthtime", st.st_ctime) >= since:
                new.append(f)
        except OSError:
            continue
    return sorted(new)


def handin_checks(rec, repo, base, commits, c, report=None):
    """The pre-hand-in checks as (problems, warnings, facts). A problem is something the manager would send back;
    a warning is something the hand-in must say."""
    bad, warn, facts = [], [], {}
    rc, top = git(["rev-parse", "--show-toplevel"], repo)
    if rc != 0:
        raise Refused(f"{repo} is not a git checkout; run handin from your own worktree")
    top = Path(top.strip())
    unchecked = []

    def failed(args, rc, what):
        line = (f"could not check {what}: `git {' '.join(args[:3])}` "
                + ("gave no answer in time or could not run" if rc is None else f"exited {rc}"))
        if line not in unchecked:
            unchecked.append(line)
            bad.append(line + ". Nothing is taken as clean that was not looked at: find out why git fails here "
                       "(`git status` in this worktree), then run handin again")

    def need(args, what):
        """git's answer, for a check that cannot be made without it. A git that fails or gives no answer in time
        is a PROBLEM that names what was not checked: a check that did not run never reads as a clean one."""
        rc, out = git(args, top)
        if rc != 0:
            failed(args, rc, what)
            return ""
        return out
    # the main checkout is the one whose git dir is the common dir; a linked worktree's is not
    _, gd = git(["rev-parse", "--path-format=absolute", "--git-dir"], top)
    _, cd = git(["rev-parse", "--path-format=absolute", "--git-common-dir"], top)
    in_main = bool(gd.strip()) and Path(gd.strip()).resolve() == Path(cd.strip()).resolve()
    _, branch = git(["rev-parse", "--abbrev-ref", "HEAD"], top)
    _, tip = git(["rev-parse", "--short=8", "HEAD"], top)
    facts.update(worktree=top.as_posix(), branch=branch.strip(), tip=tip.strip(), in_main=in_main)
    rc, _ = git(["rev-parse", "--verify", "--quiet", base + "^{commit}"], top)
    if rc != 0:
        raise Refused(f"no base {base!r} in this repo (--base names the branch you were cut from)")
    if commits:
        shas = []
        for s in commits:
            rc, full = git(["rev-parse", "--verify", "--quiet", s + "^{commit}"], top)
            if rc != 0:
                bad.append(f"commit {s} does not exist in this repo (or the short sha is ambiguous): quote a sha from "
                           "the commit's own output")
            else:
                shas.append(full.strip())
    else:
        shas = need(["rev-list", "--reverse", f"{base}..HEAD"], "which commits are yours").split()
    facts["commits"] = [s[:8] for s in shas]
    if not shas and not bad:
        warn.append(f"no commit of yours on {branch.strip()} past {base}: a report-only job names its report file in the "
                    "clock-out note; a job done in the main checkout passes --commits a,b")
    pats, loose = owned_patterns(rec.get("files", ""), top)
    # the tree: every untracked file by its own path; the report passed with --file (or --findings) is not a leftover while it is
    # untracked (an edited tracked report is); and in the main checkout, which every employee there shares, only paths
    # this badge owns are this badge's to commit.
    # every list of names is read with -z and split on NUL: git prints a name that holds a quote, a backslash or a
    # control character quoted otherwise, and a quoted name matches no wall
    st = need(["status", "--porcelain", "-z", "--no-renames", "--untracked-files=all"], "whether the tree is clean")
    rows = [(l[:2], l[3:]) for l in st.split("\0") if len(l) > 3]
    for one in [report] if isinstance(report, str) else report or []:
        try:
            rel = Path(one).resolve().relative_to(top.resolve()).as_posix()
            rows = [(code, p) for code, p in rows if not (p == rel and code == "??")]
        except ValueError:
            pass
    dirty = [p for _, p in rows]
    if in_main:
        others = [p for p in dirty if not owns(pats, p)]
        dirty = [p for p in dirty if owns(pats, p)]
        if others:
            warn.append(f"the main checkout has {len(others)} changed path(s) that are not in your files (first: "
                        f"{others[0]}): not yours to commit; tell the manager if a counted run is near")
        if check_running(top):
            warn.append(check_running(top))
    elif since := next((b["in_at"] for b in c.get("badges", ()) if b["id"] == rec.get("id")), None):
        left = new_leftovers(Path(cd.strip()).parent, since)
        if left:
            warn.append(f"{len(left)} untracked file(s) in the main checkout are newer than your clock-in ({', '.join(left[:6])}"
                        f"{' …' if len(left) > 6 else ''}): if one is yours, name it to the manager; your output goes in "
                        "your own worktree or scratch folder, by absolute path")
    if dirty:
        bad.append(f"the tree is not clean ({len(dirty)} path(s), first: {dirty[0]}): commit your files or "
                   "remove the leftovers; the manager merges commits, not a working tree")
    # the files against the badge
    def names(out):
        return [f.lstrip("\n") for f in out.split("\0") if f.strip("\n")]

    def per_commit(args, sha_list, what):
        """show_commits, as `need` asks: a git that fails, or that leaves a sha out, is a PROBLEM."""
        rc, got = show_commits(top, args, sha_list)
        lost = [s[:8] for s in sha_list if s not in got]
        if rc != 0:
            failed(["show", "--no-renames", *args], rc, what)
        elif lost:
            bad.append(f"could not check {what}: git gave no answer for {', '.join(lost[:6])}. Nothing is taken as clean "
                       "that was not looked at")
        return got

    files_of = {}  # {sha: its files}: each commit is asked for once

    def commit_files(sha_list):
        for s, out in per_commit(["--name-only", "-z"], [s for s in sha_list if s not in files_of],
                                 "the files of the commits").items():
            files_of[s] = names(out)
        return sorted({f for s in sha_list for f in files_of.get(s, ())})

    def alone(rng):
        """The commits of a range that no other local branch holds, from one git; None when it cannot say."""
        rc, out = git(["rev-list", *rng, "--not", f"--exclude={branch.strip()}", "--branches"], top)
        return set(out.split()) if rc == 0 else None

    def held_by(s, lone):
        """The other branches that hold commit s; git is asked only when the range's own answer does not say none."""
        if lone is not None and s in lone:
            return []
        _, refs = git(["for-each-ref", "--contains", s, "--format=%(refname:short)", "refs/heads"], top)
        return [r for r in refs.split() if r != branch.strip()]

    changed = commit_files(shas)
    facts["files"] = changed
    merged_from = set()  # the other branches that hold a commit --commits left out
    if commits and not in_main:  # --commits narrows what is judged; what it leaves out is still shown
        _, out = git(["log", "--reverse", "--format=%H %s", f"{base}..HEAD"], top)
        mine, others = [], []
        unnamed_ = [l.partition(" ") for l in out.split("\n") if l and l.split(" ")[0] not in shas]
        lone = alone([f"{base}..HEAD"]) if unnamed_ else set()
        commit_files([s for s, _, _ in unnamed_ if lone is None or s in lone])  # one git for all, before each is asked for
        for s, _, subject in unnamed_:
            held = held_by(s, lone)
            merged_from.update(held)
            where = ("on " + (main_branch() if main_branch() in held else held[0]) if held else
                     "on no other branch" if commit_files([s]) else "a merge or an empty commit")
            (mine if where == "on no other branch" else others).append(f"{s[:8]} {subject[:60]!r} ({where})")
        for rows_, to, say in ((mine, bad, "no other branch holds: name each as yours, or say whose it is and take it out"),
                               (others, warn, "came in from another branch or a merge, and were not judged: say in the hand-in whose they are")):
            if rows_:
                to.append(f"{len(rows_)} commit(s) past {base} that --commits does not name {say}: " + ", ".join(rows_[:12])
                          + (" …" if len(rows_) > 12 else ""))
    if not in_main and base != main_branch():  # commits below --base are judged by nobody here: name the unclaimed ones
        _, fork = git(["merge-base", base, "HEAD"], top)
        rc, out = git(["log", "--format=%H %s", fork.strip(), f"^{main_branch()}"], top)
        under = []
        lone = alone([fork.strip(), f"^{main_branch()}"]) if rc == 0 and out.strip() else set()
        for s, _, subject in (l.partition(" ") for l in out.split("\n") if rc == 0 and l):
            if not held_by(s, lone):
                under.append(f"{s[:8]} {subject[:60]!r}")
        if under:
            warn.append(f"{len(under)} commit(s) on no other branch lie below --base {base} and were not judged: "
                        + ", ".join(under[:12]) + (" …" if len(under) > 12 else "") + ": say in the hand-in whose they are")
    # The walls look at more than each commit's own list: a merge that kept one parent's copy (`git merge -s ours`)
    # prints nothing in `git show --name-only`, and --commits a,b names only some commits. So the branch's whole
    # difference from the base counts too: what it changed since the fork (base...HEAD) and where its tree differs from
    # the base as it is now (base HEAD). A path in the second list alone is the branch's doing only when the branch's
    # copy is not the fork point's: where the base alone moved on since the fork (the branch is behind), a merge takes
    # the base's copy and nothing is lost, so that path is not held against the badge. And the walls always stand
    # against the profile's main branch as well as the base given: --base names the branch a badge was cut from (for the
    # own-files check), and a walled change made on that branch, or a --base HEAD, would otherwise pass unseen.
    mainb = main_branch()
    wall_bases = [base]
    if mainb != base:
        rc, _ = git(["rev-parse", "--verify", "--quiet", mainb + "^{commit}"], top)
        if rc == 0:
            wall_bases.append(mainb)
            warn.append(f"--base is {base}, not the main branch {mainb}: your own files were checked against {base}; the "
                        f"road graph, the measure's files and the run records were checked against both {base} and {mainb}")
        elif rec.get("role") != "MANAGER":
            bad.append(f"cannot check the walls: no {mainb} here (--base is {base}, and the road graph, the measure's "
                       f"files and the run records are always checked against the main branch {mainb}). Run handin in a "
                       "checkout of the project's own repository")
        else:
            warn.append(f"no {mainb} here: the walls were checked against {base} only")

    def blob(rev, path):
        rc, out = git(["rev-parse", "--verify", "--quiet", f"{rev}:{path}"], top)
        return out.strip() if rc == 0 else ""

    def wall_view(b):
        """One base's view: (files of the commits looked at, since-the-fork files, files only differing now, forks)."""
        if b == base:
            in_commits = changed
        else:  # the main branch: every commit past it, whatever --base or --commits named
            out = need(["rev-list", f"{b}..HEAD"], f"the commits past {b}")
            in_commits = sorted(set(changed) | set(commit_files(out.split())))
        since_fork, now_differs = [], []
        for into, spec in ((since_fork, [f"{b}...HEAD"]), (now_differs, [b, "HEAD"])):
            into += names(need(["diff", "--no-renames", "--name-only", "-z", *spec],
                               f"the branch's tree against {b} (the road graph, the measure's files, the run records)"))
        mbs = need(["merge-base", "--all", b, "HEAD"], f"where the branch forked from {b}")
        return (in_commits, sorted(set(since_fork) - set(in_commits)),
                sorted(set(now_differs) - set(since_fork) - set(in_commits)), mbs.split())

    views = [(b, wall_view(b)) for b in wall_bases]
    facts["tree_files"] = views[0][1][1]
    fold = path_fold(top)

    def named(prefixes, whole=True):
        """(the walled paths, each with where it was seen; a sentence on the tree's ones) or ([], ''). A path is
        walled when it is one of the prefixes or under it (whole=False: when it starts with one)."""
        pre = [fold(w) for w in prefixes]

        def hit(f):
            # a glob in the list (gym/collect_*.py) matches the path whole; `owns` reads it as every path list of the profile
            g = fold(f)
            # whole: a file, a folder (everything under it) or a glob, as every other path list of the profile
            return owns(pre, g) if whole else any(g.startswith(w) for w in pre)

        a, b, seen = [], [], set()
        for _, (in_commits, _, _, _) in views:
            for f in in_commits:
                if hit(f) and f not in seen:
                    seen.add(f)
                    a.append(f)
        for bname, (_, tree, behind_only, forks) in views:
            for f in sorted(tree + behind_only):
                if f in seen or not hit(f):
                    continue
                # a path that differs only now is the branch's doing when its copy is not every fork point's
                if commits and bname != mainb and mainb in wall_bases and blob(mainb, f) == blob("HEAD", f):
                    continue  # the main branch's own copy, merged in; the main branch's view still looks
                if f in tree or not forks or any(blob(m, f) != blob("HEAD", f) for m in forks):
                    seen.add(f)
                    b.append((f, bname))
        out = [f"{f} (in a commit)" for f in a] + [f"{f} (the branch's tree differs from {bn})" for f, bn in b]
        how = ("" if not b else f" A path marked as the tree differing is in no commit checked here: a merge that "
               f"kept one side (`git merge -s ours`) or a commit not named in --commits. `git diff --name-only "
               f"{b[0][1]} HEAD` lists it, and merging this branch would put your copy in place of {b[0][1]}'s.")
        return out, how

    def listed(hit):
        return ", ".join(hit[:6]) + (" …" if len(hit) > 6 else "")

    def clean_list(v):
        return [str(w).replace("\\", "/").strip("/") for w in (v if isinstance(v, list) else [v]) if str(w).strip("/\\")]

    # The walls are the main checkout's as well as this worktree's: a branch that is behind main, or that changes
    # the profile itself, is not checked against its own, looser list. Both lists count.
    theirs = main_profile_walls(top)
    differs = []

    def prof_list(key):
        mine = clean_list(prof().get(key) or [])
        more = [w for w in clean_list(theirs.get(key) or []) if w not in mine] if theirs else []
        if theirs and sorted(mine) != sorted(clean_list(theirs.get(key) or [])):
            differs.append(key)
        return mine + more

    # the road graph is the manager's: flow.py graph takes the manager's badge
    road, how = named([prof().rel("flow").strip("/") + "/road."], whole=False)
    if road and rec.get("role") not in TOP:
        bad.append(f"your branch changes the road graph ({listed(road)}): only the manager edits it, through "
                   "`flow.py graph ... --by <the manager's line>`. Take the change out and ask the manager for it." + how)
    # the measure is the grader's: the wall between the one who builds and the one who grades
    if rec.get("role") != "GRADER":
        graded, how = named(prof_list("measure.grader_owned"))
        if graded:
            bad.append(f"your branch changes the measure's files ({listed(graded)}): "
                       "only a grader writes what the profile lists under measure.grader_owned. Take the change out and "
                       "send the grader a patch or a written request." + how)
    # a badge hired on a lane. A builder (or fixer) on the lane is refused the lane's grader files whatever its
    # badge's files say, and its lane's line in run.py and row in the lane-inputs table, read line by line. A grader
    # owns those two shared files whole on its badge (a path cannot be split), so a line of another lane's is a warning
    # it must explain, not a problem: git can say which lines moved, not whether the manager allowed it.
    lane = rec.get("lane") or ""
    if lane and grader_lane_files(lane, top):
        if rec.get("role") != "GRADER":
            walls, how = named(grader_walls(lane, top))
            if walls:
                bad.append(f"your branch changes lane {lane}'s grader files ({listed(walls)}): you were hired on the "
                           "lane, and its prereg, lane file and collector are the grader's. Take the change out and "
                           "send the grader a patch or a written request." + how)
        for shared in (gym_rel() + "/run.py", lane_table_rel()):
            what = "line in LANES" if shared.endswith("run.py") else f"[lanes.{lane}] row"
            for b in wall_bases:
                mine, other = lane_line_changes(top, b, shared, lane)
                if mine is None:
                    warn.append(f"`git diff {b}...HEAD -- {shared}` did not run: lane {lane}'s {what} was not checked")
                    break
                if rec.get("role") != "GRADER" and mine:
                    bad.append(f"your branch changes lane {lane}'s {what} in {shared} ({'; '.join(mine[:3])}): that "
                               "line is the lane's grader's. Take it out and send the grader the change.")
                    break
                if rec.get("role") == "GRADER" and other:
                    warn.append(f"your branch changes {len(other)} line(s) of {shared} outside lane {lane}'s {what} "
                                f"({'; '.join(other[:2])}{' …' if len(other) > 2 else ''}): the file is shared by every lane; say in the hand-in who "
                                "allowed it (the manager) or take it out")
                    break
    # a run's records decide what the map shows as PASS: the run writes them, whoever queued it commits them
    if rec.get("role") not in ("GRADER", "MANAGER"):
        recs, how = named(prof_list("measure.records"))
        if recs:
            bad.append(f"your branch changes a run's records ({listed(recs)}): a run's records are written by the run "
                       "and committed by whoever queued the counted run (the manager, or a grader), never by the "
                       "badge that built what is measured (measure.records in the profile). Take the change out; if a "
                       "counted run wrote them in your worktree, tell the manager, who commits them." + how)
    moved = sorted(k for k in os.environ if k in ("FOUNDRY_PROFILE", "FOUNDRY_MAIN_BRANCH")
                   or k.startswith(("FOUNDRY_MEASURE_", "FOUNDRY_PATHS_FLOW")))
    if moved and rec.get("role") not in TOP:
        # the walls stand where the profile puts them, and these variables stand in for the profile
        warn.append(f"this check ran with {', '.join(moved)} set in its environment: each stands in for the profile and "
                    "can move or empty the walls (the main branch, the measure's files, the run records). The manager "
                    "runs the hand-in check again without them before the merge")
    if differs:
        warn.append(f"this worktree's profile and the main checkout's differ in {', '.join(sorted(set(differs)))}: the walls "
                    "were checked against both lists. Merge the main branch into yours if it is only behind; a change of "
                    "the profile is the founder's")
    if pats:
        outside = [f for f in changed if not owns(pats, f)]
        # what the branch changed since it forked that is in no commit looked at: a commit left out of --commits,
        # or a merge that kept one side (on the base branch itself the list is empty)
        # A file another branch's commit brought in by a merge is not this badge's, as long as the copy here is that
        # branch's own (the warning above names the commit); a copy that is nobody else's is this branch's doing
        unnamed = [f for f in facts["tree_files"] if not owns(pats, f)
                   and not any(blob(r, f) == blob("HEAD", f) for r in merged_from)]
        cannot = (f" Your badge also lists {'; '.join(repr(x) for x in loose)}, which names no path that can be checked: "
                  "if one of these files is what it means, ask the manager to name the path (office.py amend --add-files)"
                  if loose else "")
        if outside:
            bad.append(f"{len(outside)} changed file(s) outside the files your badge owns ({rec.get('files')}): "
                       + ", ".join(outside[:6]) + (" …" if len(outside) > 6 else "")
                       + ": take them out, or ask the manager to widen the badge (office.py amend --add-files). "
                       f"If your branch was cut from a branch other than {base}, pass --base <that branch>." + cannot)
        if unnamed:
            bad.append(f"{len(unnamed)} file(s) your branch changed since it forked from {base} are outside the files "
                       f"your badge owns and in no commit checked here ({', '.join(unnamed[:6])}{' …' if len(unnamed) > 6 else ''}): "
                       "a commit left out of --commits, or a merge that kept one side. The manager merges the branch, "
                       f"not a list of commits: take the change out of the branch (`git diff --name-only {base}...HEAD` "
                       "lists it), or ask the manager to widen the badge." + cannot)
    elif changed or facts["tree_files"]:
        warn.append("your badge names no checkable file list, so the changed files were not checked against it")
    # 6. a builder's hand-in is of its own branch: on the main branch, with no commits named, there is nothing to check
    if (rec.get("role") == "BUILDER" and not commits and not shas and not unchecked
            and facts["branch"] in (mainb, "HEAD") and in_main):
        bad.append(f"this is the main checkout on {mainb}, with no commit of yours past {base}: handin checks the branch "
                   "it is run in, and here that is nobody's. Run it in your own worktree (`cd` there first), or, if the "
                   "job was done here, name its commits with --commits a,b")
    # main's place
    if not in_main:
        _, mb = git(["merge-base", base, "HEAD"], top)
        _, behind = git(["rev-list", "--count", f"HEAD..{base}"], top)
        facts["base"] = mb.strip()[:8]
        if behind.strip() not in ("", "0"):
            warn.append(f"{base} has {behind.strip()} commit(s) your branch lacks (you forked at {mb.strip()[:8]}): say so in "
                        "the hand-in; rebase only if the brief allows it, and never rewrite a commit already merged")
        _, cherry = git(["cherry", base, "HEAD"], top)
        dup = [l[2:10] for l in cherry.splitlines() if l.startswith("- ")]
        if dup:
            warn.append(f"{len(dup)} of your commits are already in {base} as copies ({', '.join(dup[:4])}): name only "
                        "the new ones, or the manager's merge conflicts")
    # git config: a linked worktree writes the main repo's .git/config
    for k in ("user.name", "user.email"):
        rc, v = git(["config", "--local", "--get", k], top)
        if rc == 0 and v.strip():
            bad.append(f"the repo's own git config sets {k} = {v.strip()!r}: a test or script ran `git config` in a "
                       "worktree, which rewrites every checkout's identity; tell the manager (do not unset it yourself "
                       "unless you set it), and set a scratch identity by GIT_AUTHOR_*/GIT_COMMITTER_* env instead")
    hits = []
    for s, out in per_commit(["--unified=0"], shas, "what the commits add").items():
        cur = ""
        for l in out.splitlines():
            if l.startswith("+++ b/"):
                cur = l[6:]
            elif (l.startswith("+") and not l.startswith("+++") and not l[1:].lstrip().startswith(("#", "//"))
                  and GIT_CONFIG_WRITE.search(l)
                  and Path(cur).name != "office.py" and not cur.endswith(".md")):
                hits.append(cur)
    if hits:
        warn.append("a commit adds what reads as a `git config user.*` write (" + ", ".join(sorted(set(hits))[:4]) + "): "
                    "if it is one, use GIT_AUTHOR_NAME/GIT_AUTHOR_EMAIL/GIT_COMMITTER_* in the command's environment "
                    "instead; if it is not, say so in the hand-in")
    warn += pinned_warnings(top, base, changed)
    if rec.get("limit"):  # the brief's line limit, counted, not taken on trust
        lim_bad, facts["limit"] = limit_lines(top, base, rec["limit"], {s: commit_files([s]) for s in shas} if commits else None)
        bad += lim_bad
    # a flagged title: every commit of the badge ends with the profile's trailer, so the in-depth review finds it
    fl = flagged_of(title_of(rec))
    if fl and fl["trailer"] and shas:
        bare = []
        said = per_commit(["-s"], shas, "the messages of the commits")
        for s in shas:
            if fl["trailer"] not in [l.strip() for l in said.get(s, "").splitlines()]:
                bare.append(s[:8])
        if bare:
            bad.append(f"{len(bare)} commit(s) lack the trailer line `{fl['trailer']}` ({', '.join(bare[:6])}"
                       f"{' …' if len(bare) > 6 else ''}): the title {title_of(rec)} is flagged for an in-depth review "
                       "([flagged] in the profile), and the review finds a commit by that line. Reword each commit on "
                       "your own branch so its message ends with it (never a commit already merged)")
    # the project's own hand-in check
    hc_bad, hc_warn, hc_fact = project_handin_check(top, changed)
    if hc_fact:
        facts["handin_check"] = hc_fact
    if hc_bad:
        bad.append(hc_bad)
    if hc_warn:
        warn.append(hc_warn)
    if c["vm"]["sweeps"] or c["vm"].get("unmarked"):
        warn.append(f"a counted sweep or run is (or may be) in the queue of {res_name()}: commit nothing in the main checkout and put no "
                    "file there; the manager merges after it ends")
    fz = c.get("freeze") or {}
    if fz.get("on"):
        warn.append(f"the main checkout is frozen ({freeze_text(fz, c.get('now'))}): commit nothing there and put no "
                    "file there; the manager merges after the freeze is lifted")
    return bad, warn, facts


WALL_KEYS = ("measure.grader_owned", "measure.records")


def main_profile_walls(top):
    """The walls' lists as the main checkout's profile has them ({key: list}), or None when this worktree reads
    that same file (the main checkout itself, one profile named by FOUNDRY_PROFILE, no profile there)."""
    import tomllib
    p = prof()
    mine = Path(p.file) if getattr(p, "file", None) else None
    theirs = main_checkout() / ".foundry" / "foundry.toml"
    try:
        if os.environ.get("FOUNDRY_PROFILE") or not theirs.is_file() or (mine and mine.resolve() == theirs.resolve()):
            return None
        doc = tomllib.loads(theirs.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    out = {}
    for key in WALL_KEYS:
        sec, name = key.split(".")
        v = (doc.get(sec) or {}).get(name) if isinstance(doc.get(sec), dict) else None
        out[key] = v if v is not None else fp.DEFAULTS.get(sec, {}).get(name, [])
    return out


def build_size(path, most=50_000, secs=2.0):
    """(bytes, whole) of the files under `path`, no link followed. whole is False, and the size a floor, when the walk
    stopped after `most` entries or `secs` seconds, or a folder could not be read."""
    size, seen, whole, stop, todo = 0, 0, True, time.monotonic() + secs, [path]
    while todo:
        try:
            with os.scandir(todo.pop()) as entries:
                for e in entries:
                    seen += 1
                    if seen > most or time.monotonic() > stop:
                        return size, False
                    if e.is_dir(follow_symlinks=False) and not getattr(e, "is_junction", bool)():  # 3.12+, Windows
                        todo.append(e.path)
                    elif e.is_file(follow_symlinks=False):
                        size += e.stat(follow_symlinks=False).st_size
        except OSError:
            whole = False
    return size, whole


def build_line(facts, **limits):
    """what handin says of the build output (the profile's git.build_dirs) in the badge's own worktree; '' when there
    is none. A folder that is a link, or that lies outside the worktree, is left out: it is not this badge's to clear."""
    said, top = [], Path(facts["worktree"])
    for rel in prof().get("git.build_dirs") or []:
        rel = str(rel).replace("\\", "/").strip("/")
        path = top / rel
        if not rel or ".." in Path(rel).parts or facts["in_main"] or not path.is_dir() or path.resolve() != top.resolve() / rel:
            continue
        size, whole = build_size(path, **limits)
        said.append(f"{path.as_posix()} holds {'' if whole else 'at least '}{size / 1e6:,.1f} MB")
    return ("build output: " + "; ".join(said) + ". Once the review is in, remove it (a temp whose run has ended: the "
            "manager does); handin deletes nothing") if said else ""


def keep_earlier_handin(out, mark, body, findings=False):
    """when handins/<id>.md is a READY hand-in with a report other than `body`, move it to the next free
    <id>.<n>.md and return that path. A NOT READY one, or a re-run with the same report (or none), is overwritten,
    and None is returned (each fix-and-rerun must not leave another file). `findings`: this run brings findings other
    than those kept with it, which is a new round whatever the report says."""
    if not (body or findings) or not out.is_file():
        return None
    old = out.read_text(encoding="utf-8", errors="replace")
    was = old.split(mark, 1)[1].strip() if mark in old else ""
    if not findings and (not was or was == body.strip()) or not old.split("\n", 1)[0].rstrip().endswith(": READY"):
        return None
    n = 1
    while out.with_name(f"{out.stem}.{n}.md").exists():
        n += 1
    dest = out.with_name(f"{out.stem}.{n}.md")
    for _ in range(50):
        try:
            out.replace(dest)
            return dest
        except PermissionError:  # some systems will not move a file a reader has open this instant
            time.sleep(0.05)
    out.replace(dest)
    return dest


def read_findings(f, name):
    """(problems, facts) of a findings file (findings.py): each fault as one PROBLEM text under `name`, and the count
    by severity and by mark, as the clock event keeps it."""
    import findings
    rows, wrong = findings.load_findings(f)
    bad = [f"the findings file {name} does not read: {x.removeprefix(Path(f).as_posix() + ': ')}" for x in wrong[:10]]
    if len(wrong) > 10:
        bad.append(f"the findings file {name}: {len(wrong) - 10} more like these (`{tool('findings.py')} check {name}`)")
    return bad, {"n": len(rows), **{k: sum(r["severity"] == k for r in rows) for k in findings.SEVERITY},
                 **{k: sum(r["mark"] == k for r in rows) for k in findings.MARK}, **({"problems": len(wrong)} if wrong else {})}


def findings_text(f):
    """"3 (high 1, med 2, low 0; R 2, X 0, S 1)": a hand-in's findings as its file and its print name them."""
    part = lambda keys: ", ".join(f"{k} {f[k]}" for k in keys)
    return (f"{f['n']} ({part(('high', 'med', 'low'))}; {part(('R', 'X', 'S'))})"
            + (f", and {f['problems']} problem(s) in the file" if f.get("problems") else ""))


def cmd_handin(a, d, now):
    key = load_key(d)
    roster = read_roster(d)
    rec = verify_line(key, roster, a.badge)
    c = crew(d, now)
    commits = [x.strip() for x in (a.commits or "").split(",") if x.strip()]
    # a check the manager runs for an employee (--by) is logged under the manager, as amend is, so it
    # does not count as the employee being heard
    by = manager_of(d, key, roster, a.by, c)["id"] if a.by else None
    files = a.file or []
    if len(files) > 1:
        raise Refused(f"--file was given {len(files)} times ({', '.join(files)}): a hand-in holds one report. Put them in one "
                      "file, or name the others in it")
    a.file = files[0] if files else None
    text = getattr(a, "text", None)
    if text is not None and not text.strip():
        raise Refused("--text is empty: give the report's text, or leave --text out")
    if a.file and text is not None:
        raise Refused("give the report as --file or as --text, not both")
    if a.file and not Path(a.file).is_file():
        raise Refused(f"--file {a.file!r}: no such file" + (" (a hire that cannot write one passes its report with --text)"))
    found = None
    if a.findings is not None:
        try:
            found = Path(a.findings).read_bytes()
        except OSError as e:
            raise Refused(f"--findings {a.findings!r} cannot be read ({type(e).__name__}): name the file with your findings "
                          "(`[]` in it when there are none)") from None
    base = a.base or main_branch()
    run = rec["kind"] == "WORKFLOW"  # a report and no branch: nothing of git's is looked at
    if run and commits:
        raise Refused(f"--commits: {rec['id']} is a workflow and commits nothing. Hand in its report without it; a fix it "
                      "found is a builder's or a fixer's badge")
    bad, warn, facts = ([], [], {"commits": [], "files": [], "tip": "", "branch": "", "worktree": ""}) if run else \
        handin_checks(rec, Path(a.repo) if a.repo else Path.cwd(), base, commits, c,
                      report=[x for x in (a.file, a.findings) if x])
    out = d / "handins" / f"{rec['id']}.md"
    mark = "## The employee's report"
    body = ""
    if a.file:
        body = Path(a.file).read_text(encoding="utf-8", errors="replace")
    elif text is not None:  # the report given as text is written by the tool, with LF line ends
        body = text.replace("\r\n", "\n").replace("\r", "\n")
    elif out.is_file():  # a re-run without --file keeps the report an earlier run filed
        old = out.read_text(encoding="utf-8", errors="replace")
        body = old.split(mark, 1)[1].strip() if mark in old else ""
    # the findings are kept as they were given, a file that does not read too: a re-run without --findings reads the
    # kept file again, so a fault in it stays a PROBLEM until a good file is handed in. An earlier round's go with it
    beside = out.with_name(f"{rec['id']}.findings.json")
    # a second round's report or findings never overwrite the first's
    kept = keep_earlier_handin(out, mark, body, found is not None and beside.is_file() and beside.read_bytes() != found)
    if kept and beside.is_file():
        fp.replace_file(beside, kept.with_name(f"{kept.stem}.findings.json"))
    if found is not None:
        beside.parent.mkdir(parents=True, exist_ok=True)
        replace_bytes(beside, found)
    ff = None
    if beside.is_file():
        wrong, ff = read_findings(beside, a.findings if found is not None else beside.as_posix())
        bad += wrong
    if run:
        w_bad, w_warn = workflow_handin(rec, body, c)
        bad, warn = bad + w_bad, warn + w_warn
    verdict = "READY" if not bad else "NOT READY"
    lines = [f"# Hand-in {rec['id']} {rec['name']} ({title_text(rec)}): {verdict}",
             "",
             f"- checked {local(now):%Y-%m-%d %H:%M %Z} by `office.py handin`{' (run by ' + by + ')' if by else ''}: "
             f"{len(bad)} problem(s), {len(warn)} warning(s)",
             *([f"- workflow: hired for {workflow_text(rec)}; host {host_words(rec)}",
                "- no branch and no commits: the report was checked, and no worktree was looked at"] if run else [
             f"- worktree: {facts['worktree']}" + (" (the main checkout)" if facts["in_main"] else ""),
             f"- branch: {facts['branch']} at {facts['tip']}" + (f", forked from {base} at {facts['base']}" if facts.get("base") else ""),
             f"- commits ({len(facts['commits'])}): {', '.join(facts['commits']) or 'none'}",
             f"- files changed ({len(facts['files'])}): {', '.join(facts['files'][:40]) or 'none'}" + (" …" if len(facts["files"]) > 40 else "")]),
             f"- job: {rec.get('job', '')}",
             f"- done when: {rec.get('done_when') or '(none given)'}"]
    if "handin_check" in facts:
        lines.append(f"- the project's hand-in check (`{prof().get('measure.handin_check')}`): {facts['handin_check']}")
    if facts.get("limit"):
        lines.append("- net lines against the brief's limit: " + ", ".join(f"{k} {v}" for k, v in facts["limit"].items()))
    if ff:
        lines.append(f"- findings: {findings_text(ff)}, kept as {beside.name}")
    built = "" if run else build_line(facts)
    lines += [f"- PROBLEM: {x}" for x in bad] + [f"- warning: {x}" for x in warn] + ([f"- {built}"] if built else [])
    if body:
        lines += ["", mark, "", body.rstrip()]
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    with locked(d):
        append_event(d, {"at": now, "id": by or rec["id"], "ev": "handin", "ok": not bad, "tip": facts["tip"],
                         "branch": facts["branch"], "worktree": facts["worktree"], "report": bool(body),
                         "problems": len(bad), "warnings": len(warn), **({"findings": ff} if ff else {}),
                         **({"for": rec["id"]} if by else {})})
    print(f"hand-in check for {rec['id']}: {verdict} ({len(bad)} problem(s), {len(warn)} warning(s))")
    if not run:
        print(f"  {facts['branch']} at {facts['tip']} in {facts['worktree']}; {len(facts['commits'])} commit(s), {len(facts['files'])} file(s)")
    for x in bad:
        print(f"  PROBLEM  {x}")
    for x in warn:
        print(f"  warning  {x}")
    if built:
        print(f"  {built}")
    if ff:
        print(f"  findings: {findings_text(ff)}; kept as {beside.as_posix()}"
              + ("" if found is not None else "  (given in an earlier run)"))
    print(f"  written: {out.as_posix()}" + ("" if a.file or text is not None else
                                             "  (the report an earlier run filed is kept)" if body else
                                             "  (no --file or --text: the check only; pass your report with one)"))
    if kept:
        print(f"  the earlier hand-in, with another report, is kept as {kept.as_posix()}")
    if run:
        print("  give the report and run it again" if bad else
              f"  then: `{tool('board.py')} usage <percent> --badge {rec['id']} --when after`, and clock-out --result …")
    else:
        print("  fix the problems and run it again; then clock out with the same commits" if bad else
              f"  then: clock-out --result … --commits {','.join(facts['commits']) or '<none>'}")
    if not bad and rec.get("role") == "BUILDER" and rec.get("kind") != "TEMP":  # a temp has one go
        print("  but stay clocked in until the manager says the review is in, unless your brief says otherwise: a badge "
              "that clocked out as done cannot come back for a fix round")
    return 1 if bad else 0


EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"


def reviews_since(rec, since, cwd=None, ref=None):
    """(the keys, [(path, keys it names)]) for the files under the profile's reviews folder that `ref` (the main
    branch) gained after `since` (a clock-in) and that name the badge's lane or a milestone (M1, by the profile's
    roadmap.milestone_id) its job or done-when names; (keys, None) when git cannot say."""
    ref = ref or main_branch()
    text = f"{rec.get('job', '')} {rec.get('done_when', '')}"
    try:
        stones = re.findall(r"\b(?:" + str(prof().get("roadmap.milestone_id") or r"M\d+") + r")\b", text)
    except re.error:
        stones = re.findall(r"\bM\d+\b", text)
    keys = sorted({k for k in [rec.get("lane") or ""] + stones if k})
    if not keys:
        return keys, []
    when = dt.datetime.fromtimestamp(since, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    rc, c0 = git(["rev-list", "-1", "--first-parent", f"--before={when}", ref], cwd)
    if rc != 0:
        return keys, None
    rc, names = git(["diff", "--name-only", "--diff-filter=AM", c0.strip() or EMPTY_TREE, ref, "--",
                     prof().rel("reviews").strip("/")], cwd)
    if rc != 0:
        return keys, None
    hits = []
    for p in [x.strip() for x in names.splitlines() if x.strip()]:
        _, body = git(["show", f"{ref}:{p}"], cwd)
        named = [k for k in keys if re.search(rf"(?<![A-Za-z0-9]){re.escape(k)}(?!\d)", body)]
        if named:
            hits.append((p, named))
    return keys, hits


def cmd_me(a, d, now):
    """An employee's own record, read-only: after a clear, a compaction or a re-badge the session
    reads its brief here instead of rebuilding it from memory."""
    key = load_key(d)
    roster = read_roster(d)
    rec = verify_line(key, roster, a.badge)
    state, missing = safe_state()
    c = crew(d, now)
    me = next(b for b in c["badges"] if b["id"] == rec["id"])
    mgr = next((b for b in c["badges"] if b["id"] == c["manager"]), None)
    eta = f"finish ~{hhmm(me['eta'], now)}" if me.get("eta") else "no estimate"
    print(f"{rec['id']} {rec['name']} ({title_text(rec)}, {rec['kind'].lower()}): {me['status']} {me['pct']}% {eta}; "
          f"last heard {hhmm(me['heard'], now)}; session {rec.get('session') or 'not recorded'}")
    if missing and state_file().exists():
        print(f"note: {missing}")
    if rec["kind"] == "WORKFLOW":
        print(f"your run: {workflow_text(rec)}; it runs in {host_words(rec)} and ends with that session")
    if rec["kind"] == "TEMP":
        print(f"your host: {host_words(rec)} (the session you work in; `office.py host {rec['id']}` says how it is known)")
    m_id, m_from = model_of(rec)
    if m_id:
        print(f"your model: {m_id} ({m_from})")
    e_level, e_from = effort_of(rec)
    if e_level:
        print(f"your effort: {e_level} ({e_from})")
    if mgr:
        print(f"manager on the clock: {mgr['id']} {mgr['name']} ({mgr['status']}), session {mgr.get('session') or 'not recorded'}"
              + (f"; you were hired by {rec['by']}" if rec.get("by") and rec["by"] != mgr["id"] else ""))
    else:
        print("manager on the clock: none appointed")
    rc, top = git(["rev-parse", "--show-toplevel"])  # the branch this session is on, from its cwd
    _, br = git(["rev-parse", "--abbrev-ref", "HEAD"]) if rc == 0 else (None, "")
    print(f"your branch here: {br.strip()} in {top.strip()} (report this name)" if rc == 0
          else f"your branch here: none ({Path.cwd().as_posix()} is not a git checkout)")
    mb = main_branch()
    # a session in the main checkout is never told to work on the main branch; the manager, the founder and the G.M.
    # work there by their office, so the line is for every other badge
    if rc == 0 and br.strip() == mb and rec.get("role") not in TOP and rec["kind"] != "WORKFLOW":
        print(f"  you are on {mb}: never commit here. Cut {prof().get('git.branch_prefix', 'claude/')}<job> (from {mb}, or "
              "the sha your brief names) in your own worktree, as the brief's branch line says")
    ins = [e["at"] for e in read_events(d) if e["ev"] == "in" and e["id"] == rec["id"]]
    if ins:  # a review that lands mid-job is read before the hand-in
        keys, hits = reviews_since(rec, ins[-1], None if rc == 0 else main_checkout())
        since = f"since your clock-in ({hhmm(ins[-1], now)})"
        if hits:
            print(f"reviews merged to {mb} {since} that name {', '.join(keys)}; read each before you hand in:")
            for p, named in hits:
                print(f"    {p} ({', '.join(named)})")
        elif hits is not None and keys:
            print(f"no review merged to {mb} {since} names {', '.join(keys)}")
    rq, res = c["vm"], res_name()
    fz = c["freeze"]
    if fz["on"]:  # the manager's own freeze, with or without a queue
        print(f"FREEZE: the main checkout is frozen {freeze_text(fz, now)}. Change nothing in the main checkout, "
              "tracked or not; commit only in your worktree")
    elif not has_resource():
        print("no freeze on the main checkout")
    if not has_resource():
        pass  # no shared resource in the profile: no queue, so no queue lines
    elif rq["sweeps"]:
        print(f"FREEZE: a counted sweep or run is in the queue of {res} ({', '.join(rq['sweeps'])}): change nothing in "
              "the main checkout, tracked or not; commit only in your worktree")
    elif rq.get("unmarked"):
        print(f"freeze? {', '.join(rq['unmarked'])} holds or waits for the whole of {res} under a plain id; if it is a "
              "counted run, the main checkout is frozen: ask the manager before any commit there")
    else:
        print(f"no counted run in the queue of {res}")
    if not has_resource():
        pass
    elif me.get("vm"):
        est = rq_start_text(me, now)
        print(f"your queued job: {me['vm']}" + (f"; {est}. Its end wakes you: end your turn instead of polling" if est else ""))
    else:
        print("your queued job: none queued or running")
    if me.get("run"):
        print(f"your last posted run folder: {me['run']}")
    amends = [e for e in read_events(d) if e["ev"] == "amend" and e.get("for") == rec["id"]]
    for e in amends:
        print(f"amended {hhmm(e['at'], now)} by {e['id']}: " + "; ".join(f"{k} was {str(v)[:80]!r}" for k, v in (e.get("was") or {}).items()))
    hi = [e for e in read_events(d) if e["ev"] == "handin" and e.get("for", e["id"]) == rec["id"]]
    if hi:
        print(f"last hand-in check: {'READY' if hi[-1].get('ok') else 'NOT READY'} at {hhmm(hi[-1]['at'], now)} ({hi[-1].get('tip')})")
    if rec["role"] == "FOUNDER":
        print(f"\na founder has no brief: the {prof().skill('founder')} skill is its guide. It hires no one; the manager does")
        return 0
    if rec["role"] == "GM":
        print(f"\nthe G.M. has no brief: the {prof().skill('gm')} skill is its guide, and this line is its --by for "
              f"{tool('gm.py')}. It hires no one and directs no crew; it tells the manager"
              + (f". Made on the user's words: \"{rec['words']}\"" if rec.get("words") else ""))
        return 0
    print("\n--- your brief as the roster has it now ---")
    print(brief(rec, mgr or {"id": rec.get("by") or "the manager"}, state))
    return 0


def cmd_runs(a, d, now):
    rows = [e for e in read_events(d) if e["ev"] == "progress" and e.get("run") and (not a.id or e["id"] == a.id)]
    seen, out = set(), []
    for e in reversed(rows):
        if e["run"] not in seen:
            seen.add(e["run"])
            out.append(e)
    if not out:
        print("no run folder posted" + (f" by {a.id}" if a.id else "") + " (office.py progress --run <folder>)")
        return 0
    for e in out[:25]:
        gone = "" if Path(e["run"]).is_dir() else "  (GONE)"
        print(f"{e['id']} {hhmm(e['at'], now)}  {e['run']}{gone}" + (f"  \"{e['note']}\"" if e.get("note") else ""))
    return 0


def cmd_fail(a, d, now):
    rec, e = punch(a, d, now, "fail", what=a.what, lane=a.lane, run_id=a.run_id, verdict=a.verdict, plan=a.plan)
    print(f"reported R{e['seq']} by {rec['id']}: {a.what}")
    return 0


def cmd_clock_out(a, d, now):
    if a.result not in RESULTS:
        raise Refused(f"--result is one of {', '.join(RESULTS)}")
    commits = [x.strip() for x in (a.commits or "").split(",") if x.strip()]
    key = load_key(d)
    if not a.by:
        # a sha the repo does not hold sends the manager looking for a commit that is not there. Checked before the
        # office lock is taken; git failing to run at all (None) is not the employee's error.
        ghost = [s for s in commits if git(["rev-parse", "--verify", "--quiet", s + "^{commit}"], prof().root)[0] == 1]
        if ghost:
            raise Refused(f"--commits names {', '.join(ghost)}, which this repo does not hold (or a short sha is "
                          "ambiguous: give more digits): read each sha from its commit's own output "
                          "(git log -1 --format=%h), then clock out again")
    with locked(d):
        roster = read_roster(d)
        c = crew(d, now)
        if a.by:
            mgr = manager_of(d, key, roster, a.by, c)
            if not a.id:
                raise Refused("the manager clocks someone out with --id")
            rec = roster["badges"].get(a.id)
            if not rec:
                raise Refused(f"no badge {a.id}")
            if rec["role"] == "FOUNDER":
                raise Refused(f"{a.id} is the founder's badge: the manager does not clock the founder out "
                              "(the founder clocks out itself, or `found --relieve` replaces the badge)")
            if rec["role"] == "GM":
                raise Refused(f"{a.id} is the G.M.'s badge: the manager does not clock the G.M. out "
                              "(the G.M. clocks out itself, or `gm --relieve` on the user's words replaces the badge)")
            note = f"clocked out by {mgr['id']}" + (f": {a.note}" if a.note else "")
        else:
            rec = verify_line(key, roster, a.badge)
            note = a.note
        if commits and rec["kind"] == "WORKFLOW":
            raise Refused(f"--commits: {rec['id']} is a workflow and commits nothing. Clock it out without; a commit belongs to "
                          "the badge that made it")
        me = next(b for b in c["badges"] if b["id"] == rec["id"])
        # a badge marked lost whose own agent clocks out was alive after all: its result is taken and recorded
        back = not a.by and not me["on"] and me["result"] == "lost"
        if not me["on"] and me["status"] != "HIRED" and not back:
            raise Refused(f"{rec['id']} is not on the clock")
        if back:
            note = f"after lost at {hhmm(me['out_at'], now)}" + (f": {note}" if note else "")
        append_event(d, {"at": now, "id": rec["id"], "ev": "out", "result": a.result,
                         **({"note": note} if note else {}), **({"commits": commits} if commits else {})})
    print(f"{rec['id']} {rec['name']} clocked out at {hhmm(now, now)}: {a.result} ({me['hours']:.1f} h)")
    if (not a.by and rec["role"] == "BUILDER" and a.result in ("done", "partial")
            and not any(e["ev"] == "handin" and e.get("for", e["id"]) == rec["id"] for e in read_events(d))):
        print("  note: no hand-in check on record for this badge (office.py handin, run in your worktree); the manager "
              "will run the same checks before the merge")
    if (rec["kind"] == "WORKFLOW" and a.result in ("done", "partial")
            and not any(e["ev"] == "handin" and e.get("for", e["id"]) == rec["id"] for e in read_events(d))):
        print(f"  note: no hand-in on record for this run, so what it found and did not cover is nowhere: `{tool()} handin "
              "--badge ... --file REPORT.md` still takes it")
    return 0


def cmd_roster(a, d, now):
    state, missing = safe_state()
    c = crew(d, now)
    if a.json:
        print(json.dumps(c, indent=1, ensure_ascii=False))
        return 0
    shift_id, crew_max = shift_facts(state)
    slot, s0, s1 = slot_at(rota_slots(state), now)
    hc = headcount(c)
    print(f"Crew office {d.as_posix()} at {local(now):%Y-%m-%d %H:%M}")
    for n in (missing if state_file().exists() else "", clock_note(d)):
        if n:
            print(f"  note: {n}")
    print(f"  slot {slot} {hhmm(s0, now)}-{hhmm(s1, now)}; shift {shift_id}; crew {len(hc)} of {crew_max if crew_max is not None else '(no crew_max)'}")
    fdr = next((b for b in c["badges"] if b["id"] == c.get("founder")), None)
    if fdr:  # outside the headcount, on its own line above the manager; a project may run with none
        print(f"  founder {fdr['id']} {fdr['name']}: {fdr['status']}" +
              (f", in {hhmm(fdr['in_at'], now)}, heard {hhmm(fdr['heard'], now)}, {fdr['pct']}%" if fdr["on"] else "") +
              f"; session {fdr.get('session') or 'not recorded'}" + (f"; \"{fdr['note']}\"" if fdr["on"] and fdr["note"] else ""))
    gm = next((b for b in c["badges"] if b["id"] == c.get("gm")), None)
    if gm:  # the general manager: outside the headcount, between the founder and the manager; a project may have none
        print(f"  G.M. {gm['id']} {gm['name']}: {gm['status']}" +
              (f", in {hhmm(gm['in_at'], now)}, heard {hhmm(gm['heard'], now)}, {gm['pct']}%" if gm["on"] else "") +
              f"; session {gm.get('session') or 'not recorded (office.py assign ' + gm['id'] + ' --session local_...)'}"
              + (f"; \"{gm['note']}\"" if gm["on"] and gm["note"] else ""))
    mgr =next((b for b in c["badges"] if b["id"] == c["manager"]), None)
    if mgr:
        print(f"  manager {mgr['id']} {mgr['name']}: {mgr['status']}" +
              (f", in {hhmm(mgr['in_at'], now)}, heard {hhmm(mgr['heard'], now)}" if mgr["on"] else "") +
              f"; session {mgr.get('session') or 'not recorded (office.py assign ' + mgr['id'] + ' --session local_...)'}")
        if mgr["on"]:
            print(f"      (UP means a punch inside {ago(limit_s('manager_stale_min')).replace('.0 h', ' h')}, not that the session is running: "
                  "check the session itself)")
    else:
        print("  manager: none appointed")
    rows = [b for b in c["badges"] if b["role"] not in TOP]
    on = [b for b in rows if b["on"]]
    res = res_name()
    print(f"  on the clock ({len(on)}):")
    for b in on:
        eta = f"finish ~{hhmm(b['eta'], now)} ({'in ' + ago(b['eta'] - now) if b['eta'] >= now else ago(now - b['eta']) + ' late'})" if b["eta"] else "no estimate"
        sess = f" {b['session']}" if b.get("session") else ""
        print(f"    {b['id']} {b['name']}{host_text(b)} {title_text(b)} {b['kind'].lower()}{sess}: {b.get('status_text') or b['status']} {b['pct']}% {eta}; "
              f"heard {hhmm(b['heard'], now)}" + (f"; {res}: {b['vm']}" if b.get("vm") else "") +
              (f"; \"{b['note']}\"" if b["note"] else ""))
        print(f"        job: {b.get('job', '')}")
        if workflow_text(b):
            print(f"        workflow: {workflow_text(b)}")
        if rq_start_text(b, now):  # the short form: `me` prints the conditions
            print(f"        queue {rq_start_text(b, now).split(' if every job')[0]}"
                  + ("" if b.get("vm_start_why") else " (an estimate, not a bound)"))
        if b.get("run"):
            print(f"        run: {b['run']}")
    hired = [b for b in rows if b["status"] == "HIRED"]
    if hired:
        print(f"  hired, not clocked in ({len(hired)}): " + ", ".join(f"{b['id']} {b['name']} (issued {hhmm(b['issued'], now)})" for b in hired))
    done = [b for b in rows if b["status"] == "OUT" and b["out_at"] and b["out_at"] >= s0]
    if done:
        print(f"  clocked out this slot ({len(done)}):")
        for b in done:
            print(f"    {b['id']} {b['name']}{host_text(b)} {title_text(b)}: {b['result']} at {hhmm(b['out_at'], now)}, {b['hours']:.1f} h")
    rq = c["vm"]
    fz = c["freeze"]
    if fz["on"]:
        print(f"  FREEZE {freeze_text(fz, now)}. Change nothing in the main checkout, tracked or untracked, until the "
              f"manager lifts it ({tool()} freeze off)")
    if check_running(now=now):
        print(f"  CHECK RUNNING: {check_running(now=now)}")
    if rq["holds"] or rq["queue"]:
        print(f"  {res} (a running job is a hold, not a queue entry: check here before telling anyone to re-queue):")
        for h in rq["holds"]:
            print(f"    seat {h['lane']}: {h['id']} since {hhmm(h['since'], now)} ({int((now - h['since']) // 60)} of "
                  f"{int(h['max'] // 60)} min{', OVERDUE' if h['overdue'] else ''}{', ALL SEATS' if h['all'] else ''}): {h['job']}")
        for i, e in enumerate(rq["queue"], 1):
            print(f"    waiting {i}. {e['id']} prio {e['prio']} since {hhmm(e['at'], now)}{' (every seat)' if e['all'] else ''}: {e['job']}")
    if rq["sweeps"]:
        print(f"  COUNTED SWEEP or run in the queue ({', '.join(rq['sweeps'])}): change nothing in the main checkout, "
              "tracked or untracked, until it ends and its records are committed (no commits, no report drafts, no map rebuild)")
    if rq.get("unmarked"):
        print(f"  COUNTED? {', '.join(rq['unmarked'])} holds or waits at prio 0 or for every seat under a plain id, which the "
              "guard cannot see: if it is a counted run, freeze the main checkout by hand until it ends (queue the next "
              "one as <badge>-counted-<lane>)")
    if rq.get("dev"):
        print(f"  dev, not counted: {', '.join(rq['dev'])}")
    print(f"  failure reports: {len(c['reports'])} in the time clock (R<seq>; the map shows the untriaged ones)")
    return 0


def end_shift_checks(timeout=90):
    """the read-only checks a hand-off forgets, run at end-shift in this checkout: the chart tools' selftests, then the
    project's own (the profile's commands.end_shift, each a command line). One NOTE line for each that has a problem now
    (a non-zero exit, 'N problems' with N > 0, a time-out); a chart tool that is not here is skipped."""
    tools = prof().local("tools")
    notes = []
    checks = [(f"{t} selftest", [sys.executable, str(tools / t), "selftest"], False)
              for t in ("flow.py", "plan_flow.py") if (tools / t).is_file()]
    checks += [(str(line), str(line), True) for line in prof().get("commands.end_shift") or [] if str(line).strip()]
    for label, cmd, shell in checks:
        try:
            r = subprocess.run(cmd, shell=shell, cwd=str(ROOT), capture_output=True, text=True,
                               encoding="utf-8", errors="replace", timeout=timeout)
            out = (r.stdout + r.stderr).strip()
            bad = r.returncode != 0 or re.search(r"\b[1-9]\d* problems?\b", out)
            said = next((ln.strip() for ln in out.splitlines() if re.search(r"\b[1-9]\d* problems?\b|behind|FAIL", ln)),
                        out.splitlines()[-1].strip() if out else "no output")
            why = f"exit {r.returncode}: {said[:200]}"
        except (OSError, subprocess.SubprocessError) as e:
            bad, why = True, f"could not run ({type(e).__name__}: {e})"[:200]
        if bad:
            notes.append(f"NOTE: {label} has a problem now ({why}); run it, and say so in the hand-off")
    return notes


def cmd_end_shift(a, d, now):
    key = load_key(d)
    state = read_state()
    slot, s0, s1 = slot_at(rota_slots(state), now)
    if a.out and not Path(a.out).resolve().parent.is_dir():
        # checked before any event is written, so a bad --out never leaves a half-done end-shift to repeat
        raise Refused(f"--out {a.out}: its folder does not exist")
    with locked(d):
        roster = read_roster(d)
        c = crew(d, now)
        mgr = manager_of(d, key, roster, a.by, c)
        # a temp on the clock carries over to the next manager, a silent one too (an agent deep in a long check
        # posts nothing for an hour and still works); only --lose-temps clocks those out. One never clocked in is lost.
        # A workflow still going is treated the same way.
        temps = [b for b in c["badges"] if b["kind"] in HOSTED and (b["status"] == "HIRED" or a.lose_temps and b["on"])]
        for b in temps:
            append_event(d, {"at": now, "id": b["id"], "ev": "out", "result": "lost", "note": f"still in at {mgr['id']}'s end-shift"})
        append_event(d, {"at": now, "id": mgr["id"], "ev": "shift-end", "note": f"slot {slot}, shift {shift_facts(state)[0]}"})
    c = crew(d, now)
    worked = [b for b in c["badges"] if b["role"] not in TOP and (b["on"] or (b["out_at"] or 0) >= s0 or b["issued"] >= s0)]
    print(f"end of slot {slot} ({hhmm(s0, now)}-{hhmm(s1, now)}) by {mgr['id']}; temps and workflows clocked out: {', '.join(b['id'] for b in temps) or 'none'}")
    carry = [b for b in worked if b["on"]]
    if carry:
        print("  still on the clock (they carry over to the next slot's manager): " + ", ".join(
            f"{b['id']} {b['name']} {b['pct']}%" + (f" {b['status']}, host {host_words(b)}" if b["status"] != "UP" else "")
            for b in carry))
    for b in carry:
        if b["kind"] == "WORKFLOW":
            print(f"  {b['id']} is a workflow still going in {host_words(b)}: it ends with that session, and no other can take it "
                  "up. Keep the session open until it hands in, or clock it out as lost, and say which in the hand-off")
    summary = [f"{b['id']} {b['name']} ({b['role'].lower()}{', ' + b['session'] if b.get('session') else ''}): "
               f"{b['result'] or ('on the clock ' + str(b['pct']) + '%')}, {b['hours']:.1f} h" for b in worked]
    print("  the log entry's crew field:")
    print(json.dumps(summary, indent=1, ensure_ascii=False))
    if a.out:
        # the hand-off script reads the crew list from this file, not from a hand copy
        Path(a.out).write_text(json.dumps(summary, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"  wrote the crew list to {a.out}")
    try:  # the shift journal's plan is ready and approved before the hand-off (journal.py)
        import journal
        line = journal.end_shift_line(d, state, now)
    except Exception as e:
        line = f"the shift journal could not be read ({type(e).__name__}: {e})"
    if line:
        print(f"  NOTE: {line}")
    try:  # never fails end-shift: a check that cannot run is itself a NOTE
        notes = end_shift_checks()
    except Exception as e:
        notes = [f"NOTE: the end-shift checks could not run ({type(e).__name__}: {e})"]
    for note in notes:
        print(f"  {note}")
    print(f"then: clock {mgr['id']} out (clock-out --badge ... --result done|handed-off) after the hand-off entry is written")
    return 0


def freeze_is_sweeps(fz):
    """Was this freeze set by a counted sweep (sweep.py writes why "counted sweep" and its own id as `by`)?"""
    return bool(str(fz.get("why") or "").strip().lower().startswith("counted sweep")
                or re.search(r"-(?:sweep|counted(?:-[0-9A-Z]+)?)$", str(fz.get("by") or ""), re.I))


def cmd_freeze(a, d, now):
    """freeze on | off | show: the main checkout held still for a counted run. on and off are the manager's, and
    each is a punch in the time clock; show is anyone's and writes nothing."""
    f = d / FREEZE_FILE
    fz = freeze_facts(d, now)
    if a.action == "show":
        if getattr(a, "json", False):
            print(json.dumps(fz, indent=1, ensure_ascii=False))
        elif fz["on"]:
            print(f"FREEZE {freeze_text(fz, now)}")
            print("  change nothing in the main checkout, tracked or untracked, until the manager lifts it: "
                  f"{tool()} freeze off --by \"<the manager's line>\"")
        else:
            print(f"no freeze: the main checkout is open ({f.as_posix()} is absent)")
        return 0
    if not a.by:
        raise Refused(f"freeze {a.action} is the manager's: give --by \"<the manager's line>\"")
    key = load_key(d)
    if a.action == "on":
        why = (a.why or "").strip()
        if not why:
            raise Refused("freeze on needs --why: the run it covers, in a few words (\"counted run of G1\")")
        max_s = parse_dur(a.max, unit=True) if a.max else None
        if max_s is not None and max_s > FREEZE_MAX_S:  # freeze_facts reads a longer one as a damaged file
            raise Refused(f"--max {a.max!r} is more than {FREEZE_MAX_S // 86400} days: write how long the run may take (3h)")
        # the state's lock first (board.py holds it from its look for a freeze to its write), then the office's
        with state_locked(d), locked(d):
            roster = read_roster(d)
            mgr = manager_of(d, key, roster, a.by, crew(d, now))
            fz = freeze_facts(d, now)  # read again under the lock: a sweep may have set its own since
            if fz["on"]:
                raise Refused(f"a freeze is already on ({freeze_text(fz, now)}). Lift it first (freeze off), then set "
                              "the new one")
            body = {"by": mgr["id"], "why": why, "lane": a.lane or None, "at": now, "max_s": max_s}
            fp.atomic_write(f, json.dumps(body, ensure_ascii=False) + "\n")
            append_event(d, {"at": now, "id": mgr["id"], "ev": "freeze", "on": True, "why": why,
                             **({"lane": a.lane} if a.lane else {}), **({"max_s": max_s} if max_s is not None else {})})
        print(f"FREEZE on {freeze_text(freeze_facts(d, now), now)}")
        print("  the roster and every `me` say FREEZE from now; tell the crew on the clock (one message each) to "
              "commit only in their own worktrees")
        print(f"  lift it when the run's records are committed: {tool()} freeze off --by \"<your line>\"")
        return 0
    with locked(d):
        roster = read_roster(d)
        mgr = manager_of(d, key, roster, a.by, crew(d, now))
        fz = freeze_facts(d, now)  # read again under the lock: it is this freeze, as it stands now, that is lifted
        if not fz["on"]:
            print("no freeze is on: nothing to lift, nothing written")
            return 0
        if freeze_is_sweeps(fz) and not getattr(a, "force", False):
            raise Refused(f"this freeze is a counted sweep's ({freeze_text(fz, now)}), and the sweep may still be "
                          f"running: see it with `{tool('sweep.py')} status`. A sweep lifts its own freeze at its end; "
                          "lifting it under a running sweep lets a commit into the checkout it measures. If the sweep "
                          "is dead, lift it with: freeze off --force")
        f.unlink(missing_ok=True)
        append_event(d, {"at": now, "id": mgr["id"], "ev": "freeze", "on": False, "was_by": fz["by"],
                         **({"held_s": int(now - fz["at"])} if fz.get("at") is not None else {}),
                         **({"note": a.note} if a.note else {})})
    held = f" after {ago(now - fz['at'])}" if fz.get("at") is not None else ""
    print(f"freeze lifted by {mgr['id']}{held} (it was set by {fz['by']}: {fz['why']}); the main checkout is open")
    return 0


STATE_KINDS = [("shift", dict), ("rota", dict), ("usage", dict), ("now", dict), ("shift.blocks", list), ("rota.slots", list),
               ("usage.points", list), ("decisions", list), ("blockers", list), ("failures", list), ("queue", list),
               ("tooling_known", list)]
_STATE_SAID = set()


def safe_state():
    """(state, what is missing): the state file as a dict, or {} and one sentence when it is absent or unreadable."""
    f = state_file()
    if not f.exists():
        return {}, (f"no state file ({f.as_posix()}): the shift, usage, decisions, blockers and failures were not "
                    f"read; `{tool('board.py')} init` writes one")
    try:
        s = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError) as e:
        return {}, f"the state file cannot be read ({f.as_posix()}: {type(e).__name__}): nothing in it was checked"
    if not isinstance(s, dict):
        return {}, f"the state file is not an object ({f.as_posix()}): nothing in it was checked"
    for path, kind in STATE_KINDS:  # one value of the wrong kind stops no roster: it reads as absent, and is named
        *up, k = path.split(".")
        at = s.get(up[0]) if up else s
        if isinstance(at, dict) and at.get(k) is not None and not isinstance(at[k], kind):
            at.pop(k)
            if path not in _STATE_SAID:
                _STATE_SAID.add(path)
                print(f"office.py: `{path}` in the state file is not {'a list' if kind is list else 'an object'} and was "
                      f"read as absent ({f.as_posix()})", file=sys.stderr)
    return s, None


def _num(v):
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and v == v else None


def _when(v):
    """A usage point's `at` (an ISO time, or epoch seconds) as epoch seconds, or None."""
    if _num(v) is not None:
        return float(v)
    try:
        t = dt.datetime.fromisoformat(str(v).strip().replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    try:
        return (t if t.tzinfo else t.astimezone()).timestamp()
    except (OSError, OverflowError, ValueError):  # a year the host cannot place in its zone
        return None


USAGE_FRESH_S = 4 * 3600  # the round asks for a new usage point when the last is older than this


def usage_facts(state, now):
    """{"stop", "last" (percent or None), "at" (epoch or None), "over", "old"} from state.usage: the last point
    against the stop the state records, else the profile's limits.usage_stop."""
    u = state.get("usage") if isinstance(state.get("usage"), dict) else {}
    stop = _num(u.get("stop"))
    if stop is None:
        stop = _num(prof().get("limits.usage_stop", 80))
    pts = []
    for p in u.get("points") or []:
        at, w = (_when(p.get("at")), _num(p.get("weekly"))) if isinstance(p, dict) else (None, None)
        if at is not None and w is not None:
            pts.append((at, w))
    at, last = pts[-1] if pts else (None, None)
    return {"stop": stop, "last": last, "at": at, "over": bool(last is not None and stop is not None and last >= stop),
            "old": bool(at is None or now - at > USAGE_FRESH_S)}


def usage_text(u, now):
    stop = _num(u.get("stop"))
    stop = "the stop is not a number" if stop is None else f"the stop is {stop:g}%"
    if _num(u.get("last")) is None:
        return f"no usage point recorded; {stop}"
    return f"{u['last']:g}% at {hhmm(u['at'], now)} ({ago(now - u['at'])} ago); {stop}"


def unread_runs(state, c):
    """The workflows that ended with a usage point marked `before` in this week's points and none marked `after`."""
    u = state.get("usage") if isinstance(state.get("usage"), dict) else {}
    seen = {w: {p.get("badge") for p in u.get("points") or [] if isinstance(p, dict) and p.get("when") == w
                and isinstance(p.get("badge"), str)} for w in ("before", "after")}
    return [b["id"] for b in c["badges"] if b["kind"] == "WORKFLOW" and b["status"] == "OUT"
            and b["result"] not in ("cancelled",) and b["id"] in seen["before"] - seen["after"]]


def open_decisions(state):
    return [x for x in state.get("decisions") or [] if isinstance(x, dict) and x.get("status", "open") == "open"]


INBOX = "gm/inbox.jsonl"  # the G.M.'s inbox (gm.py inbox), under the crew office
ASK_EXCEPTIONS = {  # .foundry/rules.md: the three things that still go straight to the user, with a copy to the inbox
    "hook": "a refusal by a hook or a permission prompt", "key": "anything about the key",
    "usage": "a stop at the usage limit"}


def inbox_fold(events):
    """{Q<n>: the question with its status: open, ruled, escalated or closed}, from the inbox's events in order."""
    qs = {}
    for e in events:
        if not isinstance(e, dict) or not isinstance(e.get("id"), str):
            continue
        if e.get("ev") == "ask":
            qs[e["id"]] = dict(e, status="open")
        elif e["id"] in qs and e.get("ev") in ("rule", "escalate", "close"):
            qs[e["id"]].update({k: v for k, v in e.items() if k not in ("ev", "id")})
            qs[e["id"]]["status"] = {"rule": "ruled", "escalate": "escalated", "close": "closed"}[e["ev"]]
    return qs


def jsonl(path):
    """(rows, skipped): a JSON-lines file's objects, and how many other non-blank lines (torn, too deep, not an object)
    were skipped. No file is ([], 0); one that cannot be read or decoded raises. One reader: inbox, gm.py, board.py."""
    try:
        lines = [ln for ln in Path(path).read_text(encoding="utf-8").split("\n") if ln.strip()]
    except FileNotFoundError:
        return [], 0
    rows = []
    for ln in lines:
        with contextlib.suppress(ValueError, RecursionError):
            rows.append(json.loads(ln))
    rows = [r for r in rows if isinstance(r, dict)]
    return rows, len(lines) - len(rows)


def inbox(d):
    """The G.M.'s inbox under the office `d`, folded; a line that cannot be read is skipped, a file that cannot is {}."""
    try:
        return inbox_fold(jsonl(Path(d) / INBOX)[0])
    except (OSError, ValueError):
        return {}


def inbox_named(state, every=False):
    """{Q<n>: D<n>}: the questions an open decision names (the map, brief and round leave them out; one answered or
    withdrawn shows again until closed); `every`: any decision's (decide ask's and a ruling's check)."""
    return {x["inbox"]: x.get("id") for x in state.get("decisions") or [] if isinstance(x, dict)
            and isinstance(x.get("inbox"), str) and x["inbox"] and (every or x.get("status", "open") == "open")}


def gm_on(d, now=None):
    """True when the roster's G.M. is on the clock (at the desk)."""
    try:
        return desk_of(crew(d, now))
    except Exception:
        return False


def desk_of(c):
    """True while a G.M. is at the desk to answer; one gone quiet past its limit (STALE) is not there."""
    return any(b["id"] == c.get("gm") and b.get("role") == "GM" and b.get("on") and b.get("status") != "STALE"
               for b in c["badges"])


def ask_refusal(by, qid, exception, qs, at_desk, named=None):
    """None when `board.py decide ask --by <by>` may file, else the refusal in plain words. It fails closed: only
    the G.M. (GM-n) and the founder (FDR-n), by the first word of --by upper-cased, ask freely; every other --by
    (MGR-n, a misspelt one, a crew badge) is held to the manager's rule: its question goes to the G.M. first
    (.foundry/rules.md), so it is filed only with --from-inbox Q<n> naming a question the G.M. escalated, or one
    still open while no G.M. is at the desk; or with --exception hook|key|usage and --from-inbox naming its copy in
    the inbox: a question still open or escalated, filed by the same --by. `named` ({Q<n>: D<n>}) is the inbox
    questions a decision already names: one question is filed once, whoever files it (the G.M. included)."""
    named = named or {}
    if qid and qid in named:
        return (f"refused: {qid} is already filed as {named[qid]} (board.py decide list); one inbox question is filed "
                f"once. Answer or withdraw {named[qid]}, or file a new question: {tool('gm.py')} inbox ask")
    who = (str(by or "").split() or [""])[0].upper()
    if re.fullmatch(r"(GM|FDR)-\d+", who):
        return None
    ask = f"{tool('gm.py')} inbox ask --from {by} --question \"...\""
    if exception is not None and exception not in ASK_EXCEPTIONS:
        return (f"refused: --exception is one of {', '.join(f'{k} ({v})' for k, v in ASK_EXCEPTIONS.items())}; "
                f"anything else goes to the G.M. first: {ask}")
    if not qid:
        return ("refused: a manager's question goes to the G.M. first, not to the user. File it: " + ask
                + ", then take the next block that does not need it. Ask the user here only after the G.M. escalates it "
                "(--from-inbox Q<n>), or for one of the three that go straight to the user (--exception "
                + "|".join(ASK_EXCEPTIONS) + ", with --from-inbox naming the copy you filed in the inbox)")
    q = qs.get(qid)
    if q is None:
        return f"refused: the inbox has no {qid} ({tool('gm.py')} inbox list); file it first: {ask}"
    if exception:
        # the copy is this question's own: still waiting, and filed by the badge that asks now
        if q["status"] not in ("open", "escalated"):
            return (f"refused: {qid} is {q['status']}; the copy of an --exception question is one still open or "
                    f"escalated that you filed now: {ask}")
        if (str(q.get("from") or "").split() or [""])[0].upper() != who:
            return (f"refused: {qid} was filed by {q.get('from') or 'nobody named'}, not {by}; the copy of an "
                    f"--exception question is one you filed: {ask}")
        return None
    if q["status"] == "escalated" or (q["status"] == "open" and not at_desk):
        return None
    if q["status"] == "open":
        return (f"refused: {qid} is still open at the G.M.'s desk; the G.M. rules on it or takes it to the user. "
                f"Take the next block that does not need it ({tool('gm.py')} inbox show {qid})")
    return (f"refused: {qid} is {q['status']}, not escalated: " + ("the G.M. ruled on it; follow the ruling"
            if q["status"] == "ruled" else "it is settled") + f" ({tool('gm.py')} inbox show {qid})")


def inbox_waiting(qs, named=()):
    """(open, escalated): the inbox's questions still waiting, oldest first, but those `named` (filed as a decision)."""
    row = lambda q: {"id": q["id"], "from": q.get("from"), "at": q.get("at"), "question": str(q.get("question", ""))[:200],
                     "holds": q.get("blocks") or None}
    return tuple([row(q) for q in qs.values() if q["status"] == s and q["id"] not in named] for s in ("open", "escalated"))


def user_blockers(state):
    """The blockers the user must clear: the owner names the user as a word, or there is no owner and the text
    says it waits on the user."""
    out = []
    for b in state.get("blockers") or []:
        if not isinstance(b, dict):
            continue
        owner = b.get("owner")
        if (re.search(r"(?<![\w-])user(?![\w-])", str(owner), re.I) if owner else
                re.search(r"(?<![\w-])the user(?![\w-])", str(b.get("what") or ""), re.I)):
            out.append(b)
    return out


def unfiled_reports(state, reports):
    """The crew's failure reports (R<seq>) that no state.failures entry names in its `from`."""
    filed = set()
    for f in state.get("failures") or []:
        fr = f.get("from") if isinstance(f, dict) else None
        filed.update(str(x) for x in (fr if isinstance(fr, list) else [fr] if fr else []))
    return [r for r in reports if f"R{r['seq']}" not in filed]


def open_failures(state):
    return [f for f in state.get("failures") or [] if isinstance(f, dict) and f.get("status", "open") in ("open", "planned")]


def new_handins(d):
    """(the hand-in files not yet marked seen, every file's stamp): a file is new until a round with --by lists it,
    and new again when a later handin rewrites it."""
    try:
        seen = json.loads((d / SEEN_FILE).read_text(encoding="utf-8")).get("seen", {})
    except (OSError, ValueError, AttributeError):
        seen = {}
    seen = seen if isinstance(seen, dict) else {}
    new, stamps = [], {}
    folder = d / "handins"
    for f in sorted(folder.glob("*.md")) if folder.is_dir() else []:
        if "." in f.stem:  # <id>.<n>.md is an earlier hand-in kept beside the live <id>.md: not a new one
            continue
        try:
            stamp = round(f.stat().st_mtime, 3)
            with open(f, encoding="utf-8", errors="replace") as fh:
                head = fh.readline().strip().lstrip("# ").strip()
        except OSError:
            continue
        stamps[f.name] = stamp
        if seen.get(f.name) != stamp:
            new.append({"file": f.name, "path": f.as_posix(), "at": stamp, "head": head})
    return new, stamps


def journal_standing(d, state, now):
    """(journal.py's facts, None), or (None, why) when the journal cannot be read: never an exception."""
    try:
        import journal
        return journal.facts(d, state, now), None
    except Exception as e:  # the journal never breaks a round or a hand-off
        return None, f"the shift journal could not be read ({type(e).__name__}: {e})"


def round_facts(d, state, missing, now):
    """What needs the manager, most pressing first, as {"needs": [{"kind", "act", "text"}], "notes", "crew",
    "seats", "first", "handins"}. `act` False marks a line that is there to be known, not acted on (a counted run or
    a freeze going as it should)."""
    c = crew(d, now)
    needs, notes = [], [n for n in (missing, clock_note(d)) if n]
    cmd, board = tool(), tool("board.py")

    def need(kind, text, act=True):
        needs.append({"kind": kind, "act": act, "text": text})

    # (a) usage
    u = usage_facts(state, now)
    if u["over"]:
        need("usage", f"usage {u['last']:g}% is at or past the stop at {u['stop']:g}%: start no new work, and ask the "
                      "user whether to go on")
    if u["old"] and not missing:
        last = f"the last is {u['last']:g}% at {hhmm(u['at'], now)}" if u["last"] is not None else "none is recorded"
        need("usage", f"no usage point in the last {USAGE_FRESH_S // 3600} hours ({last}): read the plan's weekly usage "
                      f"and record it, `{board} usage <percent>`")
    for bid in unread_runs(state, c):
        need("usage", f"the workflow {bid} has ended and has a usage reading from before it and none from after: read the "
                      f"week's usage and record it, `{board} usage <percent> --badge {bid} --when after`")
    # (b) what waits on the user
    for x in open_decisions(state):
        before = f" (needed before {x['needed_before']})" if x.get("needed_before") else ""
        need("decision", f"{x.get('id', '?')} waits on the user{before}: {str(x.get('question', ''))[:160]}: ask the user, "
                         "in the open, with the options")
    for b in user_blockers(state):
        need("blocker", f"a blocker waits on the user: {str(b.get('what', ''))[:160]}: ask the user")
    qo, qe = inbox_waiting(inbox(d), inbox_named(state))  # one a decision names is listed with the decisions
    desk = desk_of(c)
    for q in qo:
        need("inbox", f"{q['id']} waits at the G.M.'s desk: {q['question'][:160]}: " + (
            "take the next block that does not need it" if desk else "no G.M. is at the desk: file it at once with "
            f"`{board} decide ask --by {c.get('manager') or 'MGR-n'} --from-inbox {q['id']} ...`, then ask the user"), act=not desk)
    for q in qe:
        need("inbox", f"{q['id']} was escalated to the user by the G.M.: {q['question'][:160]}", act=False)
    # (c) a counted run or a freeze
    rq = rq_facts(d, now)
    for s in sweeps_of(rq, now):
        if s["dead"]:
            need("counted", f"the counted run {s['id']} looks dead (its hold on {res_name()} is past its limit, since "
                            f"{hhmm(s['since'], now)}): check the session that started it, then free the seat with "
                            f"`{tool('rq.py')} force-release`")
        else:
            need("counted", f"the counted run {s['id']} is in the queue of {res_name()}: change nothing in the main "
                            "checkout until it ends and its records are committed", act=False)
    for bid in unmarked_counted(rq):
        need("counted", f"{bid} holds or waits for the whole of {res_name()} under a plain id: if it is a counted run, "
                        f"freeze the main checkout (`{cmd} freeze on`) until it ends")
    fz = c["freeze"]
    if fz["on"] and fz["stale"]:
        need("freeze", f"the freeze {freeze_text(fz, now)}: check the run it covers; when its records are committed, "
                       f"`{cmd} freeze off`")
    elif fz["on"]:
        need("freeze", f"a freeze is in force {freeze_text(fz, now)}: change nothing in the main checkout; lift it when "
                       f"the run's records are committed (`{cmd} freeze off`)", act=False)
    # (d) failure reports not filed
    for r in unfiled_reports(state, c["reports"]) if not missing else []:
        where = " ".join(str(r[k]) for k in ("lane", "verdict") if r.get(k))
        need("report", f"R{r['seq']} from {r['id']} is not filed ({(where + ': ') if where else ''}"
                       f"{str(r.get('what', ''))[:120]}): file it, `{board} fail --from R{r['seq']} --what \"...\"`")
    if missing and c["reports"]:
        notes.append(f"{len(c['reports'])} failure report(s) in the time clock could not be checked against the state's failures")
    # (e) new hand-ins
    new, stamps = new_handins(d)
    for h in new:
        need("handin", f"a new hand-in, {h['file']} ({h['head'] or 'no heading'}; written {hhmm(h['at'], now)}): read it "
                       f"({h['path']}), then merge its commits or send it back")
    # (f) the crew
    for b in c["badges"]:
        if b["role"] in TOP:
            continue
        who = f"{b['id']} {b['name']} ({title_text(b)})"
        sess = (f"it runs in {host_words(b)}" if b["kind"] == "WORKFLOW" else
                f"session {b['session']}" if b.get("session") else "no session recorded")
        if b["status"] in ("STALE", "OVERDUE"):
            need("crew", f"{who} is {b.get('status_text') or b['status']}, last heard {hhmm(b['heard'], now)} ({sess}): "
                         "look at its session, then message it or clock it out as lost")
        if b["kind"] == "SESSION" and not b.get("session") and b["status"] in ("HIRED", "UP", "STALE", "OVERDUE"):
            need("crew", f"{who} is a session badge with no session: start or re-badge a bench and record it, "
                         f"`{cmd} assign {b['id']} --session local_...`, or clock it out")
    # (f2) rotation: one line when a SPENT session or a short pool exists
    try:
        rf = rotate_facts(d, state, now, quick=True, c=c)
    except Exception as e:  # the rotation list never breaks a round
        rf = None
        notes.append(f"the rotation list could not be read ({type(e).__name__}: {e})")
    spent = [r["id"] for r in rf["rows"] if r["word"] == "SPENT"] if rf else []
    if spent or (rf and rf["short"]):
        need("rotate", (f"{len(spent)} SPENT session(s) can be retired ({', '.join(spent[:6])}" + (" …" if len(spent) > 6 else "")
                        + "). " if spent else "") + (rf["sentence"] + " " if rf["short"] else "")
             + f"See `{cmd} rotate --by \"<your line>\"`")
    # (g) the journal's plan
    jf, why = journal_standing(d, state, now)
    if why:
        notes.append(why)
    elif jf["state"] == "DUE":
        need("journal", f"the shift journal's plan is due (since {hhmm(jf['due'], now)}; {len(jf['unplanned'])} with no "
                        f"plan, {len(jf['pending'])} awaiting approval): `{tool('journal.py')} ready`, then ask the user "
                        "to approve it")
    elif jf["state"] == "READY":
        need("journal", f"the shift journal's plan waits for the user's approval ({len(jf['pending'])} entries"
                        f"{', ' + str(jf['file']) if jf.get('file') else ''}): ask the user, then record the words with "
                        f"`{tool('journal.py')} approve`")
    # (h) a large time clock, said only near a slot's start or end, when the archive has enough to move
    if size := large_clock(d, state, now):
        day = f"{local(now):%Y-%m-%d}"
        if (n := len(archivable(d, c, day_start(day))[0])) >= CLOCK_MOVE_MIN:
            need("clock", f"the time clock is {size / 1e6:.1f} MB, and every command of the office reads it whole: move the {n} old "
                          f"progress post(s) out at this slot boundary, `{cmd} clock archive --before {day} --by \"<your line>\"`")
    rows = []
    for b in headcount(c):
        eta = f"finish ~{hhmm(b['eta'], now)}" if b.get("eta") else "no estimate"
        rows.append({"id": b["id"], "name": b["name"], "title": title_of(b), "role": b["role"], "kind": b["kind"],
                     "status": b["status"], "pct": b["pct"], "eta": b.get("eta"), "heard": b.get("heard"),
                     "session": b.get("session"),
                     "text": f"{b['id']} {b['name']} {title_text(b)} {b['kind'].lower()}: "
                             f"{b.get('status_text') or b['status']} {b['pct']}% {eta}; heard {hhmm(b['heard'], now)}"
                             + (f"; {res_name()}: {b['vm']}" if b.get("vm") else "")
                             + (f"; {workflow_text(b)}; runs in {host_words(b)}" if b["kind"] == "WORKFLOW" else
                                f"; {b.get('session') or 'no session'}")})
    seats = []
    if has_resource():
        held = {h["lane"]: h for h in rq["holds"]}
        for s in rq["seats"]:
            h = held.get(s)
            seats.append({"seat": s, "id": h["id"] if h else None, "overdue": bool(h and h["overdue"]),
                          "text": (f"seat {s}: {h['id']} since {hhmm(h['since'], now)} ({int((now - h['since']) // 60)} of "
                                   f"{int(h['max'] // 60)} min{', OVERDUE' if h['overdue'] else ''}): {h['job']}") if h
                                  else f"seat {s}: free"})
        if rq["queue"]:
            seats.append({"seat": None, "id": None, "overdue": False,
                          "text": f"waiting ({len(rq['queue'])}): " + ", ".join(e["id"] for e in rq["queue"])})
    acts = [n for n in needs if n["act"]]
    first = acts[0]["text"] if acts else "nothing needs you; end the turn"
    return {"at": now, "office": d.as_posix(), "manager": c.get("manager"), "needs": needs, "notes": notes,
            "crew": rows, "seats": seats, "usage": u, "freeze": fz, "first": first,
            "inbox": {"open": qo, "escalated": qe, "gm_at_desk": desk},
            "handins": [h["file"] for h in new], "_stamps": stamps, "_crew": c}


def cmd_round(a, d, now):
    """The manager's wake-up in one command: what needs the manager, most pressing first, then the crew and the
    seats, then the first thing to do. Without --by it writes nothing; with --by it also posts the manager's
    heartbeat and marks the listed hand-ins seen."""
    state, missing = safe_state()
    mgr = None
    if a.by:  # checked before anything is printed, so a wrong line writes and prints nothing
        mgr = manager_of(d, load_key(d), read_roster(d), a.by, crew(d, now))
    r = round_facts(d, state, missing, now)
    stamps, c = r.pop("_stamps"), r.pop("_crew")
    wrote = None
    if mgr:
        me = next(b for b in c["badges"] if b["id"] == mgr["id"])
        acts = sum(1 for n in r["needs"] if n["act"])
        with locked(d):
            append_event(d, {"at": now, "id": mgr["id"], "ev": "progress", "pct": me["pct"],
                             "note": f"round: {acts} to act on" if acts else "round: nothing to act on"})
            if r["handins"]:
                try:
                    seen = json.loads((d / SEEN_FILE).read_text(encoding="utf-8")).get("seen", {})
                except (OSError, ValueError, AttributeError):
                    seen = {}
                seen = {k: v for k, v in (seen if isinstance(seen, dict) else {}).items() if k in stamps}
                seen.update({name: stamps[name] for name in r["handins"]})
                fp.atomic_write(d / SEEN_FILE, json.dumps({"seen": seen, "at": now, "by": mgr["id"]}, indent=1) + "\n")
        wrote = {"heartbeat": mgr["id"], "handins_seen": r["handins"]}
    r["by"], r["wrote"] = (mgr["id"] if mgr else None), wrote
    bw = branch_warning()  # first in the output, and only when the branches differ
    if a.json:
        print(json.dumps({**({"branch_warning": bw} if bw else {}), **r}, indent=1, ensure_ascii=False))
        return 0
    if bw:
        print(bw)
    print(f"Round at {local(now):%Y-%m-%d %H:%M} ({d.as_posix()}); manager {r['manager'] or 'none appointed'}")
    print(f"  needs you ({len(r['needs'])}):" if r["needs"] else "  needs you: nothing")
    for i, n in enumerate(r["needs"], 1):
        print(f"    {i}. [{n['kind']}] {n['text']}" + ("" if n["act"] else "  (to know, nothing to do)"))
    for n in r["notes"]:
        print(f"  note: {n}")
    print(f"  usage: {usage_text(r['usage'], now)}")
    print(f"  crew ({len(r['crew'])}):" if r["crew"] else "  crew: nobody hired or on the clock")
    for b in r["crew"]:
        print(f"    {b['text']}")
    if r["seats"]:
        print(f"  {res_name()}:")
        for s in r["seats"]:
            print(f"    {s['text']}")
    if wrote:
        print(f"  posted {mgr['id']}'s heartbeat" + (f"; marked seen: {', '.join(r['handins'])}" if r["handins"] else ""))
    else:
        print(f"  nothing written (no --by): `{tool()} round --by \"<your line>\"` posts your heartbeat and marks the "
              "hand-ins seen")
    print(f"first: {r['first']}")
    return 0


# --- rotation: who is spent, who may not be retired, how many fresh seats the next block needs ---
LIVE = ("HIRED", "UP", "STALE", "OVERDUE")
BENCH_READY = re.compile(r"\bBENCH-READY Bench \S+ session ([\w-]+) cleared at (?:(\d{4}-\d\d-\d\d) )?(\d\d:\d\d); context Messages \d")
CONTEXT_NOTE = re.compile(r"\bmy context\s*(\d{1,3})\s*%", re.I)
ROTATE_CANNOT = ("It cannot know whether a session is running, pinned or open on the user's screen (the app answers "
                 "that: get_session, and archive_session refuses such a one), nor how full its context is (only the "
                 "session itself can read that; `context` above is its own newest `my context N%` note).")


def newest_handoffs(d):
    """The newest hand-off file in each place one is written: <office>/briefs/handoff-*.md (office.py handoff) and
    the profile's handoff folder (*.md, not its subfolders)."""
    out = []
    for folder, pat in ((Path(d) / "briefs", "handoff-*.md"), (prof().path("handoff"), "*.md")):
        try:
            fs = [f for f in folder.glob(pat) if f.is_file()] if folder.is_dir() else []
            if fs:
                out.append(max(fs, key=lambda f: f.stat().st_mtime))
        except OSError:
            continue
    return out


def retired_sessions(events):
    """{session id: its retire event} from the time clock."""
    return {e["session"]: e for e in events if e.get("ev") == "retire" and e.get("session")}


def ready_benches(events, badges):
    """The cleared benches with no badge: a manager's progress note holds the line /foundry-bench sends (its SKILL.md,
    step 6), whose clearing is later than the minute the session's last badge left it, and it was never retired. A line
    quoted later proves nothing new: a time with no date is of the day of the note that first gave it."""
    sess = {b["id"]: b.get("session") for b in badges}
    mgrs = {b["id"] for b in badges if b["role"] == "MANAGER"}
    cleared, left = {}, {}
    for e in events:
        at = f"{local(e['at']):%Y-%m-%d %H:%M}"
        if e["ev"] == "progress" and e["id"] in mgrs:
            for s, day, hm in BENCH_READY.findall(str(e.get("note") or "")):
                when = f"{day or at[:10]} {hm}"
                if when <= at:
                    cleared.setdefault((s, day, hm), when)
        elif e["ev"] in ("assign", "out"):
            left.update(dict.fromkeys((e.get("old"), e.get("new") or sess.get(e["id"])), at))
    out = {b.get("session") for b in badges if b["status"] in LIVE} | set(retired_sessions(events))
    return list(dict.fromkeys(s for (s, _, _), when in cleared.items() if s not in out and when > left.get(s, "")))


def block_session_hires(state):
    """(hires, the block's title, the text they were read from) for the next block: the shift's first block not
    done or skipped, else the first block of the first queued shift's file. The count is an estimate: the times the
    block's `time` text says "session" (as in "a reviewer in an own session"), "no session" left out."""
    sh = state.get("shift") if isinstance(state.get("shift"), dict) else {}
    nxt = next((b for b in sh.get("blocks") or [] if isinstance(b, dict) and b.get("status") not in ("done", "skipped")), None)
    if nxt is None:
        q = next((x for x in state.get("queue") or [] if isinstance(x, dict) and x.get("id")), None)
        try:
            doc = json.loads((prof().path("handoff") / "shifts" / f"{q['id']}.json").read_text(encoding="utf-8")) if q else {}
            nxt = next((b for b in doc.get("blocks") or [] if isinstance(b, dict)), None)
        except (OSError, ValueError, TypeError):
            nxt = None
    if nxt is None:
        return 0, None, ""
    text = str(nxt.get("time") or "")
    return len(re.findall(r"(?<!\bno )\bsessions?\b", text, re.I)), str(nxt.get("title") or "(no title)"), text


def rotate_facts(d, state, now, quick=False, c=None):
    """The rotation list as {"rows", "idle", "need", "block", "short", "retired", "sentence"}. One row per session the
    roster knows, for the newest badge on it: SPENT, HOLD with its reasons, or NEVER. It reads the roster, the time
    clock, the hand-ins folder, the state and git, and writes nothing. quick: stop at a row's first HOLD reason (the
    round's one line needs only the words)."""
    c = c or crew(d, now)
    # the whole list prints how many notes a badge posted, so it reads what `clock archive` moved out too
    events = [e for e in read_events(d, archived=not quick) if e["at"] <= now]
    retired = retired_sessions(events)
    fz, vm = c["freeze"], c["vm"]
    counted = {t.split(" ")[0] for t in vm["sweeps"]} | set(vm.get("unmarked") or [])
    try:
        qs = inbox(d)
    except Exception:
        qs = {}
    mb, main = main_branch(), main_checkout()
    texts = None
    sessions = {}
    for b in c["badges"]:
        if b.get("session"):
            sessions.setdefault(b["session"], []).append(b)
    rows = []
    for sess, held in sessions.items():
        if sess in retired:
            continue
        b, bid = held[-1], held[-1]["id"]
        mine = [e for e in events if e.get("for", e["id"]) == bid]
        prog = [e for e in events if e["id"] == bid and e["ev"] == "progress"]
        ctx = next(((int(m.group(1)), e["at"]) for e in reversed(prog) if (m := CONTEXT_NOTE.search(str(e.get("note") or "")))), None)
        row = {"id": bid, "name": b["name"], "role": b["role"], "session": sess, "earlier": len(held) - 1,
               "status": b["status"], "notes": len(prog), "context": ctx, "branch": None, "tip": None, "worktree": None}
        if b["role"] in SOLO or (b["role"] == "MANAGER" and bid == c.get("manager") and b["status"] in LIVE):
            row.update(word="NEVER", why=["the founder" if b["role"] == "FOUNDER" else "the G.M." if b["role"] == "GM"
                                          else "the manager on the clock"])
            rows.append(row)
            continue
        why = []
        for kind, what in (("WORKFLOW", "the workflow"), ("TEMP", "the temp")):
            hosted = [x["id"] for x in c["badges"] if x["kind"] == kind and x["on"] and x.get("host_session") == sess]
            if hosted:
                why.append(f"{what} {', '.join(hosted)} runs in it and ends with it")
        if b["status"] in LIVE:
            why.append("on the clock" if b["status"] != "HIRED" else "hired, not clocked in yet")
        hi = next((e for e in reversed(mine) if e["ev"] == "handin"), None)
        try:
            hf = (Path(d) / "handins" / f"{bid}.md").read_text(encoding="utf-8", errors="replace") if hi else ""
        except OSError:  # moved by a hand-in at this moment, or not readable
            hf = ""
        if b["role"] == "MANAGER":
            if not any(e["ev"] == "handoff" and e["id"] == bid for e in events):
                why.append("no hand-off written")
        elif not hf:
            why.append("its hand-in file is missing or cannot be read" if hi else "no hand-in filed")
        elif not hi.get("ok"):
            why.append("its newest hand-in check is NOT READY")
        elif not hi.get("report", "## The employee's report" in hf):  # an event from before the `report` key: the file says
            why.append("its hand-in has no report")
        if hi and not (quick and why):
            wt, br = hi.get("worktree"), str(hi.get("branch") or "")
            if not wt:  # a hand-in from before the time clock kept the worktree: its file names it
                m = re.search(r"^- worktree: (.+?)(?: \(the main checkout\))?$", hf, re.M)
                wt = m.group(1).strip() if m else None
            rc, tip = git(["rev-parse", "--verify", "--quiet", f"refs/heads/{br}"], main, timeout=20) if br else (1, "")
            tip = tip.strip() if rc == 0 else str(hi.get("tip") or "")
            row.update(branch=br or None, tip=tip[:8] or None, worktree=wt)
            if wt and Path(wt).is_dir() and Path(wt).resolve() != Path(main).resolve():
                rc, st = git(["status", "--porcelain", "--untracked-files=all"], wt, timeout=30)
                n = len([x for x in st.splitlines() if x.strip()]) if rc == 0 else None
                if n is None:
                    why.append(f"its worktree {wt} cannot be read by git")
                elif n:
                    why.append(f"worktree dirty ({n} changed file{'s' if n != 1 else ''} in {wt})")
            if br and br != mb:
                merged = bool(tip) and git(["merge-base", "--is-ancestor", tip, mb], main, timeout=20)[0] == 0
                if not merged:
                    if texts is None:
                        texts = []
                        for f in newest_handoffs(d):
                            try:
                                texts.append(f.read_text(encoding="utf-8", errors="replace"))
                            except OSError:
                                pass
                    if not any(br in t for t in texts):
                        why.append(f"branch {br} at {tip[:8] or '?'} is neither merged into {mb} nor named in the newest "
                                   "hand-off")
        if fz["on"]:
            why.append(f"a freeze is on (set by {fz['by']}): nothing is retired while it is")
        jobs = sorted({e["id"] for e in vm["holds"] + vm["queue"] if e["id"] == bid or e["id"].startswith(bid + "-")})
        if jobs:
            why.append(f"{'a counted run' if set(jobs) & counted else 'a job'} of its own is queued or running "
                       f"({', '.join(jobs)})")
        asks = [q["id"] for q in qs.values() if q.get("status") in ("open", "escalated")
                and (str(q.get("from") or "").split() or [""])[0].upper() == bid]
        if asks:
            why.append(f"a question of its own waits at the desk ({', '.join(asks)})")
        row.update(word="HOLD" if why else "SPENT", why=why)
        rows.append(row)
    idle = ready_benches(events, c["badges"])
    need, title, text = block_session_hires(state)
    short = max(0, need - len(idle))
    off = [r["word"] for r in rows if r["status"] not in LIVE and r["session"] not in idle]
    knows = (f"the roster knows {len(idle)} cleared bench(es) with no badge ({off.count('HOLD')} HOLD and "
             f"{off.count('SPENT')} SPENT session(s) are not counted as idle)")
    ask = (f"please open {short} new session(s) titled `Bench <n> (waits for a badge)` and type /foundry-bench in each."
           if short else "no new session is needed for it.")
    sentence = (f"No next block is planned, so no session hire is counted; {knows}." if title is None else
                f"The next block ({title[:60]}) needs about {need} session hire(s) (an estimate read from its time text) "
                f"and {knows}: {ask}" if need else f"The time text of the next block ({title[:60]}) names no session hire "
                f"(an estimate: one it does not name is not counted); {knows}.")
    return {"rows": rows, "idle": idle, "need": need, "need_is": "an estimate read from block_text",
            "block": title, "block_text": text, "short": short, "retired": len(retired), "sentence": sentence}


def rotate_line(r, now):
    ctx = (f"context {r['context'][0]}% ({ago(now - r['context'][1])} ago)" if r["context"] else "context not posted")
    head = f"{r['word']:<5} {r['id']} {r['name']} ({r['role'].lower()}), session {r['session']}"
    tail = (f"; branch {r['branch']} at {r['tip']}" if r.get("branch") else "") + f"; {ctx}; {r['notes']} progress note(s)"
    tail += f"; {r['earlier']} earlier badge(s) on it" if r["earlier"] else ""
    return head + (": " + "; ".join(r["why"]) if r["why"] else "") + tail


def cmd_rotate(a, d, now):
    """The rotation list. Reads; writes nothing."""
    state, missing = safe_state()
    manager_of(d, load_key(d), read_roster(d), a.by, crew(d, now))
    f = rotate_facts(d, state, now)
    if a.json:
        print(json.dumps(f, indent=1, ensure_ascii=False))
        return 0
    print(f"Rotation at {local(now):%Y-%m-%d %H:%M} ({d.as_posix()}): {len(f['rows'])} session(s), "
          f"{sum(r['word'] == 'SPENT' for r in f['rows'])} SPENT; {f['retired']} retired before")
    for r in f["rows"]:
        print(f"  {rotate_line(r, now)}")
    if not f["rows"]:
        print("  no badge on the roster has a session")
    print(f"idle benches in the roster (cleared, no badge): {len(f['idle'])}"
          + (f": {', '.join(f['idle'])}" if f["idle"] else "") + " (a bench counts once a progress note of the "
          "manager's holds its BENCH-READY line, cleared after its last badge; check the clear in the app before a badge)")
    print(f"next block's session hires, an estimate: {f['need']}"
          + (f" (the word in its time text: \"{f['block_text'][:120]}\")" if f["block"] else ""))
    print(f["sentence"])
    if missing:
        print(f"note: {missing}")
    print(ROTATE_CANNOT)
    return 0


def worktree_list(main):
    """Every worktree git has registered, the main one first: [{"path", "head", "branch", "bare", "detached", "locked",
    "prunable"}]; `locked` and `prunable` hold git's reason, or None. One git command."""
    rc, out = git(["worktree", "list", "--porcelain", "-z"], main)
    end = "\0"
    if rc not in (0, None):  # git before 2.36 has no -z
        rc, out = git(["worktree", "list", "--porcelain"], main)
        end = "\n"
    if rc != 0:
        raise Refused(f"git cannot list the worktrees of {main.as_posix()}: is it a git checkout?")
    rows = []
    for part in out.split(end + end):
        keys = dict((l.split(" ", 1) + [""])[:2] for l in part.split(end) if l)
        if "worktree" in keys:
            rows.append({"path": keys["worktree"], "head": keys.get("HEAD", ""),
                         "branch": keys.get("branch", "").removeprefix("refs/heads/"), "bare": "bare" in keys,
                         "detached": "detached" in keys, "locked": keys.get("locked"), "prunable": keys.get("prunable")})
    return rows


def same_path(p):
    """A path in the one spelling two of them are compared in."""
    return os.path.normcase(os.path.realpath(str(p)))


def shell_path(p):
    """A path as one word of a command line that is to be pasted."""
    if re.fullmatch(r"[\w./:+@%=-]+", p):
        return p
    return f'"{p}"' if os.name == "nt" or not re.search(r"[\"$`!\\]", p) else shlex.quote(p)


def live_worktrees(d, c):
    """(what the badges on the clock are known to work in: [(badge id, how the office knows, a test of a worktree's
    path and branch)], by badge id those it knows nothing of). A badge is tied to a worktree by a hand-in from it (its own,
    or an earlier badge's of its session), by a run folder it posted, by its job's text and by its notes."""
    live = [b for b in c["badges"] if b["status"] in LIVE and b["role"] not in SOLO]
    sess = {b["id"]: b.get("session") for b in c["badges"]}
    events, ties, main = read_events(d), [], same_path(main_checkout())
    for e in events:
        who = e.get("for", e["id"]) if e["ev"] == "handin" else e["id"]
        for b in live:
            if who != b["id"] and not (e["ev"] == "handin" and b.get("session") and sess.get(who) == b["session"]):
                continue
            if e["ev"] == "handin" and e.get("worktree"):
                at = same_path(e["worktree"])
                ties.append((b["id"], "handed in from it" if who == b["id"] else f"its session handed in from it as {who}",
                             lambda path, branch, at=at: path == at))
            elif e["ev"] == "progress" and e.get("run"):
                run = same_path(e["run"])
                ties.append((b["id"], "posted a run folder in it",
                             lambda path, branch, run=run: run.startswith(path.rstrip(os.sep) + os.sep)))
    for b in live:
        job = " ".join(str(b.get(k) or "") for k in ("job", "done_when", "files"))
        notes = " ".join(str(e.get("note") or "") for e in events if e["id"] == b["id"])
        for how, text in (("its job names it", job), ("a note it posted names it", notes)):
            text = os.path.normcase(text).replace("\\", "/")

            def named(path, branch, text=text):
                # the branch as a word, a remote's copy of it too; the folder whole or from the main checkout, and what is in it
                spots = [path]
                try:
                    spots.append(os.path.relpath(path, main))
                except ValueError:  # another drive
                    pass
                names = [(r"(?:refs/heads/|(?:refs/remotes/)?origin/)?", os.path.normcase(branch), r"(?![\w/-])")] if branch else []
                names += [(r"(?:\./)?", x, r"(?![\w-])") for x in spots]
                # `in` first: with hundreds of worktrees most names are in no text, and a pattern costs far more
                return any(x in text and re.search(r"(?<![\w./-])" + pre + re.escape(x) + post, text)
                           for pre, x, post in ((a, x.replace("\\", "/"), z) for a, x, z in names))
            ties.append((b["id"], how, named))
    return live, ties


def never_moved(common, branch, head, main_head):
    """True when no commit was ever made on the branch: its log has the one line of its birth. With no log to read, when it
    stands where the main branch does."""
    try:
        with open(common / "logs" / "refs" / "heads" / branch, "rb") as fh:
            return sum(1 for _ in fh) <= 1
    except (OSError, ValueError):
        return head == main_head


def worktree_facts(d, now):
    """{"main", "main_branch", "removable": [...], "held": [...], "notes"}: every worktree but the main checkout. One git
    command lists them, one names the merged branches, and git's status runs only in those nothing else holds."""
    main, mb, c = main_checkout(), main_branch(), crew(d, now)
    rows = worktree_list(main)
    rc, out = git(["for-each-ref", f"--merged=refs/heads/{mb}", "--format=%(objectname) %(refname)", "refs/heads"], main)
    if rc != 0:
        raise Refused(f"git cannot say which branches are merged into {mb}: is there such a branch in {main.as_posix()}? (the "
                      "profile's main_branch)")
    merged = {name.removeprefix("refs/heads/"): sha for sha, name in (l.split(" ", 1) for l in out.splitlines() if " " in l)}
    rc, common = git(["rev-parse", "--git-common-dir"], main)
    common = main / common.strip()  # an absolute answer stands as it is
    live, ties = live_worktrees(d, c)
    here = [same_path(x) for x in (Path.cwd(), ROOT)]
    rel = prof().rel("office")  # an office named by its whole path is in no worktree: there the usual place is looked at
    private = (fp.DEFAULTS["paths"]["office"] if os.path.isabs(rel) else rel).strip("/") + "/private"
    runs = {}
    for e in read_events(d):
        if e["ev"] == "progress" and e.get("run"):
            runs.setdefault(same_path(e["run"]), e["id"])
    out_rows, tied = [], set()
    for n, w in enumerate(rows):
        path = same_path(w["path"])
        if n == 0 or path == same_path(main):
            continue
        br, why, notes = w["branch"], [], []
        under = path.rstrip(os.sep) + os.sep
        names = {}
        for bid, how, test in ties:
            if test(path, br):
                names.setdefault(bid, how)
        tied |= set(names)
        if w["locked"] is not None:
            why.append("locked" + (f" ({w['locked']})" if w["locked"] else ""))
        if w["prunable"] is not None or not Path(w["path"]).is_dir():
            why.append("its folder is gone: `git worktree prune` drops the entry")
        if not br:
            why.append(f"a detached HEAD at {w['head'][:8]}: it has no branch to check, and none keeps its commits")
        elif br == mb:
            why.append(f"it has the main branch {mb} checked out")
        elif br not in merged:
            why.append(f"branch {br} is not merged into {mb} (when it was squash-merged or copied over, git cannot tell: look "
                       "yourself)")
        why += [f"{bid} is on the clock: {how}" for bid, how in names.items()]
        if any((x + os.sep).startswith(under) for x in here):
            why.append("this command runs in it")
        try:
            if any((Path(w["path"]) / private).iterdir()):
                why.append(f"{private}/ holds files git ignores: copy them to the main checkout first")
        except OSError:
            pass
        n_runs = sorted({bid for r, bid in runs.items() if r.startswith(under) and Path(r).is_dir()})
        if n_runs:
            notes.append(f"a run folder {', '.join(n_runs)} posted goes with it")
        out_rows.append({"path": w["path"], "branch": br or None, "head": w["head"][:8], "why": why, "notes": notes,
                         "fresh": bool(br in merged and br != mb and not why
                                       and never_moved(common, br, merged[br], merged.get(mb)))})
    lost = [b["id"] for b in live if b["role"] != "MANAGER" and b["id"] not in tied]
    for r in out_rows:
        if r.pop("fresh"):
            if lost:
                r["why"].append(f"no commit was ever made on it, and the office knows no worktree of {', '.join(lost)}, on the "
                                "clock: it may be a new one")
            else:
                r["notes"].append("no commit was ever made on it")
    asked = [r for r in out_rows if not r["why"]]

    def status(r):  # no lock taken: the worktree's own session may be at work in it
        return git(["--no-optional-locks", "status", "--porcelain", "-z", "--untracked-files=normal"], r["path"])

    with ThreadPoolExecutor(max_workers=8) as pool:
        for r, (rc, st) in zip(asked, pool.map(status, asked)):
            n = len([x for x in st.split("\0") if x])
            if rc != 0:
                r["why"].append("git cannot read its state" + (" in time" if rc is None else ""))
            elif n:
                r["why"].append(f"not clean ({n} changed or untracked: first {st.split(chr(0))[0][3:]})")
    go = [{**r, "remove": f"git worktree remove {shell_path(r['path'])}"} for r in out_rows if not r["why"]]
    notes = []
    if lost and go:
        notes.append(f"the office knows no worktree of {', '.join(lost)}, on the clock: ask before you remove one they may "
                     "be in")
    if go and c["freeze"]["on"]:
        notes.append(f"a freeze is on (set by {c['freeze']['by']}): remove nothing until it is lifted")
    return {"main": main.as_posix(), "main_branch": mb, "removable": [{k: v for k, v in r.items() if k != "why"} for r in go],
            "held": [r for r in out_rows if r["why"]], "notes": notes}


def cmd_worktrees(a, d, now):
    """The finished worktrees, each with the line that removes it, and the others with what holds them. Reads only."""
    f = worktree_facts(d, now)
    if a.json:
        print(json.dumps(f, indent=1, ensure_ascii=False))
        return 0
    print(f"Worktrees of {f['main']}: {len(f['removable'])} finished (merged into {f['main_branch']}, clean, named by no badge on "
          f"the clock), {len(f['held'])} held")
    for r in f["removable"]:
        print(f"  {r['remove']}")
        print(f"      branch {r['branch']} at {r['head']}" + "".join(f"; {x}" for x in r["notes"]))
    if f["held"]:
        print("held:")
    for r in f["held"]:
        print(f"  {r['path']} ({r['branch'] or 'no branch'}): {'; '.join(r['why'])}")
    for x in f["notes"]:
        print(f"note: {x}")
    if f["removable"]:
        print("Nothing was removed. Run the lines in the main checkout, on the user's word: the branch stays; files git ignores "
              "(run folders, builds) go with the folder")
    return 0


def cmd_retire(a, d, now):
    """Record that the manager archived a SPENT session; refused for any other."""
    if not a.archived:
        raise Refused("retire records an archive already made: archive the session in the app first, then pass --archived")
    if not (a.words or "").strip():
        raise Refused("--words is required: the user's word that allowed archiving this session, quoted")
    state, _ = safe_state()
    key = load_key(d)
    with locked(d):
        mgr = manager_of(d, key, read_roster(d), a.by, crew(d, now))
        f = rotate_facts(d, state, now)
        row = next((r for r in f["rows"] if r["id"] == a.id), None)
        if row is None:
            raise Refused(f"{a.id} is not on the rotation list: it has no session recorded, a newer badge holds its "
                          f"session, or its session is already retired (`{tool()} rotate --by ...`)")
        if row["word"] != "SPENT":
            raise Refused(f"{a.id} reads {row['word']} on the rotation list, not SPENT: {'; '.join(row['why'])}. Only a "
                          "SPENT session is retired")
        append_event(d, {"at": now, "id": mgr["id"], "ev": "retire", "for": a.id, "session": row["session"],
                         "branch": row.get("branch"), "tip": row.get("tip"), "worktree": row.get("worktree"),
                         "words": a.words.strip(), "archived": True})
    print(f"{a.id}'s session {row['session']} recorded as archived by {mgr['id']} at {hhmm(now, now)}"
          + (f"; branch {row['branch']} at {row['tip']}" if row.get("branch") else "")
          + f"; the user's word: \"{a.words.strip()}\". assign refuses this session for a new badge from now on")
    return 0


def free_path(p):
    """`p` when no file is there, else the first of <stem>-2, <stem>-3, ... that is free: nothing is overwritten."""
    if not p.exists():
        return p
    n = 2
    while p.with_name(f"{p.stem}-{n}{p.suffix}").exists():
        n += 1
    return p.with_name(f"{p.stem}-{n}{p.suffix}")


def cmd_handoff(a, d, now):
    """Write the next manager's hand-off brief as Markdown: what the office and the state know, and three sections
    the manager fills by hand. Never overwrites: a second call writes <name>-2."""
    state, missing = safe_state()
    key = load_key(d)
    c = crew(d, now)
    mgr = manager_of(d, key, read_roster(d), a.by, c)
    slot = mgr.get("slot") or slot_at(rota_slots(state), now)[0]
    if a.out:
        out = Path(a.out).expanduser()
        out = out if out.is_absolute() else Path.cwd() / out
        if not out.parent.is_dir():
            raise Refused(f"--out {a.out}: its folder does not exist")
    else:
        out = d / "briefs" / f"handoff-{token(slot, 12).lower()}-{local(now):%Y%m%d}.md"
    fill = lambda what: [f"_Fill by hand: {what}_", "", "- "]
    L = [f"# Hand-off brief: {slot} slot, {local(now):%Y-%m-%d %H:%M}",
         "",
         f"Written by {mgr['id']} {mgr['name']} with `office.py handoff` for the next manager. The office and the state "
         "filled what they know; the three sections at the end are the manager's to write.",
         ""]
    if missing:
        L += [f"**Missing:** {missing}", ""]
    L += ["## Now", ""]
    nw = state.get("now") if isinstance(state.get("now"), dict) else {}
    shown = [(k, str(nw.get(k) or "").strip()) for k in ("headline", "position", "tree", "plan_file")]
    L += [f"- {k.replace('_', ' ')}: {v}" for k, v in shown if v] or ["- (the state has no `now`)"]
    sh = state.get("shift") if isinstance(state.get("shift"), dict) else {}
    L += ["", f"## Shift {sh.get('id', 'none')} (crew_max {sh.get('crew_max', 'not set')})", ""]
    blocks = [b for b in sh.get("blocks") or [] if isinstance(b, dict)]
    for b in blocks:
        L.append(" ".join(str(x) for x in ("-", f"[{b.get('status') or 'pending'}]", b.get("time"),
                                           b.get("title") or "(no title)") if x)
                 + (f" (checkpoint {b['checkpoint']})" if b.get("checkpoint") else "")
                 + (f"; done when: {b['done_when']}" if b.get("done_when") else ""))
    if not blocks:
        L.append("- (the shift has no blocks)")
    on = [b for b in c["badges"] if b["on"]]
    L += ["", f"## On the clock ({len(on)})", ""]
    for b in on:
        eta = hhmm(b["eta"], now) if b.get("eta") and b["role"] not in SOLO else "none"
        where = (f"runs in {host_words(b)} and ends with that session" if b["kind"] == "WORKFLOW" else
                 f"session {b.get('session') or 'not recorded'}")
        L.append(f"- {b['id']} {b['name']}, {title_text(b)}, {b['kind'].lower()}, {where}: "
                 f"{b.get('job') or '(no job text)'}; {b['pct']}%, finish ~{eta}; {b.get('status_text') or b['status']}")
    if not on:
        L.append("- nobody")
    hired = [b for b in c["badges"] if b["status"] == "HIRED" and b["role"] not in TOP]
    if hired:
        L.append("- hired, not clocked in: " + ", ".join(f"{b['id']} {b['name']} ({title_text(b)})" for b in hired))
    L += ["", "Benches: ", "", "_Fill by hand: each bench session, its title as it reads now, and whether it is cleared._"]
    fails = open_failures(state)
    L += ["", f"## Open failures ({len(fails)})", ""]
    L += [f"- {f.get('id', '?')} {f.get('status', 'open')}, owner {f.get('owner') or 'none'}: {str(f.get('what', ''))[:200]}"
          for f in fails] or ["- none" if not missing else "- not read (no state)"]
    unfiled = unfiled_reports(state, c["reports"]) if not missing else []
    if unfiled:
        L.append("- reports not filed yet: " + ", ".join(f"R{r['seq']}" for r in unfiled))
    decs = open_decisions(state)
    L += ["", f"## Open decisions ({len(decs)})", ""]
    L += [f"- {x.get('id', '?')}" + (f" (needed before {x['needed_before']})" if x.get("needed_before") else "")
          + f": {str(x.get('question', ''))[:200]}" for x in decs] or ["- none" if not missing else "- not read (no state)"]
    L += ["", "## Freeze and counted runs", ""]
    fz = c["freeze"]
    frozen = [f"- FREEZE {freeze_text(fz, now)}"] if fz["on"] else []
    frozen += [f"- counted run in the queue of {res_name()}: {t}" for t in c["vm"]["sweeps"]]
    frozen += [f"- {bid} holds or waits for the whole of {res_name()} under a plain id: a counted run?" for bid in c["vm"].get("unmarked") or []]
    L += frozen or ["- none in force: the main checkout is open"]
    if frozen:
        L.append("- the session that started a counted run keeps it as a background job: do not stop or archive that "
                 "session, and change nothing in the main checkout until the run ends")
    L += ["", "## Journal", ""]
    try:
        import journal
        line = journal.end_shift_line(d, state, now) or "the shift journal's plan is approved: nothing waits"
    except Exception as e:  # the journal never breaks a hand-off
        line = f"the shift journal could not be read ({type(e).__name__}: {e})"
    L.append(f"- {line}")
    L += ["", "## Usage", "", f"- {usage_text(usage_facts(state, now), now)}" if not missing else "- not read (no state)"]
    L += ["", "## The user's words this slot (quoted, with the time)", ""]
    L += fill("every instruction, approval or refusal the user gave this slot, word for word, each with its time; the "
              "next manager acts on these and on nothing remembered")
    L += ["", "## Promised to the crew", ""]
    L += fill("what you told an employee it would get or when (a review, a merge, a seat, an answer), by badge id, so "
              "the next manager keeps it")
    L += ["", "## Background jobs this session started", ""]
    L += fill("each job still running in this session (a queued run, a watcher), what ends it, and that this session "
              "must not be stopped or archived until it has")
    with locked(d):
        out = free_path(out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text("\n".join(L) + "\n", encoding="utf-8", newline="\n")
        append_event(d, {"at": now, "id": mgr["id"], "ev": "handoff", "file": out.as_posix()})
    print(out.as_posix())
    print(f"hand-off brief for the {slot} slot written by {mgr['id']}; fill its three hand-written sections and the "
          "benches line before the next manager reads it")
    if missing:
        print(f"  note: {missing}")
    return 0


def timer_slots(state):
    """The rota's slots in clock order, each with its end (the next slot's start): state.json's, else the profile's."""
    slots = clean_slots(rota_slots(state))
    return [{"id": str(s["id"]), "start": s["start"], "end": slots[(i + 1) % len(slots)]["start"]}
            for i, s in enumerate(slots)]


HANDOFF_LEAD_MIN = 40  # the hand-off timer fires this long before a slot's end


def timers_doc(state):
    skill = prof().skill("manager")
    out = [{"name": "round", "recurring": True, "every": str(prof().get("slots.round_every", "2h") or "2h"),
            "prompt": f"/{skill} status, then the round"}]
    for s in timer_slots(state):
        h, m = map(int, s["end"].split(":"))
        t = (h * 60 + m - HANDOFF_LEAD_MIN) % (24 * 60)
        out.append({"name": f"handoff-{s['id']}", "recurring": True, "at": f"{t // 60:02d}:{t % 60:02d}",
                    "prompt": f"/{skill} shift-change"})
        out.append({"name": f"start-{s['id']}", "recurring": True, "at": s["start"], "prompt": f"/{skill} start"})
    return {"timers": out}


def timers_problems(doc):
    """What is wrong with a manager-timers.json, one sentence per bad entry; [] when its shape is right."""
    if not isinstance(doc, dict) or not isinstance(doc.get("timers"), list):
        return ["the file is not {\"timers\": [...]}"]
    bad = []
    for i, t in enumerate(doc["timers"], 1):
        if not isinstance(t, dict):
            bad.append(f"entry {i}: not an object")
            continue
        why = []
        if not isinstance(t.get("name"), str) or not t["name"].strip():
            why.append("no name")
        if not isinstance(t.get("recurring"), bool):
            why.append("recurring is not true or false")
        every, at = t.get("every"), t.get("at")
        if every is None and at is None:
            why.append("neither every nor at")
        if every is not None:
            try:
                if parse_dur(every) <= 0:
                    raise Refused("zero")
            except Refused:
                why.append(f"every {every!r} is not a duration (2h, 90m)")
        if at is not None:
            m = re.fullmatch(r"(\d{2}):(\d{2})", str(at))
            if not m or int(m.group(1)) > 23 or int(m.group(2)) > 59:
                why.append(f"at {at!r} is not a clock time (HH:MM)")
        if not isinstance(t.get("prompt"), str) or not t["prompt"].strip():
            why.append("no prompt")
        if why:
            bad.append(f"entry {i} ({t.get('name') if isinstance(t.get('name'), str) and t['name'].strip() else 'unnamed'}): "
                       + ", ".join(why))
    return bad


def cmd_timers(a, d, now):
    """timers init | show: the list of the manager's timers, as a file. The tool creates no timer itself."""
    f = d / TIMERS_FILE
    said = "this tool creates no timer: the manager creates them in its session: this file is the list"
    if a.action == "init":
        if not a.by:
            raise Refused("timers init is the manager's: give --by \"<the manager's line>\"")
        state, missing = safe_state()
        with locked(d):
            mgr = manager_of(d, load_key(d), read_roster(d), a.by, crew(d, now))
            if f.exists():
                print(f"{f.as_posix()} is already there: nothing written (`{tool()} timers show` prints and checks it; "
                      "edit it by hand, or remove it and run init again)")
                return 0
            doc = timers_doc(state)
            f.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
            append_event(d, {"at": now, "id": mgr["id"], "ev": "timers", "file": f.as_posix(), "n": len(doc["timers"])})
        rota = state.get("rota") if isinstance(state.get("rota"), dict) else {}
        print(f"wrote {f.as_posix()}: {len(doc['timers'])} timers from the rota's slots ("
              + ("the state's" if rota.get("slots") else "the profile's: there is no state file" if missing
                 else "the profile's: the state names none") + ")")
        for t in doc["timers"]:
            print(f"    {t['name']}: {'every ' + t['every'] if t.get('every') else 'at ' + t['at']}, "
                  f"{'recurring' if t['recurring'] else 'once'}: {t['prompt']}")
        print(said)
        return 0
    if not f.exists():
        print(f"no {TIMERS_FILE} in the office ({f.as_posix()}): `{tool()} timers init --by \"<the manager's line>\"` "
              "writes it")
        return 1
    try:
        doc = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        print(f"{f.as_posix()} cannot be read ({type(e).__name__}: {e})")
        return 1
    bad = timers_problems(doc)
    print(f"{f.as_posix()}:")
    for t in (doc.get("timers") if isinstance(doc, dict) and isinstance(doc.get("timers"), list) else []):
        if isinstance(t, dict):
            when = f"every {t['every']}" if t.get("every") is not None else f"at {t.get('at')}"
            print(f"    {t.get('name')}: {when}, {'recurring' if t.get('recurring') is True else 'once'}: {t.get('prompt')}")
    for b in bad:
        print(f"  BAD {b}")
    print("  each entry needs: name, recurring (true or false), every (a duration) or at (HH:MM), prompt" if bad else
          f"  {len(doc['timers'])} timers, the shape is right")
    print(said)
    return 1 if bad else 0


def cmd_verify(a, d, now):
    rec = verify_line(load_key(d), read_roster(d), a.line)
    print(f"genuine: {rec['id']} {rec['name']} {rec['role'].lower()} {rec['kind'].lower()}, shift {rec['shift']}, issued {hhmm(rec['issued'], now)}")
    return 0


def cmd_badge(a, d, now):
    rec = read_roster(d)["badges"].get(a.id)
    if not rec:
        raise Refused(f"no badge {a.id}")
    out = plate(d, rec)
    print(out.as_posix() if out else "no plate drawn: segno is not installed (`pip install segno`); the line below is the badge")
    print(rec["line"])
    return 0


def host_words(b):
    return (f"{b['host_badge']} {b['host_session']}" if b.get("host_session")
            else f"{b['host_badge']}, session not known" if b.get("host_badge") else "not known")


def host_text(b):
    return f" (host {host_words(b)})" if b.get("kind") in HOSTED else ""


NO_HIRE_SESSION = "the office cannot show the hiring badge's session at the hire"


def host_why(roster, rec, events):
    """(host_badge, host_session, how) an older temp's record (hired before a record kept them) and the time clock can show, or (None, None, why not).
    The session is never the roster's session now (it may have been assigned after the hire): only the last logged
    `assign` of the hiring badge before the hire proves it (assign logs every change from then on); else it is ""."""
    by = rec.get("by")
    hb = roster["badges"].get(by) if by else None
    why = ("its record names no hiring badge" if not by else f"its hiring badge {by} is not on the roster" if not hb
           else f"{by}'s line was revoked: its session is not taken" if hb.get("revoked") else None)
    if why:
        return None, None, why
    seen = [e for e in events if e.get("ev") == "assign" and e.get("for") == by and e["at"] < rec.get("issued", 0)]
    if seen and seen[-1].get("new"):
        return by, seen[-1]["new"], f"from its record's by and {by}'s last assign event before the hire"
    return by, "", f"host badge from its record's by; {NO_HIRE_SESSION}"


def cmd_host(a, d, now):
    """the session a temp worked in (its host), and how the office knows it. --backfill (the manager)
    fills it for temps hired before the hire recorded it, only from the record's `by` and that badge's session."""
    if not a.backfill:
        rec = read_roster(d)["badges"].get(a.id or "")
        if not rec:
            raise Refused(f"no badge {a.id}" if a.id else "host needs a badge id, or --backfill --by <the manager's line>")
        if rec["kind"] not in HOSTED:
            print(f"{rec['id']} is a session badge: no host; its own session is {rec.get('session') or 'not recorded'}")
            return 0
        fill = next((e for e in reversed(read_events(d)) if e.get("ev") == "host" and e.get("for") == rec["id"]), None)
        how = (f"filled by {fill['id']}'s host --backfill at {hhmm(fill['at'], now)}, "
               + (fill.get("how") or "from the record's by and that badge's session in the roster") if fill
               else "recorded at the hire from the hiring badge's session in the roster" if rec.get("host_session")
               else "recorded at the hire: the hiring badge had no session, so no session was recorded"
               if "host_session" in rec else "hired before the office recorded hosts; host --backfill may fill it")
        print(f"{rec['id']} {rec['name']}: host {host_words(rec)}; {how}")
        if not rec.get("host_session") and rec["kind"] == "TEMP":
            print(f"  a build by {rec['id']} cannot be graded as independent: the office does not know its session")
        return 0
    if not a.by:
        raise Refused("host --backfill needs --by <the manager's line>")
    with locked(d):
        roster = read_roster(d)
        mgr = manager_of(d, load_key(d), roster, a.by, crew(d, now))
        if a.id and a.id not in roster["badges"]:
            raise Refused(f"no badge {a.id}")
        if a.id and roster["badges"][a.id]["kind"] != "TEMP":
            raise Refused(f"{a.id} is not a temp: a session badge has its own session, never a host" if
                          roster["badges"][a.id]["kind"] == "SESSION" else
                          f"{a.id} is a workflow: its host was recorded at the hire, and nothing is left to fill")
        todo = [roster["badges"][a.id]] if a.id else [b for b in roster["badges"].values() if b["kind"] == "TEMP"]
        filled, events = [], read_events(d)
        for rec in todo:
            if "host_session" in rec:
                print(f"  kept {rec['id']}: host {host_words(rec)}, recorded already")
                continue
            hb, hs, how = host_why(roster, rec, events)
            if hb is None:
                print(f"  not filled {rec['id']}: {how}")
                continue
            rec.update(host_badge=hb, host_session=hs)
            filled.append((rec["id"], how))
            print(f"  filled {rec['id']}: host {hb} {hs} ({how})" if hs else
                  f"  filled {rec['id']}: host badge {hb} only, session left empty: {NO_HIRE_SESSION}")
        if filled:
            write_roster(d, roster)
            for bid, how in filled:
                append_event(d, {"at": now, "id": mgr["id"], "ev": "host", "for": bid, "how": how})
    print(f"host --backfill: {len(filled)} filled of {len(todo)}")
    return 0


def replace_bytes(f, data):
    """fp.atomic_write for bytes, under the office's lock: a line that is not UTF-8 is written back as it was. Text
    with the bad bytes replaced would be a line that reads, and so a punch the roster did not count before."""
    tmp = f.with_name(f.name + ".tmp")
    try:
        tmp.write_bytes(data)
        if f.exists():
            shutil.copymode(f, tmp)
        fp.replace_file(tmp, f)
    finally:
        tmp.unlink(missing_ok=True)


CLOCK_LARGE_B = 1_000_000  # the round names a time clock past this size at a slot boundary
CLOCK_MOVE_MIN = 200       # and only when the archive has this many posts to move


def large_clock(d, state, now):
    """The time clock's size in bytes when it is past CLOCK_LARGE_B and `now` is within an hour of a slot's start or
    end, else 0. The size is asked first: most rounds stop there."""
    try:
        size = (Path(d) / CLOCK_FILE).stat().st_size
    except OSError:
        return 0
    if size < CLOCK_LARGE_B:
        return 0
    _, s0, s1 = slot_at(rota_slots(state), now)
    return size if min(now - s0, s1 - now) <= 3600 else 0


def day_start(day):
    """The time a day, YYYY-MM-DD, starts here."""
    return dt.datetime.strptime(day, "%Y-%m-%d").astimezone().timestamp()


def archivable(d, c, before):
    """(the numbers of the progress posts from before `before` that nothing reads any more, the badges off the clock):
    what `clock archive` moves, by the rules it states."""
    off = {b["id"] for b in c["badges"] if b["status"] in ("OUT", "REVOKED")}
    events = clock(d)[0]
    keep = {max((e["seq"] for e in events if "seq" in e), default=0)}  # append_event numbers past the highest
    by_id = {}
    for e in events:
        if "seq" in e and e["id"] in off:
            by_id.setdefault(e["id"], []).append(e)
    for mine in by_id.values():
        posts = [e for e in mine if e["ev"] == "progress"]
        for some in (posts, [e for e in mine if e.get("note")], [e for e in posts if CONTEXT_NOTE.search(e.get("note") or "")]):
            keep.update(e["seq"] for e in some[-1:])
        keep.add(max(mine, key=lambda e: e["at"])["seq"])
    seen = set()  # the numbers met so far
    # one number on two events (an older tool numbered by the count of lines): neither is moved by it
    keep.update(e["seq"] for e in events if "seq" in e and (e["seq"] in seen or seen.add(e["seq"])))
    return {e["seq"] for e in events if "seq" in e and e["ev"] == "progress" and e["id"] in off and e["at"] < before
            and e["seq"] not in keep and not e.get("run") and not e.get("waiting_on")
            and "BENCH-READY" not in (e.get("note") or "")}, off


def cmd_clock(a, d, now):
    """clock archive: move the progress posts nothing reads any more into timeclock-<DATE>.jsonl. A post stays when
    its badge is not on the roster, is on the clock or has not clocked in; when it names a run folder, who it waits
    on, a BENCH-READY line; and when it is the badge's last post, last note, last context note or last word. Every
    other kind of punch stays. So the readers of the clock alone (crew, round, the map, the flow page) say the same
    before and after. The archive is written first: cut off in between, the posts are in both and count once."""
    try:
        day = dt.datetime.strptime(a.before, "%Y-%m-%d")
        before = day_start(a.before)
    except (ValueError, OverflowError, OSError):
        raise Refused(f"--before {a.before!r}: write a date, YYYY-MM-DD") from None
    if before > now:
        raise Refused(f"--before {a.before} is not past yet")
    f = d / CLOCK_FILE
    dest = d / f"timeclock-{day:%Y-%m-%d}.jsonl"
    key = load_key(d)
    with locked(d):
        c = crew(d, now)
        mgr = manager_of(d, key, read_roster(d), a.by, c)
        go, off = archivable(d, c, before)
        stay, moved = [], []
        for raw in f.read_bytes().split(b"\n") if go else []:
            try:
                e = json.loads(raw.decode("utf-8"))
            except (ValueError, RecursionError):  # a damaged line stays, in its place and byte for byte
                e = None
            seq = e.get("seq") if isinstance(e, dict) else None
            one = isinstance(seq, int) and seq in go and e.get("ev") == "progress" and e.get("id") in off
            (moved if one else stay).append(raw)
        if moved:
            had = [x for x in dest.read_bytes().split(b"\n") if x] if dest.is_file() else []
            known = set(had)
            replace_bytes(dest, b"\n".join(had + [x for x in moved if x not in known]) + b"\n")
            replace_bytes(f, b"\n".join(stay))
            append_event(d, {"at": now, "id": mgr["id"], "ev": "archive", "file": dest.as_posix(), "n": len(moved)})
    if not moved:
        print(f"nothing to move: no post from before {a.before} that nothing reads any more")
        return 0
    print(f"{len(moved)} progress post(s) from before {a.before} moved to {dest.as_posix()}; "
          f"{len(clock(d)[0])} punches stay in the clock, and the roster reads as before")
    return 0


def stress(n):
    d = office_dir()
    for i in range(n):
        with locked(d):
            append_event(d, {"at": now_ts(), "id": "STRESS", "ev": "progress", "pct": i})


def main(argv):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # some consoles default to a code page
    if fp.handle_version("office.py", argv[1:]):
        return 0
    if len(argv) > 1 and argv[1] == "selftest":
        return fp.run_selftest("office.py", *argv[2:])
    if len(argv) > 2 and argv[1] == "_stress":
        stress(int(argv[2]))
        return 0
    p = argparse.ArgumentParser(prog="office.py", description=__doc__.split("\n\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("found", help="mint the one founder badge")
    s.add_argument("--name", required=True)
    s.add_argument("--relieve", action="store_true", help="replace a founder badge that is on the clock")
    s.add_argument("--session")
    s = sub.add_parser("gm", help="mint the one G.M. badge, on the user's own words")
    s.add_argument("--name", required=True)
    s.add_argument("--words", required=True, help="the user's own words that make this session the G.M., with when")
    s.add_argument("--relieve", action="store_true", help="replace a G.M. badge that is on the clock")
    s.add_argument("--session")
    s = sub.add_parser("appoint")
    s.add_argument("--name", required=True)
    s.add_argument("--relieve", action="store_true")
    s.add_argument("--session")
    which = s.add_mutually_exclusive_group()  # --slot with --this-slot is an error, not a silent pick
    which.add_argument("--this-slot", action="store_true",
                       help="keep the current slot even within APPOINT_LEAD_S of the next one")
    which.add_argument("--slot", help="the slot this manager is for (day, swing, night): the slot now, or the next one "
                                      "in the last hour before it starts")
    s = sub.add_parser("hire")
    for k in ("--by", "--name", "--kind", "--job"):
        s.add_argument(k, required=True)
    s.add_argument("--eta", required=True, help="how long the job should take (90m, 2h, 1h30m); --eta alone still "
                                                "reads a bare number as minutes (freeze --max refuses one)")
    s.add_argument("--agents", type=int, help="--kind workflow: how many of its agents work at once")
    s.add_argument("--total", type=int, help="--kind workflow: how many agents in the whole run (default: --agents)")
    s.add_argument("--budget", help="--kind workflow: the tokens the run may spend (200k, 1.5M or a number)")
    s.add_argument("--role", help="builder, grader, reviewer or scout (or give --title, which sets the role)")
    s.add_argument("--title", help="the card the badge is hired on: builder, fixer, grader, reviewer, scout, triager, "
                                   "cleaner, or one the profile adds under [titles]")
    s.add_argument("--model", help="the model id the brief names, in place of the profile's [models] or [flagged]")
    s.add_argument("--force-model", action="store_true",
                   help="take --model for a flagged title whose [flagged] table names another model")
    for k in ("--lane", "--seat", "--files", "--done-when"):
        s.add_argument(k)
    s.add_argument("--rq", action="store_true")
    s.add_argument("--force-files", action="store_true", help="keep a --files pattern whose folder does not exist yet")
    s.add_argument("--adr", action="store_true",
                   help="reserve the next ADR number from the office's one counter and print it in the brief")
    s.add_argument("--base-check", metavar="SHA,SHA", help="commits the job builds on: the brief says which the main "
                                                           "branch lacks and which branches hold them, to merge first")
    s.add_argument("--limit", metavar="AREA=N,...", help="net lines the job may add per gm.py size area "
                                                         "(engine=120,tests=200); handin checks it")
    s.add_argument("--size-ok", metavar="WORDS", help="the user's own words that allow a grader's new lane the gym's size "
                                                      "budget has no room for")
    s = sub.add_parser("assign")
    s.add_argument("id")
    s.add_argument("--session", required=True)
    s.add_argument("--by", help="the manager's line (optional; a founder's line is refused)")
    s.add_argument("--dry-run", action="store_true",
                   help="list the badges and lanes the session has held, and say if assign would be refused; write nothing")
    s = sub.add_parser("amend")
    s.add_argument("id")
    s.add_argument("--by", required=True)
    for k in ("--job", "--add-files", "--set-files", "--done-when", "--eta", "--seat", "--limit"):
        s.add_argument(k)
    s.add_argument("--rq", action="store_true")
    s.add_argument("--force-files", action="store_true", help="keep a --files pattern whose folder does not exist yet")
    s = sub.add_parser("brief", help="reprint a badge's line and brief (the manager)")
    s.add_argument("id")
    s.add_argument("--by", required=True)
    s = sub.add_parser("clock-in")
    s.add_argument("--badge", required=True)
    s = sub.add_parser("progress")
    s.add_argument("--badge", required=True)
    s.add_argument("--pct", type=int, required=True)
    s.add_argument("--eta", help="the approximate finish: a clock time (17:50) or a length from now (40m, 2h); --eta "
                                 "alone still reads a bare number as minutes (freeze --max refuses one)")
    s.add_argument("--note")
    s.add_argument("--waiting-on")
    s.add_argument("--run")
    for name in ("me", "status"):  # `status` is what sessions guess; without a badge it is the roster
        s = sub.add_parser(name)
        s.add_argument("--badge", required=name == "me")
        if name == "status":
            s.add_argument("--json", action="store_true", help="the roster as JSON (without --badge)")
    s = sub.add_parser("runs")
    s.add_argument("--id")
    s = sub.add_parser("handin")
    s.add_argument("--badge", required=True)
    s.add_argument("--base", help="the branch you were cut from (default: the profile's main_branch)")
    s.add_argument("--commits")
    s.add_argument("--file", action="append", help="your report, a file (give it once)")
    s.add_argument("--text", help="your report as text, for a hire that cannot write a report file (a temp in an "
                                  "isolated worktree); held to every check a --file hand-in is")
    s.add_argument("--findings", metavar="FILE", help="your findings as records (findings.py), beside or without a report; "
                                                      "one that does not read is a PROBLEM")
    s.add_argument("--repo", help="the checkout to check (default: the current directory)")
    s.add_argument("--by", help="the manager's line, when the manager runs the check for an employee")
    s = sub.add_parser("fail")
    s.add_argument("--badge", required=True)
    s.add_argument("--what", required=True)
    for k in ("--lane", "--run-id", "--verdict", "--plan"):
        s.add_argument(k)
    s = sub.add_parser("clock-out")
    s.add_argument("--badge")
    s.add_argument("--by")
    s.add_argument("--id")
    s.add_argument("--result", required=True)
    s.add_argument("--note")
    s.add_argument("--commits")
    s = sub.add_parser("roster")
    s.add_argument("--json", action="store_true")
    s = sub.add_parser("end-shift")
    s.add_argument("--by", required=True)
    s.add_argument("--lose-temps", action="store_true")
    s.add_argument("--out", help="also write the log entry's crew list as JSON to this file")
    s = sub.add_parser("freeze", help="hold the main checkout still for a counted run (on, off: the manager; show: anyone)")
    s.add_argument("action", choices=("on", "off", "show"))
    s.add_argument("--by", help="the manager's line (on and off)")
    s.add_argument("--why", help="on: the run the freeze covers")
    s.add_argument("--lane", help="on: the lane being counted")
    s.add_argument("--max", help="on: how long the freeze should last at most, with its unit (3h, 90m; a bare "
                                 "number is refused); past it the freeze reads STALE")
    s.add_argument("--force", action="store_true", help="off: lift a freeze a counted sweep set while it may still run")
    s.add_argument("--note", help="off: a word for the time clock")
    s.add_argument("--json", action="store_true", help="show: freeze_facts as JSON")
    s = sub.add_parser("round", help="the manager's wake-up: what needs the manager first, the crew, the seats")
    s.add_argument("--by", help="the manager's line: also posts the heartbeat and marks the listed hand-ins seen")
    s.add_argument("--json", action="store_true")
    s = sub.add_parser("rotate", help="the rotation list: each session SPENT, HOLD (why) or NEVER, and the seats the "
                                      "next block needs; reads only")
    s.add_argument("--by", required=True, help="the manager's line")
    s.add_argument("--json", action="store_true")
    s = sub.add_parser("worktrees", help="the worktrees that are merged, clean and in nobody's use, with the line that removes "
                                         "each, and why the others are held; removes nothing")
    s.add_argument("--json", action="store_true")
    s = sub.add_parser("retire", help="record that the manager archived a SPENT session")
    s.add_argument("id")
    s.add_argument("--by", required=True, help="the manager's line")
    s.add_argument("--archived", action="store_true", help="the session is archived in the app (required)")
    s.add_argument("--words", help="the user's word that allowed archiving it, quoted (required)")
    s = sub.add_parser("handoff", help="write the next manager's hand-off brief (Markdown)")
    s.add_argument("--by", required=True)
    s.add_argument("--out", help="the file to write (default: <office>/briefs/handoff-<slot>-<YYYYMMDD>.md)")
    s = sub.add_parser("timers", help="the manager's timer list: init writes it, show prints and checks it")
    s.add_argument("action", choices=("init", "show"))
    s.add_argument("--by", help="the manager's line (init)")
    s = sub.add_parser("clock", help="archive: move the old progress posts nothing reads out of the time clock (the manager)")
    s.add_argument("action", choices=("archive",))
    s.add_argument("--before", required=True, metavar="DATE", help="only posts from before this day, YYYY-MM-DD")
    s.add_argument("--by", required=True, help="the manager's line")
    s = sub.add_parser("verify")
    s.add_argument("line")
    s = sub.add_parser("badge")
    s.add_argument("id")
    s = sub.add_parser("host", help="the session a temp worked in and how the office knows it; --backfill: the manager")
    s.add_argument("id", nargs="?")
    s.add_argument("--backfill", action="store_true", help="fill temps hired before a record kept its host session from their record's by (and a session "
                   "only where the time clock proves it at the hire)")
    s.add_argument("--by", help="the manager's line (--backfill)")
    a = p.parse_args(argv[1:])
    if a.cmd == "clock-out" and not (a.badge or a.by):
        p.error("clock-out needs --badge (your own) or --by and --id (the manager)")
    if a.cmd == "hire" and not (a.role or a.title):
        p.error("hire needs --role or --title")
    fn = {"found": cmd_found, "gm": cmd_gm, "appoint": cmd_appoint, "hire": cmd_hire, "assign": cmd_assign, "amend": cmd_amend, "brief": cmd_brief,
          "clock-in": cmd_clock_in, "progress": cmd_progress,
          "fail": cmd_fail, "clock-out": cmd_clock_out, "roster": cmd_roster, "end-shift": cmd_end_shift,
          "verify": cmd_verify, "badge": cmd_badge, "me": cmd_me, "runs": cmd_runs, "handin": cmd_handin,
          "freeze": cmd_freeze, "round": cmd_round, "handoff": cmd_handoff, "timers": cmd_timers,
          "rotate": cmd_rotate, "worktrees": cmd_worktrees, "retire": cmd_retire, "host": cmd_host, "clock": cmd_clock,
          "status": cmd_me if getattr(a, "badge", None) else cmd_roster}[a.cmd]
    try:
        return fn(a, office_dir(), now_ts())
    except Refused as e:
        print(f"refused: {e}", file=sys.stderr)
        return getattr(e, "code", 3)
    except Exception as e:  # noqa: BLE001 - the last resort: a fault nobody foresaw is one line, not a traceback
        if os.environ.get("FOUNDRY_DEBUG") == "1":
            raise
        print(f"office.py: {a.cmd} failed: {type(e).__name__}: {' '.join(str(e).split())[:300]} (office "
              f"{office_dir().as_posix()}; FOUNDRY_DEBUG=1 prints the traceback)", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
