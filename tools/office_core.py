#!/usr/bin/env python3
"""What every part of office.py stands on: the profile in force, times and durations, the state it reads, the
rota's slots, the office's files under their locks (badge key, roster, time clock), the signed badge line and its
plate, the shared resource's queue as rq.py's files show it, crew() (who is where, now), the freeze and git.

A part of office.py, not a command. The parts import each other one way only: office_core, office_brief, office_hire,
office_handin, office_round, office_clock, then office.py. The profile is loaded when this is imported, once.
"""
import base64
import contextlib
import datetime as dt
import hashlib
import hmac
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import time
from pathlib import Path

import foundry_profile as fp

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


# --- badges, the manager's line, git, and what more than one part reads ---

def next_id(roster, prefix, floor=0):
    """The next id for a prefix, past every badge of it on the roster and past `floor` (a number used elsewhere)."""
    n = 1 + max([floor, *(int(b.split("-")[1]) for b in roster["badges"] if b.startswith(prefix + "-"))])
    return f"{prefix}-{n}" if prefix in ("MGR", "FDR", "GM") else f"{prefix}-{n:02d}"


def mint(key, roster, *, prefix, name, role, kind, state, now, slot=None, id_floor=0, **extra):
    shift_id, _ = shift_facts(state)
    slot = slot or slot_at(rota_slots(state), now)[0]
    bid = next_id(roster, prefix, id_floor)
    fields = {"ID": bid, "NAME": token(name, 20), "ROLE": role, "KIND": kind, "SHIFT": token(shift_id, 24),
              "SLOT": token(slot, 8), "ISSUED": str(int(now))}
    rec = {"id": bid, "line": make_line(key, fields), "name": name, "role": role, "kind": kind,
           "shift": shift_id, "slot": slot, "issued": now, "session": None, "revoked": None, **extra}
    roster["badges"][bid] = rec
    return rec


def manager_of(key, roster, line, c):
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


def git(args, cwd=None, timeout=60):
    """(exit code, stdout) of a git command; (None, '') when git itself cannot run."""
    try:
        # quotePath off: a non-ASCII path comes back as itself, not as octal escapes
        r = subprocess.run(["git", "-c", "core.quotePath=false", *args], cwd=str(cwd) if cwd else None, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=timeout)
    except (OSError, subprocess.SubprocessError):
        return None, ""
    return r.returncode, r.stdout


def git_identity(root):
    """{"user.name", "user.email"} as the repository's own git config sets them ('' for one it does not), or None when git
    cannot say. A hire keeps it on the badge, so a hand-in can tell what the project had from what a job wrote."""
    rc, out = git(["config", "--local", "-z", "--get-regexp", r"^user\.(name|email)$"], root, timeout=20)
    if rc not in (0, 1):  # 1: neither is set
        return None
    set_ = dict((x.split("\n", 1) + [""])[:2] for x in out.split("\0") if x)
    return {k: set_.get(k, "").strip() for k in ("user.name", "user.email")}


def cherry_marks(main, mb, tip):
    """(exit code, {sha: is it on the branch `mb` as a copy}, the shas only the second look found) for the commits `tip` has
    past `mb`, by `git cherry`. Once `mb` was merged into the branch, git cherry compares only with what `mb` gained after
    that merge, and a commit copied over before it reads as not there. So each such commit is asked about again on its own,
    where the branch still stood on its first fork point: its own row, the last one, says whether its patch is there."""
    rc, out = git(["cherry", mb, tip], main)
    marks = {x[2:]: x.startswith("- ") for x in out.split("\n") if x[:2] in ("+ ", "- ")} if rc == 0 else {}
    again = []
    if not all(marks.values()) and git(["log", "--merges", "-1", "--format=%H", f"{mb}..{tip}"], main)[1].strip():
        for sha in [s for s, there in marks.items() if not there]:
            rc2, one = git(["cherry", mb, sha], main)
            if rc2 == 0 and one.strip().split("\n")[-1] == f"- {sha}":
                marks[sha] = True
                again.append(sha)
    return rc, marks, again


def copied_over(main, mb, tip):
    """None when every commit `tip` has past the branch `mb` is there as a copy (a cherry-pick, a rebase), else why that
    cannot be said, in a few words. It fails closed: a git that fails, no commit to compare, or commits that change
    nothing together are no proof of merged work, and a merge commit, which git cherry leaves out, must add nothing of
    its own."""
    rc, marks, again = cherry_marks(main, mb, tip)
    if rc != 0:
        return "`git cherry` " + ("gave no answer in time" if rc is None else f"exited {rc}") + ", so its commits were not compared"
    left = [s[:8] for s, there in marks.items() if not there]
    if left:
        return (f"{len(left)} of its commits have no copy there by `git cherry` ({', '.join(left[:3])}{' ...' if len(left) > 3 else ''}; "
                "a squash merge reads so too: look yourself)")
    if not marks:
        return "it holds no commit `git cherry` can compare"
    rc, out = git(["log", "--merges", "--format=", "-p", "--cc", "--no-ext-diff", "--no-show-signature", f"{mb}..{tip}"], main)
    if rc != 0 or out.strip():
        return "a merge commit on it changes files itself, and `git cherry` does not compare a merge"
    # past a merge of `mb`, what was copied before it no longer differs: one such commit that changes something is proof enough
    if (git(["diff", "--quiet", f"{mb}...{tip}"], main)[0] != 1
            and not any(git(["diff", "--quiet", f"{s}^", s], main)[0] == 1 for s in again)):
        return "its commits change nothing together, so nothing shows that they were merged"
    return None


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
CONTEXT_NOTE = re.compile(r"\bmy context\s*(\d{1,3})\s*%", re.I)


def retired_sessions(events):
    """{session id: its retire event} from the time clock."""
    return {e["session"]: e for e in events if e.get("ev") == "retire" and e.get("session")}


def host_words(b):
    return (f"{b['host_badge']} {b['host_session']}" if b.get("host_session")
            else f"{b['host_badge']}, session not known" if b.get("host_badge") else "not known")


def host_text(b):
    return f" (host {host_words(b)})" if b.get("kind") in HOSTED else ""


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


# --- a part started by itself ---

def part_main(name, doc):
    """What a part of office.py does when it is started as a program: answers --version and --help, else says that it
    has no commands."""
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if fp.handle_version(name, sys.argv[1:], doc):
        return 0
    print(f"{name} is a part of office.py and has no commands of its own; see `office.py --help`", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(part_main("office_core.py", __doc__))
