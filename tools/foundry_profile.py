#!/usr/bin/env python3
"""Shiro Foundry: the project profile every tool reads.

A project that runs a foundry keeps one small file, `.foundry/foundry.toml`, in its main checkout. It names the
project, the crew, the paths and the limits; every tool (office.py, rq.py, board.py, journal.py, flow.py, ...)
reads it through this module, and falls back to DEFAULTS for whatever the file leaves out. A project with no
profile at all still works on the defaults.

    python foundry_profile.py show [KEY]     the profile in force as JSON (KEY: one dotted key, e.g. paths.office)
    python foundry_profile.py where          the checkout, the main checkout and the profile file in use
    python foundry_profile.py selftest
    (every tool answers --version, and --help on each of its commands)

In code:

    import foundry_profile as fp
    P = fp.load(__file__)            # the checkout this script lies in
    P.get("limits.usage_stop")       # a dotted key, defaults filled in
    P.path("office")                 # paths.office as an absolute Path under the MAIN checkout
    P.local("state")                 # paths.state under THIS checkout (a worktree's own copy)
    P.py                             # the interpreter to name in briefs and help text
    P.badge_prefix, P.crew, P.project
    P.skill("employee")              # the skill name a brief tells a hire to load

Environment overrides (tests and odd layouts): FOUNDRY_ROOT (the checkout), FOUNDRY_MAIN (the main checkout),
FOUNDRY_PROFILE (the toml file), FOUNDRY_<SECTION>_<KEY> for any scalar key, e.g. FOUNDRY_PATHS_OFFICE,
FOUNDRY_LOCK_WAIT (seconds a command waits for a lock on a shared file; default 20), and FOUNDRY_DEBUG=1 (the
traceback of an error no tool expected, which is one line without it).
Standard library only; Python 3.11 or newer (tomllib).
"""

import contextlib
import copy
import hashlib
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import tomllib
import traceback
from pathlib import Path

VERSION = "0.4.0"  # the one place the version is kept: every tool's --version and install.py read it

DEFAULTS = {
    "project": "",                 # the project's name as people say it; empty: the main checkout's folder name
    "crew": "",                    # a short lower-case name for this crew (journal carry); empty: from project
    "badge_prefix": "FB1",         # the first word of every badge line
    "main_branch": "main",
    "commands": {
        "python": "",              # the interpreter briefs and help text name; empty: the one running the tool
        "test": "",                # the project's own test command; every builder's brief names it
        "check_running": "",       # a marker file the project's check keeps while it runs; "" = none, nothing warns
        "end_shift": [],           # read-only command lines end-shift runs; one with a problem prints a NOTE
    },
    "paths": {                     # relative to the checkout unless absolute
        "tools": "scripts/foundry",
        "office": "out/foundry",   # the crew office: git-ignored, shared by every worktree
        "state": "docs/progress/state.json",
        "map": "docs/progress-map.html",
        "roadmap": "docs/ROADMAP.md",
        "flow": "docs/flow",       # the road graph asset and the plan files (checked in)
        "flow_out": "out/flow",    # built pages (git-ignored)
        "reviews": "docs/reviews",
        "research": "docs/research",
        "handoff": "docs/handoff",
        "decisions": "docs/decisions",
        "gym": "gym",              # series/, prereg/, contracts/, charts/, grades/, lanes/ live under it
        "rules": ".foundry/rules.md",
    },
    "skills": {
        "founder": "foundry-founder",
        "manager": "foundry-manager",
        "employee": "foundry-employee",
        "flow": "foundry-flow",
        "bench": "foundry-bench",
        "gym": "gym",
    },
    "slots": {                     # the rota a new state.json starts with; state.json's rota.slots wins once set
        "day": "06:00",
        "swing": "14:00",
        "night": "22:00",
        "round_every": "2h",
        "review_window_min": 90,
    },
    "limits": {
        "usage_stop": 80,          # percent of the plan's weekly usage at which the manager stops and asks
        "crew_max": 4,             # the headcount the starter shift gets; after that each shift names its own
        "stale_min": 45,           # an employee silent this long reads STALE
        "overdue_min": 15,         # this far past its finish reads OVERDUE
        "manager_stale_min": 120,
        # a workflow (office.py hire --kind workflow). The user's numbers, set low on purpose: what a harness itself
        # allows is not known here, and the lower of the two is what counts
        "workflow_agents": 4,      # agents at work at once, over every workflow on the clock
        "workflow_total": 12,      # agents in one run
        "workflow_usage_margin": 10,  # no workflow is started within this many points of the usage stop
    },
    "resource": {                  # the one shared thing the crew queues for (a VM, a GPU, a device); name "" = none
        "name": "",
        "seats": ["main"],         # how many jobs it takes at once, each by name
        "seat_env": "FOUNDRY_SEAT",  # the variable a queued command reads its seat from
        "seats_env": "FOUNDRY_SEATS",  # every seat held, for a whole-resource job
        "prepare": "",             # a command line run in the seat before each job ("" = none)
        "exclusive": "",           # a regex: jobs whose text matches never hold seats at the same time
        "status": "",              # a command that prints the resource's own health (disk, memory)
        "default_max": "30m",
        "shell": "",               # the shell a queued command line runs in; empty: bash on PATH, else sh
        "enforce_max": False,      # true: a `run` job still going at its --max plus max_grace is ended (exit 124)
        "max_grace": "2m",
    },
    "measure": {                   # how "done" is decided: the gym
        "done_means": "the milestone's gym lane says PASS",
        "lane_pattern": r"\bG(?:X\d+[a-z]?|L\d+|\d+)\b",
        "counted": "",             # the command of a counted run, with <lane>
        "dev": "",                 # the command of a dev (uncounted) run
        "sweep": "",               # the command that runs every lane, if the project has one
        # only a grader's commits may change these. An entry is a path, which walls it and everything under it, or a
        # glob such as `gym/collect_*.py`, whose `*` stays within one folder (in a badge's `--files` a `*` crosses
        # folders; here it does not).
        "grader_owned": ["gym/prereg", "gym/lanes", "gym/run.py", "gym/gym_kit.py"],
        "records": ["gym/series", "gym/charts", "gym/grades"],
        "selftest": "",            # the gym's own selftest command
        "grader_no_read": [],      # paths a grader never opens (the builder's code)
        "handin_check": "",        # a command office.py handin runs when a branch changes handin_check_paths
        "handin_check_paths": [],  # globs
        "handin_check_timeout_s": 900,
        "vendored_paths": [],      # globs a badge should not own without saying so
        "unit_manifests": [],      # lanes_for.py: globs of the build units' manifest files
        "not_built": ["tests/", "benches/", "examples/", "*.md"],  # lanes_for.py: paths that move no lane
        "sweep_skip": [],          # sweep.py: globs left out of its "did the tree move" check
        "no_verdict_exits": [2, 3],  # sweep.py: exit codes of the counted command that mean "no verdict"
    },
    "roadmap": {                   # the shape of ROADMAP.md's tables (the foundry-founder skill: references/roadmap-format.md)
        "requirement_id": r"[A-Z0-9]+-\d+",
        "tiers": ["P0", "P1", "P2"],
        "stage_id": r"R\d",
        "milestone_id": r"M\d+",
        "decision_id": r"D\d+",
        "goal": "1.0",
        "late_stages": [],         # named stages between the numbered ones and the goal, in order (e.g. ["Beta"])
        "block_id": r"[QP]\d+[a-z]?",  # how a push block's title opens on the map
    },
    "board": {
        "page_entries": 50,  # the newest log entries, notes and closed failures the map shows; older ones on a side page
        "phases_title": "Phases",  # the heading over state.phases
        "absolute_commands": False,  # true: the map prints tool commands with absolute paths
    },
    "git": {
        "push": False,             # the crew never pushes unless the founder's profile says so
        "merge": "cherry-pick by commit",
        "worktrees": ".claude/worktrees",
        "build_dirs": [],          # git-ignored build output in a worktree whose size handin prints, e.g. ["target"]
        "branch_prefix": "claude/",
    },
    "titles": {},                  # extra hire cards: name -> {like, role, kinds, does, may_write, hands_in, independent}
    "models": {},                  # role or title -> model id; empty: the session's own
    "effort": {},                  # role or title -> how hard it thinks (EFFORT_LEVELS); empty: the session's own
    "flagged": {},                 # title -> {"model": ..., "trailer": ...}: work that gets a heavy review
    "crews": {},                   # other crews that work this way: name -> {"lessons": "<path to their outbox>"}
    "hooks": {
        "protect": ["docs/flow/road.graph.json", "docs/flow/road.edits.jsonl"],
        "protect_reason": "",      # text that replaces the hook's refusal message
    },
}


EFFORT_LEVELS = ("low", "medium", "high", "xhigh", "max")  # what [effort] may say; anything else is a profile error


# --- files several sessions write: one lock, one way to replace a file ---
#
# Every tool that changes a shared file (the roster, the time clock, state.json, the journal, the road graph, the
# queue) does it holding a lock made here, and writes whole files with atomic_write.

def _lock_wait():
    try:
        return max(0.1, float(os.environ.get("FOUNDRY_LOCK_WAIT", "") or 20))
    except ValueError:
        return 20.0


LOCK_WAIT_S = _lock_wait()  # how long a command waits for a lock before it gives up (FOUNDRY_LOCK_WAIT, for tests)
LOCK_UNKNOWN_S = 120      # a lock whose holder cannot be checked (another host, an unreadable file) is stale after this
LOCK_HARD_S = 600         # a lock this old is stale whatever its holder: no command holds one for minutes
BREAK_STALE_S = 10        # the breaker's own lock (held for a few file calls) is stale after this
HOST = socket.gethostname()


class LockTimeout(Exception):
    """A lock was not had within its wait. `path` is the lock file, `holder` what it says of who holds it."""

    def __init__(self, path, holder):
        super().__init__(f"{path} is held {holder or 'by a holder that cannot be read'}")
        self.path, self.holder = path, holder


def pid_alive(pid):
    """True while a process with this id runs on this host, False when none does, None when it cannot be told.
    Never signals the process: on Windows os.kill(pid, 0) would end it."""
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return None
    if pid <= 0:
        return None
    if os.name == "nt":
        try:
            import ctypes
            from ctypes import wintypes
            k = ctypes.WinDLL("kernel32", use_last_error=True)
            k.OpenProcess.restype = wintypes.HANDLE
            k.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
            k.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
            k.CloseHandle.argtypes = [wintypes.HANDLE]
            h = k.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
            if not h:
                # 87 (invalid parameter): no such process. 5 (access denied): it is there, and not ours to open.
                err = ctypes.get_last_error()
                return False if err == 87 else True if err == 5 else None
            try:
                code = wintypes.DWORD()
                if not k.GetExitCodeProcess(h, ctypes.byref(code)):
                    return None
                return code.value == 259  # STILL_ACTIVE
            finally:
                k.CloseHandle(h)
        except Exception:  # noqa: BLE001 - no ctypes, an odd host: it cannot be told
            return None
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return None
    return True


def _lock_text(path):
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None


def lock_stale(text, age, now_host=None):
    """Whether a lock file with this content, written `age` seconds ago, was left behind. Its holder's process is
    asked for on this host; time alone decides only when that cannot be told, or the lock is older than any
    command holds one."""
    if age > LOCK_HARD_S:
        return True
    parts = (text or "").split()
    host = parts[1] if len(parts) > 1 else None
    alive = pid_alive(parts[0]) if parts and host == (now_host or HOST) else None
    if alive is False:
        return True
    if alive is None:  # another host's, an old tool's bare pid, or a file caught half written
        return age > LOCK_UNKNOWN_S
    return False


def _break_lock(path, judged):
    """Remove a stale lock file, if it still holds the text that was judged stale. Breakers take turns (the file
    <lock>.break), and a stale lock changes only by being broken, so a lock taken afresh in between is never the
    one removed. True when the lock is gone."""
    br = path.with_name(path.name + ".break")
    try:
        fd = os.open(br, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        try:
            if time.time() - br.stat().st_mtime > BREAK_STALE_S:
                br.unlink()  # a breaker that died mid-break
        except OSError:
            pass
        return False
    except OSError:
        return False
    try:
        os.close(fd)
        if _lock_text(path) != judged:
            return False
        try:
            path.unlink()
        except FileNotFoundError:
            pass
        except OSError:
            return False
        return True
    finally:
        try:
            br.unlink()
        except OSError:
            pass


_LEFT = set()  # locks of this process that could not be removed: its own next try takes them over


def _release(path, mine, wait=5.0):
    """Remove the lock file while it is still this holder's. Windows refuses for as long as a waiter has the file open
    to read it, so one try is not enough: the lock would stay, held by a process that runs, and stop every other."""
    t0 = time.time()
    while True:
        try:
            if path.read_text(encoding="utf-8", errors="replace") != mine:
                return
            path.unlink()
            return
        except FileNotFoundError:
            return
        except OSError:
            if time.time() - t0 > wait:
                _LEFT.add(mine)
                return
            time.sleep(0.002)


@contextlib.contextmanager
def file_lock(path, wait=None, poll=0.02):
    """Hold the lock file `path` for the length of the block. The file is created only if it is not there and holds
    "<pid> <host> <time> <token>". A lock whose process is gone is taken over at once; one whose process runs is
    never taken over inside LOCK_HARD_S, however long it is held. Raises LockTimeout after `wait` seconds
    (default LOCK_WAIT_S). On leaving, the file is removed only while it is still this holder's."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    wait = LOCK_WAIT_S if wait is None else wait
    mine = f"{os.getpid()} {HOST} {time.time():.3f} {os.urandom(6).hex()}\n"
    t0 = time.time()
    while True:
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            try:
                os.write(fd, mine.encode())
            finally:
                os.close(fd)
            break
        except (FileExistsError, PermissionError):  # some systems say PermissionError while the holder deletes it
            text = _lock_text(path)
            try:
                age = time.time() - path.stat().st_mtime
            except OSError:
                age = None  # gone in between: try again at once
            if text is not None and age is not None and (text in _LEFT or lock_stale(text, age)) and _break_lock(path, text):
                continue
            if time.time() - t0 > wait:
                who = (text or "").split()
                raise LockTimeout(path, f"by process {who[0]} on {who[1]}" if len(who) > 1 else "")
            if age is not None:
                time.sleep(poll)
    try:
        yield
    finally:
        _release(path, mine)


def replace_file(tmp, path, tries=50):
    """os.replace, tried again for a moment when the system refuses: Windows will not replace a file that a reader
    or a virus scanner has open this instant."""
    for i in range(tries):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            if i == tries - 1:
                raise
            time.sleep(0.02)


def atomic_write(path, text, keep_mode=True):
    """Write a text file whole or not at all: a temporary file beside it, then a replace. A new file gets the mode
    a plain open() would give it; an existing file keeps its own."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
        if os.name != "nt":  # mkstemp's file is private (0600)
            try:
                mode = path.stat().st_mode & 0o777 if keep_mode and path.exists() else None
            except OSError:
                mode = None
            if mode is None:
                um = os.umask(0)
                os.umask(um)
                mode = 0o666 & ~um
            os.chmod(tmp, mode)
        replace_file(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def read_jsonl(path):
    """(rows, notes) of a file with one JSON object a line: the objects in order, and one note, "line N: ...", for
    each line that is not a JSON object (cut off, not UTF-8, another kind of value), which is left out. Blank lines
    are neither. A missing file is ([], [])."""
    try:
        raw = Path(path).read_bytes()
    except FileNotFoundError:
        return [], []
    rows, notes = [], []
    # split at the newline alone: str.splitlines() would also cut a line at a U+2028 inside its text
    for n, line in enumerate(raw.split(b"\n"), 1):
        if not line.strip():
            continue
        try:
            v = json.loads(line.decode("utf-8-sig" if n == 1 else "utf-8"))
        except UnicodeDecodeError:
            notes.append(f"line {n}: not UTF-8 text")
        except (ValueError, RecursionError):
            notes.append(f"line {n}: not JSON (cut off or damaged)")
        else:
            if isinstance(v, dict):
                rows.append(v)
            else:
                notes.append(f"line {n}: a JSON {type(v).__name__}, not an object")
    return rows, notes


def append_jsonl(path, obj):
    """Add one object as the last line of a line file, on disk before this returns. A file whose last line was cut
    off gets a newline first, so the new line is never glued to it. Call it holding the file's lock."""
    path = Path(path)
    data = (json.dumps(obj, ensure_ascii=False) + "\n").encode("utf-8")
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a+b") as fh:
        if fh.seek(0, os.SEEK_END):
            fh.seek(-1, os.SEEK_END)
            if fh.read(1) != b"\n":
                data = b"\n" + data
        fh.write(data)
        fh.flush()
        try:
            os.fsync(fh.fileno())
        except OSError:  # a file system without fsync: the line is written all the same
            pass


def _run_git(args, cwd):
    try:
        r = subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return ""
    return r.stdout.strip() if r.returncode == 0 else ""


def checkout(start=None):
    """The checkout a script or a folder lies in: FOUNDRY_ROOT, else the nearest parent holding .foundry or .git."""
    env = os.environ.get("FOUNDRY_ROOT")
    if env:
        return Path(env).resolve()
    p = Path(start if start is not None else os.getcwd()).resolve()
    if p.is_file():
        p = p.parent
    for d in (p, *p.parents):
        if (d / ".foundry").is_dir() or (d / ".git").exists():
            return d
    return p


def main_checkout(root=None):
    """The main checkout of the repository `root` belongs to (a worktree's parent repo); `root` itself without git."""
    env = os.environ.get("FOUNDRY_MAIN")
    if env:
        return Path(env).resolve()
    root = Path(root) if root is not None else checkout()
    common = _run_git(["rev-parse", "--path-format=absolute", "--git-common-dir"], root)
    if common and Path(common).name == ".git":
        return Path(common).parent
    return root


def _merge(base, over):
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(base.get(k), dict):
            _merge(base[k], v)
        else:
            base[k] = v
    return base


def _shape_problems(doc, like=None, pre=""):
    """Keys of a profile whose value is not the kind the defaults have (a table written as a string, a list as a
    number). A wrong kind would otherwise surface as a traceback deep in some tool."""
    like = DEFAULTS if like is None else like
    out = []
    for k, v in doc.items():
        if k not in like:
            continue
        want = like[k]
        if isinstance(want, dict):
            if not isinstance(v, dict):
                out.append(f"`{pre}{k}` must be a table ([{pre}{k}]), not {type(v).__name__}")
            elif want:
                out.extend(_shape_problems(v, want, f"{pre}{k}."))
        elif isinstance(want, list):
            if not isinstance(v, list):
                out.append(f"`{pre}{k}` must be a list, not {type(v).__name__}")
        elif isinstance(want, bool):
            if not isinstance(v, bool):
                out.append(f"`{pre}{k}` must be true or false, not {type(v).__name__}")
        elif isinstance(want, (int, float)):
            if isinstance(v, bool) or not isinstance(v, (int, float)):
                out.append(f"`{pre}{k}` must be a number, not {type(v).__name__}")
        elif isinstance(want, str):
            if not isinstance(v, str):
                out.append(f"`{pre}{k}` must be text in quotes, not {type(v).__name__}")
    return out


def _effort_problems(table, name="`effort.{}`"):
    """The entries of [effort] whose level is none of EFFORT_LEVELS. The keys are free, as in [models]."""
    return [f"{name.format(k)} must be one of {', '.join(EFFORT_LEVELS)}, not {v!r}"
            for k, v in (table.items() if isinstance(table, dict) else []) if v not in EFFORT_LEVELS]


def _coerce(text, like):
    if isinstance(like, bool):
        return text.strip().lower() in ("1", "true", "yes", "on")
    if isinstance(like, int):
        try:
            return int(text)
        except ValueError:
            return like
    if isinstance(like, list):
        return [t.strip() for t in text.split(",") if t.strip()]
    return text


# The keys whose blank (empty or whitespace-only) FOUNDRY_<SECTION>_<KEY> override counts as unset, so the file's
# value or the default stands. "*" is every key of the section.
#   paths.*: a blank path would resolve to the checkout itself (the office or the state file at the main checkout's root).
#   measure.grader_owned, records, grader_no_read: a blank list would make hand-in check no grader's file and no record.
#   For these list keys a value with no non-empty item (", ,", " , ") is blank too.
#   effort.*: a blank level is none of the levels.
# Every other key keeps a blank value on purpose (git.worktrees "", resource.name "" = none).
BLANK_IS_UNSET = {
    "paths": "*",
    "measure": ("grader_owned", "records", "grader_no_read"),
    "effort": "*",
}


def _blank_is_unset(sec, k):
    keys = BLANK_IS_UNSET.get(sec, ())
    return keys == "*" or k in keys


def _env_overrides(data):
    for sec, val in list(data.items()):
        if isinstance(val, dict):
            for k, like in list(val.items()):
                if isinstance(like, dict):
                    continue
                e = os.environ.get(f"FOUNDRY_{sec}_{k}".upper())
                if e is not None and _blank_is_unset(sec, k) and (
                        not e.strip() or (isinstance(like, list) and not _coerce(e, like))):
                    e = None  # blank, or a list of only blank items (", ,"): unset
                if e is not None and sec in ("paths", "effort"):
                    e = e.strip()  # a set paths or effort override loses its padding
                if e is not None:
                    val[k] = _coerce(e, like)
        else:
            e = os.environ.get(f"FOUNDRY_{sec}".upper())
            if e is not None and sec not in ("root", "main", "profile"):
                data[sec] = _coerce(e, val)
    return data


class Profile:
    def __init__(self, data, root, main, file):
        self.data = data
        self.root = Path(root)      # this checkout (a worktree, or the main checkout itself)
        self.main = Path(main)      # the main checkout: the office and the live state are here
        self.file = file            # the toml read, or None when the defaults stand alone
        self.problems = []          # what was wrong with the file, for `where` and the tools' doctor lines

    def get(self, key, default=None):
        cur = self.data
        for part in key.split("."):
            if not isinstance(cur, dict) or part not in cur:
                return default
            cur = cur[part]
        return cur

    def _resolve(self, base, name):
        v = self.get(f"paths.{name}")
        if v is None:
            raise KeyError(f"the profile has no paths.{name}")
        p = Path(v)
        return p if p.is_absolute() else base / p

    def path(self, name):
        """paths.<name> under the main checkout (the office, the live state, the built pages)."""
        return self._resolve(self.main, name)

    def local(self, name):
        """paths.<name> under this checkout (a worktree's own copy of a tracked file)."""
        return self._resolve(self.root, name)

    def rel(self, name):
        """paths.<name> as written, with forward slashes, for git pathspecs and printed commands."""
        return str(self.get(f"paths.{name}")).replace("\\", "/")

    def gym(self, *parts, local=True):
        return (self.local("gym") if local else self.path("gym")).joinpath(*parts)

    @property
    def project(self):
        return self.get("project") or self.main.name

    @property
    def crew(self):
        c = self.get("crew") or self.project
        return "".join(ch if ch.isalnum() else "-" for ch in c.lower()).strip("-") or "crew"

    @property
    def badge_prefix(self):
        return str(self.get("badge_prefix") or "FB1").upper()

    @property
    def py(self):
        """The interpreter as a brief should print it (quoted when it has a space)."""
        p = self.get("commands.python") or sys.executable or "python"
        p = str(p).replace("\\", "/")
        return f'"{p}"' if " " in p else p

    def tool(self, name):
        """A tool's command line as a brief should print it: the interpreter plus the tool's absolute path."""
        t = (self.path("tools") / name)
        s = str(t).replace("\\", "/")
        return f'{self.py} "{s}"' if " " in s else f"{self.py} {s}"

    def skill(self, level):
        return self.get(f"skills.{level}") or f"foundry-{level}"

    def has_resource(self):
        return bool(self.get("resource.name"))

    def slots(self):
        """The default rota as state.json writes it: [{"id": "day", "start": "06:00"}, ...] in clock order."""
        out = [{"id": k, "start": v} for k, v in (self.get("slots") or {}).items()
               if isinstance(v, str) and len(v) == 5 and v[2] == ":"]
        return sorted(out, key=lambda s: s["start"])


def load(start=None, strict=True):
    """The profile for the checkout `start` lies in (a script's __file__, a folder, or the working directory).

    A profile file that exists and cannot be read is never replaced by the defaults in silence: a tool running on
    the defaults would look for the office in another folder, lose the shared resource and with it the counted-run
    freeze, and forget which files only a grader may change. So load() says what is wrong on stderr and exits 2.
    strict=False returns the defaults with the trouble listed in `.problems` (for `where`, `founder.py doctor` and
    the hooks, which must go on). A tool asked only for its --version or --help goes on too: it does nothing else."""
    root = checkout(start)
    main = main_checkout(root)
    data = copy.deepcopy(DEFAULTS)
    file, problems = None, []
    env = os.environ.get("FOUNDRY_PROFILE")
    candidates = [Path(env)] if env else [root / ".foundry" / "foundry.toml", main / ".foundry" / "foundry.toml"]
    if env and not Path(env).is_file():  # a mistyped name must not mean "the defaults"
        problems.append(f"{env}: FOUNDRY_PROFILE names no file")
    for c in candidates:
        if c.is_file():
            try:
                with open(c, "rb") as f:
                    doc = tomllib.load(f)
                wrong = _shape_problems(doc) + _effort_problems(doc.get("effort"))
                if wrong:
                    problems.extend(f"{c}: {w}" for w in wrong)
                else:
                    _merge(data, doc)
                    file = c
            except UnicodeDecodeError as e:  # saved as UTF-16 by an editor or a shell redirect
                problems.append(f"{c}: not UTF-8 text ({e.reason} at byte {e.start}); save it as UTF-8")
            except (OSError, ValueError, RecursionError) as e:  # TOMLDecodeError is a ValueError
                problems.append(f"{c}: {e}")
            break
    _env_overrides(data)
    problems += _effort_problems({k.upper(): v for k, v in data["effort"].items()}, "FOUNDRY_EFFORT_{}")  # an override's
    p = Profile(data, root, main, file)
    p.problems = problems
    if problems and strict and not _only_asks(sys.argv[1:]):
        for line in problems:
            print(f"foundry: the profile cannot be read: {line}", file=sys.stderr)
        print("foundry: fix the file (`foundry_profile.py where` checks it); nothing was done", file=sys.stderr)
        raise SystemExit(2)
    return p


# ---------------------------------------------------------------- the version, --help, and what install.py wrote

def _only_asks(args):
    """Is this command line `--version`, or at most a command and its second word with --help after it? These run
    nothing. A longer one may hold another program's --help (`rq.py run ... python x.py --help`) and is not taken."""
    return args == ["--version"] or (0 < len(args) <= 3 and args[-1] in ("-h", "--help")
                                     and not any(a.startswith("-") for a in args[:-1]))


def run_selftest(tool, *args):
    """`<tool>.py selftest`: the cases are in tests/<tool>_selftest.py of the Shiro Foundry repository, beside its
    tools/, and run as a process of their own. A project's copy of the tools comes without them: that is said, exit 3."""
    stem = Path(tool).stem
    f = Path(__file__).resolve().parent.parent / "tests" / f"{stem}_selftest.py"
    if not f.is_file():
        print(f"{stem}.py selftest: not installed here. The tools' own tests are in the Shiro Foundry repository: run "
              f"`python tools/{stem}.py selftest` there")
        return 3
    sys.stdout.flush()
    return subprocess.run([sys.executable, str(f), *args]).returncode


def handle_version(tool, args, doc=None):
    """The words every tool answers before anything else, so that asking never runs a command. True when `args` (the
    command line without the program) was one of them and the answer is printed: `--version` as the first word, and
    -h or --help after `selftest`. A tool whose own parser has no --help hands its docstring as `doc`: then -h or
    --help anywhere, or `help` first, prints that. What follows a bare -- is another command's and is not read."""
    if args[:1] == ["--version"]:
        print(f"{tool} {VERSION} (Shiro Foundry)")
        return True
    own = args[:args.index("--")] if "--" in args else args
    if "-h" in own or "--help" in own:
        if doc:
            print(doc)
            return True
        if own[0] == "selftest":
            print(f"usage: {tool} selftest\n\nthe tool's own checks, on temp folders")
            return True
    if doc and own[:1] == ["help"]:
        print(doc)
        return True
    return False


MANIFEST = ".foundry/installed.json"  # what install.py wrote into a project: the version, and a hash of each file
USER_SKILLS = "~/.claude/skills"      # how the manifest names the skills folder every project of a user shares


def user_skills():
    return Path(os.environ.get("FOUNDRY_HOME") or Path.home()) / ".claude" / "skills"


def file_digest(path):
    """A file's hash with its line ends read as LF, so a checkout that writes CRLF still holds the same file. None
    when it cannot be read."""
    try:
        data = Path(path).read_bytes()
    except OSError:
        return None
    if b"\0" not in data:  # text
        data = data.replace(b"\r\n", b"\n")
    return hashlib.sha256(data).hexdigest()


def installed_path(project, key):
    """The file a manifest entry names, or None when the name does not stay in the project (or, for the user's own
    skills, in their folder). The manifest is a file anyone can edit, and --uninstall deletes what it names."""
    base = Path(project)
    if key.startswith(USER_SKILLS + "/"):
        base, key = user_skills(), key[len(USER_SKILLS) + 1:]
    parts = key.split("/")
    if "\\" in key or ":" in key or "\0" in key or any(p in ("", ".", "..", "~") for p in parts):
        return None
    path = base.joinpath(*parts)
    try:
        key.encode("utf-8")  # half a surrogate pair is legal in JSON and in no file name
        return path if path.parent.resolve().is_relative_to(base.resolve()) else None
    except (OSError, RuntimeError, ValueError):  # a link that goes in a circle; a name no file can have
        return None


def read_manifest(project):
    """(manifest, trouble). (None, "") when there is none; (None, why) when it cannot be used."""
    path = Path(project) / MANIFEST
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
        json.dumps(doc, ensure_ascii=False).encode("utf-8")  # half a surrogate pair could not be written back
    except FileNotFoundError:
        return None, ""
    except (OSError, ValueError, RecursionError) as e:
        return None, f"{MANIFEST} cannot be read ({type(e).__name__})"
    files = doc.get("files") if isinstance(doc, dict) else None
    if not isinstance(files, dict) or not isinstance(doc.get("version"), str) or not isinstance(doc.get("kept", []), list) \
            or not isinstance(doc.get("failed", []), list) \
            or not all(isinstance(e, dict) and isinstance(e.get("sha256"), str) and isinstance(e.get("from"), str)
                       for e in files.values()):
        return None, f"{MANIFEST} does not have the shape install.py writes"
    return doc, ""


# ---------------------------------------------------------------- shared by the tools and their selftests

def arguments(parser, *names):
    """Add the plain arguments of a command, in order, to its argparse parser: "--x!" must be given, "--x?" is a
    switch, any other name takes a text. An argument with a type, a default or a destination is added by itself."""
    for name in names:
        more = {"required": True} if name.endswith("!") else {"action": "store_true"} if name.endswith("?") else {}
        parser.add_argument(name.rstrip("!?"), **more)


def _file_in_hand(e):
    """The data file an error is about: the one the system names, else the last one the failing code held in a
    variable, innermost call first. None when there is none to name."""
    if isinstance(e, OSError) and isinstance(e.filename, (str, bytes, os.PathLike)):
        return os.fsdecode(e.filename)
    for frame, _ in reversed(list(traceback.walk_tb(e.__traceback__))):
        for v in reversed(list(frame.f_locals.values())):
            try:
                if isinstance(v, Path) and v.suffix != ".py" and v.is_file():
                    return str(v)
            except (OSError, ValueError):
                continue
    return None


def guarded(tool, main, *args):
    """A tool's main(), with the last resort for an error it did not foresee: one line on stderr that names the file
    in hand and the place in the code, and exit code 2. FOUNDRY_DEBUG=1 prints the traceback before it."""
    try:
        return main(*args)
    except BrokenPipeError:  # `| head` had enough: no file is at fault, so none is named
        try:
            os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())  # or the flush at exit fails once more
        except (OSError, ValueError):
            pass
        return 1
    except Exception as e:  # noqa: BLE001 - this is the last resort
        if os.environ.get("FOUNDRY_DEBUG") == "1":
            traceback.print_exc()
        here = Path(__file__).resolve().parent
        mine = [s for s in traceback.extract_tb(e.__traceback__)
                if s.filename != __file__ and Path(s.filename).resolve().parent == here]
        at = f" at {Path(mine[-1].filename).name} line {mine[-1].lineno}" if mine else ""
        f = _file_in_hand(e)
        what = " ".join(f"{type(e).__name__}: {e}".split())[:300]
        print(f"{tool}: stopped by an error it did not expect{at}" + (f", with {f} in hand" if f else "")
              + f": {what}. FOUNDRY_DEBUG=1 prints the traceback.", file=sys.stderr)
        return 2


class Cases:
    """The cases of one tool's selftest: expect() keeps each as passed or failed, with the detail of a failed one;
    report() prints them (with `listed`, the passed ones too) and the count, and gives the exit code."""

    def __init__(self, tool):
        self.tool, self.ok, self.bad, self.skipped = tool, [], [], []

    def expect(self, what, cond, detail=None):
        (self.ok if cond else self.bad).append(what + ("" if cond or detail is None else f": {detail}"))

    def report(self, listed=True, more=()):
        pad = "  " if listed else ""
        lines = [f"  ok   {w}" for w in self.ok] if listed else []
        lines += [f"{pad}skip {w}" for w in self.skipped] + [f"{pad}FAIL {w}" for w in self.bad] + list(more)
        count = f"{len(self.ok)} ok, {len(self.bad)} failed"
        count += f", {len(self.skipped)} skipped" if self.skipped else ""
        print("\n".join([*lines, f"{self.tool} selftest: {count}"]))
        return 1 if self.bad else 0


@contextlib.contextmanager
def env_kept():
    """For a selftest: whatever the block sets, changes or removes in the environment is put back at its end."""
    was = dict(os.environ)
    try:
        yield
    finally:
        for k in [k for k in os.environ if k not in was]:
            os.environ.pop(k)
        os.environ.update(was)


def remove_tree(path):
    """Remove a folder and all in it. A file that is read-only (git's objects on Windows) is made writable and tried
    once more; what still cannot go is left, never an error."""
    import shutil

    def retry(func, p, _exc):
        try:
            os.chmod(p, 0o700)
            func(p)
        except OSError:
            pass

    try:  # onexc came with 3.12, where onerror is deprecated
        shutil.rmtree(path, **{"onexc" if sys.version_info >= (3, 12) else "onerror": retry})
    except OSError:
        pass


def selftest():
    import tempfile
    cases = Cases("foundry_profile")
    check = cases.expect
    with env_kept():
        for k in [k for k in os.environ if k.startswith("FOUNDRY_")]:
            os.environ.pop(k)
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "my proj"
            (root / ".foundry").mkdir(parents=True)
            (root / "scripts" / "foundry").mkdir(parents=True)
            toml = root / ".foundry" / "foundry.toml"

            def loaded(strict=True, **env):
                """The profile read with these FOUNDRY_ variables set for this one read."""
                with env_kept():
                    os.environ.update({f"FOUNDRY_{k}": v for k, v in env.items()})
                    return load(root, strict=strict)

            def lenient(text):
                """The profile read from this text, its problems listed and not raised."""
                toml.write_text(text, encoding="utf-8")
                return loaded(strict=False)
            p = load(root)
            check("defaults without a file", p.file is None and p.badge_prefix == "FB1")
            check("project from the folder", p.project == "my proj" and p.crew == "my-proj")
            check("office under main", p.path("office") == p.main / "out" / "foundry")
            toml.write_text('project = "Kestrel"\nbadge_prefix = "kb1"\n[paths]\noffice = "out/crew"\n'
                            '[resource]\nname = "dev VM"\nseats = ["a", "b"]\n[crews.other]\nlessons = "x.jsonl"\n',
                            encoding="utf-8")
            p = load(root / "scripts" / "foundry")
            check("found from a subfolder", p.root == root.resolve())
            check("file values", p.project == "Kestrel" and p.badge_prefix == "KB1" and p.rel("office") == "out/crew")
            check("untouched defaults stay", p.rel("state") == "docs/progress/state.json" and p.get("limits.usage_stop") == 80)
            check("resource", p.has_resource() and p.get("resource.seats") == ["a", "b"])
            check("crews table", p.get("crews.other.lessons") == "x.jsonl")
            check("slots in order", [s["id"] for s in p.slots()] == ["day", "swing", "night"])
            check("tool line quotes a spaced path", p.tool("office.py").endswith('office.py"'))
            check("missing key", p.get("nope.nothing", 7) == 7)
            p = loaded(PATHS_OFFICE=str(Path(td) / "office"), LIMITS_USAGE_STOP="95", RESOURCE_SEATS="a, b")
            check("env path", p.path("office") == Path(td) / "office")
            check("env int and list", p.get("limits.usage_stop") == 95 and p.get("resource.seats") == ["a", "b"])
            for blank in ("", "   "):  # a blank paths override counts as unset: never the main checkout itself
                p = loaded(PATHS_OFFICE=blank, PATHS_STATE=blank)
                check(f"blank paths override {blank!r} keeps the file's office",
                      p.rel("office") == "out/crew" and p.path("office") == p.main / "out" / "crew")
                check(f"blank paths override {blank!r} keeps the default state",
                      p.rel("state") == "docs/progress/state.json")
            check("a set paths override still applies, trimmed",
                  loaded(PATHS_OFFICE="  out/elsewhere  ").rel("office") == "out/elsewhere")
            p = loaded(GIT_WORKTREES="", RESOURCE_NAME="")
            check("blank git.worktrees still gives blank", p.get("git.worktrees") == "")
            check("blank resource.name still gives blank (no resource)",
                  p.get("resource.name") == "" and not p.has_resource())
            toml.write_text('[measure]\ngrader_owned = ["g/lanes", "g/run.py"]\nrecords = ["g/series"]\n'
                            'grader_no_read = ["src"]\n', encoding="utf-8")
            listed = {"grader_owned": ["g/lanes", "g/run.py"], "records": ["g/series"], "grader_no_read": ["src"]}
            mkeys = {k: f"MEASURE_{k.upper()}" for k in listed}
            for blank in ("", "   ", ", ,", " , "):  # a blank measure list would make hand-in check nothing: unset
                for k, var in mkeys.items():
                    check(f"blank FOUNDRY_{var}={blank!r} keeps the file's list",
                          loaded(**{var: blank}).get(f"measure.{k}") == listed[k])
            for k, var in mkeys.items():
                check(f"a set FOUNDRY_{var} still overrides",
                      loaded(**{var: " x/one , x/two "}).get(f"measure.{k}") == ["x/one", "x/two"])
            toml.write_text('project = "Kestrel"\n', encoding="utf-8")
            check("a blank measure list leaves the default where the file names none",
                  loaded(MEASURE_GRADER_OWNED=" ").get("measure.grader_owned") == DEFAULTS["measure"]["grader_owned"])
            p = loaded(MEASURE_SELFTEST="run me", MEASURE_HANDIN_CHECK="", MEASURE_HANDIN_CHECK_PATHS=", ,")
            check("other measure keys are unchanged (a blank handin_check stays blank, ', ,' handin_check_paths is [])",
                  p.get("measure.selftest") == "run me" and p.get("measure.handin_check") == ""
                  and p.get("measure.handin_check_paths") == [])
            p = lenient("project = [broken")
            check("a broken file is reported, defaults stand", p.problems and p.badge_prefix == "FB1")
            import contextlib, io
            code = None
            with contextlib.redirect_stderr(io.StringIO()) as err:
                try:
                    load(root)
                except SystemExit as e:
                    code = e.code
            check("a broken file stops a tool: exit 2, the reason on stderr",
                  code == 2 and "cannot be read" in err.getvalue())
            toml.write_bytes('project = "x"\n'.encode("utf-16"))
            p = loaded(strict=False)
            check("a file that is not UTF-8 is a problem, not a traceback", any("not UTF-8" in x for x in p.problems))
            p = lenient('paths = "x"\n[resource]\nseats = "a"\n[limits]\nusage_stop = "80"\n')
            check("wrong kinds are named, the defaults stand",
                  len(p.problems) == 3 and p.rel("office") == "out/foundry" and p.get("limits.usage_stop") == 80)
            p = lenient('project = "ok"\n[titles.x]\nlike = "fixer"\n[models]\nbuilder = "m"\n')
            check("free tables (titles, models) take any keys", not p.problems and p.get("titles.x.like") == "fixer")
            p = loaded(strict=False, PROFILE=str(root / "nope.toml"))
            check("FOUNDRY_PROFILE naming no file is a problem", any("names no file" in x for x in p.problems))
            os.environ.pop("FOUNDRY_PROFILE", None)
            # the lock every tool takes for a shared file
            lk = root / "office" / ".lock"
            with file_lock(lk):
                held = lk.read_text(encoding="utf-8").split()
                try:
                    with file_lock(lk, wait=0.2):
                        inner = "taken"
                except LockTimeout as e:
                    inner = str(e)
            check("a lock names its process and host, and a second taker waits and gives up while it is held",
                  held[:2] == [str(os.getpid()), HOST] and "is held by process" in inner and not lk.exists())
            gone = subprocess.run([sys.executable, "-c", "import os; print(os.getpid())"], capture_output=True, text=True)
            dead = gone.stdout.strip()
            lk.write_text(f"{dead} {HOST} {time.time():.3f} x\n", encoding="utf-8")
            t0 = time.time()
            with file_lock(lk, wait=5):
                took = time.time() - t0
            check("a lock whose process is gone is taken over at once, not after a wait", took < 2 and not lk.exists())
            check("pid_alive: this process runs, an ended one does not, a word is not a process id",
                  pid_alive(os.getpid()) is True and pid_alive(dead) is False and pid_alive("x") is None)
            live = f"{os.getpid()} {HOST} 0 x\n"
            check("a lock whose process runs is not stale after minutes; past the hard limit it is",
                  not lock_stale(live, LOCK_UNKNOWN_S + 60) and lock_stale(live, LOCK_HARD_S + 1))
            check("a lock that cannot be checked (another host, an old tool's bare pid) goes stale by time alone",
                  not lock_stale("1 otherhost 0 x", 30) and lock_stale("1 otherhost 0 x", LOCK_UNKNOWN_S + 1)
                  and not lock_stale("4242", 30) and lock_stale("4242", LOCK_UNKNOWN_S + 1))
            lk.write_text("fresh holder\n", encoding="utf-8")
            check("breaking removes only the lock that was judged stale, never one taken since",
                  _break_lock(lk, "another text\n") is False and lk.exists() and _break_lock(lk, "fresh holder\n") and not lk.exists())
            lk.write_text(f"{dead} {HOST} 0 x\n", encoding="utf-8")
            (root / "office" / ".lock.break").write_text("", encoding="utf-8")
            try:
                with file_lock(lk, wait=0.3):
                    stuck = False
            except LockTimeout:
                stuck = True
            check("while another breaker is at work a taker waits", stuck and lk.exists())
            old = time.time() - BREAK_STALE_S - 5
            os.utime(root / "office" / ".lock.break", (old, old))
            with file_lock(lk, wait=5):
                pass
            check("a breaker's own file left behind does not block for good", not lk.exists() and not (root / "office" / ".lock.break").exists())
            f = root / "office" / "whole.txt"
            atomic_write(f, "one\n")
            mode1 = f.stat().st_mode & 0o777
            if os.name != "nt":
                os.chmod(f, 0o640)
            atomic_write(f, "two\n")
            um = os.umask(0)
            os.umask(um)
            check("atomic_write: a new file has an ordinary mode, a replaced one keeps its own, no temp file is left",
                  f.read_text(encoding="utf-8") == "two\n" and [x.name for x in f.parent.iterdir() if x.suffix == ".tmp"] == []
                  and (os.name == "nt" or (mode1 == 0o666 & ~um and f.stat().st_mode & 0o777 == 0o640)))
            check("defaults were not mutated", DEFAULTS["paths"]["office"] == "out/foundry" and DEFAULTS["badge_prefix"] == "FB1")
    return cases.report(listed=False)


def main(argv):
    if handle_version("foundry_profile.py", argv[1:], __doc__):
        return 0
    cmd = argv[1] if len(argv) > 1 else "show"
    if cmd == "selftest":
        return selftest()
    p = load(strict=False)
    if cmd == "where":
        print(f"checkout       {p.root}")
        print(f"main checkout  {p.main}")
        print(f"profile        {p.file or 'none (defaults)'}")
        for line in p.problems:
            print(f"PROBLEM        {line}")
        return 1 if p.problems else 0
    if cmd == "show":
        v = p.get(argv[2]) if len(argv) > 2 else p.data
        print(json.dumps(v, indent=1, ensure_ascii=False))
        for line in p.problems:  # what is printed above is then the defaults, not the file
            print(f"PROBLEM the profile cannot be read, so these are the defaults: {line}", file=sys.stderr)
        return 1 if p.problems else 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(guarded("foundry_profile.py", main, sys.argv))
